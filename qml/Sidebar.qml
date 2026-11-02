import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Tether

Rectangle {
    id: sb
    property string currentPath
    signal navigate(string path)
    signal openInTab(string path)
    signal emptyTrash()
    signal showTag(string name)
    signal addNetwork()
    signal addCloud()
    signal removeCloud(string name)
    signal setCloudPassword()
    signal removeCloudPassword()

    color: Theme.sidebar

    PMenu {
        id: placeMenu
        property var entry: ({})
        PMenuItem { visible: placeMenu.entry.mounted !== false; text: "Yeni sekmede aç"; icon.name: "tab-new"; onTriggered: sb.openInTab(placeMenu.entry.path) }
        PMenuItem { visible: placeMenu.entry.mounted !== false; text: "Terminalde aç"; icon.name: "utilities-terminal"; onTriggered: FileOps.openTerminal(placeMenu.entry.path) }
        PMenuItem { visible: placeMenu.entry.mounted === false; text: "Bağla"; icon.name: "media-mount|drive-harddisk"; onTriggered: Places.mount(placeMenu.entry.device) }
        PMenuSeparator {}
        PMenuItem {
            visible: placeMenu.entry.kind !== "drive" && placeMenu.entry.path !== FileOps.trashPath()
            text: placeMenu.entry.kind === "pinned" ? "Sabitlemeyi kaldır" : "Sabitle"
            icon.name: placeMenu.entry.kind === "pinned" ? "window-unpin|unpin" : "window-pin|pin"
            onTriggered: placeMenu.entry.kind === "pinned" ? Places.unpin(placeMenu.entry.path) : Places.pin(placeMenu.entry.path)
        }
        PMenuItem {
            visible: placeMenu.entry.path === FileOps.trashPath()
            text: "Çöpü boşalt…"
            icon.name: "trash-empty"
            danger: true
            onTriggered: sb.emptyTrash()
        }
        PMenuItem {
            visible: placeMenu.entry.kind === "drive" && placeMenu.entry.removable === true && placeMenu.entry.mounted !== false
            text: "Güvenle çıkar"
            icon.name: "media-eject"
            onTriggered: Places.unmount(placeMenu.entry.device)
        }
    }

    PMenu {
        id: netCtx
        property var entry: ({})
        PMenuItem { text: "Yeni sekmede aç"; icon.name: "tab-new"; onTriggered: sb.openInTab(netCtx.entry.url) }
        PMenuItem { text: "Adresi kopyala"; icon.name: "edit-copy"; onTriggered: FileOps.copyText(netCtx.entry.url) }
        PMenuItem { text: "Listeden kaldır"; icon.name: "list-remove"; onTriggered: Places.removeNetwork(netCtx.entry.url) }
    }

    PMenu {
        id: cloudCtx
        property var entry: ({})
        PMenuItem { visible: cloudCtx.entry.mounted === true; text: "Yeni sekmede aç"; icon.name: "tab-new"; onTriggered: sb.openInTab(cloudCtx.entry.path) }
        PMenuItem { visible: cloudCtx.entry.mounted !== true; text: "Bağla"; icon.name: "network-connect|media-mount"; onTriggered: Cloud.mount(cloudCtx.entry.name) }
        PMenuItem { visible: cloudCtx.entry.mounted === true; text: "Bağlantıyı kes"; icon.name: "network-disconnect|media-eject"; onTriggered: Cloud.unmount(cloudCtx.entry.name) }
        PMenuSeparator {}
        PMenuItem { visible: Cloud.encrypted && !Cloud.locked; text: "Kilitle"; icon.name: "lock|object-locked"; onTriggered: Cloud.lock() }
        PMenuItem { visible: !Cloud.locked; text: Cloud.encrypted ? "Parolayı değiştir…" : "Parolayla koru…"; icon.name: "lock|object-locked"; onTriggered: sb.setCloudPassword() }
        PMenuItem { visible: Cloud.encrypted && !Cloud.locked; text: "Parola korumasını kaldır…"; icon.name: "unlock|object-unlocked"; onTriggered: sb.removeCloudPassword() }
        PMenuSeparator {}
        PMenuItem { visible: !Cloud.locked; text: "Hesabı kaldır…"; icon.name: "list-remove"; danger: true; onTriggered: sb.removeCloud(cloudCtx.entry.name) }
    }

    PMenu {
        id: tagCtx
        property string tag
        PMenuItem { text: "Bu etiketi taşıyanları göster"; icon.name: "tag|search"; onTriggered: sb.showTag(tagCtx.tag) }
        PMenu {
            title: "Renk"
            Repeater {
                model: ["#E5534B", "#E8913A", "#D9B53B", "#4FB477", "#3FA7C9", "#5B7FE6", "#9B6BDA", "#D466A6"]
                delegate: PMenuItem {
                    required property string modelData
                    text: " "
                    onTriggered: Tags.setColor(tagCtx.tag, modelData)
                    Rectangle { anchors.verticalCenter: parent.verticalCenter; x: 34; width: parent.width - 48; height: 12; radius: 6; color: modelData }
                }
            }
        }
        PMenuItem { text: "Listeden kaldır"; icon.name: "list-remove"; onTriggered: Tags.forget(tagCtx.tag) }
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

            SectionLabel { text: "Yerler" }
            Repeater {
                model: Places.standard
                delegate: PlaceRow { required property var modelData; entry: modelData; kind: "place" }
            }

            SectionLabel { text: "Sabitlenenler"; Layout.topMargin: 14 }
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
                    text: pinDrop.containsDrag ? "Bırakın, sabitlensin" : "Sık kullandığınız klasörleri buraya sürükleyin"
                    font.pixelSize: Theme.fsSmall
                    color: Theme.dim
                }
            }

            SectionLabel { text: "Ağ"; Layout.topMargin: 14 }
            Repeater {
                model: Places.network
                delegate: Rectangle {
                    id: netRow
                    required property var modelData
                    readonly property bool current: FileOps.remoteLabel(sb.currentPath) !== "" && netRow.modelData.url.indexOf(FileOps.remoteLabel(sb.currentPath)) === 0
                    Layout.fillWidth: true
                    implicitHeight: 32
                    radius: Theme.rControl
                    color: current ? Theme.selection : netMa.containsMouse ? Theme.hover : "transparent"
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 10
                        Image {
                            Layout.preferredWidth: 18; Layout.preferredHeight: 18
                            sourceSize: Qt.size(36, 36)
                            source: "image://icon/" + (netRow.modelData.url.indexOf("smb") === 0 ? "folder-remote-smb|folder-network|folder-remote" : "folder-network|folder-remote")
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
                radius: Theme.rControl
                color: addNetMa.containsMouse ? Theme.hover : "transparent"
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    spacing: 10
                    Image { Layout.preferredWidth: 16; Layout.preferredHeight: 16; sourceSize: Qt.size(32, 32); source: "image://icon/list-add"; opacity: 0.7 }
                    Text { textFormat: Text.PlainText; text: FileOps.remoteBusy ? "Bağlanılıyor…" : "Ağ konumu ekle"; font.pixelSize: Theme.fs; color: Theme.dim }
                }
                MouseArea { id: addNetMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: sb.addNetwork() }
            }

            SectionLabel { text: "Bulut"; Layout.topMargin: 14 }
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
                    radius: Theme.rControl
                    opacity: modelData.mounted || modelData.busy ? 1 : 0.75
                    color: cloudDrop.containsDrag ? Theme.tint(Theme.accent, 0.3)
                         : current ? Theme.selection : cloudMa.containsMouse ? Theme.hover : "transparent"
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 10
                        Image {
                            Layout.preferredWidth: 18; Layout.preferredHeight: 18
                            sourceSize: Qt.size(36, 36)
                            source: "image://icon/" + cloudRow.modelData.icon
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
                            text: cloudRow.modelData.busy ? "bağlanıyor…" : cloudRow.modelData.mounted ? ""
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
                radius: Theme.rControl
                color: addCloudMa.containsMouse ? Theme.hover : "transparent"
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    spacing: 10
                    Image { Layout.preferredWidth: 16; Layout.preferredHeight: 16; sourceSize: Qt.size(32, 32); source: "image://icon/list-add"; opacity: 0.7 }
                    Text { textFormat: Text.PlainText; text: Cloud.adding ? "Oturum bekleniyor…" : "Bulut hesabı ekle"; font.pixelSize: Theme.fs; color: Theme.dim }
                }
                MouseArea { id: addCloudMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: sb.addCloud() }
            }

            SectionLabel { text: "Etiketler"; Layout.topMargin: 14; visible: Tags.all.length > 0 }
            Repeater {
                model: Tags.all
                delegate: Rectangle {
                    id: tagRow
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: 30
                    radius: Theme.rControl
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

            SectionLabel { text: "Sürücüler"; Layout.topMargin: 14; visible: Places.drives.length > 0 }
            Repeater {
                model: Places.drives
                delegate: PlaceRow { required property var modelData; entry: modelData; kind: "drive" }
            }
        }

    }

    component SectionLabel: Text {
        textFormat: Text.PlainText
        Layout.leftMargin: 10
        Layout.bottomMargin: 4
        font.pixelSize: Theme.fsSmall
        font.weight: Font.DemiBold
        color: Theme.faint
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
        implicitHeight: isDrive && entry.mounted !== false ? 46 : 32
        opacity: entry.missing ? 0.5 : (isDrive && entry.mounted === false ? 0.7 : 1)
        z: 2
        radius: Theme.rControl
        color: drop.containsDrag ? Theme.tint(Theme.accent, 0.3)
             : current ? Theme.selection
             : ma.containsMouse ? Theme.hover : "transparent"

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 10
            anchors.rightMargin: 10
            spacing: 10
            Image {
                Layout.preferredWidth: 18
                Layout.preferredHeight: 18
                Layout.alignment: Qt.AlignVCenter
                sourceSize: Qt.size(36, 36)
                source: "image://icon/" + pr.entry.icon
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: pr.entry.name
                    elide: Text.ElideRight
                    font.pixelSize: Theme.fs
                    font.weight: pr.current ? Font.DemiBold : Font.Normal
                    color: Theme.text
                }
                Item {
                    visible: pr.isDrive && pr.entry.mounted !== false
                    Layout.fillWidth: true
                    implicitHeight: 4
                    Rectangle {
                        anchors.fill: parent
                        radius: 2
                        color: Theme.line
                    }
                    Rectangle {
                        width: parent.width * (pr.entry.used || 0)
                        height: parent.height
                        radius: 2
                        color: (pr.entry.used || 0) > 0.9 ? Theme.danger : Theme.accent
                    }
                }
            }
            Text {
                textFormat: Text.PlainText
                visible: pr.isDrive
                text: pr.mounting ? "bağlanıyor…" : (pr.entry.freeText || "")
                font.pixelSize: 11
                color: Theme.faint
                Layout.alignment: Qt.AlignBottom
                Layout.bottomMargin: 7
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
                    sb.openInTab(pr.entry.path)
                } else if (pr.isDrive && pr.entry.mounted === false) {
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
            keys: ["text/uri-list"]
            onDropped: (d) => {
                FileOps.drop(d.urls, pr.entry.path, d.proposedAction)
                d.accept(Qt.CopyAction)
            }
        }
    }
}
