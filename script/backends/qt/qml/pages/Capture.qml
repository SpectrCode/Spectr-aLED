// Page 1 — Capture (roadmap 4.4.2 p.1): monitor + refresh, capture rate,
// per-stream W/H (output size after scaling), aspect, apply, preview button
// (same PreviewService flag as the rail toggles 15/16, PS1), enable, ambient
// mode per stream, capture status.
import QtQuick
import QtQuick.Controls.Basic
import Spectr
import "partials"

Flickable {
    id: page

    // set by PageStack.applyMeta on load (F2.3 contract with Placeholder)
    property string pageId: "capture"
    property string headline: bridge.L["Capture"]
    property string phase: "2"

    clip: true
    contentHeight: col.y + col.height + Theme.page_pad
    boundsBehavior: Flickable.StopAtBounds

    property var monitors: []
    function reloadMonitors() { monitors = bridge.monitorList() }

    // Model -> field re-sync for the monitor + FPS controls (same idiom as
    // StreamRow): monitor combo and the fps segment read via method getters
    // QML never re-evaluates, so a config load must push the values in.
    function refreshCapture() {
        if (!bridge)
            return
        var mi = bridge.getInt("monitor_index")
        monitorCombo.currentIndex = (mi >= 0 && mi < monitors.length) ? mi : 0
        var fi = fpsSeg.model.indexOf(bridge.getText("capture_fps"))
        fpsSeg.currentIndex = fi >= 0 ? fi : 0
    }
    Component.onCompleted: {
        reloadMonitors()
        refreshCapture()
    }

    // cached metrics snapshot (Info.qml pattern): KPI bindings read page.m,
    // so a null bridge during teardown can never re-trigger them
    property var m: bridge ? bridge.metrics : ({})

    // D5 KPI sparkline histories (metrics ticks, newest last, 60 max)
    property var fpsHist: []
    property var prev1Hist: []
    property var prev2Hist: []
    property var ddpHist: []
    Connections {
        target: bridge
        enabled: bridge !== null
        function onMetricsChanged() {
            var p = bridge.metrics
            page.m = p
            var a = page.fpsHist.slice(-59); a.push(p.captureFps ?? 0)
            page.fpsHist = a
            var b = page.prev1Hist.slice(-59); b.push(p.previewFps1 ?? 0)
            page.prev1Hist = b
            var c = page.prev2Hist.slice(-59); c.push(p.previewFps2 ?? 0)
            page.prev2Hist = c
            var d = page.ddpHist.slice(-59); d.push(p.ddpFps1 ?? 0)
            page.ddpHist = d
        }
        function onStateChanged() { page.refreshCapture() }
    }

    Column {
        id: col
objectName: "pageGutter"
        // Standard page gutter (Theme.page_pad): identical for all pages —
        // the AppCard shadow (MultiEffect -10px) never touches the clip edge.
        x: Theme.page_pad
        y: Theme.page_pad
        width: Math.max(320, page.width - 2 * Theme.page_pad)
        spacing: Theme.space_m + 20

        // D5 hero-KPI row: live pipeline counters as landing stats.
        // Explicit items (not a Repeater over a mutating model: that would
        // rebuild the tickers on every metrics tick).
        Row {
            width: col.width
            spacing: Theme.space_m
            MetricStat {
                width: (col.width - Theme.space_m * 3) / 4
                label: bridge.L["Capture"]
                unit: "fps"
                iconName: "camera"
                accent: Theme.sectionAccent("capture")
                sparkSeries: page.fpsHist
                value: page.m.captureFps ?? 0
            }
            MetricStat {
                width: (col.width - Theme.space_m * 3) / 4
                label: bridge.L["Preview S1"]
                unit: "fps"
                iconName: "eye"
                accent: Theme.sectionAccent("wled")
                sparkSeries: page.prev1Hist
                value: page.m.previewFps1 ?? 0
            }
            MetricStat {
                width: (col.width - Theme.space_m * 3) / 4
                label: bridge.L["Preview S2"]
                unit: "fps"
                iconName: "eye"
                accent: Theme.sectionAccent("wled")
                sparkSeries: page.prev2Hist
                value: page.m.previewFps2 ?? 0
            }
            MetricStat {
                width: (col.width - Theme.space_m * 3) / 4
                label: bridge.L["DDP out"]
                unit: "fps"
                iconName: "protocol-ddp"
                accent: Theme.success
                sparkSeries: page.ddpHist
                value: page.m.ddpFps1 ?? 0
            }
        }

        RevealItem {
            revealIndex: 0
            width: parent.width
            height: monitorCard.height
            AppCard {
                id: monitorCard
                title: bridge.L["Source monitor"]
                iconName: "monitor"
                cardWidth: parent.width

                Row {
                    spacing: Theme.space_m
                    width: parent.width
                    height: 34

                    ChoiceCombo {
                        id: monitorCombo
                        implicitWidth: 250
                        implicitHeight: 30
                        model: page.monitors
                        currentIndex: bridge ? bridge.getInt("monitor_index") : 0
                        onActivated: bridge.setInt("monitor_index", currentIndex)
                    }
                    Connections {
                        target: monitorCombo.popup
                        function onAboutToShow() {
                            bridge.refreshMonitors()
                            monitorCombo.model = bridge.monitorList()
                        }
                    }
                    AppSegmented {
                        id: fpsSeg
                        width: 400
                        height: 30
                        model: [bridge.L["adaptive"], bridge.L["144"], bridge.L["120"], bridge.L["60"], bridge.L["30"], bridge.L["24"]]
                        currentIndex: {
                            var cur = bridge ? bridge.getText("capture_fps") : ""
                            var i = model.indexOf(cur)
                            return i >= 0 ? i : 0
                        }
                        onSelected: (i) => bridge.setStr("capture_fps", String(model[i]))
                    }
            AppBadge {
                anchors.verticalCenter: parent.verticalCenter
                property bool anyOn: bridge
                      ? ((bridge.metrics.stream1On ?? false)
                         || (bridge.metrics.stream2On ?? false))
                      : false
                tone: anyOn ? "success" : "warning"
                text: anyOn ? "Capturing" : "No signal"
                pulse: !anyOn
            }
                }
            }
        }

        RevealItem {
            revealIndex: 1
            width: parent.width
            height: s1Card.height
            AppCard {
                id: s1Card
                title: bridge.L["Stream 1"]
                iconName: "bolt"
                cardWidth: parent.width
                StreamRow { stream: 1 }
            }
        }

        RevealItem {
            revealIndex: 2
            width: parent.width
            height: s2Card.height
            AppCard {
                id: s2Card
                title: bridge.L["Stream 2"]
                iconName: "bolt"
                cardWidth: parent.width
                StreamRow { stream: 2 }
            }
        }

        Row {
            id: previewRow
            spacing: Theme.space_m + 20
            width: col.width

            RevealItem {
                revealIndex: 3
                width: (previewRow.width - Theme.space_m - 20) / 2
                height: slot1.height
                StreamPreviewCard {
                    id: slot1
                    cardWidth: (previewRow.width - Theme.space_m - 20) / 2
                    stream: 1
                }
            }
            RevealItem {
                revealIndex: 4
                width: (previewRow.width - Theme.space_m - 20) / 2
                height: slot2.height
                StreamPreviewCard {
                    id: slot2
                    cardWidth: (previewRow.width - Theme.space_m - 20) / 2
                    stream: 2
                }
            }
        }
    }

    // Shared stream card content: Enable stream, W/H, Aspect, Output mode
    // and the Apply/Preview buttons — all on one row in that order.
    component StreamRow: Row {
        id: row
        required property int stream
        width: parent.width
        spacing: Theme.space_s

        // Model -> field re-sync (same idiom as Sdr/Hdr): a config load (or any
        // stateChanged) pushes the model back into these widgets. The enable
        // switch + W/H/aspect/ambi are method-getter reads QML never re-evaluates
        // on its own, so they must be refreshed explicitly.
        function refresh() {
            if (!bridge)
                return
            enToggle.checked = bridge.streamEnabledProp(row.stream)
            wField.intValue = bridge.getInt(
                row.stream === 1 ? "input_target_w" : "input_target2_w")
            hField.intValue = bridge.getInt(
                row.stream === 1 ? "input_target_h" : "input_target2_h")
            var ai = aspectCombo.model.indexOf(
                bridge.getText(row.stream === 1 ? "aspect1" : "aspect2"))
            aspectCombo.currentIndex = ai >= 0 ? ai : 0
            var mi = ambiCombo.model.indexOf(
                bridge.getText(row.stream === 1 ? "ambi_mode1" : "ambi_mode2"))
            ambiCombo.currentIndex = mi >= 0 ? mi : 0
        }
        Connections {
            target: bridge
            enabled: bridge !== null
            function onStateChanged() { row.refresh() }
        }
        Component.onCompleted: row.refresh()

        AppToggle {
            id: enToggle
            anchors.verticalCenter: parent.verticalCenter
            label: bridge.L["Enable stream"]
            // checked is a pushed value refreshed in refresh() (config load /
            // stateChanged), not a once-evaluated method binding, so a loaded
            // on/off state and an out-of-band toggle both repaint the switch.
            onToggled: bridge.setStreamEnabled(row.stream, checked)
        }

        FieldLabel {
            text: "W"
            anchors.verticalCenter: parent.verticalCenter
        }
        IntField {
            id: wField
            anchors.verticalCenter: parent.verticalCenter
            keyName: row.stream === 1 ? "input_target_w" : "input_target2_w"
            onCommitted: bridge.setInt(keyName, value)
        }
        FieldLabel {
            text: "H"
            anchors.verticalCenter: parent.verticalCenter
        }
        IntField {
            id: hField
            anchors.verticalCenter: parent.verticalCenter
            keyName: row.stream === 1 ? "input_target_h" : "input_target2_h"
            onCommitted: bridge.setInt(keyName, value)
        }

        FieldLabel {
            text: bridge.L["Aspect"]
            anchors.verticalCenter: parent.verticalCenter
        }
        ChoiceCombo {
            id: aspectCombo
            anchors.verticalCenter: parent.verticalCenter
            implicitWidth: 92
            implicitHeight: 30
            model: [bridge.L["full"], bridge.L["16:9"], bridge.L["21:9"], bridge.L["4:3"], bridge.L["2.39:1"], bridge.L["2:1"]]
            onActivated: bridge.setStr(row.stream === 1 ? "aspect1" : "aspect2",
                                       String(model[currentIndex]))
        }

        FieldLabel {
            text: bridge.L["Output mode"]
            anchors.verticalCenter: parent.verticalCenter
        }
        ChoiceCombo {
            id: ambiCombo
            anchors.verticalCenter: parent.verticalCenter
            implicitWidth: 150
            implicitHeight: 30
            model: [bridge.L["Matrix"], bridge.L["Ambilight 3%"], bridge.L["Ambilight 6%"], bridge.L["Ambilight 9%"]]
            onActivated: bridge.setStr(row.stream === 1 ? "ambi_mode1" : "ambi_mode2",
                                       String(model[currentIndex]))
        }

        AppIconButton {
            anchors.verticalCenter: parent.verticalCenter
            iconName: "check"
            onClicked: bridge.applyResolution(row.stream)
            ToolTip.visible: hovered
            ToolTip.text: bridge.L["Apply"]
        }
        AppIconButton {
            anchors.verticalCenter: parent.verticalCenter
            iconName: "eye"
            active: bridge ? bridge.previewActive(row.stream) : false
            onClicked: bridge.togglePreview(row.stream)
            ToolTip.visible: hovered
            ToolTip.text: bridge.L["Preview"]
        }
    }
}
