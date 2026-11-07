import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Arama kutusunun altındaki yardım: bozuk süzgeç uyarısı, yazılan süzgece göre öneriler, boşken söz dizimi örneği.
// Odağı kutudan almaz; öneriye tıklayınca yazılan belirteç onunla değişir.
Popup {
    id: pop
    required property Item field
    property bool attempted: false          // Enter'a basıldı: uyarı hemen gösterilir
    readonly property string text: field.text
    readonly property string problem: (attempted || /\s$/.test(text)) ? Searches.problem(text) : ""
    readonly property var suggestions: field.activeFocus ? Searches.suggest(text) : []
    readonly property bool showExample: field.activeFocus && text === ""
    onTextChanged: attempted = false

    function accept(s) {
        var done = s.insert.slice(-1) !== ":"
        field.text = field.text.slice(0, s.start) + s.insert + (done ? " " : "")
        field.cursorPosition = field.text.length
        field.forceActiveFocus()
    }
    function acceptFirst() {
        if (suggestions.length === 0) return false
        accept(suggestions[0])
        return true
    }

    parent: field
    y: field.height + 4
    width: Math.max(field.width, 300)
    visible: field.activeFocus && (problem !== "" || suggestions.length > 0 || showExample)
    closePolicy: Popup.NoAutoClose
    focus: false
    padding: 6
    background: Rectangle { color: Theme.raised; radius: 10; border.color: Theme.line }

    contentItem: ColumnLayout {
        spacing: 2
        Text {
            visible: pop.problem !== ""
            Layout.fillWidth: true
            Layout.margins: 4
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            text: pop.problem
            font.pixelSize: Theme.fsSmall
            color: Theme.danger
        }
        Repeater {
            model: pop.suggestions
            delegate: Rectangle {
                id: row
                required property var modelData
                Layout.fillWidth: true
                implicitHeight: 28
                radius: 7
                color: rowMa.containsMouse ? Theme.hover : "transparent"
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 8
                    anchors.rightMargin: 8
                    spacing: 10
                    Text { textFormat: Text.PlainText; text: row.modelData.label; font.pixelSize: Theme.fs; font.weight: Font.DemiBold; color: Theme.text }
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: row.modelData.hint; elide: Text.ElideRight; font.pixelSize: Theme.fsSmall; color: Theme.dim }
                }
                MouseArea { id: rowMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: pop.accept(row.modelData) }
            }
        }
        Text {
            visible: pop.suggestions.length > 0
            Layout.margins: 4
            textFormat: Text.PlainText
            text: qsTr("Tab: ilk öneriyi kullan")
            font.pixelSize: 11
            color: Theme.faint
        }
        Text {
            visible: pop.showExample
            Layout.fillWidth: true
            Layout.margins: 4
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            text: qsTr("Süzgeçler: tür:video   boyut:>100M   tarih:<7d   uzantı:pdf   etiket:iş\nMetinle birleşir: tatil tür:resim boyut:>1M")
            font.pixelSize: Theme.fsSmall
            color: Theme.dim
        }
    }
}
