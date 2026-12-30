// D4.9 loading placeholder: pulsing rounded blocks (list rows, cards).
// Static under shell.motion_reduced. Use while WLED scan / LUT builds run.
import QtQuick
import Spectr

Item {
    id: root

    property int rows: 3
    property int rowHeight: 44
    property bool running: true
    property int radius: Theme.radiusMd

    implicitHeight: rows * (rowHeight + Theme.space_s)

    readonly property bool reduced:
        typeof bridge !== "undefined" && bridge
        && bridge.getBool("shell.motion_reduced")

    Repeater {
        model: root.rows
        delegate: Rectangle {
            required property int index
            y: index * (root.rowHeight + Theme.space_s)
            width: root.width
            height: root.rowHeight
            radius: root.radius
            color: Theme.bgElevated
            border.width: 1
            border.color: Theme.border

            // shimmer sweep: a translucent band sliding left->right
            Rectangle {
                id: band
                width: parent.width * 0.45
                height: parent.height
                color: Theme.bgHover
                opacity: 0.55
                x: -width

                SequentialAnimation on x {
                    running: root.running && !root.reduced
                    loops: Animation.Infinite
                    NumberAnimation { to: root.width; duration: 1100 + index * 120
                                      easing.type: Easing.InOutSine }
                    PauseAnimation { duration: 260 }
                    NumberAnimation { to: -band.width
                                      duration: 1100 + index * 120
                                      easing.type: Easing.InOutSine }
                    PauseAnimation { duration: 260 }
                }
            }
        }
    }

    Behavior on opacity { NumberAnimation { duration: Theme.durBase } }
}
