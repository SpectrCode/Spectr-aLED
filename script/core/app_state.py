"""Application state construction (refactoring wave 4, step 1).

Extracted from ``GPUCaptureApp`` (main.py).  Each function below receives the
app object and populates its attributes in-place.  The original methods on the
class (``_setup_window_geometry``, ``_init_core_state``, ... ``_init_custom_gamma``
and the Wave-3 controller block that used to live inline in ``__init__``) are now
one-line delegates that call these functions, so the class API is unchanged and
``main.py`` stays a thin composition root.

Ordering contract (must match the original ``__init__`` -- see bootstrap.py):

    setup_window_geometry
    init_core_state
    init_stream1_vars
    init_managers
    init_power_and_thermal_state
    init_stream2_state
    init_protocol_lut
    init_input_vars
    init_custom_gamma
    init_wave3        (pq_curves / lut_manager / pq_rgb_mode / pq_values_r/g/b)

The bootstrap constants that used to be ``main.py`` module globals (queue sizes,
black-detection thresholds, the shared WLED device list and the sACN availability
flag) are now passed in explicitly by the delegates, so ``main.py`` remains the
single source of truth for them.
"""

import os
import sys

# Make sibling modules importable regardless of the current working directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ctypes
import threading
import time
import tkinter as tk
from ctypes import windll
from queue import Queue

import numpy as np
from capture import capture_settings
from capture.capture_bridge import CaptureBridge
from capture.monitors import get_monitors_info
from core import stream_controller
from core.restart_manager import RestartManager
from core.settings import DEFAULT_CALIBRATION, TARGET_H, TARGET_W, default_led_settings
from core.settings_store import SettingsStore
from image import custom_gamma_state, lut_manager, pq_curve_state
from image.image_processor import ImageProcessor, generate_3d_lut, generate_pq_exponential
from image.pq_curve_state import PQ_NITS
from network import ddp_controller, wled_devices, wled_power
from network.ddp_controller import send_ddp
from network.senders import StreamSender
from network.wled_controller import WLEDController
from network.wled_manager import WLEDManager
from power import power_manager
from power.thermal_panel import ThermalController


def setup_window_geometry(app):
    """Window geometry: work-area detection, zoom and re-constrain (Windows)."""
    # Get work area (excluding taskbar) using SystemParametersInfoW
    try:
        SPI_GETWORKAREA = 0x0030

        class _RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        wa = _RECT()
        windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(wa), 0)
        work_x = wa.left
        work_y = wa.top
        work_w = wa.right - wa.left
        work_h = wa.bottom - wa.top
    except Exception:
        work_w, work_h, work_x, work_y = 1280, 680, 0, 0

    # Ensure minimum usable size
    work_w = max(work_w, 800)
    work_h = max(work_h, 500)

    # Set window to work area (excludes taskbar)
    app.root.geometry(f"{work_w}x{work_h}+{work_x}+{work_y}")

    # Maximize, then constrain to work area (Tkinter zoom can overflow under taskbar)
    try:
        app.root.state('zoomed')
        app.root.update_idletasks()
        # Re-constrain window to work area bounds after zoom
        hwnd = int(app.root.winfo_id())
        # SWP_NOZORDER | SWP_NOACTIVATE
        windll.user32.SetWindowPos(
            hwnd, 0, work_x, work_y, work_w, work_h, 0x0002 | 0x0010
        )
    except Exception:
        pass

