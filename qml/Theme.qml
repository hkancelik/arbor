pragma Singleton
import QtQuick

// Renkler sistem paletinden türetilir: Plasma'nın açık/koyu şeması ve vurgu rengi izlenir.
QtObject {
    id: t

    property SystemPalette pal: SystemPalette { colorGroup: SystemPalette.Active }

    readonly property bool dark: (pal.window.r * 0.299 + pal.window.g * 0.587 + pal.window.b * 0.114) < 0.5
    readonly property color accent: pal.highlight
    readonly property color onAccent: pal.highlightedText

    readonly property color canvas:  dark ? "#0E1117" : "#FFFFFF"
    readonly property color sidebar: dark ? "#161B26" : "#EEF1F8"
    readonly property color raised:  dark ? "#1C2230" : "#FFFFFF"
    readonly property color field:   dark ? "#171C28" : "#E6EAF4"
    readonly property color line:    dark ? "#222938" : "#DCE1EE"
    readonly property color text:    dark ? "#EDEFF5" : "#171B26"
    readonly property color dim:     dark ? "#A0A7B8" : "#59627A"
    readonly property color faint:   dark ? "#6D7487" : "#8F97AB"
    readonly property color danger:  dark ? "#F07B7E" : "#C2383E"
    readonly property color hover:   dark ? Qt.rgba(1, 1, 1, 0.055) : Qt.rgba(0, 0, 0, 0.045)
    readonly property color press:   dark ? Qt.rgba(1, 1, 1, 0.10) : Qt.rgba(0, 0, 0, 0.085)

    function tint(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }

    readonly property color selection: tint(accent, dark ? 0.38 : 0.20)
    readonly property color selectionEdge: tint(accent, dark ? 0.55 : 0.45)
    readonly property color gitModified: dark ? "#E3B341" : "#B7791F"
    readonly property color gitNew: dark ? "#57C785" : "#2F855A"
    readonly property color gitStaged: accent
    readonly property color gitConflict: danger
    function gitColor(s) {
        return s === "modified" ? gitModified : s === "new" ? gitNew : s === "staged" ? gitStaged
             : s === "conflict" ? gitConflict : "transparent"
    }
    function gitLabel(s) {
        return s === "modified" ? qsTr("Değişti") : s === "new" ? qsTr("Yeni, izlenmiyor") : s === "staged" ? qsTr("Hazırlandı")
             : s === "conflict" ? qsTr("Çakışma") : s === "ignored" ? qsTr("Yok sayılıyor") : ""
    }
    readonly property color shadow: dark ? Qt.rgba(0, 0, 0, 0.45) : Qt.rgba(0.1, 0.12, 0.2, 0.16)

    // disk kullanımı grafiği: dosya türü renkleri (dataviz doğrulayıcısından geçen kategorik basamaklar; koyu için ayrı basamak)
    readonly property var usageColors: dark
        ? { image: "#3987e5", video: "#d95926", audio: "#199e70", doc: "#c98500", archive: "#d55181", other: "#898781" }
        : { image: "#2a78d6", video: "#eb6834", audio: "#1baf7a", doc: "#eda100", archive: "#e87ba4", other: "#898781" }
    function usageColor(c) { return usageColors[c] || usageColors.other }
    function usageLabel(c) {
        return c === "image" ? qsTr("Resim") : c === "video" ? qsTr("Video") : c === "audio" ? qsTr("Ses")
             : c === "doc" ? qsTr("Belge") : c === "archive" ? qsTr("Arşiv") : qsTr("Diğer")
    }

    readonly property int rWindow: 20
    readonly property int rCard: 16
    readonly property int rControl: 12

    readonly property int fsSmall: 12
    readonly property int fs: 13
    readonly property int fsLead: 15
    readonly property int fsTitle: 21

    readonly property int fast: 110
    readonly property int normal: 180
}
