// Page 5 — HDR PQ (4.4.2 p.5, F4.3): canonical header segment
// "Standard gamma <-> HDR PQ" (hdr_tonemap_mode, one per app; page 3 holds
// the synced copy), two PQ CurveSet editors stacked (K9), browser-tab
// Mono<->RGB per set (pq_rgb_mode values untouched), two preview slots.
import QtQuick
import Spectr
import "partials"

Item {
    id: page

    property string pageId: "hdrpq"
    property string headline: bridge.L["HDR PQ"]
    property string phase: "4"

    Flickable {
        id: flick
        anchors.fill: parent
        clip: true
        contentHeight: col.y + col.height + Theme.page_pad
        boundsBehavior: Flickable.StopAtBounds

        Column {
            id: col
objectName: "pageGutter"
            // Standard page gutter (see Capture.qml header note).
            x: Theme.page_pad
            y: Theme.page_pad
            width: Math.max(320, flick.width - 2 * Theme.page_pad)
            spacing: Theme.space_m + 20

            RevealItem {
                revealIndex: 0
                width: parent.width
                height: modeCard.height
                AppCard {
                    id: modeCard
                    title: bridge.L["Output tone curve"]
                    iconName: "hdr"
                    cardWidth: parent.width
                    Row {
                        spacing: Theme.space_m
                        AppSegmented {
                            id: pqSeg
                            width: 300
                            model: [bridge.L["Standard gamma"], bridge.L["HDR PQ"]]
                            currentIndex: bridge.getText("hdr_tonemap_mode") === "pq" ? 1 : 0
                            onSelected: (i) => bridge.setStr("hdr_tonemap_mode",
                                                      i === 1 ? "pq" : "gamma")
                        }
                        // re-establish after shared writes (click detaches the binding)
                        Connections {
                            target: bridge
                            enabled: bridge !== null
                            function onStateChanged() {
                                pqSeg.currentIndex = bridge.getText("hdr_tonemap_mode") === "pq" ? 1 : 0
                            }
                        }
                        AppBadge {
                            anchors.verticalCenter: parent.verticalCenter
                            tone: pqSeg.currentIndex === 1 ? "success" : "neutral"
                            text: pqSeg.currentIndex === 1 ? "PQ active" : "Gamma active"
                        }
                    }
                }
            }

            RevealItem {
                revealIndex: 1
                width: parent.width
                height: pq1.height
                CurveSet { id: pq1; stream: 1; kind: "pq" }
            }
            RevealItem {
                revealIndex: 2
                width: parent.width
                height: pq2.height
                CurveSet { id: pq2; stream: 2; kind: "pq" }
            }
        }
    }
}