def init_core_state(app):
    """Core state: color scheme, capture bridge, processor, window/background bookkeeping, tray probe."""
    # Color scheme (dark theme)
    app.colors = {
        "bg": "#1a1b26",
        "panel_bg": "#24283b",
        "accent": "#7aa2f7",
        "accent_hover": "#5d7fd0",
        "text_main": "#c0caf5",
        "text_dim": "#777c9e",
        "success": "#9ece6a",
        "warning": "#e0af68",
        "error": "#f7768e",
        "border": "#414868"
    }

    # === INIT MODULES ===
    try:
        app.bridge = CaptureBridge()
        # Single source of truth for the DLL lock: owned by the bridge,
        # exposed on the app for the legacy call sites
        app.dll_lock = app.bridge.lock
    except Exception as e:
        print(f"[ERROR] Failed to initialize bridge: {e}")
        app.bridge = None
        app.dll_lock = threading.Lock()

    app.wled_ctrl = WLEDController()
    app.processor = ImageProcessor()

    # === STATE VARIABLES ===
    app.frame_buffer = np.empty((TARGET_H, TARGET_W, 3), dtype=np.float32)

    # === WINDOW TRACKING (prevent multiple windows) ===
    app.calibration_window1 = None
    app.calibration_window2 = None
    app.pq_window = None
    app.custom_gamma_window_s1 = None
    app.custom_gamma_window_s2 = None
    app.mapping_window = None
    app.optimization_window = None

    # === SHADER OPTIMIZATION STATE ===
    app.shader_precision = {
        "coordinate": "fp32",
        "weights": "fp32",
        "color": "fp32",
        "accumulator": "fp32",
        "output": "fp32",
    }
    # Pixel limit: 0 = unlimited, >0 = max total source pixels to sample
    app.pixel_limit = 0
    # Coordinate recalculation mode: "frame" (every frame) or "once" (cached, 1 time)
    app.coordinate_recalc_mode = "once"

    # === BACKGROUND IMAGE REFERENCES (to prevent GC) ===
    app.main_window_bg = None
    app.pq_window_bg = None
    app.calibration_window1_bg = None
    app.calibration_window2_bg = None
    app.custom_gamma_s1_bg = None
    app.custom_gamma_s2_bg = None

    # Device info (no longer using torch)
    app.device = None

    # === SYSTEM TRAY SUPPORT ===
    app.tray_manager = None
    try:
        from pystray import Icon
        app.has_tray_support = True
    except ImportError:
        app.has_tray_support = False


