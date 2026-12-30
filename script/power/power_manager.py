"""Power / Overheat controllers (refactoring wave 1).

Logic extracted from main.GPUCaptureApp:
  * _led_settings / _zero_led_power / _compute_led_power  -> PowerCalculator
  * _apply_power_limit (POWER LIMIT)                      -> PowerLimitController
  * _oh_* family (OVERHEAT PROTECTION)                    -> OverheatController

IMPORTANT: all runtime state intentionally stays on the app object
(app.led_settings_sN, app._pl_factor_sN, app._pl_last_ts_sN,
app._oh_px_sN, app._oh_gain_sN, app._oh_cache_sN, app._oh_stats_sN,
app.thermal_model_sN, app.thermal_frame_sN, app.exp_pixel_indices[N],
app.online_mask[N]) — external modules (led_settings_window.py,
thermal_panel.py) read/write these attributes directly, so the
controllers own the logic, not the state.
"""

import time

import numpy as np

# Native CPU library: LED-power sums use double accumulators there
# (numpy's float32 flat reduction order is SIMD-dependent - see
# dll/PROC_DLL.md); None keeps the original numpy sums.
try:
    from image.proc_bridge import get_bridge as _get_bridge
except Exception:  # pragma: no cover
    def _get_bridge():
        return None


def _proc():
    try:
        return _get_bridge()
    except Exception:
        return None

# === OPTIONAL DEPENDENCIES (same guards as main.py) ===
try:
    from power import thermal_model  # noqa: F401
    THERMAL_AVAILABLE = True
except Exception:
    THERMAL_AVAILABLE = False

try:
    from power import overheat_protection as ohp
    OVERHEAT_AVAILABLE = True
except Exception:
    ohp = None
    OVERHEAT_AVAILABLE = False


class PowerCalculator:
    """LED current / power calculation from the live per-stream settings."""

    def __init__(self, app):
        self.app = app

    def led_settings(self, stream: int) -> dict:
        """Per-stream LED settings dict (live)."""
        return self.app.led_settings_s1 if stream == 1 else self.app.led_settings_s2

    def zero_led_power(self) -> dict:
        """Zero power state for a stream."""
        return {"leds": 0, "current_ma": 0.0, "power_w": 0.0}

    def compute_led_power(self, mapped_rgb, stream: int) -> dict:
        """
        Compute current / power for one stream using the live
        per-stream settings (app.led_settings_s1 / s2).

        - mapped_rgb: (N, 3) float array, 0.0-1.0 per channel
        - current_ma : total load current INCLUDING MCU, WITHOUT PSU loss
        - power_w    : supply power INCLUDING PSU + wire losses
        """
        st = self.led_settings(stream)
        n = int(mapped_rgb.shape[0]) if mapped_rgb is not None else 0
        if n == 0:
            return self.zero_led_power()

        v_led = max(1.0, float(st["led_voltage"]))  # LED supply voltage, V

        # NOTE: mapped_rgb rows are in the internal BGR frame order
        # (channel 0 = Blue, 1 = Green, 2 = Red — WLED/CUDA convention;
        # the flip to RGB happens only when the bytes are sent to the WLED).
        sums = None
        pb = _proc()
        if pb is not None:
            try:
                sums = pb.sums(mapped_rgb)
            except Exception:
                sums = None
        if sums is not None:
            sum_b, sum_g, sum_r = sums
        else:
            sum_b = float(np.sum(mapped_rgb[:, 0]))
            sum_g = float(np.sum(mapped_rgb[:, 1]))
            sum_r = float(np.sum(mapped_rgb[:, 2]))

        led_current_ma = (sum_r * float(st["r_ma"]) +
                          sum_g * float(st["g_ma"]) +
                          sum_b * float(st["b_ma"]))
        total_ma = led_current_ma + n * float(st["mcu_ma"])

        total_elec_w = (total_ma / 1000.0) * v_led

        power_w = total_elec_w * (1.0 + float(st["loss_pct"]) / 100.0)

        return {
            "leds": n,
            "current_ma": float(total_ma),
            "power_w": float(power_w),
        }


