import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

Rectangle {
    id: st
    property var view
    property int iconSize
    property string viewMode
    signal iconSizeRequested(int size)
    readonly property var fm: view ? view.model : null
    property var vol: ({})

    implicitHeight: 30
    color: Theme.canvas

    Timer {
        interval: 5000; repeat: true; running: true; triggeredOnStart: true
        onTriggered: st.vol = st.fm ? FileOps.volume(st.fm.path) : {}
    }
    Connections { target: st.fm; function onPathChanged() { st.vol = FileOps.volume(st.fm.path) } }

    Rectangle { width: parent.width; height: 1; color: Theme.line }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 16
        anchors.rightMargin: 14
        spacing: 14

        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            elide: Text.ElideRight
            font.pixelSize: Theme.fsSmall
            color: Theme.dim
            text: {
                if (!st.fm) return ""
                var s = st.fm.stats, n = st.fm.selectionCount
                if (n > 0) {
                    var si = st.fm.selectionInfo
                    return qsTr("%1 / %2 öğe seçili").arg(n).arg(s.count) + (si.files > 0 ? ", " + si.sizeText : "")
                }
                var parts = []
                if (s.dirs) parts.push(qsTr("%n klasör", "", s.dirs))
                if (s.files) parts.push(qsTr("%n dosya (%1)", "", s.files).arg(s.sizeText))
                var hidden = st.fm.totalCount - s.count
                var t = parts.length ? parts.join(", ") : qsTr("Boş")
                if (st.fm.filterText && !st.fm.searching) t = qsTr("Süzgeç: %1").arg(t)
                else if (hidden > 0 && !st.fm.searching) t += qsTr(", %n gizli", "", hidden)
                return t
            }
        }

        Row {
            visible: st.viewMode === "grid" || st.viewMode === "media"
            spacing: 8
            Image { width: 12; height: 12; sourceSize: Qt.size(24, 24); source: "image://icon/zoom-out"; anchors.verticalCenter: parent.verticalCenter; opacity: 0.7 }
            Slider {
                id: zoom
                width: 110
                from: 32; to: 192; stepSize: 8
                value: st.iconSize
                onMoved: st.iconSizeRequested(value)
                anchors.verticalCenter: parent.verticalCenter
                background: Rectangle {
                    x: zoom.leftPadding
                    y: zoom.topPadding + zoom.availableHeight / 2 - height / 2
                    width: zoom.availableWidth
                    height: 3
                    radius: 2
                    color: Theme.line
                    Rectangle { width: zoom.visualPosition * parent.width; height: parent.height; radius: 2; color: Theme.accent }
                }
                handle: Rectangle {
                    x: zoom.leftPadding + zoom.visualPosition * (zoom.availableWidth - width)
                    y: zoom.topPadding + zoom.availableHeight / 2 - height / 2
                    width: 12; height: 12; radius: 6
                    color: zoom.pressed ? Theme.accent : Theme.raised
                    border.color: Theme.accent
                    border.width: 1.5
                }
            }
            Image { width: 14; height: 14; sourceSize: Qt.size(28, 28); source: "image://icon/zoom-in"; anchors.verticalCenter: parent.verticalCenter; opacity: 0.7 }
        }

        Row {
            visible: st.vol.total !== undefined
            spacing: 8
            Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("%1 boş").arg(st.vol.free || "")
                font.pixelSize: Theme.fsSmall
                color: Theme.dim
            }
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 64; height: 4; radius: 2
                color: Theme.line
                Rectangle {
                    width: parent.width * (st.vol.used || 0)
                    height: parent.height
                    radius: 2
                    color: (st.vol.used || 0) > 0.9 ? Theme.danger : Theme.faint
                }
            }
        }
    }
}
