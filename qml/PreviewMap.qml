import QtQuick
import QtLocation
import QtPositioning
import Arbor

// Ayrıntı panelindeki küçük konum haritası: kaydırılmaz; tıklayınca tarayıcıda açılır.
Map {
    id: map
    property real lat: 0
    property real lon: 0
    signal clicked()

    plugin: Plugin {
        name: "osm"
        PluginParameter { name: "osm.useragent"; value: "Arbor/1.0 (dosya yoneticisi)" }
        PluginParameter { name: "osm.mapping.providersrepository.disabled"; value: true }
        PluginParameter { name: "osm.mapping.custom.host"; value: "https://tile.openstreetmap.org/" }
        PluginParameter { name: "osm.mapping.custom.datacopyright"; value: "OpenStreetMap contributors" }
        PluginParameter { name: "osm.mapping.custom.mapcopyright"; value: "OpenStreetMap" }
    }
    Component.onCompleted: {
        for (var i = 0; i < supportedMapTypes.length; i++)
            if (supportedMapTypes[i].style === MapType.CustomMap) { activeMapType = supportedMapTypes[i]; break }
    }
    center: QtPositioning.coordinate(lat, lon)
    zoomLevel: 13

    MapQuickItem {
        coordinate: QtPositioning.coordinate(map.lat, map.lon)
        anchorPoint: Qt.point(9, 9)
        sourceItem: Rectangle {
            width: 18; height: 18; radius: 9
            color: Theme.accent
            border.color: "white"; border.width: 3
        }
    }
    TapHandler { cursorShape: Qt.PointingHandCursor; onTapped: map.clicked() }
}
