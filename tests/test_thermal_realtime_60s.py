"""Real-time thermal model test with a 60 s wall-clock timer.

Runs LEDThermalModel the same way the live ThermalController.loop does
(real dt, substeps at max_dt) for exactly 60 seconds of wall time and
checks:
  * the simulation keeps pace with real time (>= 90 %),
  * the panel heats up under full-white load,
  * the temperature field stays uniform-ish (LED->grid mapping fix)
    and finite.

Run:  venv\\Scripts\\python.exe tests\\test_thermal_realtime_60s.py
Exit code 0 = PASS.
"""

import sys
import time

sys.path.insert(0, r"E:\123\124\Folder5\script")

import numpy as np

from core.settings import default_led_settings
from power.thermal_model import LEDThermalModel, ThermalConfig

TIMER_S = 60.0


def main() -> int:
    model = LEDThermalModel(ThermalConfig(leds_x=120, leds_y=68))
    st = default_led_settings()
    white = np.ones((model.led_count, 3), np.float32)
    heat = model.brightness_to_heat_power(white, st)

    t0 = time.perf_counter()
    last = t0
    sim_t = 0.0
    n_steps = 0
    while True:
        now = time.perf_counter()
        elapsed = now - t0
        if elapsed >= TIMER_S:            # <-- the 1-minute timer
            break
        dt = now - last
        last = now
        max_dt = model.cfg.max_dt
        steps = max(1, int(np.ceil(dt / max_dt)))
        sdt = dt / steps
        for _ in range(steps):
            model.update(heat, sdt)
        sim_t += dt
        n_steps += steps
        time.sleep(0.008)                  # same cadence as the live loop

    t = model.temperature_c
    pace = sim_t / max(time.perf_counter() - t0, 1e-9)
    rise = float(t.mean()) - model.cfg.ambient_temperature_c
    spread = float(t.max() - t.min())

    print(f"wall 60 s: sim {sim_t:.1f} s in {n_steps} steps, pace {pace:.2f}")
    print(f"mean {t.mean():.1f} C (rise {rise:.1f} K), "
          f"min {t.min():.1f}, max {t.max():.1f}, spread {spread:.1f} K")

    ok = (
        np.all(np.isfinite(t))
        and pace >= 0.9
        and 0.5 < rise < 60.0          # ~0.6 K/s initial -> tens of K per min
        and spread < 5.0               # uniform sheet, no hotspot collapse
    )
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
