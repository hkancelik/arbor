import QtQuick
import QtQuick.Controls.Basic

// Metin seçenekli küçük segment denetimi. options: [{ value, label }]
Rectangle {
    id: seg
    property var options: []
    property string value
    signal picked(string value)
    // ekran okuyucu için seçim grubunun adı ("Görünüm kipi"); seçenekler sekme olarak okunur
    property string accessibleName: ""
    Accessible.role: Accessible.PageTabList
    Accessible.name: accessibleName
    Accessible.focusable: true

    // klavye: grup Tab ile odaklanır, sol/sağ ok seçimi değiştirir (uçlarda durur)
    activeFocusOnTab: true
    function step(d) {
        var i = -1
        for (var k = 0; k < options.length; k++) if (options[k].value === value) i = k
        var n = Math.max(0, Math.min(options.length - 1, i + d))
        if (n !== i && options.length > 0) { value = options[n].value; picked(options[n].value) }
    }
    Keys.onLeftPressed: step(-1)
    Keys.onRightPressed: step(1)
    Rectangle {
        objectName: "focusRing"
        visible: seg.activeFocus
        anchors.fill: parent
        anchors.margins: -3
        radius: parent.radius + 3
        color: "transparent"
        border.width: 2
        border.color: Theme.focus
    }

    implicitWidth: row.implicitWidth + 4
    implicitHeight: 30
    radius: Theme.rControl
    color: Theme.field
    border.width: 1
    border.color: Theme.glassEdge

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
                Accessible.role: Accessible.PageTab
                Accessible.name: modelData.label
                Accessible.selectable: true
                Accessible.selected: b.on
                implicitHeight: 26
                implicitWidth: lbl.implicitWidth + 22
                hoverEnabled: true
                focusPolicy: Qt.NoFocus
                onClicked: { seg.value = modelData.value; seg.picked(modelData.value) }
                background: Item {
                    // seçili parça: hafif gölge altta, dolgu üstte, 1 px iç ışık
                    Rectangle {
                        visible: b.on
                        anchors.fill: parent
                        anchors.topMargin: 1
                        radius: Theme.rControl - 1
                        color: Theme.glassDrop
                        opacity: 0.5
                    }
                    Rectangle {
                        anchors.fill: parent
                        radius: Theme.rControl - 1
                        color: b.on ? Theme.rowSel : b.hovered ? Theme.hover : "transparent"
                        Behavior on color { ColorAnimation { duration: Theme.dur(Theme.fast) } }
                    }
                    Rectangle {
                        visible: b.on
                        x: Math.max(1, (Theme.rControl - 1) * 0.6)
                        y: 1
                        width: Math.max(0, parent.width - 2 * x)
                        height: 1
                        color: Theme.glassHi
                    }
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
