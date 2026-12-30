"""UI panel helpers (refactoring step 4b).

Logic extracted from main.GPUCaptureApp:
  * update_hdr_mode_ui      -> ui_panels.update_hdr_mode_ui
  * update_mode_highlight   -> ui_panels.update_mode_highlight
  * update_nits_labels      -> ui_panels.update_nits_labels
  * _on_led_setting_change  -> ui_panels.on_led_setting_change
  * _create_temp_row        -> ui_panels.create_temp_row
  * update_gui_fps          -> ui_panels.update_gui_fps + update_power_labels
  * update_fps_counters     -> ui_panels.update_fps_counters

All widgets and runtime state stay on the app (labels, panels, FPS
counters, delay values); each function receives the app explicitly —
the same pattern as config_io.py / gui_panels.py. The GPUCaptureApp
methods are now thin facades, so external callers (app_state.py,
capture_loop.py, stream_processor.py, gui_panels.py,
led_settings_window.py) keep working unchanged.
"""

import time
import tkinter as tk
from tkinter import ttk

from core.i18n import t as _t


def update_hdr_mode_ui(app, *args):
    """Update UI for HDR mode."""
    # Qt mode has no Tk pq buttons (F2.1: main GUI tree is skipped by the
    # Qt shell); the trace stays harmless in that case.
    if getattr(app, "pq_button_stream1", None) is None:
        return
    mode = app.hdr_tonemap_mode.get()
    if mode == "pq":
        app.pq_button_stream1.configure(state="normal")
        app.pq_button_stream2.configure(state="normal")
    else:
        app.pq_button_stream1.configure(state="disabled")
        app.pq_button_stream2.configure(state="disabled")

    # Clip nits ceiling only applies in Standard gamma mode
    # (tonemap() -> processing.tone_map_clip_gamma runs on "gamma" only).
    clip_scale = getattr(app, "clip_nits_scale", None)
    if clip_scale is not None:
        clip_scale.configure(state="normal" if mode == "gamma" else "disabled")
    clip_label = getattr(app, "hdr_peak_label_val", None)
    if clip_label is not None:
        clip_label.configure(
            fg=app.colors["accent"] if mode == "gamma" else app.colors["text_dim"]
        )


def update_mode_highlight(app, hdr_active: bool):
    """Update HDR/SDR mode highlight."""
    # Qt shell mode (F2.1): the Tk panel tree does not exist; the nameplate
    # gets HDR state from QtBridge.nameplate instead.
    if getattr(app, "hdr_panel", None) is None:
        return
    success_color = "#9ece6a"  # Green color from app.colors
    text_main_color = "#c0caf5"

    if hdr_active:
        app.hdr_avg_label.config(text=f"{_t('HDR Avg')}: {app.avg_nits:.1f} nits")
        app.hdr_peak_nits_label.config(text=f"{_t('HDR Peak')}: {app.peak_nits:.1f} nits")
        # Highlight HDR panel in green
        app.hdr_panel.configure(
            fg=success_color,
            highlightbackground=success_color,
            highlightthickness=2
        )
        # Disable SDR panel highlighting
        app.sdr_panel.configure(
            fg=text_main_color,
            highlightbackground=app.colors["border"],
            highlightthickness=1
        )
    else:
        app.hdr_avg_label.config(text=f"{_t('HDR Avg')}: SDR")
        app.hdr_peak_nits_label.config(text=f"{_t('HDR Peak')}: SDR")
        # Highlight SDR panel in green
        app.sdr_panel.configure(
            fg=success_color,
            highlightbackground=success_color,
            highlightthickness=2
        )
        # Disable HDR panel highlighting
        app.hdr_panel.configure(
            fg=text_main_color,
            highlightbackground=app.colors["border"],
            highlightthickness=1
        )


def update_nits_labels(app):
    """Update nits labels with current avg/peak values."""
    if getattr(app, "hdr_avg_label", None) is None:
        return
    if not app.hdr_active:
        return

    # Limit update frequency - not more than 4 times per second (250 ms)
    current_time = time.perf_counter()
    if current_time - app.last_nits_update_time < 0.25:
        return

    app.last_nits_update_time = current_time
    app.hdr_avg_label.config(text=f"{_t('HDR Avg')}: {app.avg_nits:.1f} nits")
    app.hdr_peak_nits_label.config(text=f"{_t('HDR Peak')}: {app.peak_nits:.1f} nits")


def on_led_setting_change(app, stream: int, key: str, var):
    """Live-apply a settings field change (no Save button needed)."""
    try:
        val = float(str(var.get()).replace(",", ".").strip())
    except Exception:
        return  # keep the last valid value until the field can be parsed
    if val < 0:
        val = 0.0
    st = app._led_settings(stream)
    if st.get(key) != val:
        st[key] = val
        # Потребление по WLED-модулям пересчитается автоматически
        # (значения в списке обновляются из wled_dev_power каждые ~200 мс)


