import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Tek satırlık metin isteyen genel pencere.
Popup {
    id: dlg
    property string title
    property string okText: qsTr("Tamam")
    property var onAccept: null

    function ask(t, placeholder, ok, initial, cb) {
        title = t
        field.placeholderText = placeholder
        okText = ok
        field.text = initial || ""
        onAccept = cb
        open()
        field.forceActiveFocus()
        field.selectAll()
    }
    function accept() {
        if (!field.text.trim()) return
        var cb = onAccept, v = field.text.trim()
        close()
        if (cb) cb(v)
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: 400
    modal: true
    focus: true
    padding: 22
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    contentItem: ColumnLayout {
        spacing: 14
        Keys.onEscapePressed: dlg.close()
        Keys.onReturnPressed: dlg.accept()
        Keys.onEnterPressed: dlg.accept()
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: dlg.title; wrapMode: Text.Wrap; font.pixelSize: Theme.fsLead + 1; font.weight: Font.DemiBold; color: Theme.text }
        PTextField {
            id: field
            Layout.fillWidth: true
            Keys.onReturnPressed: dlg.accept()
            Keys.onEnterPressed: dlg.accept()
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            PButton { text: qsTr("Vazgeç"); onClicked: dlg.close() }
            PButton { primary: true; text: dlg.okText; enabled: field.text.trim() !== ""; onClicked: dlg.accept() }
        }
    }
}
