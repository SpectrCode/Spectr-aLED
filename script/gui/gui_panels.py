"""
Main window GUI construction (extracted from GPUCaptureApp.build_gui, main.py)
================================================================================
Pure Tkinter construction code for the main window: ttk styling, background
canvas, capture/streams rows, stream switcher, SDR/HDR color panels,
PQ/Custom-Gamma buttons, WLED device panel, info/support panel.

Lives alongside the app (main.py) - all state stays on the app side; this
module only builds widgets on `app.root` and binds `app` callbacks.
Same pattern as senders.py / wled_manager.py (app reference, no circular
import - nothing in the imported modules imports main).
"""

import os
import tkinter as tk
from tkinter import ttk

# Window-openers referenced by buttons (imported by name, no circular dep)
from image.custom_gamma_s1 import open_custom_gamma_menu_s1
from image.custom_gamma_s2 import open_custom_gamma_menu_s2
from image.pq_curve_editor_s1 import open_pq_curve_s1
from image.pq_curve_editor_s2 import open_pq_curve_s2
from path_utils import resolve_resource_path
from PIL import Image, ImageTk


def build_main_gui(app):
    """Create GUI with modern design"""
    # Configure ttk styles
    style = ttk.Style()
    style.theme_use("clam")

    # Colors from app.colors for access in lambda functions
    colors = app.colors

    # Main style for dark theme
    style.configure(".", background=colors["bg"], foreground=colors["text_main"])
    style.configure("TFrame", background=colors["bg"])
    style.configure("TLabel", background=colors["bg"], foreground=colors["text_main"])
    style.configure("TLabelframe", background=colors["bg"], foreground=colors["text_main"])
    style.configure("TLabelframe.Label", background=colors["bg"], foreground=colors["text_main"])
    style.configure("TButton",
                   background=colors["panel_bg"],
                   foreground=colors["text_main"],
                   borderwidth=0,
                   padding=(8, 6))
    style.map("TButton",
             background=[("active", colors["accent"]), ("pressed", colors["accent_hover"])],
             foreground=[("disabled", "#5c6370")])
    style.configure("TCheckbutton",
                   background=colors["bg"],
                   foreground=colors["text_main"])
    style.map("TCheckbutton",
             background=[("active", colors["panel_bg"])],
             indicatorcolor=[("selected", colors["accent"])])
    style.configure("TRadiobutton",
                   background=colors["bg"],
                   foreground=colors["text_main"])
    style.map("TRadiobutton",
             background=[("active", colors["panel_bg"])],
             indicatorcolor=[("selected", colors["accent"])])
    style.configure("TCombobox",
                   fieldbackground=colors["panel_bg"],
                   background=colors["panel_bg"],
                   foreground=colors["text_main"],
                   borderwidth=0,
                   padding=(8, 4))
    style.map("TCombobox",
             fieldbackground=[("readonly", colors["panel_bg"])],
             background=[("readonly", colors["accent"])],
             arrowcolor=[("disabled", "#5c6370")])
    style.configure("TScale",
                   background=colors["bg"],
                   troughcolor=colors["border"])
    style.configure("Vertical.TScale", troughcolor=colors["border"])

    # === FIXED: Background Canvas should be at bottom with container inside ===
    # Create main Canvas (background)
    main_canvas = tk.Canvas(app.root, highlightthickness=0, bd=0)
    main_canvas.pack(fill="both", expand=True)

    # Load background image for main window
    bg_item = None
    app.bg_original_img = None  # Original image without scaling

    try:
        # Use path_utils to resolve background image location
        bg_path = resolve_resource_path("background.png")
        if os.path.exists(bg_path):
            app.bg_original_img = Image.open(bg_path).convert("RGBA")
            # Create initial scaled background
            initial_width = app.root.winfo_width() if app.root.winfo_width() > 1 else 1280
            initial_height = app.root.winfo_height() if app.root.winfo_height() > 1 else 680
            bg_img = app.bg_original_img.resize((initial_width, initial_height), Image.Resampling.LANCZOS)
            app.main_window_bg = ImageTk.PhotoImage(bg_img)
            bg_item = main_canvas.create_image(0, 0, image=app.main_window_bg, anchor="nw")
    except Exception as e:
        print(f"[WARN] Failed to load background for main window: {e}")

    # Main container (inside canvas)
    main = ttk.Frame(main_canvas, padding=(10, 10))

    main_window = main_canvas.create_window(
        0,
        0,
        anchor="nw",
        window=main
    )

    # Stretch Canvas on window resize - SCALE BACKGROUND IN BOTH DIRECTIONS
    def _resize_background(event):
        if bg_item and app.bg_original_img:
            try:
                new_width = event.width
                new_height = event.height
                # Stretch background to entire Canvas (in both directions)
                resized_img = app.bg_original_img.resize((new_width, new_height), Image.Resampling.LANCZOS)
                app.main_window_bg = ImageTk.PhotoImage(resized_img)
                main_canvas.itemconfig(bg_item, image=app.main_window_bg)
            except:
                pass
        main_canvas.itemconfigure(main_window, width=event.width)

    main_canvas.bind("<Configure>", _resize_background)

    # Application title - black background to edges
    title_frame = tk.Frame(main, bg="black", height=84)
    title_frame.pack(fill="x")
    title_frame.pack_propagate(False)

    # Container for centering image with black background around
    title_container = tk.Frame(title_frame, bg="black")
    title_container.pack(expand=True, fill="both")

    # Load SpectrLed.png image
    try:
        # Use path_utils to resolve SpectrLed image location
        img_path = resolve_resource_path("SpectrLed.png")
        if os.path.exists(img_path):
            img = Image.open(img_path)
            app.title_image = ImageTk.PhotoImage(img)

            # Center image - create container with black background
            title_label = tk.Label(title_container, image=app.title_image, bg="black")
            title_label.pack(expand=True)
        else:
            # Fallback to text if image not found
            title_label = tk.Label(
                title_container,
                text="Spectr aLED",
                font=("Segoe UI", 18, "bold"),
                bg="black",
                fg=colors["accent"]
            )
            title_label.pack(expand=True)
    except Exception as e:
        print(f"[WARN] Failed to load SpectrLed.png: {e}")
        title_label = tk.Label(
            title_container,
            text="Spectr aLED",
            font=("Segoe UI", 18, "bold"),
            bg="black",
            fg=colors["accent"]
        )
        title_label.pack(expand=True)

    # =========================
    # DISPLAY
    # =========================
    display = tk.LabelFrame(
        main,
        text="",  # Remove LabelFrame title
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"]
    )
    display.pack(fill="x", pady=(5, 0))

    # Container for centering
    monitor_container = tk.Frame(display, bg=colors["bg"])
    monitor_container.pack(pady=10)

    tk.Label(
        monitor_container,
        text="📺 Monitor",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"]
    ).pack(side="left", padx=(0, 15))

    app.monitor_combo = ttk.Combobox(
        monitor_container,
        values=app.monitor_list,
        state="readonly",
        width=40
    )
    app.monitor_combo.current(0)
    app.monitor_combo.pack(side="left")

    # Update list when opening Combobox
    app.monitor_combo.bind("<Button-1>", lambda e: app.refresh_monitors())
    app.monitor_combo.bind("<FocusIn>", lambda e: app.refresh_monitors())
    app.monitor_combo.bind("<<ComboboxSelected>>", lambda e: app.on_monitor_change(e))

    # === FPS / Capture rate combobox (next to monitor) ===
    tk.Label(
        monitor_container,
        text="⚡ FPS",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"]
    ).pack(side="left", padx=(20, 6))

    app.capture_fps_combo = ttk.Combobox(
        monitor_container,
        textvariable=app.capture_fps,
        values=["adaptive", "144", "120", "60", "30", "24"],
        state="readonly",
        width=10
    )
    app.capture_fps_combo.current(0)
    app.capture_fps_combo.pack(side="left")
    app.capture_fps_combo.bind("<<ComboboxSelected>>", app.on_capture_fps_change)

    # =========================
    # CAPTURE + TEMP PANELS (side by side)
    # =========================
    capture_temp_row = tk.Frame(main, bg=colors["bg"])
    capture_temp_row.pack(fill="x", pady=(15, 0))

    capture = tk.LabelFrame(
        capture_temp_row,
        text=" 🎥 Capture",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"]
    )
    capture.pack(side="left", fill="y", padx=(0, 8))

    # --- POWER PANEL (LED power) - minimalist ---
    temp = tk.LabelFrame(
        capture_temp_row,
        text=" ⚡ Power",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"]
    )
    temp.pack(side="right", fill="both", expand=True, padx=(8, 0))

    # --- One row per stream: value label (left) + Settings / Temp Map (right) ---
    app.temp_s1_label = app._create_temp_row(temp, 1)
    app.temp_s2_label = app._create_temp_row(temp, 2)

    # --- ROW 1 (Stream 1) ---
    row1 = tk.Frame(capture, bg=colors["bg"])
    row1.pack(fill="x", pady=(8, 4), padx=10)

    app.create_checkbox(row1, "Stream 1", app.first_stream_enabled)

    tk.Label(row1, text="W:", bg=colors["bg"], fg=colors["text_dim"]).pack(side="left", padx=(20, 4))
    ttk.Entry(row1, textvariable=app.input_target_w, width=6).pack(side="left", padx=2)

    tk.Label(row1, text="H:", bg=colors["bg"], fg=colors["text_dim"]).pack(side="left", padx=4)
    ttk.Entry(row1, textvariable=app.input_target_h, width=6).pack(side="left", padx=2)

    ttk.Button(
        row1,
        text="Apply",
        command=app.apply_resolution
    ).pack(side="left", padx=8)

    ttk.Button(
        row1,
        text="👁 Preview",
        command=app.toggle_preview
    ).pack(side="left", padx=4)

    aspect_combo = ttk.Combobox(
        row1,
        textvariable=app.aspect1,
        values=["full", "16:9", "21:9", "4:3", "2.39:1", "2:1"],
        width=7,
        state="readonly"
    )
    aspect_combo.pack(side="left", padx=4)

    # Apply aspect ratio change immediately without clicking Apply button
    app.aspect1.trace_add("write", lambda *args: app.apply_resolution())

    # Real-time apply for Stream 1 resolution inputs (debounced)
    app.input_target_w.trace_add("write", lambda *args: app._debounce_res_s1())
    app.input_target_h.trace_add("write", lambda *args: app._debounce_res_s1())

    ttk.Button(
        row1,
        text="🔧 Calibration",
        command=app.open_global_calibration
    ).pack(side="left", padx=4)

    app.create_checkbox(row1, "Calib. On", app.calibration1_enabled)

    ambi_combo = ttk.Combobox(
        row1,
        textvariable=app.ambi_mode1,
        values=["Matrix", "Ambilight 3%", "Ambilight 6%", "Ambilight 9%"],
        width=12,
        state="readonly"
    )
    ambi_combo.pack(side="left", padx=4)

    # --- ROW 2 (Stream 2) ---
    row2 = tk.Frame(capture, bg=colors["bg"])
    row2.pack(fill="x", pady=(4, 8), padx=10)

    app.create_checkbox(row2, "Stream 2", app.second_stream_enabled)

    tk.Label(row2, text="W:", bg=colors["bg"], fg=colors["text_dim"]).pack(side="left", padx=(20, 4))
    ttk.Entry(row2, textvariable=app.input_target2_w, width=6).pack(side="left", padx=2)

    tk.Label(row2, text="H:", bg=colors["bg"], fg=colors["text_dim"]).pack(side="left", padx=4)
    ttk.Entry(row2, textvariable=app.input_target2_h, width=6).pack(side="left", padx=2)

    ttk.Button(
        row2,
        text="Apply",
        command=app.apply_second_resolution
    ).pack(side="left", padx=8)

    ttk.Button(
        row2,
        text="👁 Preview",
        command=app.toggle_preview2
    ).pack(side="left", padx=4)

    aspect_combo2 = ttk.Combobox(
        row2,
        textvariable=app.aspect2,
        values=["full", "16:9", "21:9", "4:3", "2.39:1", "2:1"],
        width=7,
        state="readonly"
    )
    aspect_combo2.pack(side="left", padx=4)

    # Apply aspect ratio change immediately without clicking Apply button
    app.aspect2.trace_add("write", lambda *args: app.apply_second_resolution())

    # Real-time apply for Stream 2 resolution inputs (debounced)
    app.input_target2_w.trace_add("write", lambda *args: app._debounce_res_s2())
    app.input_target2_h.trace_add("write", lambda *args: app._debounce_res_s2())

    ttk.Button(
        row2,
        text="🔧 Calibration",
        command=app.open_global_calibration2
    ).pack(side="left", padx=4)

    app.create_checkbox(row2, "Calib. On", app.calibration2_enabled)

    ambi_combo2 = ttk.Combobox(
        row2,
        textvariable=app.ambi_mode2,
        values=["Matrix", "Ambilight 3%", "Ambilight 6%", "Ambilight 9%"],
        width=12,
        state="readonly"
    )
    ambi_combo2.pack(side="left", padx=4)

    # =========================
    # STREAM SWITCHER
    # =========================
    stream_switcher = tk.Frame(main, bg=colors["bg"])
    stream_switcher.pack(fill="x", pady=(15, 0))

    ttk.Separator(stream_switcher).pack(fill="x", expand=True, side="left")

    switch_label = tk.Label(
        stream_switcher,
        text="Active Stream Settings:",
        font=("Segoe UI", 9),
        bg=colors["bg"],
        fg=colors["text_main"]
    )
    switch_label.pack(side="left", padx=(12, 12))

    app.create_radiobutton(stream_switcher, "Stream 1", app.active_stream, 1, lambda: app.sync_ui_from_stream())
    app.create_radiobutton(stream_switcher, "Stream 2", app.active_stream, 2, lambda: app.sync_ui_from_stream())

    ttk.Separator(stream_switcher).pack(fill="x", expand=True, side="right")

    # =========================
    # COLOR CORRECTION PANEL
    # =========================
    modes_frame = tk.Frame(main, bg=colors["bg"])
    modes_frame.pack(fill="both", expand=True, pady=(15, 0))

    # SDR Panel
    app.sdr_panel = tk.LabelFrame(
        modes_frame,
        text=" 📷 SDR - Color Correction",
        font=("Segoe UI", 9, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"]
    )
    app.sdr_panel.pack(side="left", fill="both", expand=True, padx=(0, 8))

    app.create_color_control_row(
        app.sdr_panel, "Brightness:", app.sdr_brightness, 1, 255,
        colors, on_change=lambda *a: app.push_ui_to_active_stream()
    )
    app.create_checkbox_with_var(app.sdr_panel, "Gamma On", app.sdr_gamma_enabled)
    app.create_color_control_row(
        app.sdr_panel, "Gamma:", app.sdr_gamma, 0.5, 3.0, colors,
        resolution=0.1, on_change=lambda *a: app.push_ui_to_active_stream()
    )


    app.create_checkbox_with_var(app.sdr_panel, "Saturation On", app.sdr_saturation_enabled)
    app.create_color_control_row(
        app.sdr_panel, "Saturation:", app.sdr_saturation, 0.0, 2.0, colors,
        resolution=0.1, on_change=lambda *a: app.push_ui_to_active_stream()
    )
    # Custom gamma mode switcher
    custom_gamma_mode_frame = tk.Frame(app.sdr_panel, bg=colors["bg"])
    custom_gamma_mode_frame.pack(fill="x", padx=5, pady=(8, 4))

    tk.Label(custom_gamma_mode_frame, text="Gamma Mode:", bg=colors["bg"], fg=colors["text_dim"]).pack(side="left")

    app.gamma_mode_sdr = tk.StringVar(value="stream")  # "stream" or "custom"

    ttk.Radiobutton(
        custom_gamma_mode_frame,
        text="Stream",
        variable=app.gamma_mode_sdr,
        value="stream",
        command=app.on_gamma_mode_change
    ).pack(side="left", padx=(10, 4))

    ttk.Radiobutton(
        custom_gamma_mode_frame,
        text="Custom (S1/S2)",
        variable=app.gamma_mode_sdr,
        value="custom",
        command=app.on_gamma_mode_change
    ).pack(side="left", padx=4)

    # Custom gamma buttons row
    custom_gamma_buttons = tk.Frame(app.sdr_panel, bg=colors["bg"])
    custom_gamma_buttons.pack(fill="x", padx=5, pady=(4, 8))

    app.custom_gamma_s1_btn = ttk.Button(
        custom_gamma_buttons,
        text="🎨 Custom Gamma S1",
        command=lambda: open_custom_gamma_menu_s1(app),
        state="disabled"
    )
    app.custom_gamma_s1_btn.pack(fill="x", side="left", padx=(0, 4))

    app.custom_gamma_s2_btn = ttk.Button(
        custom_gamma_buttons,
        text="🎨 Custom Gamma S2",
        command=lambda: open_custom_gamma_menu_s2(app),
        state="disabled"
    )
    app.custom_gamma_s2_btn.pack(fill="x", side="left")

    # HDR Panel
    app.hdr_panel = tk.LabelFrame(
        modes_frame,
        text=" ☀️ HDR - Color Correction",
        font=("Segoe UI", 9, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"]
    )
    app.hdr_panel.pack(side="left", fill="both", expand=True, padx=(0, 8))

    app.create_color_control_row(
        app.hdr_panel, "Brightness:", app.hdr_brightness, 1, 255,
        colors, on_change=lambda *a: app.push_ui_to_active_stream()
    )
    app.create_checkbox_with_var(app.hdr_panel, "Gamma On", app.hdr_gamma_enabled)
    app.create_color_control_row(
        app.hdr_panel, "Gamma:", app.hdr_gamma, 0.5, 3.0, colors,
        resolution=0.1, on_change=lambda *a: app.push_ui_to_active_stream()
    )
    app.create_checkbox_with_var(app.hdr_panel, "Saturation On", app.hdr_saturation_enabled)
    app.create_color_control_row(
        app.hdr_panel, "Saturation:", app.hdr_saturation, 0.0, 2.0, colors,
        resolution=0.1, on_change=lambda *a: app.push_ui_to_active_stream()
    )

    # Tonemap controls
    ttk.Checkbutton(app.hdr_panel, text="Light mapping", variable=app.tonemap_enabled).pack(anchor="w", padx=5, pady=2)

    mode_row = tk.Frame(app.hdr_panel, bg=colors["bg"])
    mode_row.pack(fill="x", padx=5, pady=(4, 8))

    tk.Label(mode_row, text="HDR Mode:", bg=colors["bg"], fg=colors["text_dim"]).pack(side="left")

    ttk.Radiobutton(
        mode_row,
        text="Gamma",
        variable=app.hdr_tonemap_mode,
        value="gamma"
    ).pack(side="left", padx=(10, 4))

    ttk.Radiobutton(
        mode_row,
        text="PQ",
        variable=app.hdr_tonemap_mode,
        value="pq"
    ).pack(side="left", padx=4)

    # Peak NITS
    peak_frame = tk.Frame(app.hdr_panel, bg=colors["bg"])
    peak_frame.pack(fill="x", padx=5)

    tk.Label(peak_frame, text="Peak (only gamma mod):", bg=colors["bg"], fg=colors["text_dim"]).pack(side="left")
    # Clip nits is a Standard-gamma-only ceiling: state/fg synced by
    # ui_panels.update_hdr_mode_ui on every hdr_tonemap_mode write.
    clip_gamma_mode = app.hdr_tonemap_mode.get() == "gamma"
    app.hdr_peak_label_val = tk.Label(peak_frame, textvariable=app.clip_nits, bg=colors["bg"],
                                      fg=colors["accent"] if clip_gamma_mode else colors["text_dim"])
    app.hdr_peak_label_val.pack(side="left", padx=(8, 4))

    app.clip_nits_scale = tk.Scale(
        app.hdr_panel,
        from_=1000, to=10000,
        resolution=100,
        orient="horizontal",
        variable=app.clip_nits,
        showvalue=0,
        bg=colors["bg"],
        fg=colors["text_main"],
        troughcolor=colors["border"],
        highlightthickness=0,
        state="normal" if clip_gamma_mode else "disabled"
    )
    app.clip_nits_scale.pack(fill="x", padx=5, pady=(4, 8))

    # Row with both PQ buttons
    pq_buttons_row = tk.Frame(app.hdr_panel, bg=colors["bg"])
    pq_buttons_row.pack(fill="x", padx=5, pady=(0, 4))

    app.pq_button_stream1 = ttk.Button(pq_buttons_row, text="🎨 PQ Curve Editor S1", command=lambda: open_pq_curve_s1(app))
    app.pq_button_stream1.pack(fill="x", side="left", padx=(0, 4))

    app.pq_button_stream2 = ttk.Button(pq_buttons_row, text="🎨 PQ Curve Editor S2", command=lambda: open_pq_curve_s2(app))
    app.pq_button_stream2.pack(fill="x", side="left")

    # Info Panel - Adaptive width (adjusts to available space)
    info_panel = tk.LabelFrame(
        modes_frame,
        text=" 📊 Information",
        font=("Segoe UI", 9, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"]
    )
    # Pack with expand=True to fill available space
    info_panel.pack(side="left", fill="both", expand=False, padx=(0, 0))
    # Remove fixed width - let panel adapt based on content and window size

    # Simple frame for information content (no scrollbar)
    info_content = tk.Frame(info_panel, bg=colors["bg"])
    info_content.pack(fill="both", expand=True, padx=5, pady=5)

    # FPS panels side by side with separator
    fps_frame = tk.Frame(info_content, bg=colors["bg"])
    fps_frame.pack(fill="x", pady=(0, 5))

    # Stream 1 FPS label (left side)
    app.info_stream1_label = tk.Label(
        fps_frame,
        text="Waiting for metrics...",
        justify="left",
        anchor="w",
        font=("Consolas", 9),
        bg=colors["bg"],
        fg=colors["text_main"]
    )
    app.info_stream1_label.pack(side="left", fill="x", expand=True, padx=(0, 4))

    # Vertical separator
    separator = tk.Frame(
        fps_frame,
        width=2,
        bg=colors["border"]
    )
    separator.pack(side="left", fill="y", padx=2)

    # Stream 2 FPS label (right side)
    app.info_stream2_label = tk.Label(
        fps_frame,
        text="Waiting for metrics...",
        justify="left",
        anchor="w",
        font=("Consolas", 9),
        bg=colors["bg"],
        fg=colors["text_main"]
    )
    app.info_stream2_label.pack(side="left", fill="x", expand=True, padx=(4, 0))

    # Horizontal separator between FPS panels and delays (colored like info panel border)
    sep1 = tk.Frame(info_content, height=2, bg=colors["border"])
    sep1.pack(fill="x", pady=(8, 5))

    # Common delays label (below FPS panels)
    app.info_delays_label = tk.Label(
        info_content,
        text="",
        justify="left",
        anchor="nw",
        font=("Consolas", 9),
        bg=colors["bg"],
        fg=colors["text_main"]
    )
    app.info_delays_label.pack(fill="x", pady=(5, 5))

    # Horizontal separator between delays and support section (colored like info panel border)
    sep2 = tk.Frame(info_content, height=2, bg=colors["border"])
    sep2.pack(fill="x", pady=(10, 8))

    #

    # Support header row
    support_header_frame = tk.Frame(info_content, bg=colors["bg"])
    support_header_frame.pack(fill="x", padx=5, pady=(10, 0))

    support_label = tk.Label(
        support_header_frame,
        text="Support the Developer",
        font=("Segoe UI", 9),
        bg=colors["bg"],
        fg=colors["text_main"]
    )
    support_label.pack(side="left")

    wallet_address_frame = tk.Frame(info_content, bg=colors["bg"])
    wallet_address_frame.pack(fill="x", padx=5, pady=(0, 5))

    app.usdt_wallet_address = "TYbZrXSy4v3gZRLcW7pYBsqNmKdjaQBrNh"

    # Single row: wallet address + green USDT TRC20 badge + copy button side by side
    wallet_row_frame = tk.Frame(wallet_address_frame, bg=colors["bg"])
    wallet_row_frame.pack(fill="x", pady=(10, 0))

    app.copy_btn = ttk.Button(
        wallet_row_frame,
        text="Copy Wallet Address",
        command=app.copy_wallet_address
    )
    app.copy_btn.pack(side="right")

    # Wallet address with green USDT TRC20 badge behind it
    wallet_inner_frame = tk.Frame(wallet_row_frame, bg=colors["panel_bg"])
    wallet_inner_frame.pack(side="left", fill="x", expand=True)

    app.wallet_address_label = tk.Label(
        wallet_inner_frame,
        text=app.usdt_wallet_address,
        font=("Segoe UI", 9),
        bg="#24283b",
        fg=colors["text_main"],
        justify="center"
    )
    app.wallet_address_label.pack(side="left", fill="x", expand=True, padx=(6, 0))

    usdt_badge = tk.Label(
        wallet_inner_frame,
        text="USDT TRC20",
        font=("Segoe UI", 9, "bold"),
        bg="#4caf50",
        fg="#1a1b26",
        padx=5,
        pady=2
    )
    usdt_badge.pack(side="left", padx=(4, 0))

    # HDR labels
    app.hdr_avg_label = tk.Label(
        app.hdr_panel,
        text="HDR Avg: 0 nits",
        font=("Segoe UI", 9),
        bg=colors["bg"],
        fg=colors["text_dim"]
    )
    app.hdr_avg_label.pack(anchor="w", pady=(4, 0))

    # HDR Peak NITS label
    app.hdr_peak_nits_label = tk.Label(
        app.hdr_panel,
        text="HDR Peak: 0 nits",
        font=("Segoe UI", 9),
        bg=colors["bg"],
        fg=colors["text_dim"]
    )
    app.hdr_peak_nits_label.pack(anchor="w", pady=(2, 0))


    # =========================
    # CONFIGURATION AND MAPPING (SIDE BY SIDE)
    # =========================
    config_mapping_row = tk.Frame(main, bg=colors["bg"])
    config_mapping_row.pack(fill="x", pady=(20, 5))

    # Left side - Configuration frame
    config_frame_left = tk.LabelFrame(
        config_mapping_row,
        text=" ⚙ Configuration",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"]
    )
    config_frame_left.pack(
        side="left",
        fill="both",
        expand=True,
        padx=(0, 8)
    )


    btn_row1 = tk.Frame(config_frame_left, bg=colors["bg"])
    btn_row1.pack(fill="x", pady=(8, 4), padx=5)

    ttk.Button(
        btn_row1,
        text="💾 Save Default",
        command=app.save_config_default
    ).pack(side="left", padx=2)

    ttk.Button(
        btn_row1,
        text="📂 Load from Memory",
        command=app.load_config_default
    ).pack(side="left", padx=2)

    ttk.Separator(btn_row1, orient="vertical").pack(fill="y", side="left", padx=(20, 20))

    ttk.Button(
        btn_row1,
        text="💾 Save As",
        command=app.save_config_as
    ).pack(side="left", padx=2)

    ttk.Button(
        btn_row1,
        text="📂 Load from File",
        command=app.load_config_from
    ).pack(side="left", padx=2)

    # Middle - Global Settings block (separate, right of Configuration)
    gs_frame = tk.LabelFrame(
        config_mapping_row,
        text=" 🌐 Global Settings",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"]
    )
    gs_frame.pack(side="left", fill="x", padx=(0, 8))

    ttk.Button(
        gs_frame,
        text="⚙ Global Settings",
        command=app.open_global_settings
    ).pack(side="left", padx=10, pady=8)

    # Middle - Optimization block (separate, right of Configuration)
    opt_frame = tk.LabelFrame(
        config_mapping_row,
        text=" ⚡ Optimization",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"]
    )
    opt_frame.pack(side="left", fill="x", padx=(0, 8))

    ttk.Button(
        opt_frame,
        text="⚙ Shader Optimizer",
        command=app.open_shader_optimizer
    ).pack(side="left", padx=10, pady=8)

    # Right side - Updates block
    updates_frame = tk.LabelFrame(
        config_mapping_row,
        text=" 🔔 Update",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"]
    )
    updates_frame.pack(side="left", fill="x", padx=(0, 8))

    # Check for updates button
    ttk.Button(
        updates_frame,
        text="✓ Check Updates",
        command=app.check_for_updates
    ).pack(side="left", padx=10, pady=8)

    # Version label (right side)
    version_label = tk.Label(
        updates_frame,
        text="ver. 1.0.3",
        font=("Consolas", 9),
        bg=colors["bg"],
        fg=colors["accent"]
    )
    version_label.pack(side="left", padx=(4, 10))

    # Right side - Mapping frame
    mapping_frame_right = tk.LabelFrame(
        config_mapping_row,
        text=" 🗺 Mapping",
        font=("Segoe UI", 10, "bold"),
        bg=colors["bg"],
        fg=colors["text_main"],
        bd=2,
        relief="flat",
        highlightthickness=1,
        highlightbackground=colors["border"]
    )
    mapping_frame_right.pack(side="left", fill="x")

    # Mapping button (dummy without functionality)
    ttk.Button(
        mapping_frame_right,
        text="🗺 Mapping",
        command=app.map_mapping_button
    ).pack(side="left", padx=10, pady=8)

    # =========================
    # WLED
    # =========================
    wled_add_frame = tk.Frame(main, bg=colors["bg"])
    wled_add_frame.pack(fill="x", pady=(15, 0))

    ttk.Separator(wled_add_frame).pack(fill="x", expand=True, side="left")

    app.wled_ip_combo = ttk.Combobox(
        wled_add_frame,
        textvariable=app.wled_ip_var,
        values=[],
        width=30
    )
    app.wled_ip_combo.pack(side="left", padx=(12, 6), fill="x", expand=True)

    scan_btn = tk.Button(
        wled_add_frame,
        text="🔍 Scan",
        font=("Segoe UI", 9),
        bg=colors["panel_bg"],
        fg=colors["text_main"],
        bd=0,
        command=app.scan_wled_devices,
        cursor="hand2"
    )
    scan_btn.pack(side="left", padx=(4, 8))

    add_btn = tk.Button(
        wled_add_frame,
        text="➕ Add",
        font=("Segoe UI", 9),
        bg=colors["panel_bg"],
        fg=colors["text_main"],
        bd=0,
        command=app.add_wled_device_from_input,
        cursor="hand2"
    )
    add_btn.pack(side="left", padx=(4, 8))

    ttk.Separator(wled_add_frame).pack(fill="x", expand=True, side="right")


    ttk.Label(main, text="WLED Devices:", font=("Segoe UI", 9, "bold")).pack(anchor="w")

    # =========================
    # WLED LIST (Scrollable when >5 devices)
    # =========================
    # Create container for scrollable list
    app.wled_container = tk.Frame(main, bg=colors["bg"])
    app.wled_container.pack(fill="both", expand=True, pady=(0, 15))

    # Canvas for scrolling device list (limited height)
    app.wled_canvas = tk.Canvas(app.wled_container, bg=colors["bg"], highlightthickness=0)
    scrollbar = ttk.Scrollbar(app.wled_container, orient="vertical", command=app.wled_canvas.yview)

    # Frame inside canvas for device placement
    app.wled_frame = tk.Frame(app.wled_canvas, bg=colors["bg"])

    # Frame inside Canvas (will stretch to full width)
    app.wled_window = app.wled_canvas.create_window(
        (0, 0),
        window=app.wled_frame,
        anchor="nw",
        width=1
    )

    # Update scroll region when content changes
    app.wled_frame.bind(
        "<Configure>",
        lambda e: app.wled_canvas.configure(
            scrollregion=app.wled_canvas.bbox("all")
        )
    )

    # Stretch frame to full width on Canvas resize
    app.wled_canvas.bind(
        "<Configure>",
        lambda e: app.wled_canvas.itemconfigure(
            app.wled_window,
            width=e.width
        )
    )

    # Scrollbar
    app.wled_canvas.configure(yscrollcommand=scrollbar.set)

    # Place
    app.wled_canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    # Block canvas size propagation (so height works correctly)
    app.wled_canvas.pack_propagate = lambda *args: None

    # Mouse wheel scrolling for WLED device list
    def _wled_on_mousewheel(event):
        """Scroll WLED device list with mouse wheel"""
        app.wled_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _wled_bind_wheel(event=None):
        app.wled_container.bind_all("<MouseWheel>", _wled_on_mousewheel)

    def _wled_unbind_wheel(event=None):
        try:
            app.wled_container.unbind_all("<MouseWheel>")
        except:
            pass

    # Bind mouse wheel when container enters, unbind when it leaves
    app.wled_container.bind("<Enter>", _wled_bind_wheel)
    app.wled_container.bind("<Leave>", _wled_unbind_wheel)

    # Initialize device list
    app.update_wled_list()

    # Sync UI
    for var in [
        app.sdr_brightness,
        app.sdr_gamma,
        app.sdr_gamma_enabled,
        app.sdr_saturation_enabled,
        app.sdr_saturation,
        app.hdr_brightness,
        app.hdr_gamma,
        app.hdr_gamma_enabled,
        app.hdr_saturation_enabled,
        app.hdr_saturation
    ]:
        var.trace_add("write", lambda *args: app.push_ui_to_active_stream())

    app.sync_ui_from_stream()

    # i18n: install the Toplevel auto-localization patch and translate the
    # static labels of this freshly built tree (core/i18n + gui/tk_i18n).
    try:
        from gui import tk_i18n
        tk_i18n.install(app.root)
        tk_i18n.localize(app.root)
    except Exception as e:
        print(f"[WARN] tk i18n install failed: {e}")
