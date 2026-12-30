// 4-state icon button (normal/hover/pressed/disabled) + active highlight.
// Used by NavRail items (role=toggle needs `active`) and page actions (4.3).
import QtQuick
import QtQuick.Controls.Basic
import Spectr

Button {
    id: root

    property string iconName: "settings"
    property int iconSize: 20
    property bool active: false
    property int boxSize: 36
    // surface-scoped colors: defaults keep the shell look, the near-black
    // title bar (WindowChrome) passes chrome-derived values instead
    property color idleColor: Theme.textDim
    property color hoverColor: Theme.textMain
    property color hoverBg: Theme.bgHover

    implicitWidth: boxSize
    implicitHeight: boxSize
    padding: 0
    focusPolicy: Qt.StrongFocus

    contentItem: AppIcon {
        name: root.iconName
        size: root.iconSize
        opacity: root.enabled ? (root.down ? 0.8 : 1.0) : 0.5
        color: !root.enabled ? Theme.textDim
             : root.checked || root.active ? Theme.accent
             : root.hovered ? root.hoverColor : root.idleColor
        Behavior on color { ColorAnimation { duration: Theme.durFast } }
    }

    background: Rectangle {
        radius: Theme.radiusSm
        color: root.down ? Theme.border
             : root.hovered || root.active ? root.hoverBg : "transparent"
        border.width: root.active ? 1 : 0
        border.color: Theme.accent
        Behavior on color { ColorAnimation { duration: Theme.durFast } }
    }

    Ripple {
        anchors.fill: parent
        pressed: root.down
        radius: background.radius
    }
}
