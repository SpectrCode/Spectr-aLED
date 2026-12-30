// HSV color wheel (F4.1) — hue = angle (0 at top, clockwise), saturation =
// radius, center -> white; the texture itself is generated once in Python
// (ColorWheelHost, 512 px AA) and served via image://colorwheel, so HiDPI
// scaling works without per-pixel QML paint (roadmap F4.1 provider choice).
// Indicator follows the picked point; drag = continuous pick (wled_color_
// window._on_wheel_pick parity: same thresholds as the Tk window).
import QtQuick
import Spectr

Item {
    id: wheel

    property real hue: 0.0            // 0..360 (same convention as Tk)
    property real sat: 0.0            // 0..1
    signal picked(real hue, real sat)

    implicitWidth: 224
    implicitHeight: 224

    readonly property real cx: width / 2
    readonly property real cy: height / 2
    readonly property real r: Math.min(width, height) / 2 - 3

    function angleDeg(dx, dy) {
        var a = Math.atan2(dx, -dy) * 180 / Math.PI
        return (a + 360) % 360
    }

    function pick(x, y) {
        var dx = x - cx
        var dy = y - cy
        var d = Math.sqrt(dx * dx + dy * dy)
        var s = Math.max(0.0, Math.min(1.0, r > 0 ? d / r : 0))
        var h = angleDeg(dx, dy)
        if (Math.abs(h - hue) < 0.5 && Math.abs(s - sat) < 0.005)
            return
        hue = h
        sat = s
        picked(h, s)
    }

    Image {
        anchors.fill: parent
        smooth: true
        // static texture: generated once by ColorWheelHost in Python
        source: "image://colorwheel/wheel"
        fillMode: Image.PreserveAspectFit
    }

    // indicator (white ring, Tk parity)
    Rectangle {
        id: ind
        width: 11
        height: 11
        radius: 5.5
        color: "transparent"
        border.width: 2
        border.color: "#ffffff"
        x: wheel.cx + wheel.r * wheel.sat * Math.cos((wheel.hue - 90) * Math.PI / 180) - width / 2
        y: wheel.cy + wheel.r * wheel.sat * Math.sin((wheel.hue - 90) * Math.PI / 180) - height / 2
        Behavior on x { enabled: !msa.pressed; NumberAnimation { duration: Theme.durFast } }
        Behavior on y { enabled: !msa.pressed; NumberAnimation { duration: Theme.durFast } }
    }

    MouseArea {
        id: msa
        anchors.fill: parent
        cursorShape: Qt.CrossCursor
        onPressed: (mouse) => wheel.pick(mouse.x, mouse.y)
        onPositionChanged: (mouse) => {
            if (pressed) wheel.pick(mouse.x, mouse.y)
        }
    }
}
