// Monochrome SVG icon with runtime recoloring + states (roadmap 4.2 C4).
// Source SVGs are drawn in white; MultiEffect colorizes with
// colorizationColor, preserving anti-aliasing (QtQuick.Effects, V1).
import QtQuick
import QtQuick.Window
import QtQuick.Effects
import Spectr

Item {
    id: root

    property string name: "info"
    property int size: 24
    property color color: Theme.textMain
    // soft dark halo so white icons stay legible on bright artwork;
    // transparent/0 keeps the plain flat icon
    property color shadowColor: "transparent"
    property real shadowBlur: 0

    implicitWidth: size
    implicitHeight: size

    readonly property url iconSource: root.name !== ""
        ? Qt.resolvedUrl("../../icons/" + root.name + ".svg")
        : ""
    // rasterize the vector at physical-pixel resolution: pinning sourceSize
    // to logical px makes the SVG provider upscale a 1x bitmap on HiDPI
    // screens, which reads as blurred/bold strokes (esp. window controls)
    readonly property real dpr: root.Window.window
                                ? root.Window.window.devicePixelRatio : 1.0
    readonly property int rasterSize: Math.max(1, Math.round(root.size * dpr))

    Image {
        id: face
        anchors.fill: parent
        source: root.name ? root.iconSource : ""
        visible: root.name !== ""
        sourceSize.width: root.rasterSize
        sourceSize.height: root.rasterSize
        fillMode: Image.PreserveAspectFit
        antialiasing: true
        smooth: true
    }

    MultiEffect {
        visible: root.name !== ""
        anchors.fill: face
        source: face
        colorization: 1.0
        colorizationColor: root.color
        shadowEnabled: root.shadowBlur > 0.001
        shadowColor: root.shadowColor
        shadowBlur: root.shadowBlur
        shadowVerticalOffset: 0.12
        shadowHorizontalOffset: 0
        // grow the effect rect so the halo is not clipped by the icon box
        autoPaddingEnabled: root.shadowBlur > 0.001
    }
}
