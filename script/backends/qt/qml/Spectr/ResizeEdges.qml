// D3.1: invisible resize borders for a frameless Window. Every edge zone
// triggers the native resize interaction (Window.startSystemResize) from the
// MouseArea press - OS snap/Aero behaviour preserved, no event filter.
// Place as a direct child of the Window; the 8 zones hug its inside edge
// corners and never cover the chrome buttons (they sit inside, top row).
// Hover affordance (Windows-like feedback): the resize cursor appears on
// the edge, an accent mark lights up along the hovered edge/corner, and the
// classic grip dots fade in at the bottom-right corner.
import QtQuick
import QtQuick.Window
import Spectr

Item {
    id: root

    // the zones anchor to this item, so it MUST cover the whole window;
    // without a fill the root would stay 0x0 and no edge would be hoverable
    anchors.fill: parent

    readonly property var targetWindow: Window.window
    property int edgeSize: 6
    property color hoverColor: Theme.accent
    // maximize kills resizability - the zones then just see nothing happen
    readonly property bool resizable: targetWindow !== null
                                      && targetWindow.visibility !== Window.Maximized

    function begin(edge, mouse) {
        if (!resizable) return
        if (targetWindow.startSystemResize(edge))
            mouse.accepted = true
    }

    MouseArea { id: leftZone
        anchors.left: parent.left; anchors.top: parent.top
        anchors.bottom: parent.bottom; width: root.edgeSize
        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        cursorShape: root.resizable ? Qt.SizeHorCursor : Qt.ArrowCursor
        onPressed: (mouse) => root.begin(Qt.LeftEdge, mouse)
        Rectangle {
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            width: 3; height: Math.max(40, Math.min(96, parent.height * 0.30))
            radius: 2
            color: root.hoverColor
            opacity: parent.containsMouse && root.resizable ? 0.9 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
        }
    }
    MouseArea { id: topZone
        anchors.left: parent.left; anchors.top: parent.top
        anchors.leftMargin: root.edgeSize; anchors.right: parent.right
        anchors.rightMargin: root.edgeSize; height: root.edgeSize
        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        cursorShape: root.resizable ? Qt.SizeVerCursor : Qt.ArrowCursor
        onPressed: (mouse) => root.begin(Qt.TopEdge, mouse)
        Rectangle {
            anchors.top: parent.top
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.max(40, Math.min(96, parent.width * 0.25))
            height: 3
            radius: 2
            color: root.hoverColor
            opacity: parent.containsMouse && root.resizable ? 0.9 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
        }
    }
    MouseArea { id: rightZone
        anchors.right: parent.right; anchors.top: parent.top
        anchors.bottom: parent.bottom; width: root.edgeSize
        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        cursorShape: root.resizable ? Qt.SizeHorCursor : Qt.ArrowCursor
        onPressed: (mouse) => root.begin(Qt.RightEdge, mouse)
        Rectangle {
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: 3; height: Math.max(40, Math.min(96, parent.height * 0.30))
            radius: 2
            color: root.hoverColor
            opacity: parent.containsMouse && root.resizable ? 0.9 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
        }
    }
    MouseArea { id: bottomZone
        anchors.left: parent.left; anchors.bottom: parent.bottom
        anchors.right: parent.right; anchors.rightMargin: root.edgeSize
        anchors.leftMargin: root.edgeSize; height: root.edgeSize
        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        cursorShape: root.resizable ? Qt.SizeVerCursor : Qt.ArrowCursor
        onPressed: (mouse) => root.begin(Qt.BottomEdge, mouse)
        Rectangle {
            anchors.bottom: parent.bottom
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.max(40, Math.min(96, parent.width * 0.25))
            height: 3
            radius: 2
            color: root.hoverColor
            opacity: parent.containsMouse && root.resizable ? 0.9 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
        }
    }

    // corners (after the straight edges: corner cursor wins in the squares)
    MouseArea { id: tlZone
        anchors.left: parent.left; anchors.top: parent.top
        width: root.edgeSize + 3; height: root.edgeSize + 3
        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        cursorShape: root.resizable ? Qt.SizeFDiagCursor : Qt.ArrowCursor
        onPressed: (mouse) => root.begin(Qt.LeftEdge | Qt.TopEdge, mouse)
        Rectangle {
            anchors.left: parent.left; anchors.top: parent.top
            width: 7; height: 7; radius: 2
            color: root.hoverColor
            opacity: parent.containsMouse && root.resizable ? 0.9 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
        }
    }
    MouseArea { id: trZone
        anchors.right: parent.right; anchors.top: parent.top
        width: root.edgeSize + 3; height: root.edgeSize + 3
        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        cursorShape: root.resizable ? Qt.SizeBDiagCursor : Qt.ArrowCursor
        onPressed: (mouse) => root.begin(Qt.RightEdge | Qt.TopEdge, mouse)
        Rectangle {
            anchors.right: parent.right; anchors.top: parent.top
            width: 7; height: 7; radius: 2
            color: root.hoverColor
            opacity: parent.containsMouse && root.resizable ? 0.9 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
        }
    }
    MouseArea { id: blZone
        anchors.left: parent.left; anchors.bottom: parent.bottom
        width: root.edgeSize + 3; height: root.edgeSize + 3
        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        cursorShape: root.resizable ? Qt.SizeBDiagCursor : Qt.ArrowCursor
        onPressed: (mouse) => root.begin(Qt.LeftEdge | Qt.BottomEdge, mouse)
        Rectangle {
            anchors.left: parent.left; anchors.bottom: parent.bottom
            width: 7; height: 7; radius: 2
            color: root.hoverColor
            opacity: parent.containsMouse && root.resizable ? 0.9 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
        }
    }
    MouseArea { id: brZone
        anchors.right: parent.right; anchors.bottom: parent.bottom
        width: root.edgeSize + 3; height: root.edgeSize + 3
        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        cursorShape: root.resizable ? Qt.SizeFDiagCursor : Qt.ArrowCursor
        onPressed: (mouse) => root.begin(Qt.RightEdge | Qt.BottomEdge, mouse)
        // classic bottom-right grip: diagonal dot triangle (3 / 2 / 1)
        Item {
            anchors.right: parent.right; anchors.bottom: parent.bottom
            anchors.rightMargin: 1; anchors.bottomMargin: 1
            width: 13; height: 13
            opacity: parent.containsMouse && root.resizable ? 0.9 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
            Repeater {
                model: 9
                Rectangle {
                    required property int index
                    width: 3; height: 3; radius: 1.5
                    color: Theme.textMain
                    x: (index % 3) * 5
                    y: Math.floor(index / 3) * 5
                    visible: (index % 3) >= Math.floor(index / 3)
                }
            }
        }
    }
}
