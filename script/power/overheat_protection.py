"""
Overheat Protection — per-zone brightness limiting
===================================================

Balances the LED matrix on a user-defined temperature limit using the
same physics as the "Temp Map" thermal model (thermal_model.py).

How it works
------------
1.  The LED matrix is split into ZONES (adaptive grid, ~1 zone per
    10 LEDs, capped at 16 per side).

2.  A STEADY-STATE thermal response matrix R is built:
        R[i, z] = temperature rise of zone i (°C)
                  when zone z dissipates its full-brightness heat.

    The steady state of the substrate is the solution of
            K_AL * ∇²T - C * (T - Tamb) = -q        [per m² of sheet]
    where
        K_AL  - aluminium thermal conductivity (W/m/K),
        C     - convection + radiation cooling coefficient (W/m²/K),
                taken from the live thermal model's own correlations
                (_calculate_convection / _calculate_radiation),
        q     - heat source (W/m²) from brightness_to_heat_power.

    This is the long-time limit of the exact same heat equation that the
    background simulation integrates, so the prediction "balances on the
    temperature" the Temp Map converges to.  The equation is linear in
    the source and is solved with one mirrored 2D FFT pair per zone
    source — the mirror (even) extension makes the edges ADIABATIC,
    matching the reflect (insulated) borders of the transient model, so
    heat does not "leak" across the plate edge into the opposite side as
    a plain periodic FFT solve would do.  The response matrix build is a
    few hundred ms, done once (cached).

    Because conduction couples every cell, R[i, z] for i != z captures
    the heat that the SURROUNDING zones dump into zone i (substrate
    diffusion) — exactly the requested "neighbor LED" effect.

3.  For each frame the controller computes per-zone brightness gains
        g_z ∈ [g_min, 1]  (g_min = minimum brightness, default 10 %)
    from a TEMPERATURE RAMP with two slider-configurable temperatures:

        T_z <  T_limit            ->  g_z = 1        (no dimming)
        T_limit <= T_z < T_floor  ->  g_z falls linearly  1 -> g_min
        T_z >=  T_floor           ->  g_z = g_min     (brightness floor)

    * T_z is the zone temperature read from the live Temp Map (or the
      steady-state prediction in the ambient fallback).
    * T_limit  — "dimming starts at" temperature (limit °C).
    * T_floor  — the temperature at which the zone brightness has
      reached the minimum allowed value (slider-configurable).

    With coarse zonation (Z <= cap) the ramp gains are refined by a
    convex optimization that also accounts for substrate heat diffusion:

        min  Σ w_z (g_z - g_tgt,z)²  +  μ Σ [max(0, T_z(g) - T_floor)]⁴
        s.t. T_z(g) = T_z_base + (R @ (g ⊙ p))_z

    (the penalty acts only ABOVE T_floor, so the gain never drops below
    g_min even if the zone keeps heating).  The problem is convex and is
    solved with projected gradient descent + backtracking (O(Z²) per
    iteration — kept for the coarse zone counts, Z <= ~1000).

    With FINE zonation (down to 1x1 LED, Z = W*H) the ramp is applied
    DIRECTLY per zone (O(Z), no response matrix, no Z² solve) — the zone
    count can grow with the whole LED matrix.

4.  The gains are SMOOTHED in the background worker thread
    (fast attack τ_down, slow release τ_up) and exposed as a
    per-LED-cell gain map the pipeline multiplies by — the per-frame
    cost is a single vectorized numpy multiply.

All hot data are numpy arrays; the response-matrix build and the
optimization run in a dedicated worker thread per stream (async —
never blocks the capture / DDP pipeline).
"""

import numpy as np

# Same aluminium conductivity as thermal_model.py (W/m/K)
K_AL = 205.0

# Optimizer
MAX_SOLVER_ITERS = 60      # projected gradient iterations
PENALTY_MU = 3.0           # weight of the "above limit" penalty
WEIGHT_CAP = 1e3           # cap for (p_max / p_z)^γ when p_z -> 0
EPS_W = 1e-12


