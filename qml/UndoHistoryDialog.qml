import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// İşlem geçmişi: son işlemler en yeniden eskiye. Bir satır seçilince en yeniden o satıra kadar (o dahil)
// sırayla geri alınır; araya girenler atlanmaz. Bir adımda öğe atlanırsa zincir durur (ileti toast'ta çıkar).
Popup {
    id: dlg
    property var rows: []
    property int picked: 0

    function refresh() {
        rows = FileOps.undoHistory()
        picked = Math.max(0, Math.min(picked, rows.length - 1))
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(640, parent.width - 60)
    height: Math.min(520, parent.height - 60)
    modal: true
    focus: true
    padding: 22
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.dur(120) } }
    onAboutToShow: { picked = 0; refresh() }
    onOpened: list.forceActiveFocus()
    Connections { target: FileOps; function onUndoChanged() { if (dlg.visible) dlg.refresh() } }

    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    ConfirmDialog { id: clearConfirm }

    contentItem: ColumnLayout {
        spacing: 10
        Text {
            textFormat: Text.PlainText
            text: qsTr("İşlem geçmişi")
            font.pixelSize: Theme.fsTitle
            font.weight: Font.DemiBold
            color: Theme.text
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            font.pixelSize: Theme.fsSmall
            color: Theme.faint
            text: qsTr("Bir işlemi seçince en yeniden o işleme kadar hepsi sırayla geri alınır. Dosya sonradan değiştiyse ona dokunulmaz.")
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.line }

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: dlg.rows
            currentIndex: dlg.picked
            boundsBehavior: Flickable.StopAtBounds
            highlightMoveDuration: 0
            ScrollBar.vertical: PScrollBar {}
            Keys.onDownPressed: dlg.picked = Math.min(dlg.rows.length - 1, dlg.picked + 1)
            Keys.onUpPressed: dlg.picked = Math.max(0, dlg.picked - 1)

            Text {
                anchors.centerIn: parent
                visible: dlg.rows.length === 0
                textFormat: Text.PlainText
                text: qsTr("Geri alınabilecek işlem yok")
                font.pixelSize: Theme.fs
                color: Theme.faint
            }

            delegate: Rectangle {
                id: row
                required property var modelData
                required property int index
                width: list.width
                height: 48
                radius: Theme.rControl
                // seçili satır ve ondan yenileri (geri alınacaklar) vurgulanır
                color: index === dlg.picked ? Theme.selection
                     : index < dlg.picked ? Theme.hover
                     : ma.containsMouse ? Theme.hover : "transparent"
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 12
                    anchors.rightMargin: 12
                    spacing: 12
                    Text {
                        textFormat: Text.PlainText
                        Layout.preferredWidth: 96
                        text: row.modelData.when
                        elide: Text.ElideRight
                        font.pixelSize: Theme.fsSmall
                        color: Theme.faint
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: row.modelData.kind + " · " + qsTr("%n öğe", "", row.modelData.count)
                            elide: Text.ElideRight
                            font.pixelSize: Theme.fs
                            color: Theme.text
                        }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: row.modelData.desc
                            elide: Text.ElideMiddle
                            font.pixelSize: Theme.fsSmall
                            color: Theme.dim
                        }
                    }
                    Text {
                        textFormat: Text.PlainText
                        visible: !row.modelData.saved
                        text: qsTr("yalnızca bu oturum")
                        font.pixelSize: Theme.fsSmall
                        color: Theme.faint
                    }
                }
                MouseArea {
                    id: ma
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: { dlg.picked = row.index; list.forceActiveFocus() }
                }
            }
        }

        RowLayout {
            Layout.topMargin: 6
            spacing: 8
            PButton {
                text: qsTr("Geçmişi temizle")
                enabled: dlg.rows.length > 0
                onClicked: clearConfirm.ask(qsTr("Geçmiş temizlensin mi?"),
                                            qsTr("Geri alma geçmişi silinir; dosyalarınıza dokunulmaz. Bu işlem geri alınamaz."),
                                            qsTr("Temizle"), function () { FileOps.clearUndoHistory() })
            }
            Item { Layout.fillWidth: true }
            PButton { text: qsTr("Kapat"); onClicked: dlg.close() }
            PButton {
                primary: true
                enabled: dlg.rows.length > 0
                text: qsTr("Seçiliye kadar geri al (%n)", "", dlg.picked + 1)
                onClicked: FileOps.undoTo(dlg.rows[dlg.picked].index)
            }
        }
    }
}
