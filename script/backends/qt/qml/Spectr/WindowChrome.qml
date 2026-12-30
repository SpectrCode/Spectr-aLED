// D3.1 frameless title-bar row. Host the Window under
// Qt.FramelessWindowHint (see Shell.qml / PreviewFloatWindow.qml, gated by
// shell.custom_titlebar) and drop this bar inside it: drag via
// Window.startSystemMove, double-click maximizes, the right cluster carries
// min / maximize-restore / close (+ optional pin for floats). Zero native
// code: Win11 rounds + shadows frameless top-levels through DWM, and Aero
// Snap works because the gesture is the OS-native system move.
import QtQuick
import QtQuick.Window
import QtQuick.Controls.Basic
import Spectr

Item {
    id: chrome

    implicitHeight: 38
    height: implicitHeight
    property string title: ""
    property string iconName: ""
    property url logoSource: ""
    property real logoScale: 1.0
    property real logoWidth: 0
    property real logoInset: Theme.space_s
    property bool showMaximize: true
    property bool showPin: false
    property bool pinned: true
    // glass mode keeps the near-black band but lets a hair of the backdrop
    // through (Shell binds shell.glass_bars)
    property bool glass: false
    // share of the bar height that fades out into the shell background
    property real chromeFade: 0.3
    signal pinToggled()

    readonly property var targetWindow: Window.window
    readonly property bool maximized:
        targetWindow !== null
        && targetWindow.visibility === Window.Maximized

    // window controls ride the near-black band, so their states are derived
    // from the chrome token instead of the (light) shell colors
    readonly property color buttonIdle: Theme.chromeText
    readonly property color buttonHover: Qt.lighter(Theme.chromeText, 1.35)
    readonly property color buttonPill: Qt.alpha(Theme.chromeText, 0.16)

    // band endpoints: near-black on top, shell background at the very bottom
    readonly property color bandTop: chrome.glass
                                     ? Qt.alpha(Theme.chromeBg, 0.94)
                                     : Theme.chromeBg
    readonly property color bandBottom: chrome.glass
                                        ? Qt.alpha(Theme.bg, 0.94)
                                        : Theme.bg

    // url-vs-string compare needs the string form (strict operators would
    // always differ between the wrapped QUrl and "")
    readonly property bool hasLogo: chrome.logoSource.toString() !== ""

    function toggleMaximize() {
        if (!targetWindow) return
        targetWindow.visibility = maximized ? Window.Windowed
                                            : Window.Maximized
    }

    // practically-black band behind the whole bar (chrome-bg token): the custom
    // title bar stays a constant near-black strip over any backdrop / preset
    // instead of inheriting the lighter shell wash, then ramps smoothly into the
    // shell background across its bottom chromeFade share (no hard hairline).
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            orientation: Gradient.Vertical
            GradientStop { position: 0.0; color: chrome.bandTop }
            GradientStop { position: 1.0 - chrome.chromeFade; color: chrome.bandTop }
            GradientStop { position: 1.0; color: chrome.bandBottom }
        }
    }

    // drag surface (declared first: buttons below steal presses in their area)
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton
        onPressed: if (chrome.targetWindow) chrome.targetWindow.startSystemMove()
        onDoubleClicked: chrome.toggleMaximize()
    }

    // left cluster: logo auto-fit into the nav-rail column (logoWidth x bar
    // height) with an identical inset picked automatically on all four sides,
    // centered on both axes; fallback row: app mark + window title. The artwork
    // is baked for this ~10x minification by tools/gen_logo.py (stroke-color
    // bleed + brightness/contrast lift), so it is drawn straight.
    Image {
        visible: chrome.hasLogo
        source: chrome.logoSource
        fillMode: Image.PreserveAspectFit
        readonly property real ar: implicitWidth > 0 && implicitHeight > 0
                                   ? implicitWidth / implicitHeight : 1
        // equal-margin fit: solve (W-2m)/(H-2m) = ar so the gap left/right
        // equals the gap top/bottom; logoInset acts as the minimum gap when
        // the artwork is relatively tall (then height drives the fit).
        readonly property real inset:
            chrome.logoWidth > 0 && ar > chrome.height / chrome.logoWidth
            ? Math.max(chrome.logoInset,
                       (ar * chrome.height - chrome.logoWidth)
                       / (2 * (ar - 1)))
            : chrome.logoInset
        width: chrome.logoWidth > 0
               ? Math.max(0, Math.min(chrome.logoWidth - 2 * inset,
                                      (chrome.height - 2 * inset) * ar))
               : chrome.height * chrome.logoScale * ar
        height: ar > 0 ? width / ar : 0
        x: chrome.logoWidth > 0 ? (chrome.logoWidth - width) / 2
                                : Theme.space_m
        asynchronous: true
        cache: true
        smooth: true
        mipmap: true
        anchors.verticalCenter: parent.verticalCenter
    }
    Row {
        visible: !chrome.hasLogo
        anchors.left: parent.left
        anchors.leftMargin: Theme.space_m
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.space_s

        AppIcon {
            visible: chrome.iconName !== ""
            name: chrome.iconName
            size: 16
            color: Theme.accent
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            visible: chrome.title !== ""
            text: chrome.title
            color: Theme.chromeText
            font.pixelSize: Theme.sizeBody - 1
            font.family: Theme.fontFamily
            font.weight: Font.Medium
            anchors.verticalCenter: parent.verticalCenter
            elide: Text.ElideRight
        }
    }

    // right cluster: window controls
    Row {
        anchors.right: parent.right
        anchors.rightMargin: Theme.space_s
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.space_xs

        AppIconButton {
            visible: chrome.showPin
            iconName: "pin"
            boxSize: 30
            iconSize: 16
            active: chrome.pinned
            idleColor: chrome.buttonIdle
            hoverColor: chrome.buttonHover
            hoverBg: chrome.buttonPill
            onClicked: chrome.pinToggled()
            ToolTip.visible: hovered
            ToolTip.text: chrome.pinned ? "Unpin (always on top)" : "Pin (always on top)"
        }
        AppIconButton {
            iconName: "minimize"
            boxSize: 30
            iconSize: 16
            idleColor: chrome.buttonIdle
            hoverColor: chrome.buttonHover
            hoverBg: chrome.buttonPill
            onClicked: if (chrome.targetWindow) chrome.targetWindow.showMinimized()
            ToolTip.visible: hovered
            ToolTip.text: bridge.L["Minimize"]
        }
        AppIconButton {
            visible: chrome.showMaximize
            iconName: chrome.maximized ? "restore" : "maximize"
            boxSize: 30
            iconSize: 16
            idleColor: chrome.buttonIdle
            hoverColor: chrome.buttonHover
            hoverBg: chrome.buttonPill
            onClicked: chrome.toggleMaximize()
            ToolTip.visible: hovered
            ToolTip.text: chrome.maximized ? "Restore" : "Maximize"
        }
        AppIconButton {
            iconName: "close"
            boxSize: 30
            iconSize: 16
            idleColor: chrome.buttonIdle
            hoverColor: chrome.buttonHover
            hoverBg: chrome.buttonPill
            onClicked: if (chrome.targetWindow) chrome.targetWindow.close()
            ToolTip.visible: hovered
            ToolTip.text: bridge.L["Close"]
        }
    }
}
