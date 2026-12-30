"""
Global Settings Window Module
Application settings: the live Tkinter / PySide6 framework switch block
(roadmap F6.4). Apply performs the real in-place hot-swap through
facade.hotswap (workers keep running, state migrates 1:1); the status line
shows "Switching..." while the 250 ms overlay floor is in progress.

The window mirrors the Shader Optimization look (optimization_window.py):
dark theme, background image, adaptive height. All labels are English-only
(roadmap C7; the previous stub held the last Tk-side Cyrillic literals).
"""

import os
import sys
import tkinter as tk

from PIL import Image, ImageTk

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
try:
    from path_utils import resolve_resource_path
except Exception:
    def resolve_resource_path(p):
        return p

try:
    from gui.window_utils import apply_dark_mode_to_tk_window
except Exception:
    def apply_dark_mode_to_tk_window(window):
        pass

try:
    from core import i18n
    from core.i18n import t as _t
except Exception:  # pragma: no cover - i18n is part of core
    i18n = None

    def _t(text):
        return text


# Supported UI frameworks (framework id, display label)
UI_FRAMEWORKS = [
    ("tkinter", "Tkinter"),
    ("pyside6", "PySide6"),
]

# Supported languages (language code, display label — always endonyms)
UI_LANGUAGES = [
    ("en", "English"),
    ("uk", "Українська"),
]


