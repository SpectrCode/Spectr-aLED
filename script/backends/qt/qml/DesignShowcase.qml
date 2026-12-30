// DESIGN SYSTEM SHOWCASE - internal proof of Phase 1 (roadmap F1.5).
// Zero emoji (C7): everything is text + SVG icons from the generated set.
import QtQuick
import QtQuick.Window
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Spectr

ApplicationWindow {
    id: win

    width: 1180
    height: 800
    minimumWidth: 980
    minimumHeight: 600
    visible: true
    title: "Spectr aLED - Design System Preview"
    color: Theme.bg

    readonly property int cols: 3
    property bool lightMode: Application.styleHints.colorScheme === Qt.ColorScheme.Light
    property int demoNits: 0
    // theme flip is applied by the Python host (QML QStyleHints slots are
    // not exposed in type info; reading colorScheme is the verified binding, V4)
    signal themeRequested(bool dark)

    background: Rectangle {
        color: Theme.bg
        Behavior on color { ColorAnimation { duration: Theme.durSlow } }
    }

    // nits demo ticker
    Timer {
        interval: 900
        running: true
        repeat: true
        onTriggered: win.demoNits = Math.round(180 + 900 * Math.random())
    }

    header: ToolBar {
        height: 52
        background: Rectangle { color: Theme.bgElevated; border.width: 1; border.color: Theme.border }
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: Theme.space_l
            anchors.rightMargin: Theme.space_l
            spacing: Theme.space_s

            AppIcon { name: "bolt"; size: 22; color: Theme.accent }
            Text {
                text: "Spectr aLED - Design System"
                color: Theme.textMain
                font.pixelSize: 16
                font.family: Theme.fontFamily
                font.weight: Font.DemiBold
            }
            Item { Layout.fillWidth: true }
            AppBadge { tone: "success"; text: "Phase 1"; pulse: true }
            AppSegmented {
                id: themeSeg
                Layout.preferredWidth: 180
                model: ["Dark", "Light"]
                currentIndex: win.lightMode ? 1 : 0
                onSelected: (i) => win.themeRequested(i === 0)
            }
        }
    }


    Flickable {
        anchors.fill: parent
        contentHeight: grid.height + Theme.space_xl * 2
        clip: true
        ScrollBar.vertical: AppScrollBar {}

        GridLayout {
            id: grid
            x: Theme.space_xl
            y: Theme.space_xl
            width: parent.width - Theme.space_xl * 2
            columns: win.cols
            columnSpacing: Theme.space_l
            rowSpacing: Theme.space_l

            // ------------------------------------------------ sliders card
            AppCard {
                Layout.fillWidth: true
                title: "Sliders"
                iconName: "sliders"
                cardWidth: 340
                Column {
                    spacing: Theme.space_m
                    width: parent.width
                    RowLayout {
                        width: parent.width
                        Text { text: "Brightness"; color: Theme.textDim; font.pixelSize: Theme.sizeBody; font.family: Theme.fontFamily }
                        Item { Layout.fillWidth: true }
                        AppSlider { id: s1; from: 0; to: 255; value: 200; Layout.preferredWidth: 170 }
                        NumberTicker { value: s1.value; decimals: 0 }
                    }
                    RowLayout {
                        width: parent.width
                        Text { text: "Gamma"; color: Theme.textDim; font.pixelSize: Theme.sizeBody; font.family: Theme.fontFamily }
                        Item { Layout.fillWidth: true }
                        AppSlider { id: s2; from: 0.1; to: 3.0; value: 1.8; Layout.preferredWidth: 170 }
                        NumberTicker { value: s2.value; decimals: 2 }
                    }
                    RowLayout {
                        width: parent.width
                        Text { text: "Disabled"; color: Theme.textDim; font.pixelSize: Theme.sizeBody; font.family: Theme.fontFamily }
                        Item { Layout.fillWidth: true }
                        AppSlider { enabled: false; value: 0.5; Layout.preferredWidth: 170 }
                    }
                }
            }

            // ------------------------------------------------ toggles/segments
            AppCard {
                Layout.fillWidth: true
                title: "Toggles & Segments"
                iconName: "power"
                Column {
                    spacing: Theme.space_m
                    width: parent.width
                    AppToggle { label: "Tone mapping"; checked: true }
                    AppToggle { label: "Calibration"; checked: false }
                    AppToggle { label: "Disabled"; enabled: false }
                    AppSegmented {
                        width: parent.width
                        model: ["Mono", "RGB"]
                    }
                    AppSegmented {
                        width: parent.width
                        model: ["Stream 1", "Stream 2"]
                        currentIndex: 1
                    }
                }
            }

            // ------------------------------------------------ badges + ticker
            AppCard {
                Layout.fillWidth: true
                title: "Live telemetry"
                iconName: "gauge"
                Column {
                    spacing: Theme.space_s
                    width: parent.width
                    Flow {
                        width: parent.width
                        spacing: 6
                        AppBadge { tone: "success"; text: "Active"; pulse: true }
                        AppBadge { tone: "accent"; text: "Online" }
                        AppBadge { tone: "warning"; text: "Stub" }
                        AppBadge { tone: "error"; text: "Overheat" }
                        AppBadge { tone: "neutral"; text: "Offline" }
                    }
                    RowLayout {
                        width: parent.width
                        Text { text: "Peak nits"; color: Theme.textDim; font.pixelSize: Theme.sizeBody }
                        Item { Layout.fillWidth: true }
                        NumberTicker { value: win.demoNits; font.pixelSize: 22; color: Theme.accent }
                    }
                    RowLayout {
                        width: parent.width
                        Text { text: "Capture FPS"; color: Theme.textDim; font.pixelSize: Theme.sizeBody }
                        Item { Layout.fillWidth: true }
                        NumberTicker { value: win.demoNits / 17; decimals: 1; color: Theme.success }
                    }
                }
            }

            // ------------------------------------------------ tabs (browser)
            AppCard {
                Layout.fillWidth: true
                title: "Browser tabs"
                iconName: "monitor"
                Column {
                    spacing: 0
                    width: parent.width
                    AppTabBar {
                        id: tabs
                        model: ["Metrics", "Settings"]
                    }
                    Rectangle {
                        width: parent.width
                        height: 64
                        radius: Theme.radiusSm
                        color: Theme.bg
                        border.width: 1
                        border.color: Theme.border
                        Text {
                            anchors.centerIn: parent
                            text: tabs.currentIndex === 0 ? "Power / thermal content" : "Live-apply settings"
                            color: Theme.textDim
                            font.pixelSize: Theme.sizeBody
                            font.family: Theme.fontFamily
                        }
                    }
                }
            }

            // ------------------------------------------------ buttons
            AppCard {
                Layout.fillWidth: true
                title: "Buttons (D4.1 variants)"
                iconName: "gear"
                Column {
                    spacing: Theme.space_s
                    Row {
                        spacing: Theme.space_s
                        AppButton { text: "Primary"; variant: "primary"; iconName: "play" }
                        AppButton { text: "Gradient"; variant: "gradient"; iconName: "bolt" }
                        AppButton { text: "Danger"; variant: "danger"; iconName: "trash" }
                        AppButton { text: "Success"; variant: "success"; iconName: "check" }
                        AppButton { text: "Ghost"; variant: "ghost"; iconName: "reset" }
                    }
                    Row {
                        spacing: Theme.space_s
                        AppButton { text: "Small"; variant: "primary"; size: "s" }
                        AppButton { text: "Medium"; variant: "primary"; size: "m" }
                        AppButton { text: "Large"; variant: "primary"; size: "l" }
                        AppButton { text: "Icon only"; variant: "secondary"; iconName: "copy" }
                        AppButton { text: "Disabled"; enabled: false; variant: "primary" }
                    }
                    Row {
                        spacing: Theme.space_s
                        Text {
                            text: "Tab to see the focus ring (a11y, D0)"
                            color: Theme.textDim
                            font.pixelSize: Theme.sizeCaption
                            font.family: Theme.fontFamily
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        AppButton { text: "Focus me"; variant: "ghost" }
                        AppIconButton { iconName: "camera"; active: true }
                        AppIconButton { iconName: "wifi"; enabled: false }
                    }
                }
            }

            // ------------------------------------------- landing kit (D-series)
            AppCard {
                Layout.fillWidth: true
                title: "Landing kit (sections · stats · empty · skeleton)"
                iconName: "layers"
                Column {
                    width: parent.width
                    spacing: Theme.space_m

                    SectionHeader {
                        pageId: "capture"
                        title: "Section title"
                        subtitle: "Subtitle with a leading rule and eyebrow caption"
                        eyebrow: "Hero style"
                        iconName: "bolt"
                        width: parent.width
                    }
                    Row {
                        spacing: Theme.space_s
                        MetricStat {
                            label: "Capture"
                            value: 60
                            unit: "fps"
                            iconName: "camera"
                            accent: Theme.accent
                        }
                        MetricStat {
                            label: "Load"
                            value: 42.5
                            decimals: 1
                            unit: "W"
                            delta: -8
                            iconName: "power"
                            accent: Theme.warning
                        }
                        MetricStat {
                            label: "Devices"
                            value: 7
                            delta: 2
                            iconName: "led-strip"
                            accent: Theme.success
                            sparkVisible: true
                            sparkSeries: [3, 4, 4, 6, 5, 7, 6, 7]
                        }
                    }
                    EmptyState {
                        illus: "scan"
                        title: "No devices found"
                        hint: "Check the network, then rescan"
                        actionText: "Rescan"
                        width: parent.width
                    }
                    Skeleton {
                        width: parent.width
                        rows: 2
                        rowHeight: 36
                    }
                }
            }

            // ------------------------------------------------ elevation & glass
            AppCard {
                Layout.fillWidth: true
                title: "Elevation & glass (D0/D2)"
                iconName: "contrast"
                accent: Theme.warning
                Column {
                    width: parent.width
                    spacing: Theme.space_s
                    Text {
                        text: "Hover any card: lift -2px + shadow elevation bump + accent border"
                        color: Theme.textDim
                        font.pixelSize: Theme.sizeCaption
                        font.family: Theme.fontFamily
                        wrapMode: Text.WordWrap
                        width: parent.width
                    }
                    GlassLayer {
                        width: parent.width
                        height: 56
                        radius: Theme.radiusSm
                        Text {
                            anchors.centerIn: parent
                            text: "GlassLayer surface (popup/float stock)"
                            color: Theme.textMain
                            font.pixelSize: Theme.sizeBody
                            font.family: Theme.fontFamily
                        }
                    }
                    AppDialog {
                        id: demoDialog
                        title: "Demo dialog?"
                        tone: "warning"
                        bodyText: "Glass confirm with tone icon, from D3.3."
                    }
                    AppButton {
                        text: "Open AppDialog"
                        variant: "secondary"
                        iconName: "info"
                        onClicked: demoDialog.open()
                    }
                }
            }

            // ------------------------------------------------ swatches
            AppCard {
                Layout.fillWidth: true
                title: "Palette tokens"
                iconName: "palette"
                GridLayout {
                    columns: 4
                    columnSpacing: Theme.space_s
                    rowSpacing: Theme.space_s
                    ColorSwatch { swatch: Theme.accent }
                    ColorSwatch { swatch: Theme.success }
                    ColorSwatch { swatch: Theme.warning }
                    ColorSwatch { swatch: Theme.error }
                    ColorSwatch { swatch: Theme.bgElevated }
                    ColorSwatch { swatch: Theme.border }
                    ColorSwatch { swatch: Theme.textMain }
                    ColorSwatch { swatch: Theme.textDim }
                }
            }

            // ------------------------------------------------ icon gallery
            AppCard {
                Layout.fillWidth: true
                Layout.preferredHeight: 300
                Layout.columnSpan: 2
                title: "Icon set (" + win.iconList().length.toString()
                       + " SVG, stroke 1.8, 0 emoji)"
                iconName: "list"
                Column {
                    width: parent.width
                    spacing: Theme.space_s
                    Flickable {
                        width: parent.width
                        height: 210
                        contentHeight: iconGrid.height
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds
                        ScrollBar.vertical: AppScrollBar {}
                        GridLayout {
                            id: iconGrid
                            width: parent.width
                            columns: 9
                            rowSpacing: Theme.space_s
                            Repeater {
                                model: win.iconList()
                                Column {
                                    spacing: 2
                                    AppIcon { name: modelData; size: 22; color: Theme.textDim; anchors.horizontalCenter: parent.horizontalCenter }
                                    Text {
                                        text: modelData
                                        color: Theme.textDim
                                        font.pixelSize: 9
                                        font.family: Theme.monoFamily
                                        anchors.horizontalCenter: parent.horizontalCenter
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // full list generated in tools/gen_icons.py (icons_index.js mirror)
    function iconList() { return ["arrow-up-right","bell","bolt","book","bug","camera","check","check-circle","chevron-down","chevron-left","chevron-right","chevron-up","close","cloud","collapse","contrast","copy","cpu","cpu-temperature","database","download","drag-handle","drop","expand","external","eye","eye-off","filter","flame","folder","fork","gauge","gauge-high","gear","grid","hdr","history","info","keyboard","layers","led-strip","link","list","lock","map-pin","maximize","minimize","monitor","moon","network","palette","pause","pencil","percent","pin","planet","play","plus","power","protocol-ddp","protocol-e131","refresh","reset","restore","save","scan","sdr","search","settings","shield","sliders","sort-asc","sun","tag","terminal","thermometer","timer","trash","unlink","unlock","update","wallet","warning-triangle","wave","wifi","x-circle","zap-off"] }
}
