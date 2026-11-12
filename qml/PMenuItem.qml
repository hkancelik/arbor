import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

MenuItem {
    id: it
    property bool danger: false
    // klasör rengi simgesi: "arbor-folder:<tür>:#renk" (backend/foldericons.py PREFIX); renk yoksa "" döner
    readonly property string folderColor: {
        var m = /^arbor-folder:[a-z]*:(#[0-9a-fA-F]{6,8})$/.exec(it.icon.name)
        return m ? m[1] : ""
    }
    readonly property string keysText: action && action.keys !== undefined ? action.keys : ""
    Accessible.role: Accessible.MenuItem
    Accessible.name: text
    Accessible.description: keysText

    height: visible ? implicitHeight : 0
    implicitHeight: 30
    leftPadding: 9
    rightPadding: 10
    hoverEnabled: true

    indicator: null
    arrow: Text {
        textFormat: Text.PlainText
        visible: it.subMenu !== null
        x: it.width - width - 10
        anchors.verticalCenter: parent.verticalCenter
        text: "›"
        color: Theme.dim
        font.pixelSize: 16
    }

    contentItem: RowLayout {
        spacing: 10
        Item {
            Layout.preferredWidth: 16
            Layout.preferredHeight: 16
            // klasör rengi: küçük cam bilye (rengin kendisi "arbor-folder::#hex" adresinde)
            Rectangle {
                objectName: "folderMarble"
                readonly property bool marble: !it.checkable && it.folderColor !== ""
                visible: marble
                anchors.centerIn: parent
                width: 14; height: 14; radius: 7
                color: marble ? it.folderColor : "transparent"
                // parlaklık ayrı katmanda: aynı Rectangle'da gradient rengi ezer, bütün bilyeler aynı görünürdü
                Rectangle {
                    objectName: "marbleSheen"
                    anchors.fill: parent
                    radius: parent.radius
                    border.width: 1
                    border.color: Theme.glassEdge
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: Qt.rgba(1, 1, 1, 0.38) }
                        GradientStop { position: 0.5; color: "transparent" }
                        GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.28) }
                    }
                }
            }
            Image {
                objectName: "iconImage"
                anchors.fill: parent
                visible: !it.checkable && it.icon.name !== "" && it.folderColor === ""
                source: it.icon.name ? Theme.icon(it.icon.name) : ""
                sourceSize: Qt.size(32, 32)
                opacity: it.enabled ? 1 : 0.35
            }
            Rectangle {
                visible: it.checkable
                anchors.centerIn: parent
                width: 14; height: 14; radius: 4
                color: it.checked ? Theme.primary : "transparent"
                border.color: it.checked ? Theme.primary : Theme.faint
                Text {
                    textFormat: Text.PlainText
                    anchors.centerIn: parent
                    visible: it.checked
                    text: "✓"
                    color: Theme.onPrimary
                    font.pixelSize: 10
                    font.bold: true
                }
            }
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: it.text
            elide: Text.ElideRight
            font.pixelSize: Theme.fs
            color: !it.enabled ? Theme.faint : it.danger ? Theme.danger : Theme.text
        }
        Text {
            textFormat: Text.PlainText
            visible: it.keysText !== ""
            text: it.keysText
            font.pixelSize: Theme.fsSmall
            color: Theme.faint
            Layout.rightMargin: it.subMenu ? 12 : 0
        }
    }

    background: Rectangle {
        radius: 8
        color: it.highlighted && it.enabled ? (it.danger ? Theme.tint(Theme.danger, 0.14) : Theme.rowSel) : "transparent"
        // iç ışık: vurgulu satırın üst kenarında 1 px
        Rectangle {
            visible: it.highlighted && it.enabled
            x: 6; y: 1
            width: parent.width - 12
            height: 1
            color: Theme.glassHi
        }
    }
}