def init_stream1_vars(app):
    """Stream 1 GUI variables, calibration, delays, per-device modes, FPS counters."""
    # === GUI VARIABLES (Stream 1) ===
    app.sdr_brightness = tk.IntVar(value=255)
    app.sdr_gamma = tk.DoubleVar(value=1.0)
    app.hdr_brightness = tk.IntVar(value=255)
    app.hdr_gamma = tk.DoubleVar(value=1.8)

    app.monitor_index = tk.IntVar(value=0)
    app.capture_fps = tk.StringVar(value="adaptive")  # "adaptive" | "24" | "30" | "60" | "120" | "144"
    app.wled_ip_var = tk.StringVar()
    # Support-block wallet string (data, not Tk widget): the Qt SupportBar
    # needs it even when the Tk main GUI tree was skipped (F2.1).
    app.usdt_wallet_address = "TYbZrXSy4v3gZRLcW7pYBsqNmKdjaQBrNh"
    app.running = True
    app.preview_enabled = False

    # DDP send loop control flags (for protocol switching)
    app.ddp_send_loop_running = True  # Controls whether DDP loops poll the queue
    app.tonemap_enabled = tk.BooleanVar(value=True)
    app.tonemap_strength = tk.DoubleVar(value=1.0)

    app.avg_nits = 0.0
    app.peak_nits = 0.0

    app.calibration_enabled = tk.BooleanVar(value=True)
    app.global_calibration = DEFAULT_CALIBRATION.copy()
    app.global_lut = generate_3d_lut(app.global_calibration, size=64)

    # === DELAY TRACKING ===
    app.last_frame_time = time.perf_counter()

    # === MAPPING ===
    app.global_indices = None
    app.exp_pixel_indices = None

    # === STREAM 1 STATE ===
    app.stream1_enabled = True

    # === PER-DEVICE SEND MODES ===
    # Maps IP -> "stream" (LIVE) | "pause" (freeze last frame) | "off" (no live)
    # Rebuilt in rebuild_master_mapping(), updated in set_dev_mode().
    app.dev_modes = {}

    # === STREAM 2 STATE ===
    app.stream2_enabled = False
    app.sdr_saturation_enabled = tk.BooleanVar(value=False)
    app.sdr_saturation = tk.DoubleVar(value=1.0)
    app.hdr_saturation_enabled = tk.BooleanVar(value=False)
    app.hdr_saturation = tk.DoubleVar(value=1.0)

    app.hdr_active = False

    # SDR gamma source switch ("stream" | "custom") — declared here (not in
    # the Tk panel) because the Qt shell has no Tk panels (F2.1); the Tk GUI
    # only binds a radiobutton to this variable.
    app.gamma_mode_sdr = tk.StringVar(value="stream")

    # Initial SDR panel highlighting (active by default)
    app.sdr_panel_highlight_color = "#9ece6a"
    app.hdr_panel_highlight_color = "#c0caf5"
    app.brightness_table = {"levels": [], "nits": []}

    app.target_w = tk.IntVar(value=TARGET_W)
    app.target_h = tk.IntVar(value=TARGET_H)
    app.streaming_enabled = False

    # === STREAM 2 VARIABLES ===
    app.clip_nits = tk.IntVar(value=1000)
    app.sdr_gamma_enabled = tk.BooleanVar(value=False)
    app.hdr_gamma_enabled = tk.BooleanVar(value=True)

    app.last_frame_id = 0
    app.capture_count = 0

    # Stream 2 specific
    app.exp_pixel_indices2 = None
    app.exp_led_indices2 = None
    app.scale_count = 0
    app.preview_count = 0
    app.first_stream_enabled = tk.BooleanVar(value=True)
    app.first_stream_enabled.trace_add("write", app.on_first_stream_toggle)

    # FPS counters
    app.capture_fps_real = 0
    app.preview_fps_real = 0
    app.last_fps_time = time.perf_counter()
    app.ddp_frame_count = 0
    app.ddp_fps_real = 0
    # E1.31 sACN frame counters - Stream 1
    app.sacn1_frame_count = 0
    app.sacn1_fps_real = 0

def init_managers(app, devices, sacn_available=False, sacn_modes=None):
    """Sub-managers: RestartManager, stream senders, WLED manager, settings store."""
    # Restart handling / DLL in-flight tracking: owned by RestartManager
    # (see restart_manager.py). State is exposed back to the app through
    # the capture_paused / dll_restarting / restart_requested properties.
    app.restart = RestartManager(app)

    # Stream senders (DDP / E1.31) - see senders.py
    app.senders = {
        1: StreamSender(app, 1, ddp_send=send_ddp),
        2: StreamSender(app, 2, ddp_send=send_ddp),
    }
    # WLED manager (device list, scan, OFF colors, ping thread, UI list)
    # - see wled_manager.py. Created before the UI is built, so the
    # update_wled_list() call during UI construction already works.
    app.WLED_DEVICES = devices
    app.wled = WLEDManager(
        app,
        sacn_available=sacn_available,
        sacn_device_modes=(sacn_modes if sacn_available else None),
    )
    # WLED device state (modes LIVE/PAUSE/OFF, mapping, master mapping
    # rebuild) - see wled_devices.py. Created before the UI is built, so
    # rebuild_master_mapping during construction already works.
    app.wled_devices = wled_devices.WLEDDeviceManager(app, devices)
    # WLED per-module power + online masks - see wled_power.py
    app.wled_power = wled_power.WLEDPower(app, devices)
    # Capture / resolution / FPS / monitors / DLL-params settings -
    # see capture_settings.py (step 3c)
    app.capture_settings = capture_settings.CaptureSettings(app)
    # Stream switching / UI<->stream param sync - see stream_controller.py (step 4a)
    app.stream_controller = stream_controller.StreamController(app)

    # Settings store (get_all_settings / apply_settings) - see settings_store.py
    # Created before the UI is built, so config loading in __init__ works.
    app.settings_store = SettingsStore(app, devices)


