// One curve set (F4.3): browser-tab Mono<->RGB (values rgb/separate — 1.2),
// shared CurveEditor canvas, strength/bias sliders with Tk regeneration
// parity, Enable toggle (gamma only), save/load/reset, own preview slot.
// Same component powers pages 4 (gamma) and 5 (PQ).
// Layout contract V25: fill-sized children bind to the named `body` column.
import QtQuick
import Spectr

AppCard {
    id: set

    required property int stream
    property string kind: "gamma"           // "gamma" | "pq"
    property var snap: ({})
    // RGB-mode channel the 64-point slider strip is bound to (one set of
    // sliders remapped per color, Mono always edits curveMono).
    property string pointChannel: "r"

    readonly property bool isGamma: kind === "gamma"
    readonly property bool mono: (snap.mode ?? "rgb") === "rgb"
    readonly property real strengthNow: mono ? (snap.strengthMono ?? 3.0)
                                             : (snap.strength ?? 3.0)
    readonly property real biasNow: mono ? (snap.biasMono ?? 0.0)
                                         : (snap.bias ?? 0.0)
    readonly property bool enableNow: mono ? (snap.enabledMono ?? true)
                                           : (snap.enabled ?? true)
    readonly property string modeKey: (isGamma ? "custom_gamma_rgb_mode"
                                               : "pq_rgb_mode") + stream

    // Layout contract: fill the host column (stacked pages 4/5) instead of
    // a fixed 720 that clipped/overlapped in narrow viewports.
    width: parent ? parent.width : 720
    title: bridge.L["Stream "] + stream
    iconName: isGamma ? "sliders" : "hdr"

    function reload() {
        snap = isGamma ? bridge.gammaSnapshot(stream)
                       : bridge.pqSnapshot(stream)
        // re-assert the tab position (TabButton clicks detach the binding)
        tabBar.currentIndex = set.mono ? 0 : 1
    }
    Connections {
        target: bridge
        enabled: bridge !== null
        function onCurveChanged() { set.reload() }
        function onStateChanged() { set.reload() }
    }
    Component.onCompleted: reload()

    Column {
        id: body
        width: parent.width
        spacing: Theme.space_s

        // --- Mono <-> RGB tabs + R/G/B channel picker (left) + action buttons
        // (right) on one row. Uses anchors (not a manual spacer) so the button
        // row stays right-aligned and never bleeds past the card's clip
        // boundary, even when the tab bar and buttons together exceed
        // body.width. The R/G/B segmented picker appears next to the tabs as
        // soon as the RGB tab is activated (hidden in Mono).
        Item {
            id: topRow
            width: body.width
            height: Math.max(tabBar.height, rightRow.height,
                             chSeg.visible ? chSeg.height : 0)
            AppTabBar {
                id: tabBar
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                model: [bridge.L["Mono"], bridge.L["RGB"]]
                indicatorColor: Theme.sectionAccent(set.isGamma ? "gamma" : "hdrpq")
                currentIndex: set.mono ? 0 : 1
                onCurrentIndexChanged: {
                    var val = currentIndex === 0 ? "rgb" : "separate"
                    if (val !== (set.snap.mode ?? "rgb"))
                        bridge.setStr(set.modeKey, val)
                }
            }
            AppSegmented {
                id: chSeg
                anchors.left: tabBar.right
                anchors.leftMargin: Theme.space_s
                anchors.verticalCenter: parent.verticalCenter
                visible: !set.mono
                width: 150
                model: [bridge.L["R"], bridge.L["G"], bridge.L["B"]]
                currentIndex: set.pointChannel === "g" ? 1
                            : set.pointChannel === "b" ? 2 : 0
                onSelected: (i) => set.pointChannel = ["r", "g", "b"][i]
            }
            Row {
                id: rightRow
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.space_s
                AppToggle {
                    visible: set.isGamma
                    anchors.verticalCenter: parent.verticalCenter
                    label: bridge.L["Enable"]
                    checked: set.enableNow
                    onToggled: bridge.gammaSetEnabled(set.stream, checked)
                }
                AppButton {
                    anchors.verticalCenter: parent.verticalCenter
                    leftPadding: Theme.space_m
                    rightPadding: Theme.space_m
                    text: bridge.L["Reset"]
                    variant: "primary"
                    onClicked: set.isGamma ? bridge.gammaReset(set.stream)
                                           : bridge.pqReset(set.stream)
                }
                AppButton {
                    anchors.verticalCenter: parent.verticalCenter
                    leftPadding: Theme.space_m
                    rightPadding: Theme.space_m
                    text: bridge.L["Save"]
                    onClicked: {
                        var path = bridge.saveFileDialog(
                            (set.isGamma ? "Save Custom Gamma" : "Save PQ Curve"),
                            "JSON files (*.json)",
                            (set.isGamma ? "custom_gamma_s" : "pq_curve_s")
                            + set.stream + ".json")
                        set.isGamma ? bridge.gammaSaveTo(set.stream, path)
                                    : bridge.pqSaveTo(set.stream, path)
                    }
                }
                AppButton {
                    anchors.verticalCenter: parent.verticalCenter
                    leftPadding: Theme.space_m
                    rightPadding: Theme.space_m
                    text: bridge.L["Load"]
                    onClicked: {
                        var path = bridge.openFileDialog(
                            (set.isGamma ? "Load Custom Gamma" : "Load PQ Curve"),
                            "JSON files (*.json)")
                        set.isGamma ? bridge.gammaLoadFrom(set.stream, path)
                                   : bridge.pqLoadFrom(set.stream, path)
                        set.reload()
                    }
                }
            }
        }

        CurveEditor {
            width: body.width
            height: 230
            kind: set.kind
            stream: set.stream
            snap: set.snap
        }

        FieldLabel {
            visible: !set.isGamma
            text: bridge.L["nits scale: "] + ((set.snap.nits ?? []).length > 0
                  ? (set.snap.nits[0] + " ... "
                     + set.snap.nits[Math.floor(set.snap.nits.length / 2)]
                     + " ... " + set.snap.nits[set.snap.nits.length - 1])
                  : "0 ... 10000")
        }

        // --- strength / bias (CURRENT mode, Tk regen parity)
        // Single row: Curve + Bias sliders, Mono/RGB badge stays on the right.
        Row {
            id: curveBiasRow
            width: body.width
            spacing: Theme.space_s
            // Fixed parts: "Curve"/"Bias" labels (70+70), values (90+70),
            // badge (~90) and 5 gaps — split the rest between the two sliders.
            property real sliderW: Math.max(
                90,
                (body.width - 70 - 70 - 90 - 70 - 90 - Theme.space_s * 5) / 2)
            FieldLabel {
                width: 70
                text: bridge.L["Curve"]
                anchors.verticalCenter: parent.verticalCenter
            }
            AppSlider {
                width: curveBiasRow.sliderW
                anchors.verticalCenter: parent.verticalCenter
                from: 0.5; to: 4.0; stepSize: 0.1
                value: set.strengthNow
                onMoved: set.isGamma ? bridge.gammaSetStrength(set.stream, value)
                                     : bridge.pqSetStrength(set.stream, value)
            }
            Text {
                width: 90
                anchors.verticalCenter: parent.verticalCenter
                text: bridge.L["x "] + set.strengthNow.toFixed(1)
                color: Theme.textMain
                font.pixelSize: Theme.sizeBody
                font.family: Theme.monoFamily
            }
            FieldLabel {
                width: 70
                text: bridge.L["Bias"]
                anchors.verticalCenter: parent.verticalCenter
            }
            AppSlider {
                width: curveBiasRow.sliderW
                anchors.verticalCenter: parent.verticalCenter
                from: 0.0; to: 0.05; stepSize: 0.005
                value: set.biasNow
                onMoved: set.isGamma ? bridge.gammaSetBias(set.stream, value)
                                     : bridge.pqSetBias(set.stream, value)
            }
            Text {
                width: 70
                anchors.verticalCenter: parent.verticalCenter
                horizontalAlignment: Text.AlignRight
                text: set.biasNow.toFixed(3)
                color: Theme.textMain
                font.pixelSize: Theme.sizeBody
                font.family: Theme.monoFamily
            }
            AppBadge {
                anchors.verticalCenter: parent.verticalCenter
                tone: set.mono ? "accent" : "neutral"
                text: set.mono ? "Mono" : "RGB"
            }
        }

        Item { width: body.width; height: 4 }

        // --- 64-point editor (Tk parity): one strip remapped to the chosen
        // color; the R/G/B channel picker (chSeg, RGB mode only) now sits next
        // to the Mono/RGB tabs in topRow.

        CurveSliderStrip {
            width: body.width
            height: implicitHeight
            kind: set.kind
            stream: set.stream
            snap: set.snap
            mono: set.mono
            channel: set.mono ? "mono" : set.pointChannel
            channelColor: set.mono ? "#ffffff"
                          : set.pointChannel === "g" ? "#40ff40"
                          : set.pointChannel === "b" ? "#4090ff" : "#ff4040"
        }

        // Preview as one integrated animated block inside the card (same as
        // Calibration), section accent: green for gamma, cyan for PQ.
        StreamPreviewCard {
            width: body.width
            stream: set.stream
            embedded: true
            indicatorColor: Theme.sectionAccent(set.isGamma ? "gamma" : "hdrpq")
        }
    }
}
