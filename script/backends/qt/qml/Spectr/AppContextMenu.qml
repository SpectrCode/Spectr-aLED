// D3.2 styled context menu (glass popup). Popup-based, not Controls.Menu:
// full visual control, zero native chrome leaks. Entries declarative:
//   model: [{ text: "Copy", icon: "copy", sep: false, enabled: true,
//             danger: false }]
//   onActivated(index) -> perform the action. Open via openAt(x, y) inside
// the overlay coordinates (parented to Overlay.overlay in onCompleted).
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Window
import Spectr

Popup {
    id: menu

    property var entries: []                       // entries (see header)
    property int hoverIndex: -1
    signal activated(int index)

    padding: Theme.space_s
    focus: true
    closePolicy: Popup.CloseOnPressOutside | Popup.CloseOnEscape
    implicitWidth: menuContent.implicitWidth + 2 * padding

    Component.onCompleted: menu.parent = Overlay.overlay

    readonly property int entryCount: entries ? entries.length : 0
    function usable(i) {
        if (i < 0 || i >= entryCount) return false
        var e = entries[i]
        return !(e.sep === true) && e.enabled !== false
    }

    background: GlassLayer {
        radius: Theme.radiusMd
        alpha: 0.97
        hairline: false
    }

    contentItem: Column {
        id: menuContent
        spacing: 2

        Repeater {
            model: menu.entries
            delegate: Item {
                id: row
                required property var modelData
                required property int index
                readonly property bool sep: modelData.sep === true
                readonly property bool usableRow: menu.usable(index)
                width: menuContent.width
                height: sep ? Theme.space_s + 2 : 30

                Rectangle {
                    visible: row.sep
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.leftMargin: Theme.space_xs
                    anchors.rightMargin: Theme.space_xs
                    height: 1
                    color: Theme.border
                }

                Rectangle {
                    visible: !row.sep
                    anchors.fill: parent
                    radius: Theme.radiusSm
                    color: menu.hoverIndex === row.index && row.usableRow
                           ? Theme.bgHover : "transparent"
                    Behavior on color { ColorAnimation { duration: Theme.durFast } }
                }

                Row {
                    visible: !row.sep
                    anchors.left: parent.left
                    anchors.leftMargin: Theme.space_s
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Theme.space_s

                    AppIcon {
                        visible: (row.modelData.icon ?? "") !== ""
                        name: row.modelData.icon ?? ""
                        size: 15
                        color: !row.usableRow ? Theme.textDim
                               : row.modelData.danger === true ? Theme.error
                               : Theme.textMain
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Text {
                        text: row.modelData.text ?? ""
                        color: !row.usableRow ? Theme.textDim
                               : row.modelData.danger === true ? Theme.error
                               : Theme.textMain
                        font.pixelSize: Theme.sizeBody
                        font.family: Theme.fontFamily
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: !row.sep
                    onEntered: menu.hoverIndex = row.usableRow ? row.index : -1
                    onExited: menu.hoverIndex = -1
                    onClicked: menu.select(row.index)
                }
            }
        }
    }

    function select(idx) {
        if (!usable(idx)) return
        close()
        activated(idx)
    }

    // keyboard navigation through usable rows (focus: true above; the shell
    // Window forwards keys while this popup holds focus)
    function move(delta) {
        var cur = hoverIndex
        for (var step = 0; step < entryCount + 1; ++step) {
            cur += delta
            if (cur < 0) cur = entryCount - 1
            else if (cur >= entryCount) cur = 0
            if (usable(cur)) { hoverIndex = cur; return }
        }
    }

    Connections {
        target: Window.window
        enabled: menu.visible
        function onKeyPressed(event) {
            if (event.key === Qt.Key_Up) { menu.move(-1); event.accepted = true }
            else if (event.key === Qt.Key_Down) { menu.move(1); event.accepted = true }
            else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                menu.select(menu.hoverIndex); event.accepted = true
            }
        }
    }

    onAboutToShow: menu.hoverIndex = -1

    function openAt(xIn, yIn) {
        var w = parent ? parent.width : Screen.width
        var h = parent ? parent.height : Screen.height
        menu.x = Math.max(4, Math.min(w - menu.width - 4, xIn))
        menu.y = Math.max(4, Math.min(h - menu.height - 4, yIn))
        open()
    }
}
