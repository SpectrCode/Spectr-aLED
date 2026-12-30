// Thermal zone map canvas (K10): renders image://thermal/<stream> served by
// ThermalHost (the same thermal_colormap math as the Tk Temp Map window).
// Bilinear smoothing matches the Tk Image.BILINEAR resize (F4.4). Legend
// gradient ambient -> 70 C with a white "over 70" marker (Tk parity).
// Hover over the map shows the zone temperature (F4.4 tooltip).
import QtQuick
import QtQuick.Controls.Basic
import Spectr

Item {
    id: view

    required property int stream
    property int frameId: 0
    property var stats: ({})

    // physical screen aspect (w/h) straight from the model's sheet size
    // (width_m/height_m) — the same "Sheet w x h cm" the Tk window shows;
    // 120x68 cm -> 120:68, 100x100 LEDs at density 100x100 -> 1:1
    readonly property real screenAspect: {
        var a = view.stats.aspect ?? 0
        if (a > 0) return a
        var nx = view.stats.nx ?? 0
        var ny = view.stats.ny ?? 0
        if (!(nx > 0) || !(ny > 0)) return 16 / 9
        return nx / ny
    }

    implicitHeight: canvas.height + 46

    Connections {
        target: bridge
        enabled: bridge !== null
        function onThermalChanged() { if (view.visible) view.refetch() }
    }
    Connections {
        target: bridge
        enabled: bridge !== null
        function onMetricsChanged() { if (view.visible) view.refetch() }
    }
    function refetch() {
        if (bridge) {
            view.frameId = bridge.thermalFrameId(view.stream)
            view.stats = bridge.thermalStats(view.stream)
        }
    }
    onStreamChanged: refetch()
    Component.onCompleted: {
        if (bridge) bridge.thermalViewActive(true)
        refetch()
    }
    Component.onDestruction: if (bridge) bridge.thermalViewActive(false)

    Rectangle {
        id: canvas
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        // map follows the LED-screen shape instead of a fixed strip
        // (screenAspect is width/height, so height = width / aspect)
        height: Math.round(Math.min(1400, Math.max(120,
                                                   width / view.screenAspect)))
        radius: Theme.radiusSm
        color: "#000000"
        border.width: 1
        border.color: Theme.border
        clip: true

        Image {
            id: img
            anchors.fill: parent
            anchors.margins: 1
            // the canvas carries the physical sheet aspect; grid cells are
            // dx x dy meter rectangles, so stretching the grid to fill the
            // canvas is the physically correct display (no letterbox)
            fillMode: Image.Stretch
            cache: false
            // bilinear upscaling of the coarse zone grid == Tk BILINEAR
            smooth: true
            source: view.frameId > 0
                    ? "image://thermal/" + view.stream + "?n=" + view.frameId
                    : ""
            visible: view.frameId > 0
        }
        Text {
            anchors.centerIn: parent
            visible: img.source === ""
            text: bridge.L["Thermal model not running"]
            color: Theme.textDim
            font.pixelSize: Theme.sizeBody
            font.family: Theme.fontFamily
        }
        // max-temp readout over the canvas (Tk stats label equivalent)
        Rectangle {
            visible: img.source !== ""
            anchors.top: parent.top
            anchors.right: parent.right
            anchors.margins: 6
            width: mtText.implicitWidth + 12
            height: mtText.implicitHeight + 8
            radius: Theme.radiusPill
            color: Theme.bgElevated
            border.width: 1
            border.color: (view.stats.max ?? 0) > 70 ? Theme.error : Theme.border
            Text {
                id: mtText
                anchors.centerIn: parent
                text: bridge.L["max "] + (view.stats.max ?? 0).toFixed(1) + " C"
                color: (view.stats.max ?? 0) > 70 ? Theme.error : Theme.textMain
                font.pixelSize: Theme.sizeBody - 1
                font.family: Theme.monoFamily
            }
        }

        // F4.4: hover zone -> temperature readout. Shown ONLY while the
        // cursor is on the map and pinned to the cursor position; the value
        // is the zone cell under the pointer (bridge.thermalZoneTemp).
        // MouseArea position (same pattern as ColorWheel/MappingEditor) —
        // HoverHandler.point does not deliver live coordinates here, which
        // pinned the readout to one static cell.
        MouseArea {
            id: hover
            anchors.fill: parent
            enabled: img.visible
            acceptedButtons: Qt.NoButton
            hoverEnabled: true
            onPositionChanged: (mouse) => view.updateHover(Qt.point(mouse.x, mouse.y))
            onEntered: view.updateHover(Qt.point(mouseX, mouseY))
            // stale value must not flash for one frame when re-entering
            onContainsMouseChanged: if (!containsMouse) view.hoverTemp = -1.0
        }
    }

    // cursor-following temperature box (sibling of the clipped canvas so
    // it can render over the map edge without being cut off)
    Rectangle {
        id: hoverBox
        z: 20
        visible: hover.containsMouse && view.hoverTemp >= 0
        readonly property point cursor: hover.mapToItem(view, hover.mouseX, hover.mouseY)
        width: hoverText.implicitWidth + 14
        height: hoverText.implicitHeight + 8
        // prefer bottom-right of the cursor; flip to the other side near
        // the map edges so the box stays fully inside the canvas
        x: cursor.x + 14 + width <= view.width ? cursor.x + 14
           : Math.max(2, cursor.x - width - 10)
        y: cursor.y + 16 + height <= canvas.height ? cursor.y + 16
           : Math.max(2, cursor.y - height - 10)
        radius: Theme.radiusPill
        color: "#000000"
        border.width: 1
        border.color: Theme.border
        Text {
            id: hoverText
            anchors.centerIn: parent
            text: view.hoverTemp >= 0 ? view.hoverTemp.toFixed(1) + " C" : ""
            color: view.hoverTemp > 70 ? Theme.error : Theme.textMain
            font.pixelSize: Theme.sizeBody - 1
            font.family: Theme.monoFamily
        }
    }

    property real hoverTemp: -1.0

    // map canvas point -> grid cell -> bridge temperature (the image is
    // stretched to fill the canvas minus its 1 px border)
    function updateHover(pt) {
        if (!img.visible || img.sourceSize.width <= 0) { hoverTemp = -1.0; return }
        var iw = canvas.width - 2
        var ih = canvas.height - 2
        var ix = pt.x - 1
        var iy = pt.y - 1
        if (ix < 0 || iy < 0 || ix >= iw || iy >= ih) { hoverTemp = -1.0; return }
        var gx = Math.floor(ix / iw * img.sourceSize.width)
        var gy = Math.floor(iy / ih * img.sourceSize.height)
        hoverTemp = bridge.thermalZoneTemp(view.stream, gx, gy)
    }

    // legend: ambient -> 70 C, white tip = overheat (Tk legend parity)
    Rectangle {
        id: legend
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: canvas.bottom
        anchors.topMargin: Theme.space_s
        height: 8
        radius: 4
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0.0; color: "#180033" }
            GradientStop { position: 0.35; color: "#7a1f7a" }
            GradientStop { position: 0.65; color: "#c8481a" }
            GradientStop { position: 0.9; color: "#f2c032" }
            GradientStop { position: 1.0; color: "#ffffff" }
        }
    }
    Row {
        anchors.top: legend.bottom
        anchors.topMargin: 2
        anchors.left: parent.left
        anchors.right: parent.right
        spacing: Theme.space_xs
        FieldLabel { text: bridge.L["min "] + (view.stats.min ?? 0).toFixed(0) + " C" }
        Item { width: Math.max(10, legend.width - 320); height: 1 }
        FieldLabel {
            text: (view.stats.over70 ?? 0) > 0
                  ? ">70 C: " + view.stats.over70 + " cl." : "grid "
                    + (view.stats.nx ?? 0) + "x" + (view.stats.ny ?? 0)
        }
    }
}
