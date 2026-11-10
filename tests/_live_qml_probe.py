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
from PySide6.QtCore import QPoint, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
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


def sen_selection(later, done):
    fv = "%s(contentItem, 'folderView')" % _FIND
    # her adlandırılmış nesne için ilk eşleşme yerine seçili/seçili olmayan hücreyi ayırt etmek için hepsini topla
    collect = ("(function () { var r = []; (function f(it) { if (it.objectName === '%s') r.push(it);"
               " var c = it.children || []; for (var i = 0; i < c.length; i++) f(c[i]) })(%s); return r })()")
    ev("Config.setReduceMotion(true)")
    ev("setViewMode('grid')")

    def pick():
        defer(fv + ".model.select(0, 0)")
        later(400, grid)

    def grid():
        # FileIcon'un objectName'i "fileIcon" kalır (test_theme onu arar): kartın kardeşi olarak bulunur
        icons = ("(function (c) { return c.map(function (k) { return k.parent.children.filter(function (x)"
                 " { return x.objectName === 'fileIcon' })[0] }) })(%s)" % (collect % ("gridCard", fv)))
        cards = collect % ("gridCard", fv)
        out["cards"] = ev("%s.length" % cards)
        out["sel"] = evj("(function (c, ic, pl) { var o = []; for (var i = 0; i < c.length; i++) o.push({"
                         "bw: c[i].border.width, ca: c[i].color.a, y: ic[i].y, scale: ic[i].scale,"
                         " sel: c[i].parent.selected, pill: pl[i] ? pl[i].visible : null}); return o })(%s, %s, %s)"
                         % (cards, icons, collect % ("namePill", fv)))
        out["pillCount"] = ev("%s.length" % (collect % ("namePill", fv)))
        out["pillVisible"] = evj("(function (p) { var o = []; for (var i = 0; i < p.length; i++)"
                                 " o.push({v: p[i].visible, sel: p[i].parent.selected}); return o })(%s)"
                                 % (collect % ("namePill", fv)))
        ev("setViewMode('list')")
        later(400, lst)

    def lst():
        rows = collect % ("listRowBg", fv)
        out["rows"] = evj("(function (r) { var o = []; for (var i = 0; i < r.length; i++) o.push({"
                          "rad: r[i].radius, h: r[i].height, sel: r[i].parent.selected}); return o })(%s)" % rows)
        done()
    later(400, pick)


def sen_livecount(later, done):
    fv = "%s(contentItem, 'folderView')" % _FIND
    ev("Config.setReduceMotion(true)")
    ev("setViewMode('grid')")
    count = ("(function () { var n = 0; (function f(it) { if (it.objectName === 'liveFolder') n++;"
             " var c = it.children || []; for (var i = 0; i < c.length; i++) f(c[i]) })(contentItem); return n })()")

    def pick():
        defer(fv + ".model.select(0, 0)")
        later(500, hover)

    def hover():
        icons = ("(function () { var r = []; (function f(it) { if (it.objectName === 'gridCard')"
                 " r.push(it.parent.children.filter(function (x) { return x.objectName === 'fileIcon' })[0]);"
                 " var c = it.children || []; for (var i = 0; i < c.length; i++) f(c[i]) })(%s); return r })()" % fv)
        # üzerine gelme: ikinci hücrenin ortasına gerçek fare olayı
        pt = evj("(function (ic) { var p = ic[1].mapToItem(null, ic[1].width / 2, ic[1].height / 2);"
                 " return {x: p.x, y: p.y} })(%s)" % icons)
        QTest.mouseMove(root, QPoint(int(pt["x"]), int(pt["y"])))
        later(1500, read)

    def read():
        out["live"] = ev(count)
        out["rows"] = ev(fv + ".model.count")
        done()
    later(400, pick)


