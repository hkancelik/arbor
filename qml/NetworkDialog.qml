import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// SFTP / SMB / FTP / WebDAV adresi oluşturur, kaydeder ve açar.
Popup {
    id: dlg
    property string proto: "sftp"
    signal openUrl(string url)

    readonly property string url: {
        var host = server.text.trim()
        if (!host) return ""
        var u = user.text.trim()
        var p = folder.text.trim()
        if (p && p.charAt(0) !== "/") p = "/" + p
        var scheme = proto === "webdav" ? "webdavs" : proto
        return scheme + "://" + (u ? encodeURIComponent(u) + "@" : "") + host + (port.text.trim() ? ":" + port.text.trim() : "") + p
    }

    function start() {
        server.text = ""; user.text = ""; folder.text = ""; port.text = ""; name.text = ""
        proto = "sftp"
        open()
        server.forceActiveFocus()
    }
    function accept() {
        if (!url) return
        Places.addNetwork(name.text.trim() || server.text.trim(), url)
        close()
        openUrl(url)
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(480, parent.width - 40)
    modal: true
    focus: true
    padding: 22
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    contentItem: ColumnLayout {
        spacing: 12
        Text { textFormat: Text.PlainText; text: qsTr("Ağ konumu ekle"); font.pixelSize: Theme.fsLead + 1; font.weight: Font.DemiBold; color: Theme.text }
        Segmented {
            accessibleName: qsTr("Bağlantı türü")
            options: [{ value: "sftp", label: "SFTP / SSH" }, { value: "smb", label: qsTr("Windows (SMB)") },
                      { value: "ftp", label: "FTP" }, { value: "webdav", label: "WebDAV" }]
            value: dlg.proto
            onPicked: (v) => dlg.proto = v
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: 10
            rowSpacing: 8
            Text { textFormat: Text.PlainText; text: qsTr("Sunucu"); font.pixelSize: Theme.fsSmall; color: Theme.dim }
            RowLayout {
                Layout.fillWidth: true
                PTextField { id: server; Layout.fillWidth: true; placeholderText: dlg.proto === "smb" ? qsTr("nas.local ya da 192.168.1.10") : "ornek.com"; Keys.onReturnPressed: dlg.accept() }
                PTextField { id: port; Layout.preferredWidth: 70; placeholderText: "port"; validator: IntValidator { bottom: 1; top: 65535 } }
            }
            Text { textFormat: Text.PlainText; text: qsTr("Kullanıcı"); font.pixelSize: Theme.fsSmall; color: Theme.dim }
            PTextField { id: user; Layout.fillWidth: true; placeholderText: qsTr("isteğe bağlı"); Keys.onReturnPressed: dlg.accept() }
            Text { textFormat: Text.PlainText; text: dlg.proto === "smb" ? qsTr("Paylaşım") : qsTr("Klasör"); font.pixelSize: Theme.fsSmall; color: Theme.dim }
            PTextField { id: folder; Layout.fillWidth: true; placeholderText: dlg.proto === "smb" ? qsTr("/Belgeler") : "/home/kullanici"; Keys.onReturnPressed: dlg.accept() }
            Text { textFormat: Text.PlainText; text: qsTr("Ad"); font.pixelSize: Theme.fsSmall; color: Theme.dim }
            PTextField { id: name; Layout.fillWidth: true; placeholderText: qsTr("kenar çubuğunda görünecek ad"); Keys.onReturnPressed: dlg.accept() }
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.WrapAnywhere
            text: dlg.url ? dlg.url : qsTr("Adres burada görünecek")
            font.family: "monospace"
            font.pixelSize: Theme.fsSmall
            color: dlg.url ? Theme.text : Theme.faint
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: qsTr("Parola gerekirse Plasma'nın parola penceresi açılır ve isterseniz KDE Cüzdanı'nda saklanır. Yol çubuğuna doğrudan sftp:// ya da smb:// adresi de yazabilirsiniz.")
            font.pixelSize: Theme.fsSmall
            color: Theme.faint
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            PButton { text: qsTr("Vazgeç"); onClicked: dlg.close() }
            PButton { primary: true; text: qsTr("Kaydet ve bağlan"); enabled: dlg.url !== ""; onClicked: dlg.accept() }
        }
    }
}
