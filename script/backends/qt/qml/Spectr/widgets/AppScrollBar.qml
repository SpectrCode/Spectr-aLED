// AppScrollBar: themed side scrollbar matching the MappingEditor pair
// (pages/partials/MappingEditor.qml): rounded hairline track, 6px thumb,
// min 28px, textDim -> accent while dragging, hover lift. Attach as
// `ScrollBar.vertical: AppScrollBar {}` on any Flickable/ListView or pass
// it to a ScrollView - policy AsNeeded hides it (no dead band) whenever
// the content fits, so it never swallows presses at the edges.
import QtQuick
import QtQuick.Controls.Basic
import Spectr

ScrollBar {
    id: bar
    policy: ScrollBar.AsNeeded
    interactive: true
    // Basic ScrollBar keeps visible=true for AsNeeded (the Flickable-side
    // attached hides it imperatively); a bar assigned to a ScrollView never
    // goes through that path -> the background painted a stray 10x10
    // bordered square when the content fit. Enforce the policy ourselves.
    visible: policy === ScrollBar.AlwaysOn
             || (policy !== ScrollBar.AlwaysOff && bar.size < 1.0)
    padding: 2
    // 10px bars ride inside the standard 20px page gutter, i.e. strictly
    // outside the content column (same rule as the Mapping gutters).
    implicitWidth: 10
    implicitHeight: 10

    contentItem: Rectangle {
        id: thumb
        objectName: "thumb"
        // Basic-style layout (C++ ScrollBar centers the handle inside
        // padding and lays out the cross axis off implicitWidth/Height).
        implicitWidth: 6
        implicitHeight: 6
        // scroll fraction (0..1): position only spans 0..(1 - size), so a
        // proportional (avail - thumb) mapping would leave the thumb short
        // of the track end at the bottom (looks like "more to scroll").
        readonly property real frac: bar.size < 1.0
                                     ? bar.position / (1.0 - bar.size) : 0
        visible: bar.size < 1.0
        width: bar.horizontal
               ? Math.max(28, bar.size * bar.availableWidth) : implicitWidth
        height: bar.horizontal
                ? implicitHeight : Math.max(28, bar.size * bar.availableHeight)
        x: bar.leftPadding + (bar.horizontal
                              ? frac * (bar.availableWidth - width) : 0)
        y: bar.topPadding + (bar.horizontal
                             ? 0 : frac * (bar.availableHeight - height))
        radius: 3
        color: bar.pressed ? Theme.accent : Theme.textDim
        opacity: bar.hovered ? 1.0 : 0.8
        Behavior on color { ColorAnimation { duration: Theme.durFast } }
        Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
    }

    background: Rectangle {
        anchors.fill: parent
        radius: 3
        color: Qt.alpha(Theme.bg, 0.92)
        border.width: 1
        border.color: Theme.border
    }
}
