import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Ctrl+K: klasörlere atla, komut çalıştır, yol yaz. Bulanık eşleşme kullanır.
Popup {
    id: pal
    property var view
    property var actions: []        // [{ title, icon, keys, run }]
    property var pool: []
    property var results: []

    parent: Overlay.overlay
    x: Math.round((parent.width - width) / 2)
    y: 80
    width: Math.min(620, parent.width - 60)
    height: Math.min(input.height + 24 + resultList.contentHeight + 16, 470)
    modal: true
    focus: true
    padding: 0
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, Theme.dark ? 0.4 : 0.22) }
    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.dur(110) }
            NumberAnimation { property: "y"; from: 66; to: 80; duration: Theme.dur(160); easing.type: Easing.OutCubic }
        }
    }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    onOpened: {
        input.text = ""
        buildPool()
        filter()
        input.forceActiveFocus()
    }
    onClosed: if (view) view.forceActiveFocus()

    function buildPool() {
        var p = [], seen = {}
        function add(kind, title, sub, icon, data) {
            var key = kind + "|" + (data || title)
            if (seen[key]) return
            seen[key] = true
            p.push({ kind: kind, title: title, sub: sub, icon: icon, data: data })
        }
        for (var i = 0; i < actions.length; i++) add("action", actions[i].title, actions[i].keys || "", actions[i].icon, i)
        var std = Places.standard
        for (i = 0; i < std.length; i++) add("dir", std[i].name, std[i].path, std[i].icon, std[i].path)
        var pin = Places.pinned
        for (i = 0; i < pin.length; i++) add("dir", pin[i].name, pin[i].path, pin[i].icon, pin[i].path)
        // sık gidilenler (en sık önce): yolun parçalarıyla da bulunurlar ("proj arb")
        var fr = Frecency.top(300)
        for (i = 0; i < fr.length; i++) add("dir", FileOps.displayName(fr[i]), fr[i], "arbor-folder::|folder-recent|folder", fr[i])
        var rec = Places.recent
        for (i = 0; i < rec.length; i++) add("dir", FileOps.displayName(rec[i]), rec[i], "arbor-folder::|folder-recent|folder", rec[i])
        if (view) {
            var subs = FileOps.subdirs(view.path, false)
            for (i = 0; i < subs.length; i++) add("dir", subs[i].name, subs[i].path, "arbor-folder::|folder", subs[i].path)
        }
        pool = p
        // eşleşme ve sıralama arka uçta (backend/frecency.py): havuz bir kez gider, her tuşta yalnızca sorgu
        Frecency.setPool(p)
    }

    function filter() {
        var t = input.text.trim()
        var out = []
        if (t.indexOf("/") === 0 || t.indexOf("~") === 0) {
            var full = FileOps.normalize(t)
            if (FileOps.isDir(full)) out.push({ kind: "dir", title: "Git: " + full, sub: "Enter", icon: "go-jump|folder", data: full })
            var base = t.endsWith("/") ? full : FileOps.parentOf(full)
            var frag = t.endsWith("/") ? "" : FileOps.baseName(full).toLocaleLowerCase()
            var subs = FileOps.subdirs(base, frag.indexOf(".") === 0)
            for (var j = 0; j < subs.length && out.length < 40; j++)
                if (subs[j].name.toLocaleLowerCase().indexOf(frag) === 0)
                    out.push({ kind: "dir", title: subs[j].name, sub: subs[j].path, icon: "arbor-folder::|folder", data: subs[j].path })
        } else {
            // bulanık eşleşme × sık gidilme; birkaç kelime yazılırsa yolun parçalarıyla eşleşir (i/ı/İ/I eşdeğer)
            var idx = Frecency.rank(t)
            for (var i = 0; i < idx.length; i++) out.push(pool[idx[i]])
        }
        results = out
        resultList.currentIndex = out.length ? 0 : -1
    }

    function run(i) {
        var it = results[i]
        if (!it) return
        close()
        if (it.kind === "action") actions[it.data].run()
        else view.go(it.data)
    }

    contentItem: ColumnLayout {
        spacing: 0
        PTextField {
            id: input
            Layout.fillWidth: true
            Layout.margins: 12
            implicitHeight: 40
            font.pixelSize: Theme.fsLead
            leftPadding: 16
            placeholderText: qsTr("Klasöre git, komut ara ya da / ile yol yazın")
            background: Rectangle { color: "transparent" }
            onTextChanged: pal.filter()
            Keys.onDownPressed: resultList.incrementCurrentIndex()
            Keys.onUpPressed: resultList.decrementCurrentIndex()
            Keys.onReturnPressed: pal.run(resultList.currentIndex)
            Keys.onEnterPressed: pal.run(resultList.currentIndex)
            Keys.onTabPressed: (e) => {
                var it = pal.results[resultList.currentIndex]
                if (it && it.kind === "dir") { text = it.data.replace(FileOps.homePath(), "~") + "/" }
                e.accepted = true
            }
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.line }
        ListView {
            id: resultList
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 6
            clip: true
            model: pal.results
            boundsBehavior: Flickable.StopAtBounds
            highlightMoveDuration: 0
            ScrollBar.vertical: PScrollBar {}
            delegate: Rectangle {
                id: r
                required property var modelData
                required property int index
                width: resultList.width
                height: 40
                radius: Theme.rControl
                color: resultList.currentIndex === index ? Theme.selection : rMa.containsMouse ? Theme.hover : "transparent"
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 12
                    anchors.rightMargin: 12
                    spacing: 12
                    Image {
                        Layout.preferredWidth: 20; Layout.preferredHeight: 20
                        sourceSize: Qt.size(40, 40)
                        source: Theme.icon(r.modelData.icon || "arbor-folder::|folder")
                    }
                    Text {
                        textFormat: Text.PlainText
                        text: r.modelData.title
                        font.pixelSize: Theme.fs
                        color: Theme.text
                        elide: Text.ElideRight
                        Layout.maximumWidth: r.width * 0.5
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        horizontalAlignment: r.modelData.kind === "action" ? Text.AlignRight : Text.AlignLeft
                        text: r.modelData.kind === "dir" ? String(r.modelData.sub).replace(FileOps.homePath(), "~") : r.modelData.sub
                        elide: Text.ElideLeft
                        font.pixelSize: Theme.fsSmall
                        color: Theme.faint
                    }
                }
                MouseArea { id: rMa; anchors.fill: parent; hoverEnabled: true; onClicked: pal.run(r.index) }
            }
        }
    }
}
