"""
Main application file for GPU Capture + WLED
Combines all modules and launches the application"
"""

import sys
import os

# Windowless exe launched without a console (double-click) gets sys.stderr
# None; PySide6's Qt message handler writes every qWarning to sys.stderr and
# raises AttributeError into the CALLING code on None ("NoneType has no
# attribute 'write'") - which silently killed the tray SVG renderer and the
# tray restyle slot. Route both streams to devnull before any Qt import.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

# Add current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Mapping auto-save file - handled in maping.py module

import tkinter as tk
from tkinter import ttk
from ctypes import windll
import threading
import numpy as np
from queue import Queue, Empty, Full

# === THERMAL MODEL (background LED heat simulation) ===
# NOTE: the model classes are now used by thermal_panel.py; main.py only
# needs the availability flag.
try:
    from power import thermal_model  # noqa: F401
    THERMAL_AVAILABLE = True
except Exception:
    THERMAL_AVAILABLE = False

# === OVERHEAT PROTECTION (per-zone brightness limiting, async) ===
try:
    from power import overheat_protection as ohp
    OVERHEAT_AVAILABLE = True
except Exception:
    OVERHEAT_AVAILABLE = False

# System tray support for Windows

# === DPI Scaling Support for Windows ===
def enable_dpi_scaling():
    """Enable high resolution support (DPI scaling) for Windows.

    Roadmap T6/V10: PER_MONITOR_AWARE_V2 first — it is the context Qt 6
    demands, and whoever claims awareness first wins; the old system-aware
    call made every later Qt cycle log "SetProcessDpiAwarenessContext()
    failed: access denied"."""
    import ctypes
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 == (DPIHandle)-4
        if windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            windll.user32.SetProcessDPIAware()
        except Exception:
            pass

enable_dpi_scaling()

# === Enable process-wide dark title bar (Windows 10/11) ===
# Must be called BEFORE any windows are created.
# This calls SetPreferredAppMode(1) from uxtheme.dll which tells Windows
# to use dark caption buttons and dark title bars for ALL windows in this process.
# NOTE: SetPreferredAppMode is an UNDOCUMENTED export and is missing from
# uxtheme.dll on some Windows builds (e.g. Windows 11 25H2, build 26200).
# That is normal, not an error: the per-window DWM fallback (applied after
# deiconify()) darkens the title bar on those systems as well.
try:
    from gui.window_utils import (
        enable_process_dark_mode,
        set_window_dark_mode,
        process_dark_mode_export_present,
    )
    if enable_process_dark_mode():
        print("[OK] SetPreferredAppMode(1) succeeded - process-wide dark title bar enabled")
    elif not process_dark_mode_export_present():
        # Export is absent from this OS's uxtheme.dll - expected fallback
        print("[INFO] SetPreferredAppMode not exported by this uxtheme.dll - using per-window DWM dark mode (expected fallback)")
    else:
        print("[WARN] SetPreferredAppMode(1) returned an error - falling back to per-window DWM dark mode")
except Exception as e:
    print(f"[WARN] SetPreferredAppMode not available ({e}) - using per-window DWM dark mode")



# =============================================================================
# CONFIGURATION CONSTANTS (embedded - no external config file)
# =============================================================================

# === CAPTURE CONFIG ===
from core import i18n
from core.splash_screen import show_splash_screen
from core.tray import start_tray_icon

# === QUEUE SIZES ===
CAPTURE_QUEUE_SIZE = 2
PREVIEW_QUEUE_SIZE = 1
DDP_QUEUE_SIZE = 1

# === BLACK DETECTION ===
BLACK_THRESHOLD = 0.001
BLACK_RESTART_DELAY = 1.

from core.restart_manager import RestartManager
from network.senders import StreamSender
from power.thermal_panel import ThermalController
# WLED manager (device list, scan, OFF colors, ping) - see wled_manager.py
from network.wled_manager import WLEDManager, set_wled_ddp_mode, restore_wled
# Settings store (get_all_settings / apply_settings) - see settings_store.py
from core.settings_store import SettingsStore

# DDP transport is owned by ddp_controller (single socket for the app)
from network.ddp_controller import close_ddp_socket

# Import E1.31 sACN controller module
# NOTE: packet-building helpers (build_sacn_packet, socket access, universe
# constants) now live in senders.py; only the names still used by main.py
# are imported here.
try:
    from network.e131_controller import (
        StreamManager as E131StreamManager,
        DEVICE_MODES as sacn_device_modes,
        run_sacn_loop,
    )
    HAS_SACN = True
except ImportError:
    print("[WARN] e131_controller.py not found - sACN mode disabled")
    HAS_SACN = False

from image.image_processor import (
    apply_lut_generic,
    apply_ambilight,
    apply_saturation,
    apply_shadow_bias_to_curve,
)

# Pure image-processing math (step 1 of the main.py refactoring) - see processing.py
from image import processing
# Wave 2: capture loop / stream pipeline / master mapping math
from capture import capture_loop
from core import stream_processor
from mapping import master_mapping

# === REFACTORING WAVE 1 (extracted modules) ===
# Power / overheat-protection controllers (logic; state stays on app)
from power import power_manager
# Dark-themed dialogs (confirm + topmost file dialog) - see dialogs.py
from core import config_io
from gui import gui_widgets
from capture import resolution

# === REFACTORING WAVE 3 (extracted modules) ===
# WLED device state (modes LIVE/PAUSE/OFF, mapping, master mapping rebuild)
from network import wled_devices
# WLED per-module power + online masks (step 2)
from network import wled_power
# Capture / resolution / FPS / monitors / DLL-params settings (step 3c)
from capture import capture_settings
# UI panel helpers (HDR/SDR highlight, nits, FPS, Power panel rows; step 4b)
from gui import ui_panels
# Window openers + preview toggles (step 4c)
from gui import windows
# Application lifecycle: tray restore, exit, window event handlers (step 5)
from core import app_lifecycle
# Custom gamma state (64-point curves R/G/B/MONO per stream)
from image import custom_gamma_state
# PQ curve state (base curves, per-stream values, tonemap routing)
from image import pq_curve_state
# External LUT manager (npy/cube load + 256^3 interpolation)
from image import lut_manager



# Import mapping module
from mapping.maping import open_mapping_window

# Import custom gamma window modules
from image.custom_gamma_s1 import open_custom_gamma_menu_s1
from image.custom_gamma_s2 import open_custom_gamma_menu_s2