def sen_enter(later, done):
    fv = "%s(contentItem, 'folderView')" % _FIND
    ev("Config.setReduceMotion(false)")
    ev("setViewMode('grid')")
    zin = "%s(%s, 'folderZoomAnim')" % (_FIND_DATA, fv)
    zout = "%s(%s, 'folderZoomBackAnim')" % (_FIND_DATA, fv)
    sums = ("(function (a) { var t = 0; for (var i = 0; i < a.animations.length; i++)"
            " t += a.animations[i].duration; return t })(%s)")
    out["root"] = None

    def start():
        out["root"] = ev(fv + ".model.path")
        out["rowsAtStart"] = ev(fv + ".model.count")
        out["normalIn"] = ev(sums % zin)
        out["normalOut"] = ev(sums % zout)
        defer(fv + ".activate(0, false)")
        later(2200, entered)

    def entered():
        out["inPath"] = ev(fv + ".model.path")
        out["inRuns"] = ev(zin + ".runs")
        vp = "%s(%s, 'folderViewport')" % (_FIND, fv)
        out["inScale"] = ev(vp + ".scale")
        out["inOpacity"] = ev(vp + ".opacity")
        defer(fv + ".back()")
        later(2200, left)

    def left():
        out["backPath"] = ev(fv + ".model.path")
        out["outRuns"] = ev(zout + ".runs")
        ev("Config.setReduceMotion(true)")
        out["reducedIn"] = ev(sums % zin)
        out["reducedOut"] = ev(sums % zout)
        defer(fv + ".activate(0, false)")
        later(800, reduced)

    def reduced():
        out["rPath"] = ev(fv + ".model.path")
        defer(fv + ".back()")
        later(800, reduced2)

    def reduced2():
        out["rBack"] = ev(fv + ".model.path")
        ev("Config.setReduceMotion(false)")
        done()
    later(600, start)


def sen_drag(later, done):
    fv = "%s(contentItem, 'folderView')" % _FIND
    deck = fv + ".dragDeck"
    ev("Config.setReduceMotion(true)")
    ev("setViewMode('grid')")
    # FileOps.drop yerine çağrıları yakalar
    collect = ("(function (n) { var r = []; (function f(it) { if (it.objectName === n) r.push(it);"
               " var c = it.children || []; for (var i = 0; i < c.length; i++) f(c[i]) })(%s); return r })" % fv)
    # 3 klasör, 2 dosya: ad sırası klasörler önce
    out["calls"] = []
    ev("(function (f) { f.dropHook = function (u, d, a) { f.dropLog = f.dropLog.concat([[String(u), d, a]]) } })(%s)" % fv)

    def pick():
        # dosya0, dosya1 seçili (satır 3, 4); hedef klasor0 (satır 0)
        defer(fv + ".model.select(3, 0)")
        later(200, more)

    def more():
        defer(fv + ".model.select(4, 2)")
        later(300, start)

    def start():
        out["selected"] = ev(fv + ".model.selectedPaths().length")
        defer("(function () { var p = %s; %s.deckPrepare('arbor-file:'); %s.deckBegin({x: 5, y: 5}) })()" % (fv + ".model.selectedPaths()", fv, fv))
        later(300, started)

    def started():
        out["count"] = ev(deck + ".count")
        out["active"] = ev(deck + ".active")
        out["badge"] = ev("%s(%s, 'deckBadge').visible" % (_FIND, deck))
        out["cards"] = ev("%s(%s, 'deckCards').children.length" % (_FIND, deck))
        out["opSel"] = evj("%s('fileIcon').map(function (i) { return i.parent.selected ? i.opacity : null }).filter(function (x) { return x !== null })" % collect)
        # sahte DropArea olayı: klasor0'a giriş
        enter = ("(function () { var d = %s('gridDrop'); var t = null; for (var i = 0; i < d.length; i++)"
                 " if (d[i].enabled && d[i].parent.path.indexOf('klasor0') >= 0) t = d[i]; return t })()" % collect)
        out["found"] = ev("!!" + enter)
        defer("(function () { var t = %s; t.parent.dropEnter() })()" % enter)
        later(1500, entered)
        out["_enter"] = enter

    def entered():
        enter = out.pop("_enter")
        icon = "(%s).parent.children.filter(function (x) { return x.objectName === 'fileIcon' })[0]" % enter
        out["dropOpen"] = ev(icon + ".dropOpen")
        out["angle"] = ev(icon + ".liveItem ? " + icon + ".liveItem.coverAngle : null")
        out["scale"] = ev(icon + ".scale")
        # seçili klasör olmadığı için ayrıca: seçili öğelerin DropArea'sı kapalı
        out["selDropEnabled"] = evj("%s('gridDrop').filter(function (d) { return d.parent.selected }).map(function (d) { return d.enabled })" % collect)
        defer("(function () { var t = %s; t.parent.dropIn(['file://' + %s.model.selectedPaths()[0]], 2) })()" % (enter, fv))
        out["_icon"] = icon
        later(600, dropped)

    def dropped():
        icon = out.pop("_icon")
        out["calls"] = evj(fv + ".dropLog")
        out["activeAfter"] = ev(deck + ".active")
        out["dropOpenAfter"] = ev(icon + ".dropOpen")
        out["opAfter"] = evj("%s('fileIcon').map(function (i) { return i.opacity })" % collect)
        # Esc/iptal: yeniden başlat, iptal et
        defer("%s.deckPrepare('arbor-file:'); %s.deckBegin({x: 1, y: 1})" % (fv, fv))
        later(300, cancel)

    def cancel():
        out["activeAgain"] = ev(deck + ".active")
        out["opDuring"] = evj("%s('fileIcon').map(function (i) { return i.parent.selected ? i.opacity : null }).filter(function (x) { return x !== null })" % collect)
        defer("%s.end(false, null)" % deck)
        later(200, cancelled)

    def cancelled():
        out["activeCancelled"] = ev(deck + ".active")
        out["opCancelled"] = evj("%s('fileIcon').map(function (i) { return i.opacity })" % collect)
        out["callsAfterCancel"] = evj(fv + ".dropLog.length")
        # dışarıdan sahte uri-list bırakma (deste yok): görünüm düzeyi DropArea
        defer("(function () { var d = %s('gridDrop').filter(function (x) { return x.enabled })[0];"
              " d.parent.dropIn(['file:///tmp/dis.txt'], 1) })()" % collect)
        later(300, ext)

    def ext():
        out["extCalls"] = evj(fv + ".dropLog")
        out["extActive"] = ev(deck + ".active")
        done()
    later(400, pick)


