// Generic non-empty page stand-in for phases 3-4 (F2.3 allows placeholders:
// all rail labels and routing live, content fills in later phases).
import QtQuick
import Spectr

Flickable {
    id: page

    property string pageId: "info"
    property string headline: bridge.L["Page"]
    property string phase: "3"
    clip: true
    contentHeight: col.y + col.height + Theme.page_pad

    Column {
        id: col
objectName: "pageGutter"
        // Standard page gutter (see Capture.qml header note).
        x: Theme.page_pad
        y: Theme.page_pad
        width: Math.max(320, page.width - 2 * Theme.page_pad)
        spacing: Theme.space_m

        PageHeader {
            pageId: headline.toLowerCase()
            eyebrow: "Coming soon"
            title: headline
            subtitle: phase === "5"
                      ? "Full editor ships with the heavy QML screens"
                      : "Full controls ship in this phase"
        }

        RevealItem {
            revealIndex: 0
            width: parent.width
            height: card.height
            AppCard {
                id: card
                title: bridge.L["Scaffold"]
                iconName: pageId === "wled" ? "wifi" : pageId === "power" ? "bolt"
                       : pageId === "mapping" ? "grid" : pageId === "calibration" ? "gauge" : "info"
                cardWidth: parent.width

                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: bridge.L["Rail position and state routing are live; "]
                          + "settings for this section arrive with the matching phase. "
                            + "The rest of the window (toggles, preview, hotkeys) already works."
                    color: Theme.textDim
                    font.pixelSize: Theme.sizeBody
                    font.family: Theme.fontFamily
                }
            }
        }
    }
}
