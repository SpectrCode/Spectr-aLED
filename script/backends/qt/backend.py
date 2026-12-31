"""QtBackend — UiBackend implementation over the persistent Qt layer
(roadmap F2.1, 3.3).

Key contract differences from TkBackend (V13/T3):
  * boot() is IDEMPOTENT: ensure_qt() creates QApplication + engine + the
    Shell window exactly once per process;
  * suspend() is hide() ONLY — the engine/QML graph is never destroyed.
"""

from __future__ import annotations

import os
from typing import Any

from state.events import EventBus, get_bus


def qt_importable() -> bool:
    try:
        import PySide6.QtQml  # noqa: F401
        return True
    except Exception:
        return False


# Emergency styling for the tray popup: used ONLY when runtime token
# resolution fails. Midnight-dark base, deliberately dependency-free, so a
# tray right-click can never render the native LIGHT Windows menu.
_TRAY_FALLBACK_QSS = """
QMenu { background-color: #24283b; border: 1px solid #414868;
        border-radius: 12px; padding: 6px; min-width: 216px;
        color: #c0caf5; font-size: 13px; }
QMenu::item { background: transparent; color: #777c9e;
              padding: 7px 16px; border-radius: 6px; }
QMenu::item:selected { background: #2f3349; color: #c0caf5; }
QMenu::separator { height: 1px; background: #414868; margin: 5px 6px; }
"""


def _TRAY_FALLBACK_PALETTE():  # noqa: N802 (constant-style name)
    from PySide6.QtGui import QColor, QPalette
    pal = QPalette()
    bg, tx = QColor("#24283b"), QColor("#c0caf5")
    for role in (QPalette.Window, QPalette.Base, QPalette.AlternateBase,
                 QPalette.Button, QPalette.ToolTipBase):
        pal.setColor(role, bg)
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText,
                 QPalette.ToolTipText):
        pal.setColor(role, tx)
    pal.setColor(QPalette.Highlight, QColor("#2f3349"))
    pal.setColor(QPalette.HighlightedText, tx)
    return pal


# Rail night artwork (NavRail.qml railNightArt) shared by every tray popup:
# rasterized by the menu itself, cached process-wide like the QML Image cache.
_RAIL_ART = None
_RAIL_ART_RESOLVED = False
_TRAY_MENU_CLASS = None


def _rail_night_art():
    """QSvgRenderer for the rail's night backdrop (cached; None when the
    artwork or QtSvg is unavailable -> the popup keeps the flat glass look)."""
    global _RAIL_ART, _RAIL_ART_RESOLVED
    if _RAIL_ART_RESOLVED:
        return _RAIL_ART
    _RAIL_ART_RESOLVED = True
    try:
        from PySide6.QtSvg import QSvgRenderer
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "qml", "art", "rail-night.svg")
        if os.path.exists(path):
            art = QSvgRenderer(path)
            _RAIL_ART = art if art.isValid() else None
    except Exception:
        _RAIL_ART = None
    return _RAIL_ART


# Tray popup icons = the very SVGs the NavRail buttons use (qml/icons,
# drawn white, recolored at raster time -> same vectors as AppIcon).
_TRAY_PAGE_ICONS = {
    "capture": "camera", "sdr": "sdr", "hdr": "hdr", "gamma": "contrast",
    "hdrpq": "wave", "calibration": "gauge-high", "mapping": "grid",
    "wled": "wifi", "power": "bolt", "settings": "gear", "info": "info",
}
_TRAY_EXIT_ICON = "power"
_TRAY_ICON_PX = 18   # NavButton icon 22 on a 44px row scaled to a 27px menu row
# Text indent that leaves the icon column free: the icons are NOT QAction
# icons (a QSS icon-size is a SQUARE slot - a widened one inflates the row,
# and Qt rescales arbitrary pixmaps to the 16px default) - they are painted
# by _TrayGlassMenu right where QSS leaves room, so the row height stays
# byte-identical to the iconless original.
_TRAY_ICON_COL = 37
_TRAY_ICON_RENDERERS: dict = {}
_TRAY_ICON_CACHE: dict = {}
_TRAY_GAP_CACHE: dict = {}


def _tray_icon_left():
    """x of the painted 18px icon box that makes edge->icon == icon->text:
    measure where the real QSS puts the text ink (green probe glyph on the
    exact sheet), then center the box between the window frame and that x:
    text - (x + 18) == x - 1  =>  x = (text - 17) / 2. Cached."""
    if "x" in _TRAY_GAP_CACHE:
        return _TRAY_GAP_CACHE["x"]
    x = 14
    try:
        from PySide6.QtWidgets import QMenu
        probe = QMenu()
        probe.setStyleSheet(
            "QMenu { background-color: #24283b; border: 1px solid #000000;"
            " padding: 6px; min-width: 216px; }"
            f" QMenu::item {{ padding: 7px 16px 7px {_TRAY_ICON_COL}px;"
            " color: #00ff00; }")
        probe.addAction("MMMMMMMMMMMMMMMM")
        g = probe.actionGeometry(probe.actions()[0])
        img = probe.grab().toImage()
        row = g.center().y()
        cols = [c for c in range(g.left(), img.width())
                if img.pixelColor(c, row).green() > 200
                and img.pixelColor(c, row).red() < 120]
        if cols:
            x = max(7, (cols[0] - _TRAY_ICON_PX + 1) // 2)
    except Exception:
        x = 14
    _TRAY_GAP_CACHE["x"] = int(x)
    return int(x)


def _tray_icon_pm(name, color, dpr=1.0):
    """Rasterize one rail SVG icon (white art) tinted to `color`, cached per
    (name, color, dpr); None when the svg or QtSvg is unavailable."""
    try:
        key = (name, color, round(float(dpr), 3))
        if not name:
            return None
        pm = _TRAY_ICON_CACHE.get(key)
        if pm is not None:
            return pm
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QColor, QPainter, QPixmap
        from PySide6.QtSvg import QSvgRenderer
        renderer = _TRAY_ICON_RENDERERS.get(name)
        if renderer is None and name not in _TRAY_ICON_RENDERERS:
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "qml", "icons", f"{name}.svg")
            r = QSvgRenderer(path) if os.path.exists(path) else None
            renderer = r if (r is not None and r.isValid()) else None
            _TRAY_ICON_RENDERERS[name] = renderer
        if renderer is None:
            return None
        side = max(1, int(round(_TRAY_ICON_PX * max(0.1, float(dpr)))))
        pm = QPixmap(side, side)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        renderer.render(p, QRectF(0.0, 0.0, float(side), float(side)))
        # white vector -> tint, preserving anti-aliased coverage
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)
        p.fillRect(pm.rect(), QColor(color))
        p.end()
        pm.setDevicePixelRatio(max(0.1, float(dpr)))
        _TRAY_ICON_CACHE[key] = pm
        return pm
    except Exception:
        return None


