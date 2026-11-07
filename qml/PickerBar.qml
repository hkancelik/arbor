import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Seçici modunda alt çubuk: dosya adı (kaydetme), dosya türü süzgeci, onay ve iptal.
Rectangle {
    id: pb
    property var view
    readonly property var fm: view ? view.model : null
    readonly property bool saving: Picker.mode === "save"
    readonly property bool savingMany: Picker.mode === "savefiles"
    property alias fileName: nameField.text
    signal confirmOverwrite(string path)
    signal confirmOverwriteMany(var paths, var existing)

    implicitHeight: 60
    color: Theme.sidebar

    function setName(n) { nameField.text = n; nameField.forceActiveFocus(); selectStem() }
    function selectStem() {
        var dot = nameField.text.lastIndexOf(".")
        if (dot > 0) nameField.select(0, dot); else nameField.selectAll()
    }

    // kaydetmede süzgeç değişince uzantıyı da uyarla
    function applyFilterExt() {
        if (!saving || !Picker.globs.length) return
        var g = Picker.globs[0]
        if (g.indexOf("*.") !== 0 || g.indexOf("*", 1) >= 0) return
        var ext = g.slice(1)
        var n = nameField.text, dot = n.lastIndexOf(".")
        nameField.text = (dot > 0 ? n.slice(0, dot) : n) + ext
    }

    function accept() {
        if (!fm) return
        var sel = fm.selectedPaths()
        if (Picker.mode === "open") {
            if (Picker.directory) {
                Picker.accept([sel.length === 1 && FileOps.isDir(sel[0]) ? sel[0] : view.path])
                return
            }
            var files = sel.filter(function (p) { return !FileOps.isDir(p) })
            if (files.length === 0) {
                if (sel.length === 1) view.go(sel[0])
                return
            }
            Picker.accept(Picker.multiple ? files : [files[0]])
        } else if (savingMany) {
            var dir = sel.length === 1 && FileOps.isDir(sel[0]) ? sel[0] : view.path
            var targets = Picker.files.map(function (f) { return dir + "/" + f })
            var existing = targets.filter(function (t) { return FileOps.exists(t) })
            if (existing.length > 0) { confirmOverwriteMany(targets, existing); return }
            Picker.accept(targets)
        } else {
            var name = nameField.text.trim()
            if (!name) { nameField.forceActiveFocus(); return }
            var path = name.charAt(0) === "/" || name.charAt(0) === "~" ? FileOps.normalize(name) : view.path + "/" + name
            if (FileOps.isDir(path)) { view.go(path); nameField.text = ""; return }
            if (FileOps.exists(path)) { confirmOverwrite(path); return }
            Picker.accept([path])
        }
    }

    Connections {
        target: pb.fm
        function onSelectionChanged() {
            if (!pb.saving) return
            var s = pb.fm.selectedPaths()
            if (s.length === 1 && !FileOps.isDir(s[0])) nameField.text = FileOps.baseName(s[0])
        }
    }
    Component.onCompleted: if (saving) { nameField.text = Picker.currentName; Qt.callLater(function () { nameField.forceActiveFocus(); selectStem() }) }

    Rectangle { width: parent.width; height: 1; color: Theme.line }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 16
        anchors.rightMargin: 14
        spacing: 10

        Text {
            textFormat: Text.PlainText
            visible: pb.saving
            text: qsTr("Ad")
            font.pixelSize: Theme.fsSmall
            color: Theme.dim
        }
        PTextField {
            id: nameField
            visible: pb.saving
            Layout.fillWidth: true
            Layout.maximumWidth: 520
            Keys.onReturnPressed: pb.accept()
            Keys.onEnterPressed: pb.accept()
            Keys.onEscapePressed: Picker.cancel()
        }
        Text {
            textFormat: Text.PlainText
            visible: !pb.saving
            Layout.fillWidth: true
            elide: Text.ElideMiddle
            font.pixelSize: Theme.fs
            color: Theme.dim
            text: {
                if (!pb.fm) return ""
                if (pb.savingMany || Picker.directory) {
                    var s = pb.fm.selectedPaths()
                    var d = s.length === 1 && FileOps.isDir(s[0]) ? s[0] : pb.view.path
                    return qsTr("Klasör: %1").arg(String(d).replace(FileOps.homePath(), "~"))
                }
                var files = pb.fm.selectedPaths().filter(function (p) { return !FileOps.isDir(p) })
                return files.length === 0 ? (Picker.multiple ? qsTr("Bir ya da daha fazla dosya seçin") : qsTr("Bir dosya seçin"))
                     : files.length === 1 ? FileOps.baseName(files[0]) : qsTr("%n dosya seçildi", "", files.length)
            }
        }
        Item { Layout.fillWidth: pb.saving }

        // dosya türü süzgeci
        AbstractButton {
            id: filterBtn
            visible: Picker.filters.length > 0
            implicitHeight: 32
            implicitWidth: Math.min(260, filterText.implicitWidth + 40)
            hoverEnabled: true
            onClicked: filterMenu.popup(filterBtn, 0, -filterMenu.height - 4)
            background: Rectangle { radius: Theme.rControl; color: filterBtn.hovered ? Theme.hover : Theme.field }
            contentItem: Item {
                Text {
                    textFormat: Text.PlainText
                    id: filterText
                    anchors.left: parent.left
                    anchors.leftMargin: 10
                    anchors.right: parent.right
                    anchors.rightMargin: 24
                    anchors.verticalCenter: parent.verticalCenter
                    text: Picker.filters.length ? Picker.filters[Picker.filterIndex].name : ""
                    elide: Text.ElideRight
                    font.pixelSize: Theme.fsSmall + 1
                    color: Theme.text
                }
                Text { textFormat: Text.PlainText; anchors.right: parent.right; anchors.rightMargin: 9; anchors.verticalCenter: parent.verticalCenter; text: "▾"; color: Theme.dim; font.pixelSize: 11 }
            }
            PMenu {
                id: filterMenu
                Instantiator {
                    model: Picker.filters
                    delegate: PMenuItem {
                        required property var modelData
                        required property int index
                        text: modelData.name
                        checkable: true
                        checked: Picker.filterIndex === index
                        onTriggered: { Picker.filterIndex = index; pb.applyFilterExt() }
                    }
                    onObjectAdded: (i, o) => filterMenu.insertItem(i, o)
                    onObjectRemoved: (i, o) => filterMenu.removeItem(o)
                }
            }
        }

        PButton { text: qsTr("İptal"); onClicked: Picker.cancel() }
        PButton {
            primary: true
            text: Picker.acceptLabel || (pb.saving ? qsTr("Kaydet") : (pb.savingMany || Picker.directory) ? qsTr("Bu klasörü seç") : qsTr("Aç"))
            onClicked: pb.accept()
        }
    }
}
