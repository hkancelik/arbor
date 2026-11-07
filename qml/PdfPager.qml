import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// PDF sayfa göstergesi: ‹ 3 / 42 ›. Göstergeye tıklayınca sayfa numarası yazılıp Enter ile atlanır.
Item {
    id: pg
    property int pages: 0
    property int page: 1
    property bool compact: false         // ayrıntı panelinde küçük
    property bool editing: false
    signal step(int delta)
    signal jump(int n)
    signal finished()                    // yazma bitti: odağı sahibi geri alır

    implicitWidth: row.implicitWidth
    implicitHeight: row.implicitHeight

    function edit() {
        if (pages < 2) return
        field.text = String(page)
        editing = true
        field.forceActiveFocus()
        field.selectAll()
    }
    function finish(apply) {
        if (!editing) return
        editing = false
        var n = parseInt(field.text)
        if (apply && n >= 1 && n <= pages) pg.jump(n)
        pg.finished()
    }

    RowLayout {
        id: row
        anchors.fill: parent
        spacing: pg.compact ? 0 : 2
        IconButton {
            implicitWidth: pg.compact ? 26 : 32; implicitHeight: implicitWidth
            iconName: "go-previous"; tip: qsTr("Önceki sayfa"); keys: pg.compact ? "" : "PgUp"
            enabled: pg.page > 1
            onClicked: pg.step(-1)
        }
        Item {
            implicitWidth: Math.max(label.implicitWidth, 64) + 8
            implicitHeight: pg.compact ? 26 : 32
            Text {
                id: label
                anchors.centerIn: parent
                visible: !pg.editing
                textFormat: Text.PlainText
                text: pg.page + " / " + pg.pages
                font.pixelSize: pg.compact ? Theme.fsSmall : Theme.fs
                color: labelMa.containsMouse ? Theme.accent : Theme.text
            }
            MouseArea {
                id: labelMa
                anchors.fill: parent
                visible: !pg.editing
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: pg.edit()
            }
            PTextField {
                id: field
                anchors.centerIn: parent
                width: 64; implicitHeight: 26
                visible: pg.editing
                horizontalAlignment: TextInput.AlignHCenter
                validator: IntValidator { bottom: 1; top: Math.max(1, pg.pages) }
                Keys.onReturnPressed: pg.finish(true)
                Keys.onEnterPressed: pg.finish(true)
                Keys.onEscapePressed: (e) => { pg.finish(false); e.accepted = true }
                onActiveFocusChanged: if (!activeFocus) pg.finish(false)
            }
        }
        IconButton {
            implicitWidth: pg.compact ? 26 : 32; implicitHeight: implicitWidth
            iconName: "go-next"; tip: qsTr("Sonraki sayfa"); keys: pg.compact ? "" : "PgDn"
            enabled: pg.page < pg.pages
            onClicked: pg.step(1)
        }
    }
}
