"""Frame capture loop (wave 2 of the main.py refactoring).

`run_capture_loop(self)` is GPUCaptureApp.capture_loop moved out of
main.py so it becomes a thin facade. All state goes through the `self`
(app) object.

DLL access conventions (modernized):
  * ``self.bridge.lock``      — the single shared lock, owned by the bridge
  * ``self.restart.locked()`` — context manager: in-flight accounting +
                                lock as one unit, yields True (call allowed,
                                lock held) / False (restart in progress)
  * ``bridge.copy_frame(buf)`` — plain float32 numpy arrays, no ctypes
                                boilerplate in the loop
"""

import time
from queue import Empty

import numpy as np
from core.settings import TARGET_H, TARGET_W


def run_capture_loop(self):
    """Frame capture stream"""
    if not self.bridge:
        print("[ERROR] Bridge not initialized!")
        return

    with self.bridge.lock:
        ok = self.bridge.init_capture(
            self._tkget(self.monitor_index, 0, retries=40),
            TARGET_W,
            TARGET_H
        )

    if not ok:
        print("Failed to initialize capture DLL")
        return

    # Apply FPS limit right after init (DLL state is fresh)
    try:
        with self.bridge.lock:
            self.bridge.set_capture_fps(self._get_capture_fps_value())
    except Exception as e:
        print(f"[WARN] Failed to set initial capture FPS: {e}")

    # Push shader params right after init (DLL state is fresh)
    self._push_shader_params_to_dll()

    self.frame_buffer = np.empty((TARGET_H, TARGET_W, 3), dtype=np.float32)

    self.frame_buffer2 = None
    self.last_frame2_valid = None

    self.last_frame_time = time.perf_counter()
    self.last_frame_id = -1

    self.last_nits_ok_time = time.perf_counter()
    self.nits_zero_start = None

    self.ddp2_last_ping = time.perf_counter()
    self.ddp2_ping_interval = 0.5

    while self.running:

        if not self.stream1_enabled and not self.stream2_enabled:
            time.sleep(0.01)
            continue

        # Never touch the DLL while a restart is in progress:
        # the restart worker owns shutdown/init and all reapply work
        if self.capture_paused or self.dll_restarting:
            time.sleep(0.005)
            continue

        capture_start = time.perf_counter()
        now = time.perf_counter()

        # =========================
        # STREAM 1
        # =========================
        with self.restart.locked() as allowed:
            if not allowed:
                time.sleep(0.005)
                continue

            ok = self.bridge.capture_frame()

            if not ok:
                ok_copy = False
                frame_id = None
            else:
                frame_id = self.bridge.get_frame_id()

                if frame_id == self.last_frame_id:
                    # Watchdog for stuck frame: restart if same frame persists too long
                    if now - self.last_frame_time > self.black_restart_delay:
                        self.request_restart(full=False)
                    continue

                # copy_frame memcpys the whole buffer on success, so the
                # frame never carries stale bytes into the queue: no pre-fill
                ok_copy = self.bridge.copy_frame(self.frame_buffer)

        self.capture_delay_ms = (time.perf_counter() - capture_start) * 1000

        if not ok or not ok_copy:
            if now - self.last_frame_time > self.black_restart_delay:
                self.request_restart(full=False)
            # When the DLL's fps limiter rejects a frame it returns
            # instantly; without this sleep the loop busy-spins
            # capture_frame() on one full core (millions of iterations/s).
            # In adaptive mode fps_wait_ms is 0 and AcquireNextFrame's own
            # timeout paces the loop as before. Sleep happens outside the
            # DLL lock.
            wait_ms = self.bridge.fps_wait_ms() if self.bridge else 0.0
            if wait_ms > 0.5:
                time.sleep(min(wait_ms, 50.0) / 1000.0)
            continue

        self.last_frame_id = frame_id
        self.last_frame_time = now
        self.capture_count += 1

        # WATCHDOG
        avg_nits = self.avg_nits

        if avg_nits > 0.0:
            self.last_nits_ok_time = now
            self.nits_zero_start = None
        else:
            if self.nits_zero_start is None:
                self.nits_zero_start = now
            elif now - self.nits_zero_start > 0.5:
                self.request_restart(full=False)
                self.nits_zero_start = None
                continue

        frame_copy = self.frame_buffer.copy()

        tw = self._tkget(self.input_target_w, 0)
        th = self._tkget(self.input_target_h, 0)

        if tw > 0 and th > 0:
            h, w = frame_copy.shape[:2]
            if tw <= w and th <= h:
                x1 = (w - tw) // 2
                y1 = (h - th) // 2
                frame_copy = frame_copy[y1:y1 + th, x1:x1 + tw]

        self.push_latest(self.capture_queue, frame_copy)

        # =========================
        # STREAM 2
        # =========================
        if self.stream2_enabled:

            if self.frame_buffer2 is None:
                w2 = self._tkget(self.target2_w, 0)
                h2 = self._tkget(self.target2_h, 0)

                if w2 > 0 and h2 > 0:
                    with self.restart.locked() as allowed:
                        if not allowed:
                            continue
                        self.bridge.set_second_resolution(w2, h2)

                    self.frame_buffer2 = np.empty((h2, w2, 3), dtype=np.float32)

            ok2 = False
            frame2 = None

            if self.frame_buffer2 is not None:
                with self.restart.locked() as allowed:
                    if not allowed:
                        continue
                    ok2 = self.bridge.copy_frame2(self.frame_buffer2)

                if ok2:
                    frame2 = self.frame_buffer2.copy()
                    self.last_frame2_valid = frame2.copy()
                else:
                    if self.last_frame2_valid is not None:
                        frame2 = self.last_frame2_valid.copy()
                        ok2 = True

                if now - self.ddp2_last_ping > self.ddp2_ping_interval:
                    with self.restart.locked() as allowed:
                        if allowed:
                            try:
                                ping_frame = (
                                    self.last_frame2_valid
                                    if self.last_frame2_valid is not None
                                    else self.frame_buffer2 * 0.0
                                )
                                self.bridge.copy_frame2(ping_frame)
                            except Exception:
                                pass
                    self.ddp2_last_ping = now

            if ok2 and frame2 is not None:

                self.second_capture_count += 1

                tw2 = self._tkget(self.input_target2_w, 0)
                th2 = self._tkget(self.input_target2_h, 0)

                if tw2 > 0 and th2 > 0:
                    h2, w2 = frame2.shape[:2]
                    if tw2 <= w2 and th2 <= h2:
                        x1 = (w2 - tw2) // 2
                        y1 = (h2 - th2) // 2
                        frame2 = frame2[y1:y1 + th2, x1:x1 + tw2]

                self.last_frame2_time = now
                self.push_latest(self.capture2_queue, frame2)

            else:
                if self.capture_paused or self.dll_restarting:
                    continue

                with self.restart.locked() as allowed:
                    if allowed:
                        self.bridge.set_second_resolution(0, 0)

                self.frame_buffer2 = None

                try:
                    while True:
                        self.preview2_queue.get_nowait()
                except Empty:
                    pass

        self.update_fps_counters()


