import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Sağ tık → Konum ekle…: yer adıyla ara, haritadan seç, enlem/boylam yaz ya da yakındaki bir fotoğrafın konumunu al.
Popup {
    id: dlg
    property var paths: []
    property real lat: NaN
    property real lon: NaN
    property var nearby: ({})
    property var results: []
    property bool searching: false
    property string note: ""
    property bool big: false
    property string placeName: ""
    property var others: []
    readonly property bool hasLoc: !isNaN(lat) && !isNaN(lon)
    readonly property var map: mapLoader.item

    function start(p) {
        paths = p
        lat = NaN; lon = NaN
        nearby = ({}); results = []; note = ""; searching = false; placeName = ""; others = []; big = false
        query.text = ""
        open()
        query.forceActiveFocus()
        FileOps.findNearbyLocation(p[0])
        FileOps.findFolderLocations(p[0])
    }
    function setPoint(la, lo, zoom) {
        lat = la; lon = lo
        placeName = ""
        resolve.restart()
        if (map) {
            map.markLat = la; map.markLon = lo
            if (zoom > 0) map.goTo(la, lo, zoom)
        }
    }
    function submit() {
        var t = query.text.trim()
        if (!t) return
        var c = FileOps.parseCoords(t)
        if (c.ok) { setPoint(c.lat, c.lon, 14); results = []; note = ""; return }
        searching = true; note = ""; results = []
        FileOps.searchPlaces(t)
    }
    function gap(min) {
        if (min < 1) return qsTr("aynı dakika")
        if (min < 60) return qsTr("%1 dk").arg(min)
        if (min < 1440) return qsTr("%1 sa %2 dk").arg(Math.floor(min / 60)).arg(min % 60)
        return qsTr("%1 gün").arg(Math.floor(min / 1440))
    }
    function accept() {
        if (!hasLoc) return
        var p = paths, la = lat, lo = lon
        close()
        FileOps.setPhotoLocation(p, la, lo)
    }

    // tıklanan noktanın adresi: arka arkaya tıklamalarda yalnızca sonuncusu sorulur
    Timer { id: resolve; interval: 700; onTriggered: if (dlg.hasLoc) FileOps.reversePlace(dlg.lat, dlg.lon) }

    Connections {
        target: FileOps
        function onFolderLocationsFound(path, list) {
            if (!dlg.opened || path !== dlg.paths[0]) return
            dlg.others = list
            if (list.length > 0 && !dlg.hasLoc && dlg.map) dlg.map.goTo(list[0].lat, list[0].lon, 10)
        }
        function onPlaceResolved(la, lo, name) {
            if (dlg.opened && Math.abs(la - dlg.lat) < 1e-9 && Math.abs(lo - dlg.lon) < 1e-9) dlg.placeName = name
        }
        function onNearbyFound(path, m) { if (dlg.opened && path === dlg.paths[0] && m.name !== undefined) dlg.nearby = m }
        function onPlacesFound(q, list) {
            if (!dlg.opened || q !== query.text.trim()) return
            dlg.searching = false
            dlg.results = list
            if (list.length === 0) dlg.note = qsTr("Yer bulunamadı. Başka yazın ya da haritaya tıklayın.")
            else dlg.setPoint(list[0].lat, list[0].lon, 13)
        }
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: big ? Math.max(580, parent.width - 80) : Math.min(780, parent.width - 60)
    modal: true
    focus: true
    padding: 22
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    contentItem: ColumnLayout {
        spacing: 12
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: dlg.paths.length > 1 ? qsTr("Konum ekle — %n fotoğraf", "", dlg.paths.length) : qsTr("Fotoğrafın çekildiği yer")
            font.pixelSize: Theme.fsLead + 1; font.weight: Font.DemiBold; color: Theme.text
        }

        Rectangle {
            visible: dlg.nearby.name !== undefined
            Layout.fillWidth: true
            implicitHeight: nearRow.implicitHeight + 16
            radius: Theme.rControl
            color: Theme.tint(Theme.accent, 0.14)
            RowLayout {
                id: nearRow
                anchors.fill: parent; anchors.margins: 8
                spacing: 10
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: dlg.nearby.name === undefined ? "" : qsTr("Yakında çekilmiş “%1” konumlu (%2 fark)").arg(dlg.nearby.name).arg(dlg.gap(dlg.nearby.minutes))
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fsSmall; color: Theme.text
                }
                PButton { text: qsTr("Bu konumu kullan"); onClicked: dlg.setPoint(dlg.nearby.lat, dlg.nearby.lon, 14) }
            }
        }

        RowLayout {
            spacing: 8
            PTextField {
                id: query
                Layout.fillWidth: true
                placeholderText: qsTr("Yer adı ya da enlem, boylam — örn. Değirmen Boğazı, Balıkesir")
                Keys.onReturnPressed: dlg.submit()
                Keys.onEnterPressed: dlg.submit()
            }
            PButton { text: dlg.searching ? qsTr("Aranıyor…") : qsTr("Ara"); enabled: !dlg.searching && query.text.trim() !== ""; onClicked: dlg.submit() }
        }

        ColumnLayout {
            visible: dlg.results.length > 1
            Layout.fillWidth: true
            spacing: 2
            Repeater {
                model: dlg.results
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    implicitHeight: 28
                    radius: Theme.rControl
                    color: ma.containsMouse ? Theme.hover : "transparent"
                    Text {
                        textFormat: Text.PlainText
                        anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                        text: modelData.name
                        font.pixelSize: Theme.fsSmall; color: Theme.text
                    }
                    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: dlg.setPoint(modelData.lat, modelData.lon, 13) }
                }
            }
        }

        Text {
            visible: dlg.note !== ""
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: dlg.note
            wrapMode: Text.Wrap
            font.pixelSize: Theme.fsSmall; color: Theme.danger
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: dlg.big ? Math.max(260, dlg.parent.height - 330) : Math.max(240, Math.min(400, dlg.parent.height - 360))
            radius: Theme.rControl
            color: Theme.field
            clip: true
            Loader {
                id: mapLoader
                anchors.fill: parent
                active: dlg.opened
                source: "GeotagMap.qml"
                onLoaded: {
                    item.picked.connect(function (la, lo) { dlg.setPoint(la, lo, 0) })
                    item.expandToggled.connect(function () { dlg.big = !dlg.big })
                    item.others = Qt.binding(function () { return dlg.others })
                    item.expanded = Qt.binding(function () { return dlg.big })
                    if (dlg.hasLoc) { item.markLat = dlg.lat; item.markLon = dlg.lon; item.goTo(dlg.lat, dlg.lon, 13) }
                }
            }
            Text {
                visible: mapLoader.status === Loader.Error
                anchors.centerIn: parent
                textFormat: Text.PlainText
                text: qsTr("Harita bileşeni (qt6-location) yüklenemedi; yer adı ya da koordinat yazın")
                font.pixelSize: Theme.fsSmall; color: Theme.faint
            }
        }

        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: dlg.hasLoc ? Math.abs(dlg.lat).toFixed(5) + "° " + (dlg.lat >= 0 ? qsTr("K", "kuzey enlem") : qsTr("G", "güney enlem")) + ", " + Math.abs(dlg.lon).toFixed(5) + "° " + (dlg.lon >= 0 ? qsTr("D", "doğu boylam") : qsTr("B", "batı boylam"))
                             : qsTr("Haritaya tıklayarak ya da arayarak yer seçin")
            font.pixelSize: Theme.fsSmall; color: dlg.hasLoc ? Theme.text : Theme.faint
        }
        Text {
            visible: dlg.hasLoc && dlg.placeName !== ""
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: dlg.placeName
            elide: Text.ElideRight
            font.pixelSize: Theme.fsSmall; color: Theme.dim
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            PButton { text: qsTr("Konumu kaldır"); onClicked: { var p = dlg.paths; dlg.close(); FileOps.removePhotoLocation(p) } }
            Item { Layout.fillWidth: true }
            PButton { text: qsTr("Vazgeç"); onClicked: dlg.close() }
            PButton { primary: true; text: qsTr("Ekle"); enabled: dlg.hasLoc; onClicked: dlg.accept() }
        }
    }
}
