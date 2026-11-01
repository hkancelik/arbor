import QtQuick
import QtQuick.Controls.Basic

// Metin seçenekli küçük segment denetimi. options: [{ value, label }]
Rectangle {
    id: seg
    property var options: []
    property string value
    signal picked(string value)

    implicitWidth: row.implicitWidth + 4
    implicitHeight: 30
    radius: Theme.rControl
    color: Theme.field

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 2
        Repeater {
            model: seg.options
            delegate: AbstractButton {
                id: b
                required property var modelData
                readonly property bool on: seg.value === modelData.value
                implicitHeight: 26
                implicitWidth: lbl.implicitWidth + 22
                hoverEnabled: true
                focusPolicy: Qt.NoFocus
                onClicked: { seg.value = modelData.value; seg.picked(modelData.value) }
                background: Rectangle {
                    radius: Theme.rControl - 1
                    color: b.on ? Theme.raised : b.hovered ? Theme.hover : "transparent"
                    border.color: b.on ? Theme.line : "transparent"
                }
                contentItem: Text {
                    textFormat: Text.PlainText
                    id: lbl
                    text: b.modelData.label
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    font.pixelSize: Theme.fsSmall + 1
                    font.weight: b.on ? Font.DemiBold : Font.Normal
                    color: b.on ? Theme.text : Theme.dim
                }
            }
        }
    }
}
