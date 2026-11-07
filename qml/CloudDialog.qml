import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// rclone ile bulut hesabı ekler: servis seçilir, oturum tarayıcıda açılır.
Popup {
    id: dlg
    property string kind: "drive"
    property var kinds: []
    readonly property string kindLabel: {
        for (var i = 0; i < kinds.length; i++) if (kinds[i].value === kind) return kinds[i].label
        return ""
    }
    readonly property string nameError: Cloud.validateName(name.text)

    function start() {
        kinds = Cloud.kinds()
        kind = "drive"
        name.text = kindLabel.replace(/ /g, "")
        open()
        if (Cloud.available) name.forceActiveFocus()
    }
    function accept() {
        if (!Cloud.available || nameError || Cloud.adding) return
        Cloud.add(name.text, kind)
    }

    Connections {
        target: Cloud
        function onAdded(n) { dlg.close() }
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(500, parent.width - 40)
    modal: true
    focus: true
    padding: 22
    closePolicy: Cloud.adding ? Popup.NoAutoClose : (Popup.CloseOnEscape | Popup.CloseOnPressOutside)
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    contentItem: ColumnLayout {
        spacing: 12
        Text { textFormat: Text.PlainText; text: qsTr("Bulut hesabı ekle"); font.pixelSize: Theme.fsLead + 1; font.weight: Font.DemiBold; color: Theme.text }

        // rclone kurulu değilse yalnızca kurulum yönergesi
        ColumnLayout {
            visible: !Cloud.available
            Layout.fillWidth: true
            spacing: 10
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: qsTr("Bulut hesapları rclone ile bağlanır. Önce rclone paketini kurun:")
                font.pixelSize: Theme.fs
                color: Theme.dim
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 36
                radius: Theme.rControl
                color: Theme.field
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 12
                    anchors.rightMargin: 4
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: "sudo pacman -S rclone"; font.family: "monospace"; font.pixelSize: Theme.fs; color: Theme.text }
                    IconButton { iconName: "edit-copy"; tip: qsTr("Kopyala"); onClicked: FileOps.copyText("sudo pacman -S rclone") }
                }
            }
        }

        ColumnLayout {
            visible: Cloud.available
            Layout.fillWidth: true
            spacing: 12
            GridLayout {
                Layout.fillWidth: true
                columns: 3
                columnSpacing: 8
                rowSpacing: 8
                Repeater {
                    model: dlg.kinds
                    delegate: AbstractButton {
                        id: kb
                        required property var modelData
                        readonly property bool on: dlg.kind === modelData.value
                        Layout.fillWidth: true
                        implicitHeight: 44
                        enabled: !Cloud.adding
                        hoverEnabled: true
                        onClicked: {
                            var wasDefault = name.text === dlg.kindLabel.replace(/ /g, "") || name.text === ""
                            dlg.kind = modelData.value
                            if (wasDefault) name.text = modelData.label.replace(/ /g, "")
                        }
                        background: Rectangle {
                            radius: Theme.rControl
                            color: kb.on ? Theme.tint(Theme.accent, 0.18) : kb.hovered ? Theme.hover : Theme.field
                            border.color: kb.on ? Theme.accent : "transparent"
                        }
                        contentItem: RowLayout {
                            spacing: 8
                            Item { Layout.preferredWidth: 2 }
                            Image { Layout.preferredWidth: 22; Layout.preferredHeight: 22; sourceSize: Qt.size(44, 44); source: "image://icon/" + kb.modelData.icon }
                            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: kb.modelData.label; elide: Text.ElideRight; font.pixelSize: Theme.fs; color: Theme.text }
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Text { textFormat: Text.PlainText; text: qsTr("Ad"); font.pixelSize: Theme.fsSmall; color: Theme.dim }
                PTextField {
                    id: name
                    Layout.fillWidth: true
                    enabled: !Cloud.adding
                    placeholderText: qsTr("kenar çubuğunda görünecek ad")
                    Keys.onReturnPressed: dlg.accept()
                }
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                visible: name.text !== "" && dlg.nameError !== ""
                text: dlg.nameError
                font.pixelSize: Theme.fsSmall
                color: Theme.danger
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: Cloud.adding
                      ? qsTr("Tarayıcıda %1 oturum açma sayfası açıldı. Erişime izin verdiğinizde hesap bağlanacak.").arg(dlg.kindLabel)
                      : qsTr("Oturum tarayıcınızda açılır; parolanız Arbor'a gelmez. Dosyalar açıldıkça indirilir ve önbellekte tutulur.")
                font.pixelSize: Theme.fsSmall
                color: Cloud.adding ? Theme.text : Theme.faint
            }
            Text {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                visible: !Cloud.adding
                text: qsTr("<a href='#'>S3, MEGA, WebDAV ve diğer servisler için gelişmiş kurulum…</a>")
                textFormat: Text.StyledText
                linkColor: Theme.accent
                font.pixelSize: Theme.fsSmall
                onLinkActivated: { Cloud.configureInTerminal(); dlg.close() }
                MouseArea { anchors.fill: parent; acceptedButtons: Qt.NoButton; cursorShape: Qt.PointingHandCursor }
            }
        }

        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            PButton { text: Cloud.adding ? qsTr("İptal") : qsTr("Kapat"); onClicked: { if (Cloud.adding) Cloud.cancelAdd(); else dlg.close() } }
            PButton {
                visible: Cloud.available
                primary: true
                text: Cloud.adding ? qsTr("Bekleniyor…") : qsTr("Tarayıcıda oturum aç")
                enabled: !Cloud.adding && dlg.nameError === ""
                onClicked: dlg.accept()
            }
        }
    }
}
