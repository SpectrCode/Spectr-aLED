// Slider: 4px track, accent fill, 16px thumb. Label/value row is composed
// by the page (see DesignShowcase). Roadmap 4.2 Sliders.
//
// D4.4 landing edition: gradient-filled track (Theme.gradTrack), glow thumb
// + focus ring, floating value bubble while dragging (mono tabular).
// Grab-only: the handle moves by dragging only; clicks on the track and
// double-clicks never move or reset it. All motion respects
// shell.motion_reduced.
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Effects
import Spectr

Slider {
    id: root

    property bool tickMarks: false
    property bool showBubble: true
    property real resetValue: -1          // <0 -> captured at completion
    property string bubbleSuffix: ""      // "%" etc.
    property int bubbleDecimals: 0
    property color trackColor: Theme.accent
    // Single animated position driving the rail fill, the handle and the
    // halo (D6.2 spring settle): programmatic value moves (first page open,
    // reset, external updates) glide every part of the slider together at
    // the same speed; live drag stays exact (behavior disabled while pressed).
    property real animPos: root.visualPosition
    Behavior on animPos {
        enabled: !root.pressed
        SpringAnimation {
            spring: 3.2; damping: 0.5; epsilon: 0.001
            duration: (typeof bridge !== "undefined" && bridge
                       && bridge.getBool("shell.motion_reduced")) ? 1 : 420
        }
    }
    // dynamic thumb halo: minimal at the left end, maximal at the right end
    property real glowRadiusMin: 3
    property real glowRadiusMax: 10
    readonly property real glowPad:
        glowRadiusMin + (glowRadiusMax - glowRadiusMin) * root.animPos
    // halo/scale trigger: the pointer must be over the handle itself, not
    // over the scale/track (root.hovered covers the whole slider width)
    readonly property bool thumbHover:
        root.hovered && (thumbHoverArea.containsMouse || root.pressed)

    implicitHeight: 22
    focusPolicy: Qt.StrongFocus
    // kill the inherited Basic-style background: its palette.midlight bar and
    // instant (unanimated) `position` child paint an extra frame around the
    // custom rail that snaps to the target value instead of following
    // animPos/the handle. The full look lives in contentItem.
    background: Item {}
    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software
    property real _initial: 0

    Component.onCompleted: {
        if (resetValue < 0) _initial = value
    }
    function reset() { value = resetValue >= 0 ? resetValue : _initial }

    contentItem: Item {
        implicitHeight: 22

        Rectangle {
            id: groove
            y: parent.height / 2 - 2
            width: parent.width
            height: 4
            radius: 2
            color: root.enabled ? Theme.border : Theme.bgHover

            Rectangle {
                id: fill
                width: root.animPos * groove.width
                height: groove.height
                radius: groove.radius
                gradient: fillGrad

                Gradient {
                    id: fillGrad
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0.0; color: root.trackColor }
                    GradientStop { position: 1.0; color: Qt.lighter(Theme.gradTrack()[1].color, 1.08) }
                }
                // disabled: mute the gradient with a groove-colored veil
                Rectangle {
                    anchors.fill: parent
                    visible: !root.enabled
                    radius: parent.radius
                    color: Theme.textDim
                    opacity: 0.8
                }
            }

            // white outline framing the scale (6px tall around the 4px fill,
            // radius-3 caps like the old groove frame): width binds to the
            // fill, so it spreads strictly together with animPos/the handle
            // instead of snapping to the target value
            Rectangle {
                x: fill.x - 1
                y: fill.y - 1
                width: Math.max(2, fill.width + 2)
                height: fill.height + 2
                radius: fill.radius + 1
                color: "transparent"
                border.width: 1
                border.color: Theme.textMain
                visible: root.enabled
            }

            Repeater {
                model: root.tickMarks ? 2 : 0
                Rectangle {
                    width: 2; height: 8; radius: 1
                    y: groove.y + groove.height / 2 - 4
                    x: index === 0 ? 0 : groove.width - 2
                    color: Theme.border
                }
            }
        }
    }

    handle: Item {
        id: handleHost
        // keep the thumb above the track line (contentItem paints over the
        // handle otherwise: controls parent contentItem first)
        z: 1
        x: root.leftPadding + root.animPos * (root.availableWidth - 16)
        y: root.topPadding + root.availableHeight / 2 - 8
        implicitWidth: 16
        implicitHeight: 16

        MultiEffect {
            // stays on while dragging even when the pointer leaves the thumb
            visible: root.enabled && !root.software && root.thumbHover
            anchors.fill: thumbRect
            anchors.margins: -root.glowPad
            source: thumbRect
            shadowEnabled: true
            shadowColor: root.trackColor
            shadowBlur: Theme.glowBlur
            paddingRect: Qt.rect(root.glowPad, root.glowPad,
                                 thumbRect.width + 2 * root.glowPad,
                                 thumbRect.height + 2 * root.glowPad)
            opacity: 0.8
        }

        Rectangle {
            id: thumbRect
            anchors.fill: parent
            radius: 8
            color: Theme.textMain
            border.width: root.visualFocus ? Theme.focusWidth : 0
            border.color: root.visualFocus ? Theme.focusColor : Theme.accent
            scale: root.pressed ? 1.15 : root.thumbHover ? 1.06 : 1.0
            Behavior on scale { NumberAnimation { duration: Theme.durFast; easing.type: Easing.OutBack } }

            // a11y focus ring
            Rectangle {
                anchors.fill: parent
                anchors.margins: -Theme.focusWidth - 1
                radius: 8 + Theme.focusWidth
                color: "transparent"
                border.width: Theme.focusWidth
                border.color: Theme.focusColor
                visible: root.visualFocus
            }
        }

        // hover sensor for the halo: hovers the handle rect only (small hit
        // margin), accepts no buttons so presses fall through to the Slider
        // drag machinery and to the grab-only MouseArea below
        MouseArea {
            id: thumbHoverArea
            anchors.centerIn: parent
            width: parent.width + 6
            height: parent.height + 6
            hoverEnabled: true
            acceptedButtons: Qt.NoButton
        }
    }

    // grab-only dragging: presses outside the handle are consumed, so a
    // click on the track never jumps the handle to the click point; a press
    // on the handle passes through to the Slider's internal drag machinery
    // (no double-click reset — the value only follows the dragged handle)
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton
        onPressed: (mouse) => {
            var hx = root.handle.x
            mouse.accepted = !(mouse.x >= hx - 4
                               && mouse.x <= hx + root.handle.width + 4)
        }
    }

    // floating value bubble while dragging (plain item: the Slider never
    // clips, so it can hang above the track; Popup would land in overlay
    // coordinates and need window math)
    Rectangle {
        id: bubble
        visible: root.showBubble && root.pressed
        z: 10
        x: Math.max(0, Math.min(root.width - width,
                                root.handle.x + root.handle.width / 2
                                - width / 2))
        y: -height - 6
        radius: Theme.radiusSm
        color: Theme.bgElevated
        border.width: 1
        border.color: root.trackColor
        width: bubbleText.implicitWidth + 10
        height: bubbleText.implicitHeight + 10
        opacity: visible ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.durFast } }

        Text {
            id: bubbleText
            anchors.centerIn: parent
            text: root.value.toFixed(root.bubbleDecimals) + root.bubbleSuffix
            color: Theme.textMain
            font.pixelSize: Theme.sizeBody - 1
            font.family: Theme.monoFamily
        }
    }
}
