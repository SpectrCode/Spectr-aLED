// Animated number (FPS / nits / W): tweens to every new value, tabular mono.
import QtQuick
import Spectr

Text {
    id: root

    property real value: 0
    property int decimals: 0

    font.pixelSize: Theme.sizeBody
    font.family: Theme.monoFamily
    color: Theme.textMain

    text: displayed.toFixed(decimals)

    // NumberAnimation cannot tween on "text" directly: animate a proxy.
    property real displayed: value
    Behavior on displayed {
        NumberAnimation {
            duration: (typeof bridge !== "undefined" && bridge
                       && bridge.getBool("shell.motion_reduced")) ? 1 : Theme.durSlow
            easing.type: Easing.OutCubic
        }
    }


}
