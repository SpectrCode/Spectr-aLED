"""Capture / resolution / FPS / monitors / DLL-params settings (refactoring step 3c).

Logic extracted from main.GPUCaptureApp:
  * recalc_resolution_for_current_state -> CaptureSettings.recalc_current
  * recalc_resolution_stream2           -> CaptureSettings.recalc_stream2
  * _debounce_res_s1 / _debounce_res_s2 -> CaptureSettings.debounce_s1 / debounce_s2
  * apply_resolution                    -> CaptureSettings.apply_resolution
  * apply_second_resolution             -> CaptureSettings.apply_second_resolution
  * on_capture_fps_change               -> CaptureSettings.on_capture_fps_change
  * _get_capture_fps_value              -> CaptureSettings.get_fps_value
  * _apply_capture_fps_to_dll           -> CaptureSettings.apply_fps_to_dll
  * _push_shader_params_to_dll          -> CaptureSettings.push_shader_params_to_dll
  * _apply_optimization_to_dll          -> CaptureSettings.apply_optimization_to_dll
  * _get_active_monitor_name            -> CaptureSettings.get_active_monitor_name
  * _resolve_monitor_index_by_name      -> CaptureSettings.resolve_monitor_index_by_name
  * on_monitor_change                   -> CaptureSettings.on_monitor_change
  * refresh_monitors                    -> CaptureSettings.refresh_monitors

The aspect-ratio math lives in resolution.py (wave 1).
IMPORTANT: all runtime state stays on the app (Tk input/target variables,
DLL bridge + dll_lock, frame buffers, monitors list) — external modules
(capture_loop.py, restart_manager.py, settings_store.py, gui_panels.py)
keep calling the GPUCaptureApp facades, which now delegate here.
"""

import time
import tkinter as tk

import numpy as np
from capture import resolution
from capture.monitors import get_monitors_info


