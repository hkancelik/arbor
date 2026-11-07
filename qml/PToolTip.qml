import QtQuick
import QtQuick.Controls.Basic

ToolTip {
    id: tt
    delay: 550
    timeout: 6000
    padding: 7
    leftPadding: 10
    rightPadding: 10
    contentItem: Text {
        textFormat: Text.PlainText
        text: tt.text
        color: Theme.text
        font.pixelSize: Theme.fsSmall
    }
    // ipucu yer paylaşımında yaşar (contentItem'in atası değil); arkası ana içerik olduğundan bulanıklık açılabilir.
    // Yalnızca görünürken: kapalı ipucu (her düğmede bir tane) yakalamayı tutmasın
    background: GlassPanel {
        radius: 10
        fill: Theme.menuFill
        shadow: false
        backdrop: tt.visible && ApplicationWindow.window ? ApplicationWindow.window.contentItem : null
    }
}
