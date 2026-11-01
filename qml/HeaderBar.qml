import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Pusula

// Üst çubuk: gezinme düğmeleri, ekmek kırıntısı + büyük klasör adı, arama, görünüm denetimleri.
Rectangle {
    id: hb
    property var view
    property string viewMode
    property bool previewVisible
    property bool splitActive
    signal toggleSplit()
    property alias searchField: search
    signal viewModeRequested(string mode)
    signal togglePreview()
    signal sortMenuRequested(Item anchor)
    signal mainMenuRequested(Item anchor)

    readonly property var fm: view ? view.model : null
    readonly property string path: fm ? fm.path : ""

    implicitHeight: 70
    color: Theme.canvas

    function editPath() {
        pathEdit.text = path === FileOps.homePath() ? "~" : path
        editing = true
        pathEdit.forceActiveFocus()
        pathEdit.selectAll()
    }
    function focusSearch(initial) {
        search.forceActiveFocus()
        if (initial !== undefined) { search.text = search.text + initial; search.cursorPosition = search.text.length }
        else search.selectAll()
    }
    property bool editing: false

    onFmChanged: { search.text = fm ? (fm.searching ? fm.searchQuery : fm.filterText) : ""; editing = false }
    Connections {
        target: hb.fm
        function onPathChanged() { hb.editing = false }
        function onFilterChanged() {
            if (!hb.fm.searching && search.text !== hb.fm.filterText) search.text = hb.fm.filterText
        }
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 12
        anchors.rightMargin: 12
        spacing: 2

        IconButton { iconName: "go-previous"; tip: "Geri"; keys: "Alt+Sol"; enabled: hb.view && hb.view.canBack; onClicked: hb.view.back() }
        IconButton { iconName: "go-next"; tip: "İleri"; keys: "Alt+Sağ"; enabled: hb.view && hb.view.canForward; onClicked: hb.view.forward() }
        IconButton { iconName: "go-up"; tip: "Üst klasör"; keys: "Alt+Yukarı"; enabled: hb.view && hb.view.canUp; onClicked: hb.view.up() }

        // ---- konum ----
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.leftMargin: 10
            Layout.rightMargin: 12

            Column {
                id: crumbsCol
                visible: !hb.editing
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                spacing: 1

                Flickable {
                    id: crumbFlick
                    width: parent.width
                    height: 18
                    contentWidth: crumbRow.width
                    interactive: contentWidth > width
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    onContentWidthChanged: contentX = Math.max(0, contentWidth - width)
                    Rectangle {
                        z: 2
                        x: crumbFlick.contentX
                        width: 28; height: parent.height
                        visible: crumbFlick.contentX > 0
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: Theme.canvas }
                            GradientStop { position: 1; color: Theme.tint(Theme.canvas, 0) }
                        }
                    }
                    Row {
                        id: crumbRow
                        spacing: 0
                        Repeater {
                            model: hb.fm && !hb.fm.searching ? FileOps.crumbs(hb.path).slice(0, -1) : []
                            delegate: Row {
                                required property var modelData
                                Text {
                                    textFormat: Text.PlainText
                                    id: crumbText
                                    text: modelData.name
                                    font.pixelSize: Theme.fsSmall
                                    color: crumbMa.containsMouse ? Theme.text : Theme.dim
                                    MouseArea {
                                        id: crumbMa
                                        anchors.fill: parent
                                        anchors.margins: -3
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        acceptedButtons: Qt.LeftButton | Qt.MiddleButton
                                        onClicked: (m) => m.button === Qt.MiddleButton ? win.openTab(modelData.path) : hb.view.go(modelData.path)
                                    }
                                    DropArea {
                                        anchors.fill: parent
                                        keys: ["text/uri-list"]
                                        onDropped: (d) => { FileOps.drop(d.urls, modelData.path, d.proposedAction); d.accept(Qt.CopyAction) }
                                    }
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    text: "  ›  "
                                    font.pixelSize: Theme.fsSmall
                                    color: sepMa.containsMouse ? Theme.accent : Theme.faint
                                    MouseArea {
                                        id: sepMa
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            siblingMenu.basePath = modelData.path
                                            siblingMenu.items = FileOps.subdirs(modelData.path, false)
                                            siblingMenu.popup()
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                Item {
                    width: parent.width
                    height: titleText.implicitHeight
                    Text {
                        textFormat: Text.PlainText
                        id: titleText
                        width: Math.min(implicitWidth, parent.width)
                        text: !hb.fm || !hb.fm.searching ? (hb.view ? hb.view.title : "")
                            : hb.fm.searchKind === "tag" ? "Etiket: " + hb.fm.searchQuery
                            : hb.fm.searchKind === "content" ? "İçinde “" + hb.fm.searchQuery + "” geçenler"
                            : "“" + hb.fm.searchQuery + "” araması"
                        elide: Text.ElideMiddle
                        font.pixelSize: Theme.fsTitle
                        font.weight: Font.DemiBold
                        font.letterSpacing: -0.3
                        color: Theme.text
                    }
                    Rectangle {
                        id: branchChip
                        visible: hb.fm && hb.fm.gitBranch !== "" && !hb.fm.searching
                        anchors.left: titleText.right
                        anchors.leftMargin: 10
                        anchors.verticalCenter: titleText.verticalCenter
                        width: branchRow.implicitWidth + 16
                        height: 22
                        radius: 11
                        color: Theme.field
                        Row {
                            id: branchRow
                            anchors.centerIn: parent
                            spacing: 5
                            Image { width: 12; height: 12; sourceSize: Qt.size(24, 24); source: "image://icon/vcs-branch|git"; anchors.verticalCenter: parent.verticalCenter }
                            Text { textFormat: Text.PlainText; text: hb.fm ? hb.fm.gitBranch : ""; font.pixelSize: Theme.fsSmall; color: Theme.dim; anchors.verticalCenter: parent.verticalCenter }
                        }
                    }
                    Segmented {
                        visible: hb.fm && hb.fm.searching && hb.fm.searchKind !== "tag"
                        anchors.left: searchInfo.right
                        anchors.leftMargin: 12
                        anchors.verticalCenter: titleText.verticalCenter
                        implicitHeight: 24
                        options: [{ value: "name", label: "Adlarda" }, { value: "content", label: "İçeriklerde" }]
                        value: hb.fm ? hb.fm.searchKind : "name"
                        onPicked: (v) => v === "content" ? hb.fm.searchContent(hb.fm.searchQuery) : hb.fm.searchRecursive(hb.fm.searchQuery)
                    }
                    Text {
                        textFormat: Text.PlainText
                        id: searchInfo
                        anchors.left: titleText.right
                        anchors.leftMargin: 10
                        anchors.baseline: titleText.baseline
                        visible: hb.fm && hb.fm.searching
                        text: hb.fm ? (hb.fm.searchBusy ? "aranıyor…" : hb.fm.count + " sonuç" + (hb.fm.searchTruncated ? " (ilk 3000)" : "")) : ""
                        font.pixelSize: Theme.fsSmall
                        color: Theme.dim
                    }
                    MouseArea {
                        anchors.fill: titleText
                        cursorShape: Qt.IBeamCursor
                        enabled: hb.fm && !hb.fm.searching
                        onClicked: hb.editPath()
                    }
                }
            }

            // boş alana tıklayınca yol düzenlenebilir
            MouseArea {
                anchors.fill: parent
                z: -1
                visible: !hb.editing
                onClicked: hb.editPath()
            }

            PTextField {
                id: pathEdit
                visible: hb.editing
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                iconName: "folder"
                placeholderText: "Bir yol yazın, Tab ile tamamlayın"
                Keys.onReturnPressed: { hb.view.go(text); hb.editing = false }
                Keys.onEnterPressed: { hb.view.go(text); hb.editing = false }
                Keys.onEscapePressed: { hb.editing = false; hb.view.forceActiveFocus() }
                Keys.onTabPressed: (e) => { text = FileOps.complete(text); cursorPosition = text.length; e.accepted = true }
                onActiveFocusChanged: if (!activeFocus) hb.editing = false
            }
        }

        // ---- arama ----
        PTextField {
            id: search
            Layout.preferredWidth: activeFocus || text ? 280 : 210
            Behavior on Layout.preferredWidth { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }
            iconName: "edit-find|system-search"
            placeholderText: "Bu klasörde süz"
            onTextChanged: if (hb.fm && !hb.fm.searching) hb.fm.filterText = text
            Keys.onReturnPressed: (e) => { if (text.trim()) (e.modifiers & Qt.ShiftModifier) ? hb.fm.searchContent(text) : hb.fm.searchRecursive(text) }
            Keys.onEnterPressed: (e) => { if (text.trim()) (e.modifiers & Qt.ShiftModifier) ? hb.fm.searchContent(text) : hb.fm.searchRecursive(text) }
            Keys.onEscapePressed: {
                if (hb.fm.searching) hb.fm.cancelSearch()
                text = ""
                hb.view.forceActiveFocus()
            }
            Keys.onDownPressed: hb.view.forceActiveFocus()
            Text {
                textFormat: Text.PlainText
                anchors.right: parent.right
                anchors.rightMargin: 10
                anchors.verticalCenter: parent.verticalCenter
                visible: search.activeFocus && search.text.trim() !== "" && !(hb.fm && hb.fm.searching)
                text: "Enter: alt klasörler, Shift+Enter: içerik"
                font.pixelSize: 11
                color: Theme.faint
            }
        }

        Item { width: 8 }

        // ---- görünüm ----
        Rectangle {
            implicitWidth: seg.implicitWidth + 4
            implicitHeight: 32
            radius: Theme.rControl
            color: Theme.field
            Row {
                id: seg
                anchors.centerIn: parent
                spacing: 2
                Repeater {
                    model: [{ mode: "grid", icon: "view-list-icons", tip: "Izgara", keys: "Ctrl+1" },
                            { mode: "list", icon: "view-list-details", tip: "Liste", keys: "Ctrl+2" }]
                    delegate: IconButton {
                        required property var modelData
                        implicitWidth: 34
                        implicitHeight: 28
                        iconName: modelData.icon
                        tip: modelData.tip
                        keys: modelData.keys
                        active: hb.viewMode === modelData.mode
                        onClicked: hb.viewModeRequested(modelData.mode)
                    }
                }
            }
        }
        IconButton { iconName: "view-sort|view-sort-ascending"; tip: "Sıralama"; onClicked: hb.sortMenuRequested(this) }
        IconButton { iconName: "view-split-left-right"; tip: "Bölünmüş görünüm"; keys: "F3"; active: hb.splitActive; onClicked: hb.toggleSplit() }
        IconButton { iconName: "documentinfo|dialog-information"; tip: "Ayrıntı paneli"; keys: "F11"; active: hb.previewVisible; onClicked: hb.togglePreview() }
        IconButton { iconName: "application-menu|open-menu-symbolic"; tip: "Menü"; onClicked: hb.mainMenuRequested(this) }
    }

    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }

    PMenu {
        id: siblingMenu
        property string basePath
        property var items: []
        Instantiator {
            model: siblingMenu.items
            delegate: PMenuItem {
                required property var modelData
                text: modelData.name
                icon.name: "folder"
                onTriggered: hb.view.go(modelData.path)
            }
            onObjectAdded: (i, o) => siblingMenu.insertItem(i, o)
            onObjectRemoved: (i, o) => siblingMenu.removeItem(o)
        }
    }
}
