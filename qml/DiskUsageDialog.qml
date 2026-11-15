import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Disk kullanımı: seçilen klasörün ağacı arka planda taranır (DiskUsage), solda sunburst, sağda en büyük öğeler.
// Tıklama klasöre iner, ortaya tıklama / Geri / Alt+Sol yukarı çıkar; çift tıklama o klasörü Arbor'da açar;
// sağ tık menüsünden çöpe atılır (iş kuyruğu + Ctrl+Z); silme/geri alma sonrası yalnızca o klasör yeniden okunur.
Popup {
    id: dlg
    property string rootPath: ""
    property string cur: ""
    property var v: ({ ok: false })
    property var space: ({ ok: false, total: 0, used: 0 })
    property var dirty: []            // çöpe attığımız öğelerin klasörleri: geri alınca yeniden okunur
    property string statusText: ""
    property bool statusUndo: false
    property string hoverPath: ""
    property var menuArc: null
    signal openFolder(string path)
    signal revealItem(string folder, string name)

    onRootPathChanged: if (rootPath !== "") space = DiskUsage.space(rootPath)
    onOpened: if (rootPath !== "") space = DiskUsage.space(rootPath)

    function start(path) {
        rootPath = path
        space = DiskUsage.space(path)
        cur = path
        v = ({ ok: false })
        dirty = []
        statusText = ""
        hoverPath = ""
        open()
        DiskUsage.start(path, crossCheck.checked)
        refresh()
    }
    function refresh() {
        var r = DiskUsage.view(cur)
        if (!r.ok && cur !== rootPath) { cur = rootPath; r = DiskUsage.view(cur) }
        v = r
    }
    function drillTo(path) { cur = path; hoverPath = ""; refresh() }
    function up() { if (v.ok && v.parent !== "" && cur !== rootPath) drillTo(v.parent) }
    function pct(p) { return (p * 100).toFixed(p < 0.1 ? 1 : 0) + " %" }
    function baseOf(p) { return FileOps.baseName(p) }

    // tek tık klasöre iner; çift tık Arbor'da açar. İkisi karışmasın diye inme kısa süre bekletilir.
    property string pendingEnter: ""
    Timer { id: clickWait; interval: Math.min(Qt.styleHints.mouseDoubleClickInterval, 260); onTriggered: if (dlg.pendingEnter) dlg.drillTo(dlg.pendingEnter) }
    function clicked(item) {
        if (!item || item.other || !item.isDir) { pendingEnter = ""; return }
        pendingEnter = item.path
        clickWait.restart()
    }
    function activated(item) {
        clickWait.stop(); pendingEnter = ""
        if (!item || item.other) return
        close()
        if (item.isDir) openFolder(item.path)
        else revealItem(FileOps.parentOf(item.path), baseOf(item.path))
    }
    function trashItem(item) {
        if (!item || item.other) return
        var parent = FileOps.parentOf(item.path)
        if (dirty.indexOf(parent) < 0) dirty = dirty.concat([parent])
        FileOps.trash([item.path])
    }
    function popMenu(item, x, y) {
        if (!item || item.other) return
        menuArc = item
        itemMenu.popup()
    }

    onClosed: { clickWait.stop(); DiskUsage.cancel() }

    Connections {
        target: DiskUsage
        function onUpdated() { if (dlg.opened) throttle.start() }
        function onFinished() { if (dlg.opened) dlg.refresh() }
    }
    Timer { id: throttle; interval: 120; onTriggered: dlg.refresh() }
    Connections {
        target: FileOps
        enabled: dlg.opened
        function onUndoChanged() { rescanTimer.restart() }
        function onNotify(msg, undoable) { dlg.statusText = msg; dlg.statusUndo = undoable; statusHide.restart() }
        function onFailed(msg) { dlg.statusText = msg; dlg.statusUndo = false; statusHide.restart() }
    }
    // silme ya da geri alma: ilgili klasörler yeniden okunur, grafik güncellenir
    Timer { id: rescanTimer; interval: 150; onTriggered: { for (var i = 0; i < dlg.dirty.length; i++) DiskUsage.rescan(dlg.dirty[i]) } }
    Timer { id: statusHide; interval: 7000; onTriggered: dlg.statusText = "" }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(1120, parent.width - 60)
    height: Math.min(720, parent.height - 60)
    modal: true
    focus: true
    padding: 20
    closePolicy: Popup.CloseOnEscape
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    Shortcut { enabled: dlg.opened; sequence: "Backspace"; onActivated: dlg.up() }
    Shortcut { enabled: dlg.opened; sequence: "Alt+Left"; onActivated: dlg.up() }
    Shortcut { enabled: dlg.opened; sequence: "Alt+Up"; onActivated: dlg.up() }
    Shortcut { enabled: dlg.opened; sequence: "Ctrl+Z"; onActivated: FileOps.undo() }
    Shortcut { enabled: dlg.opened; sequence: "F5"; onActivated: dlg.start(dlg.rootPath) }

    PMenu {
        id: itemMenu
        PMenuItem {
            visible: dlg.menuArc && dlg.menuArc.isDir
            text: qsTr("Bu klasöre in"); icon.name: "go-down|arrow-down"
            onTriggered: dlg.drillTo(dlg.menuArc.path)
        }
        PMenuItem {
            text: dlg.menuArc && dlg.menuArc.isDir ? qsTr("Arbor'da aç") : qsTr("Klasöründe göster")
            icon.name: "folder-open|document-open"
            onTriggered: dlg.activated(dlg.menuArc)
        }
        PMenuItem { text: qsTr("Yolu kopyala"); icon.name: "edit-copy"; onTriggered: FileOps.copyText(dlg.menuArc.path) }
        PMenuSeparator {}
        PMenuItem { text: qsTr("Çöpe taşı"); icon.name: "user-trash|edit-delete"; onTriggered: dlg.trashItem(dlg.menuArc) }
    }

    contentItem: ColumnLayout {
        spacing: 10

        // başlık
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1
                Text { textFormat: Text.PlainText; text: qsTr("Disk kullanımı"); font.pixelSize: Theme.fsLead + 2; font.weight: Font.DemiBold; color: Theme.text }
                Text {
                    Layout.fillWidth: true
                    textFormat: Text.PlainText
                    elide: Text.ElideLeft
                    text: dlg.v.ok ? dlg.v.path : dlg.rootPath
                    font.pixelSize: Theme.fsSmall
                    color: Theme.dim
                }
            }
            IconButton { iconName: "go-up"; tip: qsTr("Üst klasör"); keys: "Backspace"; enabled: dlg.v.ok && dlg.cur !== dlg.rootPath; onClicked: dlg.up() }
            IconButton { iconName: "view-refresh"; tip: qsTr("Yeniden tara"); keys: "F5"; onClicked: dlg.start(dlg.rootPath) }
            IconButton { iconName: "window-close"; tip: qsTr("Kapat"); keys: "Esc"; onClicked: dlg.close() }
        }

        // tarama durumu
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                elide: Text.ElideMiddle
                font.pixelSize: Theme.fsSmall
                color: Theme.dim
                text: DiskUsage.running ? qsTr("Taranıyor… %1 dosya, %2 — %3").arg(DiskUsage.files).arg(FileOps.formatSize(DiskUsage.bytes)).arg(DiskUsage.current)
                    : DiskUsage.cancelled ? qsTr("Tarama durduruldu: sonuçlar eksik. %1 dosya, %2").arg(DiskUsage.files).arg(FileOps.formatSize(DiskUsage.bytes))
                    : dlg.v.ok ? qsTr("%1 dosya, %2 klasör").arg(dlg.v.files).arg(dlg.v.dirs) + "  ·  " + FileOps.formatSize(dlg.v.size) : ""
            }
            Text {
                id: unreadableNote
                visible: !DiskUsage.running && DiskUsage.unreadable > 0
                textFormat: Text.PlainText
                font.pixelSize: Theme.fsSmall
                color: Theme.danger
                text: "⚠ " + qsTr("%1 klasör okunamadı").arg(DiskUsage.unreadable)
                HoverHandler { id: unreadHover }
                PToolTip { visible: unreadHover.hovered; text: DiskUsage.unreadablePaths().slice(0, 12).join("\n") }
            }
            Text {
                visible: !DiskUsage.running && DiskUsage.skipped > 0
                textFormat: Text.PlainText
                font.pixelSize: Theme.fsSmall
                color: Theme.dim
                text: qsTr("%1 bağlama noktası atlandı").arg(DiskUsage.skipped)
            }
            PCheckBox {
                id: crossCheck
                text: qsTr("Diğer dosya sistemlerine de gir")
                font.pixelSize: Theme.fsSmall
                onToggled: if (dlg.opened) dlg.start(dlg.rootPath)
            }
            PButton { visible: DiskUsage.running; text: qsTr("Durdur"); onClicked: DiskUsage.cancel() }
        }
        Rectangle {
            Layout.fillWidth: true
            height: 3
            radius: 1.5
            color: Theme.line
            opacity: DiskUsage.running ? 1 : 0
            clip: true
            Rectangle {
                id: runner
                // "Hareketleri azalt": çizgi koşmaz, tarama sürdükçe tam genişlikte durur
                width: Theme.reduceMotion ? parent.width : parent.width * 0.25
                height: parent.height; radius: 1.5; color: Theme.accent
                SequentialAnimation on x {
                    running: DiskUsage.running && !Theme.reduceMotion; loops: Animation.Infinite
                    onRunningChanged: if (!running) runner.x = 0
                    NumberAnimation { from: -runner.width; to: runner.parent.width; duration: Theme.dur(1300); easing.type: Easing.InOutQuad }
                }
            }
        }

        // grafik + liste
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 22

            ColumnLayout {
                id: leftCol
                Layout.fillHeight: true
                Layout.preferredWidth: Math.max(300, Math.min(parent.height - 40, parent.width * 0.52))
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 12
                    DiskCapsule {
                        Layout.alignment: Qt.AlignVCenter
                        readonly property real _scale: leftCol.width < 460 ? 0.75 : 1.0
                        scale: _scale
                        Layout.preferredWidth: Math.round(implicitWidth * _scale)
                        Layout.preferredHeight: Math.round(implicitHeight * _scale)
                        layers: dlg.v.ok && dlg.space.ok
                            ? DiskUsage.capsuleLayers(dlg.v.cats, dlg.v.size, dlg.space.total, dlg.space.used)
                            : []
                        caption: dlg.space.ok && dlg.space.total > 0
                            ? qsTr("%1 · %2 dolu").arg(FileOps.formatSize(dlg.space.total)).arg("%" + Math.round(dlg.space.used / dlg.space.total * 100))
                            : ""
                    }
                    UsageChart {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        arcs: dlg.v.ok ? dlg.v.arcs : []
                        total: dlg.v.ok ? dlg.v.size : 0
                        title: dlg.v.ok ? dlg.v.name : ""
                        sizeText: dlg.v.ok ? FileOps.formatSize(dlg.v.size) : ""
                        canUp: dlg.v.ok && dlg.cur !== dlg.rootPath
                        hoverPath: dlg.hoverPath
                        onArcClicked: (a) => dlg.clicked(a)
                        onArcDoubleClicked: (a) => dlg.activated(a)
                        onArcContext: (a, x, y) => dlg.popMenu(a, x, y)
                        onCenterClicked: dlg.up()
                    }
                }
                // açıklama: dosya türü renkleri, bu görünümdeki toplamlarla
                Flow {
                    Layout.fillWidth: true
                    spacing: 14
                    Repeater {
                        model: ["image", "video", "audio", "doc", "archive", "other", "outside"]
                        delegate: Row {
                            required property string modelData
                            readonly property real outsideSize: dlg.v.ok && dlg.space.ok ? dlg.space.used - dlg.v.size : -1
                            visible: modelData !== "outside" || outsideSize >= 0
                            spacing: 6
                            Rectangle { width: 10; height: 10; radius: 2; anchors.verticalCenter: parent.verticalCenter; color: Theme.usageColor(modelData) }
                            Text {
                                textFormat: Text.PlainText
                                font.pixelSize: Theme.fsSmall
                                color: Theme.dim
                                text: Theme.usageLabel(modelData) + (
                                    modelData === "outside"
                                        ? (outsideSize >= 0 ? "  " + FileOps.formatSize(outsideSize) : "")
                                        : (dlg.v.ok ? "  " + FileOps.formatSize(dlg.v.cats[modelData]) : "")
                                )
                            }
                        }
                    }
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 4
                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 10
                    Layout.rightMargin: 10
                    Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: qsTr("En büyük öğeler"); font.pixelSize: Theme.fsSmall; font.weight: Font.DemiBold; color: Theme.dim }
                    Text { Layout.preferredWidth: 80; horizontalAlignment: Text.AlignRight; textFormat: Text.PlainText; text: qsTr("Boyut"); font.pixelSize: Theme.fsSmall; font.weight: Font.DemiBold; color: Theme.dim }
                    Text { Layout.preferredWidth: 52; horizontalAlignment: Text.AlignRight; textFormat: Text.PlainText; text: qsTr("Pay"); font.pixelSize: Theme.fsSmall; font.weight: Font.DemiBold; color: Theme.dim }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: Theme.line }
                ListView {
                    id: list
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    model: dlg.v.ok ? dlg.v.items : []
                    ScrollBar.vertical: PScrollBar {}
                    Text {
                        anchors.centerIn: parent
                        visible: list.count === 0
                        textFormat: Text.PlainText
                        color: Theme.dim
                        font.pixelSize: Theme.fs
                        text: DiskUsage.running ? qsTr("Taranıyor…") : qsTr("Bu klasör boş")
                    }
                    delegate: Item {
                        id: row
                        required property var modelData
                        readonly property bool hot: dlg.hoverPath === modelData.path
                        width: list.width
                        height: 34
                        Rectangle {
                            anchors.fill: parent
                            anchors.margins: 1
                            radius: 8
                            color: row.hot || rowHover.hovered ? Theme.hover : "transparent"
                        }
                        // pay çubuğu: en büyük öğeye göre
                        Rectangle {
                            x: 1; y: parent.height - 4
                            height: 2; radius: 1
                            width: Math.max(2, (parent.width - 2) * (list.count > 0 && dlg.v.items[0].size > 0 ? modelData.size / dlg.v.items[0].size : 0))
                            color: Theme.usageColor(modelData.cat)
                            opacity: modelData.other ? 0.45 : 0.9
                        }
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 10
                            anchors.rightMargin: 10
                            anchors.bottomMargin: 3
                            spacing: 8
                            Rectangle { width: 10; height: 10; radius: 2; color: Theme.usageColor(modelData.cat); opacity: modelData.other ? 0.5 : 1 }
                            Text {
                                Layout.fillWidth: true
                                textFormat: Text.PlainText
                                elide: Text.ElideMiddle
                                text: (modelData.isDir ? "▸ " : "") + modelData.name
                                color: modelData.other ? Theme.dim : Theme.text
                                font.pixelSize: Theme.fs
                            }
                            Text { Layout.preferredWidth: 80; horizontalAlignment: Text.AlignRight; textFormat: Text.PlainText; text: FileOps.formatSize(modelData.size); color: Theme.text; font.pixelSize: Theme.fs }
                            Text { Layout.preferredWidth: 52; horizontalAlignment: Text.AlignRight; textFormat: Text.PlainText; text: dlg.pct(modelData.pct); color: Theme.dim; font.pixelSize: Theme.fs }
                        }
                        HoverHandler {
                            id: rowHover
                            cursorShape: modelData.isDir && !modelData.other ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onHoveredChanged: dlg.hoverPath = hovered ? modelData.path : (dlg.hoverPath === modelData.path ? "" : dlg.hoverPath)
                        }
                        TapHandler { acceptedButtons: Qt.LeftButton; onTapped: dlg.clicked(modelData); onDoubleTapped: dlg.activated(modelData) }
                        TapHandler { acceptedButtons: Qt.RightButton; onTapped: dlg.popMenu(modelData, 0, 0) }
                        PToolTip { visible: rowHover.hovered && !modelData.other; text: modelData.path }
                    }
                }
            }
        }

        // silme sonrası bildirim (bu pencere açıkken ana pencerenin bildirimi görünmez)
        Rectangle {
            Layout.fillWidth: true
            visible: dlg.statusText !== ""
            implicitHeight: 36
            radius: Theme.rControl
            color: Theme.field
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 6
                Text { Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight; text: dlg.statusText; color: Theme.text; font.pixelSize: Theme.fs }
                PButton { visible: dlg.statusUndo; text: qsTr("Geri al"); implicitHeight: 26; onClicked: { FileOps.undo(); dlg.statusText = "" } }
            }
        }
    }
}
