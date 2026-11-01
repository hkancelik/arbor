import QtQuick
import QtQuick.Controls.Basic

AbstractButton {
    id: b
    property string iconName
    property string tip
    property string keys
    property bool active: false
    property int iconSize: 16

    implicitWidth: 32
    implicitHeight: 32
    hoverEnabled: true
    focusPolicy: Qt.NoFocus

    background: Rectangle {
        radius: Theme.rControl
        color: b.down ? Theme.press
             : b.active ? Theme.tint(Theme.accent, Theme.dark ? 0.22 : 0.14)
             : b.hovered ? Theme.hover : "transparent"
        Behavior on color { ColorAnimation { duration: Theme.fast } }
    }
    contentItem: Item {
        Image {
            anchors.centerIn: parent
            width: b.iconSize
            height: b.iconSize
            sourceSize: Qt.size(b.iconSize * 2, b.iconSize * 2)
            source: b.iconName ? "image://icon/" + b.iconName : ""
            opacity: b.enabled ? 1 : 0.3
        }
    }

    PToolTip {
        visible: b.hovered && b.tip !== ""
        text: b.keys ? b.tip + "   " + b.keys : b.tip
    }
}
