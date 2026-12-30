// Card container: elevated surface, shadow via MultiEffect (V6), header with
// optional icon, content slot (4.2 Cards / 4.3).
//
// D4.2 landing edition: hover lifts the card 2 px (+elevation, accent edge
// via HoverHandler — non-invasive, never eats clicks), optional `accent`
// stripe gives the card a section identity color (Theme.sectionAccent[..]).
//
// Structure note: the old version used Controls.Frame, but AppCard declares
// `default property alias content: slot.data`, so every child (including the
// shadow MultiEffect) landed inside `slot` and could NOT anchor to the
// background Rectangle ("Cannot anchor to an item that isn't a parent or
// sibling"). Root is a plain Item now: shadow + bg are real siblings.
import QtQuick
import QtQuick.Effects
import Spectr

Item {
    id: root

    property string title: ""
    property string iconName: ""
    property real cardWidth: 320
    property color accent: "transparent"   // D4.2 identity stripe (optional)
    property bool hoverLift: true          // D4.2 motion flag
    // secondary frame color: hosts may raise the contrast when the card
    // rides a plain window background (floats) instead of a shell page
    property color borderColor: Theme.border
    // framed=false: integrated inner block — no surface, no border, no shadow
    // (the parent card supplies the background).
    property bool framed: true
    default property alias content: slot.data
    readonly property real availableWidth: bg.width - 2 * Theme.space_m
    // height the title row + column spacing eat from the content area
    // (0 when the header is hidden) — lets pages size a filling child
    // against the viewport bottom without knowing the internal layout.
    readonly property real headerHeight:
        titleRow.visible ? titleRow.height + cardColumn.spacing : 0

    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software

    implicitWidth: cardWidth
    implicitHeight: cardColumn.height + 2 * Theme.space_m
    height: implicitHeight

    HoverHandler {
        id: cardHover
        enabled: root.hoverLift
    }
    Translate {
        id: lift
        y: root.hoverLift && cardHover.hovered && !root.software ? -2 : 0
        Behavior on y {
            NumberAnimation { duration: Theme.durBase
                              easing.type: Easing.OutCubic }
        }
    }
    transform: lift

    Rectangle {
        id: bg
        anchors.fill: parent
        radius: Theme.radiusMd
        color: root.framed ? Theme.bgElevated : "transparent"
        border.width: root.framed ? 1 : 0
        border.color: cardHover.hovered ? Qt.alpha(Theme.accent, 0.55)
                                        : root.borderColor
        Behavior on border.color { ColorAnimation { duration: Theme.durFast } }

        // D4.2 left identity stripe (neon edge when accent is set)
        Rectangle {
            visible: root.accent.a > 0
            anchors.left: parent.left
            anchors.leftMargin: 1
            anchors.top: parent.top
            anchors.topMargin: Theme.radiusMd + 2
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Theme.radiusMd + 2
            width: 3
            radius: 2
            color: root.accent
            opacity: cardHover.hovered ? 1.0 : 0.8
            Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
        }
    }

    MultiEffect {
        id: shadow
        anchors.fill: bg
        anchors.margins: -10
        source: bg
        shadowEnabled: root.framed
        shadowColor: Theme.shadow
        // hover bump: elevation 1 -> 2 (D0 token recipe)
        shadowBlur: cardHover.hovered ? 0.34 : 0.22
        shadowVerticalOffset: cardHover.hovered ? Theme.elY2 : 5
        shadowHorizontalOffset: 0
        paddingRect: Qt.rect(10, 10, bg.width + 20, bg.height + 20)
        z: -1
        Behavior on shadowBlur {
            NumberAnimation { duration: Theme.durBase }
        }
    }

    Column {
        id: cardColumn
        // No clip: the slider thumb glow (MultiEffect halo) and the drag
        // value bubble hang outside the slider bounds and must not be
        // cropped at the card edges.
        x: Theme.space_m
        y: Theme.space_m
        width: bg.width - 2 * Theme.space_m
        spacing: Theme.space_s

        Row {
            id: titleRow
            spacing: Theme.space_s
            visible: root.title !== "" || root.iconName !== ""
            AppIcon {
                visible: root.iconName !== ""
                name: root.iconName
                size: 18
                color: root.accent.a > 0 ? root.accent : Theme.accent
            }
            Text {
                text: root.title
                color: Theme.textMain
                font.pixelSize: Theme.sizeHeading
                font.family: Theme.fontFamily
                font.weight: Font.DemiBold
            }
        }

        // Column (not a bare Item) so that cards with 2+ direct children
        // stack vertically instead of all landing at (0,0) and overlapping;
        // a single child behaves exactly as before.
        Column {
            id: slot
            width: parent.width
            spacing: Theme.space_s
        }
    }
}
