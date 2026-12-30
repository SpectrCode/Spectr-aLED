// Page 2 — SDR (4.4.2 p.2): gamma-mode segment (Standard gamma <-> Custom
// gamma, gamma_mode_sdr, synchronous with the page 4 header — one source of
// value, switches from either page) + two sets (S1/S2)
// Brightness/Gamma/Saturation + On toggles + Reset, and two preview slots.
// Mono/RGB shows as read-only status only (editing lives on page 4).
// Values write straight to the per-stream dict on change, no active-stream
// push needed.
import QtQuick
import Spectr
import "partials"

Item {
    id: page

    // set by PageStack.applyMeta on load (F2.3 contract with Placeholder)
    property string pageId: "sdr"
    property string headline: bridge.L["SDR"]
    property string phase: "2"

    Flickable {
        id: flick
        anchors.fill: parent
        clip: true
        contentHeight: col.y + col.height + Theme.page_pad
        boundsBehavior: Flickable.StopAtBounds

        Column {
            id: col
objectName: "pageGutter"
            // Standard page gutter (see Capture.qml header note).
            x: Theme.page_pad
            y: Theme.page_pad
            width: Math.max(320, flick.width - 2 * Theme.page_pad)
            spacing: Theme.space_m + 20

            RevealItem {
                revealIndex: 0
                width: parent.width
                height: modeCard.height
                AppCard {
                    id: modeCard
                    title: bridge.L["Gamma source"]
                    iconName: "sdr"
                    cardWidth: parent.width
                    Row {
                        spacing: Theme.space_m
                        AppSegmented {
                            id: modeSeg
                            width: 300
                            model: [bridge.L["Standard gamma"], bridge.L["Custom gamma"]]
                            currentIndex: bridge.getText("gamma_mode_sdr") === "custom" ? 1 : 0
                            onSelected: (i) => bridge.setStr("gamma_mode_sdr",
                                                      i === 1 ? "custom" : "stream")
                        }
                        // re-establish after shared writes (click detaches the binding);
                        // also picks up switches made from the Custom Gamma page
                        Connections {
                            target: bridge
                            enabled: bridge !== null
                            function onStateChanged() {
                                modeSeg.currentIndex = bridge.getText("gamma_mode_sdr") === "custom" ? 1 : 0
                            }
                        }
                    }
                }
            }

            Row {
                spacing: Theme.space_m + 20
                RevealItem {
                    revealIndex: 1
                    width: (col.width - Theme.space_m - 20) / 2
                    height: sdrCard1.height
                    SdrSet { id: sdrCard1; stream: 1 }
                }
                RevealItem {
                    revealIndex: 2
                    width: (col.width - Theme.space_m - 20) / 2
                    height: sdrCard2.height
                    SdrSet { id: sdrCard2; stream: 2 }
                }
            }

            Row {
                spacing: Theme.space_m + 20
                RevealItem {
                    revealIndex: 3
                    width: (col.width - Theme.space_m - 20) / 2
                    height: slot1.height
                    StreamPreviewCard {
                        id: slot1
                        cardWidth: (col.width - Theme.space_m - 20) / 2
                        stream: 1
                    }
                }
                RevealItem {
                    revealIndex: 4
                    width: (col.width - Theme.space_m - 20) / 2
                    height: slot2.height
                    StreamPreviewCard {
                        id: slot2
                        cardWidth: (col.width - Theme.space_m - 20) / 2
                        stream: 2
                    }
                }
            }
        }
    }

    component SdrSet: AppCard {
        id: set
        required property int stream
        cardWidth: (col.width - Theme.space_m - 20) / 2
        title: bridge.L["Stream "] + stream
        iconName: "sdr"

        function k(name) { return "stream" + stream + "_vars." + name }

        // live state mirror for value labels (bridge writes -> rebind)
        property int bValue: bridge.getInt(k("brightness_sdr"))
        property real gValue: bridge.getReal(k("gamma_sdr"))
        property real sValue: bridge.getReal(k("sat_sdr"))
        property bool gEn: bridge.getBool(k("gamma_sdr_en"))
        property bool sEn: bridge.getBool(k("sat_sdr_en"))
        // Custom-gamma source (the segment above / page 4 header): the fixed
        // gamma toggle/slider are meaningless then, so the whole gamma row
        // goes inert. Re-synced in the Connections below since getText() has
        // no property notifier.
        property bool customGamma: bridge.getText("gamma_mode_sdr") === "custom"
        Connections {
            target: bridge
            enabled: bridge !== null
            function onStateChanged() {
                set.bValue = bridge.getInt(set.k("brightness_sdr"))
                set.gValue = bridge.getReal(set.k("gamma_sdr"))
                set.sValue = bridge.getReal(set.k("sat_sdr"))
                set.gEn = bridge.getBool(set.k("gamma_sdr_en"))
                set.sEn = bridge.getBool(set.k("sat_sdr_en"))
                set.customGamma = bridge.getText("gamma_mode_sdr") === "custom"
            }
        }

        Column {
            width: parent.width
            spacing: Theme.space_s

            Row {
                spacing: Theme.space_s
                Text {
                    text: bridge.L["Brightness"]
                    color: Theme.textDim
                    font.pixelSize: Theme.sizeBody - 1
                    font.family: Theme.fontFamily
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    text: String(set.bValue)
                    color: Theme.textMain
                    font.pixelSize: Theme.sizeBody
                    font.family: Theme.monoFamily
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
            AppSlider {
                width: parent.width
                from: 1; to: 255
                value: set.bValue
                onMoved: {
                    bridge.setInt(set.k("brightness_sdr"), Math.round(value))
                    set.bValue = Math.round(value)
                }
            }

            Row {
                spacing: Theme.space_s
                // Inert when the Custom gamma curves drive SDR (page 4).
                enabled: !set.customGamma
                opacity: set.customGamma ? 0.45 : 1.0
                AppToggle {
                    anchors.verticalCenter: parent.verticalCenter
                    label: bridge.L["Gamma On"]
                    checked: set.gEn
                    onToggled: {
                        bridge.setBool(set.k("gamma_sdr_en"), checked)
                        set.gEn = checked
                    }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: set.gValue.toFixed(2)
                    color: Theme.textMain
                    font.pixelSize: Theme.sizeBody
                    font.family: Theme.monoFamily
                }
            }
            AppSlider {
                width: parent.width
                from: 0.5; to: 3.0
                enabled: !set.customGamma
                opacity: set.customGamma ? 0.45 : 1.0
                value: set.gValue
                onMoved: {
                    bridge.setReal(set.k("gamma_sdr"), value)
                    set.gValue = value
                }
            }

            Row {
                spacing: Theme.space_s
                AppToggle {
                    anchors.verticalCenter: parent.verticalCenter
                    label: bridge.L["Saturation On"]
                    checked: set.sEn
                    onToggled: {
                        bridge.setBool(set.k("sat_sdr_en"), checked)
                        set.sEn = checked
                    }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: set.sValue.toFixed(2)
                    color: Theme.textMain
                    font.pixelSize: Theme.sizeBody
                    font.family: Theme.monoFamily
                }
                FieldLabel {
                    anchors.verticalCenter: parent.verticalCenter
                    text: bridge.L["·  "] + bridge.gammaModeLabel(bridge.getText(
                        stream === 1 ? "custom_gamma_rgb_mode1" : "custom_gamma_rgb_mode2"))
                          + " (edit on page 4)"
                }
            }
            AppSlider {
                width: parent.width
                from: 0.0; to: 2.0
                value: set.sValue
                onMoved: {
                    bridge.setReal(set.k("sat_sdr"), value)
                    set.sValue = value
                }
            }

            Row {
                spacing: Theme.space_s
                AppButton {
                    text: bridge.L["Reset"]
                    variant: "primary"
                    onClicked: {
                        bridge.setInt(set.k("brightness_sdr"), 127)
                        bridge.setReal(set.k("gamma_sdr"), 0.8)
                        bridge.setReal(set.k("sat_sdr"), 1.0)
                        set.bValue = 127
                        set.gValue = 0.8
                        set.sValue = 1.0
                    }
                }
            }
        }
    }
}
