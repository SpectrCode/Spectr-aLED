// Segmented control with a sliding indicator (4.2 Segmented control).
import QtQuick
import QtQuick.Controls.Basic
import Spectr

Control {
    id: root

    property var model: []
    property int currentIndex: 0
    signal selected(int index)

    implicitHeight: 32
    padding: 3

    background: Rectangle {
        radius: Theme.radiusPill
        color: Theme.bgHover
    }

    readonly property int segmentCount: model ? model.length : 0
    readonly property real segmentWidth: segmentCount > 0
                                         ? (width - padding * 2) / segmentCount : 0

    Rectangle {
        id: pill
        width: root.segmentWidth
        height: root.height - root.padding * 2
        x: root.padding + root.currentIndex * root.segmentWidth
        anchors.verticalCenter: parent.verticalCenter
        radius: Theme.radiusPill
        color: Theme.accent
        Behavior on x { NumberAnimation { duration: Theme.durBase; easing.type: Easing.OutExpo } }
    }

    Row {
        x: root.padding
        width: parent.width - root.padding * 2
        height: parent.height - root.padding * 2
        Repeater {
            model: root.model
            delegate: ItemButton {
                width: root.segmentWidth
                height: parent.height
                textData: root.labelText(modelData)
                isActive: root.currentIndex === index
                onClicked: {
                    root.currentIndex = index
                    root.selected(index)
                }
            }
        }
    }

    function labelText(data) {
        return typeof data === "object" && data !== null && data.label !== undefined
               ? data.label : String(data)
    }

    component ItemButton: AbstractButton {
        id: cell
        property string textData: ""
        property bool isActive: false
        hoverEnabled: true

        contentItem: Text {
            text: cell.textData
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            font.pixelSize: Theme.sizeBody
            font.family: Theme.fontFamily
            font.weight: cell.isActive ? Font.DemiBold : Font.Normal
            color: cell.isActive ? Theme.bg : Theme.textDim
            Behavior on color { ColorAnimation { duration: Theme.durFast } }
        }

        background: Rectangle { color: "transparent"; radius: Theme.radiusPill }
        Ripple { anchors.fill: parent; pressed: cell.pressed }
    }
}
