import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Birden çok öğeyi kalıpla ya da bul-değiştir ile, canlı önizlemeyle yeniden adlandırır.
Popup {
    id: dlg
    property var paths: []
    property var preview: []
    property string mode: "template"
    property string caseMode: ""
    readonly property int changed: preview.filter(function (r) { return r.new !== r.old }).length
    readonly property bool hasError: preview.some(function (r) { return r.error !== "" })

    function start(p) {
        paths = p
        mode = "template"
        caseMode = ""
        tpl.text = "{ad}"
        find.text = ""
        repl.text = ""
        startNum.text = "1"
        open()
        tpl.forceActiveFocus()
        tpl.selectAll()
        refresh()
    }
    function opts() {
        return { mode: mode, template: tpl.text, start: parseInt(startNum.text) || 1, pad: padBox.checked ? String(paths.length).length : 0,
                 find: find.text, replace: repl.text, regex: regex.checked, case: matchCase.checked,
                 keepExt: keepExt.checked, caseMode: caseMode }
    }
    function refresh() { if (opened || visible) preview = FileOps.batchPreview(paths, opts()) }
    function apply() {
        if (hasError || changed === 0) return
        var err = FileOps.batchRename(paths, opts())
        if (err) errText.text = err
        else close()
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(640, parent.width - 40)
    height: Math.min(600, parent.height - 40)
    modal: true
    focus: true
    padding: 22
    closePolicy: Popup.CloseOnEscape
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }
    onClosed: errText.text = ""

    contentItem: ColumnLayout {
        spacing: 12
        // odak hangi denetimde olursa olsun: Esc vazgeçer, Enter/Return birincil eylemi (yeniden adlandır) çalıştırır
        Keys.onEscapePressed: dlg.close()
        Keys.onReturnPressed: dlg.apply()
        Keys.onEnterPressed: dlg.apply()
        RowLayout {
            Layout.fillWidth: true
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: qsTr("%n öğeyi yeniden adlandır", "", dlg.paths.length)
                font.pixelSize: Theme.fsLead + 1
                font.weight: Font.DemiBold
                color: Theme.text
            }
            Segmented {
                accessibleName: qsTr("Adlandırma yöntemi")
                options: [{ value: "template", label: qsTr("Kalıp") }, { value: "replace", label: qsTr("Bul ve değiştir") }]
                value: dlg.mode
                onPicked: (v) => { dlg.mode = v; dlg.refresh(); (v === "template" ? tpl : find).forceActiveFocus() }
            }
        }

        // kalıp
        ColumnLayout {
            visible: dlg.mode === "template"
            Layout.fillWidth: true
            spacing: 8
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                PTextField {
                    id: tpl
                    Layout.fillWidth: true
                    placeholderText: qsTr("Örnek: Tatil {n}")
                    onTextChanged: dlg.refresh()
                    Keys.onReturnPressed: dlg.apply()
                }
                Text { textFormat: Text.PlainText; text: qsTr("Başlangıç"); font.pixelSize: Theme.fsSmall; color: Theme.dim }
                PTextField {
                    id: startNum
                    Layout.preferredWidth: 64
                    text: "1"
                    validator: IntValidator { bottom: 0; top: 999999 }
                    onTextChanged: dlg.refresh()
                }
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: qsTr("{ad} eski ad, {n} sıra numarası, {tarih} değiştirilme tarihi")
                font.pixelSize: Theme.fsSmall
                color: Theme.faint
            }
        }

        // bul ve değiştir
        ColumnLayout {
            visible: dlg.mode === "replace"
            Layout.fillWidth: true
            spacing: 8
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                PTextField { id: find; Layout.fillWidth: true; placeholderText: qsTr("Bul"); onTextChanged: dlg.refresh(); Keys.onReturnPressed: dlg.apply() }
                PTextField { id: repl; Layout.fillWidth: true; placeholderText: qsTr("Yerine yaz"); onTextChanged: dlg.refresh(); Keys.onReturnPressed: dlg.apply() }
            }
            RowLayout {
                spacing: 18
                PCheckBox { id: regex; text: qsTr("Düzenli ifade"); onToggled: dlg.refresh() }
                PCheckBox { id: matchCase; text: qsTr("Büyük/küçük harfe duyarlı"); onToggled: dlg.refresh() }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 18
            PCheckBox { id: keepExt; text: qsTr("Uzantıyı koru"); checked: true; onToggled: dlg.refresh() }
            PCheckBox { id: padBox; visible: dlg.mode === "template"; text: qsTr("Numaraları sıfırla doldur"); checked: true; onToggled: dlg.refresh() }
            Item { Layout.fillWidth: true }
            Segmented {
                accessibleName: qsTr("Büyük/küçük harf")
                options: [{ value: "", label: "Aa" }, { value: "lower", label: "aa" }, { value: "upper", label: "AA" }, { value: "title", label: qsTr("Baş Harf") }]
                value: dlg.caseMode
                onPicked: (v) => { dlg.caseMode = v; dlg.refresh() }
            }
        }

        // önizleme
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: Theme.rCard
            color: Theme.field
            ListView {
                id: pv
                anchors.fill: parent
                anchors.margins: 6
                clip: true
                model: dlg.preview
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: PScrollBar {}
                delegate: Item {
                    required property var modelData
                    width: pv.width
                    height: modelData.error ? 44 : 28
                    RowLayout {
                        x: 8
                        width: parent.width - 16
                        height: 28
                        spacing: 10
                        Text {
                            textFormat: Text.PlainText
                            Layout.preferredWidth: (parent.width - 30) / 2
                            text: modelData.old
                            elide: Text.ElideMiddle
                            font.pixelSize: Theme.fsSmall + 1
                            color: modelData.new === modelData.old ? Theme.faint : Theme.dim
                        }
                        Text { textFormat: Text.PlainText; text: "→"; color: Theme.faint; font.pixelSize: Theme.fsSmall }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: modelData.new
                            elide: Text.ElideMiddle
                            font.pixelSize: Theme.fsSmall + 1
                            font.weight: modelData.new !== modelData.old ? Font.DemiBold : Font.Normal
                            color: modelData.error ? Theme.danger : modelData.new === modelData.old ? Theme.faint : Theme.text
                        }
                    }
                    Text {
                        textFormat: Text.PlainText
                        visible: modelData.error !== ""
                        x: parent.width / 2 + 14
                        y: 26
                        text: modelData.error
                        font.pixelSize: 11
                        color: Theme.danger
                    }
                }
            }
        }

        Text { textFormat: Text.PlainText; id: errText; visible: text !== ""; color: Theme.danger; font.pixelSize: Theme.fsSmall; Layout.fillWidth: true; wrapMode: Text.Wrap }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: dlg.hasError ? qsTr("Kırmızı işaretli adları düzeltin") : qsTr("%n öğenin adı değişecek", "", dlg.changed)
                font.pixelSize: Theme.fsSmall
                color: dlg.hasError ? Theme.danger : Theme.dim
            }
            PButton { text: qsTr("Vazgeç"); onClicked: dlg.close() }
            PButton {
                primary: true
                enabled: !dlg.hasError && dlg.changed > 0
                text: qsTr("Yeniden adlandır")
                onClicked: dlg.apply()
            }
        }
    }
}
