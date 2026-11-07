import QtQuick
import QtQuick.Controls.Basic

Menu {
    id: m
    padding: 6
    implicitWidth: 248
    // menü pencere yer paylaşımında yaşar (içeriğin atası değil); arkası ana içerik olduğundan bulanıklık açılabilir.
    // Yalnızca görünürken: kapalı menü yakalamayı tutup her karede ana içeriği boşuna kopyalamasın
    property Item backdrop: m.visible && ApplicationWindow.window ? ApplicationWindow.window.contentItem : null
    delegate: PMenuItem {}
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.dur(90) } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Theme.dur(70) } }
    background: GlassPanel {
        implicitWidth: 248
        radius: 14
        fill: Theme.menuFill
        backdrop: m.backdrop
    }
}
