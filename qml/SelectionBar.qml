import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Seçim varken görünümün altında yüzen eylem çubuğu: sık kullanılan işlemler tek tıkla.
Item {
    id: sb
    property var model
    property var actions: []
    readonly property int count: model ? model.selectionCount : 0
    readonly property bool shown: count > 0

    width: pill.width
    height: pill.height

    Rectangle {
        // yumuşak gölge
        anchors.fill: pill
        anchors.margins: -1
        anchors.topMargin: 3
        anchors.bottomMargin: -5
        radius: pill.radius + 2
        color: Theme.shadow
        opacity: pill.opacity * 0.6
        visible: pill.visible
    }

    Rectangle {
        id: pill
        width: row.implicitWidth + 20
        height: 44
        radius: 22
        color: Theme.raised
        border.color: Theme.line
        opacity: sb.shown ? 1 : 0
        visible: opacity > 0
        transform: Translate { y: sb.shown ? 0 : 12; Behavior on y { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } } }
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }

        RowLayout {
            id: row
            anchors.centerIn: parent
            spacing: 2

            Rectangle {
                Layout.leftMargin: 2
                implicitWidth: countText.implicitWidth + 16
                implicitHeight: 26
                radius: 13
                color: Theme.tint(Theme.accent, Theme.dark ? 0.25 : 0.14)
                Text {
                    id: countText
                    anchors.centerIn: parent
                    textFormat: Text.PlainText
                    text: qsTr("%1 seçili").arg(sb.count)
                    font.pixelSize: Theme.fsSmall
                    font.weight: Font.DemiBold
                    color: Theme.text
                }
            }
            Text {
                textFormat: Text.PlainText
                Layout.leftMargin: 6
                Layout.rightMargin: 6
                visible: text !== ""
                text: sb.model && sb.model.selectionInfo.files > 0 ? sb.model.selectionInfo.sizeText : ""
                font.pixelSize: Theme.fsSmall
                color: Theme.dim
            }

            Rectangle { implicitWidth: 1; implicitHeight: 20; color: Theme.line; Layout.leftMargin: 4; Layout.rightMargin: 4 }

            Repeater {
                model: sb.actions
                delegate: IconButton {
                    required property var modelData
                    visible: modelData.enabled
                    iconName: modelData.icon.name
                    tip: modelData.text
                    keys: modelData.keys || ""
                    onClicked: modelData.trigger()
                }
            }

            Rectangle { implicitWidth: 1; implicitHeight: 20; color: Theme.line; Layout.leftMargin: 4; Layout.rightMargin: 4 }

            IconButton {
                iconName: "dialog-close|window-close"
                tip: qsTr("Seçimi kaldır")
                keys: "Esc"
                onClicked: sb.model.clearSelection()
            }
        }
    }
}
