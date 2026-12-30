// Page 9 — Power / Temperatures (4.4.2 p.9, F3.3): two browser tabs (K9).
// Metrics: live A/W per stream (NumberTicker KPI row) above a full-width
// embedded ThermalMap (K10 — the same thermal_colormap canvas the floating
// Tk Temp Map window draws). The Qt-side floating map window and its button
// were retired on request; the map lives only in the page.
// Settings: the ex-led_settings_window rebuilt section-for-section (Crystal
// Current / Driver IC / Voltage / Efficiency / Losses / Power Limit /
// Density / Environment / Temp Map / Overheat Protection / Current Values),
// all live-apply with no Save (Tk parity — the values are plain dicts read
// by the worker loops; gui/led_settings_window.py is the structure source).
import QtQuick
import Spectr

Item {
    id: page

    property string pageId: "power"
    property string headline: bridge.L["Power"]
    property string phase: "3"

    property string activeTab: bridge ? bridge.getTab("power", "metrics") : "metrics"
    property int stream: 1
    property var status: ({})
    // cached metrics snapshot (Info.qml pattern): KPI bindings read page.m,
    // immune to the bridge-null teardown race
    property var m: bridge ? bridge.metrics : ({})
    property var watts: []
    property var temps: []

    Connections {
        target: bridge
        enabled: bridge !== null
        function onMetricsChanged() {
            page.status = bridge.ledStatus(page.stream)
            var p = bridge.metrics
            page.m = p
            var w = page.stream === 1 ? (p.watts1 ?? 0) : (p.watts2 ?? 0)
            var t = page.stream === 1 ? (p.maxTemp1 ?? 0) : (p.maxTemp2 ?? 0)
            var ws = page.watts.slice(-89); ws.push(w); page.watts = ws
            var ts = page.temps.slice(-89); ts.push(t); page.temps = ts
        }
    }
    Component.onCompleted: {
        page.activeTab = bridge.getTab("power", "metrics")
        page.status = bridge.ledStatus(page.stream)
    }
    function selectTab(id) {
        page.activeTab = id
        bridge.setTab("power", id)
    }
    function setStream(s) {
        page.stream = s
        page.status = bridge.ledStatus(s)
        page.watts = []
        page.temps = []
    }

    // F6.2 hot-swap contract: the floating Temp Map window was retired —
    // a thermal_fN restore token lands on the embedded map instead (the
    // token only picks the stream; the Tk window state has no Qt float)
    function openSwapFloat(token) {
        var n = parseInt(token.slice(-1), 10)
        if (n === 1 || n === 2) { if (page.stream !== n) page.setStream(n); return true }
        return false
    }
    function suspendSwapFloats() { }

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
                height: 36
                AppTabBar {
                    model: [bridge.L["Metrics"], bridge.L["Settings"]]
                    currentIndex: page.activeTab === "settings" ? 1 : 0
                    onCurrentIndexChanged:
                        selectTab(currentIndex === 1 ? "settings" : "metrics")
                }
            }

            // -------------------------------------------------- Metrics tab
            RevealItem {
                visible: page.activeTab === "metrics"
                revealIndex: 1
                width: parent.width
                height: metricsColumn.height
                Column {
                    id: metricsColumn
                    width: parent.width
                    spacing: Theme.space_m + 20
                    visible: page.activeTab === "metrics"

                    // D5 hero-KPI row (hero type + accent wash per stat).
                    // Explicit items: a Repeater over a mutating model would
                    // rebuild the tickers on every metrics tick (flicker).
                    Row {
                        spacing: Theme.space_m
                        MetricStat {
                            width: (col.width - Theme.space_m * 3) / 4
                            label: bridge.L["Load"]
                            unit: "W"
                            decimals: 1
                            iconName: "bolt"
                            accent: Theme.success
                            sparkSeries: page.watts
                            value: (page.stream === 1 ? page.m.watts1
                                                      : page.m.watts2) ?? 0
                        }
                        MetricStat {
                            width: (col.width - Theme.space_m * 3) / 4
                            label: bridge.L["Current"]
                            unit: "A"
                            decimals: 2
                            iconName: "power"
                            accent: Theme.accent
                            value: (page.stream === 1 ? page.m.amps1
                                                      : page.m.amps2) ?? 0
                        }
                        MetricStat {
                            width: (col.width - Theme.space_m * 3) / 4
                            label: bridge.L["Max temp"]
                            unit: "°C"
                            decimals: 1
                            iconName: "thermometer"
                            accent: (page.status.tNowMax ?? 0) > 70
                                    ? Theme.error : Theme.warning
                            sparkSeries: page.temps
                            sparkFloor: 15
                            value: page.status.tNowMax ?? 0
                        }
                        MetricStat {
                            width: (col.width - Theme.space_m * 3) / 4
                            label: bridge.L["LEDs"]
                            decimals: 0
                            iconName: "led-strip"
                            accent: Theme.accent
                            value: (page.stream === 1 ? page.m.leds1
                                                      : page.m.leds2) ?? 0
                        }
                    }

                    // thermal map takes the whole block (the old half-width
                    // Consumption card was removed on request; its series
                    // still feed the KPI tickers above)
                    RevealItem {
                        revealIndex: 0
                        width: parent.width
                        height: mapCard.height
                        AppCard {
                            id: mapCard
                            title: bridge.L["Thermal map (embedded)"]
                            iconName: "thermometer"
                            cardWidth: col.width
                            Column {
                                width: parent.width
                                spacing: Theme.space_s
                                AppSegmented {
                                    width: 220
                                    model: [bridge.L["Stream 1"], bridge.L["Stream 2"]]
                                    currentIndex: page.stream - 1
                                    onSelected: (i) => page.setStream(i + 1)
                                }
                                ThermalView {
                                    id: embeddedMap
                                    width: parent.width
                                    stream: page.stream
                                }
                                AppButton {
                                    text: bridge.L["Reset (cool down)"]
                                    onClicked: bridge.resetThermal(page.stream)
                                }
                            }
                        }
                    }
                }
            }

            // ------------------------------------------------- Settings tab
            // Tk parity with led_settings_window.py: one stacked section per
            // LabelFrame, identical fields / controls / order, live-apply.
            RevealItem {
                visible: page.activeTab === "settings"
                revealIndex: 1
                width: parent.width
                height: lsColumn.height
                Column {
                    id: lsColumn
                    width: parent.width
                    spacing: Theme.space_m + 20
                    visible: page.activeTab === "settings"

                    // Tk opens one LED-settings window per stream; the tab
                    // covers both through the shared page.stream
                    AppSegmented {
                        width: 220
                        model: [bridge.L["Stream 1"], bridge.L["Stream 2"]]
                        currentIndex: page.stream - 1
                        onSelected: (i) => page.setStream(i + 1)
                    }

                    LedSettingsSet { stream: page.stream }
                }
            }
        }
    }

    // one live-apply numeric field: label + decimal entry (Tk add_fields)
    component NumField: Row {
        id: nf
        required property string label
        required property int stream
        required property string key
        spacing: Theme.space_s
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: nf.label
            color: Theme.textDim
            font.pixelSize: Theme.sizeBody
            font.family: Theme.fontFamily
        }
        DecField {
            id: nfDec
            width: 90
            anchors.verticalCenter: parent.verticalCenter
            decValue: bridge.ledSettingReal(nf.stream, nf.key)
            onCommitted: bridge.setLedSettingReal(nf.stream, nf.key, value)
        }
        // config load re-writes LED settings on the Python side: re-read so the
        // field shows the loaded value (DecField guards its own text on focus).
        Connections {
            target: bridge
            enabled: bridge !== null
            function onStateChanged() {
                nfDec.decValue = bridge.ledSettingReal(nf.stream, nf.key)
            }
        }
    }

    // status caption under a section toggle (Tk green/dim status label)
    component StatusLine: Text {
        id: sl
        required property string onText
        required property string offText
        required property bool isOn
        width: parent.width
        wrapMode: Text.WordWrap
        text: sl.isOn ? sl.onText : sl.offText
        color: sl.isOn ? Theme.success : Theme.textDim
        font.pixelSize: Theme.sizeBody - 1
        font.family: Theme.fontFamily
    }

    // per-stream LED settings (Tk parity: gui/led_settings_window.py —
    // identical sections, fields, controls and order, all live-apply)
    component LedSettingsSet: Column {
        id: ls
        required property int stream
        width: parent.width
        spacing: Theme.space_m + 20

        function rget(key) { return bridge.ledSettingReal(ls.stream, key) }
        function rset(key, v) { bridge.setLedSettingReal(ls.stream, key, v) }
        function bget(key) { return bridge.ledSettingBool(ls.stream, key) }
        function bset(key, v) { bridge.setLedSettingBool(ls.stream, key, v) }

        property real voltageV: rget("led_voltage")
        property real zoneSize: rget("overheat_zone_size")
        property real floorTempC: rget("overheat_floor_temp_c")

        // user toggles break their initial bindings, and a config load rewrites
        // LED settings on the Python side: re-read every control from the model.
        function syncToggles() {
            plToggle.checked = bget("power_limit_enabled")
            plSeg.currentIndex = bget("power_limit_smooth") ? 1 : 0
            plWattsDec.decValue = rget("power_limit_w")
            tmToggle.checked = bget("temp_map_enabled")
            ohToggle.checked = bget("overheat_enabled")
            voltageV = rget("led_voltage")
            zoneSize = rget("overheat_zone_size")
            floorTempC = rget("overheat_floor_temp_c")
        }
        onStreamChanged: syncToggles()
        Connections {
            target: bridge
            enabled: bridge !== null
            function onStateChanged() { ls.syncToggles() }
        }
        Component.onCompleted: syncToggles()

        // ---- Crystal Current (mA): Red / Green / Blue ----
        AppCard {
            title: bridge.L["Crystal Current (mA)"]
            cardWidth: ls.width
            Row {
                spacing: Theme.space_m
                Repeater {
                    model: [
                        { key: "r_ma", label: bridge.L["Red"] },
                        { key: "g_ma", label: bridge.L["Green"] },
                        { key: "b_ma", label: bridge.L["Blue"] }
                    ]
                    NumField {
                        required property var modelData
                        label: modelData.label
                        stream: ls.stream
                        key: modelData.key
                    }
                }
            }
        }

        // ---- LED Driver IC (mA): controller consumption per LED ----
        AppCard {
            title: bridge.L["LED Driver IC (mA)"]
            cardWidth: ls.width
            NumField {
                label: bridge.L["Consumption per LED"]
                stream: ls.stream
                key: "mcu_ma"
            }
        }

        // ---- LED Voltage: live 3.0 … 5.2 V slider ----
        AppCard {
            title: bridge.L["LED Voltage"]
            iconName: "power"
            cardWidth: ls.width
            Row {
                width: parent.width
                spacing: Theme.space_s
                FieldLabel {
                    text: bridge.L["LED supply voltage"]
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    width: 44
                    anchors.verticalCenter: parent.verticalCenter
                    horizontalAlignment: Text.AlignRight
                    text: ls.voltageV.toFixed(1) + " V"
                    color: Theme.accent
                    font.pixelSize: Theme.sizeBody - 1
                    font.family: Theme.monoFamily
                }
                AppSlider {
                    width: Math.max(140, parent.width - 280)
                    anchors.verticalCenter: parent.verticalCenter
                    from: 3.0; to: 5.2; stepSize: 0.1
                    value: ls.voltageV
                    onMoved: {
                        ls.rset("led_voltage", value)
                        ls.voltageV = value
                    }
                }
            }
        }

        // ---- Crystal Efficiency (%): Red / Green / Blue ----
        AppCard {
            title: bridge.L["Crystal Efficiency (%)"]
            cardWidth: ls.width
            Row {
                spacing: Theme.space_m
                Repeater {
                    model: [
                        { key: "eff_r_pct", label: bridge.L["Red"] },
                        { key: "eff_g_pct", label: bridge.L["Green"] },
                        { key: "eff_b_pct", label: bridge.L["Blue"] }
                    ]
                    NumField {
                        required property var modelData
                        label: modelData.label
                        stream: ls.stream
                        key: modelData.key
                    }
                }
            }
        }

        // ---- Losses: PSU + wires ----
        AppCard {
            title: bridge.L["Losses"]
            cardWidth: ls.width
            NumField {
                label: bridge.L["PSU and wire losses, %"]
                stream: ls.stream
                key: "loss_pct"
            }
        }

        // ---- Thermal Model: substrate / surface / calibration ----
        AppCard {
            title: bridge.L["Thermal Model (Temp Map)"]
            cardWidth: ls.width
            Column {
                width: parent.width
                spacing: Theme.space_s
                Repeater {
                    model: [
                        { key: "substrate_mm",
                          label: bridge.L["Substrate thickness, mm"] },
                        { key: "thermal_emissivity",
                          label: bridge.L["Surface emissivity (0.1...1.0)"] },
                        { key: "thermal_convection_front_pct",
                          label: bridge.L["Front side convection, % (0...100)"] },
                        { key: "thermal_convection_back_pct",
                          label: bridge.L["Back side convection, % (0...100)"] },
                        { key: "thermal_radiation_front_pct",
                          label: bridge.L["Front side radiation, % (0...100)"] },
                        { key: "thermal_radiation_back_pct",
                          label: bridge.L["Back side radiation, % (0...100)"] },
                        { key: "thermal_convection_mult",
                          label: bridge.L["Convection multiplier"] },
                        { key: "thermal_radiation_mult",
                          label: bridge.L["Radiation multiplier"] }
                    ]
                    NumField {
                        required property var modelData
                        label: modelData.label
                        stream: ls.stream
                        key: modelData.key
                    }
                }
            }
        }

        // ---- Power Limit: mode + W limit + on/off + status ----
        AppCard {
            title: bridge.L["Power Limit"]
            iconName: "bolt"
            cardWidth: ls.width
            Row {
                width: parent.width
                spacing: Theme.space_m
                FieldLabel {
                    id: plModeLbl
                    text: bridge.L["Mode"]
                    anchors.verticalCenter: parent.verticalCenter
                }
                AppSegmented {
                    id: plSeg
                    anchors.verticalCenter: parent.verticalCenter
                    width: 190
                    model: [bridge.L["Fast"], bridge.L["Smooth"]]
                    currentIndex: ls.bget("power_limit_smooth") ? 1 : 0
                    onSelected: (i) => bridge.setPowerLimitMode(ls.stream,
                                                         i === 1 ? "smooth" : "fast")
                }
                Item {
                    width: Math.max(0, parent.width - plModeLbl.implicitWidth
                                          - plLimitLbl.implicitWidth - 190 - 90
                                          - 4 * Theme.space_m)
                    height: 1
                }
                FieldLabel {
                    id: plLimitLbl
                    text: bridge.L["Limit (W)"]
                    anchors.verticalCenter: parent.verticalCenter
                }
                DecField {
                    id: plWattsDec
                    width: 90
                    anchors.verticalCenter: parent.verticalCenter
                    decValue: ls.rget("power_limit_w")
                    onCommitted: ls.rset("power_limit_w", value)
                }
            }
            AppToggle {
                id: plToggle
                label: bridge.L["Power Limit"]
                checked: ls.bget("power_limit_enabled")
                onToggled: ls.bset("power_limit_enabled", checked)
            }
            StatusLine {
                isOn: plToggle.checked
                onText: bridge.L["Brightness drops automatically when the power limit is exceeded"]
                offText: bridge.L["Power limiting is disabled"]
            }
        }

        // ---- LED Density: width / height ----
        AppCard {
            title: bridge.L["LED Density"]
            cardWidth: ls.width
            Row {
                spacing: Theme.space_m
                NumField {
                    label: bridge.L["Along width (LED/m)"]
                    stream: ls.stream
                    key: "density_w"
                }
                NumField {
                    label: bridge.L["Along height (LED/m)"]
                    stream: ls.stream
                    key: "density_h"
                }
            }
        }

        // ---- Environment: ambient air temperature ----
        AppCard {
            title: bridge.L["Environment"]
            cardWidth: ls.width
            NumField {
                label: bridge.L["Air temperature (°C)"]
                stream: ls.stream
                key: "ambient_c"
            }
        }

        // ---- Temp Map: background calculation on/off ----
        AppCard {
            title: bridge.L["Temp Map"]
            iconName: "thermometer"
            cardWidth: ls.width
            AppToggle {
                id: tmToggle
                label: bridge.L["Calculation"]
                checked: ls.bget("temp_map_enabled")
                onToggled: ls.bset("temp_map_enabled", checked)
            }
            StatusLine {
                isOn: tmToggle.checked
                onText: bridge.L["Background heat simulation is running"]
                offText: bridge.L["Background heat simulation is paused"]
            }
        }

        // ---- Overheat Protection: toggle + temps + zone/floor sliders ----
        AppCard {
            title: bridge.L["Overheat Protection"]
            iconName: "flame"
            cardWidth: ls.width
            AppToggle {
                id: ohToggle
                label: bridge.L["Overheat Protection"]
                checked: ls.bget("overheat_enabled")
                onToggled: ls.bset("overheat_enabled", checked)
            }
            Row {
                spacing: Theme.space_m
                NumField {
                    label: bridge.L["Dimming starts at (°C)"]
                    stream: ls.stream
                    key: "overheat_max_temp_c"
                }
                NumField {
                    label: bridge.L["Min brightness (%)"]
                    stream: ls.stream
                    key: "overheat_min_pct"
                }
            }
            Row {
                width: parent.width
                spacing: Theme.space_s
                FieldLabel {
                    text: bridge.L["Zone size (LEDs/zone)"]
                    anchors.verticalCenter: parent.verticalCenter
                }
                AppSlider {
                    width: Math.max(140, parent.width - 320)
                    anchors.verticalCenter: parent.verticalCenter
                    from: 1; to: 10
                    stepSize: 1
                    value: ls.zoneSize
                    onMoved: {
                        ls.rset("overheat_zone_size", Math.round(value))
                        ls.zoneSize = Math.round(value)
                    }
                }
                Text {
                    width: 44
                    anchors.verticalCenter: parent.verticalCenter
                    horizontalAlignment: Text.AlignRight
                    text: Math.round(ls.zoneSize) + "×" + Math.round(ls.zoneSize)
                    color: Theme.textMain
                    font.pixelSize: Theme.sizeBody - 1
                    font.family: Theme.monoFamily
                }
            }
            Row {
                width: parent.width
                spacing: Theme.space_s
                FieldLabel {
                    text: bridge.L["Min brightness at (°C)"]
                    anchors.verticalCenter: parent.verticalCenter
                }
                AppSlider {
                    width: Math.max(140, parent.width - 320)
                    anchors.verticalCenter: parent.verticalCenter
                    from: 40; to: 75
                    stepSize: 1
                    value: ls.floorTempC
                    onMoved: {
                        ls.rset("overheat_floor_temp_c", Math.round(value))
                        ls.floorTempC = Math.round(value)
                    }
                }
                Text {
                    width: 44
                    anchors.verticalCenter: parent.verticalCenter
                    horizontalAlignment: Text.AlignRight
                    text: Math.round(ls.floorTempC) + " °C"
                    color: Theme.textMain
                    font.pixelSize: Theme.sizeBody - 1
                    font.family: Theme.monoFamily
                }
            }
            StatusLine {
                isOn: ohToggle.checked
                onText: bridge.L["Reads the zone temperatures from the live Temp Map: brightness ramps LINEARLY from 100 % (at the \"starts at\" temperature) down to the minimum allowed value (at the \"min at\" temperature). Zone size — LED block per zone (1 = 1×1 pixel). No dimming while the map is still cold"]
                offText: bridge.L["Overheat protection is disabled"]
            }
        }

        // ---- Current Values: live readout (Tk _poll equivalent) ----
        AppCard {
            title: bridge.L["Current Values"]
            cardWidth: ls.width
            Text {
                width: parent.width
                color: ls.readoutColor()
                font.pixelSize: Theme.sizeBody
                font.family: Theme.monoFamily
                text: ls.readoutText()
            }
        }

        // readout text / color mirror Tk _poll: updates on every metrics tick
        function readoutText() {
            var leds = (page.stream === 1 ? page.m.leds1 : page.m.leds2) ?? 0
            if (!(leds > 0)) return bridge.L["Stream is off or has no WLED modules"]
            var amps = (page.stream === 1 ? page.m.amps1 : page.m.amps2) ?? 0
            var watts = (page.stream === 1 ? page.m.watts1 : page.m.watts2) ?? 0
            var st = page.status
            var text = "LED:     " + leds + "\n"
                     + "Current: " + amps.toFixed(2) + " A\n"
                     + "Power:   " + watts.toFixed(2) + " W (incl. losses)"
            if (ls.bget("power_limit_enabled") && (st.plActive ?? false)) {
                text += "\nPwrLmt:  ACTIVE — brightness ×"
                      + (st.plFactor ?? 1).toFixed(3)
            }
            if (ls.bget("overheat_enabled") && (st.hasStats ?? false)) {
                text += (st.ohActive ?? false)
                      ? ("\nOverheat: ACTIVE — map T_max "
                         + (st.tNowMax ?? 0).toFixed(1) + "°C, "
                         + (st.zonesDimmed ?? 0) + " zone(s) dimmed, min ×"
                         + (st.gMinActual ?? 1).toFixed(2)
                         + " (ramp " + Math.round(st.tLimit ?? 0)
                         + "°C → " + Math.round(st.tFloor ?? 0) + "°C)")
                      : ("\nOverheat: OK — map T_max "
                         + (st.tNowMax ?? 0).toFixed(1) + "°C ≤ "
                         + Math.round(st.tLimit ?? 0) + "°C (ramp → "
                         + Math.round(st.tFloor ?? 0) + "°C)")
            }
            return text
        }
        function readoutColor() {
            var leds = (page.stream === 1 ? page.m.leds1 : page.m.leds2) ?? 0
            if (!(leds > 0)) return Theme.textDim
            var st = page.status
            if (ls.bget("power_limit_enabled") && (st.plActive ?? false)) {
                return Theme.warning
            }
            if (ls.bget("overheat_enabled") && (st.ohActive ?? false)) {
                return Theme.warning
            }
            return Theme.success
        }
    }
}
