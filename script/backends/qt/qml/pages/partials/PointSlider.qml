// One vertical point slider for CurveSliderStrip: value 0 at the bottom,
// max at the top (Tk Scale from_=max to=0 parity), colored hairline trough,
// snapping knob. Drag mapping is pixel-based on purpose (style-independent).
// The knob must be grabbed and dragged; clicking the trough does not jump.
// Model value flows in through the always-active `boundValue` binding: a
// `Binding on value { when: !dragging }` would restore the default 0 into
// `value` the instant a drag starts (knob jumping to the bottom on press).
import QtQuick
import Spectr

Item {
    id: ps
    objectName: "curvePointSlider"

    // value fed by the model while idle; live array writes arrive here
    property real boundValue: from
    property real _dragValue: from
    readonly property real value: dragging ? _dragValue : boundValue
    property real from: 0
    property real to: 1
    property real step: 1
    property color color: "#ffffff"
    property bool dragging: false
    signal valueEdited(real v)

    // knob-grab window (px): a press must land on the knob — clicking the
    // trough never jumps the value; only dragging the grabbed knob moves it
    property real grabPad: 7
    property real grabOffset: 0
    function onKnobAt(y) {
        return Math.abs(y - (knob.y + knob.height / 2))
               <= Math.max(grabPad, knob.height / 2 + 2)
    }

    implicitWidth: 12
    implicitHeight: 200

    function yToValue(y) {
        var usable = Math.max(1, height - 5)
        var frac = 1.0 - (Math.max(2.5, Math.min(height - 2.5, y)) - 2.5) / usable
        var v = from + frac * (to - from)
        if (step > 0) v = Math.round(v / step) * step
        return Math.max(from, Math.min(to, v))
    }

    Rectangle {
        id: trough
        width: 3
        height: parent.height
        anchors.horizontalCenter: parent.horizontalCenter
        radius: 1
        color: Qt.rgba(ps.color.r, ps.color.g, ps.color.b, 0.45)
    }

    Rectangle {
        id: knob
        width: Math.max(8, Math.min(14, ps.width - 4))
        height: 5
        radius: 2
        anchors.horizontalCenter: parent.horizontalCenter
        y: {
            var frac = (ps.value - ps.from)
                       / Math.max(1e-9, ps.to - ps.from)
            var ky = ps.height - 2.5 - frac * (ps.height - 5)
            return Math.max(0, Math.min(ps.height - knob.height, ky - height / 2))
        }
        color: Theme.textMain
        border.width: 1
        border.color: ps.color
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        // keep page/strip Flickables from stealing a curve-point drag
        preventStealing: true
        cursorShape: containsMouse && ps.onKnobAt(mouseY)
                     ? Qt.SizeVerCursor : Qt.ArrowCursor
        onPressed: (mouse) => {
            // grab-only start: presses away from the knob are ignored
            if (!ps.onKnobAt(mouse.y)) return
            // seed the drag at the current position BEFORE enabling
            // dragging so the knob (and grabOffset) see an unchanged value
            ps._dragValue = ps.boundValue
            ps.dragging = true
            ps.grabOffset = mouse.y - (knob.y + knob.height / 2)
        }
        onPositionChanged: (mouse) => {
            if (!ps.dragging) return
            ps._dragValue = ps.yToValue(mouse.y - ps.grabOffset)
            ps.valueEdited(ps._dragValue)
        }
        onReleased: ps.dragging = false
        onCanceled: ps.dragging = false
    }
}
