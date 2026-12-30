// Navigation rail: fixed 16 positions (11 page / 3 action / 2 preview toggle),
// roadmap 4.4.1. Two widths 232 <-> 64 (K1), sliding 3px accent indicator
// (K2), ripple + badges (K3/K6), scrollable page block under 720 px (K7).
// Preview flag reads are imperative Slot calls, so every dependent binding
// hooks bridge.previewFlagsChanged explicitly (the reactive edge).
import QtQuick
import QtQuick.Controls.Basic
import Spectr

Rectangle {
    id: rail

    property bool collapsed: bridge ? bridge.getBool("shell.nav_collapsed") : false
    property string activePage: bridge ? bridge.getText("shell.active_page") : "capture"
    property var metrics: bridge ? bridge.metrics : ({})
    property int previewRev: 0   // bumped on previewFlagsChanged
    // app logo (moved from the removed title-bar row): rides the head row
    // next to the collapse button; geometry is pinned to the expanded rail so
    // collapsing never resizes/recenters it, it only fades out with the labels
    // (expandProgress follows the animated width)
    property url logoSource: ""

    // Rail night backdrop: vector artwork (art/rail-night.svg: frozen lake,
    // cabin, forest, mountains, moon + stars) with an animated falling-snow
    // layer, replacing the old D9 shader aura. Gated on shell.page_shaders
    // from Shell (default off -> classic flat look, test-safe). No GPU shader
    // involved, so software RHI / CI render it identically; motion_reduced
    // freezes the snow.
    property bool shaderFx: false
    property bool motion:
        typeof bridge !== "undefined" && bridge
        ? !bridge.getBool("shell.motion_reduced")
        : true

    // 1 = expanded, 0 = collapsed. Follows the *animated* width phase
    // continuously, so the label veil erodes the text from the right edge in
    // sync with the resize instead of snapping on the collapsed flag.
    readonly property real expandProgress: {
        var span = Theme.navRailExpanded - Theme.navRailCollapsed
        span > 0 ? Math.min(1, Math.max(0,
                       (widthPhase - Theme.navRailCollapsed) / span)) : 1
    }

    signal pageChosen(string page)
    signal actionChosen(string action)
    signal toggleChosen(int stream)
    signal collapseToggled()

    Connections {
        target: bridge
        enabled: bridge !== null
        function onPreviewFlagsChanged() { rail.previewRev++ }
        function onMetricsChanged() {
            // rebinding a same-valued map would re-run every badge/hl binding
            // on all 16 buttons: only rebind on a real change, so the 0.2 s
            // metrics pump cannot drop a reflow hitch into the collapse sweep
            var m = bridge.metrics
            if (JSON.stringify(m) !== JSON.stringify(rail.metrics))
                rail.metrics = m
        }
    }

    function previewLit(stream) {
        previewRev  // binding dependency edge
        return bridge ? bridge.previewActive(stream) : false
    }

    function streamLive(stream) {
        previewRev
        return bridge ? bridge.previewStreamOn(stream) : false
    }

    function pageIndex(page) {
        for (var i = 0; i < pages.length; ++i)
            if (pages[i].id === page) return i
        return 0
    }

    readonly property var pages: [
        { id: "capture",     label: bridge.L["Capture"],      icon: "camera"     },
        { id: "sdr",         label: bridge.L["SDR"],          icon: "sdr"        },
        { id: "hdr",         label: bridge.L["HDR"],          icon: "hdr"        },
        { id: "gamma",       label: bridge.L["Custom Gamma"], icon: "contrast"   },
        { id: "hdrpq",       label: bridge.L["HDR PQ"],       icon: "wave"       },
        { id: "calibration", label: bridge.L["Calibration"],  icon: "gauge-high" },
        { id: "mapping",     label: bridge.L["Mapping"],      icon: "grid"       },
        { id: "wled",        label: bridge.L["WLED"],         icon: "wifi"       },
        { id: "power",       label: bridge.L["Power"],        icon: "bolt"       },
        { id: "settings",    label: bridge.L["Settings"],     icon: "gear"       },
        { id: "info",        label: bridge.L["Info"],         icon: "info"       }
    ]
    readonly property var actions: [
        { id: "save_default",  label: bridge.L["Save Default"], icon: "save"     },
        { id: "load_default",  label: bridge.L["Load Default"], icon: "download" },
        { id: "update",        label: bridge.L["Update"],       icon: "update"   }
    ]

    // Test/inspection surface (roadmap 9 "rail must contain exactly 16
    // positions in fixed order"): findChildren on a non-exposed window does
    // not traverse scene items, so the live counts publish as properties.
    readonly property int positionCount: railPages.count + railActions.count
                                         + railToggles.count
    readonly property string positionOrder: {
        var out = []
        var i
        for (i = 0; i < pages.length; ++i) out.push(pages[i].id)
        for (i = 0; i < actions.length; ++i) out.push(actions[i].id)
        out.push("preview_s1", "preview_s2")
        return out.join(",")
    }

    // The sweep runs on whole pixels: the animation drives widthPhase (real)
    // and the visible width rounds it, so everything anchored to rail.right
    // (header, page area, status bar) lands on integer positions per frame
    // instead of micro-jittering at fractional offsets, and the page reflow
    // only re-runs when a pixel actually changes. InOutQuad instead of the
    // old OutExpo: the exponential curve launches at ~5x average speed (the
    // "jerk"), dumps ~99% of the 168 px into the first third, then freezes
    // while the epsilon snap closes the rest — snap, stall, final nudge.
    // InOutQuad eases in AND out: no launch jump, motion stays spread across
    // the whole duration right up to the target.
    property real widthPhase: collapsed ? Theme.navRailCollapsed
                                        : Theme.navRailExpanded
    Behavior on widthPhase {
        NumberAnimation { duration: 240; easing.type: Easing.InOutQuad }
    }
    width: Math.round(widthPhase)

    color: Theme.bgElevated
    border.width: 1
    border.color: Theme.border
    clip: true   // labels get cut off at the right edge while the rail shrinks

    // ---- night backdrop (declared first: paints below every nav item) ----
    Item {
        objectName: "railNight"
        anchors.fill: parent
        visible: rail.shaderFx

        Image {
            objectName: "railNightArt"
            anchors.fill: parent
            source: Qt.resolvedUrl("art/rail-night.svg")
            fillMode: Image.PreserveAspectCrop
            smooth: true
            // rasterize the vector once at the EXPANDED rail size: sourceSize
            // must never track the animated width, that re-decodes the SVG on
            // every frame of the collapse and stutters it (the exact failure
            // mode already fixed for the rail logo below). PreserveAspectCrop
            // fills any narrower rail from the stable raster.
            sourceSize.width: Math.max(1, Math.round(Theme.navRailExpanded
                                                     * Screen.devicePixelRatio))
            sourceSize.height: Math.max(1, Math.round(rail.height * Screen.devicePixelRatio))
        }

        // legibility scrim so labels/icons never sit on a bright ice patch:
        // light over the dark sky (keeps the moon alive), heavy over the
        // terrace/lake bottom where the action/toggle rows sit; a horizontal
        // left-column veil covers the longest label and fades by ~60% width
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                orientation: Gradient.Vertical
                GradientStop { position: 0.0
                    color: Qt.rgba(0.043, 0.051, 0.094, 0.30) }
                GradientStop { position: 0.45
                    color: Qt.rgba(0.043, 0.051, 0.094, 0.30) }
                GradientStop { position: 0.72
                    color: Qt.rgba(0.043, 0.051, 0.094, 0.50) }
                GradientStop { position: 1.0
                    color: Qt.rgba(0.043, 0.051, 0.094, 0.60) }
            }
        }
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0
                    color: Qt.rgba(0.035, 0.047, 0.086, 0.60) }
                GradientStop { position: 0.58
                    color: Qt.rgba(0.035, 0.047, 0.086, 0.28) }
                GradientStop { position: 1.0
                    color: Qt.rgba(0.035, 0.047, 0.086, 0.02) }
            }
        }

        // falling snow: cheap scene-graph circles, permanently staggered via
        // per-flake random phase (from starts above the top by a random span)
        Item {
            objectName: "railSnow"
            anchors.fill: parent
            Repeater {
                model: 70
                delegate: Rectangle {
                    id: flake
                    property real r1: Math.random()   // x fraction
                    property real r2: Math.random()   // fall phase / opacity
                    property real r3: Math.random()   // size / speed / sway
                    property real size: 1.3 + r3 * 2.1
                    property real drift: 0
                    width: size
                    height: size
                    radius: size / 2
                    color: "#eef3ff"
                    opacity: 0.3 + r2 * 0.55
                    x: rail.width * r1 - width / 2 + drift
                    y: rail.height * r2          // static spread when frozen
                    NumberAnimation on y {
                        from: -14 - (rail.height + 28) * flake.r2
                        to: rail.height + 14
                        // lead-in and duration scale together -> constant speed
                        duration: (7000 + flake.r3 * 11000) * (1 + flake.r2)
                        loops: Animation.Infinite
                        running: rail.shaderFx && rail.motion
                    }
                    SequentialAnimation on drift {
                        loops: Animation.Infinite
                        running: rail.shaderFx && rail.motion
                        NumberAnimation {
                            to: 9
                            duration: 2600 + flake.r1 * 2400
                            easing.type: Easing.InOutSine
                        }
                        NumberAnimation {
                            to: -9
                            duration: 2600 + flake.r1 * 2400
                            easing.type: Easing.InOutSine
                        }
                    }
                }
            }
        }
    }

    // ---- header: hamburger collapse button (pinned left in both widths)
    // + app logo in the same row, centered in the space right of the button
    Item {
        id: head
        objectName: "railHead"
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        height: 52

        ToolButton {
            id: hamburger
            objectName: "railCollapse"
            anchors.left: parent.left
            anchors.leftMargin: 16   // fixed: ends centered in the collapsed rail
            anchors.verticalCenter: parent.verticalCenter
            onClicked: rail.collapseToggled()
            contentItem: AppIcon {
                name: "menu"
                size: 20
                color: hamburger.hovered
                       ? (rail.shaderFx ? "#f2f5ff" : Theme.textMain)
                       : (rail.shaderFx ? "#cdd7f5" : Theme.textDim)
                shadowColor: rail.shaderFx ? Qt.rgba(0.01, 0.02, 0.06, 0.9) : "transparent"
                shadowBlur: rail.shaderFx ? 0.35 : 0
            }
            background: Rectangle {
                radius: Theme.radiusSm
                color: hamburger.hovered ? Theme.bgHover : "transparent"
            }
            ToolTip.visible: hovered
            ToolTip.text: rail.collapsed ? "Expand" : "Collapse"
        }

        // app logo (moved from the removed title-bar row): rides the same row
        // as the collapse button, centered in the remaining rail width. The
        // artwork is baked for this minification by tools/gen_logo.py, so it
        // is drawn straight. Preserves aspect within the box. The box is
        // pinned to the EXPANDED rail width (x rides the left-pinned hamburger,
        // width spans to the expanded-rail right margin), so collapsing never
        // resizes or recenters the logo: it only fades to transparent with the
        // labels (same opacity ramp as NavButton text) while the rail clip
        // wipes it out of view.
        Image {
            id: railLogo
            objectName: "railLogo"
            visible: rail.logoSource.toString() !== ""
                     && rail.expandProgress > 0.02
            x: hamburger.x + hamburger.width + Theme.space_s
            width: Theme.navRailExpanded - x - Theme.space_m
            anchors.verticalCenter: parent.verticalCenter
            height: Math.min(30, head.height - 2 * Theme.space_m)
            fillMode: Image.PreserveAspectFit
            // Decode once (synchronous + cached). Async rasterization whose
            // sourceSize tracked the animated width re-decoded the PNG on every
            // frame of the 200ms collapse/expand, so the logo image lagged behind
            // the rail. A stable raster size blits via PreserveAspectFit + mipmap
            // instead, keeping the logo locked to the resize.
            asynchronous: false
            cache: true
            smooth: true
            mipmap: true
            source: rail.logoSource
            sourceSize.width: Math.max(1, Math.round(Theme.navRailExpanded * Screen.devicePixelRatio))
            sourceSize.height: Math.max(1, Math.round(height * Screen.devicePixelRatio))
            opacity: Math.min(1, rail.expandProgress / 0.4)
        }
    }

    // ---- page block 1-11 (scrolls when the window is short, K7)
    ScrollView {
        id: pageScroll
        anchors.top: head.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: bottomBlock.top
        clip: true
        contentWidth: availableWidth
        contentHeight: pageContent.height
        // replacing the Basic template's default bar drops its geometry
        // bindings: re-declare them so a needed (short-window) bar rides the
        // right edge at full height instead of a 10x10 box at (0,0)
        ScrollBar.vertical: AppScrollBar {
            parent: pageScroll
            x: pageScroll.width - width
            y: pageScroll.topPadding
            height: pageScroll.availableHeight
        }

        // content wrapper holds the page list *and* the sliding indicator so
        // both live in the flickable's scrolling space: the 3px accent bar
        // (K2) glides with its button when the block scrolls under a short
        // window (K7) and hides with it once that button scrolls out of view,
        // instead of flying off past the selected page as a fixed rail overlay.
        Item {
            id: pageContent
            width: rail.width
            height: pageList.implicitHeight

            Column {
                id: pageList
                width: rail.width
                Repeater {
                    id: railPages
                    model: rail.pages
                    delegate: NavButton {
                        objectName: "railPage"
                        required property var modelData
                        width: rail.width
                        label: modelData.label
                        iconName: modelData.icon
                        role: "page"
                        pageId: modelData.id
                        collapsed: rail.collapsed
                        expandProgress: rail.expandProgress
                        railActive: rail.activePage === modelData.id
                        onArt: rail.shaderFx
                        hl: modelData.id === "sdr" ? (rail.metrics.sdrActive ?? false)
                          : modelData.id === "hdr" ? (rail.metrics.hdrActive ?? false)
                          : false
                         badge: modelData.id === "power" && (rail.metrics.overheat ?? false) ? "error"
                              : (modelData.id === "gamma" && (rail.metrics.customGammaActive ?? false)) ? "success"
                              : (modelData.id === "hdrpq" && (rail.metrics.pqActive ?? false)) ? "success"
                              : (modelData.id === "calibration" && (rail.metrics.calibActive ?? false)) ? "success"
                              : (modelData.id === "capture"
                                 && ((rail.metrics.stream1On ?? false) || (rail.metrics.stream2On ?? false))) ? "success"
                              : (modelData.id === "capture" ? "warning" : "none")
                        onInvoked: rail.pageChosen(modelData.id)
                    }
                }
            }

            // sliding active indicator (K2): a sibling of the page list inside
            // the flickable's scrolling content, so it rides the buttons and
            // stays glued to the selected page when the block scrolls under a
            // short window (K7), clipping away once that page leaves the
            // viewport. The spring owns the page-change glide (D6.2);
            // reduced-motion -> 1 ms.
            Rectangle {
                id: pill
                objectName: "railIndicator"
                width: 3
                radius: 2
                height: 24
                color: Theme.accent
                x: 2
                y: rail.pageIndex(rail.activePage) * 44 + 10
                Behavior on y {
                    SpringAnimation {
                        spring: 2.6; damping: 0.26; epsilon: 0.25
                        duration: (bridge && bridge.getBool("shell.motion_reduced"))
                                  ? 1 : 600
                    }
                }
            }
        }
    }

    // ---- fixed bottom block: actions 12-14 + preview toggles 15-16 (K7)
    Column {
        id: bottomBlock
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: parent.right

        Rectangle { width: parent.width; height: 1; color: Theme.border }

        Repeater {
            id: railActions
            model: rail.actions
            delegate: NavButton {
                objectName: "railAction"
                required property var modelData
                width: rail.width
                label: modelData.label
                iconName: modelData.icon
                role: "action"
                collapsed: rail.collapsed
                expandProgress: rail.expandProgress
                onArt: rail.shaderFx
                onInvoked: rail.actionChosen(modelData.id)
            }
        }

        Rectangle { width: parent.width; height: 1; color: Theme.border }

        Repeater {
            id: railToggles
            model: [1, 2]
            delegate: NavButton {
                objectName: "railToggle"
                required property int index
                width: rail.width
                label: bridge.L["Preview S"] + (index + 1)
                iconName: rail.previewLit(index + 1) ? "eye" : "eye-off"
                role: "toggle"
                collapsed: rail.collapsed
                expandProgress: rail.expandProgress
                onArt: rail.shaderFx
                lit: rail.previewLit(index + 1)
                enabled: rail.streamLive(index + 1)
                onInvoked: rail.toggleChosen(index + 1)
            }
        }
    }
}
