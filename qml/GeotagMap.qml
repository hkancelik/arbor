import QtQuick
import QtLocation
import QtPositioning
import Arbor

// GeotagDialog'un haritası: OpenStreetMap karoları. Ayrı dosyada durur ki QtLocation yalnızca pencere açılınca yüklensin.
Map {
    id: map
    property real markLat: NaN
    property real markLon: NaN
    property var others: []          // klasördeki konumlu fotoğrafların yerleri: [{name, lat, lon}]
    property bool expanded: false
    signal picked(real lat, real lon)
    signal expandToggled()

    function goTo(lat, lon, zoom) {
        center = QtPositioning.coordinate(lat, lon)
        zoomLevel = zoom
    }
    // yakınlaştırırken imlecin altındaki nokta yerinde kalır
    function zoomAt(delta, pos) {
        var before = toCoordinate(pos, false)
        zoomLevel = Math.max(minimumZoomLevel, Math.min(maximumZoomLevel, zoomLevel + delta))
        alignCoordinateToPoint(before, pos)
    }
    function zoomCenter(delta) { zoomAt(delta, Qt.point(width / 2, height / 2)) }

    plugin: Plugin {
        name: "osm"
        PluginParameter { name: "osm.useragent"; value: "Arbor/1.0 (dosya yoneticisi)" }
        // varsayılan sağlayıcı (Thunderforest) API anahtarı ister: herkese açık OpenStreetMap karolarını kullan
        PluginParameter { name: "osm.mapping.providersrepository.disabled"; value: true }
        PluginParameter { name: "osm.mapping.custom.host"; value: "https://tile.openstreetmap.org/" }
        PluginParameter { name: "osm.mapping.custom.datacopyright"; value: "OpenStreetMap contributors" }
        PluginParameter { name: "osm.mapping.custom.mapcopyright"; value: "OpenStreetMap" }
    }
    Component.onCompleted: {
        for (var i = 0; i < supportedMapTypes.length; i++)
            if (supportedMapTypes[i].style === MapType.CustomMap) { activeMapType = supportedMapTypes[i]; break }
    }
    center: QtPositioning.coordinate(39.0, 35.0)
    zoomLevel: 5
    minimumZoomLevel: 2
    maximumZoomLevel: 19

    // aynı klasördeki konumlu fotoğraflar: soluk işaretler, tıklayınca o konum seçilir
    MapItemView {
        model: map.others
        delegate: MapQuickItem {
            required property var modelData
            coordinate: QtPositioning.coordinate(modelData.lat, modelData.lon)
            anchorPoint: Qt.point(7, 7)
            z: 1
            sourceItem: Rectangle {
                width: 14; height: 14; radius: 7
                color: Theme.tint(Theme.accent, 0.35)
                border.color: Theme.accent; border.width: 2
                HoverHandler { id: hv; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: map.picked(modelData.lat, modelData.lon) }
                PToolTip { visible: hv.hovered; delay: 200; text: modelData.name }
            }
        }
    }

    MapQuickItem {
        z: 2
        visible: !isNaN(map.markLat)
        coordinate: QtPositioning.coordinate(isNaN(map.markLat) ? 0 : map.markLat, isNaN(map.markLon) ? 0 : map.markLon)
        anchorPoint: Qt.point(10, 10)
        sourceItem: Rectangle {
            width: 20; height: 20; radius: 10
            color: Theme.accent
            border.color: "white"; border.width: 3
        }
    }

    TapHandler {
        onTapped: (pt) => {
            var c = map.toCoordinate(pt.position, false)
            map.picked(c.latitude, c.longitude)
        }
        onDoubleTapped: (pt) => map.zoomAt(1, pt.position)
    }
    DragHandler {
        target: null
        onTranslationChanged: (d) => map.pan(-d.x, -d.y)
    }
    WheelHandler {
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: (e) => map.zoomAt(e.angleDelta.y / 120 * 0.7, point.position)
    }
    PinchHandler {
        id: pinch
        target: null
        property real startZoom
        onActiveChanged: if (active) startZoom = map.zoomLevel
        onActiveScaleChanged: if (active) map.zoomAt(startZoom + Math.log(activeScale) / Math.LN2 - map.zoomLevel, centroid.position)
    }

    // + / − / büyüt düğmeleri
    Column {
        z: 5
        anchors { right: parent.right; top: parent.top; margins: 10 }
        spacing: 6
        Repeater {
            model: [{ t: "+", tip: qsTr("Yakınlaştır"), act: 0 }, { t: "−", tip: qsTr("Uzaklaştır"), act: 1 }, { t: map.expanded ? "⤡" : "⤢", tip: map.expanded ? qsTr("Küçült") : qsTr("Büyüt"), act: 2 }]
            delegate: Rectangle {
                required property var modelData
                width: 32; height: 32; radius: Theme.rControl
                color: bma.pressed ? Theme.press : bma.containsMouse ? Theme.hover : Theme.raised
                border.color: Theme.line
                Text { anchors.centerIn: parent; textFormat: Text.PlainText; text: modelData.t; font.pixelSize: 18; color: Theme.text }
                MouseArea {
                    id: bma
                    anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: modelData.act === 0 ? map.zoomCenter(1) : modelData.act === 1 ? map.zoomCenter(-1) : map.expandToggled()
                }
                PToolTip { visible: bma.containsMouse; text: modelData.tip }
            }
        }
    }
}
