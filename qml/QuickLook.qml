import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Boşluk tuşu: seçili dosyaya büyük hızlı bakış; oklarla önceki/sonraki.
Popup {
    id: ql
    property var view
    readonly property var fm: view ? view.model : null
    property int row: -1
    property var entry: ({})
    property var info: ({})
    property string excerpt: ""
    property string excerptHtml: ""     // sözdizimi renkli hâli: arka planda hazırlanır, gelene dek düz metin görünür
    property int hlToken: 0
    property var media: ({})            // ses/video: süre · çözünürlük · codec (arka planda okunur)
    property int pages: 0               // PDF: sayfa sayısı (pdfinfo, arka planda; 0 = bilinmiyor → yalnızca ilk sayfa)
    property int page: 1                // göstergedeki sayfa
    property int loadPage: 1            // gerçekten yüklenen sayfa: hızlı çevirmede araya giren sayfalar yüklenmez

    function goPage(n) {
        if (!pagedPdf) return
        n = Math.max(1, Math.min(pages, n))
        if (n === page) return
        page = n
        pageTimer.restart()
    }

    function showRow(r) {
        if (!fm || r < 0 || r >= fm.count) return
        row = r
        entry = fm.get(r)
        info = FileOps.info(entry.path)
        excerpt = info.isText ? FileOps.readText(entry.path, 60000) : ""
        excerptHtml = ""
        hlToken = excerpt !== "" ? Highlight.request("ql", entry.path, info.mime || "", 60000, Theme.dark) : 0
        media = info.isDir ? {} : MediaInfo.fetch(entry.path, info.mime || "")
        pages = info.isDir ? 0 : PageNav.fetch(entry.path, info.mime || "")
        page = 1
        loadPage = 1
        fm.select(r, 0)
        view.activeView.currentIndex = r
        view.activeView.positionViewAtIndex(r, GridView.Contain)
    }
    function toggle() {
        if (opened) { close(); return }
        var r = fm ? fm.firstSelectedRow() : -1
        if (r < 0 && view) r = view.activeView.currentIndex
        if (r < 0) return
        showRow(r)
        open()
    }

    // boru ya da aygıt "foto.png" adını taşısa da doğrudan yüklenmez (sonsuza dek bekletir)
    readonly property bool isImage: String(entry.mime || "").indexOf("image/") === 0 && entry.mime !== "image/x-xcf" && info.regular === true
    readonly property bool pagedPdf: pages > 0 && entry.mime === "application/pdf" && info.regular === true
    readonly property bool isVideo: String(entry.mime || "").indexOf("video/") === 0 && info.regular === true
    readonly property bool isArchive: !!entry.path && info.regular === true && FileOps.isArchive(entry.path)

    function pageUrl(n) {
        return "image://page/" + encodeURIComponent(entry.path) + "?" + Math.floor(entry.mtime || 0) + "&" + n
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: parent.width * 0.78
    height: parent.height * 0.84
    modal: true
    focus: true
    padding: 0
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.55) }
    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.dur(120) }
            NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: Theme.dur(180); easing.type: Easing.OutCubic }
        }
    }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Theme.dur(90) } }
    onClosed: if (view) view.forceActiveFocus()
    Connections {
        target: MediaInfo
        function onReady(path) { if (ql.opened && ql.entry.path === path) ql.media = MediaInfo.fetch(path, ql.info.mime || "") }
    }

    Connections {
        target: Highlight
        function onReady(tok, html) { if (tok === ql.hlToken) ql.excerptHtml = html }
    }
    Connections {
        target: PageNav
        function onReady(path) {
            if (!ql.opened || ql.entry.path !== path) return
            ql.pages = PageNav.fetch(path, ql.info.mime || "")
            if (ql.page > ql.pages) { ql.page = 1; ql.loadPage = 1 }
        }
    }
    Timer { id: pageTimer; interval: 70; onTriggered: ql.loadPage = ql.page }

    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    contentItem: FocusScope {
        focus: true
        Keys.onPressed: (e) => {
            if (e.key === Qt.Key_Space || e.key === Qt.Key_Escape) { ql.close(); e.accepted = true }
            else if (e.key === Qt.Key_PageDown && ql.pagedPdf) { ql.goPage(ql.page + 1); e.accepted = true }
            else if (e.key === Qt.Key_PageUp && ql.pagedPdf) { ql.goPage(ql.page - 1); e.accepted = true }
            else if (e.key === Qt.Key_Home && ql.pagedPdf) { ql.goPage(1); e.accepted = true }
            else if (e.key === Qt.Key_End && ql.pagedPdf) { ql.goPage(ql.pages); e.accepted = true }
            else if (e.key === Qt.Key_G && ql.pagedPdf && ql.pages > 1) { qpager.edit(); e.accepted = true }
            else if (e.key === Qt.Key_Right || e.key === Qt.Key_Down) { ql.showRow(ql.row + 1); e.accepted = true }
            else if (e.key === Qt.Key_Left || e.key === Qt.Key_Up) { ql.showRow(ql.row - 1); e.accepted = true }
            else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { ql.close(); ql.view.activate(ql.row, false); e.accepted = true }
        }

        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            RowLayout {
                Layout.fillWidth: true
                Layout.margins: 14
                Layout.leftMargin: 18
                spacing: 12
                Image {
                    Layout.preferredWidth: 22; Layout.preferredHeight: 22
                    sourceSize: Qt.size(44, 44)
                    source: ql.entry.icon ? Theme.icon(ql.entry.icon) : ""
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: ql.entry.name || ""; elide: Text.ElideMiddle; font.pixelSize: Theme.fsLead; font.weight: Font.DemiBold; color: Theme.text }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: [ql.info.kind, ql.info.size, ql.info.dimensions, ql.media.summary, ql.info.modified].filter(function (x) { return x }).join(", ")
                        elide: Text.ElideRight; font.pixelSize: Theme.fsSmall; color: Theme.dim
                    }
                }
                Text { textFormat: Text.PlainText; text: (ql.row + 1) + " / " + (ql.fm ? ql.fm.count : 0); font.pixelSize: Theme.fsSmall; color: Theme.faint }
                PButton { text: qsTr("Aç"); primary: true; onClicked: { ql.close(); ql.view.activate(ql.row, false) } }
                IconButton { iconName: "window-close"; tip: qsTr("Kapat"); keys: "Boşluk"; onClicked: ql.close() }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: Theme.line }

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true

                Image {
                    id: qimg
                    anchors.fill: parent
                    anchors.margins: 20
                    visible: ql.isImage || ql.entry.thumbable === true
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    mipmap: true
                    // sayfa resmi ekran çözünürlüğünde (200 piksellik adımlarla) istenir
                    readonly property int pageSide: Math.min(2400, Math.max(600, Math.ceil(Math.max(width, height) * Screen.devicePixelRatio / 200) * 200))
                    sourceSize: ql.pagedPdf ? Qt.size(pageSide, pageSide) : Qt.size(2400, 2400)
                    source: !ql.opened || !ql.entry.path ? ""
                          : ql.pagedPdf ? ql.pageUrl(ql.loadPage)
                          : ql.isImage ? "image://view/" + encodeURIComponent(ql.entry.path) + "?" + Math.floor(ql.entry.mtime || 0)
                          : ql.entry.thumbable ? "image://thumb/" + encodeURIComponent(ql.entry.path) + "?" + Math.floor(ql.entry.mtime) : ""
                }
                // sonraki/önceki sayfa önden hazırlanır (görünmez; aynı adres olduğundan geçişte beklenmez)
                Image {
                    visible: false; asynchronous: true
                    sourceSize: qimg.sourceSize
                    source: ql.opened && ql.pagedPdf && ql.loadPage < ql.pages ? ql.pageUrl(ql.loadPage + 1) : ""
                }
                Image {
                    visible: false; asynchronous: true
                    sourceSize: qimg.sourceSize
                    source: ql.opened && ql.pagedPdf && ql.loadPage > 1 ? ql.pageUrl(ql.loadPage - 1) : ""
                }
                // video: şeritte gezinince o anın karesi büyük görünür
                Rectangle { anchors.fill: parent; color: Theme.raised; visible: qscrub.visible }
                Image {
                    id: qscrub
                    anchors.fill: parent
                    anchors.margins: 20
                    visible: ql.isVideo && qstrip.shownReady
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    mipmap: true
                    sourceSize: Qt.size(640, 640)
                    source: visible ? qstrip.frameUrl(qstrip.shownIndex) : ""
                }
                Rectangle {
                    visible: qscrub.visible
                    anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 14
                    radius: Theme.rControl
                    color: Qt.rgba(0, 0, 0, 0.62)
                    width: qclock.implicitWidth + 16; height: qclock.implicitHeight + 8
                    Text { id: qclock; anchors.centerIn: parent; textFormat: Text.PlainText; text: qstrip.clock(qstrip.shownTime); font.pixelSize: Theme.fsSmall; color: "white" }
                }
                ScrollView {
                    anchors.fill: parent
                    anchors.margins: 2
                    visible: ql.excerpt !== "" && !qimg.visible
                    ScrollBar.vertical: PScrollBar {}
                    TextArea {
                        readOnly: true
                        // renkli HTML yalnızca highlight.py'den gelir (içerik kaçışlıdır); dosyanın kendisi asla zengin metin sayılmaz
                        textFormat: ql.excerptHtml !== "" ? TextEdit.RichText : TextEdit.PlainText
                        text: ql.excerptHtml !== "" ? ql.excerptHtml : ql.excerpt
                        wrapMode: TextEdit.WrapAnywhere
                        font.family: "monospace"
                        font.pixelSize: 13
                        color: Theme.text
                        selectByMouse: true
                        leftPadding: 20; rightPadding: 20; topPadding: 16; bottomPadding: 16
                        background: null
                    }
                }
                // arşiv: içeriği açmadan listelenir
                ArchiveListing {
                    id: qarc
                    anchors.fill: parent
                    anchors.margins: 20
                    visible: ql.isArchive && !qimg.visible
                    active: ql.opened && ql.isArchive
                    path: ql.isArchive ? ql.entry.path : ""
                }
                // PDF: sayfa göstergesi; tekerlek sayfa çevirir
                Rectangle {
                    visible: ql.pagedPdf && ql.pages > 1
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.bottom; anchors.bottomMargin: 12
                    radius: Theme.rControl
                    color: Theme.raised
                    border.color: Theme.line
                    width: qpager.implicitWidth + 12; height: qpager.implicitHeight + 8
                    PdfPager {
                        id: qpager
                        x: 6; y: 4
                        width: implicitWidth; height: implicitHeight
                        pages: ql.pages
                        page: ql.page
                        onStep: (d) => ql.goPage(ql.page + d)
                        onJump: (n) => ql.goPage(n)
                        onFinished: ql.contentItem.forceActiveFocus()
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    enabled: ql.pagedPdf && ql.pages > 1
                    acceptedButtons: Qt.NoButton
                    property real acc: 0
                    onWheel: (w) => {
                        acc += w.angleDelta.y
                        while (acc >= 120) { acc -= 120; ql.goPage(ql.page - 1) }
                        while (acc <= -120) { acc += 120; ql.goPage(ql.page + 1) }
                        w.accepted = true
                    }
                }
                ColumnLayout {
                    anchors.centerIn: parent
                    visible: !qimg.visible && ql.excerpt === "" && !qarc.visible
                    spacing: 12
                    Image {
                        Layout.alignment: Qt.AlignHCenter
                        Layout.preferredWidth: 160; Layout.preferredHeight: 160
                        sourceSize: Qt.size(320, 320)
                        source: ql.entry.icon ? Theme.icon(ql.entry.icon) : ""
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.alignment: Qt.AlignHCenter
                        text: ql.info.isDir ? qsTr("%n öğe", "", ql.info.children) : qsTr("Bu dosya türü için önizleme yok")
                        font.pixelSize: Theme.fs
                        color: Theme.dim
                    }
                }
            }
            // video zaman çizelgesi şeridi
            Rectangle { Layout.fillWidth: true; height: 1; color: Theme.line; visible: qstrip.visible }
            VideoStripBar {
                id: qstrip
                Layout.fillWidth: true
                Layout.preferredHeight: implicitHeight
                active: ql.opened && ql.isVideo
                path: ql.isVideo ? ql.entry.path : ""
                mime: ql.entry.mime || ""
                mtime: ql.entry.mtime || 0
            }
        }
    }
}
