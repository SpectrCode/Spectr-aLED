"""
PQ curve state — base curves, per-stream R/G/B/MONO values, PQ application
and clip/gamma tonemap routing.

Extracted from main.py (refactoring wave 3):
  - PQ_NITS constant           -> this module (main.py re-exports it)
  - generate_pq_exponential    -> PQCurveState.generate
  - rebuild_pq_curve           -> PQCurveState.rebuild
  - apply_pq_curve             -> PQCurveState.apply
  - apply_phys_lin_tonemap     -> PQCurveState.tonemap

Base-curve math lives in processing.py (build_pq_curves / apply_pq_curves /
tone_map_clip_gamma) and image_processor.py (generate_pq_exponential);
the app keeps all curve arrays and Tk variables, this object only moves
the state routing out of main.py.
"""

import os
import sys

import numpy as np

# Make sibling modules importable regardless of the current working directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from image import processing
from image.image_processor import generate_pq_exponential

# === PQ CURVE CONFIG ===
# NITS scale of the 64-point PQ curves — non-uniform, with higher zone
# distribution (higher density in shadows and midtones)
PQ_NITS = [
    0, 0.1, 0.2, 0.4, 0.6, 0.8, 1, 1.4, 1.8, 2.2, 2.6, 3, 3.5, 4, 4.5, 5,
    6, 7, 8, 9, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90, 100, 120, 140,
    160, 180, 200, 220, 240, 260, 280, 300, 320, 360, 400, 440, 480, 520,
    560, 600, 640, 680, 720, 760, 800, 900, 1000, 1200, 1500, 2000, 3000,
    5000, 8000, 10000
]


class PQCurveState:
    """Owns the PQ curve state routing for both streams.

    All curve arrays (pq_values_r1/g1/b1/mono1, ...2), the nits scale and
    the Tk variables stay on the app side; this object only moves the
    logic out of main.py.
    """

    def __init__(self, app):
        self.app = app

    def generate(self, strength: float = 3.0, points: int = None) -> np.ndarray:
        """Generate PQ exponential curve (see image_processor.generate_pq_exponential)."""
        app = self.app
        if points is None:
            points = app.pq_points
        return generate_pq_exponential(strength=strength, points=points)

    def rebuild(self):
        """Initialize PQ curve values ONLY if they are all zeros (uninitialized).

        Does NOT overwrite values that were explicitly loaded from config
        or set by user. Base-curve math lives in processing.build_pq_curves.
        """
        app = self.app
        curves = processing.build_pq_curves(
            app.pq_points,
            app.pq_curve_strength1.get(), app.pq_curve_bias1.get(),
            app.pq_curve_strength_mono1.get(), app.pq_curve_bias_mono1.get(),
            app.pq_curve_strength2.get(), app.pq_curve_bias2.get(),
            app.pq_curve_strength_mono2.get(), app.pq_curve_bias_mono2.get(),
        )
        base_rgb1 = curves["rgb1"]
        base_mono1 = curves["mono1"]
        base_rgb2 = curves["rgb2"]
        base_mono2 = curves["mono2"]

        # Fill only uninitialized (all-zero) values
        if np.all(app.pq_values_r1 == 0):
            app.pq_values_r1[:] = base_rgb1
        if np.all(app.pq_values_g1 == 0):
            app.pq_values_g1[:] = base_rgb1
        if np.all(app.pq_values_b1 == 0):
            app.pq_values_b1[:] = base_rgb1
        if np.all(app.pq_values_mono1 == 0):
            app.pq_values_mono1[:] = base_mono1

        if np.all(app.pq_values_r2 == 0):
            app.pq_values_r2[:] = base_rgb2
        if np.all(app.pq_values_g2 == 0):
            app.pq_values_g2[:] = base_rgb2
        if np.all(app.pq_values_b2 == 0):
            app.pq_values_b2[:] = base_rgb2
        if np.all(app.pq_values_mono2 == 0):
            app.pq_values_mono2[:] = base_mono2

        # For compatibility update old variables (use Stream 1 as base)
        if np.all(app.pq_values_r == 0):
            app.pq_values_r[:] = base_rgb1
        if np.all(app.pq_values_g == 0):
            app.pq_values_g[:] = base_rgb1
        if np.all(app.pq_values_b == 0):
            app.pq_values_b[:] = base_rgb1

    def apply(self, hdr_tensor: np.ndarray, stream: int = 1) -> np.ndarray:
        """Apply PQ curve to HDR tensor.

        - mode "rgb" (Mono): applies the independent mono curve to all channels
        - mode "separate" (RGB): applies per-channel R/G/B curves

        Math lives in processing.apply_pq_curves; this method only resolves
        the per-stream state (mode + curves).

        Called from the per-stream processing thread, so the Tk vars
        (pq_rgb_mode1 / pq_rgb_mode2) must be read through app._tkget —
        a direct .get() from a non-main thread raises
        `RuntimeError: main thread is not in main loop` whenever the Tk
        main loop is mid-event (e.g. right after a monitor switch).
        """
        app = self.app
        if stream == 1:
            mode = app._tkget(app.pq_rgb_mode1, "rgb")
            mono = app.pq_values_mono1
            values_r = app.pq_values_r1
            values_g = app.pq_values_g1
            values_b = app.pq_values_b1
        else:
            mode = app._tkget(app.pq_rgb_mode2, "rgb")
            mono = app.pq_values_mono2
            values_r = app.pq_values_r2
            values_g = app.pq_values_g2
            values_b = app.pq_values_b2

        return processing.apply_pq_curves(
            hdr_tensor, app.pq_nits, mode, mono, values_r, values_g, values_b
        )

    def tonemap(self, tensor: np.ndarray, gamma: float,
                gamma_enabled: bool, stream: int = 1) -> dict:
        """Apply physical linear tone mapping.

        The non-PQ clip+gamma math lives in processing.tone_map_clip_gamma.

        Runs on the process_loop thread: the Tk-mode routing var
        (hdr_tonemap_mode = "pq" | "gamma") and the clip-nits ceiling
        are read via app._tkget with the same defaults as app_state.py
        (line 475 "pq" for mode, line 248 1000 for clip_nits) so that a
        mid-event Tk main loop cannot kill the thread with
        `RuntimeError: main thread is not in main loop`.
        """
        app = self.app
        mode = app._tkget(app.hdr_tonemap_mode, "pq")

        if mode == "pq":
            mapped = self.apply(tensor, stream=stream)
        else:
            clip_nits = float(app._tkget(app.clip_nits, 1000))
            mapped = processing.tone_map_clip_gamma(
                tensor, clip_nits, gamma, gamma_enabled
            )

        out = np.clip(mapped, 0.0, 1.0).astype(np.float32)

        return {
            "wled": out,
            "preview": out
        }
