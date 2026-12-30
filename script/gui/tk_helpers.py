"""Thread-safe Tk variable access (shared helper, refactoring finishing cleanup).

`tk_get` is the shared implementation of `GPUCaptureApp._tkget`, which used
to live inline in main.py. Worker threads (capture / process / thermal /
restart) read Tk variables through it, so a UI thread busy inside a long
synchronous callback (apply_resolution / rebuild_master_mapping / thermal
rebuild) or an already-shutting-down app never kills a worker thread.

The GPUCaptureApp._tkget method in main.py is now a thin facade over
`tk_get`, so every existing `app._tkget(...)` call site
(capture_loop, capture_settings, stream_processor, thermal_panel,
restart_manager, ...) keeps working unchanged.
"""

import time


def tk_get(var, fallback=0, retries: int = 0, retry_delay: float = 0.05):
    """Thread-safe read of a Tk variable from ANY thread.

    Tk 8.6 allows cross-thread Tk access only while the main thread is
    inside its event loop; otherwise it raises
    RuntimeError("main thread is not in main loop") — e.g. while the UI
    thread is executing a long synchronous callback or after shutdown.
    An unguarded .get() in a worker thread KILLS that thread, which froze
    the capture stream permanently when the resolution was changed.

    Behavior: try immediately; while the UI thread is busy, retry briefly
    (transient window), then return `fallback` instead of raising.
    """
    attempts = max(1, int(retries))
    for attempt in range(attempts):
        try:
            return var.get()
        except Exception:
            if attempt + 1 < attempts:
                time.sleep(retry_delay)
    return fallback
