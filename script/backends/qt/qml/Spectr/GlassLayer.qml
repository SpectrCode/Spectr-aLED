// D2.3 glass surface (no backdrop-blur, budget-safe): semi-transparent
// fill + 1px gradient border + top inner highlight line. Use inside bars,
// popups, floats — anywhere content should float over the mesh backdrop.
// tint/alpha tunable per usage; `opaqueOnSoftware` keeps the widget readable
// on renderers without compositing finesse (same look, just less glass).
import QtQuick
import Spectr

Rectangle {
    id: glass

    property color tint: Theme.bgElevated
    property real alpha: 0.82
    property bool hairline: true      // top inner highlight line

    radius: Theme.radiusMd
    // no bridge (showcase) => backdrop considered on: glass look visible
    color: Qt.alpha(tint,
                    typeof bridge !== "undefined" && bridge !== null
                    && !bridge.getBool("shell.backdrop") ? 1.0 : alpha)
    border.width: 1
    border.color: Qt.alpha(Theme.border, 0.9)

    // top highlight: the glass "edge catch"
    Rectangle {
        visible: glass.hairline
        anchors.top: parent.top
        anchors.topMargin: 1
        anchors.left: parent.left
        anchors.leftMargin: glass.radius
        anchors.right: parent.right
        anchors.rightMargin: glass.radius
        height: 1
        color: Qt.alpha(Theme.textMain, 0.10)
    }
}
