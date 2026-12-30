"""
Preview Module for Stream 1
Обработчик превью для Stream 1

F5.4: presentation goes through the PreviewSink abstraction
(image/preview_sinks.py). Exactly one sink is active per stream (PS3):
preview_host == "tk" -> HighGUISink (cv2 window, close-by-X stops the flag),
preview_host == "qt" -> QtSink (loop never touches the queue; the Qt bridge
pump is the single consumer, roadmap T5).
"""

import time

SINKS: dict = {}  # stream -> HighGUISink (loop-local ownership)


def _notify_close(on_window_closed, stream):
    """Уведомить приложение, что окно превью закрыто крестиком."""
    try:
        if callable(on_window_closed):
            on_window_closed(stream)
    except Exception:
        pass


def _stop(app, stream):
    attr = "preview_enabled" if stream == 1 else "preview2_enabled"
    setattr(app, attr, False)


def run_preview_loop(app, on_window_closed=None):
    """Stream 1 preview stream - runs in a separate thread.

    Args:
        app: Экземпляр приложения GPUCaptureApp (для доступа к очереди и состоянию)
        on_window_closed: необязательный колбэк on_window_closed(stream),
            вызывается, когда пользователь закрыл окно крестиком (превью
            останавливается автоматически, как будто нажали кнопку)
    """
    from image.preview_sinks import HighGUISink, QtSink, sink_for

    sink = sink_for(app, 1, SINKS)

    while app.running:
        # Qt mode: the QtPreviewHost pump is the single queue consumer
        # (roadmap T5/F5.4). The HighGUI sink must not linger: a window
        # created before the mode flip is destroyed silently (hot-swap keeps
        # the flag; Qt re-shows in dock/float, roadmap S4).
        if getattr(app, 'preview_host', 'tk') == 'qt':
            if not isinstance(sink, QtSink):
                sink.close()
                sink = QtSink()
            time.sleep(0.1)
            continue
        if isinstance(sink, QtSink):
            sink = sink_for(app, 1, SINKS)

        if not app.preview_enabled \
                or not app.stream1_enabled:
            sink.close()
            time.sleep(0.05)
            continue

        # Окно закрыто крестиком (флаг включен, а окна нет) -> останавливаем
        # превью вместо бесконечного пересоздания окна (Tk-паритет).
        if isinstance(sink, HighGUISink) and sink.created and not sink.visible():
            _stop(app, 1)
            sink.close()
            _notify_close(on_window_closed, 1)
            time.sleep(0.05)
            continue

        try:
            new_frame = app.preview_queue.get(timeout=1.0)
        except Exception:
            if isinstance(sink, HighGUISink) and sink.created \
                    and not sink.visible():
                _stop(app, 1)
                sink.close()
                _notify_close(on_window_closed, 1)
            continue

        preview_start = time.perf_counter()
        if not sink.show(new_frame):
            _stop(app, 1)
            sink.close()
            _notify_close(on_window_closed, 1)
            time.sleep(0.05)
            continue

        app.preview_count += 1
        app.preview_delay_ms = (time.perf_counter() - preview_start) * 1000

    if isinstance(sink, HighGUISink):
        sink.close()
