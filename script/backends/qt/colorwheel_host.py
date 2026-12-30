"""ColorWheelHost — static HSV wheel texture for ColorWheel.qml (F4.1).

Per the roadmap: the wheel gradient is generated ONCE in Python (numpy,
512 px supersampled) and served through a QQuickImageProvider, so HiDPI
scaling is handled by the scene graph (a Canvas createImageData pass would
draw at physical pixels and break at 125/150%). Pixel math mirrors
wled_color_window._draw_wheel: hue = angle (0 at top, clockwise),
saturation = radius, outside the circle alpha = 0 (feathered 1 px edge).
"""

from __future__ import annotations

import threading

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

SIZE = 512  # supersample source; ColorWheel displays ~196 logical px


def _build_wheel(size: int = SIZE) -> np.ndarray:
    """(H, W, 4) uint8 RGBA HSV wheel: s=radius, v=1, feathered circle."""
    coords = (np.arange(size) + 0.5) - size / 2.0
    yy, xx = np.meshgrid(coords, coords, indexing="ij")
    dist = np.sqrt(xx * xx + yy * yy)
    radius = size / 2.0 - 3.0
    inside = dist <= radius

    # hue: angle from -Y axis clockwise, degrees [0, 360)
    hue = (np.degrees(np.arctan2(xx, -yy)) + 360.0) % 360.0
    sat = np.clip(dist / radius, 0.0, 1.0)

    # Tk parity exact: pure hue lookup at s=1 (sector table), THEN a single
    # blend toward white by (1 - sat) — center (sat=0) is white.
    hp = hue / 60.0
    c = np.ones_like(hue)
    x2 = c * (1.0 - np.abs(hp % 2.0 - 1.0))
    sectors = (hp >= 0) & (hp < 6)
    rp = np.select(
        [sectors & (hp < 1), sectors & (hp < 2), sectors & (hp < 3),
         sectors & (hp < 4), sectors & (hp < 5), sectors],
        [c, x2, 0.0, 0.0, x2, c])
    gp = np.select(
        [sectors & (hp < 1), sectors & (hp < 2), sectors & (hp < 3),
         sectors & (hp < 4), sectors & (hp < 5), sectors],
        [x2, c, c, x2, 0.0, 0.0])
    bp = np.select(
        [sectors & (hp < 1), sectors & (hp < 2), sectors & (hp < 3),
         sectors & (hp < 4), sectors & (hp < 5), sectors],
        [0.0, 0.0, x2, c, c, x2])

    rgb = np.stack((rp, gp, bp), axis=-1) * 255.0
    rgb = 255.0 + (rgb - 255.0) * sat[..., None]

    out = np.zeros((size, size, 4), dtype=np.uint8)
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    feather = np.clip(radius - dist, 0.0, 1.0)   # 1 px AA at the rim
    out[..., 3] = (feather * 255).astype(np.uint8) * inside
    return out


class ColorWheelHost(QQuickImageProvider):
    def __init__(self, size: int = SIZE) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._size = size
        self._lock = threading.Lock()
        self._image: QImage | None = None

    def _ensure(self) -> QImage:
        with self._lock:
            if self._image is None:
                arr = np.ascontiguousarray(_build_wheel(self._size))
                self._image = QImage(arr.data, self._size, self._size,
                                     arr.strides[0],
                                     QImage.Format_RGBA8888).copy()
            return self._image

    def requestImage(self, path: str, size, requested_size):  # noqa: N802
        img = self._ensure()
        if size is not None:
            size.setWidth(img.width())
            size.setHeight(img.height())
        return img
