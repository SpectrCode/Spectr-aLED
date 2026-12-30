"""Reusable dark-themed dialog helpers (refactoring wave 1).

Extracted from main.py:
  * open_file_dialog — was a module-level helper in main.py;
  * confirm          — was the inline "Save default config?" dialog
                       inside GPUCaptureApp.save_config_default.
"""

import tkinter as tk
from tkinter import filedialog


# === File Dialog Helper Functions (always on top) ===
def open_file_dialog(parent, dialog_type="open", title="Select file", **kwargs):
    """
    Open a file dialog that stays on top of all windows.

    Args:
        parent: Parent window or root
        dialog_type: "open" for askopenfilename, "save" for asksaveasfilename
        title: Dialog title
        **kwargs: Additional arguments to pass to the filedialog function

    Returns:
        str or None: Selected file path or None if cancelled
    """
    # Create a temporary topmost window to host the dialog
    temp_window = tk.Toplevel(parent)
    temp_window.title(title)
    temp_window.attributes("-topmost", True)
    temp_window.withdraw()  # Hide the window but keep it active

    # Bring to front before opening dialog
    temp_window.lift()
    temp_window.focus_force()

    try:
        if dialog_type == "open":
            result = filedialog.askopenfilename(parent=temp_window, **kwargs)
        else:  # save
            result = filedialog.asksaveasfilename(parent=temp_window, **kwargs)

        return result
    finally:
        temp_window.destroy()


def confirm(parent, colors, question, width=320, height=120) -> bool:
    """Dark-themed Yes/No confirmation dialog (modal, centered, topmost).

    Args:
        parent:  Parent window or root
        colors:  App color dict (keys "bg", "panel_bg", "accent",
                 "accent_hover", "text_main")
        question: Question text
        width/height: Dialog size in pixels

    Returns:
        bool: True when "Yes" was pressed, False otherwise
    """
    dialog = tk.Toplevel(parent)
    dialog.title("Confirm")
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()

    # Apply dark mode to title bar
    try:
        from gui.window_utils import apply_dark_mode_to_tk_window
        dialog.update_idletasks()
        apply_dark_mode_to_tk_window(dialog)
    except ImportError:
        pass

    # Center on the actual screen (not parent window)
    screen_width = dialog.winfo_screenwidth()
    screen_height = dialog.winfo_screenheight()

    x = (screen_width - width) // 2
    y = (screen_height - height) // 2

    dialog.geometry(f"{width}x{height}+{x}+{y}")

    # Force Tk to calculate geometry after positioning
    dialog.update_idletasks()

    # Dark theme colors matching the app
    dialog.configure(bg=colors["bg"])

    # Remove default window border decorations for cleaner look
    try:
        dialog.attributes("-topmost", True)
    except Exception:
        pass

    # Question label
    tk.Label(
        dialog,
        text=question,
        font=("Segoe UI", 11),
        bg=colors["bg"],
        fg=colors["text_main"]
    ).pack(pady=(15, 15))

    # Button frame
    btn_frame = tk.Frame(dialog, bg=colors["bg"])
    btn_frame.pack(side="bottom", pady=10)

    # Result holder
    result_holder = {"result": False}

    def on_yes():
        result_holder["result"] = True
        dialog.destroy()

    def on_no():
        result_holder["result"] = False
        dialog.destroy()

    # Yes button
    tk.Button(
        btn_frame,
        text="Yes",
        font=("Segoe UI", 9),
        bg=colors["accent"],
        fg="#1a1b26",
        activebackground=colors["accent_hover"],
        activeforeground="#1a1b26",
        bd=0,
        relief="flat",
        cursor="hand2",
        padx=20,
        pady=5,
        command=on_yes
    ).pack(side="left", padx=5)

    # No button
    tk.Button(
        btn_frame,
        text="No",
        font=("Segoe UI", 9),
        bg=colors["panel_bg"],
        fg=colors["text_main"],
        activebackground=colors["accent"],
        activeforeground="#1a1b26",
        bd=0,
        relief="flat",
        cursor="hand2",
        padx=20,
        pady=5,
        command=on_no
    ).pack(side="left", padx=5)

    # Wait for dialog to close
    dialog.wait_window()

    return result_holder["result"]
