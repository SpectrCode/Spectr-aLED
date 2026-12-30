// EdgeScrollBar: the MappingEditor scrollbar recipe (Rectangle track + 6px
// draggable thumb, accent while dragging) as a reusable side rail driven by
// any Flickable target. Unlike a ScrollBar control it is a plain item, so
// the Shell can host it on the TRUE window edge - outside the clipped page
// viewport (ScrollBar has no standalone flickable binding in Qt6 QML).
// Track clicks pass through (same as Mapping); dragging writes target.contentY.
import QtQuick
import Spectr

Rectangle {
    id: track
    implicitWidth: 10

    property Flickable target: null
    // accent (thumb while dragging) - fixed to the first page's (capture)
    // section accent so every page's rail presses in the same color
    property color accent: Theme.accent
    readonly property bool needed: target !== null
                                   && target.contentHeight > height + 1
    visible: needed

    radius: 3
    color: Qt.alpha(Theme.bg, 0.92)
    border.width: 1
    border.color: Theme.border

    // scroll fraction 0..1 (top..bottom): exact clamp at both track ends
    readonly property real frac: needed
        ? Math.max(0, Math.min(1,
              target.contentY / Math.max(1, target.contentHeight - target.height)))
        : 0

    Rectangle {
        id: thumb
        objectName: "thumb"
        width: 6
        anchors.horizontalCenter: parent.horizontalCenter
        height: Math.max(28, needed
                         ? track.height * (target.height / Math.max(1, target.contentHeight))
                         : track.height)
        radius: 3
        color: thumbDrag.drag.active ? track.accent : Theme.textDim
        opacity: thumbDrag.containsMouse ? 1.0 : 0.8
        y: track.frac * (track.height - height)
        Behavior on color { ColorAnimation { duration: Theme.durFast } }
        Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
        MouseArea {
            id: thumbDrag
            anchors.fill: parent
            hoverEnabled: true
            drag.target: parent
            drag.axis: Drag.YAxis
            drag.minimumY: 0
            drag.maximumY: Math.max(0, track.height - parent.height)
            cursorShape: thumbDrag.drag.active ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            // NOTE: the id must NOT be "drag" - it would shadow the attached
            // drag property, and `drag.active` (the id) is never the active
            // flag, so contentY would never be written (thumb snap-back).
            onPositionChanged: if (thumbDrag.drag.active && track.target)
                track.target.contentY =
                    parent.y / Math.max(1, track.height - parent.height)
                    * (track.target.contentHeight - track.target.height)
            // MouseArea.drag overwrote the binding imperatively - re-install
            // the fraction mapping after every drag (MappingEditor pattern)
            onReleased: thumb.y = Qt.binding(function () {
                return track.frac * (track.height - thumb.height)
            })
        }
    }
}
