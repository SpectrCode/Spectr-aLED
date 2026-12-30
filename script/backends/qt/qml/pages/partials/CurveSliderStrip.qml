// 64 vertical curve sliders under the graph and Curve/Bias row (Tk parity
// with create_gamma_panel/create_panel in custom_gamma_s1 / pq_curve_editor_s1):
// value label stacked vertically over the slider, thin colored trough,
// vertical drag maps value with 0 at the bottom and max at the top (Tk
// from_=max, to=0). Writes flow
// through bridge.gammaSetPoint / bridge.pqSetPoint. In RGB mode the host
// (CurveSet) remaps this single strip to the selected channel; Mono mode
// edits curveMono.
import QtQuick
import Spectr

Item {
    id: strip

    required property string kind          // "gamma" | "pq"
    required property int stream
    required property var snap             // gammaSnapshot / pqSnapshot
    required property bool mono
    required property string channel       // "mono"|"r"|"g"|"b" (host-owned)
    property color channelColor: "#00ff88"

    implicitHeight: 264

    readonly property int pointCount: Math.max(2, snap.points ?? 64)
    readonly property real valueMax: snap.max ?? 255.0

    readonly property var points: {
        if (mono) return snap.curveMono ?? []
        if (channel === "r") return snap.curveR ?? []
        if (channel === "g") return snap.curveG ?? []
        return snap.curveB ?? []
    }
    // Tk parity: gamma columns print the input scale 0,4,8...252,255;
    // PQ columns print app.pq_nits[i].
    readonly property var labels: {
        if (kind !== "pq") {
            var out = []
            for (var i = 0; i < pointCount; ++i)
                out.push(i === pointCount - 1 ? pointCount * 4 - 1 : i * 4)
            return out
        }
        return snap.nits ?? []
    }

    property real minColW: 12
    readonly property real colW: Math.max(minColW, flickStrip.width / pointCount)

    // Fixed label header (max digits stacked vertically at 10px + spacing) so
    // every rail starts at the same y regardless of its number width.
    readonly property int headerH: {
        var m = 1
        var L = strip.labels
        for (var i = 0; i < L.length; ++i) {
            var n = String(Math.round(L[i])).length
            if (n > m)
                m = n
        }
        return m * 14 + 4
    }

    Flickable {
        id: flickStrip
        anchors.fill: parent
        flickableDirection: Flickable.HorizontalFlick
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        contentWidth: Math.max(width, strip.pointCount * strip.minColW)
        contentHeight: height
        // Deliberately NO attached horizontal ScrollBar: even with AsNeeded it
        // stays live over the rails' bottom band and swallowed presses there
        // (dead zone). Narrow viewports pan by drag (HorizontalFlick) instead.

        Row {
            Repeater {
                model: strip.pointCount

                delegate: Item {
                    id: col
                    required property int index
                    width: strip.colW
                    // full height: every rail pixel maps to a real value
                    // (no invisible scrollbar band underneath the bottom)
                    height: strip.height

                    property string labelValue: strip.labels.length > col.index
                                                ? String(Math.round(
                                                      strip.labels[col.index]))
                                                : ""

                    // Number header zone: vertical digit ladder (top->bottom)
                    // sitting right ON the rail top; bottom-anchored inside the
                    // fixed strip.headerH band, so bigger multi-digit numbers
                    // grow upward while the rail start stays aligned for all.
                    // The label itself never changes; dragging this column's
                    // slider only lights the ladder until release.
                    Item {
                        id: digits
                        anchors.top: parent.top
                        anchors.left: parent.left
                        anchors.right: parent.right
                        height: strip.headerH
                        Column {
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: 1
                            anchors.horizontalCenter: parent.horizontalCenter
                            spacing: 1
                            Repeater {
                                model: col.labelValue.length
                                delegate: Text {
                                    required property int index
                                    text: col.labelValue[index]
                                    color: psl.dragging
                                           ? Theme.textMain : Theme.textDim
                                    font.pixelSize: 10
                                    font.family: Theme.monoFamily
                                    Behavior on color {
                                        ColorAnimation {
                                            duration: Theme.durFast
                                        }
                                    }
                                }
                            }
                        }
                    }

                    PointSlider {
                        id: psl
                        anchors.top: parent.top
                        anchors.topMargin: strip.headerH
                        anchors.bottom: parent.bottom
                        anchors.left: parent.left
                        anchors.right: parent.right
                        from: 0
                        to: strip.valueMax
                        step: strip.kind === "gamma" ? 1 : strip.valueMax / 1024
                        color: strip.channelColor
                        // live array is the source of truth while idle; a
                        // drag overrides it internally (_dragValue), and the
                        // bridge write-back already carries the dragged value
                        // when the binding resumes on release
                        boundValue: strip.points.length > col.index
                                    ? strip.points[col.index] : 0
                        onValueEdited: (v) => {
                            if (strip.kind === "gamma")
                                bridge.gammaSetPoint(strip.stream, strip.channel,
                                                     col.index, v)
                            else
                                bridge.pqSetPoint(strip.stream, strip.channel,
                                                  col.index, v)
                        }
                    }
                }
            }
        }
    }
}