def open_global_settings_window(app):
    """Open the Global Settings window (adaptive, dark theme)."""
    if not hasattr(app, "ui_framework") or app.ui_framework not in ("tkinter", "pyside6"):
        app.ui_framework = "tkinter"

    # Close a previous instance if it exists
    if getattr(app, "global_settings_window", None) is not None:
        try:
            if app.global_settings_window.winfo_exists():
                app.global_settings_window.destroy()
        except Exception:
            pass
        app.global_settings_window = None

    colors = app.colors
    win = tk.Toplevel(app.root)
    app.global_settings_window = win
    win.title("Global Settings")
    win.configure(bg=colors["bg"])

    # Size: content-driven
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    w = min(480, int(sw * 0.85))
    x = int((sw - w) / 2)
    y = max(0, int((sh - 300) / 2))
    win.geometry(f"{w}x300+{x}+{y}")
    win.minsize(w, 200)
    win.resizable(True, False)
    win.attributes("-topmost", True)

    # Dark title bar AFTER geometry (DWM needs a realized window)
    win.update_idletasks()
    apply_dark_mode_to_tk_window(win)
    win.after(100, lambda: apply_dark_mode_to_tk_window(win))

    # Background canvas (same pattern as the Optimization window)
    main_canvas = tk.Canvas(win, highlightthickness=0, bd=0, bg=colors["bg"])
    main_canvas.pack(fill="both", expand=True)

    bg_original = None
    bg_item = None
    try:
        bg_path = resolve_resource_path("background.png")
        if os.path.exists(bg_path):
            bg_original = Image.open(bg_path).convert("RGBA")
            bg_img = bg_original.resize((w, 300), Image.Resampling.LANCZOS)
            app.global_settings_window_bg = ImageTk.PhotoImage(bg_img)
            bg_item = main_canvas.create_image(0, 0, image=app.global_settings_window_bg, anchor="nw")
    except Exception:
        pass

    main_container = tk.Frame(main_canvas, bg=colors["bg"], padx=14, pady=12)
    content_win = main_canvas.create_window(10, 10, anchor="nw", window=main_container)

    def _on_resize(event):
        if bg_item and bg_original:
            try:
                resized = bg_original.resize((event.width, event.height), Image.Resampling.LANCZOS)
                app.global_settings_window_bg = ImageTk.PhotoImage(resized)
                main_canvas.itemconfig(bg_item, image=app.global_settings_window_bg)
            except Exception:
                pass
        main_canvas.itemconfigure(content_win, width=event.width - 20)

    main_canvas.bind("<Configure>", _on_resize)

    # === HEADER ===
    tk.Label(
        main_container,
        text="Global Settings",
        font=("Segoe UI", 13, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
    ).pack(anchor="w", pady=(0, 4))

    tk.Frame(main_container, height=2, bg=colors["border"]).pack(fill="x", pady=(4, 12))

    # === UI FRAMEWORK SECTION (live hot-swap, roadmap F6.4) ===
    ui_section = tk.LabelFrame(
        main_container,
        text="",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"],
        padx=10,
        pady=8,
    )
    ui_section.pack(fill="x", pady=(0, 8))

    tk.Label(
        ui_section,
        text="UI Framework",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
    ).pack(anchor="w", pady=(0, 2))

    tk.Label(
        ui_section,
        text="Switch the interface between Tkinter and PySide6 in place.\n"
             "Click a framework below — the swap starts immediately\n"
             "and workers keep running (no restart).",
        font=("Segoe UI", 8),
        bg=colors["bg"],
        fg=colors["text_main"],
    ).pack(anchor="w")

    if not hasattr(app, "_gs_ui_framework_var"):
        app._gs_ui_framework_var = tk.StringVar(value=getattr(app, "ui_backend_framework", app.ui_framework))
    else:
        app._gs_ui_framework_var.set(getattr(app, "ui_backend_framework", app.ui_framework))
    ui_var = app._gs_ui_framework_var

    # Status line (active backend / switching state). Kept on the window
    # scope because the radio command below and the hotswap loop itself
    # drive this label from the Tk main thread.
    status_var = tk.StringVar(value="")
    status_label = tk.Label(
        ui_section,
        textvariable=status_var,
        font=("Consolas", 9, "bold"),
        bg=colors["bg"],
        fg=colors["accent"],
    )
    status_label.pack(anchor="w", pady=(2, 0))

    def _active_framework():
        return getattr(app, "ui_backend_framework", app.ui_framework)

    def _update_status(*_args):
        if getattr(app, "_swap_overlay", None) is not None \
                or getattr(app, "_switch_request", None) is not None:
            status_var.set(_t("* Switching..."))
            try:
                status_label.configure(fg=colors["warning"])
            except Exception:
                pass
            return
        status_var.set("")
        try:
            status_label.configure(fg=colors["accent"])
        except Exception:
            pass

    def _do_switch(value: str) -> bool:
        """Radio click: the requested framework becomes the target and the
        in-place hot-swap runs immediately (F6.4). On failure (backend
        unavailable) the status line reports it and the GUI stays on the
        current toolkit. On success the toolkit handoff happens in the
        hotswap loop — the Tk GS window is torn down with the outgoing
        toolkit and restored (from the "settings" token) with the incoming
        Tk phase, so no manual re-sync of the radio is needed."""
        target = value
        if target not in ("tkinter", "pyside6") or target == _active_framework():
            return True
        try:
            from facade.hotswap import begin_switch
        except Exception as e:
            status_var.set(f"{_t('! Hot-swap unavailable: ')}{e}")
            return False
        status_var.set(_t("* Switching..."))
        try:
            status_label.configure(fg=colors["warning"])
        except Exception:
            pass
        ok = begin_switch(app, target)
        if not ok:
            status_var.set(_t("! Switch refused (backend unavailable)"))
        return bool(ok)

    ui_row = tk.Frame(ui_section, bg=colors["bg"])
    ui_row.pack(fill="x", pady=(6, 2))
    for value, label in UI_FRAMEWORKS:
        tk.Radiobutton(
            ui_row,
            text=label,
            variable=ui_var,
            value=value,
            bg=colors["bg"], fg=colors["text_main"],
            selectcolor=colors["panel_bg"],
            activebackground=colors["bg"], activeforeground=colors["text_main"],
            command=lambda v=value: _do_switch(v),
        ).pack(side="left", padx=(0, 10))

    _update_status()

    # === PROCESSING BACKEND SECTION (CPU / GPU - spectr_proc.dll) ===
    proc_section = tk.LabelFrame(
        main_container,
        text="",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"],
        padx=10,
        pady=8,
    )
    proc_section.pack(fill="x", pady=(0, 8))

    tk.Label(
        proc_section,
        text="Processing",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
    ).pack(anchor="w", pady=(0, 2))

    tk.Label(
        proc_section,
        text="Frame pipeline backend (CPU and GPU compute in fp32).\n"
             "GPU runs on D3D11 compute shaders (auto software fallback).\n",
        font=("Segoe UI", 8),
        bg=colors["bg"],
        fg=colors["text_main"],
    ).pack(anchor="w")

    proc_status_var = tk.StringVar(value="")
    app._gs_backend_status_var = proc_status_var

    proc_status_label = tk.Label(
        proc_section,
        textvariable=proc_status_var,
        font=("Consolas", 9, "bold"),
        bg=colors["bg"],
        fg=colors["accent"],
    )
    proc_status_label.pack(anchor="w", pady=(2, 0))

    proc_row = tk.Frame(proc_section, bg=colors["bg"])
    proc_row.pack(fill="x", pady=(6, 2))
    for value, label in (("cpu", "CPU"), ("gpu", "GPU")):
        tk.Radiobutton(
            proc_row,
            text=label,
            variable=app.processing_backend,
            value=value,
            bg=colors["bg"], fg=colors["text_main"],
            selectcolor=colors["panel_bg"],
            activebackground=colors["bg"], activeforeground=colors["text_main"],
        ).pack(side="left", padx=(0, 10))

    def _refresh_proc_status(*_a):
        try:
            from image.proc_bridge import active_backend, native_enabled
            if not native_enabled():
                proc_status_var.set("\u25cf Active: NUMPY (library unavailable)")
                return
            active = active_backend()
            requested = app.processing_backend.get()
            if requested == "gpu" and active != "gpu":
                proc_status_var.set("\u25cf Active: CPU (GPU unavailable)")
            else:
                proc_status_var.set(f"\u25cf Active: {active.upper()}")
        except Exception as e:
            proc_status_var.set(f"! {e}")

    _refresh_proc_status()
    # refresh after the (async) trace push settles
    win.after(1500, _refresh_proc_status)

    # === LANGUAGE SECTION (live switch for both toolkits) ===
    lang_section = tk.LabelFrame(
        main_container,
        text="",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"],
        padx=10,
        pady=8,
    )
    lang_section.pack(fill="x", pady=(0, 8))

    tk.Label(
        lang_section,
        text="Language",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
    ).pack(anchor="w", pady=(0, 2))

    tk.Label(
        lang_section,
        text="Interface language — applied immediately in Tkinter and PySide6.\n",
        font=("Segoe UI", 8),
        bg=colors["bg"],
        fg=colors["text_main"],
    ).pack(anchor="w")

    if i18n is not None:
        lang_var = tk.StringVar(value=i18n.get_language())

        def _do_language(code: str) -> None:
            """Switch the UI language live: core/i18n notifies the Tk tree
            rescan and the Qt bridge; the window reopens itself so its own
            English literals are re-translated through the same pipeline."""
            if i18n.get_language() == code:
                return
            i18n.set_language(code)
            try:
                win.after(30, lambda: open_global_settings_window(app))
            except tk.TclError:
                pass

        lang_row = tk.Frame(lang_section, bg=colors["bg"])
        lang_row.pack(fill="x", pady=(6, 2))
        for code, display in UI_LANGUAGES:
            tk.Radiobutton(
                lang_row,
                text=display,
                variable=lang_var,
                value=code,
                bg=colors["bg"], fg=colors["text_main"],
                selectcolor=colors["panel_bg"],
                activebackground=colors["bg"], activeforeground=colors["text_main"],
                command=lambda c=code: _do_language(c),
            ).pack(side="left", padx=(0, 10))

    # --- Adaptive height ---
    def _auto_fit_height():
        win.update_idletasks()
        try:
            content_h = main_container.winfo_reqheight()
        except Exception:
            content_h = 300
        final_h = content_h + 40
        max_h = int(sh * 0.9)
        final_h = max(300, min(final_h, max_h))
        win.geometry(f"{w}x{final_h}+{x}+{y}")
        if bg_item and bg_original:
            try:
                resized = bg_original.resize((w, final_h), Image.Resampling.LANCZOS)
                app.global_settings_window_bg = ImageTk.PhotoImage(resized)
                main_canvas.itemconfig(bg_item, image=app.global_settings_window_bg)
            except Exception:
                pass

    win.after(50, _auto_fit_height)

    # --- Protocol ---
    def _close():
        try:
            win.destroy()
        except Exception:
            pass
        app.global_settings_window = None

    win.protocol("WM_DELETE_WINDOW", _close)

    print("[OK] Global Settings window opened")
    return win