# Import preview loop modules
from image.preview_s1 import run_preview_loop as preview_s1_loop
from image.preview_s2 import run_preview2_loop as preview_s2_loop

# Import PQ curve editor modules
from image.pq_curve_editor_s1 import open_pq_curve_s1
from image.pq_curve_editor_s2 import open_pq_curve_s2

# Main window GUI builder (panel construction) - see gui_panels.py
from gui.gui_panels import build_main_gui

# === REFACTORING WAVE 4 (step 1) ===
# State construction (the __init__/_init_* bodies) and the composition
# root that sequences them - see app_state.py and bootstrap.py.
from core import app_state
import bootstrap
from gui import tk_helpers  # shared thread-safe Tk reads (see tk_helpers.py)



# Global variables for WLED devices and mapping
WLED_DEVICES = []

# DDP transport (socket + send_ddp) is owned by ddp_controller.py (imported above)




class GPUCaptureApp:
    """Main application class - combines all functions"""

    def __init__(self, root):
        # Composition root: all state construction + ordering lives in
        # bootstrap.py / app_state.py (refactoring wave 4, step 1).
        bootstrap.build(self, root)

    # ---- State construction (bodies in app_state.py) ----
    # Thin delegates: keep the class API stable while the real work lives in
    # app_state.py. `main.py` stays the source of truth for the bootstrap
    # globals (WLED_DEVICES, queue sizes, availability flags, ...).

    def _setup_window_geometry(self):
        """Window geometry (see app_state.setup_window_geometry)."""
        app_state.setup_window_geometry(self)

    def _init_core_state(self):
        """Core state (see app_state.init_core_state)."""
        app_state.init_core_state(self)

    def _init_stream1_vars(self):
        """Stream 1 variables (see app_state.init_stream1_vars)."""
        app_state.init_stream1_vars(self)

    def _init_managers(self):
        """Sub-managers (see app_state.init_managers)."""
        app_state.init_managers(self, WLED_DEVICES, HAS_SACN,
                                sacn_device_modes if HAS_SACN else None)

    def _init_power_and_thermal_state(self):
        """Power / thermal state (see app_state.init_power_and_thermal_state)."""
        app_state.init_power_and_thermal_state(self, WLED_DEVICES, THERMAL_AVAILABLE)

    def _init_stream2_state(self):
        """Stream 2 state (see app_state.init_stream2_state)."""
        app_state.init_stream2_state(
            self, CAPTURE_QUEUE_SIZE, DDP_QUEUE_SIZE,
            BLACK_THRESHOLD, BLACK_RESTART_DELAY,
        )

    def _init_protocol_lut(self):
        """Protocol / LUT state (see app_state.init_protocol_lut)."""
        app_state.init_protocol_lut(self)

    def _init_input_vars(self):
        """Input variables (see app_state.init_input_vars)."""
        app_state.init_input_vars(self, CAPTURE_QUEUE_SIZE, DDP_QUEUE_SIZE, PREVIEW_QUEUE_SIZE)

    def _init_custom_gamma(self):
        """Custom gamma state (see app_state.init_custom_gamma)."""
        app_state.init_custom_gamma(self)

    def _init_wave3(self):
        """Wave-3 controllers + PQ GUI values (see app_state.init_wave3)."""
        app_state.init_wave3(self)

    def build_gui(self):
        """Delegate: build the main window GUI (see gui_panels.build_main_gui)."""
        build_main_gui(self)

    def create_checkbox(self, parent, text, variable):
        """Create custom checkbox with modern design (see gui_widgets.py)."""
        return gui_widgets.create_checkbox(parent, text, variable, self.colors)

    def create_radiobutton(self, parent, text, variable, value, command=None):
        """Create custom radio button (see gui_widgets.py)."""
        return gui_widgets.create_radiobutton(parent, text, variable, value,
                                              self.colors, command=command)

    def create_checkbox_with_var(self, parent, text, variable):
        """Create checkbox with auto-update (see gui_widgets.py)."""
        return gui_widgets.create_checkbox_with_var(parent, text, variable)

    def create_color_control_row(self, parent, label_text, var, min_val, max_val, colors, resolution=1.0, on_change=None):
        """Create color control row (see gui_widgets.py)."""
        return gui_widgets.create_color_control_row(
            parent, label_text, var, min_val, max_val,
            colors, resolution=resolution, on_change=on_change
        )

    def apply_shadow_bias_to_curve(self, y: np.ndarray, bias: float) -> np.ndarray:
        """Apply shadow bias to PQ curve"""
        return apply_shadow_bias_to_curve(y, bias)

    def rebuild_pq_curve(self):
        """Initialize PQ curve values if uninitialized (see pq_curve_state)."""
        self.pq_curves.rebuild()

    def generate_pq_exponential(self, strength: float = 3.0, points: int = None) -> np.ndarray:
        """Generate PQ exponential curve (see pq_curve_state.PQCurveState.generate)."""
        return self.pq_curves.generate(strength=strength, points=points)

    def update_hdr_mode_ui(self, *args):
        # Delegate: UI panel helpers (see ui_panels.py)
        ui_panels.update_hdr_mode_ui(self, *args)


    def apply_pq_curve(self, hdr_tensor: np.ndarray, stream: int = 1) -> np.ndarray:
        """Apply PQ curve to HDR tensor (see pq_curve_state.PQCurveState.apply)."""
        return self.pq_curves.apply(hdr_tensor, stream=stream)

    def load_external_lut(self, stream: int = 1, mode: str = "SDR"):
        """Load external LUT file with topmost priority (see lut_manager)."""
        return self.lut_manager.load_external(stream, mode)

    def load_cube_lut(self, path: str) -> np.ndarray:
        """Load CUBE LUT file (see lut_manager.LUTManager)."""
        return self.lut_manager.load_cube(path)

    def interpolate_lut_to_256(self, stream: int = 1, mode: str = "SDR"):
        """Interpolate external LUT to 256^3 (see lut_manager.LUTManager)."""
        self.lut_manager.interpolate_to_256(stream, mode)

    def apply_ambilight(self, frame: np.ndarray, percent: float, power: float = 2.0) -> np.ndarray:
        """Apply Ambilight effect"""
        return apply_ambilight(frame, percent, power)

    def get_stream1_resolution(self) -> tuple:
        """Get Stream 1 resolution"""
        return self.target_w.get(), self.target_h.get()

    # ---- Restart state lives in RestartManager (restart_manager.py) ----
    @property
    def capture_paused(self):
        return self.restart.capture_paused

    @capture_paused.setter
    def capture_paused(self, value):
        self.restart.capture_paused = value

    @property
    def dll_restarting(self):
        return self.restart.dll_restarting

    @dll_restarting.setter
    def dll_restarting(self, value):
        self.restart.dll_restarting = value

    @property
    def restart_requested(self):
        return self.restart.restart_requested

    def request_restart(self, full: bool = False):
        """Delegate: request an async capture restart (see restart_manager)."""
        self.restart.request(full)

    def _restart_worker_loop(self):
        """Kept as a compatibility delegate; the worker now lives in RestartManager."""
        self.restart._worker_loop()

    def _tkget(self, var, fallback=0, retries: int = 0, retry_delay: float = 0.05):
        """Thread-safe read of a Tk variable from ANY thread.

        F0.3: served from the UiStateModel mirror when the variable is bound
        (no cross-thread Tk access at all); unknown variables keep the legacy
        tk_helpers.tk_get fallback with retries.
        """
        state = getattr(self, "state", None)
        if state is not None:
            return state.get_var(var, fallback=fallback, retries=retries,
                                 retry_delay=retry_delay)
        return tk_helpers.tk_get(var, fallback, retries, retry_delay)

    def _snapshot_target_state(self) -> tuple:
        """Fingerprint of all capture settings a restart must apply.

        Delegate: restart_manager.RestartManager.snapshot_state.
        """
        return self.restart.snapshot_state()

    def _dll_call_begin(self) -> bool:
        """Enter a DLL call region. Returns False if a restart is in progress."""
        return self.restart.call_begin()

    def _dll_call_end(self):
        """Leave a DLL call region."""
        self.restart.call_end()

    def _wait_dll_idle(self, timeout: float = 5.0) -> bool:
        """Wait until the capture thread is outside the DLL (bounded, no deadlocks)."""
        return self.restart.wait_idle(timeout)

    def _perform_restart(self):
        """Delegate: performs one full DLL restart (see RestartManager._perform)."""
        self.restart._perform()

    def recalc_resolution_stream2(self, retries: int = 100) -> tuple:
        # Delegate: capture settings (see capture_settings.py)
        return self.capture_settings.recalc_stream2(retries=retries)

    def parse_ratio(self, s: str) -> tuple:
        """Parse aspect ratio (see resolution.parse_ratio)."""
        return resolution.parse_ratio(s)

    def recalc_resolution_for_current_state(self, retries: int = 100) -> tuple:
        # Delegate: capture settings (see capture_settings.py)
        return self.capture_settings.recalc_current(retries=retries)

    def compute_aspect_adjusted(self, w: int, h: int, target_ratio: tuple) -> tuple:
        """Compute resolution with aspect ratio adjustment (math in resolution.py)."""

        idx = self._tkget(self.monitor_index, 0, retries=100)
        if not (0 <= idx < len(self.monitors)):
            idx = 0
        mon = self.monitors[idx]
        mon_ratio = mon["width"] / mon["height"]
        return resolution.compute_aspect_adjusted(w, h, target_ratio, mon_ratio)

    def _debounce_res_s1(self):
        # Delegate: capture settings (see capture_settings.py)
        self.capture_settings.debounce_s1()

    def _debounce_res_s2(self):
        # Delegate: capture settings (see capture_settings.py)
        self.capture_settings.debounce_s2()

    def apply_resolution(self):
        # Delegate: capture settings (see capture_settings.py)
        self.capture_settings.apply_resolution()

    def apply_second_resolution(self):
        # Delegate: capture settings (see capture_settings.py)
        self.capture_settings.apply_second_resolution()

    def _init_second_stream(self):
        # Delegate: stream switching (see stream_controller.py)
        self.stream_controller.init_second_stream()

    def on_first_stream_toggle(self, *args):
        # Delegate: stream switching (see stream_controller.py)
        self.stream_controller.first_toggle(*args)

    def open_global_calibration2(self):
        # Delegate: window openers (see windows.py)
        windows.open_global_calibration2(self)

    def get_active_params(self) -> dict:
        # Delegate: stream switching (see stream_controller.py)
        return self.stream_controller.active_params()

    def sync_ui_from_stream(self):
        # Delegate: stream switching (see stream_controller.py)
        self.stream_controller.sync_ui_from_stream()

    def push_ui_to_active_stream(self):
        # Delegate: stream switching (see stream_controller.py)
        self.stream_controller.push_ui_to_active_stream()

    def on_second_stream_toggle(self, *args):
        # Delegate: stream switching (see stream_controller.py)
        self.stream_controller.second_toggle(*args)

    def toggle_preview2(self):
        # Delegate: window openers (see windows.py)
        windows.toggle_preview2(self)

    def _on_preview_window_closed(self, stream):
        # Delegate: window openers (see windows.py)
        windows.on_preview_window_closed(self, stream)

    def open_global_calibration(self):
        # Delegate: window openers (see windows.py)
        windows.open_global_calibration(self)

    def open_shader_optimizer(self):
        # Delegate: window openers (see windows.py)
        windows.open_shader_optimizer(self)

    def open_global_settings(self):
        # Delegate: window openers (see windows.py)
        windows.open_global_settings(self)

    def on_gamma_mode_change(self):
        """Gamma mode change handler (see custom_gamma_state.CustomGammaState)."""
        self.custom_gamma.on_mode_change()

    def apply_led_calibration(self, tensor: np.ndarray) -> np.ndarray:
        """Apply LED calibration Stream 1"""
        return self._apply_led_calibration(
            tensor, "external_lut_hdr_1", "external_lut_sdr_1", self.global_lut)

    def apply_led_calibration2(self, tensor: np.ndarray) -> np.ndarray:
        """Apply LED calibration Stream 2"""
        return self._apply_led_calibration(
            tensor, "external_lut_hdr_2", "external_lut_sdr_2", self.global_lut2)

    def _apply_led_calibration(self, tensor: np.ndarray, hdr_attr: str,
                               sdr_attr: str, global_lut: np.ndarray) -> np.ndarray:
        """Shared calibration apply for one stream (LUT routing identical to
        the inline version that used to live here).

        External LUT (npy/cube) wins when enabled; otherwise the trilinear
        apply of the generated LUT (math lives in
        processing.apply_calibration_lut - identical to the inline trilinear
        interpolation that used to live in the app methods).
        """
        frame = np.clip(tensor, 0.0, 1.0)

        # Thread-safe read: this runs in a worker thread where a raw
        # tk.BooleanVar.get() raises "main thread is not in main loop" in
        # Qt mode (no Tk mainloop pumping). _tkget serves the UiStateModel
        # mirror (F0.3) — same idiom as the rest of stream_processor.
        if self._tkget(self.external_lut_enabled, False):
            lut = getattr(self, hdr_attr if self.hdr_active else sdr_attr)
            if lut is not None:
                return apply_lut_generic(frame, lut)

        return processing.apply_calibration_lut(frame, global_lut)

    def apply_saturation(self, tensor: np.ndarray, strength: float) -> np.ndarray:
        """Apply saturation"""
        return apply_saturation(tensor, strength)

    def push_latest(self, queue_obj: Queue, item):
        """Push latest element to queue"""
        try:
            while True:
                queue_obj.get_nowait()
        except Empty:
            pass

        try:
            queue_obj.put_nowait(item)
        except Full:
            pass

    def update_mode_highlight(self, hdr_active: bool):
        # Delegate: UI panel helpers (see ui_panels.py)
        ui_panels.update_mode_highlight(self, hdr_active)

    def update_nits_labels(self):
        # Delegate: UI panel helpers (see ui_panels.py)
        ui_panels.update_nits_labels(self)

    def toggle_stream(self, index: int):
        """Toggle stream for device (see wled_devices.WLEDDeviceManager)."""
        self.wled_devices.toggle_stream(index)

        # Button states are now managed per-device in update_wled_list()

    # =========================
    # PER-MODULE SEND MODE (LIVE / PAUSE / OFF)
    # =========================

    def cycle_dev_mode(self, dev):
        """Cycle module mode: LIVE (stream) -> PAUSE (last frame) -> OFF (no live)."""
        self.wled_devices.cycle_dev_mode(dev)

    def set_dev_mode(self, dev, mode):
        """Apply a send mode to one WLED module (see wled_devices.WLEDDeviceManager).

        stream - live mode: new frames are sent to this module;
        pause  - sending to this module is suspended, the WLED keeps
                 displaying the last received frame;
        off    - live mode is disabled on the WLED (live: False).
        """
        self.wled_devices.set_dev_mode(dev, mode)

    def _update_sacn_managers(self):
        """Update E1.31 stream managers (see wled_devices.WLEDDeviceManager)."""
        self.wled_devices.update_sacn_managers()

    def load_mapping_for_device(self, index: int, path=None):
        """Load mapping for device (see wled_devices.WLEDDeviceManager)."""
        self.wled_devices.load_mapping_for_device(index, path)

    # --- WLED manager delegates (see wled_manager.py) ---
    # The WLED manager was extracted to wled_manager.py; the app keeps thin
    # delegates so all existing call sites keep working.

    def update_wled_list(self):
        # Delegate: WLED manager (see wled_manager.py)
        return self.wled.update_wled_list()

    def scan_wled_devices(self):
        # Delegate: WLED manager (see wled_manager.py)
        return self.wled.scan_wled_devices()

    def add_wled_device_from_input(self):
        # Delegate: WLED manager (see wled_manager.py)
        return self.wled.add_wled_device_from_input()

    def _push_off_color(self, ip: str):
        # Delegate: WLED manager (see wled_manager.py)
        return self.wled._push_off_color(ip)

    def _get_off_color(self, ip):
        # Delegate: WLED manager (see wled_manager.py)
        return self.wled._get_off_color(ip)

    def _apply_settings_color_to_all_wled(self):
        # Delegate: WLED manager (see wled_manager.py)
        return self.wled._apply_settings_color_to_all_wled()

    def _send_sacn_frame(self, ip: str, rgb_data: bytes, led_count: int, seq_counters: dict):
        """Delegate: E1.31 sACN frame send (see senders.py)."""
        return self.senders[1].send_sacn_frame(ip, rgb_data, led_count, seq_counters)

    def ddp_send_loop(self):
        """Delegate: Stream 1 unified DDP/sACN send loop (see senders.StreamSender)."""
        self.senders[1].run()

    def ddp2_send_loop(self):
        """Delegate: Stream 2 unified DDP/sACN send loop (see senders.StreamSender)."""
        self.senders[2].run()

    def _update_dev_power(self, stream: int, mapped_rgb_full):
        # Delegate: WLED per-module power (see wled_power.py)
        self.wled_power.update(stream, mapped_rgb_full)

    def _merge_dev_power(self, stream: int, new_values: dict) -> dict:
        # Delegate: WLED per-module power (see wled_power.py)
        return self.wled_power.merge(stream, new_values)

    def _mode_adjusted_rgb(self, mapped_rgb, stream: int) -> np.ndarray:
        # Delegate: WLED per-module power (see wled_power.py; math in
        # processing.mode_adjusted_rgb)
        return self.wled_power.mode_adjusted_rgb(mapped_rgb, stream)

    def rebuild_master_mapping(self):
        """Rebuild master mapping (see wled_devices.WLEDDeviceManager)."""
        self.wled_devices.rebuild_master_mapping()

    def _refresh_online_masks(self):
        # Delegate: WLED per-module power (see wled_power.py)
        self.wled_power.refresh_online_masks()

    def apply_phys_lin_tonemap(self, tensor: np.ndarray, gamma: float,
                               gamma_enabled: bool, stream: int = 1) -> dict:
        """Apply physical linear tone mapping (see pq_curve_state.PQCurveState)."""
        return self.pq_curves.tonemap(tensor, gamma, gamma_enabled, stream=stream)

    def capture_loop(self):
        """Frame capture stream (see capture_loop.run_capture_loop)."""
        return capture_loop.run_capture_loop(self)

    def apply_custom_gamma_to_tensor(self, tensor: np.ndarray, stream: int = 1) -> np.ndarray:
        """Apply custom gamma to tensor (see custom_gamma_state.CustomGammaState)."""
        return self.custom_gamma.apply_to_tensor(tensor, stream=stream)

    def process_loop(self):
        """Process stream for Stream 1 (pipeline in stream_processor.py)."""
        stream_processor.run_process_loop(self, 1)

    def process2_loop(self):
        """Process stream for Stream 2 (pipeline in stream_processor.py)."""
        stream_processor.run_process_loop(self, 2)

    def on_capture_fps_change(self, event=None):
        # Delegate: capture settings (see capture_settings.py)
        self.capture_settings.on_capture_fps_change(event)

    def _get_capture_fps_value(self) -> int:
        # Delegate: capture settings (see capture_settings.py)
        return self.capture_settings.get_fps_value()

    def _apply_capture_fps_to_dll(self):
        # Delegate: capture settings (see capture_settings.py)
        self.capture_settings.apply_fps_to_dll()

    def _push_shader_params_to_dll(self):
        # Delegate: capture settings (see capture_settings.py)
        self.capture_settings.push_shader_params_to_dll()

    def _apply_optimization_to_dll(self):
        # Delegate: capture settings (see capture_settings.py)
        self.capture_settings.apply_optimization_to_dll()

    def _get_active_monitor_name(self) -> str:
        # Delegate: capture settings (see capture_settings.py)
        return self.capture_settings.get_active_monitor_name()

    def _resolve_monitor_index_by_name(self, name: str) -> int:
        # Delegate: capture settings (see capture_settings.py)
        return self.capture_settings.resolve_monitor_index_by_name(name)

    def on_monitor_change(self, event=None):
        # Delegate: capture settings (see capture_settings.py)
        self.capture_settings.on_monitor_change(event)

    def refresh_monitors(self, event=None):
        # Delegate: capture settings (see capture_settings.py)
        self.capture_settings.refresh_monitors(event)

    def toggle_preview(self):
        # Delegate: window openers (see windows.py)
        windows.toggle_preview(self)

    def update_fps_counters(self):
        # Delegate: UI panel helpers (see ui_panels.py)
        ui_panels.update_fps_counters(self)

    def save_config_default(self):
        """Save default config to app_config.json with dark confirmation dialog (see config_io.py)."""
        config_io.save_config_default(self)

    def load_config_default(self):
        """Load default config from app_config.json (see config_io.py)."""
        config_io.load_config_default(self)

    def save_config_as(self):
        """Save config with file selection (topmost priority, see config_io.py)."""
        config_io.save_config_as(self)

    def load_config_from(self):
        """Load config with file selection (topmost priority, see config_io.py)."""
        config_io.load_config_from(self)

    def check_for_updates(self):
        """Open GitHub releases page in browser to check for updates"""
        import webbrowser
        github_url = "https://github.com/SpectrCode/Spectr-aLED"
        try:
            webbrowser.open(github_url)
            print(f"[INFO] Opening GitHub: {github_url}")
        except Exception as e:
            print(f"[ERROR] Failed to open browser: {e}")

    def map_mapping_button(self):
        # Delegate: WLED manager (see wled_manager.py)
        self.wled.map_mapping_button()

    def _connect_wled_device(self, dev: dict) -> bool:
        # Delegate: WLED manager (see wled_manager.py)
        return self.wled._connect_wled_device(dev)

    def start_wled_ping_thread(self):
        # Delegate: WLED manager (see wled_manager.py)
        return self.wled.start_wled_ping_thread()

    def get_all_settings(self):
        """Get all current settings as dictionary"""
        # Delegate: settings store (see settings_store.py)
        return self.settings_store.get_all_settings()

    def apply_settings(self, settings: dict):
        """Apply settings from dictionary"""
        # Delegate: settings store (see settings_store.py)
        self.settings_store.apply_settings(settings)

    def start_threads(self):
        """Start processing threads after creating mainloop.

        Idempotent: preview/stream threads are process-level (roadmap S2),
        a Qt<->Tk fallback re-entry must not spawn a second consumer of any
        queue (preview queue would get two HighGUI/Qt readers otherwise).
        """
        if getattr(self, "_threads_started", False):
            return
        self._threads_started = True
        print("[INFO] Starting processing threads...")

        # Start WLED ping monitoring thread for offline devices (10s interval)
        self.start_wled_ping_thread()

        if self.bridge:
            threading.Thread(target=self.capture_loop, daemon=True).start()
        threading.Thread(target=self.process_loop, daemon=True).start()

        # Stream 2 threads
        threading.Thread(target=preview_s2_loop, args=(self, self._on_preview_window_closed), daemon=True).start()
        if self.bridge:
            threading.Thread(target=self.process2_loop, daemon=True).start()

        # Start appropriate send loop based on protocol
        protocol = self.current_protocol.get()
        if protocol == "E1.31" and HAS_SACN:
            print("[INFO] Starting E1.31 sACN mode...")

            # Initialize E1.31 managers for both streams
            self.sacn_manager1 = E131StreamManager()
            self.sacn_manager2 = E131StreamManager()

            # Update managers with current device mappings
            self._update_sacn_managers()

            # Start E1.31 send loops
            thread1 = threading.Thread(
                target=run_sacn_loop,
                args=(self.sacn_manager1, self.ddp_queue, 1),
                daemon=True
            )
            thread2 = threading.Thread(
                target=run_sacn_loop,
                args=(self.sacn_manager2, self.ddp2_queue, 2),
                daemon=True
            )
            thread1.start()
            thread2.start()

            # Store threads for cleanup
            self._sacn_threads = [thread1, thread2]

            print("[OK] E1.31 sACN mode enabled")
        else:
            print("[INFO] Starting DDP mode...")
            # Start DDP send loops
            threading.Thread(target=self.ddp_send_loop, daemon=True).start()
            threading.Thread(target=preview_s1_loop, args=(self, self._on_preview_window_closed), daemon=True).start()

            threading.Thread(target=self.ddp2_send_loop, daemon=True).start()

        # Background thermal simulation (heating / heat accumulation / cooling)
        # Runs from the very start of the application, in the background
        if THERMAL_AVAILABLE:
            threading.Thread(target=self._thermal_loop, args=(1,), daemon=True).start()
            threading.Thread(target=self._thermal_loop, args=(2,), daemon=True).start()
            print("[OK] Thermal simulation threads started (S1, S2)")

        # Background overheat-protection controllers (async per-zone dimming)
        if THERMAL_AVAILABLE and OVERHEAT_AVAILABLE:
            threading.Thread(target=self._oh_loop, args=(1,), daemon=True).start()
            threading.Thread(target=self._oh_loop, args=(2,), daemon=True).start()
            print("[OK] Overheat protection controllers started (S1, S2)")

    def copy_wallet_address(self):
        """Copy USDT TRC20 wallet address to clipboard"""
        try:
            # Clear clipboard and append wallet address
            self.root.clipboard_clear()
            self.root.clipboard_append(self.usdt_wallet_address)
            print(f"[INFO] Wallet address copied: {self.usdt_wallet_address}")

            # Show temporary notification on the copy button itself
            original_text = self.copy_btn.cget("text")
            self.copy_btn.config(text="Copied!", state="disabled")

            # Reset after 2 seconds
            def reset_button():
                self.copy_btn.config(text=original_text, state="normal")

            self.root.after(2000, reset_button)
        except Exception as e:
            print(f"[ERROR] Failed to copy wallet address: {e}")

    # =========================
    # POWER PANEL: LED SETTINGS + TEMP MAP
    # =========================
    def _led_settings(self, stream: int) -> dict:
        """Per-stream LED settings dict (live). Delegate: power_manager.PowerCalculator."""
        return self.power.led_settings(stream)

    def _zero_led_power(self, stream: int) -> dict:
        """Zero power state for a stream. Delegate: power_manager.PowerCalculator."""
        return self.power.zero_led_power()

    def _compute_led_power(self, mapped_rgb, stream: int) -> dict:
        """
        Compute current / power for one stream (see power_manager.PowerCalculator).

        - mapped_rgb: (N, 3) float array, 0.0-1.0 per channel
        - current_ma : total load current INCLUDING MCU, WITHOUT PSU loss
        - power_w    : supply power INCLUDING PSU + wire losses
        """
        return self.power.compute_led_power(mapped_rgb, stream)

    # ========================================================
    # POWER LIMIT — automatic dimming of overall brightness when the
    # stream's power exceeds the configured limit (W).
    # Full documentation (k formula, fast/smooth response modes) — see
    # power_manager.PowerLimitController (refactoring wave 1).
    # ========================================================

    def _apply_power_limit(self, tensor_wled, stream: int):
        """Scale the final frame down so the stream stays under its power limit.

        Delegate: power_manager.PowerLimitController (runtime state
        _pl_factor_sN / _pl_last_ts_sN stays on self).
        """
        return self.power_limit.apply(tensor_wled, stream)

    # ========================================================
    # OVERHEAT PROTECTION — per-zone brightness limiting
    # (LED Settings → Overheat Protection).
    # Full documentation (dimming law, zonation, R-matrix solver) — see
    # power_manager.OverheatController (refactoring wave 1).
    # Runtime state (_oh_px_sN, _oh_gain_sN, _oh_cache_sN, _oh_stats_sN)
    # stays on self: led_settings_window.py reads it directly.
    # ========================================================

    def _oh_ensure_state(self, stream: int):
        """Build (or return cached) per-zone thermal state. Delegate: power_manager.OverheatController."""
        return self.overheat.ensure_state(stream)

    def _oh_publish_px(self, stream: int, state: dict, g):
        """Publish the per-LED-cell gain map (h, w) used by the pipeline. Delegate: power_manager.OverheatController."""
        self.overheat.publish_px(stream, state, g)

    def _oh_zone_temps_from_map(self, stream: int, state: dict):
        """Read the LIVE zone temperatures from the Temp Map. Delegate: power_manager.OverheatController."""
        return self.overheat.zone_temps_from_map(stream, state)

    def _oh_loop(self, stream: int):
        """Background overheat-protection controller for one stream.

        Delegate: power_manager.OverheatController.loop (async,
        never blocks the capture / DDP pipeline).
        """
        self.overheat.loop(stream)

    def _apply_overheat_protection(self, tensor_wled, stream: int):
        """Apply the per-zone overheat-protection gain to the final frame.

        Delegate: power_manager.OverheatController.apply (a single
        vectorized multiply, no-op when protection is off).
        """
        return self.overheat.apply(tensor_wled, stream)

    def _on_led_setting_change(self, stream: int, key: str, var):
        # Delegate: UI panel helpers (see ui_panels.py)
        ui_panels.on_led_setting_change(self, stream, key, var)

    def _create_temp_row(self, parent, stream: int):
        # Delegate: UI panel helpers (see ui_panels.py)
        return ui_panels.create_temp_row(self, parent, stream)

    def update_gui_fps(self, gen=None):
        # F6: the ticker chain stops itself while the Tk toolkit is parked
        # (Qt owns the screen — the bridge pump renders the same metrics,
        # H4) and is restarted by hotswap.reenter_tk under a fresh
        # generation; stale after-queue entries drop out on gen mismatch.
        if gen is not None and gen != self._fps_gen:
            return
        if self.ui_backend_framework != "tkinter":
            return
        ui_panels.update_gui_fps(self)
        ui_panels.update_power_labels(self)
        self.root.after(200, self.update_gui_fps, self._fps_gen)

    def open_led_settings(self, stream: int):
        # Delegate: window openers (see windows.py)
        windows.open_led_settings(self, stream)

    # =========================
    # THERMAL MAP (background LED heat simulation)
    # =========================
    # ---- Thermal model / Temp Map (see thermal_panel.py) ----
    def _stream_grid_size(self, stream: int):
        """Delegate: matrix grid size in LED cells (see ThermalController)."""
        return self.thermal.grid_size(stream)

    def _create_thermal_model(self, stream: int):
        """Delegate: create a thermal model (see ThermalController)."""
        return self.thermal.create_model(stream)

    def _apply_thermal_positions(self, model, stream: int):
        """Delegate: set LED positions (see ThermalController)."""
        self.thermal.apply_positions(model, stream)

    def _rebuild_thermal(self, stream: int):
        """Delegate: (re)create the thermal model (see ThermalController)."""
        self.thermal.rebuild(stream)

    def _carry_over_thermal_state(self, old, new):
        """Delegate: carry over temperature state (see ThermalController)."""
        self.thermal.carry_over(old, new)

    def _thermal_loop(self, stream: int):
        """Delegate: background thermal simulation (see ThermalController)."""
        self.thermal.loop(stream)

    def open_temp_map(self, stream: int):
        # Delegate: window openers (see windows.py)
        windows.open_temp_map(self, stream)

    def _render_temp_map(self, canvas, stats, legend_label, model, holder):
        """Delegate: draw the temperature map (see ThermalController)."""
        self.thermal.render_map(canvas, stats, legend_label, model, holder)

    def _thermal_reset(self, stream: int):
        """Delegate: reset the thermal state to ambient (see ThermalController)."""
        self.thermal.reset(stream)

    def restore_from_tray(self):
        # Delegate: application lifecycle (see app_lifecycle.py)
        app_lifecycle.restore_from_tray(self)

    def _do_restore_from_tray(self):
        # Delegate: application lifecycle (see app_lifecycle.py)
        app_lifecycle.do_restore_from_tray(self)

    def exit_application(self):
        # Delegate: application lifecycle (see app_lifecycle.py)
        app_lifecycle.exit_application(self)


