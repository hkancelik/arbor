import QtQuick
import QtQuick.Effects
import QtQuick.Window

// Canlı cam klasör: gövde → kalkan içerik → eğilen cam kapak. Kapağın arkasındaki bulanıklık durağan resim
// değil, gövde+içeriğin canlı kopyasıdır (içerik kalkınca kâğıtların alt kısmı camın arkasında bulanık kalır);
// kopya kapak şekliyle maskelendiği için kapağın dışında buğu olmaz. Katmanlar image://folderlayer/ sağlayıcısından.
Item {
    id: root
    objectName: "liveFolder"
    property int size: 128
    property string path
    property string iconName
    property real mtime: 0
    // 0..1: içerik 13 birim (200'lük çizimde) yukarı kalkar
    property real lift: 0
    // derece, 0 = kapalı; negatif = kapak alt kenarından izleyiciye doğru eğilir
    property real coverAngle: 0
    // tüm katmanlar çizime hazır mı (FileIcon durağan görüntüden buna göre geçer)
    readonly property bool ready: bodyImg.status === Image.Ready && contentImg.status === Image.Ready
                                  && glassImg.status === Image.Ready && maskImg.status === Image.Ready

    readonly property real _s: size / 200
    readonly property int _px: Math.max(64, Math.round(size * Screen.devicePixelRatio))
    // adres tema sürümünü de taşır ("@N"): cam temanın renginde çizilir
    function _src(layer) {
        return "image://folderlayer/" + encodeURIComponent(path) + "?" + encodeURIComponent(iconName)
               + "&" + layer + "&" + Math.floor(mtime) + "@" + Theme.rev
    }

    // içerik yutulur: aşağı iner, geri çıkar (toplam 500 ms)
    function gulp() { gulpAnim.restart() }
    property real _dip: 0
    SequentialAnimation {
        id: gulpAnim
        objectName: "gulpAnim"
        NumberAnimation { target: root; property: "_dip"; to: 1; duration: Theme.dur(200); easing.type: Easing.InQuad }
        NumberAnimation { target: root; property: "_dip"; to: 0; duration: Theme.dur(300); easing.type: Easing.OutBack }
    }

    implicitWidth: size
    implicitHeight: size

    // kapağın canlı bulanık kopyası bunu yakalar; kapak bunun kardeşi (atası değil)
    Item {
        id: scene
        objectName: "liveScene"
        anchors.fill: parent

        Image {
            id: bodyImg
            objectName: "liveBody"
            anchors.fill: parent
            asynchronous: true
            cache: true
            sourceSize: Qt.size(root._px, root._px)
            source: root.path ? root._src("body") : ""
        }
        Image {
            id: contentImg
            objectName: "liveContent"
            width: parent.width
            height: parent.height
            y: -root.lift * 13 * root._s + root._dip * 9 * root._s
            asynchronous: true
            cache: true
            sourceSize: Qt.size(root._px, root._px)
            source: root.path ? root._src("content") : ""
        }
    }

    // perspektif için Qt'nin Rotation'ı (axis ile) yeterli: öğeyi kendi projeksiyonuyla eğer, negatif açıda üst kenar izleyiciye
    // gelirken büyür (yatayda genişler); Matrix4x4'e gerek kalmadı
    Item {
        id: cover
        objectName: "liveCover"
        anchors.fill: parent
        transform: Rotation {
            id: coverRot
            objectName: "coverRotation"
            origin.x: root.size / 2
            origin.y: 164 * root._s
            axis { x: 1; y: 0; z: 0 }
            angle: root.coverAngle
        }

        ShaderEffectSource {
            id: grab
            objectName: "liveGrab"
            sourceItem: scene
            live: true
            recursive: false
            hideSource: false
            width: root.size
            height: root.size
            visible: false
        }
        MultiEffect {
            objectName: "liveBlur"
            anchors.fill: parent
            source: grab
            blurEnabled: true
            blur: 1.0
            blurMax: Math.max(4, Math.round(16 * root._s))
            autoPaddingEnabled: false
            maskEnabled: true
            maskSource: maskImg
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1.0
        }
        Image {
            id: maskImg
            objectName: "liveMask"
            anchors.fill: parent
            visible: false
            asynchronous: true
            cache: true
            sourceSize: Qt.size(root._px, root._px)
            source: root.path ? root._src("mask") : ""
        }
        Image {
            id: glassImg
            objectName: "liveGlass"
            anchors.fill: parent
            asynchronous: true
            cache: true
            sourceSize: Qt.size(root._px, root._px)
            source: root.path ? root._src("glass") : ""
        }
    }
}
