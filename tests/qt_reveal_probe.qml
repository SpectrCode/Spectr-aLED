// Layout regression probe for test_qt_reveal_slot_column_layout (tests/test_all.py).
// A Column nested in RevealItem must keep laying out its children: RevealItem's
// content slot has to size itself via width/height bindings — with anchors.fill
// the Qt6 positioner stops placing items and both cards pile at y=0.
import QtQuick
import Spectr

Item {
    width: 800; height: 600

    RevealItem {
        width: parent.width
        height: inner.height
        Column {
            id: inner
            width: parent.width
            spacing: 12
            AppCard {
                objectName: "layA"
                title: "Card A"
                cardWidth: parent.width
                Text { text: "a"; color: Theme.textMain }
            }
            AppCard {
                objectName: "layB"
                title: "Card B"
                cardWidth: parent.width
                Text { text: "b"; color: Theme.textMain }
            }
        }
    }
}
