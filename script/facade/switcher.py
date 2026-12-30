"""UiSwitcher — Tk <-> Qt framework switching entry point (roadmap F0.4, F6).

Phase 6: the real hot-swap lives in facade/hotswap.py (run_framework_loop
is main()'s loop-switcher). This class keeps its Phase-0 contract
(request/take_request + S5 persistence) and simply delegates to hotswap.
request_switch (thread-safe queue), so every call site — Tk Global
Settings, Qt Settings page, tray, stress drivers — goes through one path
that records the overlay floor and never touches toolkit internals.
"""

from __future__ import annotations

import json

from state.events import EventBus, get_bus

KNOWN_FRAMEWORKS = ("tkinter", "pyside6")


def backend_available(framework: str) -> bool:
    if framework == "tkinter":
        return True
    if framework == "pyside6":
        try:
            from backends.qt.backend import QtBackend, qt_importable  # noqa: F401
            return qt_importable()
        except Exception:
            return False
    return False


class UiSwitcher:
    def __init__(self, app, bus: EventBus | None = None) -> None:
        self.app = app
        self.bus = bus or get_bus()
        # hotswap keeps its own request queue; this attr preserves the
        # Phase-0 semantics (tests / legacy call sites read take_request)
        # — the engine drains both and the last request wins.

    def request(self, framework: str) -> bool:
        if framework not in KNOWN_FRAMEWORKS:
            print(f"[SWITCH] unknown framework '{framework}'")
            return False
        app = self.app
        if framework == getattr(app, "ui_backend_framework", framework):
            return True  # already active: no-op (Phase-0 semantics)
        if not backend_available(framework):
            app.ui_framework = framework  # keep the user's choice (S5)
            print(f"[SWITCH] '{framework}' backend not available — staying "
                  f"on {getattr(app, 'ui_backend_framework', 'tkinter')}")
            self.bus.publish("status.msg", f"{framework} backend not available")
            return False
        from facade.hotswap import request_switch
        ok = request_switch(app, framework)
        if ok:
            self.bus.publish("switch.request", framework)
        return ok

    def take_request(self) -> str | None:
        request = getattr(self.app, "_switch_request", None)
        self.app._switch_request = None
        return request

    def _persist_choice(self, framework: str) -> None:
        """S5: keep the chosen ui_framework in ui_shell.json so it survives
        the process. Merges the existing file so Qt shell keys are not
        clobbered."""
        try:
            from path_utils import resolve_config_path

            path = resolve_config_path("ui_shell.json")
            data = {}
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    data = {}
            except (OSError, ValueError):
                data = {}
            data["ui_framework"] = framework
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass
