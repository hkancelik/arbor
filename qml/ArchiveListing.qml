import QtQuick
import QtQuick.Controls.Basic
import Arbor

// Arşivin içeriği, açmadan: üstte özet, altında girintili ağaç. Liste arka planda gelir (Archives);
// yol değişince eski istek iptal edilir ve eski sonuç hemen silinir, hızlı gezinmede bayat liste görünmez.
Item {
    id: al
    property string path: ""
    property bool active: true
    property bool compact: false          // ayrıntı paneli: küçük yazı, sınırlı yükseklik
    property int maxListHeight: compact ? 300 : 100000
    property var result: null
    property string token: ""
    readonly property bool loading: token !== "" && result === null
    readonly property int rowHeight: compact ? 20 : 24

    implicitHeight: summary.implicitHeight + (list.count > 0 ? 8 + Math.min(maxListHeight, list.contentHeight) : 0)

    // "a.tar.gz" → "GZ"; adresi bozabilecek karakter taşıyan uzantı etiketsiz kalır
    function extOf(name) {
        var i = name.lastIndexOf(".")
        var ext = i > 0 ? name.substring(i + 1).toUpperCase() : ""
        return /^[A-Z0-9+_-]*$/.test(ext) ? ext : ""
    }

    function stop() {
        if (token) Archives.cancel(token)
        token = ""
        result = null
    }
    function reload() {
        stop()
        if (!active || !path) return
        token = "arsiv-" + Date.now() + "-" + Math.floor(Math.random() * 1e9)
        Archives.request(token, path)
    }
    onPathChanged: { stop(); debounce.restart() }
    onActiveChanged: { stop(); debounce.restart() }
    Component.onDestruction: if (token) Archives.cancel(token)

    // oklarla hızlı gezinirken her arşiv için ayrı süreç başlamasın
    Timer { id: debounce; interval: 120; onTriggered: al.reload() }

    Connections {
        target: Archives
        function onReady(tok, r) { if (tok === al.token) al.result = r }
    }

    function errorText(r) {
        switch (r.error) {
        case "encrypted": return qsTr("Arşiv şifreli: içeriğini görmek için parola gerekiyor")
        case "unsupported": return qsTr("Arşiv okunamadı: biçim tanınmadı ya da arşiv bozuk")
        case "timeout": return qsTr("Arşiv çok büyük ya da çok yavaş okunuyor; içerik listelenemedi")
        case "notool": return qsTr("Arşivi listelemek için bsdtar gerekli")
        case "nosandbox": return qsTr("Arşivi güvenle listelemek için bubblewrap (bwrap) gerekli")
        case "empty": return qsTr("Arşiv boş")
        }
        return qsTr("Arşiv okunamadı") + (r.detail ? " (" + r.detail + ")" : "")
    }
    function summaryText(r) {
        if (!r) return loading ? qsTr("Arşiv okunuyor…") : ""
        if (!r.ok) return errorText(r)
        var parts = [qsTr("%n dosya", "", r.files)]
        if (r.dirs) parts.push(qsTr("%n klasör", "", r.dirs))
        parts.push(qsTr("açılınca %1").arg(r.sizeText))
        if (r.ratio >= 0) parts.push(qsTr("sıkıştırma oranı %%1").arg(r.ratio))
        var s = parts.join(", ")
        if (r.partial) s += "\n" + qsTr("Liste yarıda kesildi; sayılar eksik olabilir")
        if (r.encrypted) s += "\n" + qsTr("Şifreli: dosyaları açarken parola gerekecek")
        return s
    }

    Text {
        id: summary
        objectName: "summary"
        width: parent.width
        textFormat: Text.PlainText
        text: al.summaryText(al.result)
        wrapMode: Text.Wrap
        font.pixelSize: al.compact ? Theme.fsSmall : Theme.fs
        color: al.result && !al.result.ok ? Theme.danger : Theme.dim
    }

    ListView {
        id: list
        anchors.top: summary.bottom
        anchors.topMargin: 8
        width: parent.width
        height: Math.min(al.maxListHeight, parent.height - summary.height - 8)
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: al.result && al.result.ok ? al.result.rows : []
        ScrollBar.vertical: PScrollBar {}
        delegate: Item {
            required property var modelData
            width: list.width
            height: al.rowHeight
            Image {
                id: ic
                x: Math.min(modelData.depth, 12) * (al.compact ? 12 : 16)
                anchors.verticalCenter: parent.verticalCenter
                width: al.compact ? 14 : 16; height: width
                sourceSize: Qt.size(width * 2, height * 2)
                // Arbor'un kendi nesneleri: arşivdeki girdinin türü adının uzantısından (etiket bu boyda çizilmez)
                source: Theme.icon(modelData.isDir ? "arbor-folder::|folder"
                                   : "arbor-file::" + al.extOf(modelData.name) + "|text-x-generic")
            }
            Text {
                textFormat: Text.PlainText
                anchors.left: ic.right
                anchors.leftMargin: 6
                anchors.right: sz.left
                anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                text: modelData.name
                elide: Text.ElideMiddle
                font.pixelSize: al.compact ? Theme.fsSmall : Theme.fs
                color: Theme.text
            }
            Text {
                id: sz
                textFormat: Text.PlainText
                anchors.right: parent.right
                anchors.rightMargin: 10
                anchors.verticalCenter: parent.verticalCenter
                text: modelData.sizeText
                font.pixelSize: Theme.fsSmall
                color: Theme.faint
            }
        }
        footer: Text {
            width: list.width
            height: visible ? al.rowHeight + 4 : 0
            visible: al.result !== null && al.result.ok === true && al.result.more > 0
            verticalAlignment: Text.AlignVCenter
            textFormat: Text.PlainText
            text: al.result && al.result.more > 0 ? qsTr("ve %n öğe daha", "", al.result.more) : ""
            font.pixelSize: Theme.fsSmall
            font.italic: true
            color: Theme.faint
        }
    }
}
