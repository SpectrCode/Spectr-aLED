"""Hot-swap engine: real-time Tkinter <-> PySide6 toolkit switching
(roadmap section 5.2, Phase 6: F6.1-F6.6).

``run_framework_loop`` is main()'s loop-switcher (5.4/T1): it boots one
backend at a time, runs its event loop, and on a switch request performs
the 5.2 sequence WITHOUT ever recreating the Qt engine (V13/T3 — a rebuilt
engine inside a live Tk process crashes 0xC0000005 on cycle 2) and WITHOUT
destroying the Tk root (V32): the 143 tk.Variables live in the Tcl
interpreter of the FIRST root, so destroying it would kill every variable
the workers and the UiStateModel mirror depend on. While Qt owns the
screen the Tk root stays withdrawn — the interpreter, all write-traces and
the mirror keep working, so both toolkits share one source of truth. The
white-carrier bug (V26) is prevented by never showing the hidden root
while Qt runs.

    request -> snapshot tokens of open auxiliaries -> close them ->
    freeze bus -> stop after-pumps -> hide outgoing toolkit ->
    boot incoming (Qt: idempotent ensure_qt) -> restore auxiliaries ->
    resume bus -> persist ui_framework

Auxiliary windows migrate as string tokens (F6.2). Values need no
migration: both toolkits read/write the same app-level state through the
mirror. Token pairs (Tk window <-> Qt surface):

    mapping        <-> Mapping page            calibration1/2 <-> Calibration page
    gamma_f1/2     <-> Float on Custom Gamma   pq_f1/2        <-> Float on HDR PQ
    opt            <-> Settings > Shader tab   settings       <-> Settings > Global tab
    led1/2         <-> Power > Settings tab    thermal_f1/2   <-> Float on Power page
    color:<ip>     <-> WLED Color float        preview_f1/2   <-> Float preview (flag kept)
    thermal_fN also carries a page fallback (Power > Metrics).

F6.4: the measured swap is ~52 ms (V17), so a user-requested switch records
a >=250 ms deadline (SPECTR_SWAP_MIN_MS=0 disables it for stress); the
outgoing toolkit's "Switching interface..." overlay (Tk overlay here, the
Qt Settings-page overlay there) stays up until the floor elapses.

S6/F6.5: if ensure_qt() raises while the Tk toolkit is parked, the loop
rolls back to Tkinter — cheap because the root was never destroyed — and
persists "tkinter" so no crash-loop is possible.
"""

from __future__ import annotations

import os
import threading
import time
from queue import Empty, Queue

# F6.4: minimum visible time of the "Switching" overlay (stress: env=0)
MIN_SWAP_MS = float(os.environ.get("SPECTR_SWAP_MIN_MS", "250"))
POLL_MS = 30                      # worker-thread swap-request handoff

FLOAT_TOKENS = ("gamma_f1", "gamma_f2", "pq_f1", "pq_f2",
                "thermal_f1", "thermal_f2")

# which Qt page a restored token lands on
_PAGE_OF_TOKEN = {
    "mapping": "mapping",
    "calibration1": "calibration", "calibration2": "calibration",
    "gamma_f1": "gamma", "gamma_f2": "gamma",
    "pq_f1": "hdrpq", "pq_f2": "hdrpq",
    "opt": "settings",
    "led1": "power", "led2": "power",
    "thermal_f1": "power", "thermal_f2": "power",
    "settings": "settings",
}
# browser-tab (K9) the Tk window became inside its Qt page ("settings"
# itself only navigates — the Global tab is the default and must not be
# overridden by an alphabetically-following token)
_TAB_OF_TOKEN = {
    "opt": ("settings", "shader"),
    "led1": ("power", "settings"), "led2": ("power", "settings"),
    "thermal_f1": ("power", "metrics"), "thermal_f2": ("power", "metrics"),
}
# decides the arrival page when several windows were open at once
_PAGE_PRIORITY = ("calibration1", "calibration2", "gamma_f1", "gamma_f2",
                  "pq_f1", "pq_f2", "mapping", "settings", "opt",
                  "led1", "led2", "thermal_f1", "thermal_f2")


def _now_ms() -> float:
    return time.perf_counter() * 1000.0


def _gui_thread(app) -> bool:
    ident = getattr(app, "_gui_thread_ident", None)
    return ident is None or ident == threading.get_ident()


