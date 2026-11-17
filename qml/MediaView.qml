import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Medya görünümü: yalnızca resim ve video, büyük küçük resimlerle ay ay gruplu. Modelin kendisi (FolderModel,
// mediaMode) süzme, tarih sıralaması ve başlıkları yapar; burada yalnızca satırlara sarılmış ızgara çizilir.
// Dosya dışı öğeler gizlidir, kaç tane olduğu üstte yazar. Küçük resimler freedesktop önbelleğinden gelir.
Item {
    id: mv
    required property var host
    readonly property var fm: host.model

    readonly property int gap: 6
    readonly property int margin: 16
    readonly property int cellSize: Math.max(72, host.effectiveIconSize * 2 + 24)
    readonly property int cols: Math.max(1, Math.floor((width - 2 * margin + gap) / (cellSize + gap)))
    readonly property int rowH: cellSize + gap
    property var layout: []
    property int rev: 0                 // veri değişince hücrelerin yeniden okunması için
    property var selSet: ({})

    // FolderView'un activeView sözleşmesi
    property int currentIndex: -1
    property alias contentY: lv.contentY
    readonly property real originY: lv.originY
    readonly property real topMargin: lv.topMargin
    readonly property real bottomMargin: lv.bottomMargin
    readonly property real contentHeight: lv.contentHeight
    readonly property real contentX: 0
    readonly property real cellHeight: rowH
    function positionViewAtIndex(row, mode) {
        for (var i = 0; i < layout.length; i++) {
            var l = layout[i]
            if (l.head === undefined && row >= l.start && row < l.start + l.n) {
                lv.positionViewAtIndex(i, ListView.Contain)
                return
            }
        }
    }

    function relayout() { layout = fm.mediaLayout(cols); rev++ }
    function refreshSel() {
        var s = {}, p = fm.selectedPaths()
        for (var i = 0; i < p.length; i++) s[p[i]] = true
        selSet = s
    }
    onColsChanged: Qt.callLater(relayout)
    Component.onCompleted: { relayout(); refreshSel() }
    Connections {
        target: mv.fm
        function onModelReset() { Qt.callLater(mv.relayout) }
        function onRowsInserted() { Qt.callLater(mv.relayout) }
        function onRowsRemoved() { Qt.callLater(mv.relayout) }
        function onDataChanged() { mv.rev++ }
        function onSelectionChanged() { mv.refreshSel() }
        function onPathChanged() { lv.positionViewAtBeginning() }
    }

    WheelHandler {
        acceptedModifiers: Qt.ControlModifier
        onWheel: (e) => mv.host.zoomRequested(e.angleDelta.y > 0 ? 1 : -1)
    }

    ListView {
        id: lv
        anchors.fill: parent
        interactive: false
        model: mv.layout
        cacheBuffer: 800
        topMargin: 4
        bottomMargin: 20
        currentIndex: -1
        highlightFollowsCurrentItem: false
        ScrollBar.vertical: PScrollBar {}

        header: Item {
            width: lv.width
            height: mv.fm.mediaHidden > 0 ? 34 : 0
            visible: height > 0
            Text {
                x: mv.margin + 2
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                text: qsTr("%n öğe gizli (yalnızca resim ve videolar gösteriliyor)", "", mv.fm.mediaHidden)
                font.pixelSize: Theme.fsSmall
                color: Theme.faint
            }
        }

        delegate: Loader {
            id: ld
            required property var modelData
            width: lv.width
            sourceComponent: modelData.head !== undefined ? headComp : rowComp
            height: modelData.head !== undefined ? 46 : mv.rowH
            property var d: modelData
        }
    }

    Component {
        id: headComp
        Row {
            readonly property var d: parent ? parent.d : ({})
            x: mv.margin + 2
            y: 16
            spacing: 10
            Text {
                textFormat: Text.PlainText
                text: parent.d.head || ""
                font.pixelSize: Theme.fsLead
                font.weight: Font.DemiBold
                color: Theme.text
            }
            Text {
                y: 3
                textFormat: Text.PlainText
                text: parent.d.count || ""
                font.pixelSize: Theme.fsSmall
                color: Theme.faint
            }
        }
    }

    Component {
        id: rowComp
        Row {
            id: rw
            readonly property var d: parent ? parent.d : ({})
            x: mv.margin
            spacing: mv.gap
            Repeater {
                model: rw.d.n || 0
                delegate: Cell { required property int index; idx: rw.d.start + index }
            }
        }
    }

    component Cell: Item {
        id: cell
        property int idx
        readonly property var e: { mv.rev; return mv.fm.get(idx) }
        readonly property bool selected: !!e.path && mv.selSet[e.path] === true
        readonly property bool isVideo: !!e.mime && e.mime.indexOf("video/") === 0
        readonly property bool renaming: mv.host.renamingRow === idx
        readonly property bool isCurrent: mv.host.keyboardNav && mv.currentIndex === idx && mv.host.activeFocus
        width: mv.cellSize
        height: mv.cellSize

        // zemin yalnız boş küçük resim için; seçim kare/bant değil: küçük resim kalkar, çevresinde tema halkası
        Rectangle {
            anchors.fill: parent
            radius: Theme.rControl - 2
            color: hit.containsMouse && !cell.selected ? Theme.hover : Theme.field
            border.width: 0
        }
        FileIcon {
            id: mediaIcon
            anchors.horizontalCenter: parent.horizontalCenter
            y: 6 - (cell.selected ? 4 : hit.containsMouse ? 3 : 0)
            Behavior on y { NumberAnimation { duration: Theme.dur(380); easing.type: Easing.OutBack } }
            size: mv.cellSize - 12
            plain: true
            iconName: cell.e.icon || ""
            path: cell.e.path || ""
            thumbable: !!cell.e.thumbable
            mtime: cell.e.mtime || 0
        }
        Rectangle {
            objectName: "mediaRing"
            visible: cell.selected || cell.isCurrent
            x: mediaIcon.x - 1.5
            y: mediaIcon.y - 1.5
            width: mediaIcon.width + 3
            height: mediaIcon.height + 3
            radius: Theme.rControl - 2
            color: "transparent"
            border.width: 2.5
            border.color: Theme.ring
            opacity: cell.selected ? 1 : 0.55
        }
        // köşede onay işareti
        Rectangle {
            objectName: "mediaCheck"
            visible: cell.selected
            x: mediaIcon.x + mediaIcon.width - width - 6
            y: mediaIcon.y + 6
            width: 20; height: 20; radius: 10
            color: Theme.ring
            Text { anchors.centerIn: parent; text: "✓"; font.pixelSize: 12; font.weight: Font.Bold; color: Theme.ringText }
        }
        // video imi
        Rectangle {
            visible: cell.isVideo
            anchors.left: parent.left
            anchors.bottom: parent.bottom
            anchors.margins: 8
            width: 26; height: 20; radius: 6
            color: Qt.rgba(0, 0, 0, 0.6)
            Text { anchors.centerIn: parent; text: "▶"; font.pixelSize: 10; color: "white" }
        }
        // ad: fare üstündeyken, seçiliyken ya da adlandırılırken altta görünür
        Rectangle {
            visible: !cell.renaming && (hit.containsMouse || cell.selected)
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 24
            radius: Theme.rControl - 2
            color: Qt.rgba(0, 0, 0, 0.55)
            Text {
                anchors.fill: parent
                anchors.leftMargin: 8
                anchors.rightMargin: 8
                verticalAlignment: Text.AlignVCenter
                textFormat: Text.PlainText
                text: cell.e.label || ""
                elide: Text.ElideMiddle
                font.pixelSize: Theme.fsSmall
                color: "white"
            }
        }
        Loader {
            active: cell.renaming
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 6
            width: parent.width - 12
            sourceComponent: RenameField {
                initial: cell.e.name
                isDir: false
                onCommit: (text) => mv.host.commitRename(cell.idx, text)
                onCancel: { mv.host.renamingRow = -1; mv.host.forceActiveFocus() }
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
                mv.currentIndex = cell.idx
                mv.host.pressItem(cell.idx, mouse, hit)
                ghost.Drag.mimeData = { "text/uri-list": mv.host.dragUris() }
                ghost.Drag.imageSource = Theme.icon(cell.e.icon || "")
            }
            onReleased: (mouse) => mv.host.releaseItem(cell.idx, mouse, dragged)
            onDoubleClicked: (mouse) => { if (mouse.button === Qt.LeftButton) mv.host.activate(cell.idx, false) }
            onClicked: (mouse) => { if (mouse.button === Qt.MiddleButton) mv.host.activate(cell.idx, true) }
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
    }
}
