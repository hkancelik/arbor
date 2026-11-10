import QtQuick
import QtQuick.Layouts
import QtQuick.Effects
import Arbor

// Klasör görünümünün liste satırı: simge, ad, tarih/tür/boyut sütunları, grup başlığı, sürükle-bırak ve yerinde
// adlandırma. FolderView.qml'deki ListView'un temsilcisidir; model rolleri required property olarak gelir.
Item {
    id: row
    // FolderView: seçim, sürükleme, adlandırma ve etkinleştirme oradadır; view: bu öğeyi çizen görünüm
    required property Item host
    required property ListView view
    // ekran okuyucu: her dosya bir liste öğesidir; adı gösterilen ad, seçimi izlenir, "bas" eylemi açar
    Accessible.role: Accessible.ListItem
    Accessible.name: row.label
    Accessible.selectable: true
    Accessible.selected: row.selected
    Accessible.onPressAction: row.host.activate(row.index, false)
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
    readonly property bool renaming: row.host.renamingRow === index
    readonly property bool isCurrent: row.host.keyboardNav && row.view.currentIndex === index && row.host.activeFocus
    readonly property real gh: groupLabel !== "" ? 34 : 0

    width: row.view.width
    height: row.host.rowHeight + gh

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
                opacity: row.host.dragDeck.active && row.selected ? 0.35 : (row.hidden || row.git === "ignored" ? 0.5 : 1)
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
                    visible: row.view.showRel && !row.renaming && (row.rel !== "" || row.snippet !== "")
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
                        onCommit: (text) => row.host.commitRename(row.index, text)
                        onCancel: { row.host.renamingRow = -1; row.host.forceActiveFocus() }
                    }
                }
            }
        }
        Text {
            textFormat: Text.PlainText
            Layout.preferredWidth: row.view.wDate
            text: row.modifiedText
            font.pixelSize: Theme.fsSmall
            color: Theme.dim
            elide: Text.ElideRight
        }
        Text {
            textFormat: Text.PlainText
            Layout.preferredWidth: row.view.wKind
            visible: row.view.wKind > 0
            text: row.kind
            font.pixelSize: Theme.fsSmall
            color: Theme.dim
            elide: Text.ElideRight
            rightPadding: 10
        }
        Text {
            textFormat: Text.PlainText
            Layout.preferredWidth: row.view.wSize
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
            row.host.pressItem(row.index, mouse, rowHit)
            rowGhost.Drag.mimeData = { "text/uri-list": row.host.dragUris() }
            row.host.deckPrepare(row.icon)
            rowGhost.Drag.imageSource = Qt.binding(function () { return row.host.dragDeck.image.toString() !== "" ? row.host.dragDeck.image : Theme.icon(row.icon) })
        }
        onReleased: (mouse) => row.host.releaseItem(row.index, mouse, dragged)
        onDoubleClicked: (mouse) => { if (mouse.button === Qt.LeftButton) row.host.activate(row.index, false) }
        onClicked: (mouse) => { if (mouse.button === Qt.MiddleButton) row.host.activate(row.index, true) }
        drag.onActiveChanged: if (drag.active) { dragged = true; row.host.deckBegin(rowHit.mapToItem(row.host, rowHit.mouseX, rowHit.mouseY)) }
    }
    Item {
        id: rowGhost
        Drag.onDragFinished: row.host.dragDeck.end(false, null)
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
            row.host.performDrop(drop.urls, row.path, drop.proposedAction)
            drop.accept(Qt.CopyAction)
            row.host.dragDeck.end(false, null)
        }
    }
}
