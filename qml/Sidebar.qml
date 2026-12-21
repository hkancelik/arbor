import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Kenar çubuğu: pencerenin içinde yüzen cam levha (backdrop'u Main.qml verir: zemin katmanı)
GlassPanel {
    id: sb
    objectName: "sidebarPanel"
    property string currentPath
    signal navigate(string path)
    signal openInTab(string path)
    signal showUsage(string path)
    signal emptyTrash()
    signal showTag(string name)
    signal showSavedSearch(string root, string query, string kind)
    signal renameSavedSearch(string id, string current)
    signal addNetwork()
    signal addCloud()
    signal removeCloud(string name)
    signal renameEntry(string key, string current)
    signal relabelVolume(string device, string current)
    signal formatVolume(string device, string name, string label)
    signal setCloudPassword()
    signal removeCloudPassword()

    radius: 16

    PMenu {
        id: placeMenu
        property var entry: ({})
        PMenuItem { visible: placeMenu.entry.mounted !== false; text: qsTr("Yeni sekmede aç"); icon.name: "tab-new"; onTriggered: sb.openInTab(placeMenu.entry.path) }
        PMenuItem { visible: placeMenu.entry.mounted !== false; text: qsTr("Terminalde aç"); icon.name: "utilities-terminal"; onTriggered: FileOps.openTerminal(placeMenu.entry.path) }
        PMenuItem { visible: placeMenu.entry.mounted !== false && placeMenu.entry.path !== FileOps.trashPath(); text: qsTr("Disk kullanımını göster"); icon.name: "drive-harddisk|filelight"; onTriggered: sb.showUsage(placeMenu.entry.path) }
        PMenuItem { visible: placeMenu.entry.mounted === false; text: qsTr("Bağla"); icon.name: "media-mount|drive-harddisk"; onTriggered: Places.mount(placeMenu.entry.device) }
        PMenuSeparator {}
        PMenuItem { text: qsTr("Adı değiştir…"); icon.name: "edit-rename"; onTriggered: sb.renameEntry(placeMenu.entry.key, placeMenu.entry.name) }
        PMenuItem {
            visible: placeMenu.entry.kind === "drive" && Places.canRelabel(placeMenu.entry.device || "")
            text: qsTr("Birim etiketini değiştir…")
            icon.name: "drive-removable-media|drive-harddisk"
            onTriggered: sb.relabelVolume(placeMenu.entry.device, placeMenu.entry.label || "")
        }
        PMenuItem {
            visible: placeMenu.entry.kind === "drive" && placeMenu.entry.removable === true && Places.canFormat(placeMenu.entry.device || "")
            text: qsTr("Biçimlendir…")
            icon.name: "format-disk-partition|drive-removable-media"
            danger: true
            onTriggered: sb.formatVolume(placeMenu.entry.device, placeMenu.entry.name, placeMenu.entry.label || "")
        }
        PMenuItem { text: qsTr("Özgün adı geri getir"); icon.name: "edit-undo"; onTriggered: Places.setEntryName(placeMenu.entry.key, "") }
        PMenu {
            title: qsTr("Simge")
            Repeater {
                model: [[qsTr("Klasör"), "arbor-folder::|folder"], [qsTr("Yıldız"), "arbor-folder:arbor:|folder-favorites|starred"], [qsTr("Ev"), "arbor-folder:home:|user-home"], [qsTr("Belge"), "arbor-folder:documents:|folder-documents"],
                        [qsTr("Resim"), "arbor-folder:pictures:|folder-pictures"], [qsTr("Müzik"), "arbor-folder:music:|folder-music"], [qsTr("Video"), "arbor-folder:videos:|folder-videos"], [qsTr("İndirilenler"), "arbor-folder:downloads:|folder-download"],
                        [qsTr("Sürücü"), "drive-harddisk"], [qsTr("Kod"), "arbor-folder:code:|folder-development|text-x-script"]]
                delegate: PMenuItem {
                    required property var modelData
                    text: modelData[0]
                    icon.name: modelData[1]
                    onTriggered: Places.setEntryIcon(placeMenu.entry.key, modelData[1])
                }
            }
            PMenuSeparator {}
            PMenuItem { text: qsTr("Varsayılan simge"); onTriggered: Places.setEntryIcon(placeMenu.entry.key, "") }
        }
        PMenuItem { text: qsTr("Gizle"); icon.name: "view-hidden"; onTriggered: Places.setEntryHidden(placeMenu.entry.key, true) }
        PMenuSeparator {}
        PMenuItem {
            visible: placeMenu.entry.kind !== "drive" && placeMenu.entry.path !== FileOps.trashPath()
            text: placeMenu.entry.kind === "pinned" ? qsTr("Sabitlemeyi kaldır") : qsTr("Sabitle")
            icon.name: placeMenu.entry.kind === "pinned" ? "window-unpin|unpin" : "window-pin|pin"
            onTriggered: placeMenu.entry.kind === "pinned" ? Places.unpin(placeMenu.entry.path) : Places.pin(placeMenu.entry.path)
        }
        PMenuItem {
            visible: placeMenu.entry.path === FileOps.trashPath()
            text: qsTr("Çöpü boşalt…")
            icon.name: "trash-empty"
            danger: true
            onTriggered: sb.emptyTrash()
        }
        PMenuItem {
            visible: placeMenu.entry.kind === "drive" && placeMenu.entry.removable === true && placeMenu.entry.mounted !== false
            text: qsTr("Güvenle çıkar")
            icon.name: "media-eject"
            onTriggered: Places.unmount(placeMenu.entry.device)
        }
    }

    PMenu {
        id: hiddenMenu
        Repeater {
            model: Places.hiddenEntries
            delegate: PMenuItem {
                required property var modelData
                text: qsTr("%1 — göster").arg(modelData.name)
                icon.name: modelData.icon
                onTriggered: Places.setEntryHidden(modelData.key, false)
            }
        }
    }

    PMenu {
        id: netCtx
        property var entry: ({})
        PMenuItem { text: qsTr("Yeni sekmede aç"); icon.name: "tab-new"; onTriggered: sb.openInTab(netCtx.entry.url) }
        PMenuItem { text: qsTr("Adresi kopyala"); icon.name: "edit-copy"; onTriggered: FileOps.copyText(netCtx.entry.url) }
        PMenuItem { text: qsTr("Listeden kaldır"); icon.name: "list-remove"; onTriggered: Places.removeNetwork(netCtx.entry.url) }
    }

    PMenu {
        id: cloudCtx
        property var entry: ({})
        PMenuItem { visible: cloudCtx.entry.mounted === true; text: qsTr("Yeni sekmede aç"); icon.name: "tab-new"; onTriggered: sb.openInTab(cloudCtx.entry.path) }
        PMenuItem { visible: cloudCtx.entry.mounted !== true; text: qsTr("Bağla"); icon.name: "network-connect|media-mount"; onTriggered: Cloud.mount(cloudCtx.entry.name) }
        PMenuItem { visible: cloudCtx.entry.mounted === true; text: qsTr("Bağlantıyı kes"); icon.name: "network-disconnect|media-eject"; onTriggered: Cloud.unmount(cloudCtx.entry.name) }
        PMenuSeparator {}
        PMenuItem { visible: Cloud.encrypted && !Cloud.locked; text: qsTr("Kilitle"); icon.name: "lock|object-locked"; onTriggered: Cloud.lock() }
        PMenuItem { visible: !Cloud.locked; text: Cloud.encrypted ? qsTr("Parolayı değiştir…") : qsTr("Parolayla koru…"); icon.name: "lock|object-locked"; onTriggered: sb.setCloudPassword() }
        PMenuItem { visible: Cloud.encrypted && !Cloud.locked; text: qsTr("Parola korumasını kaldır…"); icon.name: "unlock|object-unlocked"; onTriggered: sb.removeCloudPassword() }
        PMenuSeparator {}
        PMenuItem { visible: !Cloud.locked; text: qsTr("Hesabı kaldır…"); icon.name: "list-remove"; danger: true; onTriggered: sb.removeCloud(cloudCtx.entry.name) }
    }

    PMenu {
        id: savedCtx
        property var entry: ({})
        PMenuItem { text: qsTr("Yeniden adlandır…"); icon.name: "edit-rename"; onTriggered: sb.renameSavedSearch(savedCtx.entry.id, savedCtx.entry.name) }
        PMenuItem { text: qsTr("Sil"); icon.name: "edit-delete|list-remove"; danger: true; onTriggered: Searches.remove(savedCtx.entry.id) }
    }
    PMenu {
        id: tagCtx
        property string tag
        PMenuItem { text: qsTr("Bu etiketi taşıyanları göster"); icon.name: "tag|search"; onTriggered: sb.showTag(tagCtx.tag) }
        PMenu {
            title: qsTr("Renk")
            Repeater {
                model: Theme.tagColors
                delegate: PMenuItem {
                    required property string modelData
                    text: " "
                    onTriggered: Tags.setColor(tagCtx.tag, modelData)
                    Rectangle { anchors.verticalCenter: parent.verticalCenter; x: 34; width: parent.width - 48; height: 12; radius: 6; color: modelData }
                }
            }
        }
        PMenuItem { text: qsTr("Listeden kaldır"); icon.name: "list-remove"; onTriggered: Tags.forget(tagCtx.tag) }
    }

    Flickable {
        id: flick
        anchors.fill: parent
        contentHeight: col.implicitHeight + 24
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.vertical: PScrollBar {}

        // Kenar çubuğunun tamamı klasör sabitleme için bırakma alanıdır
        DropArea {
            id: pinDrop
            width: flick.width
            height: Math.max(flick.height, col.implicitHeight + 24)
            keys: ["text/uri-list"]
            onDropped: (drop) => {
                for (var i = 0; i < drop.urls.length; i++) {
                    var p = FileOps.normalize(drop.urls[i].toString())
                    if (FileOps.isDir(p)) Places.pin(p)
                }
                drop.accept(Qt.LinkAction)
            }
        }

        ColumnLayout {
            id: col
            x: 10
            y: 14
            width: sb.width - 20
            spacing: 1

            SectionLabel { text: qsTr("Yerler") }
            Repeater {
                model: Places.standard
                delegate: PlaceRow { required property var modelData; entry: modelData; kind: "place" }
            }

            SectionLabel { text: qsTr("Sabitlenenler"); Layout.topMargin: 14 }
            Repeater {
                model: Places.pinned
                delegate: PlaceRow { required property var modelData; entry: modelData; kind: "pinned" }
            }
            Rectangle {
                id: pinHint
                Layout.fillWidth: true
                Layout.preferredHeight: hintText.implicitHeight + 18
                visible: Places.pinned.length === 0 || pinDrop.containsDrag
                radius: Theme.rControl
                color: pinDrop.containsDrag ? Theme.tint(Theme.accent, 0.18) : "transparent"
                border.color: pinDrop.containsDrag ? Theme.accent : Theme.line
                border.width: 1
                Text {
                    textFormat: Text.PlainText
                    id: hintText
                    anchors.fill: parent
                    anchors.margins: 9
                    wrapMode: Text.Wrap
                    text: pinDrop.containsDrag ? qsTr("Bırakın, sabitlensin") : qsTr("Sık kullandığınız klasörleri buraya sürükleyin")
                    font.pixelSize: Theme.fsSmall
                    color: Theme.dim
                }
            }

            SectionLabel { text: qsTr("Ağ"); Layout.topMargin: 14 }
            Repeater {
                model: Places.network
                delegate: Rectangle {
                    id: netRow
                    required property var modelData
                    readonly property bool current: FileOps.remoteLabel(sb.currentPath) !== "" && netRow.modelData.url.indexOf(FileOps.remoteLabel(sb.currentPath)) === 0
                    Layout.fillWidth: true
                    implicitHeight: 32
                    radius: 10
                    color: !current && netMa.containsMouse ? Theme.hover : "transparent"
                    SelPill { visible: netRow.current }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 10
                        Image {
                            Layout.preferredWidth: 18; Layout.preferredHeight: 18
                            sourceSize: Qt.size(36, 36)
                            source: Theme.icon(netRow.modelData.url.indexOf("smb") === 0 ? "arbor-folder:public:|folder-remote-smb|folder-network|folder-remote" : "arbor-folder:public:|folder-network|folder-remote")
                        }
                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: netRow.modelData.name; elide: Text.ElideRight; font.pixelSize: Theme.fs; color: Theme.text }
                    }
                    MouseArea {
                        id: netMa
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                        onClicked: (m) => {
                            if (m.button === Qt.RightButton) { netCtx.entry = netRow.modelData; netCtx.popup() }
                            else if (m.button === Qt.MiddleButton) sb.openInTab(netRow.modelData.url)
                            else sb.navigate(netRow.modelData.url)
                        }
                    }
                }
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 30
                radius: 10
                color: addNetMa.containsMouse ? Theme.hover : "transparent"
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    spacing: 10
                    Image { Layout.preferredWidth: 16; Layout.preferredHeight: 16; sourceSize: Qt.size(32, 32); source: Theme.icon("list-add"); opacity: 0.7 }
                    Text { textFormat: Text.PlainText; text: FileOps.remoteBusy ? qsTr("Bağlanılıyor…") : qsTr("Ağ konumu ekle"); font.pixelSize: Theme.fs; color: Theme.dim }
                }
                MouseArea { id: addNetMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: sb.addNetwork() }
            }

            SectionLabel { text: qsTr("Bulut"); Layout.topMargin: 14 }
            Repeater {
                model: Cloud.remotes
                delegate: Rectangle {
                    id: cloudRow
                    required property var modelData
                    readonly property bool current: sb.currentPath === modelData.path || sb.currentPath.indexOf(modelData.path + "/") === 0
                    property bool opening: false
                    Connections {
                        target: Cloud
                        enabled: cloudRow.opening
                        function onMounted(n, path) { if (n === cloudRow.modelData.name) { cloudRow.opening = false; sb.navigate(path) } }
                        function onFailed(msg) { cloudRow.opening = false }
                    }
                    Layout.fillWidth: true
                    implicitHeight: 32
                    radius: 10
                    opacity: modelData.mounted || modelData.busy ? 1 : 0.75
                    color: cloudDrop.containsDrag ? Theme.tint(Theme.accent, 0.3)
                         : !current && cloudMa.containsMouse ? Theme.hover : "transparent"
                    SelPill { visible: cloudRow.current && !cloudDrop.containsDrag }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 10
                        Image {
                            Layout.preferredWidth: 18; Layout.preferredHeight: 18
                            sourceSize: Qt.size(36, 36)
                            source: Theme.icon(cloudRow.modelData.icon)
                        }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: cloudRow.modelData.name
                            elide: Text.ElideRight
                            font.pixelSize: Theme.fs
                            font.weight: cloudRow.current ? Font.DemiBold : Font.Normal
                            color: Theme.text
                        }
                        Text {
                            textFormat: Text.PlainText
                            text: cloudRow.modelData.busy ? qsTr("bağlanıyor…") : cloudRow.modelData.mounted ? ""
                                : Cloud.locked ? "🔒" : cloudRow.modelData.kindLabel
                            font.pixelSize: 11
                            color: Theme.faint
                        }
                    }
                    MouseArea {
                        id: cloudMa
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                        onClicked: (m) => {
                            if (m.button === Qt.RightButton) { cloudCtx.entry = cloudRow.modelData; cloudCtx.popup() }
                            else if (cloudRow.modelData.mounted) {
                                if (m.button === Qt.MiddleButton) sb.openInTab(cloudRow.modelData.path)
                                else sb.navigate(cloudRow.modelData.path)
                            } else { cloudRow.opening = true; Cloud.mount(cloudRow.modelData.name) }
                        }
                    }
                    DropArea {
                        id: cloudDrop
                        anchors.fill: parent
                        keys: ["text/uri-list"]
                        enabled: cloudRow.modelData.mounted
                        onDropped: (d) => { FileOps.drop(d.urls, cloudRow.modelData.path, d.proposedAction); d.accept(Qt.CopyAction) }
                    }
                }
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 30
                radius: 10
                color: addCloudMa.containsMouse ? Theme.hover : "transparent"
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    spacing: 10
                    Image { Layout.preferredWidth: 16; Layout.preferredHeight: 16; sourceSize: Qt.size(32, 32); source: Theme.icon("list-add"); opacity: 0.7 }
                    Text { textFormat: Text.PlainText; text: Cloud.adding ? qsTr("Oturum bekleniyor…") : qsTr("Bulut hesabı ekle"); font.pixelSize: Theme.fs; color: Theme.dim }
                }
                MouseArea { id: addCloudMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: sb.addCloud() }
            }

            SectionLabel { text: qsTr("Etiketler"); Layout.topMargin: 14; visible: Tags.all.length > 0 }
            Repeater {
                model: Tags.all
                delegate: Rectangle {
                    id: tagRow
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: 30
                    radius: 10
                    color: tagMa.containsMouse ? Theme.hover : "transparent"
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 13
                        anchors.rightMargin: 10
                        spacing: 13
                        Rectangle { width: 12; height: 12; radius: 6; color: tagRow.modelData.color }
                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: tagRow.modelData.name; elide: Text.ElideRight; font.pixelSize: Theme.fs; color: Theme.text }
                    }
                    MouseArea {
                        id: tagMa
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                        onClicked: (m) => {
                            if (m.button === Qt.RightButton) { tagCtx.tag = tagRow.modelData.name; tagCtx.popup() }
                            else sb.showTag(tagRow.modelData.name)
                        }
                    }
                }
            }

            SectionLabel { text: qsTr("Kayıtlı aramalar"); Layout.topMargin: 14; visible: Searches.items.length > 0 }
            Repeater {
                model: Searches.items
                delegate: Rectangle {
                    id: ssRow
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: 30
                    radius: 10
                    color: ssMa.containsMouse ? Theme.hover : "transparent"
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 10
                        Image { Layout.preferredWidth: 16; Layout.preferredHeight: 16; sourceSize: Qt.size(32, 32); source: Theme.icon("system-search|edit-find"); opacity: ssRow.modelData.missing ? 0.4 : 0.8 }
                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: ssRow.modelData.name; elide: Text.ElideRight; font.pixelSize: Theme.fs; color: ssRow.modelData.missing ? Theme.faint : Theme.text }
                    }
                    MouseArea {
                        id: ssMa
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                        onClicked: (m) => {
                            if (m.button === Qt.RightButton) { savedCtx.entry = ssRow.modelData; savedCtx.popup() }
                            else sb.showSavedSearch(ssRow.modelData.root, ssRow.modelData.query, ssRow.modelData.kind)
                        }
                    }
                    PToolTip { visible: ssMa.containsMouse; text: ssRow.modelData.query + "\n" + ssRow.modelData.root }
                }
            }

            SectionLabel { text: qsTr("Sürücüler"); Layout.topMargin: 14; visible: Places.drives.length > 0 }
            Repeater {
                model: Places.drives
                delegate: PlaceRow { required property var modelData; entry: modelData; kind: "drive" }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.topMargin: 14
                implicitHeight: 28
                visible: Places.hiddenEntries.length > 0
                radius: 10
                color: hidMa.containsMouse ? Theme.hover : "transparent"
                Text {
                    textFormat: Text.PlainText
                    anchors.verticalCenter: parent.verticalCenter
                    x: 10
                    text: qsTr("Gizlenenler (%1)").arg(Places.hiddenEntries.length)
                    font.pixelSize: Theme.fsSmall
                    color: Theme.faint
                }
                MouseArea { id: hidMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: hiddenMenu.popup() }
            }
        }

    }

    function glyphFor(kind) {
        return ({ home: "home", desktop: "desktop", documents: "documents", downloads: "downloads",
                  pictures: "pictures", music: "music", videos: "videos", public: "public" })[kind] || "folder"
    }

    component SectionLabel: Text {
        textFormat: Text.PlainText
        Layout.leftMargin: 10
        Layout.bottomMargin: 4
        font.pixelSize: 11
        font.weight: Font.DemiBold
        font.letterSpacing: 0.3
        color: Theme.dim
    }

    // seçili satır: kabarık cam hap. Satır başına GlassPanel pahalı olurdu; düz dolgu, üstte 1 px iç ışık,
    // altta 1 px gölge yeter. Gölge dolgunun altına serilmez: yarı saydam hap onu içinden gösterip karartırdı
    component SelPill: Item {
        anchors.fill: parent
        Rectangle {
            x: 5
            y: parent.height
            width: parent.width - 10
            height: 1
            radius: 0.5
            color: Theme.glassDrop
        }
        Rectangle { anchors.fill: parent; radius: 10; color: Theme.rowSel }
        Rectangle {
            x: 6
            y: 1
            width: parent.width - 12
            height: 1
            color: Theme.glassHi
        }
    }

    component PlaceRow: Rectangle {
        id: pr
        property var entry
        property string kind
        readonly property bool current: sb.currentPath === entry.path
        readonly property bool isDrive: kind === "drive"
        property bool mounting: false
        Connections {
            target: Places
            enabled: pr.mounting
            function onMounted(dev, path) { if (dev === pr.entry.device) { pr.mounting = false; sb.navigate(path) } }
            function onMountFailed(msg) { pr.mounting = false }
        }

        Layout.fillWidth: true
        implicitHeight: isDrive && entry.mounted !== false ? 54 : 36
        opacity: entry.missing ? 0.5 : (isDrive && entry.mounted === false ? 0.7 : 1)
        z: 2
        radius: 10
        color: drop.containsDrag ? Theme.tint(Theme.accent, 0.3)
             : !current && ma.containsMouse ? Theme.hover : "transparent"
        SelPill { visible: pr.current && !drop.containsDrag }

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 10
            anchors.rightMargin: 10
            spacing: 10
            // simge çipi: çizgi glif cam bir çipin içinde durur; seçiliyken çip beyazlar, glif koyulaşır.
            // Glif türü entry.icon'dan ("arbor-folder:<tür>:…") çıkar; tanınmazsa eski sistem simgesi çizilir
            Rectangle {
                id: chip
                readonly property string glyph: pr.isDrive ? "drive"
                    : pr.entry.icon.indexOf("user-trash") >= 0 ? "trash"
                    : pr.entry.icon.indexOf("arbor-folder:") === 0 ? sb.glyphFor(pr.entry.icon.split(":")[1]) : ""
                Layout.preferredWidth: 28
                Layout.preferredHeight: 28
                Layout.alignment: Qt.AlignVCenter
                radius: 9
                color: pr.current ? Theme.primary : Theme.hover
                border.width: 1
                border.color: pr.current ? "transparent" : Theme.glassEdge
                Image {
                    anchors.centerIn: parent
                    width: chip.glyph ? 17 : 22
                    height: width
                    sourceSize: Qt.size(48, 48)
                    source: chip.glyph ? Theme.icon("arbor-line:" + chip.glyph + (pr.current ? ":sel" : ""))
                                       : Theme.icon(pr.entry.icon)
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                spacing: 5
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: pr.entry.name
                        elide: Text.ElideRight
                        font.pixelSize: Theme.fs
                        font.weight: pr.current ? Font.DemiBold : Font.Normal
                        color: Theme.text
                    }
                    Text {
                        textFormat: Text.PlainText
                        visible: pr.isDrive
                        text: pr.mounting ? qsTr("bağlanıyor…") : (pr.entry.freeText || "")
                        font.pixelSize: 11
                        color: Theme.faint
                        Layout.alignment: Qt.AlignBaseline
                    }
                }
                LiquidBar {
                    visible: pr.isDrive && pr.entry.mounted !== false
                    Layout.fillWidth: true
                    height: 12
                    value: pr.entry.used || 0
                    animated: false
                    topColor: (pr.entry.used || 0) > 0.9 ? Qt.lighter(Theme.danger, 1.2) : Theme.liquidTop
                    bottomColor: (pr.entry.used || 0) > 0.9 ? Theme.danger : Theme.liquidBottom
                }
            }
        }
        MouseArea {
            id: ma
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
            cursorShape: Qt.PointingHandCursor
            onClicked: (mouse) => {
                if (mouse.button === Qt.RightButton) {
                    placeMenu.entry = Object.assign({ kind: pr.kind }, pr.entry)
                    placeMenu.popup()
                } else if (mouse.button === Qt.MiddleButton) {
                    if (pr.entry.path) sb.openInTab(pr.entry.path)
                } else if (pr.isDrive && pr.entry.mounted === false) {
                    if (pr.mounting) return
                    pr.mounting = true
                    Places.mount(pr.entry.device)
                } else {
                    sb.navigate(pr.entry.path)
                }
            }
        }
        DropArea {
            id: drop
            anchors.fill: parent
            enabled: !!pr.entry.path && pr.entry.mounted !== false
            keys: ["text/uri-list"]
            onDropped: (d) => {
                FileOps.drop(d.urls, pr.entry.path, d.proposedAction)
                d.accept(Qt.CopyAction)
            }
        }
    }
}
