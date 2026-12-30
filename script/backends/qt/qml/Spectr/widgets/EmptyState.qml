// Empty-state block (D1.2): vector illustration from icons/illus/*.svg +
// title + hint + optional action button. Zero raster, theme-safe strokes.
import QtQuick
import Spectr

Column {
    id: root

    property string illus: "empty"        // empty | scan | no-signal | heat
    property string title: bridge.L["Nothing here yet"]
    property string hint: ""
    property string actionText: ""
    signal actionTriggered()

    readonly property real illusW: Math.min(160, Math.max(220, width) * 0.6)
    width: Math.max(220, implicitChildrenWidth)
    spacing: Theme.space_s

    readonly property int implicitChildrenWidth: {
        var w = titleText.implicitWidth
        if (hint !== "") w = Math.max(w, hintText.implicitWidth)
        if (actionText !== "") w = Math.max(w, actionBtn.implicitWidth)
        return w
    }

    Item {
        id: illusHost
        width: root.illusW
        height: root.illusW * 0.66
        anchors.horizontalCenter: parent.horizontalCenter

        readonly property url illusSource:
            Qt.resolvedUrl("../../icons/illus/" + root.illus + ".svg")

        Image {
            anchors.centerIn: parent
            width: Math.min(parent.width, 150)
            fillMode: Image.PreserveAspectFit
            source: illusHost.illusSource
            sourceSize.width: Math.round(width * 2)
            smooth: true
        }

        opacity: 0.85
    }

    Text {
        id: titleText
        anchors.horizontalCenter: parent.horizontalCenter
        text: root.title
        color: Theme.textMain
        font.pixelSize: Theme.sizeH2
        font.family: Theme.fontFamily
        font.weight: Font.DemiBold
    }

    Text {
        id: hintText
        visible: root.hint !== ""
        anchors.horizontalCenter: parent.horizontalCenter
        text: root.hint
        color: Theme.textDim
        font.pixelSize: Theme.sizeCaption
        font.family: Theme.fontFamily
        wrapMode: Text.WordWrap
        width: Math.min(root.width, implicitWidth)
        horizontalAlignment: Text.AlignHCenter
    }

    AppButton {
        id: actionBtn
        visible: root.actionText !== ""
        anchors.horizontalCenter: parent.horizontalCenter
        text: root.actionText
        variant: "primary"
        onClicked: root.actionTriggered()
    }
}