def init_power_and_thermal_state(app, devices, thermal_available=False):
    """LED power tracking, per-stream LED settings, thermal controller, overheat state."""
    # Mapping stats
    app.mapping_fps = {}
    app._sync_lock = False
    app.mapping_counts = {}
    app.dll_restarting = False
    app.last_ddp_frame = None
    app.capture_delay_ms = 0.0
    app.scale_delay_ms = 0.0

    # LED power consumption tracking
    # Per-stream LED settings (live-editable from the Power panel)
    app.led_settings_s1 = default_led_settings()
    app.led_settings_s2 = default_led_settings()
    # Power / overheat-protection controllers (logic in power_manager.py;
    # all runtime state stays on self so external modules keep working)
    app.power = power_manager.PowerCalculator(app)
    app.power_limit = power_manager.PowerLimitController(app, app.power)
    app.overheat = power_manager.OverheatController(app, app.power)
    app.led_power_s1 = {"leds": 0, "current_ma": 0.0, "power_w": 0.0}
    app.led_power_s2 = {"leds": 0, "current_ma": 0.0, "power_w": 0.0}
    # Real per-device power (computed from per-crystal brightness after mapping)
    # ip -> {"current_ma": float, "power_w": float}
    app.wled_dev_power = {}
    # "Last frame" snapshots for modules in PAUSE mode
    # ip -> (n, 3) float 0.0-1.0 (per-crystal brightness frozen on pause)
    app._dev_frozen_rgb = {}
    app._dev_frozen_streams = {}
    # Boolean masks of ONLINE device LEDs (aligned to exp_pixel_indices / exp_pixel_indices2)
    app.online_mask1 = None
    app.online_mask2 = None

    # === THERMAL MAP (background LED heat simulation) ===
    # Latest per-LED brightness (N, 3) 0..1, offline LEDs masked to 0
    app.thermal_frame_s1 = None
    app.thermal_frame_s2 = None
    # Live thermal models (keep accumulating heat between frames)
    # Thermal controller (model lifecycle, sim loop, Temp Map window) - see thermal_panel.py
    app.thermal = ThermalController(app, devices_provider=lambda: devices)
    app.thermal_model_s2 = app._create_thermal_model(2) if thermal_available else None

    # === OVERHEAT PROTECTION (per-zone dimming, async worker per stream) ===
    # _oh_px_sN  : per-LED-cell gain map (h, w) read by the pipeline
    # _oh_gain_sN: smoothed per-zone gains (Z,)
    # _oh_cache_sN: cached response matrix + zone geometry (fingerprinted)
    # _oh_stats_sN: latest prediction for the live readout
    app._oh_px_s1 = None
    app._oh_px_s2 = None
    app._oh_gain_s1 = None
    app._oh_gain_s2 = None
    app._oh_cache_s1 = None
    app._oh_cache_s2 = None
    app._oh_stats_s1 = None
    app._oh_stats_s2 = None

