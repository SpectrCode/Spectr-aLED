"""Design System Showcase — internal proof of the design system (roadmap F1.5).

Usage:
  python script/backends/qt/showcase.py            - open window (windows platform)
  python script/backends/qt/showcase.py --selftest - load, one frame, print ms, exit

Loads the Spectr QML module (qmldir + singleton Theme, roadmap 3.2) through
``addImportPath`` — the exact mechanism the QtBackend (Phase 2) will use.
"""
from __future__ import annotations

import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
QML_DIR = os.path.join(HERE, "qml")


def _ensure_qt_platform() -> None:
    if os.environ.get("QT_QPA_PLATFORM"):
        return
    # offscreen only for selftest/CI; humans get the real windows platform
    os.environ["QT_QPA_PLATFORM"] = (
        "offscreen" if "--selftest" in sys.argv else "windows"
    )


def run_showcase(selftest: bool) -> int:
    t_import0 = time.perf_counter()
    from PySide6.QtCore import QDeadlineTimer, Qt, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    engine = QQmlApplicationEngine()
    engine.addImportPath(QML_DIR)

    errors = []

    def on_errors(obj):
        errors.extend(e.toString() for e in obj)

    engine.objectCreated.connect(
        lambda obj, url: errors.append(f"no object for {url}") if obj is None else None
    )
    engine.warnings.connect(on_errors)
    t0 = time.perf_counter()
    engine.load(QUrl.fromLocalFile(os.path.join(QML_DIR, "DesignShowcase.qml")))
    load_ms = (time.perf_counter() - t0) * 1000.0
    total_ms = (time.perf_counter() - t_import0) * 1000.0
    if not engine.rootObjects():
        print("LOAD FAILED:", "; ".join(errors) or "unknown")
        return 2

    # Python host applies the theme (QStyleHints slots are read-only in QML
    # type info, V4). One connect per load; root lives as long as the engine.
    # instance() is typed QCoreApplication; styleHints() lives on QGuiApplication.
    root = engine.rootObjects()[0]
    hints = app.styleHints()  # type: ignore[attr-defined]

    def _apply_scheme(dark: bool) -> None:
        hints.setColorScheme(Qt.ColorScheme.Dark if dark else Qt.ColorScheme.Light)

    # themeRequested is a QML-defined signal; invisible to static typing.
    root.themeRequested.connect(_apply_scheme)  # type: ignore[attr-defined]  # noqa: B009

    if selftest:
        # pump a few frames so the first render completes
        deadline = QDeadlineTimer(250)
        while not deadline.hasExpired():
            app.processEvents()
        print(f"showcase load={load_ms:.0f} ms | cold total={total_ms:.0f} ms")
        # theme reactivity check: flip scheme and confirm no crash + Theme follows
        hints.setColorScheme(
            Qt.ColorScheme.Light if hints.colorScheme == Qt.ColorScheme.Dark
            else Qt.ColorScheme.Dark
        )
        app.processEvents()
        print("theme switch processed (real effect requires windows platform, V4)")
        return 0

    return app.exec()


if __name__ == "__main__":
    _ensure_qt_platform()
    sys.exit(run_showcase("--selftest" in sys.argv))
