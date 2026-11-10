import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Sağ tık → Dönüştür → Ayarlarla dönüştür…: biçim, boyut, kalite, sayfa aralığı ve hedef klasör.
// Değerler arka uçta (convert_formats.clean_options) sabit kümelere indirgenir; buradaki yalnızca öneridir.
Popup {
    id: dlg
    property var paths: []
    property var info: ({ targets: [], merge: "" })
    property string fmt: ""
    property string otherPath: ""
    readonly property var current: {
        for (var i = 0; i < info.targets.length; i++) if (info.targets[i].format === fmt) return info.targets[i]
        return null
    }
    readonly property var opts: current ? current.options : []

    function start(p, inf, other) {
        paths = p
        info = inf
        otherPath = other || ""
        fmt = inf.targets.length ? inf.targets[0].format : ""
        size.value = "0"
        quality.value = "medium"
        first.text = "1"
        last.text = ""
        destField.text = p.length ? FileOps.parentOf(p[0]) : ""
        open()
    }
    function accept() {
        if (!fmt) return
        var o = { size: parseInt(size.value), quality: quality.value, dest: destField.text.trim() }
        if (opts.indexOf("pages") >= 0) {
            o.first = parseInt(first.text) || 1
            o.last = parseInt(last.text) || (o.first + 299)
        }
        var p = paths
        close()
        Converter.convert(p, fmt, o)
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: 480
    modal: true
    focus: true
    padding: 22
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    component Label: Text {
        textFormat: Text.PlainText
        font.pixelSize: Theme.fsSmall
        font.weight: Font.DemiBold
        color: Theme.dim
    }

    contentItem: ColumnLayout {
        spacing: 14
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: dlg.paths.length === 1 ? qsTr("“%1” dönüştür").arg(FileOps.baseName(dlg.paths[0])) : qsTr("%n dosyayı dönüştür", "", dlg.paths.length)
            elide: Text.ElideMiddle
            font.pixelSize: Theme.fsLead + 1
            font.weight: Font.DemiBold
            color: Theme.text
        }

        Label { text: qsTr("Biçim") }
        Flow {
            Layout.fillWidth: true
            spacing: 6
            Repeater {
                model: dlg.info.targets
                delegate: AbstractButton {
                    id: chip
                    required property var modelData
                    readonly property bool on: dlg.fmt === modelData.format
                    implicitHeight: 28
                    implicitWidth: chipText.implicitWidth + 22
                    hoverEnabled: true
                    onClicked: dlg.fmt = modelData.format
                    background: Rectangle {
                        radius: Theme.rControl
                        color: chip.on ? Theme.accent : chip.hovered ? Theme.hover : Theme.field
                    }
                    contentItem: Text {
                        id: chipText
                        textFormat: Text.PlainText
                        text: chip.modelData.label
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        font.pixelSize: Theme.fsSmall
                        color: chip.on ? Theme.onAccent : Theme.text
                    }
                }
            }
        }

        Label { text: qsTr("En uzun kenar (piksel)"); visible: dlg.opts.indexOf("size") >= 0 }
        Segmented {
            accessibleName: qsTr("En uzun kenar (piksel)")
            id: size
            visible: dlg.opts.indexOf("size") >= 0
            options: [{ value: "0", label: qsTr("Özgün") }, { value: "3840", label: "3840" }, { value: "2560", label: "2560" },
                      { value: "1920", label: "1920" }, { value: "1280", label: "1280" }, { value: "800", label: "800" }]
        }

        Label { text: qsTr("Kalite"); visible: dlg.opts.indexOf("quality") >= 0 }
        Segmented {
            accessibleName: qsTr("Kalite")
            id: quality
            visible: dlg.opts.indexOf("quality") >= 0
            options: [{ value: "low", label: qsTr("Küçük dosya") }, { value: "medium", label: qsTr("Dengeli") }, { value: "high", label: qsTr("Yüksek kalite") }]
        }

        Label { text: qsTr("Sayfalar (en çok 300)"); visible: dlg.opts.indexOf("pages") >= 0 }
        RowLayout {
            visible: dlg.opts.indexOf("pages") >= 0
            spacing: 8
            PTextField { id: first; Layout.preferredWidth: 80; validator: IntValidator { bottom: 1; top: 100000 } }
            Text { textFormat: Text.PlainText; text: "–"; color: Theme.dim }
            PTextField { id: last; Layout.preferredWidth: 80; placeholderText: "son"; validator: IntValidator { bottom: 1; top: 100000 } }
        }

        Label { text: qsTr("Hedef klasör") }
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            PTextField { id: destField; Layout.fillWidth: true; Keys.onReturnPressed: dlg.accept(); Keys.onEnterPressed: dlg.accept() }
            PButton { text: qsTr("Diğer bölme"); visible: dlg.otherPath !== ""; onClicked: destField.text = dlg.otherPath }
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            visible: dlg.fmt === "mkv"
            text: qsTr("MKV yeniden kodlamadan yalnızca kabı değiştirir; boyut ve kalite uygulanmaz.")
            wrapMode: Text.Wrap
            font.pixelSize: Theme.fsSmall
            color: Theme.faint
        }

        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            PButton { text: qsTr("Vazgeç"); onClicked: dlg.close() }
            PButton { primary: true; text: qsTr("Dönüştür"); enabled: dlg.fmt !== "" && destField.text.trim() !== ""; onClicked: dlg.accept() }
        }
    }
}
