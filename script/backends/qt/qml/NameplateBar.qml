// Incoming signal nameplate (K12, 4.4.4): compact single-line strip hosted
// inline in the status bar: resolution class · signal type · output mode ·
// peak nits · avg nits (HDR only).
import QtQuick
import Spectr

Row {
    id: bar

    property var plate: bridge ? bridge.nameplate : ({})

    spacing: Theme.space_xs

    Connections {
        target: bridge
        enabled: bridge !== null
        function onNameplateChanged() { bar.plate = bridge.nameplate }
    }

    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: bar.plate.resolution ?? "No signal"
        color: bar.plate.signal ? Theme.textMain : Theme.textDim
        font.family: Theme.monoFamily
        font.pixelSize: Theme.sizeBody - 1
        font.weight: Font.DemiBold
    }
    Dot {}
    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: bar.plate.hdr ? "HDR" : "SDR"
        color: bar.plate.hdr ? Theme.accent : Theme.textDim
        font.family: Theme.monoFamily
        font.pixelSize: Theme.sizeBody - 1
        font.weight: Font.DemiBold
    }
    Dot {}
    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: bar.plate.mode ?? "Matrix"
        color: Theme.textDim
        font.family: Theme.monoFamily
        font.pixelSize: Theme.sizeBody - 1
    }
    Dot {}
    NumberTicker {
        anchors.verticalCenter: parent.verticalCenter
        value: bar.plate.hdr ? (bar.plate.peakNits ?? 0) : 0
        decimals: 0
        font.pixelSize: Theme.sizeBody - 1
        color: bar.plate.hdr ? Theme.accent : Theme.textDim
    }
    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: bar.plate.hdr ? "nits peak" : "nits —"
        color: Theme.textDim
        font.pixelSize: Theme.sizeBody - 1
        font.family: Theme.fontFamily
    }
    Dot { visible: bar.plate.hdr ? true : false }
    NumberTicker {
        visible: bar.plate.hdr ? true : false
        anchors.verticalCenter: parent.verticalCenter
        value: bar.plate.avgNits ?? 0
        decimals: 0
        font.pixelSize: Theme.sizeBody - 1
        color: Theme.textMain
    }
    Text {
        visible: bar.plate.hdr ? true : false
        anchors.verticalCenter: parent.verticalCenter
        text: "nits avg"
        color: Theme.textDim
        font.pixelSize: Theme.sizeBody - 1
        font.family: Theme.fontFamily
    }

    component Dot: Rectangle {
        width: 3; height: 3; radius: 1.5
        anchors.verticalCenter: parent.verticalCenter
        color: Theme.textDim
    }
}
