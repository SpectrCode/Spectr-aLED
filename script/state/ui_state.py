"""Framework-agnostic UI state model (roadmap F0.1).

`UiStateModel` is the single source of truth for UI state. In Phase 0 the Tk
variables remain authoritative on screen: the model can pull every reachable
``tk.Variable`` from the app into a snapshot and push the snapshot back, which
is what the Phase 0 acceptance test (roundtrip parity) measures. Worker code
gradually moves from ``app._tkget(var)`` to ``state.get(key)``.

Snapshot keys are dotted paths:
  * ``"<attr>"``           — direct ``app.<attr>`` tk.Variable (e.g. "monitor_index")
  * ``"<dict>.<key>"``     — tk.Variable held in a dict attr (e.g. "stream1_vars.gamma_sdr")
  * ``"shell.<field>"``    — shell-only fields with no Tk variable yet
    (active_page, nav_collapsed, dock_visible, dock_stream, ui_framework, ...)

``tk.Variable`` objects are pulled through ``tk_helpers.tk_get`` so a busy or
shutting-down Tk main thread cannot kill the caller.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

Observer = Callable[[str, Any, Any], None]  # (key, old, new)

# Shell state fields (roadmap 3.2 "shell-состояние"); defaults per 4.4.
SHELL_DEFAULTS: dict[str, Any] = {
    "active_page": "capture",
    "nav_collapsed": False,
    "dock_visible": False,
    "dock_stream": 1,
    "tab_state": {},          # page -> active tab id
    "color_revealed": False,
    "ui_framework": "tkinter",
    "theme_mode": "dark",     # 4.1: dark | light | system (F3.4)
    "backdrop": True,         # M4 mica backdrop layer on/off
    "motion_reduced": False,  # M6 accessibility: kill animations
    # D-series (ROADMAP_VISUAL.md): glass bars over the backdrop + custom
    # titlebar (opt-in frameless, D3.1); D7.4 splits the backdrop into a
    # master switch (backdrop) plus a flavor (backdrop_mode: mesh|glow) and
    # an independent film-grain layer (grain).
    "glass_bars": True,
    "custom_titlebar": True,
    "backdrop_mode": "mesh",
    "grain": True,
    # D9 (ROADMAP_VISUAL.md): themed per-page shader auras behind the active
    # page (GPU ShaderEffect + Canvas fallback); independent of backdrop.
    "page_shaders": True,
    # D7: curated palette preset + accent studio hue (-1 = preset default)
    "theme_preset": "midnight",
    "theme_hue": -1.0,
}


class UiStateModel:
    def __init__(self, app=None) -> None:
        self._app = app
        self._lock = threading.RLock()
        self._values: dict[str, Any] = {}
        self._observers: dict[str, list] = {}
        self._tk_refs: dict[str, Any] = {}
        self._var_to_key: dict[int, str] = {}
        self._trace_ids: list = []
        for field, default in SHELL_DEFAULTS.items():
            self._values[f"shell.{field}"] = default

    # ------------------------------------------------------------------ keys
    @staticmethod
    def _collect_tk_vars(app) -> dict[str, Any]:
        """All tk.Variables reachable from app attributes (direct + dict one level)."""
        import tkinter

        refs: dict[str, Any] = {}
        for name, val in vars(app).items():
            if isinstance(val, tkinter.Variable):
                refs[name] = val
            elif isinstance(val, dict):
                for k, v in val.items():
                    if isinstance(v, tkinter.Variable):
                        refs[f"{name}.{k}"] = v
        return refs

    def bind_app(self, app) -> int:
        """Attach the app and mirror every reachable tk.Variable into the model.

        A write-trace is installed on each variable so the mirror in
        ``_values`` is always fresh: ``get()`` can then be served without
        touching Tk machinery (thread-safe for workers).
        """
        from gui.tk_helpers import tk_get

        self._clear_traces()
        with self._lock:
            self._app = app
            self._tk_refs = self._collect_tk_vars(app)
            self._var_to_key = {id(v): k for k, v in self._tk_refs.items()}
            for key, var in self._tk_refs.items():
                self._values[key] = tk_get(var, fallback=None, retries=100)
                try:
                    # Callback contract: (name, index, mode); var is captured
                    # so the mirror refreshes without the caller touching Tk.
                    trace_id = var.trace_add(
                        "write",
                        lambda _name, _index, _mode, v=var, k=key: self._on_tk_write(k, v),
                    )
                    self._trace_ids.append((var, trace_id))
                except Exception:
                    pass
            return len(self._tk_refs)

    def _on_tk_write(self, key: str, var) -> None:
        try:
            value = var.get()
        except Exception:
            return
        with self._lock:
            old = self._values.get(key)
            self._values[key] = value
        self._notify(key, old, value)

    def _clear_traces(self) -> None:
        with self._lock:
            pairs = self._trace_ids
            self._trace_ids = []
        for var, trace_id in pairs:
            try:
                var.trace_remove("write", trace_id)
            except Exception:
                pass

    def tk_var_count(self) -> int:
        with self._lock:
            return len(self._tk_refs)

    # ----------------------------------------------------------- get/set
    def get(self, key: str, fallback: Any = None) -> Any:
        """Thread-safe read served from the write-traced mirror — never
        touches Tk machinery, so a busy/shutting-down main loop is fine."""
        with self._lock:
            if key in self._values:
                return self._values[key]
            return fallback

    def get_var(self, var, fallback: Any = None, retries: int = 0,
                retry_delay: float = 0.05) -> Any:
        """Read by variable identity through the mirror (F0.3 worker path).

        Bound variables are served from the write-traced mirror (no cross-
        thread Tk access); unknown variables fall back to tk_helpers.tk_get
        with retries, i.e. exactly the legacy app._tkget semantics.
        """
        with self._lock:
            key = self._var_to_key.get(id(var))
            if key is not None:
                return self._values[key]
        from gui.tk_helpers import tk_get

        if retries <= 0:
            retries = 50
        return tk_get(var, fallback=fallback, retries=retries,
                      retry_delay=retry_delay)

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            old = self._values.get(key)
            self._values[key] = value
            var = self._tk_refs.get(key)
        # write-through into the Tk variable so today's UI keeps painting
        if var is not None:
            try:
                var.set(value)
            except Exception:
                pass
        self._notify(key, old, value)

    def _notify(self, key: str, old: Any, new: Any) -> None:
        with self._lock:
            obs = list(self._observers.get(key, ())) + list(self._observers.get("*", ()))
        for cb in obs:
            try:
                cb(key, old, new)
            except Exception as e:
                print(f"[ERROR] UiStateModel observer failed on '{key}': {e}")

    def subscribe(self, key: str, callback: Observer) -> Callable[[], None]:
        with self._lock:
            self._observers.setdefault(key, []).append(callback)

        def unsubscribe() -> None:
            with self._lock:
                try:
                    self._observers[key].remove(callback)
                except ValueError:
                    pass

        return unsubscribe

    # ------------------------------------------------------- snapshot I/O
    def snapshot(self) -> dict[str, Any]:
        """Plain-data snapshot of all known keys, served from the write-traced
        mirror: no cross-thread Tk reads, safe during shutdown."""
        with self._lock:
            return dict(self._values)

    def apply(self, snap: dict[str, Any]) -> int:
        """Push a snapshot into model + Tk variables. Returns applied count."""
        applied = 0
        for key, value in snap.items():
            if value is None:
                continue
            self.set(key, value)
            applied += 1
        return applied

    # -------------------------------------------------- app-level helpers
    def snapshot_from_app(self, app) -> dict[str, Any]:
        """Pull ALL tk.Variables of a (possibly re-created) app into a snapshot."""
        self.bind_app(app)
        return self.snapshot()

    def apply_to_app(self, app, snap: dict[str, Any] | None = None) -> int:
        """Push a snapshot back into every Tk variable of an (re-created) app.

        Roundtrip guarantee (F0.5): values only land where the variable
        exists with a compatible type; unknown keys are ignored.
        """
        import tkinter

        target = snap if snap is not None else self._values
        self.bind_app(app)
        applied, skipped = 0, 0
        for key, value in target.items():
            var = self._tk_refs.get(key)
            if var is None or value is None:
                continue
            try:
                if isinstance(var, tkinter.BooleanVar):
                    var.set(bool(value))
                elif isinstance(var, tkinter.IntVar):
                    var.set(int(value))
                elif isinstance(var, tkinter.DoubleVar):
                    var.set(float(value))
                else:
                    var.set(str(value))
                self._values[key] = var.get()
                applied += 1
            except Exception:
                skipped += 1
        if skipped:
            print(f"[WARN] UiStateModel.apply_to_app: {skipped} value(s) skipped")
        return applied

    # --------------------------------------------------------- mode label
    @staticmethod
    def gamma_mode_label(value: str) -> str:
        """Mono<->RGB label trap from roadmap 1.2: stored 'rgb' == Mono UI label,
        stored 'separate' == RGB UI label. JSON values are NEVER remapped."""
        return "Mono" if value == "rgb" else "RGB"

    @staticmethod
    def label_to_gamma_mode(label: str) -> str:
        return "rgb" if label == "Mono" else "separate"
