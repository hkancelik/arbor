import QtQuick
import QtQuick.Controls.Basic

CheckBox {
    id: cb
    Accessible.role: Accessible.CheckBox
    Accessible.name: text
    Accessible.checkable: true
    Accessible.checked: cb.checked
    font.pixelSize: Theme.fs
    padding: 0
    indicator: Rectangle {
        objectName: "bg"
        x: 0
        anchors.verticalCenter: parent.verticalCenter
        width: 16; height: 16; radius: 4
        color: cb.checked ? Theme.primary : "transparent"
        border.color: cb.checked ? Theme.primary : Theme.faint
        Behavior on color { ColorAnimation { duration: Theme.dur(Theme.fast) } }
        // klavye odağı: kutunun 3 px dışında halka
        Rectangle {
            objectName: "focusRing"
            visible: cb.visualFocus
            anchors.fill: parent
            anchors.margins: -3
            radius: parent.radius + 3
            color: "transparent"
            border.width: 2
            border.color: Theme.focus
        }
        Text { textFormat: Text.PlainText; anchors.centerIn: parent; visible: cb.checked; text: "✓"; color: Theme.onPrimary; font.pixelSize: 11; font.bold: true }
    }
    contentItem: Text {
        textFormat: Text.PlainText
        leftPadding: 24
        text: cb.text
        font: cb.font
        color: Theme.text
        verticalAlignment: Text.AlignVCenter
    }
}