class CaptureSettings:
    """Owns the capture-resolution / FPS / monitor / shader-params logic.

    Lives alongside the app — all UI widgets, DLL state and pipeline
    buffers stay on the app side, this object only moves the logic out
    of main.py (see main.py docstrings for the original behavior).
    """

    def __init__(self, app):
        self.app = app

    # =========================
    # RESOLUTION
    # =========================
    def _aspect_adjusted(self, w: int, h: int, aspect: str,
                         retries: int = 100) -> tuple:
        """(w, h) -> adjusted (w2, h2) by the aspect setting + monitor ratio."""
        if aspect == "full":
            return w, h
        app = self.app
        ratio = resolution.parse_ratio(aspect)
        idx = app._tkget(app.monitor_index, 0, retries=retries)
        if not (0 <= idx < len(app.monitors)):
            idx = 0
        mon = app.monitors[idx]
        mon_ratio = mon["width"] / mon["height"]
        return resolution.compute_aspect_adjusted(w, h, ratio, mon_ratio)

    def recalc_current(self, retries: int = 100) -> tuple:
        """Recalculate the current (Stream 1) resolution.

        ``retries`` is the per-``_tkget`` retry budget (50ms each); keep
        100 in the UI path (a user typing expects a fresh value) but pass
        ~10 from background callers (restart / capture loops) so a briefly
        busy Tk main loop cannot eat seconds of wall time off the worker.
        """
        app = self.app
        w = app._tkget(app.input_target_w, 0, retries=retries)
        h = app._tkget(app.input_target_h, 0, retries=retries)
        aspect = app._tkget(app.aspect1, "full", retries=retries)
        return self._aspect_adjusted(w, h, aspect, retries=retries)

    def recalc_stream2(self, retries: int = 100) -> tuple:
        """Recalculate the Stream 2 resolution (see ``recalc_current`` for
        the ``retries`` budget note — same contract)."""
        app = self.app
        w = app._tkget(app.input_target2_w, 0, retries=retries)
        h = app._tkget(app.input_target2_h, 0, retries=retries)
        aspect = app._tkget(app.aspect2, "full", retries=retries)
        return self._aspect_adjusted(w, h, aspect, retries=retries)

    def debounce_s1(self):
        """Debounce for Stream 1 resolution apply (100ms after last keystroke).

        Qt mode: nobody pumps root.after — the QtBridge owns an equivalent
        100 ms QTimer (_debounce_res), so the Tk path is skipped."""
        app = self.app
        if getattr(app, "preview_host", "tk") == "qt":
            return
        if app._res_debounce_s1:
            app.root.after_cancel(app._res_debounce_s1)
        app._res_debounce_s1 = app.root.after(100, self.apply_resolution)

    def debounce_s2(self):
        """Debounce for Stream 2 resolution apply (100ms after last keystroke)."""
        app = self.app
        if getattr(app, "preview_host", "tk") == "qt":
            return
        if app._res_debounce_s2:
            app.root.after_cancel(app._res_debounce_s2)
        app._res_debounce_s2 = app.root.after(100, self.apply_second_resolution)
    def apply_resolution(self):
        """Apply resolution for Stream 1."""
        app = self.app
        try:
            w = app.input_target_w.get()
            h = app.input_target_h.get()
        except (tk.TclError, ValueError):
            return

        if w <= 0 or h <= 0:
            return

        aspect = app.aspect1.get()
        w2, h2 = self._aspect_adjusted(w, h, aspect)

        app.target_w.set(w2)
        app.target_h.set(h2)

        print(f"[INFO] S1 {w}x{h} -> {w2}x{h2} ({aspect})")

        # The DLL restart (shutdown/init + re-apply of FPS/shaders/stream2)
        # is performed by the single restart worker thread, never from the UI
        app.request_restart(full=False)

        # Clear Stream 2 buffer for recreation in capture_loop
        if app.second_stream_enabled.get():
            app.frame_buffer2 = None

        app.rebuild_master_mapping()

    def apply_second_resolution(self):
        """Apply resolution for Stream 2."""
        app = self.app
        try:
            w = app.input_target2_w.get()
            h = app.input_target2_h.get()
        except (tk.TclError, ValueError):
            return

        if w <= 0 or h <= 0:
            print("[INFO] Disable second stream")
            # If a restart is in flight, the worker reads the same inputs
            # and applies "no stream 2" right after reinit
            if not app.dll_restarting:
                with app.dll_lock:
                    if app.bridge:
                        app.bridge.set_second_resolution(0, 0)
            app.frame_buffer2 = None
            return

        aspect = app.aspect2.get()
        w2, h2 = self._aspect_adjusted(w, h, aspect)

        app.target2_w.set(w2)
        app.target2_h.set(h2)

        print(f"[INFO] S2 {w}x{h} -> {w2}x{h2} ({aspect})")

        if app.dll_restarting:
            # the restart worker will apply the new resolution after reinit
            app.frame_buffer2 = None
            app.rebuild_master_mapping()
            return

        with app.dll_lock:
            if app.bridge:
                app.bridge.set_second_resolution(0, 0)
                time.sleep(0.05)
                app.bridge.set_second_resolution(w2, h2)

        app.frame_buffer2 = np.empty((h2, w2, 3), dtype=np.float32)

        app.rebuild_master_mapping()

    # =========================
    # CAPTURE FPS
    # =========================
    def on_capture_fps_change(self, event=None):
        """Capture FPS change handler (0 = adaptive)."""
        app = self.app
        fps = self.get_fps_value()

        print(f"[INFO] Capture FPS set to: {fps if fps > 0 else 'adaptive'}")

        # Skip while a restart is in progress: the worker re-applies FPS
        # after init, and settings are re-read at execution time
        if app.bridge and not app.dll_restarting:
            try:
                with app.dll_lock:
                    app.bridge.set_capture_fps(fps)
            except Exception as e:
                print(f"[WARN] Failed to set capture FPS: {e}")

    def get_fps_value(self) -> int:
        """Get the FPS value to apply to the DLL (0 = adaptive).

        Runs on the restart worker too: with Qt on screen the Tk mainloop
        is parked, so a direct .get() costs the full "main thread is not in
        main loop" wait (~1.1s) and then raises — the mirror read through
        _tkget is instant in both toolkits (Qt restart took 5-10 s here).
        """
        app = self.app
        try:
            val = str(app._tkget(app.capture_fps, "0", retries=10)).strip()
            return 0 if val.lower() in ("adaptive", "0", "") else int(val)
        except Exception:
            return 0

    def apply_fps_to_dll(self):
        """Apply the current FPS setting to the DLL."""
        app = self.app
        fps = self.get_fps_value()
        # Never call the DLL while a restart is in progress
        if app.bridge and not app.dll_restarting:
            try:
                app.bridge.set_capture_fps(fps)
            except Exception as e:
                print(f"[WARN] Failed to apply capture FPS: {e}")

    # =========================
    # SHADER / OPTIMIZATION PARAMS
    # =========================
    def _set_shader_params_locked(self, bridge, pixel_limit: int,
                                  coord_mode: str, prec: dict):
        """Call bridge.set_shader_params (the caller must hold the DLL lock)."""
        bridge.set_shader_params(
            pixel_limit=pixel_limit,
            coord_mode=coord_mode,
            prec_coord=prec["coordinate"],
            prec_weights=prec["weights"],
            prec_color=prec["color"],
            prec_accum=prec["accumulator"],
        )

    def push_shader_params_to_dll(self):
        """Push current shader optimization params to the DLL."""
        app = self.app
        if not app.bridge:
            return
        if app.dll_restarting:
            return

        prec = app.shader_precision
        # pixel_limit: 0 = unlimited, >0 = max total source pixels to sample
        dll_samples = max(0, int(app.pixel_limit))
        coord_mode = app.coordinate_recalc_mode

        try:
            with app.dll_lock:
                self._set_shader_params_locked(app.bridge, dll_samples,
                                               coord_mode, prec)
            print(f"[OK] Shader params pushed to DLL: samples={dll_samples}, coord={coord_mode}, "
                  f"prec=[{prec.get('coordinate')},{prec.get('weights')},"
                  f"{prec.get('color')},{prec.get('accumulator')}]")
        except Exception as e:
            print(f"[WARN] Failed to push shader params to DLL: {e}")

    def apply_optimization_to_dll(self):
        """Apply the saved optimization-window params to the DLL
        (separable pipeline mode + shader precision / pixel limit / coord mode)."""
        app = self.app
        bridge = app.bridge
        if not bridge:
            return
        if app.dll_restarting:
            return

        use_separable = bool(getattr(app, "use_separable", True))
        pixel_limit = int(app.pixel_limit)
        coord_mode = app.coordinate_recalc_mode
        prec = app.shader_precision

        try:
            with app.dll_lock:
                bridge.set_separable_mode(use_separable)
                self._set_shader_params_locked(bridge, pixel_limit,
                                               coord_mode, prec)
            print(f"[OK] Optimization params applied to DLL: separable={use_separable}, "
                  f"pixel_limit={pixel_limit}, coord={coord_mode}")
        except Exception as e:
            print(f"[WARN] Failed to apply optimization params to DLL: {e}")

    # =========================
    # MONITORS
    # =========================
    def get_active_monitor_name(self) -> str:
        """Return the device name of the currently selected monitor (empty if unavailable)."""
        app = self.app
        try:
            # worker-safe mirror read (see get_fps_value): restart_manager
            # snapshots this while the Tk mainloop may be parked
            idx = app._tkget(app.monitor_index, 0, retries=10)
            if 0 <= idx < len(app.monitors):
                return app.monitors[idx]["name"]
        except Exception:
            pass
        return ""

    def resolve_monitor_index_by_name(self, name: str) -> int:
        """
        Resolve a monitor index by its device name among currently connected monitors.
        Falls back to the primary monitor (index 0) if the named monitor is not connected.
        """
        app = self.app
        if name:
            for i, m in enumerate(app.monitors):
                if m["name"] == name:
                    if i != 0:
                        print(f"[OK] Reconnected to saved monitor by name: {name} (index {i})")
                    return i
            print(f"[WARN] Saved monitor '{name}' not found among connected - falling back to primary (index 0)")
        return 0

    def on_monitor_change(self, event=None):
        """Monitor change handler."""
        app = self.app
        app.monitor_index.set(app.monitor_combo.current())

        w, h = self.recalc_current()
        w2, h2 = self.recalc_stream2()

        # The device switch (shutdown/init + buffers + re-apply of
        # FPS/shaders/stream2) is done exclusively by the restart worker
        # thread; the UI must never block on the DLL here
        app.request_restart(full=False)

        # Sync UI state
        app.target2_w.set(w2)
        app.target2_h.set(h2)

    def refresh_monitors(self, event=None):
        """Refresh monitor list."""
        app = self.app
        current_index = app.monitor_combo.current()

        app.monitors = get_monitors_info()

        app.monitor_list = [
            f"{i}: {m['name']} ({m['width']}x{m['height']})"
            for i, m in enumerate(app.monitors)
        ]

        app.monitor_combo["values"] = app.monitor_list

        if current_index < len(app.monitor_list):
            app.monitor_combo.current(current_index)
        else:
            app.monitor_combo.current(0)

        print("[INFO] Monitor list refreshed")

