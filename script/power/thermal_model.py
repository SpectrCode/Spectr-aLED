"""
LED Matrix Thermal Model
------------------------
Background heat simulation for the "Temp Map" window.

Heat source:
    Per-LED heat power (W) = electrical power of the crystals scaled by
    the current brightness, minus the share that leaves as light (КПД):

        heat = V * [  bR * I_R_max * (1 - eff_R)
                   + bG * I_G_max * (1 - eff_G)
                   + bB * I_B_max * (1 - eff_B)
                   + I_MCU ]

    I_MCU (st["mcu_ma"], LED driver IC quiescent current PER LED) is
    added to every LED and fully converted to heat - the same semantics
    as the power readout (power_manager.PowerCalculator), so the Temp
    Map and the A/W counters describe the same panel. V is the live
    supply voltage st["led_voltage"]. When an `online` mask is passed
    to brightness_to_heat_power, OFFLINE WLED modules draw nothing at
    all - no crystal current and no driver IC idle current - so they
    do not heat the panel.

    update(mcu_ma=...) can still add an EXTRA matrix-wide point source
    (e.g. a separate controller box at cfg.mcu_x/y); the live loop does
    not use it.

    PSU / wire losses (loss_pct, ~5%) are intentionally NOT included
    (per specification).

Cooling:
    - natural convection (horizontal / vertical plate, Correl. Nusselt)
    - thermal radiation (Stefan-Boltzmann, linearized)
    - heat accumulation in the aluminium substrate
    - heat diffusion through the substrate (Gaussian step, exact form
      sigma = sqrt(2 * alpha * dt), implemented with numpy only - no scipy)

The model keeps its temperature state between updates, so heat
accumulates over time and cools back to ambient when the LED load drops.
"""

from dataclasses import dataclass

import numpy as np

# ============================================================
# PHYSICAL CONSTANTS
# ============================================================

SIGMA = 5.670374419e-8       # Stefan-Boltzmann, W/(m2*K4)
G = 9.81                     # gravity, m/s2
RHO_AL = 2700.0              # aluminium density, kg/m3
CP_AL = 900.0                # aluminium specific heat, J/(kg*K)
K_AL = 205.0                 # aluminium thermal conductivity, W/(m*K)

LED_SUPPLY_VOLTAGE = 5.0     # V, matches main.py (_compute_led_power)


# ============================================================
# CONFIG
# ============================================================

@dataclass
class ThermalConfig:

    # MATRIX (LED grid, cells after mapping)
    leds_x: int = 120
    leds_y: int = 68

    # LED density, LEDs per meter (from the LED Settings window)
    density_x: float = 100.0
    density_y: float = 100.0

    # If not None, these override dimensions calculated from LED density
    width_m: float | None = None
    height_m: float | None = None

    # THERMAL GRID (matrix aspect ratio preserved, longest side capped)
    thermal_max_size: int = 600

    # ALUMINIUM SUBSTRATE
    thickness_m: float = 0.001

    # ENVIRONMENT
    ambient_temperature_c: float = 25.0

    # ORIENTATION (vertical only)
    orientation: str = "vertical"

    # COOLING
    # Доля каждой стороны в % от полностью открытой стороны:
    # front = лицевая (открытая) сторона, back = задняя сторона
    convection_front_pct: float = 100.0
    convection_back_pct: float = 100.0
    radiation_front_pct: float = 100.0
    radiation_back_pct: float = 100.0

    # MCU / controller physical position
    # 0.0 ... 1.0 across the matrix
    mcu_x: float = 0.0
    mcu_y: float = 0.0

    # SURFACE
    emissivity: float = 0.2

    # Radiation environment temperature (room / walls / ceiling),
    # may differ from the air temperature
    radiation_surrounding_temperature_c: float = 25.0

    # CALIBRATION multipliers (start at 1.0, tune on a real panel)
    convection_multiplier: float = 1.0
    radiation_multiplier: float = 1.0

    # NUMERICS
    # Maximum simulation timestep (s)
    max_dt: float = 1.0 / 30.0

    initial_temperature_c: float | None = None


# ============================================================
# NUMPY-ONLY GAUSSIAN (separable, no scipy)
# ============================================================

