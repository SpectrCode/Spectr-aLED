// One calibration set (F3.1): browser tabs SDR / HDR select which LUT the
// info badge shows, the per-zone / per-channel slider group (Tk display
// order incl. the intentional Red->zone(blue) swap), LUT size, CUBE picker,
// per-stream interpolation, badges and its own preview slot. Values pass
// through bridge.calibSet with slider_to_coeff math on the Python side.
// Layout rule V25: no child width may reference its own x / implicit Row
// width — the fill slider is sized from the named `body` column width.
import QtQuick
import QtQuick.Controls.Basic
import Spectr

AppCard {
    id: card

    required property int stream
    // bridge-calibrated groups: [{title, rows:[{label, ch, zone, idx, value, max}]}]
    // — one entry per color band (White / RGB / Yellow / Cyan / Magenta) so each
    // band can render in its own bordered block.
    property var groups: bridge ? bridge.calibGroups(stream) : []
    property string mode: "SDR"
    property var lutInfo: bridge ? bridge.lutInfo(stream, "SDR") : ({})

    title: bridge.L["Stream "] + stream
    iconName: "gauge-high"

    // Color-name tinting: each band title is drawn in the hue it calibrates;
    // the "RGB" title renders R/G/B per-letter. Row labels keep the plain color.
    function calibTint(name) {
        if (name === "R") return Theme.c("#ff8a80", "#d0464f")
        if (name === "G") return Theme.c("#7ce38b", "#3d9b52")
        if (name === "B") return Theme.c("#8ab4ff", "#3f62c4")
        if (name === "White") return Theme.c("#dfe6fa", "#5d6480")
        if (name === "Yellow") return Theme.c("#e0af68", "#a06e1a")
        if (name === "Cyan") return Theme.c("#7dcfff", "#1f7fb0")
        if (name === "Magenta") return Theme.c("#f08ae0", "#a8339a")
        return Theme.textMain
    }
    readonly property string rgbRichText:
        "<font color=\"" + calibTint("R") + "\">R</font>"
        + "<font color=\"" + calibTint("G") + "\">G</font>"
        + "<font color=\"" + calibTint("B") + "\">B</font>"

    function reload() {
        groups = bridge.calibGroups(stream)
        lutInfo = bridge.lutInfo(stream, card.mode)
        syncControls()
    }
    // Push the model back into the card's controls (Calibration On, LUT size,
    // External LUT, Interp) — these read via method getters QML re-evaluates
    // only once, so a config load has to drive them explicitly.
    function syncControls() {
        if (!bridge)
            return
        calibToggle.checked = bridge.getBool(
            card.stream === 1 ? "calibration1_enabled" : "calibration2_enabled")
        var sz = bridge.getInt(card.stream === 1 ? "lut_size1" : "lut_size2")
        lutCombo.currentIndex = Math.max(0, lutCombo.model.indexOf(sz))
        extLutToggle.checked = bridge.getBool("external_lut_enabled")
        interpToggle.checked = bridge.getBool(
            (card.mode === "HDR" ? "interp_hdr_" : "interp_sdr_") + card.stream)
    }
    Connections {
        target: bridge
        enabled: bridge !== null
        function onLutChanged() { card.reload() }
        function onStateChanged() { card.reload() }
    }
    Component.onCompleted: reload()

    Column {
        id: body
        width: parent.width
        spacing: Theme.space_s

        // Top row (requested): Calibration On → LUT size → Reset, all in one line.
        Row {
            width: body.width
            spacing: Theme.space_s
            AppToggle {
                id: calibToggle
                anchors.verticalCenter: parent.verticalCenter
                label: bridge.L["Calibration On"]
                checked: bridge.getBool(card.stream === 1 ? "calibration1_enabled"
                                          : "calibration2_enabled")
                onToggled: bridge.setBool(card.stream === 1 ? "calibration1_enabled"
                                          : "calibration2_enabled", checked)
            }
            FieldLabel {
                text: bridge.L["LUT size"]
                anchors.verticalCenter: parent.verticalCenter
            }
            ChoiceCombo {
                id: lutCombo
                anchors.verticalCenter: parent.verticalCenter
                implicitWidth: 92
                implicitHeight: 30
                model: [32, 64, 96, 128, 160, 192, 224, 256]
                currentIndex: {
                    var size = bridge.getInt(card.stream === 1 ? "lut_size1" : "lut_size2")
                    return Math.max(0, model.indexOf(size))
                }
                onActivated: bridge.setLutSize(card.stream, model[currentIndex])
            }
            AppBadge {
                anchors.verticalCenter: parent.verticalCenter
                tone: (card.lutInfo.source ?? "Built-in") === "External"
                      ? "accent" : "neutral"
                text: card.mode + ": " + (card.lutInfo.size ?? 0) + "^3 "
                      + (card.lutInfo.source ?? "Built-in")
            }
            Item { width: 8; height: 1 }
            AppButton {
                anchors.verticalCenter: parent.verticalCenter
                text: bridge.L["Reset"]
                onClicked: {
                    bridge.calibReset(card.stream)
                    card.reload()
                }
            }
        }

        // Per-color bands (White / RGB / Yellow / Cyan / Magenta), each in its
        // own bordered block. V25: the fill slider is sized from the named
        // `bandCol` column width, never from its own x / implicit Row width.
        Repeater {
            model: card.groups
            delegate: Rectangle {
                required property var modelData
                required property int index
                width: body.width
                height: bandCol.height + 2 * Theme.space_m
                color: Theme.bgElevated
                radius: Theme.radiusMd
                border.width: 1
                border.color: Theme.border

                Column {
                    id: bandCol
                    x: Theme.space_m
                    y: Theme.space_m
                    width: Math.max(0, parent.width - 2 * Theme.space_m)
                    spacing: Theme.space_s

                    Text {
                        text: modelData.title === "RGB"
                              ? card.rgbRichText : modelData.title
                        textFormat: modelData.title === "RGB"
                                    ? Text.RichText : Text.PlainText
                        color: card.calibTint(modelData.title)
                        font.pixelSize: Theme.sizeBody
                        font.family: Theme.fontFamily
                        font.weight: Font.DemiBold
                    }

                    Repeater {
                        model: modelData.rows
                        delegate: Row {
                            required property var modelData
                            required property int index
                            width: bandCol.width
                            spacing: Theme.space_s

                            Text {
                                id: rowLabel
                                width: 110
                                text: modelData.label
                                color: Theme.textDim
                                font.pixelSize: Theme.sizeBody - 1
                                font.family: Theme.fontFamily
                                anchors.verticalCenter: parent.verticalCenter
                            }
                            AppSlider {
                                id: rowSlider
                                width: Math.max(80, bandCol.width - rowLabel.width
                                                - valueLabel.width - Theme.space_s * 2)
                                anchors.verticalCenter: parent.verticalCenter
                                from: 0
                                to: Math.max(1, modelData.max)
                                value: modelData.value
                                onMoved: bridge.calibSet(card.stream, modelData.zone,
                                                         modelData.idx, Math.round(value))
                            }
                            Text {
                                id: valueLabel
                                width: 42
                                horizontalAlignment: Text.AlignRight
                                anchors.verticalCenter: parent.verticalCenter
                                text: String(Math.round(rowSlider.value))
                                color: Theme.textMain
                                font.pixelSize: Theme.sizeBody - 1
                                font.family: Theme.monoFamily
                            }
                        }
                    }
                }
            }
        }

        // Bottom row (requested): External LUT, Load LUT, Interp at the left,
        // then SDR/HDR — all in one horizontal line.
        Row {
            width: body.width
            spacing: Theme.space_s
            AppToggle {
                id: extLutToggle
                anchors.verticalCenter: parent.verticalCenter
                label: bridge.L["External LUT"]
                checked: bridge.getBool("external_lut_enabled")
                onToggled: bridge.setBool("external_lut_enabled", checked)
            }
            AppButton {
                anchors.verticalCenter: parent.verticalCenter
                text: bridge.L["Load LUT "] + card.mode
                onClicked: bridge.loadLutViaDialog(card.stream, card.mode)
                ToolTip.visible: hovered
                ToolTip.text: bridge.L["Select an external .npy / .cube LUT"]
            }
            AppToggle {
                id: interpToggle
                anchors.verticalCenter: parent.verticalCenter
                label: bridge.L["Interp to 256"]
                checked: bridge.getBool(
                    (card.mode === "HDR" ? "interp_hdr_" : "interp_sdr_") + card.stream)
                onToggled: bridge.setInterp(card.stream, card.mode, checked)
            }
            AppTabBar {
                anchors.verticalCenter: parent.verticalCenter
                width: 220
                model: [bridge.L["SDR"], bridge.L["HDR"]]
                indicatorColor: Theme.sectionAccent("calibration")
                currentIndex: card.mode === "HDR" ? 1 : 0
                onCurrentIndexChanged: {
                    card.mode = currentIndex === 1 ? "HDR" : "SDR"
                    card.lutInfo = bridge.lutInfo(card.stream, card.mode)
                    card.syncControls()
                }
            }
        }

        // Preview as one integrated animated block inside the card (not a
        // card-in-card): tab-style header, calibration section accent.
        StreamPreviewCard {
            width: body.width
            stream: card.stream
            embedded: true
            indicatorColor: Theme.sectionAccent("calibration")
        }
    }
}
