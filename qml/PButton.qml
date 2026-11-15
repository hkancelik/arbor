import QtQuick
import QtQuick.Controls.Basic

Button {
    id: b
    property bool primary: false
    property bool danger: false
    // ekran okuyucu düğmeyi metniyle okur; metin tek başına anlaşılmıyorsa accessibleName verilir
    property string accessibleName: ""
    property string accessibleDescription: ""
    Accessible.role: Accessible.Button
    Accessible.name: accessibleName !== "" ? accessibleName : text
    Accessible.description: accessibleDescription
    // klavye: Boşluk'a ek olarak Enter ve Return de odaktaki düğmeye basar (iletişim pencerelerinde beklenen)
    Keys.onReturnPressed: (event) => { if (b.enabled) b.clicked(); else event.accepted = false }
    Keys.onEnterPressed: (event) => { if (b.enabled) b.clicked(); else event.accepted = false }
    hoverEnabled: true
    padding: 0
    leftPadding: 14
    rightPadding: 14
    implicitHeight: 32
    font.pixelSize: Theme.fs

    contentItem: Text {
        textFormat: Text.PlainText
        text: b.text
        font: b.font
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        color: b.danger ? Theme.dangerText : b.primary ? Theme.onPrimary : Theme.text
        opacity: b.enabled ? 1 : 0.4
    }
    background: Rectangle {
        objectName: "bg"
        radius: Theme.rControl
        color: b.danger ? (b.down ? Qt.darker(Theme.danger, 1.15) : Theme.danger)
             : b.primary ? (b.down ? Qt.darker(Theme.primary, 1.15) : b.hovered ? Qt.lighter(Theme.primary, 1.08) : Theme.primary)
             : b.down ? Theme.press : b.hovered ? Theme.hover : Theme.field
        border.width: b.primary || b.danger ? 0 : 1
        border.color: Theme.glassEdge
        Behavior on color { ColorAnimation { duration: Theme.dur(Theme.fast) } }

        // odak halkası: kenarı boyamaz, 3 px dışa yayılan yumuşak ışık
        Rectangle {
            anchors.fill: parent
            anchors.margins: -3
            radius: parent.radius + 3
            color: "transparent"
            border.width: 3
            border.color: Theme.focus
            opacity: b.visualFocus ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.fast) } }
        }
        // iç ışık: üstte 1 px; birincilde beyaz %25, normalde cam ışığı
        Rectangle {
            x: Math.max(1, parent.radius * 0.6)
            y: 1
            width: Math.max(0, parent.width - 2 * x)
            height: 1
            color: b.primary || b.danger ? Qt.rgba(1, 1, 1, 0.25) : Theme.glassHi
        }
    }
}