def sen_liquid(later, done):
    ev("Config.setReduceMotion(true)")
    bar = mk("LiquidBar", "width: 200; value: 0.32; glow: true", "lb")

    def go():
        b = bar
        fill = "%s(%s, 'liquidFill')" % (_FIND, b)
        glow = "%s(%s, 'liquidGlow')" % (_FIND, b)
        out["fillWidth"] = ev("(%s) ? (%s).width : null" % (fill, fill))
        out["hasGlow"] = ev("!!(%s)" % glow)
        out["infiniteLoops"] = ev(
            "(function (root) { if (!root) return -1; var n = 0; (function f(o) { if (!o) return;"
            " if (o.loops === Animation.Infinite) n++; var d = o.data || [];"
            " for (var i = 0; i < d.length; i++) f(d[i]); var c = o.children || [];"
            " for (var j = 0; j < c.length; j++) if (d.indexOf(c[j]) < 0) f(c[j]); })(root); return n })(%s)" % b
        )
        ev("Config.setTheme('grafit')")
        out["grafitTop"] = ev("(%s) ? String((%s).topColor) : null" % (b, b))
        out["grafitBottom"] = ev("(%s) ? String((%s).bottomColor) : null" % (b, b))
        ev("Config.setTheme('sut')")
        out["sutTop"] = ev("(%s) ? String((%s).topColor) : null" % (b, b))
        out["sutBottom"] = ev("(%s) ? String((%s).bottomColor) : null" % (b, b))
        ev("Config.setTheme('renk')")
        out["renkTop"] = ev("(%s) ? String((%s).topColor) : null" % (b, b))
        out["renkBottom"] = ev("(%s) ? String((%s).bottomColor) : null" % (b, b))
        ev("Config.setTheme('grafit')")
        sb = "%s(contentItem, 'sidebarPanel')" % _FIND
        out["sidebar"] = evj(
            "(function (sb) { var drives = []; (function f(it) { if (!it) return;"
            " if (it.isDrive === true && it.entry && it.entry.mounted !== false) drives.push(it);"
            " var c = it.children || []; for (var i = 0; i < c.length; i++) f(c[i]) })(sb);"
            " var liq = 0, r4 = 0; for (var d = 0; d < drives.length; d++) {"
            " (function g(it) { if (it.objectName === 'liquidFill') liq++;"
            " if (it.height === 4 && it.radius === 2) r4++;"
            " var c = it.children || []; for (var i = 0; i < c.length; i++) g(c[i]) })(drives[d]); }"
            " return {drives: drives.length, liquidCount: liq, rect4Count: r4} })(%s)" % sb
        )
        ev("Config.setReduceMotion(false)")
        done()
    later(300, go)


