import QtQuick
import QtQuick.Shapes
import Arbor

// Klasör görünümünün ızgara hücresi: simge (canlı klasör), ad hapı, rozetler, sürükle-bırak ve yerinde adlandırma.
// FolderView.qml'deki GridView'un temsilcisidir; model rolleri required property olarak gelir.
Item {
    id: cell
    // FolderView: seçim, sürükleme, adlandırma ve etkinleştirme oradadır; view: bu öğeyi çizen görünüm
    required property Item host
    required property GridView view
    // ekran okuyucu: her dosya bir liste öğesidir; adı gösterilen ad, seçimi izlenir, "bas" eylemi açar
    Accessible.role: Accessible.ListItem
    Accessible.name: cell.label
    Accessible.selectable: true
    Accessible.selected: cell.selected
    Accessible.onPressAction: cell.host.activate(cell.index, false)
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
        var inApp = cell.host.dragDeck.active
        cell.host.performDrop(urls, cell.path, action)
        // uygulama içinden: deste ağza kayar, kapak sonda kapanır; dışarıdan: hemen kapanır
        if (inApp) cell.host.dragDeck.end(true, fi)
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
    readonly property bool renaming: cell.host.renamingRow === index
    readonly property bool isCurrent: cell.host.keyboardNav && cell.view.currentIndex === index && cell.host.activeFocus

    width: cell.view.cellWidth
    height: cell.view.cellHeight

    // kart yalnız vuruş/bırakma alanıdır: dolgu ve kenar yok (seçim kalkma, ışık havuzu ve ad hapıyla gösterilir)
    Rectangle {
        id: card
        objectName: "gridCard"
        anchors.horizontalCenter: parent.horizontalCenter
        y: 3
        width: Math.min(cell.width - 6, Math.max(cell.host.effectiveIconSize + 22, label.contentWidth + 16))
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
        y: 9 + cell.host.effectiveIconSize - 6 - height / 2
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
        opacity: cell.host.dragDeck.active && cell.selected ? 0.35 : (cell.hidden || cell.git === "ignored" ? 0.5 : 1)
        live: cell.isDir && (hit.containsMouse || dropHere.containsDrag || dropOpen || (cell.selected && cell.host.liveRow === cell.index) || cell.host.leaveRow === cell.index)
        lift: cell.isDir && (hit.containsMouse || cell.selected || dropHere.containsDrag) ? 1 : 0
        size: cell.host.effectiveIconSize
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
            cell.host.pressItem(cell.index, mouse, hit)
            ghost.Drag.mimeData = { "text/uri-list": cell.host.dragUris() }
            cell.host.deckPrepare(cell.icon)
            ghost.Drag.imageSource = Qt.binding(function () { return cell.host.dragDeck.image.toString() !== "" ? cell.host.dragDeck.image : Theme.icon(cell.icon) })
        }
        onReleased: (mouse) => cell.host.releaseItem(cell.index, mouse, dragged)
        onDoubleClicked: (mouse) => { if (mouse.button === Qt.LeftButton) cell.host.activate(cell.index, false) }
        onClicked: (mouse) => { if (mouse.button === Qt.MiddleButton) cell.host.activate(cell.index, true) }
        drag.onActiveChanged: if (drag.active) { dragged = true; cell.host.deckBegin(hit.mapToItem(cell.host, hit.mouseX, hit.mouseY)) }
        onCanceled: cell.host.dragDeck.end(false, null)
    }
    Item {
        id: ghost
        Drag.onDragFinished: cell.host.dragDeck.end(false, null)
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
        onPositionChanged: (drag) => { if (cell.host.dragDeck.active) { var p = dropHere.mapToItem(cell.host, drag.x, drag.y); cell.host.dragDeck.move(p.x, p.y) } }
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
            onCommit: (text) => cell.host.commitRename(cell.index, text)
            onCancel: { cell.host.renamingRow = -1; cell.host.forceActiveFocus() }
        }
    }
}
