// Header support button: coin + "Support the Developer" + USDT TRC20 pill.
// On hover the wallet-address panel slides open on its left, pushing the
// header content that sits to the right (window controls) away.
import QtQuick
import QtQuick.Layouts
import Spectr

Item {
    id: bar

    readonly property bool expanded: area.containsMouse
    height: 36
    implicitWidth: pill.implicitWidth + (expanded ? walletPanel.width
                        + walletSpacing : 0)
    readonly property real walletSpacing: Theme.space_s

    Behavior on implicitWidth {
        NumberAnimation {
            duration: shell.reducedMotion ? 1 : Theme.durSlow
            easing.type: Easing.OutExpo
        }
    }

    // Sliding wallet-address panel (left of the pill)
    Rectangle {
        id: walletPanel
        anchors.right: pill.left
        anchors.rightMargin: expanded ? walletSpacing : 0
        anchors.verticalCenter: parent.verticalCenter
        height: 30
        width: expanded ? walletRow.width + 2 * Theme.space_s : 0
        clip: true
        radius: Theme.radiusSm
        color: Theme.bg
        border.width: 1
        border.color: Theme.border
        opacity: expanded ? 1 : 0
        Behavior on width {
            NumberAnimation { duration: Theme.durSlow; easing.type: Easing.OutExpo }
        }
        Behavior on opacity { NumberAnimation { duration: Theme.durBase } }

        Row {
            id: walletRow
            x: Theme.space_s
            anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.space_xs

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: bridge ? bridge.walletAddress() : ""
                color: Theme.textMain
                font.family: Theme.monoFamily
                font.pixelSize: Theme.sizeBody - 1
            }
            AppIconButton {
                anchors.verticalCenter: parent.verticalCenter
                iconName: "copy"
                boxSize: 24
                iconSize: 14
                onClicked: bridge.copyToClipboard(
                               bridge.walletAddress(), "Copied")
            }
        }
    }

    // Collapsed-state pill: coin + label + TRC20 chip
    Rectangle {
        id: pill
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        height: 30
        implicitWidth: pillRow.width + 2 * Theme.space_s
        width: implicitWidth
        radius: Theme.radiusPill
        color: expanded ? Qt.alpha(Theme.success, 0.10) : "transparent"
        border.width: 1
        border.color: Theme.border
        Behavior on color { ColorAnimation { duration: Theme.durBase } }

        Row {
            id: pillRow
            x: Theme.space_s
            anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.space_xs

            // Terraria-style USDT coin (24x24)
            Item {
                id: coin
                anchors.verticalCenter: parent.verticalCenter
                implicitWidth: 24
                implicitHeight: 24

                property real spin
                readonly property real face: Math.abs(Math.cos(spin * Math.PI))
                readonly property real coinWidth: Math.max(2, 24 * face)

                Rectangle {
                    id: coinOutline
                    anchors.centerIn: parent
                    width: coin.coinWidth
                    height: 24
                    radius: Math.min(width, height) / 2
                    color: "transparent"

                    // Golden body
                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 1
                        visible: coinOutline.width > 4
                        radius: Math.min(width, height) / 2

                        gradient: Gradient {
                            orientation: Gradient.Vertical
                            GradientStop { position: 0.0; color: "#fff0a0" }
                            GradientStop { position: 0.18; color: "#ffcf45" }
                            GradientStop { position: 0.55; color: "#e6a51e" }
                            GradientStop { position: 1.0; color: "#a65c0d" }
                        }

                        border.width: 1
                        border.color: "#ffdf72"
                    }

                    // Inner engraved ring
                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 4
                        visible: coinOutline.width > 10
                        radius: Math.min(width, height) / 2
                        color: "transparent"
                        border.width: 1
                        border.color: "#a86b15"
                        opacity: 0.8
                    }

                    // Pixel highlights
                    Rectangle {
                        x: 6
                        y: 4
                        width: 4
                        height: 1
                        color: "#fff5bb"
                        visible: coinOutline.width > 14
                    }

                    Rectangle {
                        x: 15
                        y: 5
                        width: 2
                        height: 1
                        color: "#fff1a2"
                        visible: coinOutline.width > 17
                    }

                    // Pixel shadow
                    Rectangle {
                        x: 6
                        y: 19
                        width: 5
                        height: 1
                        color: "#814309"
                        visible: coinOutline.width > 14
                    }

                    // USDT logo
                    Item {
                        id: usdtLogo
                        anchors.centerIn: parent
                        width: Math.max(0, parent.width - 8)
                        height: 16
                        visible: coinOutline.width > 14

                        Rectangle {
                            x: parent.width * 0.16 + 1
                            y: 5
                            width: parent.width * 0.68
                            height: 3
                            color: "#164329"
                        }

                        Rectangle {
                            x: parent.width * 0.40 + 1
                            y: 5
                            width: Math.max(2, parent.width * 0.20)
                            height: 11
                            color: "#164329"
                        }

                        Rectangle {
                            x: parent.width * 0.16
                            y: 4
                            width: parent.width * 0.68
                            height: 3
                            color: "#26764b"
                        }

                        Rectangle {
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: 5
                            width: Math.max(2, parent.width * 0.20)
                            height: 11
                            color: "#26764b"
                        }

                        Rectangle {
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: 9
                            width: parent.width * 0.48
                            height: 1
                            color: "#26764b"
                        }

                        Rectangle {
                            x: parent.width * 0.25
                            y: 4
                            width: 3
                            height: 1
                            color: "#70b77b"
                        }
                    }
                }

                NumberAnimation on spin {
                    from: 0
                    to: 2
                    duration: 2400
                    loops: Animation.Infinite
                }
            }

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: bridge.L["Support the Developer"]
                color: Theme.textMain
                font.pixelSize: Theme.sizeBody - 1
                font.family: Theme.fontFamily
            }

            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                height: 20
                implicitWidth: trcLabel.x + trcLabel.implicitWidth + Theme.space_xs
                radius: Theme.radiusPill
                color: "transparent"
                border.width: 1
                border.color: Qt.rgba(Theme.success.r, Theme.success.g,
                                      Theme.success.b, 0.55)

                Text {
                    id: trcLabel
                    x: Theme.space_xs
                    anchors.verticalCenter: parent.verticalCenter
                    text: bridge.L["USDT TRC20"]
                    color: Theme.success
                    font.pixelSize: Theme.sizeCaption
                    font.family: Theme.fontFamily
                    font.weight: Font.Medium
                }
            }
        }
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: bridge.copyToClipboard(bridge.walletAddress(), "Copied")
    }
}
