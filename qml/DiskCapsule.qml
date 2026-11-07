import QtQuick
import QtQuick.Effects
import QtQuick.Shapes

// Disk Kullanımı penceresindeki dikey cam kapsül: dosya türü katmanları alttan üste dizilir,
// en üst katmanda yavaşça kayan dalga oynar; yatay silindir parlaması, kenar ve dikey ışık şeridi
// kapsül şekliyle (96×260, yarıçap 48) maskelenir.
Item {
    id: root
    objectName: "diskCapsule"
    property var layers: []
    property string caption: ""

    implicitWidth: 136
    implicitHeight: 290

    readonly property int _capX: 20
    readonly property int _capY: 10
    readonly property int _capW: 96
    readonly property int _capH: 260
    readonly property int _capR: 48

    readonly property real _totalFrac: {
        var list = root.layers || []
        var s = 0
        for (var i = 0; i < list.length; i++)
            s += list[i].frac || 0
        return Math.max(0, Math.min(1, s))
    }
    readonly property int _topY: Math.round(_capH * (1 - _totalFrac))
    readonly property color _topColor: {
        var list = root.layers || []
        return list.length > 0 ? Theme.usageColor(list[list.length - 1].cat) : "transparent"
    }

    // zemin: koyu temalarda beyaz %4, Süt'te siyah %4
    Rectangle {
        x: root._capX
        y: root._capY
        width: root._capW
        height: root._capH
        radius: root._capR
        color: Theme.dark ? Qt.rgba(1, 1, 1, 0.04) : Qt.rgba(0, 0, 0, 0.04)
    }

    Item {
        id: capsuleMask
        width: root._capW
        height: root._capH
        visible: false
        layer.enabled: true
        Rectangle {
            width: root._capW
            height: root._capH
            radius: root._capR
        }
    }

    // katmanlar + dalga + silindir gölgesi/parlaması + sol ışık şeridi: kapsül şekliyle maskelenir
    Item {
        id: clipped
        x: root._capX
        y: root._capY
        width: root._capW
        height: root._capH
        layer.enabled: true
        layer.effect: MultiEffect {
            maskEnabled: true
            maskSource: capsuleMask
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1.0
        }

        Repeater {
            model: root.layers ? root.layers.length : 0
            delegate: Rectangle {
                required property int index
                readonly property var layerData: root.layers[index]
                readonly property real accFrac: {
                    var s = 0
                    for (var i = 0; i < index; i++)
                        s += root.layers[i].frac || 0
                    return s
                }
                readonly property int topPx: Math.round(root._capH * (1 - accFrac - (layerData.frac || 0)))
                readonly property int botPx: Math.round(root._capH * (1 - accFrac))
                objectName: "capsuleLayer"
                x: 0
                width: root._capW
                y: topPx
                height: Math.max(0, botPx - topPx)
                color: Theme.usageColor(layerData.cat)
            }
        }

        // en üst katmanın üstünde aynı renkte 36 px dalga boylu, 7 px genlikli dalga
        Shape {
            id: wave
            objectName: "capsuleWave"
            visible: root.layers && root.layers.length > 0
            x: -36
            y: root._topY - 3.5
            width: 180
            height: 8
            NumberAnimation on x {
                from: -36
                to: 0
                duration: Theme.dur(2400)
                loops: Animation.Infinite
                running: root.visible && wave.visible && Theme.dur(2400) > 0
            }
            ShapePath {
                strokeWidth: -1
                strokeColor: "transparent"
                fillColor: root._topColor
                startX: 0
                startY: 0
                PathQuad { relativeControlX: 9; relativeControlY: -7; relativeX: 18; relativeY: 0 }
                PathQuad { relativeControlX: 9; relativeControlY: 7; relativeX: 18; relativeY: 0 }
                PathQuad { relativeControlX: 9; relativeControlY: -7; relativeX: 18; relativeY: 0 }
                PathQuad { relativeControlX: 9; relativeControlY: 7; relativeX: 18; relativeY: 0 }
                PathQuad { relativeControlX: 9; relativeControlY: -7; relativeX: 18; relativeY: 0 }
                PathQuad { relativeControlX: 9; relativeControlY: 7; relativeX: 18; relativeY: 0 }
                PathQuad { relativeControlX: 9; relativeControlY: -7; relativeX: 18; relativeY: 0 }
                PathQuad { relativeControlX: 9; relativeControlY: 7; relativeX: 18; relativeY: 0 }
                PathQuad { relativeControlX: 9; relativeControlY: -7; relativeX: 18; relativeY: 0 }
                PathQuad { relativeControlX: 9; relativeControlY: 7; relativeX: 18; relativeY: 0 }
                PathLine { x: 180; y: 3.5 }
                PathLine { x: 0; y: 3.5 }
                PathLine { x: 0; y: 0 }
            }
        }

        // kenarlarda koyulaşan, solda parlayan yatay silindir degradesi (taslaktaki sh)
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: Qt.rgba(0, 0, 0, 0.35) }
                GradientStop { position: 0.18; color: Qt.rgba(1, 1, 1, 0.18) }
                GradientStop { position: 0.30; color: Qt.rgba(1, 1, 1, 0.0) }
                GradientStop { position: 0.85; color: Qt.rgba(0, 0, 0, 0.0) }
                GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.35) }
            }
        }

        // sol üstte dikey ışık şeridi: 10 px genişlik, x+22, y+14, yükseklik H−60; beyaz %10, Süt'te %45
        Rectangle {
            x: 22
            y: 14
            width: 10
            height: root._capH - 60
            radius: 5
            color: Qt.rgba(1, 1, 1, Theme.dark ? 0.10 : 0.45)
        }
    }

    // kenar 1 px: beyaz %18, Süt'te siyah %12
    Rectangle {
        x: root._capX
        y: root._capY
        width: root._capW
        height: root._capH
        radius: root._capR
        color: "transparent"
        border.width: 1
        border.color: Theme.dark ? Qt.rgba(1, 1, 1, 0.18) : Qt.rgba(0, 0, 0, 0.12)
    }

    // altta açıklama metni, 12 px
    Text {
        anchors.bottom: parent.bottom
        anchors.horizontalCenter: parent.horizontalCenter
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideMiddle
        textFormat: Text.PlainText
        font.pixelSize: 12
        color: Theme.dim
        text: root.caption
    }
}