def _mk_jobcard(extra_info="", name="jc"):
    ev("Qt.callLater(function () {"
       " var s = Qt.createQmlObject('import QtQuick; QtObject {"
       " property bool busy: true;"
       " property real progress: 0.4;"
       " property bool indeterminate: false;"
       " property string jobTitle: \"Kopyalanıyor: 10 öğe\";"
       " property int cancelCalls: 0;"
       " function cancel() { cancelCalls++ }"
       " property var jobInfo: ({"
       " kind: \"copy\", srcDir: %s, srcIcon: \"arbor-folder:pictures:\","
       " dstDir: %s, dstIcon: \"arbor-folder::\","
       " files: 10, filesDone: 3, bytes: 1000, bytesDone: 400,"
       " sizeText: \"400 B / 1,0 KB\", speedText: \"500 B/sn\", etaText: \"2 sn kaldı\","
       " icons: [\"arbor-file:image/png:PNG\"]%s })"
       " }', contentItem, %s);"
       " var c = Qt.createQmlObject('import QtQuick; JobCard { }', contentItem, %s);"
       " c.objectName = '%s';"
       " c.source = s;"
       " })" % (json.dumps(photo_dir), json.dumps(target), extra_info, _QML_URL, _QML_URL, name))
    jc = "%s(contentItem, '%s')" % (_FIND, name)
    return jc, "(%s).source" % jc


def sen_jobcard(later, done):
    ev("Config.setReduceMotion(false)")
    jc, src = _mk_jobcard()

    def step_b():
        lane = "%s(%s, 'jobLane')" % (_FIND, jc)
        sb = "%s(%s, 'jobSrcBack')" % (_FIND, jc)
        sf = "%s(%s, 'jobSrcFront')" % (_FIND, jc)
        db = "%s(%s, 'jobDstBack')" % (_FIND, jc)
        df = "%s(%s, 'jobDstFront')" % (_FIND, jc)
        p0 = "%s(%s, 'jobPaper0')" % (_FIND, jc)
        tube = "%s(%s, 'liquidBar')" % (_FIND, jc)
        fill = "%s(%s, 'liquidFill')" % (_FIND, jc)
        title = "%s(%s, 'jobTitleText')" % (_FIND, jc)
        eta = "%s(%s, 'jobEtaText')" % (_FIND, jc)
        size_t = "%s(%s, 'jobSizeText')" % (_FIND, jc)
        speed_t = "%s(%s, 'jobSpeedText')" % (_FIND, jc)

        out["srcBackZ"] = ev("(%s) ? (%s).z : null" % (sb, sb))
        out["srcFrontZ"] = ev("(%s) ? (%s).z : null" % (sf, sf))
        out["dstBackZ"] = ev("(%s) ? (%s).z : null" % (db, db))
        out["dstFrontZ"] = ev("(%s) ? (%s).z : null" % (df, df))
        out["paper0Z"] = ev("(%s) ? (%s).z : null" % (p0, p0))
        out["readyStatus"] = ev("Image.Ready")
        out["images"] = evj(
            "(function (root) { if (!root) return []; var r = []; (function f(it) {"
            " if (it.fillMode !== undefined && it.status !== undefined) r.push({n: it.objectName, s: it.status});"
            " var c = it.children || []; for (var i = 0; i < c.length; i++) f(c[i]) })(root); return r })(%s)" % lane
        )
        out["titleText"] = ev("(%s) ? (%s).text : null" % (title, title))
        out["etaText"] = ev("(%s) ? (%s).text : null" % (eta, eta))
        out["sizeText"] = ev("(%s) ? (%s).text : null" % (size_t, size_t))
        out["speedText"] = ev("(%s) ? (%s).text : null" % (speed_t, speed_t))
        out["paperVisibleNormal"] = ev("(%s) ? (%s).visible : null" % (p0, p0))

        ev("Config.setReduceMotion(true)")
        out["paperVisibleReduced"] = ev("(%s) ? (%s).visible : null" % (p0, p0))
        out["tubeWidth"] = ev("(%s) ? (%s).width : null" % (tube, tube))
        out["fillWidth"] = ev("(%s) ? (%s).width : null" % (fill, fill))

        ev("(%s).indeterminate = true" % src)
        out["indeterminateFillWidth"] = ev("(%s) ? (%s).width : null" % (fill, fill))
        ev("Config.setReduceMotion(false)")
        out["nonPaperInfiniteLoops"] = ev(
            "(function (root) { if (!root) return -1; var n = 0; (function f(o) { if (!o) return;"
            " if (o.loops === Animation.Infinite && String(o.objectName || '').indexOf('jobPaper') !== 0) n++;"
            " var d = o.data || []; for (var i = 0; i < d.length; i++) f(d[i]);"
            " var c = o.children || []; for (var j = 0; j < c.length; j++) if (d.indexOf(c[j]) < 0) f(c[j]);"
            " })(root); return n })(%s)" % jc
        )
        ev("(%s).indeterminate = false" % src)

        ev("(%s).busy = false" % src)
        out["doneTitle"] = ev("(%s) ? (%s).text : null" % (title, title))
        out["donePaperVisible"] = ev("(%s) ? (%s).visible : null" % (p0, p0))
        later(1900, step_c)

    def step_c():
        out["afterDoneVisible"] = ev("(%s) ? (%s).visible : null" % (jc, jc))
        ev("(%s).busy = true" % src)
        later(500, step_d)

    def step_d():
        btn = "%s(%s, 'jobCancelButton')" % (_FIND, jc)
        title = "%s(%s, 'jobTitleText')" % (_FIND, jc)
        ev("if (%s) (%s).clicked()" % (btn, btn))
        out["cancelCalls"] = ev("(%s) ? (%s).cancelCalls : null" % (src, src))
        ev("(%s).busy = false" % src)
        out["cancelCardVisible"] = ev("(%s) ? (%s).visible : null" % (jc, jc))
        out["cancelTitle"] = ev("(%s) ? (%s).text : null" % (title, title))
        ev("(%s).busy = true" % src)
        later(200, step_e)

    def step_e():
        out["shortVisibleDuring"] = ev("(%s) ? (%s).visible : null" % (jc, jc))
        ev("(%s).busy = false" % src)
        later(300, step_f)

    def step_f():
        title = "%s(%s, 'jobTitleText')" % (_FIND, jc)
        out["shortVisibleAfter"] = ev("(%s) ? (%s).visible : null" % (jc, jc))
        out["shortTitle"] = ev("(%s) ? (%s).text : null" % (title, title))
        done()

    later(900, step_b)