def set_swap_deadline(app, ms_floor: float | None = None) -> None:
    app._swap_deadline = _now_ms() + (MIN_SWAP_MS if ms_floor is None
                                      else ms_floor)


def _wait_with_pump(app, deadline: float, prefer: str,
                    qt_backend=None) -> None:
    """F6.4: hold the outgoing overlay for the remaining floor WHILE the
    outgoing toolkit still processes events — a bare sleep would freeze
    the last painted frame; the point of the floor is a legible, alive
    "Switching interface..." surface (Tk: root.update, Qt: processEvents)."""
    while True:
        ms_left = deadline - _now_ms()
        if ms_left <= 0:
            return
        pumped = False
        if prefer == "tkinter":
            try:
                if attr_alive(app.root):
                    app.root.update()
                    pumped = True
            except Exception:
                pass
        elif prefer == "pyside6":
            qapp = getattr(qt_backend, "_qapp", None)
            if qapp is not None:
                try:
                    qapp.processEvents()
                    pumped = True
                except Exception:
                    pass
        time.sleep(0.005 if pumped else min(0.02, ms_left / 1000.0))
        if not pumped:
            prefer = ""          # toolkit died mid-wait: plain sleep


# --------------------------------------------------------------- requests
def request_switch(app, framework: str) -> bool:
    """Thread-safe switch request from ANY thread. Workers and stress
    drivers never touch Tk/Qt objects: they enqueue, and the active
    toolkit's poller (every POLL_MS on the GUI loop) performs the exit.
    Returns False when the framework is unchanged or unknown."""
    if framework not in ("tkinter", "pyside6"):
        return False
    if framework == getattr(app, "ui_backend_framework", ""):
        return False
    app._switch_request = framework
    app.ui_framework = framework
    if getattr(app, "state", None) is not None:
        app.state.set("shell.ui_framework", framework)
    q = getattr(app, "_swap_request_q", None)
    if q is None:
        q = Queue()
        app._swap_request_q = q
    q.put(framework)
    if _gui_thread(app):
        # GUI path: leave the current loop right now (poller is the backup
        # for foreign threads). Guarded: the toolkit may be mid-teardown.
        try:
            if getattr(app, "ui_backend_framework", "") == "tkinter":
                app.root.after(0, app.root.quit)
            else:
                from PySide6.QtWidgets import QApplication
                QApplication.instance().quit()
        except Exception:
            pass
    print(f"[SWITCH] queued '{framework}'")
    return True


def begin_switch(app, framework: str) -> bool:
    """GUI entry (Global Settings Apply / Settings page / tray): arms the
    F6.4 overlay floor, paints the outgoing Tk overlay, requests the swap.
    No floor (stress/quiet: SPECTR_SWAP_MIN_MS=0) -> no overlay: headless
    drivers must not flash real windows."""
    if framework == getattr(app, "ui_backend_framework", framework):
        return False
    set_swap_deadline(app)
    if MIN_SWAP_MS > 0 and not getattr(app, "_swap_quiet", False) \
            and getattr(app, "ui_backend_framework", "tkinter") == "tkinter":
        show_tk_switching(app)
    return request_switch(app, framework)


def request_exit(app) -> None:
    """Thread-safe quit: stop the workers and leave the current loop.
    Foreign threads only enqueue (the active loop's poller picks the
    ``__exit__`` up within POLL_MS); a direct quit is only attempted from
    the GUI thread where touching Tk/Qt objects is legal."""
    app.running = False
    q = getattr(app, "_swap_request_q", None)
    if q is None:
        q = Queue()
        app._swap_request_q = q
    q.put("__exit__")
    if not _gui_thread(app):
        return
    try:
        if getattr(app, "ui_backend_framework", "") == "tkinter":
            app.root.after(0, app.root.quit)
        else:
            from PySide6.QtWidgets import QApplication
            QApplication.instance().quit()
    except Exception:
        pass


