// Float preview host (PS3): exactly one per stream. bridge.floatRequested
// routes here; the service dict is the truth for "already open" (raise_).
// F5.3 additions: FPS counter (bridge.metrics preview fps), scale mode cycle
// (Fit -> Stretch -> 1:1), fullscreen (double click / F11 / button), topmost
// like the Tk HighGUI window. Closing stays parity: hide + set_enabled(False).
// The outer title bar is gone: the window is always frameless and the hover
// control bar inside carries the buttons (moved via startSystemMove on the
// bar, resized via ResizeEdges).
import QtQuick
import QtQuick.Window
import QtQuick.Controls.Basic
import Spectr

Window {
    id: win

    property int stream: 1
    property bool silentClose: false
    // deterministic first-open placement: without this every Window spawns
    // at (0,0) and stacked floats overlap exactly (worse after the F6.2
    // hot-swap restore, which re-opens every token at once)
    property bool placedOnce: false
    // 0 = Fit, 1 = Stretch, 2 = one-to-one (pixel scale 1)
    property int scaleMode: 0
    property bool showControls: false
    readonly property string scaleModeName:
        scaleMode === 0 ? "Fit" : scaleMode === 1 ? "Stretch" : "1:1"
    property bool floatTopmost: true

    width: 720
    height: 400
    visible: false
    title: bridge.L["Preview "] + stream
    color: "#000000"
    readonly property var winFlags: Qt.Window | Qt.WindowMinimizeButtonHint
                                    | Qt.WindowMaximizeButtonHint
    flags: winFlags | Qt.FramelessWindowHint
           | (floatTopmost ? Qt.WindowStaysOnTopHint : 0)
    modality: Qt.NonModal

    // DWM rounded corners follow the frameless state (guarded for stubs)
    function applyChromeRound() {
        if (bridge && typeof bridge.setFrameRounded === "function")
            bridge.setFrameRounded(win, true)
    }
    Component.onCompleted: applyChromeRound()

    readonly property var metrics: (bridge && bridge.metrics) ? bridge.metrics : ({})
    readonly property int fps: stream === 1 ? (metrics.previewFps1 ?? 0)
                                            : (metrics.previewFps2 ?? 0)

    // remember user position between opens
    function openWindow() {
        if (visible) {
            win.raise()
            win.requestActivate()
            return
        }
        win.silentClose = false
        if (!win.placedOnce) {
            // center over the primary screen with a per-stream cascade so
            // S1/S2 (and hot-swap-restored floats) never land on top of
            // each other
            var sx = Screen.virtualX + (Screen.width - width) / 2
            var sy = Screen.virtualY + (Screen.height - height) / 2
            win.x = sx + (stream === 1 ? -80 : 80)
            win.y = sy + (stream === 1 ? -40 : 40)
            win.placedOnce = true
        }
        win.visible = true
        bridge.floatMarkOpen(win.stream)
        reportOpen(true)
        win.raise()
        win.requestActivate()
    }
    function cycleScale() { win.scaleMode = (win.scaleMode + 1) % 3 }
    function toggleFullscreen() {
        win.visibility = win.visibility === Window.FullScreen
                         ? Window.Windowed : Window.FullScreen
    }
    // F6.2: hot-swap registry token preview_fN
    function reportOpen(open) {
        if (bridge) bridge.floatWindowReport("preview_f" + win.stream, open)
    }
    // F6. suspend path: hide without touching the preview flag (S4)
    function suspendHide() {
        win.silentClose = true
        win.visible = false
    }

    onVisibleChanged: {
        if (!visible) {
            if (visibility === Window.FullScreen) visibility = Window.Windowed
            if (silentClose) bridge.floatSilentClosed(stream)
            else bridge.floatUserClosed(stream)
            reportOpen(false)
        }
    }
    onClosing: {
        // X: hide + flag off (PS3 == HighGUI parity)
        silentClose = false
    }

    PreviewFeed {
        id: feed
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        stream: win.stream
        border.width: 0
        fillModeIdx: win.scaleMode
    }

    // frameless: native resize edges replace the removed title bar
    // (z above the surface layer so the 8px edge zones stay grabbable,
    // same grab width as a standard Windows window border; hovering an
    // edge shows the resize cursor + accent mark + corner grip, pressing
    // drags the real window edge - startSystemResize keeps Aero Snap)
    ResizeEdges { z: 5; edgeSize: 8 }

    // Surface layer (declared BELOW the control bar so the bar's buttons keep
    // priority): motion reveals the bar (auto-hide after idle), double-click
    // toggles fullscreen (HighGUI muscle memory).
    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        onPositionChanged: { win.showControls = true; idleHide.restart() }
        onEntered: { win.showControls = true; idleHide.restart() }
        onExited: idleHide.restart()
        onDoubleClicked: win.toggleFullscreen()
    }
    Timer {
        id: idleHide
        interval: 1800
        onTriggered: win.showControls = false
    }

    // hover controls (landing-grade: fade in/out, no chrome)
    Rectangle {
        id: bar
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        height: 34
        color: "#99161721"
        opacity: win.showControls ? 1.0 : 0.0
        Behavior on opacity { NumberAnimation { duration: Theme.durBase } }

        // drag the bare bar to move the frameless window, double-click
        // maximizes/restores like a Windows title bar (buttons, declared
        // later, keep hit priority)
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton
            onPressed: win.startSystemMove()
            onDoubleClicked: win.visibility =
                             win.visibility === Window.Maximized
                             ? Window.Windowed : Window.Maximized
        }

        Row {
            anchors.left: parent.left
            anchors.leftMargin: Theme.space_s
            anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.space_xs

            AppIconButton {
                iconName: win.visibility === Window.FullScreen ? "eye-off" : "monitor"
                boxSize: 28
                onClicked: win.toggleFullscreen()
                ToolTip.visible: hovered
                ToolTip.text: bridge.L["Fullscreen (double click / F11)"]
            }
            AppIconButton {
                iconName: "gauge"
                boxSize: 28
                onClicked: win.cycleScale()
                ToolTip.visible: hovered
                ToolTip.text: bridge.L["Scale mode: "] + win.scaleModeName
            }
        }
        Row {
            anchors.right: parent.right
            anchors.rightMargin: Theme.space_s
            anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.space_s

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: win.fps + " fps"
                color: Theme.success
                font.pixelSize: Theme.sizeBody - 1
                font.family: Theme.monoFamily
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: win.scaleModeName
                color: Theme.textDim
                font.pixelSize: Theme.sizeBody - 1
                font.family: Theme.monoFamily
            }
            AppIconButton {
                id: customCloseBtn
                iconName: "close"
                boxSize: 28
                onClicked: win.close()
                ToolTip.visible: hovered
                ToolTip.text: bridge.L["Close preview (Esc)"]
            }
        }
    }

    Shortcut {
        sequence: "F11"
        enabled: win.visible && win.active
        onActivated: win.toggleFullscreen()
    }
    Shortcut {
        sequence: "Esc"
        enabled: win.visible && win.active
        onActivated: win.close()
    }
}
