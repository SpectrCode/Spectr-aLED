// Metrics grid: label / mono value rows grouped by section (roadmap 4.3).
// Right-aligned tabular values, optional accent + tick animation per row.
import QtQuick
import Spectr

Column {
    id: root

    // entries: [{label, value, unit, tone}] tone: "" | "accent" | "error"
    property var entries: []
    property int labelWidth: 150

    spacing: Theme.space_xs

    Repeater {
        model: root.entries
        delegate: Row {
            width: root.width
            spacing: Theme.space_s

            Text {
                width: root.labelWidth
                text: modelData.label ?? ""
                color: Theme.textDim
                font.pixelSize: Theme.sizeBody
                font.family: Theme.fontFamily
            }
            Item { width: Math.max(0, parent.width - root.labelWidth - tick.width - 2 * parent.spacing); height: 1 }
            Text {
                id: tick
                text: (modelData.value ?? "")
                      + (modelData.unit ? " " + modelData.unit : "")
                color: modelData.tone === "accent" ? Theme.accent
                     : modelData.tone === "error" ? Theme.error : Theme.textMain
                font.pixelSize: Theme.sizeBody
                font.family: Theme.monoFamily
                horizontalAlignment: Text.AlignRight
            }
        }
    }
}