def _consume_request(app) -> str | None:
    """Drain ALL pending requests (legacy switcher attr + queue). Both
    entry points may record the same swap (Settings Apply does), and a
    stale queue item must survive as a request that immediately kicks the
    NEXT toolkit — so the queue is emptied on every handoff and the LAST
    item wins."""
    req: str | None = None
    q = getattr(app, "_swap_request_q", None)
    if q is not None:
        while True:
            try:
                req = q.get_nowait()
            except Empty:
                break
    if getattr(app, "ui_switcher", None) is not None:
        legacy = app.ui_switcher.take_request()
        if legacy:
            req = req or legacy
    return req


# ---------------------------------------------------------- token lists
def attr_alive(win) -> bool:
    if win is None:
        return False
    try:
        return bool(win.winfo_exists())
    except Exception:
        return False


def enumerate_tk_open(app) -> tuple[list, list]:
    """(tokens, preview_float_streams): auxiliaries currently open in Tk."""
    tokens: list = []
    from core.tray import CHILD_WINDOWS
    for attr, _name in CHILD_WINDOWS:
        if not attr_alive(getattr(app, attr, None)):
            continue
        if attr == "pq_window":
            tokens.append("pq_f2" if _pq_window_is_s2(app) else "pq_f1")
        elif attr == "custom_gamma_window_s1":
            tokens.append("gamma_f1")
        elif attr == "custom_gamma_window_s2":
            tokens.append("gamma_f2")
        elif attr == "calibration_window1":
            tokens.append("calibration1")
        elif attr == "calibration_window2":
            tokens.append("calibration2")
        elif attr == "mapping_window":
            tokens.append("mapping")
        elif attr == "optimization_window":
            tokens.append("opt")
        elif attr == "led_settings_win_s1":
            tokens.append("led1")
        elif attr == "led_settings_win_s2":
            tokens.append("led2")
        elif attr == "temp_map_win_s1":
            tokens.append("thermal_f1")
        elif attr == "temp_map_win_s2":
            tokens.append("thermal_f2")
    if attr_alive(getattr(app, "global_settings_window", None)):
        tokens.append("settings")
    for ip in list(app.wled.color_windows.keys()):
        tokens.append(f"color:{ip}")
    preview_floats = [s for s in (1, 2)
                      if bool(getattr(app, "preview_enabled" if s == 1
                                      else "preview2_enabled"))]
    return tokens, preview_floats


def _pq_window_is_s2(app) -> bool:
    try:
        return "2" in (app.pq_window.title() or "")
    except Exception:
        return False


def close_tk_children(app) -> None:
    """Close auxiliary Tk windows (5.2 step 2); the main window persists."""
    from core.tray import close_child_windows
    close_child_windows(app)
    for _ip, win in list(app.wled.color_windows.items()):
        try:
            if win is not None and win.winfo_exists():
                win.destroy()
        except Exception:
            pass
    app.wled.color_windows.clear()
    try:
        gs = getattr(app, "global_settings_window", None)
        if gs is not None and gs.winfo_exists():
            gs.destroy()
        app.global_settings_window = None
    except Exception:
        pass
    app.pq_window = None


def enumerate_qt_open(app, bridge) -> tuple[list, list]:
    """(tokens, preview_float_streams): live QML floats + service flags.
    The Tk main window has no token (it persists, V32)."""
    tokens: list = []
    try:
        tokens = sorted(bridge.floatTokens())
    except Exception:
        pass
    for s in (1, 2):
        try:
            from facade.preview_service import PreviewService
            service = PreviewService.get(app)
            if service.windows(s) and f"preview_f{s}" not in tokens:
                tokens.append(f"preview_f{s}")
        except Exception:
            pass
    preview_floats = [int(t[-1]) for t in tokens if t.startswith("preview_f")]
    return tokens, preview_floats


# ---------------------------------------------------------- Qt restore
def pick_qt_page(tokens: list) -> str | None:
    for token in _PAGE_PRIORITY:
        if token in tokens:
            return _PAGE_OF_TOKEN[token]
    return None


def apply_qt_page_tokens(app, tokens: list) -> str | None:
    """Page + browser-tab state the Tk window list maps onto (F6.2)."""
    for token in tokens:
        tab = _TAB_OF_TOKEN.get(token)
        if tab:
            page, tab_id = tab
            ts = dict(app.state.get("shell.tab_state", {}) or {})
            ts[page] = tab_id
            app.state.set("shell.tab_state", ts)
    page = pick_qt_page(tokens)
    if page:
        app.state.set("shell.active_page", page)
    return page


