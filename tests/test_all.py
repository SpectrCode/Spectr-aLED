"""Spectr aLED monolithic test suite — all tests merged into a single file.

Contains, in original order:
  F0 fixtures/guards (events, ui_state), Phase 0 guard, Phase 1 (design
  system), Phase 2 shell, Phase 3, Phase 4, Phase 5, layout standard and
  the hot-swap stability skeleton.

GUI tests boot the real app hidden (no mainloop, no threads); Qt fixtures
use QT_QPA_PLATFORM=offscreen (roadmap V4/V11 limit theme/font tests to the
windows platform).

IMPORTANT: tests must never write into Tk variables that have DLL-side GUI
traces (aspect1/aspect2/input_target*/custom-gamma panel vars): those traces
call the capture DLL synchronously and, with several booted apps per pytest
process, crash the process (access violation) exactly like the V13 class of
bugs. Write-through verification uses untraced variables only.
"""
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = os.path.join(ROOT, "script")
if SCRIPT not in sys.path:
    sys.path.insert(0, SCRIPT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

QML = ROOT / "script" / "backends" / "qt" / "qml"
PAGES = QML / "pages"

# Tk variables verified as untraced (read by the pipeline, no write command)
SAFE_TK_KEY = "clip_nits"

# ---------------------------------------------------------------------------
# fixtures (formerly tests/conftest.py)
# ---------------------------------------------------------------------------
@pytest.fixture()
def bus():
    from state.events import EventBus

    return EventBus()


@pytest.fixture()
def tk_root():
    import tkinter as tk

    root = tk.Tk()
    root.withdraw()
    yield root
    try:
        root.destroy()
    except Exception:
        pass


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def run_in_subprocess(source, timeout=120):
    """Run Python source in a fresh interpreter and return (rc, out, err).

    Tk roots are process-greedy: repeated tk.Tk()/destroy() cycles in one
    pytest process destabilize Tcl, so root-churn tests run isolated.
    """
    import subprocess

    p = subprocess.run(
        [sys.executable, "-c", source],
        capture_output=True, text=True, timeout=timeout,
    )
    return p.returncode, p.stdout or "", p.stderr or ""


@pytest.fixture(scope="session")
def booted_app():
    """Real GPUCaptureApp under Tk, window hidden, threads NOT started.

    Session-scoped on purpose: repeated tk.Tk()/destroy() in one process
    destabilizes Tcl ("invalid command name tcl_findLibrary") and the
    DLL-side traces; one shared app keeps the suite green. Tests must not
    leave mutated values behind (restore what they change).
    """
    import tkinter as tk

    from main import GPUCaptureApp

    root = tk.Tk()
    root.withdraw()
    app = GPUCaptureApp(root)
    root.update()
    from facade.ui_facade import attach_phase0_layer

    attach_phase0_layer(app)
    yield app
    app.running = False
    try:
        root.destroy()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# shared helpers (former test_phase3 / test_phase4)
# ---------------------------------------------------------------------------
class _V:
    def __init__(self, v):
        self._v = v

    def get(self):
        return self._v

    def set(self, v):
        self._v = v


class FakeApp:
    """Minimal app surface for QtBridge value paths (no Tk, no DLL)."""

    def __init__(self):
        import copy

        from core.settings import DEFAULT_CALIBRATION, default_led_settings
        self.global_calibration = copy.deepcopy(DEFAULT_CALIBRATION)
        self.global_calibration2 = copy.deepcopy(DEFAULT_CALIBRATION)
        self.led_settings_s1 = default_led_settings()
        self.led_settings_s2 = default_led_settings()
        self.active_stream = _V(1)
        self.stream1_enabled = False
        self.stream2_enabled = False
        self.monitors = []
        self.monitor_list = []
        self.bridge = None            # _push_to_dll no-ops without it
        self.WLED_DEVICES = []
        self.wled_dev_power = {}

    def _led_settings(self, stream):
        return getattr(self, f"led_settings_s{stream}")


def _bridge():
    from backends.qt.bridge import QtBridge
    from state.events import EventBus
    from state.ui_state import UiStateModel

    app = FakeApp()
    state = UiStateModel()
    return QtBridge(app, EventBus(), state, None, None), app, state


def _arr(val, n=64):
    return np.array([val] * n, dtype=np.float32)


class CurveApp:
    """App surface for the curve bridge slots (no Tk, no DLL)."""

    GAMMA_DEFAULT = np.linspace(0, 255, 64, dtype=np.float32)
    PQ_DEFAULT = np.linspace(0, 1, 64, dtype=np.float32)

    def __init__(self):
        self.pq_points = 64
        self.pq_nits = np.arange(64, dtype=np.float32)
        self.pq_values = self.PQ_DEFAULT.copy()
        self.pq_values_r = self.PQ_DEFAULT.copy()
        self.pq_values_g = self.PQ_DEFAULT.copy()
        self.pq_values_b = self.PQ_DEFAULT.copy()
        for s in ("1", "2"):
            for ch in ("r", "g", "b"):
                setattr(self, f"custom_gamma_sdr_{ch}{s}",
                        self.GAMMA_DEFAULT.copy())
                setattr(self, f"pq_values_{ch}{s}",
                        self.PQ_DEFAULT.copy())
            setattr(self, f"custom_gamma_mono{s}", self.GAMMA_DEFAULT.copy())
            setattr(self, f"pq_values_mono{s}", self.PQ_DEFAULT.copy())
            setattr(self, f"custom_gamma_rgb_mode{s}", _V("rgb"))
            setattr(self, f"pq_rgb_mode{s}", _V("rgb"))
            setattr(self, f"saved_curve_strength{s}", _V(2.0))
            setattr(self, f"saved_curve_strength_mono{s}", _V(2.0))
            setattr(self, f"saved_bias{s}", _V(0.025))
            setattr(self, f"saved_bias_mono{s}", _V(0.025))
            setattr(self, f"saved_custom_gamma_enabled{s}", _V(True))
            setattr(self, f"saved_custom_gamma_enabled_mono{s}", _V(True))
            setattr(self, f"saved_custom_gamma_sdr_r{s}",
                    self.GAMMA_DEFAULT.copy())
            setattr(self, f"saved_custom_gamma_sdr_g{s}",
                    self.GAMMA_DEFAULT.copy())
            setattr(self, f"saved_custom_gamma_sdr_b{s}",
                    self.GAMMA_DEFAULT.copy())
            setattr(self, f"saved_custom_gamma_mono{s}",
                    self.GAMMA_DEFAULT.copy())
            setattr(self, f"pq_curve_strength{s}", _V(3.0))
            setattr(self, f"pq_curve_strength_mono{s}", _V(3.0))
            setattr(self, f"pq_curve_bias{s}", _V(0.0))
            setattr(self, f"pq_curve_bias_mono{s}", _V(0.0))

    # PQ regen goes through the app facade (same names main.py exposes)
    def generate_pq_exponential(self, strength=3.0, points=None):
        from image.image_processor import generate_pq_exponential
        return generate_pq_exponential(
            strength=strength,
            points=self.pq_points if points is None else points)

    def apply_shadow_bias_to_curve(self, y, bias):
        from image.image_processor import apply_shadow_bias_to_curve
        return apply_shadow_bias_to_curve(y, bias)


def _curve_bridge():
    from backends.qt.bridge import QtBridge
    from state.events import EventBus
    from state.ui_state import UiStateModel

    app = CurveApp()
    state = UiStateModel()
    b = QtBridge(app, None, state, None, None)
    b.bus = EventBus()
    return b, app, state


# ===========================================================================
# F0.2: EventBus semantics — publish/drain/freeze/subscribe
# ===========================================================================
def test_publish_drain(bus):
    got = []
    bus.subscribe("fps.update", lambda t, p: got.append((t, p)))
    bus.publish("fps.update", {"capture": 59.7})
    assert bus.pending_count() == 1
    bus.drain()
    assert got == [("fps.update", {"capture": 59.7})]
    assert bus.pending_count() == 0


def test_multiple_subscribers_and_unsubscribe(bus):
    a, b = [], []
    unsub = bus.subscribe("status.msg", lambda t, p: a.append(p))
    bus.subscribe("status.msg", lambda t, p: b.append(p))
    bus.publish("status.msg", "hello")
    bus.drain()
    assert a == ["hello"] and b == ["hello"]
    unsub()
    bus.publish("status.msg", "second")
    bus.drain()
    assert a == ["hello"] and b == ["hello", "second"]


def test_freeze_resume(bus):
    bus.freeze()
    for i in range(5):
        bus.publish("power.update", i)
    assert bus.pending_count() == 0  # buffered while frozen
    assert bus.resume() == 5
    assert bus.pending_count() == 5
    got = []
    bus.subscribe("power.update", lambda t, p: got.append(p))
    bus.drain(max_events=10)
    assert got == [0, 1, 2, 3, 4]


def test_subscriber_exception_isolated(bus):
    def boom(t, p):
        raise ValueError("bad subscriber")

    good = []
    bus.subscribe("status.msg", boom)
    bus.subscribe("status.msg", lambda t, p: good.append(p))
    bus.publish("status.msg", 1)
    assert bus.drain() == 1  # good one delivered despite the bad one
    assert good == [1]


def test_publish_from_worker_thread(bus):
    bus.subscribe("preview.frame.s1", lambda t, p: None)

    def worker():
        for i in range(100):
            bus.publish("preview.frame.s1", i)

    t = threading.Thread(target=worker)
    t.start()
    t.join()
    assert bus.pending_count() == 100


# ===========================================================================
# F0.5: UiStateModel snapshot roundtrip parity over all reachable Tk vars
# ===========================================================================
def _ui_state_source(extra):
    script = os.path.join(ROOT, "script")
    return f"import sys, os\nsys.path.insert(0, r{script!r})\n" + extra


def test_bind_covers_all_app_tk_vars(booted_app):
    import tkinter as tk

    from state.ui_state import UiStateModel

    model = UiStateModel(booted_app)
    n = model.bind_app(booted_app)
    direct = sum(1 for v in vars(booted_app).values() if isinstance(v, tk.Variable))
    in_dicts = sum(
        1
        for v in vars(booted_app).values() if isinstance(v, dict)
        for x in v.values() if isinstance(x, tk.Variable)
    )
    assert n == direct + in_dicts >= 100


def test_typed_roundtrip_pure():
    """Typed roundtrip (fake app, all 4 Var types) across root destroy/rebuild."""
    rc, out, err = run_in_subprocess(_ui_state_source(r'''
import tkinter as tk
from state.ui_state import UiStateModel

class FakeApp: pass

root = tk.Tk(); root.withdraw()
app = FakeApp()
app.ivar = tk.IntVar(master=root, value=7)
app.dvar = tk.DoubleVar(master=root, value=1.25)
app.svar = tk.StringVar(master=root, value="pq")
app.bvar = tk.BooleanVar(master=root, value=True)
app.group = {"a": tk.IntVar(master=root, value=1),
             "b": tk.DoubleVar(master=root, value=0.5)}

model = UiStateModel()
snap1 = model.snapshot_from_app(app)
assert snap1["ivar"] == 7
model.set("ivar", 13)
model.set("group.b", 2.5)
snap2 = model.snapshot()
root.destroy()

root2 = tk.Tk(); root2.withdraw()
app2 = FakeApp()
app2.ivar = tk.IntVar(master=root2, value=0)
app2.dvar = tk.DoubleVar(master=root2, value=0.1)
app2.svar = tk.StringVar(master=root2, value="std")
app2.bvar = tk.BooleanVar(master=root2, value=False)
app2.group = {"a": tk.IntVar(master=root2, value=0),
              "b": tk.DoubleVar(master=root2, value=0.0)}

model2 = UiStateModel()
n = model2.bind_app(app2)
assert n == 6, n
model2.apply_to_app(app2, snap2)
assert app2.ivar.get() == 13
assert app2.group["b"].get() == 2.5
assert app2.dvar.get() == 1.25
assert app2.svar.get() == "pq"
assert app2.bvar.get() is True
root2.destroy()
print("OK")
'''))
    assert rc == 0 and "OK" in out, f"rc={rc}\n{out}\n{err}"


def test_snapshot_mirror_identity(booted_app):
    """Mirror identity on the real app: model.get == var.get for every key,
    successive snapshots stable (no drift) when nothing mutates.

    We deliberately do NOT push snapshots back into the LIVE app: its Tk
    variables have write-traces that call the capture DLL synchronously, and
    cross-app DLL churn in one pytest process is the V13-class access-
    violation hazard. Typed apply-back lives in test_typed_roundtrip_pure
    (fake app, no DLL).
    """
    from state.ui_state import UiStateModel

    model = UiStateModel(booted_app)
    model.bind_app(booted_app)
    snap1 = model.snapshot()
    tk_keys = [k for k in snap1 if not k.startswith("shell.")]
    assert len(tk_keys) >= 100

    mismatches = {k: (model.get(k), v.get())
                  for k, v in model._tk_refs.items() if model.get(k) != v.get()}
    assert mismatches == {}

    booted_app.root.update()
    snap2 = model.snapshot()
    drift = {k: (snap1[k], snap2[k]) for k in tk_keys if snap1[k] != snap2[k]}
    assert drift == {}


def test_worker_reads_are_thread_safe_after_destroy():
    """After root.destroy() the mirror keeps serving values (worker safety)."""
    rc, out, err = run_in_subprocess(_ui_state_source(r'''
import threading, time
import tkinter as tk
from state.ui_state import UiStateModel

root = tk.Tk(); root.withdraw()
var = tk.IntVar(master=root, value=42)

class FakeApp: pass
app = FakeApp(); app.mystery = var

model = UiStateModel()
model.bind_app(app)
assert model.get("mystery") == 42

results, stop = [], threading.Event()

def worker():
    while not stop.is_set():
        try:
            results.append(model.get("mystery"))
        except Exception as e:
            results.append(e)
        time.sleep(0.001)

t = threading.Thread(target=worker, daemon=True)
t.start()
root.destroy()
time.sleep(0.05)
stop.set(); t.join(timeout=2)
assert results and all(isinstance(r, int) and r == 42 for r in results), results[:5]
print("OK")
'''))
    assert rc == 0 and "OK" in out, f"rc={rc}\n{out}\n{err}"


def test_get_var_mirror_parity(booted_app):
    """F0.3: model.get_var serves bound vars from the mirror; unknown vars
    fall back to legacy tk_get semantics."""
    import tkinter as tk

    model = booted_app.state
    assert model.get_var(booted_app.monitor_index, 0) == booted_app.monitor_index.get()
    other = tk.BooleanVar(master=booted_app.root, value=True)
    assert model.get_var(other, fallback=False) is True


def test_tkget_facade_uses_mirror(booted_app):
    """main.GPUCaptureApp._tkget is the legacy entry used by all workers —
    it must agree with the mirror for bound variables."""
    assert booted_app._tkget(booted_app.monitor_index, 0, retries=100) == \
        booted_app.state.get("monitor_index")


def test_gamma_mode_label_mapping():
    from state.ui_state import UiStateModel

    assert UiStateModel.gamma_mode_label("rgb") == "Mono"
    assert UiStateModel.gamma_mode_label("separate") == "RGB"
    assert UiStateModel.label_to_gamma_mode("Mono") == "rgb"
    assert UiStateModel.label_to_gamma_mode("RGB") == "separate"


# ===========================================================================
# Phase 0 guard: mainloop skeleton, facade delegation, switcher semantics
# ===========================================================================
def test_facade_get_set_write_through(booted_app):
    booted_app.facade.set(SAFE_TK_KEY, 2000)
    assert booted_app.clip_nits.get() == 2000
    assert booted_app.facade.get(SAFE_TK_KEY) == 2000
    booted_app.facade.set(SAFE_TK_KEY, 1000)


def test_shell_state_roundtrip(booted_app):
    booted_app.facade.set("shell.dock_visible", True)
    booted_app.facade.set("shell.dock_stream", 2)
    assert booted_app.state.get("shell.dock_visible") is True
    snap = booted_app.facade.snapshot()
    assert snap["shell.dock_visible"] is True and snap["shell.dock_stream"] == 2


def test_tk_write_updates_mirror_without_polling(booted_app):
    # direct Tk-side mutation must reach the model mirror via write-trace
    booted_app.clip_nits.set(1234)
    assert booted_app.state.get(SAFE_TK_KEY) == 1234
    booted_app.clip_nits.set(1000)


def test_switcher_accepts_pyside6_once_available(booted_app):
    # Phase 2: backends/qt/backend.py exists, so backend_available("pyside6")
    # flipped from the Phase-0 stub refusal to acceptance (switch.request is
    # honored by main()'s while-loop; the full safe sequence is Phase 6).
    from facade.switcher import UiSwitcher, backend_available

    assert backend_available("pyside6") is True
    prev = getattr(booted_app, "ui_backend_framework", "tkinter")
    sw = UiSwitcher(booted_app)
    assert sw.request("pyside6") is True
    assert booted_app.ui_framework == "pyside6"
    assert sw.take_request() == "pyside6"
    booted_app.ui_framework = "tkinter"
    booted_app.ui_backend_framework = prev


def test_switcher_tk_to_tk_request_exits_loop():
    script_dir = os.path.normpath(os.path.join(os.path.dirname(
        os.path.abspath(__file__)), os.pardir, "script"))
    src = f"""
import sys
sys.path.insert(0, r"{script_dir}")
import tkinter as tk
from facade.switcher import UiSwitcher

root = tk.Tk(); root.withdraw()

class FakeApp:
    ui_framework = "tkinter"
    ui_backend_framework = "tkinter"

app = FakeApp(); app.root = root
sw = UiSwitcher(app)
assert sw.request("tkinter") is True
assert getattr(app, "_switch_request", None) is None
root.destroy()
print("OK")
"""
    rc, out, err = run_in_subprocess(src)
    assert rc == 0 and "OK" in out, err


def test_tk_backend_pump_delivers_events(booted_app):
    from backends.tk_backend import TkBackend

    backend = TkBackend(booted_app, bus=booted_app.bus, pump_ms=10)
    got = []
    booted_app.facade.bus.subscribe("status.msg", lambda t, p: got.append(p))
    backend.boot()
    backend.push_event("status.msg", "tick-1")
    for _ in range(100):
        booted_app.root.update()
        if got:
            break
        time.sleep(0.01)
    backend.ui_active = False
    assert got == ["tick-1"]


# ===========================================================================
# Phase 1 guards: theme generator, generated QSS, icon set, QSS template sync
# ===========================================================================
def _run_gen(*args):
    import subprocess

    return subprocess.run(
        [sys.executable, *args], capture_output=True, text=True, cwd=ROOT
    )


def test_gen_theme_check_green():
    p = _run_gen("tools/gen_theme.py", "--check")
    assert p.returncode == 0, p.stdout + p.stderr


def test_gen_icons_check_green():
    p = _run_gen("tools/gen_icons.py", "--check")
    assert p.returncode == 0, p.stdout + p.stderr


def test_gen_textures_check_green():
    p = _run_gen("tools/gen_textures.py", "--check")
    assert p.returncode == 0, p.stdout + p.stderr


def test_gen_logo_check_green():
    p = _run_gen("tools/gen_logo.py", "--check")
    assert p.returncode == 0, p.stdout + p.stderr


# ---- D0 tokens v2 (ROADMAP_VISUAL.md) ------------------------------------
def test_theme_tokens_v2_sections():
    cfg = json.loads((ROOT / "script" / "resources" / "theme.json").read_text(encoding="utf-8"))
    for sec in ("gradient", "sectionAccent", "type", "elevation", "focus", "backdrop"):
        assert sec in cfg, sec
    color_keys = set(cfg["color"])
    for name in ("hero", "accentFade", "rail", "track", "scrim"):
        stops = cfg["gradient"][name]
        assert stops and stops[0]["pos"] == 0.0 and stops[-1]["pos"] == 1.0, name
        for s in stops:
            # D7: stops reference token names so preset overrides resolve
            # through Theme._col; a literal 6/8-digit hex is also accepted.
            if "t" in s:
                assert s["t"] in color_keys, (name, s)
            else:
                assert re.fullmatch(r"#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?",
                                    s["color"]), (name, s)
    # every rail page has a section accent
    for pid in ("capture", "sdr", "hdr", "gamma", "hdrpq", "calibration",
                "mapping", "wled", "power", "settings", "info"):
        assert pid in cfg["sectionAccent"], pid
    # elevation recipe fields
    for lv in ("1", "2", "3"):
        assert {"y", "blur", "alpha"} <= set(cfg["elevation"][lv]), lv
    assert {"color", "width"} == set(cfg["focus"])
    assert len(cfg["backdrop"]["meshDark"]) == 3
    assert len(cfg["backdrop"]["meshLight"]) == 3


def test_theme_qml_v2_props_exist():
    qml = (QML / "Spectr" / "Theme.qml").read_text(encoding="utf-8")
    for prop in ("gradHero", "gradAccentFade", "gradRail", "gradTrack", "gradScrim",
                 "sectionAccents", "sectionAccent(", "sizeHero", "sizeH1",
                 "elY2", "elBlur2", "elAlpha2", "glowBlur", "focusColor",
                 "focusWidth", "meshDark", "meshLight", "grainAlphaDark"):
        assert prop in qml, prop
    # no duplicate property declarations (would break QML compile)
    names = re.findall(r"readonly property \w+ (\w+):", qml)
    dupes = sorted({n for n in names if names.count(n) > 1})
    assert dupes == [], dupes


# ---- D1 assets -------------------------------------------------------------
def test_d1_icon_set_complete():
    names = {p.stem for p in (QML / "icons").glob("*.svg")}
    required = {"minimize", "maximize", "restore", "chevron-down", "chevron-up",
                "search", "filter", "trash", "pencil", "lock", "unlock", "bell",
                "moon", "warning-triangle", "check-circle", "x-circle", "network",
                "led-strip", "layers", "pin", "timer", "percent", "keyboard",
                "book", "history", "drag-handle", "sort-asc", "arrow-up-right"}
    missing = sorted(required - names)
    assert missing == [], missing


def test_d1_illus_and_hero_present():
    illus = QML / "icons" / "illus"
    for name in ("empty", "scan", "no-signal", "heat"):
        p = illus / f"{name}.svg"
        assert p.exists(), name
        assert 'viewBox="0 0 96 64"' in p.read_text(encoding="utf-8")
    hero = QML / "art" / "hero-art.svg"
    assert hero.exists()
    assert "viewBox" in hero.read_text(encoding="utf-8")


def test_d1_textures_generated():
    tex = ROOT / "script" / "resources" / "textures"
    for name in ("grain-dark.png", "grain-light.png", "mesh-dark.png",
                 "mesh-light.png"):
        p = tex / name
        assert p.exists() and p.stat().st_size > 100, name
    app = ROOT / "script" / "resources" / "icons" / "app"
    for name in ("tray-16.png", "tray-32.png", "spectr-tray.ico"):
        p = app / name
        assert p.exists() and p.stat().st_size > 100, name


def test_empty_state_component_registered():
    qmldir = (QML / "Spectr" / "qmldir").read_text(encoding="utf-8")
    assert "EmptyState 1.0 widgets/EmptyState.qml" in qmldir
    src = (QML / "Spectr" / "widgets" / "EmptyState.qml").read_text(encoding="utf-8")
    for prop in ("illus", "title", "hint", "actionText", "actionTriggered"):
        assert prop in src, prop


def test_theme_tokens_complete():
    cfg = json.loads((ROOT / "script" / "resources" / "theme.json").read_text(encoding="utf-8"))
    for color in ("bg", "bg-elevated", "bg-hover", "border", "text-main", "text-dim",
                  "accent", "accent-hover", "success", "warning", "error", "shadow"):
        pair = cfg["color"][color]
        assert set(pair) == {"dark", "light"}
        for v in pair.values():
            assert re.fullmatch(r"#[0-9a-fA-F]{6}|#[0-9a-fA-F]{8}", v), (color, v)


def test_generated_theme_qml_binds_scheme():
    qml = (QML / "Spectr" / "Theme.qml").read_text(encoding="utf-8")
    assert "pragma Singleton" in qml
    assert "Application.styleHints.colorScheme" in qml
    for prop in ("accent", "textMain", "bgElevated", "error", "durBase", "navRailExpanded"):
        assert prop in qml, prop


def test_qss_generated_no_leftover_tokens():
    for name in ("theme-dark.qss", "theme-light.qss"):
        qss = (ROOT / "script" / "backends" / "qt" / "qss" / name).read_text(encoding="utf-8")
        assert not re.search(r"@[a-z-]+@", qss), f"unresolved @token@ in {name}"


def test_icon_count_and_stroke():
    icons = list((QML / "icons").glob("*.svg"))
    assert len(icons) >= 40
    bad = [p.name for p in icons if 'stroke-width="1.8"' not in p.read_text(encoding="utf-8")]
    assert bad == []


def test_no_emoji_in_qml_and_showcase(capsys=None):
    """Roadmap C4/C7: no emoji, no cyrillic in UI sources (Qt side is English-only)."""
    emoji = re.compile(
        "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\u2B00-\u2BFF\uFE0F\u2705\u2714\u2718\u25CF\u25CB]"
    )
    cyrillic = re.compile("[\u0400-\u04FF]")
    roots = [ROOT / "script" / "backends" / "qt"]
    offenders_e, offenders_c = [], []
    for r in roots:
        for p in sorted(r.rglob("*")):
            if p.suffix not in (".qml", ".qss") or not p.is_file():
                continue
            text = p.read_text(encoding="utf-8")
            if emoji.search(text):
                offenders_e.append(p.name)
            if cyrillic.search(text):
                offenders_c.append(p.name)
    assert offenders_e == [], offenders_e
    assert offenders_c == [], offenders_c


def test_showcase_selftest_green():
    import subprocess

    p = subprocess.run(
        [sys.executable, "script/backends/qt/showcase.py", "--selftest"],
        capture_output=True, text=True, cwd=ROOT, timeout=120,
    )
    assert p.returncode == 0, p.stdout + p.stderr
    assert "showcase load=" in p.stdout


_WIDGET_PROBE = r"""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtCore import QUrl, QDeadlineTimer
app = QGuiApplication([])
eng = QQmlApplicationEngine()
qml_dir = os.path.join("script", "backends", "qt", "qml")
eng.addImportPath(qml_dir)
probes = []
eng.warnings.connect(lambda errs: probes.extend(e.toString() for e in errs))
eng.load(QUrl.fromLocalFile(sys.argv[1]))
if not eng.rootObjects():
    print("LOAD FAILED: " + "; ".join(probes)); sys.exit(2)
root = eng.rootObjects()[0]
dl = QDeadlineTimer(600)
while not dl.hasExpired():
    app.processEvents()
if not root.property("widgetsOk"):
    print("WIDGETS NOT INSTANTIATED: " + "; ".join(probes)); sys.exit(3)
print("OK widgets")
sys.exit(0)
"""

_WIDGET_QML = """\
import QtQuick
import QtQuick.Window
import Spectr

Window {
    id: win
    width: 400
    height: 300
    visible: true
    color: Theme.bg
    property bool widgetsOk: false

    Column {
        anchors.centerIn: parent
        spacing: 8
        AppSlider { value: 0.5 }
        AppToggle { label: "T"; checked: true }
        AppSegmented { model: ["A", "B"] }
        AppCard { title: "C" }
        AppBadge { tone: "success"; text: "OK" }
        NumberTicker { value: 42 }
        ColorSwatch { swatch: Theme.accent }
        AppTabBar { model: ["X", "Y"] }
        AppIcon { name: "flame" }
        AppIconButton { iconName: "copy" }
        Ripple { width: 40; height: 24 }
        // D-series widgets (ROADMAP_VISUAL.md): must instantiate with a
        // stub bridge (getBool false) and on the software renderer
        BackdropMesh { width: 60; height: 40 }
        GrainOverlay { width: 60; height: 40 }
        GlassLayer { width: 60; height: 30 }
        WindowChrome { width: 300 }
        EmptyState { illus: "scan"; hint: "no devices"; actionText: "Scan" }
        AppDialog { id: dlgProbe; title: "T?"; bodyText: "body" }
        AppContextMenu { id: ctxProbe; entries: [] }
        // D4 component library
        AppButton { text: "G"; variant: "gradient"; iconName: "bolt"; size: "l" }
        AppButton { text: "D"; variant: "danger"; iconName: "trash"; size: "s" }
        AppButton { text: "H"; variant: "ghost" }
        SectionHeader { pageId: "capture"; title: "Sec"; eyebrow: "E"; iconName: "bolt" }
        MetricStat { label: "W"; value: 42.5; decimals: 1; sparkVisible: true; sparkSeries: [1, 2, 3] }
        Skeleton { rows: 2; rowHeight: 30 }
        AppToast { id: toastProbe; opacity: 0 }
        AppCard { title: "lift"; accent: Theme.warning; hoverLift: true }
    }
    Component.onCompleted: win.widgetsOk = true
}
"""


def test_all_widgets_instantiate_offscreen(tmp_path):
    import subprocess

    holder = tmp_path / "holder.qml"
    holder.write_text(_WIDGET_QML, encoding="utf-8")
    p = subprocess.run(
        [sys.executable, "-c", _WIDGET_PROBE, str(holder)],
        capture_output=True, text=True, cwd=ROOT, timeout=120,
    )
    assert p.returncode == 0 and "OK widgets" in p.stdout, (p.stdout + p.stderr)


# ===========================================================================
# Phase 2 shell guards (roadmap section 9: "Навигация shell" / "i18n")
# ===========================================================================
PAGE_IDS = ["capture", "sdr", "hdr", "gamma", "hdrpq", "calibration",
            "mapping", "wled", "power", "settings", "info"]
ACTION_IDS = ["save_default", "load_default", "update"]


def _shell_probe(python_body: str):
    import subprocess

    prelude = """
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, "script")
from PySide6.QtCore import QObject, QUrl, Slot, Property, Signal
from PySide6.QtWidgets import QApplication
from PySide6.QtQml import QQmlApplicationEngine

app = QApplication.instance() or QApplication([])
QML_DIR = r"{QML}"


class StubBridge(QObject):
    languageChanged = Signal()
    @Slot(str, result=str)
    def getText(self, k): return "bogus" if k == "shell.active_page" else "1"
    @Slot(str, result=int)
    def getInt(self, k): return 1 if k == "shell.dock_stream" else 0
    @Slot(str, result=bool)
    def getBool(self, k): return False
    @Slot(str, str)
    def setStr(self, k, v): pass
    @Slot(str, bool)
    def setBool(self, k, v): pass
    @Property("QVariantMap", notify=languageChanged)
    def L(self): return {}
    @Property(str, notify=languageChanged)
    def language(self): return "en"
    @Slot(result="QStringList")
    def listLanguages(self): return ["en", "uk"]
    @Slot(result="QStringList")
    def listLanguageNames(self): return ["English", "\\u0423\\u043a\\u0440\\u0430\\u0457\\u043d\\u0441\\u044c\\u043a\\u0430"]
    @Slot(str)
    def setLanguage(self, code): pass


def make_engine():
    eng = QQmlApplicationEngine()
    errs = []
    eng.warnings.connect(lambda objs: errs.extend(o.toString() for o in objs))
    sb = StubBridge()
    eng.rootContext().setContextProperty("bridge", sb)
    eng._bridge_ref = sb   # context properties do not own the wrapper (T3)
    eng.addImportPath(QML_DIR)
    return eng, errs
""" + python_body
    return subprocess.run([sys.executable, "-u", "-c",
                           prelude.replace("{QML}", str(QML).replace("\\", "/"))],
                          capture_output=True, text=True, cwd=ROOT,
                          timeout=120)


def test_rail_has_16_positions_in_fixed_order():
    body = """
rail_src = '''
import QtQuick
import QtQuick.Controls.Basic
import Spectr
ApplicationWindow {
    visible: true; width: 300; height: 760
    NavRail { id: rail; objectName: "rail2"
      anchors.left: parent.left; anchors.top: parent.top
      anchors.bottom: parent.bottom }
    Column {
        // scene-graph items are not enumerable on a non-exposed window in
        // offscreen (that is precisely why NavRail publishes the counts),
        // so this repeater only proves the binding is valid QML
        Repeater { model: rail.positionCount
            Text { objectName: "tick"; text: "x" } }
    }
}
'''
path = os.path.join(QML_DIR, "_t_rail.qml")
open(path, "w", encoding="utf-8").write(rail_src)
eng, errs = make_engine()
eng.load(QUrl.fromLocalFile(path))
r = eng.rootObjects()
try:
    assert r, "load failed: " + "; ".join(errs[:4])
    for _ in range(300):
        app.processEvents()
    rail = [o for o in r[0].findChildren(QObject) if o.objectName() == "rail2"][0]
    count = rail.property("positionCount")
    order = str(rail.property("positionOrder"))
    print(f"RESULT count={count} order={order}")
finally:
    try:
        os.remove(path)
    except Exception:
        pass
sys.exit(0)
"""
    p = _shell_probe(body)
    out = p.stdout + p.stderr
    assert p.returncode == 0, out
    expected = ",".join(PAGE_IDS + ACTION_IDS + ["preview_s1", "preview_s2"])
    # counts/order come from the live Repeater counts (11 + 3 + 2)
    assert f"count=16 order={expected}" in out, out


def test_shell_loads_and_s7_falls_back_to_capture():
    body = """
eng, errs = make_engine()
eng.load(QUrl.fromLocalFile(os.path.join(QML_DIR, "Shell.qml")))
r = eng.rootObjects()
assert r, "Shell load failed: " + "; ".join(errs[:4])
for _ in range(150):
    app.processEvents()
page = str(r[0].property("activePage"))
print(f"RESULT active_page={page}")
sys.exit(0)
"""
    p = _shell_probe(body)
    out = p.stdout + p.stderr
    assert p.returncode == 0, out
    # stub getText("shell.active_page") -> "bogus"; S7/K5 must fall back
    assert "active_page=capture" in out, out


def test_shell_d2_d3_flags_wire_up_offscreen():
    # stub bridge with the D feature flags ON: backdrop layers, glass bars
    # and the frameless D3.1 chrome must instantiate without QML errors
    # (getBool false = classic look, covered by the test above)
    body = """
eng, errs = make_engine()
class OnBridge(StubBridge):
    @Slot(str, result=bool)
    def getBool(self, k):
        return k in ("shell.backdrop", "shell.glass_bars",
                     "shell.custom_titlebar")
on_bridge = OnBridge()   # context properties do not own the wrapper (T3)
eng.rootContext().setContextProperty("bridge", on_bridge)
eng.load(QUrl.fromLocalFile(os.path.join(QML_DIR, "Shell.qml")))
r = eng.rootObjects()
assert r, "Shell load (flags ON) failed: " + "; ".join(errs[:4])
for _ in range(200):
    app.processEvents()
print("RESULT backdrop=%s glass=%s chrome=%s page=%s" % (
    r[0].property("backdropOn"), r[0].property("glassBars"),
    r[0].property("chromeTitlebar"), r[0].property("activePage")))
sys.exit(0)
"""
    p = _shell_probe(body)
    out = p.stdout + p.stderr
    assert p.returncode == 0, out
    assert "RESULT backdrop=True glass=True chrome=True page=capture" in out, out


def test_d_shell_keys_defaults_and_persistence():
    src = (ROOT / "script" / "state" / "ui_state.py").read_text(encoding="utf-8")
    assert '"glass_bars": True' in src
    assert '"custom_titlebar": True' in src
    bridge_src = (ROOT / "script" / "backends" / "qt"
                  / "bridge.py").read_text(encoding="utf-8")
    for key in ('"glass_bars": self.state.get("shell.glass_bars"',
                '"custom_titlebar": self.state.get("shell.custom_titlebar"'):
        assert key in bridge_src, key
    main_src = (ROOT / "script" / "main.py").read_text(encoding="utf-8")
    assert "glass_bars" in main_src and "custom_titlebar" in main_src


# ------------------------------------------------------- W5 (D6/D7) guards
def test_d74_backdrop_keys_defaults_and_persistence():
    src = (ROOT / "script" / "state" / "ui_state.py").read_text(encoding="utf-8")
    assert '"backdrop_mode": "mesh"' in src
    assert '"grain": True' in src
    bridge_src = (ROOT / "script" / "backends" / "qt"
                  / "bridge.py").read_text(encoding="utf-8")
    assert ('"backdrop_mode": self.state.get("shell.backdrop_mode"'
            in bridge_src)
    assert '"grain": self.state.get("shell.grain"' in bridge_src
    main_src = (ROOT / "script" / "main.py").read_text(encoding="utf-8")
    assert "backdrop_mode" in main_src and '"grain"' in main_src


def test_d74_glow_layer_registered_and_gated():
    glow = (QML / "Spectr" / "RadialGlow.qml")
    assert glow.exists()
    assert "RadialGlow 1.0 RadialGlow.qml" in (
        QML / "Spectr" / "qmldir").read_text(encoding="utf-8")
    shell_src = (QML / "Shell.qml").read_text(encoding="utf-8")
    assert 'shell.backdropMode === "glow"' in shell_src
    assert 'shell.backdropMode === "mesh"' in shell_src
    assert 'shell.grainOn' in shell_src
    settings_src = (PAGES / "Settings.qml").read_text(encoding="utf-8")
    assert '"shell.backdrop_mode"' in settings_src
    assert '"shell.grain"' in settings_src


def test_shell_d74_backdrop_glow_mode_offscreen():
    body = """
eng, errs = make_engine()
class GlowBridgeStub(StubBridge):
    @Slot(str, result=str)
    def getText(self, k):
        return "glow" if k == "shell.backdrop_mode" else (
            "bogus" if k == "shell.active_page" else "1")
    @Slot(str, result=bool)
    def getBool(self, k):
        return k in ("shell.backdrop", "shell.glass_bars", "shell.grain")
gb = GlowBridgeStub()
eng.rootContext().setContextProperty("bridge", gb)
eng.load(QUrl.fromLocalFile(os.path.join(QML_DIR,
                                         "Shell.qml")))
r = eng.rootObjects()
assert r, "Shell load (glow) failed: " + "; ".join(errs[:4])
for _ in range(150):
    app.processEvents()
print("RESULT mode=%s grain=%s" % (r[0].property("backdropMode"),
                                   r[0].property("grainOn")))
sys.exit(0)
"""
    p = _shell_probe(body)
    out = p.stdout + p.stderr
    assert p.returncode == 0, out
    assert "RESULT mode=glow grain=True" in out, out


# ------------------------------------------------------- W5 (D9) page auras
AURA_VARIANTS = {pid: "drift" for pid in
                 ("capture", "sdr", "hdr", "gamma", "hdrpq", "calibration",
                  "mapping", "wled", "power", "settings", "info")}


def test_d9_aura_tokens_and_generated_theme_props():
    cfg = json.loads((ROOT / "script" / "resources" / "theme.json")
                     .read_text(encoding="utf-8"))
    assert "aura" in cfg
    variants = cfg["aura"]["variants"]
    assert sorted(variants) == sorted(PAGE_IDS)     # every page themed
    hues = set()
    for pid, ent in variants.items():
        assert ent["v"] == AURA_VARIANTS[pid], pid
        assert len(ent["p"]) == 4, pid              # intensity/density/speed/twist
        assert set(ent["c2"]) == {"dark", "light"}, pid
        # D9.5: every page carries its own primary aura hue (spread identity
        # across the wheel while headers keep the shared section accents)
        assert set(ent["c1"]) == {"dark", "light"}, pid
        hues.add(ent["c1"]["dark"])
    # shared Info drift wash on every page (per-page hue identity lives in
    # the header accents, not the aura)
    assert len(hues) == 1, hues
    qml = (QML / "Spectr" / "Theme.qml").read_text(encoding="utf-8")
    for prop in ("auraMap", "auraFor("):
        assert prop in qml, prop


def test_d9_shader_sources_and_qsb_green():
    shaders = QML / "shaders"
    for v in sorted(set(AURA_VARIANTS.values())):
        assert (shaders / "src" / ("aura_%s.glsl" % v)).exists(), v
        qsb = shaders / ("aura_%s.qsb" % v)
        assert qsb.exists() and qsb.stat().st_size > 0, v
    p = _run_gen("tools/gen_shaders.py", "--check")
    assert p.returncode == 0, p.stdout + p.stderr


def test_d9_shell_key_defaults_and_persistence():
    src = (ROOT / "script" / "state" / "ui_state.py").read_text(encoding="utf-8")
    assert '"page_shaders": True' in src
    bridge_src = (ROOT / "script" / "backends" / "qt"
                  / "bridge.py").read_text(encoding="utf-8")
    assert ('"page_shaders": self.state.get("shell.page_shaders"'
            in bridge_src)
    main_src = (ROOT / "script" / "main.py").read_text(encoding="utf-8")
    assert '"page_shaders"' in main_src


def test_shell_d9_page_aura_on_offscreen():
    # stub bridge with the aura flag ON: PageAura must instantiate under the
    # page stack without QML errors (software RHI -> Canvas fallback path)
    body = """
eng, errs = make_engine()
class AuraBridgeStub(StubBridge):
    @Slot(str, result=bool)
    def getBool(self, k):
        return k in ("shell.backdrop", "shell.glass_bars", "shell.grain",
                     "shell.page_shaders")
ab = AuraBridgeStub()   # context properties do not own the wrapper (T3)
eng.rootContext().setContextProperty("bridge", ab)
eng.load(QUrl.fromLocalFile(os.path.join(QML_DIR, "Shell.qml")))
r = eng.rootObjects()
assert r, "Shell load (aura) failed: " + "; ".join(errs[:4])
for _ in range(200):
    app.processEvents()
aura = [o for o in r[0].findChildren(QObject) if o.objectName() == "pageAura"]
serr = [e for e in errs if "PageAura" in e or "aura_" in e]
print("RESULT on=%s aura=%s serr=%d" % (
    r[0].property("pageShadersOn"), bool(aura), len(serr)))
sys.exit(0)
"""
    p = _shell_probe(body)
    out = p.stdout + p.stderr
    assert p.returncode == 0, out
    assert "RESULT on=True aura=True serr=0" in out, out


def test_d6_motion_layer_springs_and_underline():
    # D6.2: spring interactions on rail indicator, slider thumb, toggle knob
    for fname in ("NavRail.qml",):
        src = (QML / fname).read_text(encoding="utf-8")
        assert "SpringAnimation" in src, fname
    for fname in ("Spectr/widgets/AppSlider.qml",
                  "Spectr/widgets/AppToggle.qml",
                  "Spectr/widgets/Ripple.qml"):
        src = (QML / fname).read_text(encoding="utf-8")
        assert "SpringAnimation" in src, fname
    # D6.1: direction-aware page slide + header underline replay
    stack_src = (QML / "PageStack.qml").read_text(encoding="utf-8")
    assert "property int dir" in stack_src
    assert "homeOff" in stack_src
    shell_src = (QML / "Shell.qml").read_text(encoding="utf-8")
    assert "underlineIn" in shell_src
    assert "onActivePageChanged" in shell_src
    assert "if (!reducedMotion) {" in shell_src
    assert "underlineIn.restart()" in shell_src


def test_d72_presets_shape_and_theme_manager_roundtrip():
    from backends.qt import theme_manager as tm

    assert list(tm.PRESETS.keys()) == ["midnight", "aurora", "graphite",
                                       "ember"]
    assert tm.PRESETS["midnight"] == {}
    for name, m in tm.PRESETS.items():
        for key, v in m.items():
            if key.startswith("mesh"):
                assert isinstance(v, list) and len(v) == 3, (name, key)
                for c in v:
                    assert re.fullmatch(r"#[0-9a-fA-F]{6}", c), (name, key, c)
            else:
                assert set(v.keys()) == {"dark", "light"}, (name, key)
                for c in v.values():
                    assert re.fullmatch(r"#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?",
                                        c), (name, key, c)
    sw = tm.swatches("ember")
    assert sw == ["#f59e0b", "#fb7185", "#84cc16"]
    assert tm.swatches("unknown") == ["#7aa2f7", "#7dcfff", "#9ece6a"]


def test_d73_accent_studio_hue_math():
    from backends.qt.theme_manager import accent_studio, overrides_for

    m = accent_studio(0)          # pure red hue
    assert m["accent"]["dark"] == "#f47b7b", m
    # hue 210 ~= blue: hue channel dominant
    m210 = accent_studio(210)
    b = int(m210["accent"]["dark"][5:7], 16)
    r = int(m210["accent"]["dark"][1:3], 16)
    assert b > r, m210
    # composition: preset base wins elsewhere, studio overrides accent keys
    comp = overrides_for("ember", 120)
    assert comp["bg"]["dark"] == "#1b130e"          # preset base kept
    assert comp["accent"]["dark"] != "#f59e0b"      # studio hue wins
    # negative / None hue -> pure preset, no studio keys
    assert "focusColor" not in overrides_for("midnight", None)
    assert overrides_for("midnight") == {}


def test_rail_source_fixed_order_and_page_ids():
    src = (QML / "NavRail.qml").read_text(encoding="utf-8")
    ids_in_order = re.findall(r'\{ id: "([a-z_]+)"', src)
    assert ids_in_order == PAGE_IDS + ACTION_IDS, ids_in_order


def test_shell_page_ids_static():
    for fname in ("Shell.qml", "PageStack.qml"):
        src = (QML / fname).read_text(encoding="utf-8")
        for pid in PAGE_IDS:
            assert f'"{pid}"' in src, f"missing {pid} in {fname}"


RAIL_LABELS = ["Capture", "SDR", "HDR", "Custom Gamma", "HDR PQ",
               "Calibration", "Mapping", "WLED", "Power", "Settings", "Info",
               "Save Default", "Load Default", "Update"]


def test_i18n_rail_labels_match_K13():
    src = (QML / "NavRail.qml").read_text(encoding="utf-8")
    for label in RAIL_LABELS:
        assert f'label: bridge.L["{label}"]' in src, f"rail label missing: {label}"
    assert 'bridge.L["Preview S"] + (index + 1)' in src


def test_i18n_enums():
    cyrillic = re.compile(r"[\u0400-\u04FF]")
    emoji = re.compile(
        "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF\uFE0F]")
    offenders = []
    for pth in sorted(QML.rglob("*")):
        if pth.suffix not in (".qml", ".qss") or not pth.is_file():
            continue
        text = pth.read_text(encoding="utf-8", errors="replace")
        if cyrillic.search(text):
            offenders.append(("cyrillic", pth.name))
        if emoji.search(text):
            offenders.append(("emoji", pth.name))
    assert offenders == [], offenders


# ===========================================================================
# Layout standard guards (V25/roadmap 4.4): every page uses the same gutter
# ===========================================================================
PAGE_FILES = sorted(p.name for p in PAGES.glob("*.qml"))


def test_page_pad_token_exists():
    theme = (QML / "Spectr" / "Theme.qml").read_text(encoding="utf-8")
    assert "readonly property int page_pad:" in theme

    cfg = json.loads((ROOT / "script" / "resources" / "theme.json").read_text(encoding="utf-8"))
    assert isinstance(cfg["page"]["pad"], int) and cfg["page"]["pad"] >= 12


def test_every_page_uses_the_standard_gutter():
    assert len(PAGE_FILES) == 12, PAGE_FILES  # 11 rail pages + Placeholder
    for name in PAGE_FILES:
        src = (PAGES / name).read_text(encoding="utf-8")
        assert "Theme.page_pad" in src, f"{name}: gutter missing"


def test_page_content_width_formula_is_uniform():
    # every content column resolves to `<viewport width> - 2 * Theme.page_pad`
    # through its own Flickable/root id, with the same 320 floor
    pattern = re.compile(
        r"width:\s*Math\.max\(320,\s*\w+\.width\s*-\s*2\s*\*\s*Theme\.page_pad\)")
    for name in PAGE_FILES:
        src = (PAGES / name).read_text(encoding="utf-8")
        if "Mapping" in name or "Wled" in name:
            continue  # fill-viewport / min-width-row pages (see their notes)
        assert pattern.search(src), f"{name}: width formula deviates from standard"
    mapping = (PAGES / "Mapping.qml").read_text(encoding="utf-8")
    assert "anchors.margins: Theme.page_pad" in mapping
    wled = (PAGES / "Wled.qml").read_text(encoding="utf-8")
    assert "flick.width - 2 * Theme.page_pad" in wled


def test_no_parent_width_minus_x_bindings():
    offenders = []
    for p in QML.rglob("*.qml"):
        text = p.read_text(encoding="utf-8")
        for m in re.finditer(r"width:\s*[^#\n]*\bx\b[^#\n]*", text):
            expr = m.group(0)
            if "parent.width" in expr and re.search(r"[-+]\s*x\b", expr):
                # comment note lines are allowed to describe the old pattern
                line_start = text.rfind("\n", 0, m.start()) + 1
                if text[line_start:m.start()].strip().startswith(("//", "*")):
                    continue
                offenders.append(f"{p.name}: {expr.strip()}")
    assert offenders == [], offenders


def test_subtractive_widths_are_clamped():
    # `width: A - B` (no Math.max) on Sliders/Items inside narrow-capable
    # pages must not silently go negative -> use Math.max(…, …)
    offenders = []
    for page in list(PAGES.glob("*.qml")) + list((PAGES / "partials").glob("*.qml")):
        text = page.read_text(encoding="utf-8")
        for m in re.finditer(r"width:\s*([^\n]+)", text):
            expr = m.group(1).split("//")[0].strip()
            if "-" not in expr or "Math.max" in expr or "Math.min" in expr:
                continue
            # single-name widths and literal paddings are fine; only the
            # label-subtraction pattern (x - NNN) produced overlaps
            if re.search(r"\.width\s*-\s*\d", expr) or re.search(r"width\s*-\s*\w+\.(width|implicitWidth)\b", expr):
                line_start = text.rfind("\n", 0, m.start()) + 1
                ctx = text[max(0, line_start - 40):m.start()]
                if "elide" in ctx or "//" in text[line_start:m.start()]:
                    continue
                offenders.append(f"{page.name}: {expr}")
    assert offenders == [], offenders


def test_float_windows_have_deterministic_first_placement():
    # the Power page's floating Thermal Map window was retired on request
    # (embedded map only), so it is no longer a float source here
    float_sources = {
        "PreviewFloatWindow.qml": QML / "PreviewFloatWindow.qml",
        "Wled colorFloat": PAGES / "Wled.qml",
    }
    for label, path in float_sources.items():
        src = path.read_text(encoding="utf-8")
        assert "placedOnce" in src, f"{label}: deterministic placement missing"
        assert "Screen.virtualX" in src, f"{label}: Screen placement missing"


# ===========================================================================
# Phase 3 guards (roadmap 4.4.2 pp.6/8/9/10/11, section 9)
# ===========================================================================
# ------------------------------------------------------------- static wiring
def test_pagestack_wires_phase3_pages_not_placeholders():
    src = (QML / "PageStack.qml").read_text(encoding="utf-8")
    capital = {"calibration": "Calibration", "wled": "Wled",
               "power": "Power", "settings": "Settings", "info": "Info"}
    for pid, cls in capital.items():
        assert f'"{pid}": "pages/{cls}.qml"' in src, pid
    # gamma/hdrpq became real pages in phase 4; mapping in phase 5
    assert '"gamma": "pages/CustomGamma.qml"' in src
    assert '"hdrpq": "pages/HdrPq.qml"' in src
    assert '"mapping": "pages/Mapping.qml"' in src
    assert '"mapping": "pages/Placeholder.qml"' not in src


def test_phase3_pages_content_and_contract():
    shell_src = (QML / "Shell.qml").read_text(encoding="utf-8")
    for fname in ("Calibration", "Wled", "Power", "Settings", "Info"):
        src = (PAGES / f"{fname}.qml").read_text(encoding="utf-8")
        assert 'property string phase: "3"' in src, fname
        # title block (PageHeader) moved up into the shell header maps
        assert "PageHeader" not in src, fname
        assert f'"{fname.lower()}"' in shell_src, fname
        for prop in ("pageId", "headline", "phase"):
            assert f"property string {prop}:" in src, f"{fname}.{prop}"


def test_wled_list_full_width_color_opens_float():
    # K11 reserved column removed by design decision: the device list spans
    # the full gutter width and Color always opens the float window.
    src = (PAGES / "Wled.qml").read_text(encoding="utf-8")
    assert "colorSlot" not in src                    # reserved column gone
    assert "width: 360" not in src                   # no fixed 360 px column
    assert "press Color on a device" not in src      # stub removed
    assert "colorRevealed" not in src
    assert "colorFloat.openFloat(modelData.ip)" in src  # Color -> float
    assert "flick.width - 2 * Theme.page_pad" in src  # full-width gutter


def test_calibration_page_stacks_two_sets_k9():
    src = (PAGES / "Calibration.qml").read_text(encoding="utf-8")
    assert src.count("CalibrationStreamCard {") >= 2
    card = (PAGES / "partials" / "CalibrationStreamCard.qml"
            ).read_text(encoding="utf-8")
    # SDR/HDR browser tabs + preview slot per set (i18n-wrapped labels)
    assert 'model: [bridge.L["SDR"], bridge.L["HDR"]]' in card
    assert "StreamPreviewCard" in card


# ------------------------------------------------------------ value: calib
def test_calib_rows_tk_display_order_and_swaps():
    b, _app, state = _bridge()
    state.set("lut_size1", 64)
    rows = b.calibRows(1)
    labels = [r["label"] for r in rows]
    assert labels == [
        "White R", "White G", "White B",
        "Red R", "Green G", "Blue B",
        "Yellow R", "Yellow G",
        "Cyan G", "Cyan B",
        "Magenta R", "Magenta B",
    ]
    zones = {r["label"]: r["zone"] for r in rows}
    # Tk parity: display "Red" rides zone blue, "Blue" rides zone red
    assert zones["Red R"] == "blue" and zones["Blue B"] == "red"
    assert all(r["value"] == 63 and r["max"] == 63 for r in rows)


def test_calib_set_coeff_math_and_rebuild(monkeypatch):
    import image.image_processor as ip

    calls = []
    monkeypatch.setattr(
        ip, "generate_3d_lut_async",
        lambda calib, size, callback=None: calls.append((calib, size, callback)))
    b, app, state = _bridge()
    state.set("lut_size1", 64)
    b.calibSet(1, "white", 0, 31)
    coeff = app.global_calibration["white"][0]
    assert abs(coeff - 31 / 63) < 1e-9
    assert calls and calls[-1][1] == 64
    # the completion callback must publish onto app.global_lut
    calls[-1][2]("LUT")
    assert app.global_lut == "LUT"


def test_calib_reset_and_lut_info(monkeypatch):
    import image.image_processor as ip

    monkeypatch.setattr(ip, "generate_3d_lut_async",
                        lambda *a, **k: None)
    b, app, state = _bridge()
    state.set("lut_size1", 96)
    app.global_calibration["red"] = [0.5, 0.5, 0.5]
    b.calibReset(1)
    assert app.global_calibration["red"] == [1.0, 1.0, 1.0]
    info = b.lutInfo(1, "SDR")
    assert info == {"size": 96, "source": "Built-in", "path": ""}
    # external + interp => forced 256 badge (Tk update_lut_info_labels)
    app.external_lut_sdr_1 = np.zeros((16, 16, 16, 3))
    app.external_lut_sdr_1_path = "x.cube"
    state.set("external_lut_enabled", True)
    state.set("interp_sdr_1", True)
    info = b.lutInfo(1, "SDR")
    assert info["size"] == 256 and info["source"] == "External"


# ------------------------------------------------------------- value: power
def test_led_setting_clamps():
    b, app, _state = _bridge()
    b.setLedSettingReal(1, "led_voltage", 9.9)
    assert app.led_settings_s1["led_voltage"] == 5.2
    b.setLedSettingReal(1, "r_ma", -3)
    assert app.led_settings_s1["r_ma"] == 0.0
    b.setLedSettingReal(2, "power_limit_w", 150)
    assert app.led_settings_s2["power_limit_w"] == 150.0


def test_power_limit_off_resets_factor():
    b, app, _state = _bridge()
    app._pl_factor_s1 = 0.5
    b.setLedSettingBool(1, "power_limit_enabled", False)
    assert app._pl_factor_s1 == 1.0


def test_overheat_off_clears_state():
    b, app, _state = _bridge()
    app._oh_px_s2 = [1]
    app._oh_gain_s2 = [0.5]
    b.setLedSettingBool(2, "overheat_enabled", False)
    assert app._oh_px_s2 is None and app._oh_gain_s2 is None


def test_power_limit_mode_maps_smooth():
    b, app, _state = _bridge()
    b.setPowerLimitMode(1, "smooth")
    assert app.led_settings_s1["power_limit_smooth"] is True


# ------------------------------------------------------------ value: shader
def test_shader_snapshot_shape(monkeypatch):
    import gui.optimization_window as ow

    pushed = []
    monkeypatch.setattr(ow, "_push_to_dll", lambda app: pushed.append(1))
    b, app, _state = _bridge()
    app.shader_precision = {"coordinate": "fp16", "weights": "fp32",
                            "color": "fp32", "accumulator": "fp16"}
    app.pixel_limit = 5184000
    app.coordinate_recalc_mode = "once"
    app.use_separable = True
    snap = b.shaderSnapshot()
    assert [r["key"] for r in snap["rows"]] == [
        "coordinate", "weights", "color", "accumulator"]
    assert snap["pixelLimit"] == 5184000
    b.setShaderPrecision("coordinate", "fp32")
    assert app.shader_precision["coordinate"] == "fp32" and pushed
    b.setPixelLimit(0)
    assert app.pixel_limit == 0
    b.setCoordMode("frame")
    assert app.coordinate_recalc_mode == "frame"


# ---------------------------------------------------------- theme / tabs (K5)
def test_theme_mode_validation_and_shell_persist_keys():
    b, _app, state = _bridge()
    b.setThemeMode("light")
    assert state.get("shell.theme_mode") == "light"
    b.setThemeMode("bogus")               # rejected, unchanged
    assert state.get("shell.theme_mode") == "light"


def test_tab_state_roundtrip():
    b, _app, state = _bridge()
    assert b.getTab("power", "metrics") == "metrics"
    b.setTab("power", "settings")
    assert b.getTab("power", "metrics") == "settings"
    assert state.get("shell.tab_state")["power"] == "settings"


def test_shell_defaults_cover_phase3_keys():
    from state.ui_state import SHELL_DEFAULTS

    for key in ("theme_mode", "backdrop", "motion_reduced", "color_revealed",
                "tab_state"):
        assert key in SHELL_DEFAULTS, key


# --------------------------------------------------------------- wled / misc
def test_wled_test_and_mapping_buttons_qt_parity():
    # Tk device rows ship "Test" + "Load Mapping"; the Qt cards must too
    src = (PAGES / "Wled.qml").read_text(encoding="utf-8")
    assert "bridge.testWled(modelData.index)" in src
    assert "bridge.loadWledMapping(modelData.index)" in src
    # shared loaders accept a Qt-pre-picked path (native QFileDialog)
    import inspect

    from network.wled_devices import WLEDDeviceManager, load_mapping_file
    assert "path" in inspect.signature(load_mapping_file).parameters
    assert "path" in inspect.signature(
        WLEDDeviceManager.load_mapping_for_device).parameters


def test_wled_universe_count_math():
    from network.e131_controller import get_universe_count
    b, app, _state = _bridge()
    app.WLED_DEVICES = [
        {"ip": "a", "protocol": "E1.31", "length": 340},
        {"ip": "b", "protocol": "DDP", "length": 500},
    ]
    # only E1.31 modules contribute; 340 LEDs -> 2 universes
    assert b.sacnUniverseCount() == get_universe_count(340)


def test_diagnostics_text_contains_core_sections():
    b, _app, _state = _bridge()
    text = b.diagnosticsText()
    for token in ("version", "capture", "signal", "power", "config"):
        assert token in text


def test_thermal_host_pump_without_models():
    from backends.qt.thermal_host import ThermalHost

    app = FakeApp()
    app.thermal_model_s1 = None
    app.thermal_model_s2 = None
    host = ThermalHost(app)
    assert host.pump() == 0
    assert host.has_views is False
    host.view_enter()
    assert host.has_views is True
    host.view_leave()
    assert host.has_views is False


def test_i18n_phase3_files_cyrillic_free():
    # test_shell_phase2::test_i18n_enums walks the whole qml tree, but keep a
    # focused regression for the files added in this phase
    cyrillic = re.compile(r"[\u0400-\u04FF]")
    for rel in ("pages/Calibration.qml", "pages/Wled.qml", "pages/Power.qml",
                "pages/Settings.qml", "pages/Info.qml",
                "pages/partials/CalibrationStreamCard.qml",
                "Spectr/widgets/ThermalView.qml",
                "Spectr/widgets/SparkChart.qml",
                "Spectr/widgets/DecField.qml"):
        text = (QML / rel).read_text(encoding="utf-8")
        assert not cyrillic.search(text), rel


# ===========================================================================
# Phase 4 guards (roadmap F4.1-F4.4, section 9)
# ===========================================================================
# ------------------------------------------------------------- static wiring
def test_pagestack_gamma_hdrpq_real_pages():
    src = (QML / "PageStack.qml").read_text(encoding="utf-8")
    assert '"gamma": "pages/CustomGamma.qml"' in src
    assert '"hdrpq": "pages/HdrPq.qml"' in src


def test_phase4_pages_contract_content():
    for fname, pid in (("CustomGamma", "gamma"), ("HdrPq", "hdrpq")):
        src = (PAGES / f"{fname}.qml").read_text(encoding="utf-8")
        assert f'property string pageId: "{pid}"' in src, fname
        assert 'property string phase: "4"' in src, fname
        assert "CurveSet {" in src, fname
        assert src.count("CurveSet {") >= 2, f"{fname}: two sets stacked (K9)"
    g = (PAGES / "CustomGamma.qml").read_text(encoding="utf-8")
    h = (PAGES / "HdrPq.qml").read_text(encoding="utf-8")
    assert "gamma_mode_sdr" in g and "Standard stream" in g
    assert "hdr_tonemap_mode" in h and "Standard gamma" in h


def test_curveset_browser_tabs():
    src = (PAGES / "partials" / "CurveSet.qml").read_text(encoding="utf-8")
    assert 'model: [bridge.L["Mono"], bridge.L["RGB"]]' in src
    assert '"rgb"' in src and '"separate"' in src      # 1.2 values untouched
    assert "StreamPreviewCard" in src                  # own preview slot
    assert "bridge.gammaSaveTo" in src and "bridge.pqLoadFrom" in src
    # the Float button + floating window were removed
    assert 'text: "Float"' not in src
    assert "floatWin" not in src


def test_color_wheel_panel_and_wled_float():
    wheel = (QML / "Spectr" / "widgets" / "ColorWheel.qml").read_text(
        encoding="utf-8")
    assert "image://colorwheel" in wheel               # F4.1 provider route
    assert "picked" in wheel
    host_src = (ROOT / "script" / "backends" / "qt"
                / "colorwheel_host.py").read_text(encoding="utf-8")
    assert "arctan2" in host_src                       # Tk angle parity
    backend_src = (ROOT / "script" / "backends" / "qt"
                   / "backend.py").read_text(encoding="utf-8")
    assert 'addImageProvider("colorwheel"' in backend_src
    panel = (PAGES / "partials" / "ColorPanel.qml").read_text(
        encoding="utf-8")
    for token in ("applyFinal", "wledColorChange", "wledColorApplyAll",
                  "overheat", "Default color", "Default to all"):
        assert token in panel, token
    wled = (PAGES / "Wled.qml").read_text(encoding="utf-8")
    assert "ColorPanel {" in wled
    assert "openFloat" in wled                         # float for 2nd monitor
    assert "width: 360" not in wled                    # K11 column removed
    assert "visible: page.colorRevealed" not in wled   # reveal state dropped


def test_phase4_qml_english_only():
    cyrillic = re.compile(r"[\u0400-\u04FF]")
    for rel in ("Spectr/widgets/CurveEditor.qml",
                "Spectr/widgets/ColorWheel.qml",
                "Spectr/widgets/ThermalView.qml",
                "pages/CustomGamma.qml", "pages/HdrPq.qml",
                "pages/partials/CurveSet.qml",
                "pages/partials/ColorPanel.qml",
                "pages/Wled.qml"):
        assert not cyrillic.search((QML / rel).read_text(encoding="utf-8")), rel


# ------------------------------------------------------------- value: gamma
def test_gamma_snapshot_shape_and_mode_inversion():
    from state.ui_state import UiStateModel
    b, _app, _state = _curve_bridge()
    snap = b.gammaSnapshot(1)
    assert snap["points"] == 64 and snap["max"] == 255.0
    assert len(snap["curveMono"]) == 64
    assert snap["mode"] == "rgb"
    # 1.2 trap parity: stored "rgb" == Mono, "separate" == RGB
    assert UiStateModel.gamma_mode_label(snap["mode"]) == "Mono"


def test_gamma_set_point_writes_live_and_saved_arrays():
    b, app, _state = _curve_bridge()
    b.gammaSetPoint(1, "mono", 10, 111.5)
    assert app.custom_gamma_mono1[10] == 111.5
    assert app.saved_custom_gamma_mono1[10] == 111.5
    # clamp contract (0..255)
    b.gammaSetPoint(2, "r", 63, 999)
    assert app.custom_gamma_sdr_r2[63] == 255.0


def test_gamma_strength_regen_matches_tk_math():
    from image.custom_gamma_s1 import apply_shadow_bias_to_custom_gamma, generate_custom_gamma_curve
    b, app, _state = _curve_bridge()
    expected = apply_shadow_bias_to_custom_gamma(
        generate_custom_gamma_curve(strength=2.0, points=64), 0.025)
    b.gammaSetStrength(1, 2.0)
    np.testing.assert_allclose(app.custom_gamma_mono1[:64], expected,
                               rtol=1e-4, atol=0.11)
    assert app.saved_curve_strength_mono1.get() == 2.0
    # saved_* follow the live array after regeneration (Tk save_custom...)
    np.testing.assert_allclose(app.saved_custom_gamma_mono1[:64], expected,
                               rtol=1e-4, atol=0.11)


def test_gamma_rgb_mode_regen_targets_three_channels():
    from image.custom_gamma_s1 import apply_shadow_bias_to_custom_gamma, generate_custom_gamma_curve
    b, app, _state = _curve_bridge()
    app.custom_gamma_rgb_mode1.set("separate")
    b.gammaSetStrength(1, 3.0)
    # strength=3.0, saved RGB bias=0.025 (app defaults)
    expected = apply_shadow_bias_to_custom_gamma(
        generate_custom_gamma_curve(strength=3.0, points=64), 0.025)
    for ch in ("r", "g", "b"):
        np.testing.assert_allclose(
            getattr(app, f"custom_gamma_sdr_{ch}1")[:64], expected,
            rtol=1e-4, atol=0.11)
    # mono untouched in RGB mode (Tk independence of the modes)
    assert app.custom_gamma_mono1[10] == pytest.approx(
        CurveApp.GAMMA_DEFAULT[10], abs=0.01)


def test_gamma_disable_restores_linear_enable_regens():
    b, app, _state = _curve_bridge()
    b.gammaSetEnabled(1, False)
    # Tk linear contract: 0,4,8,...,252,255
    assert app.custom_gamma_mono1[5] == 20.0
    assert app.custom_gamma_mono1[63] == 255.0
    assert app.saved_custom_gamma_mono1[5] == 20.0
    # strength change while disabled MUST NOT regenerate (Tk early return)
    b.gammaSetStrength(1, 3.5)
    assert app.custom_gamma_mono1[5] == 20.0
    b.gammaSetEnabled(1, True)
    assert app.custom_gamma_mono1[5] != 20.0   # curve regenerated


def test_gamma_reset_enabled_vs_disabled():
    b, app, _state = _curve_bridge()
    app.saved_curve_strength_mono1.set(2.0)
    b.gammaReset(1)
    assert app.saved_curve_strength_mono1.get() == 2.0
    assert app.saved_bias_mono1.get() == 0.025
    assert app.custom_gamma_mono1[5] != 20.0    # regen from 2.0 curve
    b.gammaSetEnabled(1, False)
    b.gammaReset(1)
    assert app.custom_gamma_mono1[10] == 40.0   # linear branch
    assert app.saved_curve_strength_mono1.get() == 2.0


def test_gamma_save_load_roundtrip_identical_arrays(tmp_path):
    b, app, _state = _curve_bridge()
    b.gammaSetPoint(1, "mono", 7, 99.5)
    b.gammaSetPoint(1, "r", 8, 133.0)
    path = str(tmp_path / "gamma_s1.json")
    assert b.gammaSaveTo(1, path) is True
    # mutate away, then load back: identical arrays (acceptance criterion)
    app.custom_gamma_mono1[:] = 0.0
    app.custom_gamma_sdr_r1[:] = 0.0
    assert b.gammaLoadFrom(1, path) is True
    assert app.custom_gamma_mono1[7] == 99.5
    assert app.custom_gamma_sdr_r1[8] == 133.0
    assert app.custom_gamma_rgb_mode1.get() == "rgb"
    # schema parity with the Tk writer (keys the Tk window reads)
    data = json.loads((tmp_path / "gamma_s1.json").read_text(encoding="utf-8"))
    for key in ("stream", "mode", "values_mono", "values_r", "values_g",
                "values_b", "strength_mono", "bias_mono", "enabled_mono"):
        assert key in data, key


def test_gamma_load_rejects_short_arrays(tmp_path):
    b, _app, _state = _curve_bridge()
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"values_r": [1, 2], "values_g": [1, 2],
                               "values_b": [1, 2]}), encoding="utf-8")
    assert b.gammaLoadFrom(1, str(bad)) is False


