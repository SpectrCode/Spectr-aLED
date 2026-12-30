"""
Live LED settings window (one per stream).

Extracted from GPUCaptureApp.open_led_settings in main.py (refactor wave 1).
Behavior is unchanged; the app instance is passed in as `app`.
"""

import os
import tkinter as tk
from tkinter import ttk

from path_utils import resolve_resource_path
from PIL import Image, ImageTk


def open_led_settings_window(app, stream: int):
    """Open (or focus) the live LED settings window for one stream.

    All fields apply instantly on change - no Save / Close buttons.
    The window is resizable.
    """
    attr = f"led_settings_win_s{stream}"
    prev = getattr(app, attr, None)
    if prev is not None:
        try:
            if prev.winfo_exists():
                prev.lift()
                prev.focus_set()
                return
        except Exception:
            pass

    st = app._led_settings(stream)
    colors = app.colors

    win = tk.Toplevel(app.root)
    setattr(app, attr, win)
    win.title(f"LED Settings — Stream {stream}")
    win.configure(bg=colors["bg"])
    win.resizable(True, True)
    win.minsize(400, 460)

    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    w = min(480, int(sw * 0.9))
    h = 800
    x = int((sw - w) / 2)
    y = max(0, int((sh - h) / 2))
    win.geometry(f"{w}x{h}+{x}+{y}")

    try:
        from gui.window_utils import apply_dark_mode_to_tk_window
        win.update_idletasks()
        apply_dark_mode_to_tk_window(win)
        win.after(100, lambda: apply_dark_mode_to_tk_window(win))
    except Exception:
        pass

    def _var(key):
        v = tk.StringVar(value=f"{st[key]:g}")
        v.trace_add("write", lambda *a, k=key: app._on_led_setting_change(stream, k, v))
        return v

    # --- Background canvas (same pattern as Shader Optimization window) ---
    main_canvas = tk.Canvas(win, highlightthickness=0, bd=0, bg=colors["bg"])
    main_canvas.pack(fill="both", expand=True)

    bg_original = None
    bg_item = None
    try:
        # Use path_utils to resolve background image location
        bg_path = resolve_resource_path("background.png")
        if os.path.exists(bg_path):
            bg_original = Image.open(bg_path).convert("RGBA")
            bg_photo = ImageTk.PhotoImage(
                bg_original.resize((w, h), Image.Resampling.LANCZOS))
            setattr(app, f"led_settings_bg_s{stream}", bg_photo)
            bg_item = main_canvas.create_image(0, 0, image=bg_photo, anchor="nw")
    except Exception:
        pass

    # --- Main container (offset from edges so the background frame is visible) ---
    body = tk.Frame(main_canvas, bg=colors["bg"], padx=14, pady=12)
    content_win = main_canvas.create_window(10, 10, anchor="nw", window=body)
    body.columnconfigure(0, weight=1)

    _bg_last_size = [w, h]

    def _fit_background():
        """Resize the background to the VISIBLE canvas size (it never scrolls)."""
        if not (bg_item and bg_original):
            return
        ew = main_canvas.winfo_width()
        eh = main_canvas.winfo_height()
        if ew < 2 or eh < 2 or (ew, eh) == tuple(_bg_last_size):
            return
        _bg_last_size[:] = [ew, eh]
        try:
            resized = bg_original.resize((ew, eh), Image.Resampling.LANCZOS)
            bg_photo = ImageTk.PhotoImage(resized)
            setattr(app, f"led_settings_bg_s{stream}", bg_photo)
            main_canvas.itemconfig(bg_item, image=bg_photo)
        except Exception:
            pass

    def _stick_bg():
        """Pin the background to the current viewport so it never scrolls
        away — only the content container moves under it."""
        if bg_item is None:
            return
        try:
            y_top = main_canvas.canvasy(0)
            main_canvas.coords(bg_item, 0, int(y_top))
        except Exception:
            pass

    def _on_bg_resize(event):
        _fit_background()
        _stick_bg()
        main_canvas.itemconfigure(content_win, width=event.width - 20)

    main_canvas.bind("<Configure>", _on_bg_resize)

    # --- Scrolling: content can be taller than the 800px window ---
    main_canvas.config(yscrollincrement=16)

    def _update_scrollregion(*_a):
        # Скролл-регион = только контент (и минимально высота окна),
        # чтобы фон, «прилепленный» к viewport, не влиял на диапазон
        try:
            cw = main_canvas.winfo_width()
            ch = main_canvas.winfo_height()
            cb = main_canvas.bbox(content_win)
            if cb:
                ch = max(ch, cb[3] + 10)
            main_canvas.config(scrollregion=(0, 0, cw, ch))
        except Exception:
            pass

    # add="+": bind() без этого флага ПОДМЕНИЛ бы обработчик выше,
    # из-за чего фон и контент перестали бы адаптироваться к размеру окна
    main_canvas.bind("<Configure>", _update_scrollregion, add="+")
    body.bind("<Configure>", _update_scrollregion)

    def _on_mousewheel(event):
        try:
            if not win.winfo_exists():
                return
        except Exception:
            return
        main_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        _stick_bg()

    win.bind_all("<MouseWheel>", _on_mousewheel)

    def section(title):
        """A block with the same frame style as the main GUI panels."""
        frame = tk.LabelFrame(
            body,
            text=f" {title}",
            font=("Segoe UI", 10, "bold"),
            bg=colors["bg"],
            fg=colors["text_main"],
            bd=2,
            relief="flat",
            highlightthickness=1,
            highlightbackground=colors["border"]
        )
        frame.pack(fill="x", pady=8)
        frame.columnconfigure(0, weight=1)
        return frame

    def add_fields(frame, entries):
        for i, (key, label) in enumerate(entries):
            tk.Label(frame, text=label, anchor="e",
                     bg=colors["bg"], fg=colors["text_main"]).grid(
                row=i, column=0, sticky="e", padx=(0, 8), pady=2)
            entry = tk.Entry(frame, textvariable=_var(key), width=10, justify="right",
                             bg=colors["panel_bg"], fg=colors["text_main"],
                             insertbackground=colors["text_main"], relief="flat",
                             highlightthickness=1, highlightbackground=colors["border"],
                             highlightcolor=colors["accent"])
            entry.grid(row=i, column=1, sticky="we", padx=(0, 16), pady=2)

    def add_fields_h(frame, entries):
        """Same fields as add_fields, but laid out in a HORIZONTAL row:
        label on the LEFT + entry on the right, pairs spread across the width."""
        for i, (key, label) in enumerate(entries):
            lc, ec = 2 * i, 2 * i + 1
            frame.columnconfigure(ec, weight=1)
            entry = tk.Entry(frame, textvariable=_var(key), width=10, justify="right",
                             bg=colors["panel_bg"], fg=colors["text_main"],
                             insertbackground=colors["text_main"], relief="flat",
                             highlightthickness=1, highlightbackground=colors["border"],
                             highlightcolor=colors["accent"])
            entry.grid(row=0, column=ec, sticky="e", padx=(0, 16), pady=2)
            tk.Label(frame, text=label, anchor="e",
                     bg=colors["bg"], fg=colors["text_main"]).grid(
                row=0, column=lc, sticky="e", padx=(0, 8), pady=2)

    add_fields_h(section("Crystal Current (mA)"), [
        ("r_ma", "Red"),
        ("g_ma", "Green"),
        ("b_ma", "Blue"),
    ])

    add_fields(section("LED Driver IC (mA)"), [
        ("mcu_ma", "Consumption per LED"),
    ])

    # --- LED SUPPLY VOLTAGE: 3.0 ... 5.2 V (live slider) ---
    lv_frame = section("🔌 LED Voltage")

    def _lv_cmd(v):
        try:
            fv = min(5.2, max(3.0, round(float(v), 1)))
        except Exception:
            return
        st["led_voltage"] = fv
        lv_val.set(f"{fv:.1f} V")
        print(f"[INFO] S{stream} LED supply voltage: {fv:.1f} V")

    lv_holder = tk.Frame(lv_frame, bg=colors["bg"])
    lv_holder.pack(fill="x", padx=6, pady=(2, 8))
    lv_holder.columnconfigure(2, weight=1)
    tk.Label(lv_holder, text="LED supply voltage", anchor="w",
             bg=colors["bg"], fg=colors["text_main"]).grid(
        row=0, column=0, sticky="we", padx=(0, 8), pady=2)
    lv_val = tk.StringVar(value=f"{float(st.get('led_voltage', 5.0)):.1f} V")
    tk.Label(lv_holder, textvariable=lv_val, width=5, justify="right",
             bg=colors["bg"], fg=colors["accent"],
             font=("Consolas", 9)).grid(
        row=0, column=1, sticky="e", padx=(0, 4), pady=2)
    lv_scale = tk.Scale(lv_holder, from_=3.0, to=5.2, orient="horizontal",
                        resolution=0.1, showvalue=False, command=_lv_cmd,
                        bg=colors["bg"], fg=colors["text_main"],
                        troughcolor=colors["border"], highlightthickness=0,
                        width=8)
    lv_scale.grid(row=0, column=2, sticky="we", padx=(4, 0), pady=2)
    lv_scale.set(min(5.2, max(3.0, float(st.get("led_voltage", 5.0)))))

    add_fields_h(section("Crystal Efficiency (%)"), [
        ("eff_r_pct", "Red"),
        ("eff_g_pct", "Green"),
        ("eff_b_pct", "Blue"),
    ])

    add_fields(section("Losses"), [
        ("loss_pct", "PSU and wire losses, %"),
    ])

    # --- Temp Map thermal model: substrate / surface / calibration ---
    add_fields(section("Thermal Model (Temp Map)"), [
        ("substrate_mm", "Substrate thickness, mm"),
        ("thermal_emissivity", "Surface emissivity (0.1...1.0)"),
        ("thermal_convection_front_pct", "Front side convection, % (0...100)"),
        ("thermal_convection_back_pct", "Back side convection, % (0...100)"),
        ("thermal_radiation_front_pct", "Front side radiation, % (0...100)"),
        ("thermal_radiation_back_pct", "Back side radiation, % (0...100)"),
        ("thermal_convection_mult", "Convection multiplier"),
        ("thermal_radiation_mult", "Radiation multiplier"),
    ])

    # --- POWER LIMIT: numeric limit (W) + response mode + on/off toggle ---
    pl_frame = section("⚡ Power Limit")

    def _pl_enabled():
        return bool(st.get("power_limit_enabled", False))

    def _pl_refresh():
        if _pl_enabled():
            pl_var.set("⏸ Power Limit: ON  (click to disable)")
            pl_status.config(text="Brightness drops automatically when the power limit is exceeded",
                             fg=colors["success"])
        else:
            pl_var.set("▶ Power Limit: OFF  (click to enable)")
            pl_status.config(text="Power limiting is disabled",
                             fg=colors["text_dim"])

    def _pl_toggle():
        st["power_limit_enabled"] = not _pl_enabled()
        if not st["power_limit_enabled"]:
            # Restore full brightness instantly when switching off
            setattr(app, f"_pl_factor_s{stream}", 1.0)
        _pl_refresh()
        print(f"[INFO] S{stream} Power Limit: "
              f"{'enabled' if st['power_limit_enabled'] else 'disabled'}")

    # Response mode: fast — hard snap / smooth — gradual
    pl_mode = tk.StringVar(
        value="smooth" if bool(st.get("power_limit_smooth", False)) else "fast")

    def _pl_mode_change(*_a):
        smooth = (pl_mode.get() == "smooth")
        if st.get("power_limit_smooth", False) != smooth:
            st["power_limit_smooth"] = smooth
            print(f"[INFO] S{stream} Power Limit mode: "
                  f"{'smooth' if smooth else 'fast'}")

    pl_mode.trace_add("write", _pl_mode_change)
    mode_row = tk.Frame(pl_frame, bg=colors["bg"])
    mode_row.grid(row=0, column=0, columnspan=2, sticky="we", padx=2, pady=2)
    tk.Label(mode_row, text="Mode", anchor="w",
             bg=colors["bg"], fg=colors["text_main"]).pack(side="left", pady=2)
    ttk.Radiobutton(mode_row, text="⚡ Fast", variable=pl_mode,
                    value="fast", command=_pl_mode_change).pack(side="left")
    ttk.Radiobutton(mode_row, text="🌊 Smooth", variable=pl_mode,
                    value="smooth", command=_pl_mode_change).pack(side="left", padx=(12, 0))

    # Numeric power limit (W) — same row as the mode selection, in the right corner
    pl_entry = tk.Entry(mode_row, textvariable=_var("power_limit_w"), width=10, justify="right",
                        bg=colors["panel_bg"], fg=colors["text_main"],
                        insertbackground=colors["text_main"], relief="flat",
                        highlightthickness=1, highlightbackground=colors["border"],
                        highlightcolor=colors["accent"])
    pl_entry.pack(side="right", padx=(8, 14))  # 14 + 2 (отступ mode_row) = 16 px от правого края
    tk.Label(mode_row, text="Limit (W)", anchor="e",
             bg=colors["bg"], fg=colors["text_main"]).pack(side="right", padx=(0, 8))

    # On/off toggle — at the bottom, right above the status line
    pl_var = tk.StringVar()
    ttk.Button(pl_frame, textvariable=pl_var, command=_pl_toggle).grid(
        row=1, column=0, columnspan=2, sticky="we", padx=8, pady=(8, 2))

    pl_status = tk.Label(
        pl_frame, text="", anchor="w",
        font=("Segoe UI", 9),
        bg=colors["bg"], fg=colors["text_dim"]
    )
    pl_status.grid(row=2, column=0, columnspan=2, sticky="we", padx=10, pady=(0, 8))
    _pl_refresh()

    add_fields_h(section("LED Density"), [
        ("density_w", "Along width (LED/m)"),
        ("density_h", "Along height (LED/m)"),
    ])

    add_fields(section("Environment"), [
        ("ambient_c", "Air temperature (°C)"),
    ])

    # --- TEMP MAP: calculation on/off toggle ---
    tm_frame = section("🌡 Temp Map")

    def _tm_enabled():
        return bool(st.get("temp_map_enabled", True))

    def _tm_refresh():
        if _tm_enabled():
            tm_var.set("⏸ Calculation: ON  (click to disable)")
            tm_status.config(text="Background heat simulation is running",
                             fg=colors["success"])
        else:
            tm_var.set("▶ Calculation: OFF  (click to enable)")
            tm_status.config(text="Background heat simulation is paused",
                             fg=colors["text_dim"])

    def _tm_toggle():
        st["temp_map_enabled"] = not _tm_enabled()
        _tm_refresh()
        print(f"[INFO] S{stream} Temp Map calculation: "
              f"{'enabled' if st['temp_map_enabled'] else 'disabled'}")

    tm_var = tk.StringVar()
    ttk.Button(tm_frame, textvariable=tm_var, command=_tm_toggle).grid(
        row=0, column=0, sticky="we", padx=8, pady=(8, 2))
    tm_status = tk.Label(
        tm_frame, text="", anchor="w",
        font=("Segoe UI", 9),
        bg=colors["bg"], fg=colors["text_dim"]
    )
    tm_status.grid(row=1, column=0, sticky="we", padx=10, pady=(0, 8))
    _tm_refresh()

    # --- OVERHEAT PROTECTION: toggle + temperatures + zone/min sliders ---
    oh_frame = section("🔥 Overheat Protection")

    def _oh_enabled():
        return bool(st.get("overheat_enabled", False))

    def _oh_refresh():
        if _oh_enabled():
            oh_var.set("⏸ Overheat Protection: ON  (click to disable)")
            oh_status.config(
                text=("Reads the zone temperatures from the live Temp Map: "
                      "brightness ramps LINEARLY from 100 % (at the "
                      "\"starts at\" temperature) down to the minimum "
                      "allowed value (at the \"min at\" temperature). "
                      "Zone size — LED block per zone (1 = 1×1 pixel). "
                      "No dimming while the map is still cold"),
                fg=colors["success"])
        else:
            oh_var.set("▶ Overheat Protection: OFF  (click to enable)")
            oh_status.config(text="Overheat protection is disabled",
                             fg=colors["text_dim"])

    def _oh_toggle():
        st["overheat_enabled"] = not _oh_enabled()
        if not st["overheat_enabled"]:
            # Restore full brightness instantly when switching off
            setattr(app, f"_oh_px_s{stream}", None)
            setattr(app, f"_oh_gain_s{stream}", None)
        _oh_refresh()
        print(f"[INFO] S{stream} Overheat protection: "
              f"{'enabled' if st['overheat_enabled'] else 'disabled'}")

    oh_var = tk.StringVar()
    ttk.Button(oh_frame, textvariable=oh_var, command=_oh_toggle).grid(
        row=0, column=0, sticky="we", padx=8, pady=(8, 2))

    oh_row = tk.Frame(oh_frame, bg=colors["bg"])
    oh_row.grid(row=1, column=0, sticky="we", padx=4, pady=(2, 2))
    add_fields_h(oh_row, [
        ("overheat_max_temp_c", "Dimming starts at (°C)"),
        ("overheat_min_pct", "Min brightness (%)"),
    ])

    def _oh_slider(row, text, from_, to, key, default, fmt, is_int):
        """Slider row: label | value | scale — applied live to st."""
        holder = tk.Frame(oh_frame, bg=colors["bg"])
        holder.grid(row=row, column=0, sticky="we", padx=6, pady=(4, 2))
        holder.columnconfigure(2, weight=1)
        tk.Label(holder, text=text, anchor="w",
                 bg=colors["bg"], fg=colors["text_main"]).grid(
            row=0, column=0, sticky="we", padx=(0, 8), pady=2)
        val = tk.StringVar(value=fmt(st.get(key, default)))
        tk.Label(holder, textvariable=val, width=5, justify="right",
                 bg=colors["bg"], fg=colors["accent"],
                 font=("Consolas", 9)).grid(
            row=0, column=1, sticky="e", padx=(0, 4), pady=2)

        def _cmd(v):
            try:
                iv = int(round(float(v))) if is_int else float(v)
            except Exception:
                return
            st[key] = iv
            val.set(fmt(iv))

        sl = tk.Scale(holder, from_=from_, to=to, orient="horizontal",
                      resolution=1, showvalue=False, command=_cmd,
                      bg=colors["bg"], fg=colors["text_main"],
                      troughcolor=colors["border"], highlightthickness=0,
                      width=8)
        sl.grid(row=0, column=2, sticky="we", padx=(4, 0), pady=2)
        sl.set(st.get(key, default))

    # Zone zonation: 1x1 pixel (default) ... up to 10x10 LED blocks
    _oh_slider(2, "Zone size (LEDs/zone)", 1, 10,
               "overheat_zone_size", 1, lambda v: f"{int(v)}×{int(v)}",
               True)
    # Temperature at which the zone brightness reaches its minimum
    _oh_slider(3, "Min brightness at (°C)", 40, 75,
               "overheat_floor_temp_c", 75, lambda v: f"{int(v)} °C",
               True)

    oh_status = tk.Label(
        oh_frame, text="", anchor="w",
        font=("Segoe UI", 9),
        bg=colors["bg"], fg=colors["text_dim"]
    )
    oh_status.grid(row=4, column=0, sticky="we", padx=10, pady=(0, 8))
    _oh_refresh()

    # --- Live readout (auto-updated while the window is open) ---
    readout_frame = section("Current Values")
    readout = tk.Label(readout_frame, text="", anchor="w", justify="left",
                       font=("Consolas", 10),
                       bg=colors["panel_bg"], fg=colors["text_main"])
    readout.grid(row=0, column=0, sticky="we", padx=8, pady=(6, 8), ipady=6)

    def _poll():
        try:
            if not win.winfo_exists():
                return
            p = getattr(app, f"led_power_s{stream}", None) or {}
            if p.get("leds", 0) > 0:
                text = (
                    f"LED:     {p['leds']}\n"
                    f"Current: {p['current_ma'] / 1000.0:.2f} A\n"
                    f"Power:   {p['power_w']:.2f} W (incl. losses)"
                )
                fg = colors["success"]
                pl = getattr(app, f"_pl_factor_s{stream}", 1.0)
                if bool(st.get("power_limit_enabled", False)) and pl < 0.999:
                    text += (f"\n⚡ PwrLmt: ACTIVE — brightness ×{pl:.3f}")
                    fg = colors["warning"]
                # Overheat Protection status (from the async controller)
                if bool(st.get("overheat_enabled", False)):
                    oh_stats = getattr(app, f"_oh_stats_s{stream}", None)
                    oh_px = getattr(app, f"_oh_px_s{stream}", None)
                    if oh_px is not None and oh_stats is not None:
                        t_floor = float(oh_stats.get("t_floor", 0.0))
                        text += (
                            f"\n🔥 Overheat: ACTIVE — map T_max {oh_stats['t_now_max']:.1f}°C,"
                            f" {oh_stats['zones_dimmed']} zone(s) dimmed,"
                            f" min ×{oh_stats['g_min_actual']:.2f}"
                            f" (ramp {oh_stats['t_limit']:.0f}°C → {t_floor:.0f}°C)")
                        fg = colors["warning"]
                    elif oh_stats is not None:
                        t_floor = float(oh_stats.get("t_floor", 0.0))
                        text += (
                            f"\n🔥 Overheat: OK — map T_max {oh_stats['t_now_max']:.1f}°C"
                            f" ≤ {oh_stats['t_limit']:.0f}°C"
                            f" (ramp → {t_floor:.0f}°C)")
                readout.config(text=text, fg=fg)
            else:
                readout.config(text="Stream is off or has no WLED modules",
                               fg=colors["text_dim"])
        except Exception:
            pass
        try:
            win.after(300, _poll)
        except Exception:
            pass

    win.after(300, _poll)

    # --- Минимальная ширина окна: не даём сузить меньше естественной ширины контента ---
    def _fit_min_width():
        try:
            win.update_idletasks()
            min_w = max(480, body.winfo_reqwidth() + 40)
            if win.winfo_width() < min_w:
                dx = min_w - win.winfo_width()
                win.geometry(f"{min_w}x{win.winfo_height()}+"
                             f"{max(0, win.winfo_x() - dx // 2)}+{win.winfo_y()}")
            win.minsize(min_w, 460)
        except Exception:
            pass

    win.after(100, _fit_min_width)

    def _on_close():
        try:
            win.unbind_all("<MouseWheel>")
        except Exception:
            pass
        setattr(app, attr, None)
        try:
            win.destroy()
        except Exception:
            pass

    win.protocol("WM_DELETE_WINDOW", _on_close)
