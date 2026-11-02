import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Tether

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
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 110 }
            NumberAnimation { property: "y"; from: 66; to: 80; duration: 160; easing.type: Easing.OutCubic }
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
        var rec = Places.recent
        for (i = 0; i < rec.length; i++) add("dir", FileOps.displayName(rec[i]), rec[i], "folder-recent|folder", rec[i])
        if (view) {
            var subs = FileOps.subdirs(view.path, false)
            for (i = 0; i < subs.length; i++) add("dir", subs[i].name, subs[i].path, "folder", subs[i].path)
        }
        pool = p
    }

    // ardışık ve kelime başı eşleşmeleri ödüllendiren alt dizi eşleşmesi
    function score(q, s) {
        if (!q) return 1
        s = s.toLocaleLowerCase()
        var qi = 0, sc = 0, prev = -2
        for (var i = 0; i < s.length && qi < q.length; i++) {
            if (s[i] === q[qi]) {
                var bonus = 1
                if (i === 0 || " -_./".indexOf(s[i - 1]) >= 0) bonus += 3
                if (prev === i - 1) bonus += 2
                sc += bonus
                prev = i
                qi++
            }
        }
        if (qi < q.length) return 0
        return sc - s.length * 0.02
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
                    out.push({ kind: "dir", title: subs[j].name, sub: subs[j].path, icon: "folder", data: subs[j].path })
        } else {
            var q = t.toLocaleLowerCase().replace(/\s+/g, "")
            var scored = []
            for (var i = 0; i < pool.length; i++) {
                var it = pool[i]
                var s = Math.max(score(q, it.title) * 1.3, it.kind === "dir" ? score(q, it.sub) * 0.6 : 0)
                if (s > 0) scored.push({ s: s + (it.kind === "action" && !q ? 0 : 0), it: it })
            }
            if (q) scored.sort(function (a, b) { return b.s - a.s })
            for (i = 0; i < scored.length && i < 60; i++) out.push(scored[i].it)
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
            placeholderText: "Klasöre git, komut ara ya da / ile yol yazın"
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
                        source: "image://icon/" + (r.modelData.icon || "folder")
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
