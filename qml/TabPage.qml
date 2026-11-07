import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Bir sekme: bir ya da (bölünmüş görünümde) iki klasör bölmesi. Etkin bölme son odaklanılandır.
Item {
    id: page
    required property string startPath
    required property string startSelect
    property bool split: false
    property int active: 0
    property string rightStart

    property string viewMode
    property int iconSize
    property bool showHidden
    property string sortKey
    property bool sortAscending

    readonly property var view: split && active === 1 && rightLoader.item ? rightLoader.item : left
    readonly property var other: split ? (view === left ? rightLoader.item : left) : null
    readonly property string title: split && rightLoader.item ? left.title + "  |  " + rightLoader.item.title : left.title

    signal openInNewTab(string path)
    signal contextMenu(bool onItem, real x, real y)
    signal typed(string text)
    signal message(string text)
    signal sortClicked(string key)
    signal zoomRequested(int step)
    signal pickFile(string path)
    signal pickSelection()

    function toggleSplit() {
        if (split) {
            // kapatılırken etkin bölme solda kalsın
            if (active === 1 && rightLoader.item) left.go(rightLoader.item.path)
            split = false
            active = 0
            left.forceActiveFocus()
        } else {
            rightStart = left.path
            split = true
            active = 1
        }
    }
    function forceActiveFocus() { view.forceActiveFocus() }
    // Bölünmüş görünümde kip yalnızca etkin bölmeyi değiştirir; tek bölmede ikisini de genel kipe döndürür.
    function setPaneMode(m) {
        if (split) { view.modeOverride = m; return false }
        left.modeOverride = ""
        if (rightLoader.item) rightLoader.item.modeOverride = ""
        return true
    }

    component Pane: FolderView {
        id: pane
        property int paneIndex
        readonly property string wantedMode: modeOverride !== "" ? modeOverride : page.viewMode
        // arama sonuçları (alt klasörlerden gelir) sütun ve medya görünümünde anlamsız: listede gösterilir
        viewMode: model.searching && (model.searchKind === "content" || wantedMode === "columns" || wantedMode === "media") ? "list" : wantedMode
        iconSize: page.iconSize
        showHidden: page.showHidden
        sortKey: page.sortKey
        sortAscending: page.sortAscending
        onActiveFocusChanged: if (activeFocus) page.active = paneIndex
        onOpenInNewTab: (p) => page.openInNewTab(p)
        onContextMenu: (onItem, x, y) => page.contextMenu(onItem, x, y)
        onTyped: (t) => page.typed(t)
        onMessage: (m) => page.message(m)
        onSortClicked: (k) => page.sortClicked(k)
        onZoomRequested: (s) => page.zoomRequested(s)
        onPickFile: (p) => page.pickFile(p)
        onPickSelection: page.pickSelection()
    }

    component PaneHeader: Rectangle {
        id: ph
        property var pane
        property bool isActive
        Layout.fillWidth: true
        implicitHeight: 32
        visible: page.split
        color: Theme.canvas
        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width
            height: ph.isActive ? 2 : 1
            color: ph.isActive ? Theme.accent : Theme.line
        }
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 14
            anchors.rightMargin: 10
            spacing: 8
            Image {
                Layout.preferredWidth: 16; Layout.preferredHeight: 16
                sourceSize: Qt.size(32, 32)
                source: Theme.icon("arbor-folder::|folder")
                opacity: ph.isActive ? 1 : 0.6
            }
            Text {
                textFormat: Text.PlainText
                text: ph.pane ? ph.pane.title : ""
                font.pixelSize: Theme.fs
                font.weight: ph.isActive ? Font.DemiBold : Font.Normal
                color: ph.isActive ? Theme.text : Theme.dim
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: ph.pane ? String(FileOps.parentOf(ph.pane.path)).replace(FileOps.homePath(), "~") : ""
                elide: Text.ElideLeft
                font.pixelSize: Theme.fsSmall
                color: Theme.faint
            }
        }
        MouseArea { anchors.fill: parent; onClicked: ph.pane.forceActiveFocus() }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredWidth: 1
            spacing: 0
            PaneHeader { pane: left; isActive: page.active === 0 }
            Pane {
                id: left
                paneIndex: 0
                initialPath: page.startPath
                initialSelect: page.startSelect
                focus: true
                Layout.fillWidth: true
                Layout.fillHeight: true
                opacity: page.split && page.active !== 0 ? 0.82 : 1
            }
        }

        Rectangle { visible: page.split; Layout.fillHeight: true; implicitWidth: 1; color: Theme.line }

        ColumnLayout {
            visible: page.split
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredWidth: 1
            spacing: 0
            PaneHeader { pane: rightLoader.item; isActive: page.active === 1 }
            Loader {
                id: rightLoader
                active: page.split
                Layout.fillWidth: true
                Layout.fillHeight: true
                sourceComponent: Pane {
                    paneIndex: 1
                    initialPath: page.rightStart
                    opacity: page.active !== 1 ? 0.82 : 1
                }
                onLoaded: item.forceActiveFocus()
            }
        }
    }
}
