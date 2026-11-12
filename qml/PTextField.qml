import QtQuick
import QtQuick.Controls.Basic

TextField {
    id: f
    property string iconName
    // düz: dolgu ve kenar yok (cam kapsülün içinde; kapsül zaten zemin)
    property bool flat: false
    // ekran okuyucu için ad: yer tutucu metin; yer tutucu bir örnekse ("ör. 10") accessibleName verilir
    property string accessibleName: ""
    Accessible.role: Accessible.EditableText
    Accessible.name: accessibleName !== "" ? accessibleName : placeholderText
    implicitHeight: 32
    leftPadding: iconName ? 32 : 10
    rightPadding: 10
    font.pixelSize: Theme.fs
    color: Theme.text
    placeholderTextColor: Theme.faint
    selectionColor: Theme.tint(Theme.accent, 0.35)
    selectedTextColor: Theme.text
    selectByMouse: true

    background: Rectangle {
        radius: Theme.rControl
        color: f.flat ? "transparent" : Theme.field
        border.width: f.flat ? 0 : 1
        border.color: Theme.glassEdge
        // odakta kenar değil, 3 px dışa yayılan yumuşak ışık
        Rectangle {
            anchors.fill: parent
            anchors.margins: -3
            radius: parent.radius + 3
            color: "transparent"
            border.width: 3
            border.color: Theme.focus
            opacity: f.activeFocus ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.fast) } }
        }
        Image {
            visible: f.iconName !== ""
            x: 10
            anchors.verticalCenter: parent.verticalCenter
            width: 15; height: 15
            sourceSize: Qt.size(30, 30)
            source: f.iconName ? Theme.icon(f.iconName) : ""
            opacity: 0.7
        }
    }
}
