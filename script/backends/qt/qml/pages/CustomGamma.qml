// Page 4 — Custom Gamma (4.4.2 p.4, F4.3): header segment "Standard stream
// <-> Custom gamma" (gamma_mode_sdr, synchronous with page 2 — one source of
// value), two CurveSet editors stacked (K9) instead of four Tk Toplevels,
// browser-tab Mono<->RGB per set (rgb/separate values untouched), two
// preview slots inside the sets.
import QtQuick
import Spectr
import "partials"

Item {
    id: page

    property string pageId: "gamma"
    property string headline: bridge.L["Custom Gamma"]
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
                height: srcCard.height
                AppCard {
                    id: srcCard
                    title: bridge.L["Gamma source"]
                    iconName: "sliders"
                    cardWidth: parent.width
                    Row {
                        spacing: Theme.space_m
                        AppSegmented {
                            id: srcSeg
                            width: 300
                            model: [bridge.L["Standard stream"], bridge.L["Custom gamma"]]
                            currentIndex: bridge.getText("gamma_mode_sdr") === "custom" ? 1 : 0
                            onSelected: (i) => bridge.setStr("gamma_mode_sdr",
                                                      i === 1 ? "custom" : "stream")
                        }
                        // re-establish after shared writes (click detaches the binding)
                        Connections {
                            target: bridge
                            enabled: bridge !== null
                            function onStateChanged() {
                                srcSeg.currentIndex = bridge.getText("gamma_mode_sdr") === "custom" ? 1 : 0
                            }
                        }
                        AppBadge {
                            anchors.verticalCenter: parent.verticalCenter
                            tone: srcSeg.currentIndex === 1 ? "success" : "neutral"
                            text: srcSeg.currentIndex === 1 ? "Curves active"
                                                            : "Stream gamma"
                        }
                    }
                }
            }

            RevealItem {
                revealIndex: 1
                width: parent.width
                height: gamma1.height
                CurveSet { id: gamma1; stream: 1; kind: "gamma" }
            }
            RevealItem {
                revealIndex: 2
                width: parent.width
                height: gamma2.height
                CurveSet { id: gamma2; stream: 2; kind: "gamma" }
            }
        }
    }
}
