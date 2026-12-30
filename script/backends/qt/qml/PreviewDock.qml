// Managed preview dock (K8): right-side block, one visible stream slot.
// Show/Hide toggles ONLY the dock visibility; the preview flag itself lives
// in PreviewService (rail toggles 15/16, page slots, float window — PS1).
import QtQuick
import QtQuick.Controls.Basic
import Spectr

Item {
    id: dock

    property bool visibleDock: bridge ? bridge.getBool("shell.dock_visible") : false
    property int dockStream: bridge ? bridge.getInt("shell.dock_stream") : 1
    width: visibleDock ? 320 : 0
    Behavior on width {
        NumberAnimation { duration: Theme.durSlow; easing.type: Easing.OutCubic }
    }

    Connections {
        target: bridge
        enabled: bridge !== null
        function onShellChanged() {
            dock.visibleDock = bridge.getBool("shell.dock_visible")
            dock.dockStream = bridge.getInt("shell.dock_stream")
        }
    }

    AppCard {
        x: dock.visibleDock ? 0 : width
        y: 0
        width: 320
        height: parent.height
        title: bridge.L["Preview"]
        iconName: "eye"
        Behavior on x { NumberAnimation { duration: Theme.durSlow; easing.type: Easing.OutCubic } }

        Column {
            width: parent.width
            spacing: Theme.space_s

            Row {
                id: dockRow
                // NOTE: width must stay explicit — the old `width: parent.width - x`
                // on the segmented made the implicit layout circular: Row.width
                // was the implicit sum of children while the child width read
                // Row.width through x. The engine loops in native layout code
                // and the GUI thread never returns (white-window freeze).
                width: parent.width
                spacing: Theme.space_s
                AppIconButton {
                    id: dockEye
                    anchors.verticalCenter: parent.verticalCenter
                    iconName: dock.visibleDock ? "eye" : "eye-off"
                    active: dock.visibleDock
                    onClicked: bridge.setDockVisible(!bridge.getBool("shell.dock_visible"))
                    ToolTip.visible: hovered
                    ToolTip.text: bridge.L["Alt+D"]
                }
                AppSegmented {
                    width: Math.max(0, dockRow.width - dockEye.width - dockRow.spacing)
                    model: [bridge.L["Stream 1"], bridge.L["Stream 2"]]
                    currentIndex: (dock.dockStream - 1) % 2
                    onSelected: (i) => bridge.setDockStream(i + 1)
                }
            }

            // one host slot; the texture is shared with page slots and the
            // float window (PS2). Switching stream only rebinds the host.
            // visible binding keeps the PS5 pump gate honest: dock hidden
            // -> feed unregisters -> the queue pump idles.
            PreviewFeed {
                width: parent.width
                height: Math.round(width / 1.8)
                stream: dock.dockStream
                visible: dock.visibleDock
            }
        }
    }
}
