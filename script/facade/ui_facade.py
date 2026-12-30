"""UiFacade — single entry point over backends (roadmap 3.3 / F0.3).

Phase 0 scope: expose the existing entry points (gui/windows.py actions,
config IO, preview toggles) through one API and keep state + events flowing
through UiStateModel / EventBus. Logic itself still lives in the original
modules — the facade delegates, it does not duplicate (principle P2/P7).
"""

from __future__ import annotations

from typing import Any

from state.events import EventBus, get_bus
from state.ui_state import UiStateModel


def attach_phase0_layer(app):
    """Wire state + facade + switcher + TkBackend onto a booted app.

    Shared by main() and the test fixtures so both exercise the same layer.
    A fresh EventBus is created per attach and stored on ``app.bus`` so
    independent apps/tests never share an event queue.
    Returns (facade, backend).
    """
    from backends.tk_backend import TkBackend
    from state.events import EventBus
    from state.ui_state import UiStateModel

    from facade.switcher import UiSwitcher

    bus = EventBus()
    app.bus = bus
    app.state = UiStateModel(app)
    app.state.bind_app(app)
    facade = UiFacade(app, bus=bus, state=app.state)
    app.facade = facade
    app.ui_switcher = UiSwitcher(app, bus=bus)
    app.ui_backend_framework = "tkinter"
    if not hasattr(app, "ui_framework"):
        app.ui_framework = "tkinter"
    backend = TkBackend(app, bus=facade.bus)
    facade.backend = backend
    app.tk_backend = backend
    return facade, backend


class UiFacade:
    def __init__(self, app, bus: EventBus | None = None,
                 state: UiStateModel | None = None) -> None:
        self.app = app
        self.bus = bus or get_bus()
        self.state = state or UiStateModel(app)
        self.backend = None  # set by main() when a backend is attached

    # ------------------------------------------------------------- routing
    def open_window(self, name: str, **params: Any) -> None:
        from gui import windows

        app = self.app
        if name in ("global_settings", "settings"):
            windows.open_global_settings(app)
        elif name == "calibration_1":
            windows.open_global_calibration(app)
        elif name == "calibration_2":
            windows.open_global_calibration2(app)
        elif name == "optimization":
            windows.open_shader_optimizer(app)
        elif name == "led_settings":
            windows.open_led_settings(app, int(params.get("stream", 1)))
        elif name == "temp_map":
            windows.open_temp_map(app, int(params.get("stream", 1)))
        elif name == "preview_1":
            app.toggle_preview()
        elif name == "preview_2":
            app.toggle_preview2()
        elif name.startswith("page:"):
            # Qt page routing goes live in Phase 2 (NavRail deep links).
            page = name.split(":", 1)[1]
            self.state.set("shell.active_page", page)
            self.bus.publish("status.msg", f"page:{page} (Qt routing lands in Phase 2)")
        else:
            print(f"[WARN] UiFacade.open_window: unknown target '{name}'")

    # ------------------------------------------------- capture / streams
    def apply_resolution(self, stream: int | None = None) -> None:
        if stream == 2:
            self.app.apply_second_resolution()
        else:
            self.app.apply_resolution()

    def toggle_stream(self, index: int) -> None:
        self.app.toggle_stream(index)

    def push_ui_to_active_stream(self) -> None:
        self.app.push_ui_to_active_stream()

    # ----------------------------------------------------------- config IO
    def save_config_default(self) -> None:
        self.app.save_config_default()

    def load_config_default(self) -> None:
        self.app.load_config_default()

    def check_for_updates(self) -> None:
        self.app.check_for_updates()

    # ---------------------------------------------------------- state API
    def get(self, key: str, fallback: Any = None) -> Any:
        return self.state.get(key, fallback)

    def set(self, key: str, value: Any) -> None:
        self.state.set(key, value)

    def snapshot(self) -> dict[str, Any]:
        return self.state.snapshot()

    def request_switch(self, framework: str) -> bool:
        from facade.switcher import UiSwitcher

        switcher = getattr(self.app, "ui_switcher", None) or UiSwitcher(
            self.app, bus=self.bus)
        self.app.ui_switcher = switcher
        return switcher.request(framework)