def _gaussian_kernel(sigma: float) -> np.ndarray:
    """1D normalized Gaussian kernel with odd length covering ~3 sigma."""
    if sigma < 1e-6:
        return np.array([1.0])
    r = int(np.ceil(3.0 * sigma))
    if r < 1:
        r = 1
    x = np.arange(-r, r + 1, dtype=np.float64)
    k = np.exp(-(x * x) / (2.0 * sigma * sigma))
    k /= k.sum()
    return k


def _convolve_axis(arr: np.ndarray, kernel: np.ndarray, axis: int) -> np.ndarray:
    """Separable 1D convolution along one axis with 'reflect' borders."""
    k = kernel.shape[0]
    pad = k // 2
    if pad == 0:
        return arr * float(kernel[0])
    padded = np.pad(
        arr,
        [(pad, pad) if a == axis else (0, 0) for a in range(arr.ndim)],
        mode="reflect",
    )
    n = arr.shape[axis]
    out = np.zeros_like(arr)
    for i in range(k):
        sl = [slice(None)] * arr.ndim
        sl[axis] = slice(i, i + n)
        out += padded[tuple(sl)] * float(kernel[i])
    return out


def gaussian_filter2d(arr: np.ndarray, sigma_x: float, sigma_y: float) -> np.ndarray:
    """2D Gaussian smoothing (numpy only) with reflect borders."""
    out = arr
    if sigma_y >= 0.15:
        out = _convolve_axis(out, _gaussian_kernel(sigma_y), axis=0)
    if sigma_x >= 0.15:
        out = _convolve_axis(out, _gaussian_kernel(sigma_x), axis=1)
    return out


# ============================================================
# THERMAL MODEL
# ============================================================

