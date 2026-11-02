import QtQuick
import Tether

// Etiket renkleri için üst üste binen küçük noktalar.
Row {
    id: td
    property var tags: []
    spacing: -4
    visible: tags && tags.length > 0
    Repeater {
        model: td.tags ? td.tags.slice(0, 4) : []
        delegate: Rectangle {
            required property var modelData
            width: 10; height: 10; radius: 5
            color: Tags.colorOf(modelData)
            border.color: Theme.canvas
            border.width: 1.5
        }
    }
}
