// In-page preview slot: same PreviewFeed source as the dock and the float
// window (PS1/PS2) — "different host, same texture", never a second consumer.
// `embedded: true` turns the slot into an integrated inner block of the
// parent card: no own surface/border/shadow, a tab-style label with an
// animated underline (accent color) and a click-to-collapse body with a
// sliding height animation (collapsed feed unregisters — PS5 pump gate).
import QtQuick
import Spectr

AppCard {
    id: card

    property int stream: 1
    property bool live: false
    property int fpsCap: 60
    property bool embedded: false
    property color indicatorColor: Theme.accent
    property bool expanded: true
    // Collapse/expand slider (1 open -> 0 closed). Animated ONLY on `expanded`
    // flips: the box height must track `width` instantly, otherwise a rail
    // collapse (every frame a new height target) makes the Behavior chase the
    // moving target and the card/footer resize lag behind the preview feed.
    property real openT: expanded ? 1.0 : 0.0
    onExpandedChanged: {
        openAnim.to = expanded ? 1.0 : 0.0
        openAnim.restart()
    }
    NumberAnimation {
        id: openAnim
        target: card
        property: "openT"
        duration: Theme.durSlow
        easing.type: Easing.OutExpo
    }
    cardWidth: 320
    framed: !card.embedded
    hoverLift: !card.embedded

    Connections {
        target: bridge
        enabled: bridge !== null
        function onPreviewFlagsChanged() { card.live = bridge.previewActive(card.stream) }
        // Global per-stream cap: keep every card on this stream in sync
        // (changing it on one page updates all pages showing that stream).
        function onPreviewFpsCapChanged(s) {
            if (s === card.stream) {
                var c = bridge.getPreviewFpsCap(card.stream)
                card.fpsCap = c > 0 ? c : 60
            }
        }
    }
    Component.onCompleted: {
        var c = bridge ? bridge.getPreviewFpsCap(card.stream) : 0
        card.fpsCap = c > 0 ? c : 60
    }

    Column {
        width: parent.width
        spacing: Theme.space_s

        // integrated mode: a hairline divider marks the inner section seam
        // instead of a second card border
        Rectangle {
            visible: card.embedded
            width: parent.width
            height: 1
            color: Theme.border
        }

        Row {
            width: parent.width
            spacing: Theme.space_s

            Text {
                id: previewLabel
                anchors.verticalCenter: parent.verticalCenter
                text: bridge.L["Preview S"] + card.stream + (card.live ? "" : " (off)")
                color: card.live ? Theme.success : Theme.textDim
                font.pixelSize: Theme.sizeBody - 1
                font.family: Theme.fontFamily

                // tab-style sliding underline (AppTabBar recipe), section color
                Rectangle {
                    visible: card.embedded
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: -3
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: card.expanded ? Math.max(0, previewLabel.width - 8) : 0
                    height: 2
                    radius: 1
                    color: card.live ? card.indicatorColor : Theme.textDim
                    Behavior on width {
                        NumberAnimation { duration: Theme.durBase
                                          easing.type: Easing.OutExpo }
                    }
                    Behavior on color { ColorAnimation { duration: Theme.durFast } }
                }
                MouseArea {
                    anchors.fill: parent
                    enabled: card.embedded
                    cursorShape: Qt.PointingHandCursor
                    onClicked: card.expanded = !card.expanded
                }
            }
            Item {
                // NOTE (V25): sized from the named label/button widths, not
                // the own x (implicit-size cycle).
                width: Math.max(1, parent.width - previewLabel.implicitWidth
                                - fpsLabel.implicitWidth - fpsCombo.implicitWidth
                                - floatBtn.width - parent.spacing * 4)
                height: 1
            }
            Text {
                id: fpsLabel
                anchors.verticalCenter: parent.verticalCenter
                text: bridge.L["FPS"]
                color: Theme.textDim
                font.pixelSize: Theme.sizeBody - 1
                font.family: Theme.fontFamily
            }
            ChoiceCombo {
                id: fpsCombo
                implicitWidth: 70
                implicitHeight: 28
                model: [10, 24, 30, 60]
                currentIndex: {
                    var i = model.indexOf(card.fpsCap)
                    return i >= 0 ? i : 3
                }
                onActivated: {
                    card.fpsCap = model[currentIndex]
                    bridge.setPreviewFpsCap(card.stream, model[currentIndex])
                }
            }
            AppIconButton {
                id: floatBtn
                iconName: "external"
                boxSize: 26
                onClicked: bridge.floatOpen(card.stream)
            }
        }

        Item {
            id: feedBox
            width: parent.width
            clip: card.embedded
            height: Math.round(card.openT * width * 9 / 16)
            PreviewFeed {
                width: feedBox.width
                height: Math.round(width * 9 / 16)
                stream: card.stream
                // collapsed inner block must unregister (PS5 pump gate)
                visible: !card.embedded || card.expanded
            }
        }
    }
}