def restore_in_qt(app, qt_backend, tokens: list, preview_floats: list) -> None:
    """Recreate the auxiliary window list on the LIVE engine (5.2 step 7;
    the engine and QML graph are never reloaded — V13/T3). Pages are lazy:
    the Shell re-dispatches float tokens until their host page has loaded."""
    page = apply_qt_page_tokens(app, list(tokens))
    bridge = qt_backend.bridge
    target = page or str(app.state.get("shell.active_page", "capture"))
    try:
        bridge.pageRequested.emit(target)
    except Exception as e:
        print(f"[SWITCH] page restore: {e}")
    float_tokens = [t for t in tokens
                    if t in FLOAT_TOKENS or t.startswith("color:")]
    float_tokens += [f"preview_f{s}" for s in preview_floats
                     if f"preview_f{s}" not in float_tokens]
    for token in float_tokens:
        try:
            bridge.floatTokenRequested.emit(str(token))
        except Exception as e:
            print(f"[SWITCH] restore float '{token}': {e}")


# ---------------------------------------------------------- Tk restore
def restore_in_tk(app, tokens: list) -> None:
    """Reopen the Tk auxiliaries that were open in Qt (S4: values were
    never lost — recreation reads them straight from the shared state)."""
    for token in tokens:
        if token.startswith("preview_f"):
            continue      # HighGUI re-creates itself from the live flags
        try:
            _reopen_tk_window(app, token)
        except Exception as e:
            print(f"[SWITCH] Tk restore '{token}' failed: {e}")


def _reopen_tk_window(app, token: str) -> None:
    from gui import windows
    if token == "gamma_f1":
        from image.custom_gamma_s1 import open_custom_gamma_menu_s1
        open_custom_gamma_menu_s1(app)
    elif token == "gamma_f2":
        from image.custom_gamma_s2 import open_custom_gamma_menu_s2
        open_custom_gamma_menu_s2(app)
    elif token == "pq_f1":
        from image.pq_curve_editor_s1 import open_pq_curve_s1
        open_pq_curve_s1(app)
    elif token == "pq_f2":
        from image.pq_curve_editor_s2 import open_pq_curve_s2
        open_pq_curve_s2(app)
    elif token == "calibration1":
        windows.open_global_calibration(app)
    elif token == "calibration2":
        windows.open_global_calibration2(app)
    elif token == "mapping":
        from mapping.maping import open_mapping_window
        open_mapping_window(app.root)
        app.mapping_window = getattr(app.root, "_mapping_window", None)
    elif token == "opt":
        windows.open_shader_optimizer(app)
    elif token == "settings":
        windows.open_global_settings(app)
    elif token == "led1":
        windows.open_led_settings(app, 1)
    elif token == "led2":
        windows.open_led_settings(app, 2)
    elif token == "thermal_f1":
        windows.open_temp_map(app, 1)
    elif token == "thermal_f2":
        windows.open_temp_map(app, 2)
    elif token.startswith("color:"):
        _reopen_wled_color(app, token.split(":", 1)[1])


def _reopen_wled_color(app, ip: str) -> None:
    dev = next((d for d in app.wled.devices if d.get("ip") == ip), None)
    if dev is not None:
        app.wled.open_wled_color_window(dev)


# ------------------------------------------------------------- Tk shell
def ensure_tk_gui(app) -> None:
    """Build the main Tk window on the live root if it was never built
    (Qt-first launch switching to Tk — V32: same Tcl interpreter, the
    variables/traces/mirror are already intact, only widgets are new)."""
    if getattr(app, "_tk_gui_built", False) or app.root is None:
        return
    try:
        app.build_gui()
    except Exception as e:
        print(f"[SWITCH] build_gui after Qt-only boot: {e}")
        raise
    _bind_tk_window_events(app, app.root)
    app._tk_gui_built = True


def _bind_window_events(app) -> None:
    """Bind close/minimize handlers on the (possibly late-built) Tk root."""
    root = getattr(app, "root", None)
    if root is not None and not getattr(app, "_win_events_bound", False):
        _bind_tk_window_events(app, root)
        app._win_events_bound = True


