import QtQuick
import Arbor

// Hızlı Bakış'ta videonun zaman çizelgesi şeridi: eşit aralıklı kareler. Fareyle üzerinde gezinince o kare
// büyük görünür (hoverIndex); tıklayınca kare sabitlenir (pinIndex), yeniden tıklayınca bırakılır.
Item {
    id: vs
    property string path: ""
    property string mime: ""
    property real mtime: 0
    property bool active: false
    property var strip: ({})
    property int hoverIndex: -1
    property int pinIndex: -1
    readonly property int count: strip.frames ? strip.frames.length : 0
    readonly property int shownIndex: hoverIndex >= 0 ? hoverIndex : pinIndex
    readonly property bool shownReady: shownIndex >= 0 && shownIndex < count && strip.frames[shownIndex] === true
    readonly property real shownTime: shownIndex >= 0 && strip.times && shownIndex < strip.times.length ? strip.times[shownIndex] : 0

    visible: count > 0
    implicitHeight: count > 0 ? 66 : 0

    function frameUrl(i) {
        return "image://strip/" + encodeURIComponent(path) + "?" + Math.floor(mtime) + "&" + i
    }
    function clock(sec) {
        var s = Math.round(sec), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, r = s % 60
        return (h ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (r < 10 ? "0" : "") + r
    }
    function refresh() {
        strip = active && path !== "" ? VideoStrip.fetch(path, mime) : ({})
    }
    onActiveChanged: { hoverIndex = -1; pinIndex = -1; refresh() }
    onPathChanged: { hoverIndex = -1; pinIndex = -1; strip = ({}); refresh() }

    Connections {
        target: VideoStrip
        // yalnızca hâlâ gösterilen dosyanın sonucu alınır
        function onReady(p) { if (vs.active && p === vs.path) vs.refresh() }
    }

    Row {
        anchors.fill: parent
        anchors.margins: 6
        spacing: 2
        Repeater {
            model: vs.count
            delegate: Rectangle {
                required property int index
                width: (vs.width - 12 - (vs.count - 1) * 2) / vs.count
                height: parent.height
                radius: 4
                color: Theme.field
                clip: true
                Image {
                    anchors.fill: parent
                    visible: vs.strip.frames[index] === true
                    asynchronous: true
                    fillMode: Image.PreserveAspectCrop
                    sourceSize: Qt.size(160, 96)
                    source: vs.strip.frames[index] === true ? vs.frameUrl(index) : ""
                }
                Rectangle {
                    anchors.fill: parent
                    radius: 4
                    color: "transparent"
                    visible: vs.shownIndex === index
                    border.width: 2
                    border.color: Theme.accent
                }
            }
        }
    }
    MouseArea {
        anchors.fill: parent
        anchors.margins: 6
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        function at(x) { return Math.max(0, Math.min(vs.count - 1, Math.floor(x / width * vs.count))) }
        onPositionChanged: (m) => vs.hoverIndex = at(m.x)
        onEntered: (m) => vs.hoverIndex = at(mouseX)
        onExited: vs.hoverIndex = -1
        onClicked: (m) => { var i = at(m.x); vs.pinIndex = vs.pinIndex === i ? -1 : i }
    }
}
