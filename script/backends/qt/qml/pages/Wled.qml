// Page 8 - WLED devices (4.4.2 p.8, F3.2): IP / Scan / Add + a discovered
// modules dropdown (Tk wled_ip_combo parity: picking an entry connects it)
// + recycle-pool DeviceCard list (online status, mode cycle,
// A/W live from wled_dev_power, protocol + stream toggles). The K11
// reserved 360 px Color column is removed: the list spans the FULL gutter
// width and Color always opens the HSV ColorPanel (F4.1) in a Float window
// for the second monitor (6.2 parity).
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Window
import Spectr
import "partials"

Item {
    id: page

    property string pageId: "wled"
    property string headline: bridge.L["WLED"]
    property string phase: "3"

    property var devices: bridge ? bridge.wledDevices() : []
    property var found: bridge ? bridge.wledDiscovered() : []
    property string selectedIp: ""

    Connections {
        target: bridge
        enabled: bridge !== null
        function onWledChanged() {
            page.devices = bridge.wledDevices()
            page.found = bridge.wledDiscovered()
        }
    }
    Component.onCompleted: {
        page.devices = bridge.wledDevices()
        page.found = bridge.wledDiscovered()
    }

    function deviceIndex(ip) {
        for (var i = 0; i < devices.length; ++i)
            if (devices[i].ip === ip) return i
        return -1
    }

    // F6.2 hot-swap contract (Shell dispatches color:<ip> to the float)
    function openSwapFloat(token) { return colorFloat.openSwapFloat(token) }
    function suspendSwapFloats() { colorFloat.suspendSwapFloats() }

    Flickable {
        id: flick
        anchors.fill: parent
        clip: true
        contentWidth: Math.max(width, rowBlock.width + 2 * Theme.page_pad)
        contentHeight: rowBlock.height + 2 * Theme.page_pad
        boundsBehavior: Flickable.StopAtBounds

        Row {
            id: rowBlock
objectName: "pageGutter"
            // Standard page gutter (see Capture.qml header note). The K11
            // reserved 360 px Color column was removed: the device list
            // spans the full container width (320 floor); the Flickable
            // adds horizontal scroll as the last resort for narrower
            // viewports.
            x: Theme.page_pad
            y: Theme.page_pad
            width: Math.max(320, flick.width - 2 * Theme.page_pad)
            spacing: Theme.space_m + 20

            // ------------------------------------------- device list (full)
            Column {
                id: leftCol
                width: rowBlock.width
                spacing: Theme.space_m + 20

                RevealItem {
                    revealIndex: 0
                    width: parent.width
                    height: addCard.height
                    AppCard {
                        id: addCard
                        title: bridge.L["Add device"]
                        iconName: "plus"
                        cardWidth: parent.width
                        Row {
                            spacing: Theme.space_s
                            TextField {
                                id: ipField
                                width: 220
                                anchors.verticalCenter: parent.verticalCenter
                                placeholderText: bridge.L["192.168.1.100"]
                                placeholderTextColor: Theme.textDim
                                color: Theme.textMain
                                font.pixelSize: Theme.sizeBody
                                font.family: Theme.monoFamily
                                selectByMouse: true
                                onAccepted: bridge.addWled(text)
                                background: Rectangle {
                                    radius: Theme.radiusSm
                                    color: Theme.bg
                                    border.width: 1
                                    border.color: activeFocus ? Theme.accent : Theme.border
                                }
                            }
                            AppButton {
                                text: bridge.L["Add"]
                                variant: "primary"
                                onClicked: { bridge.addWled(ipField.text); ipField.text = "" }
                            }
                            AppButton {
                                text: bridge.L["Scan"]
                                onClicked: bridge.scanWled()
                            }
                        }
                        // Discovered modules dropdown (Tk wled_ip_combo
                        // parity): picking an entry connects (adds) the
                        // module; entries already in the pool carry the
                        // "ADDED" marker (suffix comes from the bridge, the
                        // marker glyph stays out of the QML sources).
                        FieldLabel {
                            visible: page.found.length > 0
                            text: bridge.L["Discovered: "] + page.found.length
                        }
                        ChoiceCombo {
                            id: foundCombo
                            visible: page.found.length > 0
                            width: addCard.availableWidth
                            implicitHeight: 30
                            model: page.found
                            // Tk parity: preserve the selection of the IP in
                            // the field, otherwise fall back to the first hit
                            currentIndex: {
                                var ip = ipField.text.trim().split(" ")[0]
                                if (ip) {
                                    for (var i = 0; i < model.length; ++i)
                                        if (String(model[i]).indexOf(ip) === 0)
                                            return i
                                }
                                return model.length > 0 ? 0 : -1
                            }
                            onActivated: {
                                var entry = modelText(currentIndex)
                                if (!entry) return
                                bridge.addWled(entry)
                                ipField.text = entry.split(" ")[0]
                            }
                        }
                    }
                }

                RevealItem {
                    revealIndex: 1
                    width: parent.width
                    height: devCard.height
                    AppCard {
                        id: devCard
                        title: bridge.L["Modules ("] + page.devices.length + ")"
                        iconName: "wifi"
                        cardWidth: parent.width
                        property int universeCount: bridge.sacnUniverseCount()

                        Item {
                            width: parent.width
                            // Fill the list down to the page bottom (the
                            // Flickable clip edge), but never taller than
                            // the content so short pools stay compact.
                            height: Math.min(
                                devList.contentHeight + 8,
                                Math.max(120,
                                         flick.height - 2 * Theme.page_pad
                                         - 2 * Theme.space_m
                                         - addCard.height - leftCol.spacing
                                         - devCard.headerHeight
                                         - (uniLabel.visible
                                            ? uniLabel.height + Theme.space_s
                                            : 0)))
                            clip: true

                            ListView {
                                id: devList
                                anchors.fill: parent
                                model: page.devices
                                reuseItems: true
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                spacing: Theme.space_s
                                ScrollBar.vertical: AppScrollBar {}

                                delegate: Rectangle {
                                    required property var modelData
                                    width: devList.width
                                    height: 88
                                    radius: Theme.radiusSm
                                    color: page.selectedIp === modelData.ip
                                           ? Theme.bgHover : Theme.bg
                                    border.width: 1
                                    border.color: modelData.online ? Theme.success
                                                                   : Theme.border

                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.margins: Theme.space_s
                                        spacing: Theme.space_s

                                        Column {
                                            Layout.fillWidth: true
                                            spacing: 2
                                            Text {
                                                text: (modelData.name || modelData.ip)
                                                      + "  ·  " + modelData.length + " px"
                                                color: Theme.textMain
                                                font.pixelSize: Theme.sizeBody
                                                font.family: Theme.fontFamily
                                            }
                                            Text {
                                                text: modelData.ip + "  ·  Stream " + modelData.stream
                                                      + "  ·  " + modelData.protocol
                                                color: Theme.textDim
                                                font.pixelSize: Theme.sizeBody - 1
                                                font.family: Theme.monoFamily
                                            }
                                            Row {
                                                spacing: Theme.space_xs
                                                Text {
                                                    anchors.verticalCenter: parent.verticalCenter
                                                    text: (modelData.amps.toFixed(2)) + " A / "
                                                          + (modelData.watts.toFixed(1)) + " W"
                                                    color: Theme.accent
                                                    font.pixelSize: Theme.sizeBody - 1
                                                    font.family: Theme.monoFamily
                                                }
                                            }
                                        }
                                        Row {
                                            spacing: Theme.space_xs
                                            AppBadge {
                                                anchors.verticalCenter: parent.verticalCenter
                                                tone: modelData.online ? "success" : "error"
                                                text: modelData.online ? "Online" : "Offline"
                                            }
                                            AppButton {
                                                text: bridge.L["Mode: "] + modelData.mode
                                                onClicked: bridge.cycleWledMode(modelData.index)
                                                ToolTip.visible: hovered
                                                ToolTip.text: bridge.L["Cycle stream / pause / off"]
                                            }
                                            AppButton {
                                                text: modelData.protocol
                                                onClicked: bridge.toggleWledProtocol(modelData.index)
                                                ToolTip.visible: hovered
                                                ToolTip.text: bridge.L["Flip DDP / E1.31 (sACN)"]
                                            }
                                            AppButton {
                                                text: "S" + modelData.stream
                                                onClicked: bridge.toggleWledStream(modelData.index)
                                                ToolTip.visible: hovered
                                                ToolTip.text: bridge.L["Reassign to the other stream"]
                                            }
                                            AppIconButton {
                                                iconName: "bolt"
                                                onClicked: bridge.testWled(modelData.index)
                                                ToolTip.visible: hovered
                                                ToolTip.text: bridge.L["Test"]
                                            }
                                            AppIconButton {
                                                iconName: "download"
                                                onClicked: bridge.loadWledMapping(modelData.index)
                                                ToolTip.visible: hovered
                                                ToolTip.text: bridge.L["Load Mapping"]
                                            }
                                        AppIconButton {
                                            iconName: "palette"
                                            active: page.selectedIp === modelData.ip
                                            onClicked: colorFloat.openFloat(modelData.ip)
                                            ToolTip.visible: hovered
                                            ToolTip.text: bridge.L["Color in a floating window"]
                                        }
                                        AppIconButton {
                                            iconName: "planet"
                                            onClicked: bridge.openWledWebUi(modelData.ip)
                                            ToolTip.visible: hovered
                                            ToolTip.text: bridge.L["Open in browser"]
                                        }
                                        AppIconButton {
                                                iconName: "close"
                                                onClicked: bridge.removeWled(modelData.index)
                                                ToolTip.visible: hovered
                                                ToolTip.text: bridge.L["Remove"]
                                            }
                                        }
                                    }
                                }
                            }

                            EmptyState {
                                anchors.centerIn: parent
                                width: Math.max(120, parent.width - 2 * Theme.space_s)
                                visible: page.devices.length === 0
                                illus: page.found.length === 0 ? "scan" : "empty"
                                title: bridge.L["No modules yet"]
                                hint: "Add an IP or press Scan to discover devices"
                                actionText: "Scan"
                                onActionTriggered: bridge.scanWled()
                            }
                        }
                        FieldLabel {
                            id: uniLabel
                            visible: devCard.universeCount > 0
                            text: bridge.L["sACN universes in use: "] + devCard.universeCount
                                  + " (170 LEDs / 510 channels each)"
                        }
                    }
                }
            }
        }
    }

    // Float Color window for the second monitor (6.2 parity with Tk Toplevel).
    // The custom title bar restyles the Shell page header (D9.5 idiom):
    // accent icon chip + eyebrow/title + drift-aura shader + accent wash +
    // underline pill + window controls, on a bgElevated band (frameless,
    // DWM-rounded). The window hugs the ColorPanel container: a uniform
    // 20 px gutter runs between the card and every window frame edge (the
    // bar carries the top frame); the card border is lifted above the plain
    // window background so the secondary frame stays visible.
    Window {
        id: colorFloat
        readonly property real frameMargin: 20
        width: floatPanel.width + 2 * frameMargin
        height: floatHeader.height + floatPanel.height + 2 * frameMargin
        visible: false
        color: Theme.bg
        title: bridge.L["WLED Color - "] + colorFloat.floatIp
        flags: Qt.Window | Qt.WindowMinimizeButtonHint
               | Qt.WindowMaximizeButtonHint | Qt.FramelessWindowHint
        property string floatIp: ""
        // header window controls: maximize <-> restore (same contract as
        // the shell header)
        function toggleMaximize() {
            colorFloat.visibility =
                colorFloat.visibility === Window.Maximized
                ? Window.Windowed : Window.Maximized
        }
        // deterministic first-open placement (Windows otherwise stack at 0,0)
        property bool placedOnce: false
        function firstPlacement() {
            if (placedOnce) return
            placedOnce = true
            x = Screen.virtualX + (Screen.width - width) / 2
            y = Screen.virtualY + (Screen.height - height) / 2
        }

        // DWM rounds + shadows the frameless top-level (Win11+, guarded)
        function applyChromeRound() {
            if (bridge && typeof bridge.setFrameRounded === "function")
                bridge.setFrameRounded(colorFloat, true)
        }
        Component.onCompleted: applyChromeRound()

        // F6.2: hot-swap registry token color:<ip> (Tk picker is per module)
        property string tokenId: ""
        function retoken() {
            if (!bridge) return
            var want = (visible && floatIp !== "") ? "color:" + floatIp : ""
            if (tokenId === want) return
            if (tokenId !== "") bridge.floatWindowReport(tokenId, false)
            tokenId = want
            if (tokenId !== "") bridge.floatWindowReport(tokenId, true)
        }
        onVisibleChanged: retoken()
        onFloatIpChanged: retoken()
        function openFloat(ip) {
            page.selectedIp = ip
            floatIp = ip
            firstPlacement()
            visible = true
            raise()
            requestActivate()
            retoken()
        }
        // hot-swap restore/suspend contract (Shell._openFloatToken)
        function openSwapFloat(token) {
            openFloat(String(token).substring(6))
            return true
        }
        function suspendSwapFloats() { visible = false }

        // ---- page-header-style title bar (mirrors the Shell header block):
        // bgElevated band + D9 drift shader + horizontal accent wash,
        // accent icon chip, eyebrow + title, underline pill, hairline,
        // drag surface (double-click maximizes) and window controls.
        Rectangle {
            id: floatHeader
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            height: 56
            color: Theme.bgElevated

            // shader machinery, same policy as Spectr/PageAura: software RHI
            // / CI skips the GPU layer (the gradient wash is the fallback),
            // motion_reduced freezes the clock
            readonly property bool software:
                GraphicsInfo.api === GraphicsInfo.Software
            readonly property bool motion:
                typeof bridge !== "undefined" && bridge
                ? !bridge.getBool("shell.motion_reduced")
                : true
            property real uTime: 41.0
            NumberAnimation on uTime {
                from: 0.0
                to: 600.0
                duration: 600000
                loops: Animation.Infinite
                running: floatHeader.motion && !floatHeader.software
            }
            Loader {
                anchors.fill: parent
                active: !floatHeader.software
                sourceComponent: Component {
                    ShaderEffect {
                        anchors.fill: parent
                        fragmentShader:
                            Qt.resolvedUrl("../shaders/aura_drift.qsb")
                        property real uTime: floatHeader.uTime
                        property vector2d uResolution:
                            Qt.vector2d(floatHeader.width, floatHeader.height)
                        property vector4d uColor1:
                            Qt.vector4d(Theme.sectionAccent("wled").r,
                                        Theme.sectionAccent("wled").g,
                                        Theme.sectionAccent("wled").b, 1.0)
                        property vector4d uColor2:
                            Qt.vector4d(Theme.secondary.r, Theme.secondary.g,
                                        Theme.secondary.b, 1.0)
                        property vector4d uParams:
                            Qt.vector4d(0.95, 1.0, 1.0, 0.0)
                        opacity: 0.4
                    }
                }
            }

            // accent identity wash across the bar (headerWash idiom)
            Rectangle {
                anchors.fill: parent
                color: "transparent"
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0.0
                        color: Qt.alpha(Theme.sectionAccent("wled"), 0.20) }
                    GradientStop { position: 0.42
                        color: Qt.alpha(Theme.sectionAccent("wled"), 0.05) }
                    GradientStop { position: 1.0; color: "transparent" }
                }
            }

            // drag surface (declared first: the controls below steal presses)
            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton
                onPressed: colorFloat.startSystemMove()
                onDoubleClicked: colorFloat.toggleMaximize()
            }

            Row {
                anchors.left: parent.left
                anchors.leftMargin: Theme.space_l
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.space_s

                // accent icon chip (headerIconChip idiom)
                Rectangle {
                    id: headerIconChip
                    width: 34
                    height: 34
                    radius: 10
                    anchors.verticalCenter: parent.verticalCenter
                    color: Qt.alpha(Theme.sectionAccent("wled"), 0.16)
                    border.width: 1
                    border.color: Qt.alpha(Theme.sectionAccent("wled"), 0.42)
                    AppIcon {
                        anchors.centerIn: parent
                        name: "palette"
                        size: 20
                        color: Theme.sectionAccent("wled")
                    }
                }
                Column {
                    spacing: 2
                    anchors.verticalCenter: parent.verticalCenter
                    Text {
                        text: bridge.L["WLED"].toUpperCase()
                        color: Theme.sectionAccent("wled")
                        font.pixelSize: Theme.sizeCaption
                        font.family: Theme.fontFamily
                        font.letterSpacing: 1.6
                        font.weight: Font.DemiBold
                    }
                    Text {
                        id: headerTitle
                        text: colorFloat.floatIp
                        color: Theme.textMain
                        font.pixelSize: 16
                        font.family: Theme.fontFamily
                        font.weight: Font.DemiBold
                    }
                }
            }
            Row {
                anchors.right: parent.right
                anchors.rightMargin: Theme.space_m
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.space_xs

                AppIconButton {
                    iconName: "minimize"
                    boxSize: 30
                    iconSize: 16
                    onClicked: colorFloat.showMinimized()
                    ToolTip.visible: hovered
                    ToolTip.text: bridge.L["Minimize"]
                }
                AppIconButton {
                    iconName: colorFloat.visibility === Window.Maximized
                              ? "restore" : "maximize"
                    boxSize: 30
                    iconSize: 16
                    onClicked: colorFloat.toggleMaximize()
                    ToolTip.visible: hovered
                    ToolTip.text: colorFloat.visibility === Window.Maximized
                                  ? "Restore" : "Maximize"
                }
                AppIconButton {
                    iconName: "close"
                    boxSize: 30
                    iconSize: 16
                    onClicked: colorFloat.close()
                    ToolTip.visible: hovered
                    ToolTip.text: bridge.L["Close"]
                }
            }
            Rectangle {
                anchors.bottom: parent.bottom
                anchors.left: parent.left
                anchors.right: parent.right
                height: 1
                color: Theme.border
            }
            // accent underline under the title (headerPill idiom)
            Rectangle {
                anchors.bottom: parent.bottom
                anchors.bottomMargin: -1
                anchors.left: parent.left
                anchors.leftMargin: Theme.space_l + headerIconChip.width
                                   + Theme.space_s
                width: headerTitle.implicitWidth
                height: 3
                radius: 2
                color: Theme.sectionAccent("wled")
                opacity: 0.95
                Behavior on color { ColorAnimation { duration: Theme.durBase } }
            }
        }

        // No Flickable: the window is always sized to the card, so a
        // clipped viewport would only cut the card's drop shadow / glows
        // (the MultiEffect halo reaches 10 px past the frame + hover lift).
        // Free placement inside the 20 px gutter keeps everything visible.
        ColorPanel {
            id: floatPanel
            x: colorFloat.frameMargin
            y: floatHeader.height + colorFloat.frameMargin
            ip: colorFloat.floatIp
            // the plain window background swallows the default hairline:
            // lift the secondary frame so the container edge reads
            borderColor: Qt.lighter(Theme.border, 1.35)
        }
    }
}
