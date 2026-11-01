import QtQuick
import QtQuick.Controls.Basic

ToolTip {
    id: tt
    delay: 550
    timeout: 6000
    padding: 7
    leftPadding: 10
    rightPadding: 10
    contentItem: Text {
        textFormat: Text.PlainText
        text: tt.text
        color: Theme.text
        font.pixelSize: Theme.fsSmall
    }
    background: Rectangle {
        color: Theme.raised
        radius: Theme.rControl
        border.color: Theme.line
    }
}
