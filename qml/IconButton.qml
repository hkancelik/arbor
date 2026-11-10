import QtQuick
import QtQuick.Controls.Basic

AbstractButton {
    id: b
    property string iconName
    property string tip
    property string keys
    property bool active: false
    property int iconSize: 16
    // simge okunamaz: ad ipucundan (tip) gelir; ipucu yoksa accessibleName verilir. Kısayol açıklamadadır
    property string accessibleName: ""
    Accessible.role: Accessible.Button
    Accessible.name: accessibleName !== "" ? accessibleName : tip
    Accessible.description: keys

    implicitWidth: 32
    implicitHeight: 32
    hoverEnabled: true
    focusPolicy: Qt.NoFocus

    background: Rectangle {
        radius: Theme.rControl
        color: b.down ? Theme.press
             : b.active ? Theme.rowSel
             : b.hovered ? Theme.hover : "transparent"
        Behavior on color { ColorAnimation { duration: Theme.dur(Theme.fast) } }
        // etkin düğmede üst ışık çizgisi (seçili cam parça gibi)
        Rectangle {
            visible: b.active
            x: Math.max(1, parent.radius * 0.6)
            y: 1
            width: Math.max(0, parent.width - 2 * x)
            height: 1
            color: Theme.glassHi
        }
    }
    contentItem: Item {
        Image {
            anchors.centerIn: parent
            width: b.iconSize
            height: b.iconSize
            sourceSize: Qt.size(b.iconSize * 2, b.iconSize * 2)
            source: b.iconName ? Theme.icon(b.iconName) : ""
            opacity: b.enabled ? 1 : 0.3
        }
    }

    PToolTip {
        visible: b.hovered && b.tip !== ""
        text: b.keys ? b.tip + "   " + b.keys : b.tip
    }
}
