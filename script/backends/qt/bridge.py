"""QtBridge — the single QObject API between Shell.qml and the core app
(roadmap F2.1/F2.5). QML never talks to GPUCaptureApp directly; it calls
these Slot methods and reads these Property/Signal channels.

Threading: all Slots run on the GUI thread (QML dispatches them there).
Worker -> UI data flows through the EventBus pump (_pump_events), never
through direct calls. The pump mirrors live counters into QML properties
at ~10 Hz (H4: same 5 metric rows as Tk, roadmap 4.4.2/Info).
"""

from __future__ import annotations

import time

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication


def _var_get(container, key, fallback=None):
    var = getattr(container, key, None)
    if var is None:
        return fallback
    try:
        return var.get()
    except Exception:
        return fallback


NAV_PAGES = (
    "capture", "sdr", "hdr", "gamma", "hdrpq", "calibration",
    "mapping", "wled", "power", "settings", "info",
)


class QtBridge(QObject):
    # ---- reactive channels into QML -------------------------------------
    metricsChanged = Signal()
    nameplateChanged = Signal()
    previewFlagsChanged = Signal()
    previewFrameChanged = Signal(int, int)  # stream, frame id
    previewFpsCapChanged = Signal(int)      # stream whose cap changed
    toastRequested = Signal(str, str)       # text, tone
    pageRequested = Signal(str)             # deep-link from tray/actions
    floatRequested = Signal(int)            # open/raise the float preview host
    shellChanged = Signal()
    stateChanged = Signal()                 # any model write (rebind QML)
    shellShown = Signal()                   # re-entering Qt after a swap (F6.4)
    exitRequested = Signal()
    # ---- phase 3 channels (F3.1-F3.5) ------------------------------------
    wledChanged = Signal()                  # device list / discovery refresh
    thermalChanged = Signal()               # thermal map texture + stats
    shaderChanged = Signal()                # shader optimizer attrs changed
    lutChanged = Signal()                   # calibration LUT info rebuilt
    themeChanged = Signal()                 # D7 preset/accent-studio changed
    # ---- phase 4 channels (F4.1-F4.4) ------------------------------------
    curveChanged = Signal()                 # gamma/PQ curves rebuilt (re-fetch)
    # ---- phase 5 channels (F5.1/F5.2) ------------------------------------
    mappingChanged = Signal()               # mapping snapshot stale (re-fetch)
    # ---- phase 6 channels (F6.2/F6.4) -------------------------------------
    floatTokenRequested = Signal(str)       # restore: open one float by token
    suspendFloats = Signal()                # teardown: hide all floats silently
    # ---- i18n --------------------------------------------------------------
    languageChanged = Signal()              # UI language switched (core/i18n)

    def __init__(self, app, bus, state, preview_service, preview_host,
                 parent=None) -> None:
        super().__init__(parent)
        self.app = app
        self.bus = bus
        self.state = state
        self.preview = preview_service
        self.preview_host = preview_host
        self.thermal_host = None            # set by QtBackend.boot() (F3.3)
        self.mapping = None                 # MappingModel, lazy (F5.2)
        self._last_metrics = 0.0
        self._start_ts = time.time()        # Info uptime (F3.5)
        self._wled_fingerprint = ""
        self._thermal_ticks = 0
        # Number of modal native file dialogs currently open. The dialogs
        # spin a NESTED event loop on the GUI thread and the pumps keep
        # firing inside it: a pump-driven QML model rebind (wledChanged)
        # can then destroy delegates whose click handlers are still on the
        # stack ("Object ... destroyed while one of its QML signal handlers
        # is in progress" -> Qt hard abort, 0xC0000409 in Qt6Core.dll).
        # While > 0 the UI pump is frozen (see _pump_ui).
        self._dialog_depth = 0
        # F6.2: float-window registry as reported from QML — the token set
        # is what the hot-swap engine enumerates before parking the Qt side.
        self._float_open: set = set()
        # mappingChanged also rebinds QML labels (autosave tick, canUndo)
        self.mappingChanged.connect(lambda: self.stateChanged.emit())
        # Per-stream preview FPS caps (0 = unlimited, i.e. full pump rate).
        # Set by QML StreamPreviewCard; consulted in _pump_ui before pumping.
        self._preview_fps_cap: dict[int, float] = {1: 0.0, 2: 0.0}
        # Phase-locked frame gate: _preview_pump_next[s] is the earliest
        # perf_counter() instant at which stream s may emit its next frame.
        self._preview_pump_next: dict[int, float] = {1: 0.0, 2: 0.0}
        # i18n: QML literals -> i18n key registry + live retranslate signal
        self._register_qml_keys()
        from core import i18n
        i18n.add_listener(self._on_language_changed)

    # ================================================================= i18n
    def _on_language_changed(self, _lang) -> None:
        # The switch may come from the Tk side (Global Settings window)
        # while Qt is suspended — queue onto the Qt GUI thread so the
        # binding invalidation happens inside the Qt event loop (fires on
        # the next boot/exec() when the language changed during a Tk phase).
        QTimer.singleShot(0, self.languageChanged.emit)

    @staticmethod
    def _register_qml_keys() -> None:
        """Scan the QML sources once and register every display literal as
        an i18n key, so `bridge.L["..."]` never resolves to undefined even
        for strings without a translation entry."""
        if getattr(QtBridge, "_qml_keys_registered", False):
            return
        import os
        import re
        from core import i18n
        qml_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "qml")
        lit = re.compile(
            # bridge.L["..."] literals must be registered too - a key that
            # is neither in the curated table nor registered resolves to
            # undefined in QML and the label renders EMPTY.
            r'bridge\.L\["([^"\\$]{2,90})"\]'
            r'|(?:text|title|label|subtitle|placeholderText|headline'
            r'|description|emptyText):\s*"([^"\\$]{2,90})"'
            r'|model:\s*\[([^\]\n]*"[^\]\n]*)\]')
        strings = re.compile(r'"([^"\\$]{2,90})"')
        try:
            for root_dir, _dirs, names in os.walk(qml_dir):
                for name in names:
                    if not name.endswith(".qml"):
                        continue
                    try:
                        with open(os.path.join(root_dir, name),
                                  encoding="utf-8") as fh:
                            for line in fh:
                                stripped = line.strip()
                                if stripped.startswith("//"):
                                    continue
                                for match in lit.finditer(line):
                                    bridged, single, model = match.groups()
                                    if bridged is not None:
                                        i18n.register_keys([bridged])
                                    elif single is not None:
                                        i18n.register_keys([single])
                                    elif model:
                                        i18n.register_keys(
                                            strings.findall(model))
                    except OSError:
                        continue
        except Exception as e:
            print(f"[WARN] i18n QML key scan: {e}")
        QtBridge._qml_keys_registered = True

    @Property(str, notify=languageChanged)
    def language(self) -> str:  # noqa: N802
        from core import i18n
        return i18n.get_language()

    @Property("QVariantMap", notify=languageChanged)
    def L(self) -> dict:  # noqa: N802  (display-string map for QML)
        """{english: localized} snapshot; QML reads `bridge.L["Save"]`.
        Every binding that uses it re-evaluates on languageChanged."""
        from core import i18n
        return i18n.ui_map()

    @Slot(result="QStringList")
    def listLanguages(self) -> list:
        """Supported language codes (Settings > Language segment model)."""
        from core import i18n
        return list(i18n.SUPPORTED_LANGUAGES)

    @Slot(result="QStringList")
    def listLanguageNames(self) -> list:
        """Endonym display names for listLanguages() — kept in Python so the
        QML sources stay ASCII-only (roadmap C7 / test_no_emoji_in_qml)."""
        from core import i18n
        return [i18n.LANGUAGE_NAMES[c] for c in i18n.SUPPORTED_LANGUAGES]

    @Slot(str)
    def setLanguage(self, code: str) -> None:
        """Settings > Language (both toolkits share core/i18n + the
        persisted ui_language.json). Notifies the Tk rescan + QML."""
        from core import i18n
        if code not in i18n.SUPPORTED_LANGUAGES:
            return
        changed = i18n.set_language(code)
        self.languageChanged.emit()
        if changed:
            self.toastRequested.emit(i18n.t("Language changed"), "success")

    # --------------------------------------------- preview FPS cap (per stream)
    @Slot(int, result=int)
    def getPreviewFpsCap(self, stream: int) -> int:
        cap = self._preview_fps_cap.get(stream, 0)
        return int(cap) if cap else 0

    @Slot(int, int)
    def setPreviewFpsCap(self, stream: int, fps: int) -> None:
        try:
            fps = int(fps)
        except (TypeError, ValueError):
            fps = 0
        if fps <= 0:
            fps = 0
        if fps:
            cap = float(fps)
            if cap != self._preview_fps_cap[stream]:
                # Re-anchor the phase to "now" so a cap change takes effect
                # immediately rather than after the old cadence drains.
                self._preview_pump_next[stream] = time.perf_counter() + 1.0 / cap
        self._preview_fps_cap[stream] = float(fps)
        self.previewFpsCapChanged.emit(stream)

    def _preview_pump_allowed(self, stream: int, now: float) -> bool:
        """Phase-locked gate (no accumulator loss). On emit, advance the
        next-fire time by exactly one interval and clamp the catch-up window
        so a busy event loop never queues up a frame burst afterwards."""
        cap = self._preview_fps_cap[stream]
        if not cap:
            return True
        n = self._preview_pump_next[stream]
        if n <= 0:
            self._preview_pump_next[stream] = now + 1.0 / cap
            return True
        if now < n:
            return False
        self._preview_pump_next[stream] = min(n + 1.0 / cap, now + 1.0 / cap)
        return True

    # ============================================= phase 6: floats (F6.2)
    @Slot(str, bool)
    def floatWindowReport(self, token: str, is_open: bool) -> None:
        """QML float windows announce open/closed (gamma_f1, pq_f2,
        thermal_f1, color:<ip>, ...). The set is the hot-swap contract."""
        if is_open:
            self._float_open.add(str(token))
        else:
            self._float_open.discard(str(token))

    @Slot(result="QStringList")
    def floatTokens(self) -> list:
        return sorted(self._float_open)

    # ---------------------------------------------------------------- misc
    @Slot(result=str)
    def appVersion(self) -> str:
        try:
            from PySide6 import __version__ as ps_version
            from PySide6.QtCore import qVersion
        except Exception:
            ps_version, qt_version = "?", "?"
        else:
            qt_version = qVersion()
        return f"app 1.1-dev | Qt {qt_version} | PySide6 {ps_version} | backend pyside6"

    @Slot(result=str)
    def walletAddress(self) -> str:
        return str(self.app.usdt_wallet_address)

    # ---------------------------------------------------------------- state
    @Slot(str, result=str)
    def getText(self, key: str) -> str:
        return str(self.state.get(key, ""))

    @Slot(str, result=int)
    def getInt(self, key: str) -> int:
        raw = self.state.get(key, 0)
        try:
            return int(float(raw))
        except (TypeError, ValueError):
            return 0

    @Slot(str, result=float)
    def getReal(self, key: str) -> float:
        raw = self.state.get(key, 0.0)
        try:
            return float(raw)
        except (TypeError, ValueError):
            return 0.0

    @Slot(str, result=bool)
    def getBool(self, key: str) -> bool:
        raw = self.state.get(key, False)
        if isinstance(raw, str):
            return raw.lower() in ("1", "true", "yes")
        return bool(raw)

    @Slot(str, str)
    def setStr(self, key: str, value: str) -> None:
        self.state.set(key, value)
        self._after_state_write(key, value)

    @Slot(str, int)
    def setInt(self, key: str, value: int) -> None:
        self.state.set(key, int(value))
        self._after_state_write(key, int(value))

    @Slot(str, float)
    def setReal(self, key: str, value: float) -> None:
        self.state.set(key, float(value))
        self._after_state_write(key, float(value))

    @Slot(str, bool)
    def setBool(self, key: str, value: bool) -> None:
        self.state.set(key, bool(value))
        self._after_state_write(key, bool(value))

    # -------------------------------------------------- side effects on write
    def _after_state_write(self, key: str, value) -> None:
        app = self.app
        try:
            if key == "monitor_index":
                self._apply_monitor_switch(int(value))
            elif key == "capture_fps":
                app.capture_settings.on_capture_fps_change()
            elif key == "gamma_mode_sdr":
                app.on_gamma_mode_change()   # restore/save curve arrays (Tk parity)
            elif key in ("input_target_w", "input_target_h"):
                self._debounce_res(1)
            elif key in ("input_target2_w", "input_target2_h"):
                self._debounce_res(2)
            elif key == "aspect1":
                app.apply_resolution()       # aspect applies immediately (Tk parity)
            elif key == "aspect2":
                app.apply_second_resolution()
            elif key == "ambi_mode1" or key == "ambi_mode2":
                pass  # read live by the pipeline, no apply needed (Tk parity)
            elif key in ("input_apply_s1",):
                app.apply_resolution()
            elif key in ("input_apply_s2",):
                app.apply_second_resolution()
            elif key in ("external_lut_enabled",    # toggle external LUT (nav dot)
                         "tonemap_enabled",         # SDR/HDR mode → which LUT applies
                         "hdr_tonemap_mode"):       # current content mode
                self.metricsChanged.emit()
            elif key == "shell.quick_launch":
                # Quick launch (Settings > Quick launch): persisted to
                # ui_shell.json immediately so the mode survives even a hard
                # kill, and switching it on closes every live preview surface
                # right away (dock + per-stream preview flags).
                self._persist_shell()
                if value:
                    self._disable_all_previews()
        except Exception as e:
            print(f"[ERROR] QtBridge._after_state_write({key}): {e}")
        # QML value labels mirror these getters imperatively: rebind after a
        # write so cross-page labels stay in sync (cheap: slots are lookups).
        self.stateChanged.emit()

    # resolution apply: same 100 ms debounce as the Tk paths (F3.6 parity);
    # owned here because root.after is not available while Qt owns the loop.
    _res_timers: dict = {}

    def _debounce_res(self, stream: int) -> None:
        timer = self._res_timers.get(stream)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(
                lambda s=stream: self.app.apply_second_resolution()
                if s == 2 else self.app.apply_resolution())
            self._res_timers[stream] = timer
        timer.start(100)

    def _apply_monitor_switch(self, index: int) -> None:
        """Qt equivalent of capture_settings.on_monitor_change (which reads
        the Tk combobox). Same effects: restart worker + target2 sync."""
        app = self.app
        cs = app.capture_settings
        cs.recalc_current()
        cs.recalc_stream2()
        app.request_restart(full=False)
        w2, h2 = cs.recalc_stream2()
        app.target2_w.set(w2)
        app.target2_h.set(h2)

    # ------------------------------------------------------------ capture
    @Slot(result="QStringList")
    def monitorList(self) -> list:
        return list(self.app.monitor_list)

    @Slot()
    def refreshMonitors(self) -> None:
        # Qt-safe refresh: the Tk combobox path (capture_settings.
        # refresh_monitors) only exists in Tk mode; rebuild the list itself.
        try:
            from capture.monitors import get_monitors_info
            app = self.app
            app.monitors = get_monitors_info()
            app.monitor_list = [
                f"{i}: {m['name']} ({m['width']}x{m['height']})"
                for i, m in enumerate(app.monitors)
            ]
        except Exception as e:
            print(f"[ERROR] refreshMonitors: {e}")
        self.metricsChanged.emit()

    @Slot(int)
    def applyResolution(self, stream: int) -> None:
        try:
            if int(stream) == 2:
                self.app.apply_second_resolution()
            else:
                self.app.apply_resolution()
        except Exception as e:
            self.toastRequested.emit(str(e), "error")

    @Slot(int, result=bool)
    def streamEnabledProp(self, stream: int) -> bool:
        if stream == 1:
            return bool(self.app.stream1_enabled)
        return bool(self.app.stream2_enabled)

    @Slot(int, bool)
    def setStreamEnabled(self, stream: int, on: bool) -> None:
        app = self.app
        try:
            if stream == 1:
                app.first_stream_enabled.set(bool(on))   # trace -> first_toggle
            else:
                app.second_stream_enabled.set(bool(on))  # trace -> second_toggle
        except Exception as e:
            print(f"[ERROR] setStreamEnabled: {e}")
        self.metricsChanged.emit()
        self.previewFlagsChanged.emit()
        # Rebind QML so the enable switch + any dependent field reflect the
        # authoritative state (refresh() reads app.stream*_enabled), keeping the
        # toggle correct whether it changed from QML or from a saved config.
        self.stateChanged.emit()

    # active-stream concept retired from the Qt GUI (each stream has its own
    # field now); this method is only used to pick which ambi_mode the
    # nameplate shows. Default to Stream 1.
    @Slot(result=int)
    def activeStream(self) -> int:
        try:
            return int(self.app.active_stream.get())
        except Exception:
            return 1

    # -------------------------------------------------------- config IO
    @Slot(result=bool)
    def saveConfigDefaultDialog(self) -> bool:
        """Save Default (rail 12). Qt confirm via the shell dialog is handled
        in QML before this is called; we reuse the raw writers so the JSON
        format stays identical to Tk (same file, same schema)."""
        try:
            from core.settings import CONFIG_FILE_PATH, save_settings_to_file
            ok = save_settings_to_file(self.app.get_all_settings(), CONFIG_FILE_PATH)
            self.toastRequested.emit(
                "Default config saved" if ok else "Default config save failed",
                "success" if ok else "error")
            return bool(ok)
        except Exception as e:
            self.toastRequested.emit(f"Save failed: {e}", "error")
            return False

    @Slot(result=bool)
    def loadConfigDefault(self) -> bool:
        try:
            from core.settings import CONFIG_FILE_PATH, load_settings_from_file
            settings = load_settings_from_file(CONFIG_FILE_PATH)
            self.app.apply_settings(settings)
            self.state.bind_app(self.app)
            self.stateChanged.emit()
            self.metricsChanged.emit()
            self.nameplateChanged.emit()
            # apply_settings rebuilt the WLED list + master mapping on the
            # Python side; let those QML pages re-fetch (they listen on their
            # own signals, not stateChanged).
            self.wledChanged.emit()
            self.mappingChanged.emit()
            self.toastRequested.emit("Default config loaded", "success")
            return True
        except Exception as e:
            self.toastRequested.emit(f"Load failed: {e}", "error")
            return False

    @Slot(str, result=bool)
    def saveConfigAs(self, path: str) -> bool:
        try:
            from core.settings import save_settings_json
            ok = save_settings_json(self.app.get_all_settings(), path)
            self.toastRequested.emit(
                f"Config saved: {path}" if ok else "Config save failed",
                "success" if ok else "error")
            return bool(ok)
        except Exception as e:
            self.toastRequested.emit(f"Save failed: {e}", "error")
            return False

    @Slot(str, result=bool)
    def loadConfigFrom(self, path: str) -> bool:
        try:
            from core.settings import load_settings_json
            settings = load_settings_json(path)
            if not settings:
                self.toastRequested.emit("No settings in file", "error")
                return False
            self.app.apply_settings(settings)
            self.state.bind_app(self.app)
            self.stateChanged.emit()
            self.metricsChanged.emit()
            self.nameplateChanged.emit()
            # WLED list + master mapping were rebuilt on the Python side by
            # apply_settings; those QML pages listen on their own signals.
            self.wledChanged.emit()
            self.mappingChanged.emit()
            self.toastRequested.emit(f"Config loaded: {path}", "success")
            return True
        except Exception as e:
            self.toastRequested.emit(f"Load failed: {e}", "error")
            return False

    @Slot()
    def checkForUpdates(self) -> None:
        try:
            self.app.check_for_updates()
            self.toastRequested.emit("Update page opened in browser", "neutral")
        except Exception as e:
            self.toastRequested.emit(str(e), "error")

    # ------------------------------------------------------------- preview
    @Slot(int, result=bool)
    def previewActive(self, stream: int) -> bool:
        return self.preview.is_enabled(stream)

    @Slot(int)
    def togglePreview(self, stream: int) -> None:
        self.preview.toggle(stream)

    @Slot(int, result=bool)
    def previewStreamOn(self, stream: int) -> bool:
        return self.preview.stream_on(stream)

    @Slot(int, result=int)
    def previewFrameId(self, stream: int) -> int:
        return self.preview_host.frame_id(stream)

    @Slot(int, bool)
    def _feedActive(self, stream: int, active: bool) -> None:
        pass  # reserved: per-stream pump hints (PS5 uses global feed count)

    # ---------------------------------------------------------------- dock
    @Slot(bool)
    def setDockVisible(self, on: bool) -> None:
        self.state.set("shell.dock_visible", bool(on))
        self.shellChanged.emit()

    @Slot(int)
    def setDockStream(self, stream: int) -> None:
        self.state.set("shell.dock_stream", int(stream))

    def _disable_all_previews(self) -> None:
        """Close every preview surface (preview dock, float preview windows
        and the stream 1/2 preview flags) — the immediate effect of enabling
        Quick launch."""
        try:
            if bool(self.state.get("shell.dock_visible", False)):
                self.state.set("shell.dock_visible", False)
            for stream in (1, 2):
                win = self.preview.float_window(stream)
                if win is not None:
                    # same path as the user's X on the float window: hides the
                    # window and switches the stream's preview flag off
                    try:
                        win.close()
                    except Exception:
                        self.preview.on_float_closed(stream, win)
                elif self.preview.is_enabled(stream):
                    self.preview.set_enabled(stream, False)
        except Exception as e:
            print(f"[ERROR] QtBridge._disable_all_previews: {e}")
        self.shellChanged.emit()
        self.previewFlagsChanged.emit()
        self.shellChanged.emit()

    # -------------------------------------------------------- float preview
    @Slot(int)
    def floatOpen(self, stream: int) -> None:
        """Open or raise the single float window for this stream (PS3).
        The window itself lives in Shell.qml and answers floatWindowRegistered
        / onFloatClosed back to the service."""
        self.preview.set_enabled(stream, True)
        self.floatRequested.emit(int(stream))

    @Slot(int, bool)
    def floatWindowRegistered(self, stream: int, exists: bool) -> None:
        # Shell reports window existence; the Python dict stays authoritative.
        pass

    @Slot(int)
    def floatClosed(self, stream: int) -> None:
        """X on the float window = hide + flag off (PS3, Tk HighGUI parity)."""
        self.preview.set_enabled(stream, False)

    # service-facing registration, called by the QML float host
    @Slot(int)
    def floatMarkOpen(self, stream: int) -> None:
        self.preview.register_float(stream, "qml-float")

    @Slot(int)
    def floatUserClosed(self, stream: int) -> None:
        self.preview.on_float_closed(stream, "qml-float")

    @Slot(int)
    def floatSilentClosed(self, stream: int) -> None:
        self.preview.unregister_float(stream, "qml-float")

    # ======================================================== phase 3 (F3)
    # ---------------------------------------------------------- theme (4.1)
    @Slot(str)
    def setThemeMode(self, mode: str) -> None:
        if mode not in ("dark", "light", "system"):
            return
        self.state.set("shell.theme_mode", mode)
        self._apply_scheme(mode)
        # Persist immediately: saving only happened on programmatic exit
        # (requestExit) — closing the window with X bypasses it, so the
        # user's last choice was silently lost and the app booted back to
        # the OS default. Writing on change makes the choice stick.
        self._persist_shell()
        self.shellChanged.emit()

    def _apply_scheme(self, mode: str) -> None:
        try:
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QApplication
            hints = QApplication.instance().styleHints()
            scheme = {"dark": Qt.ColorScheme.Dark,
                      "light": Qt.ColorScheme.Light,
                      "system": Qt.ColorScheme.Unknown}[mode]
            hints.setColorScheme(scheme)  # V4: propagates into Theme.current
            self._apply_widget_qss(mode)
        except Exception as e:
            print(f"[WARN] theme switch failed: {e}")

    # ------------------------------------------- D7: presets + accent studio
    def _theme_maps(self):
        """theme_manager import (package context first, flat script root next)."""
        try:
            from backends.qt.theme_manager import overrides_for, PRESET_IDS
        except ImportError:
            from theme_manager import overrides_for, PRESET_IDS  # type: ignore
        return overrides_for, PRESET_IDS

    def _theme_key(self):
        preset = str(self.state.get("shell.theme_preset", "midnight"))
        try:
            hue = float(self.state.get("shell.theme_hue", -1.0))
        except (TypeError, ValueError):
            hue = -1.0
        return preset, hue

    def getThemeOverrides(self) -> dict:
        """Variant map consumed by Shell -> Theme.setOverrides (D7). Cached
        per (preset, hue): the map is rebuilt only on actual changes."""
        key = self._theme_key()
        if getattr(self, "_theme_ov_cache_key", None) != key:
            try:
                overrides_for, _ = self._theme_maps()
                self._theme_ov_cache = overrides_for(
                    key[0], key[1] if key[1] >= 0 else None)
            except Exception:
                self._theme_ov_cache = {}
            self._theme_ov_cache_key = key
        return self._theme_ov_cache

    @Slot(result="QStringList")
    def listThemePresets(self) -> list:
        try:
            _, preset_ids = self._theme_maps()
            return list(preset_ids)
        except Exception:
            return ["midnight"]

    @Slot(str, result="QStringList")
    def themeSwatches(self, name: str) -> list:
        try:
            try:
                from backends.qt.theme_manager import swatches
            except ImportError:
                from theme_manager import swatches  # type: ignore
            return list(swatches(name))
        except Exception:
            return ["#7aa2f7", "#7dcfff", "#9ece6a"]

    @Slot(str)
    def setThemePreset(self, name: str) -> None:
        try:
            _, preset_ids = self._theme_maps()
        except Exception:
            return
        if name not in preset_ids:
            return
        self.state.set("shell.theme_preset", name)
        self._persist_shell()
        self.themeChanged.emit()

    @Slot(float, bool)
    def setThemeHue(self, hue: float, persist: bool) -> None:
        """D7.3 studio: 0..360 live hue; persist=False while dragging the
        slider, True on release (no write-per-pixel to disk). Any negative
        value stores the -1 sentinel = preset default accent."""
        try:
            hue = float(hue)
        except (TypeError, ValueError):
            hue = -1.0
        hue = max(0.0, min(360.0, hue)) if hue >= 0 else -1.0
        self.state.set("shell.theme_hue", hue)
        if persist:
            self._persist_shell()
        self.themeChanged.emit()

    @Slot(result=float)
    def getThemeHue(self) -> float:
        return self._theme_key()[1]

    @Property("QVariantMap", notify=themeChanged)
    def themeOverrides(self) -> dict:  # noqa: N802 (D7 preset/studio map)
        return self.getThemeOverrides()

    def _apply_widget_qss(self, mode: str) -> None:
        """D3.3: style the un-QML-able widgets (native file dialogs,
        QMessageBox on legacy paths) with the generated qss/theme-*.qss —
        the same tokens as Theme.qml, so pickers match the shell."""
        import os
        try:
            from PySide6.QtWidgets import QApplication
            eff = mode
            if eff == "system":
                from PySide6.QtCore import Qt
                eff = ("light" if QApplication.instance().styleHints()
                       .colorScheme == Qt.ColorScheme.Light else "dark")
            qss = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "qss", f"theme-{eff}.qss")
            with open(qss, encoding="utf-8") as f:
                QApplication.instance().setStyleSheet(f.read())
        except Exception:
            pass

    def applyTheme(self) -> None:
        """Called by QtBackend.boot(): apply the persisted theme scheme."""
        self._apply_scheme(str(self.state.get("shell.theme_mode", "dark")))

    # ------------------------------------------- D3.1: frameless DWM corners
    @Slot("QVariant", bool)
    def setFrameRounded(self, window, rounded: bool) -> None:
        """Apply DWMWA_WINDOW_CORNER_PREFERENCE (Win11+) to a (frameless)
        top-level window's native handle. Rounded when asked explicitly;
        native frames ignore it. Stub windows / non-Win11: silent no-op."""
        import sys
        if sys.platform != "win32" or window is None:
            return
        try:
            import ctypes
            hwnd = int(window.winId())
        except Exception:
            return
        if not hwnd:
            return
        try:
            DWMWA_WINDOW_CORNER_PREFERENCE = 33
            DWMWCP_DONOTROUND = 1
            DWMWCP_ROUND = 2
            pref = ctypes.c_int(DWMWCP_ROUND if rounded else DWMWCP_DONOTROUND)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(pref), ctypes.sizeof(pref))
        except Exception:
            pass    # Win10 without the attribute: nothing to do

    # ------------------------------------------------------ dialogs (F2.6)
    # NOTE (V33): the static getOpenFileName/getSaveFileName use the native
    # Windows dialog, which spins a NESTED modal event loop while the QML
    # handler that called us is still on the C++ stack. _dialog_depth keeps
    # _pump_ui frozen for the duration so no pump signal can rebuild QML
    # models (and destroy delegates) under the running handler.
    @Slot(str, str, result=str)
    def openFileDialog(self, title: str, nameFilter: str) -> str:
        from PySide6.QtWidgets import QFileDialog
        self._dialog_depth += 1
        try:
            path, _ = QFileDialog.getOpenFileName(None, title, "", nameFilter)
        finally:
            self._dialog_depth -= 1
        return path

    @Slot(str, str, str, result=str)
    def saveFileDialog(self, title: str, nameFilter: str,
                       suggested: str) -> str:
        from PySide6.QtWidgets import QFileDialog
        self._dialog_depth += 1
        try:
            path, _ = QFileDialog.getSaveFileName(None, title, suggested,
                                                  nameFilter)
        finally:
            self._dialog_depth -= 1
        return path

    # --------------------------------------------------- calibration (F3.1)
    # Mirror of the Tk display order in calibration_window_stream1.py,
    # including its intentional label<->zone swaps (Red shows zone "blue").
    CALIB_DISPLAY = (
        ("White", "white", ("R", "G", "B")),
        ("RGB", None, (("Red", "blue", "R"),
                       ("Green", "green", "G"),
                       ("Blue", "red", "B"))),
        ("Yellow", "cyan", ("R", "G")),
        ("Cyan", "yellow", ("G", "B")),
        ("Magenta", "magenta", ("R", "B")),
    )
    CHANNEL_IDX = {"R": 2, "G": 1, "B": 0}

    def _lut_scale(self, stream: int) -> int:
        try:
            return max(2, int(self.state.get(
                "lut_size2" if stream == 2 else "lut_size1", 64)))
        except (TypeError, ValueError):
            return 64

    def _calib_dict(self, stream: int):
        return (self.app.global_calibration2 if stream == 2
                else self.app.global_calibration)

    # ---- Nav-rail Calibration dot (K3): green success badge when calibration
    # is ON for a stream and (a slider is off 1.0  OR  an external LUT file is
    # applied to the current SDR/HDR content mode) — same dot as the active
    # stream indicator, NOT a text/icon recolor.
    def _calib_stream_moved(self, stream: int) -> bool:
        """True if that stream's built-in calibration has any coeff != 1.0."""
        calib = self._calib_dict(stream)
        for coeffs in calib.values():
            for c in coeffs:
                try:
                    if abs(float(c) - 1.0) > 1e-6:
                        return True
                except (TypeError, ValueError):
                    continue
        return False

    def _calib_lut_applied(self, stream: int) -> bool:
        """True if an external LUT file is applied for the CURRENT content mode."""
        if not bool(self.state.get("external_lut_enabled", False)):
            return False
        mode = "hdr" if bool(self.app.hdr_active) else "sdr"
        lut = getattr(self.app, f"external_lut_{mode}_{stream}")
        if lut is None:
            return False
        path = str(getattr(
            self.app, f"external_lut_{mode}_{stream}_path", "") or "")
        return bool(path)

    def _calib_active(self) -> bool:
        for stream in (1, 2):
            if not bool(self.state.get(f"calibration{stream}_enabled", False)):
                continue
            if self._calib_stream_moved(stream) or self._calib_lut_applied(stream):
                return True
        return False

    def _iter_calib_rows(self, stream: int):
        """Yield (group_title, row) in Tk display order; value = coeff_to_slider.

        `group_title` is the color band the row belongs to (White / RGB /
        Yellow / Cyan / Magenta) so the QML card can render each color in its
        own bordered block while `calibRows` keeps the flat Tk order."""
        calib = self._calib_dict(stream)
        scale = self._lut_scale(stream)

        def emit(label, zone, ch):
            idx = self.CHANNEL_IDX[ch]
            try:
                coeff = float(calib[zone][idx])
            except (KeyError, IndexError, TypeError, ValueError):
                coeff = 1.0
            value = max(0, min(scale - 1, int(coeff * (scale - 1))))
            return {"label": label, "ch": ch, "zone": zone,
                    "idx": idx, "value": value, "max": scale - 1}

        for title, zone, channels in self.CALIB_DISPLAY:
            if zone is None:  # the "RGB" block carries per-row zones
                for row_label, row_zone, ch in channels:
                    yield title, emit(f"{row_label} {ch}", row_zone, ch)
            else:
                for ch in channels:
                    yield title, emit(f"{title} {ch}", zone, ch)

    @Slot(int, result="QVariantList")
    def calibRows(self, stream: int) -> list:
        """Slider rows [12] in Tk display order; value = coeff_to_slider."""
        return [row for _title, row in self._iter_calib_rows(stream)]

    @Slot(int, result="QVariantList")
    def calibGroups(self, stream: int) -> list:
        """Rows nested per color band: [{title, rows:[row]}] (White/RGB/Yellow/
        Cyan/Magenta) in the same Tk order as `calibRows`, so the card can wrap
        each band in its own bordered block."""
        groups = {}
        order = []
        for title, row in self._iter_calib_rows(stream):
            if title not in groups:
                groups[title] = {"title": title, "rows": []}
                order.append(title)
            groups[title]["rows"].append(row)
        return [groups[t] for t in order]

    @Slot(int, str, int, int)
    def calibSet(self, stream: int, zone: str, idx: int, value: int) -> None:
        """slider_to_coeff on write, then async rebuild (Tk parity)."""
        scale = self._lut_scale(stream)
        coeff = float(value) / max(1, scale - 1)
        try:
            self._calib_dict(stream)[zone][idx] = coeff
        except (KeyError, IndexError, TypeError) as e:
            print(f"[ERROR] calibSet: {e}")
            return
        self._calibRebuild(stream)
        self.metricsChanged.emit()   # recalib nav dot (nav rail K3)

    def _calibRebuild(self, stream: int) -> None:
        from image.image_processor import generate_3d_lut_async
        calib = self._calib_dict(stream)
        lut_attr = "global_lut2" if stream == 2 else "global_lut"

        def done(lut, attr=lut_attr):
            setattr(self.app, attr, lut)   # worker-thread attr write is GIL-safe
        try:
            generate_3d_lut_async(calib, size=self._lut_scale(stream),
                                  callback=done)
        except Exception as e:
            print(f"[ERROR] calibration rebuild: {e}")

    @Slot(int)
    def calibApply(self, stream: int) -> None:
        # Applying is an explicit "use this" action: make sure the pipeline
        # actually consumes it (stream_processor gates on calibration*_enabled,
        # default False — the Qt card has no separate toggle, so force it on).
        self._calibEnable(stream, True)
        self._calibRebuild(stream)
        self.toastRequested.emit(f"Calibration applied to stream {stream}",
                                 "success")

    def _calibEnable(self, stream: int, on: bool) -> None:
        key = "calibration2_enabled" if stream == 2 else "calibration1_enabled"
        if bool(self.state.get(key, False)) != bool(on):
            self.state.set(key, bool(on))
            self.toastRequested.emit(
                f"Calibration {'enabled' if on else 'disabled'} for stream {stream}",
                "neutral" if not on else "success")
            self.metricsChanged.emit()   # recalib nav dot (nav rail K3)

    @Slot(int)
    def calibReset(self, stream: int) -> None:
        calib = self._calib_dict(stream)
        for zone in list(calib):
            calib[zone] = [1.0, 1.0, 1.0]
        self._calibRebuild(stream)
        self.lutChanged.emit()
        self.metricsChanged.emit()   # recalib nav dot (nav rail K3)
        self.toastRequested.emit(
            f"Calibration reset to 1.0 on stream {stream}", "neutral")

    @Slot(int, int)
    def setLutSize(self, stream: int, size: int) -> None:
        key = "lut_size2" if stream == 2 else "lut_size1"
        self.state.set(key, int(size))
        self.lutChanged.emit()          # QML re-fetches calibRows

    @staticmethod
    def _lut_dim(lut) -> int:
        try:
            return int(lut.shape[0])
        except (AttributeError, IndexError, TypeError, ValueError):
            return 0

    @Slot(int, str, result="QVariantMap")
    def lutInfo(self, stream: int, mode: str) -> dict:
        """Mirror of update_lut_info_labels (Tk): size^3 + source + path."""
        base = self._lut_scale(stream)
        ext = getattr(self.app, f"external_lut_{mode.lower()}_{stream}", None)
        enabled = bool(self.state.get("external_lut_enabled", False))
        is_ext = enabled and ext is not None
        size = base
        if is_ext:
            size = self._lut_dim(ext) or base
            if bool(self.state.get(f"interp_{mode.lower()}_{stream}", False)):
                size = 256
        path = str(getattr(
            self.app, f"external_lut_{mode.lower()}_{stream}_path", "") or "")
        return {"size": int(size),
                "source": "External" if is_ext else "Built-in",
                "path": path}

    @Slot(int, str)
    def loadLutViaDialog(self, stream: int, mode: str) -> None:
        """Qt replacement for app.load_external_lut(): native QFileDialog
        instead of the Tk dialog (the Tk root is not pumped in Qt mode).
        Same loaders and same state as LUTManager.load_external."""
        path = self.openFileDialog("Select LUT File",
                                   "LUT files (*.npy *.cube *.txt)")
        if not path:
            return
        try:
            import numpy as np
            lm = self.app.lut_manager
            if path.endswith(".npy"):
                lut = np.load(path)
                lut = lut[..., ::-1]      # RGB to BGR (Tk parity)
            elif path.endswith(".cube"):
                lut = lm.load_cube(path)
            else:
                self.toastRequested.emit("Unsupported LUT format", "error")
                return
            lm.set(stream, mode, lut, path)
            interp_key = f"interp_{mode.lower()}_{stream}"
            if bool(self.state.get(interp_key, False)):
                lm.interpolate_to_256(stream, mode)
            self._calibEnable(stream, True)   # pipeline gate — see stream_processor:150
            self.toastRequested.emit(f"LUT loaded: S{stream} {mode}",
                                     "success")
        except Exception as e:
            self.toastRequested.emit(f"LUT load failed: {e}", "error")
        self.lutChanged.emit()

    @Slot(int, str, bool)
    def setInterp(self, stream: int, mode: str, on: bool) -> None:
        """Tk parity: on -> interpolate the external LUT to 256^3,
        off -> reload the original from the saved path."""
        key = f"interp_{mode.lower()}_{stream}"
        self.state.set(key, bool(on))
        try:
            if on:
                if self.app.lut_manager.get(stream, mode) is not None:
                    self.app.lut_manager.interpolate_to_256(stream, mode)
            else:
                from image.calibration_window_stream1 import _restore_external_lut
                _restore_external_lut(self.app, stream, mode)
        except Exception as e:
            print(f"[WARN] interp {mode} S{stream}: {e}")
        self.lutChanged.emit()
        self.metricsChanged.emit()   # recalib nav dot (nav rail K3)

    # ------------------------------------------------------------ WLED (F3.2)
    @Slot(result="QVariantList")
    def wledDevices(self) -> list:
        devices = self.app.WLED_DEVICES
        power = self.app.wled_dev_power
        out = []
        for i, d in enumerate(devices):
            p = power.get(d.get("ip"), {}) or {}
            out.append({
                "index": i,
                "ip": str(d.get("ip", "")),
                "name": str(d.get("name", "") or d.get("ip", "")),
                "online": bool(d.get("online", False)),
                "stream": int(d.get("stream", 1) or 1),
                "mode": str(d.get("mode", "stream")),
                "protocol": str(d.get("protocol", "DDP")),
                "length": int(d.get("length", 0) or 0),
                "amps": round(float(p.get("current_ma", 0.0)) / 1000.0, 2),
                "watts": round(float(p.get("power_w", 0.0)), 1),
            })
        return out

    @Slot(result="QVariantList")
    def wledDiscovered(self) -> list:
        """Discovered modules for the page dropdown. Entries already in
        WLED_DEVICES get the same "  ✓ ADDED" marker as the Tk combo
        (parity with WLEDManager._refresh_wled_combo_display); the marker
        lives on the Python side because QML sources must stay ASCII."""
        raw = [str(s) for s in self.app.wled.discovered]
        added = {str(d.get("ip", "")) for d in self.app.WLED_DEVICES}
        out = []
        for entry in raw:
            cleaned = entry.replace("  ✓ ADDED", "").rstrip()
            out.append(cleaned + "  ✓ ADDED" if cleaned.split(" ")[0] in added
                       else cleaned)
        return out

    @Slot()
    def scanWled(self) -> None:
        try:
            self.app.scan_wled_devices()
            self.toastRequested.emit("Scanning WLED devices…", "neutral")
        except Exception as e:
            self.toastRequested.emit(f"Scan failed: {e}", "error")

    @Slot(str)
    def addWled(self, ip: str) -> None:
        try:
            self.app.wled_ip_var.set(str(ip).strip())
            self.app.add_wled_device_from_input()
        except Exception as e:
            self.toastRequested.emit(f"Add failed: {e}", "error")
        self.wledChanged.emit()

    @Slot(int)
    def removeWled(self, index: int) -> None:
        try:
            self.app.wled.remove_wled_device(int(index))
        except Exception as e:
            print(f"[ERROR] removeWled: {e}")
        self.wledChanged.emit()

    @Slot(int)
    def cycleWledMode(self, index: int) -> None:
        try:
            dev = self.app.WLED_DEVICES[int(index)]
            self.app.cycle_dev_mode(dev)
        except Exception as e:
            print(f"[ERROR] cycleWledMode: {e}")
        self.wledChanged.emit()

    @Slot(int)
    def toggleWledProtocol(self, index: int) -> None:
        """Flip a module DDP <-> E1.31 and rebuild routing (Tk _toggle_proto)."""
        try:
            dev = self.app.WLED_DEVICES[int(index)]
            dev["protocol"] = ("E1.31" if dev.get("protocol", "DDP") == "DDP"
                               else "DDP")
            self.app.rebuild_master_mapping()
            try:
                self.app._update_sacn_managers()
            except Exception:
                pass
        except Exception as e:
            print(f"[ERROR] toggleWledProtocol: {e}")
        self.wledChanged.emit()

    @Slot(result=int)
    def sacnUniverseCount(self) -> int:
        total = 0
        for d in self.app.WLED_DEVICES:
            if d.get("protocol") != "E1.31":
                continue
            try:
                from network.e131_controller import get_universe_count
                total += int(get_universe_count(int(d.get("length", 0) or 0)))
            except Exception:
                total += 0
        return total

    @Slot(int)
    def toggleWledStream(self, index: int) -> None:
        try:
            self.app.wled_devices.toggle_stream(int(index))
        except Exception as e:
            print(f"[ERROR] toggleWledStream: {e}")
        self.wledChanged.emit()

    @Slot(int)
    def testWled(self, index: int) -> None:
        """Per-module R-G-B test flash (Tk "Test" button; threaded inside)."""
        try:
            dev = self.app.WLED_DEVICES[int(index)]
            self.app.wled.test_wled_device(dev.get("ip"), dev.get("length", 0))
            self.toastRequested.emit(f"Testing {dev.get('ip')} (R-G-B)...",
                                     "neutral")
        except Exception as e:
            self.toastRequested.emit(f"Test failed: {e}", "error")

    @Slot(str)
    def openWledWebUi(self, ip: str) -> None:
        """Open the module's WLED web interface in the default browser
        (Tk "Browser" button parity)."""
        import webbrowser
        ip = str(ip or "").strip()
        if not ip:
            return
        url = ip if ip.startswith("http") else f"http://{ip}"
        try:
            webbrowser.open(url)
            self.toastRequested.emit(f"Opening {url}", "neutral")
        except Exception as e:
            self.toastRequested.emit(f"Open failed: {e}", "error")

    @Slot(int)
    def loadWledMapping(self, index: int) -> None:
        """Per-module mapping load (Tk "Load Mapping" button). The Qt page
        picks the file with the native QFileDialog and hands the path to the
        shared loader; the Tk dialog path stays for the Tk backend.

        V33: deferred one tick (QTimer.singleShot(0)). QML invokes this from
        the device delegate's clicked handler; the native dialog would then
        run its nested modal loop with that handler still on the stack, and
        the wledChanged pump firing inside the loop (a module added / online
        state flipping during the dialog) rebuilds the delegate list and
        destroys the running handler's button — Qt hard-aborts on that.
        singleShot(0) returns the handler first, then opens the dialog.
        """
        QTimer.singleShot(0, lambda: self._loadWledMappingNow(int(index)))

    def _loadWledMappingNow(self, index: int) -> None:
        try:
            path = self.openFileDialog("Select Mapping File",
                                       "Text files (*.txt)")
            if not path:
                return
            self.app.load_mapping_for_device(index, path)
            dev = self.app.WLED_DEVICES[index]
            self.toastRequested.emit(
                f"Mapping: {dev.get('length', 0)} px on {dev.get('ip')}",
                "success")
        except Exception as e:
            self.toastRequested.emit(f"Mapping load failed: {e}", "error")
        self.wledChanged.emit()

    # ------------------------------------------------------------ power (F3.3)
    @Slot(int, result="QVariantMap")
    def ledStatus(self, stream: int) -> dict:
        """Power/overheat live status (Tk _poll equivalent, F3.3)."""
        app = self.app
        pl = float(getattr(app, f"_pl_factor_s{stream}", 1.0))
        stats = getattr(app, f"_oh_stats_s{stream}") or {}

        def fnum(key):
            return float(stats.get(key, 0.0))
        return {
            "plActive": pl < 0.999, "plFactor": pl,
            "ohActive": getattr(app, f"_oh_px_s{stream}") is not None,
            "tNowMax": fnum("t_now_max"), "tPredMax": fnum("t_pred_max"),
            "tLimit": fnum("t_limit"), "tFloor": fnum("t_floor"),
            "gMinActual": fnum("g_min_actual"), "hasStats": bool(stats),
            "zonesDimmed": int(stats.get("zones_dimmed", 0) or 0),
            "mapUsed": bool(stats.get("map_used", True)),
        }

    @Slot(int, str, result=float)
    def ledSettingReal(self, stream: int, key: str) -> float:
        try:
            return float(self.app._led_settings(stream).get(key, 0.0))
        except Exception:
            return 0.0

    @Slot(int, str, result=bool)
    def ledSettingBool(self, stream: int, key: str) -> bool:
        try:
            return bool(self.app._led_settings(stream).get(key, False))
        except Exception:
            return False

    @Slot(int, str, float)
    def setLedSettingReal(self, stream: int, key: str, value: float) -> None:
        """Live apply, same clamps as ui_panels.on_led_setting_change."""
        try:
            v = float(value)
        except (TypeError, ValueError):
            return
        if v < 0:
            v = 0.0
        st = self.app._led_settings(stream)
        if key == "led_voltage":
            v = max(3.0, min(5.2, v))
        st[key] = v

    @Slot(int, str, bool)
    def setLedSettingBool(self, stream: int, key: str, value: bool) -> None:
        app = self.app
        st = app._led_settings(stream)
        value = bool(value)
        st[key] = value
        if key == "power_limit_enabled" and not value:
            setattr(app, f"_pl_factor_s{stream}", 1.0)
        elif key == "overheat_enabled" and not value:
            setattr(app, f"_oh_px_s{stream}", None)
            setattr(app, f"_oh_gain_s{stream}", None)

    @Slot(int, str)
    def setPowerLimitMode(self, stream: int, mode: str) -> None:
        self.app._led_settings(stream)["power_limit_smooth"] = (mode == "smooth")

    @Slot(int)
    def resetThermal(self, stream: int) -> None:
        try:
            self.app.thermal.reset(int(stream))
            self.thermalChanged.emit()
            self.toastRequested.emit(
                f"Thermal map reset (cool down) S{stream}", "neutral")
        except Exception as e:
            self.toastRequested.emit(f"Reset failed: {e}", "error")

    @Slot(int, result="QVariantMap")
    def thermalStats(self, stream: int) -> dict:
        stats = {}
        if self.thermal_host is not None:
            stats = self.thermal_host.stats(stream)
        return stats

    @Slot(int, result=int)
    def thermalFrameId(self, stream: int) -> int:
        return self.thermal_host.counter(stream) if self.thermal_host else 0

    @Slot(int, int, int, result=float)
    def thermalZoneTemp(self, stream: int, gx: int, gy: int) -> float:
        """F4.4 hover zone -> tooltip (grid coords, -1 = outside/no model)."""
        if self.thermal_host is None:
            return -1.0
        return self.thermal_host.zone_temp(int(stream), int(gx), int(gy))

    @Slot(bool)
    def thermalViewActive(self, active: bool) -> None:
        if self.thermal_host is not None:
            if active:
                self.thermal_host.view_enter()
            else:
                self.thermal_host.view_leave()

    # ----------------------------------------------- shader optimization (F3.4)
    @Slot(result="QVariantMap")
    def shaderSnapshot(self) -> dict:
        app = self.app
        prec = dict(app.shader_precision)
        from gui.optimization_window import PIXEL_LIMIT_VALUES, SHADER_TASKS
        rows = [{"key": key, "label": label,
                 "value": str(prec[key])}
                for key, label in SHADER_TASKS]
        return {
            "rows": rows,
            "pixelLimit": int(app.pixel_limit),
            "pixelValues": [int(v) for v in PIXEL_LIMIT_VALUES],
            "coordMode": str(app.coordinate_recalc_mode),
            "separable": bool(getattr(app, "use_separable", True)),
        }

    def _push_shader(self) -> None:
        try:
            from gui.optimization_window import _push_to_dll
            _push_to_dll(self.app)   # same DLL path as the Tk window
        except Exception as e:
            print(f"[WARN] shader push: {e}")

    @Slot(str, str)
    def setShaderPrecision(self, key: str, value: str) -> None:
        if value not in ("fp16", "fp32"):
            return
        self.app.shader_precision[key] = value
        self._push_shader()
        self.shaderChanged.emit()

    @Slot(int)
    def setPixelLimit(self, value: int) -> None:
        self.app.pixel_limit = int(value)
        self._push_shader()
        self.shaderChanged.emit()

    @Slot(str)
    def setCoordMode(self, mode: str) -> None:
        if mode not in ("once", "frame"):
            return
        self.app.coordinate_recalc_mode = mode
        self._push_shader()
        self.shaderChanged.emit()

    @Slot(bool)
    def setSeparable(self, on: bool) -> None:
        app = self.app
        app.use_separable = bool(on)
        try:
            bridge_ctl = app.bridge
            if bridge_ctl is not None:
                with app.dll_lock:
                    bridge_ctl.set_separable_mode(bool(on))
        except Exception as e:
            print(f"[WARN] set_separable_mode: {e}")
        self.shaderChanged.emit()

    # ------------------------------------------------------------ info (F3.5)
    @Slot(result=str)
    def configPath(self) -> str:
        from core.settings import CONFIG_FILE_PATH
        return str(CONFIG_FILE_PATH)

    @Slot(result=int)
    def configSize(self) -> int:
        try:
            import os

            from core.settings import CONFIG_FILE_PATH
            return int(os.path.getsize(CONFIG_FILE_PATH))
        except OSError:
            return 0

    @Slot(result=str)
    def diagnosticsText(self) -> str:
        m = self.metrics
        n = self.nameplate
        dev = self.app.WLED_DEVICES
        lines = [
            f"version    : {self.appVersion()}",
            f"uptime     : {int(m['uptimeSec'])} s",
            f"active page: {self.state.get('shell.active_page', 'capture')}",
            f"monitor    : {self.state.get('monitor_index', 0)}",
            f"capture    : {m['captureFps']} fps, "
            f"{m['captureDelayMs']:.2f} ms",
            f"pipeline   : {m['pipelineDelayMs']:.2f} ms",
            f"preview    : s1 {m['previewFps1']} fps / "
            f"s2 {m['previewFps2']} fps, "
            f"{m['previewDelayMs']:.2f} ms",
            f"ddp        : s1 {m['ddpFps1']} / s2 {m['ddpFps2']} fps",
            f"sacn       : s1 {m['sacnFps1']} / s2 {m['sacnFps2']} fps",
            f"signal     : {n['resolution']} {n['mode']} "
            f"{'HDR' if n['hdr'] else 'SDR'}",
            f"nits       : peak {n['peakNits']:.0f} / "
            f"avg {n['avgNits']:.0f}",
            f"power      : s1 {m['watts1']:.1f} W | "
            f"s2 {m['watts2']:.1f} W",
            f"temp       : s1 {m['maxTemp1']:.1f} C | "
            f"s2 {m['maxTemp2']:.1f} C"
            f"{' OVERHEAT' if m['overheat'] else ''}",
            f"wled       : {len(dev)} modules, "
            f"{sum(1 for d in dev if d.get('online'))} online",
            f"config     : {self.configPath()}",
        ]
        return "\n".join(lines)

    # ------------------------------------------------------------- tabs (K5)
    @Slot(str, str, result=str)
    def getTab(self, page: str, fallback: str) -> str:
        ts = self.state.get("shell.tab_state", {}) or {}
        return str(ts.get(page, fallback))

    @Slot(str, str)
    def setTab(self, page: str, tab: str) -> None:
        ts = dict(self.state.get("shell.tab_state", {}) or {})
        ts[page] = tab
        self.state.set("shell.tab_state", ts)

    # --------------------------------------------------- WLED color (K11)
    @Slot(result=bool)
    def colorRevealed(self) -> bool:
        return bool(self.state.get("shell.color_revealed", False))

    @Slot()
    def revealColor(self) -> None:
        if not self.colorRevealed():
            self.state.set("shell.color_revealed", True)
            self.shellChanged.emit()

    @Slot(str, int, int, int, int)
    def wledColorChange(self, ip: str, r: int, g: int, b: int,
                        bri: int) -> None:
        try:
            self.app.wled._on_wled_color_change(ip, r, g, b, bri)
        except Exception as e:
            print(f"[WARN] wledColorChange: {e}")

    @Slot(int, int, int, int)
    def wledColorApplyAll(self, r: int, g: int, b: int, bri: int) -> None:
        try:
            self.app.wled.apply_color_to_all_wled(r, g, b, bri)
            self.toastRequested.emit("Color applied to all modules",
                                     "success")
        except Exception as e:
            self.toastRequested.emit(f"Apply failed: {e}", "error")

    @Slot()
    def pushShaderNow(self) -> None:
        self._push_shader()
        self.toastRequested.emit("Shader params pushed to DLL", "success")
        self.shaderChanged.emit()

    # ============================================== phase 4: curves (F4.2/F4.3)
    # The 64-point arrays on the app are the single source of truth (same
    # reference-contract as custom_gamma_state: in-place writes only). QML
    # CurveEditor drags call the per-point setters below; after every write
    # curveChanged re-fetches every live editor (page + float stay in sync).
    GAMMA_POINTS = 64

    def _gamma_attrs(self, stream: int):
        s = str(int(stream))
        app = self.app
        return {
            "mono": getattr(app, f"custom_gamma_mono{s}"),
            "r": getattr(app, f"custom_gamma_sdr_r{s}"),
            "g": getattr(app, f"custom_gamma_sdr_g{s}"),
            "b": getattr(app, f"custom_gamma_sdr_b{s}"),
            "mode_var": getattr(app, f"custom_gamma_rgb_mode{s}"),
            "strength": getattr(app, f"saved_curve_strength{s}"),
            "strength_mono": getattr(app, f"saved_curve_strength_mono{s}"),
            "bias": getattr(app, f"saved_bias{s}"),
            "bias_mono": getattr(app, f"saved_bias_mono{s}"),
            "enabled": getattr(app, f"saved_custom_gamma_enabled{s}"),
            "enabled_mono": getattr(app, f"saved_custom_gamma_enabled_mono{s}"),
            "saved_mono": getattr(app, f"saved_custom_gamma_mono{s}"),
            "saved_r": getattr(app, f"saved_custom_gamma_sdr_r{s}"),
            "saved_g": getattr(app, f"saved_custom_gamma_sdr_g{s}"),
            "saved_b": getattr(app, f"saved_custom_gamma_sdr_b{s}"),
        }

    def _pq_attrs(self, stream: int):
        s = str(int(stream))
        app = self.app
        return {
            "mono": getattr(app, f"pq_values_mono{s}"),
            "r": getattr(app, f"pq_values_r{s}"),
            "g": getattr(app, f"pq_values_g{s}"),
            "b": getattr(app, f"pq_values_b{s}"),
            "mode_var": getattr(app, f"pq_rgb_mode{s}"),
            "strength": getattr(app, f"pq_curve_strength{s}"),
            "strength_mono": getattr(app, f"pq_curve_strength_mono{s}"),
            "bias": getattr(app, f"pq_curve_bias{s}"),
            "bias_mono": getattr(app, f"pq_curve_bias_mono{s}"),
        }

    @staticmethod
    def _linear_gamma(n: int = 64):
        # Tk parity with custom_gamma_s1.reset_curve (disabled branch):
        # 0,4,8 ... 252,255
        return [float(i * 4) if i < n - 1 else 255.0 for i in range(n)]

    def _is_mono(self, mode_var) -> bool:
        # 1.2 trap: stored "rgb" == Mono, "separate" == RGB (labels only here)
        return str(mode_var.get()) == "rgb"

    @Slot(int, result="QVariantMap")
    def gammaSnapshot(self, stream: int) -> dict:
        a = self._gamma_attrs(int(stream))
        # The editor always renders the saved_* curves: with "Standard stream"
        # gamma, on_mode_change forces the LIVE arrays linear for the pipeline,
        # while saved_* keeps the real curve (every edit mirrors both in
        # lockstep, so the two only differ in that mode). Reading the live
        # arrays showed a straight line under an enabled x2.0 slider.
        return {
            "points": self.GAMMA_POINTS,
            "mode": str(a["mode_var"].get()),
            "max": 255.0,
            "curveMono": [float(x)
                          for x in a["saved_mono"][:self.GAMMA_POINTS]],
            "curveR": [float(x) for x in a["saved_r"][:self.GAMMA_POINTS]],
            "curveG": [float(x) for x in a["saved_g"][:self.GAMMA_POINTS]],
            "curveB": [float(x) for x in a["saved_b"][:self.GAMMA_POINTS]],
            "strengthMono": float(a["strength_mono"].get()),
            "strength": float(a["strength"].get()),
            "biasMono": float(a["bias_mono"].get()),
            "bias": float(a["bias"].get()),
            "enabledMono": bool(a["enabled_mono"].get()),
            "enabled": bool(a["enabled"].get()),
        }

    @Slot(int, str, int, float)
    def gammaSetPoint(self, stream: int, channel: str, idx: int,
                      value: float) -> None:
        """One point of the 64 (0..255) — Tk slider callback parity:
        write the live array AND the saved_* twin in place."""
        idx = max(0, min(self.GAMMA_POINTS - 1, int(idx)))
        v = max(0.0, min(255.0, float(value)))
        a = self._gamma_attrs(int(stream))
        try:
            a[channel][idx] = v            # in-place (reference contract)
            a[f"saved_{channel}"][idx] = v
        except (KeyError, IndexError, TypeError) as e:
            print(f"[ERROR] gammaSetPoint: {e}")
            return
        self.curveChanged.emit()

    def _gammaRegen(self, stream: int, force: bool = False) -> None:
        """update_curve_from_controls (Tk parity): regenerate the CURRENT
        mode's curves from strength/bias and persist params + 64 points.
        When the mode's Enable is off, Tk's function returns early - no
        curve is written (force=True is used by reset, which has its own
        branch for the disabled case and never calls regen there)."""
        a = self._gamma_attrs(int(stream))
        is_mono = self._is_mono(a["mode_var"])
        enabled = bool((a["enabled_mono"] if is_mono
                        else a["enabled"]).get())
        if not enabled and not force:
            self.curveChanged.emit()
            return
        from image.custom_gamma_s1 import apply_shadow_bias_to_custom_gamma, generate_custom_gamma_curve
        strength = float(a["strength_mono"].get()) if is_mono \
            else float(a["strength"].get())
        bias = float(a["bias_mono"].get()) if is_mono else float(a["bias"].get())
        base = generate_custom_gamma_curve(strength=strength,
                                           points=self.GAMMA_POINTS)
        biased = apply_shadow_bias_to_custom_gamma(base, bias)
        if is_mono:
            a["mono"][:self.GAMMA_POINTS] = biased[:self.GAMMA_POINTS]
        else:
            a["r"][:self.GAMMA_POINTS] = biased[:self.GAMMA_POINTS]
            a["g"][:self.GAMMA_POINTS] = biased[:self.GAMMA_POINTS]
            a["b"][:self.GAMMA_POINTS] = biased[:self.GAMMA_POINTS]
        a["saved_mono"][:self.GAMMA_POINTS] = a["mono"][:self.GAMMA_POINTS]
        a["saved_r"][:self.GAMMA_POINTS] = a["r"][:self.GAMMA_POINTS]
        a["saved_g"][:self.GAMMA_POINTS] = a["g"][:self.GAMMA_POINTS]
        a["saved_b"][:self.GAMMA_POINTS] = a["b"][:self.GAMMA_POINTS]
        self.curveChanged.emit()

    @Slot(int, float)
    def gammaSetStrength(self, stream: int, value: float) -> None:
        """Curve Strength slider (0.5..4.0) for the current mode (Tk parity:
        regenerates only the visible mode, persists the param)."""
        a = self._gamma_attrs(int(stream))
        if self._is_mono(a["mode_var"]):
            a["strength_mono"].set(float(value))
        else:
            a["strength"].set(float(value))
        self._gammaRegen(stream)

    @Slot(int, float)
    def gammaSetBias(self, stream: int, value: float) -> None:
        a = self._gamma_attrs(int(stream))
        if self._is_mono(a["mode_var"]):
            a["bias_mono"].set(float(value))
        else:
            a["bias"].set(float(value))
        self._gammaRegen(stream)

    @Slot(int, bool, result=bool)
    def gammaSetEnabled(self, stream: int, enabled: bool) -> bool:
        """toggle_gamma (Tk parity): disable keeps params but restores the
        linear curve for the current mode; enable regenerates from params."""
        a = self._gamma_attrs(int(stream))
        is_mono = self._is_mono(a["mode_var"])
        enabled = bool(enabled)
        target = a["enabled_mono"] if is_mono else a["enabled"]
        target.set(enabled)
        if enabled:
            self._gammaRegen(stream)
            return True
        lin = self._linear_gamma()
        if is_mono:
            a["mono"][:self.GAMMA_POINTS] = lin
            a["saved_mono"][:self.GAMMA_POINTS] = lin
        else:
            for ch in ("r", "g", "b"):
                a[ch][:self.GAMMA_POINTS] = lin
                a[f"saved_{ch}"][:self.GAMMA_POINTS] = lin
        self.curveChanged.emit()
        return True

    @Slot(int)
    def gammaReset(self, stream: int) -> None:
        """reset_curve (CURRENT mode): strength=2.0 bias=0.025 and
        regenerated curve when enabled; linear + params reset when disabled."""
        a = self._gamma_attrs(int(stream))
        is_mono = self._is_mono(a["mode_var"])
        enabled = bool((a["enabled_mono"] if is_mono
                        else a["enabled"]).get())
        if is_mono:
            a["strength_mono"].set(2.0)
            a["bias_mono"].set(0.025)
        else:
            a["strength"].set(2.0)
            a["bias"].set(0.025)
        if enabled:
            self._gammaRegen(stream)
        else:
            lin = self._linear_gamma()
            if is_mono:
                a["mono"][:self.GAMMA_POINTS] = lin
                a["saved_mono"][:self.GAMMA_POINTS] = lin
            else:
                for ch in ("r", "g", "b"):
                    a[ch][:self.GAMMA_POINTS] = lin
                    a[f"saved_{ch}"][:self.GAMMA_POINTS] = lin
            self.curveChanged.emit()
        self.toastRequested.emit(f"Custom Gamma S{stream} reset", "neutral")

    GAMMA_MODE_KEYS = ("custom_gamma_rgb_mode1", "custom_gamma_rgb_mode2",
                       "pq_rgb_mode1", "pq_rgb_mode2")

    @Slot(str, str, result=bool)
    def gammaSetMode(self, state_key: str, value: str) -> bool:
        """Browser-tab Mono<->RGB switch: persist mode (values stay
        `rgb`/`separate` — 1.2); the editor re-reads that mode's saved
        strength/bias/enabled from the snapshot (Tk set_mode parity)."""
        if state_key not in self.GAMMA_MODE_KEYS or value not in ("rgb",
                                                                   "separate"):
            return False
        self.state.set(state_key, value)    # writes the Tk var + mirror
        self.curveChanged.emit()
        return True

    @Slot(int, str, result=bool)
    def gammaSaveTo(self, stream: int, path: str) -> bool:
        if not path:
            return False
        try:
            import json

            a = self._gamma_attrs(int(stream))
            # save the saved_* curves (see gammaSnapshot): a Save while the
            # gamma source is "Standard stream" must not write the
            # pipeline-linearized live arrays into the file
            payload = {
                "stream": int(stream),
                "mode": str(a["mode_var"].get()),
                "strength_mono": float(a["strength_mono"].get()),
                "bias_mono": float(a["bias_mono"].get()),
                "enabled_mono": bool(a["enabled_mono"].get()),
                "strength": float(a["strength"].get()),
                "bias": float(a["bias"].get()),
                "enabled": bool(a["enabled"].get()),
                "values_mono": [float(x)
                                for x in a["saved_mono"][:self.GAMMA_POINTS]],
                "values_r": [float(x) for x in a["saved_r"][:self.GAMMA_POINTS]],
                "values_g": [float(x) for x in a["saved_g"][:self.GAMMA_POINTS]],
                "values_b": [float(x) for x in a["saved_b"][:self.GAMMA_POINTS]],
            }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            self.toastRequested.emit(f"Custom Gamma S{stream} saved",
                                     "success")
            return True
        except Exception as e:
            self.toastRequested.emit(f"Save failed: {e}", "error")
            return False

    @Slot(int, str, result=bool)
    def gammaLoadFrom(self, stream: int, path: str) -> bool:
        if not path:
            return False
        try:
            import json

            import numpy as np

            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            vals = {ch: data.get(f"values_{ch}", [])
                    for ch in ("mono", "r", "g", "b")}
            if any(len(vals[ch]) != self.GAMMA_POINTS
                   for ch in ("r", "g", "b")):
                raise ValueError(
                    f"expected {self.GAMMA_POINTS} values per channel")
            a = self._gamma_attrs(int(stream))
            if len(vals["mono"]) == self.GAMMA_POINTS:
                a["mono"][:] = np.asarray(vals["mono"], dtype=np.float32)
            for ch in ("r", "g", "b"):
                a[ch][:] = np.asarray(vals[ch], dtype=np.float32)
            if "mode" in data:
                a["mode_var"].set(str(data["mode"]))
            for name, key in (("strength_mono", "strength_mono"),
                              ("bias_mono", "bias_mono"),
                              ("strength", "strength"), ("bias", "bias")):
                if key in data:
                    a[name].set(float(data[key]))
            if "enabled_mono" in data:
                a["enabled_mono"].set(bool(data["enabled_mono"]))
            if "enabled" in data:
                a["enabled"].set(bool(data["enabled"]))
            for ch in ("mono", "r", "g", "b"):
                a[f"saved_{ch}"][:] = a[ch][:]
            self.curveChanged.emit()
            self.toastRequested.emit(f"Custom Gamma S{stream} loaded",
                                     "success")
            return True
        except Exception as e:
            self.toastRequested.emit(f"Load failed: {e}", "error")
            return False

    # ---------------------------------------------------------------- PQ (F4.3)
    @Slot(int, result="QVariantMap")
    def pqSnapshot(self, stream: int) -> dict:
        a = self._pq_attrs(int(stream))
        nits = self.app.pq_nits
        return {
            "points": int(self.app.pq_points),
            "mode": str(a["mode_var"].get()),
            "max": 1.0,
            "nits": [float(x) for x in nits],
            "curveMono": [float(x) for x in a["mono"]],
            "curveR": [float(x) for x in a["r"]],
            "curveG": [float(x) for x in a["g"]],
            "curveB": [float(x) for x in a["b"]],
            "strengthMono": float(a["strength_mono"].get()),
            "strength": float(a["strength"].get()),
            "biasMono": float(a["bias_mono"].get()),
            "bias": float(a["bias"].get()),
        }

    def _pqRegen(self, stream: int) -> None:
        """rebuild_from_controls (Tk parity): generate_pq_exponential +
        shadow bias, CURRENT mode only; RGB mode also refreshes the legacy
        compat arrays (pq_values/_r/_g/_b)."""
        a = self._pq_attrs(int(stream))
        app = self.app
        is_mono = self._is_mono(a["mode_var"])
        strength = float(a["strength_mono"].get()) if is_mono \
            else float(a["strength"].get())
        bias = float(a["bias_mono"].get()) if is_mono else float(a["bias"].get())
        base = app.apply_shadow_bias_to_curve(
            app.generate_pq_exponential(
                strength=strength,
                points=int(app.pq_points)),
            bias)
        if is_mono:
            a["mono"][:] = base
        else:
            a["r"][:] = base
            a["g"][:] = base
            a["b"][:] = base
            for legacy in ("pq_values", "pq_values_r", "pq_values_g",
                           "pq_values_b"):
                arr = getattr(app, legacy)
                if len(arr) == len(base):
                    arr[:] = base
        self.curveChanged.emit()

    @Slot(int, float)
    def pqSetStrength(self, stream: int, value: float) -> None:
        a = self._pq_attrs(int(stream))
        if self._is_mono(a["mode_var"]):
            a["strength_mono"].set(float(value))
        else:
            a["strength"].set(float(value))
        self._pqRegen(stream)

    @Slot(int, float)
    def pqSetBias(self, stream: int, value: float) -> None:
        a = self._pq_attrs(int(stream))
        if self._is_mono(a["mode_var"]):
            a["bias_mono"].set(float(value))
        else:
            a["bias"].set(float(value))
        self._pqRegen(stream)

    @Slot(int, str, int, float)
    def pqSetPoint(self, stream: int, channel: str, idx: int,
                   value: float) -> None:
        idx = max(0, min(self.GAMMA_POINTS - 1, int(idx)))
        v = max(0.0, min(1.0, float(value)))
        a = self._pq_attrs(int(stream))
        try:
            a[channel][idx] = v
        except (KeyError, IndexError, TypeError) as e:
            print(f"[ERROR] pqSetPoint: {e}")
            return
        self.curveChanged.emit()

    @Slot(int)
    def pqReset(self, stream: int) -> None:
        a = self._pq_attrs(int(stream))
        if self._is_mono(a["mode_var"]):
            a["strength_mono"].set(3.0)
            a["bias_mono"].set(0.025)
        else:
            a["strength"].set(3.0)
            a["bias"].set(0.025)
        self._pqRegen(stream)
        self.toastRequested.emit(f"PQ curve S{stream} reset", "neutral")

    @Slot(int, str, result=bool)
    def pqSaveTo(self, stream: int, path: str) -> bool:
        if not path:
            return False
        try:
            import json

            a = self._pq_attrs(int(stream))
            payload = {
                "stream": int(stream),
                "mode": str(a["mode_var"].get()),
                "strength_mono": float(a["strength_mono"].get()),
                "bias_mono": float(a["bias_mono"].get()),
                "strength": float(a["strength"].get()),
                "bias": float(a["bias"].get()),
                "values_mono": [float(x) for x in a["mono"]],
                "values_r": [float(x) for x in a["r"]],
                "values_g": [float(x) for x in a["g"]],
                "values_b": [float(x) for x in a["b"]],
            }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            self.toastRequested.emit(f"PQ curve S{stream} saved", "success")
            return True
        except Exception as e:
            self.toastRequested.emit(f"Save failed: {e}", "error")
            return False

    @Slot(int, str, result=bool)
    def pqLoadFrom(self, stream: int, path: str) -> bool:
        """Tk load_pq_curve parity: min(len, file) copy, NO regenerate."""
        if not path:
            return False
        try:
            import json

            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            a = self._pq_attrs(int(stream))
            pairs = (("mono", "values_mono"), ("r", "values_r"),
                     ("g", "values_g"), ("b", "values_b"))
            for ch, key in pairs:
                vals = data.get(key, [])
                n = min(len(a[ch]), len(vals))
                for i in range(n):
                    a[ch][i] = float(vals[i])
            if "mode" in data:
                a["mode_var"].set(str(data["mode"]))
            for name in ("strength_mono", "bias_mono", "strength", "bias"):
                if name in data:
                    a[name].set(float(data[name]))
            self.curveChanged.emit()
            self.toastRequested.emit(f"PQ curve S{stream} loaded", "success")
            return True
        except Exception as e:
            self.toastRequested.emit(f"Load failed: {e}", "error")
            return False

    # --------------------------------------------------------- WLED color (F4.1)
    _DEFAULT_COLOR = (10, 10, 10)   # Tk fallback residual (wled_color_window)

    @Slot(str, result="QVariantMap")
    def wledColorState(self, ip: str) -> dict:
        """Persisted per-module OFF color (wled_manager.off_colors) or the
        (10,10,10) fallback — ColorWheel initial color parity."""
        try:
            stored = (getattr(self.app.wled, "off_colors", {}) or {}).get(ip)
        except Exception:
            stored = None
        if stored:
            return {"r": int(stored.get("r", 10)),
                    "g": int(stored.get("g", 10)),
                    "b": int(stored.get("b", 10)),
                    "bri": int(stored.get("bri", 255))}
        r, g, b = self._DEFAULT_COLOR
        return {"r": r, "g": g, "b": b, "bri": max(r, g, b)}

    @Slot(int, int, int, str)
    def wledApplyDefaultRGB(self, r: int, g: int, b: int,
                            exclude_ip: str) -> None:
        """Tk 'Apply Default to All': the captured default color, bri = max
        channel, excluding the current module (on_apply_all callback)."""
        r, g, b = (max(0, min(255, int(x))) for x in (r, g, b))
        try:
            self.app.wled.apply_color_to_all_wled(
                r, g, b, max(r, g, b),
                exclude_ip=exclude_ip or None)
            self.toastRequested.emit(
                f"Default color ({r}, {g}, {b}) applied to all modules",
                "success")
        except Exception as e:
            self.toastRequested.emit(f"Apply failed: {e}", "error")


    # ============================================= phase 5: mapping (F5.1/F5.2)
    # MappingModel is set on boot(); these thin forwarders keep the single
    # `bridge` context surface (QML never touches the model object directly).
    def _map(self):
        if self.mapping is None:
            from backends.qt.mapping_host import MappingModel
            self.mapping = MappingModel(toast=self._mappingToast)
            self.mapping.mappingChanged.connect(self.mappingChanged.emit)
        return self.mapping

    def attachMapping(self, model) -> None:
        """Replace the mapping model (tests inject a tmp autosave path)."""
        if self.mapping is not None:
            try:
                self.mapping.mappingChanged.disconnect(
                    self.mappingChanged.emit)
            except (RuntimeError, TypeError):
                pass
        self.mapping = model
        if model is not None:
            model.mappingChanged.connect(self.mappingChanged.emit)

    def _mappingToast(self, text: str, tone: str) -> None:
        self.toastRequested.emit(text, tone)

    @Slot(result="QVariantMap")
    def mapSnapshot(self) -> dict:
        return self._map().snapshot()

    @Slot(result="QVariantList")
    def mapPalette(self) -> list:
        return self._map().palette()

    @Slot(int, int, result=str)
    def mapLeftClick(self, r: int, c: int) -> str:
        return self._map().leftClick(r, c)

    @Slot(int, int, result=str)
    def mapRightClick(self, r: int, c: int) -> str:
        return self._map().rightClick(r, c)

    @Slot(int, int, int, int, result=bool)
    def mapCollision(self, r1: int, c1: int, r2: int, c2: int) -> bool:
        return self._map().collision(r1, c1, r2, c2)

    @Slot(result=bool)
    def mapUndo(self) -> bool:
        ok = self._map().undo()
        if not ok:
            self.toastRequested.emit("Nothing to undo", "neutral")
        return ok

    @Slot()
    def mapReset(self) -> None:
        self._map().reset()

    @Slot(int, int, result=bool)
    def mapSetSize(self, rows: int, cols: int) -> bool:
        return self._map().setSize(rows, cols)

    @Slot(int, result=bool)
    def mapSetCellSize(self, px: int) -> bool:
        return self._map().setCellSize(px)

    @Slot()
    def mapSaveViaDialog(self) -> None:
        path = self.saveFileDialog("Save mapping", "Text files (*.txt)",
                                   "mapping.txt")
        self._map().saveTo(path)

    @Slot()
    def mapLoadViaDialog(self) -> None:
        path = self.openFileDialog("Load mapping",
                                   "Text files (*.txt);;All files (*.*)")
        self._map().loadFrom(path)

    @Slot(result=bool)
    def mapAutoLoad(self) -> bool:
        return self._map().autoLoad()

    # ------------------------------------------------------------ feed pump
    @Slot(bool)
    def feedActive(self, active: bool) -> None:
        """PreviewFeed enter/leave hooks: the queue pump only runs while at
        least one feed is alive (PS5 — skip texture work with no consumer)."""
        if active:
            self.preview_host.feed_enter()
        else:
            self.preview_host.feed_leave()

    # ------------------------------------------------------------ hot-swap
    @Slot(str, result=bool)
    def requestSwitch(self, framework: str) -> bool:
        """Settings > Global Apply (F6.4): hotswap.begin_switch records the
        >=250 ms overlay floor (this page's overlay stays visible up to it),
        persists ui_framework and quits exec() so the run_framework_loop
        boots the other toolkit. The Qt engine is never destroyed (T3)."""
        from facade import hotswap
        ok = hotswap.begin_switch(self.app, framework)
        if not ok:
            self.toastRequested.emit(
                f"{framework} backend is not available", "error")
        else:
            self.state.set("shell.ui_framework", framework)
            self._persist_shell()
        return ok

    @Slot()
    def quitApp(self) -> None:
        """Thread-safe exit for drivers/tests (hotswap.request_exit)."""
        from facade import hotswap
        hotswap.request_exit(self.app)

    # ---------------------------------------------------------------- tray
    def openPageFromTray(self, page: str) -> None:
        if page in NAV_PAGES:
            self.pageRequested.emit(page)

    def exitApplication(self) -> None:
        self.requestExit()

    @Slot()
    def requestExit(self) -> None:
        """X on the shell / tray Exit: stop workers, then leave exec()."""
        self.app.running = False
        # Push the stored (settings) color to every WLED module BEFORE we mark
        # the exit handled, exactly like the Tk exit_application. The window-X
        # path never reaches here (it leaves exec() through Qt and is served by
        # _final_cleanup), so only this explicit-exit route must apply it now;
        # setting the flag after the apply keeps _final_cleanup from repeating
        # the same network calls.
        try:
            self.app._apply_settings_color_to_all_wled()
            self.app._settings_color_applied_on_exit = True
        except Exception as e:
            print(f"[WARN] Failed to apply settings colors on exit: {e}")
        self._persist_shell()
        self.exitRequested.emit()
        QGuiApplication.instance().quit()

    def _persist_shell(self) -> None:
        """Persist UI-framework choice; shell keys persist through settings."""
        from path_utils import resolve_config_path
        try:
            import json
            path = resolve_config_path("ui_shell.json")
            payload = {
                "ui_framework": str(self.state.get(
                    "shell.ui_framework", "pyside6")),
                "active_page": self.state.get("shell.active_page", "capture"),
                "nav_collapsed": self.state.get("shell.nav_collapsed", False),
                "dock_visible": self.state.get("shell.dock_visible", False),
                "dock_stream": self.state.get("shell.dock_stream", 1),
                "tab_state": self.state.get("shell.tab_state", {}),
                "color_revealed": self.state.get("shell.color_revealed", False),
                "theme_mode": self.state.get("shell.theme_mode", "dark"),
                "backdrop": self.state.get("shell.backdrop", True),
                "backdrop_mode": self.state.get("shell.backdrop_mode", "mesh"),
                "grain": self.state.get("shell.grain", True),
                "page_shaders": self.state.get("shell.page_shaders", True),
                "motion_reduced": self.state.get("shell.motion_reduced", False),
                "glass_bars": self.state.get("shell.glass_bars", True),
                "custom_titlebar": self.state.get("shell.custom_titlebar", True),
                "theme_preset": self.state.get("shell.theme_preset", "midnight"),
                "theme_hue": self.state.get("shell.theme_hue", -1.0),
                "quick_launch": bool(self.state.get("shell.quick_launch", False)),
            }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f)
        except Exception:
            pass


    # ---------------------------------------------------------------- misc ui
    @Slot(str, str)
    def copyToClipboard(self, text: str, label: str) -> None:
        QGuiApplication.clipboard().setText(text)
        self.toastRequested.emit(label or "Copied", "success")

    @Slot(str, result=str)
    def gammaModeLabel(self, value: str) -> str:
        from state.ui_state import UiStateModel
        return UiStateModel.gamma_mode_label(value)

    # ------------------------------------------------------------- metrics
    @Property("QVariantMap", notify=metricsChanged)
    def metrics(self) -> dict:  # noqa: N802
        app = self.app
        live = bool(getattr(app, "streaming_enabled", False))
        live2 = bool(getattr(app, "streaming2_enabled", False))
        p1 = getattr(app, "led_power_s1", {}) or {}
        p2 = getattr(app, "led_power_s2", {}) or {}
        overheat = self._overheat_active()
        return {
            "captureFps": int(getattr(app, "capture_fps_real", 0)),
            "previewFps1": int(getattr(app, "preview_fps_real", 0)),
            "previewFps2": int(getattr(app, "preview2_fps_real", 0)),
            "ddpFps1": int(getattr(app, "ddp_fps_real", 0)),
            "ddpFps2": int(getattr(app, "ddp2_fps_real", 0)),
            "sacnFps1": int(getattr(app, "sacn1_fps_real", 0)),
            "sacnFps2": int(getattr(app, "sacn2_fps_real", 0)),
            "captureDelayMs": float(getattr(app, "capture_delay_ms", 0.0)),
            "pipelineDelayMs": float(getattr(app, "pipeline_delay_ms", 0.0)),
            "previewDelayMs": float(getattr(app, "preview_delay_ms", 0.0)),
            "stream1On": bool(app.stream1_enabled),
            "stream2On": bool(app.stream2_enabled),
            "sdrActive": bool(app.stream1_enabled or app.stream2_enabled)
                       and not bool(getattr(app, "hdr_active", False)),
            "hdrActive": bool(app.stream1_enabled or app.stream2_enabled)
                       and bool(getattr(app, "hdr_active", False)),
            "customGammaActive": bool(app.stream1_enabled or app.stream2_enabled)
                             and not bool(getattr(app, "hdr_active", False))
                             and _var_get(app, "gamma_mode_sdr", "stream") == "custom",
            "pqActive": bool(app.stream1_enabled or app.stream2_enabled)
                      and bool(getattr(app, "hdr_active", False))
                      and _var_get(app, "hdr_tonemap_mode", "pq") == "pq",
            "calibActive": self._calib_active(),
            "live1": live, "live2": live2,
            "leds1": int(p1.get("leds", 0)), "amps1": p1.get("current_ma", 0.0) / 1000.0,
            "watts1": p1.get("power_w", 0.0),
            "leds2": int(p2.get("leds", 0)), "amps2": p2.get("current_ma", 0.0) / 1000.0,
            "watts2": p2.get("power_w", 0.0),
            "overheat": overheat,
            "updateBusy": False,
            "previewFrames1": int(getattr(app, "preview_count", 0)),
            "previewFrames2": int(getattr(app, "preview2_count", 0)),
            "uptimeSec": int(time.time() - self._start_ts),
            "maxTemp1": self._maxTemp(1),
            "maxTemp2": self._maxTemp(2),
        }

    def _maxTemp(self, stream: int) -> float:
        stats = getattr(self.app, f"_oh_stats_s{stream}", None) or {}
        return float(stats.get("t_now_max", 0.0))

    @Property("QVariantMap", notify=nameplateChanged)
    def nameplate(self) -> dict:  # noqa: N802 (K12, 4.4.4)
        app = self.app
        idx = int(_var_get(app, "monitor_index", 0))
        monitors = app.monitors
        width = 0
        if 0 <= idx < len(monitors):
            width = int(monitors[idx]["width"])
        if width <= 0:
            res = "No signal"
        elif width < 1920:
            res = "HD"
        elif width < 2560:
            res = "FHD"
        elif width < 3840:
            res = "QHD"
        else:
            res = "UHD"
        hdr = bool(getattr(app, "hdr_active", False))
        stream = self.activeStream()
        ambi_key = "ambi_mode2" if stream == 2 else "ambi_mode1"
        mode = str(_var_get(app, ambi_key, "Matrix"))
        return {
            "resolution": res, "hdr": hdr, "mode": mode,
            "peakNits": float(getattr(app, "peak_nits", 0.0)),
            "avgNits": float(getattr(app, "avg_nits", 0.0)),
            "signal": width > 0,
        }

    # ------------------------------------------------------------ pumps
    def _overheat_active(self) -> bool:
        """Overheat rail-badge source: any smoothed zone gain dimmed
        (the protection actively limiting brightness right now)."""
        try:
            import numpy as np
            for attr in ("_oh_gain_s1", "_oh_gain_s2"):
                gains = getattr(self.app, attr, None)
                if gains is not None and float(np.min(gains)) < 0.98:
                    return True
        except Exception:
            pass
        return False

    def start_pumps(self) -> None:
        """Called by QtBackend.boot(): start the UI-thread pumps (idempotent
        — a hot-swap re-boot reuses the existing timers).

        Interval is 8ms — fine enough that the phase-locked preview gate
        (_preview_pump_allowed) resolves its 1/cap interval without
        quantization loss (at 16ms a 60fps slot ≈ 1 tick, so almost every
        second tick was dropped and a 30fps slot lost ~1/3). Bus drain is
        O(events) and cheap; metrics/wled/thermal repaints are already
        self-throttled inside _pump_ui (0.2s / fingerprint), so the extra
        ticks cost only the frame pull."""
        timer = getattr(self, "_metrics_timer", None)
        if timer is None:
            self._metrics_timer = QTimer(self)
            self._metrics_timer.setInterval(8)
            self._metrics_timer.timeout.connect(self._pump_ui)
        self._metrics_timer.start()

    def stop_pumps(self) -> None:
        timer = getattr(self, "_metrics_timer", None)
        if timer is not None:
            timer.stop()

    def _pump_ui(self) -> None:
        # V33: while a modal native file dialog is open (nested event loop
        # on this thread), skip every pump signal: wledChanged/metricsChanged
        # emitted from inside the nested loop would rebind QML models and
        # can destroy the very delegate whose slot opened the dialog
        # (Qt hard-abort). Buffered bus events flush on the first tick
        # after the dialog closes.
        if self._dialog_depth:
            return
        # 1. EventBus subscriptions (status.msg, preview.active.* from workers)
        self.bus.drain(max_events=32)
        # 2. preview frame pump: single consumer of preview queues (T5)
        app = self.app
        now = time.perf_counter()
        if self.preview_host.has_feeds:
            for stream, queue in ((1, app.preview_queue),
                                  (2, app.preview2_queue)):
                if not self.preview.is_enabled(stream):
                    continue
                if not self._preview_pump_allowed(stream, now):
                    continue
                if self.preview_host.pump(stream, queue):
                    self.previewFrameChanged.emit(
                        stream, self.preview_host.frame_id(stream))
                    # keep the Tk FPS-counter contract (H4)
                    if stream == 1:
                        app.preview_count += 1
                    else:
                        app.preview2_count += 1
        # 3. throttled metric/nameplate repaint (1 Hz-ish like Tk)
        now = time.perf_counter()
        if now - self._last_metrics >= 0.2:
            self._last_metrics = now
            self.metricsChanged.emit()
            self.nameplateChanged.emit()
            self.previewFlagsChanged.emit()
            self._pump_wled()
            self._pump_thermal()

    def _pump_wled(self) -> None:
        """Discovery is async and callback-less (scan thread), so the page
        learns about new/changed modules through a cheap fingerprint diff."""
        devices = self.app.WLED_DEVICES
        power = self.app.wled_dev_power
        parts = [f"{d.get('ip')}|{d.get('online')}|{d.get('mode')}"
                 f"|{d.get('protocol')}|{d.get('stream')}"
                 for d in devices]
        parts.append(f"|{self.app.wled.discovered and len(self.app.wled.discovered) or 0}")
        fp = ",".join(parts) + "|" + str(len(power))
        if fp != self._wled_fingerprint:
            self._wled_fingerprint = fp
            self.wledChanged.emit()

    def _pump_thermal(self) -> None:
        host = self.thermal_host
        if host is None or not host.has_views:
            return
        self._thermal_ticks += 1
        if self._thermal_ticks % 2:  # ~4 Hz render rate (Tk polls at 4 Hz)
            return
        if host.pump():
            self.thermalChanged.emit()
