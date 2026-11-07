import QtQuick
import QtQuick.Window

// Arbor'un cam klasörü ya da dosya nesnesi; gerçek içerik (klasörün içi, fotoğraf, film karesi, ilk sayfa,
// albüm kapağı) hazır olunca aynı nesnenin içerikli çizimi üstüne yumuşakça gelir.
Item {
    id: root
    objectName: "fileIcon"
    property string iconName
    property string path
    property bool thumbable: false
    property real mtime: 0
    property int size: 64
    property bool isDir: false
    // düz küçük resim (medya galerisi): nesneye yerleştirilmeden, en-boy oranı korunarak; nesne yalnız yedek
    property bool plain: false
    // canlı klasör: durağan görüntü yerine katmanlı LiveFolder (içerik kalkar, kapak eğilir)
    property bool live: false
    // canlı klasörde içeriğin kalkması (0..1); üzerine gelince yaylı biçimde 0'dan 1'e gider
    property real lift: 0
    Behavior on lift { NumberAnimation { duration: Theme.dur(380); easing.type: Easing.OutBack } }
    // bırakma hedefi: sürüklenen öğe üstündeyken kapak açılır (-40°), bırakılınca/çıkınca kapanır
    property bool dropOpen: false
    onDropOpenChanged: _applyCover()
    onLiveItemChanged: _applyCover()
    function _applyCover() { if (liveItem && (dropOpen || liveItem.coverAngle === -40)) liveItem.coverAngle = dropOpen ? -40 : 0 }
    readonly property bool liveActive: live && isDir && size > 32 && path !== ""
    readonly property var liveItem: liveLoader.item
    readonly property bool liveShown: liveLoader.item !== null && liveLoader.item.ready
    readonly property bool hasFolderPreview: folderPrev.status === Image.Ready && folderPrev.implicitWidth > 1
    readonly property bool hasFilePreview: filePrev.status === Image.Ready && filePrev.implicitWidth > 1
    readonly property bool hasPlainThumb: plainThumb.status === Image.Ready
    readonly property bool hasThumb: hasFilePreview || hasFolderPreview || hasPlainThumb
    // dosya nesnesinin "<mime>:<UZANTI>" kısmı ("arbor-file:" adı yoksa boş)
    readonly property string fileSpec: {
        var m = /(?:^|\|)arbor-file:([^|]*)/.exec(root.iconName)
        return m ? m[1] : ""
    }
    // eşik MANTIKSAL piksel (backend/providers.LABEL_MIN 48 ise fiziksel; bkz. fileicons.TINY, glassfolder.TINY/SMALL)
    // tür etiketi hapı 48 pikselin altında okunmaz (liste, sütun): etiketsiz istenir
    readonly property bool labeled: root.size >= 48
    readonly property string shownName: root.labeled ? root.iconName
                                        : root.iconName.replace(/(arbor-file:[^|:]*):[^|]*/, "$1:")

    implicitWidth: size
    implicitHeight: size

    Image {
        anchors.centerIn: parent
        width: root.size
        height: root.size
        sourceSize: Qt.size(root.size * Screen.devicePixelRatio, root.size * Screen.devicePixelRatio)
        source: root.iconName ? Theme.icon(root.shownName) : ""
        // içerikli çizim gelince çapraz geçiş (anında gizlenirse bir kare boş kalır)
        opacity: (root.hasThumb || root.liveShown) ? 0 : 1
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.normal) } }
    }

    // klasörün içi cam kapağın arkasında görünür. Cam temanın renginde çizildiği için adres tema sürümünü de
    // taşır ("@N"; sağlayıcı "&"den sonrasına bakmaz)
    Image {
        id: folderPrev
        anchors.centerIn: parent
        width: root.size
        height: root.size
        asynchronous: true
        cache: true
        sourceSize: Qt.size(Math.max(64, root.size * Screen.devicePixelRatio), Math.max(64, root.size * Screen.devicePixelRatio))
        // `size > 32` mantıksal piksel (glassfolder.SMALL 32 ise fiziksel piksel): küçük simgede içerik istenmez
        source: root.isDir && root.size > 32 && root.path && !root.liveActive
                ? "image://folderprev/" + encodeURIComponent(root.path) + "?" + encodeURIComponent(root.iconName) + "&" + Math.floor(root.mtime) + "@" + Theme.rev
                : ""
        opacity: root.hasFolderPreview && !root.liveActive ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.normal) } }
    }

    // gerçek küçük resimli dosya nesnesi; ses dosyasında klasördeki kapak (cover.jpg…) albüm olur.
    // Küçük resim yoksa sağlayıcı 1×1 boş döner ve üstteki nesne kalır
    Image {
        id: filePrev
        anchors.centerIn: parent
        width: root.size
        height: root.size
        asynchronous: true
        cache: true
        sourceSize: Qt.size(Math.max(64, root.size * Screen.devicePixelRatio), Math.max(64, root.size * Screen.devicePixelRatio))
        source: !root.plain && !root.isDir && root.path && root.fileSpec !== ""
                && (root.thumbable || root.fileSpec.indexOf("audio/") === 0)
                ? "image://fileprev/" + encodeURIComponent(root.path) + "?"
                  + encodeURIComponent(root.labeled ? root.fileSpec : root.fileSpec.replace(/:[^:]*$/, ":"))
                  + "&" + Math.floor(root.mtime) + "@" + Theme.rev
                : ""
        opacity: root.hasFilePreview ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.normal) } }
    }

    // düz kip: freedesktop küçük resmi olduğu gibi (medya galerisi)
    Image {
        id: plainThumb
        anchors.centerIn: parent
        width: root.size
        height: root.size
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        cache: true
        sourceSize: Qt.size(Math.max(64, root.size * Screen.devicePixelRatio), Math.max(64, root.size * Screen.devicePixelRatio))
        source: root.plain && root.thumbable && root.path
                ? "image://thumb/" + encodeURIComponent(root.path) + "?" + Math.floor(root.mtime) : ""
        opacity: root.hasPlainThumb ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.normal) } }
    }

    // canlı katmanlar hazır olunca tek karede devralır (durağan taban aynı anda söner): titreme olmaz
    Loader {
        id: liveLoader
        anchors.centerIn: parent
        active: root.liveActive
        visible: root.liveShown
        sourceComponent: LiveFolder {
            size: root.size
            path: root.path
            iconName: root.iconName
            mtime: root.mtime
            lift: root.lift
        }
    }
}
