import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtCore
import Tether

ApplicationWindow {
    id: win
    property string startPath
    property string startSelect
    property bool waitForRequest: false

    width: 1280
    height: 800
    minimumWidth: 720
    minimumHeight: 440
    visible: true
    color: Theme.canvas
    title: Picker.active ? (Picker.title || (Picker.mode === "open" ? "Dosya seç" : "Farklı kaydet")) + " — Tether"
                         : (cv ? cv.title : "") + " — Tether"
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
    readonly property bool modalOpen: palette.opened || quick.opened || confirm.opened || keysHelp.opened || conflict.opened || batchRename.opened || input.opened || netDialog.opened || cloudDialog.opened || cloudPass.opened || wallDialog.opened

    Component.onCompleted: {
        if (waitForRequest) { requestFallback.start(); return }
        var p = startPath || (prefs.lastPath && FileOps.isDir(prefs.lastPath) ? prefs.lastPath : FileOps.homePath())
        tabs.append({ startPath: p, startSelect: startPath ? startSelect : "" })
    }
    // D-Bus ile başlatıldı ama istek gelmediyse ev klasörünü aç
    Timer { id: requestFallback; interval: 2500; onTriggered: if (tabs.count === 0) win.openTab(FileOps.homePath()) }

    Connections {
        target: Picker
        function onRiskConfirm(paths, title, message) {
            confirm.ask(title, message, "Yine de devam et", function () { Picker.acceptRisky(paths) }, true)
        }
    }

    // Diğer uygulamaların "klasörde göster" istekleri ve ikinci `tether` çağrıları
    Connections {
        target: Bus
        function onRequested(mode, paths, token) {
            for (var i = 0; i < paths.length; i++) {
                var p = paths[i]
                if (mode === "folders" && FileOps.isDir(p)) win.showPath(p, "")
                else win.showPath(FileOps.parentOf(p), FileOps.baseName(p))
            }
            if (mode === "properties") prefs.previewVisible = true
            if (win.visibility === Window.Minimized) win.showNormal()
            win.raise()
            win.requestActivate()
        }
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
    onClosing: {
        if (Picker.active) { Picker.cancel(); return }
        if (cv) prefs.lastPath = cv.path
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
    function zoom(step) { prefs.iconSize = Math.max(32, Math.min(192, prefs.iconSize + step * 16)) }

    Connections {
        target: FileOps
        function onNotify(msg, undo) { toastItem.show(msg, undo, false) }
        function onFailed(msg) { toastItem.show(msg, false, true) }
        function onUntrustedLauncher(path, name, command) {
            confirm.ask("Bu dosya bir program çalıştırmak istiyor",
                        "“" + FileOps.baseName(path) + "” bir uygulama kısayolu" + (name ? " (kendini “" + name + "” olarak tanıtıyor)" : "")
                        + ". İndirilen ya da başka bir yerden gelen kısayollar zararlı olabilir.\n\nÇalıştıracağı komut:\n" + command
                        + "\n\nÇalıştırırsanız, dosya değişmediği sürece bir daha sorulmaz.",
                        "Yine de çalıştır", function () { FileOps.runUntrustedLauncher(path, command) }, true)
        }
        function onUntrustedProgram(path, kind) {
            confirm.ask("Bu dosya bir program",
                        "“" + FileOps.baseName(path) + "” (" + kind + ") açıldığında bilgisayarınızda program olarak çalışabilir. "
                        + "İndirilen ya da başka bir yerden gelen programlar bilgisayarınızı ele geçirebilir.\n\nKonum: " + path,
                        "Yine de çalıştır", function () { FileOps.openProgramAnyway(path) }, true)
        }
        function onUnsafeTerminal(path) {
            confirm.ask("Bu klasördeki git deposu komut çalıştırabilir",
                        "Deponun kendi ayarlarında git çağrıldığında dış program çalıştıran anahtarlar var (ör. core.fsmonitor). "
                        + "Terminalin istemi git'i çağırdığı anda bu komutlar çalışır. İndirdiğiniz ya da güvenmediğiniz bir depoysa açmayın.\n\n" + path,
                        "Yine de aç", function () { FileOps.openTerminalAnyway(path) }, true)
        }
        function onPasteConfirm(dest, paths, cut) {
            var names = paths.slice(0, 8).map(function (p) { return p }).join("\n") + (paths.length > 8 ? "\n… ve " + (paths.length - 8) + " öğe daha" : "")
            confirm.ask(paths.length + " öğe başka bir uygulamadan " + (cut ? "taşınsın mı?" : "buraya kopyalansın mı?"),
                        "Pano Tether dışından geldi. Şu öğeler " + (cut ? "bulundukları yerden alınıp " : "") + FileOps.baseName(dest) + " klasörüne " + (cut ? "taşınacak" : "kopyalanacak") + ":\n\n" + names,
                        cut ? "Taşı" : "Kopyala", function () { FileOps.pasteConfirmed(dest) }, true)
        }
        function onRevealed(dir, name) {
            if (cv && cv.path === dir) { cv.model.focusName = name; cv.model.refresh() }
        }
    }

    Connections {
        target: Places
        function onMountFailed(msg) { toastItem.show("Sürücü bağlanamadı: " + msg, false, true) }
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
    Action { id: aOpen; property string keys: "Enter"; text: "Aç"; icon.name: "document-open"; enabled: selCount > 0; onTriggered: cv.openSelection() }
    Action { id: aOpenTab; text: "Yeni sekmede aç"; icon.name: "tab-new"; onTriggered: { var s = sel(); for (var i = 0; i < s.length; i++) if (FileOps.isDir(s[i])) openTab(s[i]) } }
    Action { id: aCut; property string keys: "Ctrl+X"; text: "Kes"; icon.name: "edit-cut"; enabled: selCount > 0 && !cv.inTrash; onTriggered: FileOps.setClipboard(sel(), true) }
    Action { id: aCopy; property string keys: "Ctrl+C"; text: "Kopyala"; icon.name: "edit-copy"; enabled: selCount > 0; onTriggered: FileOps.setClipboard(sel(), false) }
    Action {
        id: aPaste; property string keys: "Ctrl+V"; text: "Yapıştır"; icon.name: "edit-paste"
        enabled: FileOps.canPaste && cv && !cv.inTrash
        onTriggered: {
            var s = sel()
            var into = s.length === 1 && FileOps.isDir(s[0]) && itemMenu.opened ? s[0] : cv.path
            FileOps.paste(into)
        }
    }
    Action {
        id: aRename; property string keys: "F2"; text: selCount > 1 ? "Toplu yeniden adlandır…" : "Yeniden adlandır"; icon.name: "edit-rename"
        enabled: selCount > 0 && !cv.inTrash
        onTriggered: selCount > 1 ? batchRename.start(sel()) : cv.startRename(-1)
    }
    Action { id: aExtract; text: "Buraya aç"; icon.name: "archive-extract|ark"; enabled: selCount > 0; onTriggered: FileOps.extractHere(sel()) }
    Action { id: aTrash; property string keys: "Delete"; text: "Çöpe taşı"; icon.name: FileOps.trashIcon(); enabled: selCount > 0 && !cv.inTrash; onTriggered: FileOps.trash(sel()) }
    Action {
        id: aDelete; property string keys: "Shift+Delete"; text: "Kalıcı olarak sil…"; icon.name: "edit-delete-shred|edit-delete"; enabled: selCount > 0
        onTriggered: {
            var s = sel()
            confirm.ask(s.length === 1 ? "“" + FileOps.baseName(s[0]) + "” kalıcı olarak silinsin mi?" : s.length + " öğe kalıcı olarak silinsin mi?",
                        "Bu işlem geri alınamaz; öğeler çöpe gitmez.", "Kalıcı olarak sil", function () { FileOps.deletePermanently(s) })
        }
    }
    Action { id: aZip; text: "ZIP olarak sıkıştır"; icon.name: "application-zip|package-x-generic"; enabled: selCount > 0 && !cv.inTrash; onTriggered: FileOps.compress(sel(), "zip") }
    Action { id: aRestore; text: "Geri yükle"; icon.name: "edit-undo"; enabled: selCount > 0; onTriggered: FileOps.restoreFromTrash(sel()) }
    Action { id: aCopyPath; property string keys: "Ctrl+Shift+C"; text: "Yolu kopyala"; icon.name: "edit-copy-path|edit-copy"; onTriggered: { var s = sel(); FileOps.copyText(s.length ? s.join("\n") : cv.path) } }
    Action { id: aPin; property string keys: "Ctrl+D"; text: "Kenar çubuğuna sabitle"; icon.name: "window-pin|pin"; onTriggered: { var s = sel(); if (s.length === 0) s = [cv.path]; for (var i = 0; i < s.length; i++) Places.pin(s[i]) } }
    Action { id: aQuick; property string keys: "Boşluk"; text: "Hızlı bakış"; icon.name: "view-preview|document-preview"; onTriggered: quick.toggle() }
    Action { id: aNewFolder; property string keys: "Ctrl+Shift+N"; text: "Yeni klasör"; icon.name: "folder-new"; enabled: cv && !cv.inTrash; onTriggered: cv.newFolder() }
    Action { id: aNewFile; text: "Yeni metin dosyası"; icon.name: "document-new"; enabled: cv && !cv.inTrash; onTriggered: cv.newFile() }
    Action {
        id: aPanel; property string keys: "F4"; text: "Komut paneli"; icon.name: "utilities-terminal"; checkable: true; checked: prefs.panelVisible
        onTriggered: { prefs.panelVisible = !prefs.panelVisible; if (prefs.panelVisible) Qt.callLater(cmdPanel.focusInput); else if (cv) cv.forceActiveFocus() }
    }
    Action { id: aTerminal; property string keys: "Shift+F4"; text: "Konsole'da aç"; icon.name: "utilities-terminal"; onTriggered: FileOps.openTerminal(cv.path) }
    Action { id: aHidden; property string keys: "Ctrl+H"; text: "Gizli dosyaları göster"; icon.name: "view-hidden"; checkable: true; checked: prefs.showHidden; onTriggered: prefs.showHidden = !prefs.showHidden }
    Action { id: aSplit; property string keys: "F3"; text: "Bölünmüş görünüm"; icon.name: "view-split-left-right"; checkable: true; checked: page ? page.split : false; onTriggered: page.toggleSplit() }
    Action { id: aCopyOther; text: "Diğer bölmeye kopyala"; icon.name: "edit-copy"; enabled: selCount > 0 && page && page.split; onTriggered: FileOps.copy(sel(), page.other.path) }
    Action { id: aMoveOther; text: "Diğer bölmeye taşı"; icon.name: "go-next|edit-cut"; enabled: selCount > 0 && page && page.split && !cv.inTrash; onTriggered: FileOps.move(sel(), page.other.path) }
    Action { id: aPreview; property string keys: "F11"; text: "Ayrıntı paneli"; icon.name: "view-right-new"; checkable: true; checked: prefs.previewVisible; onTriggered: prefs.previewVisible = !prefs.previewVisible }
    Action { id: aSelectAll; property string keys: "Ctrl+A"; text: "Tümünü seç"; icon.name: "edit-select-all"; onTriggered: cm.selectAll() }
    Action { id: aUndo; property string keys: "Ctrl+Z"; text: FileOps.canUndo ? "Geri al: " + FileOps.undoText : "Geri al"; icon.name: "edit-undo"; enabled: FileOps.canUndo; onTriggered: FileOps.undo() }
    Action { id: aNewTab; property string keys: "Ctrl+T"; text: "Yeni sekme"; icon.name: "tab-new"; onTriggered: openTab(cv ? cv.path : FileOps.homePath()) }
    Action { id: aCloseTab; property string keys: "Ctrl+W"; text: "Sekmeyi kapat"; icon.name: "tab-close"; enabled: tabs.count > 1; onTriggered: closeTab(currentTab) }
    Action { id: aPalette; property string keys: "Ctrl+K"; text: "Komut paleti"; icon.name: "search"; onTriggered: palette.open() }
    Action { id: aKeys; property string keys: "Ctrl+/"; text: "Klavye kısayolları"; icon.name: "input-keyboard|preferences-desktop-keyboard"; onTriggered: keysHelp.open() }
    Action {
        id: aEmptyTrash; text: "Çöpü boşalt…"; icon.name: "trash-empty"
        onTriggered: confirm.ask("Çöp boşaltılsın mı?", FileOps.trashCount() + " öğe kalıcı olarak silinecek. Bu işlem geri alınamaz.",
                                 "Çöpü boşalt", function () { FileOps.emptyTrash() })
    }

    readonly property var paletteActions: [
        { title: "Yeni klasör", icon: "folder-new", keys: "Ctrl+Shift+N", run: function () { aNewFolder.trigger() } },
        { title: "Yeni metin dosyası", icon: "document-new", keys: "", run: function () { aNewFile.trigger() } },
        { title: "Yeni sekme", icon: "tab-new", keys: "Ctrl+T", run: function () { aNewTab.trigger() } },
        { title: "Komut paneli", icon: "utilities-terminal", keys: "F4", run: function () { aPanel.trigger() } },
        { title: "Konsole'da aç", icon: "utilities-terminal", keys: "Shift+F4", run: function () { aTerminal.trigger() } },
        { title: prefs.showHidden ? "Gizli dosyaları gizle" : "Gizli dosyaları göster", icon: "view-hidden", keys: "Ctrl+H", run: function () { aHidden.trigger() } },
        { title: "Izgara görünümü", icon: "view-list-icons", keys: "Ctrl+1", run: function () { prefs.viewMode = "grid" } },
        { title: "Liste görünümü", icon: "view-list-details", keys: "Ctrl+2", run: function () { prefs.viewMode = "list" } },
        { title: "Ayrıntı panelini aç/kapat", icon: "view-right-new", keys: "F11", run: function () { aPreview.trigger() } },
        { title: "Bölünmüş görünümü aç/kapat", icon: "view-split-left-right", keys: "F3", run: function () { aSplit.trigger() } },
        { title: "Yolu kopyala", icon: "edit-copy", keys: "Ctrl+Shift+C", run: function () { aCopyPath.trigger() } },
        { title: "Bu klasörü sabitle", icon: "window-pin|pin", keys: "Ctrl+D", run: function () { Places.pin(cv.path) } },
        { title: "Ada göre sırala", icon: "view-sort", keys: "", run: function () { prefs.sortKey = "name" } },
        { title: "Tarihe göre sırala", icon: "view-sort", keys: "", run: function () { prefs.sortKey = "modified"; prefs.sortAscending = false } },
        { title: "Boyuta göre sırala", icon: "view-sort", keys: "", run: function () { prefs.sortKey = "size"; prefs.sortAscending = false } },
        { title: "Çöpü aç", icon: FileOps.trashIcon(), keys: "", run: function () { cv.go(FileOps.trashPath()) } },
        { title: "Çöpü boşalt", icon: "trash-empty", keys: "", run: function () { aEmptyTrash.trigger() } },
        { title: "Klavye kısayolları", icon: "input-keyboard", keys: "Ctrl+/", run: function () { keysHelp.open() } }
    ]

    // ---- kısayollar ----
    component Key: Shortcut { enabled: !win.modalOpen; context: Qt.WindowShortcut }
    Key { sequence: "Ctrl+X"; onActivated: aCut.trigger() }
    Key { sequence: "Ctrl+C"; onActivated: aCopy.trigger() }
    Key { sequence: "Ctrl+V"; onActivated: aPaste.trigger() }
    Key { sequence: "F2"; onActivated: aRename.trigger() }
    Key { sequence: "Delete"; onActivated: cv.inTrash ? aDelete.trigger() : aTrash.trigger() }
    Key { sequence: "Shift+Delete"; onActivated: aDelete.trigger() }
    Key { sequence: "Ctrl+Shift+C"; onActivated: aCopyPath.trigger() }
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
    Key { sequence: "Ctrl+1"; onActivated: prefs.viewMode = "grid" }
    Key { sequence: "Ctrl+2"; onActivated: prefs.viewMode = "list" }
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

    // ---- yerleşim ----
    RowLayout {
        anchors.fill: parent
        spacing: 0

        Sidebar {
            Layout.preferredWidth: prefs.sidebarWidth
            Layout.fillHeight: true
            currentPath: cv ? cv.path : ""
            onNavigate: (p) => cv.go(p)
            onOpenInTab: (p) => win.openTab(p)
            onEmptyTrash: aEmptyTrash.trigger()
            onAddNetwork: netDialog.start()
            onAddCloud: Cloud.locked ? cloudPass.unlock("Bulut hesapları") : cloudDialog.start()
            onSetCloudPassword: cloudPass.setNew()
            onRemoveCloudPassword: confirm.ask("Parola koruması kaldırılsın mı?",
                                               "Bulut hesaplarının erişim anahtarları diskte yeniden şifresiz durur.",
                                               "Kaldır", function () { Cloud.removePassword() })
            onRemoveCloud: (name) => confirm.ask("“" + name + "” hesabı kaldırılsın mı?",
                                                 "Bağlantı kesilir ve hesap rclone ayarlarından silinir. Buluttaki dosyalarınıza dokunulmaz.",
                                                 "Kaldır", function () { Cloud.remove(name) })
            onShowTag: (name) => { cv.go(FileOps.homePath()); cv.model.searchTag(name) }
        }
        Splitter { onDragged: (dx) => prefs.sidebarWidth = Math.max(170, Math.min(380, prefs.sidebarWidth + dx)) }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            HeaderBar {
                id: header
                Layout.fillWidth: true
                view: win.cv
                viewMode: prefs.viewMode
                previewVisible: prefs.previewVisible
                splitActive: win.page ? win.page.split : false
                onToggleSplit: aSplit.trigger()
                onViewModeRequested: (m) => prefs.viewMode = m
                onTogglePreview: aPreview.trigger()
                onSortMenuRequested: (a) => sortMenu.popup(a, 0, a.height + 4)
                onMainMenuRequested: (a) => mainMenu.popup(a, a.width - mainMenu.width, a.height + 4)
            }

            TabStrip {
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
                            if (prefs.sortKey === k) prefs.sortAscending = !prefs.sortAscending
                            else { prefs.sortKey = k; prefs.sortAscending = k === "name" || k === "type" }
                        }
                    }
                }
            }
            SelectionBar {
                id: selBar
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
                onConfirmOverwrite: (path) => confirm.ask("“" + FileOps.baseName(path) + "” zaten var. Üzerine yazılsın mı?",
                                                          "Mevcut dosyanın içeriği değiştirilecek.", "Üzerine yaz", function () { Picker.accept([path]) })
                onConfirmOverwriteMany: (paths, existing) => confirm.ask(existing.length + " dosya zaten var. Üzerlerine yazılsın mı?",
                                                          existing.map(function (p) { return FileOps.baseName(p) }).join("\n"),
                                                          "Üzerine yaz", function () { Picker.accept(paths) })
            }

            StatusBar {
                visible: !Picker.active
                Layout.fillWidth: true
                view: win.cv
                iconSize: prefs.iconSize
                viewMode: prefs.viewMode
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
            view: win.cv
            onOpenWith: (paths, anchor) => { openWithMenu.load(paths); openWithMenu.popup(anchor, 0, anchor.height + 4) }
        }
    }

    component Splitter: Item {
        id: sp
        signal dragged(real dx)
        Layout.fillHeight: true
        implicitWidth: 1
        Rectangle { anchors.fill: parent; color: Theme.line }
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
        property bool archiveSel: false
        onAboutToShow: {
            archiveSel = win.sel().length > 0 && win.sel().every(function (p) { return FileOps.isArchive(p) })
            allDirs = win.sel().length > 0 && win.sel().every(function (p) { return FileOps.isDir(p) })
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
            openWithMenu.load(win.sel())
            // dönüştür alt menüsü yalnızca seçilenlerin hepsi aynı hedef biçimlere dönüşebiliyorsa durur
            convertMenu.info = cv && cv.inTrash ? { targets: [], merge: "" } : Converter.info(win.sel())
            var canConvert = convertMenu.info.targets.length > 0 || convertMenu.info.merge !== ""
            var vAt = -1
            for (var v = 0; v < itemMenu.count; v++) if (itemMenu.menuAt(v) === convertMenu) vAt = v
            if (canConvert && vAt < 0) itemMenu.insertMenu(itemMenu.indexOfMenu(compressMenu), convertMenu)
            else if (!canConvert && vAt >= 0) itemMenu.takeMenu(vAt)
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
            title: "Birlikte aç"
            property var apps: []
            function load(paths) { apps = paths.length > 0 && !FileOps.isDir(paths[0]) ? Apps.appsFor(paths[0]) : [] }
            Instantiator {
                model: openWithMenu.apps
                delegate: PMenuItem {
                    required property var modelData
                    text: modelData.name + (modelData.isDefault ? "  (varsayılan)" : "")
                    icon.name: modelData.icon + "|application-x-executable"
                    onTriggered: Apps.launch(modelData.id, win.sel())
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
        PMenuItem { action: aPaste; visible: itemMenu.dirSel; text: "Bu klasöre yapıştır" }
        PMenuItem { action: aCopyOther; visible: win.page && win.page.split }
        PMenuItem { action: aMoveOther; visible: win.page && win.page.split }
        PMenuItem { action: aCopyPath }
        PMenuSeparator {}
        PMenuItem { action: aRename }
        PMenuItem { action: aExtract; visible: itemMenu.archiveSel }
        PMenu {
            id: wallMenu
            title: "Duvar kâğıdı yap"
            property var screens: []
            PMenuItem { text: "Tüm masaüstleri"; icon.name: "preferences-desktop-wallpaper|user-desktop"; onTriggered: Wallpaper.apply(win.sel()[0], [-1], false, "crop") }
            Instantiator {
                model: wallMenu.screens.length > 1 ? wallMenu.screens : []
                delegate: PMenuItem {
                    required property var modelData
                    text: "Yalnızca " + modelData.label + (modelData.primary ? " (birincil)" : "")
                    icon.name: modelData.label.indexOf("Dizüstü") === 0 ? "computer-laptop|video-display" : "video-display|computer"
                    onTriggered: Wallpaper.apply(win.sel()[0], [modelData.index], false, "crop")
                }
                onObjectAdded: (i, o) => wallMenu.insertItem(i + 1, o)
                onObjectRemoved: (i, o) => wallMenu.removeItem(o)
            }
            PMenuSeparator {}
            PMenuItem { text: "Kilit ekranı"; icon.name: "system-lock-screen|lock"; onTriggered: Wallpaper.apply(win.sel()[0], [], true, "crop") }
            PMenuItem { text: "Masaüstü ve kilit ekranı"; icon.name: "preferences-desktop-wallpaper"; onTriggered: Wallpaper.apply(win.sel()[0], [-1], true, "crop") }
            PMenuSeparator {}
            PMenuItem { text: "Ayrıntılı…"; icon.name: "configure|preferences-desktop-wallpaper"; onTriggered: wallDialog.start(win.sel()[0]) }
        }
        PMenu {
            id: convertMenu
            title: "Dönüştür"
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
                text: "Ayarlarla dönüştür…"
                icon.name: "configure|document-export"
                onTriggered: convertDialog.start(win.sel(), convertMenu.info, win.page && win.page.split && win.page.other ? win.page.other.path : "")
            }
        }
        PMenu {
            id: compressMenu
            title: "Sıkıştır"
            enabled: !(cv && cv.inTrash)
            PMenuItem { text: "ZIP (her yerde açılır)"; icon.name: "application-zip|package-x-generic"; onTriggered: FileOps.compress(win.sel(), "zip") }
            PMenuItem { text: "tar.gz"; icon.name: "application-x-compressed-tar|package-x-generic"; onTriggered: FileOps.compress(win.sel(), "tar.gz") }
            PMenuItem { text: "tar.zst (hızlı, küçük)"; icon.name: "application-x-zstd-compressed-tar|package-x-generic"; onTriggered: FileOps.compress(win.sel(), "tar.zst") }
            PMenuItem { text: "tar.xz (en küçük)"; icon.name: "application-x-xz-compressed-tar|package-x-generic"; onTriggered: FileOps.compress(win.sel(), "tar.xz") }
        }
        PMenu {
            id: tagMenu
            title: "Etiketler"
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
                text: "Yeni etiket…"
                icon.name: "tag-new|tag"
                onTriggered: {
                    var targets = win.sel()
                    input.ask("Yeni etiket", "Örneğin: Önemli, Fatura, Okunacak", "Etiketle", "", function (name) { Tags.setTag(targets, name, true) })
                }
            }
        }
        PMenu {
            id: colorMenu
            title: "Klasör rengi"
            property string current: ""
            onAboutToShow: current = win.sel().length ? FileOps.folderColorOf(win.sel()[0]) : ""
            PMenuItem {
                text: "Varsayılan (çizgi)"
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
                    icon.name: "tether-folder::" + modelData.hex
                    onTriggered: FileOps.setFolderColor(win.sel(), modelData.name)
                }
                onObjectAdded: (i, o) => colorMenu.insertItem(i + 2, o)
                onObjectRemoved: (i, o) => colorMenu.removeItem(o)
            }
        }
        PMenuItem { action: aPin; visible: itemMenu.dirSel }
        PMenuItem { text: "Terminalde aç"; icon.name: "utilities-terminal"; visible: itemMenu.dirSel; onTriggered: FileOps.openTerminal(win.sel()[0]) }
        PMenu {
            id: phoneMenu
            title: "Telefona gönder"
            property var phones: []
            Instantiator {
                model: phoneMenu.phones
                delegate: PMenuItem {
                    required property var modelData
                    text: modelData.name + (modelData.reachable ? "" : "  (erişilemiyor)")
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
        PMenuItem { action: aTerminal }
        PMenuItem { action: aCopyPath }
        PMenuItem { action: aPin; text: "Bu klasörü sabitle" }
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
            checked: prefs.sortKey === key
            onTriggered: { prefs.sortKey = key; checked = Qt.binding(function () { return prefs.sortKey === key }) }
        }
        SortItem { text: "Ad"; key: "name" }
        SortItem { text: "Değiştirilme tarihi"; key: "modified" }
        SortItem { text: "Boyut"; key: "size" }
        SortItem { text: "Tür"; key: "type" }
        PMenuSeparator {}
        PMenuItem {
            text: prefs.sortAscending ? "Artan sırada" : "Azalan sırada"
            icon.name: prefs.sortAscending ? "view-sort-ascending" : "view-sort-descending"
            onTriggered: prefs.sortAscending = !prefs.sortAscending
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
        PMenuItem { action: aKeys }
    }

    // ---- katmanlar ----
    Toast {
        id: toastItem
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: selBar.shown && selBar.visible ? 46 + 56 : 46
        z: 50
    }
    JobCard {
        id: fileJob
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.rightMargin: 18
        anchors.bottomMargin: 46
        z: 50
    }
    // dönüşümler ayrı kuyrukta: kopyalama kartının üstünde kendi kartı
    JobCard {
        source: Converter
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.rightMargin: 18
        anchors.bottomMargin: fileJob.visible ? 46 + fileJob.height + 10 : 46
        z: 50
    }
    CommandPalette { id: palette; view: win.cv; actions: win.paletteActions }
    QuickLook { id: quick; view: win.cv }
    ConfirmDialog { id: confirm }
    KeysHelp { id: keysHelp }
    ConflictDialog { id: conflict }
    BatchRenameDialog { id: batchRename }
    InputDialog { id: input }
    ConvertDialog { id: convertDialog }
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
