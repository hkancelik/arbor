"""Disk kullanımı taraması testleri (backend/diskusage.py).

    python3 -m unittest tests.test_diskusage -v
"""
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(sys.argv)

from backend import diskusage  # noqa: E402


def put(path, size):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"x" * size)


def disk(path):
    return os.lstat(path).st_blocks * 512


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-du-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def p(self, *a):
        return os.path.join(self.tmp, *a)


class ScanTests(Base):
    def test_sizes_use_allocated_blocks(self):
        put(self.p("a", "big.bin"), 100000)
        put(self.p("a", "b", "small.txt"), 10)
        sc = diskusage.Scanner(self.tmp)
        sc.run()
        want = disk(self.p("a", "big.bin")) + disk(self.p("a", "b", "small.txt")) \
            + sum(disk(d) for d in (self.tmp, self.p("a"), self.p("a", "b")))
        self.assertEqual(sc.root.size, want)
        self.assertEqual(sc.root.files, 2)
        self.assertEqual(sc.find(self.p("a", "b")).files, 1)

    def test_hardlink_counted_once(self):
        put(self.p("one.bin"), 50000)
        os.link(self.p("one.bin"), self.p("two.bin"))
        sc = diskusage.Scanner(self.tmp)
        sc.run()
        self.assertEqual(sc.root.files, 1)
        self.assertEqual(sc.root.size, disk(self.p("one.bin")) + disk(self.tmp))

    def test_symlink_not_followed(self):
        put(self.p("real", "big.bin"), 200000)
        os.makedirs(self.p("other"))
        os.symlink(self.p("real"), self.p("other", "lnk"))
        sc = diskusage.Scanner(self.p("other"))
        sc.run()
        self.assertEqual(sc.root.size, disk(self.p("other")) + disk(self.p("other", "lnk")))
        self.assertEqual(sc.root.files, 1)

    @unittest.skipIf(os.geteuid() == 0, "root her klasörü okur")
    def test_unreadable_counted(self):
        put(self.p("ok", "f.txt"), 10)
        os.makedirs(self.p("locked"))
        os.chmod(self.p("locked"), 0)
        self.addCleanup(os.chmod, self.p("locked"), 0o700)
        sc = diskusage.Scanner(self.tmp)
        sc.run()
        self.assertEqual(sc.unreadable, 1)
        self.assertEqual(sc.unreadable_paths, [self.p("locked")])

    def test_cancel_stops_scan(self):
        for i in range(20):
            put(self.p("d%d" % i, "f"), 10)
        seen = []
        sc = diskusage.Scanner(self.tmp)
        sc.run(cancel=lambda: len(seen) > 0 or seen.append(1) and False)
        self.assertTrue(sc.cancelled)
        self.assertLess(sc.root.files, 20)

    def test_other_filesystem_skipped_by_default(self):
        put(self.p("same", "f"), 10)
        put(self.p("mnt", "inside"), 1000)
        real = diskusage._stat

        def fake(entry):
            st = real(entry)
            if entry.path == self.p("mnt"):
                return types.SimpleNamespace(st_mode=st.st_mode, st_ino=st.st_ino, st_dev=st.st_dev + 1,
                                             st_nlink=st.st_nlink, st_blocks=st.st_blocks, st_size=st.st_size)
            return st
        with mock.patch.object(diskusage, "_stat", fake):
            sc = diskusage.Scanner(self.tmp)
            sc.run()
            self.assertEqual(sc.skipped_mounts, [self.p("mnt")])
            self.assertEqual(sc.root.files, 1)
            sc2 = diskusage.Scanner(self.tmp, cross_device=True)
            sc2.run()
            self.assertEqual(sc2.root.files, 2)
            self.assertEqual(sc2.skipped_mounts, [])

    def test_progress_reports_counts(self):
        for i in range(5):
            put(self.p("f%d" % i), 10)
        calls = []
        sc = diskusage.Scanner(self.tmp)
        sc.run(progress=lambda *a: calls.append(a), interval=0)
        self.assertTrue(calls)
        self.assertEqual(sc.root.files, 5)

    def test_categories(self):
        c = diskusage.category
        self.assertEqual(c("a.JPG"), "image")
        self.assertEqual(c("a.mkv"), "video")
        self.assertEqual(c("a.flac"), "audio")
        self.assertEqual(c("a.pdf"), "doc")
        self.assertEqual(c("a.tar.gz"), "archive")
        self.assertEqual(c("a.bin"), "other")
        self.assertEqual(c("noext"), "other")

    def test_dir_dominant_category(self):
        put(self.p("v", "a.mp4"), 300000)
        put(self.p("v", "b.txt"), 10)
        sc = diskusage.Scanner(self.tmp)
        sc.run()
        self.assertEqual(sc.find(self.p("v")).dominant(), "video")