# ============================================================
# ZONE GEOMETRY
# ============================================================

def zone_counts(w: int, h: int) -> tuple:
    """Number of zones along (w, h): ~1 zone per 10 LEDs, capped 16/side."""
    zw = max(1, min(16, int(round(w / 10.0))))
    zh = max(1, min(16, int(round(h / 10.0))))
    return zw, zh


def zone_counts_for(w: int, h: int, zone_size: int) -> tuple:
    """Number of zones for a requested zone block size (LEDs per zone).

    zone_size = 1  -> 1 zone per LED cell (1x1 pixel zonation, Z = w*h)
    zone_size = 10 -> the legacy ~10x10 LED blocks
    """
    s = max(1, int(round(float(zone_size))))
    zw = max(1, int(round(w / s)))
    zh = max(1, int(round(h / s)))
    return zw, zh


def zone_ids_grid(nx: int, ny: int, zw: int, zh: int) -> np.ndarray:
    """Zone id for every cell of a (ny, nx) grid (rows = y)."""
    if nx > 1:
        zx = np.minimum((np.arange(nx) * zw) // nx, zw - 1)
    else:
        zx = np.zeros(1, dtype=np.int64)
    if ny > 1:
        zy = np.minimum((np.arange(ny) * zh) // ny, zh - 1)
    else:
        zy = np.zeros(1, dtype=np.int64)
    return (zy[:, None] * zw + zx[None, :]).astype(np.int64)


def zone_ids_for_cells(gx: np.ndarray, gy: np.ndarray,
                       nx: int, ny: int, zw: int, zh: int) -> np.ndarray:
    """Zone id for arbitrary (gx, gy) cell coordinates (LED positions)."""
    ux = np.clip(gx / max(nx - 1, 1), 0.0, 1.0)
    uy = np.clip(gy / max(ny - 1, 1), 0.0, 1.0)
    zx = np.minimum((ux * zw).astype(np.int64), zw - 1)
    zy = np.minimum((uy * zh).astype(np.int64), zh - 1)
    return (zy * zw + zx).astype(np.int64)

# ============================================================
# STEADY-STATE SOLVER (2D FFT)
# ============================================================

def _denominator(nx: int, ny: int, dx: float, dy: float, cooling: float) -> np.ndarray:
    """FFT-domain denominator of K_AL*∇²T - C*T = -q, shape (ny, nx).

    ∇² ↔ -(kx² + ky²), so  T_hat = q_hat / (K_AL*(kx²+ky²) + C).
    """
    fx = np.fft.fftfreq(nx, d=dx)
    fy = np.fft.fftfreq(ny, d=dy)
    kx, ky = np.meshgrid(fx, fy)          # kx[i, j] = fx[j], ky[i, j] = fy[i]
    w2 = (2.0 * np.pi * kx) ** 2 + (2.0 * np.pi * ky) ** 2
    return K_AL * w2 + cooling


def _mirror_pad(q: np.ndarray) -> np.ndarray:
    """Even (mirror) extension of a (ny, nx) field to (2ny, 2nx).

    Solving the PERIODIC problem on the mirrored field is exactly the
    NEUMANN (adiabatic edge) problem on the original one: the mirrored
    sources cancel every flux leaving an edge, so the result restricted
    to the original quadrant has zero normal gradient at all borders —
    the same insulated-edge behaviour as the reflect borders used by the
    transient Gaussian diffusion step.
    """
    qp = np.concatenate([q, q[:, ::-1]], axis=1)
    return np.concatenate([qp, qp[::-1, :]], axis=0)


def solve_steady(q: np.ndarray, denominator: np.ndarray) -> np.ndarray:
    """Temperature rise (K) above ambient for a heat source q [W/m²]
    with PERIODIC edges (kept as a public building block)."""
    q_hat = np.fft.fft2(q)
    return np.real(np.fft.ifft2(q_hat / denominator))


def solve_steady_neumann(q: np.ndarray, cooling: float, dx: float,
                         dy: float) -> np.ndarray:
    """Temperature rise (K) of K_AL*∇²T - C*T = -q with ADIABATIC edges,
    consistent with the transient model. One mirrored FFT pair."""
    ny, nx = q.shape
    den = _denominator(2 * nx, 2 * ny, dx, dy, cooling)
    return solve_steady(_mirror_pad(np.asarray(q, dtype=np.float64)),
                        den)[:ny, :nx]


def zone_average_temperatures(t_field: np.ndarray,
                              fine_zone: np.ndarray,
                              zone_cell_counts: np.ndarray) -> np.ndarray:
    """Mean temperature of each zone for a full-grid field (ny, nx)."""
    n_zones = zone_cell_counts.shape[0]
    sums = np.bincount(fine_zone.ravel(),
                       weights=np.asarray(t_field, dtype=np.float64).ravel(),
                       minlength=n_zones)
    return np.where(zone_cell_counts > 0,
                    sums / np.maximum(zone_cell_counts, 1), 0.0)


# ============================================================
# STATE FINGERPRINT (cache invalidation)
# ============================================================

def make_fingerprint(model, w: int, h: int, zw: int, zh: int,
                     cooling: float, st: dict, heat_full: np.ndarray) -> tuple:
    """Anything that changes the cached response matrix invalidates it."""
    led_idx_sum = int(np.asarray(model.led_cell_indices, dtype=np.int64).sum())
    return (
        id(model),
        int(model.nx), int(model.ny), int(model.led_count),
        round(float(model.dx), 9), round(float(model.dy), 9),
        led_idx_sum,
        round(float(model.cfg.ambient_temperature_c), 2),
        round(float(model.cfg.density_x), 3),
        round(float(model.cfg.density_y), 3),
        int(w), int(h), int(zw), int(zh),
        round(float(cooling), 4),
        # crystal currents / efficiencies change the per-LED heat
        round(float(st["r_ma"]), 3),
        round(float(st["g_ma"]), 3),
        round(float(st["b_ma"]), 3),
        round(float(st["eff_r_pct"]), 3),
        round(float(st["eff_g_pct"]), 3),
        round(float(st["eff_b_pct"]), 3),
        float(np.sum(heat_full)),
    )


# ============================================================
# RESPONSE MATRIX
# ============================================================

def build_response_matrix(model, zw: int, zh: int,
                          led_zone_ids: np.ndarray,
                          heat_full: np.ndarray,
                          fine_zone: np.ndarray,
                          zone_cell_counts: np.ndarray,
                          cooling: float) -> np.ndarray:
    """R[i, z]: temperature rise of zone i (K) per 1 W dissipated by zone z
    (all channels at 1.0, so the response is brightness-independent).

    Built with one FFT pair per zone source — fast (sub-second for
    typical matrix sizes) and exact for the linear steady-state problem.
    """
    nx, ny = int(model.nx), int(model.ny)
    n_zones = zw * zh
    led_idx = np.asarray(model.led_cell_indices, dtype=np.int64).ravel()
    n_cells = nx * ny
    cell_area = float(model.cell_area)

    # Adiabatic-edge solve: periodic FFT on the mirrored (2nx x 2ny)
    # grid — same insulated borders as the transient model
    # (solve_steady_neumann). The denominator is precomputed once.
    den = _denominator(2 * nx, 2 * ny, float(model.dx), float(model.dy),
                       cooling)

    R = np.zeros((n_zones, n_zones), dtype=np.float64)
    for z in range(n_zones):
        sel = led_zone_ids == z
        if not np.any(sel):
            continue                       # empty zone (cannot happen, safe)
        # Put the zone's full-brightness power (W) into the LED cells
        power_map = np.zeros(n_cells, dtype=np.float64)
        np.add.at(power_map, led_idx[sel], heat_full[sel])
        q = (power_map / cell_area).reshape(ny, nx)
        t_field = solve_steady(_mirror_pad(q), den)[:ny, :nx]
        # Normalize to PER-WATT response: R[i, z] = dT_zone_i per 1 W in zone z
        q_z = float(np.sum(heat_full[sel]))
        if q_z <= 1e-12:
            continue
        R[:, z] = (zone_average_temperatures(t_field, fine_zone, zone_cell_counts)
                   / q_z)
    return R


# ============================================================
# GAIN RAMP + OPTIMIZER
# ============================================================

def ramp_target_gains(t_act: np.ndarray, t_limit: float, t_floor: float,
                      g_min: float) -> np.ndarray:
    """Per-zone target gains from the temperature ramp (O(Z), no R).

        T < T_limit           -> 1.0
        T_limit..T_floor      -> 1.0 .. g_min (linear)
        T >= T_floor          -> g_min

    Used for the fine zonation (1x1-capable) where there is no response
    matrix: the zone temperature is taken straight from the live map.
    """
    g_min = min(max(float(g_min), 0.0), 1.0)
    span = max(float(t_floor) - float(t_limit), 1e-6)
    r = np.clip((np.asarray(t_act, dtype=np.float64) - float(t_limit)) / span,
                0.0, 1.0)
    return 1.0 - r * (1.0 - g_min)


def solve_zone_gains(R: np.ndarray, p_zone: np.ndarray,
                     t_limit: float, t_ambient,
                     g_min: float, focus_gamma: float = 2.0,
                     t_floor: float = None):
    """Solve the per-zone brightness gains.

    Dimming law (temperature ramp):

        T_z <  T_limit            -> g = 1     (full brightness)
        T_limit <= T_z < T_floor  -> g falls linearly from 1 to g_min
        T_z >=  T_floor           -> g = g_min (minimum allowed brightness)

    where T_z is the zone temperature at the CURRENT gains (g = 1):

    ``t_ambient`` is the BASELINE zone temperature and may be either

      * a float — the uniform ambient temperature (the zone temperature
        is the STEADY-STATE prediction ``T_z = Tamb + (R @ p)_z``); or
      * a (Z,) array — the BASELINE temperature of each zone measured in
        the live Temp Map (the controller then predicts
        ``T_z(g) = T_z_map + (R @ ((g - 1) * p))_z`` and dims ONLY the
        zones that are actually hot on the map — at room temperature
        nothing is dimmed, even if the steady-state prediction is high).

    ``t_floor`` is the temperature at which the brightness has reached
    the minimum allowed value (the end of the ramp).  Default (None)
    keeps the legacy behaviour: any zone above the limit is dimmed
    straight to the floor.

    The convex problem

        min  Σ w_z (g_z - g_tgt,z)²  +  μ Σ [max(0, T_z(g) - T_floor)]⁴

    is solved with projected gradient descent + backtracking (O(Z²) per
    iteration — call this only for the coarse zone counts).

    Returns (gains, max_temp_after_dimming):
        gains   - (Z,) clipped to [g_min, 1]
        max_temp- max zone temperature after the dimming (°C)
    """
    n_zones = R.shape[0]
    g = np.ones(n_zones, dtype=np.float64)
    if np.ndim(t_ambient) == 0:
        t_base = np.full(n_zones, float(t_ambient), dtype=np.float64)
    else:
        t_base = np.asarray(t_ambient, dtype=np.float64).ravel()
    p = np.maximum(np.asarray(p_zone, dtype=np.float64).ravel(), 0.0)
    if p.size != n_zones or t_base.size != n_zones:
        return g, float(np.max(t_base)) if t_base.size else 0.0
    t_limit = max(float(t_limit), float(np.min(t_base)) + 1.0)
    g_min = min(max(float(g_min), 0.01), 0.999)
    gamma = min(max(float(focus_gamma), 1.0), 6.0)
    if t_floor is None:
        t_floor = t_limit          # legacy: dim straight to the floor
    t_floor = max(float(t_floor), t_limit + 0.5)

    p_max = float(np.max(p))
    if p_max <= 1e-9:
        return g, float(np.max(t_base))

    # Zone temperature at g = 1 (live map temperature or steady state)
    t_now = t_base + R @ p
    if float(np.max(t_now - t_limit)) <= 0.05:
        # Everything already under the limit — no dimming at all
        return g, float(np.max(t_now))

    # Target gains from the temperature ramp
    r = np.clip((t_now - t_limit) / (t_floor - t_limit), 0.0, 1.0)
    g_tgt = 1.0 - r * (1.0 - g_min)

    if np.all(g_tgt <= g_min + 1e-9):
        # Every dimmed zone is already at the brightness floor — the
        # penalty cannot push the gains lower than g_min anyway.
        g = np.full(n_zones, g_min, dtype=np.float64)
        return g, float(np.max(t_base + R @ (g * p)))

    # Cost weights: dimming a high-power zone is "cheap" (the dip is
    # concentrated there); a cold low-power zone is "expensive".
    ratio = p_max / np.maximum(p, 1e-9)
    w = np.minimum(ratio ** gamma, WEIGHT_CAP)
    w = w / max(float(np.mean(w)), EPS_W)

    mu = PENALTY_MU

    def _objective(gains):
        t = t_base + R @ (gains * p)
        over = np.clip(t - t_floor, 0.0, None)
        base = float(np.sum(w * (gains - g_tgt) ** 2))
        pen = mu * float(np.sum(over ** 4))
        grad = (2.0 * w * (gains - g_tgt)
                + 4.0 * mu * (R.T @ (over ** 3)) * p)
        return base + pen, grad

    j, _ = _objective(g)
    L = (2.0 * float(np.max(w))
         + 4.0 * mu * float(np.max(np.abs(R.T @ p))) + 1e-6)
    alpha = min(1.0, 2.0 / L)

    for _ in range(MAX_SOLVER_ITERS):
        j, grad = _objective(g)
        g_norm2 = float(np.dot(grad, grad))
        if g_norm2 <= 1e-14:
            break
        # Backtracking line search
        taken = False
        a = alpha
        for _ in range(10):
            cand = np.clip(g - a * grad, g_min, 1.0)
            j_cand, _ = _objective(cand)
            if j_cand < j - 1e-12:
                g = cand
                taken = True
                alpha = min(2.0, a * 1.5)
                break
            a *= 0.5
        if not taken:
            break
        if j < 1e-9:
            break

    g = np.clip(g, g_min, 1.0)
    t = t_base + R @ (g * p)
    return g, float(np.max(t))


# ============================================================
# SMOOTH GAIN SMOOTHER (fast attack / slow release, per-zone)
# ============================================================

class GainSmoother:
    """Smoothly approaches target gains.

    * dimming (target < current)  -> fast attack  tau_down  (reacts fast)
    * brightening (target > current) -> slow release tau_up  (no pumping)

    Per-zone: zones that need more reduction react faster. This is the
    "плавная регулировка яркости" requested, without flicker.
    """

    def __init__(self, tau_down: float = 0.4, tau_up: float = 3.0):
        self.tau_down = max(float(tau_down), 1e-3)
        self.tau_up = max(float(tau_up), 1e-3)
        self.g = None            # current smoothed gains (Z,)
        self._last_ts = None

    def reset(self, n_zones: int, value: float = 1.0):
        self.g = np.full(n_zones, float(value), dtype=np.float64)
        self._last_ts = None

    def update(self, target: np.ndarray, now: float) -> np.ndarray:
        target = np.asarray(target, dtype=np.float64).ravel()
        n = target.shape[0]
        if self.g is None or self.g.shape[0] != n:
            self.g = target.copy()
            self._last_ts = now
            return self.g

        if self._last_ts is None:
            dt = 0.0
        else:
            dt = max(0.0, now - self._last_ts)
        self._last_ts = now

        if dt <= 0.0:
            return self.g

        # Per-zone time constant: dim fast, brighten slow
        tau = np.where(target < self.g, self.tau_down, self.tau_up)
        alpha = 1.0 - np.exp(-dt / tau)
        self.g = self.g + alpha * (target - self.g)
        # Snap when very close (avoids endless tiny drift)
        close = np.abs(self.g - target) < 5e-4
        self.g[close] = target[close]
        return self.g

    @property
    def value(self):
        return self.g
