import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Popup {
    id: kh
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(720, parent.width - 60)
    height: Math.min(grid.implicitHeight + 90, parent.height - 60)
    modal: true
    focus: true
    padding: 24
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    readonly property var groups: [
        [qsTr("Gezinme"), [[qsTr("Klasörü aç"), qsTr("Enter, çift tık")], [qsTr("Yeni sekmede aç"), qsTr("Orta tık")], [qsTr("Geri / ileri"), qsTr("Alt+Sol / Alt+Sağ, Backspace")],
                     [qsTr("Üst klasör"), qsTr("Alt+Yukarı")], [qsTr("Ev klasörü"), "Alt+Home"], [qsTr("Yol yaz"), "Ctrl+L"], [qsTr("Komut paleti"), "Ctrl+K"], [qsTr("Arbor'dan çık"), "Ctrl+Q"]]],
        [qsTr("Seçim ve görüntü"), [[qsTr("Süzmeye başla"), qsTr("Yazmaya başlayın")], [qsTr("Alt klasörlerde ara"), qsTr("Ctrl+F, sonra Enter")], [qsTr("İçerikte ara"), "Shift+Enter"], [qsTr("Hızlı bakış"), qsTr("Boşluk")], [qsTr("Hızlı bakışta PDF sayfası"), qsTr("PgUp / PgDn, teker, G")],
                              [qsTr("Tümünü seç"), "Ctrl+A"], [qsTr("Izgara / liste"), "Ctrl+1 / Ctrl+2"], [qsTr("Sütun / medya görünümü"), "Ctrl+3 / Ctrl+4"], [qsTr("Sütunlarda gir / çık"), qsTr("Sağ / Sol ok")], [qsTr("Simge boyutu"), qsTr("Ctrl+teker, Ctrl+= / Ctrl+-")],
                              [qsTr("Gizli dosyalar"), "Ctrl+H"], [qsTr("Bölünmüş görünüm"), "F3"], [qsTr("Ayrıntı paneli"), "F11"]]],
        [qsTr("Dosyalar"), [[qsTr("Kopyala / kes / yapıştır"), "Ctrl+C / Ctrl+X / Ctrl+V"], [qsTr("Yeniden adlandır"), "F2"], [qsTr("Çöpe taşı"), "Delete"],
                      [qsTr("Kalıcı sil"), "Shift+Delete"], [qsTr("Geri al"), "Ctrl+Z"], [qsTr("Yeni klasör"), "Ctrl+Shift+N"], [qsTr("Yolu kopyala"), "Ctrl+Shift+C"], [qsTr("Çoğalt"), "Ctrl+Shift+D"],
                      [qsTr("Kenar çubuğuna sabitle"), "Ctrl+D"], [qsTr("İzinler"), "Alt+Enter"], [qsTr("Terminal"), "F4"], [qsTr("Konsole"), "Shift+F4"], [qsTr("Toplu adlandırma"), qsTr("Çoklu seçim + F2")]]],
        [qsTr("Sürükle-bırak"), [[qsTr("Taşı (aynı disk)"), qsTr("Sürükleyin")], [qsTr("Kopyala"), qsTr("Ctrl basılı sürükleyin")], [qsTr("Bağlantı oluştur"), qsTr("Ctrl+Shift basılı sürükleyin")], [qsTr("Klasörü sabitle"), qsTr("Kenar çubuğuna bırakın")],
                           [qsTr("Çöpe at"), qsTr("Çöp'e bırakın")]]]
    ]

    contentItem: ColumnLayout {
        spacing: 16
        Text { textFormat: Text.PlainText; text: qsTr("Klavye kısayolları"); font.pixelSize: Theme.fsLead + 2; font.weight: Font.DemiBold; color: Theme.text }
        Flickable {
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentHeight: grid.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            GridLayout {
                id: grid
                width: parent.width
                columns: width > 560 ? 2 : 1
                columnSpacing: 32
                rowSpacing: 18
                Repeater {
                    model: kh.groups
                    delegate: ColumnLayout {
                        required property var modelData
                        Layout.alignment: Qt.AlignTop
                        Layout.fillWidth: true
                        spacing: 6
                        Text { textFormat: Text.PlainText; text: modelData[0]; font.pixelSize: Theme.fs; font.weight: Font.DemiBold; color: Theme.accent; Layout.bottomMargin: 2 }
                        Repeater {
                            model: modelData[1]
                            delegate: RowLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: modelData[0]; font.pixelSize: Theme.fsSmall + 1; color: Theme.text }
                                Text { textFormat: Text.PlainText; text: modelData[1]; font.pixelSize: Theme.fsSmall; color: Theme.dim }
                            }
                        }
                    }
                }
            }
        }
    }
}