def _force_stream_linearization(b, app):
    """Reproduce the live-array state of gamma_mode_sdr == "stream":
    CustomGammaState.on_mode_change copies saved->live, then forces every
    live SDR/mono curve linear while saved_* keeps the real curve."""
    lin = b._linear_gamma()
    app.custom_gamma_mono1[:] = lin
    for ch in ("r", "g", "b"):
        getattr(app, f"custom_gamma_sdr_{ch}1")[:] = lin


def test_gamma_snapshot_shows_saved_curve_in_stream_mode():
    # config load with the gamma source on "Standard stream" used to render a
    # straight line in the editor while the slider showed the loaded strength
    b, app, _state = _curve_bridge()
    b.gammaSetPoint(1, "mono", 5, 111.0)
    b.gammaSetPoint(1, "r", 5, 222.0)
    _force_stream_linearization(b, app)
    snap = b.gammaSnapshot(1)
    assert snap["curveMono"][5] == 111.0
    assert snap["curveR"][5] == 222.0
    assert snap["curveMono"] != b._linear_gamma()


def test_gamma_save_writes_saved_curve_in_stream_mode(tmp_path):
    b, app, _state = _curve_bridge()
    b.gammaSetPoint(1, "mono", 7, 99.5)
    _force_stream_linearization(b, app)
    path = str(tmp_path / "gamma_s1.json")
    assert b.gammaSaveTo(1, path) is True
    data = json.loads((tmp_path / "gamma_s1.json").read_text(encoding="utf-8"))
    assert data["values_mono"][7] == 99.5


