import QtQuick
import Arbor

// Sürükleme destesi: en çok 3 kâğıt, ±11° yelpaze, birden çok öğede sayı rozeti.
// Karar (Wayland'da pencere içi canlı sürükleme sistem sürüklemesiyle birleştirilemediği için): sürükleme baştan
// sistem sürüklemesidir (Drag.Automatic); deste `grabToImage` ile alınıp sistemin sürükleme görüntüsü olur
// (`image`). Pencere içindeki canlı deste yerine sistemin sürükleme görüntüsü kullanılır. Bırakınca deste
// bırakma noktasından hedef klasörün ağzına küçülerek kayar (`end`), hedef `gulp()` yapar.
Item {
    id: deck
    objectName: "dragDeck"
    // sürüklenen yollar ve sayısı
    property var paths: []
    property int count: 0
    // ilk kâğıdın simgesi (basılan öğe); diğerleri genel dosya simgesi
    property string iconName: "arbor-file:"
    // sistem sürükleme görüntüsü (grabToImage adresi; hazır olana dek boş)
    property url image: ""
    readonly property bool active: _active
    property bool _active: false
    property var _grab: null
    // son imleç konumu (üst nesnenin koordinatlarında)
    property real lastX: 0
    property real lastY: 0

    // masa dışında çizilir (grabToImage için görünür kalmalı), tıklamayı yutmaz
    x: -1000; y: -1000
    width: 150; height: 150
    enabled: false

    readonly property int _cards: Math.min(3, count)
    Item {
        id: cardsBox
        objectName: "deckCards"
        anchors.fill: parent
        Repeater {
            model: deck._cards
            FileIcon {
                required property int index
                // arkadaki kâğıtlar önce çizilir, basılan öğe üstte
                readonly property int slot: deck._cards - 1 - index
                size: 72
                x: (deck.width - 72) / 2
                y: (deck.height - 72) / 2
                iconName: index === 0 ? deck.iconName : "arbor-file:"
                path: index < deck.paths.length ? deck.paths[index] : ""
                z: -index
                transformOrigin: Item.Bottom
                rotation: deck._cards < 2 ? 0 : -11 + 22 * (slot) / (deck._cards - 1)
            }
        }
        Rectangle {
            objectName: "deckBadge"
            visible: deck.count > 1
            width: Math.max(22, badgeText.width + 12); height: 22; radius: 11
            x: deck.width / 2 + 20; y: deck.height / 2 - 52
            color: Theme.accent
            Text {
                id: badgeText
                anchors.centerIn: parent
                text: deck.count
                font.pixelSize: Theme.fsSmall
                font.weight: Font.DemiBold
                color: "white"
            }
        }
    }

    // basınca hazırlanır (görüntü yakalanır), sürükleme gerçekten başlayınca `begin` etkinleştirir
    function prepare(pathList, icon) {
        paths = pathList
        count = pathList.length
        iconName = icon
        image = ""
        _grab = null
        // kâğıtlar yaratılsın diye bir kare bekleyip yakalanır
        Qt.callLater(function () {
            if (deck.count === 0) return
            deck.grabToImage(function (r) { deck._grab = r; deck.image = r.url })
        })
    }
    function begin(pathList, sourceView, x, y) {
        if (pathList.length !== count) prepare(pathList, iconName)
        lastX = x; lastY = y
        _active = true
    }
    function move(x, y) { lastX = x; lastY = y }

    // bırakıldı mı; hedef klasör simgesi (FileIcon) verilirse deste imleç noktasından hedefin ağzına kayar
    function end(dropped, target) {
        if (!_active) return
        _active = false
        if (dropped && target && count > 0 && deck.parent) {
            var to = target.mapToItem(deck.parent, target.width / 2, target.height * 0.55)
            slider.sx = lastX; slider.sy = lastY
            slider.tx = to.x; slider.ty = to.y
            slider.target = target
            slideAnim.restart()
        }
        paths = []; count = 0
    }

    // ağza kayış: deste küçülüp kaybolur, sonda kapak kapanır ve klasör yutkunur
    Item {
        id: slider
        property real sx: 0; property real sy: 0; property real tx: 0; property real ty: 0
        property var target: null
        objectName: "deckSlider"
        parent: deck.parent
        z: 1000
        width: 150; height: 150
        visible: slideAnim.running
        opacity: 0
        ShaderEffectSource { anchors.fill: parent; sourceItem: cardsBox; live: false; hideSource: false }
        ParallelAnimation {
            id: slideAnim
            objectName: "deckSlide"
            NumberAnimation { target: slider; property: "x"; from: slider.sx - 75; to: slider.tx - 75; duration: Theme.dur(380); easing.type: Easing.InOutCubic }
            NumberAnimation { target: slider; property: "y"; from: slider.sy - 75; to: slider.ty - 75; duration: Theme.dur(380); easing.type: Easing.InOutCubic }
            NumberAnimation { target: slider; property: "scale"; from: 1; to: 0.2; duration: Theme.dur(380); easing.type: Easing.InCubic }
            NumberAnimation { target: slider; property: "opacity"; from: 1; to: 0; duration: Theme.dur(380); easing.type: Easing.InQuad }
            onFinished: {
                var t = slider.target
                if (t) { t.dropOpen = false; if (t.liveItem) t.liveItem.gulp() }
            }
        }
    }
}
