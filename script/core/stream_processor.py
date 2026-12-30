"""Stream processing pipeline (wave 2 of the main.py refactoring).

`run_process_loop(app, stream)` is the merged background pipeline that used
to be two near-identical GPUCaptureApp methods (process_loop /
process2_loop, ~170 lines each, differing only by per-stream attribute
names).

All app state is resolved through the `app` object, exactly as before; the
per-stream attribute names are centralized in _PROCESS_ATTRS below.
"""

import time
from queue import Empty, Full

import numpy as np

# Native CPU processing library (spectr_proc.dll). When present the hot
# per-frame math runs in the DLL (bit-exact with the numpy fallbacks kept
# below; parity enforced by the bridge self-test + tests/test_proc_dll_parity).
try:
    from image.proc_bridge import get_bridge as _get_bridge
except Exception:  # pragma: no cover
    def _get_bridge():
        return None

# Per-stream attribute names on the app object (the only 1/2 differences
# between the former process_loop and process2_loop)
_PROCESS_ATTRS = {
    1: dict(
        capture_queue="capture_queue",
        vars="stream1_vars",
        calibration_enabled="calibration1_enabled",
        apply_calibration="apply_led_calibration",
        ambi_mode="ambi_mode1",
        ddp_queue="ddp_queue",
        pixel_indices="exp_pixel_indices",
        online_mask="online_mask1",
        led_power="led_power_s1",
        thermal="thermal_frame_s1",
        preview_queue="preview_queue",
    ),
    2: dict(
        capture_queue="capture2_queue",
        vars="stream2_vars",
        calibration_enabled="calibration2_enabled",
        apply_calibration="apply_led_calibration2",
        ambi_mode="ambi_mode2",
        ddp_queue="ddp2_queue",
        pixel_indices="exp_pixel_indices2",
        online_mask="online_mask2",
        led_power="led_power_s2",
        thermal="thermal_frame_s2",
        preview_queue="preview2_queue",
    ),
}


