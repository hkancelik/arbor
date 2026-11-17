import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Effects
import Arbor

// Sütun (Miller) görünümü: üst klasörler solda, bulunulan klasör ortada, seçili klasörün içeriği (ya da
// seçili dosyanın özeti) sağda. Bulunulan klasörün sütunu FolderView'un kendi modelidir: seçim, açma, sağ tık,
// sürükle-bırak ve yeniden adlandırma tıpkı liste görünümündeki gibi çalışır. Öteki sütunların her biri kendi
// FolderModel örneğiyle tembel yüklenir.
Item {
    id: cv
    required property var host
    readonly property var fm: host.model

    // FolderView'un activeView sözleşmesi (QuickLook ve klavye gezinmesi de bunu kullanır)
    property alias currentIndex: mainCol.currentIndex
    property alias contentY: mainCol.contentY
    readonly property real originY: mainCol.originY
    readonly property real topMargin: mainCol.topMargin
    readonly property real bottomMargin: mainCol.bottomMargin
    readonly property real contentHeight: mainCol.contentHeight
    readonly property real contentX: 0
    function positionViewAtIndex(row, mode) { mainCol.positionViewAtIndex(row) }

    readonly property int colW: 236
    readonly property int maxAncestors: 4
    property var ancestors: chain(fm.path)
    property string selectFirst: ""       // Sağ okla girilen klasör: yüklenince ilk öğeyi seç
    // seçili öğenin özeti (tek seçimde)
    property string selPath: ""
    property var selInfo: ({})
    property int selCount: 0
    property string selSizeText: ""
    // seçili klasörün önizleme sütunu: seçim hızlı değişirken boşuna yüklenmesin diye kısa bir gecikmeyle
    property string previewDir: ""

    function chain(p) {
        var out = [], cur = p
        while (cur && cur !== "/" && out.length < maxAncestors) {
            cur = FileOps.parentOf(cur)
            out.unshift(cur)
        }
        return out
    }
    function uriOf(p) { return "file://" + encodeURI(p).replace(/#/g, "%23").replace(/\?/g, "%3F") }

    function refreshSel() {
        selCount = fm.selectionCount
        var row = selCount === 1 ? fm.firstSelectedRow() : -1
        selInfo = row >= 0 ? fm.get(row) : ({})
        selPath = row >= 0 ? selInfo.path : ""
        selSizeText = selCount > 1 ? fm.selectionInfo.sizeText : ""
        var d = row >= 0 && selInfo.isDir ? selInfo.path : ""
        if (d === "") previewDir = ""
        else previewTimer.restart()
    }
    Timer { id: previewTimer; interval: 90; onTriggered: cv.previewDir = cv.selInfo && cv.selInfo.isDir ? cv.selInfo.path : "" }
    Connections { target: cv.fm; function onSelectionChanged() { cv.refreshSel() } }
    Connections { target: cv.fm; function onPathChanged() { cv.ancestors = cv.chain(cv.fm.path); cv.refreshSel() } }
    Connections {
        target: cv.fm
        function onDataChanged() { if (cv.selCount === 1) cv.refreshSel() }
        function onStatsChanged() {
            // klasöre Sağ okla girildiyse ilk öğe seçilir (yükleme bitince satırlar gelir)
            if (cv.selectFirst !== "" && cv.fm.path === cv.selectFirst && !cv.fm.loading && cv.fm.count > 0) {
                cv.selectFirst = ""
                cv.fm.select(0, 0)
                cv.currentIndex = 0
            }
        }
    }
    Component.onCompleted: refreshSel()

    // Sağ: bir klasör seçiliyse içine gir, Sol: üst klasöre çık (Finder gibi)
    function stepRight() {
        if (selPath !== "" && selInfo.isDir) {
            selectFirst = selPath
            host.go(selPath)
        } else if (fm.selectionCount === 0 && fm.count > 0) {
            fm.select(0, 0); currentIndex = 0
        }
    }
    function stepLeft() { host.up() }

    // başka sütundaki bir öğeye tıklama: o öğe bulunulan klasör sütununda seçili olacak şekilde oraya git
    function otherClicked(kind, folder, name, path, isDir, mouse, src) {
        host.forceActiveFocus()
        if (mouse.button === Qt.RightButton) {
            var p = src.mapToItem(null, mouse.x, mouse.y)
            host.pendingCtxName = name
            host.pendingCtxPos = Qt.point(p.x, p.y)
            fm.focusName = name
            host.go(folder)
            return
        }
        if (mouse.button === Qt.MiddleButton) { if (isDir) host.openInNewTab(path); return }
        if (isDir && kind === "ancestor") { host.go(path); return }
        fm.focusName = name
        host.go(folder)
    }

    Flickable {
        id: strip
        anchors.fill: parent
        contentWidth: row.width
        contentHeight: height
        flickableDirection: Flickable.HorizontalFlick
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.horizontal: PScrollBar {}

        function toEnd() { contentX = Math.max(0, contentWidth - width) }
        onContentWidthChanged: Qt.callLater(toEnd)
        onWidthChanged: Qt.callLater(toEnd)
        Behavior on contentX { enabled: !strip.dragging && !strip.flicking; NumberAnimation { duration: Theme.dur(180); easing.type: Easing.OutCubic } }

        Row {
            id: row
            height: strip.height

            Repeater {
                model: cv.ancestors
                delegate: Col {
                    required property int index
                    required property string modelData
                    kind: "ancestor"
                    folder: modelData
                    highlight: index + 1 < cv.ancestors.length ? cv.ancestors[index + 1] : cv.fm.path
                }
            }

            Col { id: mainCol; kind: "main" }

            // önizleme: klasör → içeriği, dosya → özet
            Item {
                id: prev
                width: cv.colW + 44
                height: row.height
                Rectangle { anchors.left: parent.left; width: 1; height: parent.height; color: Theme.line }

                Col {
                    anchors.fill: parent
                    visible: cv.previewDir !== ""
                    kind: "preview"
                    folder: cv.previewDir
                    highlight: ""
                }
                Loader {
                    anchors.fill: parent
                    active: cv.previewDir === ""
                    sourceComponent: summary
                }
            }
        }
    }

    Component {
        id: summary
        Item {
            readonly property bool one: cv.selCount === 1 && cv.selInfo && cv.selInfo.path !== undefined
            ColumnLayout {
                visible: parent.one
                anchors.top: parent.top
                anchors.topMargin: 28
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: 18
                spacing: 8
                FileIcon {
                    Layout.alignment: Qt.AlignHCenter
                    Layout.preferredWidth: 128
                    Layout.preferredHeight: 128
                    size: 128
                    iconName: cv.selInfo.icon || ""
                    path: cv.selInfo.path || ""
                    thumbable: !!cv.selInfo.thumbable
                    mtime: cv.selInfo.mtime || 0
                }
                Text {
                    Layout.fillWidth: true
                    Layout.topMargin: 6
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WrapAnywhere
                    maximumLineCount: 3
                    elide: Text.ElideMiddle
                    textFormat: Text.PlainText
                    text: cv.selInfo.label || ""
                    font.pixelSize: Theme.fsLead
                    font.weight: Font.DemiBold
                    color: Theme.text
                }
                Text {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    textFormat: Text.PlainText
                    text: (cv.selInfo.kind || "") + (cv.selInfo.sizeText ? "  ·  " + cv.selInfo.sizeText : "")
                    font.pixelSize: Theme.fsSmall
                    color: Theme.dim
                    wrapMode: Text.Wrap
                }
                Text {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    textFormat: Text.PlainText
                    text: cv.selInfo.modifiedText || ""
                    font.pixelSize: Theme.fsSmall
                    color: Theme.faint
                }
                PButton {
                    Layout.alignment: Qt.AlignHCenter
                    Layout.topMargin: 6
                    visible: !!cv.selInfo.path && !cv.selInfo.isDir
                    text: qsTr("Aç")
                    onClicked: cv.host.activate(cv.fm.firstSelectedRow(), false)
                }
            }
            Text {
                visible: !parent.one
                anchors.centerIn: parent
                width: parent.width - 40
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                font.pixelSize: Theme.fs
                color: Theme.faint
                text: cv.selCount > 1 ? qsTr("%n öğe seçili", "", cv.selCount) + (cv.selSizeText ? "\n" + cv.selSizeText : "")
                                       : qsTr("Ayrıntıları görmek için bir öğe seçin")
            }
        }
    }

    // bir klasör düzeyi
    component Col: Item {
        id: col
        property string kind: "main"        // main | ancestor | preview
        property string folder: ""
        property string highlight: ""
        readonly property bool isMain: kind === "main"
        readonly property var colModel: isMain ? cv.fm : own
        property bool revealed: false
        property alias currentIndex: lv.currentIndex
        property alias contentY: lv.contentY
        readonly property alias originY: lv.originY
        readonly property alias topMargin: lv.topMargin
        readonly property alias bottomMargin: lv.bottomMargin
        readonly property alias contentHeight: lv.contentHeight
        function positionViewAtIndex(row) { lv.positionViewAtIndex(row, ListView.Contain) }

        width: cv.colW
        height: row.height

        FolderModel {
            id: own
            path: col.isMain ? "" : col.folder
            showHidden: cv.host.effectiveShowHidden
            sortKey: cv.host.effectiveSortKey
            sortAscending: cv.host.effectiveSortAscending
            foldersFirst: cv.host.effectiveFoldersFirst
            hiddenLast: cv.host.effectiveHiddenLast
        }
        onFolderChanged: revealed = false
        onHighlightChanged: revealed = false
        function reveal() {
            if (revealed || highlight === "" || isMain) return
            var r = own.indexOfName(FileOps.baseName(highlight))
            if (r >= 0) { revealed = true; lv.positionViewAtIndex(r, ListView.Center) }
        }
        Connections { target: own; function onStatsChanged() { col.reveal() } }
        Connections { target: cv.fm; enabled: col.isMain; function onPathChanged() { lv.positionViewAtBeginning() } }

        Rectangle {
            visible: !col.isMain && col.kind !== "preview"
            anchors.right: parent.right
            width: 1; height: parent.height
            color: Theme.line
        }
        Rectangle {
            visible: col.isMain
            anchors.right: parent.right
            width: 1; height: parent.height
            color: Theme.line
        }

        ListView {
            id: lv
            anchors.fill: parent
            anchors.rightMargin: 1
            model: col.colModel
            interactive: true
            keyNavigationEnabled: false       // oklar FolderView'un klavye gezinmesine kalsın
            activeFocusOnTab: false
            boundsBehavior: Flickable.StopAtBounds
            clip: true
            topMargin: 6
            bottomMargin: 12
            currentIndex: -1
            cacheBuffer: 400
            highlightFollowsCurrentItem: false
            ScrollBar.vertical: PScrollBar {}

            // boş yere basış: seçimi temizle / arka plan menüsü (öğelerin altında kalır)
            MouseArea {
                z: -1
                x: 0
                y: lv.originY
                width: lv.width
                height: Math.max(lv.height, lv.contentHeight + lv.topMargin + lv.bottomMargin)
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onPressed: (mouse) => {
                    cv.host.forceActiveFocus()
                    cv.host.renamingRow = -1
                    if (!col.isMain) return
                    cv.fm.clearSelection()
                    if (mouse.button === Qt.RightButton) {
                        var p = mapToItem(null, mouse.x, mouse.y)
                        cv.host.contextMenu(false, p.x, p.y)
                    }
                }
            }

            delegate: Item {
                id: r
                required property int index
                required property string name
                required property string label
                required property string path
                required property bool isDir
                required property string icon
                required property bool selected
                required property bool hidden
                required property bool link
                required property string git
                required property var tags
                readonly property bool renaming: col.isMain && cv.host.renamingRow === index
                readonly property bool isCurrent: col.isMain && cv.host.keyboardNav && lv.currentIndex === index && cv.host.activeFocus
                readonly property bool inChain: !col.isMain && col.highlight !== "" && col.highlight === path

                width: lv.width
                height: 30

                // gidilen yol soluk hap, seçili öğe kabarık cam hap (üst kenar ışığı + hafif gölge)
                Rectangle {
                    objectName: "colRowBg"
                    anchors.fill: parent
                    anchors.leftMargin: 5
                    anchors.rightMargin: 5
                    anchors.topMargin: 1
                    anchors.bottomMargin: 1
                    radius: height / 2
                    color: drop.containsDrag ? Theme.tint(Theme.accent, 0.35)
                         : r.selected && col.isMain ? Theme.rowSel
                         : r.inChain ? Theme.tint(Theme.rowSel, Theme.rowSel.a * 0.55)
                         : hit.containsMouse ? Theme.hover : "transparent"
                    border.width: r.isCurrent || drop.containsDrag ? 2 : 0
                    border.color: drop.containsDrag ? Theme.accent : Theme.ring
                    Rectangle {
                        visible: r.selected && col.isMain
                        anchors.fill: parent
                        anchors.margins: 1
                        radius: height / 2
                        color: "transparent"
                        border.width: 1
                        border.color: Qt.rgba(Theme.glassHi.r, Theme.glassHi.g, Theme.glassHi.b, Theme.glassHi.a * 0.6)
                    }
                    layer.enabled: r.selected && col.isMain
                    layer.effect: MultiEffect {
                        shadowEnabled: true
                        shadowColor: Theme.glassDrop
                        shadowVerticalOffset: 1
                        shadowBlur: 0.3
                    }
                }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 14
                    anchors.rightMargin: 12
                    spacing: 8
                    FileIcon {
                        Layout.preferredWidth: 20
                        Layout.preferredHeight: 20
                        size: 20
                        iconName: r.icon
                        path: r.path
                        opacity: r.hidden || r.git === "ignored" ? 0.5 : 1
                    }
                    Item {
                        Layout.fillWidth: true
                        implicitHeight: 28
                        Text {
                            visible: !r.renaming
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width
                            textFormat: Text.PlainText
                            text: r.label
                            elide: Text.ElideMiddle
                            font.pixelSize: Theme.fs
                            color: r.hidden || r.git === "ignored" ? Theme.dim : Theme.text
                        }
                        Loader {
                            active: r.renaming
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width
                            sourceComponent: RenameField {
                                initial: r.name
                                isDir: r.isDir
                                onCommit: (text) => cv.host.commitRename(r.index, text)
                                onCancel: { cv.host.renamingRow = -1; cv.host.forceActiveFocus() }
                            }
                        }
                    }
                    TagDots { tags: r.tags; Layout.alignment: Qt.AlignVCenter }
                    Text {
                        visible: r.isDir
                        textFormat: Text.PlainText
                        text: "›"
                        font.pixelSize: Theme.fsLead
                        color: Theme.faint
                    }
                }

                MouseArea {
                    id: hit
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                    drag.target: ghost
                    drag.threshold: 8
                    property bool dragged: false
                    onPressed: (mouse) => {
                        dragged = false
                        if (col.isMain) {
                            cv.host.pressItem(r.index, mouse, hit)
                            ghost.Drag.mimeData = { "text/uri-list": cv.host.dragUris() }
                        } else {
                            ghost.Drag.mimeData = { "text/uri-list": cv.uriOf(r.path) }
                        }
                        ghost.Drag.imageSource = Theme.icon(r.icon)
                    }
                    onReleased: (mouse) => { if (col.isMain) cv.host.releaseItem(r.index, mouse, dragged) }
                    onClicked: (mouse) => {
                        if (dragged) return
                        if (col.isMain) { if (mouse.button === Qt.MiddleButton) cv.host.activate(r.index, true) }
                        else cv.otherClicked(col.kind, col.folder, r.name, r.path, r.isDir, mouse, hit)
                    }
                    onDoubleClicked: (mouse) => {
                        if (mouse.button !== Qt.LeftButton) return
                        if (col.isMain) cv.host.activate(r.index, false)
                        else if (!r.isDir) FileOps.openFile(r.path)
                    }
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
                    id: drop
                    anchors.fill: parent
                    enabled: r.isDir && !(col.isMain && r.selected)
                    keys: ["text/uri-list"]
                    onDropped: (d) => {
                        FileOps.drop(d.urls, r.path, d.proposedAction)
                        d.accept(Qt.CopyAction)
                    }
                }
            }

            // sütun boşsa ya da okunamıyorsa kısa not
            Text {
                visible: !col.isMain && col.folder !== "" && !col.colModel.loading && col.colModel.count === 0
                anchors.horizontalCenter: parent.horizontalCenter
                y: 30
                width: parent.width - 30
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                font.pixelSize: Theme.fsSmall
                color: Theme.faint
                text: col.colModel.error ? col.colModel.error : qsTr("Bu klasör boş")
            }
        }
    }
}
