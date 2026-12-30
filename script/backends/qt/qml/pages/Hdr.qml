// Page 3 — HDR (4.4.2 p.3): two sets (S1/S2) Brightness/Gamma/Saturation +
// Light mapping, Strength, Clip nits, live Peak/avg nits (NumberTicker),
// a synced copy of the app-level gamma/PQ segment (canonical copy = page 5)
// and two preview slots. Values write straight to the per-stream dict on
// change, no active-stream push needed.
import QtQuick
import Spectr
import "partials"

Item {
    id: page

    // set by PageStack.applyMeta on load (F2.3 contract with Placeholder)
    property string pageId: "hdr"
    property string headline: bridge.L["HDR"]
    property string phase: "2"

    // Clip nits is a Standard-gamma-only ceiling (tone_map_clip_gamma runs
    // only when hdr_tonemap_mode === "gamma"); re-synced in the pqSeg
    // Connections below since getText() has no property notifier.
    property bool gammaMode: bridge.getText("hdr_tonemap_mode") !== "pq"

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
                height: pqCard.height
                AppCard {
                    id: pqCard
                    title: bridge.L["Output tone curve"]
                    iconName: "hdr"
                    cardWidth: parent.width
                    Row {
                        spacing: Theme.space_m
                        AppSegmented {
                            id: pqSeg
                            width: 300
                            model: [bridge.L["Standard gamma"], bridge.L["HDR PQ"]]
                            currentIndex: bridge.getText("hdr_tonemap_mode") === "pq" ? 1 : 0
                            onSelected: (i) => bridge.setStr("hdr_tonemap_mode",
                                                      i === 1 ? "pq" : "gamma")
                        }
                        // re-establish after shared writes (click detaches the binding)
                        Connections {
                            target: bridge
                            enabled: bridge !== null
                            function onStateChanged() {
                                pqSeg.currentIndex = bridge.getText("hdr_tonemap_mode") === "pq" ? 1 : 0
                                page.gammaMode = bridge.getText("hdr_tonemap_mode") !== "pq"
                                tonemapToggle.checked = bridge.getBool("tonemap_enabled")
                                clipCard.clipNits = bridge.getInt("clip_nits")
                            }
                        }
                        AppToggle {
                            id: tonemapToggle
                            anchors.verticalCenter: parent.verticalCenter
                            label: bridge.L["Light mapping"]
                            checked: bridge.getBool("tonemap_enabled")
                            onToggled: bridge.setBool("tonemap_enabled", checked)
                        }
                    }
                }
            }

            RevealItem {
                revealIndex: 1
                width: parent.width
                height: clipCard.height
                AppCard {
                    id: clipCard
                    title: bridge.L["Clip nits"]
                    iconName: "contrast"
                    cardWidth: parent.width
                    // Standard gamma mode only: the whole subtree (slider
                    // grab area + focus) goes inert when PQ is active.
                    enabled: page.gammaMode
                    opacity: page.gammaMode ? 1.0 : 0.45

                    property int clipNits: bridge.getInt("clip_nits")
                    Row {
                        id: clipRow
                        width: parent.width
                        spacing: Theme.space_m
                        Text {
                            id: clipValueText
                            anchors.verticalCenter: parent.verticalCenter
                            text: String(clipCard.clipNits)
                            color: page.gammaMode ? Theme.accent : Theme.textDim
                            font.pixelSize: Theme.sizeHeading
                            font.family: Theme.monoFamily
                        }
                        AppSlider {
                            // NOTE (V25): sizing from the named row width,
                            // never `parent.width - x` (implicit-layout cycle).
                            width: Math.max(80, clipRow.width - clipValueText.implicitWidth - Theme.space_m)
                            anchors.verticalCenter: parent.verticalCenter
                            from: 1000; to: 10000
                            stepSize: 100
                            value: clipCard.clipNits
                            onMoved: {
                                var v = Math.round(value / 100) * 100
                                bridge.setInt("clip_nits", v)
                                clipCard.clipNits = v
                            }
                        }
                    }
                    Text {
                        visible: !page.gammaMode
                        text: bridge.L["Available in Standard gamma mode only"]
                        color: Theme.textDim
                        font.pixelSize: Theme.sizeBody - 1
                        font.family: Theme.fontFamily
                    }
                }
            }

            Row {
                spacing: Theme.space_m + 20
                RevealItem {
                    revealIndex: 2
                    width: (col.width - Theme.space_m - 20) / 2
                    height: hdrCard1.height
                    HdrSet { id: hdrCard1; stream: 1 }
                }
                RevealItem {
                    revealIndex: 3
                    width: (col.width - Theme.space_m - 20) / 2
                    height: hdrCard2.height
                    HdrSet { id: hdrCard2; stream: 2 }
                }
            }

            RevealItem {
                revealIndex: 4
                width: parent.width
                height: nitsCard.height
                AppCard {
                    id: nitsCard
                    title: bridge.L["Live nits"]
                    iconName: "sun"
                    cardWidth: parent.width
                    property var plate: bridge ? bridge.nameplate : ({})
                    Connections {
                        target: bridge
                        enabled: bridge !== null
                        function onNameplateChanged() { nitsCard.plate = bridge.nameplate }
                    }
                    Row {
                        spacing: Theme.space_l
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: bridge.L["Peak"]
                            color: Theme.textDim
                            font.pixelSize: Theme.sizeBody - 1
                            font.family: Theme.fontFamily
                        }
                        NumberTicker {
                            anchors.verticalCenter: parent.verticalCenter
                            value: nitsCard.plate.hdr ? (nitsCard.plate.peakNits ?? 0) : 0
                            decimals: 1
                            color: Theme.accent
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: bridge.L["Avg"]
                            color: Theme.textDim
                            font.pixelSize: Theme.sizeBody - 1
                            font.family: Theme.fontFamily
                        }
                        NumberTicker {
                            anchors.verticalCenter: parent.verticalCenter
                            value: nitsCard.plate.hdr ? (nitsCard.plate.avgNits ?? 0) : 0
                            decimals: 1
                            color: nitsCard.plate.hdr ? Theme.success : Theme.textDim
                        }
                    }
                }
            }

            Row {
                spacing: Theme.space_m + 20
                RevealItem {
                    revealIndex: 5
                    width: (col.width - Theme.space_m - 20) / 2
                    height: slot1.height
                    StreamPreviewCard {
                        id: slot1
                        cardWidth: (col.width - Theme.space_m - 20) / 2
                        stream: 1
                    }
                }
                RevealItem {
                    revealIndex: 6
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

    component HdrSet: AppCard {
        id: set
        required property int stream
        cardWidth: (col.width - Theme.space_m - 20) / 2
        title: bridge.L["Stream "] + stream
        iconName: "hdr"

        function k(name) { return "stream" + stream + "_vars." + name }

        property int bValue: bridge.getInt(k("brightness_hdr"))
        property real gValue: bridge.getReal(k("gamma_hdr"))
        property real sValue: bridge.getReal(k("sat_hdr"))
        property bool gEn: bridge.getBool(k("gamma_hdr_en"))
        property bool sEn: bridge.getBool(k("sat_hdr_en"))
        property bool streamOn: bridge.streamEnabledProp(stream)
        Connections {
            target: bridge
            enabled: bridge !== null
            function onStateChanged() {
                set.bValue = bridge.getInt(set.k("brightness_hdr"))
                set.gValue = bridge.getReal(set.k("gamma_hdr"))
                set.sValue = bridge.getReal(set.k("sat_hdr"))
                set.gEn = bridge.getBool(set.k("gamma_hdr_en"))
                set.sEn = bridge.getBool(set.k("sat_hdr_en"))
                set.streamOn = bridge.streamEnabledProp(set.stream)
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
                AppBadge {
                    anchors.verticalCenter: parent.verticalCenter
                    tone: set.streamOn ? "success" : "neutral"
                    text: set.streamOn ? "Live" : "Idle"
                }
            }
            AppSlider {
                width: parent.width
                from: 1; to: 255
                value: set.bValue
                onMoved: {
                    bridge.setInt(set.k("brightness_hdr"), Math.round(value))
                    set.bValue = Math.round(value)
                }
            }

            Row {
                spacing: Theme.space_s
                // Fixed stream gamma only applies in Standard-gamma mode; with
                // HDR PQ active the toggle/slider go inert (see pqSeg card).
                enabled: page.gammaMode
                opacity: page.gammaMode ? 1.0 : 0.45
                AppToggle {
                    anchors.verticalCenter: parent.verticalCenter
                    label: bridge.L["Gamma On"]
                    checked: set.gEn
                    onToggled: {
                        bridge.setBool(set.k("gamma_hdr_en"), checked)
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
                enabled: page.gammaMode
                opacity: page.gammaMode ? 1.0 : 0.45
                value: set.gValue
                onMoved: {
                    bridge.setReal(set.k("gamma_hdr"), value)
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
                        bridge.setBool(set.k("sat_hdr_en"), checked)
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
            }
            AppSlider {
                width: parent.width
                from: 0.0; to: 2.0
                value: set.sValue
                onMoved: {
                    bridge.setReal(set.k("sat_hdr"), value)
                    set.sValue = value
                }
            }

            Row {
                spacing: Theme.space_s
                AppButton {
                    text: bridge.L["Reset"]
                    variant: "primary"
                    onClicked: {
                        bridge.setInt(set.k("brightness_hdr"), 255)
                        bridge.setReal(set.k("gamma_hdr"), 1.8)
                        bridge.setReal(set.k("sat_hdr"), 1.0)
                        set.bValue = 255
                        set.gValue = 1.8
                        set.sValue = 1.0
                    }
                }
            }
        }
    }
}
