// WLED Color panel (F4.1) — QML port of wled_color_window.py semantics:
// wheel = BASE color (hue = angle, saturation = radius, max channel 255),
// brightness bar = linear scale (final = base * bri / 255); RGB and HEX
// fields always show the FINAL color; typing/RGB/HEX sets the final color
// and redefines wheel + brightness (bri = max channel, (10,10,10) -> white
// center, bri 10). Empty/invalid input is ignored and restored on focus-out
// (Tk empty-value protection). Real-time sends via bridge.wledColorChange
// (throttled in wled_manager); overheat hint at r+g+b > 90 (Tk threshold).
import QtQuick
import QtQml
import QtQuick.Controls.Basic
import Spectr

AppCard {
    id: panel

    property string ip: ""
    cardWidth: 360
    title: bridge.L["Color"] + (ip !== "" ? " — " + ip : "")
    iconName: "palette"

    // base color (max channel = 255) + brightness; final = base * bri / 255
    // (hue/sat live on Wheel - ColorWheel is their single source)
    property int bri: 10
    property int baseR: 255
    property int baseG: 255
    property int baseB: 255
    property var defaultRGB: null
    readonly property int defR: defaultRGB ? defaultRGB.r : 10
    readonly property int defG: defaultRGB ? defaultRGB.g : 10
    readonly property int defB: defaultRGB ? defaultRGB.b : 10

    readonly property int finalR: Math.round(baseR * bri / 255.0)
    readonly property int finalG: Math.round(baseG * bri / 255.0)
    readonly property int finalB: Math.round(baseB * bri / 255.0)
    readonly property color finalColor: Qt.rgba(finalR / 255, finalG / 255,
                                                finalB / 255, 1)
    readonly property string hexText: "#"
        + (finalR < 16 ? "0" : "") + finalR.toString(16)
        + (finalG < 16 ? "0" : "") + finalG.toString(16)
        + (finalB < 16 ? "0" : "") + finalB.toString(16)

    function clamp255(v) { return Math.max(0, Math.min(255, Math.round(v))) }

    function hsvToRgb(hue, sat) {
        var hp = ((hue % 360) + 360) % 360 / 60
        var c = sat, x2 = c * (1 - Math.abs(hp % 2 - 1))
        var rp = 0, gp = 0, bp = 0
        if (hp < 1)      { rp = c; gp = x2 }
        else if (hp < 2) { rp = x2; gp = c }
        else if (hp < 3) { gp = c; bp = x2 }
        else if (hp < 4) { gp = x2; bp = c }
        else if (hp < 5) { rp = x2; bp = c }
        else           { rp = c; bp = x2 }
        // v = 1 for the BASE color (brightness is a separate scale)
        return [clamp255(rp * 255), clamp255(gp * 255), clamp255(bp * 255)]
    }
    function rgbToHs(r, g, b) {
        var rn = r / 255, gn = g / 255, bn = b / 255
        var mx = Math.max(rn, gn, bn), mn = Math.min(rn, gn, bn)
        var d = mx - mn
        if (d < 1e-6) return [0.0, 0.0]
        var sat = d / mx
        var hue = 0
        if (mx === rn) hue = 60 * (((gn - bn) / d) % 6)
        else if (mx === gn) hue = 60 * (((bn - rn) / d) + 2)
        else hue = 60 * (((rn - gn) / d) + 4)
        return [(hue + 360) % 360, sat]
    }

    function setBase() {
        var rgb = hsvToRgb(wheelCtl.hue, wheelCtl.sat)
        baseR = rgb[0]; baseG = rgb[1]; baseB = rgb[2]
    }
    // final color input -> wheel + brightness (Tk _apply_final_rgb)
    function applyFinal(r, g, b) {
        r = clamp255(r); g = clamp255(g); b = clamp255(b)
        var mx = Math.max(r, g, b)
        if (mx > 0) {
            baseR = clamp255(r * 255 / mx)
            baseG = clamp255(g * 255 / mx)
            baseB = clamp255(b * 255 / mx)
        } else {
            baseR = 255; baseG = 255; baseB = 255
        }
        bri = mx
        var hs = rgbToHs(baseR, baseG, baseB)
        if (hs[1] > 0.005) wheelCtl.hue = hs[0]
        wheelCtl.sat = hs[1]
        emit()
    }
    function emit() {
        if (ip !== "")
            bridge.wledColorChange(ip, finalR, finalG, finalB, bri)
    }
    function loadFromModule() {
        var st = bridge.wledColorState(ip)
        // Tk captures default_rgb at window creation (not live): keep the
        // first observed color as this panel's "Default".
        if (defaultRGB === null)
            defaultRGB = { r: st.r, g: st.g, b: st.b }
        applyFinal(st.r, st.g, st.b)
    }
    onIpChanged: if (ip !== "") loadFromModule()
    Component.onCompleted: if (ip !== "") loadFromModule()

    Column {
        width: parent.width
        spacing: Theme.space_s

        Row {
            // NOTE (fit): wheel 170 + bar 34 + fields 108 + 2*spacing_xl = 334,
            // fits AppCard availableWidth (360 - 2*space_m) - never overlaps
            // the card border.
            spacing: Theme.space_m
            Column {
                spacing: 2
                ColorWheel {
                    id: wheelCtl
                    width: 170
                    height: 170
                    onPicked: {
                        panel.setBase()
                        panel.emit()
                    }
                }
                FieldLabel { text: bridge.L["Color wheel — base"] }
            }
            Column {
                spacing: Theme.space_s
                // brightness bar: black (bottom) -> base color (top)
                Rectangle {
                    width: 34
                    height: 170
                    radius: Theme.radiusSm
                    border.width: 1
                    border.color: Theme.border
                    gradient: Gradient {
                        orientation: Gradient.Vertical
                        GradientStop { position: 0.0; color: Qt.rgba(panel.baseR / 255, panel.baseG / 255, panel.baseB / 255, 1) }
                        GradientStop { position: 1.0; color: "#000000" }
                    }
                    Rectangle {
                        // bri marker line
                        width: parent.width
                        height: 2
                        color: "#ffffff"
                        y: parent.height - 1 - panel.bri / 255 * (parent.height - 2)
                        Behavior on y { enabled: !briArea.pressed; NumberAnimation { duration: Theme.durFast } }
                    }
                    MouseArea {
                        id: briArea
                        anchors.fill: parent
                        cursorShape: Qt.CrossCursor
                        function pickY(py) {
                            panel.bri = Math.max(0, Math.min(255,
                                Math.round((1.0 - py / height) * 255)))
                            panel.emit()
                        }
                        onPressed: (mouse) => pickY(mouse.y)
                        onPositionChanged: (mouse) => {
                            if (pressed) pickY(mouse.y)
                        }
                    }
                }
                FieldLabel {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: bridge.L["Bri "] + panel.bri
                }
            }
            Column {
                width: 108
                spacing: Theme.space_xs
                Repeater {
                    model: [bridge.L["R"], bridge.L["G"], bridge.L["B"]]
                    Row {
                        required property string modelData
                        spacing: Theme.space_xs
                        readonly property int liveV: modelData === "R" ? panel.finalR
                                               : modelData === "G" ? panel.finalG
                                               : panel.finalB
                        Text {
                            width: 14
                            text: modelData
                            color: Theme.textMain
                            font.pixelSize: Theme.sizeBody
                            font.family: Theme.monoFamily
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        TextField {
                            id: chField
                            width: 64
                            text: String(parent.liveV)
                            color: Theme.textMain
                            font.pixelSize: Theme.sizeBody
                            font.family: Theme.monoFamily
                            selectByMouse: true
                            validator: IntValidator { bottom: 0; top: 255 }
                            anchors.verticalCenter: parent.verticalCenter
                            horizontalAlignment: Text.AlignHCenter
                            onAccepted: commit()
                            onEditingFinished: commit()
                            function commit() {
                                var v = parseInt(text)
                                if (isNaN(v)) { text = String(parent.liveV); return }
                                if (parent.modelData === "R")
                                    panel.applyFinal(v, panel.finalG, panel.finalB)
                                else if (parent.modelData === "G")
                                    panel.applyFinal(panel.finalR, v, panel.finalB)
                                else
                                    panel.applyFinal(panel.finalR, panel.finalG, v)
                            }
                            background: Rectangle {
                                radius: Theme.radiusSm
                                color: Theme.bg
                                border.width: 1
                                border.color: activeFocus ? Theme.accent : Theme.border
                            }
                        }
                        // mirror the final color while the user is not typing
                        // (empty-value protection: focus-out resyncs from state)
                        Binding {
                            target: chField
                            property: "text"
                            value: String(parent.liveV)
                            when: !chField.activeFocus
                        }
                    }
                }
                Row {
                    spacing: Theme.space_xs
                    Text {
                        text: "#"
                        color: Theme.textMain
                        font.pixelSize: Theme.sizeBody
                        font.family: Theme.monoFamily
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    TextField {
                        id: hexField
                        width: 86
                        text: panel.hexText.substring(1)
                        color: Theme.textMain
                        font.pixelSize: Theme.sizeBody
                        font.family: Theme.monoFamily
                        selectByMouse: true
                        anchors.verticalCenter: parent.verticalCenter
                        horizontalAlignment: Text.AlignHCenter
                        // keep the live mirror unless the user is inside the field
                        onActiveFocusChanged: if (!activeFocus)
                                                  text = panel.hexText.substring(1)
                        onAccepted: commit()
                        onEditingFinished: commit()
                        function commit() {
                            var t = text.trim().toUpperCase()
                            if (!/^[0-9A-F]{6}$/.test(t)) {
                                text = panel.hexText.substring(1)
                                return
                            }
                            panel.applyFinal(parseInt(t.substring(0, 2), 16),
                                             parseInt(t.substring(2, 4), 16),
                                             parseInt(t.substring(4, 6), 16))
                        }
                        background: Rectangle {
                            radius: Theme.radiusSm
                            color: Theme.bg
                            border.width: 1
                            border.color: activeFocus ? Theme.accent : Theme.border
                        }
                    }
                }
                // live swatch (final color preview, Tk PREVIEW)
                Rectangle {
                    width: 100
                    height: 26
                    radius: Theme.radiusSm
                    color: panel.finalColor
                    border.width: 1
                    border.color: Theme.border
                }
            }
        }

        // Tk parity: r+g+b > 90 shows the orange overheat hint
        FieldLabel {
            visible: (panel.finalR + panel.finalG + panel.finalB) > 90
            text: bridge.L["High static brightness may cause LED overheating"]
            color: Theme.warning
        }

        Grid {
            width: parent.width
            columns: 2
            rowSpacing: Theme.space_s
            columnSpacing: Theme.space_s
            AppButton {
                text: bridge.L["Apply"]
                variant: "primary"
                enabled: panel.ip !== ""
                width: (parent.width - parent.columnSpacing) / 2
                onClicked: panel.emit()
            }
            AppButton {
                text: bridge.L["Apply to all"]
                width: (parent.width - parent.columnSpacing) / 2
                onClicked: bridge.wledColorApplyAll(
                    panel.finalR, panel.finalG, panel.finalB, panel.bri)
            }
            AppButton {
                text: bridge.L["Default color"]
                enabled: panel.ip !== ""
                width: (parent.width - parent.columnSpacing) / 2
                onClicked: panel.applyFinal(panel.defR, panel.defG, panel.defB)
            }
            AppButton {
                text: bridge.L["Default to all"]
                enabled: panel.ip !== ""
                width: (parent.width - parent.columnSpacing) / 2
                onClicked: {
                    panel.applyFinal(panel.defR, panel.defG, panel.defB)
                    bridge.wledApplyDefaultRGB(panel.defR, panel.defG,
                                               panel.defB, panel.ip)
                }
            }
        }
    }
}