class PowerLimitController:
    """POWER LIMIT — automatic dimming of overall brightness
    when the stream's power exceeds the configured limit (W).

    The attenuation factor k is solved exactly from the same
    power formula used in PowerCalculator.compute_led_power:

      power(k) = (5.0 V / 1000) * (k * S + n * mcu_ma) * (1 + loss/100)
      S        = Σ(bR * r_ma) + Σ(bG * g_ma) + Σ(bB * b_ma)  [mA, mapped LEDs]
      k        = (limit / (5 * (1 + loss/100) / 1000) - n * mcu_ma) / S

    Two response modes (per stream, LED Settings → Power Limit):
      fast   (резкий)  - k snaps to the target value instantly;
      smooth (плавный) - k approaches the target exponentially:
                         fast attack (τ=0.08 s) / slow release (τ=1.5 s),
                         so brightness drops quickly on a power spike
                         but recovers gradually (no pumping).
    """

    POWER_LIMIT_VOLTAGE = 5.0   # V, fallback (live value: st["led_voltage"], 3.0...5.2)
    PL_ATTACK_TAU_S = 0.08     # smooth mode: time constant going down
    PL_RELEASE_TAU_S = 1.5     # smooth mode: time constant going up

    def __init__(self, app, calculator: "PowerCalculator"):
        self.app = app
        self.calc = calculator

    def apply(self, tensor_wled, stream: int):
        """Scale the final frame down so the stream stays under its power limit.

        Returns the (possibly scaled) tensor. No-op when the limit is
        disabled, the limit value is invalid or the frame has no mapping.
        """
        app = self.app
        st = self.calc.led_settings(stream)
        if not bool(st["power_limit_enabled"]):
            setattr(app, f"_pl_factor_s{stream}", 1.0)
            return tensor_wled

        limit_w = float(st["power_limit_w"])
        if limit_w <= 0.0 or tensor_wled is None:
            setattr(app, f"_pl_factor_s{stream}", 1.0)
            return tensor_wled

        idx = app.exp_pixel_indices if stream == 1 else app.exp_pixel_indices2
        if idx is None or len(idx) == 0:
            return tensor_wled
        try:
            flat = np.asarray(tensor_wled).reshape(-1, 3)
        except Exception:
            return tensor_wled
        if len(flat) <= int(np.max(idx)):
            return tensor_wled

        # Brightness of the actual mapped crystals (online modules only —
        # the same set the power readout is calculated from).
        # Native: fused gather + online-mask + channel sums (double
        # accumulators); the numpy path below stays the fallback.
        mask = app.online_mask1 if stream == 1 else app.online_mask2

        r_ma = float(st["r_ma"])
        g_ma = float(st["g_ma"])
        b_ma = float(st["b_ma"])
        mcu_ma = float(st["mcu_ma"])
        loss_pct = float(st["loss_pct"])

        s_ma = None
        n = 0
        pb = _proc()
        if pb is not None:
            try:
                sum_b, sum_g, sum_r, n = pb.gather_sums_masked(flat, idx, mask)
                # BGR frame order (channel 0 = Blue, 2 = Red) — same as the
                # power readout (see PowerCalculator.compute_led_power).
                s_ma = sum_b * b_ma + sum_g * g_ma + sum_r * r_ma
            except Exception:
                s_ma = None

        if s_ma is None:
            mapped = flat[idx]
            if mask is not None:
                mapped = mapped[mask]
            n = int(len(mapped))

            # BGR frame order (channel 0 = Blue, 2 = Red) — same as the
            # power readout (see PowerCalculator.compute_led_power).
            s_ma = (float(np.sum(mapped[:, 0])) * b_ma +
                    float(np.sum(mapped[:, 1])) * g_ma +
                    float(np.sum(mapped[:, 2])) * r_ma)

        if n == 0:
            return tensor_wled
        if s_ma <= 1e-9:
            setattr(app, f"_pl_factor_s{stream}", 1.0)
            return tensor_wled

        # LED supply voltage from the live settings (LED Settings → LED Voltage)
        v_led = max(1.0, float(st["led_voltage"]))

        # Crystal current (mA) allowed by the limit, MCU draw excluded
        max_crystal_ma = (limit_w * 1000.0 /
                          (v_led * (1.0 + loss_pct / 100.0))) - n * mcu_ma
        if max_crystal_ma <= 0.0:
            target = 0.0
        else:
            target = min(1.0, max_crystal_ma / s_ma)

        factor = float(getattr(app, f"_pl_factor_s{stream}", 1.0))
        if bool(st["power_limit_smooth"]):
            # Smooth mode: exponential approach to the target value
            now = time.perf_counter()
            last = getattr(app, f"_pl_last_ts_s{stream}", None)
            dt = self.PL_ATTACK_TAU_S if last is None else max(0.0, now - last)
            setattr(app, f"_pl_last_ts_s{stream}", now)
            tau = self.PL_ATTACK_TAU_S if target < factor else self.PL_RELEASE_TAU_S
            alpha = 1.0 - float(np.exp(-dt / tau))
            factor = factor + (target - factor) * alpha
            if abs(target - factor) < 5e-4:
                factor = target
        else:
            # Fast mode: hard instant snap
            factor = target

        factor = min(1.0, max(0.0, factor))
        setattr(app, f"_pl_factor_s{stream}", factor)
        if factor <= 0.9995:
            pb = _proc()
            tensor_scaled = None
            if pb is not None:
                try:
                    tensor_scaled = pb.mul_clip(tensor_wled, factor)
                except Exception:
                    tensor_scaled = None
            if tensor_scaled is not None:
                tensor_wled = tensor_scaled
            else:
                tensor_wled = np.clip(tensor_wled * factor, 0.0, 1.0)
        return tensor_wled


