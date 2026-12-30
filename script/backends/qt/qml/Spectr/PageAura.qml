// D9 themed shader aura (ROADMAP_VISUAL.md). One GPU fragment shader behind
// the active page: qml/shaders/aura_<variant>.qsb picked per pageId through
// Theme.auraFor() (variant + params + secondary tint, the single token
// source). Every page shares the Info drift wash now (same shader + tints
// across the app; per-page hue identity lives in the header accents); the
// per-page variant mechanism stays intact so presets can restore it.
//
// Fallback chain (same policy as BackdropMesh R): software RHI / offscreen
// CI gets a Canvas twin (two accent-tinted washes placed at the variant
// motif anchors, painted once per resize) - zero custom-shader risk when
// no RHI shader support is present. motion_reduced freezes uTime at a
// static offset; the canvas twin swaps the shader motion for a slow opacity
// breath. Kill switch: Settings > "Page shader auras" (shell.page_shaders,
// gated in Shell.qml; getBool false = classic look, test-safe by default).
import QtQuick
import Spectr

Item {
    id: aura

    objectName: "pageAura"

    property string pageId: "capture"
    // motion defaults ON when no bridge is present (showcase probe)
    property bool motion:
        typeof bridge !== "undefined" && bridge
        ? !bridge.getBool("shell.motion_reduced")
        : true
    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software

    // ---- token-driven spec (Theme.auraFor is override-aware, D7 layer) ----
    readonly property var spec: Theme.auraFor(pageId)
    readonly property string variant: spec.v ?? "lattice"
    // c1: aura-only primary hue when the token defines one (keeps pages on
    // visibly distinct hues); otherwise the section identity accent.
    readonly property color color1:
        spec.c1d !== undefined
        ? (Theme.current === Theme.schemeLight ? spec.c1l : spec.c1d)
        : Theme.sectionAccent(pageId)
    readonly property color color2:
        Theme.current === Theme.schemeLight ? (spec.c2l ?? Theme.secondary)
                                            : (spec.c2d ?? Theme.secondary)
    readonly property real p0: (spec.p && spec.p.length > 0) ? spec.p[0] : 1.0
    readonly property real p1: (spec.p && spec.p.length > 1) ? spec.p[1] : 1.0
    readonly property real p2: (spec.p && spec.p.length > 2) ? spec.p[2] : 1.0
    readonly property real p3: (spec.p && spec.p.length > 3) ? spec.p[3] : 0.0

    // shader clock in seconds; wraps at 10 min (drift-only phases, the jump
    // is invisible). motion_reduced keeps the static binding value instead.
    property real t: 137.0
    NumberAnimation on t {
        from: 0.0
        to: 600.0
        duration: 600000
        loops: Animation.Infinite
        running: aura.visible && aura.motion && !aura.software
    }

    // ---- GPU path: themed fragment shader (D3D11 / OpenGL RHI) ----
    Loader {
        id: gpuLoader
        anchors.fill: parent
        active: aura.visible && !aura.software
        sourceComponent: Component {
            ShaderEffect {
                anchors.fill: parent
                fragmentShader:
                    Qt.resolvedUrl("../shaders/aura_" + aura.variant + ".qsb")
                property real uTime: aura.t
                property vector2d uResolution: Qt.vector2d(aura.width, aura.height)
                property vector4d uColor1:
                    Qt.vector4d(aura.color1.r, aura.color1.g, aura.color1.b, 1.0)
                property vector4d uColor2:
                    Qt.vector4d(aura.color2.r, aura.color2.g, aura.color2.b, 1.0)
                property vector4d uParams:
                    Qt.vector4d(aura.p0, aura.p1, aura.p2, aura.p3)
            }
        }
    }

    // ---- software/CI fallback: Canvas twin at the variant's motif anchors ----
    function motifFor(v) {
        switch (v) {
        case "scan":    return [0.50, 0.24, 0.50, 0.72]
        case "wave":    return [0.28, 0.40, 0.72, 0.62]
        case "bloom":   return [0.62, 0.32, 0.20, 0.78]
        case "curve":   return [0.30, 0.68, 0.70, 0.30]
        case "pq":      return [0.64, 0.58, 0.26, 0.28]
        case "gauge":   return [0.82, 0.26, 0.28, 0.74]
        case "grid":    return [0.50, 0.78, 0.50, 0.24]
        case "chase":   return [0.45, 0.50, 0.80, 0.34]
        case "ember":   return [0.50, 0.86, 0.32, 0.56]
        case "drift":   return [0.14, 0.16, 0.86, 0.84]
        default:        return [0.34, 0.44, 0.76, 0.70]   // lattice
        }
    }
    readonly property var motif: motifFor(aura.variant)

    Canvas {
        id: fallback
        anchors.fill: parent
        visible: aura.software

        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var m = aura.motif
            var span = Math.max(width, height)
            wash(ctx, width * m[0], height * m[1], span * 0.70,
                 aura.color1, 0.46 * aura.p0)
            wash(ctx, width * m[2], height * m[3], span * 0.55,
                 aura.color2, 0.34 * aura.p0)

            function wash(ctx, cx, cy, r, col, a) {
                var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, r)
                g.addColorStop(0.0, Qt.rgba(col.r, col.g, col.b, a))
                g.addColorStop(1.0, Qt.rgba(col.r, col.g, col.b, 0))
                ctx.fillStyle = g
                ctx.fillRect(cx - r, cy - r, r * 2, r * 2)
            }
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()

        Connections {
            target: aura
            function onPageIdChanged() { fallback.requestPaint() }
            function onVariantChanged() { fallback.requestPaint() }
            function onColor1Changed() { fallback.requestPaint() }
            function onColor2Changed() { fallback.requestPaint() }
        }
    }

    // software-only "breath" replaces the shader time animation (cheap
    // opacity, no repaint; RadialGlow idiom) - motion_reduced-safe
    SequentialAnimation on opacity {
        running: aura.visible && aura.software && aura.motion
        loops: Animation.Infinite
        NumberAnimation { to: 0.82; duration: 9000; easing.type: Easing.InOutSine }
        NumberAnimation { to: 1.0; duration: 9000; easing.type: Easing.InOutSine }
    }
}
