// Ripple press effect (landing-grade micro-interaction, roadmap 4.2 Motion).
// D6.2 v2: spring-expanding drop (damped, no visible overshoot past the
// bounds) + skipped entirely under shell.motion_reduced (M6 accessibility).
import QtQuick
import Spectr

Rectangle {
    id: root

    property bool pressed: false
    property color rippleColor: Theme.textMain
    clip: true
    color: "transparent"

    readonly property bool reduced:
        typeof bridge !== "undefined" && bridge
        && bridge.getBool("shell.motion_reduced")

    onPressedChanged: if (pressed) root.spawn()

    function spawn() {
        if (root.reduced) return       // reduced motion: no ripple at all
        grow.restart()
    }

    Rectangle {
        id: drop
        anchors.centerIn: parent
        width: 0; height: 0
        radius: width / 2
        color: root.rippleColor
        opacity: grow.running ? 0.16 : 0
    }

    ParallelAnimation {
        id: grow
        SpringAnimation {
            target: drop; property: "width"; to: root.width * 1.6
            spring: 2.2; damping: 0.85; epsilon: 1.0
            duration: Theme.durSlow + 100
        }
        SpringAnimation {
            target: drop; property: "height"; to: root.width * 1.6
            spring: 2.2; damping: 0.85; epsilon: 1.0
            duration: Theme.durSlow + 100
        }
        NumberAnimation {
            target: drop; property: "opacity"
            from: 0.16; to: 0.0
            duration: Theme.durSlow + 100
            easing.type: Easing.OutQuad
        }
        onFinished: { drop.width = 0; drop.height = 0 }
    }
}
