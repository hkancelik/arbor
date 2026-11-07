import QtQuick
import QtQuick.Shapes

// Cam kapsül içinde sıvı: kenar çubuğunda disk doluluğu (sabit) ve kopyalama kartında ilerleme tüpü (yumuşak geçişli).
// Kırpma: sıvı kendi yarıçaplı Rectangle'ıdır ve width >= height iken çizilir; iki uçtaki yarım daire kapsülün
// yarıçapıyla örtüştüğü için FBO/MultiEffect gerekmeden köşelerden taşmaz.
Item {
    id: root
    objectName: "liquidBar"
    property real value: 0
    property bool glow: false
    property bool animated: true
    property color topColor: Theme.liquidTop
    property color bottomColor: Theme.liquidBottom

    implicitHeight: 12
    readonly property real radius: height / 2

    // zemin: koyu temalarda beyaz %5, Süt'te siyah %5
    Rectangle {
        anchors.fill: parent
        radius: root.radius
        color: Theme.dark ? Qt.rgba(1, 1, 1, 0.05) : Qt.rgba(0, 0, 0, 0.05)
    }

    // sıvı: dikey degrade topColor → bottomColor; width >= height iken kendi yarıçapıyla çizilir
    Rectangle {
        id: fill
        objectName: "liquidFill"
        width: Math.round(Math.max(0, Math.min(1, root.value)) * root.width)
        height: root.height
        radius: root.radius
        visible: width >= height
        gradient: Gradient {
            GradientStop { position: 0.0; color: root.topColor }
            GradientStop { position: 1.0; color: root.bottomColor }
        }
        Behavior on width {
            enabled: root.animated
            NumberAnimation {
                duration: Theme.dur(900)
                easing.type: Easing.BezierSpline
                easing.bezierCurve: [0.25, 0.8, 0.3, 1, 1, 1]
            }
        }

        // sıvının üstünde 2 px'lik ışık (beyaz %55, Süt'te %28)
        Rectangle {
            x: 3
            y: 1.6
            width: Math.max(0, parent.width - 6)
            height: 2
            radius: 1
            color: Qt.rgba(1, 1, 1, Theme.dark ? 0.55 : 0.28)
        }

        // sağ uçta 10 px'lik radyal parıltı (beyaz %55, Süt'te %30)
        Shape {
            objectName: "liquidGlow"
            visible: root.glow
            width: 10
            height: 10
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            ShapePath {
                strokeWidth: -1
                strokeColor: "transparent"
                fillGradient: RadialGradient {
                    centerX: 5
                    centerY: 5
                    centerRadius: 5
                    focalX: 5
                    focalY: 5
                    GradientStop { position: 0.0; color: Qt.rgba(1, 1, 1, Theme.dark ? 0.55 : 0.30) }
                    GradientStop { position: 1.0; color: Qt.rgba(1, 1, 1, 0) }
                }
                PathAngleArc {
                    centerX: 5
                    centerY: 5
                    radiusX: 5
                    radiusY: 5
                    startAngle: 0
                    sweepAngle: 360
                }
            }
        }
    }

    // kenar çizgisi 1 px: koyu temalarda beyaz %14, Süt'te siyah %10
    Rectangle {
        anchors.fill: parent
        radius: root.radius
        color: "transparent"
        border.width: 1
        border.color: Theme.dark ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(0, 0, 0, 0.10)
    }

    // kapsülün üstünde sabit ince ışık: x 3, y 1.2, h 1.4; koyu temalarda beyaz %12, Süt'te %80
    Rectangle {
        x: 3
        y: 1.2
        width: Math.max(0, root.width - 6)
        height: 1.4
        radius: 0.7
        color: Qt.rgba(1, 1, 1, Theme.dark ? 0.12 : 0.80)
    }
}
