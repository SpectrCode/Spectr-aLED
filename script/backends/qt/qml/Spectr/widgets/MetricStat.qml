// D4.5 landing hero-metric: big animated number + unit + label + delta
// badge + optional sparkline sublayer, sitting on a soft section-accent
// wash. Used by Power / Capture / status areas in D5 page passes.
import QtQuick
import Spectr

Rectangle {
    id: stat

    property string label: ""
    property real value: 0
    property int decimals: 0
    property string unit: ""
    property string iconName: ""
    property real delta: 0                 // signed; badge up/down/flat
    // sparkline auto-on: any series with 2+ points paints (D5 usage)
    property var sparkSeries: []
    property bool sparkVisible:
        Array.isArray(sparkSeries) && sparkSeries.length > 1
    property real sparkFloor: 0            // baseline of the spark range
    // auto-scale the top from the series with a little headroom
    readonly property real _sparkMax: (function () {
        if (!Array.isArray(sparkSeries) || sparkSeries.length === 0)
            return sparkFloor + 1
        var mx = sparkFloor
        for (var i = 0; i < sparkSeries.length; ++i)
            mx = Math.max(mx, sparkSeries[i])
        return mx > sparkFloor ? mx + (mx - sparkFloor) * 0.15
                               : sparkFloor + 1
    })()
    property color accent: Theme.accent
    property real valueSize: Theme.sizeHero - 8

    implicitHeight: 92
    implicitWidth: 210
    radius: Theme.radiusMd
    border.width: 1
    border.color: Theme.border
    // subtle accent wash, landing-style
    gradient: Gradient {
        orientation: Gradient.Vertical
        GradientStop { position: 0.0; color: Qt.alpha(accent, 0.30) }
        GradientStop { position: 1.0; color: Qt.alpha(accent, 0.06) }
    }
    clip: true

    // D6.3 micro tilt on hover (2deg, skipped on software/reduced)
    HoverHandler { id: statHover; enabled: !stat._noMotion }
    readonly property bool _noMotion:
        GraphicsInfo.api === GraphicsInfo.Software
        || (typeof bridge !== "undefined" && bridge
            && bridge.getBool("shell.motion_reduced"))
    transform: Rotation {
        origin.x: stat.width / 2
        origin.y: stat.height / 2
        axis { x: 1; y: 0; z: 0 }
        angle: statHover.hovered ? 2.0 : 0.0
        Behavior on angle {
            NumberAnimation { duration: Theme.durBase
                              easing.type: Easing.OutCubic }
        }
    }

    // sparkline sublayer (baseline hugging the bottom edge). Inset horizontally
    // by the card radius: clip only trims the bounding box, so a line running
    // into the corner arcs would paint outside the rounded border.
    SparkChart {
        visible: stat.sparkVisible
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: stat.radius
        anchors.rightMargin: stat.radius
        anchors.bottomMargin: 1
        height: 38
        opacity: 0.95
        series: stat.sparkSeries
        lineColor: stat.accent
        minValue: stat.sparkFloor
        maxValue: stat._sparkMax
    }

    Column {
        anchors.fill: parent
        anchors.margins: Theme.space_m
        spacing: 2

        Row {
            spacing: Theme.space_xs
            AppIcon {
                visible: stat.iconName !== ""
                name: stat.iconName
                size: 15
                color: stat.accent
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: stat.label.toUpperCase()
                color: Theme.textDim
                font.pixelSize: Theme.sizeCaption
                font.family: Theme.fontFamily
                font.letterSpacing: 1.2
                font.weight: Font.Medium
                anchors.verticalCenter: parent.verticalCenter
            }
            // delta badge (green up / red down / dim flat)
            Rectangle {
                visible: stat.delta !== 0
                anchors.verticalCenter: parent.verticalCenter
                width: deltaRow.width + 2 * Theme.space_xs
                height: 16
                radius: Theme.radiusPill
                color: stat.delta > 0 ? Qt.alpha(Theme.success, 0.16)
                                      : Qt.alpha(Theme.error, 0.16)
                Row {
                    id: deltaRow
                    anchors.centerIn: parent
                    spacing: 2
                    AppIcon {
                        name: stat.delta > 0 ? "chevron-up" : "chevron-down"
                        size: 10
                        color: stat.delta > 0 ? Theme.success : Theme.error
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Text {
                        text: (stat.delta > 0 ? "+" : "") + stat.delta.toFixed(0) + "%"
                        color: stat.delta > 0 ? Theme.success : Theme.error
                        font.pixelSize: 9
                        font.family: Theme.monoFamily
                        font.weight: Font.DemiBold
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
            }
        }

        Row {
            spacing: Theme.space_xs
            NumberTicker {
                value: stat.value
                decimals: stat.decimals
                font.pixelSize: stat.valueSize
                font.weight: Font.DemiBold
                color: Theme.textMain
            }
            Text {
                visible: stat.unit !== ""
                text: stat.unit
                color: Theme.textDim
                font.pixelSize: Theme.sizeBody
                font.family: Theme.monoFamily
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 4
            }
        }
    }
}
