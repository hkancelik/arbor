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


if __name__ == "__main__":
    unittest.main()
