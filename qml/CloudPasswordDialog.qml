import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Bulut yapılandırma parolası: kilidi açar ya da yeni parola belirler.
Popup {
    id: dlg
    property string mode: "unlock"     // "unlock" | "set"
    property string account
    property string error

    function unlock(name) {
        mode = "unlock"; account = name; reset()
    }
    function setNew() {
        mode = "set"; account = ""; reset()
    }
    function reset() {
        pw.text = ""; pw2.text = ""; error = ""
        open()
        pw.forceActiveFocus()
    }
    function accept() {
        if (!pw.text) return
        if (mode === "set") {
            if (pw.text.length < 8) { error = qsTr("Parola en az 8 karakter olmalı"); return }
            if (pw.text !== pw2.text) { error = qsTr("Parolalar aynı değil"); return }
            Cloud.setPassword(pw.text)
        } else {
            Cloud.unlock(pw.text)
        }
    }

    Connections {
        target: Cloud
        enabled: dlg.opened
        function onPasswordFailed(msg) { dlg.error = msg; pw.selectAll(); pw.forceActiveFocus() }
        function onChanged() { if (dlg.mode === "unlock" ? !Cloud.locked : Cloud.encrypted) { dlg.error = ""; dlg.close() } }
    }
    onClosed: { pw.text = ""; pw2.text = ""; if (mode === "unlock" && Cloud.locked) Cloud.cancelUnlock() }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: 400
    modal: true
    focus: true
    padding: 22
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    contentItem: ColumnLayout {
        spacing: 12
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: dlg.mode === "set" ? (Cloud.encrypted ? qsTr("Bulut parolasını değiştir") : qsTr("Bulut hesaplarını parolayla koru"))
                                     : qsTr("“%1” için parola").arg(dlg.account)
            font.pixelSize: Theme.fsLead + 1
            font.weight: Font.DemiBold
            color: Theme.text
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: dlg.mode === "set"
                  ? qsTr("Hesapların erişim anahtarları bu parolayla şifrelenir. Parola yalnızca bir bulut hesabına girerken sorulur ve Arbor kapanınca bağlantılar kesilir. Parolayı unutursanız hesapları yeniden eklemeniz gerekir.")
                  : qsTr("Bulut hesaplarınız parolayla korunuyor. Arbor kapanana kadar yeniden sorulmaz.")
            font.pixelSize: Theme.fsSmall
            color: Theme.faint
        }
        PTextField {
            id: pw
            Layout.fillWidth: true
            echoMode: TextInput.Password
            placeholderText: dlg.mode === "set" ? qsTr("yeni parola") : "parola"
            Keys.onReturnPressed: dlg.mode === "set" ? pw2.forceActiveFocus() : dlg.accept()
            onTextChanged: dlg.error = ""
        }
        PTextField {
            id: pw2
            visible: dlg.mode === "set"
            Layout.fillWidth: true
            echoMode: TextInput.Password
            placeholderText: qsTr("parolayı yineleyin")
            Keys.onReturnPressed: dlg.accept()
            onTextChanged: dlg.error = ""
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            visible: dlg.error !== ""
            text: dlg.error
            font.pixelSize: Theme.fsSmall
            color: Theme.danger
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            PButton { text: qsTr("Vazgeç"); onClicked: dlg.close() }
            PButton { primary: true; text: dlg.mode === "set" ? qsTr("Parolayı ayarla") : qsTr("Kilidi aç"); enabled: pw.text !== ""; onClicked: dlg.accept() }
        }
    }
}
