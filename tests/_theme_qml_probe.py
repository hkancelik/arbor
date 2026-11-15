"""Tema belirteçlerini gerçek Arbor penceresinde ekransız okur ve JSON basar. HOME ve XDG_* çağıran
tarafından geçici verilir (tests/test_theme.py → run_probe).

    python3 tests/_theme_qml_probe.py SENARYO KLASÖR

Senaryolar SCENARIOS sözlüğündedir; yenisi `def sen_ad(later, done)` yazıp sözlüğe eklenerek gelir.
Senaryo pencere açıldıktan sonra bir kez çağrılır, `ev`/`evj` ile QML okur ve sonuçları `out`a yazar.
Sonraki adımlar için `later(ms, fn)` kullanır; işi bitince `done()` çağırır (çağırmazsa 20 sn sonra biter).
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
scenario, target = sys.argv[1], sys.argv[2]
sys.argv = ["main.py", "--standalone", target]

import main  # noqa: E402
from collections import Counter  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtQml import QQmlExpression  # noqa: E402
from backend import design, providers  # noqa: E402

# simge isteklerini kaydet: istek anındaki is_dark() ve çizilen resmin baskın (tam opak) rengi.
# main.build sağlayıcıyı oluşturmadan sarılır ki Qt'nin çağırdığı sanal yöntem bu olsun
ICON_REQUESTS = []
_orig_request = providers.IconProvider.requestPixmap


def _dominant(pm):
    img = pm.toImage()
    seen = Counter()
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if c.alpha() == 255:
                seen[c.name()] += 1
    return seen.most_common(1)[0][0] if seen else None


def _recording_request(self, id_, size, requested):
    dark = design.is_dark()
    theme = design.current_theme()
    pm = _orig_request(self, id_, size, requested)
    ICON_REQUESTS.append({"id": id_, "dark": dark, "theme": theme, "color": _dominant(pm)})
    return pm


providers.IconProvider.requestPixmap = _recording_request

THEMES = ("grafit", "sut", "renk")
# renk belirteçleri: "mavi yok" denetimi ve gözle karşılaştırma için hepsi okunur
COLOR_TOKENS = ("accent", "onAccent", "canvas", "sidebar", "raised", "field", "line", "text", "dim", "faint",
                "danger", "hover", "press", "selection", "selectionEdge", "shadow", "gitModified", "gitNew",
                "gitStaged", "gitConflict", "glassFill", "glassEdge", "glassHi", "glassDrop", "menuFill", "rowSel",
                "pillBg", "pillText", "pool", "ring", "ringText", "focus", "scrim", "primary", "onPrimary",
                "glowColor", "dangerText")
# bileşenlerin içinden Theme'e taşınan sabit renkler (tests/test_theme.py: test_fixed_tokens_moved_to_theme)
FIXED_TOKENS = ("switchKnob", "sliderKnob", "fieldSolid", "arborGreen", "wallpaperMonitorBg", "wallpaperCardBg",
                "wallpaperSubtext", "wallpaperClock", "wallpaperClockShadow")


def ev(js):
    """JS ifadesini kök pencere bağlamında değerlendirir; hata `out["errors"]`a yazılır.
    Karmaşık değerler için ifade JSON.stringify ile sarılıp burada çözülebilir (bkz. evj)."""
    e = QQmlExpression(ctx, root, js)
    r = e.evaluate()
    if e.hasError():
        out["errors"].append(e.error().toString())
    r = r[0] if isinstance(r, tuple) else r
    return r.toVariant() if hasattr(r, "toVariant") else r


def evj(js):
    r = ev("JSON.stringify(%s)" % js)
    return json.loads(r) if isinstance(r, str) else None


# QML rengi → "#rrggbb" (alfa ayrı okunur; toString() alfalı renkte #aarrggbb döner)
_HEX = "(function (c) { function h(v) { return ('0' + Math.round(v * 255).toString(16)).slice(-2) }" \
       " return '#' + h(c.r) + h(c.g) + h(c.b) })"


# Qt.createQmlObject'e qml/ içinde bir adres verilir: GlassPanel gibi bileşenler qmldir'de değil,
# dizin içe aktarmasıyla çözülür (PButton gibi)
_QML_URL = json.dumps("file://" + os.path.join(ROOT, "qml", "_probe.qml"))
_FIND = "(function f(it, n) { if (it.objectName === n) return it; var c = it.children || [];" \
        " for (var i = 0; i < c.length; i++) { var r = f(c[i], n); if (r) return r } return null })"

def sen_tokens(later, done):
    themes = {}
    out["iconBefore"] = ev('Theme.icon("go-up")')
    ev("(function () { var i = Qt.createQmlObject('import QtQuick; Image { source: Theme.icon(\\'go-up\\') }',"
       " contentItem, %s); i.objectName = 'probeIcon'; return true })()" % _QML_URL)
    out["boundBefore"] = ev("String(%s(contentItem, 'probeIcon').source)" % _FIND)
    out["revBefore"] = ev("Theme.rev")
    for name in THEMES:
        ev("Config.setTheme(%r)" % name)
        v = evj("({canvas: Theme.canvas.toString(), accent: Theme.accent.toString(), dark: Theme.dark,"
                " primary: Theme.primary.toString(), onPrimary: Theme.onPrimary.toString(), themeName: Theme.themeName})")
        v["all"] = evj("({%s})" % ", ".join("%s: %s(Theme.%s)" % (k, _HEX, k) for k in COLOR_TOKENS))
        # Plan 8: bileşenlerden Theme'e taşınan sabit renkler (etiket paleti temadan bağımsızdır)
        v["fixed"] = evj("({%s, tagColors: Theme.tagColors, reduceMotion: Theme.reduceMotion})"
                         % ", ".join("%s: %s(Theme.%s)" % (k, _HEX, k) for k in FIXED_TOKENS))
        themes[name] = v
    out["themes"] = themes
    # Renkli cam: her cam renginde ana düğme ve üstündeki yazı (tests/test_contrast.py)
    glass = {}
    for g in evj("['arbor'].concat(FileOps.folderColors().map(function (c) { return c.name }))") or []:
        ev("Config.setGlassColor(%r)" % g)
        glass[g] = evj("({%s})" % ", ".join("%s: %s(Theme.%s)" % (k, _HEX, k)
                                             for k in ("canvas", "primary", "onPrimary", "ring", "ringText", "text")))
    ev("Config.setGlassColor('arbor')")
    out["glass"] = glass
    out["iconAfter"] = ev('Theme.icon("go-up")')
    out["boundAfter"] = ev("String(%s(contentItem, 'probeIcon').source)" % _FIND)
    out["revAfter"] = ev("Theme.rev")
    out["designRev"] = ev("Config.designRev")

    ev("Config.setReduceMotion(false)")
    out["durNormal"] = ev("Theme.dur(180)")
    ev("Config.setReduceMotion(true)")
    out["durReduced"] = ev("Theme.dur(180)")
    out["reduceMotionOn"] = ev("Theme.reduceMotion")
    ev("Config.setReduceMotion(false)")

    ev('Config.setTheme("sut")')
    tr = {}
    for level in ("off", "low", "normal", "high"):
        ev("Config.setTransparency(%r)" % level)
        tr[level] = evj("({alphaScale: Theme.alphaScale, blur: Theme.blur, glassFillA: Theme.glassFill.a,"
                        " menuFillA: Theme.menuFill.a, glassOff: Theme.glassOff, rev: Theme.rev})")
    out["transparency"] = tr
    ev('Config.setTransparency("normal")')
    done()


_BACKDROP = "(function () { var b = Qt.createQmlObject('import QtQuick; Rectangle { width: 300; height: 200;" \
            " color: \\'#5fae52\\' }', contentItem, %s); b.z = -1; return b })()" % _QML_URL


def _glass(backdrop, later, done):
    ev("(function () { var p = Qt.createQmlObject('import QtQuick; GlassPanel { radius: 16; width: 200; height: 100;"
       " x: 40; y: 60 }', contentItem, %s); p.objectName = 'probeGlass'; p.backdrop = %s; return true })()"
       % (_QML_URL, backdrop))

    p = "%s(contentItem, 'probeGlass')" % _FIND
    grab = "%s(%s, 'glassGrab')" % (_FIND, p)
    rect = "(function (r) { return [r.x, r.y, r.width, r.height] })(%s.sourceRect)" % grab

    def read():
        out["radius"] = ev(p + ".radius")
        out["hasBlur"] = ev("%s(%s, 'glassBlur').visible" % (_FIND, p))
        # yakalama gerçekten backdrop'a bağlı ve canlı mı (piksel denetlenemediği için en azından kablolama)
        out["grabWired"] = ev("%s.sourceItem !== null && %s.sourceItem === %s.backdrop && %s.live" % (grab, grab, p, grab))
        out["grabSourceNull"] = ev("%s.sourceItem === null" % grab)
        out["rectBefore"] = evj(rect)
        # animasyonsuz taşıma ve boyut değişimi: dikdörtgen kare beklemeden hemen güncel olmalı
        ev("(function () { var q = %s; q.x = 70; q.y = 80; return true })()" % p)
        out["rectMoved"] = evj(rect)
        ev("%s.width = 150" % p)
        out["rectAfter"] = evj(rect)
        out["rectExpected"] = evj("(function (q) { var m = q.mapToItem(q.backdrop, 0, 0), d = Theme.blur * 32;"
                                  " return [m.x - d, m.y - d, q.width + 2 * d, q.height + 2 * d] })(%s)" % p)
        done()
    later(400, read)  # birkaç kare çizilsin: yakalama uyarıları stderr'e düşsün


def sen_glass_live(later, done):
    """Plan 10.1: yakalama yalnızca gerektiğinde canlı. Değişken zeminde görünürken canlı, gizliyken değil;
    durağan zeminde (staticBackdrop / backdrop.glassStatic) bir kare alınıp dondurulur, bir şey değişince tazelenir."""
    ev("(function () { var b = Qt.createQmlObject('import QtQuick; Rectangle { width: 300; height: 200;"
       " color: Theme.accent }', contentItem, %s); b.z = -1; b.objectName = 'bdDyn';"
       " var s = Qt.createQmlObject('import QtQuick; Rectangle { property bool glassStatic: true; width: 300;"
       " height: 200; color: Theme.canvas }', contentItem, %s); s.z = -1; s.objectName = 'bdStatic'; return true })()"
       % (_QML_URL, _QML_URL))

    def panel(name, backdrop, extra=""):
        ev("(function () { var p = Qt.createQmlObject('import QtQuick; GlassPanel { width: 120; height: 60;"
           " x: 40; y: 60; %s }', contentItem, %s); p.objectName = %r; p.backdrop = %s(contentItem, %r);"
           " return true })()" % (extra, _QML_URL, name, _FIND, backdrop))
        p = "%s(contentItem, %r)" % (_FIND, name)
        return p, "%s(%s, 'glassGrab').live" % (_FIND, p)

    dyn, dyn_live = panel("gDyn", "bdDyn")
    st, st_live = panel("gStatic", "bdDyn", "staticBackdrop: true")
    auto, auto_live = panel("gAuto", "bdStatic")
    r = out["live"] = {"winActive": ev("active"), "panelSeesActive": ev(dyn + "._winActive")}

    def created():
        r["dynVisible"] = ev(dyn_live)
        r["staticFresh"] = ev(st_live)                  # yeni panel: ilk kareler yakalanır
        r["autoIsStatic"] = ev(auto + "._static")
        r["dynIsStatic"] = ev(dyn + "._static")
        ev(dyn + ".visible = false")
        r["dynHidden"] = ev(dyn_live)
        ev(dyn + ".visible = true")
        ev(dyn + ".opacity = 0")
        r["dynTransparent"] = ev(dyn_live)
        ev(dyn + ".opacity = 1")
        r["dynBack"] = ev(dyn_live)
        later(900, settled)

    def settled():
        r["dynStillLive"] = ev(dyn_live)                # değişken zemin: durup dururken donmaz
        r["staticFrozen"] = ev(st_live)
        r["autoFrozen"] = ev(auto_live)
        r["blurStillShown"] = ev("%s(%s, 'glassBlur').visible" % (_FIND, st))
        r["grabKeepsSource"] = ev("%s(%s, 'glassGrab').sourceItem !== null" % (_FIND, st))
        ev(st + ".x = 90")                              # taşındı: yeni yer yakalanır
        r["staticAfterMove"] = ev(st_live)
        r["rectAfterMove"] = ev("%s(%s, 'glassGrab').sourceRect.x" % (_FIND, st))
        later(900, refrozen)

    def refrozen():
        r["staticRefrozen"] = ev(st_live)
        ev("%s(contentItem, 'bdStatic').width = 320" % _FIND)       # zemin boyut değiştirdi (pencere büyüdü)
        r["autoAfterBackdropResize"] = ev(auto_live)
        later(900, theme)

    def theme():
        r["autoRefrozen"] = ev(auto_live)
        ev("Config.setTheme(Config.theme === 'sut' ? 'grafit' : 'sut')")     # zemin rengi değişti
        r["autoAfterTheme"] = ev(auto_live)
        r["staticAfterTheme"] = ev(st_live)
        # gerçek kabuk: kenar çubuğu pencere zemininin üstünde durur, o zemin durağandır
        sb = "%s(contentItem, 'sidebarPanel')" % _FIND
        r["sidebar"] = evj("(function (p) { if (!p) return null; return {isStatic: p._static, blurOn: p._blurOn,"
                           " blurVisible: %s(p, 'glassBlur').visible} })(%s)" % (_FIND, sb))
        later(900, final)

    def final():
        sb = "%s(contentItem, 'sidebarPanel')" % _FIND
        r["sidebarFrozen"] = ev("!%s(%s, 'glassGrab').live" % (_FIND, sb))
        done()

    later(300, created)


def sen_glass_off(later, done):
    """Plan 10.2: saydamlık "Kapalı" iken yakalama, bulanıklık ve gölge efektleri hiç çalışmaz; düz dolgu kalır."""
    ev("(function () { var b = Qt.createQmlObject('import QtQuick; Rectangle { width: 300; height: 200;"
       " color: Theme.accent }', contentItem, %s); b.z = -1; b.objectName = 'bd';"
       " var p = Qt.createQmlObject('import QtQuick; GlassPanel { width: 120; height: 60; x: 40; y: 60 }',"
       " contentItem, %s); p.objectName = 'gp'; p.backdrop = b;"
       " var s = Qt.createQmlObject('import QtQuick; Item { width: 300; height: 200; BlurScrim { } }',"
       " contentItem, %s); s.objectName = 'scrimHost'; s.children[0].backdrop = b; return true })()"
       % (_QML_URL, _QML_URL, _QML_URL))
    p = "%s(contentItem, 'gp')" % _FIND
    read = ("(function (p, s) { return {blurOn: p._blurOn, live: %(f)s(p, 'glassGrab').live,"
            " grabHasSource: %(f)s(p, 'glassGrab').sourceItem !== null, blurVisible: %(f)s(p, 'glassBlur').visible,"
            " shadowVisible: %(f)s(p, 'glassDrop').visible, shadowLayer: %(f)s(p, 'glassDrop').layer.enabled,"
            " fillA: p.fill.a, scrimBlur: %(f)s(s, 'scrimBlur').visible,"
            " scrimHasSource: %(f)s(s, 'scrimGrab').sourceItem !== null,"
            " scrimDim: %(f)s(s, 'scrimDim').visible} })(%(p)s, %(f)s(contentItem, 'scrimHost'))"
            % {"f": _FIND, "p": p})
    r = out["glassOff"] = {}

    def normal():
        r["normal"] = evj(read)
        ev("Config.setTransparency('off')")
        later(400, off)

    def off():
        r["off"] = evj(read)
        # kabuk: kenar çubuğu da düz dolguya düşer
        r["sidebar"] = evj("(function (p) { return {blurOn: p._blurOn, blurVisible: %s(p, 'glassBlur').visible} })"
                           "(%s(contentItem, 'sidebarPanel'))" % (_FIND, _FIND))
        ev("Config.setTransparency('normal')")
        later(400, back)

    def back():
        r["back"] = evj(read)
        done()

    later(400, normal)


def sen_controls(later, done):
    # her temada düğme ve onay kutusu oluşturulur; "bg" adlı dolgu Theme.primary'yi izlemeli
    ev("(function () { var b = Qt.createQmlObject('import QtQuick; PButton { primary: true; text: \\'x\\' }',"
       " contentItem, %s); b.objectName = 'probeBtn';"
       " var c = Qt.createQmlObject('import QtQuick; PCheckBox { checked: true; text: \\'y\\' }',"
       " contentItem, %s); c.objectName = 'probeChk'; return true })()" % (_QML_URL, _QML_URL))
    ev("Config.setReduceMotion(true)")  # renk geçişi beklenmesin: okuma tema değişince hemen doğru olsun
    for name in THEMES:
        ev("Config.setTheme(%r)" % name)
        def bg(obj):
            return "%s(%s(%s(contentItem, '%s'), 'bg').color)" % (_HEX, _FIND, _FIND, obj)
        out[name] = evj("({primaryBg: %s, checkedFill: %s, themePrimary: %s(Theme.primary)})"
                        % (bg("probeBtn"), bg("probeChk"), _HEX))
    done()


# GlassPanel ya da ondan türeyen bir tür mü (Sidebar, kapsül…): toString yalnızca en alttaki türün adını verir
_IS_GLASS = "(function (p) { return !!p && p._blurOn !== undefined && %s(p, 'glassBlur') !== null })" % _FIND


# panel için R4 denetimi: backdrop dolu, panelin atası değil, bulanıklık gerçekten açık
def _panel_info(panel):
    return evj("(function (p) { if (!p) return null; var anc = false;"
               " for (var q = p.parent; q; q = q.parent) if (q === p.backdrop) anc = true;"
               " return {glass: %s(p), backdrop: p.backdrop !== null,"
               " ancestor: anc, blurOn: p._blurOn, blurVisible: %s(p, 'glassBlur').visible} })(%s)" % (_IS_GLASS, _FIND, panel))


def sen_sheets(later, done):
    # menü, bildirim, seçim çubuğu ve sekme şeridi: cam yaprak mı, backdrop doğru mu, eski alt çizgi gitti mi
    ev("cv.model.selectAll()")
    ev("itemMenu.popup(40, 40)")

    def read_menu():
        out["menu"] = _panel_info("itemMenu.background")
        ev("itemMenu.close()")
        later(250, lambda: out.__setitem__("menuClosedBackdrop", ev("itemMenu.background.backdrop !== null")))
        ev('toast("deneme")')
        later(300, read_toast)

    def read_toast():
        out["toast"] = _panel_info("%s(contentItem, 'toastPill')" % _FIND)
        out["selection"] = _panel_info("%s(contentItem, 'selectionPill')" % _FIND)
        out["selectionVisible"] = ev("%s(contentItem, 'selectionPill').visible" % _FIND)
        out["tabStripFound"] = ev("%s(contentItem, 'tabStrip') !== null" % _FIND)
        out["tabStripHasBottomLine"] = ev("(function () { var t = %s(contentItem, 'tabStrip');"
                                          " return !!t && !!%s(t, 'bottomLine') })()" % (_FIND, _FIND))
        read_marble()

    def read_marble():
        # klasör rengi satırı: cam bilye, sıradan simgeli satır: Image
        mk = ("(function (name) { var it = Qt.createQmlObject('import QtQuick; PMenuItem { text: \\'x\\' }',"
              " contentItem, %s); it.icon.name = name; return it })" % _QML_URL)
        ev("(function () { var a = %s('arbor-folder::#E5534B'); a.objectName = 'mA';"
           " var b = %s('edit-copy'); b.objectName = 'mB'; return true })()" % (mk, mk))
        later(150, read_marble2)

    def read_marble2():
        def part(owner, name):
            return "%s(%s(contentItem, '%s'), '%s')" % (_FIND, _FIND, owner, name)
        out["marbleColor"] = ev(_HEX + "(%s.color)" % part("mA", "folderMarble"))
        # aynı Rectangle'da gradient rengi ezer: taban gradientsiz, parlaklık ayrı çocukta olmalı
        out["marbleBaseGradient"] = ev("%s.gradient !== null && %s.gradient !== undefined"
                                       % (part("mA", "folderMarble"), part("mA", "folderMarble")))
        out["marbleSheenGradient"] = ev("(function (b) { var s = %s(b, 'marbleSheen'); return !!s && s !== b && s.gradient !== null })(%s)"
                                        % (_FIND, part("mA", "folderMarble")))
        out["marbleVisible"] = ev(part("mA", "folderMarble") + ".visible")
        out["marbleImageHidden"] = ev("!" + part("mA", "iconImage") + ".visible")
        out["plainMarbleHidden"] = ev("!" + part("mB", "folderMarble") + ".visible")
        out["plainImageVisible"] = ev(part("mB", "iconImage") + ".visible")
        done()
    later(300, read_menu)


def sen_shell(later, done):
    # pencere iskeleti: yüzen cam kenar çubuğu ve önizleme, dört kapsül, zemin ışıltısı
    ev("Config.setWindowGlow(true)")
    ev("prefs.previewVisible = true")

    def geom(name):
        return evj("(function (p) { if (!p) return null; var m = p.mapToItem(null, 0, 0);"
                   " return {x: m.x, y: m.y, width: p.width, height: p.height, radius: p.radius,"
                   " rightGap: win.width - (m.x + p.width), bottomGap: win.height - (m.y + p.height)} })"
                   "(%s(contentItem, '%s'))" % (_FIND, name))

    def read():
        out["sidebar"] = geom("sidebarPanel")
        out["preview"] = geom("previewPanel")
        out["sidebarGlass"] = _panel_info("%s(contentItem, 'sidebarPanel')" % _FIND)
        out["previewGlass"] = _panel_info("%s(contentItem, 'previewPanel')" % _FIND)
        out["capsules"] = [n for n in ("capNav", "capSearch", "capView", "capTools")
                           if ev("%s(%s(contentItem, '%s'))" % (_IS_GLASS, _FIND, n))]
        out["glowVisible"] = ev("%s(contentItem, 'windowGlow').visible" % _FIND)
        ev("Config.setWindowGlow(false)")
        out["glowVisibleWhenOff"] = ev("%s(contentItem, 'windowGlow').visible" % _FIND)
        ev("Config.setWindowGlow(true)")
        done()
    later(300, read)


def sen_settings(later, done):
    # Ayarlar: kategori listesi, Tasarım sayfası, tema kartına tıklama ve cam rengi satırının görünürlüğü.
    # Popup içeriği pencerenin contentItem'ı altında değil, yer paylaşımında: arama popup'ın kendi öğesinden başlar
    ev('Config.setLanguage("tr")')  # kategori adları Türkçe karşılaştırılır: sistem dili ne olursa olsun
    ev("Config.setReduceMotion(true)")
    ev("settingsDialog.open()")
    sroot = "settingsDialog.contentItem.parent"
    nav = "%s(%s, 'settingsNav')" % (_FIND, sroot)

    def read():
        out["categories"] = evj("(function (n) { var r = []; if (!n) return r; var c = n.children;"
                                " for (var i = 0; i < c.length; i++) if (c[i].label !== undefined) r.push(c[i].label);"
                                " return r })(%s)" % nav)
        ev("(function (n) { var c = n.children; for (var i = 0; i < c.length; i++)"
           " if (c[i].label === 'Tasarım') c[i].activate(); return true })(%s)" % nav)
        out["pageAfterNav"] = ev("settingsDialog.page")
        out["sheet"] = _panel_info("settingsDialog.background")

        def after(name):
            ev("%s(%s, 'themeCard_%s').activate()" % (_FIND, sroot, name))
            return evj("({theme: Config.theme, canvas: Theme.canvas.toString(),"
                       " glassColorVisible: %s(%s, 'glassColorRow').visible})" % (_FIND, sroot))
        out["afterClickSut"] = after("sut")
        out["afterClickRenk"] = after("renk")
        out["marbles"] = ev("%s(%s, 'glassColorRow').marbleCount" % (_FIND, sroot))
        sw = "%s(%s, 'reduceMotionSwitch')" % (_FIND, sroot)
        ev("Config.setReduceMotion(false)")
        ev(sw + ".click()")
        out["switchClick"] = evj("({checked: %s.checked, reduceMotion: Config.reduceMotion})" % sw)
        ev("Config.setGlassColor('blue')")
        out["accentAfterBlue"] = ev("Config.accentColor")
        ev("settingsDialog.resetAll()")
        out["afterReset"] = evj("({theme: Config.theme, glassColor: Config.glassColor, switchChecked: %s.checked})" % sw)
        done()
    later(300, read)


def sen_live_icons(later, done):
    # Grafit'te açılır, çizgi klasör simgesi çizildikten sonra Süt'e geçilir: değişimden sonraki istekler
    # yeni paleti (is_dark False) görmeli, klasör çizgisi Süt'ün rengi (#3b3b40) olmalı
    from backend.foldericons import line_color
    from backend.util import LINK_ICON
    ev("Config.setTheme('grafit')")
    # bağ rozeti (Arbor'un kendi SVG'si) iki temada da istensin
    ev("(function () { var i = Qt.createQmlObject('import QtQuick; Image { sourceSize: Qt.size(64, 64);"
       " source: Theme.icon(%s) }', contentItem, %s); i.objectName = 'probeTrash'; return true })()"
       % (json.dumps(LINK_ICON + "|user-trash").replace('"', "\\'"), _QML_URL))

    def switch():
        out["grafitLine"] = line_color().lower()
        out["before"] = list(ICON_REQUESTS)
        mark = len(ICON_REQUESTS)
        ev("Config.setTheme('sut')")
        out["sutLine"] = line_color().lower()

        def read():
            out["after"] = ICON_REQUESTS[mark:]
            done()
        later(500, read)
    later(800, switch)


def sen_motion(later, done):
    # "Hareketleri azalt": klasör geçişi ve yumuşak kaydırma süreleri sıfırlanmalı
    find = ("(function f(o, n) { if (!o) return null; if (o.objectName === n) return o; var c = o.data || [];"
            " for (var i = 0; i < c.length; i++) { var r = f(c[i], n); if (r) return r } return null })")

    def read(tag):
        out[tag] = evj("(function (a, s) { return {enter: [a.animations[0].duration, a.animations[1].duration],"
                       " scroll: s.duration} })(%s(cv, 'folderEnterAnim'), %s(cv, 'scrollAnim'))" % (find, find))
    ev("Config.setReduceMotion(false)")
    read("normal")
    ev("Config.setReduceMotion(true)")
    read("reduced")
    ev("Config.setReduceMotion(false)")
    done()


def sen_icons(later, done):
    # açılan klasördeki (sub/ ve a.txt) FileIcon'ların taban simgesi: cam klasör ve Arbor dosya nesnesi
    collect = ("(function () { var r = []; (function f(it) { if (it.objectName === 'fileIcon')"
               " r.push(String(it.children[0].source)); var c = it.children || [];"
               " for (var i = 0; i < c.length; i++) f(c[i]) })(contentItem); return r })()")

    def read():
        out["sources"] = evj(collect)
        out["linkIcon"] = ev("FileOps.linkIcon")
        done()
    later(800, read)


# Accessible ekli özelliklerini okuyan yardımcı: rol adı ve durumlar (Plan 9.1)
_A11Y_HELPER = """import QtQuick
Item {
    visible: false
    function role(r) {
        var names = {"button": Accessible.Button, "checkbox": Accessible.CheckBox, "tablist": Accessible.PageTabList,
                     "tab": Accessible.PageTab, "edit": Accessible.EditableText, "menuitem": Accessible.MenuItem,
                     "listitem": Accessible.ListItem, "list": Accessible.List, "radio": Accessible.RadioButton}
        for (var k in names) if (names[k] === r) return k
        return String(r)
    }
    function read(o) {
        if (!o) return null
        return {role: role(o.Accessible.role), name: o.Accessible.name, description: o.Accessible.description,
                checkable: o.Accessible.checkable, checked: o.Accessible.checked,
                selected: o.Accessible.selected, selectable: o.Accessible.selectable,
                focusable: o.Accessible.focusable, ignored: o.Accessible.ignored}
    }
}
"""


def sen_a11y(later, done):
    ev("(function () { var h = Qt.createQmlObject(%s, contentItem, %s); h.objectName = 'a11y';"
       " return true })()" % (json.dumps(_A11Y_HELPER), _QML_URL))
    helper = "%s(contentItem, 'a11y')" % _FIND

    def mk(name, qml):
        ev("(function () { var o = Qt.createQmlObject(%s, contentItem, %s); o.objectName = %s; return true })()"
           % (json.dumps("import QtQuick; import QtQuick.Controls.Basic; " + qml), _QML_URL, json.dumps(name)))
        return "%s(contentItem, %s)" % (_FIND, json.dumps(name))

    def read(expr):
        return evj("%s.read(%s)" % (helper, expr))

    c = {}
    c["button"] = mk("aBtn", "PButton { text: 'Kaydet' }")
    c["buttonNamed"] = mk("aBtn2", "PButton { text: 'Tamam'; accessibleName: 'Onayla'; accessibleDescription: 'Değişiklikleri uygular' }")
    c["icon"] = mk("aIcon", "IconButton { iconName: 'go-up'; tip: 'Üst klasör'; keys: 'Alt+Yukarı' }")
    c["iconNamed"] = mk("aIcon2", "IconButton { iconName: 'window-close'; accessibleName: 'Sekmeyi kapat' }")
    c["switchOff"] = mk("aSw", "PSwitch { accessibleName: 'Hareketleri azalt' }")
    c["switchOn"] = mk("aSw2", "PSwitch { accessibleName: 'Parlama'; checked: true }")
    c["check"] = mk("aChk", "PCheckBox { text: 'Gizli dosyalar'; checked: true }")
    c["field"] = mk("aFld", "PTextField { placeholderText: 'Klasör adı' }")
    c["fieldNamed"] = mk("aFld2", "PTextField { placeholderText: 'ör. 10'; accessibleName: 'Başlangıç numarası' }")
    c["segmented"] = mk("aSeg", "Segmented { accessibleName: 'Görünüm'; value: 'b';"
                        " options: [{ value: 'a', label: 'Izgara' }, { value: 'b', label: 'Liste' }] }")
    c["tabs"] = mk("aTabs", "TabStrip { width: 400; model: 2; current: 1; titles: ['Belgeler', 'İndirilenler'] }")
    c["menuItem"] = mk("aMenu", "PMenuItem { text: 'Yeniden adlandır'; action: Action { text: 'Yeniden adlandır';"
                       " property string keys: 'F2' } }")

    def go():
        res = {k: read(v) for k, v in c.items()}
        seg = c["segmented"]
        res["segments"] = evj("(function (s, h) { var out = []; (function f(it) { var ch = it.children || [];"
                              " for (var i = 0; i < ch.length; i++) { var r = h.read(ch[i]);"
                              " if (r && r.role === 'tab') out.push(r); f(ch[i]) } })(s); return out })(%s, %s)"
                              % (seg, helper))
        tabs = c["tabs"]
        res["tabItems"] = evj("(function (s, h) { var out = []; (function f(it) { var ch = it.children || [];"
                              " for (var i = 0; i < ch.length; i++) { var r = h.read(ch[i]);"
                              " if (r && r.role === 'tab') out.push(r); f(ch[i]) } })(s); return out })(%s, %s)"
                              % (tabs, helper))
        res["tabButtons"] = evj("(function (s, h) { var out = []; (function f(it) { var ch = it.children || [];"
                                " for (var i = 0; i < ch.length; i++) { var r = h.read(ch[i]);"
                                " if (r && r.role === 'button') out.push(r.name); f(ch[i]) } })(s); return out })(%s, %s)"
                                % (tabs, helper))
        # gerçek klasör görünümü: ızgara hücreleri ve liste satırları liste öğesidir
        fv = "%s(contentItem, 'folderView')" % _FIND
        collect = ("(function (v, h) { var out = []; var ch = v.contentItem.children;"
                   " for (var i = 0; i < ch.length; i++) { var r = h.read(ch[i]);"
                   " if (r && r.role === 'listitem') out.push(r) } out.sort(function (a, b) {"
                   " return a.name < b.name ? -1 : 1 }); return {view: h.read(v), items: out} })")
        ev("setViewMode('grid')")
        ev(fv + ".model.select(0, 0)")
        res["grid"] = evj("%s(%s.activeView, %s)" % (collect, fv, helper))
        ev("setViewMode('list')")

        def listed():
            res["list"] = evj("%s(%s.activeView, %s)" % (collect, fv, helper))
            ev("setViewMode('grid')")
            out["a11y"] = res
            done()
        later(300, listed)
    later(400, go)


SCENARIOS = {
    "a11y": sen_a11y,
    "glass_live": sen_glass_live,
    "glass_off": sen_glass_off,
    "icons": sen_icons,
    "live_icons": sen_live_icons,
    "motion": sen_motion,
    "settings": sen_settings,
    "shell": sen_shell,
    "sheets": sen_sheets,
    "tokens": sen_tokens,
    "controls": sen_controls,
    # backdrop panelin arkasındaki kardeş katman (gerçek kullanım: zemin ya da ana içerik); ata olursa bulanıklık kapanır
    "glass": lambda later, done: _glass(_BACKDROP, later, done),
    "glass_ancestor": lambda later, done: _glass("contentItem", later, done),
    "glass_no_backdrop": lambda later, done: _glass("null", later, done),
}

if scenario not in SCENARIOS:
    sys.exit("bilinmeyen senaryo: %s (%s)" % (scenario, ", ".join(SCENARIOS)))

app, engine = main.build(sys.argv)
root = engine.rootObjects()[0]
ctx = engine.contextForObject(root)
out = {"errors": [], "scenario": scenario}


def later(ms, fn):
    QTimer.singleShot(ms, fn)


def run():
    try:
        SCENARIOS[scenario](later, app.quit)
    except Exception as e:  # senaryo çökerse süreç beklemesin; hata JSON'da görünsün
        out["errors"].append("%s: %s" % (type(e).__name__, e))
        app.quit()


QTimer.singleShot(300, run)
QTimer.singleShot(20000, app.quit)  # takılan senaryo süreci asmasın
app.exec()
main.shutdown(engine)
print(json.dumps(out))
