import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Pusula

// Süren kopyalama/taşıma/silme işi için sağ altta ilerleme kartı.
Rectangle {
    id: card
    visible: shown
    property bool shown: false
    width: 300
    height: col.implicitHeight + 24
    radius: Theme.rCard + 2
    color: Theme.raised
    border.color: Theme.line

    // kısa işlerde kart hiç görünmesin
    Timer { id: delay; interval: 400; onTriggered: card.shown = FileOps.busy }
    Connections {
        target: FileOps
        function onBusyChanged() { if (FileOps.busy) delay.restart(); else card.shown = false }
    }

    ColumnLayout {
        id: col
        x: 14; y: 12
        width: parent.width - 28
        spacing: 8
        RowLayout {
            Layout.fillWidth: true
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: FileOps.jobTitle
                font.pixelSize: Theme.fs
                font.weight: Font.DemiBold
                color: Theme.text
                elide: Text.ElideRight
            }
            Text {
                textFormat: Text.PlainText
                text: Math.round(FileOps.progress * 100) + "%"
                font.pixelSize: Theme.fsSmall
                font.features: { "tnum": 1 }
                color: Theme.dim
            }
        }
        Rectangle {
            Layout.fillWidth: true
            height: 4; radius: 2
            color: Theme.line
            Rectangle {
                width: parent.width * FileOps.progress
                height: parent.height; radius: 2
                color: Theme.accent
                Behavior on width { NumberAnimation { duration: 120 } }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: FileOps.progressLabel
                elide: Text.ElideMiddle
                font.pixelSize: Theme.fsSmall
                color: Theme.faint
            }
            Text {
                textFormat: Text.PlainText
                text: "Durdur"
                font.pixelSize: Theme.fsSmall
                color: stopMa.containsMouse ? Theme.danger : Theme.dim
                MouseArea { id: stopMa; anchors.fill: parent; anchors.margins: -6; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: FileOps.cancel() }
            }
        }
    }
}