def _bind_tk_window_events(app, root) -> None:
    from core import app_lifecycle

    root.protocol("WM_DELETE_WINDOW",
                  lambda: app_lifecycle.on_closing(app, root))
    root.bind("<Unmap>", lambda e: app_lifecycle.on_minimize(app, root, e))
    root.bind("<Map>", lambda e: app_lifecycle.on_restore(app, root, e))


def reenter_tk(app, quiet: bool) -> None:
    """Show the Tk shell after a Qt phase and resume Tk-side flows: FPS
    ticker chain, worker after-gate (preview_host -> the deiconify itself
    only when the Tk phase actually put the root on screen). Idempotent
    via _tk_on_screen / _fps_chain_started so the very first bootstrap
    (done by main() before the loop) is not re-run."""
    ensure_tk_gui(app)
    app.ui_active = True
    app.preview_host = "tk"       # HighGUI sinks + after flows resume
    if not getattr(app, "_fps_chain_started", False):
        app._fps_chain_started = True
    # restart the metrics ticker under a fresh generation (stale queued
    # callbacks of the previous Tk phase drop out in main.update_gui_fps)
    if getattr(app, "running", True):
        app._fps_gen = int(getattr(app, "_fps_gen", 0)) + 1
        try:
            app.root.after(200, lambda g=app._fps_gen: app.update_gui_fps(g))
        except Exception:
            pass
    if not getattr(app, "_tk_on_screen", False):
        if not quiet:
            try:
                from gui.window_utils import set_window_dark_mode
                root = app.root
                root.deiconify()
                set_window_dark_mode(int(root.winfo_id()))
                root.lift()
                app._tk_on_screen = True
            except Exception as e:
                print(f"[SWITCH] Tk deiconify: {e}")
    if not quiet and app.has_tray_support and app.tray_manager is None:
        from core.tray import start_tray_icon
        try:
            start_tray_icon(app)
        except Exception as e:
            print(f"[ERROR] tray restart failed: {e}")


def _stop_tray(app) -> None:
    tm = app.tray_manager
    if tm is not None:
        # Hide the pystray icon FIRST: without this its thread can linger
        # (daemon) and the click-dead icon sits next to the Qt tray icon.
        try:
            tm.visible = False
        except Exception:
            pass
        try:
            tm.stop()
        except Exception:
            pass
        th = getattr(app, "_tray_thread", None)
        if th is not None and th.is_alive():
            try:
                th.join(2.0)
            except Exception:
                pass
        app.tray_manager = None


# ------------------------------------------------------------ Tk overlay
def show_tk_switching(app) -> None:
    """F6.4 overlay of the OUTGOING Tk toolkit (the Qt Settings page owns
    its surface). Topmost, centered over the main window, English-only."""
    try:
        root = getattr(app, "root", None)
        if not attr_alive(root):
            return
        from gui.window_utils import apply_dark_mode_to_tk_window
        ov = getattr(app, "_switch_overlay", None)
        if ov is not None and not attr_alive(ov):
            ov = None
        if ov is None:
            import tkinter as tk
            ov = tk.Toplevel(root)
            ov.configure(bg="#1a1b26")
            ov.attributes("-topmost", True)
            ov.overrideredirect(True)
            tk.Label(ov, text="Switching interface...",
                     font=("Segoe UI", 13, "bold"), bg="#1a1b26",
                     fg="#c0caf5").pack(padx=28, pady=16)
        try:
            ov.update_idletasks()
            x = root.winfo_rootx() + root.winfo_width() // 2 \
                - ov.winfo_reqwidth() // 2
            y = root.winfo_rooty() + root.winfo_height() // 2 \
                - ov.winfo_reqheight() // 2
            ov.geometry(f"+{max(0, x)}+{max(0, y)}")
        except Exception:
            pass
        apply_dark_mode_to_tk_window(ov)
        ov.update()
        app._switch_overlay = ov
    except Exception as e:
        print(f"[SWITCH] Tk overlay: {e}")


def kill_tk_switching(app) -> None:
    ov = getattr(app, "_switch_overlay", None)
    app._switch_overlay = None
    try:
        if ov is not None and ov.winfo_exists():
            ov.destroy()
    except Exception:
        pass


