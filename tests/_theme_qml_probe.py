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
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtQml import QQmlExpression  # noqa: E402

THEMES = ("grafit", "sut", "renk")
# renk belirteçleri: "mavi yok" denetimi ve gözle karşılaştırma için hepsi okunur
COLOR_TOKENS = ("accent", "onAccent", "canvas", "sidebar", "raised", "field", "line", "text", "dim", "faint",
                "danger", "hover", "press", "selection", "selectionEdge", "shadow", "gitModified", "gitNew",
                "gitStaged", "gitConflict", "glassFill", "glassEdge", "glassHi", "glassDrop", "menuFill", "rowSel",
                "pillBg", "pillText", "pool", "ring", "ringText", "focus", "scrim", "primary", "onPrimary",
                "glowColor")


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


def sen_tokens(later, done):
    themes = {}
    out["iconBefore"] = ev('Theme.icon("go-up")')
    for name in THEMES:
        ev("Config.setTheme(%r)" % name)
        v = evj("({canvas: Theme.canvas.toString(), accent: Theme.accent.toString(), dark: Theme.dark,"
                " primary: Theme.primary.toString(), onPrimary: Theme.onPrimary.toString(), themeName: Theme.themeName})")
        v["all"] = evj("({%s})" % ", ".join("%s: %s(Theme.%s)" % (k, _HEX, k) for k in COLOR_TOKENS))
        themes[name] = v
    out["themes"] = themes
    out["iconAfter"] = ev('Theme.icon("go-up")')

    ev("Config.setReduceMotion(false)")
    out["durNormal"] = ev("Theme.dur(180)")
    ev("Config.setReduceMotion(true)")
    out["durReduced"] = ev("Theme.dur(180)")
    ev("Config.setReduceMotion(false)")

    ev('Config.setTheme("sut")')
    tr = {}
    for level in ("low", "normal", "high"):
        ev("Config.setTransparency(%r)" % level)
        tr[level] = evj("({alphaScale: Theme.alphaScale, blur: Theme.blur, glassFillA: Theme.glassFill.a, rev: Theme.rev})")
    out["transparency"] = tr
    ev('Config.setTransparency("normal")')
    done()


# Qt.createQmlObject'e qml/ içinde bir adres verilir: GlassPanel gibi bileşenler qmldir'de değil,
# dizin içe aktarmasıyla çözülür (PButton gibi)
_QML_URL = json.dumps("file://" + os.path.join(ROOT, "qml", "_probe.qml"))
_FIND = "(function f(it, n) { if (it.objectName === n) return it; var c = it.children || [];" \
        " for (var i = 0; i < c.length; i++) { var r = f(c[i], n); if (r) return r } return null })"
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


def sen_sheets(later, done):
    # menü, bildirim ve sekme şeridi: cam yaprak mı, eski alt çizgi gitti mi
    glass = "(function (it) { return !!it && it.toString().indexOf('GlassPanel') >= 0 })"
    ev("itemMenu.popup(40, 40)")

    def read_menu():
        out["menuIsGlass"] = ev("%s(itemMenu.background)" % glass)
        out["menuBackdropSet"] = ev("itemMenu.backdrop !== null")
        ev("itemMenu.close()")
        ev('toast("deneme")')
        later(250, read_toast)

    def read_toast():
        pill = "%s(contentItem, 'toastPill')" % _FIND
        out["toastIsGlass"] = ev("%s(%s)" % (glass, pill))
        out["toastBackdropOk"] = ev("%s.backdrop === contentRoot" % pill)
        # çizgi TabStrip'in alt öğesi olarak aranır; şerit tek sekmede gizli olsa da ağaçta durur
        out["tabStripHasBottomLine"] = ev("(function () { var t = %s(contentItem, 'tabStrip');"
                                          " return !!t && !!%s(t, 'bottomLine') })()" % (_FIND, _FIND))
        out["tabStripFound"] = ev("%s(contentItem, 'tabStrip') !== null" % _FIND)
        done()
    later(300, read_menu)


SCENARIOS = {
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
