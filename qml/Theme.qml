pragma Singleton
import QtQuick
import Arbor

// Cam tasarım dilinin renkleri: tema (Grafit, Süt, Renkli cam) Ayarlar'dan seçilir, Plasma'nın şemasından bağımsız.
// Değerler spec 3. bölümdeki tablodan; tabloda olmayanlar aynı ilişkiyi korur:
// Grafit renksiz ve koyu, Süt açık zemin üstünde koyu nesne, Renkli cam koyu zemin üstünde renkli nesne.
QtObject {
    id: t

    readonly property string themeName: Config.theme
    readonly property bool dark: themeName !== "sut"
    // Grafit ve Süt'te nötr, Renkli cam'da cam rengi (Config çözer; sistemin mavisi buraya gelmez)
    readonly property color accent: Config.accentColor

    // "Az" saydamlık daha opak cam ve daha az bulanıklık demek: zayıf ekran kartları için.
    // "Kapalı" bulanıklığı ve gölge efektlerini tümüyle kapatır (GlassPanel hiç doku yakalamaz), yüzeyler düz ve
    // daha da opak çizilir: menü ve iletişim yaprakları tam opak olur, arkasındaki içerik karışmaz
    readonly property bool glassOff: Config.transparency === "off" || Config.transparency === "none"
    readonly property real alphaScale: glassOff ? 2.5 : Config.transparency === "low" ? 1.6 : Config.transparency === "high" ? 0.75 : 1
    readonly property real blur: glassOff ? 0 : Config.transparency === "low" ? 0.5 : Config.transparency === "high" ? 1.3 : 1.0

    function tint(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
    function _w(a) { return Qt.rgba(1, 1, 1, a) }
    function _k(a) { return Qt.rgba(0, 0, 0, a) }
    function _glass(c) { return Qt.rgba(c.r, c.g, c.b, Math.min(1, c.a * alphaScale)) }
    // renkli zemin üstündeki yazı, WCAG karşıtlığına göre (≥ 4.5:1 her renkte sağlanır): beyaz yetiyorsa beyaz,
    // yetmiyorsa koyu yazı (yeşil gibi orta tonlar); arada kalan dar bantta koyu da yetmez, tam siyah kullanılır.
    // backend/design.py on_color ile aynı kural; tests/test_contrast.py ikisini de ölçer
    function _onColor(c) {
        function lin(v) { return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4) }
        function lum(r, g, b) { return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b) }
        var y = lum(c.r, c.g, c.b)
        if (1.05 / (y + 0.05) >= 4.5) return "#FFFFFF"
        var dark = lum(0x0B / 255, 0x1A / 255, 0x08 / 255)
        return (y + 0.05) / (dark + 0.05) >= 4.5 ? "#0B1A08" : "#000000"
    }

    // tema tablosu: belirteçler _c (seçili tema) üzerinden okunur
    readonly property var _t: ({
        grafit: {
            canvas: "#0a0a0b", glow: _w(0.075),
            glassFill: _w(0.04), glassEdge: _w(0.075), glassHi: _w(0.07), glassDrop: _k(0.35),
            menuFill: Qt.rgba(30 / 255, 30 / 255, 34 / 255, 0.72),
            text: "#f3f3f4", dim: "#c6c6ca", faint: "#7d7d84", danger: "#ff7b7b",
            primary: "#f2f2f4", onPrimary: "#111111",
            pillBg: _w(0.16), pillText: "#ffffff", pool: _w(0.34), focus: _w(0.14),
            ring: "#f2f2f4", ringText: "#111111", rowSel: _w(0.09),
            line: _w(0.06), field: _w(0.05), hover: _w(0.055), press: _w(0.10),
            shadow: _k(0.45), scrim: _k(0.45),
            // hazırlanan değişiklik mavi değil camgöbeği-yeşil: vurgu beyaz olduğundan ondan ayrı durmalı
            gitModified: "#e3b341", gitNew: "#57c785", gitStaged: "#5cc8b8",
            liquidTop: "#f4f4f6", liquidBottom: "#a9a9b0"
        },
        sut: {
            canvas: "#f2f2f4", glow: _w(1),
            glassFill: _w(0.62), glassEdge: _k(0.07), glassHi: _w(0.95), glassDrop: Qt.rgba(24 / 255, 24 / 255, 30 / 255, 0.10),
            menuFill: Qt.rgba(250 / 255, 250 / 255, 252 / 255, 0.78),
            text: "#141416", dim: "#3b3b40", faint: "#8a8a91", danger: "#c93131",
            primary: "#18181a", onPrimary: "#ffffff",
            pillBg: "#1c1c1f", pillText: "#ffffff", pool: Qt.rgba(20 / 255, 20 / 255, 30 / 255, 0.34), focus: _k(0.10),
            ring: "#18181a", ringText: "#ffffff", rowSel: _w(0.95),
            line: _k(0.06), field: _w(0.55), hover: _k(0.045), press: _k(0.085),
            shadow: Qt.rgba(0.1, 0.1, 0.12, 0.16), scrim: Qt.rgba(0.08, 0.08, 0.09, 0.28),
            gitModified: "#b7791f", gitNew: "#2f855a", gitStaged: "#1f8f80",
            liquidTop: "#56565c", liquidBottom: "#18181b"
        },
        renk: {
            canvas: "#0c0e0c", glow: tint(accent, 0.13),
            glassFill: _w(0.04), glassEdge: _w(0.075), glassHi: _w(0.07), glassDrop: _k(0.35),
            menuFill: Qt.rgba(30 / 255, 38 / 255, 29 / 255, 0.72),
            text: "#eef3ec", dim: "#c3ccc0", faint: "#7c8779", danger: "#ff8a7a",
            primary: accent, onPrimary: _onColor(accent),
            pillBg: tint(accent, 0.45), pillText: "#ffffff", pool: tint(accent, 0.55), focus: tint(accent, 0.28),
            ring: accent, ringText: _onColor(accent), rowSel: tint(accent, 0.16),
            line: _w(0.06), field: _w(0.05), hover: _w(0.055), press: _w(0.10),
            shadow: _k(0.45), scrim: _k(0.45),
            gitModified: "#e3b341", gitNew: "#57c785", gitStaged: "#5cc8b8",
            liquidTop: Qt.lighter(accent, 1.35), liquidBottom: Qt.darker(accent, 1.45)
        }
    })
    readonly property var _c: _t[themeName] || _t.grafit

    // Ayarlar'daki tema kartları için bir temanın kendi renkleri, etkin temadan bağımsız (hex'ler burada kalsın).
    // Renkli cam'ın vurgusu tablodaki gibi etkin temadan değil, seçili cam renginden gelir.
    // body1/body2: klasör gövdesi (spec 3 malzeme tablosu); Renkli cam'da renk ve renk × 0.55
    function preview(name) {
        var c = _t[name] || _t.grafit
        var a = name === "renk" ? Qt.color(Config.glassAccent) : c.primary
        return {
            canvas: c.canvas, glassFill: c.glassFill, glassEdge: c.glassEdge, glassHi: c.glassHi,
            glow: name === "renk" ? tint(a, 0.13) : c.glow, accent: a,
            body1: name === "renk" ? a : name === "sut" ? "#3a3a3e" : "#2a2a2d",
            body2: name === "renk" ? Qt.rgba(a.r * 0.55, a.g * 0.55, a.b * 0.55, 1) : name === "sut" ? "#1c1c1f" : "#121214"
        }
    }

    // cam
    readonly property color glassFill: _glass(_c.glassFill)
    readonly property color glassEdge: _c.glassEdge
    readonly property color glassHi: _c.glassHi
    readonly property color glassDrop: _c.glassDrop
    readonly property color menuFill: _glass(_c.menuFill)
    readonly property bool glowOn: Config.windowGlow
    readonly property color glowColor: _c.glow

    // zemin ve yüzeyler (eski adlar korunur: kenar çubuğu cam levha, yükseltilmiş yüzey menü yaprağı)
    readonly property color canvas: _c.canvas
    readonly property color sidebar: glassFill
    readonly property color raised: menuFill
    readonly property color field: _c.field
    readonly property color line: _c.line
    readonly property color text: _c.text
    readonly property color dim: _c.dim
    readonly property color faint: _c.faint
    readonly property color danger: _c.danger
    // tehlikeli eylem düğmesinin yazısı (zemin danger): açık kırmızıda koyu, koyu kırmızıda beyaz
    readonly property color dangerText: _onColor(danger)
    readonly property color hover: _c.hover
    readonly property color press: _c.press
    readonly property color shadow: _c.shadow
    readonly property color scrim: _c.scrim

    // seçim ve vurgular
    readonly property color primary: _c.primary
    // "primary" ve "accent" adlı özellikler varken "onPrimary: …" / "onAccent: …" bağlaması QML'de sessizce
    // yok sayılıyor (siyah kalıyordu); bu yüzden bağlama açılışta Qt.binding ile kurulur
    property color onPrimary
    property color onAccent
    Component.onCompleted: {
        t.onPrimary = Qt.binding(function () { return t._c.onPrimary })
        t.onAccent = Qt.binding(function () { return t.onPrimary })
    }
    readonly property color rowSel: _c.rowSel
    readonly property color selection: rowSel
    readonly property color selectionEdge: glassEdge
    readonly property color pillBg: _c.pillBg
    readonly property color pillText: _c.pillText
    readonly property color pool: _c.pool
    readonly property color ring: _c.ring
    readonly property color ringText: _c.ringText
    readonly property color focus: _c.focus
    readonly property color liquidTop: _c.liquidTop
    readonly property color liquidBottom: _c.liquidBottom

    readonly property color gitModified: _c.gitModified
    readonly property color gitNew: _c.gitNew
    readonly property color gitStaged: _c.gitStaged
    readonly property color gitConflict: danger
    function gitColor(s) {
        return s === "modified" ? gitModified : s === "new" ? gitNew : s === "staged" ? gitStaged
             : s === "conflict" ? gitConflict : "transparent"
    }
    function gitLabel(s) {
        return s === "modified" ? qsTr("Değişti") : s === "new" ? qsTr("Yeni, izlenmiyor") : s === "staged" ? qsTr("Hazırlandı")
             : s === "conflict" ? qsTr("Çakışma") : s === "ignored" ? qsTr("Yok sayılıyor") : ""
    }

    // bileşenlerin içinden buraya toplanan sabit renkler: QML'de Theme dışında "#rrggbb" yazılmaz
    // (tests/test_design.py bunu denetler)
    // etiket renkleri: kenar çubuğundaki "Renk" menüsü ve Ayarlar'daki renk çemberi; temadan bağımsız
    readonly property var tagColors: ["#E5534B", "#E8913A", "#D9B53B", "#4FB477", "#3FA7C9", "#5B7FE6", "#9B6BDA", "#D466A6"]
    // Arbor yeşili: backend/prefs.py ARBOR_GREEN ile aynı
    readonly property color arborGreen: "#5FAE52"
    readonly property color switchKnob: dark ? "#e9e9ec" : "#ffffff"
    readonly property color sliderKnob: themeName === "renk" ? accent : themeName === "sut" ? "#ffffff" : "#f2f2f2"
    // yerinde adlandırma kutusu: field yarı saydamdır, burada alttaki ad görünmesin diye opak karşılığı
    readonly property color fieldSolid: dark ? "#14161A" : "#FFFFFF"
    // duvar kâğıdı önizlemesi bir ekranı gösterir: tema açık olsa da monitör koyu kalır
    readonly property color wallpaperMonitorBg: "#0B0C0F"
    readonly property color wallpaperCardBg: "#181A20"
    readonly property color wallpaperSubtext: "#6B717D"
    readonly property color wallpaperClock: "#FFFFFF"
    readonly property color wallpaperClockShadow: _k(1 / 3)

    // disk kullanımı grafiği: dosya türü renkleri (dataviz doğrulayıcısından geçen kategorik basamaklar; koyu için ayrı basamak)
    readonly property var usageColors: dark
        ? { image: "#3987e5", video: "#d95926", audio: "#199e70", doc: "#c98500", archive: "#d55181", other: "#898781" }
        : { image: "#2a78d6", video: "#eb6834", audio: "#1baf7a", doc: "#eda100", archive: "#e87ba4", other: "#898781" }
    function usageColor(c) { return c === "outside" ? tint(text, 0.16) : (usageColors[c] || usageColors.other) }
    function usageLabel(c) {
        return c === "image" ? qsTr("Resim") : c === "video" ? qsTr("Video") : c === "audio" ? qsTr("Ses")
             : c === "doc" ? qsTr("Belge") : c === "archive" ? qsTr("Arşiv")
             : c === "outside" ? qsTr("Bu klasörün dışında") : qsTr("Diğer")
    }

    // görüntü önbelleği URL'ye göre çalışır: tema değişince simgeler yeniden istensin diye adres sürüm taşır.
    // Sürüm Config'in değil uygulama paletinin: sağlayıcı is_dark()'a bakar, palet güncellenmeden istek gelmesin
    readonly property int rev: Config.designRev
    // "@N" sağlayıcıda ne tema simgesi ne yol olduğundan yok sayılır
    function icon(name) { return "image://icon/" + name + "|@" + rev }

    // "Hareketleri azalt" açıkken bütün geçişler anında biter
    // Sonsuz döngülü göstergeler süreyi sıfırlamakla durmaz: running koşullarına !Theme.reduceMotion eklenir
    readonly property bool reduceMotion: Config.reduceMotion
    function dur(ms) { return reduceMotion ? 0 : ms }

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
