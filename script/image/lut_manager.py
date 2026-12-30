"""
External LUT manager — loading of .npy/.cube LUTs per stream/mode and
interpolation to 256^3.

Extracted from main.py (refactoring wave 3):
  - load_external_lut      -> LUTManager.load_external
  - load_cube_lut          -> LUTManager.load_cube
  - interpolate_lut_to_256 -> LUTManager.interpolate_to_256

LUT parsing / interpolation math already lives in processing.py
(parse_cube_lut / interpolate_lut); the app keeps the external_lut_*
arrays and the interp_* Tk variables, this object only moves the
routing logic out of main.py.
"""

import os
import sys

import numpy as np

# Make sibling modules importable regardless of the current working directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.dialogs import open_file_dialog
from image import processing


class LUTManager:
    """Owns the external-LUT state routing (S1/S2 x SDR/HDR).

    All LUT arrays stay on the app side (external_lut_sdr_1, ... and the
    *_path twins); this object only moves the logic out of main.py.
    """

    def __init__(self, app):
        self.app = app

    # ---- state access helpers ----
    def _lut_attr(self, stream: int, mode: str) -> str:
        return f"external_lut_{mode.lower()}_{stream}"

    def _lut_path_attr(self, stream: int, mode: str) -> str:
        return f"external_lut_{mode.lower()}_{stream}_path"

    def get(self, stream: int, mode: str):
        """Get the loaded LUT for a stream/mode (None when not loaded)."""
        return getattr(self.app, self._lut_attr(stream, mode))

    def set(self, stream: int, mode: str, lut, path: str = None):
        """Store a LUT (and optionally its source path) for a stream/mode."""
        setattr(self.app, self._lut_attr(stream, mode), lut)
        if path is not None:
            setattr(self.app, self._lut_path_attr(stream, mode), path)

    # ---- public operations ----
    def load_external(self, stream: int = 1, mode: str = "SDR"):
        """Load external LUT file with topmost priority."""
        app = self.app
        path = open_file_dialog(
            app.root,
            "open",
            title="Select LUT File",
            filetypes=[("LUT files", "*.npy *.cube *.txt")]
        )
        if not path:
            return

        try:
            if path.endswith(".npy"):
                lut = np.load(path)
                lut = lut[..., ::-1]  # RGB to BGR
            elif path.endswith(".cube"):
                lut = self.load_cube(path)
            else:
                raise ValueError("Unsupported LUT format")

            # Save LUT and path
            self.set(stream, mode, lut, path)

            print(f"[OK] LUT loaded: S{stream} {mode} -> {path}")

            # Auto-interpolate to 256 if checkbox is enabled
            try:
                interp_var = getattr(app, f"interp_{mode.lower()}_{stream}")
                if interp_var.get():
                    self.interpolate_to_256(stream, mode)
            except Exception as ae:
                print(f"[WARN] Auto-interpolation check failed: {ae}")

        except Exception as e:
            print("[ERROR] LUT load failed:", e)

    def load_cube(self, path: str) -> np.ndarray:
        """Load CUBE LUT file (parser lives in processing.parse_cube_lut)."""
        return processing.parse_cube_lut(path)

    def interpolate_to_256(self, stream: int = 1, mode: str = "SDR"):
        """Interpolate external LUT to 256x256x256 using trilinear interpolation."""
        lut = self.get(stream, mode)

        if lut is None:
            print(f"[WARN] No {mode} LUT loaded for Stream {stream} to interpolate")
            return

        old_size = lut.shape[0]
        target_size = 256

        if old_size == target_size:
            print(f"[INFO] S{stream} {mode} LUT already at 256x256x256, skipping interpolation")
            return

        print(f"[INFO] Interpolating S{stream} {mode} LUT: {old_size}^3 -> {target_size}^3 ...")

        try:
            # Trilinear interpolation (math lives in processing.interpolate_lut)
            result = processing.interpolate_lut(lut, target_size)

            # Save interpolated LUT back
            self.set(stream, mode, result)

            print(f"[OK] S{stream} {mode} LUT interpolated: {old_size}^3 -> {target_size}^3")

        except Exception as e:
            print(f"[ERROR] LUT interpolation failed: {e}")