def create_temp_row(app, parent, stream: int):
    """One stream row inside the Power panel:
    value label (left) + Settings / Temp Map buttons (right)."""
    colors = app.colors
    row = tk.Frame(parent, bg=colors["bg"])
    row.pack(pady=(10, 2) if stream == 1 else (2, 10), padx=10, fill="x", expand=True)

    ttk.Button(
        row,
        text="🗺 Temp Map",
        width=13,
        command=lambda s=stream: app.open_temp_map(s)
    ).pack(side="right", padx=(4, 0))

    ttk.Button(
        row,
        text="⚙ Settings",
        width=11,
        command=lambda s=stream: app.open_led_settings(s)
    ).pack(side="right", padx=(4, 0))

    label = tk.Label(
        row,
        text=f"S{stream} 0 LED 0.0A / 0.0W",
        font=("Consolas", 10),
        bg=colors["bg"],
        fg=colors["text_main"],
        anchor="w"
    )
    label.pack(side="left", fill="x", expand=True)
    return label
def update_fps_counters(app):
    """Update FPS counters."""
    now = time.perf_counter()

    if now - app.last_fps_time >= 1.0:
        app.capture_fps_real = app.capture_count
        app.scale_fps_real = app.scale_count
        app.preview_fps_real = app.preview_count
        app.ddp_fps_real = app.ddp_frame_count
        app.sacn1_fps_real = app.sacn1_frame_count
        app.capture_count = 0
        app.scale_count = 0
        app.preview_count = 0
        app.ddp_frame_count = 0
        app.sacn1_frame_count = 0
        app.last_fps_time = now

        app.second_fps_real = app.second_capture_count
        app.preview2_fps_real = app.preview2_count
        app.ddp2_fps_real = app.ddp2_frame_count
        app.sacn2_fps_real = app.sacn2_frame_count
        app.second_capture_count = 0
        app.preview2_count = 0
        app.ddp2_frame_count = 0
        app.sacn2_frame_count = 0


def update_gui_fps(app):
    """Update FPS display - Stream1 left, Stream2 right, delays below."""
    # Stream 1 FPS text (left panel)
    if app.stream1_enabled:
        first_text = (
            f"{_t('Stream 1')}\n"
            f"{_t('Capture')}: {app.capture_fps_real} fps\n"
            f"{_t('Preview')}: {app.preview_fps_real} fps\n"
            f"{_t('DDP')}: {app.ddp_fps_real} fps\n"
            f"{_t('E1.31 sACN')}: {app.sacn1_fps_real} fps"
        )
    else:
        first_text = f"{_t('Stream 1')}\n{_t('OFF')}"

    # Stream 2 FPS text (right panel)
    if app.stream2_enabled:
        second_text = (
            f"{_t('Stream 2')}\n"
            f"{_t('Capture')}: {app.second_fps_real} fps\n"
            f"{_t('Preview')}: {app.preview2_fps_real} fps\n"
            f"{_t('DDP')}: {app.ddp2_fps_real} fps\n"
            f"{_t('E1.31 sACN')}: {app.sacn2_fps_real} fps"
        )
    else:
        second_text = f"{_t('Stream 2')}\n{_t('OFF')}"

    # Delays text (bottom panel)
    delays_text = (
        f"{_t('Capture')}: {app.capture_delay_ms:.2f} ms\n"
        f"{_t('DDP')}: {app.ddp_delay_ms:.2f} ms\n"
        f"{_t('E1.31 sACN')}: {app.sacn_delay_ms:.2f} ms\n"
        f"{_t('Preview')}: {app.preview_delay_ms:.2f} ms\n"
        f"{_t('Pipeline')}: {app.pipeline_delay_ms:.2f} ms"
    )

    app.info_stream1_label.config(text=first_text)
    app.info_stream2_label.config(text=second_text)
    app.info_delays_label.config(text=delays_text)


def update_power_labels(app):
    """Update the LED power panel + per-module WLED power labels.

    Mirrors the block that used to live inline in
    GPUCaptureApp.update_gui_fps (refactoring finishing cleanup): every
    ~200 ms refresh of the per-stream power rows and the real per-module
    power labels in the WLED device list.
    """
    # Update LED power panel
    # Show 0 if the stream is disabled or has no WLED modules (no stale value)
    zero_power = app._zero_led_power(1)
    try:
        p1 = app.led_power_s1 if (app.streaming_enabled and app.stream1_enabled) else zero_power
        app.temp_s1_label.config(
            text=f"S1 {p1['leds']} LED {p1['current_ma']/1000.0:.1f}A / {p1['power_w']:.1f}W"
        )

        p2 = app.led_power_s2 if (app.streaming2_enabled and app.stream2_enabled) else app._zero_led_power(2)
        app.temp_s2_label.config(
            text=f"S2 {p2['leds']} LED {p2['current_ma']/1000.0:.1f}A / {p2['power_w']:.1f}W"
        )
    except Exception:
        pass

    # Update real per-module power labels in the WLED device list
    try:
        for ip, label in getattr(app, "wled_dev_power_labels", []):
            if not label.winfo_exists():
                continue
            dp = (getattr(app, "wled_dev_power", None) or {}).get(ip)
            if dp is not None:
                label.config(text=f"{dp['current_ma']/1000.0:.2f}A / {dp['power_w']:.1f}W")
            else:
                label.config(text="0.00A / 0.0W")
    except Exception:
        pass

