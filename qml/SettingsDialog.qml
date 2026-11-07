import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Ayarlar (Ctrl+,): açılış, görünüm, onaylar, tarih biçimi ve terminal.
// Görünüm değerleri Main.qml'deki `prefs` (ui) nesnesinde, diğerleri arka uçtaki Config'te durur; değişiklik hemen uygulanır.
Popup {
    id: dlg
    required property var ui
    property string currentPath: ""

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(560, parent.width - 60)
    height: Math.min(content.implicitHeight + 48, parent.height - 60)
    modal: true
    focus: true
    padding: 24
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    component Heading: Text {
        textFormat: Text.PlainText
        Layout.topMargin: 6
        font.pixelSize: Theme.fsLead
        font.weight: Font.DemiBold
        color: Theme.text
    }
    component Label: Text {
        textFormat: Text.PlainText
        font.pixelSize: Theme.fsSmall
        font.weight: Font.DemiBold
        color: Theme.dim
    }
    component Hint: Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        font.pixelSize: Theme.fsSmall
        color: Theme.faint
    }

    contentItem: Flickable {
        id: fl
        clip: true
        contentHeight: content.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: PScrollBar {}

        ColumnLayout {
            id: content
            width: fl.width - 12
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                Text { textFormat: Text.PlainText; text: qsTr("Ayarlar"); font.pixelSize: Theme.fsTitle; font.weight: Font.DemiBold; color: Theme.text; Layout.fillWidth: true }
                PButton { text: qsTr("Varsayılana dön"); onClicked: resetAll() }
            }

            Heading { text: qsTr("Dil") }
            Segmented {
                value: Config.language
                options: [{ value: "system", label: qsTr("Sistem dili") }].concat(Config.languages().map(function (l) { return { value: l.code, label: l.name } }))
                onPicked: (v) => Config.setLanguage(v)
            }

            Heading { text: qsTr("Açılış") }
            Label { text: qsTr("Arbor açılınca hangi klasör gösterilsin") }
            Segmented {
                value: Config.startupMode
                options: [{ value: "last", label: qsTr("Son kapatılan") }, { value: "home", label: qsTr("Ev klasörü") }, { value: "custom", label: qsTr("Seçtiğim klasör") }]
                onPicked: (v) => Config.setStartupMode(v)
            }
            RowLayout {
                Layout.fillWidth: true
                visible: Config.startupMode === "custom"
                spacing: 8
                PTextField {
                    id: pathField
                    Layout.fillWidth: true
                    placeholderText: qsTr("~/Belgeler")
                    text: Config.startupPath
                    onEditingFinished: Config.setStartupPath(text)
                }
                PButton { text: qsTr("Şu anki klasör"); enabled: dlg.currentPath !== ""; onClicked: { pathField.text = dlg.currentPath; Config.setStartupPath(pathField.text) } }
            }
            Hint {
                visible: Config.startupMode === "custom" && pathField.text !== "" && !FileOps.isDir(pathField.text)
                text: qsTr("Bu klasör bulunamadı; açılışta son kapatılan klasör ya da ev klasörü kullanılır.")
                color: Theme.danger
            }
            PCheckBox {
                text: qsTr("Hızlı başlatma (pencere kapanınca arka planda hazır bekle)")
                checked: Resident.enabled
                onToggled: Resident.setEnabled(checked)
            }

            Heading { text: qsTr("Görünüm") }
            Label { text: qsTr("Görünüm kipi") }
            Segmented {
                value: dlg.ui.viewMode
                options: [{ value: "grid", label: qsTr("Izgara") }, { value: "list", label: qsTr("Liste") },
                          { value: "columns", label: qsTr("Sütunlar") }, { value: "media", label: qsTr("Medya") }]
                onPicked: (v) => dlg.ui.viewMode = v
            }
            Label { text: qsTr("Simge boyutu: %1").arg(dlg.ui.iconSize) }
            Slider {
                Layout.fillWidth: true
                from: 32; to: 192; stepSize: 16; snapMode: Slider.SnapAlways
                value: dlg.ui.iconSize
                onMoved: dlg.ui.iconSize = value
            }
            Label { text: qsTr("Sıralama") }
            RowLayout {
                spacing: 10
                Segmented {
                    value: dlg.ui.sortKey
                    options: [{ value: "name", label: qsTr("Ad") }, { value: "modified", label: qsTr("Tarih") }, { value: "size", label: qsTr("Boyut") }, { value: "kind", label: qsTr("Tür") }]
                    onPicked: (v) => dlg.ui.sortKey = v
                }
                Segmented {
                    value: dlg.ui.sortAscending ? "asc" : "desc"
                    options: [{ value: "asc", label: qsTr("Artan") }, { value: "desc", label: qsTr("Azalan") }]
                    onPicked: (v) => dlg.ui.sortAscending = v === "asc"
                }
            }
            PCheckBox { text: qsTr("Gizli dosyaları göster"); checked: dlg.ui.showHidden; onToggled: dlg.ui.showHidden = checked }
            PCheckBox { text: qsTr("Ayrıntı panelini göster"); checked: dlg.ui.previewVisible; onToggled: dlg.ui.previewVisible = checked }
            Label { text: qsTr("Tarih biçimi") }
            Segmented {
                value: Config.dateFormat
                options: [{ value: "relative", label: qsTr("Bugün 14:30") }, { value: "short", label: qsTr("6 Kas 2026 14:30") }, { value: "iso", label: "2026-11-06 14:30" }]
                onPicked: (v) => Config.setDateFormat(v)
            }

            Heading { text: qsTr("Onaylar") }
            PCheckBox { text: qsTr("Kalıcı silmeden önce sor"); checked: Config.confirmDelete; onToggled: Config.setConfirmDelete(checked) }
            PCheckBox { text: qsTr("Çöpü boşaltmadan önce sor"); checked: Config.confirmEmptyTrash; onToggled: Config.setConfirmEmptyTrash(checked) }
            Hint { text: qsTr("Program çalıştırma, başka uygulamadan yapıştırma, git deposu ve üzerine yazma uyarıları güvenlik için her zaman sorulur.") }

            Heading { text: qsTr("Çöp") }
            Label { text: qsTr("Şu kadar günden eski öğeleri otomatik sil") }
            Segmented {
                value: Config.trashMaxDays
                options: [{ value: 0, label: qsTr("Kapalı") }, { value: 7, label: qsTr("7 gün") }, { value: 30, label: qsTr("30 gün") }, { value: 90, label: qsTr("90 gün") }]
                onPicked: (v) => Config.setTrashMaxDays(v)
            }
            Label { text: qsTr("Çöp şu boyutu geçince") }
            Segmented {
                value: Config.trashMaxSizeMB
                options: [{ value: 0, label: qsTr("Kapalı") }, { value: 1024, label: qsTr("1 GB") }, { value: 5120, label: qsTr("5 GB") }, { value: 10240, label: qsTr("10 GB") }]
                onPicked: (v) => Config.setTrashMaxSizeMB(v)
            }
            Segmented {
                visible: Config.trashMaxSizeMB > 0
                value: Config.trashOverflow
                options: [{ value: "warn", label: qsTr("Uyar") }, { value: "delete", label: qsTr("En eskiyi sil") }]
                onPicked: (v) => Config.setTrashOverflow(v)
            }
            Hint { text: qsTr("Otomatik silinenler geri getirilemez. Denetim açılışta ve sonra altı saatte bir yapılır; yalnızca ev diskindeki çöp için geçerlidir.") }

            Heading { text: qsTr("Terminal") }
            Label { text: qsTr("Yazı boyutu: %1 px").arg(Config.terminalFont) }
            Slider {
                Layout.fillWidth: true
                from: 8; to: 32; stepSize: 1; snapMode: Slider.SnapAlways
                value: Config.terminalFont
                onMoved: Config.setTerminalFont(value)
            }
            PCheckBox { text: qsTr("Terminal panelini açılışta göster"); checked: dlg.ui.panelVisible; onToggled: dlg.ui.panelVisible = checked }

            RowLayout {
                Layout.topMargin: 8
                Layout.alignment: Qt.AlignRight
                PButton { text: qsTr("Kapat"); primary: true; onClicked: dlg.close() }
            }
        }
    }

    function resetAll() {
        Config.reset()
        ui.viewMode = "grid"; ui.iconSize = 64; ui.showHidden = false; ui.previewVisible = true
        ui.sortKey = "name"; ui.sortAscending = true; ui.panelVisible = false
        pathField.text = ""
    }
}