def sen_jobcard_delete(later, done):
    jc, _src = _mk_jobcard(', dstDir: "", dstIcon: ""', "jcDel")

    def check():
        db = "%s(%s, 'jobDstBack')" % (_FIND, jc)
        df = "%s(%s, 'jobDstFront')" % (_FIND, jc)
        out["dstBackVisible"] = ev("(%s) ? (%s).visible : false" % (db, db))
        out["dstFrontVisible"] = ev("(%s) ? (%s).visible : false" % (df, df))
        done()

    later(600, check)


def sen_jobcard_convert(later, done):
    jc, _src = _mk_jobcard(', targetIcon: "arbor-file:image/webp:WEBP"', "jcConv")

    def check():
        t0 = "%s(%s, 'jobPaperTarget0')" % (_FIND, jc)
        out["hasTarget0"] = ev("!!(%s)" % t0)
        done()

    later(600, check)


_FIND_QL = ("(function f(o) { if (!o) return null;"
            " if (o.objectName === 'quickLook' || (typeof o.showRow === 'function' && typeof o.goPage === 'function')) return o;"
            " var d = o.data || []; for (var i = 0; i < d.length; i++) { var r = f(d[i]); if (r) return r }"
            " return null })(contentItem.Window.window)")


def sen_quicklook(later, done):
    fv = "%s(contentItem, 'folderView')" % _FIND
    ql = _FIND_QL
    out["photoDir"] = photo_dir
    ev("Config.setReduceMotion(false)")
    defer("%s.go(%s)" % (fv, json.dumps(photo_dir)))

    def select_first():
        defer("%s.model.select(0, 0)" % fv)
        later(200, open_ql)

    def open_ql():
        ev("Qt.callLater(function () {"
           " var spy = Qt.createQmlObject('import QtQuick; Item { id: spyRoot; objectName: \"qlOpenWithSpy\";"
           " property var calls: []; Connections { id: conn; ignoreUnknownSignals: true;"
           " function onOpenWith(p, a) { spyRoot.calls = spyRoot.calls.concat([p]) } }"
           " function bind(t) { conn.target = t } }', contentItem, %s);"
           " spy.bind(%s);"
           " })" % (_QML_URL, ql))
        defer("(%s).toggle()" % ql)
        later(1600, inspect_open)

    def inspect_open():
        ci = "(%s).contentItem" % ql
        scrim = "%s(%s, 'blurScrim')" % (_FIND, ci)
        icon = "%s(%s, 'qlIcon')" % (_FIND, ci)
        strip = "%s(%s, 'qlStrip')" % (_FIND, ci)
        prev_b = "%s(%s, 'qlPrev')" % (_FIND, ci)
        next_b = "%s(%s, 'qlNext')" % (_FIND, ci)
        ow_b = "%s(%s, 'qlOpenWith')" % (_FIND, ci)
        spy = "%s(contentItem, 'qlOpenWithSpy')" % _FIND

        out["hasBlurScrim"] = ev("!!(%s)" % scrim)
        out["scrimHasBackdrop"] = ev("!!(%s && (%s).backdrop)" % (scrim, scrim))
        out["scrimBlurEnabled"] = ev(
            "(function (s) { if (!s) return false; var ok = false;"
            " (function f(it) { if (it.blurEnabled === true) ok = true;"
            " var c = it.children || []; for (var i = 0; i < c.length; i++) f(c[i]) })(s);"
            " return ok })(%s)" % scrim
        )
        out["iconHasThumb"] = ev("!!(%s && (%s).hasThumb)" % (icon, icon))
        out["fallbackVisible"] = ev(
            "(function (root) { var fb = %s(root, 'qlFallback');"
            " return fb ? fb.visible : true })(%s)" % (_FIND, ci)
        )
        out["stripCount"] = ev("(%s) ? (%s).count : -1" % (strip, strip))
        out["stripCurrentIndex"] = ev("(%s) ? (%s).currentIndex : -1" % (strip, strip))

        strip_items = evj(
            "(function (s) { if (!s || !s.contentItem) return []; var r = [];"
            " var c = s.contentItem.children || [];"
            " for (var i = 0; i < c.length; i++) {"
            "   var it = c[i]; if (it.index === undefined) continue;"
            "   var ring = %s(it, 'qlStripRing');"
            "   r.push({idx: it.index, y: it.y, op: it.opacity, ring: ring ? ring.visible : false});"
            " }"
            " r.sort(function (a, b) { return a.idx - b.idx });"
            " return r })(%s)" % (_FIND, strip)
        ) or []
        out["stripItems"] = strip_items

        # openWith tıklaması (row 0 = p0.png)
        ev("if (%s) (%s).clicked()" % (ow_b, ow_b))
        out["openWithCalls"] = evj("(%s) ? (%s).calls : []" % (spy, spy))
        ev("(function () { var m = %s(contentItem.Window.window, 'openWithMenu'); if (m && m.opened) m.close() })()" % _FIND_DATA)
        ev("if ((%s).contentItem) (%s).contentItem.forceActiveFocus()" % (ql, ql))

        out["prevEnabledAt0"] = ev("(%s) ? (%s).enabled : null" % (prev_b, prev_b))
        out["nextEnabledAt0"] = ev("(%s) ? (%s).enabled : null" % (next_b, next_b))
        ev("if (%s) (%s).clicked()" % (next_b, next_b))
        out["rowAfterNext"] = ev("(%s).row" % ql)

        # son öğeye git (row 2)
        ev("(%s).showRow(2)" % ql)
        out["nextEnabledAtLast"] = ev("(%s) ? (%s).enabled : null" % (next_b, next_b))
        ev("(%s).showRow(99)" % ql)
        out["rowAfter99"] = ev("(%s).row" % ql)

        # klavye kısayolları: row 0'a dön -> Sağ ok -> Esc -> tekrar aç -> Boşluk
        ev("(%s).showRow(0)" % ql)
        QTest.keyClick(root, Qt.Key_Right)
        out["rowAfterKeyRight"] = ev("(%s).row" % ql)
        QTest.keyClick(root, Qt.Key_Escape)
        later(250, after_esc)

    def after_esc():
        out["openedAfterEsc"] = ev("(%s).opened" % ql)
        defer("(%s).toggle()" % ql)
        later(300, after_reopen)

    def after_reopen():
        out["openedReopen"] = ev("(%s).opened" % ql)
        QTest.keyClick(root, Qt.Key_Space)
        later(250, after_space)

    def after_space():
        out["openedAfterSpace"] = ev("(%s).opened" % ql)
        max_dur = (
            "(function (q) { if (!q || !q.enter) return -1; var m = 0;"
            " (function f(o) { if (!o) return; if (typeof o.duration === 'number' && o.duration > m) m = o.duration;"
            " var a = o.animations || []; for (var i = 0; i < a.length; i++) f(a[i]);"
            " var d = o.data || []; for (var j = 0; j < d.length; j++) f(d[j]); })(q.enter);"
            " return m })(%s)" % ql
        )
        ev("Config.setReduceMotion(false)")
        out["enterNormalMaxDur"] = ev(max_dur)
        ev("Config.setReduceMotion(true)")
        out["enterReducedMaxDur"] = ev(max_dur)
        ev("Config.setReduceMotion(false)")
        done()

    later(500, select_first)


