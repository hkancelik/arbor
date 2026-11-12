import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Bir klasördeki (alt klasörler dahil) birebir aynı dosyaları bulur; her gruptan saklanacak olanı seçtirip
// geri kalanları çöpe atar. Üç evre: ayarlar → tarama → sonuçlar.
Popup {
    id: dlg
    property string root: ""
    property string phase: "options"        // options | scanning | results
    property string minSize: "1024"
    property var groups: []
    property var keep: ({})                  // grup no → saklanacak yol
    property var stats: ({})
    property string trashedNote: ""
    property var confirmDlg: null            // Main.qml'deki ortak onay penceresi
    signal reveal(string path)

    // düz liste: grup başlığı satırları ve dosya satırları
    readonly property var rows: {
        var r = []
        for (var i = 0; i < groups.length; i++) {
            r.push({ head: true, g: groups[i] })
            for (var j = 0; j < groups[i].files.length; j++) r.push({ head: false, g: groups[i], f: groups[i].files[j] })
        }
        return r
    }
    // çöpe gidecekler: saklanacağı seçilmiş gruplardaki diğer dosyalar
    readonly property var marked: {
        var m = []
        for (var i = 0; i < groups.length; i++) {
            var k = keep[groups[i].id]
            if (!k) continue
            for (var j = 0; j < groups[i].files.length; j++) if (groups[i].files[j].path !== k) m.push(groups[i].files[j])
        }
        return m
    }
    readonly property real markedBytes: marked.reduce(function (a, f) { return a + f.size }, 0)
    readonly property real wastedBytes: groups.reduce(function (a, g) { return a + g.size * (g.files.length - 1) }, 0)

    function start(path) {
        root = path
        phase = "options"
        groups = []
        keep = ({})
        trashedNote = ""
        open()
    }
    function scan() {
        phase = "scanning"
        Duplicates.start(root, { minSize: parseInt(minSize), includeHidden: hidden.checked })
    }
    function rule(name) {
        var k = ({})
        for (var i = 0; i < groups.length; i++) k[groups[i].id] = Duplicates.keepFor(groups[i].files, name)
        keep = k
    }
    function trashMarked() {
        var gone = Duplicates.trashSelected(marked.map(function (f) { return f.path }))
        trashedNote = gone.length > 0 ? qsTr("%n dosya çöpe taşındı, Ctrl+Z ile geri alınır", "", gone.length) : ""
    }
    function dropTrashed(gone) {
        var set = ({})
        gone.forEach(function (p) { set[p] = true })
        var ng = [], nk = ({})
        for (var i = 0; i < groups.length; i++) {
            var files = groups[i].files.filter(function (f) { return !set[f.path] })
            if (files.length < 2) continue
            var g = Object.assign({}, groups[i], { files: files })
            ng.push(g)
            if (keep[g.id] && files.some(function (f) { return f.path === keep[g.id] })) nk[g.id] = keep[g.id]
        }
        groups = ng
        keep = nk
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(820, parent.width - 40)
    height: Math.min(660, parent.height - 40)
    modal: true
    focus: true
    padding: 22
    closePolicy: Popup.CloseOnEscape
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }
    onClosed: { Duplicates.cancel(); groups = []; keep = ({}) }

    Connections {
        target: Duplicates
        function onFinished(g, st) {
            dlg.groups = g
            dlg.stats = st
            dlg.keep = ({})
            dlg.phase = "results"
        }
        function onCancelled() { if (dlg.opened && dlg.phase === "scanning") dlg.phase = "options" }
        function onFailed(msg) { if (dlg.opened) { dlg.phase = "options"; errText.text = msg } }
        function onTrashed(gone) { dlg.dropTrashed(gone) }
    }

    contentItem: ColumnLayout {
        spacing: 12
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: qsTr("Kopya dosyaları bul")
            font.pixelSize: Theme.fsLead + 1
            font.weight: Font.DemiBold
            color: Theme.text
        }

        // ---- ayarlar ----
        ColumnLayout {
            visible: dlg.phase === "options"
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 14
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: qsTr("%1 klasörü ve alt klasörleri taranır. İçeriği birebir aynı olan dosyalar gruplanır; hiçbir şey siz onaylamadan silinmez.").arg(dlg.root)
                font.pixelSize: Theme.fs
                color: Theme.dim
            }
            RowLayout {
                spacing: 10
                Text { textFormat: Text.PlainText; text: qsTr("En küçük dosya"); font.pixelSize: Theme.fs; color: Theme.text }
                Segmented {
                    accessibleName: qsTr("En küçük dosya")
                    value: dlg.minSize
                    options: [{ value: "1", label: qsTr("Hepsi") }, { value: "1024", label: "1 KB" }, { value: "102400", label: "100 KB" }, { value: "1048576", label: "1 MB" }]
                    onPicked: (v) => dlg.minSize = v
                }
            }
            PCheckBox { id: hidden; text: qsTr("Gizli klasörleri ve .git klasörlerini de tara") }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: qsTr("Boş dosyalar, sembolik bağlar ve aynı dosyaya giden sert bağlar kopya sayılmaz.")
                font.pixelSize: Theme.fsSmall
                color: Theme.faint
            }
            Text { textFormat: Text.PlainText; id: errText; visible: text !== ""; color: Theme.danger; font.pixelSize: Theme.fsSmall; Layout.fillWidth: true; wrapMode: Text.Wrap }
            Item { Layout.fillHeight: true }
        }

        // ---- tarama ----
        ColumnLayout {
            visible: dlg.phase === "scanning"
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10
            Item { Layout.fillHeight: true }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                text: Duplicates.progressLabel
                font.pixelSize: Theme.fs
                color: Theme.text
            }
            Rectangle {
                Layout.alignment: Qt.AlignHCenter
                Layout.preferredWidth: 360
                height: 4; radius: 2
                color: Theme.line
                clip: true
                Rectangle {
                    visible: Duplicates.progress >= 0
                    width: parent.width * Math.max(0, Duplicates.progress)
                    height: parent.height; radius: 2
                    color: Theme.accent
                    Behavior on width { NumberAnimation { duration: Theme.dur(120) } }
                }
                Rectangle {
                    id: bounce
                    visible: Duplicates.progress < 0
                    // "Hareketleri azalt": top sıçramaz, belirsiz ilerleme tam genişlikte durur
                    width: Theme.reduceMotion ? parent.width : 90
                    height: parent.height; radius: 2
                    color: Theme.accent
                    SequentialAnimation on x {
                        running: bounce.visible && dlg.opened && !Theme.reduceMotion
                        loops: Animation.Infinite
                        onRunningChanged: if (!running) bounce.x = 0
                        NumberAnimation { from: -90; to: 360; duration: Theme.dur(1100); easing.type: Easing.InOutQuad }
                    }
                }
            }
            Item { Layout.fillHeight: true }
        }

        // ---- sonuçlar ----
        ColumnLayout {
            visible: dlg.phase === "results"
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10

            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: dlg.groups.length === 0
                      ? qsTr("Kopya dosya bulunmadı (%n dosya tarandı).", "", dlg.stats.scanned || 0)
                      : qsTr("%n grupta kopyalar var; boşa giden alan %1.", "", dlg.groups.length).arg(FileOps.formatSize(dlg.wastedBytes))
                font.pixelSize: Theme.fs
                font.weight: Font.DemiBold
                color: Theme.text
            }
            RowLayout {
                visible: dlg.groups.length > 0
                Layout.fillWidth: true
                spacing: 8
                Text { textFormat: Text.PlainText; text: qsTr("Her grupta sakla:"); font.pixelSize: Theme.fsSmall; color: Theme.dim }
                PButton { text: qsTr("En yeniyi"); onClicked: dlg.rule("newest") }
                PButton { text: qsTr("En eskiyi"); onClicked: dlg.rule("oldest") }
                PButton { text: qsTr("En kısa yolu"); onClicked: dlg.rule("shortest") }
                Item { Layout.fillWidth: true }
                PButton { text: qsTr("Seçimi temizle"); enabled: dlg.marked.length > 0 || Object.keys(dlg.keep).length > 0; onClicked: dlg.keep = ({}) }
            }

            Rectangle {
                visible: dlg.groups.length > 0
                Layout.fillWidth: true
                Layout.fillHeight: true
                radius: Theme.rCard
                color: Theme.field
                ListView {
                    id: list
                    anchors.fill: parent
                    anchors.margins: 6
                    clip: true
                    model: dlg.rows
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: PScrollBar {}
                    delegate: Item {
                        id: row
                        required property var modelData
                        readonly property bool head: modelData.head
                        readonly property bool kept: !head && dlg.keep[modelData.g.id] === modelData.f.path
                        readonly property bool gone: !head && !!dlg.keep[modelData.g.id] && !kept
                        width: list.width
                        height: head ? 38 : 48

                        // grup başlığı
                        RowLayout {
                            visible: row.head
                            x: 8; y: 6
                            width: parent.width - 16
                            height: 30
                            spacing: 8
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: row.head ? qsTr("%n kopya, her biri %1", "", row.modelData.g.files.length).arg(row.modelData.g.sizeText) : ""
                                font.pixelSize: Theme.fs
                                font.weight: Font.DemiBold
                                color: Theme.text
                            }
                            Text {
                                textFormat: Text.PlainText
                                text: row.head ? qsTr("%1 boşa gidiyor").arg(row.modelData.g.wastedText) : ""
                                font.pixelSize: Theme.fsSmall
                                color: Theme.dim
                            }
                        }

                        // dosya satırı
                        Rectangle {
                            visible: !row.head
                            anchors.fill: parent
                            anchors.leftMargin: 4; anchors.rightMargin: 4
                            anchors.topMargin: 1; anchors.bottomMargin: 1
                            radius: Theme.rControl
                            color: row.kept ? Theme.selection : fileHover.hovered ? Theme.hover : "transparent"
                            HoverHandler { id: fileHover }
                            TapHandler { enabled: !row.head; onTapped: { var k = Object.assign({}, dlg.keep); k[row.modelData.g.id] = row.modelData.f.path; dlg.keep = k } }
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 10; anchors.rightMargin: 6
                                spacing: 10
                                // saklanacak seçimi
                                Rectangle {
                                    width: 16; height: 16; radius: 8
                                    color: row.kept ? Theme.accent : "transparent"
                                    border.color: row.kept ? Theme.accent : Theme.faint
                                    Rectangle { visible: row.kept; anchors.centerIn: parent; width: 6; height: 6; radius: 3; color: Theme.onAccent }
                                }
                                FileIcon {
                                    size: 32
                                    iconName: row.head ? "" : row.modelData.f.icon
                                    path: row.head ? "" : row.modelData.f.path
                                    thumbable: !row.head && row.modelData.f.thumbable
                                    mtime: row.head ? 0 : row.modelData.f.mtime
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text {
                                        textFormat: Text.PlainText
                                        Layout.fillWidth: true
                                        text: row.head ? "" : row.modelData.f.name
                                        elide: Text.ElideMiddle
                                        font.pixelSize: Theme.fs
                                        font.strikeout: row.gone
                                        color: row.gone ? Theme.danger : Theme.text
                                    }
                                    Text {
                                        textFormat: Text.PlainText
                                        Layout.fillWidth: true
                                        text: row.head ? "" : row.modelData.f.dir
                                        elide: Text.ElideMiddle
                                        font.pixelSize: Theme.fsSmall
                                        color: Theme.faint
                                    }
                                }
                                ColumnLayout {
                                    spacing: 1
                                    Text { textFormat: Text.PlainText; Layout.alignment: Qt.AlignRight; text: row.head ? "" : row.modelData.f.mtimeText; font.pixelSize: Theme.fsSmall; color: Theme.dim }
                                    Text {
                                        textFormat: Text.PlainText
                                        Layout.alignment: Qt.AlignRight
                                        text: row.kept ? qsTr("saklanacak") : row.gone ? qsTr("çöpe gidecek") : ""
                                        font.pixelSize: Theme.fsSmall
                                        color: row.kept ? Theme.accent : Theme.danger
                                    }
                                }
                                IconButton {
                                    iconName: "folder-open|document-open-folder"
                                    tip: qsTr("Arbor'da göster")
                                    onClicked: dlg.reveal(row.modelData.f.path)
                                }
                                IconButton {
                                    iconName: "document-open"
                                    tip: qsTr("Aç")
                                    onClicked: FileOps.openFile(row.modelData.f.path)
                                }
                            }
                        }
                    }
                }
            }
            Item { visible: dlg.groups.length === 0; Layout.fillHeight: true }
        }

        // ---- alt çubuk ----
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                visible: dlg.phase === "results"
                text: dlg.trashedNote !== "" && dlg.marked.length === 0 ? dlg.trashedNote
                      : dlg.marked.length > 0 ? qsTr("%n dosya çöpe taşınacak (%1)", "", dlg.marked.length).arg(FileOps.formatSize(dlg.markedBytes))
                      : dlg.groups.length > 0 ? qsTr("Her grupta saklanacak dosyayı seçin; gruptaki en az bir kopya kalır.") : ""
                font.pixelSize: Theme.fsSmall
                color: Theme.dim
            }
            Item { Layout.fillWidth: true; visible: dlg.phase !== "results" }
            PButton { visible: dlg.phase === "results"; text: qsTr("Yeniden tara"); onClicked: dlg.phase = "options" }
            PButton { text: dlg.phase === "scanning" ? qsTr("Taramayı durdur") : qsTr("Kapat"); onClicked: dlg.phase === "scanning" ? Duplicates.cancel() : dlg.close() }
            PButton { visible: dlg.phase === "options"; primary: true; text: qsTr("Taramayı başlat"); onClicked: dlg.scan() }
            PButton {
                visible: dlg.phase === "results"
                danger: true
                enabled: dlg.marked.length > 0
                text: qsTr("Seçilenleri çöpe at")
                onClicked: dlg.confirmDlg.ask(qsTr("%n kopya çöpe taşınsın mı?", "", dlg.marked.length),
                                       qsTr("Her grupta saklanacak kopya yerinde kalır. Taşınanlar çöpten ya da Ctrl+Z ile geri alınabilir."),
                                       qsTr("Çöpe taşı"), function () { dlg.trashMarked() })
            }
        }
    }
}
