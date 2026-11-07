import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Süren bir iş için sağ altta ilerleme kartı. source: FileOps (kopyalama/taşıma/silme) ya da Converter (dönüştürme).
Rectangle {
    id: card
    property var source: FileOps
    readonly property bool unknown: source.indeterminate === true
    visible: shown
    property bool shown: false
    width: 300
    height: col.implicitHeight + 24
    radius: Theme.rCard + 2
    color: Theme.raised
    border.color: Theme.line

    // kısa işlerde kart hiç görünmesin
    Timer { id: delay; interval: 400; onTriggered: card.shown = card.source.busy }
    Connections {
        target: card.source
        function onBusyChanged() { if (card.source.busy) delay.restart(); else card.shown = false }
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
                text: card.source.jobTitle
                font.pixelSize: Theme.fs
                font.weight: Font.DemiBold
                color: Theme.text
                elide: Text.ElideRight
            }
            Text {
                textFormat: Text.PlainText
                text: card.unknown ? "" : Math.round(card.source.progress * 100) + "%"
                font.pixelSize: Theme.fsSmall
                font.features: { "tnum": 1 }
                color: Theme.dim
            }
        }
        Rectangle {
            Layout.fillWidth: true
            height: 4; radius: 2
            color: Theme.line
            clip: true
            Rectangle {
                visible: !card.unknown
                width: parent.width * card.source.progress
                height: parent.height; radius: 2
                color: Theme.accent
                Behavior on width { NumberAnimation { duration: Theme.dur(120) } }
            }
            // süresi bilinmeyen iş (ör. LibreOffice): kayan bir parça
            Rectangle {
                id: slider
                visible: card.unknown
                width: parent.width * 0.3
                height: parent.height; radius: 2
                color: Theme.accent
                NumberAnimation on x {
                    running: card.unknown && card.visible
                    from: -slider.width; to: slider.parent.width
                    duration: 1100; loops: Animation.Infinite
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: card.source.progressLabel
                elide: Text.ElideMiddle
                font.pixelSize: Theme.fsSmall
                color: Theme.faint
            }
            Text {
                textFormat: Text.PlainText
                text: qsTr("Durdur")
                font.pixelSize: Theme.fsSmall
                color: stopMa.containsMouse ? Theme.danger : Theme.dim
                MouseArea { id: stopMa; anchors.fill: parent; anchors.margins: -6; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: card.source.cancel() }
            }
        }
    }
}
