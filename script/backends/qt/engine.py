"""Persistent Qt engine layer (roadmap F2.1, T3, V13).

QApplication and QQmlApplicationEngine are created EXACTLY ONCE per process
and never destroyed: rebuilding the engine inside a live Tk session
reproduces 0xC0000005 on the second swap cycle (roadmap V13/V18). Every
later activation is show()/hide() of the same window.
"""

from __future__ import annotations

import os
import sys

QML_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qml")

_qapp = None
_engine = None
_shell_window = None
_keepalive: dict = {}
_dpi_handler_installed = False
_fonts_registered = False

FONTS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "resources", "fonts")


def register_bundled_fonts(app=None):
    """D0.3: load every *.ttf/*.otf dropped into script/resources/fonts via
    QFontDatabase.addApplicationFont, so Theme.fontFamily ("Inter") resolves
    without a system install. Missing dir/files is a silent no-op — the Theme
    fallback chain (Segoe UI, Consolas) covers it. Idempotent."""
    global _fonts_registered
    if _fonts_registered:
        return []
    _fonts_registered = True
    loaded = []
    if not os.path.isdir(FONTS_DIR):
        return loaded
    try:
        from PySide6.QtGui import QFontDatabase
    except Exception:
        return loaded
    for fn in sorted(os.listdir(FONTS_DIR)):
        if not fn.lower().endswith((".ttf", ".otf")):
            continue
        path = os.path.join(FONTS_DIR, fn)
        try:
            fid = QFontDatabase.addApplicationFont(path)
            if fid >= 0:
                loaded.append(fn)
        except Exception:
            continue
    if loaded:
        print(f"[OK] bundled fonts registered: {', '.join(loaded)}")
    return loaded


def _install_dpi_warning_filter():
    """Suppress only Qt's known-benign notices (the DPI line and the
    C++ QQuickPinchArea ``enabled`` override notice); forward every
    other Qt message to stderr exactly as the default handler would.

    This interpreter is already PER_MONITOR (v1) DPI-aware at start and the
    OS refuses the upgrade to PER_MONITOR_AWARE_V2 that Qt 6 requests by
    default, so ``qt.qpa.window`` prints, during every QApplication
    construction::

        SetProcessDpiAwarenessContext() failed: ... (access denied)

    As roadmap V28 notes it is harmless here (the app renders correctly at
    PMv1) and unfixable from Python. Qt's own "silence a category" API is
    not exposed in this PySide6 build (no QLoggingCategory.filterRules), so
    the surgical filter is installed as a message handler that drops that
    one exact line and re-emits every other Qt message in exactly Qt's
    default context-aware format (``file:line:`` when the context has a
    location, else ``category:``) — so nothing else about the output
    changes. This is a pure observer: it cannot trigger a QML error, only
    filter already-emitted messages.
    """
    global _dpi_handler_installed
    if _dpi_handler_installed:
        return
    try:
        from PySide6.QtCore import qInstallMessageHandler
    except Exception:
        return

    marker = "SetProcessDpiAwarenessContext() failed:"
    # QQuickPinchArea redeclares the inherited C++ `enabled` member, so the QML
    # property-cache build prints "Member enabled of the object QQuickPinchArea
    # overrides a member of the base object". This is an upstream Qt-internal
    # notice emitted every time a PinchArea is first instantiated — harmless
    # and not fixable from the QML side (no QML-side rename is possible for a
    # C++-side member). Drop it like the DPI notice.
    pinch_marker = "Member enabled of the object QQuickPinchArea"

    def _handler(msg_type, log_context, message):
        text = message if isinstance(message, str) else str(message)
        if marker in text or pinch_marker in text:
            return    # known-benign: DPI notice (V10/V28) / C++ QQuickPinchArea `enabled`
        # Replicate Qt's default log context formatting so re-emitted
        # messages look identical to Qt's own output for the same event.
        prefix = ""
        try:
            loc_file = getattr(log_context, "file", "") or ""
            loc_line = getattr(log_context, "line", 0)
            if loc_file and loc_line:
                prefix = f"{loc_file}:{loc_line}: "
            else:
                cat = getattr(log_context, "category", "") or ""
                # Qt's default handler prints no prefix for the "default"
                # category — match that exactly (only named categories get
                # a "category: " prefix by default).
                prefix = f"{cat}: " if cat and cat != "default" else ""
        except Exception:
            prefix = ""
        sys.stderr.write(prefix + text + "\n")   # else: exactly Qt's default

    try:
        qInstallMessageHandler(_handler)
        _dpi_handler_installed = True    # set only after a successful install
    except Exception:
        pass


def ensure_qt(context_properties=None, argv=None, initial_scheme=None):
    """Idempotent: create QApplication + QQmlApplicationEngine + Shell.qml
    once, then return them. Repeated calls never rebuild anything (T3).

    context_properties: {name: value} injected before Shell.qml is loaded;
    Shell.qml binds against the QtBridge through the "bridge" name.

    initial_scheme: "dark" | "light" | "system" — applied to
    QStyleHints BEFORE Shell.qml loads, so the Theme.qml singleton
    reads the correct colorScheme on first creation (the Theme colors
    are bound from Application.styleHints.colorScheme at singleton
    instantiation time; setting it later would require the readonly
    bindings to re-evaluate, which is not guaranteed at that point).
    """
    global _qapp, _engine, _shell_window
    if _engine is not None:
        return _qapp, _engine, _shell_window

    # Install BEFORE QApplication: the DPI warning is printed while the
    # platform plugin initialises inside the QApplication constructor.
    _install_dpi_warning_filter()

    # QApplication (not QGuiApplication): QSystemTrayIcon / QFileDialog need
    # the widgets platform layer (F2.6 tray, phase-3 dialogs).
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(argv or [])

    # D0.3: bundled fonts must be registered BEFORE Shell.qml instantiates
    # any Text with Theme.fontFamily.
    register_bundled_fonts(app)

    # Apply the persisted theme (if provided) BEFORE the QML graph is
    # instantiated so Theme.qml's singleton sees the correct scheme at
    # its first read. Without this, the OS default (often Light on
    # Windows) leaks into the Theme colors even for users who set Dark.
    if initial_scheme in ("dark", "light", "system"):
        try:
            from PySide6.QtCore import Qt
            scheme = {"dark": Qt.ColorScheme.Dark,
                      "light": Qt.ColorScheme.Light,
                      "system": Qt.ColorScheme.Unknown}[initial_scheme]
            app.styleHints().setColorScheme(scheme)
        except Exception:
            pass

    engine = QQmlApplicationEngine()

    # Context properties do not own the Python wrapper: keep references
    # module-level so the bridge is never garbage-collected (known PySide
    # ownership pitfall with setContextProperty).
    for name, value in dict(context_properties or {}).items():
        _keepalive[name] = value
        engine.rootContext().setContextProperty(name, value)

    engine.addImportPath(QML_DIR)

    errors: list[str] = []
    engine.warnings.connect(lambda objs: errors.extend(o.toString() for o in objs))
    engine.load(QUrl.fromLocalFile(os.path.join(QML_DIR, "Shell.qml")))
    if not engine.rootObjects():
        raise RuntimeError("Shell.qml failed to load: " + "; ".join(errors))

    _qapp = app
    _engine = engine
    _shell_window = engine.rootObjects()[0]
    return _qapp, _engine, _shell_window


def get_qt():
    return _qapp, _engine, _shell_window