class ViewTests(Base):
    def build(self):
        put(self.p("big", "a.bin"), 400000)
        put(self.p("big", "sub", "b.mp4"), 200000)
        put(self.p("mid.zip"), 100000)
        for i in range(30):
            put(self.p("tiny%d.txt" % i), 10)
        sc = diskusage.Scanner(self.tmp)
        sc.run()
        return sc

    def test_listing_sorted_with_percent(self):
        sc = self.build()
        items = diskusage.listing(sc.root)
        sizes = [i["size"] for i in items]
        self.assertEqual(sizes, sorted(sizes, reverse=True))
        self.assertEqual(items[0]["name"], "big")
        self.assertTrue(items[0]["isDir"])
        self.assertAlmostEqual(items[0]["pct"], items[0]["size"] / sc.root.size, places=6)

    def test_arcs_merge_small_into_other(self):
        sc = self.build()
        arcs = diskusage.arcs(sc.root)
        ring1 = [a for a in arcs if a["ring"] == 1]
        others = [a for a in ring1 if a["other"]]
        self.assertEqual(len(others), 1)
        self.assertGreater(others[0]["count"], 1)
        names = [a["name"] for a in ring1]
        self.assertIn("big", names)
        self.assertLess(len(ring1), 30)
        # açılar 0..1 arasında ve çakışmaz
        ring1.sort(key=lambda a: a["a0"])
        for x, y in zip(ring1, ring1[1:]):
            self.assertLessEqual(x["a1"], y["a0"] + 1e-9)
        self.assertLessEqual(ring1[-1]["a1"], 1 + 1e-9)

    def test_arcs_have_second_ring_inside_parent(self):
        sc = self.build()
        arcs = diskusage.arcs(sc.root)
        big = next(a for a in arcs if a["name"] == "big" and a["ring"] == 1)
        kids = [a for a in arcs if a["ring"] == 2 and a["parent"] == big["path"]]
        self.assertTrue(kids)
        for k in kids:
            self.assertGreaterEqual(k["a0"], big["a0"] - 1e-9)
            self.assertLessEqual(k["a1"], big["a1"] + 1e-9)

    def test_find_outside_returns_none(self):
        sc = self.build()
        self.assertIsNone(sc.find("/etc"))
        self.assertIsNone(sc.find(self.p("nope")))

    def test_capsule_layers_basic(self):
        cats = {"image": 10, "video": 20, "audio": 0, "doc": 0, "archive": 0, "other": 0}
        got = diskusage.capsule_layers(cats, 30, 100, 60)
        self.assertEqual([x["cat"] for x in got], ["image", "video", "outside"])
        self.assertAlmostEqual(got[0]["frac"], 0.1, places=9)
        self.assertAlmostEqual(got[1]["frac"], 0.2, places=9)
        self.assertAlmostEqual(got[2]["frac"], 0.3, places=9)
        self.assertAlmostEqual(sum(x["frac"] for x in got), 0.6, places=9)

    def test_capsule_layers_scan_exceeds_used(self):
        cats = {"image": 40, "video": 80, "audio": 0, "doc": 0, "archive": 0, "other": 0}
        got = diskusage.capsule_layers(cats, 120, 100, 60)
        self.assertEqual([x["cat"] for x in got], ["image", "video"])
        self.assertNotIn("outside", [x["cat"] for x in got])
        self.assertAlmostEqual(sum(x["frac"] for x in got), 0.6, places=9)
        self.assertAlmostEqual(got[0]["frac"] / got[1]["frac"], 40 / 80, places=9)

    def test_capsule_layers_zero_total(self):
        self.assertEqual(diskusage.capsule_layers({"image": 10}, 10, 0, 0), [])
        self.assertEqual(diskusage.capsule_layers({"image": 10}, 10, -5, 10), [])


