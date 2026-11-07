import QtQuick
import Arbor

// Disk kullanımı sunburst'ü: DiskUsage.view()'in "arcs" listesini çizer (ring 1 en içte, en çok 3 halka).
// Dilim rengi dosya türünü anlatır; üzerine gelinen dilim öne çıkar, diğerleri solar. Ortadaki delik üst klasöre çıkar.
// Dilim bulma matematikle yapılır (açı + yarıçap), dilim başına nesne yoktur: çok dilimde de akıcıdır.
Item {
    id: ch
    property var arcs: []
    property string hoverPath: ""        // liste satırından da gelebilir
    property string title: ""
    property string sizeText: ""
    property real total: 0
    property bool canUp: false
    property var hoverArc: null          // fareyle şu an üzerine gelinen dilim
    property real tipX: 0
    property real tipY: 0

    signal arcClicked(var arc)
    signal arcDoubleClicked(var arc)
    signal arcContext(var arc, real x, real y)
    signal centerClicked()

    readonly property real side: Math.min(width, height)
    readonly property real outerR: side / 2 - 6
    readonly property real holeR: outerR * 0.34
    readonly property real ringW: (outerR - holeR) / 3
    readonly property var ringAlpha: [1, 1, 0.86, 0.72]

    onArcsChanged: cv.requestPaint()
    onHoverPathChanged: cv.requestPaint()
    onHoverArcChanged: cv.requestPaint()
    onWidthChanged: cv.requestPaint()
    onHeightChanged: cv.requestPaint()
    Connections { target: Theme; function onDarkChanged() { cv.requestPaint() } }

    function fmtPct(p) { return (p * 100).toFixed(p < 0.1 ? 1 : 0) + " %" }
    function arcAt(x, y) {
        var dx = x - width / 2, dy = y - height / 2
        var r = Math.sqrt(dx * dx + dy * dy)
        if (r < holeR || r > outerR) return null
        var ring = Math.floor((r - holeR) / ringW) + 1
        var f = (Math.atan2(dy, dx) + Math.PI / 2) / (2 * Math.PI)
        if (f < 0) f += 1
        for (var i = 0; i < arcs.length; i++) {
            var a = arcs[i]
            if (a.ring === ring && f >= a.a0 && f < a.a1) return a
        }
        return null
    }
    readonly property string activePath: hoverArc ? hoverArc.path : hoverPath

    Canvas {
        id: cv
        anchors.fill: parent
        renderTarget: Canvas.Image
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            var cx = width / 2, cy = height / 2
            var focus = ch.activePath !== ""
            var T = 2 * Math.PI, S = -Math.PI / 2
            ctx.lineJoin = "round"
            for (var i = 0; i < ch.arcs.length; i++) {
                var a = ch.arcs[i]
                var rIn = ch.holeR + (a.ring - 1) * ch.ringW
                var rOut = rIn + ch.ringW
                var s = S + a.a0 * T, e = S + a.a1 * T
                ctx.beginPath()
                ctx.arc(cx, cy, rOut, s, e, false)
                ctx.arc(cx, cy, rIn, e, s, true)
                ctx.closePath()
                var on = focus && a.path === ch.activePath
                var al = ch.ringAlpha[a.ring] * (a.other ? 0.5 : 1)
                ctx.globalAlpha = focus && !on ? al * 0.45 : al
                ctx.fillStyle = Theme.usageColor(a.cat)
                ctx.fill()
                ctx.globalAlpha = 1
                ctx.lineWidth = on ? 3 : 2          // dilimler arası 2 px yüzey rengi aralığı
                ctx.strokeStyle = on ? Theme.text : Theme.raised
                ctx.stroke()
            }
        }
    }

    // ortadaki delik: klasör adı ve boyutu; dilimin üzerindeyken o dilimin bilgisi
    Column {
        anchors.centerIn: parent
        width: ch.holeR * 1.55
        spacing: 2
        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.PlainText
            elide: Text.ElideMiddle
            maximumLineCount: 2
            wrapMode: Text.WrapAnywhere
            text: ch.hoverArc ? ch.hoverArc.name : ch.title
            color: Theme.text
            font.pixelSize: Theme.fs
            font.weight: Font.DemiBold
        }
        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.PlainText
            text: ch.hoverArc ? FileOps.formatSize(ch.hoverArc.size) : ch.sizeText
            color: Theme.text
            font.pixelSize: Theme.fsLead
        }
        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.PlainText
            text: ch.hoverArc ? ch.fmtPct(ch.total > 0 ? ch.hoverArc.size / ch.total : 0)
                  : ch.canUp ? "↑ " + qsTr("Üst klasör") : ""
            color: Theme.dim
            font.pixelSize: Theme.fsSmall
        }
    }

    MouseArea {
        id: ma
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        function inHole(m) {
            var dx = m.x - width / 2, dy = m.y - height / 2
            return Math.sqrt(dx * dx + dy * dy) < ch.holeR
        }
        onPositionChanged: (m) => {
            var a = ch.arcAt(m.x, m.y)
            ch.hoverArc = a
            ch.tipX = m.x; ch.tipY = m.y
            cursorShape = a && a.isDir && !a.other || (inHole(m) && ch.canUp) ? Qt.PointingHandCursor : Qt.ArrowCursor
        }
        onExited: ch.hoverArc = null
        onClicked: (m) => {
            var a = ch.arcAt(m.x, m.y)
            if (m.button === Qt.RightButton) { if (a) ch.arcContext(a, m.x, m.y); return }
            if (a) ch.arcClicked(a)
            else if (inHole(m)) ch.centerClicked()
        }
        onDoubleClicked: (m) => {
            var a = ch.arcAt(m.x, m.y)
            if (a && m.button === Qt.LeftButton) ch.arcDoubleClicked(a)
        }
    }

    // fare ipucu: yol, boyut, pay
    Rectangle {
        id: tip
        visible: ch.hoverArc !== null
        z: 5
        width: Math.min(tipCol.implicitWidth + 20, ch.width - 8)
        height: tipCol.implicitHeight + 14
        x: Math.max(4, Math.min(ch.tipX + 14, ch.width - width - 4))
        y: Math.max(4, Math.min(ch.tipY + 16, ch.height - height - 4))
        radius: Theme.rControl
        color: Theme.raised
        border.color: Theme.line
        Column {
            id: tipCol
            x: 10; y: 7
            width: parent.width - 20
            spacing: 2
            Text {
                width: parent.width
                textFormat: Text.PlainText
                elide: Text.ElideMiddle
                text: ch.hoverArc ? (ch.hoverArc.other ? ch.hoverArc.name : ch.hoverArc.path) : ""
                color: Theme.text
                font.pixelSize: Theme.fsSmall
            }
            Text {
                textFormat: Text.PlainText
                text: ch.hoverArc ? FileOps.formatSize(ch.hoverArc.size) + "  ·  " + ch.fmtPct(ch.total > 0 ? ch.hoverArc.size / ch.total : 0)
                                    + "  ·  " + Theme.usageLabel(ch.hoverArc.cat) : ""
                color: Theme.dim
                font.pixelSize: Theme.fsSmall
            }
        }
    }
}
