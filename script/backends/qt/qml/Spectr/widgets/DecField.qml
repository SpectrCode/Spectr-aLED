// Decimal input styled for the dark theme (LED settings fields). Commits on
// Enter / focus loss; accepts comma as decimal separator (Tk parity:
// ui_panels.on_led_setting_change replaces("," , ".")).
import QtQuick
import QtQuick.Controls.Basic
import Spectr

TextField {
    id: root

    property real decValue: 0
    signal committed(real value)

    implicitHeight: 28
    implicitWidth: 90
    leftPadding: Theme.space_s
    rightPadding: Theme.space_s
    selectByMouse: true
    validator: DoubleValidator { bottom: 0; top: 1000000; decimals: 3 }

    text: ""
    color: Theme.textMain
    font.pixelSize: Theme.sizeBody
    font.family: Theme.monoFamily
    selectedTextColor: Theme.bg
    horizontalAlignment: Text.AlignHCenter

    background: Rectangle {
        radius: Theme.radiusSm
        color: Theme.bg
        border.width: 1
        border.color: activeFocus ? Theme.accent : Theme.border
        Behavior on border.color { ColorAnimation { duration: Theme.durFast } }
    }

    onDecValueChanged: if (!activeFocus) text = String(decValue)
    Component.onCompleted: text = String(decValue)

    function commit() {
        var t = text.replace(",", ".")
        var v = parseFloat(t)
        root.committed(isNaN(v) ? 0 : v)
    }
    onAccepted: root.commit()
    onEditingFinished: root.commit()
}
