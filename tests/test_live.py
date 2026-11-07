"""Canlı cam klasör (qml/LiveFolder.qml) ve FileIcon.live testleri: gerçek pencerede ekransız prob ile.

    python3 -m unittest tests.test_live -v
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE = os.path.join(ROOT, "tests", "_live_qml_probe.py")
_QML_ERR = re.compile(r"TypeError|ReferenceError|is not a type|Cannot assign|Unable to assign")


def run_probe(scenario):
    """tests/_live_qml_probe.py'yi geçici HOME/XDG ile alt süreçte çalıştırır; son satırdaki JSON'u döndürür
    (stderr'deki QML hata satırları `qmlErrors` altında)."""
    with tempfile.TemporaryDirectory(prefix="arbor-live-") as home:
        folder = os.path.join(home, "dir")
        os.makedirs(folder)
        os.makedirs(home + "/data")
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", HOME=home, XDG_CONFIG_HOME=home + "/cfg",
                   XDG_CACHE_HOME=home + "/cache", XDG_DATA_HOME=home + "/data")
        r = subprocess.run([sys.executable, "-I", PROBE, scenario, folder],
                           capture_output=True, text=True, timeout=60, env=env, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    out["qmlErrors"] = [ln for ln in r.stderr.splitlines() if _QML_ERR.search(ln)]
    out["stderr"] = r.stderr
    return out


class LiveFolderTests(unittest.TestCase):
    def test_live_folder_layers_ready(self):
        o = run_probe("layers")
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["qmlErrors"], [])
        names = {i["n"] for i in o["images"]}
        self.assertEqual(names, {"liveBody", "liveContent", "liveMask", "liveGlass"})
        for i in o["images"]:
            self.assertEqual(i["s"], o["readyStatus"], i)
        self.assertTrue(o["ready"])

    def test_lift_moves_content(self):
        o = run_probe("lift")
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["y0"], 0)
        self.assertAlmostEqual(o["y1"], o["expected"], places=3)
        self.assertAlmostEqual(o["y1"], -13 * 160 / 200, places=3)

    def test_cover_rotation(self):
        o = run_probe("cover")
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["angle"], -40)
        self.assertEqual(o["axisX"], 1)
        self.assertAlmostEqual(o["originY"], 164, places=3)
        # negatif açı: kapağın üst kenarı izleyiciye gelir (perspektifle yatayda genişler, kapalıdan alçalır)
        self.assertGreater(o["topSpan"], 200)
        self.assertGreater(o["topY"], o["topYClosed"])

    def test_reduce_motion_gulp_instant(self):
        o = run_probe("gulp")
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["qmlErrors"], [])
        self.assertEqual(o["normal"], 500)
        self.assertEqual(o["reduced"], 0)

    def test_file_icon_live_switch(self):
        o = run_probe("switch")
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["qmlErrors"], [])
        self.assertEqual(o["offDefault"], 0)
        self.assertEqual(o["on"], 1)
        self.assertTrue(o["shown"])
        self.assertEqual(o["baseOpacity"], 0)  # durağan taban devredildi
        self.assertEqual(o["off"], 0)
        self.assertEqual(o["small"], 0)


class SelectionTests(unittest.TestCase):
    def test_grid_selection_is_frameless_and_lifted(self):
        o = run_probe("selection")
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["qmlErrors"], [])
        self.assertEqual(o["cards"], 5)
        sel = [c for c in o["sel"] if c["sel"]]
        rest = [c for c in o["sel"] if not c["sel"]]
        self.assertEqual(len(sel), 1)
        for c in o["sel"]:
            self.assertEqual(c["bw"], 0)  # kare kenar yok
            self.assertEqual(c["ca"], 0)  # dolgu yok
        self.assertEqual(sel[0]["y"], rest[0]["y"] - 4)
        self.assertAlmostEqual(sel[0]["scale"], 1.07, places=3)
        self.assertEqual(rest[0]["scale"], 1)
        # ad hapı yalnız seçilide görünür
        self.assertEqual([p["v"] for p in o["pillVisible"] if p["sel"]], [True])
        self.assertFalse(any(p["v"] for p in o["pillVisible"] if not p["sel"]))

    def test_list_selected_row_is_pill(self):
        o = run_probe("selection")
        sel = [r for r in o["rows"] if r["sel"]]
        self.assertEqual(len(sel), 1)
        self.assertGreaterEqual(sel[0]["rad"], sel[0]["h"] / 2 - 1)

    def test_live_count_large_dir(self):
        o = run_probe("livecount")
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["qmlErrors"], [])
        self.assertEqual(o["rows"], 600)
        self.assertLessEqual(o["live"], 2)
        self.assertGreaterEqual(o["live"], 1)


class FolderTransitionTests(unittest.TestCase):
    def test_enter_and_leave_transitions(self):
        o = run_probe("enter")
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["qmlErrors"], [])
        start = o["root"]
        # girme: gezinme bugünkü gibi, geçiş çalışır ve temiz biter
        self.assertEqual(o["inPath"], start + "/a")
        self.assertEqual(o["inRuns"], 1)
        self.assertEqual(o["inScale"], 1)
        self.assertEqual(o["inOpacity"], 1)
        # geri: ters geçiş çalışır
        self.assertEqual(o["backPath"], start)
        self.assertEqual(o["outRuns"], 1)
        # azaltılmış hareket: iki geçişin süresi <= 120 ms
        self.assertLessEqual(o["reducedIn"], 120)
        self.assertLessEqual(o["reducedOut"], 120)
        self.assertGreater(o["normalIn"], 120)
        self.assertEqual(o["rPath"], start + "/a")
        self.assertEqual(o["rBack"], start)


if __name__ == "__main__":
    unittest.main()


class DragTests(unittest.TestCase):
    """Hibrit sürükle-bırak (sistem sürüklemesi + DragDeck görüntüsü); DropArea olayları sahte nesnelerle."""

    def test_drag_scenario(self):
        o = run_probe("drag")
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["qmlErrors"], [])
        self.assertEqual(o["selected"], 2)
        self.assertEqual(o["count"], 2)
        self.assertTrue(o["active"])
        self.assertTrue(o["badge"])
        self.assertEqual(o["opSel"], [0.35, 0.35])
        self.assertTrue(o["dropOpen"])
        self.assertEqual(o["angle"], -40)
        self.assertAlmostEqual(o["scale"], 1.05, places=2)
        # seçili öğelerin (klasör ya da değil) bırakma alanı kapalı: kendi üstüne bırakılmaz
        self.assertTrue(all(e is False for e in o["selDropEnabled"]))
        # bırakma: FileOps.drop bir kez, hedef klasor0, MoveAction (2)
        self.assertEqual(len(o["calls"]), 1)
        self.assertTrue(o["calls"][0][1].endswith("klasor0"))
        self.assertEqual(o["calls"][0][2], 2)
        self.assertFalse(o["activeAfter"])
        self.assertTrue(o["activeAgain"])
        self.assertEqual(o["opDuring"], [0.35, 0.35])
        # iptal: işlem yok, opaklıklar 1
        self.assertFalse(o["activeCancelled"])
        self.assertEqual(o["callsAfterCancel"], 1)
        self.assertTrue(all(x == 1 for x in o["opCancelled"]), o["opCancelled"])
        self.assertFalse(o["dropOpenAfter"])
        # dışarıdan sahte text/uri-list bırakması: FileOps.drop çağrılır, deste etkin değil
        self.assertEqual(len(o["extCalls"]), 2)
        self.assertEqual(o["extCalls"][1][0], "file:///tmp/dis.txt")
        self.assertFalse(o["extActive"])
