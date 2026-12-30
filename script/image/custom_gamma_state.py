"""
Custom-gamma (64-point) state — per-stream R/G/B/MONO curves, saved values,
curve generation on first run and stream/custom mode switching.

Extracted from main.py (refactoring wave 3):
  - _init_custom_gamma         -> CustomGammaState.init
  - on_gamma_mode_change       -> CustomGammaState.on_mode_change
  - apply_custom_gamma_to_tensor -> CustomGammaState.apply_to_tensor

IMPORTANT — array reference contract:
  The 64-point curve arrays on the app (custom_gamma_sdr_r1/g1/b1,
  custom_gamma_mono1, ... and their saved_* twins) are shared by reference
  with the slider callbacks in custom_gamma_s1/s2.py. Every state update
  therefore uses IN-PLACE assignment (arr[:] = ...) and must NEVER
  rebind the name to a new array, or the slider callbacks would silently
  keep editing a detached array.
"""

import os
import sys
import tkinter as tk

import numpy as np

# Make sibling modules importable regardless of the current working directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from image import processing
from image.custom_gamma_s1 import (
    apply_shadow_bias_to_custom_gamma,
    generate_custom_gamma_curve,
)


def linear_gamma_values(n: int = 64) -> np.ndarray:
    """Linear 0..255 gamma values (first=0, last=255, middle interpolate)."""
    values = np.zeros(n, dtype=np.float32)
    for i in range(n):
        if i == 0:
            values[i] = 0.0
        elif i == n - 1:
            values[i] = 255.0
        else:
            values[i] = (i / (n - 1)) * 255.0
    return values


