import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: ts
    property var model
    property int current
    property var titles: []
    signal activated(int index)
    signal closeRequested(int index)
    signal newRequested()

    implicitHeight: 38
    color: Theme.canvas
    Accessible.role: Accessible.PageTabList
    Accessible.name: qsTr("Sekmeler")

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 10
        anchors.rightMargin: 10
        spacing: 4

        Repeater {
            model: ts.model
            delegate: Rectangle {
                id: tab
                required property int index
                readonly property bool isCurrent: ts.current === index
                readonly property string title: ts.titles[tab.index] || ""
                Accessible.role: Accessible.PageTab
                Accessible.name: title
                Accessible.selectable: true
                Accessible.selected: isCurrent
                Accessible.onPressAction: ts.activated(tab.index)
                Layout.fillWidth: true
                Layout.maximumWidth: 230
                Layout.preferredHeight: 28
                radius: 10
                color: isCurrent ? Theme.rowSel : tabMa.containsMouse ? Theme.hover : "transparent"
                // etkin sekme cam hap: üst kenarında iç ışık
                Rectangle { visible: tab.isCurrent; x: 8; y: 1; width: parent.width - 16; height: 1; color: Theme.glassHi }

                Text {
                    textFormat: Text.PlainText
                    anchors.left: parent.left
                    anchors.right: closeBtn.left
                    anchors.leftMargin: 12
                    anchors.rightMargin: 4
                    anchors.verticalCenter: parent.verticalCenter
                    text: tab.title
                    elide: Text.ElideRight
                    font.pixelSize: Theme.fsSmall + 1
                    font.weight: tab.isCurrent ? Font.DemiBold : Font.Normal
                    color: tab.isCurrent ? Theme.text : Theme.dim
                }
                MouseArea {
                    id: tabMa
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.MiddleButton
                    onClicked: (m) => m.button === Qt.MiddleButton ? ts.closeRequested(tab.index) : ts.activated(tab.index)
                }
                IconButton {
                    id: closeBtn
                    anchors.right: parent.right
                    anchors.rightMargin: 3
                    anchors.verticalCenter: parent.verticalCenter
                    implicitWidth: 22
                    implicitHeight: 22
                    iconSize: 12
                    iconName: "window-close|tab-close"
                    accessibleName: qsTr("Sekmeyi kapat: %1").arg(tab.title)
                    opacity: tab.isCurrent || tabMa.containsMouse || hovered ? 1 : 0
                    onClicked: ts.closeRequested(tab.index)
                }
            }
        }
        IconButton { iconName: "list-add|tab-new"; tip: qsTr("Yeni sekme"); keys: "Ctrl+T"; implicitWidth: 28; implicitHeight: 28; onClicked: ts.newRequested() }
        Item { Layout.fillWidth: true }
    }
}
