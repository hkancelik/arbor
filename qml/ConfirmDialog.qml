import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Popup {
    id: dlg
    property string title
    property string message
    property string confirmText: qsTr("Tamam")
    property bool danger: true
    property var onAccept: null
    property bool focusCancel: false     // Enter yanlışlıkla onaylamasın (ör. güvenilmeyen program)

    function ask(t, m, ok, cb, safe) {
        title = t; message = m; confirmText = ok; onAccept = cb; focusCancel = !!safe
        open()
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: 420
    modal: true
    focus: true
    padding: 22
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.dur(120) } }
    onOpened: (focusCancel ? cancelBtn : okBtn).forceActiveFocus()

    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    contentItem: ColumnLayout {
        spacing: 10
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: dlg.title
            wrapMode: Text.Wrap
            font.pixelSize: Theme.fsLead + 1
            font.weight: Font.DemiBold
            color: Theme.text
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: dlg.message
            wrapMode: Text.Wrap
            font.pixelSize: Theme.fs
            color: Theme.dim
            lineHeight: 1.15
        }
        RowLayout {
            Layout.topMargin: 10
            Layout.alignment: Qt.AlignRight
            spacing: 8
            PButton { id: cancelBtn; text: qsTr("Vazgeç"); onClicked: dlg.close(); Keys.onReturnPressed: clicked() }
            PButton {
                id: okBtn
                text: dlg.confirmText
                danger: dlg.danger
                primary: !dlg.danger
                onClicked: { dlg.close(); if (dlg.onAccept) dlg.onAccept() }
                Keys.onReturnPressed: clicked()
            }
        }
    }
}
