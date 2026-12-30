// Color swatch tile with hex caption (4.3). Public color: `swatch`
// (the root color stays transparent - Rectangle already owns `color`).
import QtQuick
import Spectr

Rectangle {
    id: root

    property color swatch: "#000000"
    property bool showHex: true

    implicitWidth: 44
    implicitHeight: showHex ? 60 : 44
    radius: Theme.radiusSm
    color: "transparent"
    border.width: 1
    border.color: Theme.border

    Rectangle {
        anchors { left: parent.left; top: parent.top; margins: 4 }
        width: parent.width - 8
        height: parent.showHex ? parent.height - 8 - 16 : parent.height - 8
        radius: Math.max(0, Theme.radiusSm - 2)
        color: root.swatch
        border.width: 1
        border.color: Theme.bg
        Behavior on color { ColorAnimation { duration: Theme.durBase } }
    }

    Text {
        anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter; bottomMargin: 3 }
        text: root.swatch.toString().toUpperCase()
        visible: root.showHex
        color: Theme.textDim
        font.pixelSize: Theme.sizeBody - 2
        font.family: Theme.monoFamily
    }
}