def sen_quicklook_large(later, done):
    fv = "%s(contentItem, 'folderView')" % _FIND
    ql = _FIND_QL
    ev("Config.setReduceMotion(true)")

    def pick():
        defer("%s.model.select(0, 0)" % fv)
        later(200, open_ql)

    def open_ql():
        defer("(%s).toggle()" % ql)
        later(400, read)

    def read():
        ci = "(%s).contentItem" % ql
        strip = "%s(%s, 'qlStrip')" % (_FIND, ci)
        out["stripCount"] = ev("(%s) ? (%s).count : -1" % (strip, strip))
        out["stripDelegates"] = ev(
            "(function (s) { if (!s || !s.contentItem) return -1; var n = 0;"
            " var c = s.contentItem.children || [];"
            " for (var i = 0; i < c.length; i++) if (c[i].index !== undefined) n++;"
            " return n })(%s)" % strip
        )
        ev("Config.setReduceMotion(false)")
        done()

    later(500, pick)


def sen_dialogs(later, done):
    """Plan 9.2: iletişim pencerelerinde odak tuzağı (Tab/Shift+Tab pencerede kalır), Esc vazgeçer, Enter onaylar."""
    cnt = mk("Item", "property int n: 0; property string last: ''", "cnt")
    seg = mk("Segmented", "accessibleName: 'Kip'; value: 'a'; property int picks: 0; onPicked: picks++;"
             " options: [{ value: 'a', label: 'A' }, { value: 'b', label: 'B' }, { value: 'c', label: 'C' }]", "seg")
    chk = mk("PCheckBox", "text: 'x'", "chk")
    inside = ("(function (d) { var it = activeFocusItem; while (it) { if (it === d.contentItem) return true;"
              " it = it.parent } return false })(%s)")
    res = out["dialogs"] = {}
    for i in range(2):
        open(os.path.join(target, "ad%d.txt" % i), "w").write("x")
    steps = []

    def tab_walk(dlg, n):
        """n kez Tab, sonra n kez Shift+Tab: her adımda odak pencerenin içinde mi; kaç ayrı öğe gezildi."""
        ins, seen = [], set()
        for key, mod in [(Qt.Key_Tab, Qt.NoModifier)] * n + [(Qt.Key_Backtab, Qt.ShiftModifier)] * n:
            QTest.keyClick(root, key, mod)
            ins.append(bool(ev(inside % dlg)))
            seen.add(ev("String(activeFocusItem)"))
        return {"inside": all(ins), "distinct": len(seen)}

    base = {"n": 0}

    def dialog(name, opener, tabs, check):
        def start():
            base["n"] = ev(cnt + ".n")
            ev(opener)
            later(250, opened)

        def opened():
            r = res[name] = {"opened": ev(name + ".opened"), "focusInside": bool(ev(inside % name))}
            r["first"] = ev("activeFocusItem ? String(activeFocusItem) : ''")
            r.update(tab_walk(name, tabs))
            QTest.keyClick(root, Qt.Key_Escape)
            later(250, escaped)

        def escaped():
            res[name]["closedByEsc"] = not ev(name + ".opened")
            res[name]["acceptedAfterEsc"] = ev(cnt + ".n") - base["n"]
            check(next_step)
        steps.append(start)

    def next_step():
        if steps:
            steps.pop(0)()
        else:
            finish()

    ask = "(function (c) { confirm.ask('Başlık', 'İleti', 'Sil', function () { c.n++ }, %s) })(" + cnt + ")"

    def confirm_check(go):
        seq = [("return", Qt.Key_Return, "false"), ("enter", Qt.Key_Enter, "false"), ("safe", Qt.Key_Return, "true")]

        def run():
            if not seq:
                return go()
            label, key, safe = seq.pop(0)
            before = ev(cnt + ".n")
            ev(ask % safe)

            def press():
                QTest.keyClick(root, key)
                later(250, lambda: (res["confirm"].__setitem__(label, {
                    "closed": not ev("confirm.opened"), "accepted": ev(cnt + ".n") - before}), run()))
            later(250, press)
        run()

    def input_check(go):
        ev("(function (c) { input.ask('Ad', 'yer tutucu', 'Tamam', 'ilk', function (v) { c.n++; c.last = v }) })(%s)" % cnt)
        before = ev(cnt + ".n")

        def press():
            res["input"]["fieldFocused"] = "PTextField" in (ev("String(activeFocusItem)") or "")
            QTest.keyClick(root, Qt.Key_Return)
            later(250, lambda: (res["input"].update(closedByEnter=not ev("input.opened"),
                                                    accepted=ev(cnt + ".n") - before, value=ev(cnt + ".last")), go()))
        later(250, press)

    def nothing(go):
        go()

    def settings_check(go):
        res["settingsDialog"]["firstIsButton"] = "PButton" in res["settingsDialog"]["first"]
        go()

    dialog("confirm", ask % "false", 5, confirm_check)
    dialog("input", "input.ask('Ad', 'yer tutucu', 'Tamam', 'ilk', null)", 5, input_check)
    dialog("batchRename", "batchRename.start([%s])" % ", ".join(
        json.dumps(os.path.join(target, "ad%d.txt" % i)) for i in range(2)), 14, nothing)
    dialog("conflict", "(function () { conflict.items = [{name: 'a.txt', src: {}, dst: {}}]; conflict.index = 0;"
                       " conflict.open() })()", 8, nothing)
    dialog("settingsDialog", "settingsDialog.open()", 30, settings_check)

    def finish():
        # segment denetimi klavyeyle: Tab ile odaklanır, oklarla seçim değişir
        ev(seg + ".forceActiveFocus()")
        s = res["segmented"] = {"focus": ev(seg + ".activeFocus")}
        QTest.keyClick(root, Qt.Key_Right)
        s["afterRight"] = ev(seg + ".value")
        QTest.keyClick(root, Qt.Key_Right)
        QTest.keyClick(root, Qt.Key_Right)
        s["afterEnd"] = ev(seg + ".value")
        QTest.keyClick(root, Qt.Key_Left)
        s["afterLeft"] = ev(seg + ".value")
        s["picks"] = ev(seg + ".picks")
        s["ring"] = ev("(function (r) { return !!r })(%s(%s, 'focusRing'))" % (_FIND, seg))
        ev(chk + ".forceActiveFocus()")
        QTest.keyClick(root, Qt.Key_Tab)
        QTest.keyClick(root, Qt.Key_Backtab, Qt.ShiftModifier)
        res["checkboxRing"] = ev("(function (r) { return r ? r.visible : null })(%s(%s, 'focusRing'))" % (_FIND, chk))
        done()

    later(200, next_step)