class LEDThermalModel:

    def __init__(self, config: ThermalConfig):
        self.cfg = config

        if self.cfg.orientation != "vertical":
            raise ValueError(
                "This thermal model supports vertical orientation only."
            )

        # PHYSICAL DIMENSIONS (m)
        if config.width_m is not None:
            self.width_m = float(config.width_m)
        else:
            self.width_m = max(config.leds_x / max(config.density_x, 1.0), 0.01)

        if config.height_m is not None:
            self.height_m = float(config.height_m)
        else:
            self.height_m = max(config.leds_y / max(config.density_y, 1.0), 0.01)

        # THERMAL GRID (aspect ratio preserved, max 600 px)
        base = float(config.thermal_max_size) / float(
            max(config.leds_x, config.leds_y, 1)
        )
        self.nx = max(2, int(round(config.leds_x * base)))
        self.ny = max(2, int(round(config.leds_y * base)))

        self.dx = self.width_m / self.nx
        self.dy = self.height_m / self.ny
        self.cell_area = self.dx * self.dy

        # Thermal diffusivity, m2/s
        self.alpha = K_AL / (RHO_AL * CP_AL)

        # TEMPERATURE STATE (kept between updates - heat accumulates)
        initial_t = (
            config.initial_temperature_c
            if config.initial_temperature_c is not None
            else config.ambient_temperature_c
        )
        self.temperature_c = np.full(
            (self.ny, self.nx), float(initial_t), dtype=np.float32
        )

        # LED -> THERMAL GRID MAP (positions after mapping)
        self._create_led_mapping()

    # ========================================================
    # PROPERTIES / STATS
    # ========================================================

    @property
    def led_count(self) -> int:
        return int(self.led_cell_indices.size)

    @property
    def area_m2(self) -> float:
        return self.width_m * self.height_m

    @property
    def sheet_mass_kg(self) -> float:
        return self.width_m * self.height_m * self.cfg.thickness_m * RHO_AL

    @property
    def heat_capacity_per_area(self) -> float:
        """Thermal mass per square meter of substrate, J/(m2*K).

        A property so a live substrate-thickness change (LED Settings)
        is picked up without rebuilding the model.
        """
        return RHO_AL * CP_AL * self.cfg.thickness_m

    # ========================================================
    # LED MAPPING
    # ========================================================

    def _create_led_mapping(self):
        """Default mapping: LED (r, c) sits at its matrix position on the
        thermal grid (gy * nx + gx) — the same index space as
        set_led_positions(). Using LED storage indices here would collapse
        the whole panel's heat into the first (leds_y * leds_x / nx) grid
        rows whenever no WLED mapping is applied."""
        gx = (((np.arange(self.cfg.leds_x, dtype=np.int64) + 0.5) * self.nx)
              // self.cfg.leds_x)
        gy = (((np.arange(self.cfg.leds_y, dtype=np.int64) + 0.5) * self.ny)
              // self.cfg.leds_y)
        self.led_cell_indices = (
            (gy[:, None] * self.nx + gx[None, :]).ravel().astype(np.int64)
        )

    def set_led_positions(self, rows: np.ndarray, cols: np.ndarray):
        """
        Set explicit LED positions after mapping.

        rows / cols : 1D arrays, same length - LED cell coordinates
                      (0..leds_y-1, 0..leds_x-1) in WLED mapping order.
        """
        rows = np.asarray(rows, dtype=np.int32).ravel()
        cols = np.asarray(cols, dtype=np.int32).ravel()
        if rows.shape != cols.shape:
            raise ValueError("rows and cols must have the same length")
        if rows.size == 0:
            self._create_led_mapping()
            return

        rows = np.clip(rows, 0, self.cfg.leds_y - 1)
        cols = np.clip(cols, 0, self.cfg.leds_x - 1)

        px = (cols + 0.5) / self.cfg.leds_x * self.width_m
        py = (rows + 0.5) / self.cfg.leds_y * self.height_m

        gx = np.clip((px / self.width_m * self.nx).astype(np.int32), 0, self.nx - 1)
        gy = np.clip((py / self.height_m * self.ny).astype(np.int32), 0, self.ny - 1)

        self.led_cell_indices = (
            gy.astype(np.int64) * self.nx + gx.astype(np.int64)
        )

    # ========================================================
    # BRIGHTNESS -> HEAT POWER (W per LED)
    # ========================================================

    def brightness_to_heat_power(
        self,
        rgb: np.ndarray,
        st: dict,
        online: np.ndarray | None = None,
    ) -> np.ndarray:
        """
        Per-LED heat power in watts.

        rgb : (N, 3) float array 0.0-1.0 (B, G, R brightness — internal
              frame order: channel 0 = Blue, 1 = Green, 2 = Red)
              in the same order as the LED positions (after mapping).
        st  : live LED settings dict (r_ma, g_ma, b_ma, mcu_ma,
              led_voltage, eff_r_pct, eff_g_pct, eff_b_pct) from the
              Settings window.
        online : optional (N,) bool mask of the WLED modules currently
              shown as Online (app.online_mask1/2, same row order as
              rgb). Where False the module is OFFLINE - it draws no
              crystal current and no driver IC idle current, so it
              contributes no heat. None (no mask available) keeps the
              previous behaviour: every LED is treated as powered.

        heat = V * ( bR*I_R*(1-eff_R) + bG*I_G*(1-eff_G)
                   + bB*I_B*(1-eff_B) + I_MCU ) * online
        where bR/bG/bB are the RED/GREEN/BLUE channel brightnesses
        (channel 2 / 1 / 0 of the BGR rows) and I_MCU = st["mcu_ma"] is
        the LED driver IC quiescent current PER LED (same semantics as
        the power readout in power_manager.PowerCalculator), fully
        converted to heat. V = st["led_voltage"] (live supply voltage,
        same source as the power limit / power readout).
        PSU/wire losses are NOT included (per specification).
        An extra matrix-wide controller point source can still be added
        in update() (mcu_ma parameter) - the live loop does not use it.
        """
        rgb = np.asarray(rgb, dtype=np.float32).reshape(-1, 3)

        v = max(1.0, float(st["led_voltage"]))
        # BGR frame order: channel 0 = Blue, 2 = Red (the flip to RGB
        # happens only when the bytes are sent to the WLED).
        heat = (
            rgb[:, 0] * float(st["b_ma"]) *
            (1.0 - float(st["eff_b_pct"]) / 100.0)
            + rgb[:, 1] * float(st["g_ma"]) *
            (1.0 - float(st["eff_g_pct"]) / 100.0)
            + rgb[:, 2] * float(st["r_ma"]) *
            (1.0 - float(st["eff_r_pct"]) / 100.0)
            # LED driver IC quiescent current per LED - the controller's
            # electrical power all ends up as heat (no light credit).
            + float(st["mcu_ma"])
        ) * v / 1000.0  # mA -> A

        if online is not None:
            # Offline WLED modules are unpowered: their driver IC draws no
            # idle current either, so the whole LED contributes zero heat.
            mask = np.asarray(online, dtype=bool).reshape(-1)
            if mask.size != rgb.shape[0]:
                # Mapping / mask rebuild race - never guess, keep the heat.
                return heat.astype(np.float32)
            heat = np.where(mask, heat, 0.0)
        return heat.astype(np.float32)

    # ========================================================
    # NATURAL CONVECTION
    # ========================================================

    @staticmethod
    def _air_properties(Tf_c):
        """
        Air properties at film temperature.

        Tf = (Ts + T_ambient) / 2

        Returns:
            rho  : kg/m3
            cp   : J/(kg*K)
            nu   : m2/s
            k    : W/(m*K)
            Pr   : dimensionless
            beta : 1/K
        """

        T = np.asarray(Tf_c, dtype=np.float64) + 273.15

        # Density, ideal gas at 1 atm
        rho = 101325.0 / (287.058 * T)

        # Dynamic viscosity, Sutherland
        mu = (
            1.458e-6
            * T ** 1.5
            / (T + 110.4)
        )

        # Kinematic viscosity
        nu = mu / rho

        # Thermal conductivity
        k = 0.0241 * (T / 273.15) ** 0.90

        # Specific heat
        cp = 1006.0 + 0.1 * (T - 300.0)

        # Prandtl
        Pr = np.clip(
            cp * mu / k,
            0.68,
            0.73
        )

        # Volumetric expansion coefficient
        beta = 1.0 / T

        return (
            rho,
            cp,
            nu,
            k,
            Pr,
            beta
        )

    @staticmethod
    def _vertical_nusselt(
        ra: float,
        pr: float
    ) -> float:
        """
        Average natural-convection Nusselt number
        for a vertical plate.

        Churchill-Chu correlation.
        """

        ra = max(float(ra), 1e-12)
        pr = float(pr)

        denominator = (
            1.0
            + (0.492 / pr) ** (9.0 / 16.0)
        ) ** (8.0 / 27.0)

        nu = (
            0.825
            +
            0.387
            * ra ** (1.0 / 6.0)
            / denominator
        ) ** 2

        return float(nu)

    def _calculate_convection(
        self,
        temperature_c: np.ndarray
    ):
        """
        Natural convection from a vertical aluminum plate.

        The plate is vertical:
            bottom -> top

        The correlation determines an average h for the plate.
        Local heat flux is then calculated from the local surface
        temperature.

        Returns:
            q_conv : W/m2
            None   : kept for API compatibility.
        """

        if self.cfg.orientation != "vertical":
            raise RuntimeError(
                "This model is configured for vertical orientation only."
            )

        ambient = float(
            self.cfg.ambient_temperature_c
        )

        Ts = np.asarray(
            temperature_c,
            dtype=np.float64
        )

        # ========================================================
        # MEAN SURFACE TEMPERATURE
        # ========================================================

        mean_ts = float(
            np.mean(Ts)
        )

        mean_delta_t = max(
            mean_ts - ambient,
            0.01
        )

        # ========================================================
        # FILM TEMPERATURE
        # ========================================================

        film_temperature = 0.5 * (
            mean_ts + ambient
        )

        (
            rho,
            cp,
            nu_air,
            k_air,
            Pr,
            beta
        ) = self._air_properties(
            film_temperature
        )

        # ========================================================
        # CHARACTERISTIC LENGTH
        # ========================================================
        #
        # For a vertical plate the characteristic length
        # is the plate height.
        #

        L = max(
            self.height_m,
            1e-6
        )

        # ========================================================
        # RAYLEIGH NUMBER
        # ========================================================

        Ra = (
            G
            * beta
            * mean_delta_t
            * L ** 3
            / (nu_air * nu_air)
            * Pr
        )

        Ra = max(
            float(Ra),
            1e-12
        )

        # ========================================================
        # NUSSELT
        # ========================================================

        Nu = self._vertical_nusselt(
            Ra,
            Pr
        )

        # ========================================================
        # HEAT TRANSFER COEFFICIENT
        # ========================================================

        h_open = (
            Nu
            * k_air
            / L
        )

        # Tiny guard against numerical collapse only.
        h_open = max(
            h_open,
            1e-6
        )

        # ========================================================
        # LOCAL TEMPERATURE DIFFERENCE
        # ========================================================

        delta_local = np.maximum(
            Ts - ambient,
            0.0
        )

        # ========================================================
        # SIDES
        # ========================================================

        # Fully exposed side
        q_open = (
            h_open
            * delta_local
        )

        # Per-side share of a fully exposed side (user-set, %)
        front_pct = min(
            100.0,
            max(
                0.0,
                float(self.cfg.convection_front_pct)
            )
        )

        back_pct = min(
            100.0,
            max(
                0.0,
                float(self.cfg.convection_back_pct)
            )
        )

        q_conv = (
            q_open
            * (
                front_pct
                + back_pct
            )
            / 100.0
        )

        # Calibration (tune on a real panel, keep 1.0 by default)
        q_conv *= self.cfg.convection_multiplier

        return (
            q_conv.astype(np.float32),
            None
        )


    # ========================================================
    # RADIATION
    # ========================================================

    def _calculate_radiation(self, temperature_c: np.ndarray):
        """
        Thermal radiation from the vertical aluminum plate.
        """

        surrounding_c = float(
            self.cfg.radiation_surrounding_temperature_c
        )

        surrounding_k = (
            surrounding_c + 273.15
        )

        surface_k = (
            np.asarray(
                temperature_c,
                dtype=np.float64
            )
            + 273.15
        )

        h_rad = (
            self.cfg.emissivity
            * SIGMA
            * (
                surface_k +
                surrounding_k
            )
            * (
                surface_k ** 2 +
                surrounding_k ** 2
            )
        )

        delta_t = (
            np.asarray(
                temperature_c,
                dtype=np.float64
            )
            - surrounding_c
        )

        # Fully exposed aluminum side
        q_open = (
            h_rad *
            delta_t
        )

        # Per-side share of a fully exposed side (user-set, %)
        front_pct = min(
            100.0,
            max(
                0.0,
                float(self.cfg.radiation_front_pct)
            )
        )

        back_pct = min(
            100.0,
            max(
                0.0,
                float(self.cfg.radiation_back_pct)
            )
        )

        q_rad = (
            q_open
            * (
                front_pct
                + back_pct
            )
            / 100.0
        )

        # Calibration (tune on a real panel, keep 1.0 by default)
        q_rad *= self.cfg.radiation_multiplier

        return q_rad.astype(np.float32)

    # ========================================================
    # THERMAL DIFFUSION (numpy-only Gaussian step)
    # ========================================================

    def _diffuse(self, temperature_c, dt):
        # Gaussian approximation of 2D thermal diffusion: sigma = sqrt(2 * alpha * dt)
        sigma_m = np.sqrt(2.0 * self.alpha * dt)
        sigma_x = sigma_m / self.dx
        sigma_y = sigma_m / self.dy
        return gaussian_filter2d(
            temperature_c, sigma_x, sigma_y
        ).astype(np.float32)

    # ========================================================
    # SIMULATION STEP
    # ========================================================

    def update(
        self,
        heat_power_w: np.ndarray | None,
        dt: float,
        mcu_ma: float = 0.0,
    ):
        """
        Advance the simulation by dt seconds.

        heat_power_w : (N,) W per LED (same order as the LED positions),
                       already including the per-LED driver IC draw from
                       brightness_to_heat_power - or None / empty -> no
                       LED heat (pure cooling).
        mcu_ma       : EXTRA matrix-wide controller current in mA, added
                       ONCE as a point source at (cfg.mcu_x, cfg.mcu_y)
                       (e.g. a separate controller box). The live loop
                       does not use it - per-LED IC heat is part of
                       heat_power_w.
        """
        if dt <= 0.0:
            return self.temperature_c
        dt = min(dt, self.cfg.max_dt)

        # ELECTRICAL HEAT SOURCE
        n_cells = self.nx * self.ny
        if heat_power_w is None or len(heat_power_w) == 0:
            power_map = np.zeros(n_cells, dtype=np.float32)
        else:
            heat = np.clip(
                np.asarray(heat_power_w, dtype=np.float32).ravel(), 0.0, None
            )
            if heat.shape[0] != self.led_cell_indices.shape[0]:
                # Mismatch (mapping changed) -> treat as no load this step
                power_map = np.zeros(n_cells, dtype=np.float32)
            else:
                power_map = np.bincount(
                    self.led_cell_indices, weights=heat, minlength=n_cells
                ).astype(np.float32)

        # MCU/controller heat is global for the whole matrix,
        # not per LED (added once, on a single corner cell near
        # the controller input zone).
        mcu_power_w = (
            float(mcu_ma) *
            LED_SUPPLY_VOLTAGE /
            1000.0
        )

        if mcu_power_w > 0.0:

            mcu_x = np.clip(
                float(self.cfg.mcu_x),
                0.0,
                1.0
            )

            mcu_y = np.clip(
                float(self.cfg.mcu_y),
                0.0,
                1.0
            )

            gx = int(
                round(
                    mcu_x *
                    (self.nx - 1)
                )
            )

            gy = int(
                round(
                    mcu_y *
                    (self.ny - 1)
                )
            )

            mcu_cell = (
                gy * self.nx +
                gx
            )

            power_map[mcu_cell] += (
                mcu_power_w
            )

        q_source = (power_map / self.cell_area).reshape(self.ny, self.nx)

        # COOLING
        q_conv, _ = self._calculate_convection(self.temperature_c)
        q_rad = self._calculate_radiation(self.temperature_c)

        q_net = q_source - q_conv - q_rad

        # TEMPERATURE CHANGE + DIFFUSION
        dT = q_net * dt / self.heat_capacity_per_area
        self.temperature_c += dT
        self.temperature_c = self._diffuse(self.temperature_c, dt)

        # Safety: if numerics blew up, return to ambient
        if not np.all(np.isfinite(self.temperature_c)):
            self.reset()
        return self.temperature_c

    # ========================================================
    # RESET
    # ========================================================

    def reset(self, temperature_c: float | None = None):
        if temperature_c is None:
            temperature_c = self.cfg.ambient_temperature_c
        self.temperature_c.fill(float(temperature_c))

    # ========================================================
    # STATISTICS
    # ========================================================

    def statistics(self):
        t = self.temperature_c
        return {
            "min_c": float(np.min(t)),
            "max_c": float(np.max(t)),
            "mean_c": float(np.mean(t)),
            "sheet_area_m2": self.area_m2,
            "sheet_mass_kg": self.sheet_mass_kg,
        }


# ============================================================
# COLORMAP (inferno-like, numpy only)
# ============================================================

_INFERNO_STOPS = np.array([
    [0.00,   0,   0,   4],
    [0.13,  40,  11,  84],
    [0.25,  87,  17, 110],
    [0.38, 127,  38, 117],
    [0.50, 188,  57, 109],
    [0.63, 229, 127,  61],
    [0.75, 249, 179,  24],
    [0.88, 247, 233,  69],
    [1.00, 252, 255, 164],
], dtype=np.float64)


def thermal_colormap(
    t: np.ndarray,
    vmin: float,
    vmax: float,
    over_color: tuple | None = None,
) -> np.ndarray:
    """Map a temperature array to RGB (H, W, 3) uint8, inferno-like.

    If ``over_color`` (e.g. (255, 255, 255)) is given, every cell with a
    temperature above ``vmax`` is painted with that color instead of being
    clamped to the end of the scale.
    """
    span = max(vmax - vmin, 1e-6)
    x = np.clip((np.asarray(t, dtype=np.float64) - vmin) / span, 0.0, 1.0)
    pos = _INFERNO_STOPS[:, 0]
    rgb = np.empty((x.shape[0], x.shape[1], 3), dtype=np.uint8)
    for i in range(3):
        vals = np.interp(x.ravel(), pos, _INFERNO_STOPS[:, i + 1])
        rgb[..., i] = vals.reshape(x.shape).astype(np.uint8)
    if over_color is not None:
        over_mask = np.asarray(t, dtype=np.float64) > float(vmax)
        if np.any(over_mask):
            rgb[over_mask, 0] = int(over_color[0])
            rgb[over_mask, 1] = int(over_color[1])
            rgb[over_mask, 2] = int(over_color[2])
    return rgb