def init_stream2_state(app, capture_queue_size, ddp_queue_size, black_threshold, black_restart_delay):
    """Stream 2 state: queues, counters, SDR/HDR variables, aspect, black detection."""
    # Stream 2 specific - active stream selector
    app.active_stream = tk.IntVar(value=1)

    # Delays
    app.ddp_delay_ms = 0.0
    app.sacn_delay_ms = 0.0
    app.preview_delay_ms = 0.0
    app.calibration1_enabled = tk.BooleanVar(value=False)
    app.calibration2_enabled = tk.BooleanVar(value=False)

    # Queues for stream 2
    app.capture2_queue = Queue(maxsize=capture_queue_size)
    app.ddp2_queue = Queue(maxsize=ddp_queue_size)
    app.pipeline_delay_ms = 0.0

    # Stream 2 timing
    app.last_frame2_time = time.perf_counter()
    app.last_frame2_id = -1

    # Monitors info
    app.monitors = get_monitors_info()

    # Stream 2 resolution
    app.target2_w = tk.IntVar(value=120)
    app.global_calibration2 = DEFAULT_CALIBRATION.copy()
    app.global_lut2 = generate_3d_lut(app.global_calibration2, size=64)
    app.target2_h = tk.IntVar(value=68)

    app.second_stream_enabled = tk.BooleanVar(value=False)
    app.second_stream_enabled.trace_add("write", app.on_second_stream_toggle)

    # Stream 2 counters
    app.second_capture_count = 0
    app.second_fps_real = 0
    app.preview2_count = 0

    # Preview state for stream 2
    app.preview2_enabled = False

    # Stream 2 settings
    app.sdr2_brightness = tk.IntVar(value=255)
    app.sdr2_gamma = tk.DoubleVar(value=1.0)
    app.sdr2_gamma_enabled = tk.BooleanVar(value=False)
    app.sdr2_gamma_mode = tk.StringVar(value="stream")  # "stream" or "custom"
    app.sdr2_saturation_enabled = tk.BooleanVar(value=False)
    app.sdr2_saturation = tk.DoubleVar(value=1.0)

    app.hdr2_brightness = tk.IntVar(value=255)
    app.hdr2_gamma = tk.DoubleVar(value=1.8)
    app.hdr2_gamma_enabled = tk.BooleanVar(value=True)
    app.hdr2_saturation_enabled = tk.BooleanVar(value=False)
    app.hdr2_saturation = tk.DoubleVar(value=1.0)

    # Stream 2 delay
    app.pipeline2_delay_ms = 0.0

    # Aspect ratios
    app.aspect1 = tk.StringVar(value="full")
    app.aspect2 = tk.StringVar(value="full")

    # Black detection
    app.black_start_time = None
    app.black_threshold = black_threshold
    app.black_restart_delay = black_restart_delay
    app.last_frame2_valid = None

    # Stream 2 DDP
    app.last_ddp2_frame = None
    app.ddp2_frame_count = 0
    app.ddp2_fps_real = 0
    app.ddp2_delay_ms = 0.0
    app.last_ddp2_frame_time = 0.0
    # E1.31 sACN frame counters - Stream 2
    app.sacn2_frame_count = 0
    app.sacn2_fps_real = 0


def init_protocol_lut(app):
    """Protocol selection, sACN/DDP managers, ambi modes, external LUTs."""
    # === PROTOCOL SELECTION VARIABLES ===
    # Protocol selection - "DDP" or "E1.31"
    app.current_protocol = tk.StringVar(value="DDP")

    # E1.31 Stream Managers for each stream (created when protocol switches)
    app.sacn_manager1 = None
    app.sacn_manager2 = None

    # DDP Stream Managers (always active)
    app.ddp_manager1 = ddp_controller.StreamManager()
    app.ddp_manager2 = ddp_controller.StreamManager()

    # Protocol buttons references
    app.ddp_protocol_btn = None
    app.sacn_protocol_btn = None

    # Ambi modes
    app.ambi_mode1 = tk.StringVar(value="Matrix")
    app.ambi_mode2 = tk.StringVar(value="Matrix")

    # External LUTs
    app.external_lut_sdr_1 = None
    app.external_lut_hdr_1 = None
    app.external_lut_sdr_2 = None
    app.external_lut_hdr_2 = None

    # HDR tonemap mode
    app.hdr_tonemap_mode = tk.StringVar(value="pq")
    app.hdr_tonemap_mode.trace_add("write", app.update_hdr_mode_ui)

    # Processing backend ("cpu" | "gpu") for the native library
    # (spectr_proc.dll). The trace pushes every change into the bridge;
    # the bridge automatically falls back to CPU when D3D11/GPU is
    # unavailable or its self-test fails (see image/proc_bridge.py).
    app.processing_backend = tk.StringVar(value="cpu")

    def _push_processing_backend(*_args):
        try:
            from image.proc_bridge import set_backend
            active = set_backend(app.processing_backend.get())
            if hasattr(app, "_gs_backend_status_var"):
                try:
                    app._gs_backend_status_var.set(f"\u25cf Active: {active.upper()}")
                except Exception:
                    pass
        except Exception as e:
            print(f"[WARN] processing backend change failed: {e}")

    app.processing_backend.trace_add("write", _push_processing_backend)

    app.external_lut_enabled = tk.BooleanVar(value=False)

    # Auto-interpolation checkboxes (per stream, per mode)
    app.interp_sdr_1 = tk.BooleanVar(value=False)
    app.interp_hdr_1 = tk.BooleanVar(value=False)
    app.interp_sdr_2 = tk.BooleanVar(value=False)
    app.interp_hdr_2 = tk.BooleanVar(value=False)

    app.external_lut = None
    app.external_lut2 = None

