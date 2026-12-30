"""Thread-safe event bus (roadmap F0.2).

Workers publish events from any thread; only the UI thread drains them and
invokes subscriber callbacks. Tk drains via ``root.after``, Qt will drain via
a queued signal. During a toolkit hot-swap the bus can be frozen: published
events go to a bounded buffer and are flushed on resume, so no event is lost
while neither toolkit's loop is running.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Any

TOPICS = (
    "fps.update",
    "power.update",
    "thermal.update",
    "wled.devices",
    "wled.power",
    "preview.frame.s1",
    "preview.frame.s2",
    "preview.active.s1",
    "preview.active.s2",
    "led.settings",
    "status.msg",
    "signal.incoming",
    "nameplate.update",
    "switch.request",
    "app.exit",
)

Subscriber = Callable[[str, Any], None]


class EventBus:
    def __init__(self, max_frozen: int = 512) -> None:
        self._lock = threading.Lock()
        self._subs: dict[str, list[Subscriber]] = defaultdict(list)
        self._pending: deque[tuple[str, Any, float]] = deque()
        self._frozen = False
        self._frozen_buf: deque[tuple[str, Any]] = deque(maxlen=max_frozen)
        self.dropped = 0

    def subscribe(self, topic: str, callback: Subscriber) -> Callable[[], None]:
        if topic not in TOPICS:
            # Allow unknown topics (forward-compatible) but surface typos in logs.
            print(f"[WARN] EventBus: unknown topic '{topic}'")
        with self._lock:
            self._subs[topic].append(callback)

        def unsubscribe() -> None:
            with self._lock:
                try:
                    self._subs[topic].remove(callback)
                except ValueError:
                    pass

        return unsubscribe

    def publish(self, topic: str, payload: Any = None) -> None:
        stamp = time.perf_counter()
        with self._lock:
            if self._frozen:
                self._frozen_buf.append((topic, payload))
                return
            self._pending.append((topic, payload, stamp))

    def drain(self, max_events: int = 64) -> int:
        """Invoke pending subscribers. Call from the UI thread only."""
        delivered = 0
        for _ in range(max_events):
            with self._lock:
                if not self._pending:
                    break
                topic, payload, _stamp = self._pending.popleft()
                subs = list(self._subs.get(topic, ()))
            for cb in subs:
                try:
                    cb(topic, payload)
                    delivered += 1
                except Exception as e:  # one bad subscriber must not kill the loop
                    print(f"[ERROR] EventBus subscriber failed on '{topic}': {e}")
        return delivered

    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending)

    def freeze(self) -> None:
        with self._lock:
            self._frozen = True

    def resume(self) -> int:
        with self._lock:
            self._frozen = False
            flushed = len(self._frozen_buf)
            while self._frozen_buf:
                topic, payload = self._frozen_buf.popleft()
                self._pending.append((topic, payload, time.perf_counter()))
            return flushed


_default_bus: EventBus | None = None
_default_lock = threading.Lock()


def get_bus() -> EventBus:
    global _default_bus
    with _default_lock:
        if _default_bus is None:
            _default_bus = EventBus()
        return _default_bus
