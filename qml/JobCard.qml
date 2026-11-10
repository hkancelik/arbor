import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Window
import Arbor

// Süren bir iş için sağ altta cam ilerleme kartı: iki katmanlı cam klasörler arasında uçan kâğıtlar ve sıvı tüp.
// source: FileOps (kopyalama/taşıma/silme/arşiv) ya da Converter (dönüştürme/birleştirme).
GlassPanel {
    id: card
    objectName: "jobCard"
    property var source: FileOps
    readonly property bool unknown: source !== null && source !== undefined && source.indeterminate === true
    visible: shown
    property bool shown: false
    property bool done: false
    property bool _cancelled: false
    property int lastFiles: 0
    property var _lastInfo: ({})

    readonly property var rawInfo: (source && source.jobInfo) || ({})
    readonly property var info: Object.keys(rawInfo).length > 0 ? rawInfo : _lastInfo
    readonly property string srcDir: String(info.srcDir || "")
    readonly property string srcIcon: String(info.srcIcon || "arbor-folder::")
    readonly property string dstDir: String(info.dstDir || "")
    readonly property string dstIcon: String(info.dstIcon || "arbor-folder::")
    readonly property string targetIcon: String(info.targetIcon || "")
    readonly property bool hasDst: dstDir !== ""
    readonly property bool hasTarget: targetIcon !== ""
    readonly property int filesTotal: Number(info.files || 0)
    readonly property int filesDone: Number(info.filesDone || 0)
    readonly property string verb: String((source && source.jobTitle) || "").split(":")[0]
    readonly property bool papersActive: shown && !done && !Config.reduceMotion
    readonly property int _folderPx: Math.max(64, Math.round(80 * Screen.devicePixelRatio))
    readonly property int _paperPx: Math.max(26, Math.round(26 * Screen.devicePixelRatio))

    width: 380
    height: col.implicitHeight + 32
    radius: 18

    function _layerUrl(dir, icon, layer) {
        return "image://folderlayer/" + encodeURIComponent(dir) + "?"
               + encodeURIComponent(icon || "arbor-folder::") + "&" + layer + "&0@" + Theme.rev
    }

    function _paperIcon(i) {
        var list = card.info.icons || []
        var name = list.length > 0 ? list[i % list.length] : ""
        return Theme.icon(name || "arbor-file:text/plain:")
    }

    onRawInfoChanged: {
        if (rawInfo && Object.keys(rawInfo).length > 0) {
            _lastInfo = rawInfo
            if (rawInfo.files > 0)
                lastFiles = rawInfo.files
        }
    }

    function _handleBusy() {
        if (!card.source)
            return
        if (card.source.busy) {
            doneAnim.stop()
            card._cancelled = false
            card.done = false
            card.opacity = 1
            if (card.rawInfo && card.rawInfo.files > 0)
                card.lastFiles = card.rawInfo.files
            delay.restart()
        } else {
            delay.stop()
            if (card.shown && !card._cancelled) {
                card.done = true
                doneAnim.restart()
            } else {
                doneAnim.stop()
                card.done = false
                card.shown = false
                card.opacity = 1
            }
        }
    }

    onSourceChanged: _handleBusy()
    Component.onCompleted: _handleBusy()

    // kısa işlerde (400 ms altı) kart hiç görünmesin
    Timer {
        id: delay
        interval: 400
        onTriggered: {
            if (card.source && card.source.busy) {
                card.opacity = 1
                card.shown = true
            }
        }
    }

    SequentialAnimation {
        id: doneAnim
        PauseAnimation { duration: Theme.dur(1600) }
        NumberAnimation {
            target: card
            property: "opacity"
            to: 0
            duration: Theme.dur(180)
            easing.type: Easing.OutQuad
        }
        ScriptAction {
            script: {
                card.shown = false
                card.done = false
                card.opacity = 1
            }
        }
    }

    Connections {
        target: card.source
        function onBusyChanged() { card._handleBusy() }
    }

    IconButton {
        id: closeBtn
        objectName: "jobCancelButton"
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.topMargin: 12
        anchors.rightMargin: 12
        z: 5
        implicitWidth: 24
        implicitHeight: 24
        width: 24
        height: 24
        iconSize: 12
        iconName: "window-close"
        tip: qsTr("İptal")
        onClicked: {
            card._cancelled = true
            if (card.source)
                card.source.cancel()
        }
    }

    ColumnLayout {
        id: col
        x: 16
        y: 16
        width: parent.width - 32
        spacing: 0

        Item {
            id: lane
            objectName: "jobLane"
            Layout.fillWidth: true
            height: 126
            implicitHeight: 126

            Image {
                id: srcBack
                objectName: "jobSrcBack"
                x: 10
                y: 34
                z: 1
                width: 80
                height: 80
                asynchronous: true
                cache: true
                sourceSize: Qt.size(card._folderPx, card._folderPx)
                source: card._layerUrl(card.srcDir, card.srcIcon, "back")
            }

            Image {
                id: srcFront
                objectName: "jobSrcFront"
                x: 10
                y: 34
                z: 3
                width: 80
                height: 80
                asynchronous: true
                cache: true
                sourceSize: Qt.size(card._folderPx, card._folderPx)
                source: card._layerUrl(card.srcDir, card.srcIcon, "front")
            }

            Text {
                objectName: "jobSrcName"
                x: 0
                y: 110
                width: 100
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideMiddle
                textFormat: Text.PlainText
                font.pixelSize: 11
                color: Theme.dim
                text: card.srcDir ? (FileOps.baseName(card.srcDir) || "/") : ""
            }

            Repeater {
                model: 3
                delegate: Item {
                    id: paper
                    required property int index
                    objectName: "jobPaper" + index
                    z: 2
                    width: 26
                    height: 26
                    x: 40
                    y: 58
                    rotation: -4
                    visible: card.papersActive

                    readonly property real _sx: (lane.width - 90 - 10) / 248
                    property real _morph: 0

                    function _resetPose() {
                        paper.x = 40
                        paper.y = 58
                        paper.rotation = -4
                        paper.opacity = 1
                        paper._morph = 0
                    }

                    onVisibleChanged: {
                        firstDelay.stop()
                        loopAnim.stop()
                        _resetPose()
                        if (visible) {
                            if (paper.index === 0) {
                                loopAnim.restart()
                            } else {
                                paper.opacity = 0
                                firstDelay.restart()
                            }
                        }
                    }
                    Component.onCompleted: {
                        if (visible) {
                            if (paper.index === 0) {
                                loopAnim.restart()
                            } else {
                                paper.opacity = 0
                                firstDelay.restart()
                            }
                        }
                    }

                    Image {
                        anchors.fill: parent
                        sourceSize: Qt.size(card._paperPx, card._paperPx)
                        source: card._paperIcon(paper.index)
                        opacity: card.hasTarget ? (1 - paper._morph) : 1
                    }

                    Loader {
                        anchors.fill: parent
                        active: card.hasTarget
                        sourceComponent: Image {
                            objectName: "jobPaperTarget" + paper.index
                            anchors.fill: parent
                            sourceSize: Qt.size(card._paperPx, card._paperPx)
                            source: Theme.icon(card.targetIcon)
                            opacity: paper._morph
                        }
                    }

                    SequentialAnimation {
                        id: firstDelay
                        PauseAnimation { duration: Theme.dur(paper.index * 900) }
                        ScriptAction { script: if (paper.visible) loopAnim.restart() }
                    }

                    SequentialAnimation {
                        id: loopAnim
                        objectName: "jobPaperLoop" + paper.index
                        loops: Animation.Infinite

                        ScriptAction { script: paper._resetPose() }

                        // 0% → 16% (432 ms): (0,0,-4°) → (0,-44,-8°)
                        ParallelAnimation {
                            NumberAnimation {
                                target: paper; property: "x"; to: 40
                                duration: Theme.dur(432)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                            NumberAnimation {
                                target: paper; property: "y"; to: 58 - 44
                                duration: Theme.dur(432)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                            NumberAnimation {
                                target: paper; property: "rotation"; to: -8
                                duration: Theme.dur(432)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                        }

                        // 16% → 52% (972 ms): (0,-44,-8°) → (130,-62,4°); silmede söner, dönüştürmede %40'ta başlar
                        ParallelAnimation {
                            NumberAnimation {
                                target: paper; property: "x"; to: 40 + 130 * paper._sx
                                duration: Theme.dur(972)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                            NumberAnimation {
                                target: paper; property: "y"; to: 58 - 62
                                duration: Theme.dur(972)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                            NumberAnimation {
                                target: paper; property: "rotation"; to: 4
                                duration: Theme.dur(972)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                            NumberAnimation {
                                target: paper; property: "opacity"; to: card.hasDst ? 1 : 0
                                duration: Theme.dur(972)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                            SequentialAnimation {
                                PauseAnimation { duration: Theme.dur(648) }
                                NumberAnimation {
                                    target: paper; property: "_morph"; to: card.hasTarget ? 0.6 : 0
                                    duration: Theme.dur(324)
                                }
                            }
                        }

                        // 52% → 82% (810 ms): (130,-62,4°) → (258,-42,10°); dönüştürmede %60'ta tamamlanır
                        ParallelAnimation {
                            NumberAnimation {
                                target: paper; property: "x"; to: 40 + 258 * paper._sx
                                duration: Theme.dur(810)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                            NumberAnimation {
                                target: paper; property: "y"; to: 58 - 42
                                duration: Theme.dur(810)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                            NumberAnimation {
                                target: paper; property: "rotation"; to: 10
                                duration: Theme.dur(810)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                            SequentialAnimation {
                                NumberAnimation {
                                    target: paper; property: "_morph"; to: card.hasTarget ? 1.0 : 0
                                    duration: Theme.dur(216)
                                }
                                PauseAnimation { duration: Theme.dur(594) }
                            }
                        }

                        // 82% → 100% (486 ms): (258,-42,10°) → (258,4,6°)
                        ParallelAnimation {
                            NumberAnimation {
                                target: paper; property: "x"; to: 40 + 258 * paper._sx
                                duration: Theme.dur(486)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                            NumberAnimation {
                                target: paper; property: "y"; to: 58 + 4
                                duration: Theme.dur(486)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                            NumberAnimation {
                                target: paper; property: "rotation"; to: 6
                                duration: Theme.dur(486)
                                easing.type: Easing.BezierSpline; easing.bezierCurve: [0.4, 0, 0.3, 1, 1, 1]
                            }
                        }
                    }
                }
            }

            Image {
                id: dstBack
                objectName: "jobDstBack"
                visible: card.hasDst
                x: lane.width - 90
                y: 34
                z: 1
                width: 80
                height: 80
                asynchronous: true
                cache: true
                sourceSize: Qt.size(card._folderPx, card._folderPx)
                source: card.hasDst ? card._layerUrl(card.dstDir, card.dstIcon, "back") : ""
            }

            Image {
                id: dstFront
                objectName: "jobDstFront"
                visible: card.hasDst
                x: lane.width - 90
                y: 34
                z: 3
                width: 80
                height: 80
                asynchronous: true
                cache: true
                sourceSize: Qt.size(card._folderPx, card._folderPx)
                source: card.hasDst ? card._layerUrl(card.dstDir, card.dstIcon, "front") : ""
            }

            Text {
                objectName: "jobDstName"
                visible: card.hasDst
                x: lane.width - 100
                y: 110
                width: 100
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideMiddle
                textFormat: Text.PlainText
                font.pixelSize: 11
                color: Theme.dim
                text: card.dstDir ? (FileOps.baseName(card.dstDir) || "/") : ""
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 4
            Text {
                id: titleLabel
                objectName: "jobTitleText"
                Layout.fillWidth: true
                textFormat: Text.PlainText
                font.pixelSize: Theme.fsSmall
                font.weight: Font.DemiBold
                font.features: ({ "tnum": 1 })
                color: Theme.text
                elide: Text.ElideRight
                text: card.done ? qsTr("Tamamlandı · %n dosya", "", card.lastFiles)
                                : qsTr("%1 · %2 / %3 dosya").arg(card.verb).arg(card.filesDone).arg(card.filesTotal)
            }
            Text {
                id: etaLabel
                objectName: "jobEtaText"
                textFormat: Text.PlainText
                font.pixelSize: Theme.fsSmall
                font.features: ({ "tnum": 1 })
                color: Theme.dim
                text: card.done ? "" : String(card.info.etaText || "")
            }
        }

        LiquidBar {
            id: tube
            Layout.fillWidth: true
            Layout.topMargin: 10
            height: 14
            implicitHeight: 14
            glow: true
            animated: card.shown && !Config.reduceMotion
            value: card.done ? 1.0 : (card.unknown ? 0 : (card.source ? card.source.progress : 0))
        }

        RowLayout {
            id: bottomRow
            objectName: "jobBottomRow"
            Layout.fillWidth: true
            Layout.topMargin: 8
            visible: sizeLabel.text !== "" || speedLabel.text !== ""
            Text {
                id: sizeLabel
                objectName: "jobSizeText"
                Layout.fillWidth: true
                textFormat: Text.PlainText
                font.pixelSize: Theme.fsSmall
                font.features: ({ "tnum": 1 })
                color: Theme.dim
                elide: Text.ElideRight
                text: String(card.info.sizeText || "")
            }
            Text {
                id: speedLabel
                objectName: "jobSpeedText"
                textFormat: Text.PlainText
                font.pixelSize: Theme.fsSmall
                font.features: ({ "tnum": 1 })
                color: Theme.dim
                text: card.done ? "" : String(card.info.speedText || "")
            }
        }
    }
}
