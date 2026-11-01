import QtQuick
import QtQuick.Controls.Basic

Menu {
    id: m
    padding: 5
    implicitWidth: 248
    delegate: PMenuItem {}
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 90 } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 70 } }
    background: Rectangle {
        implicitWidth: 248
        color: Theme.raised
        radius: 11
        border.color: Theme.line
    }
}
