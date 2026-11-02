import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Tether

// F4: bulunulan klasörde komut çalıştıran alt panel. `cd` klasör görünümünü de değiştirir.
Rectangle {
    id: cp
    property var view
    readonly property string cwd: view ? view.path : FileOps.homePath()
    property int histIndex: -1
    signal closeRequested()

    function focusInput() { input.forceActiveFocus() }

    color: Theme.sidebar

    Connections {
        target: Shell
        function onOutput(text) {
            var t = out.text + text
            if (t.length > 200000) t = t.slice(t.length - 150000)
            out.text = t
            Qt.callLater(function () { scroll.ScrollBar.vertical.position = 1 - scroll.ScrollBar.vertical.size })
        }
        function onCleared() { out.text = "" }
        function onCdRequested(path) { if (cp.view) cp.view.go(path) }
    }

    Rectangle { width: parent.width; height: 1; color: Theme.line }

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
            Text { textFormat: Text.PlainText; text: "Komut"; font.pixelSize: Theme.fsSmall; font.weight: Font.DemiBold; color: Theme.dim }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: Shell.busy ? "çalışıyor… (Ctrl+C durdurur)" : "Tam ekran programlar (vim, htop) Konsole'da açılır"
                font.pixelSize: 11
                color: Shell.busy ? Theme.accent : Theme.faint
                elide: Text.ElideRight
            }
            IconButton { iconName: "utilities-terminal"; tip: "Konsole'da aç"; keys: "Shift+F4"; implicitWidth: 26; implicitHeight: 26; iconSize: 14; onClicked: FileOps.openTerminal(cp.cwd) }
            IconButton { iconName: "edit-clear-history|edit-clear"; tip: "Temizle"; implicitWidth: 26; implicitHeight: 26; iconSize: 14; onClicked: out.text = "" }
            IconButton { iconName: "window-close"; tip: "Kapat"; keys: "F4"; implicitWidth: 26; implicitHeight: 26; iconSize: 12; onClicked: cp.closeRequested() }
        }

        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            ScrollBar.vertical: PScrollBar {}
            TextArea {
                id: out
                readOnly: true
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.WrapAnywhere
                font.family: "monospace"
                font.pixelSize: 12
                color: Theme.text
                selectByMouse: true
                selectionColor: Theme.tint(Theme.accent, 0.45)
                leftPadding: 14; rightPadding: 14; topPadding: 4; bottomPadding: 4
                background: null
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 14
            Layout.rightMargin: 10
            Layout.bottomMargin: 6
            spacing: 8
            Text {
                textFormat: Text.PlainText
                text: String(cp.cwd).replace(FileOps.homePath(), "~") + " ❯"
                font.family: "monospace"
                font.pixelSize: 12
                color: Theme.accent
                Layout.maximumWidth: cp.width * 0.4
                elide: Text.ElideLeft
            }
            TextField {
                id: input
                Layout.fillWidth: true
                font.family: "monospace"
                font.pixelSize: 12
                color: Theme.text
                placeholderText: Shell.busy ? "programa girdi gönder" : "komut yazın, Enter"
                placeholderTextColor: Theme.faint
                selectByMouse: true
                background: null
                padding: 4
                Keys.onReturnPressed: { Shell.run(text, cp.cwd); text = ""; cp.histIndex = -1 }
                Keys.onEnterPressed: { Shell.run(text, cp.cwd); text = ""; cp.histIndex = -1 }
                Keys.onUpPressed: {
                    var h = Shell.history
                    if (!h.length) return
                    cp.histIndex = cp.histIndex < 0 ? h.length - 1 : Math.max(0, cp.histIndex - 1)
                    text = h[cp.histIndex]
                }
                Keys.onDownPressed: {
                    var h = Shell.history
                    if (cp.histIndex < 0) return
                    cp.histIndex++
                    if (cp.histIndex >= h.length) { cp.histIndex = -1; text = "" } else text = h[cp.histIndex]
                }
                Keys.onEscapePressed: if (cp.view) cp.view.forceActiveFocus()
                Keys.onPressed: (e) => {
                    if (e.key === Qt.Key_C && (e.modifiers & Qt.ControlModifier) && Shell.busy && selectedText === "") { Shell.interrupt(); e.accepted = true }
                    else if (e.key === Qt.Key_L && (e.modifiers & Qt.ControlModifier)) { out.text = ""; e.accepted = true }
                }
            }
        }
    }
}
