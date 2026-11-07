"""Sık gidilen klasörler (backend/frecency.py) ve komut paletindeki sıralama testleri.

    python3 -m unittest tests.test_frecency -v
"""
import json
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_state = tempfile.TemporaryDirectory(prefix="arbor-frecency-")
os.environ["XDG_STATE_HOME"] = _state.name
os.environ["XDG_CONFIG_HOME"] = os.path.join(_state.name, "cfg")

from PySide6.QtCore import QCoreApplication  # noqa: E402

app = QCoreApplication.instance() or QCoreApplication(sys.argv)
app.setOrganizationName("Arbor")

from backend import frecency  # noqa: E402
from backend.frecency import Frecency, path_match, rank_items, weight  # noqa: E402

HOUR, DAY, WEEK = 3600, 86400, 7 * 86400


def wait_for(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return cond()


class WeightTests(unittest.TestCase):
    def test_recent_visits_count_more(self):
        now = 1_000_000
        self.assertEqual(weight(10, now - 60, now), 40)
        self.assertEqual(weight(10, now - 5 * HOUR, now), 20)
        self.assertEqual(weight(10, now - 3 * DAY, now), 5)
        self.assertEqual(weight(10, now - 2 * WEEK, now), 2.5)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(prefix="arbor-fr-")
        self.file = os.path.join(self.dir.name, "state", "frecency.json")
        self.a = os.path.join(self.dir.name, "a")
        self.b = os.path.join(self.dir.name, "b")
        os.mkdir(self.a)
        os.mkdir(self.b)

    def tearDown(self):
        self.dir.cleanup()

    def test_default_file_is_under_xdg_state(self):
        self.assertEqual(frecency.default_file(), os.path.join(_state.name, "arbor", "frecency.json"))

    def test_visit_counts_and_persists_on_flush(self):
        f = Frecency(path=self.file, prune=False)
        f.visit(self.a)
        f.visit(self.a)
        f.visit(self.b)
        f.flush()
        g = Frecency(path=self.file, prune=False)
        self.assertEqual(g.count(self.a), 2)
        self.assertEqual(g.count(self.b), 1)
        self.assertEqual(g.top(10)[0], self.a)

    def test_writes_are_batched(self):
        """Her ziyarette diske yazılmaz; ziyaretler birleşip gecikmeli yazılır."""
        f = Frecency(path=self.file, prune=False, delay_ms=50)
        for _ in range(20):
            f.visit(self.a)
        self.assertFalse(os.path.exists(self.file))
        self.assertTrue(wait_for(lambda: os.path.exists(self.file)))
        with open(self.file) as fh:
            self.assertEqual(json.load(fh)[self.a][0], 20)

    def test_aging_keeps_total_bounded(self):
        f = Frecency(path=self.file, prune=False)
        for i in range(frecency.MAX_TOTAL + 50):
            f.visit(self.a)
        f.visit(self.b)
        self.assertLessEqual(f.total(), frecency.MAX_TOTAL)
        self.assertGreater(f.count(self.a), f.count(self.b))

    def test_entry_count_is_capped(self):
        f = Frecency(path=self.file, prune=False)
        for i in range(frecency.MAX_ENTRIES + 30):
            f.visit(f"/yok/{i}")
        f.visit(self.a)
        f.visit(self.a)
        self.assertLessEqual(len(f.top(10 ** 6)), frecency.MAX_ENTRIES)
        self.assertIn(self.a, f.top(10 ** 6))

    def test_missing_folders_are_pruned(self):
        f = Frecency(path=self.file, prune=False)
        gone = os.path.join(self.dir.name, "silindi")
        f.visit(self.a)
        f.visit(gone)
        f.visit("/run/media/kullanici/USB/belge")   # takılı olmayan sürücü: silinmez
        f.flush()
        g = Frecency(path=self.file)
        self.assertTrue(wait_for(lambda: gone not in g.top(100)))
        self.assertIn(self.a, g.top(100))
        self.assertIn("/run/media/kullanici/USB/belge", g.top(100))

    def test_corrupt_file_is_ignored(self):
        os.makedirs(os.path.dirname(self.file))
        with open(self.file, "w") as fh:
            fh.write("{bozuk")
        f = Frecency(path=self.file, prune=False)
        self.assertEqual(f.top(10), [])

    def test_ignores_empty_and_remote(self):
        f = Frecency(path=self.file, prune=False)
        f.visit("")
        f.visit("sftp://sunucu/ev")
        self.assertEqual(f.top(10), [])


class MatchTests(unittest.TestCase):
    P = "/home/hakan/Projeler/arbor"

    def test_words_match_path_parts_in_order(self):
        self.assertGreater(path_match(["proj", "arb"], self.P), 0)
        self.assertEqual(path_match(["arb", "proj"], self.P), 0)

    def test_last_word_must_be_in_last_part(self):
        self.assertEqual(path_match(["hakan", "proj"], self.P), 0)
        self.assertGreater(path_match(["hakan", "arbor"], self.P), 0)

    def test_turkish_i_equivalence(self):
        self.assertGreater(path_match(["İŞ", "BELGE"], "/home/x/iş/Belgeler"), 0)
        self.assertGreater(path_match(["ışık"], "/home/x/Işık"), 0)
        self.assertGreater(path_match(["IŞIK"], "/home/x/ışık"), 0)
        self.assertEqual(path_match(["isik"], "/home/x/ışık"), 0)   # yalnızca i ailesi eşdeğer, ş/s değil


def item(kind, title, sub, data=None):
    return {"kind": kind, "title": title, "sub": sub, "data": data if data is not None else sub}


class RankTests(unittest.TestCase):
    def test_empty_query_keeps_order(self):
        items = [item("action", "Yeni klasör", "Ctrl+Shift+N", 0), item("dir", "Ev", "/home/x")]
        self.assertEqual(rank_items("", items, {}), [0, 1])

    def test_frequent_folder_wins_equal_match(self):
        items = [item("dir", "arbor", "/home/x/eski/arbor"), item("dir", "arbor", "/home/x/Projeler/arbor")]
        self.assertEqual(rank_items("arbor", items, {})[0], 0)
        self.assertEqual(rank_items("arbor", items, {"/home/x/Projeler/arbor": 50})[0], 1)

    def test_good_match_beats_slightly_frequent_weak_match(self):
        items = [item("dir", "garbage-orchard", "/home/x/garbage-orchard"), item("dir", "arbor", "/home/x/arbor")]
        self.assertEqual(rank_items("arbor", items, {"/home/x/garbage-orchard": 2})[0], 1)

    def test_multi_word_query(self):
        items = [item("dir", "arbor", "/home/x/Projeler/arbor"), item("dir", "arbor", "/home/x/eski/arbor"),
                 item("action", "Yeni sekme", "Ctrl+T", 0)]
        self.assertEqual(rank_items("proj arb", items, {}), [0])
        self.assertEqual(rank_items("yeni sek", items, {}), [2])

    def test_turkish_i_in_titles(self):
        items = [item("dir", "Işıklar", "/home/x/Işıklar"), item("action", "İndir", "", 0)]
        self.assertEqual(rank_items("işik", items, {}), [0])
        self.assertEqual(rank_items("INDIR", items, {}), [1])

    def test_no_match_is_dropped(self):
        self.assertEqual(rank_items("zzz", [item("dir", "Belgeler", "/home/x/Belgeler")], {}), [])

    def test_result_count_limited(self):
        items = [item("dir", f"klasor{i}", f"/k/klasor{i}") for i in range(200)]
        self.assertEqual(len(rank_items("klasor", items, {})), frecency.MAX_RESULTS)

    def test_fast_enough_per_keystroke(self):
        items = [item("dir", f"klasör {i}", f"/home/x/Projeler/alt{i % 37}/klasör {i}") for i in range(1500)]
        scores = {it["sub"]: i % 50 for i, it in enumerate(items)}
        best = 1e9
        for _ in range(5):
            t = time.perf_counter()
            rank_items("proj klas", items, scores)
            rank_items("klsr", items, scores)
            best = min(best, time.perf_counter() - t)
        self.assertLess(best, 0.05, f"{best * 1000:.1f} ms")


class PaletteApiTests(unittest.TestCase):
    """QML'in çağırdığı yuvalar: havuz bir kez verilir, her tuşta yalnızca sorgu gider."""
    def test_set_pool_then_rank_uses_visits(self):
        d = tempfile.TemporaryDirectory(prefix="arbor-fr-")
        self.addCleanup(d.cleanup)
        f = Frecency(path=os.path.join(d.name, "f.json"), prune=False)
        f.visit("/home/x/Projeler/arbor")
        f.setPool([item("dir", "arbor", "/home/x/eski/arbor"), item("dir", "arbor", "/home/x/Projeler/arbor")])
        self.assertEqual(f.rank("arb")[0], 1)


PROBE = r'''
import json, os, sys, time
sys.path.insert(0, ROOT)
import main as m
from PySide6.QtCore import QCoreApplication, QObject, QTimer
app, engine = m.build(["arbor", "--standalone", HOMEDIR])
win = engine.rootObjects()[0]
pal = next(o for o in win.findChildren(QObject) if o.metaObject().className().startswith("CommandPalette"))
field = next(o for o in pal.findChildren(QObject) if "Klasöre git" in str(o.property("placeholderText") or ""))
# ekransız pencere gösterilmediği için açılış (onOpened) elle yapılır: havuz kurulur, yazınca süzülür
from PySide6.QtCore import QMetaObject
QMetaObject.invokeMethod(pal, "buildPool")
out = {}
for q in ("proj arb", "arbor"):
    field.setProperty("text", q)
    app.processEvents()
    out[q] = [r["data"] if r["kind"] == "dir" else r["title"] for r in pal.property("results").toVariant()][:3]
print("RESULTS " + json.dumps(out), flush=True)
QTimer.singleShot(200, app.quit)
app.exec()
m.shutdown(engine)
os._exit(0)
'''


class WiringTests(unittest.TestCase):
    """Uygulamanın tamamı: klasöre giriş kaydedilir, palet sonuçları frecency'ye göre sıralanır."""
    def test_palette_and_visit_recording(self):
        import subprocess
        with tempfile.TemporaryDirectory(prefix="arbor-fr-app-") as root:
            proj, old = os.path.join(root, "Projeler", "arbor"), os.path.join(root, "eski", "arbor")
            os.makedirs(proj)
            os.makedirs(old)
            state = os.path.join(root, ".local", "state", "arbor")
            os.makedirs(state)
            now = int(time.time())
            with open(os.path.join(state, "frecency.json"), "w") as fh:
                json.dump({proj: [30, now - 60], old: [1, now - 30 * 86400]}, fh)
            env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
            env.update(QT_QPA_PLATFORM="offscreen", HOME=root, XDG_CONFIG_HOME=os.path.join(root, "cfg"),
                       XDG_CACHE_HOME=os.path.join(root, "cache"), XDG_DATA_HOME=os.path.join(root, "data"))
            code = "ROOT = %r\nHOMEDIR = %r\n" % (ROOT, root) + PROBE
            r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60,
                               env=env, cwd=ROOT)
            line = next((ln for ln in r.stdout.splitlines() if ln.startswith("RESULTS ")), None)
            self.assertIsNotNone(line, r.stdout + r.stderr)
            res = json.loads(line[8:])
            self.assertEqual(res["proj arb"][:1], [proj])
            self.assertEqual(res["arbor"][:2], [proj, old])
            bad = [ln for ln in r.stderr.splitlines() if "Error" in ln or "TypeError" in ln]
            self.assertEqual(bad, [], r.stderr)
            # açılış klasörüne giriş kapanışta diske yazılmış olmalı
            with open(os.path.join(state, "frecency.json")) as fh:
                data = json.load(fh)
            self.assertIn(root, data)
            self.assertEqual(data[proj][0], 30)


if __name__ == "__main__":
    unittest.main()
