// Live line chart with glow (roadmap 4.3/Info, M3): the value series is
// kept in QML (pushed by the bridge pump tick); the line is a Shape with a
// MultiEffect bloom on top (ShapePath.strokeGradient does not exist — V6).
import QtQuick
import QtQuick.Effects
import Spectr

Item {
    id: chart

    property var series: []          // numbers, newest appended at the right
    property int maxPoints: 90
    property color lineColor: Theme.accent
    property real minValue: 0
    property real maxValue: 100

    implicitHeight: 120

    onSeriesChanged: canvas.requestPaint()

    // area gradient under the line: accent 18% -> 0% (roadmap M3)
    Canvas {
        id: canvas
        anchors.fill: parent
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            var n = chart.series.length
            if (n < 2) return
            var span = Math.max(1e-6, chart.maxValue - chart.minValue)
            var stepX = width / (chart.maxPoints - 1)
            var offX = (chart.maxPoints - n) * stepX
            var pts = []
            for (var i = 0; i < n; ++i) {
                var v = Math.max(0, Math.min(1,
                        (chart.series[i] - chart.minValue) / span))
                pts.push([offX + i * stepX, height - 2 - v * (height - 4)])
            }
            // fill under the curve
            var grd = ctx.createLinearGradient(0, 0, 0, height)
            grd.addColorStop(0, Qt.rgba(chart.lineColor.r,
                                        chart.lineColor.g,
                                        chart.lineColor.b, 0.18))
            grd.addColorStop(1, Qt.rgba(chart.lineColor.r,
                                        chart.lineColor.g,
                                        chart.lineColor.b, 0.0))
            ctx.beginPath()
            ctx.moveTo(pts[0][0], height)
            for (var j = 0; j < pts.length; ++j) ctx.lineTo(pts[j][0], pts[j][1])
            ctx.lineTo(pts[n - 1][0], height)
            ctx.closePath()
            ctx.fillStyle = grd
            ctx.fill()
            // the line itself
            ctx.beginPath()
            ctx.moveTo(pts[0][0], pts[0][1])
            for (var k = 1; k < pts.length; ++k) ctx.lineTo(pts[k][0], pts[k][1])
            ctx.strokeStyle = Qt.rgba(chart.lineColor.r, chart.lineColor.g,
                                      chart.lineColor.b, 0.95)
            ctx.lineWidth = 1.6
            ctx.lineJoin = "round"
            ctx.stroke()
        }
    }

    // glow on top of the painted line (M3: MultiEffect over the source)
    MultiEffect {
        source: canvas
        anchors.fill: canvas
        anchors.margins: -8
        autoPaddingEnabled: true
        blurEnabled: true
        blur: 0.45
        opacity: 0.45
    }

    Rectangle {
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        height: 1
        color: Theme.border
    }
}
