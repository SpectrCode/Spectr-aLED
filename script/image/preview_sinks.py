"""PreviewSink — one abstraction over the two preview transports (F5.4).

Exactly one sink may present a stream at any time (PS3). The worker loops
(image/preview_s1.py / preview_s2.py) consult `sink_for(app, stream)` every
iteration:  * preview_host == "tk"  -> HighGUISink (cv2.namedWindow, the
  historical behavior, close-by-X stops the flag);
* preview_host == "qt"  -> QtSink (no-op presentation; the Qt bridge
  pump owns the queue). Switching the sink happens in backend boot()/
  suspend() via app.preview_host, NEVER in a UI handler (T5 race rule).

HighGUISink teardown on flip: when the loop notices the host flipped to qt
while its window is still created, it destroys the window silently (hot-swap
keeps the flag; Qt re-shows the texture in dock/float — roadmap S4).
"""

from __future__ import annotations


class QtSink:
    """No presentation, no window. The Qt queue pump is the consumer."""

    mode = "qt"

    def show(self, img) -> bool:  # noqa: ARG002 (uniform signature)
        return True

    def close(self) -> None:
        pass

    def alive(self) -> bool:
        return True


class HighGUISink:
    """cv2 HighGUI window for one stream (Tk-mode transport, unchanged
    semantics: topmost, 720x400, dark titlebar, close-by-X detection)."""

    mode = "tk"

    def __init__(self, stream: int) -> None:
        self.stream = int(stream)
        self.window = "Preview" if self.stream == 1 else "Preview2"
        self.created = False

    def _create(self) -> None:
        import time

        import cv2

        try:
            from gui.window_utils import apply_dark_mode_to_window_by_title
        except ImportError:
            def apply_dark_mode_to_window_by_title(title):
                pass

        cv2.namedWindow(self.window,
                        cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        time.sleep(0.1)  # window init grace (Tk-history parity)
        try:
            cv2.setWindowProperty(self.window, cv2.WND_PROP_TOPMOST, 1)
            cv2.resizeWindow(self.window, 720, 400)
        except cv2.error:
            pass
        apply_dark_mode_to_window_by_title(self.window)
        self.created = True

    def visible(self) -> bool:
        import cv2

        try:
            return cv2.getWindowProperty(self.window, cv2.WND_PROP_VISIBLE) > 0
        except Exception:
            return False

    def show(self, img) -> bool:
        """Present one frame (float->uint8 resized like the legacy loops).
        Returns False when the user closed the window (flag must stop)."""
        import cv2
        import numpy as np

        if not self.created:
            self._create()
        out = img
        if out.dtype != np.uint8:
            out = np.clip(out, 0.0, 1.0)
            out = (out * 255.0).astype(np.uint8)
        preview = cv2.resize(out, (720, 400), interpolation=cv2.INTER_AREA)
        try:
            cv2.setWindowProperty(self.window, cv2.WND_PROP_TOPMOST, 1)
            cv2.imshow(self.window, preview)
            cv2.waitKey(1)
            return True
        except cv2.error:
            return False

    def close(self) -> None:
        if not self.created:
            return
        import cv2

        try:
            cv2.destroyWindow(self.window)
        except Exception:
            pass
        self.created = False

    def alive(self) -> bool:
        return not self.created or self.visible()


def sink_for(app, stream: int, tk_sinks: dict | None = None):
    """Single active sink per stream, chosen by app.preview_host (PS3)."""
    if getattr(app, "preview_host", "tk") == "qt":
        return QtSink()
    if tk_sinks is None:
        return HighGUISink(stream)
    sink = tk_sinks.get(stream)
    if sink is None:
        sink = HighGUISink(stream)
        tk_sinks[stream] = sink
    return sink