# ---------------------------------------------------------- teardowns
def _teardown_tk(app, facade, deadline: float) -> tuple[list, list]:
    """5.2 steps 2-5 (Tk side): children -> bus freeze -> stop after
    pumps -> wait the F6.4 floor (overlay stays visible) -> withdraw the
    root (NOT destroyed, V32)."""
    tokens, floats = enumerate_tk_open(app)
    close_tk_children(app)
    facade.bus.freeze()
    tkb = getattr(facade, "backend", None)
    if tkb is not None:
        tkb.ui_active = False         # drain chain stops after the tick
    app.ui_active = False
    app._tk_on_screen = False   # shown again by reenter_tk on the next Tk phase
    _wait_with_pump(app, deadline, "tkinter")
    _stop_tray(app)
    try:
        if attr_alive(app.root):
            app.root.withdraw()
    except Exception as e:
        print(f"[SWITCH] Tk withdraw: {e}")
    return tokens, floats


def _teardown_qt(app, facade, qt_backend, deadline: float) -> tuple[list, list]:
    """Qt -> Tk: enumerate open floats, hide them silently (flags must
    survive, S4/PS3), freeze the bus, hold the F6.4 floor, park the shell.
    The engine and QML graph are NEVER destroyed (V13/T3)."""
    tokens, floats = ([], [])
    bridge = getattr(qt_backend, "bridge", None)
    if bridge is not None:
        tokens, floats = enumerate_qt_open(app, bridge)
        try:
            bridge.suspendFloats.emit()
        except Exception as e:
            print(f"[SWITCH] suspendFloats: {e}")
    facade.bus.freeze()
    _wait_with_pump(app, deadline, "pyside6", qt_backend)
    try:
        qt_backend.suspend()
    except Exception as e:
        print(f"[SWITCH] Qt suspend: {e}")
    app.preview_host = "tk"
    return tokens, floats


# -------------------------------------------------------------- backends
def _ensure_qt_backend(app, facade, qt_backend):
    if getattr(app, "_force_qt_fail", False):
        raise RuntimeError("forced Qt boot failure (F6.5 rollback drill)")
    if qt_backend is None:
        from backends.qt.backend import QtBackend
        qt_backend = QtBackend(app, bus=facade.bus, state=app.state)
        print("[SWITCH] QtBackend created (engine boots on first call only)")
    return qt_backend


def _persist_framework(app, framework: str) -> None:
    switcher = getattr(app, "ui_switcher", None)
    if switcher is not None:
        switcher._persist_choice(framework)


# ------------------------------------------------------------- pollers
def _start_pollers(app, active: str, qt_backend) -> None:
    """Poll hotswap requests every POLL_MS on the active toolkit's loop.
    Tk: generation-guarded ``after`` chain (each re-entry leaves exactly
    one live chain; stale callbacks drop out, the chain dies quietly when
    the toolkit is parked). Qt: one persistent QTimer for the process."""
    if getattr(app, "_swap_request_q", None) is None:
        return

    def take_and_quit() -> None:
        q = getattr(app, "_swap_request_q", None)
        if q is None or q.empty():
            return
        state = getattr(app, "ui_backend_framework", "")
        # paint the outgoing overlay when the request came from a foreign
        # thread (tray, driver) — begin_switch skipped it there. Gated by
        # the same rules as begin_switch (no floor / quiet -> no real
        # window in headless runs).
        if MIN_SWAP_MS > 0 and not getattr(app, "_swap_quiet", False) \
                and state == "tkinter":
            show_tk_switching(app)
        try:
            if state == "tkinter" and attr_alive(app.root):
                app.root.quit()
            elif state == "pyside6" and qt_backend is not None \
                    and qt_backend._qapp is not None:
                qt_backend._qapp.quit()
        except Exception:
            pass

    if active == "tkinter":
        gen = int(getattr(app, "_tk_poll_gen", 0)) + 1
        app._tk_poll_gen = gen

        def _tk_poll():
            if getattr(app, "_tk_poll_gen", 0) != gen:
                return
            if getattr(app, "ui_backend_framework", "") != "tkinter":
                return
            take_and_quit()
            try:
                app.root.after(POLL_MS, _tk_poll)
            except Exception:
                pass
        try:
            app.root.after(POLL_MS, _tk_poll)
        except Exception:
            pass
    elif getattr(app, "_qt_swap_poll", None) is None:
        from PySide6.QtCore import QTimer
        timer = QTimer()
        timer.setInterval(POLL_MS)

        def _qt_poll():
            if getattr(app, "ui_backend_framework", "") != "pyside6":
                return
            take_and_quit()
        timer.timeout.connect(_qt_poll)
        timer.start()
        app._qt_swap_poll = timer