def sen_loadbar(later, done):
    # klasör görünümünün "yükleniyor" çizgisi: sonsuz döngü, "Hareketleri azalt" açıkken hiç çalışmamalı
    fv = "%s(contentItem, 'folderView')" % _FIND
    bar = "%s(%s, 'loadBar')" % (_FIND, fv)
    delay = "%s(%s, 'loadDelay')" % (_FIND_DATA, fv)
    ev("Config.setReduceMotion(false)")
    out["hasBar"] = ev("!!(%s)" % bar)
    ev("(%s).shown = true" % delay)

    def normal():
        out["visibleNormal"] = ev(bar + ".visible")
        out["runningNormal"] = ev(bar + ".animating")
        out["widthNormal"] = ev("%s.width / %s.parent.width" % (bar, bar))
        ev("Config.setReduceMotion(true)")
        later(150, reduced)

    def reduced():
        out["visibleReduced"] = ev(bar + ".visible")
        out["runningReduced"] = ev(bar + ".animating")
        out["xReduced"] = ev(bar + ".x")
        out["widthReduced"] = ev("%s.width / %s.parent.width" % (bar, bar))
        ev("Config.setReduceMotion(false)")
        later(150, back)

    def back():
        out["runningBack"] = ev(bar + ".animating")
        ev("(%s).shown = false" % delay)
        done()

    later(150, normal)