def run_process_loop(app, stream: int):
    """Process frames for `stream` (1 or 2).

    Exact merge of GPUCaptureApp.process_loop / process2_loop:
    luma -> HDR state -> tone map -> gamma/custom gamma -> calibration LUT ->
    saturation -> brightness -> ambilight -> power limit -> overheat ->
    DDP mapping -> LED power / thermal publish -> preview queue.
    """
    a = _PROCESS_ATTRS[stream]
    last_hdr_state = None

    # Native bridge resolved ONCE for the thread (None = pure numpy path)
    pb = _get_bridge()

    while app.running:
        try:
            frame = getattr(app, a["capture_queue"]).get(timeout=1.0)
        except Empty:
            continue

        pipeline_start = time.perf_counter()

        tensor = frame

        # LUMA
        if pb is not None:
            app.avg_nits, app.peak_nits = pb.luma_stats(tensor)
        else:
            lum = (
                tensor[..., 0] * 0.2126 +
                tensor[..., 1] * 0.7152 +
                tensor[..., 2] * 0.0722
            )

            app.avg_nits = float(np.mean(lum) * 80.0)
            app.peak_nits = float(np.max(lum) * 80.0)

        with app.dll_lock:
            hdr_active = False
            if app.bridge:
                hdr_active = app.bridge.is_hdr()

        app.hdr_active = hdr_active

        # Update UI each frame for dynamic display of avg/peak nits
        # (cross-thread Tk calls can fail while the UI thread is busy -
        #  never let that kill the processing thread)
        # Qt mode: no Tk mainloop is pumping root.after - the Qt bridge
        # emits nameplateChanged instead (F2.1); skip the Tk path entirely
        # (an unpumped after-queue would grow without bound).
        if getattr(app, "preview_host", "tk") == "qt":
            last_hdr_state = hdr_active
        else:
            try:
                if hdr_active != last_hdr_state:
                    app.root.after(0, app.update_mode_highlight, hdr_active)
                    last_hdr_state = hdr_active
                else:
                    # If mode not changed, update only text label with current values
                    app.root.after(0, app.update_nits_labels)
            except Exception:
                pass

        p = getattr(app, a["vars"])

        if hdr_active:
            brightness = app._tkget(p["brightness_hdr"], 255) / 255.0
            gamma = app._tkget(p["gamma_hdr"], 1.0)
            gamma_enabled = app._tkget(p["gamma_hdr_en"], False)
            sat_enabled = app._tkget(p["sat_hdr_en"], False)
            sat_strength = app._tkget(p["sat_hdr"], 1.0)
        else:
            brightness = app._tkget(p["brightness_sdr"], 255) / 255.0
            gamma = app._tkget(p["gamma_sdr"], 1.0)
            gamma_enabled = app._tkget(p["gamma_sdr_en"], False)

            # Gamma mode unified for both streams - applied immediately to SDR and HDR
            gamma_mode = app._tkget(app.gamma_mode_sdr, "stream")

            sat_enabled = app._tkget(p["sat_sdr_en"], False)
            sat_strength = app._tkget(p["sat_sdr"], 1.0)

        # TONEMAP
        if hdr_active and app._tkget(app.tonemap_enabled, True):
            result = app.apply_phys_lin_tonemap(
                tensor,
                gamma,
                gamma_enabled,
                stream=stream
            )
            tensor_wled = result["wled"]
            tensor_wled = tensor_wled.astype(np.float32)

        else:
            tensor_wled = np.clip(tensor, 0.0, 1.0)

            # Apply gamma
            if gamma_mode == "custom":
                # Custom gamma applied immediately to both streams (S1 and S2)
                app.apply_custom_gamma_to_tensor(tensor_wled, stream=1)  # Apply for Stream 1
                app.apply_custom_gamma_to_tensor(tensor_wled, stream=2)  # Apply for Stream 2
                tensor_wled = app.apply_custom_gamma_to_tensor(tensor_wled, stream=stream)  # Return for current stream
            elif gamma_enabled and gamma_mode == "stream":
                # Stream gamma (standard) - applied to both streams immediately
                if pb is not None:
                    tensor_wled = pb.gamma_pow(tensor_wled, gamma)
                else:
                    tensor_wled = np.power(tensor_wled, 1.0 / gamma)

        # LUT
        if app._tkget(getattr(app, a["calibration_enabled"]), False):
            tensor_wled = getattr(app, a["apply_calibration"])(tensor_wled)

        # SATURATION
        if sat_enabled:
            tensor_wled = app.apply_saturation(tensor_wled, sat_strength)

        # BRIGHTNESS
        if pb is not None:
            tensor_wled = pb.mul_clip(tensor_wled, brightness)
        else:
            tensor_wled *= brightness
            tensor_wled = np.clip(tensor_wled, 0.0, 1.0)

        # AMBILIGHT
        mode = app._tkget(getattr(app, a["ambi_mode"]), "Matrix")
        if mode != "Matrix":
            if "3" in mode:
                tensor_wled = app.apply_ambilight(tensor_wled, 0.03)
            elif "6" in mode:
                tensor_wled = app.apply_ambilight(tensor_wled, 0.06)
            elif "9" in mode:
                tensor_wled = app.apply_ambilight(tensor_wled, 0.09)

        # POWER LIMIT (per stream, LED Settings → Power Limit)
        tensor_wled = app._apply_power_limit(tensor_wled, stream)

        # OVERHEAT PROTECTION (per stream, LED Settings → Overheat Protection)
        tensor_wled = app._apply_overheat_protection(tensor_wled, stream)

        # FINAL CONVERSION
        if pb is not None:
            tensor_u8 = pb.to_u8(tensor_wled)
        else:
            tensor_u8 = (tensor_wled * 255.0).astype(np.uint8)

        # DDP MAPPING
        idx = getattr(app, a["pixel_indices"])

        if idx is not None:
            flat = tensor_u8.reshape(-1, 3)

            if len(flat) > np.max(idx):
                if pb is not None:
                    out = pb.ddp_gather(flat, idx)
                else:
                    pixels = flat[idx][:, [2, 1, 0]]
                    out = pixels.ravel().tobytes()

                try:
                    getattr(app, a["ddp_queue"]).put_nowait(out)
                except Full:
                    pass

        # LED POWER CALCULATION (only ONLINE WLED modules)
        # NOTE: frames queued before a mapping/resolution rebuild may be
        # smaller than the pixel indices - a stale index must never crash
        # this thread (IndexError would kill the whole pipeline)
        _flat = tensor_wled.reshape(-1, 3) if idx is not None else None
        if (idx is not None and len(idx) > 0
                and len(_flat) > int(np.max(idx))):
            # (N_LEDS, 3) BGR 0.0-1.0 (внутренний порядок кадров:
            # канал 0 = Blue, 2 = Red; RGB-порядок только в отправляемых
            # байтах), full mapping order with the
            # per-module send mode applied (see _mode_adjusted_rgb):
            #   LIVE  - the live frame;
            #   PAUSE - the frozen last frame (the WLED shows it too);
            #   OFF   - IC consumption + the selected color on all crystals
            mapped_rgb_full = app._mode_adjusted_rgb(_flat[idx], stream)
            mask = getattr(app, a["online_mask"])
            if mask is not None:
                mapped_rgb = mapped_rgb_full[mask]
            else:
                mapped_rgb = mapped_rgb_full
            # Current / power are computed from the live
            # per-stream settings (self.led_settings_sN), see _compute_led_power
            setattr(app, a["led_power"], app._compute_led_power(mapped_rgb, stream))
            # Real per-device power (per-crystal brightness, pre-mask rows)
            app._update_dev_power(stream, mapped_rgb_full)

            # THERMAL MAP - publish latest per-LED brightness
            # (full mapping order; offline devices masked to 0)
            thermal_rgb = mapped_rgb_full
            if mask is not None:
                thermal_rgb = np.where(mask[:, None], thermal_rgb, 0.0)
            setattr(app, a["thermal"], thermal_rgb)
        else:
            # No WLED modules in this stream (or stale frame) - show 0
            # instead of the last fixed value
            setattr(app, a["led_power"], app._zero_led_power(stream))
            app._update_dev_power(stream, None)
            setattr(app, a["thermal"], None)

        # PREVIEW
        app.push_latest(getattr(app, a["preview_queue"]), tensor_u8)

        app.pipeline_delay_ms = (time.perf_counter() - pipeline_start) * 1000
