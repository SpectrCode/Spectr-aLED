// Self-contained preview renderer: same texture everywhere (dock, page slot,
// float window) — PS2 "different host, same texture".
// Updates are event-driven: bridge.previewFrameChanged(stream, id) bumps the
// image URL cache-buster. The pump (PS5) skips work when nothing is visible.
import QtQuick
import QtQuick.Window
import Spectr

Rectangle {
    id: feed

    property int stream: 1
    property int frameId: -1
    // 0: PreserveAspectFit (default), 1: Stretch, 2: 1:1 (actual size, clip)
    property int fillModeIdx: 0
    property bool live: bridge ? bridge.previewActive(stream) : false

    color: "#000000"
    radius: Theme.radiusSm
    border.width: 1
    border.color: Theme.border
    clip: true

    Connections {
        target: bridge
        enabled: bridge !== null
        function onPreviewFrameChanged(s, id) {
            if (s === feed.stream && feed.live) feed.frameId = id
        }
        function onPreviewFlagsChanged() {
            var on = bridge.previewActive(feed.stream)
            if (on !== feed.live) {
                // off -> clear the last frame (back to the black "Preview off"
                // state); on -> wait for the first queued frame
                feed.frameId = -1
            }
            feed.live = on
        }
    }

    // PS5 pump gate: register exactly one feed_enter/feed_leave pair per live
    // preview surface. Gate input: window visibility AND the item being
    // visible (hidden dock slot and parked pages unregister; the window-hidden
    // signal covers the suspended/offscreen case so the pump never starves
    // a queue behind an invisible host).
    property bool registered: false
    property bool windowVisible: true
    readonly property bool pumpActive: windowVisible && visible
    readonly property bool pumpCapable:
        bridge !== null && bridge !== undefined && bridge.feedActive !== undefined

    function syncPump() {
        if (!pumpCapable) return
        if (pumpActive && !registered) { bridge.feedActive(true); registered = true }
        else if (!pumpActive && registered) { bridge.feedActive(false); registered = false }
    }
    onPumpActiveChanged: syncPump()
    Component.onCompleted: {
        var w = Window.window
        if (w) {
            winVisConn.target = w
            windowVisible = w.visible
        }
        syncPump()
    }
    Component.onDestruction: if (registered && pumpCapable) bridge.feedActive(false)

    Connections {
        id: winVisConn
        function onVisibleChanged() {
            var w = winVisConn.target as Window
            feed.windowVisible = w ? w.visible : true
        }
    }

    // fit / stretch fill the slot; 1:1 paints the frame at native pixel size
    // centered (clip:true crops the overflow). Two layered Images instead of
    // fiddling with anchor targets at runtime.
    Image {
        id: img
        anchors.fill: parent
        anchors.margins: feed.fillModeIdx === 0 ? 1 : 0
        visible: feed.frameId > 0 && feed.fillModeIdx !== 2
        fillMode: feed.fillModeIdx === 1 ? Image.Stretch
                                         : Image.PreserveAspectFit
        // image://preview/<stream> is served by the PreviewHost
        // QQuickImageProvider; ?n=<frame> busts the URL cache per frame.
        cache: false
        source: feed.frameId > 0
                ? "image://preview/" + feed.stream + "?n=" + feed.frameId
                : ""
        smooth: false
    }
    Image {
        id: img11
        anchors.centerIn: parent
        visible: feed.frameId > 0 && feed.fillModeIdx === 2
        fillMode: Image.PreserveAspectFit   // implicit size == native frame size
        cache: false
        source: img.source
        width: Math.max(implicitWidth, 1)
        height: Math.max(implicitHeight, 1)
        smooth: false
    }

    Text {
        anchors.centerIn: parent
        visible: img.source === "" || feed.frameId <= 0
        text: feed.live ? "Waiting for frames" : "Preview off"
        color: Theme.textDim
        font.pixelSize: Theme.sizeBody
        font.family: Theme.fontFamily
    }
}
