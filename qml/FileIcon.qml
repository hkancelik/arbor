import QtQuick
import QtQuick.Window

// Tema simgesi; dosya önizlenebiliyorsa küçük resim hazır olunca üstüne yumuşakça gelir.
Item {
    id: root
    property string iconName
    property string path
    property bool thumbable: false
    property real mtime: 0
    property int size: 64
    property bool framed: true
    property bool isDir: false
    readonly property bool hasFolderPreview: folderPrev.status === Image.Ready && folderPrev.implicitWidth > 1
    readonly property bool hasThumb: thumb.status === Image.Ready || hasFolderPreview

    implicitWidth: size
    implicitHeight: size

    Image {
        anchors.centerIn: parent
        width: root.size
        height: root.size
        sourceSize: Qt.size(root.size * Screen.devicePixelRatio, root.size * Screen.devicePixelRatio)
        source: root.iconName ? Theme.icon(root.iconName) : ""
        visible: !root.hasThumb
    }

    Rectangle {
        visible: thumb.status === Image.Ready && root.framed
        anchors.centerIn: thumb
        width: thumb.paintedWidth + 2
        height: thumb.paintedHeight + 2
        radius: 3
        color: "transparent"
        border.color: Theme.dark ? Qt.rgba(1, 1, 1, 0.12) : Qt.rgba(0, 0, 0, 0.12)
        z: 1
    }

    // resim klasörleri: içindeki ilk resimler klasörün ağzından görünür. Ön yüz temanın renginde çizildiği için
    // adres tema sürümünü de taşır ("@N"; sağlayıcı "&"den sonrasına bakmaz)
    Image {
        id: folderPrev
        anchors.centerIn: parent
        width: root.size
        height: root.size
        asynchronous: true
        cache: true
        sourceSize: Qt.size(256, 256)
        source: root.isDir && root.size >= 48 && root.path
                ? "image://folderprev/" + encodeURIComponent(root.path) + "?" + encodeURIComponent(root.iconName) + "&" + Math.floor(root.mtime) + "@" + Theme.rev
                : ""
        opacity: root.hasFolderPreview ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.normal) } }
    }

    Image {
        id: thumb
        anchors.centerIn: parent
        width: root.size
        height: root.size
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        cache: true
        sourceSize: Qt.size(256, 256)
        source: root.thumbable && root.path ? "image://thumb/" + encodeURIComponent(root.path) + "?" + Math.floor(root.mtime) : ""
        opacity: status === Image.Ready ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.normal) } }
    }
}
