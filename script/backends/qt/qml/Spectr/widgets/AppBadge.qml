// Status badge with glowing dot (Active / Online / Offline / Stub / Overheat).
// tone: "neutral" | "success" | "warning" | "error" | "accent"
import QtQuick
import Spectr

Rectangle {
    id: root

    property string tone: "neutral"
    property string text: ""
    property bool pulse: false

    readonly property color toneColor:
        tone === "success" ? Theme.success :
        tone === "warning" ? Theme.warning :
        tone === "error"   ? Theme.error :
        tone === "accent"  ? Theme.accent : Theme.textDim

    height: 22
    implicitWidth: labelX + label.implicitWidth + Theme.space_s
    radius: Theme.radiusPill
    color: "transparent"
    border.width: 1
    border.color: Qt.rgba(toneColor.r, toneColor.g, toneColor.b, 0.55)

    readonly property real dotX: Theme.space_s
    readonly property real labelX: Theme.space_s + 7 + 6

    Rectangle {
        x: root.dotX
        y: (root.height - height) / 2
        width: 7; height: 7; radius: 3.5
        color: root.toneColor
        SequentialAnimation on opacity {
            running: root.pulse
            loops: Animation.Infinite
            NumberAnimation { from: 1.0; to: 0.35; duration: Theme.durSlow; easing.type: Easing.InOutSine }
            NumberAnimation { from: 0.35; to: 1.0; duration: Theme.durSlow; easing.type: Easing.InOutSine }
        }
    }

    Text {
        id: label
        x: root.labelX
        y: (root.height - height) / 2
        text: root.text
        color: root.toneColor
        font.pixelSize: Theme.sizeBody - 1
        font.family: Theme.fontFamily
        font.weight: Font.Medium
    }
}
