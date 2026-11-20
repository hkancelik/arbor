import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Çıkarılabilir belleği biçimlendirme: dosya sistemi ve etiket seçilir, sonra ayrıca onay istenir.
Popup {
    id: dlg
    property string device
    property string driveName
    property string fstype: "vfat"
    signal chosen(string device, string fstype, string label, string driveName)

    function start(dev, name, label) {
        device = dev; driveName = name; fstype = "vfat"
        field.text = label || ""
        open()
        field.forceActiveFocus()
    }
    readonly property int maxLabel: fstype === "vfat" ? 11 : fstype === "exfat" ? 15 : 16

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: 440
    modal: true
    focus: true
    padding: 22
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    contentItem: ColumnLayout {
        spacing: 12
        Keys.onEscapePressed: dlg.close()
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; wrapMode: Text.Wrap; text: qsTr("“%1” biçimlendir").arg(dlg.driveName)
               font.pixelSize: Theme.fsLead + 1; font.weight: Font.DemiBold; color: Theme.text }
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: Theme.fs; color: Theme.dim
               text: qsTr("Dosya sistemi") }
        Segmented {
            accessibleName: qsTr("Dosya sistemi")
            value: dlg.fstype
            options: [{ value: "vfat", label: "FAT32" }, { value: "exfat", label: "exFAT" }, { value: "ext4", label: "ext4" }]
            onPicked: (v) => dlg.fstype = v
        }
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: Theme.fs - 1; color: Theme.dim; lineHeight: 1.1
               text: dlg.fstype === "vfat" ? qsTr("Her yerde çalışır (Windows, Mac, TV, araç); tek dosya en çok 4 GB.")
                   : dlg.fstype === "exfat" ? qsTr("Windows, Mac ve Linux'ta çalışır; büyük dosyalara izin verir.")
                   : qsTr("Yalnızca Linux için; izinleri korur.") }
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; font.pixelSize: Theme.fs; color: Theme.dim; text: qsTr("Etiket (isteğe bağlı)") }
        PTextField {
            id: field
            Layout.fillWidth: true
            maximumLength: dlg.maxLabel
            placeholderText: qsTr("En çok %1 karakter").arg(dlg.maxLabel)
        }
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: Theme.fs; color: Theme.danger
               text: qsTr("Bellekteki tüm dosyalar silinir. Bu geri alınamaz.") }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            PButton { text: qsTr("Vazgeç"); onClicked: dlg.close() }
            PButton {
                danger: true
                text: qsTr("Devam…")
                onClicked: { var d = dlg.device, f = dlg.fstype, l = field.text.trim(), n = dlg.driveName; dlg.close(); dlg.chosen(d, f, l, n) }
            }
        }
    }
}
