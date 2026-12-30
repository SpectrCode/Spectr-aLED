// Styled ComboBox for the fixed option lists (fps / aspect / ambi / LUT size).
// The option lists are a contract (roadmap 1.2): values pass through verbatim.
// D4.7 landing edition: glass popup (D2.3), chevron-down indicator (D1.1),
// checkmark column on the selected row, a11y focus ring on the field.
import QtQuick
import QtQuick.Controls.Basic
import Spectr

ComboBox {
    id: root

    implicitHeight: 30
    padding: Theme.space_s

    function modelText(index) {
        return String(model[index] ?? "")
    }

    contentItem: Text {
        leftPadding: Theme.space_s
        text: root.displayText
        color: Theme.textMain
        font.pixelSize: Theme.sizeBody
        font.family: Theme.fontFamily
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    indicator: AppIcon {
        x: root.width - width - Theme.space_s
        y: (root.height - height) / 2
        name: "chevron-down"
        size: 14
        color: root.popup.visible ? Theme.accent : Theme.textDim
        rotation: root.popup.visible ? 180 : 0
        Behavior on rotation { NumberAnimation { duration: Theme.durFast } }
    }

    background: Rectangle {
        radius: Theme.radiusSm
        color: root.hovered ? Theme.bgHover : Theme.bg
        border.width: 1
        border.color: root.activeFocus ? Theme.focusColor : Theme.border
        Behavior on border.color { ColorAnimation { duration: Theme.durFast } }
    }

    delegate: ItemDelegate {
        width: root.width
        height: 28
        leftPadding: Theme.space_s + 18          // checkmark column
        contentItem: Text {
            text: modelData
            color: highlighted ? Theme.bg : Theme.textMain
            font.pixelSize: Theme.sizeBody
            font.family: Theme.fontFamily
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            color: highlighted ? Theme.accent : "transparent"
            radius: Theme.radiusSm
        }
        highlighted: root.highlightedIndex === index

        // selected marker
        AppIcon {
            visible: root.currentIndex === index
            x: 3
            anchors.verticalCenter: parent.verticalCenter
            name: "check"
            size: 12
            color: highlighted ? Theme.bg : Theme.accent
        }
    }

    popup: Popup {
        y: root.height + 2
        width: root.width
        implicitHeight: contentItem.implicitHeight + 2 * Theme.space_xs
        padding: Theme.space_xs

        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: root.popup.visible ? root.delegateModel : null
            currentIndex: root.highlightedIndex
            ScrollBar.vertical: AppScrollBar {}
        }

        background: GlassLayer {
            radius: Theme.radiusMd
            alpha: 0.97
            hairline: false
        }

        enter: Transition {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.durFast }
            NumberAnimation { property: "y"; from: root.height - 4; to: root.height + 2; duration: Theme.durFast; easing.type: Easing.OutCubic }
        }
        exit: Transition {
            NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Theme.durFast }
        }
    }
}