def _load_ui_shell():
    """Read the Qt shell state file (written by QtBridge on exit): the chosen
    ui_framework + persisted shell keys, roadmap F2.7/S5. Returns (framework,
    data); framework is None when no state file exists yet (fresh install ->
    main() applies the pyside6 default), data is {}. utf-8-sig: tolerate a
    BOM (external editors) — a failed read would silently reset every shell
    key to default."""
    try:
        import json
        from path_utils import resolve_config_path
        with open(resolve_config_path("ui_shell.json"),
                  encoding="utf-8-sig") as f:
            data = json.load(f)
        return str(data.get("ui_framework", "")).lower() or None, data
    except Exception:
        return None, {}


def _main_qt(shell_data):
    """Qt standalone mode (roadmap F2 + F6): core boots with build_gui=False,
    the Tk root is a hidden carrier (V32 — the Tcl interpreter that owns all
    variables lives for the whole process), hotswap.run_framework_loop owns
    the toolkit switching from here on (5.4)."""
    # D3D11 driver on this class of Windows hosts rejects the DXBC bundles qsb
    # emits for Qt 6.11 (CreatePixelShader E_INVALIDARG) -> every ShaderEffect
    # is silently dropped, D9 auras included. The OpenGL RHI loads the same
    # shaders through their GLSL 440 variant (tools/gen_shaders.py), so Qt
    # Quick renders via GL here; setdefault keeps manual override possible.
    if sys.platform == "win32":
        os.environ.setdefault("QSG_RHI_BACKEND", "opengl")
    import bootstrap
    from facade.ui_facade import attach_phase0_layer

    # Quick launch mode (Settings > Quick launch, persisted in ui_shell.json):
    # skip every launch-time preview surface — the Tk image splash below, the
    # in-shell splash overlay (Shell.qml bootShow) and the preview dock
    # restore further down. The mode survives restarts (restored key + early
    # read from ui_shell.json).
    quick_launch = bool(shell_data.get("quick_launch", False))

    # Same image splash as the Tk launch order (main.png, blocking): the
    # splash builds its own short-lived tk.Tk() root and destroys it before
    # the carrier root below (identical sequence to the tkinter path). Skipped
    # in headless selftests/quiet mode so CI boots stay fast and windowless.
    if not quick_launch and not (os.environ.get("SPECTR_QUIET") or os.environ.get("SPECTR_QT_SELFTEST")):
        print("[INFO] Starting splash screen...")
        if show_splash_screen(image_path="main.png", duration_ms=5000):
            print("[INFO] Splash screen finished, booting Qt shell...")

    root = tk.Tk()          # headless Tk carrier: variables/traces need a root
    root.withdraw()
    app = GPUCaptureApp.__new__(GPUCaptureApp)
    bootstrap.build(app, root, build_gui=False)
    # _setup_window_geometry() calls state('zoomed'), which re-shows a
    # withdrawn root — in Qt mode the carrier must stay hidden (the visible
    # "white window" bug) and nobody pumps its mainloop.
    root.withdraw()

    facade, _tk_backend = attach_phase0_layer(app)

    # Gate the Tk-`after` paths in worker loops BEFORE any thread starts:
    # preview/stream threads check preview_host and would otherwise hit the
    # unpumped Tk root in their first cycle ("main thread is not in main loop").
    app.preview_host = "qt"

    # restore persisted shell keys (K5/S5). active_page is intentionally
    # NOT restored on fresh launch: Qt mode always opens on Capture.
    # (In-process Tk<->Qt swaps keep the current page — the shell state
    # survives in the shared UiStateModel.)
    for key in ("nav_collapsed", "dock_visible", "dock_stream",
                "color_revealed", "theme_mode", "backdrop", "backdrop_mode",
                "grain", "page_shaders", "motion_reduced",
                "glass_bars", "custom_titlebar", "theme_preset", "theme_hue",
                "quick_launch"):
        if key in shell_data:
            app.state.set(f"shell.{key}", shell_data[key])
    if isinstance(shell_data.get("tab_state"), dict):
        app.state.set("shell.tab_state", shell_data["tab_state"])
    if quick_launch:
        # previews stay closed regardless of how the last session ended
        app.state.set("shell.dock_visible", False)
    app.state.set("shell.ui_framework", "pyside6")
    app.ui_backend_framework = "pyside6"

    ui_shell_quiet = bool(os.environ.get("SPECTR_QUIET"))

    if os.environ.get("SPECTR_QT_SELFTEST"):
        # CI smoke: boot the shell, pump a few frames, report and quit.
        # SPECTR_QT_TOUR=1 additionally visits all 11 pages (lazy-load
        # coverage) before quitting. The loop hook fires after every Qt
        # boot and is cleared after first use.
        from PySide6.QtCore import QTimer
        t0 = __import__("time").perf_counter()

        def _tour_page(qtb, pid):
            qtb.window.setPage(pid)

        def _hook(qtb):
            tour_pages = ("sdr", "hdr", "calibration", "wled", "power",
                          "settings", "info", "gamma", "hdrpq", "mapping",
                          "capture")

            def _selftest():
                ms = (__import__("time").perf_counter() - t0) * 1000.0
                win = qtb.window
                print(f"[SELFTEST] shell booted, visible={win.isVisible()}, "
                      f"title='{win.title()}', boot_ms={ms:.0f}")
                qtb.bridge.requestExit()

            if os.environ.get("SPECTR_QT_TOUR"):
                def _run_tour():
                    for delay, pid in enumerate(tour_pages, start=1):
                        QTimer.singleShot(delay * 350,
                                          lambda p=pid: _tour_page(qtb, p))
                    QTimer.singleShot(350 * len(tour_pages) + 600,
                                      lambda: print("[TOUR] all pages visited"))
                QTimer.singleShot(600, _run_tour)
                QTimer.singleShot(350 * len(tour_pages) + 1500, _selftest)
            else:
                QTimer.singleShot(2500, _selftest)
        app._after_qt_boot = _hook

    from facade.hotswap import run_framework_loop
    try:
        run_framework_loop(app, facade, "pyside6", quiet=ui_shell_quiet)
    finally:
        _final_cleanup(app)


