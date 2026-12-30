"""Window "openers" + preview toggles (refactoring step 4c).

Logic extracted from main.GPUCaptureApp:
  * open_global_calibration     -> windows.open_global_calibration
  * open_global_calibration2    -> windows.open_global_calibration2
  * open_shader_optimizer       -> windows.open_shader_optimizer
  * open_led_settings           -> windows.open_led_settings
  * open_temp_map               -> windows.open_temp_map
  * toggle_preview              -> windows.toggle_preview
  * toggle_preview2             -> windows.toggle_preview2
  * _on_preview_window_closed   -> windows.on_preview_window_closed

Each function receives the app explicitly (same pattern as ui_panels /
config_io). The GPUCaptureApp methods are now thin facades, so external
callers (gui_panels.py buttons, the preview_s1/s2 loops, the
ui_panels.py Power-panel buttons) keep working unchanged.
"""

import os

from gui.global_settings_window import open_global_settings_window
from gui.led_settings_window import open_led_settings_window
from gui.optimization_window import open_optimization_window
from image.calibration_window_stream1 import open_calibration_window as open_calibration_stream1
from image.calibration_window_stream2 import open_calibration_window2 as open_calibration_stream2
from path_utils import resolve_resource_path


def open_global_calibration(app):
    """Open Stream 1 calibration window."""
    open_calibration_stream1(app, app.global_calibration)


def open_global_calibration2(app):
    """Open Stream 2 calibration window."""
    open_calibration_stream2(app, app.global_calibration2)


def open_shader_optimizer(app):
    """Open shader optimization window."""
    open_optimization_window(app)


def open_global_settings(app):
    """Open the Global Settings window (UI framework switch — stub)."""
    open_global_settings_window(app)


def open_led_settings(app, stream: int):
    """Open (or focus) the live LED settings window.

    See led_settings_window.py (extracted in refactor wave 1).
    """
    open_led_settings_window(app, stream)


def open_temp_map(app, stream: int):
    """Open (or focus) the live Temp Map window (see ThermalController)."""
    app.thermal.open_temp_map(stream)


def toggle_preview(app):
    """Toggle Stream 1 preview."""
    app.preview_enabled = not app.preview_enabled


def toggle_preview2(app):
    """Toggle Stream 2 preview."""
    app.preview2_enabled = not app.preview2_enabled


def on_preview_window_closed(app, stream):
    """Окно превью закрыто крестиком в заголовке.

    Вызывается из потока превью (preview_s1/preview_s2): флаг превью
    уже выключен потоком, здесь только сбрасываем счётчик кадров и
    логируем событие (эквивалент нажатия кнопки Preview).
    """
    if stream == 1:
        app.preview_count = 0
    else:
        app.preview2_count = 0
    print(f"[INFO] Preview window closed via titlebar X (stream {stream})")


def set_window_icon(root):
    """Set the taskbar / titlebar icon (ico.ico + ico.png fallback chain).

    Mirrors the inline block that used to live in main.main(); must be
    called right after Tk() creation, before withdraw() or any other
    config (critical for the taskbar icon on Windows 10/11).
    """
    # Method 1: iconbitmap with .ico file
    try:
        icon_path = resolve_resource_path("ico.ico")
        print(f"[INFO] Icon path resolved to: {icon_path}")
        if os.path.exists(icon_path):
            root.iconbitmap(icon_path)
            print(f"[OK] Window icon set from .ico: {icon_path}")
        else:
            print(f"[WARN] .ico file not found: {icon_path}")
    except Exception as e:
        print(f"[ERROR] iconbitmap failed: {e}")

    # Method 2: iconphoto with PNG (Windows 10/11 taskbar often needs this too)
    try:
        from PIL import Image, ImageTk
        icon_png_path = resolve_resource_path("ico.png")
        if os.path.exists(icon_png_path):
            img = Image.open(icon_png_path).resize((32, 32), Image.LANCZOS)
            photo = ImageTk.PhotoImage(img)
            root.iconphoto(True, photo)
            # Keep a reference to prevent garbage collection
            root._icon_photo = photo
            print(f"[OK] iconphoto set from .png: {icon_png_path}")
        else:
            print(f"[WARN] .png icon not found: {icon_png_path}")
    except Exception as e:
        print(f"[ERROR] iconphoto failed: {e}")