class OverheatController:
    """OVERHEAT PROTECTION — per-zone brightness limiting
    (LED Settings → Overheat Protection).

    DIMMING LAW — a temperature ramp per zone (LED Settings sliders):

      * T < T_limit  ("Dimming starts at", °C)        -> full brightness;
      * T_limit <= T < T_floor ("min at", °C)         -> brightness falls
        LINEARLY from 100 % down to the minimum allowed value;
      * T >= T_floor                                  -> minimum brightness
        (overheat_min_pct, default 10 %).

    ZONATION — slider "Zone size" (LEDs per zone, 10 ... 1):

      * the matrix is split into zw x zh zones of ~N x N LED blocks
        (N = 1 is 1x1-pixel zonation, Z = W*H zones);
      * zone temperatures are read LIVE from the Temp Map simulation
        (model.temperature_c) — the protection reacts to the
        temperature the panel ACTUALLY has, so it does NOT dim at
        start-up while the map is still at room temperature;
      * coarse zonation (Z <= OH_MAX_OPT_ZONES): the ramp gains are
        refined with the per-watt steady-state response matrix R[i, z]
        (built once, FFT solve of K·∇²T − C·ΔT = −q) so the substrate
        heat diffusion between zones is accounted for — the solver
        never pushes a gain below the minimum brightness;
      * fine zonation (Z > OH_MAX_OPT_ZONES, incl. 1x1): the ramp is
        applied directly per zone — O(Z) per cycle, no R, no Z² solve;
      * gains are smoothed (fast attack / slow release) and applied
        in the pipeline as a single vectorized per-pixel multiply.

    Everything heavy runs in a background thread per stream (async) —
    the pipeline never blocks on it.
    """

    OH_TAU_DOWN_S = 0.4     # smooth mode: time constant going down (dim)
    OH_TAU_UP_S = 3.0       # smooth mode: time constant going up (release)
    # Max zones for the response-matrix (Z²) solver; above it the
    # per-zone temperature ramp is applied directly (1x1-capable).
    OH_MAX_OPT_ZONES = 1024

    def __init__(self, app, calculator: "PowerCalculator"):
        self.app = app
        self.calc = calculator

    def ensure_state(self, stream: int):
        """Build (or return cached) per-zone thermal state for one stream.

        The heavy part (response matrix: one FFT pair per zone) runs only
        when the fingerprint changes (grid size, LED positions, crystal
        currents, ambient temperature, ...). Worker-thread only.
        """
        app = self.app
        if not (THERMAL_AVAILABLE and OVERHEAT_AVAILABLE):
            return None
        model = getattr(app, f"thermal_model_s{stream}", None)
        if model is None or int(model.led_count) == 0:
            return None
        try:
            st = self.calc.led_settings(stream)
            w, h = app._stream_grid_size(stream)
            zone_size = int(max(1, round(float(st["overheat_zone_size"]))))
            zw, zh = ohp.zone_counts_for(w, h, zone_size)
            Z = zw * zh
            nx, ny = int(model.nx), int(model.ny)
            idx = np.asarray(model.led_cell_indices, dtype=np.int64).ravel()
            if idx.size == 0:
                return None
            led_zone = ohp.zone_ids_for_cells(idx % nx, idx // nx,
                                              nx, ny, zw, zh)
            fine_zone = ohp.zone_ids_grid(nx, ny, zw, zh)
            zcc = np.bincount(fine_zone.ravel(), minlength=Z)
            Tamb = float(model.cfg.ambient_temperature_c)

            if Z > self.OH_MAX_OPT_ZONES:
                # FINE zonation (down to 1x1 pixel): the temperature ramp
                # is applied directly per zone — no response matrix, no Z²
                # solve, O(Z) per cycle.  Light rebuild, cached by fp.
                fp = ohp.make_fingerprint(model, w, h, zw, zh, 0.0, st,
                                          np.zeros(1))
                cache = getattr(app, f"_oh_cache_s{stream}")
                if cache is not None and cache["fp"] == fp:
                    return cache
                state = {
                    "fp": fp, "model": model,
                    "zw": zw, "zh": zh, "Z": Z,
                    "R": None, "led_zone": led_zone,
                    "fine_zone": fine_zone, "zcc": zcc,
                    "Tamb": Tamb, "fine": True,
                }
                setattr(app, f"_oh_cache_s{stream}", state)
                print(f"[OK] Overheat protection S{stream}: {zw}x{zh} zones "
                      f"({Z}), fine-zonation mode (direct per-zone ramp)")
                return state

            heat_full = model.brightness_to_heat_power(
                np.ones((model.led_count, 3), np.float32), st)
            if float(np.sum(heat_full)) <= 1e-9:
                return None
            # Cooling coefficient (W/m²/K) from the model's own
            # convection / radiation correlations at a 20 K rise.
            # _calculate_convection is now stateless (one plate-average
            # h from the Churchill-Chu correlation), so the probe is
            # deterministic by construction.
            Tprobe = np.full((ny, nx), Tamb + 20.0, np.float32)
            qc, _ = model._calculate_convection(Tprobe)
            qr = model._calculate_radiation(Tprobe)
            cooling = max(float(np.mean((qc + qr) / 20.0)), 0.5)

            fp = ohp.make_fingerprint(model, w, h, zw, zh, cooling, st, heat_full)
            cache = getattr(app, f"_oh_cache_s{stream}")
            if cache is not None and cache["fp"] == fp:
                return cache

            R = ohp.build_response_matrix(model, zw, zh, led_zone, heat_full,
                                          fine_zone, zcc, cooling)
            state = {
                "fp": fp, "model": model,
                "zw": zw, "zh": zh, "Z": Z,
                "R": R, "led_zone": led_zone,
                "fine_zone": fine_zone, "zcc": zcc,
                "Tamb": Tamb, "fine": False,
            }
            setattr(app, f"_oh_cache_s{stream}", state)
            print(f"[OK] Overheat protection S{stream}: {zw}x{zh} zones, "
                  f"response matrix built")
            return state
        except Exception as e:
            print(f"[WARN] Overheat state S{stream}: {e}")
            return None

    def publish_px(self, stream: int, state: dict, g):
        """Publish the per-LED-cell gain map (h, w) used by the pipeline."""
        app = self.app
        w, h = app._stream_grid_size(stream)
        zw, zh = int(state["zw"]), int(state["zh"])
        zx = np.minimum((np.arange(w) * zw) // w, zw - 1)
        zy = np.minimum((np.arange(h) * zh) // h, zh - 1)
        zone_px = (zy[:, None] * zw + zx[None, :]).astype(np.int64)
        px = np.asarray(g, dtype=np.float32)[zone_px]
        old = getattr(app, f"_oh_px_s{stream}")
        if old is not None and old.shape == px.shape and \
                float(np.max(np.abs(old - px))) < 5e-4:
            return  # no visible change — keep the old map (no churn)
        setattr(app, f"_oh_px_s{stream}", px)

    def zone_temps_from_map(self, stream: int, state: dict):
        """Read the LIVE zone temperatures from the Temp Map simulation.

        Returns a (Z,) array of the mean zone temperatures (°C) taken
        from model.temperature_c (the same field the Temp Map window
        displays), or None when the map is not usable (Temp Map
        calculation disabled, field shape mismatch, non-finite values,
        ...).  Worker-thread only.
        """
        st = self.calc.led_settings(stream)
        if not bool(st["temp_map_enabled"]):
            return None
        model = state["model"]
        t = np.asarray(model.temperature_c, dtype=np.float64)
        nx, ny = int(model.nx), int(model.ny)
        if t.ndim != 2 or t.shape != (ny, nx):
            return None
        if not np.all(np.isfinite(t)):
            return None
        return ohp.zone_average_temperatures(
            t, state["fine_zone"], state["zcc"])

    def loop(self, stream: int):
        """Background overheat-protection controller for one stream.

        Async by design: never blocks the capture / DDP pipeline. The
        pipeline only reads the cached per-pixel gain map (a single
        vectorized multiply per frame).
        """
        app = self.app
        try:
            smoother = ohp.GainSmoother(self.OH_TAU_DOWN_S, self.OH_TAU_UP_S)
        except Exception:
            smoother = None
        while True:
            try:
                st = self.calc.led_settings(stream)
                if not bool(st["overheat_enabled"]):
                    # Restore full brightness instantly when switched off
                    if getattr(app, f"_oh_px_s{stream}") is not None:
                        setattr(app, f"_oh_px_s{stream}", None)
                        setattr(app, f"_oh_gain_s{stream}", None)
                    time.sleep(0.2)
                    continue

                state = self.ensure_state(stream)
                if state is None:
                    time.sleep(0.25)
                    continue
                Z = state["Z"]
                t_limit = float(st["overheat_max_temp_c"])
                # "min brightness reached at" temperature (end of the ramp);
                # must stay above the limit temperature
                t_floor = max(float(st["overheat_floor_temp_c"]),
                              t_limit + 1.0)
                g_min = min(max(float(st["overheat_min_pct"]) / 100.0,
                                0.01), 0.99)
                gamma = float(st["overheat_focus_gamma"])

                # Read the LIVE zone temperatures from the Temp Map, so
                # the protection reacts to the temperature the panel
                # ACTUALLY has (the map is still at room temperature at
                # start-up -> no dimming; it dims only when the zones
                # really approach the limit temperature).
                t_act = self.zone_temps_from_map(stream, state)
                map_used = t_act is not None and int(t_act.size) == Z
                if not map_used:
                    # Temp Map not usable — no live temperature ->
                    # nothing to dim against (same as the legacy fallback)
                    t_act = np.full(Z, state["Tamb"], dtype=np.float64)

                if state["R"] is None:
                    # FINE zonation (1x1-capable): direct per-zone
                    # temperature ramp — O(Z), no response matrix
                    g_target = ohp.ramp_target_gains(
                        t_act, t_limit, t_floor, g_min)
                    t_pred_max = float(np.max(t_act))
                else:
                    rgb = getattr(app, f"thermal_frame_s{stream}")
                    if rgb is None or int(len(rgb)) != state["model"].led_count:
                        time.sleep(0.1)
                        continue

                    # Current zone heat of the frame as it stands, (Z,) W.
                    # Offline modules draw nothing (no crystal light, no
                    # driver IC idle) - the online mask zeroes them out,
                    # exactly as in the Temp Map heat source.
                    mask = (app.online_mask1 if stream == 1
                            else app.online_mask2)
                    heat = state["model"].brightness_to_heat_power(
                        rgb, st, online=mask)
                    p = np.bincount(state["led_zone"], weights=heat, minlength=Z)

                    # The published gains are ALREADY applied to the frame —
                    # undo them to get the nominal (requested) zone power, so
                    # the prediction does not feed back on its own dimming.
                    g_cur = getattr(app, f"_oh_gain_s{stream}")
                    if g_cur is None or int(len(g_cur)) != Z:
                        g_cur = np.ones(Z)
                    p_nom = np.minimum(p / np.maximum(g_cur, 0.01), 1e6)

                    # Baseline at g = 1:  T(g) = (t_act - R@p) + R @ (g * p)
                    t_base = t_act - state["R"] @ p_nom
                    g_target, t_pred_max = ohp.solve_zone_gains(
                        state["R"], p_nom, t_limit, t_base, g_min, gamma,
                        t_floor=t_floor)

                now = time.perf_counter()
                g = smoother.update(g_target, now) if smoother is not None \
                    else g_target
                g = np.asarray(g, dtype=np.float64)
                setattr(app, f"_oh_gain_s{stream}", g)
                setattr(app, f"_oh_stats_s{stream}", {
                    "t_now_max": float(np.max(t_act)),
                    "t_pred_max": float(t_pred_max),
                    "t_limit": t_limit,
                    "t_floor": t_floor,
                    "zones_dimmed": int(np.sum(g < 0.999)),
                    "g_min_actual": float(np.min(g)),
                    "map_used": map_used,
                })
                self.publish_px(stream, state, g)
                time.sleep(0.1)
            except Exception as e:
                print(f"[WARN] Overheat loop S{stream}: {e}")
                time.sleep(0.3)

    def apply(self, tensor_wled, stream: int):
        """Apply the per-zone overheat-protection gain to the final frame.

        The gain map is maintained asynchronously by loop(); this call
        is a single vectorized multiply (no-op when protection is off).
        """
        app = self.app
        px = getattr(app, f"_oh_px_s{stream}")
        if px is None:
            return tensor_wled
        try:
            shape = (int(np.asarray(tensor_wled).shape[0]),
                     int(np.asarray(tensor_wled).shape[1]))
            if tuple(px.shape[:2]) != shape:
                # resolution changed — rebuild the map from the zone gains
                g = getattr(app, f"_oh_gain_s{stream}")
                state = getattr(app, f"_oh_cache_s{stream}")
                if g is None or state is None:
                    return tensor_wled
                zw, zh = int(state["zw"]), int(state["zh"])
                h, w = shape
                zx = np.minimum((np.arange(w) * zw) // w, zw - 1)
                zy = np.minimum((np.arange(h) * zh) // h, zh - 1)
                zone_px = (zy[:, None] * zw + zx[None, :]).astype(np.int64)
                px = np.asarray(g, dtype=np.float32)[zone_px]
                setattr(app, f"_oh_px_s{stream}", px)
            pb = _proc()
            if pb is not None:
                try:
                    return pb.mul_map_clip(tensor_wled, px)
                except Exception:
                    pass  # numpy fallback below
            return np.clip(tensor_wled * px[..., None], 0.0, 1.0)
        except Exception:
            return tensor_wled
