// Page stack: lazy-once page instantiation (state stays alive, F2.2),
// slide+fade transitions (M1) and staggered reveal per page (M2).
// D6.1: direction-aware slide - a page deeper in the rail order enters from
// the right (outgoing exits left), a shallower one mirrors; motion_reduced
// collapses every animation to 1 ms.
import QtQuick
import Spectr

Item {
    id: stack

    property string currentPage: "capture"

    // F6.2: hot-swap restore hooks — pages announce readiness and can be
    // force-loaded behind the visible page (float windows live inside the
    // page component, so the host must exist even when it is not active).
    signal pageLoaded(string pageId)

    function _loaderFor(pageId) {
        var i = stack.idList.indexOf(pageId)
        return i >= 0 ? repeater.itemAt(i) : null
    }
    function itemFor(pageId) {
        var l = _loaderFor(pageId)
        return l ? l.item : null
    }
    function ensureLoaded(pageId) {
        var l = _loaderFor(pageId)
        if (l) l.forceOpen = true
    }

    // Window-edge scrollbar (Shell): the page root is either the scrollable
    // Flickable itself (Capture/Calibration/Info/Placeholder) or wraps its
    // main Flickable as the first child (Sdr/Hdr/.../Wled/Power). Mapping
    // has none - its editor paints its own pair. Duck-typed so no page
    // needs to expose its file-local id; floats/popups are separate
    // Windows/QQuickItems and never enter the Item child tree.
    function _isFlickable(o) {
        return o !== null && typeof o.contentHeight !== "undefined"
               && typeof o.contentY !== "undefined"
               && typeof o.flickableDirection !== "undefined"
    }
    function scrollableFor(pageId) {
        var root = stack.itemFor(pageId)
        if (!root) return null
        var queue = [root]
        while (queue.length > 0) {
            var it = queue.shift()
            if (stack._isFlickable(it)) return it
            var ch = it.children
            for (var i = 0; i < ch.length; ++i) queue.push(ch[i])
        }
        return null
    }

    readonly property var idList: [
        "capture", "sdr", "hdr", "gamma", "hdrpq", "calibration",
        "mapping", "wled", "power", "settings", "info"
    ]
    readonly property var sources: {
        "capture": "pages/Capture.qml",
        "sdr": "pages/Sdr.qml",
        "hdr": "pages/Hdr.qml",
        "gamma": "pages/CustomGamma.qml",
        "hdrpq": "pages/HdrPq.qml",
        "calibration": "pages/Calibration.qml",
        "mapping": "pages/Mapping.qml",
        "wled": "pages/Wled.qml",
        "power": "pages/Power.qml",
        "settings": "pages/Settings.qml",
        "info": "pages/Info.qml"
    }
    readonly property var pageTitles: {
        "capture": "Capture", "sdr": "SDR", "hdr": "HDR", "gamma": "Custom Gamma",
        "hdrpq": "HDR PQ", "calibration": "Calibration", "mapping": "Mapping",
        "wled": "WLED devices", "power": "Power / Temperatures",
        "settings": "Settings / Optimization", "info": "Info"
    }
    readonly property var phases: {
        "capture": "2", "sdr": "2", "hdr": "2", "gamma": "4", "hdrpq": "4",
        "calibration": "3", "mapping": "5", "wled": "3", "power": "3",
        "settings": "3", "info": "3"
    }

    // D6.1: page-change direction (+1 forward = enter from the right) and a
    // motion-safe shared duration for the enter/exit transitions.
    property int dir: 1
    property int _prevIdx: 0
    readonly property int dur:
        (typeof bridge !== "undefined" && bridge
         && bridge.getBool("shell.motion_reduced")) ? 1 : Theme.durSlow
    onCurrentPageChanged: {
        var i = idList.indexOf(currentPage)
        if (i < 0) i = 0
        dir = i >= _prevIdx ? 1 : -1
        _prevIdx = i
    }

    // Loader.item is typed QObject statically; passing it through an untyped
    // parameter restores the dynamic contract (headline/pageId/phase exist on
    // every page root, see Placeholder.qml) without a shared Page base type.
    function applyMeta(it, title, idVal, phaseVal) {
        if (!it) return
        it.headline = title
        it.pageId = idVal
        it.phase = phaseVal
    }

    Repeater {
        id: repeater
        model: stack.idList
        delegate: Loader {
            id: loader
            required property string modelData
            anchors.fill: parent

            property bool showing: stack.currentPage === modelData
            property bool opened: showing || opened
            // F6.2: restore can force-instantiate a page while it stays parked
            property bool forceOpen: false

            // lazy-once: active only after first visit, never deactivated
            active: loader.opened || loader.showing || loader.forceOpen
            source: stack.sources[modelData]

            // D6.1: direction-aware slide. x is driven imperatively so the
            // entry can JUMP off-screen (anim disabled) and then slide in;
            // homeOff latches the side so the exit mirrors it.
            property real homeOff: 24
            opacity: showing ? 1.0 : 0.0
            z: showing ? 5 : 0
            enabled: showing
            // invisible after park so hidden pages' PreviewFeeds release the
            // PS5 pump gate (only the visible page + dock + open float win)
            visible: loader.status === Loader.Ready
                     && (loader.showing || parkTimer.running)

            Behavior on opacity {
                NumberAnimation {
                    duration: stack.dur
                    easing.type: Easing.OutCubic
                }
            }
            Behavior on x {
                id: slideAnim
                NumberAnimation {
                    duration: stack.dur
                    easing.type: Easing.OutCubic
                }
            }
            onShowingChanged: {
                if (!showing) {
                    // exit slides to the opposite side; park after the fade
                    x = -homeOff
                    parkTimer.start()
                } else {
                    parkTimer.stop()
                    homeOff = 24 * stack.dir
                    slideAnim.enabled = false
                    x = homeOff        // jump off-screen, never animated
                    // property updates coalesce in one pass: re-arm the
                    // Behavior and slide in on the next cycle, otherwise
                    // the jump and the slide collapse into a single value
                    Qt.callLater(function () {
                        slideAnim.enabled = true
                        x = 0
                    })
                }
            }
            Timer {
                id: parkTimer
                interval: Theme.durSlow
                onTriggered: if (!loader.showing) loader.x = -loader.homeOff
            }

            onLoaded: {
                applyMeta(item,
                          stack.pageTitles[modelData] ?? modelData,
                          modelData,
                          stack.phases[modelData] ?? "3")
                stack.pageLoaded(modelData)      // F6.2: float re-dispatch
            }
        }
    }
}
