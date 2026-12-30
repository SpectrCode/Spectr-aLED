// Shared 64-point curve viewer (F4.2): Custom Gamma (0..255) and HDR PQ
// (0..1) render through the same canvas — grid + curve (glow removed).
// The 64-point arrays stay in Python (single source of truth, Tk parity);
// editing happens via the Curve/Bias sliders (bridge.gammaSetStrength /
// pqSetStrength) and the 64-point strip (bridge.gammaSetPoint /
// bridge.pqSetPoint), the canvas is view-only.
import QtQuick
import Spectr

Item {
    id: ed

    property string kind: "gamma"        // "gamma" | "pq"
    property int stream: 1
    property var snap: ({})              // gammaSnapshot / pqSnapshot

    readonly property int pointCount: Math.max(2, snap.points ?? 64)
    readonly property real valueMax: snap.max ?? 255.0
    readonly property bool mono: (snap.mode ?? "rgb") === "rgb"

    implicitWidth: 600
    implicitHeight: 240

    // local view window (D6-style zoom over the shared canvas; edit path and
    // Tk parity untouched) — domain is [viewStart, viewStart + 1/zoom]
    property real zoom: 1.0
    property real viewStart: 0.0
    readonly property real maxZoom: 8.0

    function fitView() { zoom = 1.0; viewStart = 0.0 }

    function curve(key) { return snap[key] ?? [] }

    onSnapChanged: canvas.requestPaint()
    onWidthChanged: canvas.requestPaint()
    onHeightChanged: canvas.requestPaint()
    onZoomChanged: canvas.requestPaint()
    onViewStartChanged: canvas.requestPaint()

    Rectangle {
        anchors.fill: parent
        radius: Theme.radiusSm
        color: "#11121c"
        border.width: 1
        border.color: Theme.border
    }

    Canvas {
        id: canvas
        anchors.fill: parent
        antialiasing: true
        renderStrategy: Canvas.Cooperative

        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var w = width, h = height
            var span = ed.valueMax
            if (span <= 0) span = 1

            // grid: 4 horizontal + 8 vertical hairlines
            ctx.strokeStyle = Qt.rgba(0.5, 0.53, 0.65, 0.14)
            ctx.lineWidth = 1
            for (var g = 1; g < 4; ++g) {
                var gy = h * g / 4
                ctx.beginPath()
                ctx.moveTo(0, gy); ctx.lineTo(w, gy); ctx.stroke()
            }
            for (var v2 = 1; v2 < 8; ++v2) {
                var gx = w * v2 / 8
                ctx.beginPath()
                ctx.moveTo(gx, 0); ctx.lineTo(gx, h); ctx.stroke()
            }

            // y-axis value labels (full 0..max range)
            ctx.fillStyle = Qt.rgba(0.5, 0.53, 0.65, 0.8)
            ctx.font = "10px " + Theme.monoFamily + ", " + Theme.monoFallback
            ctx.textAlign = "left"
            ctx.fillText(fmt(ed.valueMax), 4, 12)
            ctx.fillText(fmt(0), 4, h - 4)

            function fmt(val) {
                if (ed.kind === "gamma") return val.toFixed(0)
                return val.toFixed(3)
            }
            function drawCurve(arr, stroke) {
                if (!arr || arr.length < 2) return
                ctx.save()
                ctx.beginPath()
                ctx.rect(0, 0, w, h)
                ctx.clip()
                ctx.strokeStyle = stroke
                ctx.lineWidth = 2
                ctx.beginPath()
                for (var i = 0; i < arr.length; ++i) {
                    var t = i / (arr.length - 1)
                    var x = (t - ed.viewStart) * ed.zoom * w
                    var y = (1.0 - arr[i] / span) * h
                    if (x < -2 || x > w + 2) {
                        if (i !== 0 && i < arr.length - 1) continue
                    }
                    if (i === 0) ctx.moveTo(x, y)
                    else ctx.lineTo(x, y)
                }
                ctx.stroke()
                ctx.restore()
            }

            // ghost: diagonal identity (linear reference, gamma parity)
            ctx.strokeStyle = Qt.rgba(0.5, 0.53, 0.65, 0.22)
            ctx.lineWidth = 1
            ctx.setLineDash([4, 4])
            ctx.beginPath()
            ctx.moveTo(0, h)
            ctx.lineTo(w, 0)
            ctx.stroke()
            ctx.setLineDash([])

            if (ed.mono) {
                drawCurve(ed.curve("curveMono"), "#dce2ea")
            } else {
                drawCurve(ed.curve("curveR"), "#ff4040")
                drawCurve(ed.curve("curveG"), "#40ff40")
                drawCurve(ed.curve("curveB"), "#4090ff")
            }
        }
    }

    FieldLabel {
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 4
        anchors.horizontalCenter: parent.horizontalCenter
        visible: ed.zoom > 1.0
        text: "zoom " + ed.zoom.toFixed(1) + "x · dblclick to fit"
        opacity: 0.55
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton
        onDoubleClicked: ed.fitView()
    }
}
