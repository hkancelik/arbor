import QtQuick
import QtCore
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Sağ panel: seçili öğenin önizlemesi ve ayrıntıları; seçim yoksa bulunulan klasör.
// Pencerenin içinde yüzen ikinci cam levha (backdrop'u Main.qml verir: zemin katmanı).
GlassPanel {
    id: pp
    objectName: "previewPanel"
    property var view
    readonly property var fm: view ? view.model : null
    signal openWith(var paths, Item anchor)
    signal editPermissions(var paths)

    property var sel: []

    Settings {
        id: mapPrefs
        category: "ui"
        property bool previewMap: false     // harita karoları internetten gelir: kullanıcı açana kadar yüklenmez
    }
    property var info: ({})
    property string excerpt: ""
    property string excerptHtml: ""     // sözdizimi renkli hâli (arka planda hazırlanır)
    property int hlToken: 0
    property string token: ""
    property string totalText: ""
    property bool computing: false
    property var media: ({})            // ses/video bilgisi: arka planda okunur, gelince satırlar eklenir
    property int pages: 0               // PDF sayfa sayısı (arka planda okunur; 0 = bilinmiyor)
    property int pdfPage: 1
    property string pdfPath: ""
    readonly property bool pagedPdf: pages > 0 && sel.length === 1 && info.regular === true && info.mime === "application/pdf"

    radius: 16

    function refresh() {
        if (!fm) return
        sel = fm.selectedPaths()
        var p = sel.length === 1 ? sel[0] : sel.length === 0 ? fm.path : ""
        info = p ? FileOps.info(p) : {}
        excerpt = info.isText ? FileOps.readText(p, 5000) : ""
        excerptHtml = ""
        hlToken = excerpt !== "" && sel.length === 1 ? Highlight.request("pane", p, info.mime || "", 5000, Theme.dark) : 0
        media = sel.length === 1 && !info.isDir ? MediaInfo.fetch(p, info.mime || "") : {}
        pages = sel.length === 1 && !info.isDir ? PageNav.fetch(p, info.mime || "") : 0
        if (pdfPath !== p) { pdfPath = p; pdfPage = 1 }         // aynı dosya yenilenirse sayfa korunur
        if (pdfPage > pages) pdfPage = 1
        totalText = ""
        computing = false
        var dirs = sel.length > 0 ? sel.filter(function (x) { return FileOps.isDir(x) }) : []
        if (dirs.length > 0 && sel.length <= 200) {
            token = "t" + Date.now()
            computing = true
            FileOps.computeSize(token, sel)
        }
    }

    Connections {
        target: FileOps
        function onInfoChanged(path) { if (pp.info.path === path) pp.refresh() }
    }
    Connections {
        target: MediaInfo
        // bayat sonuç gösterilmez: yalnızca hâlâ seçili olan dosyanın sonucu alınır
        function onReady(path) { if (pp.sel.length === 1 && pp.info.path === path) pp.media = MediaInfo.fetch(path, pp.info.mime || "") }
    }

    Connections {
        target: PageNav
        function onReady(path) { if (pp.sel.length === 1 && pp.info.path === path) pp.pages = PageNav.fetch(path, pp.info.mime || "") }
    }

    Connections {
        target: Highlight
        function onReady(tok, html) { if (tok === pp.hlToken) pp.excerptHtml = html }
    }

    Timer { id: debounce; interval: 90; onTriggered: pp.refresh() }
    onFmChanged: debounce.restart()
    onVisibleChanged: if (visible) debounce.restart()
    Connections {
        target: pp.fm
        enabled: pp.visible
        function onSelectionChanged() { debounce.restart() }
        function onPathChanged() { debounce.restart() }
        function onStatsChanged() { if (pp.sel.length === 0) debounce.restart() }
    }
    Connections {
        target: FileOps
        function onSizeReady(tok, size, files, dirs) {
            if (tok !== pp.token) return
            pp.computing = false
            pp.totalText = FileOps.formatSize(size) + ", " + qsTr("%n dosya", "", files) + (dirs ? ", " + qsTr("%n klasör", "", dirs) : "")
        }
    }

    Flickable {
        anchors.fill: parent
        contentHeight: body.implicitHeight + 40
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.vertical: PScrollBar {}

        ColumnLayout {
            id: body
            x: 18
            y: 18
            width: pp.width - 36
            spacing: 0

            // ---- önizleme yüzeyi ----
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.round(width * 0.78)
                radius: Theme.rCard
                color: Theme.field
                clip: true

                Image {
                    id: big
                    anchors.fill: parent
                    anchors.margins: 10
                    visible: status === Image.Ready
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    sourceSize: Qt.size(640, 640)
                    source: pp.sel.length === 1 && pp.pagedPdf
                            ? "image://page/" + encodeURIComponent(pp.info.path) + "?" + Math.floor(pp.info.mtime || 0) + "&" + pp.pdfPage
                            : pp.sel.length === 1 && pp.info.thumbable
                            ? (String(pp.info.mime).indexOf("image/") === 0 && String(pp.info.mime) !== "image/x-xcf"
                               ? "image://view/" + encodeURIComponent(pp.info.path) + "?" + Math.floor(pp.info.mtime || 0)
                               : "image://thumb/" + encodeURIComponent(pp.info.path) + "?" + Math.floor(pp.info.mtime || 0))
                            : ""
                }
                // büyük resim yoksa Arbor'un nesnesi: klasörün içi camın arkasında, ses dosyasında klasörün kapağı
                FileIcon {
                    anchors.centerIn: parent
                    visible: !big.visible && pp.sel.length <= 1
                    size: 112
                    iconName: pp.info.icon || ""
                    path: pp.info.path || ""
                    isDir: pp.info.isDir === true
                    thumbable: pp.info.thumbable === true
                    mtime: pp.info.mtime || 0
                }
                // çoklu seçim: üst üste binmiş simgeler
                Item {
                    anchors.centerIn: parent
                    visible: pp.sel.length > 1
                    width: 150; height: 110
                    Repeater {
                        model: Math.min(3, pp.sel.length)
                        delegate: Image {
                            required property int index
                            x: 20 + index * 22
                            y: 14 - index * 6
                            z: 3 - index
                            width: 88; height: 88
                            opacity: 1 - index * 0.22
                            sourceSize: Qt.size(176, 176)
                            source: {
                                var r = pp.fm ? pp.fm.get(pp.fm.firstSelectedRow() + index) : null
                                return r && r.icon ? Theme.icon(r.icon) : Theme.icon("arbor-file::|text-x-generic")
                            }
                        }
                    }
                }
            }

            // ---- PDF sayfa düğmeleri ----
            PdfPager {
                visible: pp.pagedPdf && pp.pages > 1
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: 6
                compact: true
                pages: pp.pages
                page: pp.pdfPage
                onStep: (d) => pp.pdfPage = Math.max(1, Math.min(pp.pages, pp.pdfPage + d))
                onJump: (n) => pp.pdfPage = n
            }

            // ---- başlık ----
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                Layout.topMargin: 16
                text: pp.sel.length > 1 ? qsTr("%n öğe seçildi", "", pp.sel.length) : (pp.info.name === undefined ? "" : FileOps.displayName(pp.info.path))
                wrapMode: Text.WrapAnywhere
                maximumLineCount: 4
                elide: Text.ElideRight
                font.pixelSize: Theme.fsLead + 1
                font.weight: Font.DemiBold
                color: Theme.text
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                Layout.topMargin: 3
                text: pp.sel.length > 1 ? "" : (pp.info.kind || "")
                visible: text !== ""
                elide: Text.ElideRight
                font.pixelSize: Theme.fsSmall
                color: Theme.dim
            }

            // ---- ayrıntılar: tek kartta, satırlar arasında ince cam çizgisi ----
            Rectangle {
                Layout.fillWidth: true
                Layout.topMargin: 16
                visible: infoRows.count > 0
                implicitHeight: infoCol.implicitHeight
                radius: 12
                color: Theme.field
                border.width: 1
                border.color: Theme.glassEdge

                Column {
                    id: infoCol
                    width: parent.width

                    Repeater {
                        id: infoRows
                        model: {
                            var i = pp.info, rows = []
                            if (pp.sel.length > 1) {
                                var s = pp.fm ? pp.fm.selectionInfo : {}
                                rows.push([qsTr("İçerik"), qsTr("%n dosya", "", s.files || 0) + (s.dirs ? ", " + qsTr("%n klasör", "", s.dirs) : "")])
                                rows.push([qsTr("Toplam"), pp.computing ? qsTr("hesaplanıyor…") : (pp.totalText || s.sizeText || "")])
                                return rows
                            }
                            if (i.path === undefined) return rows
                            if (i.isDir) {
                                if (i.children >= 0) rows.push([qsTr("İçerik"), qsTr("%n öğe", "", i.children) + (i.hiddenChildren ? qsTr(" (+%1 gizli)").arg(i.hiddenChildren) : "")])
                                if (pp.sel.length === 1) rows.push([qsTr("Boyut"), pp.computing ? qsTr("hesaplanıyor…") : pp.totalText])
                            } else {
                                rows.push([qsTr("Boyut"), i.size])
                                if (i.dimensions) rows.push([qsTr("Ölçüler"), i.dimensions])
                                if (i.taken) rows.push([qsTr("Çekim tarihi"), i.taken])
                                if (i.camera) rows.push([qsTr("Kamera"), i.camera])
                                if (i.gps) rows.push([qsTr("Çekilen yer"), i.gps, i.gpsUrl])
                                if (pp.media.rows) rows = rows.concat(pp.media.rows)
                                if (pp.pagedPdf) rows.push([qsTr("Sayfa"), String(pp.pages)])
                            }
                            rows.push([qsTr("Değiştirilme"), i.modified])
                            var tg = Tags.tagsOf(i.path)
                            if (tg.length) rows.push([qsTr("Etiketler"), tg.join(", ")])
                            var gs = pp.sel.length === 1 && pp.fm ? pp.fm.get(pp.fm.firstSelectedRow()).git : ""
                            if (gs) rows.push(["Git", Theme.gitLabel(gs)])
                            if (i.link) rows.push([qsTr("Hedef"), i.link])
                            rows.push([qsTr("Konum"), String(i.parent).replace(FileOps.homePath(), "~"), i.parent])
                            rows.push([qsTr("İzinler"), i.permissions])
                            rows.push([qsTr("Sahibi"), i.owner])
                            return rows
                        }
                        delegate: Item {
                            required property var modelData
                            required property int index
                            width: infoCol.width
                            implicitHeight: Math.max(k.implicitHeight, v.implicitHeight) + 16
                            Rectangle { visible: index > 0; x: 1; width: parent.width - 2; height: 1; color: Theme.glassEdge }
                            Text {
                                textFormat: Text.PlainText
                                id: k
                                x: 12
                                y: 8
                                width: 86
                                text: modelData[0]
                                font.pixelSize: Theme.fsSmall
                                color: Theme.faint
                            }
                            Text {
                                textFormat: Text.PlainText
                                id: v
                                readonly property bool canEditPerms: modelData[0] === qsTr("İzinler") && pp.info.canChmod === true
                                x: 98
                                y: 8
                                width: parent.width - 110
                                text: modelData[1] || "—"
                                horizontalAlignment: Text.AlignRight
                                wrapMode: Text.WrapAnywhere
                                font.pixelSize: Theme.fsSmall
                                font.family: modelData[0] === qsTr("İzinler") ? "monospace" : Qt.application.font.family
                                color: locMa.enabled && locMa.containsMouse ? Theme.accent : Theme.text
                                MouseArea {
                                    id: locMa
                                    objectName: v.canEditPerms ? "permRowMouseArea" : ""
                                    anchors.fill: parent
                                    enabled: modelData[0] === qsTr("Konum") || modelData[0] === qsTr("Çekilen yer") || v.canEditPerms
                                    hoverEnabled: true
                                    cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                                    onClicked: {
                                        if (modelData[0] === qsTr("Konum")) pp.view.go(modelData[2])
                                        else if (modelData[0] === qsTr("İzinler")) pp.editPermissions(pp.sel.length ? pp.sel : [pp.info.path])
                                        else FileOps.openUrl(modelData[2])
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // ---- konum haritası ----
            ColumnLayout {
                visible: pp.sel.length === 1 && pp.info.gps !== undefined
                Layout.fillWidth: true
                Layout.topMargin: 14
                spacing: 6
                Rectangle {
                    visible: mapPrefs.previewMap
                    Layout.fillWidth: true
                    Layout.preferredHeight: 170
                    radius: Theme.rControl
                    color: Theme.field
                    clip: true
                    Loader {
                        id: miniMap
                        anchors.fill: parent
                        active: mapPrefs.previewMap && pp.info.gps !== undefined && pp.sel.length === 1
                        source: "PreviewMap.qml"
                        onLoaded: { item.lat = Qt.binding(function () { return pp.info.gpsLat }); item.lon = Qt.binding(function () { return pp.info.gpsLon }) }
                        Connections {
                            target: miniMap.item
                            function onClicked() { FileOps.openUrl(pp.info.gpsUrl) }
                        }
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    text: mapPrefs.previewMap ? qsTr("Haritayı gizle") : qsTr("Haritada göster")
                    font.pixelSize: Theme.fsSmall
                    color: tgMa.containsMouse ? Theme.accent : Theme.dim
                    MouseArea { id: tgMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: mapPrefs.previewMap = !mapPrefs.previewMap }
                }
                Text {
                    visible: !mapPrefs.previewMap
                    Layout.fillWidth: true
                    textFormat: Text.PlainText
                    text: qsTr("Harita karoları internetten yüklenir; konumu OpenStreetMap görür.")
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fsSmall - 1
                    color: Theme.faint
                }
            }

            // ---- metin özeti ----
            Rectangle {
                visible: pp.excerpt !== "" && pp.sel.length === 1
                Layout.fillWidth: true
                Layout.topMargin: 16
                Layout.preferredHeight: Math.min(260, excerptText.implicitHeight + 20)
                radius: Theme.rControl
                color: Theme.field
                clip: true
                Text {
                    id: excerptText
                    x: 10; y: 10
                    width: parent.width - 20
                    // renkli HTML yalnızca highlight.py'den gelir (içerik kaçışlıdır)
                    textFormat: pp.excerptHtml !== "" ? Text.RichText : Text.PlainText
                    text: pp.excerptHtml !== "" ? pp.excerptHtml : pp.excerpt
                    wrapMode: Text.WrapAnywhere
                    font.family: "monospace"
                    font.pixelSize: 11
                    lineHeight: 1.15
                    color: Theme.dim
                }
            }

            // ---- arşiv içeriği (açmadan) ----
            Rectangle {
                readonly property bool isArchive: pp.sel.length === 1 && pp.info.regular === true && FileOps.isArchive(pp.info.path)
                visible: isArchive
                Layout.fillWidth: true
                Layout.topMargin: 16
                Layout.preferredHeight: archiveList.implicitHeight + 20
                radius: Theme.rControl
                color: Theme.field
                clip: true
                ArchiveListing {
                    id: archiveList
                    x: 10; y: 10
                    width: parent.width - 20
                    height: implicitHeight
                    compact: true
                    active: pp.visible && parent.isArchive
                    path: parent.isArchive ? pp.info.path : ""
                }
            }

            // ---- eylemler ----
            RowLayout {
                visible: pp.sel.length === 1
                Layout.fillWidth: true
                Layout.topMargin: 14
                spacing: 6
                PButton {
                    Layout.fillWidth: true
                    primary: true
                    text: pp.info.isDir ? qsTr("Aç") : qsTr("Aç")
                    onClicked: pp.info.isDir ? pp.view.go(pp.info.path) : FileOps.openFile(pp.info.path)
                }
                PButton {
                    Layout.fillWidth: true
                    visible: !pp.info.isDir
                    text: qsTr("Birlikte aç…")
                    onClicked: pp.openWith(pp.sel, this)
                }
            }
        }
    }
}
