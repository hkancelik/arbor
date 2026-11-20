import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Shapes
import QtCore
import Arbor

ApplicationWindow {
    id: win
    property string startPath
    property string startSelect
    property bool waitForRequest: false
    // Hızlı başlatma: pencere gizli başlar/gizlenir, ilk istek gelince gösterilir; gizliyken gelen istek oturumu sıfırdan açar
    property bool startHidden: false
    property bool freshOnShow: startHidden
    // gizliyken (hızlı başlatma) sürücü taraması boşuna çalışmasın
    onVisibleChanged: Places.setPaused(!visible)
    readonly property int tabCount: tabs.count

    width: 1280
    height: 800
    minimumWidth: 720
    minimumHeight: 440
    visible: !startHidden
    color: Theme.canvas
    title: Picker.active ? (Picker.title || (Picker.mode === "open" ? qsTr("Dosya seç") : qsTr("Farklı kaydet"))) + " — Arbor"
                         : (cv ? cv.title : "") + " — Arbor"
    font.pixelSize: Theme.fs

    Settings {
        id: prefs
        category: "ui"
        property string viewMode: "grid"
        property int iconSize: 64
        property bool showHidden: false
        property bool previewVisible: true
        property int sidebarWidth: 228
        property int previewWidth: 300
        property string sortKey: "name"
        property bool sortAscending: true
        property bool foldersFirst: true
        property bool hiddenLast: false
        property string lastPath: ""
        property bool panelVisible: false
        property int panelHeight: 220
    }

    // ---- sekmeler ----
    ListModel { id: tabs }
    property int currentTab: 0
    readonly property var page: tabRepeater.count > currentTab ? tabRepeater.itemAt(currentTab) : null
    readonly property var cv: page ? page.view : null
    readonly property var cm: cv ? cv.model : null
    readonly property int selCount: cm ? cm.selectionCount : 0
    readonly property string curMode: cv ? cv.effectiveViewMode : prefs.viewMode
    readonly property int curIconSize: cv ? cv.effectiveIconSize : prefs.iconSize
    function _saveFolderProp(obj) {
        if (Config.perFolderView && cv && cv.path && !cv.model.searching && !cv.modeOverride)
            Places.setFolderProps(cv.path, obj)
    }
    // Görünüm kipi: bölünmüş görünümde yalnızca etkin bölme, aksi halde genel tercih (kaydedilir)
    function setViewMode(m) {
        if (page && page.setPaneMode(m)) {
            prefs.viewMode = m
            _saveFolderProp({ viewMode: m })
        }
    }
    readonly property bool modalOpen: palette.opened || quick.opened || confirm.opened || keysHelp.opened || conflict.opened || batchRename.opened || input.opened || netDialog.opened || cloudDialog.opened || cloudPass.opened || wallDialog.opened || settingsDialog.opened || undoHistory.opened || usageDialog.opened || dupDialog.opened || permsDialog.opened

    Component.onCompleted: {
        if (startHidden) Places.setPaused(true)
        if (waitForRequest) { requestFallback.start(); return }
        var p = startPath || Config.startFolder(prefs.lastPath)
        tabs.append({ startPath: p, startSelect: startPath ? startSelect : "" })
    }
    // D-Bus ile başlatıldı ama istek gelmediyse ev klasörünü aç
    Timer { id: requestFallback; interval: 2500; onTriggered: if (tabs.count === 0) win.openTab(FileOps.homePath()) }

    Connections {
        target: Picker
        function onRiskConfirm(paths, title, message) {
            confirm.ask(title, message, qsTr("Yine de devam et"), function () { Picker.acceptRisky(paths) }, true)
        }
    }

    // Diğer uygulamaların "klasörde göster" istekleri ve ikinci `arbor` çağrıları
    Connections {
        target: Bus
        function onRequested(mode, paths, token) {
            var fresh = !win.visible && win.freshOnShow && win.cv
            if (fresh) win.resetSession()
            for (var i = 0; i < paths.length; i++) {
                var p = paths[i]
                var asDir = mode === "folders" && FileOps.isDir(p)
                var dir = asDir ? p : FileOps.parentOf(p)
                var name = asDir ? "" : FileOps.baseName(p)
                if (fresh && i === 0) win.openHere(dir, name)
                else win.showPath(dir, name)
            }
            if (mode === "properties") prefs.previewVisible = true
            win.freshOnShow = false
            if (!win.visible) win.show()
            if (win.visibility === Window.Minimized) win.showNormal()
            win.raise()
            win.requestActivate()
        }
    }
    // Gizli pencere yeniden gösterilirken eski sekmeler kalmasın: tek sekme, istenen klasörde
    function resetSession() {
        currentTab = 0
        while (tabs.count > 1) tabs.remove(tabs.count - 1)
    }
    function openHere(dir, name) {
        if (!cv) return
        if (cv.path === dir) {
            if (name) { cv.model.focusName = name; cv.model.refresh() }
            return
        }
        if (name) cv.model.focusName = name
        cv.go(dir)
    }
    function showPath(dir, name) {
        for (var i = 0; i < tabRepeater.count; i++) {
            var pg = tabRepeater.itemAt(i)
            if (pg && pg.view.path === dir) {
                currentTab = i
                if (name) { pg.view.model.focusName = name; pg.view.model.refresh() }
                return
            }
        }
        openTab(dir, name)
    }
    onClosing: (close) => {
        if (Picker.active) { Picker.cancel(); return }
        if (cv) prefs.lastPath = cv.path
        if (Resident.enabled) {
            // süreç arka planda hazır kalır: sonraki açılış pencereyi yeniden kurmaz
            close.accepted = false
            win.freshOnShow = true
            win.resetSession()   // sonraki açılış zaten tek sekmeyle başlar; eski sekmeler bellekte beklemesin
            win.hide()
        }
    }
    // gizlendikten kısa süre sonra (yeniden açılmadıysa) JS ve Python çöpünü toplayıp belleği sisteme geri ver
    Timer {
        interval: 5000
        running: !win.visible && Resident.enabled
        onTriggered: { gc(); Resident.trimMemory() }
    }

    function openTab(path, select) {
        tabs.append({ startPath: path, startSelect: select || "" })
        currentTab = tabs.count - 1
    }
    function closeTab(i) {
        if (tabs.count <= 1) return
        if (i === currentTab && i === tabs.count - 1) currentTab = i - 1
        tabs.remove(i)
        if (currentTab >= tabs.count) currentTab = tabs.count - 1
        if (cv) cv.forceActiveFocus()
    }
    onCurrentTabChanged: if (cv) cv.forceActiveFocus()

    function sel() { return cm ? cm.selectedPaths() : [] }
    function toast(msg, undo) { toastItem.show(msg, undo, false) }
    function zoom(step) {
        var cur = win.curIconSize
        var next = Math.max(32, Math.min(192, cur + step * 16))
        prefs.iconSize = next
    }

    Connections {
        target: FileOps
        function onWithoutLocationFound(folder, list) {
            if (!cv || cv.path !== folder) return
            if (list.length === 0) { toastItem.show(qsTr("Bu klasörde konumsuz fotoğraf yok"), false, false); return }
            cm.selectPaths(list.join("\n"))
            toastItem.show(qsTr("%n konumsuz fotoğraf seçildi — sağ tık → Konum ekle…", "", list.length), false, false)
        }
        function onArchiveReady(dir) { if (cv) cv.go(dir) }
        function onNotify(msg, undo) { toastItem.show(msg, undo, false) }
        function onFailed(msg) { toastItem.show(msg, false, true) }
        function onUntrustedLauncher(path, name, command) {
            confirm.ask(qsTr("Bu dosya bir program çalıştırmak istiyor"),
                        qsTr("“%1” bir uygulama kısayolu%2. İndirilen ya da başka bir yerden gelen kısayollar zararlı olabilir.\n\nÇalıştıracağı komut:\n%3\n\nÇalıştırırsanız, dosya değişmediği sürece bir daha sorulmaz.")
                            .arg(FileOps.baseName(path)).arg(name ? qsTr(" (kendini “%1” olarak tanıtıyor)").arg(name) : "").arg(command),
                        qsTr("Yine de çalıştır"), function () { FileOps.runUntrustedLauncher(path, command) }, true)
        }
        function onUntrustedProgram(path, kind) {
            confirm.ask(qsTr("Bu dosya bir program"),
                        qsTr("“%1” (%2) açıldığında bilgisayarınızda program olarak çalışabilir. İndirilen ya da başka bir yerden gelen programlar bilgisayarınızı ele geçirebilir.\n\nKonum: %3")
                            .arg(FileOps.baseName(path)).arg(kind).arg(path),
                        qsTr("Yine de çalıştır"), function () { FileOps.openProgramAnyway(path) }, true)
        }
        function onUnsafeTerminal(path) {
            confirm.ask(qsTr("Bu klasördeki git deposu komut çalıştırabilir"),
                        qsTr("Deponun kendi ayarlarında git çağrıldığında dış program çalıştıran anahtarlar var (ör. core.fsmonitor). Terminalin istemi git'i çağırdığı anda bu komutlar çalışır. İndirdiğiniz ya da güvenmediğiniz bir depoysa açmayın.\n\n%1").arg(path),
                        qsTr("Yine de aç"), function () { FileOps.openTerminalAnyway(path) }, true)
        }
        function onPasteConfirm(dest, paths, cut) {
            var names = paths.slice(0, 8).map(function (p) { return p }).join("\n") + (paths.length > 8 ? qsTr("\n… ve %n öğe daha", "", paths.length - 8) : "")
            confirm.ask(cut ? qsTr("%n öğe başka bir uygulamadan taşınsın mı?", "", paths.length) : qsTr("%n öğe başka bir uygulamadan buraya kopyalansın mı?", "", paths.length),
                        cut ? qsTr("Pano Arbor dışından geldi. Şu öğeler bulundukları yerden alınıp %1 klasörüne taşınacak:\n\n%2").arg(FileOps.baseName(dest)).arg(names)
                            : qsTr("Pano Arbor dışından geldi. Şu öğeler %1 klasörüne kopyalanacak:\n\n%2").arg(FileOps.baseName(dest)).arg(names),
                        cut ? qsTr("Taşı") : qsTr("Kopyala"), function () { FileOps.pasteConfirmed(dest) }, true)
        }
        function onRevealed(dir, name) {
            if (cv && cv.path === dir) { cv.model.focusName = name; cv.model.refresh() }
        }
    }

    Connections {
        target: Places
        function onFormatDone(err) {
            if (err) toastItem.show(qsTr("Biçimlendirilemedi: %1").arg(err), false, true)
            else toastItem.show(qsTr("Bellek biçimlendirildi"), true, false)
        }
        function onLabelDone(label, err) {
            if (err) toastItem.show(qsTr("Etiket değiştirilemedi: %1").arg(err), false, true)
            else toastItem.show(qsTr("Etiket “%1” olarak yazıldı").arg(label), true, false)
        }
        function onMountFailed(msg) { toastItem.show(qsTr("Sürücü bağlanamadı: %1").arg(msg), false, true) }
    }
    Connections {
        target: Cloud
        function onNotify(msg) { toastItem.show(msg, false, false) }
        function onFailed(msg) { toastItem.show(msg, false, true) }
        function onPasswordNeeded(name) { cloudPass.unlock(name) }
        // kilitlenince bağlantılar kesilir: bulut klasöründe kalan sekmeler ev klasörüne döner
        function onLocking() {
            for (var i = 0; i < tabRepeater.count; i++) {
                var pg = tabRepeater.itemAt(i)
                if (!pg) continue
                for (var v of [pg.view, pg.other])
                    if (v && Cloud.rootOf(v.path) !== "") v.go(FileOps.homePath())
            }
        }
    }
    // bulut hesaplarının boşta bağlantı kesmesi için açık sekmelerin yolları dakikada bir bildirilir
    Timer {
        interval: 60000
        running: true
        repeat: true
        onTriggered: {
            var paths = []
            for (var i = 0; i < tabRepeater.count; i++) {
                var pg = tabRepeater.itemAt(i)
                if (!pg) continue
                if (pg.view) paths.push(pg.view.path)
                if (pg.other) paths.push(pg.other.path)
            }
            Cloud.touch(paths)
        }
    }
    Connections {
        target: Plasma
        function onNotify(msg) { toastItem.show(msg, false, false) }
        function onFailed(msg) { toastItem.show(msg, false, true) }
    }

    // ---- eylemler (menüler, palet ve kısayollar ortak kullanır) ----
    Action { id: aOpen; property string keys: "Enter"; text: qsTr("Aç"); icon.name: "document-open"; enabled: selCount > 0; onTriggered: cv.openSelection() }
    Action { id: aOpenTab; text: qsTr("Yeni sekmede aç"); icon.name: "tab-new"; onTriggered: { var s = sel(); for (var i = 0; i < s.length; i++) if (FileOps.isDir(s[i])) openTab(s[i]) } }
    Action { id: aCut; property string keys: "Ctrl+X"; text: qsTr("Kes"); icon.name: "edit-cut"; enabled: selCount > 0 && !cv.inTrash; onTriggered: FileOps.setClipboard(sel(), true) }
    Action { id: aCopy; property string keys: "Ctrl+C"; text: qsTr("Kopyala"); icon.name: "edit-copy"; enabled: selCount > 0; onTriggered: FileOps.setClipboard(sel(), false) }
    Action {
        id: aPaste; property string keys: "Ctrl+V"; text: qsTr("Yapıştır"); icon.name: "edit-paste"
        enabled: FileOps.canPaste && cv && !cv.inTrash
        onTriggered: {
            var s = sel()
            var into = s.length === 1 && FileOps.isDir(s[0]) && itemMenu.opened ? s[0] : cv.path
            FileOps.paste(into)
        }
    }
    Action {
        id: aRename; property string keys: "F2"; text: selCount > 1 ? qsTr("Toplu yeniden adlandır…") : qsTr("Yeniden adlandır"); icon.name: "edit-rename"
        enabled: selCount > 0 && !cv.inTrash
        onTriggered: selCount > 1 ? batchRename.start(sel()) : cv.startRename(-1)
    }
    Action { id: aExtract; text: qsTr("Buraya aç"); icon.name: "archive-extract|ark"; enabled: selCount > 0; onTriggered: FileOps.extractHere(sel()) }
    Action { id: aTrash; property string keys: "Delete"; text: qsTr("Çöpe taşı"); icon.name: FileOps.trashIcon(); enabled: selCount > 0 && !cv.inTrash; onTriggered: FileOps.trash(sel()) }
    Action {
        id: aDelete; property string keys: "Shift+Delete"; text: qsTr("Kalıcı olarak sil…"); icon.name: "edit-delete-shred|edit-delete"; enabled: selCount > 0
        onTriggered: {
            var s = sel()
            if (!Config.confirmDelete) { FileOps.deletePermanently(s); return }
            confirm.ask(s.length === 1 ? qsTr("“%1” kalıcı olarak silinsin mi?").arg(FileOps.baseName(s[0])) : qsTr("%n öğe kalıcı olarak silinsin mi?", "", s.length),
                        qsTr("Bu işlem geri alınamaz; öğeler çöpe gitmez."), qsTr("Kalıcı olarak sil"), function () { FileOps.deletePermanently(s) })
        }
    }
    Action { id: aZip; text: qsTr("ZIP olarak sıkıştır"); icon.name: "application-zip|package-x-generic"; enabled: selCount > 0 && !cv.inTrash; onTriggered: FileOps.compress(sel(), "zip") }
    Action { id: aRestore; text: qsTr("Geri yükle"); icon.name: "edit-undo"; enabled: selCount > 0; onTriggered: FileOps.restoreFromTrash(sel()) }
    // Dolphin'de Çoğalt Ctrl+D'dir; Arbor'da Ctrl+D sabitlemeye bağlı olduğu için Ctrl+Shift+D
    Action { id: aDuplicate; property string keys: "Ctrl+Shift+D"; text: qsTr("Çoğalt"); icon.name: "edit-duplicate|edit-copy"; enabled: selCount > 0 && cv && !cv.inTrash; onTriggered: FileOps.duplicate(sel()) }
    Action { id: aLink; text: qsTr("Bağlantı oluştur"); icon.name: "insert-link|emblem-symbolic-link"; enabled: selCount > 0 && cv && !cv.inTrash; onTriggered: FileOps.makeLinks(sel()) }
    Action {
        id: aPermissions; property string keys: "Alt+Return"; text: qsTr("İzinler…"); icon.name: "document-properties|dialog-password"
        enabled: selCount > 0 && !(cv && cv.inTrash)
        onTriggered: permsDialog.start(sel())
    }
    Action {
        id: aToggleExec
        text: itemMenu.allExec ? qsTr("Çalıştırma iznini kaldır") : qsTr("Program olarak çalıştırılabilir yap")
        icon.name: "application-x-executable|system-run"
        enabled: itemMenu.allRegularFiles && !(cv && cv.inTrash)
        onTriggered: FileOps.toggleExecutable(win.sel())
    }
    Action { id: aCopyPath; property string keys: "Ctrl+Shift+C"; text: qsTr("Yolu kopyala"); icon.name: "edit-copy-path|edit-copy"; onTriggered: { var s = sel(); FileOps.copyText(s.length ? s.join("\n") : cv.path) } }
    Action { id: aPin; property string keys: "Ctrl+D"; text: qsTr("Kenar çubuğuna sabitle"); icon.name: "window-pin|pin"; onTriggered: { var s = sel(); if (s.length === 0) s = [cv.path]; for (var i = 0; i < s.length; i++) Places.pin(s[i]) } }
    Action { id: aQuick; property string keys: "Boşluk"; text: qsTr("Hızlı bakış"); icon.name: "view-preview|document-preview"; onTriggered: quick.toggle() }
    Action { id: aNewFolder; property string keys: "Ctrl+Shift+N"; text: qsTr("Yeni klasör"); icon.name: "folder-new"; enabled: cv && !cv.inTrash; onTriggered: cv.newFolder() }
    Action { id: aNewFile; text: qsTr("Yeni metin dosyası"); icon.name: "document-new"; enabled: cv && !cv.inTrash; onTriggered: cv.newFile() }
    Action {
        id: aPanel; property string keys: "F4"; text: qsTr("Terminal"); icon.name: "utilities-terminal"; checkable: true; checked: prefs.panelVisible
        onTriggered: { prefs.panelVisible = !prefs.panelVisible; if (prefs.panelVisible) Qt.callLater(cmdPanel.focusInput); else if (cv) cv.forceActiveFocus() }
    }
    Action { id: aTerminal; property string keys: "Shift+F4"; text: qsTr("Konsole'da aç"); icon.name: "utilities-terminal"; onTriggered: FileOps.openTerminal(cv.path) }
    Action {
        id: aHidden; property string keys: "Ctrl+H"; text: qsTr("Gizli dosyaları göster"); icon.name: "view-hidden"; checkable: true
        checked: cv ? cv.effectiveShowHidden : prefs.showHidden
        onTriggered: {
            var next = !(cv ? cv.effectiveShowHidden : prefs.showHidden)
            prefs.showHidden = next
            _saveFolderProp({ showHidden: next })
        }
    }
    Action { id: aSplit; property string keys: "F3"; text: qsTr("Bölünmüş görünüm"); icon.name: "view-split-left-right"; checkable: true; checked: page ? page.split : false; onTriggered: page.toggleSplit() }
    Action { id: aCopyOther; text: qsTr("Diğer bölmeye kopyala"); icon.name: "edit-copy"; enabled: selCount > 0 && page && page.split; onTriggered: FileOps.copy(sel(), page.other.path) }
    Action { id: aMoveOther; text: qsTr("Diğer bölmeye taşı"); icon.name: "go-next|edit-cut"; enabled: selCount > 0 && page && page.split && !cv.inTrash; onTriggered: FileOps.move(sel(), page.other.path) }
    Action { id: aPreview; property string keys: "F11"; text: qsTr("Ayrıntı paneli"); icon.name: "view-right-new"; checkable: true; checked: prefs.previewVisible; onTriggered: prefs.previewVisible = !prefs.previewVisible }
    Action { id: aSelectAll; property string keys: "Ctrl+A"; text: qsTr("Tümünü seç"); icon.name: "edit-select-all"; onTriggered: cm.selectAll() }
    Action { id: aUndo; property string keys: "Ctrl+Z"; text: FileOps.canUndo ? qsTr("Geri al: %1").arg(FileOps.undoText) : qsTr("Geri al"); icon.name: "edit-undo"; enabled: FileOps.canUndo; onTriggered: FileOps.undo() }
    Action { id: aUndoHistory; text: qsTr("İşlem geçmişi…"); icon.name: "view-history|document-open-recent"; onTriggered: undoHistory.open() }
    Action { id: aNewTab; property string keys: "Ctrl+T"; text: qsTr("Yeni sekme"); icon.name: "tab-new"; onTriggered: openTab(cv ? cv.path : FileOps.homePath()) }
    Action { id: aCloseTab; property string keys: "Ctrl+W"; text: qsTr("Sekmeyi kapat"); icon.name: "tab-close"; enabled: tabs.count > 1; onTriggered: closeTab(currentTab) }
    Action { id: aPalette; property string keys: "Ctrl+K"; text: qsTr("Komut paleti"); icon.name: "search"; onTriggered: palette.open() }
    Action { id: aKeys; property string keys: "Ctrl+/"; text: qsTr("Klavye kısayolları"); icon.name: "input-keyboard|preferences-desktop-keyboard"; onTriggered: keysHelp.open() }
    Action {
        id: aResident; text: qsTr("Hızlı başlatma (arka planda hazır bekle)"); icon.name: "system-run"
        checkable: true; checked: Resident.enabled
        onTriggered: {
            Resident.setEnabled(!Resident.enabled)
            toastItem.show(Resident.enabled ? qsTr("Pencereyi kapatınca Arbor arka planda hazır bekler, oturum açılışında başlar. Çıkmak için Ctrl+Q.")
                                            : qsTr("Hızlı başlatma kapatıldı. Pencereyi kapatınca Arbor çıkar."), false, false)
        }
    }
    Action { id: aDuplicates; text: qsTr("Kopya dosyaları bul…"); icon.name: "edit-duplicate|edit-copy"; enabled: cv && !cv.inTrash; onTriggered: dupDialog.start(cv.path) }
    Action { id: aQuit; property string keys: "Ctrl+Q"; text: qsTr("Arbor'dan çık"); icon.name: "application-exit"; onTriggered: Resident.quit() }
    Action {
        id: aEmptyTrash; text: qsTr("Çöpü boşalt…"); icon.name: "trash-empty"
        onTriggered: Config.confirmEmptyTrash ? confirm.ask(qsTr("Çöp boşaltılsın mı?"), qsTr("%n öğe kalıcı olarak silinecek. Bu işlem geri alınamaz.", "", FileOps.trashCount()),
                        qsTr("Çöpü boşalt"), function () { FileOps.emptyTrash() }) : FileOps.emptyTrash()
    }
    Action {
        id: aDiskUsage; text: qsTr("Disk kullanımını göster"); icon.name: "drive-harddisk|filelight"
        onTriggered: usageDialog.start(win.sel().length === 1 && FileOps.isDir(win.sel()[0]) ? win.sel()[0] : cv.path)
    }
    Action { id: aSettings; property string keys: "Ctrl+,"; text: qsTr("Ayarlar…"); icon.name: "configure|preferences-system"; onTriggered: settingsDialog.open() }

    readonly property var paletteActions: [
        { title: qsTr("Ayarlar"), icon: "configure", keys: "Ctrl+,", run: function () { aSettings.trigger() } },
        { title: qsTr("Yeni klasör"), icon: "folder-new", keys: "Ctrl+Shift+N", run: function () { aNewFolder.trigger() } },
        { title: qsTr("Yeni metin dosyası"), icon: "document-new", keys: "", run: function () { aNewFile.trigger() } },
        { title: qsTr("Yeni sekme"), icon: "tab-new", keys: "Ctrl+T", run: function () { aNewTab.trigger() } },
        { title: qsTr("Terminal"), icon: "utilities-terminal", keys: "F4", run: function () { aPanel.trigger() } },
        { title: qsTr("Konsole'da aç"), icon: "utilities-terminal", keys: "Shift+F4", run: function () { aTerminal.trigger() } },
        { title: (cv ? cv.effectiveShowHidden : prefs.showHidden) ? qsTr("Gizli dosyaları gizle") : qsTr("Gizli dosyaları göster"), icon: "view-hidden", keys: "Ctrl+H", run: function () { aHidden.trigger() } },
        { title: qsTr("Izgara görünümü"), icon: "view-list-icons", keys: "Ctrl+1", run: function () { win.setViewMode("grid") } },
        { title: qsTr("Liste görünümü"), icon: "view-list-details", keys: "Ctrl+2", run: function () { win.setViewMode("list") } },
        { title: qsTr("Sütun görünümü"), icon: "view-file-columns|view-list-tree", keys: "Ctrl+3", run: function () { win.setViewMode("columns") } },
        { title: qsTr("Medya görünümü"), icon: "view-preview|image-x-generic", keys: "Ctrl+4", run: function () { win.setViewMode("media") } },
        { title: qsTr("Ayrıntı panelini aç/kapat"), icon: "view-right-new", keys: "F11", run: function () { aPreview.trigger() } },
        { title: qsTr("Bölünmüş görünümü aç/kapat"), icon: "view-split-left-right", keys: "F3", run: function () { aSplit.trigger() } },
        { title: qsTr("Yolu kopyala"), icon: "edit-copy", keys: "Ctrl+Shift+C", run: function () { aCopyPath.trigger() } },
        { title: qsTr("Seçilenleri çoğalt"), icon: "edit-duplicate|edit-copy", keys: "Ctrl+Shift+D", run: function () { aDuplicate.trigger() } },
        { title: qsTr("Seçilenlere bağlantı oluştur"), icon: "insert-link|emblem-symbolic-link", keys: "", run: function () { aLink.trigger() } },
        { title: qsTr("Bu klasörü sabitle"), icon: "window-pin|pin", keys: "Ctrl+D", run: function () { Places.pin(cv.path) } },
        { title: qsTr("Akıllı görünümü aç/kapat (İndirilenler)"), icon: "view-sort", keys: "", run: function () { cv.toggleSmart() } },
        { title: qsTr("İzinler…"), icon: "document-properties|dialog-password", keys: "Alt+Return", run: function () { aPermissions.trigger() } },
        { title: qsTr("Önce klasörler"), icon: "view-sort", keys: "", run: function () { var next = !(cv ? cv.effectiveFoldersFirst : prefs.foldersFirst); prefs.foldersFirst = next; _saveFolderProp({ foldersFirst: next }) } },
        { title: qsTr("Ada göre sırala"), icon: "view-sort", keys: "", run: function () { prefs.sortKey = "name"; _saveFolderProp({ sortKey: "name" }) } },
        { title: qsTr("Tarihe göre sırala"), icon: "view-sort", keys: "", run: function () { prefs.sortKey = "modified"; prefs.sortAscending = false; _saveFolderProp({ sortKey: "modified", sortAscending: false }) } },
        { title: qsTr("Boyuta göre sırala"), icon: "view-sort", keys: "", run: function () { prefs.sortKey = "size"; prefs.sortAscending = false; _saveFolderProp({ sortKey: "size", sortAscending: false }) } },
        { title: qsTr("Disk kullanımını göster"), icon: "drive-harddisk", keys: "", run: function () { usageDialog.start(cv.path) } },
        { title: qsTr("Çöpü aç"), icon: FileOps.trashIcon(), keys: "", run: function () { cv.go(FileOps.trashPath()) } },
        { title: qsTr("Kopya dosyaları bul"), icon: "edit-duplicate|edit-copy", keys: "", run: function () { aDuplicates.trigger() } },
        { title: qsTr("Çöpü boşalt"), icon: "trash-empty", keys: "", run: function () { aEmptyTrash.trigger() } },
        { title: qsTr("İşlem geçmişi"), icon: "view-history|document-open-recent", keys: "", run: function () { aUndoHistory.trigger() } },
        { title: qsTr("Klavye kısayolları"), icon: "input-keyboard", keys: "Ctrl+/", run: function () { keysHelp.open() } },
        { title: Resident.enabled ? qsTr("Hızlı başlatmayı kapat") : qsTr("Hızlı başlatmayı aç (arka planda hazır bekle)"), icon: "system-run", keys: "", run: function () { aResident.trigger() } },
        { title: qsTr("Arbor'dan çık"), icon: "application-exit", keys: "Ctrl+Q", run: function () { aQuit.trigger() } }
    ]

    // ---- kısayollar ----
    component Key: Shortcut { enabled: !win.modalOpen; context: Qt.WindowShortcut }
    Key { sequence: "Ctrl+Q"; onActivated: aQuit.trigger() }
    Key { sequence: "Ctrl+X"; onActivated: aCut.trigger() }
    Key { sequence: "Ctrl+C"; onActivated: aCopy.trigger() }
    Key { sequence: "Ctrl+V"; onActivated: aPaste.trigger() }
    Key { sequence: "F2"; onActivated: aRename.trigger() }
    Key { sequence: "Alt+Return"; onActivated: aPermissions.trigger() }
    Key { sequence: "Alt+Enter"; onActivated: aPermissions.trigger() }
    Key { sequence: "Delete"; onActivated: cv.inTrash ? aDelete.trigger() : aTrash.trigger() }
    Key { sequence: "Shift+Delete"; onActivated: aDelete.trigger() }
    Key { sequence: "Ctrl+Shift+C"; onActivated: aCopyPath.trigger() }
    Key { sequence: "Ctrl+Shift+D"; onActivated: aDuplicate.trigger() }
    Key { sequence: "Ctrl+D"; onActivated: aPin.trigger() }
    Key { sequence: "Space"; onActivated: aQuick.trigger() }
    Key { sequence: "Ctrl+Shift+N"; onActivated: aNewFolder.trigger() }
    Key { sequence: "F4"; onActivated: aPanel.trigger() }
    Key { sequence: "Shift+F4"; onActivated: aTerminal.trigger() }
    Key { sequence: "Ctrl+H"; onActivated: aHidden.trigger() }
    Key { sequence: "Ctrl+."; onActivated: aHidden.trigger() }
    Key { sequence: "F3"; onActivated: aSplit.trigger() }
    Key { sequence: "F11"; onActivated: aPreview.trigger() }
    Key { sequence: "F9"; onActivated: aPreview.trigger() }
    Key { sequence: "Ctrl+A"; onActivated: aSelectAll.trigger() }
    Key { sequence: "Ctrl+Z"; onActivated: aUndo.trigger() }
    Key { sequence: "Ctrl+T"; onActivated: aNewTab.trigger() }
    Key { sequence: "Ctrl+W"; onActivated: aCloseTab.trigger() }
    Key { sequence: "Ctrl+Tab"; onActivated: currentTab = (currentTab + 1) % tabs.count }
    Key { sequence: "Ctrl+Shift+Tab"; onActivated: currentTab = (currentTab - 1 + tabs.count) % tabs.count }
    Key { sequence: "Ctrl+K"; onActivated: palette.open() }
    Key { sequence: "Ctrl+,"; onActivated: aSettings.trigger() }
    Key { sequence: "Ctrl+P"; onActivated: palette.open() }
    Key { sequence: "Ctrl+/"; onActivated: keysHelp.open() }
    Key { sequence: "Ctrl+L"; onActivated: header.editPath() }
    Key { sequence: "Alt+D"; onActivated: header.editPath() }
    Key { sequence: "Ctrl+F"; onActivated: header.focusSearch() }
    Key { sequence: "Alt+Left"; onActivated: cv.back() }
    Key { sequence: "Back"; onActivated: cv.back() }
    Key { sequence: "Backspace"; onActivated: cv.back() }
    Key { sequence: "Alt+Right"; onActivated: cv.forward() }
    Key { sequence: "Forward"; onActivated: cv.forward() }
    Key { sequence: "Alt+Up"; onActivated: cv.up() }
    Key { sequence: "Alt+Home"; onActivated: cv.go(FileOps.homePath()) }
    Key { sequence: "F5"; onActivated: cm.refresh() }
    Key { sequence: "Ctrl+1"; onActivated: win.setViewMode("grid") }
    Key { sequence: "Ctrl+2"; onActivated: win.setViewMode("list") }
    Key { sequence: "Ctrl+3"; onActivated: win.setViewMode("columns") }
    Key { sequence: "Ctrl+4"; onActivated: win.setViewMode("media") }
    Key { sequence: "Ctrl+="; onActivated: zoom(1) }
    Key { sequence: "Ctrl++"; onActivated: zoom(1) }
    Key { sequence: "Ctrl+-"; onActivated: zoom(-1) }
    Key { sequence: "Ctrl+0"; onActivated: prefs.iconSize = 64 }

    // fare yan düğmeleri
    MouseArea {
        anchors.fill: parent
        z: -10
        acceptedButtons: Qt.BackButton | Qt.ForwardButton
        onClicked: (m) => m.button === Qt.BackButton ? cv.back() : cv.forward()
    }

    // ---- zemin ----
    // zemin rengi ve üstten radyal ışıltı; yüzen cam levhaların (kenar çubuğu, önizleme) backdrop'u da bu katman:
    // levhaların atası değil arkalarındaki kardeş (R4); neredeyse hiç değişmediği için durağan ilan edilir (glassStatic)
    Item {
        id: windowBg
        anchors.fill: parent
        // GlassPanel bunu okur: zemin yalnızca tema ve pencere boyutuyla değişir, üstündeki levhalar
        // (kenar çubuğu, başlık, önizleme) karesini bir kez yakalayıp dondurur
        property bool glassStatic: true
        Rectangle { anchors.fill: parent; color: Theme.canvas }
        Item {
            id: windowGlow
            objectName: "windowGlow"
            anchors.fill: parent
            visible: Theme.glowOn
            clip: true
            // taslaktaki radial-gradient(1000px 420px at X% -12%, renk, saydam %60): 600 × 252 px'lik elips;
            // Süt'te ışık sol üstte ve biraz daha yukarıda, Renkli cam'da sağa kayık
            readonly property real cx: width * (Theme.themeName === "sut" ? 0.30 : Theme.themeName === "renk" ? 0.70 : 0.60)
            readonly property real cy: height * (Theme.themeName === "sut" ? -0.20 : -0.12)
            Shape {
                x: windowGlow.cx - 600
                y: windowGlow.cy - 600
                width: 1200
                height: 1200
                // daire çizilip dikeyde basılır: RadialGradient yalnızca dairesel
                transform: Scale { origin.x: 600; origin.y: 600; yScale: 0.42 }
                ShapePath {
                    strokeWidth: -1
                    fillGradient: RadialGradient {
                        centerX: 600; centerY: 600; centerRadius: 600
                        focalX: 600; focalY: 600
                        GradientStop { position: 0; color: Theme.glowColor }
                        GradientStop { position: 1; color: Theme.tint(Theme.glowColor, 0) }
                    }
                    startX: 0; startY: 0
                    PathLine { x: 1200; y: 0 }
                    PathLine { x: 1200; y: 1200 }
                    PathLine { x: 0; y: 1200 }
                    PathLine { x: 0; y: 0 }
                }
            }
        }
    }

    // ---- yerleşim ----
    // kenar çubuğu ve önizleme pencere kenarından 10 px içeride yüzen cam levhalar
    RowLayout {
        anchors.fill: parent
        spacing: 0

        Sidebar {
            Layout.preferredWidth: prefs.sidebarWidth
            Layout.fillHeight: true
            Layout.leftMargin: 10
            Layout.topMargin: 10
            Layout.bottomMargin: 10
            backdrop: windowBg
            currentPath: cv ? cv.path : ""
            onNavigate: (p) => cv.go(p)
            onShowUsage: (p) => usageDialog.start(p)
            onOpenInTab: (p) => win.openTab(p)
            onEmptyTrash: aEmptyTrash.trigger()
            onAddNetwork: netDialog.start()
            onAddCloud: Cloud.locked ? cloudPass.unlock(qsTr("Bulut hesapları")) : cloudDialog.start()
            onSetCloudPassword: cloudPass.setNew()
            onRemoveCloudPassword: confirm.ask(qsTr("Parola koruması kaldırılsın mı?"),
                        qsTr("Bulut hesaplarının erişim anahtarları diskte yeniden şifresiz durur."),
                        qsTr("Kaldır"), function () { Cloud.removePassword() })
            onRemoveCloud: (name) => confirm.ask(qsTr("“%1” hesabı kaldırılsın mı?").arg(name),
                        qsTr("Bağlantı kesilir ve hesap rclone ayarlarından silinir. Buluttaki dosyalarınıza dokunulmaz."),
                        qsTr("Kaldır"), function () { Cloud.remove(name) })
            onRenameEntry: (key, cur) => input.ask(qsTr("Adı değiştir"), qsTr("Yeni ad"), qsTr("Kaydet"), cur, function (n) { Places.setEntryName(key, n) })
            onRelabelVolume: (dev, cur) => input.ask(qsTr("Belleğin etiketini değiştir (FAT için en çok 11 karakter)"), qsTr("Yeni birim etiketi"), qsTr("Yaz"), cur, function (n) {
                toast(qsTr("Etiket yazılıyor…"))
                Places.setVolumeLabel(dev, n)
            })
            onFormatVolume: (dev, name, label) => formatDlg.start(dev, name, label)
            onShowTag: (name) => { cv.go(FileOps.homePath()); cv.model.searchTag(name) }
            onShowSavedSearch: (root, query, kind) => {
                cv.go(root)
                kind === "content" ? cv.model.searchContent(query) : cv.model.searchRecursive(query)
            }
            onRenameSavedSearch: (id, cur) => input.ask(qsTr("Kayıtlı aramayı yeniden adlandır"), qsTr("Yeni ad"), qsTr("Kaydet"), cur, function (n) {
                if (!Searches.rename(id, n)) toast(qsTr("Bu adda başka bir kayıtlı arama var"))
            })
        }
        Splitter { onDragged: (dx) => prefs.sidebarWidth = Math.max(170, Math.min(380, prefs.sidebarWidth + dx)) }

        ColumnLayout {
            id: contentRoot
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            HeaderBar {
                id: header
                Layout.fillWidth: true
                backdrop: windowBg
                view: win.cv
                viewMode: win.curMode
                previewVisible: prefs.previewVisible
                splitActive: win.page ? win.page.split : false
                onToggleSplit: aSplit.trigger()
                onViewModeRequested: (m) => win.setViewMode(m)
                onTogglePreview: aPreview.trigger()
                onSortMenuRequested: (a) => sortMenu.popup(a, 0, a.height + 4)
                onMainMenuRequested: (a) => mainMenu.popup(a, a.width - mainMenu.width, a.height + 4)
                onSaveSearch: {
                    var m = win.cm
                    if (!m || !m.searching) return
                    var q = m.searchQuery, root = m.path, kind = m.searchKind
                    input.ask(qsTr("Aramayı kaydet"), qsTr("Kayıtlı aramanın adı"), qsTr("Kaydet"), q, function (n) {
                        if (Searches.save(n, root, q, kind)) toast(qsTr("“%1” kenar çubuğuna kaydedildi").arg(n))
                    })
                }
            }

            TabStrip {
                objectName: "tabStrip"
                Layout.fillWidth: true
                visible: tabs.count > 1
                model: tabs
                current: win.currentTab
                titles: {
                    var t = []
                    for (var i = 0; i < tabRepeater.count; i++) { var it = tabRepeater.itemAt(i); t.push(it && it.view ? it.title : "") }
                    return t
                }
                onActivated: (i) => win.currentTab = i
                onCloseRequested: (i) => win.closeTab(i)
                onNewRequested: aNewTab.trigger()
            }

            Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            StackLayout {
                id: pages
                anchors.fill: parent
                currentIndex: win.currentTab
                Repeater {
                    id: tabRepeater
                    model: tabs
                    delegate: TabPage {
                        viewMode: prefs.viewMode
                        iconSize: prefs.iconSize
                        showHidden: prefs.showHidden
                        sortKey: prefs.sortKey
                        sortAscending: prefs.sortAscending
                        foldersFirst: prefs.foldersFirst
                        hiddenLast: prefs.hiddenLast
                        onOpenInNewTab: (p) => win.openTab(p)
                        onContextMenu: (onItem, x, y) => onItem ? itemMenu.popup(x, y) : bgMenu.popup(x, y)
                        onTyped: (t) => header.focusSearch(t)
                        onMessage: (m) => toastItem.show(m, false, true)
                        onZoomRequested: (s) => win.zoom(s)
                        onPickFile: (p) => {
                            if (Picker.mode === "open") Picker.accept([p])
                            else if (Picker.mode === "save") pickerBar.setName(FileOps.baseName(p))
                        }
                        onPickSelection: pickerBar.accept()
                        onSortClicked: (k) => {
                            var curK = win.cv ? win.cv.effectiveSortKey : prefs.sortKey
                            var curA = win.cv ? win.cv.effectiveSortAscending : prefs.sortAscending
                            if (curK === k) {
                                var nextA = !curA
                                prefs.sortAscending = nextA
                                win._saveFolderProp({ sortAscending: nextA })
                            } else {
                                var defA = k === "name" || k === "type"
                                prefs.sortKey = k
                                prefs.sortAscending = defA
                                win._saveFolderProp({ sortKey: k, sortAscending: defA })
                            }
                        }
                    }
                }
            }
            SelectionBar {
                id: selBar
                backdrop: pages
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 14
                z: 40
                visible: !Picker.active
                model: win.cm
                actions: cv && cv.inTrash ? [aRestore, aDelete]
                                          : [aQuick, aCopy, aCut, aRename, aZip, aTrash]
            }
            }

            Item {
                visible: prefs.panelVisible
                Layout.fillWidth: true
                implicitHeight: 1
                MouseArea {
                    anchors.fill: parent
                    anchors.topMargin: -4
                    anchors.bottomMargin: -4
                    cursorShape: Qt.SplitVCursor
                    property real lastY
                    onPressed: (m) => lastY = mapToItem(null, 0, m.y).y
                    onPositionChanged: (m) => {
                        var y = mapToItem(null, 0, m.y).y
                        prefs.panelHeight = Math.max(110, Math.min(win.height - 260, prefs.panelHeight - (y - lastY)))
                        lastY = y
                    }
                }
            }
            CommandPanel {
                id: cmdPanel
                visible: prefs.panelVisible
                Layout.fillWidth: true
                Layout.preferredHeight: prefs.panelHeight
                view: win.cv
                onCloseRequested: aPanel.trigger()
            }

            PickerBar {
                id: pickerBar
                visible: Picker.active
                Layout.fillWidth: true
                view: win.cv
                onConfirmOverwrite: (path) => confirm.ask(qsTr("“%1” zaten var. Üzerine yazılsın mı?").arg(FileOps.baseName(path)),
                        qsTr("Mevcut dosyanın içeriği değiştirilecek."), qsTr("Üzerine yaz"), function () { Picker.accept([path]) })
                onConfirmOverwriteMany: (paths, existing) => confirm.ask(qsTr("%n dosya zaten var. Üzerlerine yazılsın mı?", "", existing.length),
                        existing.map(function (p) { return FileOps.baseName(p) }).join("\n"),
                        qsTr("Üzerine yaz"), function () { Picker.accept(paths) })
            }

            StatusBar {
                visible: !Picker.active
                Layout.fillWidth: true
                view: win.cv
                iconSize: win.curIconSize
                viewMode: win.curMode
                onIconSizeRequested: (s) => prefs.iconSize = s
            }
        }

        Splitter {
            visible: prefs.previewVisible
            onDragged: (dx) => prefs.previewWidth = Math.max(240, Math.min(520, prefs.previewWidth - dx))
        }
        PreviewPane {
            visible: prefs.previewVisible
            Layout.preferredWidth: prefs.previewWidth
            Layout.fillHeight: true
            Layout.rightMargin: 10
            Layout.topMargin: 10
            Layout.bottomMargin: 10
            backdrop: windowBg
            view: win.cv
            onOpenWith: (paths, anchor) => { openWithMenu.load(paths); openWithMenu.popup(anchor, 0, anchor.height + 4) }
            onEditPermissions: (paths) => permsDialog.start(paths)
        }
    }

    component Splitter: Item {
        id: sp
        signal dragged(real dx)
        Layout.fillHeight: true
        // çizgi yok: levhalar arasındaki boşluk ayırır; sürükleme alanı aynı
        implicitWidth: 1
        MouseArea {
            anchors.fill: parent
            anchors.leftMargin: -4
            anchors.rightMargin: -4
            cursorShape: Qt.SplitHCursor
            property real lastX
            onPressed: (m) => lastX = mapToItem(null, m.x, 0).x
            onPositionChanged: (m) => {
                var x = mapToItem(null, m.x, 0).x
                sp.dragged(x - lastX)
                lastX = x
            }
        }
    }

    // ---- menüler ----
    PMenu {
        id: itemMenu
        objectName: "itemMenu"
        readonly property bool single: win.selCount === 1
        readonly property bool dirSel: single && FileOps.isDir(win.sel()[0])
        property bool allDirs: false
        property bool allRegularFiles: false
        property bool allExec: false
        property bool archiveSel: false
        property bool geotag: false
        onAboutToShow: {
            var selected = win.sel()
            archiveSel = selected.length > 0 && selected.every(function (p) { return FileOps.isArchive(p) })
            allDirs = selected.length > 0 && selected.every(function (p) { return FileOps.isDir(p) })
            var infos = selected.map(function (p) { return FileOps.info(p) })
            allRegularFiles = infos.length > 0 && infos.every(function (inf) { return inf.regular === true && !inf.link })
            allExec = allRegularFiles && infos.every(function (inf) { return inf.executable === true })
            // duvar kâğıdı alt menüsü yalnızca tek bir resim seçiliyken menüde durur
            var isImage = win.selCount === 1 && FileOps.isWallpaperImage(win.sel()[0])
            var at = -1
            for (var i = 0; i < itemMenu.count; i++) if (itemMenu.menuAt(i) === wallMenu) at = i
            if (isImage && at < 0) itemMenu.insertMenu(3, wallMenu)
            else if (!isImage && at >= 0) itemMenu.takeMenu(at)
            if (isImage) wallMenu.screens = Wallpaper.screens()
            // klasör rengi yalnızca klasörler seçiliyken
            var cAt = -1, tAt = -1
            for (var j = 0; j < itemMenu.count; j++) {
                if (itemMenu.menuAt(j) === colorMenu) cAt = j
                if (itemMenu.menuAt(j) === tagMenu) tAt = j
            }
            if (allDirs && cAt < 0) itemMenu.insertMenu(tAt + 1, colorMenu)
            else if (!allDirs && cAt >= 0) itemMenu.takeMenu(cAt)
            // klasör işareti de, rengin hemen altında
            var gAt = -1
            for (var g = 0; g < itemMenu.count; g++) if (itemMenu.menuAt(g) === glyphMenu) gAt = g
            if (allDirs && gAt < 0) itemMenu.insertMenu(itemMenu.indexOfMenu(colorMenu) + 1, glyphMenu)
            else if (!allDirs && gAt >= 0) itemMenu.takeMenu(gAt)
            openWithMenu.load(win.sel())
            // dönüştür alt menüsü yalnızca seçilenlerin hepsi aynı hedef biçimlere dönüşebiliyorsa durur
            convertMenu.info = cv && cv.inTrash ? { targets: [], merge: "" } : Converter.info(win.sel())
            var canConvert = convertMenu.info.targets.length > 0 || convertMenu.info.merge !== ""
            var vAt = -1
            for (var v = 0; v < itemMenu.count; v++) if (itemMenu.menuAt(v) === convertMenu) vAt = v
            if (canConvert && vAt < 0) itemMenu.insertMenu(itemMenu.indexOfMenu(compressMenu), convertMenu)
            else if (!canConvert && vAt >= 0) itemMenu.takeMenu(vAt)
            itemMenu.geotag = !(cv && cv.inTrash) && FileOps.canGeotag(win.sel())
            serviceItems = cv && cv.inTrash ? [] : Plasma.serviceActions(win.sel())
            phoneMenu.phones = win.sel().some(function (p) { return !FileOps.isDir(p) }) ? Plasma.phones() : []
            var pAt = -1
            for (var k = 0; k < itemMenu.count; k++) if (itemMenu.menuAt(k) === phoneMenu) pAt = k
            if (phoneMenu.phones.length > 0 && pAt < 0) itemMenu.insertMenu(itemMenu.indexOfItem(serviceStart), phoneMenu)
            else if (phoneMenu.phones.length === 0 && pAt >= 0) itemMenu.takeMenu(pAt)
        }
        property var serviceItems: []
        // servis eylemleri "Telefona gönder" ile son ayırıcı arasına yerleşir
        function indexOfItem(it) {
            for (var i = 0; i < count; i++) if (itemAt(i) === it) return i
            return count
        }
        function indexOfMenu(m) {
            for (var i = 0; i < count; i++) if (menuAt(i) === m) return i
            return count
        }
        readonly property var serviceTop: serviceItems.filter(function (a) { return !a.submenu })
        readonly property var serviceSubs: serviceItems.filter(function (a) { return !!a.submenu })
        PMenuItem { action: aOpen }
        PMenu {
            id: openWithMenu
            objectName: "openWithMenu"
            z: 100
            title: qsTr("Birlikte aç")
            property var apps: []
            property var targetPaths: []
            onClosed: if (quick.opened && quick.contentItem) quick.contentItem.forceActiveFocus()
            function load(paths) {
                targetPaths = paths
                apps = paths.length > 0 && !FileOps.isDir(paths[0]) ? Apps.appsFor(paths[0]) : []
            }
            Instantiator {
                model: openWithMenu.apps
                delegate: PMenuItem {
                    required property var modelData
                    text: modelData.name + (modelData.isDefault ? qsTr("  (varsayılan)") : "")
                    icon.name: modelData.icon + "|application-x-executable"
                    onTriggered: Apps.launch(modelData.id, openWithMenu.targetPaths.length ? openWithMenu.targetPaths : win.sel())
                }
                onObjectAdded: (i, o) => openWithMenu.insertItem(i, o)
                onObjectRemoved: (i, o) => openWithMenu.removeItem(o)
            }
        }
        PMenuItem { action: aOpenTab; visible: itemMenu.dirSel }
        PMenuItem { action: aQuick }
        PMenuSeparator {}
        PMenuItem { action: aCut }
        PMenuItem { action: aCopy }
        PMenuItem { action: aPaste; visible: itemMenu.dirSel; text: qsTr("Bu klasöre yapıştır") }
        PMenuItem { action: aCopyOther; visible: win.page && win.page.split }
        PMenuItem { action: aMoveOther; visible: win.page && win.page.split }
        PMenuItem { action: aDuplicate; visible: cv && !cv.inTrash }
        PMenuItem { action: aLink; visible: cv && !cv.inTrash }
        PMenuItem { action: aCopyPath }
        PMenuItem { action: aDiskUsage; visible: itemMenu.dirSel && cv && !cv.inTrash }
        PMenuSeparator {}
        PMenuItem { action: aRename }
        PMenuItem { action: aToggleExec; visible: itemMenu.allRegularFiles && !(cv && cv.inTrash) }
        PMenuItem { action: aPermissions; visible: !(cv && cv.inTrash) }
        PMenuItem { action: aExtract; visible: itemMenu.archiveSel }
        PMenuItem {
            visible: itemMenu.geotag
            text: qsTr("Konum ekle…")
            icon.name: "mark-location|find-location"
            onTriggered: geotagDialog.start(win.sel())
        }
        PMenuItem {
            visible: itemMenu.geotag
            text: qsTr("Çekim tarihini düzelt…")
            icon.name: "view-calendar|appointment-new"
            onTriggered: {
                var p = win.sel()
                input.ask(p.length > 1 ? qsTr("%n fotoğrafın çekim tarihi", "", p.length) : qsTr("Fotoğrafın çekim tarihi"),
                          qsTr("05.11.2026 14:30  ya da  +2 saat, -1 gün"), qsTr("Uygula"), "", function (v) { FileOps.changePhotoDate(p, v) })
            }
        }
        PMenu {
            id: wallMenu
            title: qsTr("Duvar kâğıdı yap")
            property var screens: []
            PMenuItem { text: qsTr("Tüm masaüstleri"); icon.name: "preferences-desktop-wallpaper|user-desktop"; onTriggered: Wallpaper.apply(win.sel()[0], [-1], false, "crop") }
            Instantiator {
                model: wallMenu.screens.length > 1 ? wallMenu.screens : []
                delegate: PMenuItem {
                    required property var modelData
                    text: qsTr("Yalnızca %1").arg(modelData.label) + (modelData.primary ? qsTr(" (birincil)") : "")
                    icon.name: modelData.internal ? "computer-laptop|video-display" : "video-display|computer"
                    onTriggered: Wallpaper.apply(win.sel()[0], [modelData.index], false, "crop")
                }
                onObjectAdded: (i, o) => wallMenu.insertItem(i + 1, o)
                onObjectRemoved: (i, o) => wallMenu.removeItem(o)
            }
            PMenuSeparator {}
            PMenuItem { text: qsTr("Kilit ekranı"); icon.name: "system-lock-screen|lock"; onTriggered: Wallpaper.apply(win.sel()[0], [], true, "crop") }
            PMenuItem { text: qsTr("Masaüstü ve kilit ekranı"); icon.name: "preferences-desktop-wallpaper"; onTriggered: Wallpaper.apply(win.sel()[0], [-1], true, "crop") }
            PMenuSeparator {}
            PMenuItem { text: qsTr("Ayrıntılı…"); icon.name: "configure|preferences-desktop-wallpaper"; onTriggered: wallDialog.start(win.sel()[0]) }
        }
        PMenu {
            id: convertMenu
            title: qsTr("Dönüştür")
            property var info: ({ targets: [], merge: "" })
            Instantiator {
                model: convertMenu.info.targets
                delegate: PMenuItem {
                    required property var modelData
                    text: modelData.label
                    icon.name: "document-export|document-save-as"
                    onTriggered: Converter.convert(win.sel(), modelData.format, {})
                }
                onObjectAdded: (i, o) => convertMenu.insertItem(i, o)
                onObjectRemoved: (i, o) => convertMenu.removeItem(o)
            }
            PMenuSeparator { visible: convertMenu.info.targets.length > 0 }
            PMenuItem {
                visible: convertMenu.info.merge !== ""
                text: convertMenu.info.merge
                icon.name: "application-pdf|document-export"
                onTriggered: Converter.merge(win.sel(), {})
            }
            PMenuItem {
                text: qsTr("Ayarlarla dönüştür…")
                icon.name: "configure|document-export"
                onTriggered: convertDialog.start(win.sel(), convertMenu.info, win.page && win.page.split && win.page.other ? win.page.other.path : "")
            }
        }
        PMenu {
            id: compressMenu
            title: qsTr("Sıkıştır")
            enabled: !(cv && cv.inTrash)
            PMenuItem { text: qsTr("ZIP (her yerde açılır)"); icon.name: "application-zip|package-x-generic"; onTriggered: FileOps.compress(win.sel(), "zip") }
            PMenuItem { text: "tar.gz"; icon.name: "application-x-compressed-tar|package-x-generic"; onTriggered: FileOps.compress(win.sel(), "tar.gz") }
            PMenuItem { text: qsTr("tar.zst (hızlı, küçük)"); icon.name: "application-x-zstd-compressed-tar|package-x-generic"; onTriggered: FileOps.compress(win.sel(), "tar.zst") }
            PMenuItem { text: qsTr("tar.xz (en küçük)"); icon.name: "application-x-xz-compressed-tar|package-x-generic"; onTriggered: FileOps.compress(win.sel(), "tar.xz") }
        }
        PMenu {
            id: tagMenu
            title: qsTr("Etiketler")
            property var common: []
            onAboutToShow: common = Tags.commonTags(win.sel())
            Instantiator {
                model: Tags.all
                delegate: PMenuItem {
                    required property var modelData
                    text: modelData.name
                    checkable: true
                    checked: tagMenu.common.indexOf(modelData.name) >= 0
                    onTriggered: Tags.setTag(win.sel(), modelData.name, tagMenu.common.indexOf(modelData.name) < 0)
                }
                onObjectAdded: (i, o) => tagMenu.insertItem(i, o)
                onObjectRemoved: (i, o) => tagMenu.removeItem(o)
            }
            PMenuSeparator { visible: Tags.all.length > 0 }
            PMenuItem {
                text: qsTr("Yeni etiket…")
                icon.name: "tag-new|tag"
                onTriggered: {
                    var targets = win.sel()
                    input.ask(qsTr("Yeni etiket"), qsTr("Örneğin: Önemli, Fatura, Okunacak"), qsTr("Etiketle"), "", function (name) { Tags.setTag(targets, name, true) })
                }
            }
        }
        PMenu {
            id: colorMenu
            title: qsTr("Klasör rengi")
            property string current: ""
            onAboutToShow: current = win.sel().length ? FileOps.folderColorOf(win.sel()[0]) : ""
            PMenuItem {
                text: qsTr("Varsayılan (çizgi)")
                checkable: true
                checked: colorMenu.current === ""
                onTriggered: FileOps.setFolderColor(win.sel(), "")
            }
            PMenuSeparator {}
            Instantiator {
                model: FileOps.folderColors()
                delegate: PMenuItem {
                    required property var modelData
                    text: modelData.label + (colorMenu.current === modelData.name ? "  ✓" : "")
                    icon.name: "arbor-folder::" + modelData.hex
                    onTriggered: FileOps.setFolderColor(win.sel(), modelData.name)
                }
                onObjectAdded: (i, o) => colorMenu.insertItem(i + 2, o)
                onObjectRemoved: (i, o) => colorMenu.removeItem(o)
            }
        }
        PMenu {
            id: glyphMenu
            title: qsTr("Klasör işareti")
            property string current: ""
            onAboutToShow: current = win.sel().length ? FileOps.folderGlyphOf(win.sel()[0]) : ""
            PMenuItem {
                text: qsTr("Yok")
                checkable: true
                checked: glyphMenu.current === ""
                onTriggered: FileOps.setFolderGlyph(win.sel(), "")
            }
            PMenuSeparator {}
            Instantiator {
                model: FileOps.folderGlyphs()
                delegate: PMenuItem {
                    required property var modelData
                    text: modelData.label + (glyphMenu.current === modelData.name ? "  ✓" : "")
                    icon.name: "arbor-folder:" + modelData.name + ":"
                    onTriggered: FileOps.setFolderGlyph(win.sel(), modelData.name)
                }
                onObjectAdded: (i, o) => glyphMenu.insertItem(i + 2, o)
                onObjectRemoved: (i, o) => glyphMenu.removeItem(o)
            }
        }
        PMenuItem { action: aPin; visible: itemMenu.dirSel }
        PMenuItem { text: qsTr("Terminalde aç"); icon.name: "utilities-terminal"; visible: itemMenu.dirSel; onTriggered: FileOps.openTerminal(win.sel()[0]) }
        PMenuItem { text: qsTr("Kopya dosyaları bul…"); icon.name: "edit-duplicate|edit-copy"; visible: itemMenu.dirSel && cv && !cv.inTrash; onTriggered: dupDialog.start(win.sel()[0]) }
        PMenu {
            id: phoneMenu
            title: qsTr("Telefona gönder")
            property var phones: []
            Instantiator {
                model: phoneMenu.phones
                delegate: PMenuItem {
                    required property var modelData
                    text: modelData.name + (modelData.reachable ? "" : qsTr("  (erişilemiyor)"))
                    icon.name: modelData.icon
                    enabled: modelData.reachable
                    onTriggered: Plasma.sendToPhone(modelData.id, modelData.name, win.sel())
                }
                onObjectAdded: (i, o) => phoneMenu.insertItem(i, o)
                onObjectRemoved: (i, o) => phoneMenu.removeItem(o)
            }
        }
        PMenuSeparator { id: serviceStart; visible: itemMenu.serviceItems.length > 0 }
        Instantiator {
            model: itemMenu.serviceTop
            delegate: PMenuItem {
                required property var modelData
                text: modelData.name
                icon.name: (modelData.icon || "system-run") + "|system-run"
                onTriggered: Plasma.runServiceAction(modelData.key, win.sel())
            }
            onObjectAdded: (i, o) => itemMenu.insertItem(itemMenu.indexOfItem(serviceMid), o)
            onObjectRemoved: (i, o) => itemMenu.removeItem(o)
        }
        Instantiator {
            model: itemMenu.serviceSubs
            delegate: PMenu {
                id: svcSub
                required property var modelData
                title: modelData.submenu
                Repeater {
                    model: svcSub.modelData.items
                    delegate: PMenuItem {
                        required property var modelData
                        text: modelData.name
                        icon.name: (modelData.icon || "system-run") + "|system-run"
                        onTriggered: Plasma.runServiceAction(modelData.key, win.sel())
                    }
                }
            }
            onObjectAdded: (i, o) => itemMenu.insertMenu(itemMenu.indexOfItem(serviceEnd), o)
            onObjectRemoved: (i, o) => itemMenu.removeMenu(o)
        }
        Item { id: serviceMid; implicitHeight: 0; height: 0 }
        PMenuSeparator { id: serviceEnd }
        PMenuItem { action: aRestore; visible: cv && cv.inTrash }
        PMenuItem { action: aTrash; visible: cv && !cv.inTrash }
        PMenuItem { action: aDelete; danger: true }
    }

    PMenu {
        id: bgMenu
        PMenuItem { action: aNewFolder }
        PMenuItem { action: aNewFile }
        PMenuItem { action: aPaste }
        PMenuSeparator {}
        PMenuItem { action: aSelectAll }
        PMenuItem { text: qsTr("Konumsuz fotoğrafları seç"); icon.name: "mark-location|find-location"; onTriggered: FileOps.selectPhotosWithoutLocation(cv.path) }
        PMenuItem { action: aTerminal }
        PMenuItem { action: aDuplicates }
        PMenuItem { action: aCopyPath }
        PMenuItem { text: qsTr("Disk kullanımını göster"); icon.name: "drive-harddisk|filelight"; visible: cv && !cv.inTrash; onTriggered: usageDialog.start(cv.path) }
        PMenuItem { action: aPin; text: qsTr("Bu klasörü sabitle") }
        PMenuSeparator {}
        PMenuItem { action: aHidden }
        PMenuItem { action: aEmptyTrash; visible: cv && cv.inTrash; danger: true }
        PMenuItem { action: aUndo }
    }

    PMenu {
        id: sortMenu
        component SortItem: PMenuItem {
            property string key
            checkable: true
            checked: (win.cv ? win.cv.effectiveSortKey : prefs.sortKey) === key
            onTriggered: {
                prefs.sortKey = key
                win._saveFolderProp({ sortKey: key })
                checked = Qt.binding(function () { return (win.cv ? win.cv.effectiveSortKey : prefs.sortKey) === key })
            }
        }
        SortItem { text: qsTr("Ad"); key: "name" }
        SortItem { text: qsTr("Değiştirilme tarihi"); key: "modified" }
        SortItem { text: qsTr("Boyut"); key: "size" }
        SortItem { text: qsTr("Tür"); key: "type" }
        PMenuSeparator {}
        PMenuItem {
            readonly property bool asc: win.cv ? win.cv.effectiveSortAscending : prefs.sortAscending
            text: asc ? qsTr("Artan sırada") : qsTr("Azalan sırada")
            icon.name: asc ? "view-sort-ascending" : "view-sort-descending"
            onTriggered: {
                var next = !asc
                prefs.sortAscending = next
                win._saveFolderProp({ sortAscending: next })
            }
        }
        PMenuSeparator {}
        PMenuItem {
            text: qsTr("Önce klasörler")
            checkable: true
            checked: win.cv ? win.cv.effectiveFoldersFirst : prefs.foldersFirst
            onTriggered: {
                var next = !(win.cv ? win.cv.effectiveFoldersFirst : prefs.foldersFirst)
                prefs.foldersFirst = next
                win._saveFolderProp({ foldersFirst: next })
                checked = Qt.binding(function () { return win.cv ? win.cv.effectiveFoldersFirst : prefs.foldersFirst })
            }
        }
        PMenuItem {
            text: qsTr("Gizli dosyalar sonda")
            checkable: true
            checked: win.cv ? win.cv.effectiveHiddenLast : prefs.hiddenLast
            onTriggered: {
                var next = !(win.cv ? win.cv.effectiveHiddenLast : prefs.hiddenLast)
                prefs.hiddenLast = next
                win._saveFolderProp({ hiddenLast: next })
                checked = Qt.binding(function () { return win.cv ? win.cv.effectiveHiddenLast : prefs.hiddenLast })
            }
        }
        PMenuItem {
            visible: Config.perFolderView && !!win.cv && Boolean(win.cv.folderOverrides) && Places.hasFolderProps(win.cv.path)
            text: qsTr("Bu klasörün görünümünü sıfırla")
            icon.name: "edit-clear"
            onTriggered: Places.clearFolderProps(win.cv.path)
        }
    }

    PMenu {
        id: mainMenu
        PMenuItem { action: aNewTab }
        PMenuItem { action: aNewFolder }
        PMenuItem { action: aPalette }
        PMenuSeparator {}
        PMenuItem { action: aHidden }
        PMenuItem { action: aSplit }
        PMenuItem { action: aPreview }
        PMenuItem { action: aPanel }
        PMenuSeparator {}
        PMenuItem { action: aUndo }
        PMenuItem { action: aUndoHistory }
        PMenuItem { action: aKeys }
        PMenuSeparator {}
        PMenuItem { action: aSettings }
        PMenuItem { action: aResident }
        PMenuItem { action: aQuit }
    }

    // ---- katmanlar ----
    Toast {
        id: toastItem
        backdrop: contentRoot
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: selBar.shown && selBar.visible ? 46 + 56 : 46
        z: 50
    }
    JobCard {
        id: fileJob
        backdrop: contentRoot
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.rightMargin: 18
        anchors.bottomMargin: 46
        z: 50
    }
    // dönüşümler ayrı kuyrukta: kopyalama kartının üstünde kendi kartı
    JobCard {
        source: Converter
        backdrop: contentRoot
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.rightMargin: 18
        anchors.bottomMargin: fileJob.visible ? 46 + fileJob.height + 10 : 46
        z: 50
    }
    CommandPalette { id: palette; view: win.cv; actions: win.paletteActions }
    QuickLook {
        id: quick
        backdrop: contentRoot
        view: win.cv
        onOpenWith: (paths, anchor) => { openWithMenu.load(paths); openWithMenu.popup(anchor, 0, anchor.height + 4) }
        onRowChanged: if (openWithMenu.opened) openWithMenu.close()
        onClosed: if (openWithMenu.opened) openWithMenu.close()
    }
    ConfirmDialog { id: confirm }
    KeysHelp { id: keysHelp }
    SettingsDialog { id: settingsDialog; ui: prefs; currentPath: win.cv ? win.cv.path : "" }
    UndoHistoryDialog { id: undoHistory }
    ConflictDialog { id: conflict }
    BatchRenameDialog { id: batchRename }
    PermissionsDialog { id: permsDialog; objectName: "permsDialog"; onClosed: if (cv) cv.forceActiveFocus() }
    DuplicatesDialog { id: dupDialog; objectName: "dupDialog"; confirmDlg: confirm; onReveal: (p) => { win.openHere(FileOps.parentOf(p), FileOps.baseName(p)); dupDialog.close() } }
    InputDialog { id: input }
    FormatDialog {
        id: formatDlg
        onChosen: (dev, fs, label, name) => confirm.ask(qsTr("“%1” silinsin mi?").arg(name),
            qsTr("%1 biçiminde yeniden biçimlendirilecek; bellekteki TÜM dosyalar kalıcı olarak silinecek. Çöpe taşınmaz, geri alınamaz.").arg(fs === "vfat" ? "FAT32" : fs === "exfat" ? "exFAT" : "ext4"),
            qsTr("Biçimlendir"), function () { toast(qsTr("Biçimlendiriliyor…")); Places.formatVolume(dev, fs, label) }, true)
    }
    GeotagDialog { id: geotagDialog }
    ConvertDialog { id: convertDialog }
    DiskUsageDialog {
        id: usageDialog
        onOpenFolder: (p) => cv.go(p)
        onRevealItem: (dir, name) => { if (cv.path !== dir) cv.go(dir); cv.model.focusName = name }
    }
    WallpaperDialog { id: wallDialog; objectName: "wallDialog" }
    Connections {
        target: Wallpaper
        function onDone(msg, undo) { toastItem.show(msg, undo, false) }
        function onFailed(msg) { toastItem.show(msg, false, true) }
    }
    NetworkDialog { id: netDialog; onOpenUrl: (u) => cv.go(u) }
    CloudDialog { id: cloudDialog; objectName: "cloudDialog" }
    CloudPasswordDialog { id: cloudPass; objectName: "cloudPass" }
    Connections { target: Tags; function onFailed(msg) { toastItem.show(msg, false, true) } }
}
