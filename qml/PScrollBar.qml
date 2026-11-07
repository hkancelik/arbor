import QtQuick
import QtQuick.Controls.Basic

ScrollBar {
    id: sb
    minimumSize: 0.06
    padding: 2
    contentItem: Rectangle {
        implicitWidth: sb.hovered || sb.pressed ? 9 : 6
        implicitHeight: implicitWidth
        radius: width / 2
        color: Theme.tint(Theme.dim, 0.5)
        // yalnızca kaydırırken ya da üzerine gelince görünür
        opacity: sb.active || sb.hovered || sb.pressed ? 1.0 : 0.0
        Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.normal) } }
        Behavior on implicitWidth { NumberAnimation { duration: Theme.dur(Theme.fast) } }
    }
    background: null
}
