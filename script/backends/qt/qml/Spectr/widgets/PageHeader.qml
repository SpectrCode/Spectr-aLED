// Page title block: landing-grade (D5 general pattern) — section accent
// icon + eyebrow caption + hero-ish title + leading rule + subtitle, and an
// optional trailing actions row. API-compatible with the D0-vintage
// title/subtitle usage; `pageId` resolves the per-section accent token.
// Header text wraps inside the page gutter - never wider than the page.
import QtQuick
import Spectr

Column {
    id: root

    property string title: ""
    property string subtitle: ""
    property string pageId: ""          // Theme.sectionAccent identity
    property string eyebrow: ""
    property string iconName: ""
    default property alias trailing: actionsRow.data
    property color accent: pageId !== ""
                           ? Theme.sectionAccent(pageId) : Theme.accent

    spacing: 4
    width: parent ? parent.width : implicitWidth

    Row {
        width: parent.width
        spacing: Theme.space_s

        AppIcon {
            visible: root.iconName !== ""
            name: root.iconName
            size: 26
            color: root.accent
            anchors.verticalCenter: parent.verticalCenter
        }

        Column {
            id: titleCol
            spacing: 2
            width: Math.min(implicitWidth,
                            root.width - actionsHost.width - root.spacing)
            Text {
                visible: root.eyebrow !== ""
                text: root.eyebrow.toUpperCase()
                color: root.accent
                font.pixelSize: Theme.sizeCaption
                font.family: Theme.fontFamily
                font.letterSpacing: 1.6
                font.weight: Font.DemiBold
            }
            Text {
                id: titleText
                width: titleCol.width
                text: root.title
                color: Theme.textMain
                font.pixelSize: Theme.sizeH1
                font.family: Theme.fontFamily
                font.weight: Font.DemiBold
                wrapMode: Text.WordWrap
                elide: Text.ElideRight
            }
        }

        // trailing actions (right aligned) when the page supplies them
        Item {
            id: actionsHost
            width: actionsRow.children.length > 0
                   ? actionsRow.implicitWidth : 0
            height: titleText.height
            Row {
                id: actionsRow
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.space_s
            }
        }
    }

    // accent rule: 32px accent segment + border hairline
    Item {
        width: root.width
        height: 2
        Rectangle {
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            width: 32
            height: 2
            radius: 1
            color: root.accent
        }
        Rectangle {
            anchors.left: parent.left
            anchors.leftMargin: 40
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            height: 1
            color: Theme.border
        }
    }

    Text {
        visible: root.subtitle !== ""
        width: root.width
        text: root.subtitle
        color: Theme.textDim
        font.pixelSize: Theme.sizeBody - 1
        font.family: Theme.fontFamily
        wrapMode: Text.WordWrap
        elide: Text.ElideRight
    }
}
