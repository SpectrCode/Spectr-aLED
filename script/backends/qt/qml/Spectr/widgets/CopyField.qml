// Monospace address/string row with a copy icon (roadmap 4.3 CopyField, SP2).
import QtQuick
import Spectr

Rectangle {
    id: root

    property string text: ""
    property alias icon: iconImpl
    signal copied()

    radius: Theme.radiusSm
    color: Theme.bg
    border.width: 1
    border.color: Theme.border
    implicitHeight: 34
    // natural width: full text + copy button + row margins (so layouts can
    // size the field to its content instead of stretching it)
    implicitWidth: textImpl.implicitWidth + copyBtn.width + 30

    Row {
        anchors.fill: parent
        anchors.leftMargin: Theme.space_s
        anchors.rightMargin: 2
        spacing: Theme.space_xs

        Text {
            id: textImpl
            width: parent.width - copyBtn.width - 14
            anchors.verticalCenter: parent.verticalCenter
            text: root.text
            color: Theme.textDim
            font.family: Theme.monoFamily
            font.pixelSize: Theme.sizeBody
            elide: Text.ElideMiddle
            verticalAlignment: Text.AlignVCenter
        }

        AppIconButton {
            id: copyBtn
            iconName: "copy"
            boxSize: 28
            anchors.verticalCenter: parent.verticalCenter
            onClicked: {
                root.copied()
                shake.restart()
            }
        }
    }

    Image {
        id: iconImpl
        visible: false
        sourceSize.width: 16; sourceSize.height: 16
    }

    SequentialAnimation {
        id: shake
        running: false
        NumberAnimation {
            target: shift; property: "x"; to: -4
            duration: Theme.durFast; easing.type: Easing.OutQuad
        }
        NumberAnimation {
            target: shift; property: "x"; to: 4
            duration: Theme.durFast; easing.type: Easing.OutQuad
        }
        NumberAnimation {
            target: shift; property: "x"; to: 0
            duration: Theme.durFast; easing.type: Easing.OutQuad
        }
    }

    Translate { id: shift }
}