# ----------------------------------------------------------------- value: pq
def test_pq_snapshot_nits_and_max_scale():
    b, _app, _state = _curve_bridge()
    snap = b.pqSnapshot(1)
    assert snap["max"] == 1.0 and snap["points"] == 64
    assert len(snap["nits"]) == 64


def test_pq_regen_rgb_mode_updates_legacy_compat():
    from image.image_processor import apply_shadow_bias_to_curve, generate_pq_exponential
    b, app, _state = _curve_bridge()
    app.pq_rgb_mode1.set("separate")
    b.pqSetStrength(1, 2.5)
    expected = apply_shadow_bias_to_curve(
        generate_pq_exponential(strength=2.5, points=64), 0.0)
    for ch in ("r", "g", "b"):
        np.testing.assert_allclose(getattr(app, f"pq_values_{ch}1")[:64],
                                   expected, rtol=1e-4)
    # Tk rebuild_from_controls parity: legacy compat arrays refresh in RGB mode
    np.testing.assert_allclose(app.pq_values[:64], expected, rtol=1e-4)
    assert app.pq_curve_strength1.get() == 2.5


def test_pq_set_point_and_mono_isolation():
    b, app, _state = _curve_bridge()
    b.pqSetPoint(1, "mono", 3, 0.5)
    assert app.pq_values_mono1[3] == pytest.approx(0.5)
    assert app.pq_values_r1[3] == pytest.approx(
        CurveApp.PQ_DEFAULT[3], abs=1e-5)   # RGB stays untouched