class CustomGammaState:
    """Owns the custom-gamma curves and their saved values for both streams.

    All arrays and Tk variables stay on the app side (so the existing
    custom_gamma_s1/s2 windows, stream_processor and settings_store keep
    working); this object only moves the logic out of main.py.
    """

    def __init__(self, app):
        self.app = app
        self.init()

    def init(self):
        """Custom gamma curves (64 points) and saved-parameter variables."""
        app = self.app
        # === CUSTOM GAMMA VALUES (Stream 1 and Stream 2) - 64 points each ===
        sdr_values = linear_gamma_values()
        hdr_values = linear_gamma_values()

        app.custom_gamma_sdr_values = sdr_values
        app.custom_gamma_hdr_values = hdr_values

        # Stream 1: R, G, B separately for "separate" mode
        app.custom_gamma_sdr_r1 = np.copy(sdr_values)
        app.custom_gamma_sdr_g1 = np.copy(sdr_values)
        app.custom_gamma_sdr_b1 = np.copy(sdr_values)

        # Stream 1: MONO curve (independent from RGB)
        app.custom_gamma_mono1 = np.copy(sdr_values)

        app.custom_gamma_hdr_r1 = np.copy(hdr_values)
        app.custom_gamma_hdr_g1 = np.copy(hdr_values)
        app.custom_gamma_hdr_b1 = np.copy(hdr_values)

        # Stream 2
        app.custom_gamma_sdr_r2 = np.copy(sdr_values)
        app.custom_gamma_sdr_g2 = np.copy(sdr_values)
        app.custom_gamma_sdr_b2 = np.copy(sdr_values)

        # Stream 2: MONO curve (independent from RGB)
        app.custom_gamma_mono2 = np.copy(sdr_values)

        app.custom_gamma_hdr_r2 = np.copy(hdr_values)
        app.custom_gamma_hdr_g2 = np.copy(hdr_values)
        app.custom_gamma_hdr_b2 = np.copy(hdr_values)

        # Display mode variables for Stream 1 and Stream 2
        app.custom_gamma_rgb_mode1 = tk.StringVar(value="rgb")  # "rgb" or "separate"
        app.custom_gamma_rgb_mode2 = tk.StringVar(value="rgb")

        # === VARIABLES FOR SAVING CUSTOM GAMMA WHEN SWITCHING MODES ===
        # Save Stream 1 SDR gamma values (R, G, B)
        app.saved_custom_gamma_sdr_r1 = np.copy(app.custom_gamma_sdr_r1)
        app.saved_custom_gamma_sdr_g1 = np.copy(app.custom_gamma_sdr_g1)
        app.saved_custom_gamma_sdr_b1 = np.copy(app.custom_gamma_sdr_b1)

        # Save Stream 1 MONO gamma (independent from RGB)
        app.saved_custom_gamma_mono1 = np.copy(app.custom_gamma_mono1)

        # Save Stream 2 SDR gamma values (R, G, B)
        app.saved_custom_gamma_sdr_r2 = np.copy(app.custom_gamma_sdr_r2)
        app.saved_custom_gamma_sdr_g2 = np.copy(app.custom_gamma_sdr_g2)
        app.saved_custom_gamma_sdr_b2 = np.copy(app.custom_gamma_sdr_b2)

        # Save Stream 2 MONO gamma (independent from RGB)
        app.saved_custom_gamma_mono2 = np.copy(app.custom_gamma_mono2)

        # Save Stream 1 custom gamma parameters (RGB - curve, bias, and enabled state)
        app.saved_curve_strength1 = tk.DoubleVar(value=2.0)
        app.saved_bias1 = tk.DoubleVar(value=0.025)
        app.saved_custom_gamma_enabled1 = tk.BooleanVar(value=True)

        # Save Stream 1 custom gamma parameters (Mono - independent from RGB)
        app.saved_curve_strength_mono1 = tk.DoubleVar(value=2.0)
        app.saved_bias_mono1 = tk.DoubleVar(value=0.025)
        app.saved_custom_gamma_enabled_mono1 = tk.BooleanVar(value=True)

        # Save Stream 2 custom gamma parameters (RGB - curve, bias, and enabled state)
        app.saved_curve_strength2 = tk.DoubleVar(value=2.0)
        app.saved_bias2 = tk.DoubleVar(value=0.025)
        app.saved_custom_gamma_enabled2 = tk.BooleanVar(value=True)

        # Save Stream 2 custom gamma parameters (Mono - independent from RGB)
        app.saved_curve_strength_mono2 = tk.DoubleVar(value=2.0)
        app.saved_bias_mono2 = tk.DoubleVar(value=0.025)
        app.saved_custom_gamma_enabled_mono2 = tk.BooleanVar(value=True)

        # Apply curve and bias to custom gamma on first run (one-time initialization)
        # Stream 1: Generate curve with default parameters and apply bias
        strength1 = app.saved_curve_strength1.get()
        bias1 = app.saved_bias1.get()
        base1 = generate_custom_gamma_curve(strength=strength1, points=64)
        biased1 = apply_shadow_bias_to_custom_gamma(base1, bias1)

        # Apply to Stream 1 (in-place assignment)
        app.custom_gamma_sdr_r1[:] = biased1[:64]
        app.custom_gamma_sdr_g1[:] = biased1[:64]
        app.custom_gamma_sdr_b1[:] = biased1[:64]
        app.custom_gamma_mono1[:] = biased1[:64]

        # Save to saved arrays
        app.saved_custom_gamma_sdr_r1[:] = biased1[:64]
        app.saved_custom_gamma_sdr_g1[:] = biased1[:64]
        app.saved_custom_gamma_sdr_b1[:] = biased1[:64]
        app.saved_custom_gamma_mono1[:] = biased1[:64]

        # Stream 2: Generate curve with default parameters and apply bias
        strength2 = app.saved_curve_strength2.get()
        bias2 = app.saved_bias2.get()
        base2 = generate_custom_gamma_curve(strength=strength2, points=64)
        biased2 = apply_shadow_bias_to_custom_gamma(base2, bias2)

        # Apply to Stream 2 (in-place assignment)
        app.custom_gamma_sdr_r2[:] = biased2[:64]
        app.custom_gamma_sdr_g2[:] = biased2[:64]
        app.custom_gamma_sdr_b2[:] = biased2[:64]
        app.custom_gamma_mono2[:] = biased2[:64]

        # Save to saved arrays
        app.saved_custom_gamma_mono2[:] = biased2[:64]
        app.saved_custom_gamma_sdr_r2[:] = biased2[:64]
        app.saved_custom_gamma_sdr_g2[:] = biased2[:64]
        app.saved_custom_gamma_sdr_b2[:] = biased2[:64]

    def on_mode_change(self):
        """Gamma mode change handler (stream/custom)."""
        app = self.app

        mode = app.gamma_mode_sdr.get()

        # If custom mode, buttons are active (Tk-mode only: the Qt shell has
        # no Tk buttons; route/curve state below still applies unchanged)
        if mode == "custom":
            if getattr(app, "custom_gamma_s1_btn", None) is not None:
                app.custom_gamma_s1_btn.configure(state="normal")
                app.custom_gamma_s2_btn.configure(state="normal")

            # IMPORTANT: Use in-place assignment to preserve array references for slider callbacks
            # Restore saved 64-point curves directly - these are the source of truth
            app.custom_gamma_sdr_r1[:] = app.saved_custom_gamma_sdr_r1[:64]
            app.custom_gamma_sdr_g1[:] = app.saved_custom_gamma_sdr_g1[:64]
            app.custom_gamma_sdr_b1[:] = app.saved_custom_gamma_sdr_b1[:64]
            app.custom_gamma_mono1[:] = app.saved_custom_gamma_mono1[:64]

            app.custom_gamma_sdr_r2[:] = app.saved_custom_gamma_sdr_r2[:64]
            app.custom_gamma_sdr_g2[:] = app.saved_custom_gamma_sdr_g2[:64]
            app.custom_gamma_sdr_b2[:] = app.saved_custom_gamma_sdr_b2[:64]
            app.custom_gamma_mono2[:] = app.saved_custom_gamma_mono2[:64]

            # Apply curve and bias from saved parameters ONLY if 64-point curves are not available
            # (e.g., on first run or after loading config without 64-point values)
            if len(app.custom_gamma_sdr_r1) != 64:
                strength1 = app.saved_curve_strength1.get()
                bias1 = app.saved_bias1.get()
                base1 = generate_custom_gamma_curve(strength=strength1, points=64)
                biased1 = apply_shadow_bias_to_custom_gamma(base1, bias1)

                # Apply to Stream 1 (in-place assignment)
                app.custom_gamma_sdr_r1[:] = biased1[:64]
                app.custom_gamma_sdr_g1[:] = biased1[:64]
                app.custom_gamma_sdr_b1[:] = biased1[:64]

            if len(app.custom_gamma_sdr_r2) != 64:
                strength2 = app.saved_curve_strength2.get()
                bias2 = app.saved_bias2.get()
                base2 = generate_custom_gamma_curve(strength=strength2, points=64)
                biased2 = apply_shadow_bias_to_custom_gamma(base2, bias2)

                # Apply to Stream 2 (in-place assignment)
                app.custom_gamma_sdr_r2[:] = biased2[:64]
                app.custom_gamma_sdr_g2[:] = biased2[:64]
                app.custom_gamma_sdr_b2[:] = biased2[:64]

            # Disable standard gamma for SDR
            # (this is done in process_loop via mode check)
        else:
            # Stream gamma - buttons inactive
            if getattr(app, "custom_gamma_s1_btn", None) is not None:
                app.custom_gamma_s1_btn.configure(state="disabled")
                app.custom_gamma_s2_btn.configure(state="disabled")

            # Save current values before reset (to restore on return)
            # Use in-place assignment to preserve array references
            app.saved_custom_gamma_sdr_r1[:] = app.custom_gamma_sdr_r1[:64]
            app.saved_custom_gamma_sdr_g1[:] = app.custom_gamma_sdr_g1[:64]
            app.saved_custom_gamma_sdr_b1[:] = app.custom_gamma_sdr_b1[:64]
            app.saved_custom_gamma_mono1[:] = app.custom_gamma_mono1[:64]

            app.saved_custom_gamma_sdr_r2[:] = app.custom_gamma_sdr_r2[:64]
            app.saved_custom_gamma_sdr_g2[:] = app.custom_gamma_sdr_g2[:64]
            app.saved_custom_gamma_sdr_b2[:] = app.custom_gamma_sdr_b2[:64]
            app.saved_custom_gamma_mono2[:] = app.custom_gamma_mono2[:64]

            # Save current curve and bias parameters
            # (Values will be updated when custom gamma window is opened/updated)

        # Synchronize SDR gamma for both streams when changing mode
        if mode == "stream":
            # When switching to stream gamma, reset custom values to linear
            for i, val in enumerate(linear_gamma_values()):
                # Reset for both Stream 1 and Stream 2 (RGB + mono)
                app.custom_gamma_sdr_r1[i] = val
                app.custom_gamma_sdr_g1[i] = val
                app.custom_gamma_sdr_b1[i] = val
                app.custom_gamma_mono1[i] = val
                app.custom_gamma_sdr_r2[i] = val
                app.custom_gamma_sdr_g2[i] = val
                app.custom_gamma_sdr_b2[i] = val
                app.custom_gamma_mono2[i] = val

    def apply_to_tensor(self, tensor: np.ndarray, stream: int = 1) -> np.ndarray:
        """Apply custom gamma to tensor.

        - mode "rgb" (mono curve): applies a single 64-point curve to all channels
          (independent from the separate R/G/B curves).
        - mode "separate": applies per-channel 64-point curves R/G/B.

        Math lives in processing.apply_custom_gamma_curves; this method only
        resolves the per-stream state (mode + curves).
        """
        app = self.app
        if stream == 1:
            gamma_mode = app._tkget(app.custom_gamma_rgb_mode1, "rgb")
            mono = app.custom_gamma_mono1
            values_r = app.custom_gamma_sdr_r1
            values_g = app.custom_gamma_sdr_g1
            values_b = app.custom_gamma_sdr_b1
        else:
            gamma_mode = app._tkget(app.custom_gamma_rgb_mode2, "rgb")
            mono = app.custom_gamma_mono2
            values_r = app.custom_gamma_sdr_r2
            values_g = app.custom_gamma_sdr_g2
            values_b = app.custom_gamma_sdr_b2

        return processing.apply_custom_gamma_curves(
            tensor, gamma_mode, mono, values_r, values_g, values_b
        )
