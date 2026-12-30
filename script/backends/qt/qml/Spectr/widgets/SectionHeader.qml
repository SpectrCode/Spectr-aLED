// D4.3 landing-style section block: accent icon + eyebrow caption + title +
// subtitle, leading rule. The typographic "kit" every page section uses.
// `pageId` pulls the per-section accent from Theme.sectionAccent (D0.1).
import QtQuick
import Spectr

Row {
    id: root

    property string pageId: ""
    property string title: ""
    property string subtitle: ""
    property string eyebrow: ""
    property string iconName: ""
    property color accent: pageId !== ""
                           ? Theme.sectionAccent(pageId) : Theme.accent
    property real titleSize: Theme.sizeH2

    spacing: Theme.space_s
    width: parent ? parent.width : implicitWidth

    AppIcon {
        visible: root.iconName !== ""
        name: root.iconName
        size: 22
        color: root.accent
        anchors.verticalCenter: parent.verticalCenter
    }

    Column {
        spacing: 2
        width: parent.width - root.spacing
        Text {
            visible: root.eyebrow !== ""
            text: root.eyebrow.toUpperCase()
            color: root.accent
            font.pixelSize: Theme.sizeCaption
            font.family: Theme.fontFamily
            font.letterSpacing: 1.6
            font.weight: Font.DemiBold
        }
        Row {
            spacing: Theme.space_s
            Text {
                id: titleText
                text: root.title
                color: Theme.textMain
                font.pixelSize: root.titleSize
                font.family: Theme.fontFamily
                font.weight: Font.DemiBold
                anchors.verticalCenter: parent.verticalCenter
            }
            // leading rule fills the remaining width (landing sections)
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: Math.max(0, root.width - 2 * Theme.space_m - 22
                                - Theme.space_s
                                - titleText.implicitWidth - spacing)
                height: 1
                color: Theme.border
                visible: width > 24
            }
        }
        Text {
            visible: root.subtitle !== ""
            text: root.subtitle
            color: Theme.textDim
            font.pixelSize: Theme.sizeBody - 1
            font.family: Theme.fontFamily
            wrapMode: Text.WordWrap
            width: parent.width
        }
    }
}
