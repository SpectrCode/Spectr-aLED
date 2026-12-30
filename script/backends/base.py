"""UiBackend contract (roadmap 3.3)."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class UiBackend(Protocol):
    framework: str

    def boot(self) -> None: ...

    def run_loop(self) -> None: ...

    def apply_state(self, state: Any) -> None: ...

    def push_event(self, topic: str, payload: Any = None) -> None: ...

    def suspend(self) -> None: ...
