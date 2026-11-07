"""Canlı cam klasör (qml/LiveFolder.qml, FileIcon.live) probu: gerçek Arbor penceresinde ekransız çalışır, JSON basar.
HOME ve XDG_* çağıran tarafından geçici verilir (tests/test_live.py → run_probe).

    python3 tests/_live_qml_probe.py SENARYO KLASÖR

Senaryo `def sen_ad(later, done)`; sözlüğe eklenir. `ev`/`evj` QML ifadesi değerlendirir, sonuç `out`a yazılır.
Probun içinde `photo_dir` (fotoğraflı klasör) ve `mk(tip, özellikler)` (qml/ içinde nesne yaratır) hazırdır.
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
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtQml import QQmlExpression  # noqa: E402

_QML_URL = json.dumps("file://" + os.path.join(ROOT, "qml", "_probe.qml"))
_FIND = "(function f(it, n) { if (it.objectName === n) return it; var c = it.children || [];" \
        " for (var i = 0; i < c.length; i++) { var r = f(c[i], n); if (r) return r } return null })"
# tüm veri ağacında (Animation'lar çocuk değil data'dadır) arar
_FIND_DATA = "(function f(o, n) { if (!o) return null; if (o.objectName === n) return o; var c = o.data || [];" \
             " for (var i = 0; i < c.length; i++) { var r = f(c[i], n); if (r) return r } return null })"


def ev(js):
    e = QQmlExpression(ctx, root, js)
    r = e.evaluate()
    if e.hasError():
        out["errors"].append(e.error().toString())
    r = r[0] if isinstance(r, tuple) else r
    return r.toVariant() if hasattr(r, "toVariant") else r


def evj(js):
    r = ev("JSON.stringify(%s)" % js)
    return json.loads(r) if isinstance(r, str) else None


def mk(typ, props, name):
    """qml/ içinde `typ { props }` yaratır (olay döngüsünde, ~50 ms sonra hazır), objectName = name."""
    # olay döngüsünden yaratılır (Qt.callLater): ev içinde GIL tutulurken sağlayıcı iş parçacığı Python'a girmeye
    # çalışıp QQuickPixmap kilidinde kilitlenir; yaratmadan sonra `later` ile beklenmeli
    ev("Qt.callLater(function () { var o = Qt.createQmlObject('import QtQuick; %s { %s }', contentItem, %s);"
       " o.objectName = '%s' })" % (typ, props.replace("'", "\\'"), _QML_URL, name))
    return "%s(contentItem, '%s')" % (_FIND, name)


def _make_photos(base):
    d = os.path.join(base, "photos")
    os.makedirs(d, exist_ok=True)
    for i, col in enumerate(("#c0392b", "#2980b9", "#27ae60")):
        img = QImage(320, 240, QImage.Format_RGB32)
        img.fill(QColor(col))
        img.save(os.path.join(d, "p%d.png" % i))
    return d


def sen_layers(later, done):
    live = mk("LiveFolder", "size: 128; path: %s; iconName: 'arbor-folder:'" % json.dumps(photo_dir), "lf")

    def read():
        out["images"] = evj("(function (lf) { var r = []; (function f(it) { if (it.status !== undefined"
                            " && it.source !== undefined) r.push({n: it.objectName, s: it.status,"
                            " w: it.implicitWidth}); var c = it.children || [];"
                            " for (var i = 0; i < c.length; i++) f(c[i]) })(lf); return r })(%s)" % live)
        out["ready"] = ev(live + ".ready")
        out["readyStatus"] = ev("Image.Ready")
        done()
    later(1500, read)


def sen_lift(later, done):
    live = mk("LiveFolder", "size: 160; path: %s; iconName: 'arbor-folder:'" % json.dumps(photo_dir), "lf")

    def go():
        c = "%s(%s, 'liveContent')" % (_FIND, live)
        out["y0"] = ev(c + ".y")
        ev(live + ".lift = 1")
        out["y1"] = ev(c + ".y")
        out["expected"] = -13 * 160 / 200
        done()
    later(150, go)


def sen_cover(later, done):
    live = mk("LiveFolder", "size: 200; path: %s; iconName: 'arbor-folder:'" % json.dumps(photo_dir), "lf")

    def go():
        cover = "%s(%s, 'liveCover')" % (_FIND, live)
        rot = cover + ".transform[0]"
        ev(live + ".coverAngle = -40")
        out["angle"] = ev(rot + ".angle")
        out["originY"] = ev(rot + ".origin.y")
        out["axisX"] = ev(rot + ".axis.x")
        # üst kenar eğilince nereye düşer (perspektif yönü): kapağın üst orta noktası
        out["topY"] = ev("%s.mapToItem(%s, 100, 58).y" % (cover, live))
        out["topSpan"] = ev("%s.mapToItem(%s, 200, 58).x - %s.mapToItem(%s, 0, 58).x" % (cover, live, cover, live))
        out["topYClosed"] = ev("(function () { %s.coverAngle = 0; return %s.mapToItem(%s, 100, 58).y })()"
                               % (live, cover, live))
        done()
    later(150, go)


def sen_gulp(later, done):
    live = mk("LiveFolder", "size: 128; path: %s; iconName: 'arbor-folder:'" % json.dumps(photo_dir), "lf")

    def go():
        anim = "%s(%s, 'gulpAnim')" % (_FIND_DATA, live)
        sums = ("(function (a) { var t = 0; for (var i = 0; i < a.animations.length; i++)"
                " t += a.animations[i].duration; return t })(%s)" % anim)
        ev("Config.setReduceMotion(false)")
        out["normal"] = ev(sums)
        ev("Config.setReduceMotion(true)")
        out["reduced"] = ev(sums)
        ev(live + ".gulp()")  # çökmeden çalışmalı
        ev("Config.setReduceMotion(false)")
        done()
    later(150, go)


def defer(js):
    """JS'i olay döngüsünde çalıştırır (görüntü yükleten atamalar için; bkz. mk). ~50 ms sonra etkisi görünür."""
    ev("Qt.callLater(function () { %s })" % js)