def test_pq_save_load_roundtrip_identical(tmp_path):
    b, app, _state = _curve_bridge()
    b.pqSetPoint(1, "b", 12, 0.75)
    path = str(tmp_path / "pq_s1.json")
    assert b.pqSaveTo(1, path) is True
    app.pq_values_b1[:] = 0.0
    assert b.pqLoadFrom(1, path) is True
    assert app.pq_values_b1[12] == pytest.approx(0.75)
    # mode params land too (Tk load_pq_curve parity)
    assert app.pq_curve_strength1.get() == 3.0


def test_pq_reset_sets_defaults_and_rebuilds():
    b, app, _state = _curve_bridge()
    app.pq_curve_strength_mono1.set(1.5)
    b.pqSetStrength(1, 1.5)
    b.pqReset(1)
    assert app.pq_curve_strength_mono1.get() == 3.0
    assert app.pq_curve_bias_mono1.get() == 0.025


# --------------------------------------------------------- mode inversion x4
@pytest.mark.parametrize("state_key", [
    "custom_gamma_rgb_mode1", "custom_gamma_rgb_mode2",
    "pq_rgb_mode1", "pq_rgb_mode2",
])
def test_mono_rgb_inversion_all_four_variables(state_key):
    from state.ui_state import UiStateModel

    assert UiStateModel.gamma_mode_label("rgb") == "Mono"
    assert UiStateModel.gamma_mode_label("separate") == "RGB"
    assert UiStateModel.label_to_gamma_mode("Mono") == "rgb"
    assert UiStateModel.label_to_gamma_mode("RGB") == "separate"
    b, _app, state = _curve_bridge()
    assert b.gammaSetMode(state_key, "separate") is True
    assert state.get(state_key) == "separate"
    assert b.gammaSetMode(state_key, "bogus") is False
    assert b.gammaSetMode("evil.key", "rgb") is False


