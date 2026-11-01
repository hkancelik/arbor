import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

MenuItem {
    id: it
    property bool danger: false
    readonly property string keysText: action && action.keys !== undefined ? action.keys : ""

    height: visible ? implicitHeight : 0
    implicitHeight: 30
    leftPadding: 9
    rightPadding: 10
    hoverEnabled: true

    indicator: null
    arrow: Text {
        textFormat: Text.PlainText
        visible: it.subMenu !== null
        x: it.width - width - 10
        anchors.verticalCenter: parent.verticalCenter
        text: "›"
        color: Theme.dim
        font.pixelSize: 16
    }

    contentItem: RowLayout {
        spacing: 10
        Item {
            Layout.preferredWidth: 16
            Layout.preferredHeight: 16
            Image {
                anchors.fill: parent
                visible: !it.checkable && it.icon.name !== ""
                source: it.icon.name ? "image://icon/" + it.icon.name : ""
                sourceSize: Qt.size(32, 32)
                opacity: it.enabled ? 1 : 0.35
            }
            Rectangle {
                visible: it.checkable
                anchors.centerIn: parent
                width: 14; height: 14; radius: 4
                color: it.checked ? Theme.accent : "transparent"
                border.color: it.checked ? Theme.accent : Theme.faint
                Text {
                    textFormat: Text.PlainText
                    anchors.centerIn: parent
                    visible: it.checked
                    text: "✓"
                    color: Theme.onAccent
                    font.pixelSize: 10
                    font.bold: true
                }
            }
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: it.text
            elide: Text.ElideRight
            font.pixelSize: Theme.fs
            color: !it.enabled ? Theme.faint : it.danger ? Theme.danger : Theme.text
        }
        Text {
            textFormat: Text.PlainText
            visible: it.keysText !== ""
            text: it.keysText
            font.pixelSize: Theme.fsSmall
            color: Theme.faint
            Layout.rightMargin: it.subMenu ? 12 : 0
        }
    }

    background: Rectangle {
        radius: Theme.rControl
        color: it.highlighted && it.enabled ? (it.danger ? Theme.tint(Theme.danger, 0.14) : Theme.selection) : "transparent"
    }
}