def sen_switch(later, done):
    icon = mk("FileIcon", "size: 128; isDir: true; path: %s; iconName: 'arbor-folder:'" % json.dumps(photo_dir), "fi")
    count = ("(function () { var n = 0; (function f(it) { if (it.objectName === 'liveFolder') n++;"
             " var c = it.children || []; for (var i = 0; i < c.length; i++) f(c[i]) })(%s); return n })()" % icon)

    def start():
        out["offDefault"] = ev(count)
        defer(icon + ".live = true")
        later(1500, read)

    def read():
        out["on"] = ev(count)
        out["shown"] = ev(icon + ".liveShown")
        out["baseOpacity"] = ev(icon + ".children[0].opacity")
        defer(icon + ".live = false")
        later(100, off)

    def off():
        out["off"] = ev(count)
        defer(icon + ".live = true; " + icon + ".size = 24")  # küçük boyda canlı klasör istenmez
        later(300, small)

    def small():
        out["small"] = ev(count)
        done()
    later(150, start)


def sen_shot(later, done):
    # ekran görüntüsü (elle kullanım): ARBOR_SHOT=<dosya.png> ile; kâğıtlar kalkık, kapak eğik
    live = mk("LiveFolder", "size: 300; x: 20; y: 20; lift: 1; coverAngle: -30; path: %s; iconName: 'arbor-folder:'"
              % json.dumps(photo_dir), "lf")

    def snap():
        ev("%s.grabToImage(function (r) { r.saveToFile(%s) })" % (live, json.dumps(os.environ["ARBOR_SHOT"])))
        later(800, done)
    later(1800, snap)


SCENARIOS = {"shot": sen_shot, "layers": sen_layers, "lift": sen_lift, "cover": sen_cover, "gulp": sen_gulp, "switch": sen_switch}
if scenario not in SCENARIOS:
    sys.exit("bilinmeyen senaryo: %s (%s)" % (scenario, ", ".join(SCENARIOS)))

app, engine = main.build(sys.argv)
root = engine.rootObjects()[0]
ctx = engine.contextForObject(root)
out = {"errors": [], "scenario": scenario}
photo_dir = _make_photos(os.environ["HOME"])


def later(ms, fn):
    QTimer.singleShot(ms, fn)


def run():
    try:
        SCENARIOS[scenario](later, app.quit)
    except Exception as e:
        out["errors"].append("%s: %s" % (type(e).__name__, e))
        app.quit()


QTimer.singleShot(300, run)
QTimer.singleShot(20000, app.quit)
app.exec()
main.shutdown(engine)
print(json.dumps(out))
