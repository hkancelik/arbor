import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Üst çubuk: gezinme düğmeleri, büyük klasör adı + altında ekmek kırıntısı, arama, görünüm denetimleri.
// Çizgisiz ve saydam: zemin ışıltısı arkadan görünür. Düğmeler dört cam kapsülde toplanır.
Item {
    id: hb
    property var view
    // kapsüllerin bulanıklaştırdığı katman: arkalarındaki zemin (atası olmamalı, bkz. GlassPanel)
    property Item backdrop: null
    property string viewMode
    property bool previewVisible
    property bool splitActive
    signal toggleSplit()
    property alias searchField: search
    signal viewModeRequested(string mode)
    signal togglePreview()
    signal sortMenuRequested(Item anchor)
    signal mainMenuRequested(Item anchor)
    signal saveSearch()

    readonly property var fm: view ? view.model : null
    readonly property string path: fm ? fm.path : ""

    implicitHeight: 64

    function editPath() {
        pathEdit.text = path === FileOps.homePath() ? "~" : path
        editing = true
        pathEdit.forceActiveFocus()
        pathEdit.selectAll()
    }
    // Enter / Shift+Enter: süzgeç söz dizimi bozuksa aramayı başlatma, uyarıyı göster
    function runSearch(text, content) {
        if (!text.trim()) return
        if (Searches.problem(text) !== "") { searchAssist.attempted = true; return }
        content ? hb.fm.searchContent(text) : hb.fm.searchRecursive(text)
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
        function onSearchChanged() {
            if (hb.fm.searching && search.text !== hb.fm.searchQuery) search.text = hb.fm.searchQuery
        }
        function onFilterChanged() {
            if (!hb.fm.searching && search.text !== hb.fm.filterText) search.text = hb.fm.filterText
        }
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        anchors.topMargin: 8
        spacing: 10

        // ---- gezinme ----
        Capsule {
            objectName: "capNav"
            CapButton { iconName: "go-previous"; tip: qsTr("Geri"); keys: "Alt+Sol"; enabled: hb.view && hb.view.canBack; onClicked: hb.view.back() }
            CapButton { iconName: "go-next"; tip: qsTr("İleri"); keys: "Alt+Sağ"; enabled: hb.view && hb.view.canForward; onClicked: hb.view.forward() }
            CapButton { iconName: "go-up"; tip: qsTr("Üst klasör"); keys: "Alt+Yukarı"; enabled: hb.view && hb.view.canUp; onClicked: hb.view.up() }
        }

        // ---- konum ----
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.leftMargin: 4
            Layout.rightMargin: 2

            Column {
                id: crumbsCol
                visible: !hb.editing
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                spacing: 2

                Item {
                    width: parent.width
                    height: titleText.implicitHeight
                    Text {
                        textFormat: Text.PlainText
                        id: titleText
                        width: Math.min(implicitWidth, parent.width)
                        text: !hb.fm || !hb.fm.searching ? (hb.view ? hb.view.title : "")
                            : hb.fm.searchKind === "tag" ? qsTr("Etiket: %1").arg(hb.fm.searchQuery)
                            : hb.fm.searchKind === "content" ? qsTr("İçinde “%1” geçenler").arg(hb.fm.searchQuery)
                            : qsTr("“%1” araması").arg(hb.fm.searchQuery)
                        elide: Text.ElideMiddle
                        font.pixelSize: 22
                        font.weight: Font.Bold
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
                            Image { width: 12; height: 12; sourceSize: Qt.size(24, 24); source: Theme.icon("vcs-branch|git"); anchors.verticalCenter: parent.verticalCenter }
                            Text { textFormat: Text.PlainText; text: hb.fm ? hb.fm.gitBranch : ""; font.pixelSize: Theme.fsSmall; color: Theme.dim; anchors.verticalCenter: parent.verticalCenter }
                        }
                    }
                    Segmented {
                        accessibleName: qsTr("Arama kapsamı")
                        id: modeSeg
                        visible: hb.fm && hb.fm.searching && hb.fm.searchKind !== "tag"
                        anchors.left: searchInfo.right
                        anchors.leftMargin: 12
                        anchors.verticalCenter: titleText.verticalCenter
                        implicitHeight: 24
                        options: [{ value: "name", label: qsTr("Adlarda") }, { value: "content", label: qsTr("İçeriklerde") }]
                        value: hb.fm ? hb.fm.searchKind : "name"
                        onPicked: (v) => v === "content" ? hb.fm.searchContent(hb.fm.searchQuery) : hb.fm.searchRecursive(hb.fm.searchQuery)
                    }
                    PButton {
                        visible: hb.fm && hb.fm.searching && hb.fm.searchKind !== "tag"
                        anchors.left: modeSeg.right
                        anchors.leftMargin: 8
                        anchors.verticalCenter: titleText.verticalCenter
                        implicitHeight: 24
                        text: qsTr("Aramayı kaydet")
                        onClicked: hb.saveSearch()
                    }
                    Text {
                        textFormat: Text.PlainText
                        id: searchInfo
                        anchors.left: titleText.right
                        anchors.leftMargin: 10
                        anchors.baseline: titleText.baseline
                        visible: hb.fm && hb.fm.searching
                        text: hb.fm ? (hb.fm.searchBusy ? qsTr("aranıyor…") : qsTr("%n sonuç", "", hb.fm.count) + (hb.fm.searchTruncated ? qsTr(" (ilk 3000)") : "")) : ""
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
                Flickable {
                    id: crumbFlick
                    // kökte (ya da aramada) kırıntı yok: boş satır başlığı yukarı itmesin
                    visible: crumbRow.width > 0
                    width: parent.width
                    height: 16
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
                iconName: "arbor-folder::|folder"
                placeholderText: qsTr("Bir yol yazın, Tab ile tamamlayın")
                Keys.onReturnPressed: { hb.view.go(text); hb.editing = false }
                Keys.onEnterPressed: { hb.view.go(text); hb.editing = false }
                Keys.onEscapePressed: { hb.editing = false; hb.view.forceActiveFocus() }
                Keys.onTabPressed: (e) => { text = FileOps.complete(text); cursorPosition = text.length; e.accepted = true }
                onActiveFocusChanged: if (!activeFocus) hb.editing = false
            }
        }

        // ---- arama ----
        Capsule {
            objectName: "capSearch"
            PTextField {
                id: search
                flat: true
                implicitHeight: 28
                width: activeFocus || text ? 280 : 200
                Behavior on width { NumberAnimation { duration: Theme.dur(Theme.normal); easing.type: Easing.OutCubic } }
                iconName: "edit-find|system-search"
                placeholderText: qsTr("Bu klasörde süz")
                onTextChanged: if (hb.fm && !hb.fm.searching) hb.fm.filterText = text
                Keys.onReturnPressed: (e) => hb.runSearch(text, e.modifiers & Qt.ShiftModifier)
                Keys.onEnterPressed: (e) => hb.runSearch(text, e.modifiers & Qt.ShiftModifier)
                Keys.onTabPressed: (e) => { e.accepted = searchAssist.acceptFirst() }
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
                    text: qsTr("Enter: alt klasörler, Shift+Enter: içerik")
                    font.pixelSize: 11
                    color: Theme.faint
                }
            }
            CapButton {
                id: filterBtn
                iconName: "view-filter|search"
                tip: qsTr("Arama süzgeçleri (tür, boyut, tarih)")
                onClicked: filterMenu.popup(filterBtn, 0, filterBtn.height + 4)
            }
        }

        // ---- görünüm kipi: seçili kip kabarık cam ----
        Capsule {
            objectName: "capView"
            Repeater {
                model: [{ mode: "grid", icon: "view-list-icons", tip: qsTr("Izgara"), keys: "Ctrl+1" },
                        { mode: "list", icon: "view-list-details", tip: qsTr("Liste"), keys: "Ctrl+2" },
                        { mode: "columns", icon: "view-file-columns|view-list-tree", tip: qsTr("Sütunlar"), keys: "Ctrl+3" },
                        { mode: "media", icon: "view-preview|image-x-generic", tip: qsTr("Medya"), keys: "Ctrl+4" }]
                delegate: CapButton {
                    required property var modelData
                    iconName: modelData.icon
                    tip: modelData.tip
                    keys: modelData.keys
                    active: hb.viewMode === modelData.mode
                    onClicked: hb.viewModeRequested(modelData.mode)
                }
            }
        }

        // ---- sıralama, bölme, ayrıntı paneli, menü ----
        Capsule {
            objectName: "capTools"
            CapButton { iconName: "view-sort|view-sort-ascending"; tip: qsTr("Sıralama"); onClicked: hb.sortMenuRequested(this) }
            CapButton { iconName: "view-split-left-right"; tip: qsTr("Bölünmüş görünüm"); keys: "F3"; active: hb.splitActive; onClicked: hb.toggleSplit() }
            CapButton { iconName: "documentinfo|dialog-information"; tip: qsTr("Ayrıntı paneli"); keys: "F11"; active: hb.previewVisible; onClicked: hb.togglePreview() }
            CapButton { iconName: "application-menu|open-menu-symbolic"; tip: qsTr("Menü"); onClicked: hb.mainMenuRequested(this) }
        }
    }

    // cam kapsül: içindeki düğmeler yan yana, 3 px iç boşluk; taslaktaki gibi yalnızca üst ışık, gölge yok
    component Capsule: GlassPanel {
        default property alias buttons: capRow.data
        radius: 13
        shadow: false
        backdrop: hb.backdrop
        implicitWidth: capRow.implicitWidth + 6
        implicitHeight: 34
        Layout.alignment: Qt.AlignVCenter
        Row {
            id: capRow
            x: 3
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
        }
    }
    component CapButton: IconButton {
        implicitWidth: 30
        implicitHeight: 28
    }


    SearchAssist { id: searchAssist; field: search }
    SearchFilterMenu {
        id: filterMenu
        onPicked: (tok) => { search.text = Searches.withFilter(search.text, tok); search.cursorPosition = search.text.length; search.forceActiveFocus() }
        onCleared: { search.text = Searches.withoutFilters(search.text); search.forceActiveFocus() }
    }

    PMenu {
        id: siblingMenu
        property string basePath
        property var items: []
        Instantiator {
            model: siblingMenu.items
            delegate: PMenuItem {
                required property var modelData
                text: modelData.name
                icon.name: "arbor-folder::|folder"
                onTriggered: hb.view.go(modelData.path)
            }
            onObjectAdded: (i, o) => siblingMenu.insertItem(i, o)
            onObjectRemoved: (i, o) => siblingMenu.removeItem(o)
        }
    }
}
