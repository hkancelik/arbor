import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Tether

// Sağ panel: seçili öğenin önizlemesi ve ayrıntıları; seçim yoksa bulunulan klasör.
Rectangle {
    id: pp
    property var view
    readonly property var fm: view ? view.model : null
    signal openWith(var paths, Item anchor)

    property var sel: []
    property var info: ({})
    property string excerpt: ""
    property string token: ""
    property string totalText: ""
    property bool computing: false

    color: Theme.canvas

    function refresh() {
        if (!fm) return
        sel = fm.selectedPaths()
        var p = sel.length === 1 ? sel[0] : sel.length === 0 ? fm.path : ""
        info = p ? FileOps.info(p) : {}
        excerpt = info.isText ? FileOps.readText(p, 5000) : ""
        totalText = ""
        computing = false
        var dirs = sel.length > 0 ? sel.filter(function (x) { return FileOps.isDir(x) }) : []
        if (dirs.length > 0 && sel.length <= 200) {
            token = "t" + Date.now()
            computing = true
            FileOps.computeSize(token, sel)
        }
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
            pp.totalText = FileOps.formatSize(size) + ", " + files + " dosya" + (dirs ? ", " + dirs + " klasör" : "")
        }
    }

    Rectangle { width: 1; height: parent.height; color: Theme.line }

    Flickable {
        anchors.fill: parent
        anchors.leftMargin: 1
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
                    source: pp.sel.length === 1 && pp.info.thumbable
                            ? (String(pp.info.mime).indexOf("image/") === 0 && String(pp.info.mime) !== "image/x-xcf"
                               ? "image://view/" + encodeURIComponent(pp.info.path) + "?" + Math.floor(pp.info.mtime || 0)
                               : "image://thumb/" + encodeURIComponent(pp.info.path) + "?" + Math.floor(pp.info.mtime || 0))
                            : ""
                }
                Image {
                    anchors.centerIn: parent
                    visible: !big.visible && pp.sel.length <= 1
                    width: 112; height: 112
                    sourceSize: Qt.size(224, 224)
                    source: pp.info.icon ? "image://icon/" + pp.info.icon : ""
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
                                return r && r.icon ? "image://icon/" + r.icon : "image://icon/text-x-generic"
                            }
                        }
                    }
                }
            }

            // ---- başlık ----
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                Layout.topMargin: 16
                text: pp.sel.length > 1 ? pp.sel.length + " öğe seçildi" : (pp.info.name === undefined ? "" : FileOps.displayName(pp.info.path))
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

            Rectangle { Layout.fillWidth: true; Layout.topMargin: 16; Layout.bottomMargin: 10; height: 1; color: Theme.line }

            // ---- ayrıntılar ----
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: 12
                rowSpacing: 7

                Repeater {
                    model: {
                        var i = pp.info, rows = []
                        if (pp.sel.length > 1) {
                            var s = pp.fm ? pp.fm.selectionInfo : {}
                            rows.push(["İçerik", (s.files || 0) + " dosya" + (s.dirs ? ", " + s.dirs + " klasör" : "")])
                            rows.push(["Toplam", pp.computing ? "hesaplanıyor…" : (pp.totalText || s.sizeText || "")])
                            return rows
                        }
                        if (i.path === undefined) return rows
                        if (i.isDir) {
                            if (i.children >= 0) rows.push(["İçerik", i.children + " öğe" + (i.hiddenChildren ? " (+" + i.hiddenChildren + " gizli)" : "")])
                            if (pp.sel.length === 1) rows.push(["Boyut", pp.computing ? "hesaplanıyor…" : pp.totalText])
                        } else {
                            rows.push(["Boyut", i.size])
                            if (i.dimensions) rows.push(["Ölçüler", i.dimensions])
                        }
                        rows.push(["Değiştirilme", i.modified])
                        var tg = Tags.tagsOf(i.path)
                        if (tg.length) rows.push(["Etiketler", tg.join(", ")])
                        var gs = pp.sel.length === 1 && pp.fm ? pp.fm.get(pp.fm.firstSelectedRow()).git : ""
                        if (gs) rows.push(["Git", Theme.gitLabel(gs)])
                        if (i.link) rows.push(["Hedef", i.link])
                        rows.push(["Konum", String(i.parent).replace(FileOps.homePath(), "~"), i.parent])
                        rows.push(["İzinler", i.permissions])
                        rows.push(["Sahibi", i.owner])
                        return rows
                    }
                    delegate: Item {
                        required property var modelData
                        required property int index
                        Layout.columnSpan: 2
                        Layout.fillWidth: true
                        implicitHeight: Math.max(k.implicitHeight, v.implicitHeight)
                        Text {
                            textFormat: Text.PlainText
                            id: k
                            width: 86
                            text: modelData[0]
                            font.pixelSize: Theme.fsSmall
                            color: Theme.faint
                        }
                        Text {
                            textFormat: Text.PlainText
                            id: v
                            x: 92
                            width: parent.width - 92
                            text: modelData[1] || "—"
                            wrapMode: Text.WrapAnywhere
                            font.pixelSize: Theme.fsSmall
                            font.family: modelData[0] === "İzinler" ? "monospace" : Qt.application.font.family
                            color: modelData[0] === "Konum" && locMa.containsMouse ? Theme.accent : Theme.text
                            MouseArea {
                                id: locMa
                                anchors.fill: parent
                                enabled: modelData[0] === "Konum"
                                hoverEnabled: true
                                cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                                onClicked: pp.view.go(modelData[2])
                            }
                        }
                    }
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
                    text: pp.excerpt
                    textFormat: Text.PlainText
                    wrapMode: Text.WrapAnywhere
                    font.family: "monospace"
                    font.pixelSize: 11
                    lineHeight: 1.15
                    color: Theme.dim
                }
            }

            // ---- eylemler ----
            RowLayout {
                visible: pp.sel.length === 1
                Layout.topMargin: 18
                spacing: 8
                PButton {
                    primary: true
                    text: pp.info.isDir ? "Aç" : "Aç"
                    onClicked: pp.info.isDir ? pp.view.go(pp.info.path) : FileOps.openFile(pp.info.path)
                }
                PButton {
                    visible: !pp.info.isDir
                    text: "Birlikte aç…"
                    onClicked: pp.openWith(pp.sel, this)
                }
            }
        }
    }
}
