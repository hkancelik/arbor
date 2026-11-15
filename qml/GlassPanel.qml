import QtQuick
import QtQuick.Effects

// Cam levha: arkasındaki bölgeyi (backdrop) bulanıklaştırıp üstüne yarı saydam dolgu, 1 px kenar ve üst ışık koyar.
// Çocuklar doğrudan panelin içine yazılır. backdrop yoksa (açılış anındaki menü gibi) yalnızca dolgu çizilir.
// backdrop panelin atası değil, arkasındaki kardeş katman olmalı (zemin, ana içerik): Qt kendini içeren bir ağacı
// yakalayamaz (boş çıkar, GPU'da pencere kapanırken çöker); ata verilirse bulanıklık kapanır, düz dolgu kalır.
// recursive açmak da çözüm değil: kendi görüntüsünü yakalar ve her kare yeniden çizer.
// Yakalama yalnızca gerektiğinde canlıdır (bkz. _live): gizli ya da tam saydam panel, etkin olmayan pencere ve
// durağan zemin üstünde hareketsiz duran panel her karede GPU'ya doku kopyalatmaz; son kare dokuda kalır.
Item {
    id: g
    property real radius: Theme.rCard
    property color fill: Theme.glassFill
    property color edge: Theme.glassEdge
    property bool highlight: true
    property bool shadow: true
    property Item backdrop: null
    property real blurAmount: 1.0
    // zemin hiç kıpırdamıyorsa (pencere zemini gibi) true: bir kare yakalanır ve dondurulur, panel taşınınca,
    // zemin boyut değiştirince ya da tema değişince tazelenir. Zemin bunu kendisi de ilan edebilir:
    // backdrop'ta `property bool glassStatic: true` varsa üstündeki bütün paneller durağan sayılır.
    property bool staticBackdrop: false
    default property alias content: body.data

    readonly property int _blurMax: Math.round(32 * Theme.blur * blurAmount)
    // her ata okunduğu için bağlama yeniden ebeveynlenmeyi de izler; ayrı özellik yerine burada: backdrop
    // atandığı anda eski (false) değer okunup yakalama bir an ataya bağlanmasın
    // efektler (bulanıklık, gölge) açık mı: saydamlık "Kapalı" iken (Theme.blur 0) hiçbiri kurulmaz,
    // yakalama dokusu ve efekt katmanı ayrılmaz; levha düz dolgu + kenar olarak çizilir
    readonly property bool _fx: Theme.blur > 0
    readonly property bool _shadowOn: shadow && _fx
    readonly property bool _blurOn: {
        if (backdrop === null || !_fx || _blurMax <= 0 || width <= 0 || height <= 0)
            return false
        for (var p = g.parent; p; p = p.parent)
            if (p === backdrop)
                return false
        return true
    }
    readonly property bool _static: staticBackdrop || (backdrop !== null && backdrop.glassStatic === true)
    readonly property bool _shown: visible && opacity > 0
    readonly property bool _winActive: g.Window.window ? g.Window.window.active : true
    // durağan zeminde: bir değişiklikten sonra kısa süre canlı kalır (zeminin renk geçişi de yakalansın), sonra donar
    property bool _hot: false
    readonly property bool _live: _blurOn && _shown && _winActive && (!_static || _hot)
    function _touch() {
        if (_static) {
            _hot = true
            settle.restart()
        }
    }
    Timer { id: settle; interval: 400; onTriggered: g._hot = false }
    on_StaticChanged: _touch()
    on_ShownChanged: _touch()
    on_WinActiveChanged: _touch()
    Component.onCompleted: _touch()
    Connections {
        target: g._blurOn && g._static ? g.backdrop : null
        function onWidthChanged() { g._touch() }
        function onHeightChanged() { g._touch() }
    }
    Connections {
        target: g._static ? Theme : null
        function onThemeNameChanged() { g._touch() }
        function onAccentChanged() { g._touch() }
        function onGlowOnChanged() { g._touch() }
        function onBlurChanged() { g._touch() }
    }
    // yakalama kenardan bu kadar taşar: bulanıklık kenarda boşluğu (saydamı) içeri çekip levhayı karartmasın
    readonly property int _pad: _blurMax
    readonly property int _dropPad: 48

    // panelin backdrop'taki dikdörtgeni; atalar da kayabileceği için her kare öncesi bakılır (değişmezse iş yok)
    function _sync() {
        if (!_blurOn)
            return
        var p = g.mapToItem(backdrop, 0, 0)
        var s = grab.sourceRect, x = p.x - _pad, y = p.y - _pad, w = width + 2 * _pad, h = height + 2 * _pad
        if (s.x !== x || s.y !== y || s.width !== w || s.height !== h) {
            grab.sourceRect = Qt.rect(x, y, w, h)
            // durağan kipte yeni yer için kare iste (canlı değilken doku kendiliğinden yenilenmez)
            if (_static) {
                _touch()
                grab.scheduleUpdate()
            }
        }
    }
    on_BlurOnChanged: { _touch(); _sync() }
    // kendi konumu hemen izlenir; ataların kayması afterAnimating ile bir sonraki karede yakalanır
    onXChanged: _sync()
    onYChanged: _sync()
    onWidthChanged: _sync()
    onHeightChanged: _sync()
    on_PadChanged: _sync()
    Connections {
        target: g._blurOn ? g.Window.window : null
        function onAfterAnimating() { g._sync() }
    }

    // gölge yalnızca levhanın dışına düşer (CSS box-shadow gibi): yarı saydam camın altından görünüp onu karartmasın
    Item {
        id: drop
        objectName: "glassDrop"
        visible: g._shadowOn
        anchors.fill: parent
        anchors.margins: -g._dropPad
        layer.enabled: g._shadowOn
        layer.effect: MultiEffect {
            maskEnabled: true
            maskInverted: true
            maskSource: dropMask
            // eşik verilmezse maske sürücüye göre hiç uygulanmayabiliyor; 0.5/1.0 kenarı da yumuşak tutar
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1.0
        }
        // dokusuz (analitik) gölge: MultiEffect gölgesi kaynağını da çizer ve gizli kaynak katmanı kimi karede
        // içeriği yazılmadan örneklenip panelin köşelerinde/kenarında beyaz ya da siyah keskin dikdörtgen bırakıyordu
        RectangularShadow {
            x: g._dropPad
            y: g._dropPad
            width: g.width
            height: g.height
            radius: g.radius
            offset.y: 10
            // önceki gölgeyle aynı görünüm: o, gölge rengini kaynağın (glassDrop) alfasıyla da çarpıyordu
            blur: 16
            color: Theme.tint(Theme.glassDrop, Theme.glassDrop.a * Theme.glassDrop.a)
        }
    }
    Rectangle {
        id: dropMask
        width: drop.width
        height: drop.height
        color: "transparent"
        visible: false
        layer.enabled: g._shadowOn
        Rectangle { x: g._dropPad; y: g._dropPad; width: g.width; height: g.height; radius: g.radius; color: "#ffffff" }
    }

    // arka plan yakalaması ve bulanıklığı; yuvarlak dikdörtgenin dışına taşmaz (maske)
    ShaderEffectSource {
        id: grab
        objectName: "glassGrab"
        sourceItem: g._blurOn ? g.backdrop : null
        width: g.width + 2 * g._pad
        height: g.height + 2 * g._pad
        live: g._live
        recursive: false
        visible: false
    }
    Rectangle {
        id: blurMask
        width: grab.width
        height: grab.height
        color: "transparent"
        visible: false
        layer.enabled: g._blurOn
        Rectangle { x: g._pad; y: g._pad; width: g.width; height: g.height; radius: g.radius; color: "#ffffff" }
    }
    MultiEffect {
        objectName: "glassBlur"
        x: -g._pad
        y: -g._pad
        width: grab.width
        height: grab.height
        visible: g._blurOn
        source: g._blurOn ? grab : null
        blurEnabled: true
        blur: 1.0
        blurMax: Math.max(1, g._blurMax)
        // pay yakalamada zaten var; otomatik pay açıkken maske genişlemiş alana gerilip levhanın dışına taşıyor
        autoPaddingEnabled: false
        maskEnabled: true
        maskSource: blurMask
        maskThresholdMin: 0.5
        maskSpreadAtMin: 1.0
    }

    Rectangle {
        anchors.fill: parent
        radius: g.radius
        color: g.fill
        border.width: 1
        border.color: g.edge
    }
    // üst ışık: kenarın hemen içinde 1 px; köşelerin eğrisine girmesin diye yarıçap kadar içeriden başlar
    Rectangle {
        visible: g.highlight
        x: Math.max(1, g.radius * 0.6)
        width: Math.max(0, g.width - 2 * x)
        y: 1
        height: 1
        color: Theme.glassHi
    }

    Item {
        id: body
        anchors.fill: parent
    }
}
