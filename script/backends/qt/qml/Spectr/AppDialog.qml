// D3.3 dialog shell: glass card + tone icon + title/body slots + OK/Cancel
// actions, extractable replacement for the inline confirmSave dialog.
// Enter animation: scale 0.96 -> 1 fade (skipped under motion_reduced).
// Usage: AppDialog { open(); onAccepted: ... }
import QtQuick
import QtQuick.Controls.Basic
import Spectr

Dialog {
    id: dlg

    readonly property bool reduced:
        typeof bridge !== "undefined" && bridge
        && bridge.getBool("shell.motion_reduced")

    property string tone: "warning"      // warning | error | success | neutral
    property string iconName: ""         // set explicitly or tone-derived
    property string bodyText: ""
    default property alias bodyContent: bodySlot.data

    modal: true
    anchors.centerIn: parent
    standardButtons: Dialog.Ok | Dialog.Cancel

    readonly property color toneColor:
        tone === "error" ? Theme.error : tone === "success" ? Theme.success
        : tone === "warning" ? Theme.warning : Theme.accent
    readonly property string autoIcon:
        iconName !== "" ? iconName
        : tone === "error" ? "x-circle"
        : tone === "success" ? "check-circle"
        : tone === "warning" ? "warning-triangle" : "info"

    background: GlassLayer {
        radius: Theme.radiusLg
        alpha: 0.96
    }

    // tone icon + title + body, centered like a landing modal
    header: Row {
        spacing: Theme.space_s
        leftPadding: Theme.space_l
        rightPadding: Theme.space_l
        topPadding: Theme.space_l
        bottomPadding: 0

        AppIcon {
            name: dlg.autoIcon
            size: 22
            color: dlg.toneColor
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            text: dlg.title
            color: Theme.textMain
            font.pixelSize: Theme.sizeHeading
            font.family: Theme.fontFamily
            font.weight: Font.DemiBold
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    contentItem: Column {
        id: bodyCol
        spacing: Theme.space_s
        padding: Theme.space_l
        leftPadding: Theme.space_l + 22 + Theme.space_s   // align past icon line

        Text {
            visible: dlg.bodyText !== "" && bodySlot.children.length === 0
            text: dlg.bodyText
            color: Theme.textDim
            font.pixelSize: Theme.sizeBody
            font.family: Theme.fontFamily
            wrapMode: Text.WordWrap
            width: Math.min(implicitWidth, 480)
        }
        Column { id: bodySlot; width: bodyCol.width }
    }

    enter: Transition {
        NumberAnimation { property: "scale"; from: 0.96; to: 1.0
                          duration: dlg.reduced ? 1 : Theme.durBase
                          easing.type: Easing.OutCubic }
        NumberAnimation { property: "opacity"; from: 0.0; to: 1.0
                          duration: dlg.reduced ? 1 : Theme.durBase }
    }
    exit: Transition {
        NumberAnimation { property: "opacity"; from: 1.0; to: 0.0
                          duration: dlg.reduced ? 1 : Theme.durFast }
    }
}
