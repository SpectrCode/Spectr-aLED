"""
Settings store — collect the current UI settings into a plain dict and
apply a saved settings dict back onto the app.

Extracted from main.py (GPUCaptureApp):
  - get_all_settings  (was GPUCaptureApp.get_all_settings)
  - apply_settings    (was GPUCaptureApp.apply_settings)

The store keeps a reference to the app object and the shared WLED device
list (the SAME list object as main.WLED_DEVICES), delegating every widget
/ pipeline operation back to the app. JSON save/load itself lives in
settings.py (save_settings_to_file / load_settings_from_file / ...).
"""

import os

# Make sibling modules importable regardless of the current working directory
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.settings import PQ_POINTS


class SettingsStore:
    """Collects/applies the full settings dict (see main.py docstrings).

    Lives alongside the app — all UI widgets and pipeline state stay on
    the app side, this object only moves the settings dict <-> app state
    translation out of main.py.
    """

    def __init__(self, app, devices):
        self.app = app
        # Shared device registry: the SAME list object as main.WLED_DEVICES
        # (append/pop/clear on either side is visible to both)
        self.devices = devices


    def get_all_settings(self):
        """Get all current settings as dictionary"""
        # Stream 1 SDR/HDR vars
        stream1_vars = {
            "brightness_sdr": self.app.stream1_vars["brightness_sdr"].get(),
            "gamma_sdr": self.app.stream1_vars["gamma_sdr"].get(),
            "gamma_sdr_en": self.app.stream1_vars["gamma_sdr_en"].get(),
            "sat_sdr_en": self.app.stream1_vars["sat_sdr_en"].get(),
            "sat_sdr": self.app.stream1_vars["sat_sdr"].get(),
            "brightness_hdr": self.app.stream1_vars["brightness_hdr"].get(),
            "gamma_hdr": self.app.stream1_vars["gamma_hdr"].get(),
            "gamma_hdr_en": self.app.stream1_vars["gamma_hdr_en"].get(),
            "sat_hdr_en": self.app.stream1_vars["sat_hdr_en"].get(),
            "sat_hdr": self.app.stream1_vars["sat_hdr"].get(),
        }

        # Stream 2 SDR/HDR vars
        stream2_vars = {
            "brightness_sdr": self.app.stream2_vars["brightness_sdr"].get(),
            "gamma_sdr": self.app.stream2_vars["gamma_sdr"].get(),
            "gamma_sdr_en": self.app.stream2_vars["gamma_sdr_en"].get(),
            "sat_sdr_en": self.app.stream2_vars["sat_sdr_en"].get(),
            "sat_sdr": self.app.stream2_vars["sat_sdr"].get(),
            "brightness_hdr": self.app.stream2_vars["brightness_hdr"].get(),
            "gamma_hdr": self.app.stream2_vars["gamma_hdr"].get(),
            "gamma_hdr_en": self.app.stream2_vars["gamma_hdr_en"].get(),
            "sat_hdr_en": self.app.stream2_vars["sat_hdr_en"].get(),
            "sat_hdr": self.app.stream2_vars["sat_hdr"].get(),
        }

        return {
            # Capture settings
            "monitor_index": self.app.monitor_index.get(),
            # Save the active monitor's device name so we can reconnect to the
            # exact same display on startup (with fallback to primary if absent)
            "monitor_name": self.app._get_active_monitor_name(),
            "capture_fps": self.app._get_capture_fps_value(),
            "capture_fps_label": str(self.app.capture_fps.get()),
            "input_target_w": self.app.input_target_w.get(),
            "input_target_h": self.app.input_target_h.get(),
            "aspect1": self.app.aspect1.get(),

            # Stream 2 capture settings
            "input_target2_w": self.app.input_target2_w.get(),
            "input_target2_h": self.app.input_target2_h.get(),
            "aspect2": self.app.aspect2.get(),

            # Active stream selector
            "active_stream": self.app.active_stream.get(),

            # Gamma mode (stream or custom)
            "gamma_mode_sdr": self.app.gamma_mode_sdr.get(),

            # Stream 1 SDR/HDR settings
            "stream1_vars": stream1_vars,

            # Stream 2 SDR/HDR settings
            "stream2_vars": stream2_vars,

            # General settings (synced with active stream)
            "sdr_brightness": self.app.sdr_brightness.get(),
            "sdr_gamma": self.app.sdr_gamma.get(),
            "hdr_brightness": self.app.hdr_brightness.get(),
            "hdr_gamma": self.app.hdr_gamma.get(),
            "sdr_gamma_enabled": self.app.sdr_gamma_enabled.get(),
            "hdr_gamma_enabled": self.app.hdr_gamma_enabled.get(),
            "sdr_saturation_enabled": self.app.sdr_saturation_enabled.get(),
            "hdr_saturation_enabled": self.app.hdr_saturation_enabled.get(),
            "sdr_saturation": self.app.sdr_saturation.get(),
            "hdr_saturation": self.app.hdr_saturation.get(),

            # HDR settings
            "tonemap_enabled": self.app.tonemap_enabled.get(),
            "hdr_tonemap_mode": self.app.hdr_tonemap_mode.get(),
            "clip_nits": self.app.clip_nits.get(),

            # Native processing backend ("cpu" | "gpu")
            "processing_backend": self.app.processing_backend.get(),

            # Calibration
            "lut_size1": self.app.lut_size1.get(),
            "lut_size2": self.app.lut_size2.get(),
            "calibration1_enabled": self.app.calibration1_enabled.get(),
            "calibration2_enabled": self.app.calibration2_enabled.get(),

            # Stream enable states (saved separately from UI variables)
            "first_stream_enabled": self.app.first_stream_enabled.get(),
            "second_stream_enabled": self.app.second_stream_enabled.get(),

            # Calibrations (convert to dict with lists)
            "global_calibration": {
                k: [float(x) for x in v]
                for k, v in self.app.global_calibration.items()
            },
            "global_calibration2": {
                k: [float(x) for x in v]
                for k, v in self.app.global_calibration2.items()
            },

            # Ambi modes
            "ambi_mode1": self.app.ambi_mode1.get(),
            "ambi_mode2": self.app.ambi_mode2.get(),

            # PQ Curve settings - for compatibility (using Stream 1 defaults)
            "pq_curve_strength": self.app.pq_curve_strength1.get(),
            "pq_curve_bias": self.app.pq_curve_bias1.get(),
            "pq_rgb_mode1": self.app.pq_rgb_mode1.get(),
            "pq_rgb_mode2": self.app.pq_rgb_mode2.get(),

            # Compute target removed - no longer using torch

            # External LUT enabled flag
            "external_lut_enabled": self.app.external_lut_enabled.get(),

            # Auto-interpolation checkbox states (per stream, per mode)
            "interp_sdr_1": self.app.interp_sdr_1.get(),
            "interp_hdr_1": self.app.interp_hdr_1.get(),
            "interp_sdr_2": self.app.interp_sdr_2.get(),
            "interp_hdr_2": self.app.interp_hdr_2.get(),

            # External LUT file paths (for auto-load on config load)
            "external_lut_sdr_1_path": getattr(self.app, 'external_lut_sdr_1_path', ''),
            "external_lut_hdr_1_path": getattr(self.app, 'external_lut_hdr_1_path', ''),
            "external_lut_sdr_2_path": getattr(self.app, 'external_lut_sdr_2_path', ''),
            "external_lut_hdr_2_path": getattr(self.app, 'external_lut_hdr_2_path', ''),

            # PQ curve values (RGB) - Stream 1
            "pq_values_r1": [float(x) for x in self.app.pq_values_r1],
            "pq_values_g1": [float(x) for x in self.app.pq_values_g1],
            "pq_values_b1": [float(x) for x in self.app.pq_values_b1],
            # PQ curve values MONO - Stream 1 (independent from RGB)
            "pq_values_mono1": [float(x) for x in self.app.pq_values_mono1],

            # PQ curve values (RGB) - Stream 2
            "pq_values_r2": [float(x) for x in self.app.pq_values_r2],
            "pq_values_g2": [float(x) for x in self.app.pq_values_g2],
            "pq_values_b2": [float(x) for x in self.app.pq_values_b2],
            # PQ curve values MONO - Stream 2 (independent from RGB)
            "pq_values_mono2": [float(x) for x in self.app.pq_values_mono2],

            # Saved custom gamma values (Stream 1)
            "saved_custom_gamma_sdr_r1": [float(x) for x in self.app.saved_custom_gamma_sdr_r1],
            "saved_custom_gamma_sdr_g1": [float(x) for x in self.app.saved_custom_gamma_sdr_g1],
            "saved_custom_gamma_sdr_b1": [float(x) for x in self.app.saved_custom_gamma_sdr_b1],
            # Saved custom gamma MONO values (Stream 1) - independent from RGB
            "saved_custom_gamma_mono1": [float(x) for x in self.app.saved_custom_gamma_mono1],

            # Saved custom gamma values (Stream 2)
            "saved_custom_gamma_sdr_r2": [float(x) for x in self.app.saved_custom_gamma_sdr_r2],
            "saved_custom_gamma_sdr_g2": [float(x) for x in self.app.saved_custom_gamma_sdr_g2],
            "saved_custom_gamma_sdr_b2": [float(x) for x in self.app.saved_custom_gamma_sdr_b2],
            # Saved custom gamma MONO values (Stream 2) - independent from RGB
            "saved_custom_gamma_mono2": [float(x) for x in self.app.saved_custom_gamma_mono2],

            # Saved custom gamma curve/bias/enabled values (Stream 1 RGB)
            "saved_curve_strength1": self.app.saved_curve_strength1.get(),
            "saved_bias1": self.app.saved_bias1.get(),
            "saved_custom_gamma_enabled1": self.app.saved_custom_gamma_enabled1.get(),

            # Saved custom gamma curve/bias/enabled values (Stream 1 Mono)
            "saved_curve_strength_mono1": self.app.saved_curve_strength_mono1.get(),
            "saved_bias_mono1": self.app.saved_bias_mono1.get(),
            "saved_custom_gamma_enabled_mono1": self.app.saved_custom_gamma_enabled_mono1.get(),

            # Custom gamma RGB mode (Stream 1): "rgb" = Mono, "separate" = RGB
            "custom_gamma_rgb_mode1": self.app.custom_gamma_rgb_mode1.get(),

            # Saved custom gamma curve/bias/enabled values (Stream 2 RGB)
            "saved_curve_strength2": self.app.saved_curve_strength2.get(),
            "saved_bias2": self.app.saved_bias2.get(),
            "saved_custom_gamma_enabled2": self.app.saved_custom_gamma_enabled2.get(),

            # Saved custom gamma curve/bias/enabled values (Stream 2 Mono)
            "saved_curve_strength_mono2": self.app.saved_curve_strength_mono2.get(),
            "saved_bias_mono2": self.app.saved_bias_mono2.get(),
            "saved_custom_gamma_enabled_mono2": self.app.saved_custom_gamma_enabled_mono2.get(),

            # Custom gamma RGB mode (Stream 2): "rgb" = Mono, "separate" = RGB
            "custom_gamma_rgb_mode2": self.app.custom_gamma_rgb_mode2.get(),

            # PQ Mono curve settings (Stream 1)
            "pq_curve_strength_mono1": self.app.pq_curve_strength_mono1.get(),
            "pq_curve_bias_mono1": self.app.pq_curve_bias_mono1.get(),

            # PQ Mono curve settings (Stream 2)
            "pq_curve_strength_mono2": self.app.pq_curve_strength_mono2.get(),
            "pq_curve_bias_mono2": self.app.pq_curve_bias_mono2.get(),

            # WLED devices with mappings and connection state
            "wled_devices": [
                {
                    "ip": dev["ip"],
                    "name": dev["name"],
                    "mapping": [list(coord) for coord in dev["mapping"]] if dev["mapping"] else None,
                    "stream": dev["stream"],
                    "protocol": dev["protocol"],
                    "mode": dev.get("mode", "stream"),  # LIVE / PAUSE / OFF
                    "connected": True  # Mark device as connected for auto-reconnect on load
                }
                for dev in self.devices
            ],

            # Shader optimization (optimization window)
            "shader_precision": {
                "coordinate": self.app.shader_precision["coordinate"],
                "weights": self.app.shader_precision["weights"],
                "color": self.app.shader_precision["color"],
                "accumulator": self.app.shader_precision["accumulator"],
            },
            "pixel_limit": int(self.app.pixel_limit),
            "coordinate_recalc_mode": self.app.coordinate_recalc_mode,
            "use_separable": bool(getattr(self.app, "use_separable", True)),

            # LED settings (Power panel: currents, efficiencies, density,
            # ambient temperature) + Temp Map calculation toggle
            "led_settings_s1": dict(self.app.led_settings_s1),
            "led_settings_s2": dict(self.app.led_settings_s2),

            # WLED module OFF-mode colors (per IP, set in the "Color" window):
            # ip -> {"r":, "g":, "b":, "bri":}
            "wled_off_colors": {
                str(ip): {
                    "r": int(c["r"]),
                    "g": int(c["g"]),
                    "b": int(c["b"]),
                    "bri": int(c["bri"]),
                }
                for ip, c in self.app.wled.off_colors.items()
            },

            # Current send protocol: "DDP" or "E1.31"
            "current_protocol": self.app.current_protocol.get(),
        }

    def apply_settings(self, settings: dict):
        """Apply settings from dictionary"""
        try:
            # Capture settings — resolve the active monitor:
            #   1) by saved device name (reconnect to the exact same display)
            #   2) by saved positional index (legacy configs / name lookup failed)
            #   3) the primary monitor (index 0) as the final fallback
            saved_name = str(settings.get("monitor_name", "") or "")
            try:
                saved_index = int(settings.get("monitor_index", 0))
            except (TypeError, ValueError):
                saved_index = 0

            resolved_index = -1
            if saved_name:
                for i, m in enumerate(self.app.monitors):
                    if m["name"] == saved_name:
                        resolved_index = i
                        if i != 0:
                            print(f"[OK] Reconnected to saved monitor by name: {saved_name} (index {i})")
                        break

            if resolved_index < 0 and 0 <= saved_index < len(self.app.monitors):
                resolved_index = saved_index

            if resolved_index < 0 or resolved_index >= len(self.app.monitors):
                resolved_index = 0
                if saved_name:
                    print(f"[WARN] Saved monitor '{saved_name}' not connected - using primary monitor (index 0)")

            self.app.monitor_index.set(resolved_index)
            try:
                self.app.monitor_combo.current(resolved_index)
            except Exception:
                pass

            # Restore capture FPS (0 = adaptive)
            fps_label = settings.get("capture_fps_label")
            if fps_label is None and "capture_fps" in settings:
                fps_label = "adaptive" if int(settings["capture_fps"]) <= 0 else str(int(settings["capture_fps"]))
            if fps_label is not None:
                self.app.capture_fps.set(str(fps_label))
            # Apply to DLL if already initialized
            self.app._apply_capture_fps_to_dll()
            if "input_target_w" in settings:
                self.app.input_target_w.set(int(settings["input_target_w"]))
            if "input_target_h" in settings:
                self.app.input_target_h.set(int(settings["input_target_h"]))
            if "aspect1" in settings:
                self.app.aspect1.set(str(settings["aspect1"]))

            # Saved custom gamma values (Stream 1) - load FIRST so they're available when mode changes
            if "saved_custom_gamma_sdr_r1" in settings and len(settings["saved_custom_gamma_sdr_r1"]) == 64:
                self.app.saved_custom_gamma_sdr_r1 = np.array([float(x) for x in settings["saved_custom_gamma_sdr_r1"]], dtype=np.float32)
            if "saved_custom_gamma_sdr_g1" in settings and len(settings["saved_custom_gamma_sdr_g1"]) == 64:
                self.app.saved_custom_gamma_sdr_g1 = np.array([float(x) for x in settings["saved_custom_gamma_sdr_g1"]], dtype=np.float32)
            if "saved_custom_gamma_sdr_b1" in settings and len(settings["saved_custom_gamma_sdr_b1"]) == 64:
                self.app.saved_custom_gamma_sdr_b1 = np.array([float(x) for x in settings["saved_custom_gamma_sdr_b1"]], dtype=np.float32)
            if "saved_custom_gamma_mono1" in settings and len(settings["saved_custom_gamma_mono1"]) == 64:
                self.app.saved_custom_gamma_mono1 = np.array([float(x) for x in settings["saved_custom_gamma_mono1"]], dtype=np.float32)

            if "saved_custom_gamma_sdr_r2" in settings and len(settings["saved_custom_gamma_sdr_r2"]) == 64:
                self.app.saved_custom_gamma_sdr_r2 = np.array([float(x) for x in settings["saved_custom_gamma_sdr_r2"]], dtype=np.float32)
            if "saved_custom_gamma_sdr_g2" in settings and len(settings["saved_custom_gamma_sdr_g2"]) == 64:
                self.app.saved_custom_gamma_sdr_g2 = np.array([float(x) for x in settings["saved_custom_gamma_sdr_g2"]], dtype=np.float32)
            if "saved_custom_gamma_sdr_b2" in settings and len(settings["saved_custom_gamma_sdr_b2"]) == 64:
                self.app.saved_custom_gamma_sdr_b2 = np.array([float(x) for x in settings["saved_custom_gamma_sdr_b2"]], dtype=np.float32)
            if "saved_custom_gamma_mono2" in settings and len(settings["saved_custom_gamma_mono2"]) == 64:
                self.app.saved_custom_gamma_mono2 = np.array([float(x) for x in settings["saved_custom_gamma_mono2"]], dtype=np.float32)

            # Apply saved custom gamma values to current (use 64 slider values as source of truth)
            # IMPORTANT: Use in-place assignment with [:] to preserve array references for slider callbacks
            if len(self.app.saved_custom_gamma_sdr_r1) == 64:
                self.app.custom_gamma_sdr_r1[:] = self.app.saved_custom_gamma_sdr_r1[:64]
                self.app.custom_gamma_sdr_g1[:] = self.app.saved_custom_gamma_sdr_g1[:64]
                self.app.custom_gamma_sdr_b1[:] = self.app.saved_custom_gamma_sdr_b1[:64]
            if len(self.app.saved_custom_gamma_mono1) == 64:
                self.app.custom_gamma_mono1[:] = self.app.saved_custom_gamma_mono1[:64]

            if len(self.app.saved_custom_gamma_sdr_r2) == 64:
                self.app.custom_gamma_sdr_r2[:] = self.app.saved_custom_gamma_sdr_r2[:64]
                self.app.custom_gamma_sdr_g2[:] = self.app.saved_custom_gamma_sdr_g2[:64]
                self.app.custom_gamma_sdr_b2[:] = self.app.saved_custom_gamma_sdr_b2[:64]
            if len(self.app.saved_custom_gamma_mono2) == 64:
                self.app.custom_gamma_mono2[:] = self.app.saved_custom_gamma_mono2[:64]

            # Gamma mode - set after loading saved gamma values so on_gamma_mode_change has access to them
            if "gamma_mode_sdr" in settings:
                gamma_mode = str(settings["gamma_mode_sdr"])
                self.app.gamma_mode_sdr.set(gamma_mode)
                # Вызываем обработчик изменения режима для обновления состояния кнопок в реальном времени
                # This will now have access to the saved custom gamma values
                self.app.on_gamma_mode_change()

            # Stream 2 capture settings
            if "input_target2_w" in settings:
                self.app.input_target2_w.set(int(settings["input_target2_w"]))
            if "input_target2_h" in settings:
                self.app.input_target2_h.set(int(settings["input_target2_h"]))
            if "aspect2" in settings:
                self.app.aspect2.set(str(settings["aspect2"]))

            # Active stream
            if "active_stream" in settings:
                self.app.active_stream.set(int(settings["active_stream"]))

            # Stream 1 SDR/HDR settings
            if "stream1_vars" in settings:
                sv = settings["stream1_vars"]
                if isinstance(sv, dict):
                    self.app.stream1_vars["brightness_sdr"].set(int(sv.get("brightness_sdr", 127)))
                    self.app.stream1_vars["gamma_sdr"].set(float(sv.get("gamma_sdr", 0.8)))
                    self.app.stream1_vars["gamma_sdr_en"].set(bool(sv.get("gamma_sdr_en", True)))
                    self.app.stream1_vars["sat_sdr_en"].set(bool(sv.get("sat_sdr_en", False)))
                    self.app.stream1_vars["sat_sdr"].set(float(sv.get("sat_sdr", 1.0)))
                    self.app.stream1_vars["brightness_hdr"].set(int(sv.get("brightness_hdr", 255)))
                    self.app.stream1_vars["gamma_hdr"].set(float(sv.get("gamma_hdr", 1.8)))
                    self.app.stream1_vars["gamma_hdr_en"].set(bool(sv.get("gamma_hdr_en", True)))
                    self.app.stream1_vars["sat_hdr_en"].set(bool(sv.get("sat_hdr_en", False)))
                    self.app.stream1_vars["sat_hdr"].set(float(sv.get("sat_hdr", 1.0)))

            # Stream 2 SDR/HDR settings
            if "stream2_vars" in settings:
                sv = settings["stream2_vars"]
                if isinstance(sv, dict):
                    self.app.stream2_vars["brightness_sdr"].set(int(sv.get("brightness_sdr", 127)))
                    self.app.stream2_vars["gamma_sdr"].set(float(sv.get("gamma_sdr", 0.8)))
                    self.app.stream2_vars["gamma_sdr_en"].set(bool(sv.get("gamma_sdr_en", True)))
                    self.app.stream2_vars["sat_sdr_en"].set(bool(sv.get("sat_sdr_en", False)))
                    self.app.stream2_vars["sat_sdr"].set(float(sv.get("sat_sdr", 1.0)))
                    self.app.stream2_vars["brightness_hdr"].set(int(sv.get("brightness_hdr", 255)))
                    self.app.stream2_vars["gamma_hdr"].set(float(sv.get("gamma_hdr", 1.8)))
                    self.app.stream2_vars["gamma_hdr_en"].set(bool(sv.get("gamma_hdr_en", True)))
                    self.app.stream2_vars["sat_hdr_en"].set(bool(sv.get("sat_hdr_en", False)))
                    self.app.stream2_vars["sat_hdr"].set(float(sv.get("sat_hdr", 1.0)))

            # General settings
            if "sdr_brightness" in settings:
                self.app.sdr_brightness.set(int(settings["sdr_brightness"]))
            if "sdr_gamma" in settings:
                self.app.sdr_gamma.set(float(settings["sdr_gamma"]))
            if "hdr_brightness" in settings:
                self.app.hdr_brightness.set(int(settings["hdr_brightness"]))
            if "hdr_gamma" in settings:
                self.app.hdr_gamma.set(float(settings["hdr_gamma"]))
            if "sdr_gamma_enabled" in settings:
                self.app.sdr_gamma_enabled.set(bool(settings["sdr_gamma_enabled"]))
            if "hdr_gamma_enabled" in settings:
                self.app.hdr_gamma_enabled.set(bool(settings["hdr_gamma_enabled"]))
            if "sdr_saturation_enabled" in settings:
                self.app.sdr_saturation_enabled.set(bool(settings["sdr_saturation_enabled"]))
            if "hdr_saturation_enabled" in settings:
                self.app.hdr_saturation_enabled.set(bool(settings["hdr_saturation_enabled"]))
            if "sdr_saturation" in settings:
                self.app.sdr_saturation.set(float(settings["sdr_saturation"]))
            if "hdr_saturation" in settings:
                self.app.hdr_saturation.set(float(settings["hdr_saturation"]))

            # HDR settings
            if "tonemap_enabled" in settings:
                self.app.tonemap_enabled.set(bool(settings["tonemap_enabled"]))
            if "hdr_tonemap_mode" in settings:
                self.app.hdr_tonemap_mode.set(str(settings["hdr_tonemap_mode"]))
            if "clip_nits" in settings:
                self.app.clip_nits.set(int(settings["clip_nits"]))
            if "processing_backend" in settings:
                self.app.processing_backend.set(str(settings["processing_backend"]))

            # Calibration
            if "lut_size1" in settings:
                self.app.lut_size1.set(int(settings["lut_size1"]))
            if "lut_size2" in settings:
                self.app.lut_size2.set(int(settings["lut_size2"]))
            if "calibration1_enabled" in settings:
                self.app.calibration1_enabled.set(bool(settings["calibration1_enabled"]))
            if "calibration2_enabled" in settings:
                self.app.calibration2_enabled.set(bool(settings["calibration2_enabled"]))

            # Stream enable states (from saved config)
            if "first_stream_enabled" in settings:
                first_stream_state = bool(settings["first_stream_enabled"])
                self.app.first_stream_enabled.set(first_stream_state)
                self.app.stream1_enabled = first_stream_state
                # Call toggle handler to apply changes immediately (disable stream if needed)
                self.app.on_first_stream_toggle()
            if "second_stream_enabled" in settings:
                self.app.second_stream_enabled.set(bool(settings["second_stream_enabled"]))
                # Call toggle handler to apply changes immediately (disable stream if needed)
                self.app.on_second_stream_toggle()

            # Calibrations - async rebuild
            if "global_calibration" in settings:
                calib = settings["global_calibration"]
                for key in self.app.global_calibration.keys():
                    if key in calib and isinstance(calib[key], list) and len(calib[key]) >= 3:
                        self.app.global_calibration[key] = [float(x) for x in calib[key][:3]]
                # Rebuild LUT asynchronously
                from image.image_processor import generate_3d_lut_async as gen_lut_async
                gen_lut_async(
                    self.app.global_calibration,
                    size=self.app.lut_size1.get(),
                    callback=lambda lut: setattr(self.app, 'global_lut', lut)
                )

            if "global_calibration2" in settings:
                calib = settings["global_calibration2"]
                for key in self.app.global_calibration2.keys():
                    if key in calib and isinstance(calib[key], list) and len(calib[key]) >= 3:
                        self.app.global_calibration2[key] = [float(x) for x in calib[key][:3]]
                # Rebuild LUT asynchronously
                from image.image_processor import generate_3d_lut_async as gen_lut_async
                gen_lut_async(
                    self.app.global_calibration2,
                    size=self.app.lut_size2.get(),
                    callback=lambda lut: setattr(self.app, 'global_lut2', lut)
                )

            # Ambi modes
            if "ambi_mode1" in settings:
                self.app.ambi_mode1.set(str(settings["ambi_mode1"]))
            if "ambi_mode2" in settings:
                self.app.ambi_mode2.set(str(settings["ambi_mode2"]))

            # PQ Curve settings - load to Stream 1 as default, then rebuild both
            if "pq_curve_strength" in settings:
                strength_val = float(settings["pq_curve_strength"])
                self.app.pq_curve_strength1.set(strength_val)
                self.app.pq_curve_strength2.set(strength_val)  # Also set for Stream 2
            if "pq_curve_bias" in settings:
                bias_val = float(settings["pq_curve_bias"])
                self.app.pq_curve_bias1.set(bias_val)
                self.app.pq_curve_bias2.set(bias_val)  # Also set for Stream 2
            if "pq_rgb_mode1" in settings:
                self.app.pq_rgb_mode1.set(str(settings["pq_rgb_mode1"]))
            if "pq_rgb_mode2" in settings:
                self.app.pq_rgb_mode2.set(str(settings["pq_rgb_mode2"]))

            # Compute target removed - no longer using torch

            # External LUT enabled flag
            if "external_lut_enabled" in settings:
                self.app.external_lut_enabled.set(bool(settings["external_lut_enabled"]))

            # Auto-interpolation checkbox states (per stream, per mode)
            if "interp_sdr_1" in settings:
                self.app.interp_sdr_1.set(bool(settings["interp_sdr_1"]))
            if "interp_hdr_1" in settings:
                self.app.interp_hdr_1.set(bool(settings["interp_hdr_1"]))
            if "interp_sdr_2" in settings:
                self.app.interp_sdr_2.set(bool(settings["interp_sdr_2"]))
            if "interp_hdr_2" in settings:
                self.app.interp_hdr_2.set(bool(settings["interp_hdr_2"]))

            # Load external LUT files from saved paths (if file exists)
            lut_paths = [
                ("external_lut_sdr_1_path", "external_lut_sdr_1", 1, "SDR"),
                ("external_lut_hdr_1_path", "external_lut_hdr_1", 1, "HDR"),
                ("external_lut_sdr_2_path", "external_lut_sdr_2", 2, "SDR"),
                ("external_lut_hdr_2_path", "external_lut_hdr_2", 2, "HDR"),
            ]

            for path_key, lut_attr, stream, mode in lut_paths:
                if path_key in settings and settings[path_key]:
                    path = settings[path_key]
                    if os.path.exists(path):
                        try:
                            print(f"[INFO] Auto-loading LUT: S{stream} {mode} from {path}")
                            if path.endswith(".npy"):
                                lut = np.load(path)
                                lut = lut[..., ::-1]  # RGB to BGR
                            elif path.endswith(".cube"):
                                lut = self.app.load_cube_lut(path)
                            else:
                                continue  # Skip unsupported formats

                            setattr(self.app, lut_attr, lut)
                            print(f"[OK] LUT loaded automatically: S{stream} {mode}")

                            # Apply auto-interpolation if checkbox is enabled
                            interp_var = getattr(self.app, f"interp_{mode.lower()}_{stream}", None)
                            if interp_var and interp_var.get():
                                try:
                                    print(f"[INFO] Auto-interpolating S{stream} {mode} on config load")
                                    self.app.interpolate_lut_to_256(stream, mode)
                                except Exception as e:
                                    print(f"[WARN] Auto-interpolation failed S{stream} {mode}: {e}")
                        except Exception as e:
                            print(f"[WARN] Failed to auto-load LUT S{stream} {mode}: {e}")

            # PQ curve values (RGB) - Stream 1
            if "pq_values_r1" in settings and len(settings["pq_values_r1"]) == PQ_POINTS:
                self.app.pq_values_r1[:] = np.array([float(x) for x in settings["pq_values_r1"]], dtype=np.float32)
            if "pq_values_g1" in settings and len(settings["pq_values_g1"]) == PQ_POINTS:
                self.app.pq_values_g1[:] = np.array([float(x) for x in settings["pq_values_g1"]], dtype=np.float32)
            if "pq_values_b1" in settings and len(settings["pq_values_b1"]) == PQ_POINTS:
                self.app.pq_values_b1[:] = np.array([float(x) for x in settings["pq_values_b1"]], dtype=np.float32)

            # PQ curve values (RGB) - Stream 2
            if "pq_values_r2" in settings and len(settings["pq_values_r2"]) == PQ_POINTS:
                self.app.pq_values_r2[:] = np.array([float(x) for x in settings["pq_values_r2"]], dtype=np.float32)
            if "pq_values_g2" in settings and len(settings["pq_values_g2"]) == PQ_POINTS:
                self.app.pq_values_g2[:] = np.array([float(x) for x in settings["pq_values_g2"]], dtype=np.float32)
            if "pq_values_b2" in settings and len(settings["pq_values_b2"]) == PQ_POINTS:
                self.app.pq_values_b2[:] = np.array([float(x) for x in settings["pq_values_b2"]], dtype=np.float32)

            # PQ curve values MONO - Stream 1
            if "pq_values_mono1" in settings and len(settings["pq_values_mono1"]) == PQ_POINTS:
                self.app.pq_values_mono1[:] = np.array([float(x) for x in settings["pq_values_mono1"]], dtype=np.float32)

            # PQ curve values MONO - Stream 2
            if "pq_values_mono2" in settings and len(settings["pq_values_mono2"]) == PQ_POINTS:
                self.app.pq_values_mono2[:] = np.array([float(x) for x in settings["pq_values_mono2"]], dtype=np.float32)

            # Saved custom gamma curve/bias/enabled values (Stream 1 RGB)
            if "saved_curve_strength1" in settings:
                self.app.saved_curve_strength1.set(float(settings["saved_curve_strength1"]))
            if "saved_bias1" in settings:
                self.app.saved_bias1.set(float(settings["saved_bias1"]))
            if "saved_custom_gamma_enabled1" in settings:
                self.app.saved_custom_gamma_enabled1.set(bool(settings["saved_custom_gamma_enabled1"]))

            # Saved custom gamma curve/bias/enabled values (Stream 1 Mono)
            if "saved_curve_strength_mono1" in settings:
                self.app.saved_curve_strength_mono1.set(float(settings["saved_curve_strength_mono1"]))
            if "saved_bias_mono1" in settings:
                self.app.saved_bias_mono1.set(float(settings["saved_bias_mono1"]))
            if "saved_custom_gamma_enabled_mono1" in settings:
                self.app.saved_custom_gamma_enabled_mono1.set(bool(settings["saved_custom_gamma_enabled_mono1"]))

            # Custom gamma RGB mode (Stream 1)
            if "custom_gamma_rgb_mode1" in settings:
                self.app.custom_gamma_rgb_mode1.set(str(settings["custom_gamma_rgb_mode1"]))

            # Saved custom gamma curve/bias/enabled values (Stream 2 RGB)
            if "saved_curve_strength2" in settings:
                self.app.saved_curve_strength2.set(float(settings["saved_curve_strength2"]))
            if "saved_bias2" in settings:
                self.app.saved_bias2.set(float(settings["saved_bias2"]))
            if "saved_custom_gamma_enabled2" in settings:
                self.app.saved_custom_gamma_enabled2.set(bool(settings["saved_custom_gamma_enabled2"]))

            # Saved custom gamma curve/bias/enabled values (Stream 2 Mono)
            if "saved_curve_strength_mono2" in settings:
                self.app.saved_curve_strength_mono2.set(float(settings["saved_curve_strength_mono2"]))
            if "saved_bias_mono2" in settings:
                self.app.saved_bias_mono2.set(float(settings["saved_bias_mono2"]))
            if "saved_custom_gamma_enabled_mono2" in settings:
                self.app.saved_custom_gamma_enabled_mono2.set(bool(settings["saved_custom_gamma_enabled_mono2"]))

            # Custom gamma RGB mode (Stream 2)
            if "custom_gamma_rgb_mode2" in settings:
                self.app.custom_gamma_rgb_mode2.set(str(settings["custom_gamma_rgb_mode2"]))

            # PQ Mono curve settings (Stream 1)
            if "pq_curve_strength_mono1" in settings:
                self.app.pq_curve_strength_mono1.set(float(settings["pq_curve_strength_mono1"]))
            if "pq_curve_bias_mono1" in settings:
                self.app.pq_curve_bias_mono1.set(float(settings["pq_curve_bias_mono1"]))

            # PQ Mono curve settings (Stream 2)
            if "pq_curve_strength_mono2" in settings:
                self.app.pq_curve_strength_mono2.set(float(settings["pq_curve_strength_mono2"]))
            if "pq_curve_bias_mono2" in settings:
                self.app.pq_curve_bias_mono2.set(float(settings["pq_curve_bias_mono2"]))

            # WLED module OFF-mode colors (per IP) — must be loaded BEFORE the
            # devices block, so that applying saved OFF modes pushes the
            # saved colors to the modules
            if "wled_off_colors" in settings and isinstance(settings["wled_off_colors"], dict):
                colors = {}
                for ip, c in settings["wled_off_colors"].items():
                    try:
                        colors[str(ip)] = {
                            "r": max(0, min(255, int(c.get("r", 0)))),
                            "g": max(0, min(255, int(c.get("g", 0)))),
                            "b": max(0, min(255, int(c.get("b", 0)))),
                            "bri": max(0, min(255, int(c.get("bri", 255)))),
                        }
                    except (AttributeError, TypeError, ValueError):
                        continue
                self.app.wled.off_colors = colors
                print(f"[OK] Loaded {len(colors)} WLED module color(s) from config")

            # Current send protocol (DDP / E1.31) — apply before the devices
            # block so the sACN manager update inside it uses the saved value
            if "current_protocol" in settings:
                proto = str(settings["current_protocol"])
                if proto in ("DDP", "E1.31"):
                    self.app.current_protocol.set(proto)
                    print(f"[OK] Applied protocol: {proto}")

            # WLED devices with mappings and auto-reconnect
            if "wled_devices" in settings:

                devices_to_reconnect = []

                self.devices.clear()
                for dev_settings in settings["wled_devices"]:
                    mapping = None
                    if dev_settings.get("mapping"):
                        # Convert list of lists back to list of tuples
                        mapping = [tuple(coord) for coord in dev_settings["mapping"]]

                    device_info = {
                        "ip": dev_settings["ip"],
                        "name": dev_settings.get("name", "WLED"),
                        "mapping": mapping,
                        "offset": 0,
                        "length": len(mapping) if mapping else 0,
                        "stream": dev_settings.get("stream", 1),
                        "protocol": dev_settings.get("protocol", "DDP"),
                        "mode": dev_settings.get("mode", "stream"),  # LIVE / PAUSE / OFF
                        "online": False  # Default status, will be updated by ping loop
                    }

                    # Check if device should be auto-reconnected (connected=True or not present for backward compatibility)
                    should_reconnect = dev_settings.get("connected", True)

                    if should_reconnect:
                        devices_to_reconnect.append(device_info)
                        print(f"[INFO] Queueing WLED {dev_settings['ip']} for auto-reconnect")

                    self.devices.append(device_info)

                print(f"[OK] Loaded {len(self.devices)} WLED devices from config")

                # Auto-connect to queued devices and update their length if mapping exists
                if devices_to_reconnect:
                    print(f"[INFO] Auto-connecting to {len(devices_to_reconnect)} WLED device(s)...")
                    # Connect in parallel: the whole batch costs the time of the
                    # slowest SINGLE module instead of the sum over all of them.
                    # Offline modules are dropped after a fast 0.3s TCP probe,
                    # so a config with a dozen inactive modules loads in ~1s.
                    from concurrent.futures import ThreadPoolExecutor

                    def _connect_one(dev):
                        self.app._connect_wled_device(dev)
                        # Respect per-module send modes saved in config (PAUSE / OFF)
                        m = dev.get("mode", "stream")
                        if m != "stream":
                            self.app.set_dev_mode(dev, m)

                    with ThreadPoolExecutor(max_workers=max(1, min(16, len(devices_to_reconnect)))) as pool:
                        list(pool.map(_connect_one, devices_to_reconnect))

                # Update UI list after loading devices
                self.app.update_wled_list()
                self.app.rebuild_master_mapping()

                # CRITICAL FIX: If E1.31 sACN protocol is active, update the sACN managers
                # so all loaded devices are included in sACN send loops.
                # Without this, devices loaded from config won't receive frames in sACN mode.
                if self.app.current_protocol.get() == "E1.31":
                    self.app._update_sacn_managers()
                    print("[OK] E1.31 sACN managers updated after loading devices from config")

                # Start WLED ping monitoring thread for offline devices (10s interval)
                print("[INFO] Starting WLED ping monitoring...")
                self.app.start_wled_ping_thread()

            # Shader optimization (optimization window)
            if "shader_precision" in settings and isinstance(settings["shader_precision"], dict):
                sp = settings["shader_precision"]
                self.app.shader_precision = {
                    "coordinate": str(sp.get("coordinate", "fp32")),
                    "weights": str(sp.get("weights", "fp32")),
                    "color": str(sp.get("color", "fp32")),
                    "accumulator": str(sp.get("accumulator", "fp32")),
                }
            if "pixel_limit" in settings:
                try:
                    self.app.pixel_limit = int(settings["pixel_limit"])
                except (TypeError, ValueError):
                    self.app.pixel_limit = 0
            if "coordinate_recalc_mode" in settings:
                _cmode = str(settings["coordinate_recalc_mode"])
                self.app.coordinate_recalc_mode = _cmode if _cmode in ("once", "frame") else "once"
            if "use_separable" in settings:
                self.app.use_separable = bool(settings["use_separable"])

            # LED settings (Power panel, per stream): currents, efficiencies,
            # PSU losses, density, ambient temperature, Temp Map toggle
            for _attr in ("led_settings_s1", "led_settings_s2"):
                _raw = settings.get(_attr)
                if not isinstance(_raw, dict):
                    continue
                _base = getattr(self.app, _attr, None)
                if not isinstance(_base, dict):
                    continue
                for _k, _v in _raw.items():
                    if _k not in _base:
                        continue  # ignore unknown/legacy keys
                    try:
                        if isinstance(_base[_k], bool):
                            _base[_k] = bool(_v)
                        else:
                            _base[_k] = max(0.0, float(_v))
                    except (TypeError, ValueError):
                        pass
                print(f"[OK] Applied LED settings: {_attr}")

            # Apply saved optimization params to the DLL (separable mode + shader params)
            self.app._apply_optimization_to_dll()

            # Push the restored capture geometry back into the pipeline.
            # In Qt mode the Tk trace debounce (capture_settings.debounce_s1/s2)
            # is a deliberate no-op and the stream-toggle handlers above only
            # re-read the stale cached target variables, so without this
            # explicit apply the W/H/aspect fields repaint in the sidebar
            # while the real capture / second-stream resolutions keep their
            # previous values.
            try:
                self.app.apply_resolution()
                if bool(self.app.second_stream_enabled.get()):
                    self.app.apply_second_resolution()
            except Exception as e:
                print(f"[WARN] apply_settings: capture geometry apply failed: {e}")

            # Rebuild PQ curve
            self.app.rebuild_pq_curve()

            # Sync UI
            self.app.sync_ui_from_stream()

        except Exception as e:
            print(f"[ERROR] Failed to apply settings: {e}")
