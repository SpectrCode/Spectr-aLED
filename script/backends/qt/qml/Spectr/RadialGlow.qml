// D2.6/D7.4 "glow" backdrop variant: one large accent halo at the top
// center + two dim corner washes, painted once per resize on a Canvas
// (software-RHI and offscreen-CI safe, same technique as BackdropMesh).
// A slow opacity "breath" replaces the mesh drift; it stops under
// motion_reduced. Gated by shell.backdrop + shell.backdrop_mode == "glow".
import QtQuick
import Spectr

Item {
    id: glowLayer

    property var glowColors: Theme.mesh()
    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software
    property bool motion:
        typeof bridge !== "undefined" && bridge
        ? !bridge.getBool("shell.motion_reduced")
        : true

    Canvas {
        id: canvas
        anchors.fill: parent

        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var cs = glowLayer.glowColors || []
            paintRadial(ctx, width * 0.5, -height * 0.25,
                        Math.max(width, height) * 0.85,
                        cs.length > 0 ? cs[0] : Theme.accent, 0.50)
            paintRadial(ctx, -width * 0.10, height * 0.75,
                        width * 0.55, cs.length > 1 ? cs[1] : "#7dcfff", 0.22)
            paintRadial(ctx, width * 1.10, height * 0.85,
                        width * 0.55, cs.length > 2 ? cs[2] : "#bb9af7", 0.22)

            function paintRadial(ctx, cx, cy, r, col, aTop) {
                var h = String(col).replace("#", "")
                if (h.length < 6)
                    return
                var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, r)
                g.addColorStop(0.0, Qt.rgba(
                    parseInt(h.substring(0, 2), 16) / 255,
                    parseInt(h.substring(2, 4), 16) / 255,
                    parseInt(h.substring(4, 6), 16) / 255, aTop))
                g.addColorStop(1.0, Qt.rgba(0, 0, 0, 0))
                ctx.fillStyle = g
                ctx.fillRect(cx - r, cy - r, r * 2, r * 2)
            }
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()

        Connections {
            target: glowLayer
            function onGlowColorsChanged() { canvas.requestPaint() }
        }
    }

    // slow breath instead of drift (opacity-only, cheap on any backend)
    opacity: 1.0
    SequentialAnimation on opacity {
        running: glowLayer.motion && glowLayer.visible
        loops: Animation.Infinite
        NumberAnimation { to: 0.82; duration: 9000; easing.type: Easing.InOutSine }
        NumberAnimation { to: 1.0; duration: 9000; easing.type: Easing.InOutSine }
    }
}
