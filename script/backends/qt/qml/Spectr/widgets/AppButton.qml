// Text button (4.2) — original flat appearance restored (D4.1 landing layer
// rolled back): no accent glow, no focus ring, no gradient veil, no press
// scale. API kept backwards compatible: variant secondary|primary|gradient
// |ghost|danger|success, `iconName` slot, size s|m|l.
import QtQuick
import QtQuick.Controls.Basic
import Spectr

Button {
    id: root

    property string variant: "secondary"   // secondary | primary | gradient
                                         // | ghost | danger | success
    property string iconName: ""
    property string size: "m"              // s | m | l

    readonly property bool isPrimary: variant === "primary"
    readonly property bool isGradient: variant === "gradient"
    readonly property bool isDanger: variant === "danger"
    readonly property bool isSuccess: variant === "success"
    readonly property bool isGhost: variant === "ghost"
    readonly property bool filled: isPrimary || isGradient || isDanger
                                   || isSuccess

    readonly property int boxHeight: size === "s" ? 26
                                     : size === "l" ? 40 : 32
    readonly property real iconPx: size === "s" ? 14
                                   : size === "l" ? 20 : 16
    readonly property int fontPx: size === "s" ? Theme.sizeCaption
                                  : size === "l" ? Theme.sizeH2 : Theme.sizeBody
    readonly property color fgColor: filled ? Theme.bg : Theme.textMain

    implicitHeight: boxHeight
    leftPadding: Theme.space_m
    rightPadding: Theme.space_m
    focusPolicy: Qt.StrongFocus

    contentItem: Item {
        implicitWidth: contentRow.implicitWidth
        implicitHeight: root.boxHeight

        Row {
            id: contentRow
            anchors.centerIn: parent
            spacing: root.iconName !== "" ? Math.round(root.iconPx * 0.45) : 0

            AppIcon {
                visible: root.iconName !== ""
                name: root.iconName
                size: root.iconPx
                color: root.enabled ? root.fgColor : Theme.textDim
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: root.text
                color: root.enabled ? root.fgColor : Theme.textDim
                font.pixelSize: root.fontPx
                font.family: Theme.fontFamily
                font.weight: Font.Normal
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }

    background: Rectangle {
        radius: Theme.radiusSm
        // gradient variant renders as the solid accent base
        color: root.isGradient
               ? Theme.accent
               : root.isDanger
                 ? (root.down ? Qt.darker(Theme.error, 1.2)
                              : root.hovered ? Qt.lighter(Theme.error, 1.1)
                                             : Theme.error)
                 : root.isSuccess
                   ? (root.down ? Qt.darker(Theme.success, 1.2)
                                : root.hovered ? Qt.lighter(Theme.success, 1.1)
                                               : Theme.success)
                   : root.isPrimary
                     ? (root.down || root.hovered ? Theme.accentHover
                                                  : Theme.accent)
                     : root.isGhost
                       ? (root.down || root.hovered
                          ? Qt.alpha(Theme.accent, 0.10) : "transparent")
                       : (root.down ? Theme.border
                                     : root.hovered ? Theme.bgHover : Theme.bg)
        border.width: root.filled ? 0 : 1
        border.color: root.isGhost
                      ? (root.down || root.hovered
                         ? Theme.accent : Theme.border)
                      : Theme.border
        opacity: root.enabled ? 1.0 : 0.55
        Behavior on color { ColorAnimation { duration: Theme.durFast } }

        Ripple { anchors.fill: parent; pressed: root.down; radius: Theme.radiusSm; z: 1 }
    }
}
