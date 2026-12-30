// One rail position: page / action / toggle roles (roadmap 4.4.1, K1-K3, K13).
// normal / hover / active pill + 3px sliding accent indicator that belongs to
// the rail overlay, ripple on click, badge dot, tooltip in collapsed mode.
import QtQuick
import QtQuick.Controls.Basic
import Spectr

AbstractButton {
    id: root

    property string label: ""
    property string iconName: "info"
    property string role: "page"          // "page" | "action" | "toggle"
    property string pageId: ""            // page role id: drives the accent wash
                                          // (same per-page accent as the header)
    // accent identity for the header-style wash: per-page section accent for
    // page positions, general accent for actions/toggles
    readonly property color washColor:
        pageId !== "" ? Theme.sectionAccent(pageId) : Theme.accent
    property bool collapsed: false
    property real expandProgress: 1       // rail width phase: 1 expanded, 0 collapsed
    property bool railActive: false       // current page (page role)
    property bool lit: false              // toggle on (preview lit)
    property bool hl: false               // success highlight (capture mode active)
    property color hlColor: Theme.success // highlight color (default green)
    property bool busy: false
    property string badge: "none"         // "none" | "error" | "success" | "warning" | "info"
    // rail night backdrop on: the theme grays are too dark over the bright
    // terrace/ice art, so switch to lifted tints + dark halo for legibility
    property bool onArt: false
    readonly property color dimTint: onArt ? "#d2dbf6" : Theme.textDim
    readonly property color mainTint: onArt ? "#ffffff" : Theme.textMain
    readonly property color accentTint: onArt ? "#a9c8ff" : Theme.accent
    readonly property color hlTint: onArt ? "#c3ec8d" : hlColor
    readonly property color halo: Qt.rgba(0.012, 0.02, 0.055, 0.92)

    signal invoked()

    implicitHeight: 44
    hoverEnabled: true
    padding: 0
    spacing: Theme.space_s

    // effective opaque color behind the label (button background, or the
    // rail surface where the background is transparent) — the dissolve
    // veil paints with this color so it blends over any state
    readonly property color veilColor: bgRect.color.a > 0.01
        ? bgRect.color : (root.onArt ? "#101627" : Theme.bgElevated)

    contentItem: Item {
        implicitWidth: root.width > 0 ? root.width : 200
        height: root.implicitHeight

        Item {
            id: iconBox
            width: 24; height: 24
            // fixed icon column: pinned at the center of the *collapsed*
            // rail width, so the icons never move — the rail just shrinks
            // until they end up centered
            x: (Theme.navRailCollapsed - width) / 2
            anchors.verticalCenter: parent.verticalCenter

            AppIcon {
                anchors.centerIn: parent
                name: root.iconName
                size: 22
                // active position: the icon takes the header title block's
                // identity color (per-page section accent), same as the header
                // icon chip; hl (SDR/HDR mode active) tints the label text
                // green only, never the vector icon
                color: root.railActive || root.lit ? root.washColor
                       : root.hovered ? root.mainTint : root.dimTint
                opacity: root.enabled ? 1.0 : (root.onArt ? 0.72 : 0.45)
                shadowColor: root.onArt ? root.halo : "transparent"
                shadowBlur: root.onArt ? 0.3 : 0
                Behavior on color { ColorAnimation { duration: Theme.durFast } }
            }
            BusyIndicator {
                anchors.centerIn: parent
                width: 20; height: 20
                running: root.busy
                visible: root.busy
            }
            Rectangle {
                visible: root.badge !== "none"
                width: 8; height: 8; radius: 4
                x: parent.width - 6; y: 1
                color: root.badge === "error" ? Theme.error
                     : root.badge === "warning" ? Theme.warning
                     : root.badge === "success" ? Theme.success
                     : Theme.accent
                border.width: 1
                border.color: Theme.bg
            }
        }

        Text {
            id: labelText
            // stays opaque while the right-edge veil erodes it from the right,
            // then the whole text dissolves to transparent in the last phase
            visible: root.expandProgress > 0.001
            opacity: Math.min(1, root.expandProgress / 0.4)
            anchors.left: iconBox.right
            anchors.leftMargin: Theme.space_s
            anchors.verticalCenter: parent.verticalCenter
            text: root.label
            color: root.hl ? root.hlTint
                   : root.railActive || root.lit ? root.mainTint
                   : root.enabled ? root.dimTint
                   : (root.onArt ? "#93a6cf" : Theme.border)
            style: root.onArt ? Text.Raised : Text.Normal
            styleColor: root.halo
            font.pixelSize: Theme.sizeBody
            font.family: Theme.fontFamily
            font.weight: root.railActive || root.hl ? Font.DemiBold : Font.Normal
            Behavior on color { ColorAnimation { duration: Theme.durFast } }
        }

        Rectangle {
            id: dissolveVeil
            // paints the button's own background color back over the label
            // from the right edge inward as the rail shrinks: invisible over
            // the flat background, but erases the text from the right side. The
            // icon column sits left of the veil and never moves.
            // Over the night artwork (onArt) there is no flat surface to match,
            // so the opaque veil would paint a solid dark strip over the art for
            // the whole wipe window (exactly the "side strip" while collapsing/
            // expanding). Skip it there: the label still hides via the rail clip
            // + the expandProgress opacity fade, so it wipes with no mismatch.
            visible: !root.onArt
                     && root.expandProgress > 0.001
                     && root.expandProgress < 0.999
            anchors.left: iconBox.right
            anchors.leftMargin: Theme.space_s
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            readonly property real wipe: root.expandProgress  // 1 none, 0 all
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0
                               color: Qt.rgba(root.veilColor.r, root.veilColor.g, root.veilColor.b, 0.0) }
                GradientStop { position: Math.max(0.0, dissolveVeil.wipe - 0.35)
                               color: Qt.rgba(root.veilColor.r, root.veilColor.g, root.veilColor.b, 0.0) }
                GradientStop { position: Math.min(1.0, dissolveVeil.wipe + 0.05)
                               color: root.veilColor }
            }
        }
    }

    background: Item {
        // state pill (hover / active / pressed), shared with veilColor so the
        // label dissolve veil still matches the surface underneath
        Rectangle {
            id: bgRect
            anchors.fill: parent
            radius: Theme.radiusSm
            color: root.railActive || root.lit ? Theme.bgHover
                 : root.down ? Theme.border
                 : root.hovered ? Theme.bgHover : "transparent"
            Behavior on color { ColorAnimation { duration: Theme.durFast } }
            // under the rail night backdrop ("shader") the pill melts into the
            // artwork toward the right instead of stamping a solid slab over
            // it; classic flat rail keeps the opaque state color (null gradient)
            gradient: root.onArt ? bgFade : null
            Gradient {
                id: bgFade
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: bgRect.color }
                GradientStop { position: 0.55
                    color: Qt.rgba(bgRect.color.r, bgRect.color.g, bgRect.color.b,
                                   bgRect.color.a * 0.45) }
                GradientStop { position: 1.0
                    color: Qt.rgba(bgRect.color.r, bgRect.color.g, bgRect.color.b,
                                   0.0) }
            }
        }
        // header-style accent wash over the pill: the exact headerWash recipe
        // from Shell.qml (per-page accent, 0.20 -> 0.05 at 42% -> transparent,
        // left to right) so rail buttons carry the same gradient identity as
        // the top page block. Only while the position is active (current page
        // or lit toggle); fades in/out with the state change.
        Rectangle {
            id: accentWash
            anchors.fill: parent
            radius: Theme.radiusSm
            color: "transparent"
            opacity: root.railActive || root.lit ? 1.0 : 0.0
            Behavior on opacity {
                NumberAnimation { duration: Theme.durBase; easing.type: Easing.OutCubic }
            }
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0
                    color: Qt.alpha(root.washColor, 0.20) }
                GradientStop { position: 0.42
                    color: Qt.alpha(root.washColor, 0.05) }
                GradientStop { position: 1.0; color: "transparent" }
            }
        }
        Ripple { anchors.fill: parent; pressed: root.down; radius: Theme.radiusSm }
    }

    onPressedChanged: if (pressed) root.invoked()

    ToolTip {
        visible: root.collapsed && (root.hovered || root.down)
        delay: 300
        text: root.label
        contentItem: Text { text: root.label ? root.label : " "; color: Theme.textMain; font.pixelSize: Theme.sizeBody; font.family: Theme.fontFamily }
        background: Rectangle { color: Theme.bgElevated; border.color: Theme.border; radius: Theme.radiusSm }
    }
}
