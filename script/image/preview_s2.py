"""
Preview Module for Stream 2
Обработчик превью для Stream 2

F5.4: presentation goes through the PreviewSink abstraction
(image/preview_sinks.py). Exactly one sink is active per stream (PS3):
preview_host == "tk" -> HighGUISink (cv2 window, close-by-X stops the flag),
preview_host == "qt" -> QtSink (loop never touches the queue; the Qt bridge
pump is the single consumer, roadmap T5).
"""

import time

SINKS: dict = {}  # stream -> HighGUISink (loop-local ownership)


def _window_visible(window):
    """True, если OpenCV-окно существует и видимо (не закрыто крестиком)."""
    import cv2
    try:
        return cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) > 0
    except Exception:
        return False


def _notify_close(on_window_closed, stream):
    """Уведомить приложение, что окно превью закрыто крестиком."""
    try:
        if callable(on_window_closed):
            on_window_closed(stream)
    except Exception:
        pass


def _stream2_enabled(app):
    # Tk cross-thread .get() raises RuntimeError while the main
    # thread is busy — never let that kill this thread
    try:
        return bool(app.second_stream_enabled.get())
    except Exception:
        return bool(app.stream2_enabled)


def run_preview2_loop(app, on_window_closed=None):
    """Stream 2 preview stream - runs in a separate thread (S1 semantics)."""
    from image.preview_sinks import HighGUISink, QtSink, sink_for

    sink = sink_for(app, 2, SINKS)

    while app.running:
        # Qt mode: the QtPreviewHost pump is the single queue consumer
        # (roadmap T5/F5.4) — the HighGUI sink stays fully idle.
        if getattr(app, 'preview_host', 'tk') == 'qt':
            if not isinstance(sink, QtSink):
                sink.close()
                sink = QtSink()
            time.sleep(0.1)
            continue
        if isinstance(sink, QtSink):
            sink = sink_for(app, 2, SINKS)

        if not app.preview2_enabled \
                or not _stream2_enabled(app):
            sink.close()
            time.sleep(0.05)
            continue

        # Окно закрыто крестиком -> останавливаем превью (Tk-паритет).
        if isinstance(sink, HighGUISink) and sink.created and not sink.visible():
            app.preview2_enabled = False
            sink.close()
            _notify_close(on_window_closed, 2)
            time.sleep(0.05)
            continue

        try:
            new_frame = app.preview2_queue.get(timeout=1.0)
        except Exception:
            continue

        preview_start = time.perf_counter()
        if not sink.show(new_frame):
            app.preview2_enabled = False
            sink.close()
            _notify_close(on_window_closed, 2)
            time.sleep(0.05)
            continue

        app.preview2_count += 1
        app.preview2_delay_ms = (time.perf_counter() - preview_start) * 1000

    if isinstance(sink, HighGUISink):
        sink.close()