# ------------------------------------------------------------ main loop
def run_framework_loop(app, facade, chosen: str, quiet: bool = False,
                       qt_backend=None) -> int:
    """The 5.4 loop-switcher: boot ``chosen``, run its loop, hot-swap on
    requests (Tk <-> Qt, state 1:1 via the shared model, workers never
    stopped), return after the final teardown. The Qt engine is created
    at most ONCE per process (T3) and never destroyed."""
    from backends.tk_backend import TkBackend

    tkb = getattr(app, "tk_backend", None) or TkBackend(app, bus=facade.bus)
    if getattr(app, "_swap_request_q", None) is None:
        app._swap_request_q = Queue()
    app._swap_quiet = bool(quiet)
    app._gui_thread_ident = threading.get_ident()
    tokens: list = []
    floats: list = []
    first = True

    while True:
        active = chosen

        if chosen == "pyside6":
            try:
                qt_backend = _ensure_qt_backend(app, facade, qt_backend)
                # V26: gate the Tk-after paths BEFORE any worker starts,
                # then boot (ensure_qt) and only then release the pumps.
                app.preview_host = "qt"
                app.start_threads()           # idempotent (process-level)
                facade.backend = qt_backend
                qt_backend.boot()
                active = "pyside6"
                app.ui_backend_framework = "pyside6"
                app.state.set("shell.ui_framework", "pyside6")
                kill_tk_switching(app)
                hook = getattr(app, "_after_qt_boot", None)
                if hook is not None:
                    app._after_qt_boot = None
                    try:
                        hook(qt_backend)
                    except Exception as e:
                        print(f"[SWITCH] _after_qt_boot: {e}")
                if not first:
                    restore_in_qt(app, qt_backend, list(tokens),
                                  list(floats))
            except Exception as e:
                # S6/F6.5 auto-rollback: the Tk toolkit was parked, never
                # destroyed — re-entering it restores the GUI at once.
                print(f"[SWITCH] Qt boot failed ({e}) — auto-rollback to Tk")
                app._rollback_hits = int(getattr(app, "_rollback_hits", 0)) + 1
                active = chosen = "tkinter"
                _persist_framework(app, "tkinter")

        if active == "tkinter":
            facade.backend = tkb
            tkb.boot()
            ensure_tk_gui(app)
            _bind_window_events(app)
            active = "tkinter"
            app.ui_backend_framework = "tkinter"
            reenter_tk(app, quiet)
            if not getattr(app, "_threads_scheduled", False):
                app._threads_scheduled = True
                app.root.after(500, app.start_threads)   # Tk-init parity
            kill_tk_switching(app)
            if not first:
                restore_in_tk(app, list(tokens))

        _start_pollers(app, active, qt_backend)
        try:     # 5.2 step 8: un-freeze the bus; buffered events flush now
            facade.bus.resume()
        except Exception as e:
            print(f"[SWITCH] bus.resume: {e}")
        first = False
        try:
            if active == "tkinter":
                tkb.run_loop()
            else:
                qt_backend.run_loop()
        except Exception as e:
            print(f"[SWITCH] {active} loop crashed: {e}")

        # -- next choice: drain ALL pending (switcher attr + queue, last wins).
        # The F6.4 floor deadline is clamped NOW (at loop exit), so a long
        # working phase cannot make it stale: hold only the REMAINING time.
        deadline = max(float(getattr(app, "_swap_deadline", 0.0)), _now_ms())
        nxt = _consume_request(app)
        exiting = nxt == "__exit__" or not bool(getattr(app, "running", True))

        # -- park the outgoing toolkit (tokens snapshot BEFORE hiding)
        if exiting:
            tokens, floats = [], []
        elif active == "pyside6":
            tokens, floats = _teardown_qt(app, facade, qt_backend, deadline)
        else:
            tokens, floats = _teardown_tk(app, facade, deadline)
        app._swap_complete = int(getattr(app, "_swap_complete", 0)) + 1

        if exiting or nxt not in ("tkinter", "pyside6"):
            break
        chosen = nxt
        _persist_framework(app, nxt)
    return 0
