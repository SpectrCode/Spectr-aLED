// Page 7 - Mapping (4.4.2 p.7, F5.1): LED matrix editor embedded in the
// shell (replaces the Tk Toplevel). Grid + rainbow numbering live in
// partials/MappingEditor.qml; data/undo/autosave stay in Python
// (mapping/model.py via bridge.map* forwarders) so the autosave file stays
// byte-compatible with the Tk window. Toolbar: Cols/Rows/Cell, Undo, Reset,
// Save/Load (native dialogs) + LED counter. The Cell field shows the live
// on-screen cell px (model cell size * view zoom) and writes it back.
import QtQuick
import QtQuick.Controls.Basic
import Spectr
import "partials"

Item {
    id: page

    // The toolbar strip has implicit-fixed controls; at the minimum window
    // anything wider than the gutter clips here (never paints over the dock).
    clip: true

    property string pageId: "mapping"
    property string headline: bridge.L["Mapping"]
    property string phase: "5"

    property var snap: ({})
    property var pal: []

    function reload() { page.snap = bridge.mapSnapshot() }

    Connections {
        target: bridge
        enabled: bridge !== null
        function onMappingChanged() { page.reload() }
    }
    Component.onCompleted: {
        bridge.mapAutoLoad()
        page.pal = bridge.mapPalette()
        page.reload()
    }

    // autosave state stays implicit (silent writes; Tk parity in Python)

    Column {
        id: col
objectName: "pageGutter"
        // Standard page gutter (see Capture.qml header note): mapped onto
        // anchors here because this page fills the viewport without a Flickable.
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.margins: Theme.page_pad
        spacing: Theme.space_s

        // -------------------------------------------------- toolbar (Tk top row)
        Row {
            width: parent.width
            spacing: Theme.space_s

            FieldLabel {
                text: bridge.L["Cols"]
                anchors.verticalCenter: parent.verticalCenter
            }
            IntField {
                id: colsField
                anchors.verticalCenter: parent.verticalCenter
                live: true
                intValue: page.snap.cols ?? 10
                onCommitted: function (value) { bridge.mapSetSize(page.snap.rows ?? 10, value) }
            }
            FieldLabel {
                text: bridge.L["Rows"]
                anchors.verticalCenter: parent.verticalCenter
            }
            IntField {
                id: rowsField
                anchors.verticalCenter: parent.verticalCenter
                live: true
                intValue: page.snap.rows ?? 10
                onCommitted: function (value) { bridge.mapSetSize(value, page.snap.cols ?? 10) }
            }
            FieldLabel {
                text: bridge.L["Cell"]
                anchors.verticalCenter: parent.verticalCenter
            }
            IntField {
                id: cellField
                anchors.verticalCenter: parent.verticalCenter
                live: true
                // live effective on-screen px (model cell size * view zoom):
                // pinch zoom updates the field in real time, and typing
                // a value sets the on-screen size at the current zoom
                intValue: Math.max(1, Math.round((page.snap.cellSize ?? 25) * editor.zoom))
                onCommitted: function (value) {
                    bridge.mapSetCellSize(Math.max(1, Math.round(value / editor.zoom)))
                }
            }

            Item { width: 1; height: 1 }

            AppButton {
                text: bridge.L["Undo"]
                enabled: page.snap.canUndo ?? false
                onClicked: bridge.mapUndo()
                ToolTip.visible: hovered
                ToolTip.text: bridge.L["Undo last segment / point"]
            }
            AppButton {
                text: bridge.L["Reset"]
                onClicked: confirmReset.open()
                ToolTip.visible: hovered
                ToolTip.text: bridge.L["Clear all segments and delete the autosave file"]
            }
            AppButton {
                text: bridge.L["Save"]
                onClicked: bridge.mapSaveViaDialog()
                ToolTip.visible: hovered
                ToolTip.text: bridge.L["Export as 'number: row,col' text (Tk format)"]
            }
            AppButton {
                text: bridge.L["Load"]
                onClicked: bridge.mapLoadViaDialog()
                ToolTip.visible: hovered
                ToolTip.text: bridge.L["Import 'number: row,col' text (each point standalone, grid resizes to the file)"]
            }
        }

        // -------------------------------------------------- meta strip
        Row {
            spacing: Theme.space_m

            AppBadge {
                anchors.verticalCenter: parent.verticalCenter
                tone: "neutral"
                text: bridge.L["LEDs "] + (page.snap.ledCount ?? 0)
            }
            AppBadge {
                anchors.verticalCenter: parent.verticalCenter
                tone: "accent"
                visible: page.snap.pending ?? false
                text: bridge.L["Waiting for point B"]
                pulse: page.snap.pending ?? false
            }
        }

        // -------------------------------------------------- editor fills the rest
        MappingEditor {
            id: editor
            width: col.width
            height: Math.max(240, col.height - editor.y)
            snap: page.snap
            pal: page.pal
        }
    }

    // reset confirm (Tk has no confirm - we add the modern one, action identical;
    // D3.3: glass AppDialog shell with warning tone + trash icon)
    AppDialog {
        id: confirmReset
        title: bridge.L["Reset mapping?"]
        tone: "warning"
        iconName: "trash"
        bodyText: "Removes all segments and deletes the autosave file."
        onAccepted: bridge.mapReset()
    }
}
