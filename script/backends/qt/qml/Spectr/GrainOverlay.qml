// D2.2 film-grain overlay: tiled grain PNG from resources/textures with
// per-scheme alpha. Sits above the BackdropMesh and below all content, so
// text/icons never dim. Off under motion_reduced (static) - the texture is
// static anyway; the switch exists so D6.6 can add animated grain later.
import QtQuick
import Spectr

Item {
    id: grain

    property string scheme: Theme.current
    readonly property url grainSource:
        Theme.resourcesUrl + ("textures/grain-"
                              + (scheme === "light" ? "light" : "dark") + ".png")
    readonly property int maxAlpha: scheme === "light"
                                    ? Theme.grainAlphaLight : Theme.grainAlphaDark

    // 1.0 shows the baked grain alpha at full strength; the component owner
    // is responsible for z-order: put THIS above the mesh, below pages.
    Image {
        anchors.fill: parent
        source: grain.grainSource
        fillMode: Image.Tile
        mipmap: false
        opacity: grain.maxAlpha / 100.0
        cache: true
    }
}