def _final_cleanup(app):
    """Shared end-of-process cleanup (both launch orders)."""
    from image.image_processor import shutdown_lut_pool
    shutdown_lut_pool()
    if not getattr(app, "_settings_color_applied_on_exit", False):
        try:
            app._apply_settings_color_to_all_wled()
        except Exception as e:
            print(f"[WARN] Failed to apply settings colors on exit: {e}")
    close_ddp_socket()
    _purge_mapping_autosave()


def _purge_mapping_autosave():
    """Mapping autosave is session-scoped (both toolkits): the file is
    removed at the end of every run, so the next launch starts empty.
    Called on exit and defensively at startup (covers hard crashes)."""
    try:
        import path_utils
        mapping_path = os.path.join(path_utils.get_script_dir(),
                                    "mapping_data.json")
        if os.path.exists(mapping_path):
            os.remove(mapping_path)
            print("[INFO] Deleted mapping_data.json")
    except OSError as e:
        print(f"[WARN] Failed to delete mapping_data.json: {e}")


def main():
    """Application entry point (F6): one boot order, one loop — the
    hot-swap engine (facade/hotswap.run_framework_loop) switches the
    toolkit in place without restarting the process (5.2/5.4)."""
    # A new process is a new mapping session: drop any leftover autosave
    _purge_mapping_autosave()
    # Persisted UI language — applied BEFORE any window is built (both
    # toolkits read core/i18n; Tk tree + QML L-map translate from here).
    i18n.init_from_config()
    # Qt mode: --ui=pyside6 in argv or ui_framework from ui_shell.json (F2);
    # with no saved choice yet (fresh install) the PySide6 shell is the
    # default — an unavailable PySide6 still falls back to tkinter below.
    framework = None
    for i, a in enumerate(sys.argv):
        if a == "--ui" and i + 1 < len(sys.argv):
            framework = sys.argv[i + 1].lower()
        elif a.startswith("--ui="):
            framework = a.split("=", 1)[1].lower()
    saved_framework, shell_data = _load_ui_shell()
    if framework is None:
        framework = saved_framework or "pyside6"

    ui_quiet = bool(os.environ.get("SPECTR_QUIET"))

    if framework == "pyside6":
        try:
            from backends.qt.backend import qt_importable
            if qt_importable():
                _main_qt(shell_data)
                return
            print("[ERROR] PySide6 not importable; using tkinter")
        except Exception as e:
            print(f"[ERROR] pyside6 mode unavailable ({e}); using tkinter")

    # First show splash screen — skipped in Quick launch mode (Settings >
    # Quick launch): the app opens immediately, without launch previews.
    if not bool(shell_data.get("quick_launch", False)):
        print("[INFO] Starting splash screen...")
        if show_splash_screen(image_path="main.png", duration_ms=5000):
            print("[INFO] Splash screen finished, creating main window...")

    # Create main window after splash screen closes (hidden initially to prevent white flash)
    root = tk.Tk()

    # === SET WINDOW ICON IMMEDIATELY (critical for taskbar icon on Windows 10/11) ===
    # Must be called right after Tk() creation, before withdraw() or any other
    # config (icon setup itself lives in windows.set_window_icon).
    windows.set_window_icon(root)

    # Hide window during initialization to prevent empty/white window flash
    root.withdraw()

    hwnd = root.winfo_id()
    set_window_dark_mode(hwnd)

    # DPI awareness was already enabled once, at import time (enable_dpi_scaling)

    # Set dark theme for entire program
    try:
        style = ttk.Style()
        style.theme_use("clam")

        # Dark theme color settings for Windows (if supported)
        root.configure(bg="#1a1b26")
    except Exception:
        pass

    # === APPLY DARK TITLE BAR TO MAIN WINDOW ===
    # Apply dark mode title bar using Windows DWM API
    try:
        hwnd = int(root.winfo_id())
        set_window_dark_mode(hwnd)  # Enable dark title bar
    except Exception:
        pass  # Dark mode not supported on older Windows versions

    # === WINDOW CONFIGURATION WITH ADAPTIVE RESIZING ===
    # Set minimum window size for usability
    root.minsize(800, 600)

    # Enable scaling on window resize
    root.columnconfigure(0, weight=1)
    root.rowconfigure(0, weight=1)

    # Note: No modern title bar applied - using default Tkinter window style

    app = GPUCaptureApp(root)

    # === Phase 0 (F0.1-F0.4): state / facade / switcher / TkBackend ===
    # The Tk variables stay authoritative on screen; the model mirrors them
    # via write-traces (see script/state/ui_state.py).
    from facade.ui_facade import attach_phase0_layer

    facade, tk_backend = attach_phase0_layer(app)
    app._tk_gui_built = True
    app._tk_on_screen = False
    app._threads_scheduled = False

    # Show main window after full initialization (prevents white flash from hidden state)
    print("[INFO] GUI initialization complete, showing main window...")
    root.deiconify()
    app._tk_on_screen = True

    # === RE-APPLY DARK TITLE BAR AFTER SHOWING WINDOW ===
    # DWM dark mode must be applied AFTER deiconify() for it to take effect
    try:
        hwnd = int(root.winfo_id())
        set_window_dark_mode(hwnd)
    except Exception:
        pass

    # Update FPS loop after GUI is ready (fresh generation; stale callbacks
    # from a previous phase drop out in update_gui_fps)
    app._fps_gen = int(getattr(app, "_fps_gen", 0)) + 1
    root.after(200, lambda g=app._fps_gen: app.update_gui_fps(g))
    app._fps_chain_started = True

    # Initialize and start tray icon (icon/menu/thread setup in tray.py).
    # Skipped in quiet mode (headless swap tests manage trays explicitly).
    if app.has_tray_support and not ui_quiet:
        try:
            start_tray_icon(app)
        except Exception as e:
            print(f"[ERROR] Failed to start tray: {e}")

    # Start processing threads after mainloop is running (use a small delay to ensure Tk is fully initialized)
    root.after(500, app.start_threads)
    app._threads_scheduled = True

    # Window close handler - full application close via X button
    def on_closing():
        app_lifecycle.on_closing(app, root)

    root.protocol("WM_DELETE_WINDOW", on_closing)

    # Window minimize handler - hide GUI on minimize, keep background process and tray
    def on_minimize(event):
        app_lifecycle.on_minimize(app, root, event)

    # Window restore handler from minimized state
    def on_restore(event):
        app_lifecycle.on_restore(app, root, event)

    # Track window state changes (for minimize and restore)
    root.bind('<Unmap>', on_minimize)  # Event on minimize
    root.bind('<Map>', on_restore)     # Event on restore
    app._win_events_bound = True       # hotswap re-entry guard (bind once)

    print("[INFO] Minimize behavior updated - click tray icon to restore window")

    # === F6: hot-swap loop (Tk <-> PySide6 in place, workers keep running) ===
    from facade.hotswap import run_framework_loop
    try:
        run_framework_loop(app, facade, "tkinter", quiet=ui_quiet,
                           qt_backend=None)
    finally:
        _final_cleanup(app)


if __name__ == "__main__":
    main()
