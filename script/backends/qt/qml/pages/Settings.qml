// Page 10 — Settings (4.4.2 p.10, F3.4): two browser tabs (K9).
// Global: interface framework segment (hot-swap, section 5), theme, backdrop,
// motion, backend status, Config section (Tk-parity: Save Default / Load
// Default / Save As / Load From File — K8, user config lives here; the rail
// carries default-config actions 12/13 too) and About.
// Shader Optimization: structure mirrors the Tk window (optimization_window.py)
// 1:1 — "Precision per task" (4 FP16/FP32 rows, FP16 first), "Pixel Limit
// (source pixel limit)" (step description, slider + mono value, quick-pick
// 1M..8M/inf), "Coordinate Calculation Mode" (Once/Every frame) and
// "Separable 2-Pass Pipeline" (Enabled + Active/Disabled). No push button:
// every change pushes to the DLL live through
// gui.optimization_window._push_to_dll (same path as the Tk one).
import QtQuick
import QtQuick.Controls.Basic
import Spectr

Item {
    id: page

    property string pageId: "settings"
    property string headline: bridge.L["Settings"]
    property string phase: "3"

    property string activeTab: bridge ? bridge.getTab("settings", "global") : "global"
    property string pendingFw: ""
    property var shader: bridge ? bridge.shaderSnapshot() : ({})

    // D7: theme revision — preset/hue/shell writes bump it; the imperative
    // bridge reads below re-evaluate through it (preview card, active styles).
    property int themeRev: 0
    property string presetName: {
        var r = page.themeRev
        return bridge ? bridge.getText("shell.theme_preset") : "midnight"
    }
    property bool backdropOn: {
        var r = page.themeRev
        return bridge ? bridge.getBool("shell.backdrop") : false
    }

    Connections {
        target: bridge
        enabled: bridge !== null
        function onShaderChanged() {
            page.shader = bridge.shaderSnapshot()
            // keep the pixel slider in sync with external writes (quick-pick
            // buttons, config load) unless the user is dragging it right now
            if (pxSlider && !pxSlider.pressed)
                pxSlider.value = page.pxIndexOf(page.shader.pixelLimit ?? 0)
        }
        // F6.4: re-entering Qt after a swap — clear switching surfaces so
        // the stale overlay/pending choice from the last request are gone.
        function onShellShown() {
            switchOverlay.visible = false
            page.pendingFw = ""
        }
        // D7.1/2: live preset + studio changes repaint the Palette card
        function onThemeChanged() {
            page.themeRev += 1
            // re-sync the hue slider with the stored hue (reset button,
            // config load): a user drag breaks the declarative value
            // binding, so without this the thumb stays where it was left
            // (same guard as the pixel slider above)
            if (hueSlider && !hueSlider.pressed)
                hueSlider.value = hueSlider.shownHue()
        }
        function onShellChanged() { page.themeRev += 1 }
        function onStateChanged() {
            page.themeRev += 1
            // processing_backend is app config (not shell): re-sync the CPU/GPU
            // segment so a loaded config shows the saved backend.
            procSeg.currentIndex = bridge.getText("processing_backend") === "gpu" ? 1 : 0
            // re-sync the Quick launch toggle (the bridge persists the mode
            // on every write; re-entries and cross-page writes repaint it)
            if (quickToggle)
                quickToggle.checked = bridge.getBool("shell.quick_launch")
        }
    }
    Component.onCompleted: {
        page.shader = bridge.shaderSnapshot()
        page.activeTab = bridge.getTab("settings", "global")
    }
    function selectTab(id) {
        page.activeTab = id
        bridge.setTab("settings", id)
    }

    // Tk parity (optimization_window): thousands-separated value,
    // U+221E for unlimited; `\u221E` escape keeps the QML source ASCII.
    function fmtInt(v) {
        return String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ",")
    }

    function pixelLabel(v) {
        return v === 0 ? "\u221E  (unlimited)" : fmtInt(v)
    }

    function pxIndexOf(v) {
        var vals = page.shader.pixelValues ?? []
        for (var i = 0; i < vals.length; ++i)
            if (vals[i] === v) return i
        return Math.max(0, vals.length - 1)
    }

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
            spacing: Theme.space_m

            RevealItem {
                revealIndex: 0
                width: parent.width
                height: 36
                AppTabBar {
                    model: [bridge.L["Global"], bridge.L["Shader Optimization"]]
                    currentIndex: page.activeTab === "shader" ? 1 : 0
                    onCurrentIndexChanged:
                        selectTab(currentIndex === 1 ? "shader" : "global")
                }
            }

            // ------------------------------------------------- Global tab
            RevealItem {
                visible: page.activeTab === "global"
                revealIndex: 1
                width: parent.width
                height: globalColumn.height
                Column {
                    id: globalColumn
                    width: parent.width
                    spacing: Theme.space_m + 20
                    visible: page.activeTab === "global"

                    AppCard {
                        title: bridge.L["Interface"]
                        iconName: "settings"
                        cardWidth: parent.width
                        Row {
                            spacing: Theme.space_m
                            AppSegmented {
                                id: fwSeg
                                width: 240
                                model: [bridge.L["Tkinter"], bridge.L["PySide6"]]
                                currentIndex: bridge.getText("shell.ui_framework") === "pyside6" ? 1 : 0
                                onSelected: (i) => page.pendingFw = i === 1 ? "pyside6" : "tkinter"
                            }
                            AppButton {
                                anchors.verticalCenter: parent.verticalCenter
                                text: bridge.L["Apply"]
                                variant: "primary"
                                enabled: page.pendingFw !== ""
                                         && page.pendingFw !== bridge.getText("shell.ui_framework")
                                onClicked: {
                                    if (bridge.requestSwitch(page.pendingFw))
                                        switchOverlay.visible = true
                                }
                                ToolTip.visible: hovered
                                ToolTip.text: bridge.L["Switch UI framework in place (workers keep running)"]
                            }
                        }
                        // Frame pipeline backend (spectr_proc.dll): CPU/GPU,
                        // both compute in fp32; GPU = D3D11 compute with
                        // automatic software (WARP) fallback.
                        Row {
                            spacing: Theme.space_m
                            FieldLabel {
                                text: bridge.L["Processing"]
                                anchors.verticalCenter: parent.verticalCenter
                            }
                            AppSegmented {
                                id: procSeg
                                width: 200
                                model: ["CPU", "GPU"]
                                currentIndex: bridge.getText("processing_backend") === "gpu" ? 1 : 0
                                onSelected: (i) => bridge.setStr("processing_backend",
                                                                 i === 1 ? "gpu" : "cpu")
                                ToolTip.visible: hovered
                                ToolTip.text: bridge.L["Frame pipeline backend - CPU or D3D11 GPU (fp32)"]
                            }
                        }
                        Row {
                            spacing: Theme.space_m
                            FieldLabel {
                                text: bridge.L["Language"]
                                anchors.verticalCenter: parent.verticalCenter
                            }
                            AppSegmented {
                                width: 240
                                // endonyms live in Python (core/i18n), not
                                // in the QML source (roadmap C7: ASCII-only)
                                model: bridge.listLanguageNames()
                                currentIndex: bridge.language === "uk" ? 1 : 0
                                onSelected: (i) => bridge.setLanguage(
                                    bridge.listLanguages()[i])
                            }
                        }
                    }

                    AppCard {
                        title: bridge.L["Quick launch"]
                        iconName: "bolt"
                        cardWidth: parent.width
                        Column {
                            width: parent.width
                            spacing: Theme.space_s
                            AppToggle {
                                id: quickToggle
                                label: bridge.L["Instant start"]
                                checked: bridge.getBool("shell.quick_launch")
                                onToggled: bridge.setBool("shell.quick_launch",
                                                          checked)
                            }
                        }
                    }

                    AppCard {
                        title: bridge.L["Appearance"]
                        iconName: "sun"
                        cardWidth: parent.width
                        Column {
                            width: parent.width
                            spacing: Theme.space_s
                            Row {
                                spacing: Theme.space_m
                                FieldLabel {
                                    text: bridge.L["Theme"]
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                                AppSegmented {
                                    width: 260
                                    model: [bridge.L["Dark"], bridge.L["Light"], bridge.L["System"]]
                                    currentIndex: {
                                        var m = bridge.getText("shell.theme_mode")
                                        return m === "light" ? 1 : m === "system" ? 2 : 0
                                    }
                                    onSelected: (i) => bridge.setThemeMode(
                                        ["dark", "light", "system"][i])
                                }
                            }
                            Row {
                                spacing: Theme.space_m
                                FieldLabel {
                                    text: bridge.L["Motion"]
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                                AppSegmented {
                                    width: 220
                                    model: [bridge.L["Full"], bridge.L["Reduced"]]
                                    currentIndex: bridge.getBool("shell.motion_reduced") ? 1 : 0
                                    onSelected: (i) => bridge.setBool("shell.motion_reduced",
                                                               i === 1)
                                }
                            }
                            AppToggle {
                                label: bridge.L["Backdrop"]
                                checked: bridge.getBool("shell.backdrop")
                                onToggled: bridge.setBool("shell.backdrop", checked)
                            }
                            // D7.4: backdrop flavor (mesh blobs | radial glow)
                            Row {
                                spacing: Theme.space_m
                                visible: page.backdropOn
                                FieldLabel {
                                    text: bridge.L["Backdrop style"]
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                                AppSegmented {
                                    width: 200
                                    model: [bridge.L["Mesh"], bridge.L["Glow"]]
                                    currentIndex: (bridge.getText("shell.backdrop_mode")
                                                   || "mesh") === "glow" ? 1 : 0
                                    onSelected: (i) => bridge.setStr(
                                        "shell.backdrop_mode",
                                        i === 1 ? "glow" : "mesh")
                                }
                            }
                            AppToggle {
                                visible: page.backdropOn
                                label: bridge.L["Film grain"]
                                checked: bridge.getBool("shell.grain")
                                onToggled: bridge.setBool("shell.grain", checked)
                            }
                            // D9: per-page themed shader auras (independent of
                            // the window backdrop; GPU variant, Canvas fallback)
                            AppToggle {
                                label: bridge.L["Page shader auras"]
                                checked: bridge.getBool("shell.page_shaders")
                                onToggled: bridge.setBool("shell.page_shaders",
                                                          checked)
                            }
                            AppToggle {
                                label: bridge.L["Glass bars"]
                                checked: bridge.getBool("shell.glass_bars")
                                onToggled: bridge.setBool("shell.glass_bars", checked)
                            }
                            AppToggle {
                                label: bridge.L["Custom title bar"]
                                checked: bridge.getBool("shell.custom_titlebar")
                                onToggled: bridge.setBool("shell.custom_titlebar", checked)
                            }
                        }
                    }

                    // D7.2/D7.3: curated palette presets + accent studio
                    AppCard {
                        title: bridge.L["Palette"]
                        iconName: "palette"
                        cardWidth: parent.width
                        Column {
                            width: parent.width
                            spacing: Theme.space_s
                            FieldLabel { text: bridge.L["Preset"] }
                            Row {
                                spacing: Theme.space_s
                                Repeater {
                                    model: bridge.listThemePresets()
                                    delegate: Rectangle {
                                        required property var modelData
                                        readonly property bool active: {
                                            var r = page.themeRev   // D7 reeval
                                            return page.presetName === modelData
                                        }
                                        width: presetCol.implicitWidth + 2 * Theme.space_m
                                        height: 58
                                        radius: Theme.radiusSm
                                        color: active ? Theme.bgHover : Theme.bg
                                        border.width: active ? 2 : 1
                                        border.color: active ? Theme.accent
                                                             : Theme.border
                                        Column {
                                            id: presetCol
                                            anchors.centerIn: parent
                                            spacing: 3
                                            Text {
                                                anchors.horizontalCenter: parent.horizontalCenter
                                                text: modelData
                                                color: Theme.textMain
                                                font.pixelSize: Theme.sizeCaption
                                                font.family: Theme.fontFamily
                                                font.capitalization: Font.Capitalize
                                            }
                                            // three-swatch mini-preview of the preset
                                            Row {
                                                anchors.horizontalCenter: parent.horizontalCenter
                                                spacing: 3
                                                Repeater {
                                                    model: bridge.themeSwatches(modelData)
                                                    Rectangle {
                                                        required property var modelData
                                                        width: 10; height: 10
                                                        radius: 3
                                                        color: modelData
                                                    }
                                                }
                                            }
                                        }
                                        MouseArea {
                                            anchors.fill: parent
                                            onClicked: bridge.setThemePreset(modelData)
                                        }
                                    }
                                }
                            }

                            Row {
                                spacing: Theme.space_s
                                FieldLabel {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: bridge.L["Accent studio"]
                                }
                                AppSlider {
                                    id: hueSlider
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 220
                                    from: 0; to: 360
                                    stepSize: 1
                                    showBubble: false
                                    function shownHue() {
                                        var h = bridge.getThemeHue()
                                        return h >= 0 ? h : 210
                                    }
                                    value: {
                                        var r = page.themeRev   // D7 reeval
                                        return hueSlider.shownHue()
                                    }
                                    // live drag = no disk writes; release persists
                                    onMoved: bridge.setThemeHue(value, false)
                                    onPressedChanged:
                                        if (!pressed) bridge.setThemeHue(value, true)
                                }
                                AppIconButton {
                                    anchors.verticalCenter: parent.verticalCenter
                                    iconName: "reset"
                                    onClicked: bridge.setThemeHue(-1, true)
                                    ToolTip.visible: hovered
                                    ToolTip.text: bridge.L["Back to preset accent"]
                                }
                            }

                            // D7.5: live mini-shell preview — every shape reads
                            // Theme tokens, so preset/studio changes repaint it
                            // instantly without extra wiring.
                            FieldLabel { text: bridge.L["Live preview"] }
                                Rectangle {
                                    objectName: "appearancePreview"
                                    width: 260; height: 132
                                    radius: Theme.radiusMd
                                    color: Theme.bg
                                    border.width: 1
                                    border.color: Theme.border
                                    clip: true
                                    Rectangle {   // mesh wash (two pale blobs)
                                        anchors.fill: parent
                                        visible: page.backdropOn
                                        color: "transparent"
                                        Repeater {
                                            model: Theme.mesh()
                                    Rectangle {
                                        required property var modelData
                                        required property int index
                                        width: 90; height: 90; radius: 45
                                            color: Qt.alpha(modelData, 0.35)
                                            x: index === 0
                                               ? parent.width * 0.55 - 45
                                               : -28
                                            y: index === 0 ? 56 : -30
                                        }
                                    }
                                }
                                Rectangle {   // rail
                                    anchors.left: parent.left
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    width: 34
                                    radius: Theme.radiusSm
                                    gradient: Gradient {
                                        orientation: Gradient.Vertical
                                        GradientStop { position: 0.0; color: Theme.railStart }
                                        GradientStop { position: 1.0; color: Theme.railEnd }
                                    }
                                    Column {
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        anchors.top: parent.top
                                        anchors.topMargin: 6
                                        spacing: 5
                                        Repeater {
                                            model: 4
                                            Rectangle {
                                                width: 14; height: 4; radius: 2
                                                color: index === 1 ? Theme.accent
                                                       : Qt.alpha(Theme.textDim, 0.5)
                                            }
                                        }
                                    }
                                }
                                Rectangle {   // header strip + accent underline
                                    anchors.left: parent.left
                                    anchors.leftMargin: 34
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    height: 16
                                    color: Theme.bgElevated
                                    Rectangle {
                                        anchors.left: parent.left
                                        anchors.leftMargin: 6
                                        anchors.bottom: parent.bottom
                                        width: 26; height: 2; radius: 1
                                        color: Theme.sectionAccent("capture")
                                    }
                                    Rectangle {
                                        anchors.left: parent.left
                                        anchors.leftMargin: 6
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: 48; height: 4; radius: 2
                                        color: Theme.textMain
                                        opacity: 0.85
                                    }
                                }
                                // hero metric + two body skeleton bars
                                Text {
                                    anchors.left: parent.left
                                    anchors.leftMargin: 44
                                    anchors.top: parent.top
                                    anchors.topMargin: 26
                                    text: bridge.L["128"]
                                    color: Theme.textMain
                                    font.pixelSize: 22
                                    font.family: Theme.monoFamily
                                    font.weight: Font.DemiBold
                                }
                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.leftMargin: 44
                                    anchors.bottom: parent.bottom
                                    anchors.bottomMargin: 28
                                    width: 170; height: 5; radius: 2
                                    color: Qt.alpha(Theme.textDim, 0.55)
                                }
                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.leftMargin: 44
                                    anchors.bottom: parent.bottom
                                    anchors.bottomMargin: 16
                                    width: 120; height: 5; radius: 2
                                    color: Qt.alpha(Theme.textDim, 0.35)
                                }
                                // accent chip + status badge
                                Rectangle {
                                    anchors.right: parent.right
                                    anchors.rightMargin: 10
                                    anchors.bottom: parent.bottom
                                    anchors.bottomMargin: 20
                                    width: accentLabel.width + 12
                                    height: 16; radius: Theme.radiusPill
                                    color: Theme.accent
                                    Text {
                                        id: accentLabel
                                        anchors.centerIn: parent
                                        text: bridge.L["Accent"]
                                        color: Theme.bg
                                        font.pixelSize: 8
                                        font.family: Theme.fontFamily
                                        font.weight: Font.DemiBold
                                    }
                                }
                            }
                        }
                    }


                    AppCard {
                        title: bridge.L["Config"]
                        iconName: "folder"
                        cardWidth: parent.width
                        Column {
                            width: parent.width
                            spacing: Theme.space_s
                            // Tk parity (gui_panels Configuration block): all
                            // four config actions in one place — default save/
                            // load plus save-as/load-from-file.
                            Flow {
                                width: parent.width
                                spacing: Theme.space_s
                                AppButton {
                                    text: bridge.L["Save Default"]
                                    onClicked: confirmSaveDefault.open()
                                }
                                AppButton {
                                    text: bridge.L["Load Default"]
                                    onClicked: bridge.loadConfigDefault()
                                }
                                AppButton {
                                    text: bridge.L["Save As…"]
                                    onClicked: {
                                        var path = bridge.saveFileDialog(
                                            "Save configuration",
                                            "JSON (*.json)", "app_config.json")
                                        if (path !== "") bridge.saveConfigAs(path)
                                    }
                                }
                                AppButton {
                                    text: bridge.L["Load From File…"]
                                    onClicked: {
                                        var path = bridge.openFileDialog(
                                            "Load configuration", "JSON (*.json)")
                                        if (path !== "") bridge.loadConfigFrom(path)
                                    }
                                }
                            }
                            CopyField {
                                width: parent.width
                                text: bridge.configPath()
                                onCopied: bridge.copyToClipboard(
                                    bridge.configPath(), "Path copied")
                            }
                        }
                    }

                    AppCard {
                        title: bridge.L["About"]
                        iconName: "info"
                        cardWidth: parent.width
                        FieldLabel { text: bridge.appVersion() }
                    }
                }
            }

            // ------------------------------------- Shader Optimization tab
            RevealItem {
                visible: page.activeTab === "shader"
                revealIndex: 1
                width: parent.width
                height: shaderColumn.height
                Column {
                    id: shaderColumn
                    width: parent.width
                    spacing: Theme.space_m + 20
                    visible: page.activeTab === "shader"

                    // === Precision per task (Tk: SHADER_TASKS, FP16 first) ===
                    AppCard {
                        title: bridge.L["Precision per task"]
                        iconName: "cpu"
                        cardWidth: parent.width
                        Column {
                            width: parent.width
                            spacing: Theme.space_s
                            Repeater {
                                model: page.shader.rows ?? []
                                Row {
                                    required property var modelData
                                    width: parent.width
                                    spacing: Theme.space_m
                                    Text {
                                        width: 220
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: modelData.label
                                        color: Theme.textMain
                                        font.pixelSize: Theme.sizeBody
                                        font.family: Theme.fontFamily
                                    }
                                    AppSegmented {
                                        width: 170
                                        model: [bridge.L["FP16"], bridge.L["FP32"]]
                                        currentIndex: modelData.value === "fp16" ? 0 : 1
                                        onSelected: (i) => bridge.setShaderPrecision(
                                            modelData.key, i === 0 ? "fp16" : "fp32")
                                    }
                                }
                            }
                        }
                    }

                    // === Pixel Limit (Tk: slider + label + 1M..8M/inf row) ===
                    AppCard {
                        title: bridge.L["Pixel Limit (source pixel limit)"]
                        iconName: "gauge"
                        cardWidth: parent.width
                        Column {
                            width: parent.width
                            spacing: Theme.space_s
                            FieldLabel {
                                width: parent.width
                                wrapMode: Text.WordWrap
                                // key carries the trailing "\n" exactly as in
                                // core/i18n (Tk parity); the f-string tail is
                                // untranslated in the Tk window too
                                text: bridge.L["If the image exceeds the limit, some pixels are skipped.\n"]
                                      + "Step: "
                                      + page.fmtInt((page.shader.pixelValues ?? [1036800])[0])
                                      + " px.  0 = unlimited."
                            }
                            Row {
                                width: parent.width
                                spacing: Theme.space_m
                                AppSlider {
                                    id: pxSlider
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: Math.max(120, parent.width
                                                    - pxValue.width - parent.spacing)
                                    from: 0
                                    to: Math.max(1, (page.shader.pixelValues ?? []).length - 1)
                                    stepSize: 1
                                    showBubble: false
                                    value: page.pxIndexOf(page.shader.pixelLimit ?? 0)
                                    onMoved: {
                                        var vals = page.shader.pixelValues ?? []
                                        bridge.setPixelLimit(vals[Math.round(value)] ?? 0)
                                    }
                                }
                                Text {
                                    id: pxValue
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 140
                                    horizontalAlignment: Text.AlignRight
                                    text: page.pixelLabel(page.shader.pixelLimit ?? 0)
                                    color: Theme.textMain
                                    font.pixelSize: Theme.sizeBody
                                    font.family: Theme.monoFamily
                                    font.weight: Font.DemiBold
                                }
                            }
                            Row {
                                spacing: Theme.space_s
                                Repeater {
                                    model: page.shader.pixelValues ?? []
                                    delegate: AppButton {
                                        required property var modelData
                                        width: 44
                                        size: "s"
                                        text: modelData === 0 ? "\u221E"
                                                              : Math.round(modelData / 1000000) + "M"
                                        onClicked: bridge.setPixelLimit(modelData)
                                    }
                                }
                            }
                        }
                    }

                    // === Coordinate Calculation Mode (Tk: once/frame radios) ===
                    AppCard {
                        title: bridge.L["Coordinate Calculation Mode"]
                        iconName: "refresh"
                        cardWidth: parent.width
                        AppSegmented {
                            // even segments: half the control must fit the
                            // longer label in every language
                            width: 420
                            model: [bridge.L["Once (cached)"],
                                    bridge.L["Every frame (recalculate)"]]
                            currentIndex: (page.shader.coordMode ?? "once") === "frame" ? 1 : 0
                            onSelected: (i) => bridge.setCoordMode(
                                i === 1 ? "frame" : "once")
                        }
                    }

                    // === Separable 2-Pass Pipeline (Tk: Enabled + status) ===
                    AppCard {
                        title: bridge.L["Separable 2-Pass Pipeline"]
                        iconName: "layers"
                        cardWidth: parent.width
                        Column {
                            width: parent.width
                            spacing: Theme.space_s
                            FieldLabel {
                                width: parent.width
                                wrapMode: Text.WordWrap
                                // trailing-"\n" key from core/i18n (Tk parity);
                                // second line untranslated in the Tk window too
                                text: bridge.L["Eliminates warp divergence with non-proportional scale.\n"]
                                      + "Result is identical, no quality loss."
                            }
                            Row {
                                spacing: Theme.space_m
                                AppToggle {
                                    anchors.verticalCenter: parent.verticalCenter
                                    label: bridge.L["Enabled"]
                                    checked: page.shader.separable ?? true
                                    onToggled: bridge.setSeparable(checked)
                                }
                                AppBadge {
                                    anchors.verticalCenter: parent.verticalCenter
                                    tone: (page.shader.separable ?? true) ? "success" : "neutral"
                                    text: (page.shader.separable ?? true) ? "Active" : "Disabled"
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // save-default confirm (same flow as the rail action / Ctrl+S in Shell)
    AppDialog {
        id: confirmSaveDefault
        title: bridge.L["Save default config?"]
        tone: "warning"
        iconName: "save"
        bodyText: "Writes the full configuration to app_config.json."
        onAccepted: bridge.saveConfigDefaultDialog()
    }

    // switch-in-progress overlay (F6.4 keeps a minimum visible time later;
    // here it covers the brief exec() handoff so the change is legible)
    Rectangle {
        id: switchOverlay
        anchors.fill: parent
        visible: false
        color: Qt.rgba(0, 0, 0, 0.55)
        z: 90
        Text {
            anchors.centerIn: parent
            text: bridge.L["Switching interface…"]
            color: Theme.textMain
            font.pixelSize: Theme.sizeHeading
            font.family: Theme.fontFamily
        }
    }
}
