"""
Settings module for GPU Capture + WLED (Spectr_aLed)
=====================================================
Extracted from main.py (Wave 1 refactoring).

Contains:
  - shared configuration constants (TARGET_W/H, DEFAULT_CALIBRATION,
    PQ_POINTS, CONFIG_FILE_PATH)
  - default settings schema (get_default_settings / default_led_settings)
  - JSON settings persistence (save/load_settings_*)
"""

import json
import os
import sys

# Make sibling modules importable regardless of the current working directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from path_utils import resolve_config_path

# === CAPTURE CONFIG ===
TARGET_W = 120
TARGET_H = 68

# === CALIBRATION DEFAULTS ===
DEFAULT_CALIBRATION = {
    "white": [1.0, 1.0, 1.0],
    "red": [1.0, 1.0, 1.0],
    "green": [1.0, 1.0, 1.0],
    "blue": [1.0, 1.0, 1.0],
    "yellow": [1.0, 1.0, 1.0],
    "cyan": [1.0, 1.0, 1.0],
    "magenta": [1.0, 1.0, 1.0],
}

# === PQ CURVE CONFIG ===
PQ_POINTS = 64

# === CONFIG FILE PATH ===
# Configs are stored in %APPDATA%\Spectr_alLED\
CONFIG_FILE_PATH = resolve_config_path("app_config.json")


def get_default_settings():
    """Returns a dictionary with all default settings"""
    return {
        # Capture settings
        "monitor_index": 0,
        "input_target_w": TARGET_W,
        "input_target_h": TARGET_H,
        "aspect1": "full",

        # Stream 2 capture settings
        "input_target2_w": 120,
        "input_target2_h": 68,
        "aspect2": "full",

        # Active stream selector
        "active_stream": 1,

        # Stream 1 SDR/HDR settings
        "stream1_vars": {
            "brightness_sdr": 127,
            "gamma_sdr": 0.8,
            "gamma_sdr_en": True,
            "sat_sdr_en": False,
            "sat_sdr": 1.0,
            "brightness_hdr": 255,
            "gamma_hdr": 1.8,
            "gamma_hdr_en": True,
            "sat_hdr_en": False,
            "sat_hdr": 1.0,
        },

        # Stream 2 SDR/HDR settings
        "stream2_vars": {
            "brightness_sdr": 127,
            "gamma_sdr": 1.0,
            "gamma_sdr_en": True,
            "sat_sdr_en": False,
            "sat_sdr": 0.8,
            "brightness_hdr": 255,
            "gamma_hdr": 1.8,
            "gamma_hdr_en": True,
            "sat_hdr_en": False,
            "sat_hdr": 1.0,
        },

        # General settings
        "sdr_brightness": 255,
        "sdr_gamma": 1.0,
        "hdr_brightness": 255,
        "hdr_gamma": 1.8,
        "sdr_gamma_enabled": False,
        "hdr_gamma_enabled": True,
        "sdr_saturation_enabled": False,
        "hdr_saturation_enabled": False,
        "sdr_saturation": 1.0,
        "hdr_saturation": 1.0,

        # HDR settings
        "tonemap_enabled": True,
        "hdr_tonemap_mode": "pq",
        "clip_nits": 1000,

        # Native processing backend ("cpu" | "gpu")
        "processing_backend": "cpu",

        # Calibration
        "lut_size1": 64,
        "lut_size2": 64,
        "calibration1_enabled": False,
        "calibration2_enabled": False,

        # Stream enable states (saved separately from UI variables)
        "first_stream_enabled": True,
        "second_stream_enabled": False,

        # Calibrations
        "global_calibration": DEFAULT_CALIBRATION.copy(),
        "global_calibration2": DEFAULT_CALIBRATION.copy(),

        # Ambi modes
        "ambi_mode1": "Matrix",
        "ambi_mode2": "Matrix",

        # PQ Curve settings
        "pq_curve_strength": 3.0,
        "pq_curve_bias": 0.025,
        "pq_rgb_mode1": "rgb",
        "pq_rgb_mode2": "rgb",

        # Compute target removed - no longer using torch

        # External LUT enabled flag
        "external_lut_enabled": False,

        # Auto-interpolation checkbox states (per stream, per mode)
        "interp_sdr_1": False,
        "interp_hdr_1": False,
        "interp_sdr_2": False,
        "interp_hdr_2": False,

        # PQ curve values (RGB) - Stream 1 (base curve for compatibility)
        "pq_values_r": [0.0] * PQ_POINTS,
        "pq_values_g": [0.0] * PQ_POINTS,
        "pq_values_b": [0.0] * PQ_POINTS,

        # Shader optimization (from the optimization window)
        "shader_precision": {
            "coordinate": "fp32",
            "weights": "fp32",
            "color": "fp32",
            "accumulator": "fp32",
        },
        "pixel_limit": 0,  # 0 = unlimited
        "coordinate_recalc_mode": "once",
        "use_separable": True,

        # LED settings (Power panel, per stream) — incl. Temp Map calculation toggle
        "led_settings_s1": default_led_settings(),
        "led_settings_s2": default_led_settings(),

        # WLED module OFF-mode colors: ip -> {"r":, "g":, "b":, "bri":}
        # (set in the per-module "Color" window / settings)
        "wled_off_colors": {},

        # Current send protocol: "DDP" or "E1.31"
        "current_protocol": "DDP",
    }


