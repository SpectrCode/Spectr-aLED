"""
Thermal controller + Temp Map window (Wave 1 refactoring, extracted from main.py)
===================================================================================
Owns:
  * the per-stream thermal model lifecycle (create / rebuild / carry-over / reset)
  * the background thermal simulation loop (one per stream)
  * the live Temp Map window (rendering 4x per second)

The app keeps the model instances on itself (`thermal_model_s1/s2`); the
controller reads all app state through the `app` reference and receives a
`devices_provider` callback (main.py's WLED_DEVICES global) to avoid a
circular import.
"""

import os
import time
import tkinter as tk
from tkinter import ttk

import numpy as np
from PIL import Image, ImageTk

# === THERMAL MODEL (background LED heat simulation) ===
try:
    from power.thermal_model import LEDThermalModel, ThermalConfig, thermal_colormap
    THERMAL_AVAILABLE = True
except Exception:
    THERMAL_AVAILABLE = False

from core.settings import TARGET_H, TARGET_W
from path_utils import resolve_resource_path


class ThermalController:
    """Thermal model lifecycle, simulation loop and Temp Map window."""

    def __init__(self, app, devices_provider):
        """
        Args:
            app: GPUCaptureApp instance
            devices_provider: callable() -> list of WLED device dicts
                              (main.WLED_DEVICES; passed as a callback to
                              avoid importing main from this module)
        """
        self.app = app
        self.devices_provider = devices_provider

    # ------------------------------------------------------------------
    # Grid / model lifecycle
    # ------------------------------------------------------------------
    def grid_size(self, stream: int):
        """Matrix grid size (W, H) in LED cells for the stream."""
        app = self.app
        # Thread-safe Tk read: this is also called from the thermal loop
        # worker thread (real-time density rebuild). An unguarded .get()
        # from a worker thread KILLS that thread (see _tkget).
        try:
            if stream == 1:
                w = app._tkget(app.input_target_w, None, retries=200)
                h = app._tkget(app.input_target_h, None, retries=200)
            else:
                w = app._tkget(app.input_target2_w, None, retries=200)
                h = app._tkget(app.input_target2_h, None, retries=200)
            w = int(w)
            h = int(h)
        except Exception:
            w, h = TARGET_W, TARGET_H
        return max(2, w), max(2, h)

    def create_model(self, stream: int):
        """Create a thermal model for the stream from the live LED settings."""
        st = self.app._led_settings(stream)
        w, h = self.grid_size(stream)
        cfg = ThermalConfig(
            leds_x=w, leds_y=h,
            density_x=max(1.0, float(st["density_w"])),
            density_y=max(1.0, float(st["density_h"])),
            ambient_temperature_c=float(st["ambient_c"]),
            # Radiation sees the same room as the air (walls = air T);
            # kept in sync live in loop().
            radiation_surrounding_temperature_c=float(st["ambient_c"]),
            thickness_m=max(0.0001, float(st["substrate_mm"]) / 1000.0),
            emissivity=min(1.0, max(0.0, float(st["thermal_emissivity"]))),
            convection_front_pct=min(100.0, max(
                0.0, float(st["thermal_convection_front_pct"]))),
            convection_back_pct=min(100.0, max(
                0.0, float(st["thermal_convection_back_pct"]))),
            radiation_front_pct=min(100.0, max(
                0.0, float(st["thermal_radiation_front_pct"]))),
            radiation_back_pct=min(100.0, max(
                0.0, float(st["thermal_radiation_back_pct"]))),
            convection_multiplier=max(0.0, float(st["thermal_convection_mult"])),
            radiation_multiplier=max(0.0, float(st["thermal_radiation_mult"])),
        )
        model = LEDThermalModel(cfg)
        self.apply_positions(model, stream)
        print(f"[OK] Thermal model S{stream}: {w}x{h} LEDs, grid {model.nx}x{model.ny}")
        return model

    def apply_positions(self, model, stream: int):
        """Set LED positions (row, col) after WLED mapping."""
        if model is None:
            return
        try:
            w, h = self.grid_size(stream)
            want = 1 if stream == 1 else 2
            rows, cols = [], []
            for dev in self.devices_provider():
                if dev.get("stream", 1) != want or not dev.get("mapping"):
                    continue
                for r, c in dev["mapping"]:
                    if 0 <= int(r) < h and 0 <= int(c) < w:
                        rows.append(int(r))
                        cols.append(int(c))
            if rows:
                model.set_led_positions(
                    np.array(rows, dtype=np.int32),
                    np.array(cols, dtype=np.int32)
                )
        except Exception:
            pass

    def rebuild(self, stream: int):
        """(Re)create the thermal model after mapping / grid size / LED
        density changes (density is applied in real time from the
        LED Settings window).

        The accumulated temperature state of the previous model is carried
        over, so a DLL restart, switching between screens / changing the
        mapping or editing the LED density does NOT reset the simulation
        back to ambient.
        """
        if not THERMAL_AVAILABLE:
            return
        app = self.app
        old = getattr(app, f"thermal_model_s{stream}", None)
        model = self.create_model(stream)
        if model is not None:
            self.carry_over(old, model)
            setattr(app, f"thermal_model_s{stream}", model)

    def carry_over(self, old, new):
        """Copy the temperature state from an old model into a new one.

        Same grid size: direct copy. Different grid size: bilinear resample
        of the old temperature field onto the new grid, so the accumulated
        heat is preserved even when the matrix size changes.
        """
        if old is None or new is None:
            return
        try:
            t_old = np.asarray(old.temperature_c, dtype=np.float64)
            if t_old.ndim != 2 or t_old.size == 0 or not np.all(np.isfinite(t_old)):
                return
            t_new = np.asarray(new.temperature_c)
            if t_new.ndim != 2 or t_new.size == 0:
                return
            if t_old.shape == t_new.shape:
                t_new[:] = t_old
            else:
                ny_o, nx_o = t_old.shape
                ny_n, nx_n = t_new.shape
                # horizontal (x) pass
                xs = np.linspace(0.0, 1.0, nx_n) * (nx_o - 1)
                xi = np.clip(np.floor(xs).astype(int), 0, nx_o - 1)
                xf = xs - xi
                ih = t_old[:, xi] + (
                    t_old[:, np.minimum(xi + 1, nx_o - 1)] - t_old[:, xi]
                ) * xf[None, :]
                # vertical (y) pass
                ys = np.linspace(0.0, 1.0, ny_n) * (ny_o - 1)
                yi = np.clip(np.floor(ys).astype(int), 0, ny_o - 1)
                yf = ys - yi
                t_new[:] = ih[yi] + (
                    ih[np.minimum(yi + 1, ny_o - 1)] - ih[yi]
                ) * yf[:, None]
        except Exception as e:
            print(f"[WARN] Failed to carry over thermal state: {e}")

    def loop(self, stream: int):
        """
        Background thermal simulation for one stream.

        Runs from the start of the application and keeps accumulating
        heat (or cooling the panel) using the latest per-LED brightness
        published by the process loop and the live LED settings.
        """
        if not THERMAL_AVAILABLE:
            return
        app = self.app
        frame_attr = f"thermal_frame_s{stream}"
        model_attr = f"thermal_model_s{stream}"
        last = time.perf_counter()
        while app.running:
            # Temp Map calculation disabled in LED Settings - skip the work
            if not bool(app._led_settings(stream)["temp_map_enabled"]):
                time.sleep(0.1)
                last = time.perf_counter()
                continue
            model = getattr(app, model_attr, None)
            if model is None:
                time.sleep(0.05)
                last = time.perf_counter()
                continue
            # LED density (LED Settings window) — apply in REAL TIME.
            # The physical sheet size and the thermal grid are derived from
            # the density at model creation, so a density change requires a
            # model rebuild. The accumulated temperature state is carried
            # over (see carry_over), so the panel does NOT
            # cool down to ambient when the user edits the density.
            st = app._led_settings(stream)
            new_dw = max(1.0, float(st["density_w"]))
            new_dh = max(1.0, float(st["density_h"]))
            if (abs(float(model.cfg.density_x) - new_dw) > 1e-6
                    or abs(float(model.cfg.density_y) - new_dh) > 1e-6):
                print(f"[INFO] S{stream} LED density changed to "
                      f"{new_dw:g} x {new_dh:g} LED/m - rebuilding thermal model")
                self.rebuild(stream)
                last = time.perf_counter()
                time.sleep(0.05)
                continue
            try:
                now = time.perf_counter()
                dt = min(max(now - last, 0.0), 0.5)
                last = now
                rgb = getattr(app, frame_attr)
                if rgb is not None and len(rgb) > 0 and len(rgb) == model.led_count:
                    # Offline WLED modules are unpowered - no crystal heat
                    # (brightness is already masked to 0 in the published
                    # frame) and no driver IC idle current ("холостой ход")
                    # either: the online mask zeroes their whole heat term.
                    online = getattr(
                        app, "online_mask1" if stream == 1 else "online_mask2",
                        None,
                    )
                    heat = model.brightness_to_heat_power(
                        rgb, app._led_settings(stream), online=online)
                else:
                    heat = None
                # Keep the cooling parameters in sync with Settings, so
                # the baseline and the calibration follow the user.
                st_live = app._led_settings(stream)
                amb = float(st_live["ambient_c"])
                model.cfg.ambient_temperature_c = amb
                # The radiating "walls" are the same room as the air.
                model.cfg.radiation_surrounding_temperature_c = amb
                model.cfg.emissivity = min(1.0, max(0.0, float(
                    st_live["thermal_emissivity"])))
                model.cfg.convection_front_pct = min(100.0, max(0.0, float(
                    st_live["thermal_convection_front_pct"])))
                model.cfg.convection_back_pct = min(100.0, max(0.0, float(
                    st_live["thermal_convection_back_pct"])))
                model.cfg.radiation_front_pct = min(100.0, max(0.0, float(
                    st_live["thermal_radiation_front_pct"])))
                model.cfg.radiation_back_pct = min(100.0, max(0.0, float(
                    st_live["thermal_radiation_back_pct"])))
                model.cfg.convection_multiplier = max(0.0, float(
                    st_live["thermal_convection_mult"]))
                model.cfg.radiation_multiplier = max(0.0, float(
                    st_live["thermal_radiation_mult"]))
                if dt > 0.0:
                    max_dt = model.cfg.max_dt
                    steps = max(1, int(np.ceil(dt / max_dt)))
                    sdt = dt / steps
                    # Per-LED driver IC heat is already inside `heat`
                    # (brightness_to_heat_power) - no global mcu source.
                    for _ in range(steps):
                        model.update(heat, sdt)
            except Exception as e:
                print(f"[WARN] Thermal loop S{stream}: {e}")
                last = time.perf_counter()
            time.sleep(0.008)

    def open_temp_map(self, stream: int):
        """Open (or focus) the live Temp Map window for one stream.

        Shows the temperature map of the LED matrix, stretched to fill
        the window (aspect ratio preserved) with the Min/Max/Mean readout.
        The simulation itself runs in the background from the start of the
        application. The image is refreshed 4 times per second.
        """
        app = self.app
        attr = f"temp_map_win_s{stream}"
        prev = getattr(app, attr, None)
        if prev is not None:
            try:
                if prev.winfo_exists():
                    prev.lift()
                    prev.focus_set()
                    return
            except Exception:
                pass

        # Make sure a live thermal model exists for this stream
        model = getattr(app, f"thermal_model_s{stream}", None)
        if model is None and THERMAL_AVAILABLE:
            self.rebuild(stream)
            model = getattr(app, f"thermal_model_s{stream}", None)

        colors = app.colors
        win = tk.Toplevel(app.root)
        setattr(app, attr, win)
        win.title(f"Temp Map — Stream {stream}")
        win.configure(bg=colors["bg"])
        win.resizable(True, True)
        win.minsize(420, 380)

        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        w = min(760, int(sw * 0.9))
        h = int(660 * 1.3)  # starting height is +30% (660 -> 858 px)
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

        # === Рамка из background.png со всех четырёх сторон (как в окне PQ) ===
        # Основной Canvas (фон) внизу, внутренний контейнер поверх него
        main_canvas = tk.Canvas(win, highlightthickness=0, bd=0)
        main_canvas.pack(fill="both", expand=True)

        # Загружаем фоновое изображение - сохраняем оригинал для ресайза
        temp_bg_original = None
        bg_item = None
        try:
            # Use path_utils to resolve background image location
            bg_path = resolve_resource_path("background.png")
            if os.path.exists(bg_path):
                temp_bg_original = Image.open(bg_path).convert("RGBA")
                # Начальный фон под текущий размер окна
                initial_width = max(2, win.winfo_width())
                initial_height = max(2, win.winfo_height())
                bg_img = temp_bg_original.resize(
                    (initial_width, initial_height), Image.Resampling.LANCZOS
                )
                bg_photo = ImageTk.PhotoImage(bg_img)
                # Держим живую ссылку на PhotoImage
                setattr(app, f"temp_map_bg_s{stream}", bg_photo)
                bg_item = main_canvas.create_image(0, 0, image=bg_photo, anchor="nw")
        except Exception as e:
            print(f"[WARN] Failed to load background for Temp Map S{stream}: {e}")

        # Внутренний контейнер (внутри canvas) - фон виден рамкой по краям
        main_container = ttk.Frame(main_canvas)
        main_window_item = main_canvas.create_window(
            5,
            5,
            anchor="nw",
            window=main_container
        )

        # Растягиваем фон при изменении размера окна + держим контейнер внутри
        def _resize_background(event):
            if bg_item is not None and temp_bg_original is not None:
                try:
                    new_width = max(2, event.width)
                    new_height = max(2, event.height)
                    resized_img = temp_bg_original.resize(
                        (new_width, new_height), Image.Resampling.LANCZOS
                    )
                    new_photo = ImageTk.PhotoImage(resized_img)
                    setattr(app, f"temp_map_bg_s{stream}", new_photo)
                    main_canvas.itemconfig(bg_item, image=new_photo)
                except Exception:
                    pass
                main_canvas.itemconfigure(
                    main_window_item,
                    width=max(0, event.width - 10),
                    height=max(0, event.height - 10)
                )

        main_canvas.bind("<Configure>", _resize_background)
        # ========================================================================

        stats = tk.Label(
            main_container, text="", font=("Consolas", 10),
            bg=colors["bg"], fg=colors["text_main"], anchor="w", justify="left"
        )
        stats.pack(fill="x", padx=14, pady=(10, 4))

        canvas = tk.Canvas(main_container, bg="#0d0f17", highlightthickness=1,
                           highlightbackground=colors["border"])
        canvas.pack(fill="both", expand=True, padx=14, pady=(0, 6))

        bottom = tk.Frame(main_container, bg=colors["bg"])
        bottom.pack(fill="x", padx=14, pady=(0, 10))
        ttk.Button(
            bottom,
            text="Reset (cool down)",
            command=lambda s=stream: self.reset(s)
        ).pack(side="left")
        legend_label = tk.Label(
            bottom, text="", bg=colors["bg"], fg=colors["text_dim"],
            font=("Consolas", 9)
        )
        legend_label.pack(side="right")

        render_holder = {}

        # Re-render immediately when the window/canvas is resized so the
        # map stretches with the window (dark zone stays the same size
        # as the window padding, aspect ratio preserved)
        def _on_canvas_resize(_event=None):
            try:
                m = getattr(app, f"thermal_model_s{stream}", None)
                if m is not None and win.winfo_exists():
                    self.render_map(canvas, stats, legend_label, m, render_holder)
            except Exception:
                pass

        canvas.bind("<Configure>", _on_canvas_resize)

        def _poll():
            try:
                if not win.winfo_exists():
                    return
                model = getattr(app, f"thermal_model_s{stream}", None)
                if model is None:
                    stats.config(text="Model not created (thermal_model unavailable)")
                else:
                    self.render_map(canvas, stats, legend_label, model, render_holder)
            except Exception as e:
                try:
                    stats.config(text=f"[WARN] {e}")
                except Exception:
                    pass
            try:
                win.after(250, _poll)  # 4 updates per second
            except Exception:
                pass

        win.after(250, _poll)  # 4 updates per second

        def _on_close():
            setattr(app, attr, None)
            try:
                win.destroy()
            except Exception:
                pass

        win.protocol("WM_DELETE_WINDOW", _on_close)

    def render_map(self, canvas, stats, legend_label, model, holder):
        """Draw the temperature map stretched to fill the canvas
        (aspect ratio preserved).

        Fixed color scale: minimum = ambient air temperature from the
        LED Settings, maximum = 70 °C. Everything above 70 °C is shown
        in white.
        """
        t = model.temperature_c.copy()
        vmin = max(0.0, float(model.cfg.ambient_temperature_c))
        vmax = 70.0  # fixed upper bound of the scale, °C

        rgb_arr = thermal_colormap(t, vmin, vmax, over_color=(255, 255, 255))
        img = Image.fromarray(rgb_arr, "RGB")

        # Display size: fill the canvas, matrix aspect ratio always
        # preserved (dark zone around the map shrinks to the same size
        # as the window padding / outer frame)
        cw = max(160, canvas.winfo_width())
        ch = max(160, canvas.winfo_height())
        scale = min(float(cw), float(ch)) / float(max(img.size))
        dw = max(2, int(img.size[0] * scale))
        dh = max(2, int(img.size[1] * scale))
        img = img.resize((dw, dh), Image.BILINEAR)

        photo = ImageTk.PhotoImage(img)
        canvas.delete("all")
        canvas.create_image(cw // 2, ch // 2, image=photo)
        holder["image"] = photo  # keep a reference

        # Sheet size in cm, derived from LED count and density
        # (width = leds_x / density_x, height = leds_y / density_y)
        sheet_w_cm = float(model.width_m) * 100.0
        sheet_h_cm = float(model.height_m) * 100.0
        stats.config(
            text=(
                f"Min {float(t.min()):.1f} °C | Max {float(t.max()):.1f} °C | "
                f"Mean {float(t.mean()):.1f} °C | "
                f"Grid {model.nx}x{model.ny} | LEDs {model.led_count} | "
                f"Sheet {sheet_w_cm:.1f} x {sheet_h_cm:.1f} cm"
            )
        )
        over_count = int(np.sum(t > vmax)) if t.size else 0
        legend_label.config(
            text=f"Scale: {vmin:.0f} ... {vmax:.0f} °C (above {vmax:.0f} °C — white)"
            + (f" | >{vmax:.0f} °C: {over_count} cl." if over_count else "")
        )

    def reset(self, stream: int):
        """Reset the thermal state of a stream to ambient temperature."""
        model = getattr(self.app, f"thermal_model_s{stream}", None)
        if model is not None:
            model.reset()