def test_gamma_set_mode_validates_values():
    b, _app, _state = _curve_bridge()
    assert b.gammaSetMode("not_a_mode", "rgb") is False


# ------------------------------------------------------------- wled color
def test_wled_color_state_fallback_and_store():
    b, app, _state = _curve_bridge()

    class _Wled:
        off_colors = {}
    app.wled = _Wled()
    st = b.wledColorState("10.0.0.1")
    assert st == {"r": 10, "g": 10, "b": 10, "bri": 10}
    _Wled.off_colors["10.0.0.2"] = {"r": 200, "g": 50, "b": 0, "bri": 233}
    st2 = b.wledColorState("10.0.0.2")
    assert st2 == {"r": 200, "g": 50, "b": 0, "bri": 233}


def test_wled_apply_default_rgb_excludes_self():
    b, app, _state = _curve_bridge()
    calls = []

    class _Wled:
        off_colors = {}

        def apply_color_to_all_wled(self, r, g, bb, bri, exclude_ip=None):
            calls.append((r, g, bb, bri, exclude_ip))
    app.wled = _Wled()
    b.wledApplyDefaultRGB(10, 10, 10, "10.0.0.5")
    # bri = max channel (Tk Default-to-all), exclude the current module
    assert calls == [(10, 10, 10, 10, "10.0.0.5")]


