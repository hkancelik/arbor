import QtQuick
import QtQuick.Controls.Basic

TextField {
    id: f
    property string iconName
    implicitHeight: 32
    leftPadding: iconName ? 32 : 10
    rightPadding: 10
    font.pixelSize: Theme.fs
    color: Theme.text
    placeholderTextColor: Theme.faint
    selectionColor: Theme.tint(Theme.accent, 0.45)
    selectedTextColor: Theme.text
    selectByMouse: true

    background: Rectangle {
        radius: Theme.rControl
        color: f.activeFocus ? (Theme.dark ? "#1E2127" : "#FFFFFF") : Theme.field
        border.color: f.activeFocus ? Theme.accent : "transparent"
        border.width: 1.5
        Image {
            visible: f.iconName !== ""
            x: 10
            anchors.verticalCenter: parent.verticalCenter
            width: 15; height: 15
            sourceSize: Qt.size(30, 30)
            source: f.iconName ? "image://icon/" + f.iconName : ""
            opacity: 0.7
        }
    }
}