def _tray_menu_class():
    """Lazily build (and cache) the tray popup QMenu subclass. Lazy because
    backend.py must stay importable without PySide6 installed."""
    global _TRAY_MENU_CLASS
    if _TRAY_MENU_CLASS is not None:
        return _TRAY_MENU_CLASS
    import math
    import random
    from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
    from PySide6.QtGui import (QColor, QLinearGradient, QPainter, QPainterPath,
                               QPixmap)
    from PySide6.QtWidgets import QMenu

    class _TrayGlassMenu(QMenu):
        """Tray popup that paints NavRail's exact surface behind its items:
        the rail glass fill (Shell.qml binds the rail to bgElevated @ 0.88
        while backdrop+glass_bars are on) and, with shell.page_shaders on,
        the same rail-night artwork + legibility scrims + falling snow as
        NavRail.qml. The card fill is painted here (not in the QSS) so the
        artwork sits ABOVE it - identical stacking to the rail; the QSS keeps
        border + item states, which super().paintEvent draws on top."""

        # Shell.qml: Qt.alpha(Theme.bgElevated, 0.88)
        FILL_ALPHA = 224
        # NavRail.qml scrims: rgb(11,13,24) vertical + rgb(9,12,22) horizontal
        SCRIM_V = ((0.0, 77), (0.45, 77), (0.72, 128), (1.0, 153))
        SCRIM_H = ((0.0, 153), (0.58, 71), (1.0, 5))

        def __init__(self, title="", parent=None):
            super().__init__(title, parent)
            self._fill = QColor("#24283b")
            self._radius = 12.0
            self._custom_bg = False
            self._shader_fx = False
            self._motion = True
            self._art = None
            self._art_key = None
            self._art_pm = None
            # rail block divider (the 1px Theme.border strip the rail puts
            # above the action/toggle groups) + the NavButton state pill
            self._divider = None
            self._divider_color = QColor("#414868")
            self._pill = QColor("#2f3349")
            self._r_in = 6.0
            # rail SVG icons, painted (NOT QAction icons: a QSS icon-size is
            # a square slot that inflates the row - painting keeps the
            # original vertical pitch): {action: icon name} + the current
            # (normal, active, disabled) tints and the calibrated box x
            self._icons = {}
            self._icon_colors = ("#777c9e", "#c0caf5", "#414868")
            self._icon_left = 14
            # per-page identity (NavButton.washColor): {action: page id} +
            # {page: accent hex} - the hovered row wears the rail ACTIVE
            # state: bgHover pill + accentWash + accent-tinted icon
            self._pages = {}
            self._accents = {}
            rng = random.Random()
            # r1/r2/r3 mirror NavRail's flake parameters (x fraction, fall
            # phase/opacity, size/speed); ph/ph2 are the per-flake animation
            # phases QML bakes into its lead-in/duration
            self._flakes = [[rng.random(), rng.random(), rng.random(),
                             rng.random(), rng.random()] for _ in range(70)]
            self._clock = QElapsedTimer()
            self._timer = QTimer(self)
            self._timer.setInterval(33)
            self._timer.timeout.connect(self.update)

        # ---------------------------------------------------------------- look
        def set_look(self, fill, radius, shader_fx, motion, art,
                     divider=None, pill=None, r_in=6.0, custom=True):
            """Apply the rail-matched look (called on every open via
            _apply_tray_look, so live preset/theme/flag changes follow)."""
            self._custom_bg = bool(custom) and fill is not None
            self._shader_fx = (self._custom_bg and bool(shader_fx)
                               and art is not None and art.isValid())
            self._fill = QColor(fill) if fill is not None else self._fill
            self._radius = float(radius)
            self._motion = bool(motion)
            self._art = art if self._shader_fx else None
            self._art_key = None
            self._divider_color = QColor(divider) if divider is not None \
                else self._divider_color
            self._pill = QColor(pill) if pill is not None else self._pill
            self._r_in = float(r_in)
            self._sync_timer()
            self.update()

        def set_divider(self, action) -> None:
            """The separator QAction whose row hosts the rail-style
            full-width strip (painted over the inset QSS line)."""
            self._divider = action

        def set_icons(self, mapping, colors, icon_left,
                      pages=None, accents=None) -> None:
            """{action: svg name} + (normal, active, disabled) tints and the
            calibrated icon-box x; repainted with every restyle. pages =
            {action: page id}, accents = {page id: accent hex} drive the
            rail-active hover identity (accentWash + accent icon)."""
            self._icons = dict(mapping or {})
            self._icon_colors = tuple(colors) if colors else \
                self._icon_colors
            self._icon_left = int(icon_left)
            self._pages = dict(pages or {})
            self._accents = dict(accents or {})
            self.update()

        def _accent_of(self, act):
            """NavButton.washColor: per-page section accent, Theme.accent
            for non-page rows ('' key); None when unknown."""
            return self._accents.get(self._pages.get(act, ""))

        def _sync_timer(self) -> None:
            run = (self.isVisible() and self._custom_bg
                   and self._shader_fx and self._motion)
            if run and not self._timer.isActive():
                if not self._clock.isValid():
                    self._clock.start()
                self._timer.start()
            elif not run:
                self._timer.stop()

        def showEvent(self, event):
            super().showEvent(event)
            self._sync_timer()

        def hideEvent(self, event):
            self._timer.stop()
            super().hideEvent(event)

        # --------------------------------------------------------------- paint
        def paintEvent(self, event):
            if not self._custom_bg:
                super().paintEvent(event)
                return
            p = QPainter(self)
            r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            path = QPainterPath()
            path.addRoundedRect(r, self._radius, self._radius)
            p.setRenderHint(QPainter.Antialiasing)
            # clip into the rounded card: nothing painted here may leak past
            # the transparent corners (WA_TranslucentBackground)
            p.setClipPath(path)
            p.fillPath(path, self._fill)
            if self._shader_fx and self._art is not None:
                art_pm = self._art_pixmap(r)
                if art_pm is not None:
                    p.drawPixmap(QPointF(0.0, 0.0), art_pm)
                self._paint_scrims(p, r)
                self._paint_snow(p, r)
            # the block divider rides ON TOP of the surface, as in the rail
            self._paint_divider(p)
            # hover pill on the art, like NavButton's state pill; the QSS
            # selected background stays as the classic-mode fallback
            self._paint_hover(p)
            p.end()
            # text (and the QSS border) above the painted rail surface
            super().paintEvent(event)
            if self._icons or self._accents:
                # LAST: NavButton stacks pill -> accentWash -> icon, and the
                # QSS selected background would stamp over anything painted
                # before super()
                q = QPainter(self)
                q.setRenderHint(QPainter.Antialiasing)
                clip = QPainterPath()
                clip.addRoundedRect(r, self._radius, self._radius)
                q.setClipPath(clip)
                act = self.activeAction()
                if act is not None and not act.isSeparator() \
                        and act.isEnabled():
                    # hovering wears the rail ACTIVE look: accentWash over
                    # the pill (NavButton.qml: the exact headerWash recipe,
                    # washColor 0.20 -> 0.05 at 42% -> transparent)
                    self._paint_wash(q, act)
                self._paint_icons(q)
                q.end()

        def _paint_wash(self, p, act) -> None:
            col_hex = self._accent_of(act)
            if not col_hex:
                return
            try:
                g = self.actionGeometry(act)
            except Exception:
                return
            if g.isEmpty():
                return
            col = QColor(col_hex)
            r = QRectF(g).adjusted(0.5, 0.5, -0.5, -0.5)
            grad = QLinearGradient(r.topLeft(), r.topRight())
            a20, a05, a00 = QColor(col), QColor(col), QColor(col)
            a20.setAlpha(51)    # 0.20
            a05.setAlpha(13)    # 0.05
            a00.setAlpha(0)
            grad.setColorAt(0.0, a20)
            grad.setColorAt(0.42, a05)
            grad.setColorAt(1.0, a00)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawRoundedRect(r, self._r_in, self._r_in)

        def _paint_icons(self, p) -> None:
            """The rail's own SVG icons in the reserved column (QSS leaves
            it empty), tinted like NavButton: dim normally, lifted over the
            hovered row, faded when disabled. Drawn at a calibrated x so
            edge->icon == icon->text; zero effect on row height."""
            if not self._icons:
                return
            try:
                dpr = float(self.devicePixelRatioF() or 1.0)
            except Exception:
                dpr = 1.0
            act_hover = self.activeAction()
            txt, sel, off = self._icon_colors
            for act, name in self._icons.items():
                hovered = act is act_hover
                if not act.isEnabled():
                    col = off
                elif hovered:
                    # rail-active identity: the icon takes the section
                    # accent (NavButton: railActive ? washColor)
                    col = self._accent_of(act) or sel
                else:
                    col = txt
                pm = _tray_icon_pm(name, col, dpr)
                if pm is None:
                    continue
                try:
                    g = self.actionGeometry(act)
                except Exception:
                    continue
                if g.isEmpty():
                    continue
                x = float(self._icon_left)
                y = float(g.center().y() - _TRAY_ICON_PX // 2)
                if self._shader_fx:
                    # AppIcon halo under the glyph (NavButton shadowColor
                    # Qt.rgba(0.012, 0.02, 0.055, .92), softened blur);
                    # a hovered icon carries it stronger, as in AppIcon
                    halo = _tray_icon_pm(name, "#a603050e" if hovered
                                         else "#7303050e", dpr)
                    if halo is not None:
                        p.drawPixmap(QPointF(x, y + 1.5), halo)
                p.drawPixmap(QPointF(x, y), pm)

        def _paint_divider(self, p) -> None:
            """Full-width 1px Theme.border strip on the separator row -
            the rail block divider (NavRail bottomBlock), painted over the
            inset QSS separator line (QSS cannot widen it past the padding)."""
            act = self._divider
            if act is None:
                return
            try:
                g = self.actionGeometry(act)
            except Exception:
                return
            if g.isEmpty():
                return
            y = g.top() + max(0, (g.height() - 1) // 2)
            p.fillRect(QRectF(0.0, float(y), float(self.width()), 1.0),
                       self._divider_color)

        def _paint_hover(self, p) -> None:
            """NavButton state pill under the hovered row: solid Theme.bgHover
            over the flat fill (rail classic) and the same bgFade melt -
            bgHover -> 45% alpha -> transparent - over the night art."""
            act = self.activeAction()
            if act is None or act.isSeparator() or not act.isEnabled():
                return
            try:
                g = self.actionGeometry(act)
            except Exception:
                return
            if g.isEmpty():
                return
            r = QRectF(g).adjusted(0.5, 0.5, -0.5, -0.5)
            brush = self._pill
            if self._shader_fx:
                grad = QLinearGradient(r.topLeft(), r.topRight())
                grad.setColorAt(0.0, self._pill)
                mid = QColor(self._pill)
                mid.setAlpha(int(self._pill.alpha() * 0.45))
                grad.setColorAt(0.55, mid)
                out = QColor(self._pill)
                out.setAlpha(0)
                grad.setColorAt(1.0, out)
                brush = grad
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(brush)
            p.drawRoundedRect(r, self._r_in, self._r_in)

        def _art_pixmap(self, r):
            """Rasterize the vector art once per size/DPR (the QML rail
            rasterizes the same SVG via sourceSize; PreserveAspectCrop)."""
            dpr = float(self.devicePixelRatioF() or 1.0)
            pw = max(1, int(round(r.width() * dpr)))
            ph = max(1, int(round(r.height() * dpr)))
            key = (pw, ph, round(dpr, 3))
            if self._art_key == key and self._art_pm is not None:
                return self._art_pm
            d = self._art.defaultSize()
            dw = d.width() if d.width() > 0 else 232.0
            dh = d.height() if d.height() > 0 else 960.0
            scale = max(pw / dw, ph / dh)
            w, h = dw * scale, dh * scale
            pm = QPixmap(pw, ph)
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            q = QPainter(pm)
            self._art.render(q, QRectF((pw - w) / 2.0, (ph - h) / 2.0, w, h))
            q.end()
            self._art_key, self._art_pm = key, pm
            return pm

        def _paint_scrims(self, p, r) -> None:
            """The two legibility scrims from NavRail.qml (exact stops): a
            vertical wash over the lake/terrace rows and a horizontal veil
            under the longest labels."""
            g = QLinearGradient(r.topLeft(), r.bottomLeft())
            for pos, alpha in self.SCRIM_V:
                g.setColorAt(pos, QColor(11, 13, 24, alpha))
            p.fillRect(r, g)
            g = QLinearGradient(r.topLeft(), r.topRight())
            for pos, alpha in self.SCRIM_H:
                g.setColorAt(pos, QColor(9, 12, 22, alpha))
            p.fillRect(r, g)

        def _paint_snow(self, p, r) -> None:
            """NavRail's 70-flake snow, time-driven instead of QML Number-
            Animation: same constant fall speed (lead-in and duration scale
            together there, span/period here) and sway amplitude; motion_-
            reduced freezes the spread exactly like the QML idle state."""
            w, h = r.width(), r.height()
            span = h + 28.0
            t = 0.0
            if self._motion and self._clock.isValid():
                t = float(self._clock.elapsed())
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#eef3ff"))
            for r1, r2, r3, ph, ph2 in self._flakes:
                size = 1.3 + r3 * 2.1
                if self._motion:
                    loop = span * (1.0 + r2)
                    period = (7000.0 + r3 * 11000.0) * (1.0 + r2)
                    y = -14.0 - span * r2 + (((t / period) + ph) % 1.0) * loop
                    sway = 2.0 * (2600.0 + r1 * 2400.0)
                    drift = 9.0 * math.sin(2.0 * math.pi * ((t / sway) + ph2))
                else:
                    y, drift = h * r2, 0.0
                p.setOpacity(0.3 + r2 * 0.55)
                p.drawEllipse(QPointF(w * r1 + drift, y + size / 2.0),
                              size / 2.0, size / 2.0)
            p.setOpacity(1.0)

    _TRAY_MENU_CLASS = _TrayGlassMenu
    return _TrayGlassMenu


class QtBackend:
    framework = "pyside6"

    def __init__(self, app, bus: EventBus | None = None,
                 state=None) -> None:
        self.app = app
        self.bus = bus or getattr(app, "bus", None) or get_bus()
        self.state = state or getattr(app, "state", None)
        self.bridge = None
        self.window = None
        self._qapp = None
        self._engine = None
        self._tray = None
        self._hidden_to_tray = False
        self._maximized_before_tray = False
        self.ui_active = False

    # ------------------------------------------------------------- contract
    def boot(self) -> None:
        """First call: create QApplication + engine + Shell.qml once.
        Later calls: just re-show the same window (T3, T8)."""
        from backends.qt.bridge import QtBridge
        from backends.qt.engine import ensure_qt
        from backends.qt.preview_host import PreviewHost
        from facade.preview_service import PreviewService

        self.app.preview_host = "qt"

        preview_service = PreviewService.get(
            self.app, bus=self.bus, state=self.state)

        if self._engine is None:
            host = PreviewHost()
            from backends.qt.colorwheel_host import ColorWheelHost
            from backends.qt.thermal_host import ThermalHost
            thermal = ThermalHost(self.app)
            bridge = QtBridge(self.app, self.bus, self.state,
                              preview_service, host)
            bridge.thermal_host = thermal
            # provider + bridge context property are registered inside
            # ensure_qt BEFORE Shell.qml loads (context properties must
            # exist before the load so QML can resolve `bridge`).
            # Pass the persisted theme so QStyleHints is set BEFORE the
            # QML graph instantiates: Theme.qml's color properties are
            # readonly, evaluated once at singleton creation — if the OS
            # default (Light on most Windows setups) is still active at
            # that moment the whole UI starts light regardless of the
            # saved mode.
            initial_scheme = self.state.get("shell.theme_mode", "dark")
            qapp, engine, window = ensure_qt(
                context_properties={"bridge": bridge},
                initial_scheme=str(initial_scheme))
            engine.addImageProvider("preview", host)
            engine.addImageProvider("thermal", thermal)
            engine.addImageProvider("colorwheel", ColorWheelHost())
            self._qapp, self._engine, self.window = qapp, engine, window
            self.preview_host_impl = host
            self.bridge = bridge
            if not os.environ.get("SPECTR_NO_TRAY"):
                # hiding on minimize is pointless without a tray to come back to
                self._install_minimize_to_tray()

        self._show_from_tray()
        self.window.raise_()
        self.window.requestActivate()
        self.bridge.applyTheme()
        if os.environ.get("SPECTR_NO_PUMP"):
            pass
        else:
            self.bridge.start_pumps()
        self.ui_active = True
        # Every Qt phase gets a freshly registered icon: a
        # QSystemTrayIcon re-shown after the suspend hide() can come
        # back visible-but-dead on Windows (no activated, no menu).
        if not os.environ.get("SPECTR_NO_TRAY"):
            self._install_tray()
        try:
            if getattr(self, "_first_boot", True):
                self._first_boot = False
                if not os.environ.get("SPECTR_NO_SPLASH"):
                    self.window.bootShow()
            else:
                # F6.4: re-entering Qt after a swap — reset the switching
                # surfaces (Settings overlay) through the shell.
                self.bridge.shellShown.emit()
        except Exception:
            pass

    def run_loop(self) -> None:
        self._qapp.exec()

    def apply_state(self, state: Any) -> None:
        try:
            if state is not None:
                self.state.apply(dict(state.snapshot()))
        except Exception as e:
            print(f"[ERROR] QtBackend.apply_state: {e}")

    def push_event(self, topic: str, payload: Any = None) -> None:
        self.bus.publish(topic, payload)

    def suspend(self) -> None:
        """Hide ONLY — never destroy the engine / window graph (V13). The
        tray hides too: exactly one tray icon exists in any moment (F6
        risk c), the Tk phase brings back pystray."""
        self.ui_active = False
        try:
            self.bridge.stop_pumps()
        except Exception:
            pass
        try:
            if self._tray is not None:
                self._tray.hide()
        except Exception:
            pass
        try:
            self.window.setVisible(False)
        except Exception:
            pass

    # ----------------------------------------------------------------- tray
    def _install_tray(self) -> None:
        """(Re-)create the tray icon for this Qt phase. The previous icon is
        hidden and scheduled for deletion so only one is ever registered;
        menu/actions keep Python references (PySide GC guard)."""
        # a menu rebuilt across hot-swaps must not strand an armed hook
        self._release_tray_press_guard()
        old = self._tray
        self._tray = None
        if old is not None:
            try:
                old.hide()
            except Exception as e:
                # a zombie icon that survives hide() is the documented
                # Windows failure mode - say so instead of hiding it
                print(f"[WARN] stale Qt tray hide failed: {e}")
            try:
                # drop the raw context-menu pointer BEFORE the menu dies:
                # a surviving zombie icon must never reference a deleted
                # QMenu (unstyled/undefined popup on right-click)
                old.setContextMenu(None)
            except Exception:
                pass
            try:
                old.deleteLater()
            except Exception:
                pass
        old_menu = getattr(self, "_tray_menu", None)
        self._tray_menu = None
        if old_menu is not None:
            try:
                old_menu.deleteLater()
            except Exception:
                pass
        try:
            from PySide6.QtGui import QIcon
            from PySide6.QtWidgets import QSystemTrayIcon

            # Same image chain as the Tk/pystray tray (core/tray.py):
            # ico.png -> main.png -> SpectrLed.png, so both toolkits show
            # one identical icon.
            png = None
            try:
                from path_utils import resolve_resource_path
                png = next((resolve_resource_path(name) for name in
                            ("ico.png", "main.png", "SpectrLed.png")
                            if os.path.exists(resolve_resource_path(name))),
                           None)
            except Exception:
                png = None
            if png is not None:
                icon = QIcon(png)
            else:
                root_dir = os.path.dirname(os.path.dirname(
                    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
                ico = next((p for p in (
                    os.path.join(root_dir, "script", "resources", "icons",
                                  "app", "spectr-tray.ico"),
                    os.path.join(root_dir, "img", "ico.ico"),
                    os.path.join(root_dir, "img", "icon.ico"),
                ) if os.path.exists(p)), None)
                icon = QIcon(ico) if ico else QIcon()
            # Fallback: draw an accent tile so the tray is never iconless.
            if icon.isNull():
                from PySide6.QtGui import QColor, QPixmap
                pm = QPixmap(32, 32)
                pm.fill(QColor("#7aa2f7"))
                icon = QIcon(pm)
            tray = QSystemTrayIcon(icon, self._qapp)

            from core.i18n import t as _t

            # No QWidget parent exists here (QSystemTrayIcon is not a
            # QWidget); setContextMenu keeps only a raw pointer, so the
            # Python reference below is what keeps the menu alive.
            # Rail-matched popup: the _TrayGlassMenu paints the very rail
            # surface (glass fill + night shader + scrim + snow) behind the
            # items; translucent so the rounded card corners really round off
            # (the native Windows popup shadow then follows the alpha region
            # instead of the old square frame).
            menu = _tray_menu_class()("Spectr aLED")
            try:
                from PySide6.QtCore import Qt
                menu.setAttribute(Qt.WA_TranslucentBackground)
            except Exception:
                pass
            self._apply_tray_look(menu)
            # re-applied on every open, too: the popup always shows the
            # current preset/scheme even if a swap or a theme change touched
            # the app-level sheet while the menu was hidden
            menu.aboutToShow.connect(self._tray_refresh_style)
            self._tray_menu_items = []

            def _add(en_label):
                action = menu.addAction(_t(en_label))
                self._tray_menu_items.append((action, en_label))
                return action

            from backends.qt.bridge import NAV_PAGES
            self._tray_actions = []
            self._tray_action_icons = {}
            self._tray_action_pages = {}
            for page in NAV_PAGES:
                label = "HDR PQ" if page == "hdrpq" else page.capitalize()
                action = _add(label)
                self._tray_action_icons[action] = _TRAY_PAGE_ICONS.get(page)
                self._tray_action_pages[action] = page
                action.triggered.connect(
                    lambda _c=False, p=page: self._tray_open_page(p))
                self._tray_actions.append(action)
            # Exit rides below a rail-style block divider (same strip the
            # preview toggles sit under in NavRail's bottomBlock)
            divider = menu.addSeparator()
            if hasattr(menu, "set_divider"):
                menu.set_divider(divider)
            exit_action = _add("Exit")
            self._tray_action_icons[exit_action] = _TRAY_EXIT_ICON
            # non-page row: washColor falls back to Theme.accent, as for
            # the rail's action/toggle buttons
            self._tray_action_pages[exit_action] = ""
            exit_action.triggered.connect(self.bridge.exitApplication)

            # Live language follow: refresh the (English-keyed) action texts
            def _refresh(_lang=None):
                for act, en in self._tray_menu_items:
                    act.setText(_t(en))

            _refresh()
            from core import i18n
            if not getattr(self, "_tray_lang_listener_added", False):
                # one persistent listener; it re-reads _tray_menu_items on
                # every language change, surviving menu rebuilds across boots
                def _refresh_persistent(_lang=None):
                    self._tray_refresh()
                self._tray_refresh = _refresh
                i18n.add_listener(_refresh_persistent)
                self._tray_lang_listener_added = True

            self._tray_menu = menu
            if not getattr(self, "_tray_style_listener_added", False):
                # live theme follow: preset/accent-studio (themeChanged) and
                # the dark/light switch (setThemeMode -> shellChanged)
                self.bridge.themeChanged.connect(self._tray_refresh_style)
                self.bridge.shellChanged.connect(self._tray_refresh_style)
                self._tray_style_listener_added = True
            # NO tray.setContextMenu() here - that is precisely the call that
            # hands the menu to the NATIVE Windows menu path: with a
            # QQuickApplicationWindow (Shell.qml) open, Qt >= 6.9 auto-enables
            # native menus (qwindowstheme.cpp doUseNativeMenus), setContextMenu
            # then runs updateMenu_sys -> createMenu -> QWindowsPopupMenu and
            # marks menu->setPlatformMenu(...), which also SKIPS the QMenu
            # popup connection. Right-click is served by a raw Win32
            # TrackPopupMenu that ignores QMenu QSS AND palettes - the white
            # OS-themed menu. Instead _on_tray_activated(Context) pops up this
            # styled QMenu itself, like Qt's own fallback for platforms
            # without native menus.
            tray.activated.connect(self._on_tray_activated)
            tray.show()
            if not tray.isVisible():
                print("[WARN] Qt tray icon failed to become visible")
            self._tray = tray
        except Exception as e:
            print(f"[WARN] Qt tray unavailable: {e}")

    # ------------------------------------------- rail-matched tray popup QSS
    def _tray_scheme(self) -> str:
        """Effective dark/light for the tray popup (same resolution as the
        app-wide widget QSS in bridge._apply_widget_qss)."""
        try:
            mode = str(self.state.get("shell.theme_mode", "dark")) \
                if self.state is not None else "dark"
        except Exception:
            mode = "dark"
        if mode == "system":
            try:
                from PySide6.QtCore import Qt
                hints = self._qapp.styleHints() if self._qapp else None
                return ("light" if hints is not None
                        and hints.colorScheme == Qt.ColorScheme.Light
                        else "dark")
            except Exception:
                return "dark"
        return mode if mode in ("dark", "light") else "dark"

    def _tray_menu_qss(self) -> str:
        """NavRail's design language for the tray popup (token-resolved via
        _tray_look; kept as a thin accessor for tests/probes)."""
        return self._tray_look()[0]

    def _tray_look(self):
        """Resolve tokens ONCE and return (qss, palette, look). The palette
        is the second line of defense: QMenu always honors Window/Text/
        Highlight colors, so even if the stylesheet is ever ignored (Qt popup
        quirk, missing resources in a frozen build, a restyle failure) the
        popup cannot silently revert to the native LIGHT Windows menu. The
        look carries the rail-parity flags (glass fill, shader, motion, art)
        for _TrayGlassMenu.set_look."""
        import json
        eff = self._tray_scheme()
        try:
            script_dir = os.path.dirname(os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))))
            with open(os.path.join(script_dir, "resources", "theme.json"),
                      encoding="utf-8") as f:
                base = json.load(f)
        except Exception:
            base = {}
        colors = base.get("color") or {}
        fonts = base.get("font") or {}
        radii = base.get("radius") or {}

        try:
            preset = str(self.state.get("shell.theme_preset", "midnight")) \
                if self.state is not None else "midnight"
        except Exception:
            preset = "midnight"
        try:
            hue = float(self.state.get("shell.theme_hue", -1.0)) \
                if self.state is not None else -1.0
        except (TypeError, ValueError):
            hue = -1.0
        except Exception:
            hue = -1.0
        try:
            try:
                from backends.qt.theme_manager import overrides_for
            except ImportError:
                from theme_manager import overrides_for  # type: ignore
            ov = overrides_for(preset, hue if hue >= 0 else None)
        except Exception:
            ov = {}

        _fb = {
            "bg-elevated": ("#24283b", "#ffffff"),
            "bg-hover": ("#2f3349", "#e9ebf5"),
            "border": ("#414868", "#cdd2e8"),
            "text-main": ("#c0caf5", "#2a2e44"),
            "text-dim": ("#777c9e", "#6b7194"),
        }

        def tok(kebab, camel):
            o = ov.get(camel)
            if isinstance(o, dict):
                v = o.get(eff)
                if isinstance(v, str) and len(v) == 7:
                    return v
            c = colors.get(kebab)
            if isinstance(c, dict):
                v = c.get(eff)
                # QSS reads 6-digit hex only here; the #aarrggbb tokens
                # (rail/scrim) are not consumed by the menu.
                if isinstance(v, str) and len(v) == 7:
                    return v
            d, lt = _fb[kebab]
            return d if eff == "dark" else lt

        panel = tok("bg-elevated", "bgElevated")
        hover = tok("bg-hover", "bgHover")
        border = tok("border", "border")
        main = tok("text-main", "textMain")
        dim = tok("text-dim", "textDim")

        fams = ", ".join(f'"{x.strip()}"' for x in
                         (f"{fonts.get('ui') or 'Inter'},"
                          f"{fonts.get('uiFallback') or 'Segoe UI'}").split(",")
                         if x.strip())
        try:
            size = int(fonts.get("sizeBody")
                       or (base.get("type") or {}).get("body") or 13)
        except (TypeError, ValueError):
            size = 13
        try:
            r_out = int(radii.get("md", 12))
            r_in = int(radii.get("sm", 6))
        except (TypeError, ValueError):
            r_out, r_in = 12, 6
        try:
            min_w = int((base.get("navRail") or {}).get("expanded", 232)) - 16
        except (TypeError, ValueError):
            min_w = 216

        # ---- rail parity flags (exactly how Shell.qml gates the NavRail)
        def flag(key, default):
            try:
                if self.state is None:
                    return default
                return bool(self.state.get(key, default))
            except Exception:
                return default

        glass = flag("shell.backdrop", True) and flag("shell.glass_bars", True)
        shaders = flag("shell.page_shaders", True)
        motion = not flag("shell.motion_reduced", False)

        from PySide6.QtGui import QColor, QPalette

        def rgba(hexv, alpha=1.0):
            c = QColor(hexv)
            return (f"rgba({c.red()}, {c.green()}, {c.blue()},"
                    f" {int(round(255 * alpha))})")

        # NavButton's over-art tints: the theme grays are too dark on the
        # bright terrace/ice art, so the rail lifts its labels - same here
        item_txt = "#d2dbf6" if shaders else dim
        item_sel = "#ffffff" if shaders else main
        item_off = "#93a6cf" if shaders else border

        def pill(hexv):
            """NavButton bgFade: over the art the state pill melts toward
            the right instead of stamping a solid slab on the artwork."""
            if not shaders:
                return hexv
            c = QColor(hexv)
            base = f"rgba({c.red()}, {c.green()}, {c.blue()}"
            return (f"qlineargradient(x1:0, y1:0, x2:1, y2:0,"
                    f" stop:0 {base}, 255),"
                    f" stop:0.55 {base}, 115),"
                    f" stop:1 {base}, 0))")

        card_fill = QColor(panel)
        card_fill.setAlpha(_tray_menu_class().FILL_ALPHA if glass else 255)

        # uniform icon rhythm: edge->icon == icon->text. The icons are
        # painted by the menu itself (QAction icons would inflate the row:
        # QSS icon-size is a square slot, the default one rescales) - QSS
        # only reserves the column via a bigger padding-left, so the row
        # height stays EXACTLY the iconless original.
        icon_left = _tray_icon_left()

        # ---- per-page identity (NavButton.washColor): preset override
        # sectionAccent.<page> first, then the base token; non-page rows
        # (Exit) wear Theme.accent, like the rail action/toggle buttons.
        # The hovered row shows these through the rail ACTIVE recipe:
        # accentWash gradient + accent-tinted icon.
        def pair_color(node, fallback_hex):
            if isinstance(node, dict):
                v = node.get(eff)
                if isinstance(v, str) and v:
                    return v
            return fallback_hex

        sec = base.get("sectionAccent") or {}
        fb_acc = "#7aa2f7" if eff == "dark" else "#4c74d6"
        try:
            ov_is = isinstance(ov, dict)
        except Exception:
            ov_is = False
        base_accent = pair_color(ov.get("accent") if ov_is else None,
                                 pair_color(colors.get("accent"), fb_acc))
        accents = {"": base_accent}
        for pg in _TRAY_PAGE_ICONS:
            accents[pg] = pair_color(
                ov.get(f"sectionAccent.{pg}") if ov_is else None,
                pair_color(sec.get(pg), base_accent))

        # the card fill is painted by _TrayGlassMenu UNDER the artwork
        # (rail stacking), so the QSS keeps it transparent
        qss = f"""
QMenu {{
    background-color: transparent;
    border: 1px solid {rgba(border, 0.7 if glass else 1.0)};
    border-radius: {r_out}px;
    padding: 6px;
    min-width: {min_w}px;
    color: {main};
    font-family: {fams};
    font-size: {size}px;
}}
QMenu::item {{
    background: transparent;
    color: {item_txt};
    padding: 7px 16px 7px {_TRAY_ICON_COL}px;
    border-radius: {r_in}px;
}}
QMenu::item:selected {{ background: {pill(hover)}; color: {item_txt}; }}
QMenu::item:pressed {{ background: {pill(border)}; color: {item_txt}; }}
QMenu::item:disabled {{ color: {item_off}; }}
QMenu::separator {{ height: 1px; background: transparent; margin: 5px 6px; }}
QMenu::indicator {{ width: 0; height: 0; }}
QMenu::right-arrow {{ width: 0; height: 0; }}
"""
        pal = QPalette()
        bg, tx = QColor(panel), QColor(main)
        for role in (QPalette.Window, QPalette.Base, QPalette.AlternateBase,
                     QPalette.Button, QPalette.ToolTipBase):
            pal.setColor(role, bg)
        for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText,
                     QPalette.ToolTipText):
            pal.setColor(role, tx)
        pal.setColor(QPalette.Highlight, QColor(hover))
        pal.setColor(QPalette.HighlightedText, tx)
        pal.setColor(QPalette.PlaceholderText, QColor(dim))
        look = {
            "fill": card_fill,
            "radius": r_out,
            "shader_fx": shaders,
            "motion": motion,
            "art": _rail_night_art() if shaders else None,
            "divider": QColor(border),
            "pill": QColor(hover),
            "r_in": r_in,
            "icon": (item_txt, item_sel, item_off),
            "icon_left": icon_left,
            "accents": accents,
        }
        return qss, pal, look

    def _apply_tray_look(self, menu) -> None:
        """Sheet + palette + rail surface in one shot (palette = the never-
        white guard; set_look hands _TrayGlassMenu its fill/shader/motion
        flags so the popup repaints exactly like the NavRail)."""
        try:
            qss, pal, look = self._tray_look()
        except Exception as e:
            # a broken token resolution must NEVER leave the popup unstyled
            # (that is exactly the "white native menu" fallback) - apply the
            # built-in midnight-dark sheet/palette instead and say so loudly
            print(f"[WARN] tray popup restyle failed, fallback dark: {e}")
            menu.setStyleSheet(_TRAY_FALLBACK_QSS)
            menu.setPalette(_TRAY_FALLBACK_PALETTE())
            if hasattr(menu, "set_look"):
                menu.set_look(None, 12.0, False, True, None, custom=False)
                self._apply_tray_icons(
                    menu, ("#777c9e", "#c0caf5", "#414868"), 14)
            return
        menu.setStyleSheet(qss)
        menu.setPalette(pal)
        if hasattr(menu, "set_look"):
            try:
                menu.set_look(**{k: v for k, v in look.items()
                                 if k not in ("icon", "icon_left",
                                              "accents")})
            except Exception as e:
                # the sheet above is transparent BY DESIGN (the menu paints
                # its own fill under the artwork) - if that paint is gone,
                # the opaque fallback sheet must take over, not float items
                print(f"[WARN] tray rail-surface paint disabled: {e}")
                menu.set_look(None, 12.0, False, True, None, custom=False)
                menu.setStyleSheet(_TRAY_FALLBACK_QSS)
                menu.setPalette(_TRAY_FALLBACK_PALETTE())
        self._apply_tray_icons(menu, look.get("icon"),
                               look.get("icon_left", 14),
                               look.get("accents"))

    def _apply_tray_icons(self, menu, colors, icon_left=14,
                          accents=None) -> None:
        """Hand the painted icon set + per-page accents to _TrayGlassMenu
        with the CURRENT menu text colors (runs with every restyle, so
        preset/accent/live dark-light switches and the over-art lifted
        tints all follow). Painted, not QAction icons - so the row height
        keeps the iconless pitch."""
        if not hasattr(menu, "set_icons"):
            return
        menu.set_icons(getattr(self, "_tray_action_icons", None),
                       colors, icon_left,
                       getattr(self, "_tray_action_pages", None),
                       accents)

    def _tray_refresh_style(self) -> None:
        menu = getattr(self, "_tray_menu", None)
        if menu is None:
            return
        self._apply_tray_look(menu)

    def _tray_open_page(self, page: str) -> None:
        """Tray menu page item: show the shell (also when it was hidden to
        the tray by the minimize handler), then switch to the page."""
        self._show_from_tray()
        try:
            self.bridge.openPageFromTray(page)
        except Exception as e:
            print(f"[WARN] tray openPage: {e}")

    def _on_tray_activated(self, reason) -> None:
        # LMB (Trigger); DoubleClick and Unknown are accepted too: some
        # Windows/Qt builds report the left press as Unknown. Context (RMB)
        # pops up the styled QMenu OURSELVES - with a QQuickApplicationWindow
        # open, Qt >= 6.9 auto-switches tray context menus to native
        # Win32 TrackPopupMenu (see _install_tray) which would render the
        # unstyled white system menu instead.
        # PySide6 >= 6.9 delivers real Python enums that do NOT convert via
        # int() (older PySide passes plain ints); compare the values directly.
        try:
            from PySide6.QtWidgets import QSystemTrayIcon
            R = QSystemTrayIcon.ActivationReason
            reasons = (R.Trigger, R.DoubleClick, R.Unknown)
            context = R.Context
        except Exception:
            return
        print(f"[INFO] Qt tray activated: {reason}")
        if reason == context:
            menu = getattr(self, "_tray_menu", None)
            if menu is not None and not menu.isVisible():
                try:
                    from PySide6.QtGui import QCursor, QGuiApplication
                    # aboutToShow re-resolves tokens right before painting;
                    # the anchor is the click point (winEvent refreshes
                    # lastCursorPosition just before emitting)
                    pos = QCursor.pos()
                    # the tray sits at the screen bottom: flip/clamp like the
                    # native TrackPopupMenu (TPM_BOTTOMALIGN) would
                    sh = menu.sizeHint()
                    scr = (QGuiApplication.screenAt(pos)
                           or QGuiApplication.primaryScreen())
                    if scr is not None:
                        avail = scr.availableGeometry()
                        if pos.y() + sh.height() > avail.bottom():
                            pos.setY(max(avail.top(),
                                         pos.y() - sh.height()))
                        if pos.x() + sh.width() > avail.right():
                            pos.setX(max(avail.left(),
                                         avail.right() - sh.width()))
                    menu.popup(pos)
                    # Win11 keeps the hidden-icons flyout open only while a
                    # menu popup is signalled through MSAA. A native tray menu
                    # fires these via TrackPopupMenu; a self-popped QMenu does
                    # not, so the flyout light-dismisses the instant the cursor
                    # leaves it (the menu lives outside the flyout bounds).
                    # Announce the popup ourselves so the shell treats this
                    # session like a native menu (the flyout then collapses
                    # together with the menu, not on mouse-leave).
                    self._tray_popup_hwnd = int(menu.winId())
                    self._notify_menu_popup_event(self._tray_popup_hwnd, True)
                    if getattr(self, "_tray_event_menu", None) is not menu:
                        menu.aboutToHide.connect(self._on_tray_menu_hiding)
                        self._tray_event_menu = menu
                    # Win11 hidden-icons flyout guard (see helper): presses
                    # inside the menu must not reach the flyout light-dismiss
                    self._arm_tray_press_guard(menu)
                except Exception as e:
                    print(f"[WARN] tray popup failed: {e}")
            return
        if reason in reasons:
            self._show_from_tray()

    # ------------------------------------------- Win11 flyout press guard
    # The hidden-icons flyout stays open while the tray menu pops (verified
    # live) but light-dismisses on any mouse press landing outside its own
    # bounds - and the menu, anchored beside the icon, is outside them, so
    # even choosing an item killed the flyout. A native tray menu survives
    # because Windows menu mode consumes the press before the flyout ever
    # sees it. Mirror that: while the menu is visible, a low-level mouse
    # hook swallows left/right press+release inside the menu's native rect
    # and re-posts them to the menu's HWND (order preserved, Qt receives a
    # normal press/release pair); every other input passes through, so a
    # click anywhere else still closes both menus like native. Disable with
    # SPECTR_TRAY_PRESS_GUARD=0.
    def _release_tray_press_guard(self) -> None:
        guard = getattr(self, "_tray_guard", None)
        if not guard:
            return
        self._tray_guard = None
        try:
            import ctypes
            ctypes.windll.user32.UnhookWindowsHookEx(guard["hook"])
        except Exception:
            pass

    def _arm_tray_press_guard(self, menu) -> None:
        if os.environ.get("SPECTR_TRAY_PRESS_GUARD", "") == "0":
            return
        import ctypes
        import ctypes.wintypes
        self._release_tray_press_guard()
        try:
            from PySide6.QtCore import QTimer
            u = ctypes.windll.user32
            u.SetWindowsHookExW.restype = ctypes.c_void_p
            u.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p,
                                            ctypes.c_void_p, ctypes.c_uint]
            u.CallNextHookEx.restype = ctypes.c_long
            u.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                         ctypes.c_size_t, ctypes.c_ssize_t]
            u.PostMessageW.restype = ctypes.c_bool
            u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                       ctypes.c_size_t, ctypes.c_ssize_t]
            u.GetWindowRect.argtypes = [ctypes.c_void_p,
                                        ctypes.POINTER(ctypes.wintypes.RECT)]
            LLPROC = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_int,
                                        ctypes.c_size_t, ctypes.c_ssize_t)
            WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0201, 0x0202
            WM_RBUTTONDOWN, WM_RBUTTONUP = 0x0204, 0x0205
            WATCH = {WM_LBUTTONDOWN, WM_LBUTTONUP,
                     WM_RBUTTONDOWN, WM_RBUTTONUP}
            DOWN_KEYS = {WM_LBUTTONDOWN: 0x0001, WM_LBUTTONUP: 0x0001,
                         WM_RBUTTONDOWN: 0x0002, WM_RBUTTONUP: 0x0002}

            class POINT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            class MSLL(ctypes.Structure):
                _fields_ = [("pt", POINT), ("mouseData", ctypes.c_ulong),
                            ("flags", ctypes.c_ulong),
                            ("time", ctypes.c_ulong),
                            ("dwExtraInfo", ctypes.c_size_t)]

            hwnd = int(menu.winId())
            r = ctypes.wintypes.RECT()
            if not u.GetWindowRect(hwnd, ctypes.byref(r)):
                return
            rect = (r.left, r.top, r.right, r.bottom)
            holder = {"hook": None, "hits": 0, "posts": 0}

            def cb(n_code, w_param, l_param):
                try:
                    if n_code == 0 and int(w_param) in WATCH:
                        st = ctypes.cast(ctypes.c_void_p(l_param),
                                         ctypes.POINTER(MSLL)).contents
                        if (rect[0] <= st.pt.x < rect[2]
                                and rect[1] <= st.pt.y < rect[3]):
                            msg = int(w_param)
                            lx = st.pt.x - rect[0]
                            ly = st.pt.y - rect[1]
                            holder["hits"] += 1
                            if u.PostMessageW(hwnd, msg, DOWN_KEYS[msg],
                                              ((ly & 0xFFFF) << 16)
                                              | (lx & 0xFFFF)):
                                holder["posts"] += 1
                            return 1
                except Exception:
                    pass
                return u.CallNextHookEx(holder.get("hook"), n_code,
                                        w_param, l_param)

            proc = LLPROC(cb)
            hook = u.SetWindowsHookExW(14, ctypes.cast(proc, ctypes.c_void_p),
                                       ctypes.c_void_p(), 0)
            if not hook:
                if os.environ.get("SPECTR_TRAY_DEBUG") == "1":
                    print(f"[TRAYDBG] SetWindowsHookExW failed "
                          f"gle={ctypes.get_last_error()}")
                return
            if os.environ.get("SPECTR_TRAY_DEBUG") == "1":
                print(f"[TRAYDBG] guard armed hook={hook} hwnd={hwnd} "
                      f"rect={rect}")
            holder["hook"] = hook
            self._tray_guard = {"hook": hook, "proc": proc, "cb": cb,
                                "holder": holder}
            if getattr(self, "_tray_guard_menu", None) is not menu:
                menu.aboutToHide.connect(self._release_tray_press_guard)
                self._tray_guard_menu = menu
            # belt: never outlive the menu session
            QTimer.singleShot(60000, self._release_tray_press_guard)
        except Exception as e:
            print(f"[WARN] tray press-guard unavailable: {e}")

    # ------------------------------------------- MSAA menu-popup announce
    # See _on_tray_activated. These two user32 calls are what keeps the Win11
    # overflow flyout alive while our styled QMenu is up: with START posted and
    # no matching END, the shell suppresses the flyout's mouse-leave /
    # light-dismiss (the menu lives outside the flyout bounds, so the cursor
    # leaving the flyout used to collapse it immediately). END is emitted from
    # _on_tray_menu_hiding so the flyout then collapses with the menu. Disable
    # the whole mechanism with SPECTR_TRAY_MENU_EVENT=0 (leaves only the guard).
    def _notify_menu_popup_event(self, hwnd: int, start: bool) -> None:
        if os.environ.get("SPECTR_TRAY_MENU_EVENT", "") == "0":
            return
        try:
            import ctypes
            EVENT_SYSTEM_MENUPOPUPSTART = 0x0006
            EVENT_SYSTEM_MENUPOPUPEND = 0x0007
            OBJID_CLIENT = -4
            u = ctypes.windll.user32
            u.NotifyWinEvent.argtypes = [ctypes.c_uint, ctypes.c_void_p,
                                         ctypes.c_long, ctypes.c_long]
            u.NotifyWinEvent.restype = None
            u.NotifyWinEvent(EVENT_SYSTEM_MENUPOPUPSTART if start
                             else EVENT_SYSTEM_MENUPOPUPEND,
                             ctypes.c_void_p(int(hwnd)), OBJID_CLIENT, 0)
        except Exception as e:
            if os.environ.get("SPECTR_TRAY_DEBUG") == "1":
                print(f"[TRAYDBG] menu-popup event failed: {e}")

    def _on_tray_menu_hiding(self) -> None:
        # aboutToHide fires before the menu tears down, while its HWND is still
        # valid: close the popup session so the flyout returns to its normal
        # auto-dismiss behavior in lockstep with the menu.
        hwnd = getattr(self, "_tray_popup_hwnd", 0)
        if hwnd:
            self._notify_menu_popup_event(hwnd, False)
            self._tray_popup_hwnd = 0

    # ------------------------------------------- minimize-to-tray (Tk parity)
    # Mirrors core/app_lifecycle.on_minimize: minimizing the shell hides the
    # ENTIRE GUI (preview flags off, every float window hidden, main window
    # hidden) and only the tray icon stays; tray click / page item restores
    # the main window (same as the Tk restore_from_tray path).
    def _install_minimize_to_tray(self) -> None:
        if getattr(self, "_m2t_installed", False):
            return
        self._m2t_installed = True
        self._hidden_to_tray = False
        self._maximized_before_tray = False
        try:
            self.window.visibilityChanged.connect(self._on_visibility_changed)
        except Exception as e:
            print(f"[WARN] minimize-to-tray unavailable: {e}")

    def _on_visibility_changed(self, visibility) -> None:
        try:
            from PySide6.QtGui import QWindow
            if visibility != QWindow.Visibility.Minimized:
                return
        except Exception:
            return
        if self._hidden_to_tray or not self.ui_active:
            return
        try:
            from PySide6.QtGui import QWindow
            self._maximized_before_tray = (
                self.window.previousVisibility()
                == QWindow.Visibility.Maximized)
        except Exception:
            self._maximized_before_tray = False
        self._hidden_to_tray = True
        # Deferred to the next event-loop tick: hiding the native window in
        # the middle of the minimize animation can leave a dead taskbar
        # button behind on Windows.
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self._hide_to_tray)

    def _hide_to_tray(self) -> None:
        if not self._hidden_to_tray:
            return
        try:
            from PySide6.QtGui import QWindow
            if self.window.visibility() != QWindow.Visibility.Minimized:
                # restored from the taskbar before the deferred hide ran
                self._hidden_to_tray = False
                return
        except Exception:
            pass
        print("[INFO] Window minimized - hiding all GUI windows (Qt)...")
        # Preview off before hiding (Tk parity: on_minimize disables previews)
        try:
            if self.bridge is not None:
                for stream in (1, 2):
                    if self.bridge.preview.is_enabled(stream):
                        self.bridge.preview.set_enabled(stream, False)
        except Exception as e:
            print(f"[WARN] preview off on minimize: {e}")
        # Hide every open float window (Tk parity: close_child_windows)
        try:
            if self.bridge is not None:
                self.bridge.suspendFloats.emit()
        except Exception as e:
            print(f"[WARN] suspendFloats on minimize: {e}")
        # Hide the shell itself (Tk parity: root.withdraw())
        try:
            self.window.setVisible(False)
        except Exception as e:
            print(f"[ERROR] Failed to hide window on minimize: {e}")

    def _show_from_tray(self) -> None:
        """Restore the shell from the tray — including the minimized-hidden
        state (a plain setVisible(True) would re-show it still minimized)."""
        if self._hidden_to_tray:
            self._hidden_to_tray = False
            if self._maximized_before_tray:
                self.window.showMaximized()
            else:
                self.window.showNormal()
            print("[INFO] Window restored from tray...")
        else:
            self.window.setVisible(True)
        self.window.raise_()
        self.window.requestActivate()
