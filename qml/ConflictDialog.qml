import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Hedefte aynı adlı öğe olduğunda her çakışma için ne yapılacağını sorar.
Popup {
    id: dlg
    property int jobId: -1
    property string kind
    property var items: []
    property int index: 0
    property var decisions: ({})
    readonly property var cur: items[index] || ({ src: {}, dst: {} })
    readonly property bool bothDirs: cur.src.isDir === true && cur.dst.isDir === true
    readonly property int remaining: items.length - index - 1

    function choose(action) {
        var d = decisions
        var last = applyAll.checked ? items.length : index + 1
        for (var i = index; i < last; i++) d[items[i].name] = action
        decisions = d
        if (last >= items.length) {
            var id = jobId
            jobId = -1
            close()
            FileOps.resolveConflicts(id, decisions)
        } else {
            index = last
        }
    }

    Connections {
        target: FileOps
        function onConflictsFound(id, kind, items) {
            dlg.jobId = id
            dlg.kind = kind
            dlg.items = items
            dlg.index = 0
            dlg.decisions = {}
            applyAll.checked = false
            dlg.open()
        }
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(520, parent.width - 40)
    modal: true
    focus: true
    padding: 22
    closePolicy: Popup.CloseOnEscape
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.dur(120) } }
    onOpened: replaceBtn.forceActiveFocus()
    onClosed: if (jobId !== -1) { FileOps.cancelConflicts(jobId); jobId = -1 }

    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    component Side: Rectangle {
        id: side
        property string label
        property var info
        property bool newer: false
        Layout.fillWidth: true
        implicitHeight: 86
        radius: Theme.rCard
        color: Theme.field
        RowLayout {
            anchors.fill: parent
            anchors.margins: 12
            spacing: 12
            FileIcon {
                size: 56
                iconName: side.info.icon || "arbor-file::|text-x-generic"
                path: side.info.path || ""
                thumbable: side.info.thumbable === true
                mtime: side.info.mtime || 0
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                Text { textFormat: Text.PlainText; text: side.label; font.pixelSize: Theme.fsSmall; font.weight: Font.DemiBold; color: Theme.dim }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: side.info.isDir ? (side.info.children >= 0 ? qsTr("%n öğe", "", side.info.children) : qsTr("Klasör")) : (side.info.size || "")
                    font.pixelSize: Theme.fs; color: Theme.text; elide: Text.ElideRight
                }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: (side.info.modified || "") + (side.newer ? qsTr("  (daha yeni)") : "")
                    font.pixelSize: Theme.fsSmall; color: side.newer ? Theme.accent : Theme.dim; elide: Text.ElideRight
                }
            }
        }
    }

    contentItem: ColumnLayout {
        spacing: 12
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: (dlg.bothDirs ? qsTr("“%1” adında bir klasör burada zaten var") : qsTr("“%1” adında bir öğe burada zaten var")).arg(dlg.cur.name || "")
            wrapMode: Text.WrapAnywhere
            font.pixelSize: Theme.fsLead + 1
            font.weight: Font.DemiBold
            color: Theme.text
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            visible: dlg.items.length > 1
            text: qsTr("%1. çakışma, toplam %2").arg(dlg.index + 1).arg(dlg.items.length)
            font.pixelSize: Theme.fsSmall
            color: Theme.faint
        }
        Side {
            label: dlg.kind === "move" ? qsTr("Taşınan") : qsTr("Kopyalanan")
            info: dlg.cur.src
            newer: (dlg.cur.src.mtime || 0) > (dlg.cur.dst.mtime || 0) + 1
        }
        Side {
            label: qsTr("Buradaki")
            info: dlg.cur.dst
            newer: (dlg.cur.dst.mtime || 0) > (dlg.cur.src.mtime || 0) + 1
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            font.pixelSize: Theme.fsSmall
            color: Theme.dim
            text: dlg.bothDirs ? qsTr("Birleştirirseniz iki klasörün içeriği bir araya gelir; aynı adlı dosyaların eski hâli çöpe taşınır.")
                               : qsTr("Değiştirirseniz buradaki öğe çöpe taşınır, oradan geri alabilirsiniz.")
        }
        CheckBox {
            id: applyAll
            visible: dlg.remaining > 0
            text: qsTr("Kalan %n çakışmaya da uygula", "", dlg.remaining)
            font.pixelSize: Theme.fs
            padding: 0
            indicator: Rectangle {
                x: 0
                anchors.verticalCenter: parent.verticalCenter
                width: 16; height: 16; radius: 4
                color: applyAll.checked ? Theme.accent : "transparent"
                border.color: applyAll.checked ? Theme.accent : Theme.faint
                Text { textFormat: Text.PlainText; anchors.centerIn: parent; visible: applyAll.checked; text: "✓"; color: Theme.onAccent; font.pixelSize: 11; font.bold: true }
            }
            contentItem: Text {
                textFormat: Text.PlainText
                leftPadding: 24
                text: applyAll.text
                font: applyAll.font
                color: Theme.text
                verticalAlignment: Text.AlignVCenter
            }
        }
        RowLayout {
            Layout.topMargin: 6
            Layout.fillWidth: true
            spacing: 8
            PButton { text: qsTr("İptal"); onClicked: dlg.close() }
            Item { Layout.fillWidth: true }
            PButton { text: qsTr("Atla"); onClicked: dlg.choose("skip") }
            PButton { text: qsTr("İkisini de tut"); onClicked: dlg.choose("keep") }
            PButton {
                id: replaceBtn
                primary: true
                text: dlg.bothDirs ? qsTr("Birleştir") : qsTr("Değiştir")
                onClicked: dlg.choose("replace")
                Keys.onReturnPressed: clicked()
            }
        }
    }
}
