// Page 6 — Calibration (4.4.2 p.6, F3.1): two sets S1/S2 strictly stacked
// one under the other (K9, no stream segment — both visible at once), each
// with SDR/HDR browser tabs, sliders, LUT controls and its preview slot.
import QtQuick
import Spectr
import "partials"

Flickable {
    id: page

    property string pageId: "calibration"
    property string headline: bridge.L["Calibration"]
    property string phase: "3"

    clip: true
    contentHeight: col.y + col.height + Theme.page_pad
    boundsBehavior: Flickable.StopAtBounds

    Column {
        id: col
objectName: "pageGutter"
        // Standard page gutter (see Capture.qml header note).
        x: Theme.page_pad
        y: Theme.page_pad
        width: Math.max(320, page.width - 2 * Theme.page_pad)
        spacing: Theme.space_m + 20

        RevealItem {
            revealIndex: 0
            width: parent.width
            height: card1.height
            CalibrationStreamCard {
                id: card1
                stream: 1
                cardWidth: parent.width
            }
        }

        RevealItem {
            revealIndex: 1
            width: parent.width
            height: card2.height
            CalibrationStreamCard {
                id: card2
                stream: 2
                cardWidth: parent.width
            }
        }
    }
}
