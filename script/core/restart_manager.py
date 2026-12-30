"""
Restart manager for the GPU capture DLL (Wave 1 refactoring, extracted from main.py)
=====================================================================================
Owns the entire async-restart machinery for the capture bridge:

  * a single persistent worker thread is the ONLY code that performs
    DLL shutdown/init; UI actions just request a restart
  * in-flight DLL call tracking (capture thread vs. restart worker)
  * re-apply of all capture settings after a restart finishes

The manager references the application object (`app`) to read state
(queues, bridge, settings) and to invoke the app-level re-apply hooks
(`_apply_capture_fps_to_dll`, `_push_shader_params_to_dll`,
`rebuild_master_mapping`). All restart state lives here; `GPUCaptureApp`
delegates to it via thin properties.
"""

import contextlib
import threading
import time
from queue import Empty

import numpy as np


class RestartManager:
    """Owns async restart state and the DLL call-region accounting."""

    def __init__(self, app):
        self.app = app

        # Restart handling: a single worker thread is the ONLY code that
        # performs DLL shutdown/init; UI actions just request a restart
        self.restart_requested = False
        self.restart_lock = threading.Lock()
        self._restart_cv = threading.Condition(self.restart_lock)
        self._restart_worker_thread = None
        self._restart_worker_lock = threading.Lock()

        self.dll_restarting = False
        self.capture_paused = False

        # "capture thread is inside a DLL call" tracking:
        # the restart worker waits for this to reach 0 before touching the device
        self._dll_inflight = 0
        self._dll_state_cv = threading.Condition()

    # ------------------------------------------------------------------
    # Requesting / worker
    # ------------------------------------------------------------------
    def request(self, full: bool = False):
        """Request restart capture.

        Non-blocking: a single persistent worker thread performs the actual
        DLL shutdown/init. Rapid repeated requests are coalesced, and any
        settings changed while a restart is in flight are applied afterwards.
        """
        with self._restart_worker_lock:
            worker = self._restart_worker_thread
            if worker is None or not worker.is_alive():
                worker = threading.Thread(
                    target=self._worker_loop,
                    name="RestartWorker",
                    daemon=True
                )
                self._restart_worker_thread = worker
                worker.start()

        with self.restart_lock:
            self.restart_requested = True
            self._restart_cv.notify()

    def _worker_loop(self):
        """Restart worker: the ONLY code that calls shutdown_capture/init_capture."""
        while True:
            with self.restart_lock:
                while not self.restart_requested:
                    self._restart_cv.wait()
                self.restart_requested = False

            try:
                self._perform()
            except Exception as e:
                print(f"[ERROR] Restart worker failed: {e}")
                self.capture_paused = False
                self.dll_restarting = False

    # ------------------------------------------------------------------
    # DLL call region accounting
    # ------------------------------------------------------------------
    def call_begin(self) -> bool:
        """Enter a DLL call region. Returns False if a restart is in progress."""
        with self._dll_state_cv:
            if self.dll_restarting:
                return False
            self._dll_inflight += 1
            return True

    def call_end(self):
        """Leave a DLL call region."""
        with self._dll_state_cv:
            self._dll_inflight = max(0, self._dll_inflight - 1)
            self._dll_state_cv.notify_all()

    def wait_idle(self, timeout: float = 5.0) -> bool:
        """Wait until the capture thread is outside the DLL (bounded, no deadlocks)."""
        with self._dll_state_cv:
            deadline = time.monotonic() + timeout
            while self._dll_inflight > 0:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._dll_state_cv.wait(remaining)
            return True

    @contextlib.contextmanager
    def locked(self):
        """Context manager: in-flight accounting + shared DLL lock as one unit.

        Yields ``True`` when the DLL call may proceed (the lock is held)
        or ``False`` when a restart is in progress (lock is not taken) —
        the same semantics as the old ``_dll_call_begin()`` /
        ``with app.dll_lock`` / ``finally: _dll_call_end()`` triple,
        without the try/finally boilerplate at every call site::

            with app.restart.locked() as allowed:
                if not allowed:
                    continue
                app.bridge.capture_frame()
        """
        if not self.call_begin():
            yield False
            return
        try:
            with self.app.dll_lock:
                yield True
        finally:
            self.call_end()

    def snapshot_state(self) -> tuple:
        """Fingerprint of all capture settings a restart must apply.

        Read from the app; lets the worker detect a settings change made
        while the restart is in flight (and re-apply it afterwards).

        Keep each Tk var read fast (<=10 attempts x 50ms = 0.5s max): a
        longer wait would balloon every restart when the Tk main loop is
        briefly busy (the typical "10 s restart" came from this).
        """
        app = self.app
        return (
            bool(app.stream1_enabled),
            app._tkget(app.second_stream_enabled,
                       bool(app.stream2_enabled), retries=10),
            app.recalc_resolution_for_current_state(retries=10),
            app.recalc_resolution_stream2(retries=10),
            app._get_capture_fps_value(),
            app._get_active_monitor_name(),
        )

    # ------------------------------------------------------------------
    # The restart itself
    # ------------------------------------------------------------------
    def _perform(self):
        app = self.app
        t0 = time.perf_counter()
        print("\n[WARN] Async restart...")
        self.dll_restarting = True
        self.capture_paused = True

        ok = False
        for _attempt in range(2):
            # Re-read settings at execution time: if the user changed
            # something while we were waiting, run the restart again
            # with the new values
            state = self.snapshot_state()

            # 1) the capture thread must be OUT of the DLL before we
            #    release the device. 1.0s is already generous for a single
            # frame-copy; 5.0s here was most of the "10 s restart" report.
            if not self.wait_idle(timeout=1.0):
                print("[WARN] DLL still busy after 1s, forcing restart anyway")

            w, h = state[2]
            w2, h2 = state[3]

            # 2) clear stale frames
            for q in [
                app.capture_queue,
                app.capture2_queue,
                app.preview_queue,
                app.preview2_queue
            ]:
                try:
                    while True:
                        q.get_nowait()
                except Empty:
                    pass

            # 3) stop the device. The 0.3s settle after shutdown_capture
            # is overkill on modern Win/WinGPU setups; shorten to 0.05s —
            # the next init_capture owns its own device reset.
            with app.dll_lock:
                try:
                    if app.bridge:
                        app.bridge.shutdown_capture()
                except Exception:
                    pass
            time.sleep(0.05)

            # 4) start the device. Keep Tk reads here fast (10 retries x
            # 50ms) so a busy main loop cannot eat the restart budget.
            with app.dll_lock:
                ok = False
                if app.bridge:
                    ok = app.bridge.init_capture(
                        app._tkget(app.monitor_index, 0, retries=10),
                        w,
                        h
                    )
                s2_enabled = app._tkget(
                    app.second_stream_enabled,
                    bool(app.stream2_enabled), retries=10)
                if ok and s2_enabled and w2 > 0 and h2 > 0:
                    try:
                        if app.bridge:
                            app.bridge.set_second_resolution(w2, h2)
                    except Exception:
                        pass

            # 5) reset buffers / frame counters
            app.frame_buffer = np.empty((h, w, 3), dtype=np.float32)
            app.frame_buffer.fill(0.0)
            app.last_frame_id = -1
            app.last_frame_time = time.perf_counter()

            if app._tkget(app.second_stream_enabled,
                          bool(app.stream2_enabled), retries=10) and w2 > 0 and h2 > 0:
                app.frame_buffer2 = np.empty((h2, w2, 3), dtype=np.float32)
                app.frame_buffer2.fill(0.0)
            else:
                app.frame_buffer2 = None
            if app.last_frame2_valid is not None:
                app.last_frame2_valid = app.last_frame2_valid.copy()
            app.last_frame2_id = -1
            app.last_frame2_time = time.perf_counter()

            # 6) settings changed mid-restart -> do it once more with new values
            if self.snapshot_state() != state:
                print("[INFO] Settings changed during restart - reapplying")
                continue
            break

        # Re-apply all settings now that no restart is in progress
        self.capture_paused = False
        self.dll_restarting = False

        try:
            app._apply_capture_fps_to_dll()
        except Exception:
            pass
        app._push_shader_params_to_dll()
        try:
            app.rebuild_master_mapping()
        except Exception:
            pass

        print(f"[OK] Restart done in {time.perf_counter() - t0:.2f}s" if ok
              else f"[ERROR] Restart failed after {time.perf_counter() - t0:.2f}s")
