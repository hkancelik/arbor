import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Shapes
import Arbor

// Ayarlar (Ctrl+,): cam yaprak; solda kategori listesi, sağda seçili kategorinin sayfası.
// Görünüm değerleri Main.qml'deki `prefs` (ui) nesnesinde, diğerleri arka uçtaki Config'te durur; değişiklik hemen uygulanır.
Popup {
    id: dlg
    required property var ui
    property string currentPath: ""
    // seçili kategori (categories dizisindeki sıra)
    property int page: 0
    // yaprak yer paylaşımında yaşar (içeriğin atası değil); arkası ana içerik olduğundan bulanıklık açılabilir
    property Item backdrop: ApplicationWindow.window ? ApplicationWindow.window.contentItem : null
    readonly property var categories: [qsTr("Genel"), qsTr("Tasarım"), qsTr("Görünüm"), qsTr("Onaylar"), qsTr("Çöp"), qsTr("Terminal")]

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(780, parent.width - 60)
    height: Math.min(560, parent.height - 60)
    modal: true
    focus: true
    padding: 0
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    // açılışta odak birincil düğmede: Enter kapatır, Tab ayarlar arasında gezer
    onOpened: closeBtn.forceActiveFocus()
    Overlay.modal: Rectangle { color: Theme.scrim }
    background: GlassPanel {
        radius: 22
        fill: Theme.menuFill
        backdrop: dlg.backdrop
    }

    component Heading: Text {
        textFormat: Text.PlainText
        Layout.topMargin: 6
        font.pixelSize: Theme.fsLead
        font.weight: Font.DemiBold
        color: Theme.text
    }
    component Label: Text {
        textFormat: Text.PlainText
        font.pixelSize: Theme.fsSmall
        font.weight: Font.DemiBold
        color: Theme.dim
    }
    component Hint: Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        font.pixelSize: Theme.fsSmall
        color: Theme.faint
    }
    // bir kategorinin kaydırılabilir sayfası; içerik doğrudan sütuna yazılır
    component Page: Flickable {
        id: pg
        default property alias body: col.data
        clip: true
        contentHeight: col.implicitHeight + 30
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: PScrollBar {}
        ColumnLayout {
            id: col
            x: 24
            y: 6
            width: pg.width - 48
            spacing: 10
        }
    }
    // cam satır grubundaki tek satır: başlık ve açıklama solda, denetim sağda
    component SettingRow: Item {
        id: sr
        property string title
        property string desc
        property bool first: false
        default property alias control: slot.data
        Layout.fillWidth: true
        implicitHeight: Math.max(srText.implicitHeight, slot.childrenRect.height) + 22
        Rectangle { visible: !sr.first; width: parent.width; height: 1; color: Theme.line }
        ColumnLayout {
            id: srText
            anchors.left: parent.left
            anchors.right: slot.left
            anchors.leftMargin: 14
            anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; wrapMode: Text.Wrap; text: sr.title; font.pixelSize: Theme.fs; color: Theme.text }
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; wrapMode: Text.Wrap; text: sr.desc; visible: text !== ""; font.pixelSize: Theme.fsSmall - 0.5; color: Theme.faint }
        }
        Item {
            id: slot
            anchors.right: parent.right
            anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            width: childrenRect.width
            height: childrenRect.height
        }
    }
    // satırları taşıyan hafif cam kutu
    component RowGroup: Rectangle {
        default property alias rows: grp.data
        Layout.fillWidth: true
        implicitHeight: grp.implicitHeight
        radius: 14
        color: Theme.dark ? Qt.rgba(1, 1, 1, 0.035) : Qt.rgba(1, 1, 1, 0.55)
        border.width: 1
        border.color: Theme.glassEdge
        ColumnLayout { id: grp; width: parent.width; spacing: 0 }
    }
    // tema kartı: o temanın zemini üstünde cam şerit ve iki klasör gövdesi; seçiliyken 2 px halka
    component ThemeCard: AbstractButton {
        id: card
        property string key
        property string title
        property string desc
        readonly property bool on: Config.theme === key
        readonly property var pv: Theme.preview(key)
        objectName: "themeCard_" + key
        function activate() { Config.setTheme(key) }
        onClicked: activate()
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        implicitHeight: 6 + 96 + 46
        hoverEnabled: true
        focusPolicy: Qt.TabFocus
        background: Item {
            Rectangle {
                anchors.fill: parent
                radius: 16
                color: card.hovered ? Theme.hover : Theme.dark ? Qt.rgba(1, 1, 1, 0.03) : Qt.rgba(1, 1, 1, 0.5)
                border.width: card.on ? 0 : 1
                border.color: Theme.glassEdge
                Behavior on color { ColorAnimation { duration: Theme.dur(Theme.fast) } }
            }
            Rectangle {
                visible: card.on || card.visualFocus
                anchors.fill: parent
                anchors.margins: -2
                radius: 18
                color: "transparent"
                border.width: 2
                border.color: card.on ? Theme.ring : Theme.focus
            }
        }
        contentItem: Item {
            Rectangle {
                id: pvBox
                x: -card.leftPadding + 6
                y: -card.topPadding + 6
                width: card.width - 12
                height: 96
                radius: 11
                color: card.pv.canvas
                clip: true
                // üstten zemin ışıltısı
                Rectangle {
                    anchors.fill: parent
                    radius: 11
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: card.pv.glow }
                        GradientStop { position: 0.7; color: Theme.tint(card.pv.glow, 0) }
                    }
                }
                // kenar çubuğu gibi cam levha şeridi
                Rectangle {
                    x: 6; y: 6
                    width: 30
                    height: parent.height - 12
                    radius: 7
                    color: card.pv.glassFill
                    border.width: 1
                    border.color: card.pv.glassEdge
                    Rectangle { x: 4; y: 1; width: parent.width - 8; height: 1; color: card.pv.glassHi }
                }
                Row {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.horizontalCenterOffset: 18
                    spacing: 8
                    Repeater {
                        model: 2
                        delegate: Item {
                            width: 46; height: 38
                            // sekme ve gövde: klasör sezdiren iki tema renkli dikdörtgen
                            Rectangle { x: 2; y: 0; width: 18; height: 8; radius: 3; color: card.pv.body1 }
                            Rectangle {
                                y: 4
                                width: parent.width
                                height: parent.height - 4
                                radius: 7
                                gradient: Gradient {
                                    GradientStop { position: 0.0; color: card.pv.body1 }
                                    GradientStop { position: 1.0; color: card.pv.body2 }
                                }
                                Rectangle { x: 5; y: 1; width: parent.width - 10; height: 1; color: Qt.rgba(1, 1, 1, 0.22) }
                            }
                        }
                    }
                }
            }
            // ad ve açıklama iki satır: dar kartta "Koyu, renkli" kesilmesin
            Column {
                anchors.left: pvBox.left
                anchors.right: radio.left
                anchors.leftMargin: 6
                anchors.rightMargin: 6
                anchors.top: pvBox.bottom
                anchors.topMargin: 7
                spacing: 1
                Text { textFormat: Text.PlainText; width: parent.width; elide: Text.ElideRight; text: card.title; font.pixelSize: Theme.fs; font.weight: Font.DemiBold; color: Theme.text }
                Text { textFormat: Text.PlainText; width: parent.width; elide: Text.ElideRight; text: card.desc; font.pixelSize: Theme.fsSmall - 1; color: Theme.faint }
            }
            // seçim düğmesi: seçiliyken kalın halka
            Rectangle {
                id: radio
                anchors.right: pvBox.right
                anchors.rightMargin: 4
                anchors.top: pvBox.bottom
                anchors.topMargin: 14
                width: 16; height: 16; radius: 8
                color: "transparent"
                border.width: card.on ? 5 : 1.5
                border.color: card.on ? Theme.ring : Theme.faint
            }
        }
    }
    // cam rengi bilyesi (24 px); seçiliyken 3 px dışında 2 px halka. Düğme hapla aynı boyda (28): Flow üstten hizalar
    component Marble: AbstractButton {
        id: mb
        property string name
        property color hex
        property string label
        readonly property bool on: Config.glassColor === name
        function activate() { Config.setGlassColor(name) }
        onClicked: activate()
        implicitWidth: 28
        implicitHeight: 28
        hoverEnabled: true
        focusPolicy: Qt.TabFocus
        PToolTip { visible: mb.hovered; text: mb.label }
        background: Item {
            Item {
                width: 24; height: 24
                anchors.centerIn: parent
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: -5
                    radius: width / 2
                    color: "transparent"
                    border.width: 2
                    border.color: mb.on ? Theme.ring : Theme.focus
                    visible: mb.on || mb.visualFocus
                }
                Item {
                    anchors.fill: parent
                    scale: mb.hovered ? 1.08 : 1
                    Behavior on scale { NumberAnimation { duration: Theme.dur(Theme.fast) } }
                    Rectangle { anchors.fill: parent; radius: 12; color: mb.hex }
                    // cam parıltısı üstte, gölge altta; ayrı katman, çünkü gradient aynı dikdörtgenin rengini ezer
                    Rectangle {
                        anchors.fill: parent
                        radius: 12
                        border.width: 1
                        border.color: Qt.rgba(1, 1, 1, 0.18)
                        gradient: Gradient {
                            GradientStop { position: 0.0; color: Qt.rgba(1, 1, 1, 0.35) }
                            GradientStop { position: 0.45; color: Qt.rgba(1, 1, 1, 0) }
                            GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.28) }
                        }
                    }
                }
            }
        }
    }

    contentItem: RowLayout {
        spacing: 0

        // ---- kategori listesi ----
        Item {
            Layout.preferredWidth: 170
            Layout.fillHeight: true
            Column {
                anchors.fill: parent
                anchors.topMargin: 18
                anchors.leftMargin: 8
                anchors.rightMargin: 8
                spacing: 0
                Text {
                    textFormat: Text.PlainText
                    leftPadding: 10
                    bottomPadding: 14
                    text: qsTr("Ayarlar")
                    font.pixelSize: Theme.fsLead + 2
                    font.weight: Font.DemiBold
                    color: Theme.text
                }
                Column {
                    objectName: "settingsNav"
                    width: parent.width
                    spacing: 1
                    Repeater {
                        model: dlg.categories
                        delegate: AbstractButton {
                            id: nav
                            required property int index
                            required property string modelData
                            readonly property string label: modelData
                            readonly property bool on: dlg.page === index
                            function activate() { dlg.page = index }
                            onClicked: activate()
                            width: parent.width
                            implicitHeight: 32
                            hoverEnabled: true
                            focusPolicy: Qt.TabFocus
                            // seçili kategori: cam hap (dolgu ve 1 px üst ışık)
                            background: Rectangle {
                                radius: 10
                                color: nav.on ? Theme.rowSel : nav.hovered ? Theme.hover : "transparent"
                                border.width: nav.visualFocus ? 2 : 0
                                border.color: Theme.focus
                                Behavior on color { ColorAnimation { duration: Theme.dur(Theme.fast) } }
                                Rectangle { visible: nav.on; x: 6; y: 1; width: parent.width - 12; height: 1; color: Theme.glassHi }
                            }
                            contentItem: Text {
                                textFormat: Text.PlainText
                                leftPadding: 10
                                text: nav.label
                                verticalAlignment: Text.AlignVCenter
                                font.pixelSize: Theme.fs
                                font.weight: nav.on ? Font.DemiBold : Font.Normal
                                color: nav.on ? Theme.text : Theme.dim
                            }
                        }
                    }
                }
            }
        }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: Theme.line }

        // ---- seçili kategorinin sayfası ----
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 16
                Layout.leftMargin: 24
                Layout.rightMargin: 16
                Layout.bottomMargin: 6
                spacing: 8
                Text { textFormat: Text.PlainText; text: dlg.categories[dlg.page]; font.pixelSize: Theme.fsTitle - 2; font.weight: Font.DemiBold; color: Theme.text; elide: Text.ElideRight; Layout.fillWidth: true }
                PButton { text: qsTr("Varsayılana dön"); onClicked: resetAll() }
                PButton { id: closeBtn; text: qsTr("Kapat"); primary: true; onClicked: dlg.close() }
            }

            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: dlg.page

                // Genel
                Page {
                    Heading { text: qsTr("Dil") }
                    Segmented {
                        accessibleName: qsTr("Dil")
                        value: Config.language
                        options: [{ value: "system", label: qsTr("Sistem dili") }].concat(Config.languages().map(function (l) { return { value: l.code, label: l.name } }))
                        onPicked: (v) => Config.setLanguage(v)
                    }

                    Heading { text: qsTr("Açılış") }
                    Label { text: qsTr("Arbor açılınca hangi klasör gösterilsin") }
                    Segmented {
                        accessibleName: qsTr("Arbor açılınca hangi klasör gösterilsin")
                        value: Config.startupMode
                        options: [{ value: "last", label: qsTr("Son kapatılan") }, { value: "home", label: qsTr("Ev klasörü") }, { value: "custom", label: qsTr("Seçtiğim klasör") }]
                        onPicked: (v) => Config.setStartupMode(v)
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: Config.startupMode === "custom"
                        spacing: 8
                        PTextField {
                            id: pathField
                            Layout.fillWidth: true
                            placeholderText: qsTr("~/Belgeler")
                            text: Config.startupPath
                            onEditingFinished: Config.setStartupPath(text)
                        }
                        PButton { text: qsTr("Şu anki klasör"); enabled: dlg.currentPath !== ""; onClicked: { pathField.text = dlg.currentPath; Config.setStartupPath(pathField.text) } }
                    }
                    Hint {
                        visible: Config.startupMode === "custom" && pathField.text !== "" && !FileOps.isDir(pathField.text)
                        text: qsTr("Bu klasör bulunamadı; açılışta son kapatılan klasör ya da ev klasörü kullanılır.")
                        color: Theme.danger
                    }
                    PCheckBox {
                        text: qsTr("Hızlı başlatma (pencere kapanınca arka planda hazır bekle)")
                        checked: Resident.enabled
                        onToggled: Resident.setEnabled(checked)
                    }

                    Heading { text: qsTr("Tarih biçimi") }
                    Segmented {
                        accessibleName: qsTr("Tarih biçimi")
                        value: Config.dateFormat
                        options: [{ value: "relative", label: qsTr("Bugün 14:30") }, { value: "short", label: qsTr("6 Kas 2026 14:30") }, { value: "iso", label: "2026-11-06 14:30" }]
                        onPicked: (v) => Config.setDateFormat(v)
                    }
                }

                // Tasarım
                Page {
                    Heading { text: qsTr("Tema") }
                    Hint { text: qsTr("Plasma'nın açık/koyu ayarından bağımsızdır.") }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.topMargin: 4
                        Layout.bottomMargin: 8
                        Layout.leftMargin: 2
                        Layout.rightMargin: 2
                        spacing: 12
                        ThemeCard { key: "grafit"; title: qsTr("Grafit"); desc: qsTr("Koyu") }
                        ThemeCard { key: "sut"; title: qsTr("Süt"); desc: qsTr("Açık") }
                        ThemeCard { key: "renk"; title: qsTr("Renkli cam"); desc: qsTr("Koyu, renkli") }
                    }

                    // cam rengi yalnızca Renkli cam'da etkili; diğer temalarda gizli
                    ColumnLayout {
                        id: glassColorRow
                        objectName: "glassColorRow"
                        // Plasma hapı + Arbor yeşili + klasör renkleri (prob sayar)
                        readonly property int marbleCount: 1 + glassColors.length
                        // Arbor yeşili backend/prefs.py ARBOR_GREEN; ardından klasör renklerinin on tanesi
                        readonly property var glassColors: [{ name: "arbor", hex: Theme.arborGreen.toString(), label: qsTr("Arbor yeşili") }].concat(FileOps.folderColors())
                        visible: Config.theme === "renk"
                        Layout.fillWidth: true
                        spacing: 10
                        Heading { text: qsTr("Cam rengi") }
                        Hint { text: qsTr("Yalnızca Renkli cam temasında kullanılır. Kendi rengi olan klasörler bundan etkilenmez.") }
                        Flow {
                            Layout.fillWidth: true
                            Layout.leftMargin: 5
                            Layout.topMargin: 4
                            Layout.bottomMargin: 8
                            spacing: 8
                            AbstractButton {
                                id: plasmaPill
                                readonly property bool on: Config.glassColor === "plasma"
                                function activate() { Config.setGlassColor("plasma") }
                                onClicked: activate()
                                implicitHeight: 28
                                implicitWidth: pillRow.implicitWidth + 18
                                hoverEnabled: true
                                focusPolicy: Qt.TabFocus
                                background: Item {
                                    Rectangle {
                                        anchors.fill: parent
                                        anchors.margins: -5
                                        radius: height / 2
                                        color: "transparent"
                                        border.width: 2
                                        border.color: plasmaPill.on ? Theme.ring : Theme.focus
                                        visible: plasmaPill.on || plasmaPill.visualFocus
                                    }
                                    Rectangle {
                                        anchors.fill: parent
                                        radius: height / 2
                                        color: plasmaPill.hovered ? Theme.hover : Theme.field
                                        border.width: 1
                                        border.color: Theme.glassEdge
                                    }
                                }
                                contentItem: Item {
                                    Row {
                                        id: pillRow
                                        x: -plasmaPill.leftPadding + 5
                                        anchors.verticalCenter: parent.verticalCenter
                                        spacing: 8
                                        // sistemin vurgusu ne olursa olsun: renk çemberi
                                        Shape {
                                            width: 18; height: 18
                                            layer.enabled: true
                                            layer.samples: 4
                                            ShapePath {
                                                strokeWidth: -1
                                                fillGradient: ConicalGradient {
                                                    centerX: 9; centerY: 9; angle: 90
                                                    GradientStop { position: 0.0; color: Theme.tagColors[0] }
                                                    GradientStop { position: 0.17; color: Theme.tagColors[1] }
                                                    GradientStop { position: 0.33; color: Theme.tagColors[2] }
                                                    GradientStop { position: 0.5; color: Theme.tagColors[3] }
                                                    GradientStop { position: 0.67; color: Theme.tagColors[4] }
                                                    GradientStop { position: 0.83; color: Theme.tagColors[5] }
                                                    GradientStop { position: 1.0; color: Theme.tagColors[0] }
                                                }
                                                PathAngleArc { centerX: 9; centerY: 9; radiusX: 9; radiusY: 9; startAngle: 0; sweepAngle: 360 }
                                            }
                                        }
                                        Text { textFormat: Text.PlainText; text: qsTr("Plasma vurgu rengi"); anchors.verticalCenter: parent.verticalCenter; font.pixelSize: Theme.fsSmall; color: Theme.text }
                                    }
                                }
                            }
                            Repeater {
                                model: glassColorRow.glassColors
                                delegate: Marble {
                                    required property var modelData
                                    name: modelData.name
                                    hex: modelData.hex
                                    label: modelData.label
                                }
                            }
                        }
                    }

                    Heading { text: qsTr("Cam") }
                    RowGroup {
                        SettingRow {
                            first: true
                            title: qsTr("Klasörün içini camın arkasında göster")
                            desc: qsTr("Belge, fotoğraf ve albüm kapakları klasör simgesinde görünür. Kapalıyken klasör boş cam olarak çizilir.")
                            PSwitch { accessibleName: qsTr("Klasörün içini camın arkasında göster"); checked: Config.showFolderContents; onToggled: Config.setShowFolderContents(checked) }
                        }
                        SettingRow {
                            visible: SystemFolders.available
                            title: qsTr("Klasörleri masaüstünde ve sistemde de Arbor gibi göster")
                            desc: qsTr("Masaüstündeki, Dolphin'deki ve dosya pencerelerindeki klasörler Arbor'un cam klasörü olur; masaüstünde içerik camın arkasında görünür. Klasör dışındaki simgeler mevcut temadan gelir. Açarken masaüstü bir an yenilenebilir; kapatınca her şey eski hâline döner.")
                            PSwitch {
                                id: sysFoldersSwitch
                                accessibleName: qsTr("Klasörleri masaüstünde ve sistemde de Arbor gibi göster")
                                checked: SystemFolders.enabled
                                enabled: !SystemFolders.busy
                                onToggled: SystemFolders.setEnabled(checked)
                                // tıklama bağlamayı koparır; iş bitince (başarısız olsa da) gerçek durum gösterilir
                                Connections {
                                    target: SystemFolders
                                    function onChanged() { sysFoldersSwitch.checked = Qt.binding(function () { return SystemFolders.enabled }) }
                                }
                            }
                        }
                        SettingRow {
                            title: qsTr("Saydamlık")
                            desc: qsTr("“Az” seçilirse cam yüzeyler daha opak olur ve bulanıklık azalır; “Kapalı” bulanıklığı ve gölgeleri tümüyle kapatır. Zayıf ekran kartlarında daha akıcıdır.")
                            Segmented {
                                accessibleName: qsTr("Saydamlık")
                                value: Config.transparency
                                options: [{ value: "off", label: qsTr("Kapalı") }, { value: "low", label: qsTr("Az") }, { value: "normal", label: qsTr("Normal") }, { value: "high", label: qsTr("Çok") }]
                                onPicked: (v) => Config.setTransparency(v)
                            }
                        }
                        SettingRow {
                            title: qsTr("Pencere arka planı ışıltısı")
                            desc: qsTr("Pencerenin üstündeki hafif ışık.")
                            PSwitch { accessibleName: qsTr("Pencere arka planı ışıltısı"); checked: Config.windowGlow; onToggled: Config.setWindowGlow(checked) }
                        }
                    }

                    Heading { text: qsTr("Hareket") }
                    RowGroup {
                        SettingRow {
                            first: true
                            title: qsTr("Hareketleri azalt")
                            desc: qsTr("Seçilen klasörün kalkması, menülerin açılışı ve geçişler kısalır ya da kapanır.")
                            PSwitch { objectName: "reduceMotionSwitch"; accessibleName: qsTr("Hareketleri azalt"); checked: Config.reduceMotion; onToggled: Config.setReduceMotion(checked) }
                        }
                    }
                }

                // Görünüm
                Page {
                    Label { text: qsTr("Görünüm kipi") }
                    Segmented {
                        accessibleName: qsTr("Görünüm kipi")
                        value: dlg.ui.viewMode
                        options: [{ value: "grid", label: qsTr("Izgara") }, { value: "list", label: qsTr("Liste") },
                                  { value: "columns", label: qsTr("Sütunlar") }, { value: "media", label: qsTr("Medya") }]
                        onPicked: (v) => dlg.ui.viewMode = v
                    }
                    Label { text: qsTr("Simge boyutu: %1").arg(dlg.ui.iconSize) }
                    Slider {
                        Layout.fillWidth: true
                        from: 32; to: 192; stepSize: 16; snapMode: Slider.SnapAlways
                        value: dlg.ui.iconSize
                        onMoved: dlg.ui.iconSize = value
                    }
                    Label { text: qsTr("Sıralama") }
                    RowLayout {
                        spacing: 10
                        Segmented {
                            accessibleName: qsTr("Sıralama")
                            value: dlg.ui.sortKey
                            options: [{ value: "name", label: qsTr("Ad") }, { value: "modified", label: qsTr("Tarih") }, { value: "size", label: qsTr("Boyut") }, { value: "kind", label: qsTr("Tür") }]
                            onPicked: (v) => dlg.ui.sortKey = v
                        }
                        Segmented {
                            accessibleName: qsTr("Sıralama yönü")
                            value: dlg.ui.sortAscending ? "asc" : "desc"
                            options: [{ value: "asc", label: qsTr("Artan") }, { value: "desc", label: qsTr("Azalan") }]
                            onPicked: (v) => dlg.ui.sortAscending = v === "asc"
                        }
                    }
                    PCheckBox { text: qsTr("Gizli dosyaları göster"); checked: dlg.ui.showHidden; onToggled: dlg.ui.showHidden = checked }
                    PCheckBox { text: qsTr("Önce klasörler"); checked: dlg.ui.foldersFirst; onToggled: dlg.ui.foldersFirst = checked }
                    PCheckBox { text: qsTr("Gizli dosyalar sonda"); checked: dlg.ui.hiddenLast; onToggled: dlg.ui.hiddenLast = checked }
                    PCheckBox { text: qsTr("Ayrıntı panelini göster"); checked: dlg.ui.previewVisible; onToggled: dlg.ui.previewVisible = checked }
                    PCheckBox { text: qsTr("Her klasörün görünüm ayarlarını ayrı hatırla"); checked: Config.perFolderView; onToggled: Config.setPerFolderView(checked) }
                }

                // Onaylar
                Page {
                    PCheckBox { text: qsTr("Kalıcı silmeden önce sor"); checked: Config.confirmDelete; onToggled: Config.setConfirmDelete(checked) }
                    PCheckBox { text: qsTr("Çöpü boşaltmadan önce sor"); checked: Config.confirmEmptyTrash; onToggled: Config.setConfirmEmptyTrash(checked) }
                    Hint { text: qsTr("Program çalıştırma, başka uygulamadan yapıştırma, git deposu ve üzerine yazma uyarıları güvenlik için her zaman sorulur.") }
                }

                // Çöp
                Page {
                    Label { text: qsTr("Şu kadar günden eski öğeleri otomatik sil") }
                    Segmented {
                        accessibleName: qsTr("Şu kadar günden eski öğeleri otomatik sil")
                        value: Config.trashMaxDays
                        options: [{ value: 0, label: qsTr("Kapalı") }, { value: 7, label: qsTr("7 gün") }, { value: 30, label: qsTr("30 gün") }, { value: 90, label: qsTr("90 gün") }]
                        onPicked: (v) => Config.setTrashMaxDays(v)
                    }
                    Label { text: qsTr("Çöp şu boyutu geçince") }
                    Segmented {
                        accessibleName: qsTr("Çöp şu boyutu geçince")
                        value: Config.trashMaxSizeMB
                        options: [{ value: 0, label: qsTr("Kapalı") }, { value: 1024, label: qsTr("1 GB") }, { value: 5120, label: qsTr("5 GB") }, { value: 10240, label: qsTr("10 GB") }]
                        onPicked: (v) => Config.setTrashMaxSizeMB(v)
                    }
                    Segmented {
                        accessibleName: qsTr("Çöp dolunca yapılacak")
                        visible: Config.trashMaxSizeMB > 0
                        value: Config.trashOverflow
                        options: [{ value: "warn", label: qsTr("Uyar") }, { value: "delete", label: qsTr("En eskiyi sil") }]
                        onPicked: (v) => Config.setTrashOverflow(v)
                    }
                    Hint { text: qsTr("Otomatik silinenler geri getirilemez. Denetim açılışta ve sonra altı saatte bir yapılır; yalnızca ev diskindeki çöp için geçerlidir.") }
                }

                // Terminal
                Page {
                    Label { text: qsTr("Yazı boyutu: %1 px").arg(Config.terminalFont) }
                    Slider {
                        Layout.fillWidth: true
                        from: 8; to: 32; stepSize: 1; snapMode: Slider.SnapAlways
                        value: Config.terminalFont
                        onMoved: Config.setTerminalFont(value)
                    }
                    PCheckBox { text: qsTr("Terminal panelini açılışta göster"); checked: dlg.ui.panelVisible; onToggled: dlg.ui.panelVisible = checked }
                }
            }
        }
    }

    function resetAll() {
        Config.reset()
        ui.viewMode = "grid"; ui.iconSize = 64; ui.showHidden = false; ui.previewVisible = true
        ui.sortKey = "name"; ui.sortAscending = true; ui.foldersFirst = true; ui.hiddenLast = false; ui.panelVisible = false
        Places.clearFolderProps("")
        pathField.text = ""
    }
}
