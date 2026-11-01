import QtQuick

// Git durumu için simgenin köşesinde küçük renkli rozet.
Rectangle {
    id: b
    property string status
    property bool small: false
    visible: status !== "" && status !== "ignored"
    width: small ? 9 : 13
    height: width
    radius: width / 2
    color: Theme.gitColor(status)
    border.color: Theme.canvas
    border.width: small ? 1.5 : 2
    Text {
        textFormat: Text.PlainText
        visible: !b.small
        anchors.centerIn: parent
        text: b.status === "new" ? "+" : b.status === "conflict" ? "!" : ""
        color: Theme.canvas
        font.pixelSize: 9
        font.bold: true
    }
    PToolTip { visible: hov.containsMouse; text: Theme.gitLabel(b.status) }
    MouseArea { id: hov; anchors.fill: parent; anchors.margins: -2; hoverEnabled: true; acceptedButtons: Qt.NoButton }
}