def default_led_settings():
    """Default per-stream LED settings for the Power panel."""
    return {
        "r_ma": 18.0,        # max current per red crystal, mA
        "g_ma": 17.0,        # max current per green crystal, mA
        "b_ma": 18.0,        # max current per blue crystal, mA
        "mcu_ma": 1.0,       # LED controller (MCU) consumption per LED, mA
        "eff_r_pct": 10.0,   # red crystal efficiency (КПД), %
        "eff_g_pct": 14.0,   # green crystal efficiency (КПД), %
        "eff_b_pct": 28.0,   # blue crystal efficiency (КПД), %
        "led_voltage": 5.0,  # LED supply voltage, V (3.0...5.2)
        "loss_pct": 5.0,     # PSU + wire losses, %
        "ambient_c": 25.0,   # ambient air temperature, °C (Temp Map scale minimum)
        "density_w": 100.0,  # LED density along width, LEDs/m
        "density_h": 100.0,  # LED density along height, LEDs/m
        # --- Temp Map thermal model (see power/thermal_model.py) ---
        "substrate_mm": 1.0,             # aluminium substrate thickness, mm
        "thermal_emissivity": 0.20,      # surface emissivity (0.1 bare alu, ~0.8 painted/anodized)
        "thermal_convection_front_pct": 100.0,  # front side convection, % of a fully exposed side
        "thermal_convection_back_pct": 100.0,   # back side convection, % of a fully exposed side
        "thermal_radiation_front_pct": 100.0,   # front side radiation, % of a fully exposed side
        "thermal_radiation_back_pct": 100.0,    # back side radiation, % of a fully exposed side
        "thermal_convection_mult": 1.0,  # convection calibration (tune on a real panel)
        "thermal_radiation_mult": 1.0,   # radiation calibration (tune on a real panel)
        "temp_map_enabled": True,  # background Temp Map calculation on/off
        # Power Limit: auto-dim overall brightness above the configured power
        "power_limit_enabled": False,  # Power Limit on/off
        "power_limit_w": 50.0,        # power limit, W (numeric)
        "power_limit_smooth": False,  # False = fast (hard) / True = smooth
        # Overheat Protection: per-zone dimming based on the thermal map
        "overheat_enabled": False,          # Overheat Protection on/off
        "overheat_max_temp_c": 60.0,        # "dimming starts at" temperature, °C
        "overheat_min_pct": 10.0,           # minimum zone brightness, % (floor)
        "overheat_focus_gamma": 2.0,        # solver effort concentration (γ)
        "overheat_zone_size": 1.0,          # zone block size, LEDs/zone (1 = 1×1 pixel)
        "overheat_floor_temp_c": 75.0,      # brightness reaches its min at this °C
    }