# --------------------------------------------------------------- thermal f4.4
def test_thermal_zone_temp_accessor():
    from backends.qt.thermal_host import ThermalHost

    app = CurveApp()
    app.thermal_model_s1 = None
    app.thermal_model_s2 = None
    host = ThermalHost(app)

    class _T:
        pass
    tmodel = _T()
    tmodel.temperature_c = np.array([[30.0, 40.0], [50.0, 60.0]])
    tmodel.cfg = _T()
    tmodel.cfg.ambient_temperature_c = 25.0
    tmodel.nx, tmodel.ny = 2, 2
    tmodel.led_count = 4
    app.thermal_model_s1 = tmodel
    assert host.pump() == 1
    assert host.zone_temp(1, 1, 1) == 60.0
    assert host.zone_temp(1, 5, 0) == -1.0       # out of grid
    assert host.zone_temp(2, 0, 0) == -1.0       # no model
    app.thermal_model_s1 = None


def test_thermal_heat_includes_mcu_and_live_voltage():
    from power.thermal_model import LEDThermalModel, ThermalConfig

    m = LEDThermalModel(ThermalConfig(leds_x=2, leds_y=2, thermal_max_size=4))
    st = {"r_ma": 10.0, "g_ma": 0.0, "b_ma": 0.0, "mcu_ma": 2.0,
          "led_voltage": 3.0, "eff_r_pct": 0.0, "eff_g_pct": 0.0,
          "eff_b_pct": 0.0}
    # dark LEDs: the driver IC quiescent current still heats every LED
    dark = m.brightness_to_heat_power(np.zeros((4, 3), np.float32), st)
    assert np.allclose(dark, 3.0 * 2.0 / 1000.0)
    # full red (BGR rows): V * (I_R + I_MCU) with the LIVE led_voltage
    full = m.brightness_to_heat_power(
        np.ones((4, 3), np.float32) * [0.0, 0.0, 1.0], st)
    assert np.allclose(full, 3.0 * (10.0 + 2.0) / 1000.0)
    # per-LED MCU semantics match the power readout (power_manager):
    # heat current == SUM(b*I) + n * mcu_ma
    heat_ma = float(np.sum(full)) * 1000.0 / 3.0
    assert np.isclose(heat_ma, 4 * 10.0 + 4 * 2.0)


def test_thermal_online_mask_zeroes_offline_idle_heat():
    from power.thermal_model import LEDThermalModel, ThermalConfig

    m = LEDThermalModel(ThermalConfig(leds_x=2, leds_y=2, thermal_max_size=4))
    st = {"r_ma": 10.0, "g_ma": 0.0, "b_ma": 0.0, "mcu_ma": 2.0,
          "led_voltage": 3.0, "eff_r_pct": 0.0, "eff_g_pct": 0.0,
          "eff_b_pct": 0.0}
    white = np.ones((4, 3), np.float32)
    # Offline WLED modules draw nothing at all - not even the driver IC
    # idle current ("холостой ход") -> zero heat, not just no light credit.
    online = np.array([True, False, True, False])
    heat = m.brightness_to_heat_power(white, st, online=online)
    assert np.allclose(heat[online], 3.0 * (10.0 + 2.0) / 1000.0)
    assert np.allclose(heat[~online], 0.0)
    # An online LED that is merely dark keeps its idle heat
    dark = np.zeros((4, 3), np.float32)
    heat_d = m.brightness_to_heat_power(dark, st, online=online)
    assert np.allclose(heat_d[online], 3.0 * 2.0 / 1000.0)
    assert np.allclose(heat_d[~online], 0.0)
    # Mismatched mask length (mapping/mask rebuild race) -> keep legacy
    # full heat for every LED rather than guessing
    heat_m = m.brightness_to_heat_power(white, st, online=np.ones(3, bool))
    assert np.allclose(heat_m, 3.0 * (10.0 + 2.0) / 1000.0)


