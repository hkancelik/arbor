import QtQuick
import QtQuick.Controls.Basic

ScrollBar {
    id: sb
    minimumSize: 0.06
    padding: 2
    contentItem: Rectangle {
        implicitWidth: sb.hovered || sb.pressed ? 8 : 5
        implicitHeight: implicitWidth
        radius: width / 2
        color: sb.pressed ? Theme.dim : Theme.faint
        opacity: sb.active || sb.hovered ? 0.85 : 0.0
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        Behavior on implicitWidth { NumberAnimation { duration: Theme.fast } }
    }
    background: null
}
