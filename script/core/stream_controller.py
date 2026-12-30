"""Stream switching / stream-state logic (refactoring step 4a).

Logic extracted from main.GPUCaptureApp:
  * _init_second_stream        -> StreamController.init_second_stream
  * on_first_stream_toggle     -> StreamController.first_toggle
  * on_second_stream_toggle    -> StreamController.second_toggle
  * get_active_params          -> StreamController.active_params
  * sync_ui_from_stream        -> StreamController.sync_ui_from_stream
  * push_ui_to_active_stream   -> StreamController.push_ui_to_active_stream

(``on_gamma_mode_change`` was left in main.py — it was already a
one-line facade onto custom_gamma_state.CustomGammaState.)

IMPORTANT: all runtime state stays on the app (Tk stream variables,
DLL bridge + dll_lock, frame buffers, queues, WLED list) — external
modules (capture_loop.py, preview_s1/s2.py, settings_store.py) keep
calling the GPUCaptureApp facades, which now delegate here.
"""

import time
from queue import Empty

import numpy as np


class StreamController:
    """Owns the stream on/off + UI<->stream parameter sync logic.

    Lives alongside the app — all UI widgets, DLL state and pipeline
    buffers stay on the app side, this object only moves the logic out
    of main.py (see main.py docstrings for the original behavior).
    """

    def __init__(self, app):
        self.app = app

    # =========================
    # STREAM 2 INIT
    # =========================
    def init_second_stream(self):
        """Initialize second stream."""
        app = self.app
        w2 = app.target2_w.get()
        h2 = app.target2_h.get()

        if w2 <= 0 or h2 <= 0:
            return

        print(f"[INFO] Init second stream {w2}x{h2}")

        if app.dll_restarting:
            print("[INFO] Restart in progress - stream 2 will be applied by the worker")
        else:
            with app.dll_lock:
                try:
                    if app.bridge:
                        app.bridge.set_second_resolution(0, 0)
                        time.sleep(0.05)
                        app.bridge.set_second_resolution(w2, h2)
                except Exception:
                    print("[WARN] Failed to init second stream")

        app.frame_buffer2 = np.empty((h2, w2, 3), dtype=np.float32)

        app.last_frame2_time = time.perf_counter()
        app.last_frame2_id = -1

    # =========================
    # STREAM TOGGLES
    # =========================
    def first_toggle(self, *args):
        """Stream 1 toggle handler."""
        app = self.app
        app.stream1_enabled = app.first_stream_enabled.get()
        # Update WLED list to refresh stream button colors
        app.update_wled_list()

        if not app.stream1_enabled:
            print("[INFO] Disable stream1 ONLY")

            app.exp_pixel_indices = None
            app.last_ddp_frame = None
            # Reset power to 0 - do not keep the last calculated value while stream is off
            app.led_power_s1 = app._zero_led_power(1)
            app._update_dev_power(1, None)

            for q in [app.capture_queue, app.ddp_queue, app.preview_queue]:
                try:
                    while True:
                        q.get_nowait()
                except Empty:
                    pass
        else:
            # Auto-resume Stream 1 capture (no need to click Apply)
            print("[INFO] Enable stream1 - auto resume capture")
            # Re-initialize capture with current settings
            # (the restart worker performs the actual DLL restart and
            # re-applies the FPS limit afterwards)
            try:
                app.apply_resolution()
            except Exception as e:
                print(f"[WARN] Failed to auto-resume stream1: {e}")

    def second_toggle(self, *args):
        """Stream 2 toggle handler."""
        app = self.app
        # Update internal stream state flag for use in background threads
        app.stream2_enabled = bool(app.second_stream_enabled.get())
        # Update WLED list to refresh stream button colors
        app.update_wled_list()

        if not app.second_stream_enabled.get():
            print("[INFO] HARD disable second stream (DLL)")

            app.preview2_enabled = False
            # Reset power to 0 - do not keep the last calculated value while stream is off
            app.led_power_s2 = app._zero_led_power(2)
            app._update_dev_power(2, None)

            if hasattr(app, "preview2_window") and app.preview2_window is not None:
                try:
                    app.preview2_window.destroy()
                except Exception:
                    pass
                app.preview2_window = None

            # Pausing belongs to the restart worker. If a restart is in
            # flight, the worker applies the disabled state after reinit
            if not app.dll_restarting:
                with app.dll_lock:
                    if app.bridge:
                        app.bridge.set_second_resolution(0, 0)

            app.frame_buffer2 = None

            try:
                while True:
                    app.preview2_queue.get_nowait()
            except Empty:
                pass
        else:
            # Auto-resume Stream 2 capture (no need to click Apply).
            # apply_second_resolution recomputes the size from the live
            # input_target2_* / aspect2 vars — the cached target2_* may be
            # stale after a config load, and pushing those into the DLL kept
            # the video at the old resolution while the UI showed the new one.
            print("[INFO] Enable stream2 - auto resume capture")
            try:
                app.apply_second_resolution()
                app.last_frame2_time = time.perf_counter()
                app.last_frame2_id = -1
            except Exception as e:
                print(f"[WARN] Failed to auto-resume stream2: {e}")
    # =========================
    # UI <-> STREAM SYNC
    # =========================
    def active_params(self) -> dict:
        """Get active stream parameters (gamma mode unified for both streams)."""
        app = self.app
        if app.active_stream.get() == 1:
            params = app.stream1_vars.copy()
            params["gamma_mode_sdr"] = app.gamma_mode_sdr.get()
            return params
        else:
            # For Stream 2 use the same gamma mode
            params = app.stream2_vars.copy()
            params['gamma_mode_sdr'] = app.gamma_mode_sdr.get()  # Use unified mode not sdr2_gamma_mode
            return params

    def sync_ui_from_stream(self):
        """Sync UI from active stream."""
        app = self.app
        if app._sync_lock:
            return
        app._sync_lock = True

        p = self.active_params()

        app.sdr_brightness.set(p["brightness_sdr"].get())
        app.sdr_gamma.set(p["gamma_sdr"].get())
        app.sdr_gamma_enabled.set(p["gamma_sdr_en"].get())

        app.gamma_mode_sdr.set(p["gamma_mode_sdr"])

        app.sdr_saturation_enabled.set(p["sat_sdr_en"].get())
        app.sdr_saturation.set(p["sat_sdr"].get())

        app.hdr_brightness.set(p["brightness_hdr"].get())
        app.hdr_gamma.set(p["gamma_hdr"].get())
        app.hdr_gamma_enabled.set(p["gamma_hdr_en"].get())
        app.hdr_saturation_enabled.set(p["sat_hdr_en"].get())
        app.hdr_saturation.set(p["sat_hdr"].get())

        app._sync_lock = False

    def push_ui_to_active_stream(self):
        """Push UI to active stream."""
        app = self.app
        if app._sync_lock:
            return
        app._sync_lock = True

        p = self.active_params()

        p["brightness_sdr"].set(app.sdr_brightness.get())
        p["gamma_sdr"].set(app.sdr_gamma.get())
        p["gamma_sdr_en"].set(app.sdr_gamma_enabled.get())

        p["gamma_mode_sdr"] = app.gamma_mode_sdr.get()

        p["sat_sdr_en"].set(app.sdr_saturation_enabled.get())
        p["sat_sdr"].set(app.sdr_saturation.get())

        p["brightness_hdr"].set(app.hdr_brightness.get())
        p["gamma_hdr"].set(app.hdr_gamma.get())
        p["gamma_hdr_en"].set(app.hdr_gamma_enabled.get())
        p["sat_hdr_en"].set(app.hdr_saturation_enabled.get())
        p["sat_hdr"].set(app.hdr_saturation.get())

        app._sync_lock = False


