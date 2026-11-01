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
        ["Gezinme", [["Klasörü aç", "Enter, çift tık"], ["Yeni sekmede aç", "Orta tık"], ["Geri / ileri", "Alt+Sol / Alt+Sağ, Backspace"],
                     ["Üst klasör", "Alt+Yukarı"], ["Ev klasörü", "Alt+Home"], ["Yol yaz", "Ctrl+L"], ["Komut paleti", "Ctrl+K"]]],
        ["Seçim ve görüntü", [["Süzmeye başla", "Yazmaya başlayın"], ["Alt klasörlerde ara", "Ctrl+F, sonra Enter"], ["İçerikte ara", "Shift+Enter"], ["Hızlı bakış", "Boşluk"],
                              ["Tümünü seç", "Ctrl+A"], ["Izgara / liste", "Ctrl+1 / Ctrl+2"], ["Simge boyutu", "Ctrl+teker, Ctrl+= / Ctrl+-"],
                              ["Gizli dosyalar", "Ctrl+H"], ["Bölünmüş görünüm", "F3"], ["Ayrıntı paneli", "F11"]]],
        ["Dosyalar", [["Kopyala / kes / yapıştır", "Ctrl+C / Ctrl+X / Ctrl+V"], ["Yeniden adlandır", "F2"], ["Çöpe taşı", "Delete"],
                      ["Kalıcı sil", "Shift+Delete"], ["Geri al", "Ctrl+Z"], ["Yeni klasör", "Ctrl+Shift+N"], ["Yolu kopyala", "Ctrl+Shift+C"],
                      ["Kenar çubuğuna sabitle", "Ctrl+D"], ["Komut paneli", "F4"], ["Konsole", "Shift+F4"], ["Toplu adlandırma", "Çoklu seçim + F2"]]],
        ["Sürükle-bırak", [["Taşı (aynı disk)", "Sürükleyin"], ["Kopyala", "Ctrl basılı sürükleyin"], ["Klasörü sabitle", "Kenar çubuğuna bırakın"],
                           ["Çöpe at", "Çöp'e bırakın"]]]
    ]

    contentItem: ColumnLayout {
        spacing: 16
        Text { textFormat: Text.PlainText; text: "Klavye kısayolları"; font.pixelSize: Theme.fsLead + 2; font.weight: Font.DemiBold; color: Theme.text }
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
