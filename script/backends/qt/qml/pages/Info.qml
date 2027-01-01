// Page 11 — Info (4.4.2 p.11, F3.5): MetricGrid dashboard with versions,
// uptime, FPS + latency per stage (the *_delay_ms attrs are the live source;
// network/latency_meter.py is dead code — inventory note), pipeline status
// badges, signal group (resolution/type/mode/peak+avg nits), power & heat,
// config file info, preview frame counters and Copy diagnostics (CopyField).
import QtQuick
import Spectr

Flickable {
    id: page

    property string pageId: "info"
    property string headline: bridge.L["Info"]
    property string phase: "3"

    clip: true
    contentHeight: col.y + col.height + Theme.page_pad
    boundsBehavior: Flickable.StopAtBounds

    property var m: bridge ? bridge.metrics : ({})
    property var plate: bridge ? bridge.nameplate : ({})
    Connections {
        target: bridge
        enabled: bridge !== null
        function onMetricsChanged() { page.m = bridge.metrics }
        function onNameplateChanged() { page.plate = bridge.nameplate }
    }

    function hhmmss(t) {
        var h = Math.floor(t / 3600)
        var mnt = Math.floor((t % 3600) / 60)
        var s = Math.floor(t % 60)
        return (h > 0 ? h + "h " : "") + mnt + "m " + s + "s"
    }

    Column {
        id: col
objectName: "pageGutter"
        // Standard page gutter (see Capture.qml header note).
        x: Theme.page_pad
        y: Theme.page_pad
        width: Math.max(320, page.width - 2 * Theme.page_pad)
        spacing: Theme.space_m + 20

        Text {
            text: bridge.L["Spectr aLED"]
            color: Theme.textMain
            font.pixelSize: Theme.sizeHero
            font.family: Theme.fontFamily
            font.weight: Font.Bold
        }

        Row {
            spacing: Theme.space_m + 20
            RevealItem {
                revealIndex: 0
                width: (col.width - Theme.space_m - 20) / 2
                height: verCard.height
                AppCard {
                    id: verCard
                    title: bridge.L["Versions"]
                    iconName: "info"
                    cardWidth: (col.width - Theme.space_m - 20) / 2
                    MetricGrid {
                        width: parent.width
                        labelWidth: 110
                        entries: [
                            { label: bridge.L["App"], value: bridge.appVersion().split("|")[0].trim().replace("app ", "") },
                            { label: bridge.L["Backend"], value: "PySide6", tone: "accent" },
                            { label: bridge.L["Qt"], value: bridge.appVersion().split("|")[1].trim() },
                            { label: bridge.L["PySide6"], value: bridge.appVersion().split("|")[2].trim() },
                            { label: bridge.L["Uptime"], value: page.hhmmss(page.m.uptimeSec ?? 0) }
                        ]
                    }
                }
            }
            RevealItem {
                revealIndex: 1
                width: (col.width - Theme.space_m - 20) / 2
                height: sigCard.height
                AppCard {
                    id: sigCard
                    title: bridge.L["Signal"]
                    iconName: "monitor"
                    cardWidth: (col.width - Theme.space_m - 20) / 2
                    MetricGrid {
                        width: parent.width
                        labelWidth: 110
                        entries: [
                            { label: bridge.L["Resolution"], value: page.plate.resolution ?? "No signal" },
                            { label: bridge.L["Type"], value: page.plate.hdr ? "HDR" : "SDR",
                              tone: page.plate.hdr ? "accent" : "" },
                            { label: bridge.L["Output mode"], value: page.plate.mode ?? "Matrix" },
                            { label: bridge.L["Peak nits"],
                              value: page.plate.hdr ? Math.round(page.plate.peakNits ?? 0) : "—" },
                            { label: bridge.L["Avg nits"],
                              value: page.plate.hdr ? Math.round(page.plate.avgNits ?? 0) : "—" }
                        ]
                    }
                }
            }
        }

        Row {
            spacing: Theme.space_m + 20
            RevealItem {
                revealIndex: 2
                width: (col.width - Theme.space_m - 20) / 2
                height: fpsCard.height
                AppCard {
                    id: fpsCard
                    title: bridge.L["FPS"]
                    iconName: "gauge"
                    cardWidth: (col.width - Theme.space_m - 20) / 2
                    MetricGrid {
                        width: parent.width
                        labelWidth: 110
                        entries: [
                            { label: bridge.L["Capture"], value: page.m.captureFps ?? 0, tone: "accent" },
                            { label: bridge.L["Preview S1"], value: page.m.previewFps1 ?? 0 },
                            { label: bridge.L["Preview S2"], value: page.m.previewFps2 ?? 0 },
                            { label: bridge.L["DDP S1 / S2"], value: (page.m.ddpFps1 ?? 0) + " / " + (page.m.ddpFps2 ?? 0) },
                            { label: bridge.L["sACN S1 / S2"], value: (page.m.sacnFps1 ?? 0) + " / " + (page.m.sacnFps2 ?? 0) }
                        ]
                    }
                }
            }
            RevealItem {
                revealIndex: 3
                width: (col.width - Theme.space_m - 20) / 2
                height: latCard.height
                AppCard {
                    id: latCard
                    title: bridge.L["Latency"]
                    iconName: "wave"
                    cardWidth: (col.width - Theme.space_m - 20) / 2
                    MetricGrid {
                        width: parent.width
                        labelWidth: 110
                        entries: [
                            { label: bridge.L["Capture"], value: (page.m.captureDelayMs ?? 0).toFixed(2), unit: "ms" },
                            { label: bridge.L["Pipeline"], value: (page.m.pipelineDelayMs ?? 0).toFixed(2), unit: "ms" },
                            { label: bridge.L["Preview"], value: (page.m.previewDelayMs ?? 0).toFixed(2), unit: "ms" },
                            { label: bridge.L["Prev frames S1"], value: page.m.previewFrames1 ?? 0 },
                            { label: bridge.L["Prev frames S2"], value: page.m.previewFrames2 ?? 0 }
                        ]
                    }
                }
            }
        }

        Row {
            spacing: Theme.space_m + 20
            RevealItem {
                revealIndex: 4
                width: (col.width - Theme.space_m - 20) / 2
                height: pwrCard.height
                AppCard {
                    id: pwrCard
                    title: bridge.L["Power & heat"]
                    iconName: "bolt"
                    cardWidth: (col.width - Theme.space_m - 20) / 2
                    MetricGrid {
                        width: parent.width
                        labelWidth: 110
                        entries: [
                            { label: bridge.L["S1 power"], value: (page.m.watts1 ?? 0).toFixed(1), unit: "W", tone: "accent" },
                            { label: bridge.L["S2 power"], value: (page.m.watts2 ?? 0).toFixed(1), unit: "W", tone: "accent" },
                            { label: bridge.L["S1 current"], value: (page.m.amps1 ?? 0).toFixed(2), unit: "A" },
                            { label: bridge.L["S2 current"], value: (page.m.amps2 ?? 0).toFixed(2), unit: "A" },
                            { label: bridge.L["Max temp S1"], value: (page.m.maxTemp1 ?? 0).toFixed(1), unit: "C",
                              tone: (page.m.maxTemp1 ?? 0) > 70 ? "error" : "" },
                            { label: bridge.L["Max temp S2"], value: (page.m.maxTemp2 ?? 0).toFixed(1), unit: "C",
                              tone: (page.m.maxTemp2 ?? 0) > 70 ? "error" : "" }
                        ]
                    }
                    Row {
                        spacing: Theme.space_s
                        visible: page.m.overheat ?? false
                        AppBadge { tone: "error"; text: bridge.L["OVERHEAT PROTECTION ACTIVE"]; pulse: true }
                    }
                }
            }
            RevealItem {
                revealIndex: 5
                width: (col.width - Theme.space_m - 20) / 2
                height: statCard.height
                AppCard {
                    id: statCard
                    title: bridge.L["Pipeline status"]
                    iconName: "shield"
                    cardWidth: (col.width - Theme.space_m - 20) / 2
                    Column {
                        width: parent.width
                        spacing: Theme.space_s
                        Row {
                            spacing: Theme.space_s
                            AppBadge { tone: (page.m.stream1On ?? false) ? "success" : "warning"
                                       text: bridge.L["Capture "] + ((page.m.stream1On ?? false) ? "on" : "off") }
                            AppBadge { tone: (page.m.live1 ?? false) ? "success" : "neutral"
                                       text: bridge.L["Proc S1 "] + ((page.m.live1 ?? false) ? "live" : "idle") }
                            AppBadge { tone: (page.m.live2 ?? false) ? "success" : "neutral"
                                       text: bridge.L["Proc S2 "] + ((page.m.live2 ?? false) ? "live" : "idle") }
                        }
                        Row {
                            spacing: Theme.space_s
                            AppBadge { tone: "accent"; text: (page.m.leds1 ?? 0) + " leds S1" }
                            AppBadge { tone: "accent"; text: (page.m.leds2 ?? 0) + " leds S2" }
                        }
                        FieldLabel { text: bridge.L["Config: "] + bridge.configPath() }
                        FieldLabel {
                            text: bridge.configSize() > 0
                                  ? "Config size: " + bridge.configSize() + " bytes"
                                  : "Config file: not created yet"
                        }
                        CopyField {
                            width: parent.width
                            text: bridge.L["Click to copy full diagnostics"]
                            onCopied: bridge.copyToClipboard(
                                bridge.diagnosticsText(), "Diagnostics copied")
                        }
                    }
                }
            }
        }

        // LGPLv3 §4 c prominent Qt notice + DLL replacement right
        // (LICENSE_AUDIT.md 7.3; keep in sync with THIRD-PARTY-NOTICES.txt).
        RevealItem {
            revealIndex: 6
            width: col.width
            height: lgplCard.height
            AppCard {
                id: lgplCard
                title: bridge.L["Qt / LGPL"]
                iconName: "shield"
                accent: Theme.accent
                cardWidth: col.width
                Column {
                    width: parent.width
                    spacing: Theme.space_s
                    Text {
                        width: parent.width
                        wrapMode: Text.WordWrap
                        color: Theme.textMain
                        font.pixelSize: Theme.sizeBody
                        font.family: Theme.fontFamily
                        text: bridge.L["This product uses the Qt toolkit (Qt 6 / PySide6), © The Qt Company Ltd. and contributors, distributed under the GNU Lesser General Public License version 3 (LGPLv3). Full license texts and Qt third-party notices: LICENSES folder of the installation directory."]
                    }
                    Text {
                        width: parent.width
                        wrapMode: Text.WordWrap
                        color: Theme.textMain
                        font.pixelSize: Theme.sizeBody
                        font.family: Theme.fontFamily
                        font.weight: Font.DemiBold
                        text: bridge.L["You may replace the Qt libraries with your own interface-compatible Qt 6 build: they are shipped as separate shared libraries in the _internal/PySide6 folder of the installation directory."]
                    }
                    Text {
                        width: parent.width
                        wrapMode: Text.WordWrap
                        color: Theme.textDim
                        font.pixelSize: Theme.sizeBody
                        font.family: Theme.fontFamily
                        text: bridge.L["Corresponding sources of the LGPL libraries are available free of charge — see LICENSES/SOURCE_ACCESS.md."]
                    }
                }
            }
        }

        // License split: app code Apache-2.0, third parties keep their own.
        RevealItem {
            revealIndex: 7
            width: col.width
            height: licCard.height
            AppCard {
                id: licCard
                title: bridge.L["License"]
                iconName: "book"
                cardWidth: col.width
                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    color: Theme.textMain
                    font.pixelSize: Theme.sizeBody
                    font.family: Theme.fontFamily
                    text: bridge.L["Spectr aLED application code is distributed under the Apache License 2.0 (LICENSE, NOTICE). All third-party libraries keep their own licenses — see THIRD-PARTY-NOTICES.txt and the LICENSES folder."]
                }
            }
        }
    }
}
