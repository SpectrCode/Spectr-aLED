// D4.9 toast v2: glass pill + tone icon + countdown progress bar.
// show(msg, tone) API-compatible with the old inline Shell toast.
import QtQuick
import Spectr

GlassLayer {
    id: toast

    property string textMsg: ""
    property string tone: "neutral"
    readonly property color toneColor:
        tone === "success" ? Theme.success : tone === "error" ? Theme.error
        : tone === "warning" ? Theme.warning
        : tone === "accent" ? Theme.accent : Theme.textDim
    readonly property string toneIcon:
        tone === "success" ? "check-circle" : tone === "error" ? "x-circle"
        : tone === "warning" ? "warning-triangle" : "info"

    alpha: 0.95
    hairline: false
    radius: Theme.radiusPill
    height: 36
    implicitWidth: inner.implicitWidth + 2 * Theme.space_l
    visible: opacity > 0.01
    z: 50

    Behavior on opacity { NumberAnimation { duration: Theme.durBase } }

    Row {
        id: inner
        anchors.centerIn: parent
        spacing: Theme.space_s

        AppIcon {
            name: toast.toneIcon
            size: 16
            color: toast.toneColor
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            text: toast.textMsg
            color: Theme.textMain
            font.pixelSize: Theme.sizeBody
            font.family: Theme.fontFamily
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    // countdown strip: shrinks over the visible lifetime
    Rectangle {
        id: strip
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 2
        anchors.left: parent.left
        anchors.leftMargin: Theme.space_m
        height: 2
        radius: 1
        width: 0
        color: Qt.alpha(toast.toneColor, 0.75)
    }

    function show(msg, tn) {
        toast.textMsg = msg
        toast.tone = tn === undefined || tn === "" ? "neutral" : tn
        toast.opacity = 1.0
        strip.width = 0
        stripAnim.restart()
        toastHide.restart()
    }

    NumberAnimation {
        id: stripAnim
        target: strip
        property: "width"
        from: 0
        to: toast.width - 2 * Theme.space_m
        duration: toastHide.interval
        easing.type: Easing.Linear
    }
    Timer {
        id: toastHide
        interval: 2200
        onTriggered: toast.opacity = 0
    }
}