class RescanTests(Base):
    def test_rescan_updates_ancestors_after_delete(self):
        put(self.p("d", "x.bin"), 100000)
        put(self.p("d", "y.bin"), 100000)
        sc = diskusage.Scanner(self.tmp)
        sc.run()
        before = sc.root.size
        gone = disk(self.p("d", "x.bin"))
        os.remove(self.p("d", "x.bin"))
        sc.rescan(self.p("d"))
        self.assertEqual(sc.root.size, before - gone)
        self.assertEqual(sc.root.files, 1)

    def test_rescan_missing_dir_removes_node(self):
        put(self.p("d", "x.bin"), 100000)
        sc = diskusage.Scanner(self.tmp)
        sc.run()
        shutil.rmtree(self.p("d"))
        sc.rescan(self.p("d"))
        self.assertIsNone(sc.find(self.p("d")))
        self.assertEqual(sc.root.files, 0)
        self.assertEqual(sc.root.size, disk(self.tmp))


class QtTests(Base):
    def wait(self, cond, ms=5000):
        loop = QEventLoop()
        t = QTimer()
        t.setInterval(20)
        t.timeout.connect(lambda: cond() and loop.quit())
        t.start()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()
        t.stop()

    def test_service_scan_and_view(self):
        put(self.p("a", "f.bin"), 100000)
        du = diskusage.DiskUsage()
        done = []
        du.finished.connect(lambda: done.append(1))
        du.start(self.tmp, False)
        self.wait(lambda: done)
        self.assertTrue(done)
        self.assertFalse(du.running)
        v = du.view(self.tmp)
        self.assertTrue(v["ok"])
        self.assertEqual(v["files"], 1)
        self.assertEqual(v["items"][0]["name"], "a")
        self.assertEqual(du.view(self.p("a"))["parent"], self.tmp)
        self.assertEqual(du.view(self.tmp)["parent"], "")
        self.assertFalse(du.view("/etc")["ok"])

    def test_service_rescan(self):
        put(self.p("a", "f.bin"), 100000)
        du = diskusage.DiskUsage()
        done = []
        du.finished.connect(lambda: done.append(1))
        du.start(self.tmp, False)
        self.wait(lambda: done)
        os.remove(self.p("a", "f.bin"))
        du.rescan(self.p("a"))
        self.wait(lambda: len(done) > 1)
        self.assertEqual(du.view(self.tmp)["files"], 0)

    def test_space_slot(self):
        du = diskusage.DiskUsage()
        sp = du.space(self.tmp)
        self.assertTrue(sp["ok"])
        self.assertGreater(sp["used"], 0)
        self.assertLessEqual(sp["used"], sp["total"])
        self.assertFalse(du.space(self.p("does-not-exist-xyz"))["ok"])


if __name__ == "__main__":
    unittest.main()


class WindowTests(Base):
    """Gerçek Arbor penceresinde: tara, klasöre in, çöpe at (grafik güncellenir), Ctrl+Z (geri döner)."""

    def test_trash_and_undo_update_chart(self):
        import json
        import subprocess
        put(self.p("tree", "big", "a.bin"), 300000)
        put(self.p("tree", "big", "b.bin"), 100000)
        put(self.p("tree", "z.txt"), 10)
        home = self.p("home")
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", HOME=home, XDG_CONFIG_HOME=home + "/cfg",
                   XDG_CACHE_HOME=home + "/cache", XDG_DATA_HOME=home + "/data")
        os.makedirs(home + "/data")
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tests", "_usage_qml_probe.py"), self.p("tree")],
                           capture_output=True, text=True, timeout=60, env=env, cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["scanned"]["files"], 3)
        self.assertEqual(out["scanned"]["items"][0], "big")
        self.assertGreater(out["scanned"]["arcs"], 0)
        self.assertGreaterEqual(out["scanned"]["capsule"]["layers"], 1)
        self.assertIn("dolu", out["scanned"]["capsule"]["caption"])
        self.assertEqual(out["drilled"]["path"], self.p("tree", "big"))
        self.assertEqual(out["drilled"]["items"], ["a.bin", "b.bin"])
        self.assertEqual(out["up"]["path"], self.p("tree"))
        self.assertEqual(out["trashed"]["files"], 2)
        self.assertLess(out["trashed"]["size"], out["scanned"]["size"])
        self.assertEqual(out["undone"]["files"], 3)
        self.assertEqual(out["undone"]["size"], out["scanned"]["size"])
        bad = [ln for ln in r.stderr.splitlines() if "Error" in ln and "null" not in ln]
        self.assertEqual(bad, [])
