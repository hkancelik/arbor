import QtQuick
import QtQuick.Controls.Basic

Button {
    id: b
    property bool primary: false
    property bool danger: false
    hoverEnabled: true
    padding: 0
    leftPadding: 14
    rightPadding: 14
    implicitHeight: 32
    font.pixelSize: Theme.fs

    contentItem: Text {
        textFormat: Text.PlainText
        text: b.text
        font: b.font
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        color: b.primary || b.danger ? (b.danger ? "white" : Theme.onAccent) : Theme.text
        opacity: b.enabled ? 1 : 0.4
    }
    background: Rectangle {
        radius: Theme.rControl
        color: b.danger ? (b.down ? Qt.darker(Theme.danger, 1.15) : Theme.danger)
             : b.primary ? (b.down ? Qt.darker(Theme.accent, 1.15) : b.hovered ? Qt.lighter(Theme.accent, 1.08) : Theme.accent)
             : b.down ? Theme.press : b.hovered ? Theme.hover : Theme.field
        border.color: b.visualFocus ? Theme.accent : "transparent"
        border.width: 2
    }
}