def test_thermal_steady_neumann_adiabatic_edges():
    from power.overheat_protection import (
        _denominator, solve_steady, solve_steady_neumann)

    ny, nx, dx, dy, cool = 32, 40, 0.01, 0.01, 4.0
    # uniform source + adiabatic edges: exact steady state T = q / C
    q = np.full((ny, nx), 12.0)
    t = solve_steady_neumann(q, cool, dx, dy)
    assert np.allclose(t, 12.0 / cool, atol=1e-9)
    # Localized source near the left edge: the whole-sheet balance
    # C * mean(T) == mean(q) must hold with insulated edges.  A strong
    # cooling coefficient is used on purpose: at real h the aluminium
    # sheet is thermally thin (decay length >> plate) and the edge
    # condition would be indistinguishable numerically.
    q2 = np.zeros((ny, nx))
    q2[ny // 2, 3] = 5000.0
    t2 = solve_steady_neumann(q2, 8000.0, dx, dy)
    assert np.all(np.isfinite(t2))
    assert np.isclose(float(t2.mean()), float(q2.mean()) / 8000.0,
                      rtol=1e-9)
    # The opposite (right) edge stays cooler than in the periodic
    # (heat-leaking) solve, which sees that edge as adjacent to the source
    tp = solve_steady(q2, _denominator(nx, ny, dx, dy, 8000.0))
    assert float(t2[:, nx - 1].mean()) < 0.5 * float(tp[:, nx - 1].mean())


def test_led_settings_defaults_merged_into_old_configs():
    from core.settings import (default_led_settings, get_default_settings,
                               _merge_led_settings_defaults)

    s = get_default_settings()
    s["led_settings_s1"] = {"r_ma": 20.0}   # pre-thermal-keys config
    _merge_led_settings_defaults(s, get_default_settings())
    assert s["led_settings_s1"]["r_ma"] == 20.0
    defaults = default_led_settings()
    for key in ("substrate_mm", "thermal_emissivity",
                "thermal_convection_front_pct", "thermal_convection_back_pct",
                "thermal_radiation_front_pct", "thermal_radiation_back_pct",
                "thermal_convection_mult", "thermal_radiation_mult"):
        assert s["led_settings_s1"][key] == defaults[key]


def test_qml_bridge_l_keys_registered():
    """Every bridge.L["..."] literal in the QML sources must resolve in
    i18n.ui_map() — an unregistered key resolves to undefined in QML and
    the label/title renders EMPTY (Qt Settings page regression)."""
    import re

    from backends.qt.bridge import QtBridge
    from core import i18n

    QtBridge._register_qml_keys()
    qml_dir = ROOT / "script" / "backends" / "qt" / "qml"
    pat = re.compile(r'bridge\.L\["([^"\\$]{2,90})"\]')
    used = set()
    for f in qml_dir.rglob("*.qml"):
        used |= set(pat.findall(f.read_text(encoding="utf-8")))
    assert used, "no bridge.L literals found — scan pattern broken?"
    missing = sorted(used - set(i18n.ui_map()))
    assert not missing, f"unregistered bridge.L keys: {missing}"


def test_qt_reveal_slot_column_layout():
    """RevealItem's content slot must size itself with width/height
    bindings, NOT anchors.fill: with anchors the Qt6 positioners (Column)
    nested into the slot stop laying out their children — every Power >
    Settings card piled at y=0 ("blocks lying on each other")."""
    import subprocess

    driver = (
        "import os, sys\n"
        "os.environ['QT_QPA_PLATFORM'] = 'offscreen'\n"
        "from PySide6.QtCore import QObject, QUrl, QTimer\n"
        "from PySide6.QtQml import QQmlApplicationEngine\n"
        "from PySide6.QtWidgets import QApplication\n"
        "app = QApplication(sys.argv[:1])\n"
        "eng = QQmlApplicationEngine()\n"
        "eng.addImportPath(r'{qml}')\n"
        "eng.load(QUrl.fromLocalFile(r'{probe}'))\n"
        "rc = 1\n"
        "if eng.rootObjects():\n"
        "    root = eng.rootObjects()[0]\n"
        "    a = root.findChild(QObject, 'layA')\n"
        "    b = root.findChild(QObject, 'layB')\n"
        "    def go():\n"
        "        if a is None or b is None:\n"
        "            print('LAYOUT FAIL missing cards')\n"
        "            app.exit(1)\n"
        "            return\n"
        "        ya = float(a.property('y')); yb = float(b.property('y'))\n"
        "        ha = float(a.property('height'))\n"
        "        ok = yb > ya + 10 and ha > 20\n"
        "        print('LAYOUT', 'PASS' if ok else 'FAIL', ya, yb, ha)\n"
        "        app.exit(0 if ok else 1)\n"
        "    QTimer.singleShot(700, go)\n"
        "    rc = app.exec()\n"
        "sys.exit(rc)\n"
    ).format(qml=str(ROOT / "script" / "backends" / "qt" / "qml"),
             probe=str(ROOT / "tests" / "qt_reveal_probe.qml"))
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    p = subprocess.run([sys.executable, "-c", driver], capture_output=True,
                       text=True, cwd=ROOT, timeout=120, env=env)
    assert "LAYOUT PASS" in p.stdout, p.stdout + p.stderr
    assert p.returncode == 0, p.stdout + p.stderr


# ----------------------------------------------------------- color wheel host
def test_colorwheel_host_matches_tk_hsv_reference():
    from backends.qt.colorwheel_host import _build_wheel
    from network.wled_color_window import hsv_to_rgb

    img = _build_wheel(512)
    size = 512
    radius = size / 2 - 3
    ok = True
    for ang in (0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330):
        rad = np.radians(ang)
        d_px = radius - 1
        x = size / 2 + d_px * np.cos(rad - np.pi / 2)
        y = size / 2 + d_px * np.sin(rad - np.pi / 2)
        px = img[int(round(y)), int(round(x)), :3].astype(int)
        ref = np.array(hsv_to_rgb(ang, d_px / radius, 255))
        ok &= np.abs(px - ref).max() <= 4
    # saturation blend (center -> white, Tk wheel math)
    for ang in (0, 120, 240):
        rad = np.radians(ang)
        x = size / 2 + radius * 0.5 * np.cos(rad - np.pi / 2)
        y = size / 2 + radius * 0.5 * np.sin(rad - np.pi / 2)
        px = img[int(y), int(x), :3].astype(int)
        ref = np.array(hsv_to_rgb(ang, 0.5, 255))
        ok &= np.abs(px - ref).max() <= 4
    center = img[size // 2, size // 2, :3]
    ok &= bool(np.all(center > 250))
    assert ok, "color wheel drifted from wled_color_window HSV parity"


# ------------------------------------------------------ offscreen live widgets
_PHASE4_PROBE = r"""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtCore import QUrl, QDeadlineTimer
app = QGuiApplication([])
eng = QQmlApplicationEngine()
qml_dir = os.path.join("script", "backends", "qt", "qml")
eng.addImportPath(qml_dir)
probes = []
eng.warnings.connect(lambda errs: probes.extend(e.toString() for e in errs))
eng.load(QUrl.fromLocalFile(sys.argv[1]))
if not eng.rootObjects():
    print("LOAD FAILED: " + "; ".join(probes)); sys.exit(2)
root = eng.rootObjects()[0]
dl = QDeadlineTimer(800)
while not dl.hasExpired():
    app.processEvents()
if not root.property("widgetsOk"):
    print("WIDGETS NOT INSTANTIATED: " + "; ".join(probes)); sys.exit(3)
print("OK phase4 widgets")
sys.exit(0)
"""

_PHASE4_QML = """\
import QtQuick
import QtQuick.Window
import Spectr

Window {
    id: win
    width: 640
    height: 480
    visible: true
    color: Theme.bg
    property bool widgetsOk: false

    Column {
        anchors.centerIn: parent
        spacing: 8
        ColorWheel { width: 96; height: 96 }
        CurveEditor {
            width: 400
            height: 140
            kind: "pq"
            stream: 1
            snap: ({ points: 6, max: 1.0, mode: "rgb",
                     curveMono: [0, 0.2, 0.4, 0.6, 0.8, 1.0] })
        }
    }
    Component.onCompleted: win.widgetsOk = true
}
"""


def test_phase4_widgets_instantiate_offscreen(tmp_path):
    import subprocess

    holder = tmp_path / "p4holder.qml"
    holder.write_text(_PHASE4_QML, encoding="utf-8")
    p = subprocess.run(
        [sys.executable, "-c", _PHASE4_PROBE, str(holder)],
        capture_output=True, text=True, cwd=ROOT, timeout=120,
    )
    assert p.returncode == 0 and "OK phase4 widgets" in p.stdout, \
        (p.stdout + p.stderr)


# ===========================================================================
# Phase 5 guards (roadmap F5.1-F5.4, acceptance 7.5)
# ===========================================================================
# reference re-implementations (straight from mapping/maping.py, no imports)
def ref_rainbow(index, total_colors=2048):
    import colorsys
    hue = (index * 360) // total_colors
    r, g, b = colorsys.hsv_to_rgb(hue / 360.0, 1.0, 1.0)
    return int(r * 255), int(g * 255), int(b * 255)


def ref_redraw_path(segments):
    """Tk redraw_path numbering: first-coverage wins, overlaps unnumbered."""
    numbers = {}
    global_num = 0
    for seg_index, (start, end) in enumerate(segments):
        r1, c1 = start
        r2, c2 = end
        if r1 == r2:
            cells = [(r1, c) for c in
                     (range(c1, c2 + 1) if c1 <= c2 else range(c1, c2 - 1, -1))]
        elif c1 == c2:
            cells = [(r, c1) for r in
                     (range(r1, r2 + 1) if r1 <= r2 else range(r1, r2 - 1, -1))]
        else:
            cells = []
        for (r, c) in cells:
            occupied = any(
                (pr1 == pr2 and r == pr1 and min(pc1, pc2) <= c <= max(pc1, pc2))
                or (pc1 == pc2 and c == pc1 and min(pr1, pr2) <= r <= max(pr1, pr2))
                for pi in range(seg_index)
                for (pr1, pc1), (pr2, pc2) in [segments[pi]])
            if occupied:
                continue
            global_num += 1
            numbers[(r, c)] = global_num
    return numbers


def ref_save_auto_save(rows, cols, cell_size, segments,
                       expecting, temp_start=None):
    """Tk LEDMapper.save_auto_save byte output (same open mode => the same
    newline translation on Windows)."""
    import tempfile

    segments_data = [{"start": [r1, c1], "end": [r2, c2]}
                     for (r1, c1), (r2, c2) in segments]
    data = {
        "rows": int(rows), "cols": int(cols), "cell_size": cell_size,
        "segments": segments_data,
        "expecting_second_point": expecting,
        "temp_segment_start": None,
    }
    if temp_start is not None:
        data["temp_segment_start"] = list(temp_start)
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json",
                                     delete=False, encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        name = f.name
    with open(name, "rb") as f:
        return f.read()


def ref_save_async_text(segments):
    """Tk save_async: per-segment cell dump WITHOUT dedup (overlap repeats)."""
    out = []
    n = 0
    for (r1, c1), (r2, c2) in segments:
        if r1 == r2:
            cells = [(r1, c) for c in
                     (range(c1, c2 + 1) if c1 <= c2 else range(c1, c2 - 1, -1))]
        elif c1 == c2:
            cells = [(r, c1) for r in
                     (range(r1, r2 + 1) if r1 <= r2 else range(r1, r2 - 1, -1))]
        else:
            cells = []
        for r, c in cells:
            n += 1
            out.append(f"{n}: {r},{c}\n")
    return "".join(out)


# F5.1 core parity
def test_rainbow_parity_cycle():
    from mapping.model import get_rainbow_color
    for idx in (0, 1 << 9, 1023, 2047, 2048, 5000):
        assert get_rainbow_color(idx) == ref_rainbow(idx % 2048)
    assert get_rainbow_color(0) == (255, 0, 0)


def test_segment_cells_direction_parity():
    from mapping.model import segment_cells
    assert segment_cells((2, 1), (2, 4)) == [(2, 1), (2, 2), (2, 3), (2, 4)]
    assert segment_cells((2, 4), (2, 1)) == [(2, 4), (2, 3), (2, 2), (2, 1)]
    assert segment_cells((0, 0), (2, 0)) == [(0, 0), (1, 0), (2, 0)]
    assert segment_cells((1, 1), (1, 1)) == [(1, 1)]     # Tk right-click point
    assert segment_cells((0, 0), (1, 1)) == []          # diagonal forbidden


def test_numbering_first_coverage_parity():
    from mapping.model import compute_layout
    cases = [
        [((0, 0), (0, 3)), ((0, 2), (0, 5))],
        [((3, 3), (3, 3))],
        [((0, 0), (4, 0)), ((4, 0), (4, 4)), ((2, 2), (2, 2))],
        [((5, 5), (0, 5)), ((0, 0), (0, 5))],   # upward + westward lines
        [],
    ]
    for segs in cases:
        assert compute_layout(segs)["numbers"] == ref_redraw_path(segs[:])


def _map_core(tmp_path, **kw):
    from mapping.model import MappingCore
    return MappingCore(lambda: str(tmp_path / "mapping_data.json"))


def test_left_click_line_mode_parity(tmp_path):
    c = _map_core(tmp_path)
    assert c.left_click(1, 1) == "anchor"        # Tk: first point, autosave
    assert c.expecting_second_point and c.temp_segment_start == (1, 1)
    data = json.loads((tmp_path / "mapping_data.json").read_text(encoding="utf-8"))
    # Tk class save happens with expecting=True and temp coords on disk
    assert data["expecting_second_point"] is True
    assert data["temp_segment_start"] == [1, 1]
    assert c.left_click(1, 4) == "segment"
    assert c.segments == [((1, 1), (1, 4))]
    assert not c.expecting_second_point
    data = json.loads((tmp_path / "mapping_data.json").read_text(encoding="utf-8"))
    assert data["segments"] == [{"start": [1, 1], "end": [1, 4]}]
    # diagonal second point: Tk leaves expecting False, no segment
    c.left_click(0, 0)
    assert c.left_click(3, 3) == "segment"
    assert len(c.segments) == 1


def test_right_click_point_and_undo_parity(tmp_path):
    c = _map_core(tmp_path)
    assert c.right_click(2, 2) == "point"
    assert c.segments == [((2, 2), (2, 2))]
    c.right_click(2, 5)
    assert c.undo() is True
    assert c.segments == [((2, 2), (2, 2))]
    assert c.undo() is True
    assert c.segments == []
    assert c.undo() is False


def test_reset_deletes_autosave_parity(tmp_path):
    c = _map_core(tmp_path)
    c.right_click(0, 0)
    path = tmp_path / "mapping_data.json"
    assert path.exists()
    c.reset()
    assert not path.exists()
    assert not c.segments
    # next edit recreates it exactly Tk-style
    c.right_click(1, 1)
    data = path.read_bytes()
    assert data == ref_save_auto_save(10, 10, 25, [((1, 1), (1, 1))], False)


def test_autosave_bytes_match_tk_parity(tmp_path):
    """Acceptance: identical autosave file as the Tk mode (byte-compare)."""
    c = _map_core(tmp_path)
    c.left_click(0, 0)
    c.left_click(0, 9)          # row line
    c.left_click(9, 9)
    c.left_click(3, 9)          # column line
    c.right_click(4, 4)
    qt_bytes = (tmp_path / "mapping_data.json").read_bytes()
    tk_bytes = ref_save_auto_save(
        10, 10, 25, [((0, 0), (0, 9)), ((9, 9), (3, 9)), ((4, 4), (4, 4))],
        False)
    assert qt_bytes == tk_bytes


def test_size_and_cell_guards_parity(tmp_path):
    c = _map_core(tmp_path)
    c.right_click(9, 9)
    assert c.set_size(0, 5) is False                 # Tk: <=0 ignored
    assert c.set_size(5, -1) is False
    assert c.set_size("x", 5) is False               # ValueError path
    assert c.set_size(5, 5) is True
    c.left_click(0, 0)                               # pending anchor...
    c.set_size(7, 7)                                 # Tk clears it on resize
    assert not c.expecting_second_point
    assert c.segments == [((9, 9), (9, 9))]          # segments survive resize
    assert c.set_cell_size(0) is False
    assert c.set_cell_size(18) is True
    assert c.cell_size == 18


def test_export_matches_tk_save_async_parity(tmp_path):
    c = _map_core(tmp_path)
    c.left_click(0, 0)
    c.left_click(0, 2)           # 3 cells
    c.left_click(0, 2)
    c.left_click(2, 2)           # overlap at (0,2) counts
    assert c.export() == ref_save_async_text(c.segments)
    assert c.export().startswith("1: 0,0\n2: 0,1\n3: 0,2\n4: 0,2\n5: 1,2\n")


def test_import_autofits_grid_to_file(tmp_path):
    c = _map_core(tmp_path)
    c.set_size(10, 10)
    n = c.import_text("3: 1,2\n1: 0,0\nbadline\n2: 9,9\n7: 99,99\n")
    # grid auto-fits to the file bounding box: (99,99) no longer dropped
    assert n == 4
    assert c.segments == [((0, 0), (0, 0)), ((9, 9), (9, 9)),
                          ((1, 2), (1, 2)), ((99, 99), (99, 99))]
    assert c.rows == 100 and c.cols == 100
    data = json.loads((tmp_path / "mapping_data.json").read_text(encoding="utf-8"))
    assert len(data["segments"]) == 4
    assert data["rows"] == 100 and data["cols"] == 100


def test_import_autofit_shrinks_and_keeps_size_when_empty(tmp_path):
    c = _map_core(tmp_path)
    c.set_size(50, 50)
    assert c.import_text("1: 0,0\n2: 4,7\n") == 2
    assert c.rows == 5 and c.cols == 8          # shrinks to the file's box
    assert c.import_text("") == 0               # empty file keeps the size
    assert c.rows == 5 and c.cols == 8
    assert c.segments == []
    assert c.import_text("1: -1,0\n") == 0      # negatives unpicklable


def test_import_then_autosave_roundtrip_sized(tmp_path):
    c = _map_core(tmp_path)
    c.import_text("1: 2,6\n")
    c2 = _map_core(tmp_path)
    assert c2.load_auto() is True
    assert c2.rows == 3 and c2.cols == 7
    assert c2.segments == [((2, 6), (2, 6))]


def test_reload_roundtrip(tmp_path):
    c = _map_core(tmp_path)
    c.left_click(0, 0)
    c.left_click(5, 0)
    c.right_click(5, 5)
    c2 = _map_core(tmp_path)
    assert c2.load_auto() is True
    assert c2.rows == 10 and c2.cols == 10
    assert c2.segments == [((0, 0), (5, 0)), ((5, 5), (5, 5))]


# F5.2 MappingModel (Qt proxy) — qapp keeps the Qt meta-object world alive
def _map_model(tmp_path, qapp):
    from backends.qt.mapping_host import MappingModel
    toasts = []
    return MappingModel(toast=lambda t, tone: toasts.append((t, tone)),
                        path_provider=lambda: str(
                            tmp_path / "mapping_data.json")), toasts


def test_model_snapshot_and_palette(qapp, tmp_path):
    m, _toasts = _map_model(tmp_path, qapp)
    m.leftClick(0, 0)
    m.leftClick(0, 4)
    snap = m.snapshot()
    assert snap["rows"] == 10 and snap["cols"] == 10
    assert snap["pending"] is False
    assert snap["segments"] == [[0, 0, 0, 4]]
    assert snap["ledCount"] == 5
    assert len(snap["cells"]) == 5
    assert {c["n"]: (c["r"], c["c"]) for c in snap["cells"]}[1] == (0, 0)
    pal = m.palette()
    assert len(pal) == 2048
    assert pal[0] == "#ff0000"
    r1, g1, b1 = ref_rainbow(1)
    assert pal[1] == f"#{r1:02x}{g1:02x}{b1:02x}"


def test_model_emits_and_autoload_once(qapp, tmp_path):
    from PySide6.QtCore import QCoreApplication

    seed = _map_core(tmp_path)
    seed.right_click(1, 1)
    seed.left_click(0, 0)
    seed.left_click(0, 3)     # shared autosave file now holds two segments

    m, _toasts = _map_model(tmp_path, qapp)   # fresh page model (blank state)
    fired = []
    m.mappingChanged.connect(lambda: fired.append(1))
    assert m.autoLoad() is True            # restores the shared session
    assert m.core.segments == [((1, 1), (1, 1)), ((0, 0), (0, 3))]
    assert fired
    assert m.autoLoad() is False           # one-shot per process (F5.1)
    m.rightClick(2, 2)
    assert len(fired) >= 2
    QCoreApplication.processEvents()


def test_model_reset_toast_save_load(qapp, tmp_path):
    m, toasts = _map_model(tmp_path, qapp)
    assert m.saveTo(str(tmp_path / "m.txt")) is False   # empty ("No defined segments!")
    m.rightClick(3, 3)
    p = str(tmp_path / "m.txt")
    assert m.saveTo(p) is True
    assert Path(p).read_text(encoding="utf-8") == "1: 3,3\n"
    m2, toasts2 = _map_model(tmp_path, qapp)
    assert m2.loadFrom(p) is True
    assert m2.core.segments == [((3, 3), (3, 3))]
    m2.reset()
    assert any("reset" in t.lower() for t, _ in toasts2)


def test_bridge_forwarders_lazy_model(qapp, tmp_path):
    from backends.qt.bridge import QtBridge
    from backends.qt.mapping_host import MappingModel
    from state.events import EventBus
    from state.ui_state import UiStateModel

    class A:
        pass
    b = QtBridge(A(), EventBus(), UiStateModel(), None, None)
    assert b.mapping is None                    # lazy until first use
    model = MappingModel(path_provider=lambda: str(tmp_path / "md.json"))
    b.attachMapping(model)                      # inject tmp path (repo clean)
    b.mapRightClick(1, 2)
    snap = b.mapSnapshot()
    assert snap["segments"] == [[1, 2, 1, 2]]
    assert b.mapCollision(1, 0, 1, 1) is False   # segment (1,0)-(1,1) is free
    assert b.mapCollision(1, 0, 1, 2) is True    # reaches the occupied cell
    assert b.mapUndo() is True
    assert len(b.mapPalette()) == 2048


# F5.3 PS3: float preview singleton churn
class _App:
    def __init__(self):
        self.preview_enabled = False
        self.preview2_enabled = False
        self.stream1_enabled = True
        self.stream2_enabled = True


def test_float_open_churn_x50_ps3():
    from facade.preview_service import PreviewService
    PreviewService.reset()
    app = _App()
    svc = PreviewService.get(app, bus=None, state=None)
    open_reqs = []
    # emulate QML: bridge.floatOpen -> set_enabled(True) + float_requested;
    # then (if the request is new) the window opens and registers itself.
    for i in range(50):
        host = ("dock", "float", "both")[i % 3]
        svc.set_host(1, host)
        stream = (i % 2) + 1
        svc.set_enabled(stream, True)
        open_reqs.append(stream)
        created = svc.register_float(stream, f"win-{stream}")
        if created:
            # window closed X -> hide + flag off (PS3 parity)
            svc.on_float_closed(stream, f"win-{stream}")
        else:
            svc.unregister_float(stream, None)
    assert svc.windows(1) == [] or len(svc.windows(1)) == 1
    assert svc.windows(2) == [] or len(svc.windows(2)) == 1
    assert len(svc._listeners) == 0
    PreviewService.reset()


def test_float_close_stops_flag_ps3():
    from facade.preview_service import PreviewService
    PreviewService.reset()
    app = _App()
    svc = PreviewService.get(app)
    win = "qf-1"
    svc.set_enabled(1, True)
    assert svc.register_float(1, win) is True
    assert svc.register_float(1, win) is False          # second open = raise
    assert svc.is_enabled(1)
    svc.on_float_closed(1, win)                          # X -> hide + off
    assert not svc.is_enabled(1)
    assert svc.windows(1) == []
    PreviewService.reset()


# F5.4 sink abstraction: single active transport
class _FakeCv2:
    def __init__(self):
        self.error = type("CvError", (Exception,), {})
        self.WINDOW_NORMAL = 1
        self.WINDOW_KEEPRATIO = 2
        self.WND_PROP_TOPMOST = 3
        self.WND_PROP_VISIBLE = 4
        self.INTER_AREA = 5
        self.imshows = []
        self.destroyed = []
        self.closed = False
        import numpy as _np
        self._np = _np

    def namedWindow(self, name, flags=0):
        self.closed = False

    def destroyWindow(self, name):
        self.destroyed.append(name)

    def setWindowProperty(self, *a):
        pass

    def resizeWindow(self, *a):
        pass

    def resize(self, img, size, interpolation=0):
        return self._np.zeros((size[1], size[0], 3), dtype=self._np.uint8)

    def getWindowProperty(self, name, prop):
        return 0 if self.closed else 1

    def imshow(self, name, img):
        if self.closed:
            raise self.error("closed")
        assert img.dtype == self._np.uint8
        self.imshows.append(name)

    def waitKey(self, ms):
        return -1


class _LoopApp:
    def __init__(self, q):
        self.running = True
        self.preview_enabled = True
        self.preview2_enabled = True
        self.stream1_enabled = True
        self.preview_host = "tk"
        self.preview_queue = q
        self.preview_count = 0
        self.preview_delay_ms = 0.0


def test_sink_flip_single_consumer(tmp_path, monkeypatch):
    """Qt mode must leave no HighGUI window and never consume the queue."""
    import queue

    fake = _FakeCv2()
    monkeypatch.setitem(sys.modules, "cv2", fake)

    q = queue.Queue()
    app = _LoopApp(q)
    from image.preview_s1 import run_preview_loop

    t = threading.Thread(target=run_preview_loop, args=(app, None), daemon=True)
    t.start()
    for _ in range(3):
        q.put(np.zeros((8, 8, 3), dtype=np.uint8))
        time.sleep(0.06)
    assert fake.imshows, "HighGUI should present in tk mode"
    shows_tk = len(fake.imshows)

    app.preview_host = "qt"                     # boot() flips the host
    # the loop re-checks the host after its blocking get(timeout=1.0) expires
    deadline = time.time() + 2.5
    while "Preview" not in fake.destroyed and time.time() < deadline:
        time.sleep(0.05)
    assert "Preview" in fake.destroyed           # silent teardown (S4)
    frozen = len(fake.imshows)
    for _ in range(3):
        q.put(np.zeros((8, 8, 3), dtype=np.uint8))
        time.sleep(0.06)
    time.sleep(0.25)
    # Qt owns the queue in qt mode: the loop neither presents nor consumes —
    # all new frames stay queued for the (single) Qt pump consumer.
    assert len(fake.imshows) == frozen == shows_tk
    assert q.qsize() == 3
    assert app.preview_count == shows_tk
    app.running = False
    app.preview_enabled = False
    t.join(timeout=3.0)
    assert not t.is_alive()


def test_sink_selection():
    from image.preview_sinks import HighGUISink, QtSink, sink_for

    class A:
        preview_host = "qt"
    assert isinstance(sink_for(A(), 1), QtSink)

    class B:
        preview_host = "tk"
    sinks = {}
    s1 = sink_for(B(), 1, sinks)
    s1b = sink_for(B(), 1, sinks)
    assert isinstance(s1, HighGUISink) and s1 is s1b   # loop-owned cached sink


# static QML / wiring guards (phase 5)
def test_mapping_page_wired_into_pagestack():
    src = (QML / "PageStack.qml").read_text(encoding="utf-8")
    assert '"mapping": "pages/Mapping.qml"' in src
    page = (QML / "pages" / "Mapping.qml").read_text(encoding="utf-8")
    assert 'property string pageId: "mapping"' in page
    assert 'property string phase: "5"' in page
    assert "MappingEditor" in page


def test_mapping_editor_parity_hooks():
    ed = (QML / "pages" / "partials" / "MappingEditor.qml").read_text(encoding="utf-8")
    # Python is the single source of truth for numbering/collision
    assert "mapLeftClick" in ed and "mapRightClick" in ed
    assert "mapCollision" in ed
    assert "PinchArea" in ed                    # handlers absent, V2
    assert "pal[" in ed                          # 2048-shade rainbow indices
    page = (QML / "pages" / "Mapping.qml").read_text(encoding="utf-8")
    assert "onMappingChanged" in page and "mapAutoLoad" in page
    assert "mapUndo" in page and "mapSaveViaDialog" in page


def test_preview_feed_pump_gate_and_float_f53():
    feed = (QML / "Spectr" / "widgets" / "PreviewFeed.qml").read_text(encoding="utf-8")
    assert "feedActive" in feed                  # PS5 registration
    assert "fillModeIdx" in feed                 # F5.3 scale modes
    dock = (QML / "PreviewDock.qml").read_text(encoding="utf-8")
    assert "visible: dock.visibleDock" in dock   # hidden dock unregisters
    win = (QML / "PreviewWindow.qml"
           if (QML / "PreviewWindow.qml").exists()
           else QML / "PreviewFloatWindow.qml").read_text(encoding="utf-8")
    assert "fullscreen" in win.lower()
    assert "fps" in win
    assert "scaleMode" in win
    assert "cycleScale" in win


# ===========================================================================
# Hot-swap stability guard (roadmap section 9, F6.6 skeleton).
# enable with RUN_SWAP=1 once backends.qt can boot.
# ===========================================================================
SWAP_CYCLE = r"""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", os.environ.get("SWAP_QPA", "offscreen"))
here = sys.argv[1]
sys.path.insert(0, here)
import tkinter as tk
from main import GPUCaptureApp

cycles = int(os.environ.get("SWAP_CYCLES", "8"))
root = tk.Tk(); root.withdraw()
app = GPUCaptureApp(root); root.update()
from facade.switcher import UiSwitcher, backend_available
if not backend_available("pyside6"):
    print("SKIP-NO-QT"); raise SystemExit(11)  # Phase 2+ gate
from state ui_state import UiStateModel  # noqa  (placeholder until wiring)
raise SystemExit(0)
"""


@pytest.mark.swap
def test_swap_cycles_exit_zero():
    if os.environ.get("RUN_SWAP") != "1":
        pytest.skip("set RUN_SWAP=1 to run hot-swap stress")
    root = os.path.dirname(os.path.abspath(__file__))
    script = os.path.join(ROOT, "script")
    cycle_src = SWAP_CYCLE.replace("state ui_state", "state.ui_state")
    import subprocess

    p = subprocess.run(
        [sys.executable, "-c", cycle_src, script],
        capture_output=True, text=True, timeout=600,
    )
    if p.returncode == 11 or "SKIP-NO-QT" in (p.stdout or ""):
        pytest.skip("Qt backend not available yet (Phase 2+)")
    assert p.returncode == 0, (
        f"swap stress crashed rc={p.returncode}\nstdout:\n{p.stdout}\nstderr:\n{p.stderr}"
    )
