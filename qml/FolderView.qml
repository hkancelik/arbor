import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Pusula

// Bir sekmenin içeriği: model, geçmiş, ızgara/liste görünümü, seçim, sürükle-bırak, yerinde adlandırma.
FocusScope {
    id: fv

    property string initialPath
    property string initialSelect
    property alias model: fm
    readonly property string path: fm.path
    property string viewMode: "grid"
    property int iconSize: 64
    property bool showHidden: false
    property string sortKey: "name"
    property bool sortAscending: true

    property var backStack: []
    property var fwdStack: []
    readonly property bool canBack: backStack.length > 0
    readonly property bool canForward: fwdStack.length > 0
    readonly property bool canUp: fm.path !== "/" && fm.path !== ""
    readonly property string title: FileOps.displayName(fm.path)
    readonly property bool inTrash: FileOps.isTrash(fm.path)

    property int renamingRow: -1
    property string pendingRename: ""
    property bool keyboardNav: false
    property int pendingSingle: -1
    property int navDir: 1   // geçiş animasyonu yönü: 1 içeri/ileri, -1 geri/yukarı
    readonly property var activeView: viewMode === "grid" ? grid : list
    readonly property int rowHeight: 34

    signal openInNewTab(string path)
    signal contextMenu(bool onItem, real x, real y)
    signal typed(string text)
    signal message(string text)
    signal sortClicked(string key)
    signal zoomRequested(int step)

    FolderModel {
        id: fm
        showHidden: fv.showHidden
        sortKey: fv.sortKey
        sortAscending: fv.sortAscending
        nameFilters: Picker.active ? Picker.globs : []
        dirsOnly: Picker.active && (Picker.directory || Picker.mode === "savefiles")
        onRowFocused: (row) => {
            fv.activeView.currentIndex = row
            fv.activeView.positionViewAtIndex(row, GridView.Contain)
            if (fv.pendingRename !== "" && fm.get(row).name === fv.pendingRename) {
                fv.pendingRename = ""
                fv.startRename(row)
            }
        }
        onPathChanged: {
            enterAnim.restart()
            fv.renamingRow = -1
            grid.currentIndex = -1
            list.currentIndex = -1
            grid.contentY = grid.originY - grid.topMargin
            list.contentY = list.originY - list.topMargin
        }
    }

    Connections {
        target: Tags
        function onFilesChanged(paths) { fm.refreshPaths(paths) }
    }
    Connections {
        target: FileOps
        function onItemsChanged(paths) { fm.refreshPaths(paths) }
    }

    Component.onCompleted: {
        if (initialSelect) fm.focusName = initialSelect
        if (FileOps.isRemoteUrl(initialPath)) {
            fm.path = FileOps.homePath()
            go(initialPath)
            return
        }
        fm.path = initialPath
        Places.visit(fm.path)
    }

    // ---- gezinme ----
    property string pendingRemote: ""
    Connections {
        target: FileOps
        function onRemoteReady(url, local) {
            if (url !== fv.pendingRemote) return
            fv.pendingRemote = ""
            fv.go(local)
        }
    }

    function go(p) {
        if (FileOps.isRemoteUrl(p)) {
            pendingRemote = p.trim()
            message("Bağlanılıyor: " + pendingRemote)
            FileOps.openRemote(pendingRemote)
            return
        }
        p = FileOps.normalize(p)
        if (!FileOps.isDir(p)) { message("“" + p + "” bir klasör değil ya da erişilemiyor."); return }
        if (p === fm.path && !fm.searching) return
        if (fm.path) backStack = backStack.concat([fm.path])
        fwdStack = []
        navDir = 1
        fm.path = p
        Places.visit(p)
        forceActiveFocus()
    }
    function back() {
        if (!canBack) return
        var p = backStack[backStack.length - 1]
        backStack = backStack.slice(0, -1)
        fwdStack = fwdStack.concat([fm.path])
        var from = fm.path
        if (FileOps.parentOf(from) === p) fm.focusName = FileOps.baseName(from)
        navDir = -1
        fm.path = p
    }
    function forward() {
        if (!canForward) return
        var p = fwdStack[fwdStack.length - 1]
        fwdStack = fwdStack.slice(0, -1)
        backStack = backStack.concat([fm.path])
        navDir = 1
        fm.path = p
    }
    function up() {
        if (!canUp) return
        var from = fm.path
        fm.focusName = FileOps.baseName(from)
        backStack = backStack.concat([from])
        fwdStack = []
        navDir = -1
        fm.path = FileOps.parentOf(from)
        Places.visit(fm.path)
    }
    function activate(row, newTab) {
        var e = fm.get(row)
        if (!e.path) return
        if (e.isDir) {
            if (newTab) openInNewTab(e.path); else go(e.path)
        } else if (Picker.active) {
            pickFile(e.path)
        } else {
            FileOps.openFile(e.path)
        }
    }
    signal pickFile(string path)
    signal pickSelection()

    function openSelection() {
        var paths = fm.selectedPaths()
        if (Picker.active && paths.length > 0 && !(paths.length === 1 && FileOps.isDir(paths[0]))) { pickSelection(); return }
        if (paths.length === 0 && activeView.currentIndex >= 0) { activate(activeView.currentIndex, false); return }
        if (paths.length === 1) { activate(fm.firstSelectedRow(), false); return }
        for (var i = 0; i < paths.length; i++) {
            if (FileOps.isDir(paths[i])) openInNewTab(paths[i]); else FileOps.openFile(paths[i])
        }
    }

    // ---- yeniden adlandırma ----
    function startRename(row) {
        if (row < 0) row = fm.firstSelectedRow()
        if (row < 0) return
        activeView.positionViewAtIndex(row, GridView.Contain)
        renamingRow = row
    }
    function commitRename(row, text) {
        var e = fm.get(row)
        renamingRow = -1
        forceActiveFocus()
        if (!e.path || text === e.name) return
        var err = FileOps.rename(e.path, text)
        if (err) message(err); else fm.focusName = text.trim()
    }
    function newFolder() {
        var name = FileOps.newFolder(fm.path, "Yeni klasör")
        if (name) { pendingRename = name; fm.focusName = name; fm.refresh() }
    }
    function newFile() {
        var name = FileOps.newFile(fm.path, "Yeni metin dosyası.txt")
        if (name) { pendingRename = name; fm.focusName = name; fm.refresh() }
    }

    // ---- seçim ve klavye ----
    function columns() { return viewMode === "grid" ? grid.cols : 1 }

    function pressItem(row, mouse, src) {
        keyboardNav = false
        fv.forceActiveFocus()
        var ctrl = mouse.modifiers & Qt.ControlModifier
        var shift = mouse.modifiers & Qt.ShiftModifier
        activeView.currentIndex = row
        if (renamingRow !== -1 && renamingRow !== row) renamingRow = -1
        if (mouse.button === Qt.RightButton) {
            if (!fm.isSelected(row)) fm.select(row, 0)
            var p = src.mapToItem(null, mouse.x, mouse.y)
            contextMenu(true, p.x, p.y)
            return
        }
        if (mouse.button === Qt.MiddleButton) return
        if (shift) fm.select(row, ctrl ? 3 : 2)
        else if (ctrl) fm.select(row, 1)
        else if (!fm.isSelected(row)) fm.select(row, 0)
        else pendingSingle = row
    }
    function releaseItem(row, mouse, dragged) {
        if (pendingSingle === row && !dragged && !(mouse.modifiers & (Qt.ControlModifier | Qt.ShiftModifier)))
            fm.select(row, 0)
        pendingSingle = -1
    }
    function dragUris() {
        var p = fm.selectedPaths(), out = []
        for (var i = 0; i < p.length; i++) out.push("file://" + encodeURI(p[i]).replace(/#/g, "%23").replace(/\?/g, "%3F"))
        return out.join("\r\n")
    }

    function handleKey(event) {
        var v = activeView
        var n = fm.count
        var mods = event.modifiers
        if (event.key === Qt.Key_Escape) {
            if (fm.searching) fm.cancelSearch()
            else if (fm.filterText !== "") fm.filterText = ""
            else fm.clearSelection()
            event.accepted = true
            return
        }
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
            if (mods & Qt.AltModifier) return
            openSelection(); event.accepted = true; return
        }
        if (n === 0) return
        var cols = columns()
        var cur = v.currentIndex < 0 ? -1 : v.currentIndex
        var page = viewMode === "grid" ? cols * Math.max(1, Math.floor(v.height / grid.cellHeight))
                                       : Math.max(1, Math.floor(v.height / rowHeight) - 1)
        var next = -2
        switch (event.key) {
        case Qt.Key_Left: if (viewMode === "grid" && !(mods & Qt.AltModifier)) next = cur - 1; break
        case Qt.Key_Right: if (viewMode === "grid" && !(mods & Qt.AltModifier)) next = cur + 1; break
        case Qt.Key_Up: if (!(mods & Qt.AltModifier)) next = cur < 0 ? 0 : cur - cols; break
        case Qt.Key_Down: next = cur < 0 ? 0 : cur + cols; break
        case Qt.Key_Home: next = 0; break
        case Qt.Key_End: next = n - 1; break
        case Qt.Key_PageUp: next = cur - page; break
        case Qt.Key_PageDown: next = cur + page; break
        }
        if (next !== -2) {
            if (next < 0 || next >= n) {
                if (event.key === Qt.Key_Left || event.key === Qt.Key_Right) { event.accepted = true; return }
                next = Math.max(0, Math.min(n - 1, next))
            }
            keyboardNav = true
            v.currentIndex = next
            if (mods & Qt.ShiftModifier) fm.select(next, mods & Qt.ControlModifier ? 3 : 2)
            else if (!(mods & Qt.ControlModifier)) fm.select(next, 0)
            v.positionViewAtIndex(next, GridView.Contain)
            event.accepted = true
            return
        }
        if (event.key === Qt.Key_Space && (mods & Qt.ControlModifier) && cur >= 0) {
            fm.select(cur, 1); event.accepted = true; return
        }
        if (event.text.length === 1 && event.text.charCodeAt(0) > 32
                && !(mods & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))) {
            typed(event.text)
            event.accepted = true
        }
    }

    // ---- kaydırma ----
    function clampY(v, y) {
        var minY = v.originY - v.topMargin
        var maxY = Math.max(minY, v.originY + v.contentHeight + v.bottomMargin - v.height)
        return Math.max(minY, Math.min(maxY, y))
    }
    function scrollBy(d, animated) {
        var v = activeView
        if (animated) {
            var base = scrollAnim.running ? scrollAnim.to : v.contentY
            scrollAnim.stop()
            scrollAnim.target = v
            scrollAnim.from = v.contentY
            scrollAnim.to = clampY(v, base + d)
            scrollAnim.start()
        } else {
            scrollAnim.stop()
            v.contentY = clampY(v, v.contentY + d)
        }
    }
    NumberAnimation { id: scrollAnim; property: "contentY"; duration: 160; easing.type: Easing.OutCubic }

    // ---- kement seçimi ----
    property bool banding: false
    property point bandStart
    property point bandEnd
    property point bandMouse
    property var bandBase: []

    function toContent(x, y) { return Qt.point(x + activeView.contentX, y + activeView.contentY) }
    function updateBand() {
        bandEnd = toContent(bandMouse.x, bandMouse.y)
        var x0 = Math.min(bandStart.x, bandEnd.x), x1 = Math.max(bandStart.x, bandEnd.x)
        var y0 = Math.min(bandStart.y, bandEnd.y), y1 = Math.max(bandStart.y, bandEnd.y)
        var rows = [], r, c
        if (viewMode === "grid") {
            var cols = columns()
            var r0 = Math.max(0, Math.floor(y0 / grid.cellHeight)), r1 = Math.floor(y1 / grid.cellHeight)
            var c0 = Math.max(0, Math.floor(x0 / grid.cellWidth)), c1 = Math.min(cols - 1, Math.floor(x1 / grid.cellWidth))
            for (r = r0; r <= r1; r++)
                for (c = c0; c <= c1; c++) {
                    var i = r * cols + c
                    if (i < fm.count) rows.push(i)
                }
        } else {
            var a = Math.max(0, Math.floor(y0 / rowHeight)), b = Math.min(fm.count - 1, Math.floor(y1 / rowHeight))
            for (r = a; r <= b; r++) rows.push(r)
        }
        fm.setSelectionRows(rows, bandBase)
    }

    Timer {
        id: edgeScroll
        interval: 16
        repeat: true
        running: fv.banding
        onTriggered: {
            var edge = 28, h = viewport.height
            var d = fv.bandMouse.y < edge ? -(edge - fv.bandMouse.y) : fv.bandMouse.y > h - edge ? (fv.bandMouse.y - (h - edge)) : 0
            if (d !== 0) { fv.scrollBy(d * 0.6, false); fv.updateBand() }
        }
    }

    // ---- yerleşim ----
    Item {
        id: viewport
        anchors.fill: parent
        clip: true
        transform: Translate { id: shift }

        // klasör değişince içerik geliş yönünden kayarak belirir
        ParallelAnimation {
            id: enterAnim
            NumberAnimation { target: shift; property: "x"; from: 28 * fv.navDir; to: 0; duration: 200; easing.type: Easing.OutCubic }
            NumberAnimation { target: viewport; property: "opacity"; from: 0.15; to: 1; duration: 170; easing.type: Easing.OutQuad }
        }

        DropArea {
            anchors.fill: parent
            keys: ["text/uri-list"]
            onDropped: (drop) => {
                if (!drop.hasUrls) return
                FileOps.drop(drop.urls, fm.path, drop.proposedAction)
                drop.accept(Qt.CopyAction)
            }
        }

        MouseArea {
            id: bg
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            onPressed: (mouse) => {
                fv.forceActiveFocus()
                fv.renamingRow = -1
                if (mouse.button === Qt.RightButton) {
                    fm.clearSelection()
                    var p = bg.mapToItem(null, mouse.x, mouse.y)
                    fv.contextMenu(false, p.x, p.y)
                    return
                }
                fv.bandBase = (mouse.modifiers & (Qt.ControlModifier | Qt.ShiftModifier)) ? fm.selectedPaths() : []
                if (fv.bandBase.length === 0) fm.clearSelection()
                fv.bandMouse = Qt.point(mouse.x, mouse.y)
                fv.bandStart = fv.toContent(mouse.x, mouse.y)
                fv.bandEnd = fv.bandStart
            }
            onPositionChanged: (mouse) => {
                if (!(mouse.buttons & Qt.LeftButton)) return
                fv.bandMouse = Qt.point(mouse.x, mouse.y)
                if (!fv.banding) {
                    var s = fv.toContent(mouse.x, mouse.y)
                    if (Math.abs(s.x - fv.bandStart.x) + Math.abs(s.y - fv.bandStart.y) < 6) return
                    fv.banding = true
                }
                fv.updateBand()
            }
            onReleased: fv.banding = false
            onCanceled: fv.banding = false
            onWheel: (wheel) => {
                if (wheel.modifiers & Qt.ControlModifier) {
                    fv.zoomRequested(wheel.angleDelta.y > 0 ? 1 : -1)
                    return
                }
                if (wheel.pixelDelta.y !== 0) fv.scrollBy(-wheel.pixelDelta.y, false)
                else fv.scrollBy(-wheel.angleDelta.y / 120 * 90, true)
            }
        }

        // -------- ızgara --------
        GridView {
            id: grid
            anchors.fill: parent
            visible: fv.viewMode === "grid"
            interactive: false
            model: fv.viewMode === "grid" ? fm : null
            topMargin: 10
            bottomMargin: 16
            leftMargin: 14
            rightMargin: 14
            readonly property int minCell: fv.iconSize + 52
            readonly property int cols: Math.max(1, Math.floor((width - leftMargin - rightMargin) / minCell))
            cellWidth: Math.floor((width - leftMargin - rightMargin) / cols)
            cellHeight: fv.iconSize + 58
            currentIndex: -1
            cacheBuffer: 400
            highlightFollowsCurrentItem: false
            ScrollBar.vertical: PScrollBar {}

            delegate: Item {
                id: cell
                required property int index
                required property string name
                required property string label
                required property string path
                required property bool isDir
                required property string icon
                required property bool selected
                required property bool thumbable
                required property real mtime
                required property bool hidden
                required property bool link
                required property string rel
                required property string git
                required property var tags
                readonly property bool renaming: fv.renamingRow === index
                readonly property bool isCurrent: fv.keyboardNav && grid.currentIndex === index && fv.activeFocus

                width: grid.cellWidth
                height: grid.cellHeight

                Rectangle {
                    id: card
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 3
                    width: Math.min(cell.width - 6, Math.max(fv.iconSize + 22, label.contentWidth + 16))
                    height: cell.height - 6
                    radius: Theme.rCard
                    color: dropHere.containsDrag ? Theme.tint(Theme.accent, 0.35)
                         : cell.selected ? Theme.selection
                         : hit.containsMouse ? Theme.hover : "transparent"
                    border.width: cell.isCurrent || dropHere.containsDrag ? 1.5 : (cell.selected ? 1 : 0)
                    border.color: cell.isCurrent || dropHere.containsDrag ? Theme.accent : Theme.selectionEdge
                }

                FileIcon {
                    id: fi
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 9
                    size: fv.iconSize
                    isDir: cell.isDir
                    iconName: cell.icon
                    path: cell.path
                    thumbable: cell.thumbable
                    mtime: cell.mtime
                    opacity: cell.hidden || cell.git === "ignored" ? 0.5 : 1
                }
                GitBadge { status: cell.git; anchors.left: fi.left; anchors.bottom: fi.bottom; anchors.leftMargin: -2; anchors.bottomMargin: -2 }
                TagDots { tags: cell.tags; anchors.right: fi.right; anchors.top: fi.top; anchors.rightMargin: -4 }
                Image {
                    visible: cell.link
                    anchors.right: fi.right
                    anchors.bottom: fi.bottom
                    width: 16; height: 16
                    sourceSize: Qt.size(32, 32)
                    source: "image://icon/emblem-symbolic-link"
                }

                Text {
                    textFormat: Text.PlainText
                    id: label
                    visible: !cell.renaming
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.top: fi.bottom
                    anchors.topMargin: 7
                    width: cell.width - 14
                    horizontalAlignment: Text.AlignHCenter
                    text: cell.label
                    wrapMode: Text.WrapAnywhere
                    maximumLineCount: cell.selected ? 3 : 2
                    elide: Text.ElideRight
                    font.pixelSize: Theme.fsSmall + 1
                    lineHeight: 1.08
                    color: cell.hidden ? Theme.dim : Theme.text
                }

                MouseArea {
                    id: hit
                    anchors.fill: card
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                    drag.target: ghost
                    drag.threshold: 8
                    property bool dragged: false
                    onPressed: (mouse) => {
                        dragged = false
                        fv.pressItem(cell.index, mouse, hit)
                        ghost.Drag.mimeData = { "text/uri-list": fv.dragUris() }
                        ghost.Drag.imageSource = "image://icon/" + cell.icon
                    }
                    onReleased: (mouse) => fv.releaseItem(cell.index, mouse, dragged)
                    onDoubleClicked: (mouse) => { if (mouse.button === Qt.LeftButton) fv.activate(cell.index, false) }
                    onClicked: (mouse) => { if (mouse.button === Qt.MiddleButton) fv.activate(cell.index, true) }
                    drag.onActiveChanged: if (drag.active) dragged = true
                }
                Item {
                    id: ghost
                    Drag.active: hit.drag.active
                    Drag.dragType: Drag.Automatic
                    Drag.supportedActions: Qt.CopyAction | Qt.MoveAction | Qt.LinkAction
                    Drag.proposedAction: Qt.MoveAction
                    Drag.hotSpot.x: 24
                    Drag.hotSpot.y: 24
                }
                DropArea {
                    id: dropHere
                    anchors.fill: card
                    enabled: cell.isDir && !cell.selected
                    keys: ["text/uri-list"]
                    onDropped: (drop) => {
                        FileOps.drop(drop.urls, cell.path, drop.proposedAction)
                        drop.accept(Qt.CopyAction)
                    }
                }

                Loader {
                    active: cell.renaming
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.top: fi.bottom
                    anchors.topMargin: 4
                    width: Math.max(cell.width - 6, 120)
                    sourceComponent: RenameField {
                        initial: cell.name
                        isDir: cell.isDir
                        horizontalAlignment: TextInput.AlignHCenter
                        onCommit: (text) => fv.commitRename(cell.index, text)
                        onCancel: { fv.renamingRow = -1; fv.forceActiveFocus() }
                    }
                }
            }
        }

        // -------- liste --------
        ListView {
            id: list
            anchors.fill: parent
            visible: fv.viewMode === "list"
            interactive: false
            model: fv.viewMode === "list" ? fm : null
            currentIndex: -1
            cacheBuffer: 600
            bottomMargin: 16
            headerPositioning: ListView.OverlayHeader
            highlightFollowsCurrentItem: false
            ScrollBar.vertical: PScrollBar {}
            readonly property int wDate: 150
            readonly property int wKind: width > 760 ? 180 : 0
            readonly property int wSize: 90
            readonly property bool showRel: fm.searching

            header: Rectangle {
                z: 3
                width: list.width
                height: 32
                color: Theme.canvas
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 16
                    spacing: 0
                    HeaderCell { Layout.fillWidth: true; label: "Ad"; key: "name" }
                    HeaderCell { Layout.preferredWidth: list.wDate; label: "Değiştirilme"; key: "modified" }
                    HeaderCell { Layout.preferredWidth: list.wKind; visible: list.wKind > 0; label: "Tür"; key: "type" }
                    HeaderCell { Layout.preferredWidth: list.wSize; label: "Boyut"; key: "size"; alignRight: true }
                }
            }

            delegate: Item {
                id: row
                required property int index
                required property string name
                required property string label
                required property string path
                required property bool isDir
                required property string icon
                required property bool selected
                required property bool thumbable
                required property real mtime
                required property bool hidden
                required property bool link
                required property string rel
                required property string sizeText
                required property string modifiedText
                required property string kind
                required property string git
                required property string snippet
                required property var tags
                readonly property bool renaming: fv.renamingRow === index
                readonly property bool isCurrent: fv.keyboardNav && list.currentIndex === index && fv.activeFocus

                width: list.width
                height: fv.rowHeight

                Rectangle {
                    anchors.fill: parent
                    anchors.leftMargin: 6
                    anchors.rightMargin: 6
                    anchors.topMargin: 1
                    anchors.bottomMargin: 1
                    radius: Theme.rControl
                    color: rowDrop.containsDrag ? Theme.tint(Theme.accent, 0.35)
                         : row.selected ? Theme.selection
                         : rowHit.containsMouse ? Theme.hover : "transparent"
                    border.width: row.isCurrent || rowDrop.containsDrag ? 1.5 : 0
                    border.color: Theme.accent
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 16
                    spacing: 0
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10
                        FileIcon {
                            size: 22
                            framed: false
                            iconName: row.icon
                            path: row.path
                            thumbable: row.thumbable
                            mtime: row.mtime
                            opacity: row.hidden || row.git === "ignored" ? 0.5 : 1
                            GitBadge { status: row.git; small: true; anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.leftMargin: -3; anchors.bottomMargin: -3 }
                        }
                        Item {
                            Layout.fillWidth: true
                            implicitHeight: 30
                            Row {
                                visible: !row.renaming
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width - 12
                                spacing: 8
                                Text {
                                    id: nameText
                                    width: Math.min(implicitWidth, parent.width - tagDots.width - 8)
                                    textFormat: Text.PlainText
                                    text: row.label
                                    elide: Text.ElideMiddle
                                    font.pixelSize: Theme.fs
                                    color: row.hidden || row.git === "ignored" ? Theme.dim : Theme.text
                                }
                                TagDots { id: tagDots; tags: row.tags; anchors.verticalCenter: parent.verticalCenter }
                            }
                            Text {
                                visible: list.showRel && !row.renaming && (row.rel !== "" || row.snippet !== "")
                                anchors.right: parent.right
                                anchors.rightMargin: 12
                                anchors.verticalCenter: parent.verticalCenter
                                width: Math.min(implicitWidth, parent.width * 0.55)
                                textFormat: Text.PlainText
                                text: row.snippet !== "" ? row.snippet + (row.rel ? "   " + row.rel : "") : row.rel
                                elide: Text.ElideLeft
                                font.pixelSize: Theme.fsSmall
                                color: Theme.faint
                            }
                            Loader {
                                active: row.renaming
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width - 8
                                sourceComponent: RenameField {
                                    initial: row.name
                                    isDir: row.isDir
                                    onCommit: (text) => fv.commitRename(row.index, text)
                                    onCancel: { fv.renamingRow = -1; fv.forceActiveFocus() }
                                }
                            }
                        }
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.preferredWidth: list.wDate
                        text: row.modifiedText
                        font.pixelSize: Theme.fsSmall
                        color: Theme.dim
                        elide: Text.ElideRight
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.preferredWidth: list.wKind
                        visible: list.wKind > 0
                        text: row.kind
                        font.pixelSize: Theme.fsSmall
                        color: Theme.dim
                        elide: Text.ElideRight
                        rightPadding: 10
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.preferredWidth: list.wSize
                        horizontalAlignment: Text.AlignRight
                        text: row.isDir ? "" : row.sizeText
                        font.pixelSize: Theme.fsSmall
                        font.features: { "tnum": 1 }
                        color: Theme.dim
                    }
                }

                MouseArea {
                    id: rowHit
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                    drag.target: rowGhost
                    drag.threshold: 8
                    property bool dragged: false
                    onPressed: (mouse) => {
                        dragged = false
                        fv.pressItem(row.index, mouse, rowHit)
                        rowGhost.Drag.mimeData = { "text/uri-list": fv.dragUris() }
                        rowGhost.Drag.imageSource = "image://icon/" + row.icon
                    }
                    onReleased: (mouse) => fv.releaseItem(row.index, mouse, dragged)
                    onDoubleClicked: (mouse) => { if (mouse.button === Qt.LeftButton) fv.activate(row.index, false) }
                    onClicked: (mouse) => { if (mouse.button === Qt.MiddleButton) fv.activate(row.index, true) }
                    drag.onActiveChanged: if (drag.active) dragged = true
                }
                Item {
                    id: rowGhost
                    Drag.active: rowHit.drag.active
                    Drag.dragType: Drag.Automatic
                    Drag.supportedActions: Qt.CopyAction | Qt.MoveAction | Qt.LinkAction
                    Drag.proposedAction: Qt.MoveAction
                    Drag.hotSpot.x: 24
                    Drag.hotSpot.y: 24
                }
                DropArea {
                    id: rowDrop
                    anchors.fill: parent
                    enabled: row.isDir && !row.selected
                    keys: ["text/uri-list"]
                    onDropped: (drop) => {
                        FileOps.drop(drop.urls, row.path, drop.proposedAction)
                        drop.accept(Qt.CopyAction)
                    }
                }
            }
        }

        // kement dikdörtgeni
        Rectangle {
            visible: fv.banding
            x: Math.min(fv.bandStart.x, fv.bandEnd.x) - fv.activeView.contentX
            y: Math.min(fv.bandStart.y, fv.bandEnd.y) - fv.activeView.contentY
            width: Math.abs(fv.bandEnd.x - fv.bandStart.x)
            height: Math.abs(fv.bandEnd.y - fv.bandStart.y)
            color: Theme.tint(Theme.accent, 0.12)
            border.color: Theme.tint(Theme.accent, 0.7)
            radius: 3
        }

        // yükleniyor çizgisi
        Rectangle {
            id: loadBar
            visible: loadDelay.shown
            width: parent.width * 0.25
            height: 2
            radius: 1
            color: Theme.accent
            SequentialAnimation on x {
                running: loadBar.visible
                loops: Animation.Infinite
                NumberAnimation { from: -loadBar.width; to: viewport.width; duration: 900; easing.type: Easing.InOutQuad }
            }
        }
        Timer {
            id: loadDelay
            property bool shown: false
            interval: 250
            running: fm.loading || fm.searchBusy
            onTriggered: shown = true
            onRunningChanged: if (!running) shown = false
        }

        // boş, hata ve arama durumları
        ColumnLayout {
            anchors.centerIn: parent
            width: Math.min(parent.width - 48, 380)
            spacing: 10
            visible: !fm.loading && fm.count === 0 && !fm.searchBusy
            Image {
                Layout.alignment: Qt.AlignHCenter
                width: 72; height: 72
                Layout.preferredWidth: 72
                Layout.preferredHeight: 72
                sourceSize: Qt.size(144, 144)
                source: "image://icon/" + (fm.error ? "dialog-warning|folder-locked"
                        : fm.searching || fm.filterText ? "edit-find|system-search"
                        : fv.inTrash ? FileOps.trashIcon() : "folder-open|folder")
                opacity: 0.55
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fsLead
                font.weight: Font.DemiBold
                color: Theme.text
                text: fm.error ? fm.error
                    : fm.searching && fm.searchKind === "tag" ? "“" + fm.searchQuery + "” etiketli öğe bulunamadı"
                    : fm.searching && fm.searchKind === "content" ? "İçinde “" + fm.searchQuery + "” geçen dosya bulunamadı"
                    : fm.searching ? "“" + fm.searchQuery + "” için bu klasörün altında bir şey bulunamadı"
                    : fm.filterText ? "Bu klasörde “" + fm.filterText + "” ile eşleşen öğe yok"
                    : fv.inTrash ? "Çöp boş"
                    : fm.totalCount > 0 ? "Bu klasörde yalnızca gizli öğeler var" : "Bu klasör boş"
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fs
                color: Theme.dim
                visible: text !== ""
                text: fm.error ? ""
                    : fm.searching ? "Farklı bir sözcük deneyin."
                    : fm.filterText ? "Enter ile alt klasörlerde ada göre, Shift+Enter ile dosya içeriklerinde arayabilirsiniz."
                    : fv.inTrash ? "" : fm.totalCount > 0 ? "Göstermek için Ctrl+H."
                    : "Dosyaları buraya sürükleyin ya da yeni bir klasör oluşturun."
            }
            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: 6
                spacing: 8
                PButton {
                    visible: fm.error !== "" && fv.canBack
                    text: "Geri dön"
                    onClicked: fv.back()
                }
                PButton {
                    visible: fm.filterText !== "" && !fm.searching && !fm.error
                    primary: true
                    text: "Alt klasörlerde ara"
                    onClicked: fm.searchRecursive(fm.filterText)
                }
                PButton {
                    visible: fm.filterText !== "" && !fm.searching && !fm.error
                    text: "İçerikte ara"
                    onClicked: fm.searchContent(fm.filterText)
                }
                PButton {
                    visible: !fm.error && !fm.filterText && !fm.searching && !fv.inTrash && fm.totalCount === 0
                    text: "Yeni klasör"
                    onClicked: fv.newFolder()
                }
            }
        }
    }

    Keys.onPressed: (event) => handleKey(event)

    component HeaderCell: Item {
        id: hc
        property string label
        property string key
        property bool alignRight: false
        readonly property bool active: fv.sortKey === key
        implicitHeight: 32
        Layout.fillHeight: true
        Row {
            anchors.verticalCenter: parent.verticalCenter
            anchors.right: hc.alignRight ? parent.right : undefined
            spacing: 4
            Text {
                textFormat: Text.PlainText
                text: hc.label
                font.pixelSize: Theme.fsSmall
                font.weight: hc.active ? Font.DemiBold : Font.Normal
                color: hc.active ? Theme.text : Theme.dim
            }
            Text {
                textFormat: Text.PlainText
                visible: hc.active
                text: fv.sortAscending ? "↑" : "↓"
                font.pixelSize: Theme.fsSmall
                color: Theme.accent
            }
        }
        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: fv.sortClicked(hc.key)
        }
    }
}
