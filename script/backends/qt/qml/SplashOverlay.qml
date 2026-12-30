// Splash overlay inside the shell (F2.6): shown once on first boot, fades
// out after ~1.5 s. Kept as an Item so the ApplicationWindow stays the root
// (F2.1) — it covers the content area with a blur-tinted card.
// D6.5 v2: hero-art vector banner (D1.3) + LED-dot light sweep + wordmark;
// static under motion_reduced; crossfade out via the existing opacity.
import QtQuick
import QtQuick.Effects
import Spectr

Item {
    id: splash

    property bool running: false
    signal finished()

    anchors.fill: parent
    visible: opacity > 0.001
    opacity: 0.0
    z: 100

    readonly property bool reduced:
        typeof bridge !== "undefined" && bridge
        && bridge.getBool("shell.motion_reduced")

    function start() {
        splash.opacity = 1.0
        splash.running = true
        splashTimer.restart()
    }

    Rectangle {
        anchors.fill: parent
        color: Qt.rgba(Theme.bg.r, Theme.bg.g, Theme.bg.b, 0.96)
        radius: Theme.radiusMd
    }

    Rectangle {
        id: card
        anchors.centerIn: parent
        width: 520; height: 300
        radius: Theme.radiusLg
        color: Qt.rgba(Theme.bgElevated.r, Theme.bgElevated.g,
                       Theme.bgElevated.b, 0.92)
        border.width: 1
        border.color: Theme.border

        MultiEffect {
            z: -1
            anchors.fill: parent
            anchors.margins: -16
            source: parent
            shadowEnabled: true
            shadowColor: Theme.shadow
            shadowBlur: 0.3
            shadowVerticalOffset: 8
        }
    }

    // hero art: LED strip -> light beam, glow-pulsed by the section accent
    Image {
        id: art
        anchors.horizontalCenter: card.horizontalCenter
        anchors.top: card.top
        anchors.topMargin: 24
        width: 400
        fillMode: Image.PreserveAspectFit
        source: Qt.resolvedUrl("art/hero-art.svg")
        opacity: splash.running ? 0.95 : 0.6
    }

    // light sweep runner over the strip baseline (60 dots -> travelling pulse)
    Item {
        id: sweep
        anchors.top: art.bottom
        anchors.topMargin: 8
        anchors.horizontalCenter: card.horizontalCenter
        width: 400; height: 14

        Repeater {
            model: 24
            Rectangle {
                required property int index
                readonly property real t: index / 23
                width: 6; height: 6; radius: 3
                x: t * (parent.width - width)
                y: (parent.height - height) / 2
                color: Theme.accent
                opacity: 0.25 + (dotGlow.current === index ? 0.75 : 0)
                Behavior on opacity {
                    NumberAnimation {
                        duration: splash.reduced ? 1 : Theme.durBase
                        easing.type: Easing.OutCubic
                    }
                }
            }
        }
        QtObject {
            id: dotGlow
            property int current: -1
        }
        Timer {
            interval: 55
            repeat: true
            running: splash.running && !splash.reduced
            property int step: -1
            onTriggered: { step = (step + 1) % 34; dotGlow.current = step }
        }
    }

    Text {
        id: wordmark
        anchors.horizontalCenter: card.horizontalCenter
        anchors.top: sweep.bottom
        anchors.topMargin: 6
        text: "Spectr aLED"
        color: Theme.textMain
        font.pixelSize: Theme.sizeH1
        font.family: Theme.fontFamily
        font.weight: Font.DemiBold
    }

    Text {
        anchors.horizontalCenter: card.horizontalCenter
        anchors.top: wordmark.bottom
        anchors.topMargin: 2
        text: "GPU screen-to-LED pipeline"
        color: Theme.textDim
        font.pixelSize: Theme.sizeCaption
        font.family: Theme.fontFamily
        font.letterSpacing: 1.4
    }

    Rectangle {
        id: track
        anchors.horizontalCenter: card.horizontalCenter
        anchors.bottom: card.bottom
        anchors.bottomMargin: 24
        width: 300; height: 4
        radius: 2
        color: Theme.bgHover
        Rectangle {
            id: fill
            width: 0
            height: parent.height
            radius: 2
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: Theme.accent }
                GradientStop { position: 1.0; color: Theme.secondary }
            }
            SequentialAnimation {
                running: splash.running
                PropertyAction { target: fill; property: "width"; value: 0 }
                NumberAnimation {
                    target: fill; property: "width"
                    to: track.width
                    duration: splashTimer.interval
                    easing.type: Easing.InOutSine
                }
            }
        }
    }

    Behavior on opacity {
        NumberAnimation { duration: Theme.durWindow; easing.type: Easing.OutCubic }
    }

    Timer {
        id: splashTimer
        interval: 1500
        onTriggered: {
            splash.running = false
            splash.opacity = 0.0
        }
    }
    onOpacityChanged:
        if (opacity === 0.0 && !splash.running) splash.finished()
}
