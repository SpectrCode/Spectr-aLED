"""Application lifecycle (refactoring step 5).

Logic extracted from main.GPUCaptureApp / main.main():
  * restore_from_tray          -> app_lifecycle.restore_from_tray
  * _do_restore_from_tray      -> app_lifecycle.do_restore_from_tray
  * exit_application           -> app_lifecycle.exit_application
  * on_closing   (closure in main.main) -> app_lifecycle.on_closing
  * on_minimize  (closure in main.main) -> app_lifecycle.on_minimize
  * on_restore   (closure in main.main) -> app_lifecycle.on_restore

Each function receives the app (and root, for the window-event handlers)
explicitly — the same pattern as ui_panels / config_io. The GPUCaptureApp
methods are now thin facades; main() still wires the handlers and is the
composition root (main() / enable_dpi_scaling intentionally stay in
main.py).
"""

import os

import path_utils
from core.tray import close_child_windows


def restore_from_tray(app):
    """Restore window from tray (may be called from the pystray thread)."""
    try:
        print("[INFO] Restoring window from tray...")
        # Tk must be touched from the main thread - schedule on mainloop
        app.root.after(0, lambda: do_restore_from_tray(app))
    except Exception as e:
        print(f"[ERROR] Failed to restore window: {e}")


def do_restore_from_tray(app):
    """Actual Tk restore work, runs in the Tk main thread (only the main window)."""
    try:
        # Do NOT re-enable previews here: they are user-controlled toggles
        # and setting them on would open preview windows again.
        # Keep any preview windows closed - restore only the main window.
        app.preview_enabled = False
        app.preview2_enabled = False

        # Show only the main window
        app.root.deiconify()

        # If state was 'zoomed' (maximized), restore it
        if getattr(app, '_maximized_before_minimize', False):
            app.root.state('zoomed')
            print("[INFO] Window restored to maximized state")
        else:
            print("[INFO] Window restored to normal state")

        app.root.lift()
        app.root.focus_force()
    except Exception as e:
        print(f"[ERROR] Failed to restore window: {e}")


def exit_application(app):
    """Full application shutdown."""
    try:
        print("[INFO] Exiting application...")
        app.running = False

        # Close all open child windows (shared list - see tray.py)
        close_child_windows(app)

        # On exit: set the color selected in settings on ALL WLED modules
        # (the device must end up in the user's chosen state)
        try:
            app._apply_settings_color_to_all_wled()
            # Mark as done so the post-mainloop cleanup does not repeat
            # the same network calls a second time
            app._settings_color_applied_on_exit = True
        except Exception as e:
            print(f"[WARN] Failed to apply settings colors on exit: {e}")

        # Stop tray icon if exists
        if app.tray_manager:
            try:
                app.tray_manager.visible = False
            except Exception:
                pass
            try:
                app.tray_manager.stop()
            except Exception:
                pass

        # Close main window
        app.root.quit()

        # Delete mapping_data.json if exists
        try:
            mapping_path = os.path.join(path_utils.get_script_dir(), "mapping_data.json")
            if os.path.exists(mapping_path):
                os.remove(mapping_path)
                print("[INFO] Deleted mapping_data.json")
        except Exception as e:
            print(f"[WARN] Failed to delete mapping_data.json: {e}")

    except Exception as e:
        print(f"[ERROR] Exit error: {e}")


# =========================
# WINDOW EVENT HANDLERS (wired in main.main)
# =========================
def on_closing(app, root):
    """Window close handler - full application close via X button."""
    print("[INFO] Closing application via close button...")
    try:
        exit_application(app)
    except Exception as e:
        print(f"[ERROR] Exit error: {e}")
        root.quit()


def on_minimize(app, root, event):
    """Hide window on minimize (keep background process and tray)."""
    if app.tray_manager and root.state() == 'iconic':
        print("[INFO] Window minimized - hiding all GUI windows...")

        # Disable preview before minimizing
        app.preview_enabled = False
        app.preview2_enabled = False
        print("[INFO] Preview disabled before minimize")

        # Close all open child windows (shared list - see tray.py)
        close_child_windows(app)

        try:
            root.withdraw()
        except Exception as e:
            print(f"[ERROR] Failed to hide window on minimize: {e}")


def on_restore(app, root, event):
    """Show window when restored from minimized state."""
    if app.tray_manager and root.state() == 'normal':
        print("[INFO] Window restored from minimized state...")
