"""
Splash screen shown before the main window opens.

Extracted from main.py (refactor wave 1) - behavior is unchanged.
Window styling (blur behind, dark title bar) comes from window_utils.
"""

import os
import tkinter as tk
from ctypes import windll

from gui.window_utils import set_window_accent_policy, set_window_dark_mode
from path_utils import resolve_resource_path
from PIL import Image, ImageTk


def show_splash_screen(image_path: str = "main.png", duration_ms: int = 5000):
    """
    Show splash screen with image before opening main window.
    Returns control only after splash screen is closed.

    Args:
        image_path: Path to splash screen image
        duration_ms: Display duration in milliseconds

    Returns:
        bool: True on success, False on error
    """
    splash = None
    try:
        # Resolve path for PyInstaller compatibility
        resolved_path = resolve_resource_path(image_path)

        # Create splash screen window without title bar (borderless)
        splash = tk.Tk()
        splash.overrideredirect(True)  # Remove frame and title bar

        # Get screen size
        screen_width = splash.winfo_screenwidth()
        screen_height = splash.winfo_screenheight()

        # Load image
        if os.path.exists(resolved_path):
            try:
                img = Image.open(resolved_path)

                # If image is larger than screen - reduce it
                max_width, max_height = screen_width - 40, screen_height - 40
                img.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)

                splash_width, splash_height = img.size

                # Center window
                x = (screen_width - splash_width) // 2
                y = (screen_height - splash_height) // 2

                splash.geometry(f"{splash_width}x{splash_height}+{x}+{y}")

                # Create PhotoImage from PIL Image
                splash_image = ImageTk.PhotoImage(img)

                # Display image
                label = tk.Label(splash, image=splash_image, bg="black")
                label.image = splash_image  # Save reference
                label.pack()

            except Exception as e:
                print(f"[WARN] Failed to load splash image: {e}")
                # Fallback - simple text window
                splash.geometry("300x150")
                x = (screen_width - 300) // 2
                y = (screen_height - 150) // 2
                splash.geometry(f"300x150+{x}+{y}")

                label = tk.Label(
                    splash,
                    text="Spectr aLED",
                    font=("Segoe UI", 16, "bold"),
                    bg="#1a1b26",
                    fg="#c0caf5"
                )
                label.pack(padx=20, pady=40)
        else:
            print(f"[WARN] Splash image not found: {resolved_path}")
            splash.geometry("300x150")

            x = (screen_width - 300) // 2
            y = (screen_height - 150) // 2
            splash.geometry(f"300x150+{x}+{y}")

            label = tk.Label(
                splash,
                text="Spectr aLED",
                font=("Segoe UI", 16, "bold"),
                bg="#1a1b26",
                fg="#c0caf5"
            )
            label.pack(padx=20, pady=40)

        # Apply glass effect to splash screen
        try:
            hwnd = int(splash.winfo_id())
            set_window_accent_policy(hwnd, 3)  # ACCENT_ENABLE_BLURBEHIND
            set_window_dark_mode(hwnd)
        except Exception:
            pass

        # Remove transparency (for Windows)
        try:
            hwnd = int(splash.winfo_id())
            windll.user32.SetWindowLongPtrW(
                hwnd,
                -20,  # GWL_EXSTYLE
                windll.user32.GetWindowLongPtrW(hwnd, -20) & ~0x00000020  # WS_EX_TRANSPARENT
            )
        except Exception:
            pass

        # Ensure window is drawn before starting loop
        splash.update_idletasks()
        splash.update()  # Force update to ensure drawing

        # Show splash screen and start event loop with delay
        splash.lift()  # Lift above other windows
        splash.attributes("-topmost", True)  # Make on top of all windows

        print(f"[INFO] Splash screen shown for {duration_ms}ms")

        # Schedule close after duration (using after method)
        def close_splash():
            if splash.winfo_exists():
                try:
                    splash.destroy()
                except:
                    pass
                splash.quit()  # Quit the mainloop

        splash.after(duration_ms, close_splash)

        # Start main loop during splash screen (blocking call)
        splash.mainloop()  # Use mainloop instead of update for waiting

    except Exception as e:
        print(f"[ERROR] Splash screen error: {e}")
        if splash:
            try:
                splash.destroy()
            except:
                pass
        return False

    return True
