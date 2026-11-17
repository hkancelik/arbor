import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Arbor

// Dosya ve klasör izinlerini (rwx, çalıştırılabilirlik, alt klasörlere özyinelemeli uygulama) düzenler.
Popup {
    id: dlg
    objectName: "permsDialog"
    property Item backdrop: ApplicationWindow.window ? ApplicationWindow.window.contentItem : null

    property var paths: []
    property var info: ({})
    property int origMode: 0
    property int ownerBits: 0
    property int groupBits: 0
    property int otherBits: 0
    property bool recursive: false
    property bool canEdit: false
    property bool hasDir: false

    function start(p) {
        var list = p || []
        if (!list.length) return
        var inf = FileOps.info(list[0])
        if (!inf.path) return
        paths = list
        info = inf
        var m = inf.mode !== undefined ? inf.mode : 0
        origMode = m & 511
        ownerBits = (m >> 6) & 7
        groupBits = (m >> 3) & 7
        otherBits = m & 7
        recursive = false
        hasDir = list.some(function (x) { return FileOps.isDir(x) })
        canEdit = list.every(function (x) { return FileOps.info(x).canChmod === true })
        open()
    }

    function computedMode() {
        return ((ownerBits & 7) << 6) | ((groupBits & 7) << 3) | (otherBits & 7)
    }

    function _triad(bits) {
        return ((bits & 4) ? "r" : "-") + ((bits & 2) ? "w" : "-") + ((bits & 1) ? "x" : "-")
    }

    function symbolic() {
        var m = computedMode()
        return _triad((m >> 6) & 7) + _triad((m >> 3) & 7) + _triad(m & 7)
    }

    function octalStr() {
        var m = computedMode()
        return String((m >> 6) & 7) + String((m >> 3) & 7) + String(m & 7)
    }

    function getBits(who) {
        return who === "owner" ? ownerBits : who === "group" ? groupBits : otherBits
    }

    function setBit(who, bit, on) {
        var cur = getBits(who)
        var next = on ? (cur | bit) : (cur & ~bit)
        if (who === "owner") ownerBits = next
        else if (who === "group") groupBits = next
        else otherBits = next
    }

    function apply() {
        if (!dlg.canEdit) return
        FileOps.setPermissions(dlg.paths, dlg.computedMode(), dlg.recursive && dlg.hasDir)
        dlg.close()
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(460, parent.width - 40)
    modal: true
    focus: true
    padding: 22
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    Overlay.modal: Rectangle { color: Theme.scrim }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.dur(120) } }
    onOpened: (applyBtn.enabled ? applyBtn : (dlg.canEdit ? ownerReadBox : cancelBtn)).forceActiveFocus()
    background: GlassPanel {
        radius: 22
        fill: Theme.menuFill
        backdrop: dlg.backdrop
    }

    component ColHead: Text {
        textFormat: Text.PlainText
        Layout.preferredWidth: 74
        horizontalAlignment: Text.AlignHCenter
        font.pixelSize: Theme.fsSmall
        font.weight: Font.DemiBold
        color: Theme.dim
    }

    component PermBox: Item {
        property string who
        property int bit
        property string boxName
        property string a11yName
        property alias box: cb
        Layout.preferredWidth: 74
        implicitHeight: 28
        PCheckBox {
            id: cb
            objectName: parent.boxName
            anchors.centerIn: parent
            text: ""
            Accessible.name: parent.a11yName
            enabled: dlg.canEdit
            checked: (dlg.getBits(parent.who) & parent.bit) !== 0
            onToggled: dlg.setBit(parent.who, parent.bit, checked)
        }
    }

    contentItem: ColumnLayout {
        spacing: 14
        Keys.onEscapePressed: dlg.close()
        Keys.onReturnPressed: (e) => {
            if (cancelBtn.activeFocus) dlg.close()
            else if (applyBtn.enabled) dlg.apply()
            else e.accepted = false
        }
        Keys.onEnterPressed: (e) => {
            if (cancelBtn.activeFocus) dlg.close()
            else if (applyBtn.enabled) dlg.apply()
            else e.accepted = false
        }

        // ---- başlık ----
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: dlg.paths.length > 1 ? qsTr("%n öğenin izinleri", "", dlg.paths.length) : (dlg.info.name || "")
                    elide: Text.ElideMiddle
                    font.pixelSize: Theme.fsLead + 1
                    font.weight: Font.DemiBold
                    color: Theme.text
                }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    visible: text !== ""
                    text: dlg.paths.length > 1 ? qsTr("Seçili tüm öğelere aynı izinler uygulanır")
                        : (dlg.info.owner ? qsTr("Sahibi: %1").arg(dlg.info.owner) : "")
                    elide: Text.ElideRight
                    font.pixelSize: Theme.fsSmall
                    color: Theme.dim
                }
            }
            Rectangle {
                radius: 8
                color: Theme.field
                border.width: 1
                border.color: Theme.glassEdge
                implicitWidth: modeSummary.implicitWidth + 16
                implicitHeight: modeSummary.implicitHeight + 10
                Text {
                    id: modeSummary
                    objectName: "permModeSummary"
                    anchors.centerIn: parent
                    textFormat: Text.PlainText
                    text: dlg.octalStr() + " · " + dlg.symbolic()
                    font.family: "monospace"
                    font.pixelSize: Theme.fsSmall
                    color: Theme.dim
                }
            }
        }

        // ---- yetkisiz / sembolik bağ uyarısı ----
        Rectangle {
            visible: !dlg.canEdit
            Layout.fillWidth: true
            implicitHeight: warnLabel.implicitHeight + 16
            radius: Theme.rControl
            color: Theme.tint(Theme.danger, 0.14)
            border.width: 1
            border.color: Theme.tint(Theme.danger, 0.45)
            Text {
                id: warnLabel
                anchors.fill: parent
                anchors.margins: 8
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fsSmall
                color: Theme.danger
                text: qsTr("İzinleri değiştirme yetkiniz yok veya seçili öğe sembolik bağ.")
            }
        }

        // ---- 3×3 izin ızgarası ----
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: permCol.implicitHeight + 16
            radius: 14
            color: Theme.field
            border.width: 1
            border.color: Theme.glassEdge

            ColumnLayout {
                id: permCol
                anchors.fill: parent
                anchors.margins: 8
                spacing: 4

                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 8
                    Layout.rightMargin: 4
                    spacing: 4
                    Item { Layout.fillWidth: true }
                    ColHead { text: qsTr("Okuma") }
                    ColHead { text: qsTr("Yazma") }
                    ColHead { text: qsTr("Çalıştırma") }
                }

                Rectangle { Layout.fillWidth: true; height: 1; color: Theme.line }

                // Sahip
                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 8
                    Layout.rightMargin: 4
                    spacing: 4
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: qsTr("Sahip"); font.pixelSize: Theme.fs; color: Theme.text }
                    PermBox { id: ownerReadCell; who: "owner"; bit: 4; boxName: "perm_owner_r"; a11yName: qsTr("Sahip: Okuma") }
                    PermBox { who: "owner"; bit: 2; boxName: "perm_owner_w"; a11yName: qsTr("Sahip: Yazma") }
                    PermBox { who: "owner"; bit: 1; boxName: "perm_owner_x"; a11yName: qsTr("Sahip: Çalıştırma") }
                }

                Rectangle { Layout.fillWidth: true; height: 1; color: Theme.line }

                // Grup
                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 8
                    Layout.rightMargin: 4
                    spacing: 4
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: qsTr("Grup"); font.pixelSize: Theme.fs; color: Theme.text }
                    PermBox { who: "group"; bit: 4; boxName: "perm_group_r"; a11yName: qsTr("Grup: Okuma") }
                    PermBox { who: "group"; bit: 2; boxName: "perm_group_w"; a11yName: qsTr("Grup: Yazma") }
                    PermBox { who: "group"; bit: 1; boxName: "perm_group_x"; a11yName: qsTr("Grup: Çalıştırma") }
                }

                Rectangle { Layout.fillWidth: true; height: 1; color: Theme.line }

                // Diğerleri
                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 8
                    Layout.rightMargin: 4
                    spacing: 4
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: qsTr("Diğerleri"); font.pixelSize: Theme.fs; color: Theme.text }
                    PermBox { who: "other"; bit: 4; boxName: "perm_other_r"; a11yName: qsTr("Diğerleri: Okuma") }
                    PermBox { who: "other"; bit: 2; boxName: "perm_other_w"; a11yName: qsTr("Diğerleri: Yazma") }
                    PermBox { who: "other"; bit: 1; boxName: "perm_other_x"; a11yName: qsTr("Diğerleri: Çalıştırma") }
                }
            }
        }

        // ---- dosya çalıştırılabilir anahtarı ----
        RowLayout {
            visible: !dlg.hasDir
            Layout.fillWidth: true
            spacing: 12
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: qsTr("Program olarak çalıştırılabilir")
                font.pixelSize: Theme.fs
                color: dlg.canEdit ? Theme.text : Theme.faint
            }
            PSwitch {
                id: execSwitch
                objectName: "execSwitch"
                accessibleName: qsTr("Program olarak çalıştırılabilir")
                enabled: dlg.canEdit
                checked: ((dlg.ownerBits | dlg.groupBits | dlg.otherBits) & 1) !== 0
                onToggled: {
                    if (checked) {
                        dlg.ownerBits = dlg.ownerBits | 1
                    } else {
                        dlg.ownerBits = dlg.ownerBits & ~1
                        dlg.groupBits = dlg.groupBits & ~1
                        dlg.otherBits = dlg.otherBits & ~1
                    }
                }
            }
        }

        // ---- klasör özyinelemeli uygulama ----
        PCheckBox {
            id: recursiveBox
            objectName: "recursiveBox"
            visible: dlg.hasDir
            enabled: dlg.canEdit
            Layout.fillWidth: true
            text: qsTr("Değişiklikleri alt klasörlere ve içeriklerine uygula")
            checked: dlg.recursive
            onToggled: dlg.recursive = checked
        }

        // ---- düğmeler ----
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 4
            spacing: 8
            Item { Layout.fillWidth: true }
            PButton {
                id: cancelBtn
                objectName: "permCancelBtn"
                text: qsTr("Vazgeç")
                onClicked: dlg.close()
            }
            PButton {
                id: applyBtn
                objectName: "permApplyBtn"
                primary: true
                enabled: dlg.canEdit && (dlg.computedMode() !== dlg.origMode || (dlg.recursive && dlg.hasDir) || dlg.paths.length > 1)
                text: qsTr("Uygula")
                onClicked: dlg.apply()
            }
        }
    }

    property alias ownerReadBox: ownerReadCell.box
}
