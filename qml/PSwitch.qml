import QtQuick
import QtQuick.Controls.Basic

// Açık/kapalı anahtarı (38 × 22): açıkken zemin ana renk, topuz onun üstündeki yazı rengi.
// Metni yok; etiketini yanındaki satır taşır.
AbstractButton {
    id: sw
    checkable: true
    // metni olmadığından ekran okuyucu için ad kullanıldığı yerde verilir (satırın başlığı)
    property string accessibleName: ""
    Accessible.role: Accessible.CheckBox
    Accessible.name: accessibleName
    Accessible.checkable: true
    Accessible.checked: sw.checked
    implicitWidth: 38
    implicitHeight: 22
    hoverEnabled: true
    focusPolicy: Qt.TabFocus
    padding: 0

    background: Rectangle {
        objectName: "track"
        radius: height / 2
        color: sw.checked ? Theme.primary : Theme.press
        border.width: sw.checked ? 0 : 1
        border.color: Theme.glassEdge
        Behavior on color { ColorAnimation { duration: Theme.dur(Theme.fast) } }
        // klavye odağı: kenarın 2 px dışında halka
        Rectangle {
            visible: sw.visualFocus
            anchors.fill: parent
            anchors.margins: -3
            radius: height / 2
            color: "transparent"
            border.width: 2
            border.color: Theme.focus
        }
    }
    contentItem: Item {
        Rectangle {
            objectName: "knob"
            width: 16; height: 16; radius: 8
            y: 3
            x: sw.checked ? sw.width - width - 3 : 3
            color: sw.checked ? Theme.onPrimary : Theme.switchKnob
            border.width: Theme.dark ? 0 : 1
            border.color: Theme.line
            Behavior on x { NumberAnimation { duration: Theme.dur(Theme.normal); easing.type: Easing.OutCubic } }
            Behavior on color { ColorAnimation { duration: Theme.dur(Theme.fast) } }
        }
    }
}
