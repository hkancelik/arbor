import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// F4: gerçek gömülü terminal. Klasör görünümüyle iki yönlü eşlenir: görünüm değişince kabuk oraya `cd` yapar,
// kabukta `cd` yazılınca görünüm de o klasöre geçer.
Rectangle {
    id: cp
    property var view
    readonly property string cwd: view ? view.path : FileOps.homePath()
    signal closeRequested()

    function focusInput() { term.forceActiveFocus() }

    color: Theme.canvas

    onVisibleChanged: if (visible) ensureStarted()
    onCwdChanged: if (visible) term.syncTo(cwd)
    Component.onCompleted: if (visible) ensureStarted()
    Component.onDestruction: term.shutdown()
    function ensureStarted() { if (!term.running) term.start(cwd) }

    Rectangle { width: parent.width; height: 1; color: Theme.line; z: 2 }

    ColumnLayout {
        anchors.fill: parent
        anchors.topMargin: 1
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 14
            Layout.rightMargin: 6
            Layout.preferredHeight: 30
            spacing: 8
            Text { textFormat: Text.PlainText; text: qsTr("Terminal"); font.pixelSize: Theme.fsSmall; font.weight: Font.DemiBold; color: Theme.dim }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: note !== "" ? note : term.title !== "" ? term.title : qsTr("Ctrl+Shift+C/V kopyala/yapıştır · Ctrl +/− yazı boyutu")
                property string note: ""
                font.pixelSize: 11
                color: note !== "" ? Theme.danger : Theme.faint
                elide: Text.ElideRight
                Timer { id: noteTimer; interval: 8000; onTriggered: parent.note = "" }
                Connections { target: term; function onNotice(m) { noteLabel.note = m; noteTimer.restart() } }
                id: noteLabel
            }
            IconButton { iconName: "utilities-terminal"; tip: qsTr("Konsole'da aç"); keys: "Shift+F4"; implicitWidth: 26; implicitHeight: 26; iconSize: 14; onClicked: FileOps.openTerminal(cp.cwd) }
            IconButton { iconName: "window-close"; tip: qsTr("Kapat"); keys: "F4"; implicitWidth: 26; implicitHeight: 26; iconSize: 12; onClicked: cp.closeRequested() }
        }

        Terminal {
            id: term
            Component.onCompleted: setFontSize(Config.terminalFont)
            Connections { target: Config; function onChanged() { term.setFontSize(Config.terminalFont) } }
            Layout.fillWidth: true
            Layout.fillHeight: true
            active: cp.visible
            dark: Theme.dark
            background: Theme.canvas
            foreground: Theme.text
            accent: Theme.accent
            focus: true
            // pencere kısayolları (Ctrl+C, Ctrl+D, Ctrl+W, Ctrl+Shift+C…) terminal odaktayken kabuğa gitsin; F4/Shift+F4 Arbor'da kalır
            Keys.onShortcutOverride: (e) => {
                if (e.key === Qt.Key_F4) return
                e.accepted = true
            }
            onCwdChanged: (path) => { if (cp.view && cp.view.path !== path) cp.view.go(path) }
        }
    }
}