def _merge_led_settings_defaults(settings: dict, default: dict):
    """Fill missing per-stream LED setting keys (nested dict merge).

    Configs saved before a field was introduced keep working — e.g. the
    led_settings_window binds st[key] directly and would KeyError
    otherwise.
    """
    for skey in ("led_settings_s1", "led_settings_s2"):
        cur = settings.get(skey)
        if isinstance(cur, dict):
            for k2, v2 in default[skey].items():
                cur.setdefault(k2, v2)


def _convert_tk_values(settings: dict) -> dict:
    """Convert tkinter variable values to native JSON-serializable types."""
    def convert_value(val):
        if hasattr(val, 'get'):
            return val.get()
        return val

    def convert_dict(d):
        result = {}
        for k, v in d.items():
            if isinstance(v, dict):
                result[k] = convert_dict(v)
            elif isinstance(v, list):
                # Don't process dicts inside lists - they are already converted values
                result[k] = [convert_value(x) if hasattr(x, 'get') and not isinstance(x, dict) else x for x in v]
            else:
                result[k] = convert_value(v) if hasattr(v, 'get') and not isinstance(v, dict) else v
        return result

    return convert_dict(settings)


def save_settings_to_file(settings: dict, filepath: str = None):
    """Save settings to JSON file"""
    if filepath is None:
        filepath = CONFIG_FILE_PATH

    try:
        converted_settings = _convert_tk_values(settings)

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(converted_settings, f, indent=2, ensure_ascii=False)

        print(f"[OK] Settings saved to: {filepath}")
        return True
    except Exception as e:
        print(f"[ERROR] Failed to save settings: {e}")
        return False


def load_settings_from_file(filepath: str = None):
    """Load settings from JSON file. Returns dict or None on error"""
    if filepath is None:
        filepath = CONFIG_FILE_PATH

    try:
        if not os.path.exists(filepath):
            print(f"[INFO] Config file not found: {filepath} - using defaults")
            return get_default_settings()

        with open(filepath, encoding='utf-8') as f:
            settings = json.load(f)

        # Fill missing values with defaults
        default = get_default_settings()
        for key in default:
            if key not in settings:
                settings[key] = default[key]
        _merge_led_settings_defaults(settings, default)

        print(f"[OK] Settings loaded from: {filepath}")
        return settings
    except Exception as e:
        print(f"[ERROR] Failed to load settings: {e}")
        return get_default_settings()


def load_settings_json(filepath: str):
    """
    Load JSON file and return dict.
    Function for use in GUI when selecting a file.
    """
    if not os.path.exists(filepath):
        print(f"[ERROR] File not found: {filepath}")
        return None

    try:
        with open(filepath, encoding='utf-8') as f:
            settings = json.load(f)

        # Fill missing values with defaults
        default = get_default_settings()
        for key in default:
            if key not in settings:
                settings[key] = default[key]
        _merge_led_settings_defaults(settings, default)

        print(f"[OK] Settings loaded from: {filepath}")
        return settings
    except Exception as e:
        print(f"[ERROR] Failed to load settings: {e}")
        return None


def save_settings_json(settings: dict, filepath: str):
    """
    Save settings to JSON file.
    Function for use in GUI when selecting a file.
    """
    try:
        converted_settings = _convert_tk_values(settings)

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(converted_settings, f, indent=2, ensure_ascii=False)

        print(f"[OK] Settings saved to: {filepath}")
        return True
    except Exception as e:
        print(f"[ERROR] Failed to save settings: {e}")
        return None
