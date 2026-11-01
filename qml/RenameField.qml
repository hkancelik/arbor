import QtQuick
import QtQuick.Controls.Basic

// Yerinde adlandırma: uzantı hariç ad seçili gelir; Enter kaydeder, Esc vazgeçer, odak kaybı kaydeder.
TextField {
    id: f
    property string initial
    property bool isDir: false
    property bool done: false
    signal commit(string text)
    signal cancel()

    text: initial
    implicitHeight: 28
    padding: 4
    leftPadding: 6
    rightPadding: 6
    font.pixelSize: Theme.fsSmall + 1
    color: Theme.text
    selectionColor: Theme.tint(Theme.accent, 0.5)
    selectedTextColor: Theme.text
    selectByMouse: true
    background: Rectangle {
        radius: 6
        color: Theme.dark ? "#14161A" : "#FFFFFF"
        border.color: Theme.accent
        border.width: 1.5
    }

    Component.onCompleted: {
        forceActiveFocus()
        var dot = initial.lastIndexOf(".")
        if (!isDir && dot > 0) select(0, dot); else selectAll()
    }
    function finish(ok) {
        if (done) return
        done = true
        if (ok) commit(text); else cancel()
    }
    Keys.onReturnPressed: finish(true)
    Keys.onEnterPressed: finish(true)
    Keys.onEscapePressed: finish(false)
    onActiveFocusChanged: if (!activeFocus) finish(true)
}
