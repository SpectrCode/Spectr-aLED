"""QtPreviewHost — latest-frame store + QQuickImageProvider for preview feeds.

One consumer of app.preview_queue / preview2_queue while Qt is active
(roadmap T5 / F5.4): the pump grabs AT MOST ONE fresh frame per tick (PS2)
and hands the same texture to every subscriber (dock / page slot / float
window — PreviewFeed.qml). PS5: the pump only runs while at least one feed
is alive and enabled.

Frames are BGR uint8 (internal pipeline channel order, see stream_processor).
QImage Format_BGR888 maps them without a numpy copy-per-channel.
"""

from __future__ import annotations

import threading

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider


class PreviewHost(QQuickImageProvider):
    def __init__(self) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._lock = threading.Lock()
        self._latest: dict[int, np.ndarray | None] = {1: None, 2: None}
        self._frames: dict[int, int] = {1: 0, 2: 0}
        self._feeds = 0  # live PreviewFeed count (PS5 pump gate)

    # ------------------------------------------------------------- feeds
    def feed_enter(self) -> None:
        with self._lock:
            self._feeds += 1

    def feed_leave(self) -> None:
        with self._lock:
            self._feeds = max(0, self._feeds - 1)

    @property
    def has_feeds(self) -> bool:
        with self._lock:
            return self._feeds > 0

    # --------------------------------------------------------------- pump
    def pump(self, stream: int, queue) -> bool:
        """Take the latest frame at most once; True when a new frame landed.

        Called from the UI-thread pump timer. queue.get_nowait drains stale
        frames first (app.push_latest keeps the queue <=1 entry anyway).
        """
        frame = None
        try:
            while True:
                frame = queue.get_nowait()
        except Exception:
            pass
        if frame is None:
            return False
        if frame.ndim == 3 and frame.shape[2] == 3 and frame.dtype != np.uint8:
            frame = np.clip(frame, 0.0, 1.0)
            frame = (frame * 255.0).astype(np.uint8)
        with self._lock:
            self._latest[stream] = np.ascontiguousarray(frame)
            self._frames[stream] += 1
        return True

    def frame_id(self, stream: int) -> int:
        with self._lock:
            return self._frames[stream]

    # --------------------------------------------------------- provider
    def requestImage(self, path: str, size, requested_size):  # noqa: N802
        stream = 1
        try:
            head = path.split("?", 1)[0].strip("/").split("/")[0]
            stream = 1 if head == "" or head == "1" else 2
        except (ValueError, AttributeError, IndexError):
            pass
        with self._lock:
            frame = self._latest.get(stream)
            if frame is None:
                return QImage()
            arr = frame
            h, w = arr.shape[0], arr.shape[1]
            img = QImage(arr.data, w, h, arr.strides[0], QImage.Format_BGR888)
            return img.copy()  # detach from the numpy buffer we may replace
