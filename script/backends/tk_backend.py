"""TkBackend — thin wrapper around the current Tk code (roadmap 3.2/3.3).

The Tk codebase itself is NOT rewritten. The backend owns:
  * the bus drain pump (root.after loop feeding EventBus subscribers),
  * run_loop / suspend per the UiBackend contract; the hot-swap engine
    (facade/hotswap.py, V32) parks the toolkit by withdrawing the root and
    flipping ui_active — the root is never destroyed while the process
    lives, so callbacks left in the after-queue re-fire on the next Tk
    phase, which is why the pump is generation-guarded (F6.1).
"""

from __future__ import annotations

from state.events import EventBus, get_bus


class TkBackend:
    framework = "tkinter"

    def __init__(self, app, bus: EventBus | None = None, pump_ms: int = 16) -> None:
        self.app = app
        self.bus = bus or get_bus()
        self.ui_active = False
        self._pump_ms = pump_ms
        self._gen = 0   # each boot() retires stale after-queue callbacks

    # ------------------------------------------------------------- contract
    def boot(self) -> None:
        # idempotent while active: never chain a second drain pump
        if self.ui_active:
            return
        self.ui_active = True
        self._gen += 1
        self._schedule_drain()

    def run_loop(self) -> None:
        self.app.root.mainloop()

    def apply_state(self, state) -> None:
        try:
            if state is not None:
                state.apply_to_app(self.app)
        except Exception as e:
            print(f"[ERROR] TkBackend.apply_state: {e}")

    def push_event(self, topic: str, payload=None) -> None:
        self.bus.publish(topic, payload)

    def suspend(self) -> None:
        """Park the toolkit (V32): stop event delivery and withdraw the
        root. The root is NOT destroyed — its Tcl interpreter owns the
        143 tk.Variables every worker and the UiStateModel mirror depend
        on (destroying it would kill the shared state)."""
        self.ui_active = False
        try:
            if self.app.root.winfo_exists():
                self.app.root.withdraw()
        except Exception:
            pass

    # ------------------------------------------------------------ bus pump
    def _schedule_drain(self) -> None:
        if not self.ui_active:
            return
        try:
            # gen passed positionally: Tk after forwards *args to callback
            self.app.root.after(self._pump_ms, self._drain_tick, self._gen)
        except Exception:
            self.ui_active = False

    def _drain_tick(self, gen=None) -> None:
        # a stale queued callback (toolkit was parked meanwhile) must not
        # resurrect the pump chain next to the fresh one of a re-entry
        if not self.ui_active or (gen is not None and gen != self._gen):
            return
        try:
            self.bus.drain(max_events=32)
        finally:
            self._schedule_drain()
