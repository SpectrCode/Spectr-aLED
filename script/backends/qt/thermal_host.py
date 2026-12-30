"""ThermalHost — thermal-map texture provider for ThermalView.qml (F3.3/K10).

The pixel math is not re-invented here: it delegates to the single Tk-side
renderer source (power.thermal_panel.ThermalController.render_map uses
power.thermal_model.thermal_colormap with vmin=ambient, vmax=70, over=white),
so the embedded page and the Tk Temp Map window show identical colors
(roadmap K10: "то же полотно"). The pump re-renders at ~4 Hz only while a
view is alive (same PS5 pump-gate idea as PreviewHost).
"""

from __future__ import annotations

import threading

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

VMAX = 70.0  # Tk parity: fixed upper bound of the scale (thermal_panel.py)


class ThermalHost(QQuickImageProvider):
    def __init__(self, app) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.app = app
        self._lock = threading.Lock()
        self._latest: dict[int, QImage | None] = {1: None, 2: None}
        self._temps: dict[int, np.ndarray | None] = {1: None, 2: None}
        self._stats: dict[int, dict] = {}
        self._counters: dict[int, int] = {1: 0, 2: 0}
        self._views = 0  # live ThermalView count (pump gate)

    # --------------------------------------------------------------- views
    def view_enter(self) -> None:
        with self._lock:
            self._views += 1

    def view_leave(self) -> None:
        with self._lock:
            self._views = max(0, self._views - 1)

    @property
    def has_views(self) -> bool:
        with self._lock:
            return self._views > 0

    # ---------------------------------------------------------------- pump
    def pump(self) -> int:
        """Render both streams' models into fresh QImages. Returns the
        number of streams whose image changed (drives update signals)."""
        updated = 0
        for stream in (1, 2):
            model = getattr(self.app, f"thermal_model_s{stream}", None)
            if model is None:
                continue
            try:
                t = np.asarray(model.temperature_c, dtype=np.float64)
            except Exception:
                continue
            if t.ndim != 2 or t.size == 0:
                continue
            try:
                vmin = max(0.0, float(model.cfg.ambient_temperature_c))
            except Exception:
                vmin = 25.0
            try:
                from power.thermal_model import thermal_colormap
                rgb = thermal_colormap(t, vmin, VMAX, over_color=(255, 255, 255))
            except Exception:
                continue
            arr = np.ascontiguousarray(rgb)
            h, w = arr.shape[0], arr.shape[1]
            img = QImage(arr.data, w, h, arr.strides[0],
                         QImage.Format_RGB888).copy()
            tmax = t.max() if t.size else 0.0
            try:
                # physical sheet ratio (same source as the Tk window's
                # "Sheet w x h cm" line): map canvas must mirror it
                aspect = float(model.width_m) / max(float(model.height_m), 1e-6)
            except (TypeError, ValueError, AttributeError):
                aspect = 0.0
            with self._lock:
                self._latest[stream] = img
                self._temps[stream] = t
                self._counters[stream] += 1
                self._stats[stream] = {
                    "max": float(tmax),
                    "min": float(t.min()),
                    "over70": int((t > VMAX).sum()),
                    "nx": int(model.nx), "ny": int(model.ny),
                    "aspect": aspect,
                    "leds": int(getattr(model, "led_count", 0)),
                }
            updated += 1
        return updated

    def frame_id(self, stream: int) -> int:
        # QImage readiness doubles as a change counter for QML cache-busting
        with self._lock:
            return 1 if self._latest.get(stream) is not None else 0

    def counter(self, stream: int) -> int:
        with self._lock:
            return self._counters.get(stream, 0)

    def stats(self, stream: int) -> dict:
        with self._lock:
            return dict(self._stats.get(stream, {}))

    def zone_temp(self, stream: int, gx: int, gy: int) -> float:
        """Hover readout (F4.4): temperature of zone cell (gx, gy)."""
        with self._lock:
            t = self._temps.get(stream)
        if t is None or t.size == 0:
            return -1.0
        try:
            gy_i, gx_i = int(gy), int(gx)
            if not (0 <= gx_i < t.shape[1] and 0 <= gy_i < t.shape[0]):
                return -1.0
            return float(t[gy_i, gx_i])
        except (IndexError, TypeError, ValueError):
            return -1.0

    # ------------------------------------------------------------ provider
    def requestImage(self, path: str, size, requested_size):  # noqa: N802
        stream = 1
        try:
            head = path.split("?", 1)[0].strip("/").split("/")[0]
            stream = 1 if head in ("", "1") else 2
        except (ValueError, AttributeError, IndexError):
            pass
        with self._lock:
            img = self._latest.get(stream)
            return img if img is not None else QImage()
