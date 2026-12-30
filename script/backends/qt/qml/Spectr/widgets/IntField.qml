// Integer input styled for the dark theme (W/H fields). Commits on Enter /
// focus loss so we do not fire a DLL restart on every keystroke; the live
// mirror still writes the model on each accepted edit with a debounce.
// `live: true` also applies the value while typing (debounced) — used by
// cheap model writes like the Mapping Cols/Rows/Cell fields.
import QtQuick
import QtQuick.Controls.Basic
import Spectr

TextField {
    id: root

    property int intValue: 0
    property string keyName: ""   // state key mirrored into the model
    property bool live: false     // apply as-you-type (debounced)
    signal committed(int value)

    implicitHeight: 30
    implicitWidth: 74
    leftPadding: Theme.space_s
    rightPadding: Theme.space_s
    selectByMouse: true
    validator: IntValidator { bottom: 0; top: 8192 }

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

    // no binding on text (user edits must not fight the model): mirror the
    // model value into the visible text whenever it is not being edited.
    onIntValueChanged: if (!activeFocus) text = String(intValue)
    Component.onCompleted: text = String(intValue)

    // live mode: a short pause while typing applies the value (only focused
    // edits — model echoes never re-trigger the model); 0/empty stays inert,
    // the same validation the Python setters would reject anyway.
    Timer {
        id: livePulse
        interval: 200
        onTriggered: {
            if (root.text.length > 0) {
                var v = parseInt(root.text)
                if (v > 0) root.committed(v)
            }
        }
    }
    onTextChanged: if (root.live && activeFocus) livePulse.restart()

    onAccepted: {
        livePulse.stop()
        root.committed(text.length > 0 ? parseInt(text) : 0)
    }
    onEditingFinished: {
        livePulse.stop()
        root.committed(text.length > 0 ? parseInt(text) : 0)
    }
}
