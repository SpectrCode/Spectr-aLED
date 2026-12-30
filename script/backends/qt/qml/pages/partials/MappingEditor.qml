// MappingEditor (F5.1): LED matrix canvas with rainbow index, line-mode
// edits through bridge.map* slots (single source of truth stays in Python),
// zoom/pan (PinchArea + MouseArea + wheel zoom + mouse edge pan,
// QtQuick.Handlers is absent, V2),
// A-point ghost with live collision highlight, autosave tick indicator.
// All cell math (numbering/collision) is done by mapping.model on Python.
import QtQuick
import Spectr

Item {
    id: ed

    property var snap: ({})
    property var pal: []
    property bool ready: bridge !== null

    // view transform: user zoom * cell size (baseCell), centered origin
    property real zoom: 1.0
    property real panX: 0
    property real panY: 0
    property int hoverR: -1
    property int hoverC: -1
    property bool draggingPan: false

    // Scroll gutters: the canvas is inset by `gutter` px on the right and
    // bottom; the scrollbars live strictly OUTSIDE the clickable canvas, so
    // a track click can never become a false LED click. viewW/viewH are the
    // canvas viewport size every fit/origin/pan formula must use.
    readonly property real gutter: 16
    readonly property real viewW: Math.max(1, width - gutter)
    readonly property real viewH: Math.max(1, height - gutter)

    // pan extents for the scrollbars (grid larger than the viewport)
    readonly property real contentW: cols * cellPx()
    readonly property real contentH: rows * cellPx()
    readonly property real maxX: Math.max(0, (contentW - viewW) / 2 + Theme.space_l)
    readonly property real maxY: Math.max(0, (contentH - viewH) / 2 + Theme.space_l)
    readonly property bool scrollX: maxX > 0
    readonly property bool scrollY: maxY > 0

    readonly property int rows: Math.max(1, snap.rows ?? 10)
    readonly property int cols: Math.max(1, snap.cols ?? 10)
    readonly property bool pending: snap.pending ?? false
    readonly property var tempStart: snap.tempStart ?? null
    // "Cell" toolbar field: pixels of one cell at zoom 1.0 (Tk parity) —
    // the grid is no longer stretched to the viewport; double click refits.
    readonly property real baseCell: Math.max(1, snap.cellSize ?? 25)

    implicitWidth: 600
    implicitHeight: 420

    function cellPx() {
        return Math.max(2, baseCell * zoom)
    }
    function originX() { return (viewW - cols * cellPx()) / 2 + panX }
    function originY() { return (viewH - rows * cellPx()) / 2 + panY }
    function cellAt(mx, my) {
        var s = cellPx()
        var c = Math.floor((mx - originX()) / s)
        var r = Math.floor((my - originY()) / s)
        if (r < 0 || r >= rows || c < 0 || c >= cols) return null
        return [r, c]
    }
    function fitView() {
        var f = Math.min(viewW / (cols * baseCell), viewH / (rows * baseCell))
        zoom = Math.max(0.2, Math.min(20.0, f))
        panX = 0
        panY = 0
    }
    function colorOf(n) {
        if (pal.length === 0) return Theme.accent
        return pal[(n - 1) % pal.length]
    }
    // contrast-aware index ink: dark on bright rainbow fills, white on dark
    function textColorFor(col) {
        var h = String(col)
        if (h.length < 7 || h.charAt(0) !== "#") return "#ffffff"
        // QColor.toString yields "#aarrggbb"; palette items are "#rrggbb"
        var o = h.length >= 9 ? 2 : 1
        var r = parseInt(h.substring(o, o + 2), 16)
        var g = parseInt(h.substring(o + 2, o + 4), 16)
        var b = parseInt(h.substring(o + 4, o + 6), 16)
        return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 > 0.55
               ? "#151621" : "#ffffff"
    }
    function ghostCollides() {
        if (!pending || tempStart === null) return false
        if (hoverR < 0) return false
        if (tempStart[0] === hoverR && tempStart[1] === hoverC) return false
        if (tempStart[0] !== hoverR && tempStart[1] !== hoverC) return false
        return bridge.mapCollision(tempStart[0], tempStart[1], hoverR, hoverC)
    }

    // both layers must repaint together (cells below, text above)
    function repaint() {
        cellsCanvas.requestPaint()
        labelsCanvas.requestPaint()
    }

    onSnapChanged: ed.repaint()
    onPalChanged: ed.repaint()
    onBaseCellChanged: ed.repaint()
    onWidthChanged: ed.repaint()
    onHeightChanged: ed.repaint()
    onZoomChanged: ed.repaint()
    onPanXChanged: ed.repaint()
    onPanYChanged: ed.repaint()
    onHoverRChanged: ed.repaint()
    onHoverCChanged: ed.repaint()

    Rectangle {
        anchors.fill: parent
        anchors.rightMargin: ed.gutter
        anchors.bottomMargin: ed.gutter
        radius: Theme.radiusSm
        color: "#2b3041"
        border.width: 1
        border.color: Theme.border
    }

    // Two stacked canvases: the index text lives on a second crisp layer
    // ABOVE the cells. Canvas.Cooperative is prone to stale-frame ghosting
    // on zoom/pan repaints -> Threaded.
    Canvas {
        id: cellsCanvas
        anchors.fill: parent
        anchors.rightMargin: ed.gutter
        anchors.bottomMargin: ed.gutter
        antialiasing: true
        renderStrategy: Canvas.Threaded

        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var s = ed.cellPx()
            var ox = ed.originX(), oy = ed.originY()
            var gridBorder = Qt.rgba(0.255, 0.282, 0.408, 1.0)   // #414868

            // occupied-cell colors from the Python layout (first coverage)
            var cells = ed.snap.cells ?? []
            for (var i = 0; i < cells.length; ++i) {
                var cell = cells[i]
                var cx = ox + cell.c * s
                var cy = oy + cell.r * s
                ctx.fillStyle = ed.colorOf(cell.n)
                ctx.fillRect(cx + 0.5, cy + 0.5, s - 1, s - 1)
            }

            // committed segments are NOT painted as lines (they used to cover
            // the LED numbers); the white guide exists only during selection
            // (the A->hover ghost below), approval leaves just the cells

            // grid hairlines over everything (Tk outline parity); snapped to
            // half-pixels so the (now antialiased) canvas keeps them crisp
            ctx.strokeStyle = gridBorder
            ctx.lineWidth = 1
            var rr, cc, gx, gy
            for (cc = 0; cc <= ed.cols; ++cc) {
                gx = Math.round(ox + cc * s) + 0.5
                ctx.beginPath(); ctx.moveTo(gx, oy); ctx.lineTo(gx, oy + ed.rows * s); ctx.stroke()
            }
            for (rr = 0; rr <= ed.rows; ++rr) {
                gy = Math.round(oy + rr * s) + 0.5
                ctx.beginPath(); ctx.moveTo(ox, gy); ctx.lineTo(ox + ed.cols * s, gy); ctx.stroke()
            }

            // pending first point + ghost segment (A parity, F5.1 live preview)
            if (ed.pending && ed.tempStart !== null) {
                var ax = ox + (ed.tempStart[1] + 0.5) * s
                var ay = oy + (ed.tempStart[0] + 0.5) * s
                var coll = ed.ghostCollides()
                if (ed.hoverR >= 0 && (ed.hoverR === ed.tempStart[0]
                                       || ed.hoverC === ed.tempStart[1])) {
                    ctx.strokeStyle = coll ? Qt.rgba(0.969, 0.463, 0.557, 0.95)
                                           : Qt.rgba(1, 1, 1, 0.7)
                    ctx.lineWidth = Math.max(1, s * 0.08)
                    ctx.beginPath()
                    ctx.moveTo(ax, ay)
                    ctx.lineTo(ox + (ed.hoverC + 0.5) * s,
                               oy + (ed.hoverR + 0.5) * s)
                    ctx.stroke()
                }
                ctx.fillStyle = "#7aa2f7"
                ctx.fillRect(ox + ed.tempStart[1] * s + 0.5,
                             oy + ed.tempStart[0] * s + 0.5, s - 1, s - 1)
                ctx.strokeStyle = coll ? Theme.error : "#ffffff"
                ctx.lineWidth = 2
                ctx.strokeRect(ox + ed.tempStart[1] * s + 1,
                               oy + ed.tempStart[0] * s + 1, s - 2, s - 2)
            }

            // hover cell outline (live pointer feedback)
            if (ed.hoverR >= 0 && ed.hoverC >= 0) {
                ctx.strokeStyle = Qt.rgba(0.478, 0.635, 0.969, 0.55)
                ctx.lineWidth = 1
                ctx.strokeRect(ox + ed.hoverC * s + 1, oy + ed.hoverR * s + 1,
                               s - 2, s - 2)
            }
        }
    }

    Canvas {
        id: labelsCanvas
        anchors.fill: parent
        anchors.rightMargin: ed.gutter
        anchors.bottomMargin: ed.gutter
        antialiasing: true
        renderStrategy: Canvas.Threaded

        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var s = ed.cellPx()
            var ox = ed.originX(), oy = ed.originY()
            var cells = ed.snap.cells ?? []

            // index numbers (only when they fit): the font scales WITH the
            // cell (zoom / Cell field) and the ink flips to dark on bright
            // fills, so digits stay readable on saturated rainbow colors
            if (s >= 14) {
                ctx.textAlign = "center"
                ctx.textBaseline = "middle"
                for (var k = 0; k < cells.length; ++k) {
                    var cl = cells[k]
                    var label = String(cl.n)
                    // Consolas digit advance ~ 0.55 em: keep multi-digit
                    // indices inside the cell at any zoom
                    var fs = Math.min(s * 0.45, (s - 2) / (0.55 * label.length))
                    fs = Math.max(6, Math.min(Math.round(fs), 96))
                    ctx.font = fs + "px Consolas, monospace"
                    ctx.fillStyle = ed.textColorFor(ed.colorOf(cl.n))
                    ctx.fillText(label, ox + (cl.c + 0.5) * s,
                                 oy + (cl.r + 0.5) * s + 1)
                }
            }

            if (ed.pending && ed.tempStart !== null && s >= 14) {
                ctx.textAlign = "center"
                ctx.textBaseline = "middle"
                ctx.fillStyle = ed.textColorFor("#7aa2f7")
                ctx.font = "bold " + Math.max(6, Math.min(Math.round(s * 0.45), 96))
                    + "px Consolas, monospace"
                ctx.fillText("A", ox + (ed.tempStart[1] + 0.5) * s,
                             oy + (ed.tempStart[0] + 0.5) * s + 1)
            }
        }
    }

    // ------------------------------------------------------- interactions
    function clampPan() {
        panX = Math.max(-maxX, Math.min(maxX, panX))
        panY = Math.max(-maxY, Math.min(maxY, panY))
    }
    // pan <-> scrollbar thumb fraction (thumb at 0 shows the left/top edge)
    function setPanFromThumbX(f) {
        if (maxX > 0) panX = maxX * (1 - 2 * Math.max(0, Math.min(1, f)))
    }
    function setPanFromThumbY(f) {
        if (maxY > 0) panY = maxY * (1 - 2 * Math.max(0, Math.min(1, f)))
    }
    function zoomTo(newZoom, wx, wy) {
        var nz = Math.max(0.2, Math.min(20.0, newZoom))
        var s = cellPx()
        var s2 = Math.max(2, baseCell * nz)
        // keep the grid point under (wx, wy) stable through the zoom
        panX = wx - (viewW - cols * s2) / 2 - ((wx - originX()) / s) * s2
        panY = wy - (viewH - rows * s2) / 2 - ((wy - originY()) / s) * s2
        zoom = nz
        clampPan()
    }

    // ------------------------------------------------ mouse edge pan
    // Gliding the pointer past a canvas edge (into the scrollbar gutters or
    // the page padding around the editor) keeps scrolling the view toward
    // the pointer: the grid slides away from the cursor and reveals content
    // on that side (edge-scroll convention, not the grab-drag one). The
    // step ramps with the distance outside so a slight overshoot creeps and
    // a firm push runs; motion stops the moment the cursor re-enters the
    // canvas or leaves the hover zone.
    readonly property real edgeReach: 56
    property int edgeDirX: 0
    property int edgeDirY: 0
    property real edgeSpeedX: 0
    property real edgeSpeedY: 0

    function edgeSpeed(d) {
        return 2 + 8 * Math.min(1, d / edgeReach)   // px per tick @ ~60 fps
    }
    // canvas-space pointer coords (zone origin sits edgeReach outside)
    function edgeUpdate(cx, cy) {
        if (draggingPan) return
        var dx = 0, dy = 0, sx = 0.0, sy = 0.0
        if (maxX > 0 && cx < 0) { dx = 1; sx = edgeSpeed(-cx) }
        else if (maxX > 0 && cx > viewW) { dx = -1; sx = edgeSpeed(cx - viewW) }
        if (maxY > 0 && cy < 0) { dy = 1; sy = edgeSpeed(-cy) }
        else if (maxY > 0 && cy > viewH) { dy = -1; sy = edgeSpeed(cy - viewH) }
        edgeDirX = dx; edgeDirY = dy
        edgeSpeedX = sx; edgeSpeedY = sy
        if (dx !== 0 || dy !== 0) edgePanTimer.start()
        else edgePanTimer.stop()
    }
    function edgeClear() { edgeUpdate(viewW / 2, viewH / 2) }

    // Declared before PinchArea on purpose: it only owns hover OUTSIDE the
    // canvas (plain Rectangles never eat input), inside it the canvas
    // MouseArea keeps priority exactly as before. acceptedButtons: NoButton
    // means it can never swallow clicks/wheel from the editor.
    MouseArea {
        id: edgeZone
        x: -ed.edgeReach
        y: -ed.edgeReach
        width: ed.width + 2 * ed.edgeReach
        height: ed.height + 2 * ed.edgeReach
        acceptedButtons: Qt.NoButton
        hoverEnabled: true
        onPositionChanged: m => ed.edgeUpdate(m.x - ed.edgeReach, m.y - ed.edgeReach)
        onExited: ed.edgeClear()
        onContainsMouseChanged: if (!containsMouse) ed.edgeClear()
    }

    Timer {
        id: edgePanTimer
        interval: 16
        repeat: true
        triggeredOnStart: true
        onTriggered: {
            if (ed.edgeDirX === 0 && ed.edgeDirY === 0) { edgePanTimer.stop(); return }
            ed.panX += ed.edgeDirX * ed.edgeSpeedX
            ed.panY += ed.edgeDirY * ed.edgeSpeedY
            ed.clampPan()
        }
    }

    PinchArea {
        id: pinchArea
        anchors.fill: parent
        anchors.rightMargin: ed.gutter
        anchors.bottomMargin: ed.gutter
        property real startZoom: 1.0
        // attached `pinch` (QQuickPinch) carries the scale limits; drag math
        // arrives in the QQuickPinchEvent signal parameter (scale/center).
        pinch.minimumScale: 0.2
        pinch.maximumScale: 20.0
        onPinchStarted: { pinchArea.startZoom = ed.zoom }
        onPinchUpdated: me => {
            ed.zoomTo(pinchArea.startZoom * me.scale, me.center.x, me.center.y)
        }

        MouseArea {
            id: mouse
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
            property real lastX: 0
            property real lastY: 0

            function pointerCell(mx, my) {
                var cell = ed.cellAt(mx, my)
                if (cell === null) { ed.hoverR = -1; ed.hoverC = -1 }
                else { ed.hoverR = cell[0]; ed.hoverC = cell[1] }
                return cell
            }

            onPressed: m => {
                mouse.lastX = m.x
                mouse.lastY = m.y
                if (m.button === Qt.MiddleButton) {
                    ed.draggingPan = true
                    return
                }
                if (!ed.ready) return
                var cell = pointerCell(m.x, m.y)
                if (cell === null) return
                if (m.button === Qt.LeftButton) bridge.mapLeftClick(cell[0], cell[1])
                else bridge.mapRightClick(cell[0], cell[1])
            }
            onPositionChanged: m => {
                if (ed.draggingPan) {
                    ed.panX += m.x - mouse.lastX
                    ed.panY += m.y - mouse.lastY
                    mouse.lastX = m.x
                    mouse.lastY = m.y
                    ed.clampPan()
                    return
                }
                pointerCell(m.x, m.y)
            }
            onReleased: m => {
                if (m.button === Qt.MiddleButton) ed.draggingPan = false
            }
            onCanceled: ed.draggingPan = false
            onDoubleClicked: ed.fitView()
            // wheel zooms the grid about the cursor (Mapping page only; other
            // pages/windows keep their normal wheel-scroll behavior)
            onWheel: w => {
                if (w.angleDelta.y === 0) return
                var factor = w.angleDelta.y > 0 ? 1.15 : 1 / 1.15
                ed.zoomTo(ed.zoom * factor, w.x, w.y)
                w.accepted = true
            }
        }
    }

    // -------------------------------------------------- scrollbars (big maps)
    // Appear only when the grid overflows the viewport; the thumb length is
    // the visible share, dragging writes panX/panY (same state as middle-drag
    // pan and fitView). The x/y bindings are re-installed after each drag
    // because MouseArea's drag.target overwrites them imperatively.
    Rectangle {
        id: hBar
        visible: ed.scrollX
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 3
        anchors.left: cellsCanvas.left
        anchors.right: cellsCanvas.right
        height: 10
        radius: 5
        color: Qt.alpha(Theme.bg, 0.92)
        border.width: 1
        border.color: Theme.border
        Rectangle {
            id: hThumb
            width: Math.max(28, Math.min(hBar.width, ed.viewW / Math.max(1, ed.contentW) * hBar.width))
            height: 6
            anchors.verticalCenter: parent.verticalCenter
            radius: 3
            color: hDrag.drag.active ? Theme.accent : Theme.textDim
            opacity: hDrag.containsMouse ? 1.0 : 0.8
            x: ed.maxX > 0 ? ((ed.maxX - ed.panX) / (2 * ed.maxX))
                           * (hBar.width - hThumb.width) : 0
            Behavior on color { ColorAnimation { duration: Theme.durFast } }
            Behavior on opacity { ColorAnimation { duration: Theme.durFast } }
            MouseArea {
                id: hDrag
                anchors.fill: parent
                hoverEnabled: true
                drag.target: parent
                drag.axis: Drag.XAxis
                drag.minimumX: 0
                drag.maximumX: Math.max(0, hBar.width - parent.width)
                cursorShape: drag.active ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                onPositionChanged: if (drag.active)
                    ed.setPanFromThumbX(parent.x / Math.max(1, hBar.width - parent.width))
                onReleased: hThumb.x = Qt.binding(function () {
                    return ed.maxX > 0 ? ((ed.maxX - ed.panX) / (2 * ed.maxX))
                                       * (hBar.width - hThumb.width) : 0
                })
            }
        }
    }
    Rectangle {
        id: vBar
        visible: ed.scrollY
        anchors.right: parent.right
        anchors.rightMargin: 3
        anchors.top: cellsCanvas.top
        anchors.bottom: cellsCanvas.bottom
        width: 10
        radius: 5
        color: Qt.alpha(Theme.bg, 0.92)
        border.width: 1
        border.color: Theme.border
        Rectangle {
            id: vThumb
            width: 6
            height: Math.max(28, Math.min(vBar.height, ed.viewH / Math.max(1, ed.contentH) * vBar.height))
            anchors.horizontalCenter: parent.horizontalCenter
            radius: 3
            color: vDrag.drag.active ? Theme.accent : Theme.textDim
            opacity: vDrag.containsMouse ? 1.0 : 0.8
            y: ed.maxY > 0 ? ((ed.maxY - ed.panY) / (2 * ed.maxY))
                           * (vBar.height - vThumb.height) : 0
            Behavior on color { ColorAnimation { duration: Theme.durFast } }
            Behavior on opacity { ColorAnimation { duration: Theme.durFast } }
            MouseArea {
                id: vDrag
                anchors.fill: parent
                hoverEnabled: true
                drag.target: parent
                drag.axis: Drag.YAxis
                drag.minimumY: 0
                drag.maximumY: Math.max(0, vBar.height - parent.height)
                cursorShape: drag.active ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                onPositionChanged: if (drag.active)
                    ed.setPanFromThumbY(parent.y / Math.max(1, vBar.height - parent.height))
                onReleased: vThumb.y = Qt.binding(function () {
                    return ed.maxY > 0 ? ((ed.maxY - ed.panY) / (2 * ed.maxY))
                                       * (vBar.height - vThumb.height) : 0
                })
            }
        }
    }

    // empty-state hint (fresh matrix, nothing placed yet)
    Text {
        anchors.centerIn: cellsCanvas
        visible: (ed.snap.ledCount ?? 0) === 0 && !ed.pending
        text: "Left click: first point, then second point (line mode).\n"
              + "Right click: single LED. Wheel: zoom. Middle drag or moving "
              + "the mouse past a canvas edge: pan. Double click: fit."
        horizontalAlignment: Text.AlignHCenter
        color: Theme.textDim
        font.pixelSize: Theme.sizeBody
        font.family: Theme.fontFamily
        opacity: 0.75
    }
}
