// App shell (4.4): NavRail(16) | Header + PageStack + PreviewDock |
// StatusBar (metrics + nameplate inline, one line) + content-width SupportBar.
// Root = ApplicationWindow.
// D2: landing backdrop (BackdropMesh grain mesh, hero gradient, glass bars)
// gated on shell.backdrop / shell.glass_bars; D3.1: opt-in frameless chrome
// (shell.custom_titlebar) — the page header hosts the window controls + drag
// surface (the separate WindowChrome title-bar row is gone), native move/resize
// + DWM round stay.
// D6.1: header accent underline glides with the page change; D7.4: backdrop
// tri-state shell.backdrop_mode (none | mesh | glow, shell.backdrop stays the
// master switch) + independent shell.grain toggle.
import QtQuick
import QtQuick.Window
import QtQuick.Controls.Basic
import Spectr

ApplicationWindow {
    id: shell

    objectName: "spectrShell"
    visible: true
    width: 1400
    height: 880
    minimumWidth: 940
    minimumHeight: 640
    title: bridge.L["Spectr aLED"]
    color: Theme.bg

    // ---- D feature flags (shell keys; StubBridge-safe: getBool False =
    // classic look, so every phase-2 shell test keeps its old visuals).
    // styleRev: any bridge shell write bumps it, re-running these reads.
    property int styleRev: 0
    // D7.4: shell.backdrop stays the master switch, shell.backdrop_mode picks
    // the flavor (mesh | glow), shell.grain toggles the grain tile layer.
    property string backdropMode: {
        var r = styleRev   // dependency: re-evaluate on shell writes
        var m = bridge ? bridge.getText("shell.backdrop_mode") : "mesh"
        return (m === "glow" || m === "mesh") ? m : "mesh"
    }
    property bool backdropOn: {
        var r = styleRev   // dependency
        return bridge ? bridge.getBool("shell.backdrop") : false
    }
    property bool grainOn: {
        var r = styleRev   // dependency
        return bridge ? bridge.getBool("shell.grain") : false
    }
    // D9: themed per-page shader aura behind the active page (independent
    // of the window backdrop; StubBridge getBool False = classic look)
    property bool pageShadersOn: {
        var r = styleRev   // dependency
        return bridge ? bridge.getBool("shell.page_shaders") : false
    }
    property bool glassBars: {
        var r = styleRev   // dependency
        return backdropOn && bridge ? bridge.getBool("shell.glass_bars") : false
    }
    property bool chromeTitlebar: {
        var r = styleRev   // dependency
        return bridge ? bridge.getBool("shell.custom_titlebar") : false
    }

    flags: chromeTitlebar
           ? (Qt.Window | Qt.WindowMinimizeButtonHint
              | Qt.WindowMaximizeButtonHint | Qt.FramelessWindowHint)
           : (Qt.Window | Qt.WindowMinimizeButtonHint
              | Qt.WindowMaximizeButtonHint)
    // DWM corner rounding must follow the frameless state (Win11+; the
    // typeof guard keeps stub bridges from raising)
    onChromeTitlebarChanged: applyChromeRound()
    function applyChromeRound() {
        if (bridge && typeof bridge.setFrameRounded === "function")
            bridge.setFrameRounded(shell, shell.chromeTitlebar)
    }

    // Uniform clean exit for EVERY close gesture. The custom title-bar X
    // (shell.close()), Alt+F4 and the Windows taskbar "Close window" all raise
    // a native close event that lands here. Route them through the same
    // explicit-exit routine the tray Exit uses (bridge.requestExit), so the
    // WLED modules are reset to the stored color and the shell state is
    // persisted before the loop leaves exec(). A bare taskbar close otherwise
    // only reached the best-effort quitOnLastWindowClosed + _final_cleanup
    // path, which is skipped the moment any preview float window is still open
    // (quitOnLastWindowClosed needs the LAST window). The close event stays
    // accepted so the window really goes away; requestExit() calls
    // QGuiApplication.quit() rather than close(), so this never recurses. The
    // _exitInProgress guard makes repeated close requests a no-op.
    property bool _exitInProgress: false
    onClosing: (close) => {
        if (shell._exitInProgress)
            return
        shell._exitInProgress = true
        if (bridge && typeof bridge.requestExit === "function")
            bridge.requestExit()
    }

    property string activePage: bridge
                                ? validPage(bridge.getText("shell.active_page"))
                                : "capture"
    readonly property var pageIds: [
        "capture", "sdr", "hdr", "gamma", "hdrpq", "calibration",
        "mapping", "wled", "power", "settings", "info"
    ]
    readonly property var pageTitles: ({
        "capture": bridge.L["Capture"], "sdr": bridge.L["SDR correction"],
        "hdr": bridge.L["HDR tone mapping"],
        "gamma": bridge.L["Custom Gamma"], "hdrpq": bridge.L["HDR PQ curves"],
        "calibration": bridge.L["Calibration"], "mapping": bridge.L["Mapping"],
        "wled": bridge.L["WLED devices"], "power": bridge.L["Power / Temperatures"],
        "settings": bridge.L["Settings"], "info": bridge.L["Info"]
    })
    // eyebrow caption + leading icon shown in the header (moved up from the
    // page title blocks)
    readonly property var pageEyebrows: ({
        "capture": bridge.L["Signal source"], "sdr": bridge.L["Correction"],
        "hdr": bridge.L["Correction"],
        "gamma": bridge.L["Curve editor"], "hdrpq": bridge.L["Curve editor"],
        "calibration": bridge.L["Profiles"], "mapping": bridge.L["Layout"],
        "wled": bridge.L["Network"],
        "power": bridge.L["Live telemetry"], "settings": bridge.L["Application"],
        "info": bridge.L["Diagnostics"]
    })
    // mirrors the NavRail.pages icon per page id so the header icon always
    // matches the left rail
    readonly property var pageIcons: ({
        "capture": "camera", "sdr": "sdr", "hdr": "hdr",
        "gamma": "contrast", "hdrpq": "wave", "calibration": "gauge-high",
        "mapping": "grid", "wled": "wifi", "power": "bolt",
        "settings": "gear", "info": "info"
    })

    function validPage(p) {            // S7: unknown id -> capture, silently
        for (var i = 0; i < pageIds.length; ++i)
            if (pageIds[i] === p) return p
        return "capture"
    }

    function setPage(p) {
        p = validPage(p)
        if (shell.activePage !== p) {
            shell.activePage = p
            bridge.setStr("shell.active_page", p)
        }
    }

    function togglePage(dir) {
        var i = pageIds.indexOf(shell.activePage)
        if (i < 0) i = 0
        i = (i + dir + pageIds.length) % pageIds.length
        setPage(pageIds[i])
    }

    // splash overlay — first boot only (F2.6)
    SplashOverlay {
        id: splash
        anchors.fill: parent
    }
    property bool splashDone: false
    function bootShow() {
        if (!splashDone) {
            splashDone = true
            // Quick launch (Settings > Quick launch): the splash overlay is
            // one of the launch previews this mode suppresses.
            if (!bridge.getBool("shell.quick_launch"))
                splash.start()
        }
    }

    // ---------------- background (M4 base + D2 landing layers)
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: Theme.bg }
            GradientStop { position: 1.0; color: Theme.bgElevated }
        }
    }
    // hero gradient from tokens (D0 gradient.hero) over the base wash. The
    // color properties are preset/studio override-aware (Theme._col), the
    // stop positions mirror resources/theme.json gradient.hero.
    Rectangle {
        anchors.fill: parent
        visible: shell.backdropOn
        gradient: Gradient {
            orientation: Gradient.Vertical
            GradientStop { position: 0.0; color: Theme.heroTop }
            GradientStop { position: 0.55; color: Theme.heroMid }
            GradientStop { position: 1.0; color: Theme.bg }
        }
    }
    BackdropMesh {
        anchors.fill: parent
        visible: shell.backdropOn && shell.backdropMode === "mesh"
    }
    RadialGlow {
        anchors.fill: parent
        visible: shell.backdropOn && shell.backdropMode === "glow"
    }
    GrainOverlay {
        anchors.fill: parent
        visible: shell.backdropOn && shell.grainOn
    }

    // D9: themed shader aura behind the ENTIRE window (not just the inset
    // contentHost - the old placement clipped the wash into a visible
    // rectangle at the content margins). Declared after the backdrop layers,
    // before the chrome/rail/header/status/contentHost, so it paints above
    // the mesh/grain and under every bar and page; the glass bars let it
    // bleed through subtly. Variant follows shell.activePage; gated by
    // pageShadersOn.
    PageAura {
        id: pageAura
        anchors.fill: parent
        visible: shell.pageShadersOn
        pageId: shell.activePage
    }

    // ---------------- D3.1 frameless chrome (opt-in): no separate title-bar
    // row anymore — the page header below carries the window controls and the
    // drag surface; the logo moved into the NavRail head. Resize edges stay.
    ResizeEdges { visible: shell.chromeTitlebar }

    NavRail {
        id: rail
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        logoSource: Theme.resourcesUrl + "img/alfalogo.png"
        color: shell.glassBars ? Qt.alpha(Theme.bgElevated, 0.88)
                               : Theme.bgElevated
        border.color: shell.glassBars ? Qt.alpha(Theme.border, 0.7)
                                      : Theme.border
        shaderFx: shell.pageShadersOn   // rail night backdrop shares the aura kill switch
        activePage: shell.activePage
        onActivePageChanged: {
            if (shell.activePage !== rail.activePage) shell.setPage(rail.activePage)
        }
        onCollapseToggled: {
            var v = !bridge.getBool("shell.nav_collapsed")
            bridge.setBool("shell.nav_collapsed", v)
            rail.collapsed = v
        }
        onPageChosen: page => shell.setPage(page)
        onActionChosen: act => shell.performAction(act)
        onToggleChosen: stream => bridge.togglePreview(stream)
    }

    function performAction(act) {
        if (act === "save_default") confirmSave.open()
        else if (act === "load_default") bridge.loadConfigDefault()
        else if (act === "update") bridge.checkForUpdates()
    }

    // header window controls (frameless chrome): maximize <-> restore
    function toggleMaximize() {
        shell.visibility = shell.visibility === Window.Maximized
                           ? Window.Windowed : Window.Maximized
    }

    // ---------------- header (page title block; in frameless mode it also
    // carries the window controls + window drag surface)
    GlassLayer {
        id: header
        tint: Theme.bgElevated
        color: shell.glassBars ? Qt.alpha(Theme.bgElevated, 0.72) : "transparent"
        anchors.left: rail.right
        anchors.right: parent.right
        anchors.top: parent.top
        height: 56

        // frameless drag surface (declared first: the controls below steal
        // presses in their area; double-click maximizes, like a title bar)
        MouseArea {
            anchors.fill: parent
            enabled: shell.chromeTitlebar
            acceptedButtons: Qt.LeftButton
            onPressed: shell.startSystemMove()
            onDoubleClicked: shell.toggleMaximize()
        }

        // D9.5: per-page accent identity wash across the top bar - the most
        // reliable place the page theme reads (cards never cover the header).
        Rectangle {
            id: headerWash
            anchors.fill: parent
            radius: header.radius
            color: "transparent"
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0
                    color: Qt.alpha(Theme.sectionAccent(shell.activePage), 0.20) }
                GradientStop { position: 0.42
                    color: Qt.alpha(Theme.sectionAccent(shell.activePage), 0.05) }
                GradientStop { position: 1.0; color: "transparent" }
            }
            // cross-fade on every page change (motion-safe)
            SequentialAnimation {
                id: headerWashIn
                PropertyAction { target: headerWash; property: "opacity"; value: 0.2 }
                NumberAnimation {
                    target: headerWash; property: "opacity"; to: 1.0
                    duration: 320; easing.type: Easing.OutCubic
                }
            }
        }

        Row {
            id: headerBlock
            anchors.left: parent.left
            anchors.leftMargin: Theme.space_l
            anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.space_s

            // D9.5: accent icon chip - per-page colored badge in the header
            Rectangle {
                id: headerIconChip
                visible: (shell.pageIcons[shell.activePage] ?? "") !== ""
                width: 34
                height: 34
                radius: 10
                anchors.verticalCenter: parent.verticalCenter
                color: Qt.alpha(Theme.sectionAccent(shell.activePage), 0.16)
                border.width: 1
                border.color: Qt.alpha(Theme.sectionAccent(shell.activePage), 0.42)
                Behavior on color { ColorAnimation { duration: Theme.durBase } }
                Behavior on border.color { ColorAnimation { duration: Theme.durBase } }
                AppIcon {
                    id: headerIcon
                    anchors.centerIn: parent
                    name: shell.pageIcons[shell.activePage] ?? ""
                    size: 20
                    color: Theme.sectionAccent(shell.activePage)
                }
            }
            Column {
                spacing: 2
                anchors.verticalCenter: parent.verticalCenter
                Text {
                    visible: (shell.pageEyebrows[shell.activePage] ?? "") !== ""
                    text: (shell.pageEyebrows[shell.activePage] ?? "").toUpperCase()
                    color: Theme.sectionAccent(shell.activePage)
                    font.pixelSize: Theme.sizeCaption
                    font.family: Theme.fontFamily
                    font.letterSpacing: 1.6
                    font.weight: Font.DemiBold
                }
                Text {
                    id: headerTitle
                    text: shell.pageTitles[shell.activePage] ?? ""
                    color: Theme.textMain
                    font.pixelSize: 16
                    font.family: Theme.fontFamily
                    font.weight: Font.DemiBold
                }
            }
        }
        // window controls (moved here from the removed title-bar row): shown
        // only while the frameless chrome is active; the native title bar
        // keeps them when shell.custom_titlebar is off
        Row {
            id: windowControls
            objectName: "windowControls"
            visible: shell.chromeTitlebar
            anchors.right: parent.right
            anchors.rightMargin: Theme.space_m
            anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.space_xs

            AppIconButton {
                iconName: "minimize"
                boxSize: 30
                iconSize: 16
                onClicked: shell.showMinimized()
                ToolTip.visible: hovered
                ToolTip.text: bridge.L["Minimize"]
            }
            AppIconButton {
                iconName: shell.visibility === Window.Maximized ? "restore" : "maximize"
                boxSize: 30
                iconSize: 16
                onClicked: shell.toggleMaximize()
                ToolTip.visible: hovered
                ToolTip.text: shell.visibility === Window.Maximized
                              ? "Restore" : "Maximize"
            }
            AppIconButton {
                iconName: "close"
                boxSize: 30
                iconSize: 16
                onClicked: shell.close()
                ToolTip.visible: hovered
                ToolTip.text: bridge.L["Close"]
            }
        }
        // hairline inset by the glass radius (same idiom as GlassLayer's top
        // highlight): a square 1px strip would cut across the rounded corners
        Rectangle {
            anchors.bottom: parent.bottom
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.leftMargin: header.radius
            anchors.rightMargin: header.radius
            height: 1
            color: Theme.border
        }
        // D6.1: accent underline under the header title — draws in from the
        // left on every page change (motion_reduced: stays full-width).
        Rectangle {
            id: headerPill
            anchors.bottom: parent.bottom
            anchors.bottomMargin: -1
            anchors.left: parent.left
            anchors.leftMargin: Theme.space_l
                            + (headerIconChip.visible ? headerIconChip.width + Theme.space_s : 0)
            width: headerTitle.implicitWidth
            height: 3
            radius: 2
            color: Theme.sectionAccent(shell.activePage)
            opacity: 0.95
            Behavior on color { ColorAnimation { duration: Theme.durBase } }
            SequentialAnimation {
                id: underlineIn
                PropertyAction {
                    target: headerPill; property: "width"; value: 0
                }
                NumberAnimation {
                    target: headerPill; property: "width"
                    to: headerTitle.implicitWidth
                    duration: shell.reducedMotion ? 1 : 280
                    easing.type: Easing.OutExpo
                }
            }
        }
    }

    // ---------------- content = page stack + dock (K8)
    Item {
        id: contentHost
        anchors.left: rail.right
        anchors.right: parent.right
        anchors.top: header.bottom
        anchors.bottom: statusBar.top
        anchors.margins: Theme.space_l

        PageStack {
            id: stack
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: parent.width - dock.width - (dock.width > 0 ? Theme.space_m : 0)
            currentPage: shell.activePage
        }

        PreviewDock {
            id: dock
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.right: parent.right
            Behavior on width {
                NumberAnimation { duration: Theme.durSlow; easing.type: Easing.OutCubic }
            }
        }
    }

    // Page scrollbar at the TRUE window edge: contentHost carries the 16px
    // glass-bar margin, so a bar attached inside the page hugs the cards and
    // cannot escape the clipped viewport (ScrollBar has no standalone
    // flickable binding in Qt6 QML). The shell hosts one Mapping-style
    // EdgeScrollBar bound to the active page's scrollable (null on Mapping -
    // the editor has its own pair - which also hides it).
    property Flickable scrollTarget: null
    function refreshScrollTarget() {
        shell.scrollTarget = stack.scrollableFor(shell.activePage)
    }
    EdgeScrollBar {
        id: windowScroll
        objectName: "windowScrollBar"
        target: shell.scrollTarget
        accent: Theme.sectionAccent("capture")
        anchors.right: parent.right
        anchors.top: contentHost.top
        anchors.bottom: contentHost.bottom
    }

    // ---------------- status bar (H4: the same metric rows as Tk; K12
    // nameplate now rides inline in the same row — one line at the bottom)
    Rectangle {
        id: statusBar
        anchors.left: rail.right
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: 40
        color: shell.glassBars ? Qt.alpha(Theme.bgElevated, 0.80)
                               : Theme.bgElevated

        property var metrics: bridge ? bridge.metrics : ({})
        Connections {
            target: bridge
            enabled: bridge !== null
            function onMetricsChanged() { statusBar.metrics = bridge.metrics }
        }

        Row {
            anchors.left: parent.left
            anchors.right: supportBtn.left
            anchors.verticalCenter: parent.verticalCenter
            anchors.leftMargin: Theme.space_m
            anchors.rightMargin: Theme.space_m
            spacing: Theme.space_l

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: bridge.L["S1 "] + (statusBar.metrics.captureFps ?? 0) + " cap · "
                      + (statusBar.metrics.previewFps1 ?? 0) + " prev · "
                      + (statusBar.metrics.ddpFps1 ?? 0) + " ddp"
                color: Theme.textDim
                font.pixelSize: Theme.sizeBody - 1
                font.family: Theme.monoFamily
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: bridge.L["S1 "] + (statusBar.metrics.amps1 ?? 0).toFixed(2) + " A / "
                      + (statusBar.metrics.watts1 ?? 0).toFixed(1) + " W"
                color: Theme.textMain
                font.pixelSize: Theme.sizeBody - 1
                font.family: Theme.monoFamily
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: bridge.L["pipeline "] + (statusBar.metrics.pipelineDelayMs ?? 0).toFixed(2) + " ms"
                color: Theme.textDim
                font.pixelSize: Theme.sizeBody - 1
                font.family: Theme.monoFamily
            }
            NameplateBar {
                anchors.verticalCenter: parent.verticalCenter
            }
            Item { width: 1; height: 1 }
            AppBadge {
                anchors.verticalCenter: parent.verticalCenter
                visible: statusBar.metrics.overheat ?? false
                tone: "error"
                text: bridge.L["OVERHEAT"]
                pulse: true
            }
        }

        // support button at the right end of the bottom bar: coin + label +
        // TRC20 pill; on hover the wallet-address panel slides open and the
        // metrics shift left
        SupportBar {
            id: supportBtn
            anchors.right: parent.right
            anchors.rightMargin: Theme.space_m
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    // ---------------- toast (M5 slide-in + auto-hide; D4.9 v2: glass pill,
    // tone icon, countdown strip — same show(msg, tone) API)
    AppToast {
        id: toast
        opacity: 0
        anchors.horizontalCenter: contentHost.horizontalCenter
        y: contentHost.height - height
    }

    // D7: mirror the runtime override map (preset + accent studio) into the
    // Theme singleton. Stub bridges without the property fall back to the
    // generated midnight defaults (setOverrides ignores non-objects).
    function applyThemeOverrides() {
        if (bridge && typeof bridge.themeOverrides !== "undefined")
            Theme.setOverrides(bridge.themeOverrides)
    }

    Connections {
        target: bridge
        enabled: bridge !== null
        function onToastRequested(text, tone) {
            // Python-side toast texts are English source strings: run them
            // through the language map, fall back to the raw text
            toast.show(bridge.L[text] !== undefined ? bridge.L[text] : text,
                       tone)
        }
        function onPageRequested(page) { setPage(page) }
        // D flags live re-evaluation (backdrop / glass / custom titlebar,
        // and any future shell key the visual layer consults)
        function onShellChanged() { shell.styleRev += 1 }
        function onStateChanged() { shell.styleRev += 1 }
        function onThemeChanged() { shell.applyThemeOverrides() }
    }

    // apply persisted chrome at boot (the window handle exists by then)
    Component.onCompleted: {
        applyChromeRound()
        applyThemeOverrides()
        refreshScrollTarget()
    }

    // ---------------- save-default confirm (rail 12, no file dialog; D3.3
    // glass AppDialog replaces the old inline Dialog)
    AppDialog {
        id: confirmSave
        title: bridge.L["Save default config?"]
        tone: "warning"
        iconName: "save"
        bodyText: "Writes the full configuration to app_config.json."
        onAccepted: bridge.saveConfigDefaultDialog()
    }

    // ---------------- hotkeys (K4, shell-level)
    Shortcut { sequence: "Ctrl+1"; onActivated: setPage("capture") }
    Shortcut { sequence: "Ctrl+2"; onActivated: setPage("sdr") }
    Shortcut { sequence: "Ctrl+3"; onActivated: setPage("hdr") }
    Shortcut { sequence: "Ctrl+4"; onActivated: setPage("gamma") }
    Shortcut { sequence: "Ctrl+5"; onActivated: setPage("hdrpq") }
    Shortcut { sequence: "Ctrl+6"; onActivated: setPage("calibration") }
    Shortcut { sequence: "Ctrl+7"; onActivated: setPage("mapping") }
    Shortcut { sequence: "Ctrl+8"; onActivated: setPage("wled") }
    Shortcut { sequence: "Ctrl+9"; onActivated: setPage("power") }
    Shortcut { sequence: "Ctrl+0"; onActivated: setPage("settings") }
    Shortcut { sequence: "Ctrl+Tab"; onActivated: togglePage(1) }
    Shortcut { sequence: "Ctrl+Shift+Tab"; onActivated: togglePage(-1) }
    Shortcut { sequence: "Alt+P"; onActivated: bridge.togglePreview(1) }
    Shortcut { sequence: "Shift+Alt+P"; onActivated: bridge.togglePreview(2) }
    Shortcut { sequence: "Ctrl+S"; onActivated: confirmSave.open() }
    Shortcut { sequence: "Ctrl+O"; onActivated: bridge.loadConfigDefault() }
    Shortcut { sequence: "Alt+D"; onActivated: bridge.setDockVisible(!bridge.getBool("shell.dock_visible")) }
    Shortcut { sequence: "Alt+S"; onActivated: bridge.setDockStream(bridge.getInt("shell.dock_stream") === 1 ? 2 : 1) }

    // ---------------- float preview hosts (PS3: one per stream)
    PreviewFloatWindow { id: floatS1; stream: 1 }
    PreviewFloatWindow { id: floatS2; stream: 2 }
    Connections {
        target: bridge
        enabled: bridge !== null
        function onFloatRequested(s) {
            if (s === 1) floatS1.openWindow()
            else floatS2.openWindow()
        }
        // ---- F6.2: hot-swap restore / suspend of auxiliary windows ----
        // restore: open one float by token; host pages are lazy, so an
        // unvisited page is force-loaded and the token is replayed when
        // the page reports ready (onStackPageLoaded below).
        function onFloatTokenRequested(token) { shell._openFloatToken(token) }
        // teardown: hide every float WITHOUT side effects on flags
        function onSuspendFloats() {
            floatS1.suspendHide()
            floatS2.suspendHide()
            for (var i = 0; i < shell._pendingTokens.length; ++i)
                shell._pendingTokens.splice(i--, 1)
            for (var k = 0; k < shell.pageIds.length; ++k) {
                var it = stack.itemFor(shell.pageIds[k])
                if (it && typeof it.suspendSwapFloats === "function")
                    it.suspendSwapFloats()
            }
        }
    }

    property var _pendingTokens: []

    function _openFloatToken(token) {
        if (token === "preview_f1") { floatS1.openWindow(); return }
        if (token === "preview_f2") { floatS2.openWindow(); return }
        var host = shell._pageForToken(token)
        if (shell.pageIds.indexOf(host) < 0) return
        var target = stack.itemFor(host)
        if (target && typeof target.openSwapFloat === "function") {
            target.openSwapFloat(token)
            return
        }
        if (!target) {
            // lazy host not instantiated yet: replay on onPageLoaded
            stack.ensureLoaded(host)
            _pendingTokens.push(token)
        }
        // a loaded page root without the contract carries the state
        // itself (the page navigation already consumed the token)
    }
    function _pageForToken(token) {
        if (token === "mapping") return "mapping"
        if (token === "calibration1" || token === "calibration2") return "calibration"
        if (token.indexOf("gamma_") === 0) return "gamma"
        if (token.indexOf("pq_") === 0) return "hdrpq"
        if (token.indexOf("thermal_") === 0) return "power"
        if (token.indexOf("color:") === 0) return "wled"
        return "capture"
    }
    Connections {
        target: stack
        enabled: stack !== null
        function onPageLoaded(pageId) {
            // lazy pages bind late: re-point the window-edge scrollbar once
            // the active page's Flickable actually exists
            if (pageId === shell.activePage) shell.refreshScrollTarget()
            // replay float tokens that waited for this lazy page
            for (var i = _pendingTokens.length - 1; i >= 0; --i) {
                var token = _pendingTokens[i]
                if (_pageForToken(token) !== pageId) continue
                _pendingTokens.splice(i, 1)
                var target = stack.itemFor(pageId)
                if (!target) { _pendingTokens.push(token); continue }
                if (typeof target.openSwapFloat === "function")
                    target.openSwapFloat(token)
                // no contract on the root -> page consumes the token itself
            }
        }
    }

    // D6.1: replay the header underline draw-in on every page change
    // (styleRev keeps it reactive to live Motion switches — see flags above)
    property bool reducedMotion: {
        var r = styleRev   // dependency
        return bridge ? bridge.getBool("shell.motion_reduced") : false
    }
    onActivePageChanged: {
        refreshScrollTarget()
        if (!reducedMotion) {
            underlineIn.restart()
            headerWashIn.restart()
        }
    }
}