SCENARIOS = {"dialogs": sen_dialogs, "loadbar": sen_loadbar, "liquid": sen_liquid, "jobcard": sen_jobcard, "jobcard_delete": sen_jobcard_delete, "jobcard_convert": sen_jobcard_convert, "quicklook": sen_quicklook, "quicklook_large": sen_quicklook_large, "drag": sen_drag, "enter": sen_enter, "selection": sen_selection, "livecount": sen_livecount, "shot": sen_shot, "layers": sen_layers, "lift": sen_lift, "cover": sen_cover, "gulp": sen_gulp, "switch": sen_switch}
if scenario not in SCENARIOS:
    sys.exit("bilinmeyen senaryo: %s (%s)" % (scenario, ", ".join(SCENARIOS)))

# senaryonun ihtiyacı olan klasör içeriği (pencere açılmadan önce)
if scenario in ("selection", "drag"):
    for i in range(3):
        os.makedirs(os.path.join(target, "klasor%d" % i))
    for i in range(2):
        open(os.path.join(target, "dosya%d.txt" % i), "w").write("x")
elif scenario == "enter":
    os.makedirs(os.path.join(target, "a", "b"))
    os.makedirs(os.path.join(target, "c"))
elif scenario == "livecount":
    for i in range(600):
        os.makedirs(os.path.join(target, "k%03d" % i))
elif scenario == "quicklook_large":
    for i in range(600):
        open(os.path.join(target, "d%03d.txt" % i), "w").write("merhaba")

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
