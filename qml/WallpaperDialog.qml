import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Resmi duvar kâğıdı yapma: monitörleri gerçek yerleşimiyle gösterir, her birine ve kilit ekranına
// nasıl görüneceğini önizletir. Monitörlere ve kilit ekranına tıklayarak hedef seçilir.
Popup {
    id: dlg
    property string path
    property var screens: []
    property var picked: ({})
    property bool lock: false
    property string fill: "crop"
    property var img: ({})
    readonly property url src: path ? "image://view/" + encodeURIComponent(path) + "?" + Date.now() : ""
    readonly property int pickedCount: Object.keys(picked).filter(function (k) { return picked[k] }).length

    function start(p) {
        path = p
        screens = Wallpaper.screens()
        img = Wallpaper.imageInfo(p)
        var pk = {}
        for (var i = 0; i < screens.length; i++) pk[screens[i].index] = true
        picked = pk
        lock = false
        fill = "crop"
        open()
    }
    function toggle(idx) {
        var pk = Object.assign({}, picked)
        pk[idx] = !pk[idx]
        picked = pk
    }
    function apply() {
        var list = []
        for (var i = 0; i < screens.length; i++) if (picked[screens[i].index]) list.push(screens[i].index)
        if (list.length === screens.length && screens.length > 0) list = [-1]
        Wallpaper.apply(path, list, lock, fill)
        close()
    }
    function fillMode(f) {
        return f === "fit" ? Image.PreserveAspectFit : f === "stretch" ? Image.Stretch
             : f === "center" ? Image.Pad : f === "tile" ? Image.Tile : Image.PreserveAspectCrop
    }

    // monitör yerleşimini önizleme alanına sığdırma ölçeği
    readonly property real minX: screens.length ? Math.min.apply(null, screens.map(function (s) { return s.x })) : 0
    readonly property real minY: screens.length ? Math.min.apply(null, screens.map(function (s) { return s.y })) : 0
    readonly property real spanW: screens.length ? Math.max.apply(null, screens.map(function (s) { return s.x + s.width })) - minX : 1
    readonly property real spanH: screens.length ? Math.max.apply(null, screens.map(function (s) { return s.y + s.height })) - minY : 1

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(820, parent.width - 40)
    modal: true
    focus: true
    padding: 22
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.45) }
    background: Rectangle { color: Theme.raised; radius: Theme.rWindow; border.color: Theme.line }

    contentItem: ColumnLayout {
        spacing: 14

        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Text { textFormat: Text.PlainText; text: qsTr("Duvar kâğıdı yap"); font.pixelSize: Theme.fsLead + 1; font.weight: Font.DemiBold; color: Theme.text }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: FileOps.baseName(dlg.path) + (dlg.img.width ? "   " + dlg.img.width + " × " + dlg.img.height : "")
                    elide: Text.ElideMiddle
                    font.pixelSize: Theme.fsSmall
                    color: Theme.dim
                }
            }
            Segmented {
                accessibleName: qsTr("Doldurma biçimi")
                options: [{ value: "crop", label: qsTr("Doldur") }, { value: "fit", label: qsTr("Sığdır") }, { value: "stretch", label: qsTr("Uzat") },
                          { value: "center", label: qsTr("Ortala") }, { value: "tile", label: qsTr("Döşe") }]
                value: dlg.fill
                onPicked: (v) => dlg.fill = v
            }
        }

        Text {
            textFormat: Text.PlainText
            text: qsTr("Masaüstü: uygulamak istediğiniz monitörlere tıklayın")
            font.pixelSize: Theme.fsSmall
            color: Theme.faint
        }

        // monitörler, gerçek konumlarıyla
        Item {
            id: stage
            Layout.fillWidth: true
            Layout.preferredHeight: 220
            readonly property real k: Math.min((width - 20) / dlg.spanW, (height - 10) / dlg.spanH)
            readonly property real ox: (width - dlg.spanW * k) / 2
            Repeater {
                model: dlg.screens
                delegate: Item {
                    id: mon
                    required property var modelData
                    readonly property bool on: dlg.picked[modelData.index] === true
                    readonly property bool lowRes: dlg.img.width > 0 && (dlg.img.width < modelData.width * 0.75 || dlg.img.height < modelData.height * 0.75)
                    x: stage.ox + (modelData.x - dlg.minX) * stage.k + 5
                    y: (modelData.y - dlg.minY) * stage.k
                    width: modelData.width * stage.k - 10
                    height: modelData.height * stage.k
                    Rectangle {
                        id: bezel
                        anchors.fill: parent
                        radius: 8
                        color: Theme.wallpaperMonitorBg
                        border.width: mon.on ? 3 : 1
                        border.color: mon.on ? Theme.accent : Theme.line
                        Image {
                            anchors.fill: parent
                            anchors.margins: 5
                            source: mon.on ? dlg.src : ""
                            fillMode: dlg.fillMode(dlg.fill)
                            sourceSize: Qt.size(640, 640)
                            asynchronous: true
                            clip: true
                        }
                        Rectangle {
                            anchors.fill: parent
                            anchors.margins: 5
                            visible: !mon.on
                            color: Theme.wallpaperCardBg
                            Text { textFormat: Text.PlainText; anchors.centerIn: parent; text: qsTr("Değişmeyecek"); color: Theme.wallpaperSubtext; font.pixelSize: Theme.fsSmall }
                        }
                    }
                    Rectangle {
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 10
                        width: 22; height: 22; radius: 11
                        color: mon.on ? Theme.accent : Qt.rgba(0, 0, 0, 0.5)
                        border.color: "white"
                        border.width: mon.on ? 0 : 1.5
                        Text { textFormat: Text.PlainText; anchors.centerIn: parent; visible: mon.on; text: "✓"; color: Theme.onAccent; font.bold: true; font.pixelSize: 12 }
                    }
                    Column {
                        anchors.top: parent.bottom
                        anchors.topMargin: 6
                        anchors.horizontalCenter: parent.horizontalCenter
                        spacing: 1
                        Text {
                            textFormat: Text.PlainText
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: mon.modelData.label + (mon.modelData.primary ? qsTr("  (birincil)") : "")
                            font.pixelSize: Theme.fsSmall
                            font.weight: mon.on ? Font.DemiBold : Font.Normal
                            color: mon.on ? Theme.text : Theme.dim
                        }
                        Text {
                            textFormat: Text.PlainText
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: mon.lowRes ? qsTr("Resim bu ekrandan küçük, bulanık görünebilir") : mon.modelData.width + " × " + mon.modelData.height
                            font.pixelSize: 11
                            color: mon.lowRes ? Theme.gitModified : Theme.faint
                        }
                    }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: dlg.toggle(mon.modelData.index) }
                }
            }
        }

        Item { Layout.preferredHeight: 30 }

        // kilit ekranı
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 92
            radius: Theme.rCard
            color: Theme.field
            border.color: dlg.lock ? Theme.accent : "transparent"
            border.width: 2
            RowLayout {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 14
                Rectangle {
                    Layout.preferredWidth: 120
                    Layout.preferredHeight: 68
                    radius: 6
                    color: Theme.wallpaperMonitorBg
                    clip: true
                    Image {
                        anchors.fill: parent
                        source: dlg.lock ? dlg.src : ""
                        fillMode: dlg.fillMode(dlg.fill)
                        sourceSize: Qt.size(320, 320)
                        asynchronous: true
                        opacity: 0.85
                    }
                    Text { textFormat: Text.PlainText; anchors.centerIn: parent; text: Qt.formatTime(new Date(), "HH:mm"); color: Theme.wallpaperClock; font.pixelSize: 20; font.weight: Font.Light; style: Text.Raised; styleColor: Theme.wallpaperClockShadow }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    Text { textFormat: Text.PlainText; text: qsTr("Kilit ekranı"); font.pixelSize: Theme.fs; font.weight: Font.DemiBold; color: Theme.text }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: qsTr("Bilgisayarı kilitlediğinizde ve oturum açarken görünür. Tüm monitörlerde aynıdır.")
                        font.pixelSize: Theme.fsSmall
                        color: Theme.dim
                    }
                }
                PCheckBox { checked: dlg.lock; text: ""; onToggled: dlg.lock = checked }
            }
            MouseArea { anchors.fill: parent; z: -1; cursorShape: Qt.PointingHandCursor; onClicked: dlg.lock = !dlg.lock }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: qsTr("Resmin bir kopyası duvar kâğıtları klasörüne alınır; özgün dosyayı silseniz de duvar kâğıdı kalır. Ctrl+Z ile geri alabilirsiniz.")
                font.pixelSize: 11
                color: Theme.faint
            }
            PButton { text: qsTr("Vazgeç"); onClicked: dlg.close() }
            PButton {
                primary: true
                enabled: dlg.pickedCount > 0 || dlg.lock
                text: dlg.pickedCount === 0 && dlg.lock ? qsTr("Kilit ekranına uygula")
                    : dlg.lock ? qsTr("Masaüstüne ve kilit ekranına uygula") : qsTr("Masaüstüne uygula")
                onClicked: dlg.apply()
            }
        }
    }
}
