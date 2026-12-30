// Staggered reveal wrapper (M2): fade + slide-in, per-index delay.
import QtQuick
import Spectr

Item {
    id: root

    property int revealIndex: 0
    property bool active: true
    default property alias content: slot.data

    opacity: 0.0

    Behavior on opacity {
        NumberAnimation { duration: Theme.durSlow; easing.type: Easing.OutCubic }
    }

    Translate {
        id: shift
        y: 12
        Behavior on y { NumberAnimation { duration: Theme.durSlow; easing.type: Easing.OutExpo } }
    }
    transform: shift

    onActiveChanged: if (active) root.startReveal()
    Component.onCompleted: if (active) root.startReveal()

    function startReveal() {
        if (typeof bridge !== "undefined" && bridge
            && bridge.getBool("shell.motion_reduced")) {
            // M6: reduced motion -> appear instantly
            opacity = 1.0
            shift.y = 0
            return
        }
        opacity = 0.0
        shift.y = 12
        timer.interval = Math.min(revealIndex, 10) * Theme.durStagger
        timer.restart()
    }

    Timer {
        id: timer
        onTriggered: {
            root.opacity = 1.0
            shift.y = 0
        }
    }

    Item {
        id: slot
        // NOTE: explicit size bindings, NOT anchors.fill — with anchors
        // the Qt6 positioners (Column/Row) nested into this slot stop
        // laying out their children (every card piles at y=0 and the
        // whole tab collapses into one stack).
        width: parent.width
        height: parent.height
    }
}
