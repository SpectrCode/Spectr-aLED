// D2.1 landing backdrop: three slow-drifting color blobs over the flat bg.
// Canvas radial gradients painted once per resize (the drift only moves the
// item, never repaints) - no custom shader, works on software RHI and in
// offscreen CI. Drift stops under motion_reduced / software renderer.
// Kill switch: Settings > Backdrop -> shell.backdrop (Shell gates the layer).
import QtQuick
import Spectr

Item {
    id: mesh

    // scheme blobs [near-accent, teal, violet] from Theme token backdrop.*
    property var blobColors: Theme.mesh()
    // motion defaults ON when no bridge is present (showcase probe)
    property bool motion:
        typeof bridge !== "undefined" && bridge
        ? !bridge.getBool("shell.motion_reduced")
        : true
    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software

    // soft edges => no clip so blobs bleed past the window edges

    Repeater {
        model: [
            { ax: 0.22, ay: 0.18, r: 0.65, dx: 6.5, dy: 3.0, dur: 64 },
            { ax: 0.78, ay: 0.30, r: 0.55, dx: -5.0, dy: 4.0, dur: 78 },
            { ax: 0.50, ay: 0.82, r: 0.70, dx: 4.0, dy: -3.5, dur: 86 }
        ]

        delegate: Canvas {
            id: blob
            required property var modelData
            required property int index

            readonly property real span: Math.max(mesh.width, mesh.height)
            width: span * modelData.r
            height: width
            x: mesh.width * modelData.ax - width / 2
            y: mesh.height * modelData.ay - height / 2

            onPaint: {
                var ctx = getContext("2d")
                ctx.reset()
                if (!mesh.blobColors || mesh.blobColors.length <= index)
                    return
                var c = mesh.blobColors[index]
                var g = ctx.createRadialGradient(
                    width / 2, height / 2, 0, width / 2, height / 2, width / 2)
                g.addColorStop(0.0, hexA(c, 0.55))
                g.addColorStop(0.55, hexA(c, 0.18))
                g.addColorStop(1.0, hexA(c, 0.0))
                ctx.fillStyle = g
                ctx.fillRect(0, 0, width, height)

                function hexA(colHex, a) {
                    var h = String(colHex).replace("#", "")
                    if (h.length >= 6) {
                        return Qt.rgba(parseInt(h.substring(0, 2), 16) / 255,
                                       parseInt(h.substring(2, 4), 16) / 255,
                                       parseInt(h.substring(4, 6), 16) / 255, a)
                    }
                    return Qt.rgba(0, 0, 0, 0)
                }
            }
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()

            Connections {
                target: mesh
                function onBlobColorsChanged() { blob.requestPaint() }
            }

            // loop: center -> anchor+offset -> back (~60-90 s per axis)
            SequentialAnimation {
                running: mesh.motion && !mesh.software && mesh.visible
                loops: Animation.Infinite
                NumberAnimation {
                    target: blob; property: "x"
                    to: mesh.width * (blob.modelData.ax
                                      + blob.modelData.dx / 100.0) - blob.width / 2
                    duration: blob.modelData.dur * 500
                    easing.type: Easing.InOutSine
                }
                NumberAnimation {
                    target: blob; property: "x"
                    to: mesh.width * blob.modelData.ax - blob.width / 2
                    duration: blob.modelData.dur * 500
                    easing.type: Easing.InOutSine
                }
            }
            SequentialAnimation {
                running: mesh.motion && !mesh.software && mesh.visible
                loops: Animation.Infinite
                NumberAnimation {
                    target: blob; property: "y"
                    to: mesh.height * (blob.modelData.ay
                                       + blob.modelData.dy / 100.0) - blob.height / 2
                    duration: blob.modelData.dur * 660
                    easing.type: Easing.InOutSine
                }
                NumberAnimation {
                    target: blob; property: "y"
                    to: mesh.height * blob.modelData.ay - blob.height / 2
                    duration: blob.modelData.dur * 660
                    easing.type: Easing.InOutSine
                }
            }
        }
    }
}
