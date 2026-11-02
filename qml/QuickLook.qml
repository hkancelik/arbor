import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Tether

// Boşluk tuşu: seçili dosyaya büyük hızlı bakış; oklarla önceki/sonraki.
Popup {
    id: ql
    property var view
    readonly property var fm: view ? view.model : null
    property int row: -1
    property var entry: ({})
    property var info: ({})
    property string excerpt: ""

    function showRow(r) {
        if (!fm || r < 0 || r >= fm.count) return
        row = r
        entry = fm.get(r)
        info = FileOps.info(entry.path)
        excerpt = info.isText ? FileOps.readText(entry.path, 60000) : ""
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
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 120 }
            NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: 180; easing.type: Easing.OutCubic }
        }
    }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 90 } }
    onClosed: if (view) view.forceActiveFocus()

    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    contentItem: FocusScope {
        focus: true
        Keys.onPressed: (e) => {
            if (e.key === Qt.Key_Space || e.key === Qt.Key_Escape) { ql.close(); e.accepted = true }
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
                    source: ql.entry.icon ? "image://icon/" + ql.entry.icon : ""
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: ql.entry.name || ""; elide: Text.ElideMiddle; font.pixelSize: Theme.fsLead; font.weight: Font.DemiBold; color: Theme.text }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: [ql.info.kind, ql.info.size, ql.info.dimensions, ql.info.modified].filter(function (x) { return x }).join(", ")
                        elide: Text.ElideRight; font.pixelSize: Theme.fsSmall; color: Theme.dim
                    }
                }
                Text { textFormat: Text.PlainText; text: (ql.row + 1) + " / " + (ql.fm ? ql.fm.count : 0); font.pixelSize: Theme.fsSmall; color: Theme.faint }
                PButton { text: "Aç"; primary: true; onClicked: { ql.close(); ql.view.activate(ql.row, false) } }
                IconButton { iconName: "window-close"; tip: "Kapat"; keys: "Boşluk"; onClicked: ql.close() }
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
                    sourceSize: Qt.size(2400, 2400)
                    source: !ql.opened || !ql.entry.path ? ""
                          : ql.isImage ? "image://view/" + encodeURIComponent(ql.entry.path) + "?" + Math.floor(ql.entry.mtime || 0)
                          : ql.entry.thumbable ? "image://thumb/" + encodeURIComponent(ql.entry.path) + "?" + Math.floor(ql.entry.mtime) : ""
                }
                ScrollView {
                    anchors.fill: parent
                    anchors.margins: 2
                    visible: ql.excerpt !== "" && !qimg.visible
                    ScrollBar.vertical: PScrollBar {}
                    TextArea {
                        readOnly: true
                        text: ql.excerpt
                        textFormat: TextEdit.PlainText
                        wrapMode: TextEdit.WrapAnywhere
                        font.family: "monospace"
                        font.pixelSize: 13
                        color: Theme.text
                        selectByMouse: true
                        leftPadding: 20; rightPadding: 20; topPadding: 16; bottomPadding: 16
                        background: null
                    }
                }
                ColumnLayout {
                    anchors.centerIn: parent
                    visible: !qimg.visible && ql.excerpt === ""
                    spacing: 12
                    Image {
                        Layout.alignment: Qt.AlignHCenter
                        Layout.preferredWidth: 160; Layout.preferredHeight: 160
                        sourceSize: Qt.size(320, 320)
                        source: ql.entry.icon ? "image://icon/" + ql.entry.icon : ""
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.alignment: Qt.AlignHCenter
                        text: ql.info.isDir ? (ql.info.children + " öğe") : "Bu dosya türü için önizleme yok"
                        font.pixelSize: Theme.fs
                        color: Theme.dim
                    }
                }
            }
        }
    }
}
