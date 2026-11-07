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
    // arkasındaki katman (Main.qml içerik sütunu): cam bunu bulanıklaştırır; ata olmamalı
    property Item backdrop: null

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

    GlassPanel {
        id: pill
        objectName: "toastPill"
        opacity: 0
        visible: opacity > 0
        width: Math.min(row.implicitWidth + 32, toast.parent ? toast.parent.width - 40 : 600)
        height: 42
        radius: 14
        fill: Theme.menuFill
        edge: toast.isError ? Theme.danger : Theme.glassEdge
        backdrop: toast.backdrop
        Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.normal) } }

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
                color: Theme.text
                font.pixelSize: Theme.fs
            }
            // "Geri al": kabarık küçük düğme (rowSel dolgu, üstte iç ışık)
            Rectangle {
                visible: toast.canUndo && FileOps.canUndo
                implicitWidth: undoText.implicitWidth + 22
                implicitHeight: 26
                radius: 9
                color: Theme.rowSel
                Rectangle { x: 6; y: 1; width: parent.width - 12; height: 1; color: Theme.glassHi }
                Text {
                    id: undoText
                    anchors.centerIn: parent
                    textFormat: Text.PlainText
                    text: qsTr("Geri al")
                    font.pixelSize: Theme.fs
                    font.weight: Font.DemiBold
                    color: Theme.text
                }
                MouseArea {
                    anchors.fill: parent
                    anchors.margins: -4
                    cursorShape: Qt.PointingHandCursor
                    onClicked: { FileOps.undo(); pill.opacity = 0 }
                }
            }
        }
    }
}
