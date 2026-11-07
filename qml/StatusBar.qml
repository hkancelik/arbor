import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Durum satırı: çizgisiz ve saydam, zemin üstünde durur
Item {
    id: st
    property var view
    property int iconSize
    property string viewMode
    signal iconSizeRequested(int size)
    readonly property var fm: view ? view.model : null
    property var vol: ({})

    implicitHeight: 34

    Timer {
        interval: 5000; repeat: true; running: true; triggeredOnStart: true
        onTriggered: st.vol = st.fm ? FileOps.volume(st.fm.path) : {}
    }
    Connections { target: st.fm; function onPathChanged() { st.vol = FileOps.volume(st.fm.path) } }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 18
        anchors.rightMargin: 18
        anchors.bottomMargin: 4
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
            Image { width: 12; height: 12; sourceSize: Qt.size(24, 24); source: Theme.icon("zoom-out"); anchors.verticalCenter: parent.verticalCenter; opacity: 0.7 }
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
                    radius: 1.5
                    color: Theme.line
                    Rectangle { width: zoom.visualPosition * parent.width; height: parent.height; radius: 1.5; color: Theme.tint(Theme.text, 0.6) }
                }
                // cam topuz: Grafit'te kırık beyaz, Süt'te beyaz, Renkli cam'da vurgu; altta yumuşak gölge, üstte iç ışık
                handle: Item {
                    x: zoom.leftPadding + zoom.visualPosition * (zoom.availableWidth - width)
                    y: zoom.topPadding + zoom.availableHeight / 2 - height / 2
                    width: 13; height: 13
                    Rectangle { x: -2; y: -1; width: 17; height: 17; radius: 8.5; color: Theme.glassDrop; opacity: 0.45 }
                    Rectangle { x: -1; y: 0; width: 15; height: 15; radius: 7.5; color: Theme.glassDrop }
                    Rectangle {
                        anchors.fill: parent
                        radius: 6.5
                        color: Theme.themeName === "renk" ? Theme.accent : Theme.themeName === "sut" ? "#FFFFFF" : "#F2F2F2"
                        Rectangle { x: 4; y: 1; width: 5; height: 1; radius: 0.5; color: Qt.rgba(1, 1, 1, 0.6) }
                        // basılıyken hafifçe kararır: topuzun tutulduğu belli olsun
                        Rectangle { anchors.fill: parent; radius: parent.radius; color: Qt.rgba(0, 0, 0, 0.12); visible: zoom.pressed }
                    }
                }
            }
            Image { width: 14; height: 14; sourceSize: Qt.size(28, 28); source: Theme.icon("zoom-in"); anchors.verticalCenter: parent.verticalCenter; opacity: 0.7 }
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
