#!/usr/bin/env python3
"""Performans bütçesi ölçümü: büyük klasörde model, pencere açılışı ve kaydırma.

    tools/benchmark_perf.py                  5000 dosyalık yapay klasörde ölçer, tabloyu basar
    tools/benchmark_perf.py --files 20000    başka boyutta
    tools/benchmark_perf.py --check          bütçe aşılırsa çıkış kodu 1 (sürüm öncesi denetim)
    tools/benchmark_perf.py --json           makinece okunur çıktı
    tools/benchmark_perf.py --platform ""    gerçek ekranda (varsayılan: ekransız "offscreen")

Bütçeler (BUDGETS): klasöre girişte modelin hazır olması ≤ 50 ms, pencerenin ilk karesi ≤ 1200 ms,
kaydırırken ortalama ≥ 55 kare/sn. Her ölçüm ayrı bir alt süreçte, geçici HOME/XDG dizinleriyle yapılır:
gerçek ayarlara, önbelleğe ve geçmişe dokunulmaz, ölçümler birbirini ısıtmaz (QML derleme önbelleği hariç:
ilk açılış onu doldurur, raporlanan açılış süresi sonraki denemelerin en iyisidir).

Kare hızı pencere sisteminin gerçekten çizdiği karelerden (QQuickWindow.frameSwapped) hesaplanır. Ekransız
kipte dikey eşitleme olmadığından sayı "saniyede kaç kare çizilebildi" anlamına gelir; ekran kartının gerçek
davranışı için `--platform ""` ile masaüstünde çalıştırın.
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ölçüt → (sınır, yön, birim, açıklama); yön "max": değer sınırı aşmamalı, "min": altına düşmemeli
BUDGETS = {
    "model_ms": (50, "max", "ms", "klasöre giriş: model hazır"),
    "open_ms": (1200, "max", "ms", "pencere açılışı: ilk kare"),
    "scroll_fps": (55, "min", "kare/sn", "kaydırma: ortalama kare hızı"),
}
EXTS = ["txt", "png", "jpg", "pdf", "mp4", "tar.gz", "zip", "py", "md", "html", "svg", "odt", "bin", ""]


def make_folder(root, n):
    """n öğelik yapay klasör: çoğu dosya (karışık uzantılı, küçük), her yirmide biri klasör."""
    os.makedirs(root, exist_ok=True)
    for i in range(n):
        if i % 20 == 0:
            os.mkdir(os.path.join(root, "klasor_%05d" % i))
            continue
        ext = EXTS[i % len(EXTS)]
        with open(os.path.join(root, "dosya_%05d%s" % (i, "." + ext if ext else "")), "wb") as fh:
            fh.write(b"x" * (i % 7))
    return root


def evaluate(results, budgets=None):
    """Ölçümleri bütçeyle karşılaştırır: [{key, value, limit, unit, what, ok}]. Ölçülemeyen (None) değer
    geçmiş sayılmaz ama aşılmış da sayılmaz: ok = None."""
    rows = []
    for key, (limit, direction, unit, what) in (budgets or BUDGETS).items():
        value = results.get(key)
        if value is None:
            ok = None
        elif direction == "max":
            ok = value <= limit
        else:
            ok = value >= limit
        rows.append({"key": key, "value": value, "limit": limit, "direction": direction, "unit": unit,
                     "what": what, "ok": ok})
    return rows


def frame_stats(stamps):
    """Kare zaman damgalarından (sn) hız: ortalama kare/sn, ortanca ve en kötü kare süresi (ms)."""
    if len(stamps) < 3:
        return {"frames": len(stamps), "fps": None, "median_ms": None, "p95_ms": None, "worst_ms": None}
    deltas = sorted((b - a) * 1000 for a, b in zip(stamps, stamps[1:]))
    span = stamps[-1] - stamps[0]
    return {"frames": len(stamps), "fps": (len(stamps) - 1) / span if span > 0 else None,
            "median_ms": statistics.median(deltas), "p95_ms": deltas[min(len(deltas) - 1, int(len(deltas) * 0.95))],
            "worst_ms": deltas[-1]}


# ---------------------------------------------------------------------------------------------- alt süreçler
def _child_model(folder):
    """Yalnızca model: klasör yolunu verip yüklenmesini bekler (QML yok)."""
    sys.path.insert(0, ROOT)
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication(["arbor-bench"])
    from backend import model as M
    best = None
    for _ in range(3):
        t = time.perf_counter()
        m = M.FolderModel()
        m.path = folder
        end = time.monotonic() + 30
        while m.loading and time.monotonic() < end:
            QCoreApplication.processEvents()
        ms = (time.perf_counter() - t) * 1000
        rows = m.rowCount()
        best = ms if best is None else min(best, ms)
        m.deleteLater()
    del app
    return {"model_ms": best, "rows": rows}


def _child_window(folder, seconds):
    """Gerçek pencere: ilk kareye kadar geçen süre, içerik hazır olana kadar geçen süre, ardından kaydırma."""
    t0 = time.perf_counter()
    sys.path.insert(0, ROOT)
    sys.argv = ["main.py", "--standalone", folder]
    import main
    from PySide6.QtCore import QTimer
    from PySide6.QtQml import QQmlExpression
    app, engine = main.build(sys.argv)
    win = engine.rootObjects()[0]
    ctx = engine.contextForObject(win)
    res = {"open_ms": None, "ready_ms": None, "rows": 0}
    stamps = []
    state = {"scrolling": False, "dir": 1, "last_y": None, "stuck": 0}

    def ev(js):
        e = QQmlExpression(ctx, win, js)
        r = e.evaluate()
        r = r[0] if isinstance(r, tuple) else r
        return r.toVariant() if hasattr(r, "toVariant") else r

    find = ("(function f(it, n) { if (it.objectName === n) return it; var c = it.children || [];"
            " for (var i = 0; i < c.length; i++) { var r = f(c[i], n); if (r) return r } return null })")
    fv = "%s(contentItem, 'folderView')" % find

    def on_frame():
        now = time.perf_counter()
        if res["open_ms"] is None:
            res["open_ms"] = (now - t0) * 1000
        if state["scrolling"]:
            stamps.append(now)
    win.frameSwapped.connect(on_frame)

    def wait_ready():
        rows = ev(fv + ".model.count") or 0
        if rows and not ev(fv + ".model.loading"):
            res["ready_ms"] = (time.perf_counter() - t0) * 1000
            res["rows"] = int(rows)
            ev("setViewMode('grid')")
            QTimer.singleShot(300, start_scroll)
        elif time.perf_counter() - t0 > 30:
            app.quit()
        else:
            QTimer.singleShot(5, wait_ready)

    tick = QTimer()
    tick.setInterval(8)         # kareden sık: her kare için yeni bir konum hazır olsun

    def step():
        y = ev(fv + ".activeView.contentY")
        if y == state["last_y"]:
            state["stuck"] += 1
            if state["stuck"] >= 2:         # uca dayandı: yön değiştir
                state["dir"] = -state["dir"]
                state["stuck"] = 0
        else:
            state["stuck"] = 0
        state["last_y"] = y
        ev("%s.scrollBy(%d, false)" % (fv, 48 * state["dir"]))
        win.update()
    tick.timeout.connect(step)

    def start_scroll():
        state["scrolling"] = True
        tick.start()
        QTimer.singleShot(int(seconds * 1000), stop_scroll)

    def stop_scroll():
        tick.stop()
        state["scrolling"] = False
        res["scroll"] = frame_stats(stamps)
        res["scroll_fps"] = res["scroll"]["fps"]
        app.quit()

    QTimer.singleShot(0, wait_ready)
    QTimer.singleShot(60000, app.quit)
    app.exec()
    main.shutdown(engine)
    return res


def _run_child(mode, folder, home, platform, seconds=2.0):
    env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=os.path.join(home, "cfg"),
               XDG_CACHE_HOME=os.path.join(home, "cache"), XDG_DATA_HOME=os.path.join(home, "data"),
               XDG_STATE_HOME=os.path.join(home, "state"))
    if platform:
        env["QT_QPA_PLATFORM"] = platform
    else:
        env.pop("QT_QPA_PLATFORM", None)
    r = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "--child", mode, "--folder", folder,
                        "--seconds", str(seconds)], capture_output=True, text=True, timeout=180, env=env, cwd=ROOT)
    line = next((ln for ln in reversed(r.stdout.splitlines()) if ln.startswith("BENCH ")), None)
    if r.returncode != 0 or line is None:
        raise RuntimeError("ölçüm süreci başarısız (%s): %s" % (mode, (r.stderr or r.stdout).strip()[-800:]))
    return json.loads(line[6:])


def run(files=5000, seconds=2.0, platform="offscreen", opens=3):
    """Bütün ölçümleri yapar; sonuç sözlüğü: model_ms, open_ms, ready_ms, scroll_fps, scroll{…}, rows, files."""
    with tempfile.TemporaryDirectory(prefix="arbor-bench-") as tmp:
        folder = make_folder(os.path.join(tmp, "buyuk"), files)
        home = os.path.join(tmp, "ev")
        os.makedirs(os.path.join(home, "data"))
        out = {"files": files, "platform": platform or "(masaüstü)"}
        out.update(_run_child("model", folder, home, platform))
        # ilk açılış QML derleme önbelleğini doldurur: sayılmaz
        _run_child("window", folder, home, platform, 0.2)
        best = None
        for _ in range(max(1, opens)):
            w = _run_child("window", folder, home, platform, seconds)
            if best is None or (w["open_ms"] or 1e9) < (best["open_ms"] or 1e9):
                best = w
        out.update(best)
        return out


def format_table(results):
    lines = ["Arbor performans ölçümü: %d öğe, %s" % (results.get("files", 0), results.get("platform", ""))]
    for row in evaluate(results):
        value = "ölçülemedi" if row["value"] is None else "%.0f %s" % (row["value"], row["unit"])
        mark = {True: "geçti", False: "AŞILDI", None: "—"}[row["ok"]]
        sign = "≤" if row["direction"] == "max" else "≥"
        lines.append("  %-34s %14s   (bütçe %s %g %s)   %s" % (row["what"], value, sign, row["limit"], row["unit"], mark))
    if results.get("ready_ms") is not None:
        lines.append("  %-34s %14s" % ("içerik hazır (pencere + liste)", "%.0f ms" % results["ready_ms"]))
    sc = results.get("scroll") or {}
    if sc.get("fps") is not None:
        lines.append("  %-34s %14s" % ("kare süresi ortanca / %95 / en kötü",
                                       "%.1f / %.1f / %.1f ms" % (sc["median_ms"], sc["p95_ms"], sc["worst_ms"])))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Arbor performans bütçesi ölçümü")
    ap.add_argument("--files", type=int, default=5000, help="yapay klasördeki öğe sayısı (varsayılan 5000)")
    ap.add_argument("--seconds", type=float, default=2.0, help="kaydırma ölçümünün süresi")
    ap.add_argument("--platform", default="offscreen", help='Qt platformu; gerçek ekran için ""')
    ap.add_argument("--opens", type=int, default=3, help="açılış kaç kez ölçülsün (en iyisi alınır)")
    ap.add_argument("--json", action="store_true", help="sonucu JSON olarak bas")
    ap.add_argument("--check", action="store_true", help="bütçe aşılırsa çıkış kodu 1")
    ap.add_argument("--child", choices=("model", "window"), help=argparse.SUPPRESS)
    ap.add_argument("--folder", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.child:
        res = _child_model(a.folder) if a.child == "model" else _child_window(a.folder, a.seconds)
        print("BENCH " + json.dumps(res), flush=True)
        return 0
    results = run(a.files, a.seconds, a.platform, a.opens)
    rows = evaluate(results)
    if a.json:
        print(json.dumps({"results": results, "budgets": rows}, ensure_ascii=False, indent=2))
    else:
        print(format_table(results))
    return 1 if a.check and any(r["ok"] is False for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
