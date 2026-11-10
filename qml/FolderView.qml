import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Shapes
import QtQuick.Effects
import Arbor

// Bir sekmenin içeriği: model, geçmiş, ızgara/liste görünümü, seçim, sürükle-bırak, yerinde adlandırma.
FocusScope {
    id: fv
    objectName: "folderView"

    // seçim içindeki en son seçilen satır: yalnız o (ve üzerine gelinen) klasör canlıdır
    property int liveRow: -1
    Connections { target: fm; function onSelectionChanged() { fv.liveRow = fm.anchorRow() } }

    property string initialPath
    property string initialSelect
    property alias model: fm
    readonly property string path: fm.path
    property string viewMode: "grid"          // grid | list | columns | media
    property string modeOverride: ""          // bölünmüş görünümde bu bölmeye özel kip
    property string pendingCtxName: ""        // sütun görünümünde başka sütundan sağ tıklanan öğe
    property point pendingCtxPos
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
    // klasöre girme/çıkma geçişi: girilen/çıkılan klasörün viewport içindeki dikdörtgeni
    property rect enterFrom: Qt.rect(0, 0, 0, 0)
    property string zoomKind: ""      // sıradaki yol değişiminin geçişi: "enter" | "leave" | "" (sade kayma)
    property bool zoomBusy: false     // anlık görüntü alınırken ikinci geçiş başlamasın
    property bool leavePending: false // geri/yukarı: önceki klasörün hücresi yüklenince ters geçiş başlar
    property string leaveName: ""
    property int leaveRow: -1         // ters geçişte kapağı kalkacak klasör satırı
    property var zoomNext: null
    property var zoomGrab: null
    readonly property var activeView: shownMode === "grid" ? grid
                                    : shownMode === "columns" && colsLoader.item ? colsLoader.item
                                    : shownMode === "media" && mediaLoader.item ? mediaLoader.item : list
    readonly property int rowHeight: 34
    // Akıllı görünüm (İndirilenler): zaman gruplu liste ve "az önce" kartı
    property bool smartOff: Places.smartOff(fm.path)
    readonly property bool smart: fm.smartCapable && !smartOff && !fm.searching && !Picker.active
                                  && (viewMode === "grid" || viewMode === "list")
    readonly property string shownMode: smart ? "list" : viewMode
    property var latest: ({})
    Connections { target: Places; function onSmartChanged() { fv.smartOff = Places.smartOff(fm.path) } }
    Connections { target: fm; function onPathChanged() { fv.smartOff = Places.smartOff(fm.path) } }
    Connections { target: fm; function onStatsChanged() { fv.refreshLatest() } }
    onSmartChanged: refreshLatest()
    Timer { interval: 30000; repeat: true; running: fv.smart; onTriggered: fv.refreshLatest() }
    // Kart eklenince/kalkınca liste en üstteyse yine en üstte kalsın
    function refreshLatest() {
        var atTop = list.contentY <= list.originY + 2
        latest = fm.latestNow()
        if (atTop) Qt.callLater(function () { list.contentY = list.originY - list.topMargin })
    }
    function toggleSmart() { Places.setSmartOff(fm.path, fm.smartCapable && !smartOff) }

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
        smart: fv.smart
        mediaMode: fv.shownMode === "media"
        nameFilters: Picker.active ? Picker.globs : []
        dirsOnly: Picker.active && (Picker.directory || Picker.mode === "savefiles")
        onRowFocused: (row) => {
            if (fv.leavePending && fm.get(row).name === fv.leaveName) Qt.callLater(fv.startLeave, row)
            fv.activeView.currentIndex = row
            fv.activeView.positionViewAtIndex(row, GridView.Contain)
            if (fv.pendingCtxName !== "" && fm.get(row).name === fv.pendingCtxName) {
                fv.pendingCtxName = ""
                fv.contextMenu(true, fv.pendingCtxPos.x, fv.pendingCtxPos.y)
            }
            if (fv.pendingRename !== "" && fm.get(row).name === fv.pendingRename) {
                fv.pendingRename = ""
                fv.startRename(row)
            }
        }
        onPathChanged: {
            fv.beginTransition()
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
            message(qsTr("Bağlanılıyor: %1").arg(pendingRemote))
            FileOps.openRemote(pendingRemote)
            return
        }
        p = FileOps.normalize(p)
        if (!FileOps.isDir(p)) { message(qsTr("“%1” bir klasör değil ya da erişilemiyor.").arg(p)); return }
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
        leaveName = FileOps.parentOf(from) === p ? FileOps.baseName(from) : ""
        if (leaveName !== "" && shownMode === "grid") zoomNav("leave", null, function () { fm.path = p })
        else fm.path = p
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
        leaveName = FileOps.baseName(from)
        var parentPath = FileOps.parentOf(from)
        if (shownMode === "grid") zoomNav("leave", null, function () { fm.path = parentPath })
        else fm.path = parentPath
        Places.visit(parentPath)
    }

    // ---- klasöre girme / çıkma geçişi ----
    // Izgarada row satırının FileIcon'u (yoksa null)
    function iconAt(row) {
        if (shownMode !== "grid") return null
        var cell = grid.itemAtIndex(row)
        if (!cell) return null
        for (var i = 0; i < cell.children.length; i++)
            if (cell.children[i].objectName === "fileIcon") return cell.children[i]
        return null
    }
    function iconRect(ic) {
        var p = ic.mapToItem(viewport, 0, 0)
        return Qt.rect(p.x, p.y, ic.width, ic.height)
    }
    // Eski görünümün anlık görüntüsünü alıp fn'i (yol değişimi) çalıştırır; geçiş türü kind
    function zoomNav(kind, liveItem, fn) {
        if (zoomBusy || viewport.width <= 0) { zoomKind = ""; fn(); return }
        zoomBusy = true
        zoomNext = function () {
            var ok = viewport.grabToImage(function (r) {
                zoomGrab = r
                snap.source = r.url
                snap.opacity = 1
                zoomKind = kind
                fn()
                zoomKind = ""
                zoomBusy = false
            })
            if (!ok) { zoomKind = ""; zoomBusy = false; fn() }
        }
        if (liveItem && !Config.reduceMotion) {
            coverAnim.target = liveItem
            coverAnim.from = liveItem.coverAngle
            coverAnim.restart()
        } else {
            zoomNext()
        }
    }
    // Yol değişince çağrılır: türüne göre geçişi başlatır
    function beginTransition() {
        enterAnim.stop(); folderZoomAnim.stop(); folderZoomBackAnim.stop()
        var kind = zoomKind
        zoomKind = ""
        if (kind === "enter" && enterFrom.width > 0) {
            folderZoomAnim.start()
        } else if (kind === "leave") {
            leavePending = true
            leaveFallback.restart()
        } else {
            snap.opacity = 0
            snap.source = ""
            enterAnim.restart()
        }
    }
    function startLeave(row) {
        if (!leavePending) return
        var ic = iconAt(row)
        if (!ic) return
        leavePending = false
        leaveFallback.stop()
        enterFrom = iconRect(ic)
        leaveRow = row
        folderZoomBackAnim.start()
        coverUpTimer.restart()
    }
    function endZoom() {
        snap.opacity = 0
        snap.source = ""
        snap.scale = 1; snap.x = 0; snap.y = 0
        viewport.scale = 1; viewport.opacity = 1; shift.x = 0; shift.y = 0
        zoomGrab = null
    }
    Timer {
        id: leaveFallback
        interval: 450
        onTriggered: {
            if (!fv.leavePending) return
            fv.leavePending = false
            snap.opacity = 0
            snap.source = ""
            enterAnim.restart()
        }
    }
    // kapak inme aşaması (girme) ve kalkma aşaması (çıkma)
    NumberAnimation {
        id: coverAnim
        property: "coverAngle"
        to: -82
        duration: Theme.dur(180)
        easing.type: Easing.OutCubic
        onFinished: if (fv.zoomNext) fv.zoomNext()
    }
    NumberAnimation { id: coverUp; property: "coverAngle"; to: 0; duration: Theme.dur(220); easing.type: Easing.OutCubic
                      onFinished: fv.leaveRow = -1 }
    Timer {
        id: coverUpTimer
        interval: 120
        onTriggered: {
            var ic = fv.iconAt(fv.leaveRow)
            if (ic && ic.liveItem && !Config.reduceMotion) {
                ic.liveItem.coverAngle = -82
                coverUp.target = ic.liveItem
                coverUp.from = -82
                coverUp.restart()
            } else fv.leaveRow = -1
        }
    }

    function activate(row, newTab) {
        var e = fm.get(row)
        if (!e.path) return
        if (e.isDir) {
            if (newTab) { openInNewTab(e.path); return }
            var ic = iconAt(row)
            if (ic) {
                enterFrom = iconRect(ic)
                zoomNav("enter", ic.liveItem, function () { go(e.path) })
            } else go(e.path)
        } else if (Picker.active) {
            pickFile(e.path)
        } else if (FileOps.isArchive(e.path) && !/\.jar$/i.test(e.path)) {
            if (newTab) message(qsTr("Arşiv açılıyor…"))
            FileOps.browseArchive(e.path)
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
        var name = FileOps.newFolder(fm.path, qsTr("Yeni klasör"))
        if (name) { pendingRename = name; fm.focusName = name; fm.refresh() }
    }
    function newFile() {
        var name = FileOps.newFile(fm.path, qsTr("Yeni metin dosyası.txt"))
        if (name) { pendingRename = name; fm.focusName = name; fm.refresh() }
    }

    // ---- seçim ve klavye ----
    function columns() { return shownMode === "grid" ? grid.cols : shownMode === "media" && mediaLoader.item ? mediaLoader.item.cols : 1 }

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
    // sürükleme destesi (sistem sürükleme görüntüsü ve ağza kayış), kaynak öğeler sürüklenirken soluklaşır
    DragDeck { id: deck; z: 50 }
    property alias dragDeck: deck
    // sınama için: tanımlıysa FileOps.drop yerine çağrılır
    property var dropHook: null
    property var dropLog: []
    function performDrop(urls, dest, action) {
        if (dropHook) dropHook(urls, dest, action)
        else FileOps.drop(urls, dest, action)
    }
    // sürükleme başlarken: seçili yollarla deste kurulur (basılan simge ilk kâğıt)
    function deckPrepare(icon) { deck.prepare(fm.selectedPaths(), icon) }
    function deckBegin(pt) { deck.begin(fm.selectedPaths(), fv, pt.x, pt.y) }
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
        // sütun görünümü: Sağ seçili klasöre girer, Sol üst klasöre çıkar
        if (shownMode === "columns" && colsLoader.item && (event.key === Qt.Key_Left || event.key === Qt.Key_Right)
                && !(mods & (Qt.AltModifier | Qt.ControlModifier | Qt.ShiftModifier))) {
            keyboardNav = true
            if (event.key === Qt.Key_Left) colsLoader.item.stepLeft(); else colsLoader.item.stepRight()
            event.accepted = true
            return
        }
        if (n === 0) return
        var cols = columns()
        var gridLike = shownMode === "grid" || shownMode === "media"
        var cur = v.currentIndex < 0 ? -1 : v.currentIndex
        var page = gridLike ? cols * Math.max(1, Math.floor(v.height / (shownMode === "media" ? v.cellHeight : grid.cellHeight)))
                            : Math.max(1, Math.floor(v.height / rowHeight) - 1)
        var next = -2
        switch (event.key) {
        case Qt.Key_Left: if (gridLike && !(mods & Qt.AltModifier)) next = cur - 1; break
        case Qt.Key_Right: if (gridLike && !(mods & Qt.AltModifier)) next = cur + 1; break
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
    NumberAnimation { id: scrollAnim; objectName: "scrollAnim"; property: "contentY"; duration: Theme.dur(160); easing.type: Easing.OutCubic }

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
        if (shownMode === "grid") {
            var cols = columns()
            var r0 = Math.max(0, Math.floor(y0 / grid.cellHeight)), r1 = Math.floor(y1 / grid.cellHeight)
            var c0 = Math.max(0, Math.floor(x0 / grid.cellWidth)), c1 = Math.min(cols - 1, Math.floor(x1 / grid.cellWidth))
            for (r = r0; r <= r1; r++)
                for (c = c0; c <= c1; c++) {
                    var i = r * cols + c
                    if (i < fm.count) rows.push(i)
                }
        } else {
            var a, b
            if (smart) {
                // başlıklar satır yüksekliğini değiştirir: konuma göre bul
                a = list.indexAt(10, Math.max(y0, list.originY)); b = list.indexAt(10, y1)
                if (a < 0) a = list.indexAt(10, y0 + 30)
                if (b < 0) b = list.indexAt(10, y1 - 30)
                if (b < 0 && y1 > list.contentHeight) b = fm.count - 1
                if (a < 0) a = 0
            } else {
                a = Math.max(0, Math.floor(y0 / rowHeight)); b = Math.min(fm.count - 1, Math.floor(y1 / rowHeight))
            }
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
    // eski görünümün anlık görüntüsü (geçişte viewport'un üstünde, kardeşi)
    Item {
        anchors.fill: parent
        clip: true
        z: 5
        visible: snap.opacity > 0
        Image {
            id: snap
            objectName: "folderSnap"
            width: viewport.width; height: viewport.height
            transformOrigin: Item.TopLeft
            cache: false
            opacity: 0
        }
    }
    Item {
        id: viewport
        objectName: "folderViewport"
        anchors.fill: parent
        clip: true
        transformOrigin: Item.TopLeft
        transform: Translate { id: shift }

        // klasör değişince içerik geliş yönünden kayarak belirir
        ParallelAnimation {
            id: enterAnim
            objectName: "folderEnterAnim"
            NumberAnimation { target: shift; property: "x"; from: 28 * fv.navDir; to: 0; duration: Theme.dur(200); easing.type: Easing.OutCubic }
            NumberAnimation { target: viewport; property: "opacity"; from: 0.15; to: 1; duration: Theme.dur(170); easing.type: Easing.OutQuad }
        }

        // girme: eski görünüm büyüyüp söner, yeni içerik girilen klasörün yerinden büyür
        ParallelAnimation {
            id: folderZoomAnim
            objectName: "folderZoomAnim"
            property int runs: 0
            onStarted: runs++
            onFinished: fv.endZoom()
            NumberAnimation { target: viewport; property: "scale"; from: 0.22; to: 1; duration: Theme.dur(480); easing.type: Easing.OutCubic }
            NumberAnimation { target: shift; property: "x"; from: (fv.enterFrom.x + fv.enterFrom.width / 2) * 0.78; to: 0; duration: Theme.dur(480); easing.type: Easing.OutCubic }
            NumberAnimation { target: shift; property: "y"; from: (fv.enterFrom.y + fv.enterFrom.height / 2) * 0.78; to: 0; duration: Theme.dur(480); easing.type: Easing.OutCubic }
            NumberAnimation { target: viewport; property: "opacity"; from: 0; to: 1; duration: Theme.dur(240); easing.type: Easing.OutQuad }
            NumberAnimation { target: snap; property: "scale"; from: 1; to: 1.12; duration: Theme.dur(480); easing.type: Easing.OutCubic }
            NumberAnimation { target: snap; property: "x"; from: 0; to: -viewport.width * 0.06; duration: Theme.dur(480); easing.type: Easing.OutCubic }
            NumberAnimation { target: snap; property: "y"; from: 0; to: -viewport.height * 0.06; duration: Theme.dur(480); easing.type: Easing.OutCubic }
            NumberAnimation { target: snap; property: "opacity"; from: 1; to: 0; duration: Theme.dur(320); easing.type: Easing.OutQuad }
        }
        // çıkma: eski içerik klasörün yerine küçülür, üst klasör geri gelir
        ParallelAnimation {
            id: folderZoomBackAnim
            objectName: "folderZoomBackAnim"
            property int runs: 0
            onStarted: runs++
            onFinished: fv.endZoom()
            NumberAnimation { target: snap; property: "scale"; from: 1; to: 0.22; duration: Theme.dur(420); easing.type: Easing.OutCubic }
            NumberAnimation { target: snap; property: "x"; from: 0; to: (fv.enterFrom.x + fv.enterFrom.width / 2) * 0.78; duration: Theme.dur(420); easing.type: Easing.OutCubic }
            NumberAnimation { target: snap; property: "y"; from: 0; to: (fv.enterFrom.y + fv.enterFrom.height / 2) * 0.78; duration: Theme.dur(420); easing.type: Easing.OutCubic }
            NumberAnimation { target: snap; property: "opacity"; from: 1; to: 0; duration: Theme.dur(360); easing.type: Easing.InQuad }
            NumberAnimation { target: viewport; property: "scale"; from: 1.06; to: 1; duration: Theme.dur(420); easing.type: Easing.OutCubic }
            NumberAnimation { target: shift; property: "x"; from: -viewport.width * 0.03; to: 0; duration: Theme.dur(420); easing.type: Easing.OutCubic }
            NumberAnimation { target: shift; property: "y"; from: -viewport.height * 0.03; to: 0; duration: Theme.dur(420); easing.type: Easing.OutCubic }
            NumberAnimation { target: viewport; property: "opacity"; from: 0.4; to: 1; duration: Theme.dur(300); easing.type: Easing.OutQuad }
        }

        DropArea {
            anchors.fill: parent
            keys: ["text/uri-list"]
            onDropped: (drop) => {
                if (!drop.hasUrls) return
                fv.performDrop(drop.urls, fm.path, drop.proposedAction)
                deck.end(false, null)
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
                if (fv.shownMode === "columns" || fv.shownMode === "media") return    // bu kiplerde kement seçimi yok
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
            visible: fv.shownMode === "grid"
            interactive: false
            model: fv.shownMode === "grid" ? fm : null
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
                // bırakma olayları (DropArea ve sınama çağırır): kapak açılır / kapanır / bırakılır
                function dropEnter() { if (cell.isDir && !cell.selected) fi.dropOpen = true }
                function dropExit() { fi.dropOpen = false }
                function dropIn(urls, action) {
                    var inApp = deck.active
                    fv.performDrop(urls, cell.path, action)
                    // uygulama içinden: deste ağza kayar, kapak sonda kapanır; dışarıdan: hemen kapanır
                    if (inApp) deck.end(true, fi)
                    else fi.dropOpen = false
                }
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

                // kart yalnız vuruş/bırakma alanıdır: dolgu ve kenar yok (seçim kalkma, ışık havuzu ve ad hapıyla gösterilir)
                Rectangle {
                    id: card
                    objectName: "gridCard"
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 3
                    width: Math.min(cell.width - 6, Math.max(fv.iconSize + 22, label.contentWidth + 16))
                    height: cell.height - 6
                    radius: Theme.rCard
                    color: dropHere.containsDrag ? Theme.tint(Theme.accent, 0.22) : "transparent"
                    border.width: 0
                }

                // seçili simgenin altında radyal ışık havuzu (Grafit beyaz, Süt koyu gölge, Renkli vurgu)
                Shape {
                    objectName: "gridPool"
                    width: 150; height: 150
                    x: (cell.width - width) / 2
                    y: 9 + fv.iconSize - 6 - height / 2
                    transform: Scale { yScale: 1 / 3; origin.y: 75 }
                    opacity: cell.selected ? 1 : 0
                    visible: opacity > 0
                    Behavior on opacity { NumberAnimation { duration: Theme.dur(Theme.normal) } }
                    ShapePath {
                        strokeColor: "transparent"
                        fillGradient: RadialGradient {
                            centerX: 75; centerY: 75; centerRadius: 75; focalX: 75; focalY: 75
                            GradientStop { position: 0; color: Theme.pool }
                            GradientStop { position: 1; color: Theme.tint(Theme.pool, 0) }
                        }
                        PathAngleArc { centerX: 75; centerY: 75; radiusX: 75; radiusY: 75; startAngle: 0; sweepAngle: 360 }
                    }
                }

                FileIcon {
                    id: fi
                    anchors.horizontalCenter: parent.horizontalCenter
                    // seçili: 4 px kalkar ve 1.07 büyür; üzerine gelinen: 3 px kalkar (klasörde içerik de kalkar)
                    y: 9 - (cell.selected ? 4 : hit.containsMouse ? 3 : 0)
                    scale: dropOpen ? 1.05 : cell.selected ? 1.07 : 1
                    Behavior on y { NumberAnimation { duration: Theme.dur(380); easing.type: Easing.OutBack } }
                    Behavior on scale { NumberAnimation { duration: Theme.dur(380); easing.type: Easing.OutBack } }
                    // canlı yalnızca üzerine gelinen, seçimin en son öğesi ve bırakma hedefi
                    // sürüklenen öğeler (kaynak) soluk; hedef klasör 1.05
                    opacity: fv.dragDeck.active && cell.selected ? 0.35 : (cell.hidden || cell.git === "ignored" ? 0.5 : 1)
                    live: cell.isDir && (hit.containsMouse || dropHere.containsDrag || dropOpen || (cell.selected && fv.liveRow === cell.index) || fv.leaveRow === cell.index)
                    lift: cell.isDir && (hit.containsMouse || cell.selected || dropHere.containsDrag) ? 1 : 0
                    size: fv.iconSize
                    isDir: cell.isDir
                    iconName: cell.icon
                    path: cell.path
                    thumbable: cell.thumbable
                    mtime: cell.mtime
                }
                GitBadge { status: cell.git; anchors.left: fi.left; anchors.bottom: fi.bottom; anchors.leftMargin: -2; anchors.bottomMargin: -2 }
                TagDots { tags: cell.tags; anchors.right: fi.right; anchors.top: fi.top; anchors.rightMargin: -4 }
                // sembolik bağ: köşede Arbor'un ok rozeti (temanın çizgi rengi, zemin rengi bir halkada)
                Rectangle {
                    visible: cell.link
                    anchors.right: fi.right
                    anchors.bottom: fi.bottom
                    width: 18; height: 18; radius: 9
                    color: Theme.canvas
                    border.width: 1
                    border.color: Theme.line
                    Image {
                        anchors.centerIn: parent
                        width: 12; height: 12
                        sourceSize: Qt.size(24, 24)
                        source: Theme.icon(FileOps.linkIcon)
                    }
                }

                // ad hapı (seçili) ve klavye odağı halkası: hapın çevresinde, kare değil
                Rectangle {
                    objectName: "namePill"
                    visible: !cell.renaming && (cell.selected || cell.isCurrent)
                    anchors.centerIn: label
                    width: label.contentWidth + 18
                    height: label.contentHeight + 4
                    radius: height / 2
                    color: cell.selected ? Theme.pillBg : "transparent"
                    border.width: 0
                    Rectangle {
                        objectName: "focusRing"
                        visible: cell.isCurrent
                        anchors.fill: parent
                        anchors.margins: -3
                        radius: height / 2
                        color: "transparent"
                        border.width: 2
                        border.color: Theme.ring
                    }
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
                    font.weight: cell.selected ? Font.DemiBold : Font.Normal
                    color: cell.selected ? Theme.pillText : cell.hidden ? Theme.dim : Theme.text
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
                        fv.deckPrepare(cell.icon)
                        ghost.Drag.imageSource = Qt.binding(function () { return deck.image.toString() !== "" ? deck.image : Theme.icon(cell.icon) })
                    }
                    onReleased: (mouse) => fv.releaseItem(cell.index, mouse, dragged)
                    onDoubleClicked: (mouse) => { if (mouse.button === Qt.LeftButton) fv.activate(cell.index, false) }
                    onClicked: (mouse) => { if (mouse.button === Qt.MiddleButton) fv.activate(cell.index, true) }
                    drag.onActiveChanged: if (drag.active) { dragged = true; fv.deckBegin(hit.mapToItem(fv, hit.mouseX, hit.mouseY)) }
                    onCanceled: deck.end(false, null)
                }
                Item {
                    id: ghost
                    Drag.onDragFinished: deck.end(false, null)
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
                    objectName: "gridDrop"
                    enabled: cell.isDir && !cell.selected
                    keys: ["text/uri-list"]
                    onEntered: (drag) => cell.dropEnter()
                    onExited: cell.dropExit()
                    onPositionChanged: (drag) => { if (deck.active) { var p = dropHere.mapToItem(fv, drag.x, drag.y); deck.move(p.x, p.y) } }
                    onDropped: (drop) => { cell.dropIn(drop.urls, drop.proposedAction); drop.accept(Qt.CopyAction) }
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
            visible: fv.shownMode === "list"
            interactive: false
            model: fv.shownMode === "list" ? fm : null
            currentIndex: -1
            cacheBuffer: 600
            bottomMargin: 16
            headerPositioning: fv.smart ? ListView.InlineHeader : ListView.OverlayHeader
            highlightFollowsCurrentItem: false
            ScrollBar.vertical: PScrollBar {}
            readonly property int wDate: 150
            readonly property int wKind: width > 760 ? 180 : 0
            readonly property int wSize: 90
            readonly property bool showRel: fm.searching

            header: Item {
                width: list.width
                height: fv.smart ? (latestCard.item ? latestCard.item.implicitHeight : 0) : colHeader.height
                Loader {
                    id: latestCard
                    active: fv.smart
                    visible: fv.smart
                    width: parent.width
                    height: item ? item.implicitHeight : 0
                    sourceComponent: LatestCard {}
                }
                Rectangle {
                id: colHeader
                visible: !fv.smart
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
                    HeaderCell { Layout.fillWidth: true; label: qsTr("Ad"); key: "name" }
                    HeaderCell { Layout.preferredWidth: list.wDate; label: qsTr("Değiştirilme"); key: "modified" }
                    HeaderCell { Layout.preferredWidth: list.wKind; visible: list.wKind > 0; label: qsTr("Tür"); key: "type" }
                    HeaderCell { Layout.preferredWidth: list.wSize; label: qsTr("Boyut"); key: "size"; alignRight: true }
                }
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
                required property string groupLabel
                readonly property bool renaming: fv.renamingRow === index
                readonly property bool isCurrent: fv.keyboardNav && list.currentIndex === index && fv.activeFocus
                readonly property real gh: groupLabel !== "" ? 34 : 0

                width: list.width
                height: fv.rowHeight + gh

                Text {
                    visible: row.gh > 0
                    x: 22
                    y: 10
                    textFormat: Text.PlainText
                    text: row.groupLabel
                    font.pixelSize: Theme.fsSmall
                    font.weight: Font.DemiBold
                    font.letterSpacing: 0.3
                    color: Theme.dim
                }

                // seçili satır: yuvarlak, kabarık cam hap (üst kenar ışığı + hafif gölge); üzerine gelinen çok hafif aydınlanır
                Rectangle {
                    objectName: "listRowBg"
                    anchors.fill: parent
                    anchors.leftMargin: 6
                    anchors.rightMargin: 6
                    anchors.topMargin: row.gh + 1
                    anchors.bottomMargin: 1
                    radius: height / 2
                    color: rowDrop.containsDrag ? Theme.tint(Theme.accent, 0.35)
                         : row.selected ? Theme.rowSel
                         : rowHit.containsMouse ? Theme.hover : "transparent"
                    border.width: row.isCurrent || rowDrop.containsDrag ? 2 : 0
                    border.color: rowDrop.containsDrag ? Theme.accent : Theme.ring
                    Rectangle {
                        // üst kenar ışığı
                        visible: row.selected
                        anchors.fill: parent
                        anchors.margins: 1
                        radius: height / 2
                        color: "transparent"
                        border.width: 1
                        border.color: Qt.rgba(Theme.glassHi.r, Theme.glassHi.g, Theme.glassHi.b, Theme.glassHi.a * 0.6)
                        z: 1
                    }
                    layer.enabled: row.selected
                    layer.effect: MultiEffect {
                        shadowEnabled: true
                        shadowColor: Theme.glassDrop
                        shadowVerticalOffset: 1
                        shadowBlur: 0.3
                    }
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.topMargin: row.gh
                    anchors.leftMargin: 16
                    anchors.rightMargin: 16
                    spacing: 0
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10
                        FileIcon {
                            size: 22
                            iconName: row.icon
                            path: row.path
                            thumbable: row.thumbable
                            mtime: row.mtime
                            opacity: fv.dragDeck.active && row.selected ? 0.35 : (row.hidden || row.git === "ignored" ? 0.5 : 1)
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
                    anchors.topMargin: row.gh
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                    drag.target: rowGhost
                    drag.threshold: 8
                    property bool dragged: false
                    onPressed: (mouse) => {
                        dragged = false
                        fv.pressItem(row.index, mouse, rowHit)
                        rowGhost.Drag.mimeData = { "text/uri-list": fv.dragUris() }
                        fv.deckPrepare(row.icon)
                        rowGhost.Drag.imageSource = Qt.binding(function () { return deck.image.toString() !== "" ? deck.image : Theme.icon(row.icon) })
                    }
                    onReleased: (mouse) => fv.releaseItem(row.index, mouse, dragged)
                    onDoubleClicked: (mouse) => { if (mouse.button === Qt.LeftButton) fv.activate(row.index, false) }
                    onClicked: (mouse) => { if (mouse.button === Qt.MiddleButton) fv.activate(row.index, true) }
                    drag.onActiveChanged: if (drag.active) { dragged = true; fv.deckBegin(rowHit.mapToItem(fv, rowHit.mouseX, rowHit.mouseY)) }
                }
                Item {
                    id: rowGhost
                    Drag.onDragFinished: deck.end(false, null)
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
                    anchors.topMargin: row.gh
                    enabled: row.isDir && !row.selected
                    keys: ["text/uri-list"]
                    onDropped: (drop) => {
                        fv.performDrop(drop.urls, row.path, drop.proposedAction)
                        drop.accept(Qt.CopyAction)
                        deck.end(false, null)
                    }
                }
            }
        }

        // -------- sütun ve medya görünümleri (yalnızca seçilince oluşturulur) --------
        Loader {
            id: colsLoader
            anchors.fill: parent
            active: fv.shownMode === "columns"
            visible: active
            sourceComponent: Component { ColumnsView { host: fv } }
        }
        Loader {
            id: mediaLoader
            anchors.fill: parent
            active: fv.shownMode === "media"
            visible: active
            sourceComponent: Component { MediaView { host: fv } }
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
            objectName: "loadBar"
            readonly property bool animating: loadAnim.running
            visible: loadDelay.shown
            // "Hareketleri azalt": çizgi koşmaz, yükleme sürdükçe tam genişlikte durur
            width: Theme.reduceMotion ? parent.width : parent.width * 0.25
            height: 2
            radius: 1
            color: Theme.accent
            SequentialAnimation on x {
                id: loadAnim
                running: loadBar.visible && !Theme.reduceMotion
                loops: Animation.Infinite
                onRunningChanged: if (!running) loadBar.x = 0
                NumberAnimation { from: -loadBar.width; to: viewport.width; duration: Theme.dur(900); easing.type: Easing.InOutQuad }
            }
        }
        Timer {
            id: loadDelay
            objectName: "loadDelay"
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
                source: Theme.icon(fm.error ? "dialog-warning|folder-locked"
                        : fm.searching || fm.filterText ? "edit-find|system-search"
                        : fv.inTrash ? FileOps.trashIcon() : "arbor-folder::|folder-open|folder")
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
                    : fm.searching && fm.searchKind === "tag" ? qsTr("“%1” etiketli öğe bulunamadı").arg(fm.searchQuery)
                    : fm.searching && fm.searchKind === "content" ? qsTr("İçinde “%1” geçen dosya bulunamadı").arg(fm.searchQuery)
                    : fm.searching ? qsTr("“%1” için bu klasörün altında bir şey bulunamadı").arg(fm.searchQuery)
                    : fm.filterText ? qsTr("Bu klasörde “%1” ile eşleşen öğe yok").arg(fm.filterText)
                    : fv.inTrash ? qsTr("Çöp boş")
                    : fm.mediaMode && fm.mediaHidden > 0 ? qsTr("Bu klasörde resim ya da video yok")
                    : fm.totalCount > 0 ? qsTr("Bu klasörde yalnızca gizli öğeler var") : qsTr("Bu klasör boş")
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
                    : fm.searching ? qsTr("Farklı bir sözcük deneyin.")
                    : fm.filterText ? qsTr("Enter ile alt klasörlerde ada göre, Shift+Enter ile dosya içeriklerinde arayabilirsiniz.")
                    : fm.mediaMode && fm.mediaHidden > 0 ? qsTr("%n öğe gizli. Hepsini görmek için Ctrl+1 ya da Ctrl+2.", "", fm.mediaHidden)
                    : fv.inTrash ? "" : fm.totalCount > 0 ? qsTr("Göstermek için Ctrl+H.")
                    : qsTr("Dosyaları buraya sürükleyin ya da yeni bir klasör oluşturun.")
            }
            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: 6
                spacing: 8
                PButton {
                    visible: fm.error !== "" && fv.canBack
                    text: qsTr("Geri dön")
                    onClicked: fv.back()
                }
                PButton {
                    visible: fm.filterText !== "" && !fm.searching && !fm.error
                    primary: true
                    text: qsTr("Alt klasörlerde ara")
                    onClicked: fm.searchRecursive(fm.filterText)
                }
                PButton {
                    visible: fm.filterText !== "" && !fm.searching && !fm.error
                    text: qsTr("İçerikte ara")
                    onClicked: fm.searchContent(fm.filterText)
                }
                PButton {
                    visible: !fm.error && !fm.filterText && !fm.searching && !fv.inTrash && fm.totalCount === 0
                    text: qsTr("Yeni klasör")
                    onClicked: fv.newFolder()
                }
            }
        }
    }

    Keys.onPressed: (event) => handleKey(event)

    // İndirilenler: en son inen dosya ya da şu an inen dosya, listenin başında büyük bir kartta
    component LatestCard: Item {
        id: lc
        readonly property var d: fv.latest
        readonly property bool has: !!d && !!d.path
        readonly property bool dl: !!d && !!d.downloading
        visible: has || dl
        implicitHeight: has || dl ? 112 : 0

        Rectangle {
            anchors.fill: parent
            anchors.leftMargin: 14
            anchors.rightMargin: 14
            anchors.topMargin: 10
            anchors.bottomMargin: 4
            radius: Theme.rCard
            color: Theme.raised
            border.width: 1
            border.color: lc.has && lc.d.fresh ? Theme.tint(Theme.accent, 0.6) : Theme.line

            RowLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 14
                FileIcon {
                    Layout.preferredWidth: 56
                    Layout.preferredHeight: 56
                    size: 56
                    iconName: lc.has ? lc.d.icon : "arbor-folder:downloads:|folder-download|folder"
                    path: lc.has ? lc.d.path : ""
                    thumbable: lc.has && lc.d.thumbable
                    Item {
                        id: cardGhost
                        Drag.active: cardDrag.drag.active
                        Drag.dragType: Drag.Automatic
                        Drag.supportedActions: Qt.CopyAction | Qt.MoveAction | Qt.LinkAction
                        Drag.proposedAction: Qt.MoveAction
                        Drag.hotSpot.x: 24
                        Drag.hotSpot.y: 24
                    }
                    MouseArea {
                        id: cardDrag
                        anchors.fill: parent
                        enabled: lc.has
                        cursorShape: Qt.OpenHandCursor
                        drag.target: cardGhost
                        drag.threshold: 8
                        onPressed: {
                            cardGhost.Drag.mimeData = { "text/uri-list": "file://" + encodeURI(lc.d.path).replace(/#/g, "%23").replace(/\?/g, "%3F") }
                            cardGhost.Drag.imageSource = Theme.icon(lc.d.icon)
                        }
                        onDoubleClicked: FileOps.openFile(lc.d.path)
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    Text {
                        textFormat: Text.PlainText
                        text: !lc.has ? qsTr("İNİYOR…") : lc.d.fresh ? qsTr("AZ ÖNCE İNDİ") : qsTr("SON İNEN")
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        font.letterSpacing: 0.8
                        color: !lc.has || lc.d.fresh ? Theme.accent : Theme.faint
                    }
                    Text {
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                        text: lc.has ? lc.d.label : lc.d.downloading
                        elide: Text.ElideMiddle
                        font.pixelSize: Theme.fsLead
                        font.weight: Font.DemiBold
                        color: Theme.text
                    }
                    Text {
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                        text: (lc.has ? lc.d.ago + "  ·  " + lc.d.sizeText + (lc.d.kind ? "  ·  " + lc.d.kind : "") : lc.d.downloadingSize)
                              + (lc.has && lc.dl ? qsTr("   ·   şu an iniyor: %1").arg(lc.d.downloading) : "")
                        elide: Text.ElideRight
                        font.pixelSize: Theme.fsSmall
                        color: Theme.dim
                    }
                }
                RowLayout {
                    visible: lc.has
                    spacing: 6
                    PButton { primary: true; text: qsTr("Aç"); onClicked: FileOps.openFile(lc.d.path) }
                    PButton { text: qsTr("Seç"); onClicked: { fm.select(fm.indexOfName(lc.d.name), 0); fv.forceActiveFocus() } }
                    PButton { text: qsTr("Çöpe at"); onClicked: FileOps.trash([lc.d.path]) }
                }
            }
        }
    }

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
