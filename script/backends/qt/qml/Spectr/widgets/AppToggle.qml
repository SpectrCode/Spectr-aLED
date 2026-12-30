// Windows-11 style toggle switch 40x22 with animated pill knob (4.2 Toggle).
// Landing edition: flat ON track (no glow/shadow), check glyph on the knob
// when on, a11y focus ring.
import QtQuick
import QtQuick.Controls.Basic
import Spectr

Switch {
    id: root

    property string label: ""

    implicitWidth: 48 + (label.length > 0 ? labelImpl.implicitWidth : 0)
    implicitHeight: 22
    focusPolicy: Qt.StrongFocus

    indicator: Item {
        id: trackHost
        implicitWidth: 40
        implicitHeight: 22
        x: 0
        anchors.verticalCenter: root.verticalCenter

        Rectangle {
            id: track
            anchors.fill: parent
            radius: 11
            color: root.checked ? Theme.accent
                 : root.enabled ? Theme.bgHover : Theme.border
            border.width: root.checked ? 0 : 1
            border.color: root.enabled ? Theme.border : "transparent"
            Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.OutCubic } }

            Rectangle {
                id: knob
                width: 16
                height: 16
                radius: 8
                y: (parent.height - height) / 2
                x: root.checked ? parent.width - width - 4 : 3
                color: root.checked ? Theme.bg
                     : root.enabled ? Theme.textDim : Theme.border
                // D6.2: spring glide with a touch of overshoot
                Behavior on x {
                    SpringAnimation {
                        spring: 3.2; damping: 0.42; epsilon: 0.4
                        duration: (typeof bridge !== "undefined" && bridge
                                   && bridge.getBool("shell.motion_reduced"))
                                  ? 1 : 380
                    }
                }

                AppIcon {
                    anchors.centerIn: parent
                    name: root.checked ? "check" : ""
                    size: 10
                    color: Theme.accent
                }
            }
        }

        Rectangle {
            anchors.fill: track
            anchors.margins: -Theme.focusWidth - 1
            radius: track.radius + Theme.focusWidth
            color: "transparent"
            border.width: Theme.focusWidth
            border.color: Theme.focusColor
            visible: root.visualFocus
        }
    }

    contentItem: Text {
        id: labelImpl
        leftPadding: 48
        text: root.label
        color: root.enabled ? Theme.textMain : Theme.textDim
        font.pixelSize: Theme.sizeBody
        font.family: Theme.fontFamily
        verticalAlignment: Text.AlignVCenter
    }
}
