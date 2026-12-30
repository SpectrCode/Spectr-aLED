// Browser-style TabBar with sliding 2px indicator (4.3 TabBar).
// Used for page tabs (Power/Settings) AND in-card mode switches — the
// active tab visually merges with the card body ("browser tabs", K9).
import QtQuick
import QtQuick.Controls.Basic
import Spectr

TabBar {
    id: root

    property var model: []
    // underline identity color (section accent when the card has one)
    property color indicatorColor: Theme.accent

    height: 34
    padding: 0

    background: Rectangle { color: "transparent"; implicitHeight: 34 }

    Repeater {
        model: root.model
        delegate: TabButton {
            id: tab

            text: typeof modelData === "object" && modelData !== null
                  && modelData.label !== undefined ? modelData.label : String(modelData)
            width: implicitContentWidth + Theme.space_l
            // The tab view centers delegates in its implicit-height content
            // region, which would lift the label above the bar center; match
            // the implicit height to the bar so the label sits at the bar's
            // vertical center and the underline stays at the bar bottom.
            implicitHeight: root.height
            height: root.height
            padding: 0

            contentItem: Text {
                text: tab.text
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                font.pixelSize: Theme.sizeBody
                font.family: Theme.fontFamily
                font.weight: tab.checked ? Font.DemiBold : Font.Normal
                color: tab.checked ? Theme.textMain : Theme.textDim
                Behavior on color { ColorAnimation { duration: Theme.durFast } }
            }

            background: Rectangle {
                color: tab.hovered && !tab.checked ? Theme.bgHover : "transparent"
                Rectangle {
                    anchors.bottom: parent.bottom
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: root.currentIndex === index ? tab.width - 12 : 0
                    height: 2
                    radius: 1
                    color: root.indicatorColor
                    Behavior on width { NumberAnimation { duration: Theme.durBase; easing.type: Easing.OutExpo } }
                }
            }
        }
    }
}