def init_input_vars(app, capture_queue_size, ddp_queue_size, preview_queue_size):
    """Input (GUI) variables, debounce timers, NITS tracking, LUT sizes, stream variable dicts."""
    # === INPUT (GUI) VARIABLES ===
    app.input_target_w = tk.IntVar(value=TARGET_W)
    app.input_target_h = tk.IntVar(value=TARGET_H)

    app.input_target2_w = tk.IntVar(value=120)
    app.input_target2_h = tk.IntVar(value=68)

    # Debounce timers for real-time resolution apply
    app._res_debounce_s1 = None
    app._res_debounce_s2 = None

    # NITS tracking
    app.last_nits_ok_time = time.perf_counter()
    app.nits_zero_start = None
    # Limit label update frequency (not more than 4 times per second)
    app.last_nits_update_time = 0.0

    # LUT sizes
    app.lut_size1 = tk.IntVar(value=64)
    app.lut_size2 = tk.IntVar(value=64)

    # Compute target removed - no longer using torch

    # PQ RGB modes
    app.pq_rgb_mode1 = tk.StringVar(value="rgb")
    app.pq_rgb_mode2 = tk.StringVar(value="rgb")

    # Current PQ values
    app.global_lut = generate_3d_lut(
        app.global_calibration,
        size=app.lut_size1.get()
    )

    app.global_lut2 = generate_3d_lut(
        app.global_calibration2,
        size=app.lut_size2.get()
    )

    # === STREAM STATE ===
    app.stream1_vars = {
        "brightness_sdr": tk.IntVar(value=127),
        "gamma_sdr": tk.DoubleVar(value=0.8),
        "gamma_sdr_en": tk.BooleanVar(value=True),
        "sat_sdr_en": tk.BooleanVar(value=False),
        "sat_sdr": tk.DoubleVar(value=1.0),

        "brightness_hdr": tk.IntVar(value=255),
        "gamma_hdr": tk.DoubleVar(value=1.8),
        "gamma_hdr_en": tk.BooleanVar(value=True),
        "sat_hdr_en": tk.BooleanVar(value=False),
        "sat_hdr": tk.DoubleVar(value=1.0),
    }

    app.stream2_vars = {
        "brightness_sdr": tk.IntVar(value=127),
        "gamma_sdr": tk.DoubleVar(value=0.8),
        "gamma_sdr_en": tk.BooleanVar(value=True),
        "sat_sdr_en": tk.BooleanVar(value=False),
        "sat_sdr": tk.DoubleVar(value=1.0),

        "brightness_hdr": tk.IntVar(value=255),
        "gamma_hdr": tk.DoubleVar(value=1.8),
        "gamma_hdr_en": tk.BooleanVar(value=True),
        "sat_hdr_en": tk.BooleanVar(value=False),
        "sat_hdr": tk.DoubleVar(value=1.0),
    }

    # Preview FPS
    app.preview2_fps_real = 0
    app.preview2_queue = Queue(maxsize=preview_queue_size)

    # Monitor list
    app.monitor_list = [
        f"{i}: {m['name']} ({m['width']}x{m['height']})"
        for i, m in enumerate(app.monitors)
    ]

    # Initialize queues
    app.preview_frame = None
    app.preview_lock = threading.Lock()
    app.capture_queue = Queue(maxsize=capture_queue_size)
    app.ddp_queue = Queue(maxsize=ddp_queue_size)
    app.preview_queue = Queue(maxsize=preview_queue_size)

    # PQ Curve config
    app.pq_points = 64

    # zone distribution (higher density in shadows and midtones)
    app.pq_nits = np.array(PQ_NITS, dtype=np.float32)

    # Stream 1 PQ Curve settings (RGB)
    app.pq_curve_strength1 = tk.DoubleVar(value=3.0)
    app.pq_curve_bias1 = tk.DoubleVar(value=0.025)

    # Stream 1 PQ Curve settings (Mono - independent from RGB)
    app.pq_curve_strength_mono1 = tk.DoubleVar(value=3.0)
    app.pq_curve_bias_mono1 = tk.DoubleVar(value=0.025)

    # Stream 2 PQ Curve settings (RGB)
    app.pq_curve_strength2 = tk.DoubleVar(value=3.0)
    app.pq_curve_bias2 = tk.DoubleVar(value=0.025)

    # Stream 2 PQ Curve settings (Mono - independent from RGB)
    app.pq_curve_strength_mono2 = tk.DoubleVar(value=3.0)
    app.pq_curve_bias_mono2 = tk.DoubleVar(value=0.025)

    # Current PQ values (base curve for compatibility) - init with Stream 1 settings
    app.pq_values = generate_pq_exponential(
        strength=app.pq_curve_strength1.get(),
        points=app.pq_points
    )

    # Apply shadow bias to base curve
    app.pq_values = app.apply_shadow_bias_to_curve(app.pq_values, app.pq_curve_bias1.get())

    # PQ values - Stream 1 (initialize with base curve)
    app.pq_values_r1 = np.copy(app.pq_values)
    app.pq_values_g1 = np.copy(app.pq_values)
    app.pq_values_b1 = np.copy(app.pq_values)

    # PQ values MONO - Stream 1 (independent from R/G/B)
    app.pq_values_mono1 = np.copy(app.pq_values)

    # PQ values - Stream 2 (initialize with same base curve but will be independent)
    app.pq_values_r2 = np.copy(app.pq_values)
    app.pq_values_g2 = np.copy(app.pq_values)
    app.pq_values_b2 = np.copy(app.pq_values)

    # PQ values MONO - Stream 2 (independent from R/G/B)
    app.pq_values_mono2 = np.copy(app.pq_values)

    app.pq_sliders = []

def init_custom_gamma(app):
    """Custom gamma state (64-point curves, saved values, mode switch).

    See custom_gamma_state.CustomGammaState (wave 3). All arrays and Tk
    variables are still created on the app, so external modules
    (custom_gamma_s1/s2, stream_processor, settings_store) keep working.
    """
    app.custom_gamma = custom_gamma_state.CustomGammaState(app)


def init_wave3(app):
    """Wave-3 controllers + PQ GUI values.

    Must run AFTER ``init_input_vars`` (it reads ``app.pq_values``), and
    BEFORE ``build_gui``.  This used to be an inline block in ``__init__``
    between the ``_init_*`` calls and ``build_gui()``.
    """
    # Wave 3 controllers (custom gamma state is created inside
    # init_custom_gamma above); the state from the earlier _init_* steps
    # is already available at this point
    app.pq_curves = pq_curve_state.PQCurveState(app)
    app.lut_manager = lut_manager.LUTManager(app)

    # === INPUT (GUI) VARIABLES ===
    app.pq_rgb_mode = tk.StringVar(value="rgb")

    app.pq_values_r = app.pq_values.copy()
    app.pq_values_g = app.pq_values.copy()
    app.pq_values_b = app.pq_values.copy()
