"""PreviewService — process-level singleton, "exactly one preview per stream"
(roadmap 4.4.3, PS1-PS6).

The service is the ONLY owner of the preview on/off flags. Every UI surface
(NavRail toggles 15/16, PreviewDock, in-page stream slots, the float window)
reads/writes the service instead of keeping its own state. In Qt mode the
service also tracks float-window instances so a double open() raises the
existing window instead of creating a second one (PS3).

Flag storage stays backward compatible with Tk/UiStateModel:
  stream 1 -> app.preview_enabled / model key "preview_enabled"
  stream 2 -> app.preview2_enabled / model key "preview2_enabled"

The HighGUI loops (image/preview_s1.py, preview_s2.py) keep working unchanged
in Tk mode; in Qt mode ``app.preview_host`` is "qt" so those loops idle and the
Qt bridge pump becomes the single queue consumer (roadmap T5 / F5.4).
"""

from __future__ import annotations

import threading
from typing import Any

STREAM_ATTR = {1: "preview_enabled", 2: "preview2_enabled"}
STREAM_MODEL_KEY = {1: "preview_enabled", 2: "preview2_enabled"}
STREAM_ON_ATTR = {1: "stream1_enabled", 2: "stream2_enabled"}

HOSTS = ("dock", "float", "both")


class PreviewService:
    _instance: PreviewService | None = None
    _instance_lock = threading.Lock()

    def __init__(self, app, bus=None, state=None) -> None:
        self.app = app
        self.bus = bus
        self.state = state
        self._lock = threading.RLock()
        self._listeners: list = []
        # PS3: at most one float window instance per stream (QML object or None)
        self._float_windows: dict[int, Any] = {1: None, 2: None}
        self._hosts: dict[int, str] = {1: "dock", 2: "dock"}
        self.frame_subscribers = 0  # diagnostics for the "one consumer" test

    # -------------------------------------------------------------- singleton
    @classmethod
    def get(cls, app=None, bus=None, state=None) -> PreviewService:
        with cls._instance_lock:
            if cls._instance is None:
                if app is None:
                    raise RuntimeError("PreviewService.get(app) requires app first time")
                cls._instance = cls(app, bus=bus, state=state)
            return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Test hook: drop the singleton between test sessions."""
        with cls._instance_lock:
            cls._instance = None

    # ----------------------------------------------------------------- flags
    def _raw(self, stream: int) -> bool:
        # The plain app attribute is the source of truth everywhere in the
        # codebase (Tk HighGUI loop, second_toggle, previews off on ...):
        # read it directly; the model mirror is kept in sync via set().
        value = bool(getattr(self.app, STREAM_ATTR[stream]))
        # a stream that is off can never have a live preview
        return value and bool(getattr(self.app, STREAM_ON_ATTR[stream]))

    def is_enabled(self, stream: int) -> bool:
        with self._lock:
            return self._raw(stream)

    def stream_on(self, stream: int) -> bool:
        return bool(getattr(self.app, STREAM_ON_ATTR[stream]))

    def set_enabled(self, stream: int, on: bool, publish: bool = True) -> None:
        """Single mutation point for the preview flag (PS1)."""
        with self._lock:
            if stream not in STREAM_ATTR:
                raise ValueError(f"bad stream {stream}")
            setattr(self.app, STREAM_ATTR[stream], bool(on))
            if self.state is not None:
                self.state.set(STREAM_MODEL_KEY[stream], bool(on))
        if publish:
            self._publish_active(stream)
        self._notify(stream)

    def toggle(self, stream: int) -> None:
        self.set_enabled(stream, not self.is_enabled(stream))

    def _publish_active(self, stream: int) -> None:
        if self.bus is not None:
            live = self._raw(stream)
            self.bus.publish(f"preview.active.s{stream}", live)

    def _notify(self, stream: int) -> None:
        with self._lock:
            listeners = list(self._listeners)
        live = self._raw(stream)
        for cb in listeners:
            try:
                cb(stream, live)
            except Exception as e:  # a bad listener must not break the toggle
                print(f"[ERROR] PreviewService listener failed: {e}")

    def add_listener(self, cb) -> callable:
        """cb(stream:int, on:bool) — cross-channel highlight sync (PS4)."""
        with self._lock:
            self._listeners.append(cb)

        def remove() -> None:
            with self._lock:
                try:
                    self._listeners.remove(cb)
                except ValueError:
                    pass

        return remove

    # --------------------------------------------------------------- host
    def set_host(self, stream: int, host: str) -> None:
        if host not in HOSTS:
            raise ValueError(f"bad host {host}")
        with self._lock:
            self._hosts[stream] = host

    def host(self, stream: int) -> str:
        with self._lock:
            return self._hosts[stream]

    # ------------------------------------------------------- float windows
    def register_float(self, stream: int, window) -> bool:
        """True when this call created the first window; False = already open
        (caller must raise_/activate the existing one, PS3)."""
        with self._lock:
            existing = self._float_windows.get(stream)
            if existing is not None:
                return False
            self._float_windows[stream] = window
            return True

    def unregister_float(self, stream: int, window=None) -> None:
        with self._lock:
            if window is None or self._float_windows.get(stream) is window:
                self._float_windows[stream] = None

    def float_window(self, stream: int):
        with self._lock:
            return self._float_windows.get(stream)

    def windows(self, stream: int) -> list:
        """Diagnostic view used by the singleton test: [window] or []."""
        win = self.float_window(stream)
        return [win] if win is not None else []

    def on_float_closed(self, stream: int, window) -> None:
        """X on the float window: hide + switch the flag off, exactly like the
        Tk HighGUI loop does when the user closes cv2.namedWindow (PS3)."""
        self.unregister_float(stream, window)
        self.set_enabled(stream, False)
