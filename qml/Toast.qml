import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Alt ortada kısa bildirim; geri alınabilir işlemlerde "Geri al" düğmesi taşır.
Item {
    id: toast
    property string text
    property bool canUndo: false
    property bool isError: false

    function show(msg, undo, error) {
        text = msg
        canUndo = undo === true
        isError = error === true
        pill.opacity = 1
        hide.interval = isError ? 7000 : canUndo ? 6000 : 2800
        hide.restart()
    }

    width: pill.width
    height: pill.height

    Timer { id: hide; onTriggered: pill.opacity = 0 }

    Rectangle {
        id: pill
        opacity: 0
        visible: opacity > 0
        width: Math.min(row.implicitWidth + 32, toast.parent ? toast.parent.width - 40 : 600)
        height: 42
        radius: 21
        color: Theme.dark ? "#2F333C" : "#262A33"
        border.color: toast.isError ? Theme.danger : "transparent"
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }

        MouseArea { anchors.fill: parent; hoverEnabled: true; onContainsMouseChanged: containsMouse ? hide.stop() : hide.restart() }

        RowLayout {
            id: row
            anchors.centerIn: parent
            width: parent.width - 32
            spacing: 14
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: toast.text
                elide: Text.ElideRight
                color: "#F1F2F5"
                font.pixelSize: Theme.fs
            }
            Text {
                textFormat: Text.PlainText
                visible: toast.canUndo && FileOps.canUndo
                text: qsTr("Geri al")
                font.pixelSize: Theme.fs
                font.weight: Font.DemiBold
                color: Qt.lighter(Theme.accent, 1.35)
                MouseArea {
                    anchors.fill: parent
                    anchors.margins: -8
                    cursorShape: Qt.PointingHandCursor
                    onClicked: { FileOps.undo(); pill.opacity = 0 }
                }
            }
        }
    }
}
