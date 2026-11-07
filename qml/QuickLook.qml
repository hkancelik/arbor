import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Effects
import QtQuick.Layouts
import Arbor

// Boşluk tuşu: seçili dosyaya büyük hızlı bakış; oklarla önceki/sonraki.
Popup {
    id: ql
    objectName: "quickLook"
    property var view
    property Item backdrop: null
    readonly property Item _activeBackdrop: ql.opened && ql.visible ? ql.backdrop : null
    signal openWith(var paths, Item anchor)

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
    readonly property bool hasImagePreview: isImage || entry.thumbable === true
    readonly property bool pagedPdf: pages > 0 && entry.mime === "application/pdf" && info.regular === true
    readonly property bool isVideo: String(entry.mime || "").indexOf("video/") === 0 && info.regular === true
    readonly property bool isArchive: !!entry.path && info.regular === true && FileOps.isArchive(entry.path)

    function pageUrl(n) {
        return "image://page/" + encodeURIComponent(entry.path) + "?" + Math.floor(entry.mtime || 0) + "&" + n
    }

    parent: Overlay.overlay
    x: 0
    y: 0
    width: parent ? parent.width : 0
    height: parent ? parent.height : 0
    modal: true
    focus: true
    padding: 0
    background: null
    Overlay.modal: Item {}

    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.dur(120) }
            NumberAnimation { target: sheet; property: "scale"; from: 0.96; to: 1; duration: Theme.dur(180); easing.type: Easing.OutCubic }
        }
    }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Theme.dur(90) } }
    onClosed: if (view) view.forceActiveFocus()
    onFmChanged: if (opened) close()

    Connections {
        target: ql.fm
        enabled: ql.opened
        function onPathChanged() { ql.close() }
        function onStatsChanged() { if (!ql.fm || ql.row < 0 || ql.row >= ql.fm.count) ql.close() }
        function onModelReset() { if (!ql.fm || ql.row < 0 || ql.row >= ql.fm.count) ql.close() }
    }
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

    component NavButton: GlassPanel {
        id: nav
        property string iconName
        signal clicked()
        width: 36
        height: 36
        radius: 18
        backdrop: ql._activeBackdrop
        fill: navMa.pressed ? Theme.press : navMa.containsMouse ? Theme.hover : Theme.menuFill
        opacity: enabled ? 1.0 : 0.35
        Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.fast) } }
        Image {
            anchors.centerIn: parent
            width: 18
            height: 18
            sourceSize: Qt.size(36, 36)
            source: nav.iconName ? Theme.icon(nav.iconName) : ""
        }
        MouseArea {
            id: navMa
            anchors.fill: parent
            enabled: nav.enabled
            hoverEnabled: true
            cursorShape: nav.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
            onClicked: if (nav.enabled) nav.clicked()
        }
    }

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

        BlurScrim {
            backdrop: ql._activeBackdrop
            MouseArea {
                anchors.fill: parent
                onClicked: ql.close()
            }
        }

        GlassPanel {
            id: sheet
            objectName: "qlSheet"
            anchors.centerIn: parent
            width: Math.round(parent.width * 0.78)
            height: Math.round(parent.height * 0.86)
            radius: 24
            fill: Theme.menuFill
            backdrop: ql._activeBackdrop

            MouseArea {
                anchors.fill: parent
            }

            ColumnLayout {
                anchors.fill: parent
                spacing: 0

                RowLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 12
                    Layout.bottomMargin: 12
                    Layout.leftMargin: 14
                    Layout.rightMargin: 14
                    spacing: 10
                    FileIcon {
                        id: qlIcon
                        objectName: "qlIcon"
                        Layout.preferredWidth: 30
                        Layout.preferredHeight: 30
                        size: 30
                        iconName: ql.entry.icon || ""
                        path: ql.entry.path || ""
                        isDir: ql.entry.isDir === true
                        thumbable: ql.entry.thumbable === true
                        mtime: ql.entry.mtime || 0
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: ql.entry.name || ""
                            elide: Text.ElideMiddle
                            font.pixelSize: 14
                            font.weight: Font.DemiBold
                            color: Theme.text
                        }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: [ql.info.kind, ql.info.size, ql.info.dimensions, ql.media.summary, ql.info.modified].filter(function (x) { return x }).join(", ")
                            elide: Text.ElideRight
                            font.pixelSize: Theme.fsSmall
                            color: Theme.dim
                        }
                    }
                    Text {
                        textFormat: Text.PlainText
                        text: (ql.row + 1) + " / " + (ql.fm ? ql.fm.count : 0)
                        font.pixelSize: Theme.fsSmall
                        color: Theme.faint
                    }
                    PButton {
                        id: qlOpenWithBtn
                        objectName: "qlOpenWith"
                        visible: !ql.info.isDir
                        text: qsTr("Birlikte aç")
                        onClicked: ql.openWith([ql.entry.path], qlOpenWithBtn)
                    }
                    PButton {
                        text: qsTr("Aç")
                        primary: true
                        onClicked: { ql.close(); ql.view.activate(ql.row, false) }
                    }
                    IconButton {
                        iconName: "window-close"
                        tip: qsTr("Kapat")
                        keys: "Boşluk"
                        onClicked: ql.close()
                    }
                }

                Item {
                    id: previewArea
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.leftMargin: 14
                    Layout.rightMargin: 14

                    Item {
                        id: imgMask
                        width: imgBox.width
                        height: imgBox.height
                        visible: false
                        layer.enabled: imgBox.layer.enabled
                        Rectangle {
                            anchors.fill: parent
                            radius: 16
                        }
                    }
                    Item {
                        id: imgBox
                        objectName: "qlImgBox"
                        anchors.centerIn: parent
                        readonly property real availW: Math.max(1, previewArea.width)
                        readonly property real availH: Math.max(1, previewArea.height - 20)
                        readonly property real fitScale: qimg.implicitWidth > 0 && qimg.implicitHeight > 0
                                                         ? Math.min(availW / qimg.implicitWidth, availH / qimg.implicitHeight) : 1
                        width: Math.max(1, Math.round(qimg.implicitWidth > 0 ? qimg.implicitWidth * fitScale : qimg.paintedWidth))
                        height: Math.max(1, Math.round(qimg.implicitHeight > 0 ? qimg.implicitHeight * fitScale : qimg.paintedHeight))
                        visible: ql.hasImagePreview
                        layer.enabled: ql.hasImagePreview && qimg.status === Image.Ready && width > 1 && height > 1
                        layer.effect: MultiEffect {
                            maskEnabled: true
                            maskSource: imgMask
                            maskThresholdMin: 0.5
                            maskSpreadAtMin: 1.0
                            shadowEnabled: true
                            shadowVerticalOffset: 10
                            shadowBlur: 0.6
                            shadowColor: Theme.glassDrop
                        }
                        Image {
                            id: qimg
                            anchors.fill: parent
                            visible: ql.hasImagePreview
                            fillMode: Image.PreserveAspectFit
                            asynchronous: true
                            mipmap: true
                            // sayfa resmi ekran çözünürlüğünde (200 piksellik adımlarla) istenir
                            readonly property int pageSide: Math.min(2400, Math.max(600, Math.ceil(Math.max(previewArea.width, previewArea.height) * Screen.devicePixelRatio / 200) * 200))
                            sourceSize: ql.pagedPdf ? Qt.size(pageSide, pageSide) : Qt.size(2400, 2400)
                            source: !ql.opened || !ql.entry.path ? ""
                                  : ql.pagedPdf ? ql.pageUrl(ql.loadPage)
                                  : ql.isImage ? "image://view/" + encodeURIComponent(ql.entry.path) + "?" + Math.floor(ql.entry.mtime || 0)
                                  : ql.entry.thumbable ? "image://thumb/" + encodeURIComponent(ql.entry.path) + "?" + Math.floor(ql.entry.mtime) : ""
                        }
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
                    Rectangle { anchors.fill: parent; radius: 16; color: Theme.raised; visible: qscrub.visible }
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
                        clip: true
                        visible: ql.excerpt !== "" && !ql.hasImagePreview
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
                        visible: ql.isArchive && !ql.hasImagePreview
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
                        id: qlFallback
                        objectName: "qlFallback"
                        anchors.centerIn: parent
                        visible: !ql.hasImagePreview && ql.excerpt === "" && !qarc.visible
                        spacing: 12
                        FileIcon {
                            objectName: "qlFallbackIcon"
                            Layout.alignment: Qt.AlignHCenter
                            Layout.preferredWidth: 160
                            Layout.preferredHeight: 160
                            size: 160
                            iconName: ql.entry.icon || ""
                            path: ql.entry.path || ""
                            isDir: ql.entry.isDir === true
                            thumbable: ql.entry.thumbable === true
                            mtime: ql.entry.mtime || 0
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
                VideoStripBar {
                    id: qstrip
                    Layout.fillWidth: true
                    Layout.leftMargin: 8
                    Layout.rightMargin: 8
                    Layout.preferredHeight: implicitHeight
                    active: ql.opened && ql.isVideo
                    path: ql.isVideo ? ql.entry.path : ""
                    mime: ql.entry.mime || ""
                    mtime: ql.entry.mtime || 0
                }

                // aynı klasördeki öğelerin küçük şeridi
                Item {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 42
                    Layout.topMargin: 6
                    Layout.bottomMargin: 10
                    clip: true

                    ListView {
                        id: qlStrip
                        objectName: "qlStrip"
                        anchors.centerIn: parent
                        width: Math.min(parent.width - 28, Math.max(46, count * 54 - 8))
                        height: 34
                        orientation: ListView.Horizontal
                        spacing: 8
                        model: ql.opened ? ql.fm : null
                        currentIndex: ql.row
                        highlightRangeMode: ListView.ApplyRange
                        preferredHighlightBegin: Math.max(0, (width - 46) / 2)
                        preferredHighlightEnd: Math.min(width, (width + 46) / 2)
                        highlightMoveDuration: Theme.dur(Theme.normal)

                        delegate: Item {
                            id: stripDel
                            objectName: "qlStripItem"
                            required property int index
                            required property string name
                            required property string path
                            required property string icon
                            required property bool isDir
                            required property bool thumbable
                            required property real mtime
                            readonly property bool isCurrent: index === ql.row

                            width: 46
                            height: 34
                            readonly property real targetY: isCurrent ? -2 : 0
                            y: targetY
                            onYChanged: if (y !== targetY) y = targetY
                            opacity: isCurrent ? 1.0 : 0.6
                            Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.fast) } }

                            Rectangle {
                                anchors.fill: parent
                                radius: 8
                                color: Theme.field
                                clip: true

                                FileIcon {
                                    anchors.centerIn: parent
                                    size: stripDel.thumbable ? 46 : 30
                                    plain: stripDel.thumbable
                                    iconName: stripDel.icon
                                    path: stripDel.path
                                    isDir: stripDel.isDir
                                    thumbable: stripDel.thumbable
                                    mtime: stripDel.mtime
                                }
                            }
                            Rectangle {
                                objectName: "qlStripRing"
                                anchors.fill: parent
                                radius: 8
                                color: "transparent"
                                border.width: 2
                                border.color: Theme.ring
                                visible: stripDel.isCurrent
                            }
                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: ql.showRow(stripDel.index)
                            }
                        }
                    }
                }
            }
        }

        NavButton {
            id: qlPrev
            objectName: "qlPrev"
            x: Math.round(parent.width * 0.04)
            anchors.verticalCenter: parent.verticalCenter
            iconName: "go-previous"
            enabled: ql.row > 0
            onClicked: if (enabled) ql.showRow(ql.row - 1)
        }

        NavButton {
            id: qlNext
            objectName: "qlNext"
            x: Math.round(parent.width * 0.96 - width)
            anchors.verticalCenter: parent.verticalCenter
            iconName: "go-next"
            enabled: ql.fm ? ql.row < ql.fm.count - 1 : false
            onClicked: if (enabled) ql.showRow(ql.row + 1)
        }
    }
}
