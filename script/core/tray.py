"""
System tray icon (pystray) + shared child-window bookkeeping.

Extracted from main.py (refactor wave 1) - behavior is unchanged.
The tray icon is created and started in a daemon thread; the app keeps
owning the app-level state (app.tray_manager, app.restore_from_tray,
app.exit_application).
"""

import os
import threading

from core.i18n import t as _t
from path_utils import resolve_resource_path
from PIL import Image

# All closeable child windows of the main app (attribute name, display name).
# Shared by the minimize handler and the full application shutdown so the
# list is defined in exactly one place.
CHILD_WINDOWS = [
    ('calibration_window1', 'Stream 1 Calibration Window'),
    ('calibration_window2', 'Stream 2 Calibration Window'),
    ('pq_window', 'PQ Curve Editor'),
    ('custom_gamma_window_s1', 'Custom Gamma S1'),
    ('custom_gamma_window_s2', 'Custom Gamma S2'),
    ('mapping_window', 'Mapping Window'),
    ('optimization_window', 'Shader Optimization Window'),
    ('led_settings_win_s1', 'LED Settings Stream 1'),
    ('led_settings_win_s2', 'LED Settings Stream 2'),
    ('temp_map_win_s1', 'Temp Map Stream 1'),
    ('temp_map_win_s2', 'Temp Map Stream 2'),
]


def close_child_windows(app):
    """Close every open child window tracked on the app instance."""
    for attr_name, window_name in CHILD_WINDOWS:
        try:
            window = getattr(app, attr_name, None)
            if window is not None and window.winfo_exists():
                print(f"[INFO] Closing {window_name}...")
                window.destroy()
                setattr(app, attr_name, None)
        except Exception as e:
            print(f"[WARN] Failed to close {window_name}: {e}")


def start_tray_icon(app):
    """Create and start the system tray icon for the app.

    Loads the icon image (ico.png / main.png / SpectrLed.png fallback chain),
    builds the Show/Exit menu and runs pystray in a daemon thread.
    Mirrors the inline block that used to live in main.main().
    """
    from pystray import MenuItem as item

    # Load tray icon - use ico.png (using path_utils)
    icon_path = resolve_resource_path("ico.png")
    if not os.path.exists(icon_path):
        print("[WARN] ico.png not found, trying main.png...")
        icon_path = resolve_resource_path("main.png")
    if not os.path.exists(icon_path):
        print("[WARN] main.png not found, trying SpectrLed.png...")
        icon_path = resolve_resource_path("SpectrLed.png")

    # Create icon with transparency
    tray_image = Image.open(icon_path).convert("RGBA") if os.path.exists(icon_path) else None

    # Tray menu (first item is 'default' -> single left click activates it)
    def _switch_to_qt():
        # F6/S1: real-time toolkit switch (request_switch is thread-safe:
        # it only enqueues, the active GUI loop's poller performs the swap)
        try:
            from facade.hotswap import request_switch
            request_switch(app, "pyside6")
        except Exception as e:
            print(f"[ERROR] tray switch failed: {e}")

    menu = (
        # callable texts re-read core/i18n every time the menu opens, so
        # the tray follows a language switch without being rebuilt
        item(lambda _i: _t('Show'), app.restore_from_tray, default=True),
        item(lambda _i: _t('Switch UI'), _switch_to_qt),
        item(lambda _i: _t('Exit'), app.exit_application)
    )

    if tray_image is not None:
        import pystray
        # Single left click on the tray icon calls the default menu item ('Show')
        app.tray_manager = pystray.Icon(
            "Spectr aLED",
            tray_image,
            "Spectr aLED",
            menu
        )

        # Start tray icon in separate thread
        def run_tray():
            try:
                app.tray_manager.run()
            except Exception as e:
                print(f"[ERROR] Tray icon error: {e}")

        tray_thread = threading.Thread(target=run_tray, daemon=True)
        tray_thread.start()
        app._tray_thread = tray_thread  # hotswap waits on it before the Qt tray boots

        print("[OK] Tray icon started (left click opens window)")
    else:
        print("[WARN] Failed to load tray icon - all image files not found")
