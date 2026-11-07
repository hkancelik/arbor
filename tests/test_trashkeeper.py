"""Çöp temizliği testleri (backend/trashkeeper.py).

    python3 -m unittest tests.test_trashkeeper -v
"""
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_cfg = tempfile.TemporaryDirectory(prefix="arbor-keeper-cfg-")
os.environ["XDG_CONFIG_HOME"] = _cfg.name

from PySide6.QtCore import QCoreApplication  # noqa: E402

app = QCoreApplication.instance() or QCoreApplication(sys.argv)
app.setOrganizationName("Arbor")

from backend import trashkeeper  # noqa: E402
from backend.prefs import Config  # noqa: E402

DAY = trashkeeper.DAY
NOW = time.mktime((2026, 11, 6, 12, 0, 0, 0, 0, -1))


class SweepTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.files = os.path.join(self.tmp.name, "files")
        self.info = os.path.join(self.tmp.name, "info")
        os.makedirs(self.files)
        os.makedirs(self.info)

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, name, age_days, size=100, directory=False, dated=True):
        p = os.path.join(self.files, name)
        if directory:
            os.makedirs(p)
            with open(os.path.join(p, "ic"), "wb") as f:
                f.write(b"x" * size)
        else:
            with open(p, "wb") as f:
                f.write(b"x" * size)
        when = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(NOW - age_days * DAY))
        ip = os.path.join(self.info, name + ".trashinfo")
        with open(ip, "w") as f:
            f.write("[Trash Info]\nPath=/x/%s\n" % name)
            if dated:
                f.write("DeletionDate=%s\n" % when)
        if not dated:
            os.utime(ip, (NOW - age_days * DAY, NOW - age_days * DAY))

    def left(self):
        return sorted(os.listdir(self.files))

    def sweep(self, days=0, mb_bytes=0, mode="warn"):
        return trashkeeper.sweep(days, mb_bytes, mode, files_dir=self.files, now=NOW)

    def test_disabled_removes_nothing(self):
        self.add("a", 400)
        r = self.sweep()
        self.assertEqual(r["removed"], 0)
        self.assertEqual(self.left(), ["a"])

    def test_age_removes_old_and_info(self):
        self.add("old", 40)
        self.add("new", 5, directory=True)
        r = self.sweep(days=30)
        self.assertEqual(self.left(), ["new"])
        self.assertEqual((r["removed"], r["freed"]), (1, 100))
        self.assertFalse(os.path.exists(os.path.join(self.info, "old.trashinfo")))
        self.assertTrue(os.path.exists(os.path.join(self.info, "new.trashinfo")))

    def test_age_falls_back_to_info_mtime(self):
        self.add("nodate", 60, dated=False)
        self.sweep(days=30)
        self.assertEqual(self.left(), [])

    def test_directory_removed_with_contents(self):
        self.add("d", 90, size=500, directory=True)
        r = self.sweep(days=30)
        self.assertEqual(self.left(), [])
        self.assertGreaterEqual(r["freed"], 500)

    def test_size_warn_keeps_everything(self):
        self.add("a", 10, 600)
        self.add("b", 5, 600)
        r = self.sweep(mb_bytes=1000, mode="warn")
        self.assertEqual(self.left(), ["a", "b"])
        self.assertEqual((r["removed"], r["over"]), (0, 200))

    def test_size_delete_drops_oldest_first(self):
        self.add("a", 10, 600)
        self.add("b", 5, 600)
        self.add("c", 1, 600)
        r = self.sweep(mb_bytes=1300, mode="delete")
        self.assertEqual(self.left(), ["b", "c"])
        self.assertEqual((r["removed"], r["size"], r["over"]), (1, 1200, 0))

    def test_age_applies_before_size(self):
        self.add("old", 50, 900)
        self.add("new", 1, 900)
        self.sweep(days=30, mb_bytes=1000, mode="delete")
        self.assertEqual(self.left(), ["new"])

    def test_orphan_without_info_is_handled(self):
        with open(os.path.join(self.files, "orphan"), "wb") as f:
            f.write(b"x")
        os.utime(os.path.join(self.files, "orphan"), (NOW - 99 * DAY, NOW - 99 * DAY))
        self.sweep(days=30)
        self.assertEqual(self.left(), [])

    def test_symlink_not_followed(self):
        target = os.path.join(self.tmp.name, "keep")
        os.makedirs(target)
        with open(os.path.join(target, "f"), "w") as f:
            f.write("x")
        os.symlink(target, os.path.join(self.files, "lnk"))
        with open(os.path.join(self.info, "lnk.trashinfo"), "w") as f:
            f.write("[Trash Info]\nDeletionDate=2000-01-01T00:00:00\n")
        self.sweep(days=30)
        self.assertEqual(self.left(), [])
        self.assertTrue(os.path.exists(os.path.join(target, "f")))

    def test_missing_trash_is_fine(self):
        r = trashkeeper.sweep(30, 10, "delete", files_dir=os.path.join(self.tmp.name, "yok"), now=NOW)
        self.assertEqual(r["removed"], 0)

    def test_message(self):
        self.assertEqual(trashkeeper.message({"removed": 0, "freed": 0, "size": 5, "over": 0}, 10), "")
        m = trashkeeper.message({"removed": 3, "freed": 2048, "size": 5000, "over": 1000}, 4000)
        self.assertIn("3 eski öğe", m)
        self.assertIn("sınır", m)


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.c = Config()
        self.c.reset()

    def tearDown(self):
        self.c.reset()

    def test_defaults_off(self):
        self.assertEqual((self.c.trashMaxDays, self.c.trashMaxSizeMB, self.c.trashOverflow), (0, 0, "warn"))

    def test_set_and_clamp(self):
        self.c.setTrashMaxDays(30)
        self.c.setTrashMaxSizeMB(5120)
        self.c.setTrashOverflow("delete")
        c2 = Config()
        self.assertEqual((c2.trashMaxDays, c2.trashMaxSizeMB, c2.trashOverflow), (30, 5120, "delete"))
        self.c.setTrashMaxDays(-5)
        self.assertEqual(self.c.trashMaxDays, 0)
        self.c.setTrashOverflow("bogus")
        self.assertEqual(self.c.trashOverflow, "delete")


if __name__ == "__main__":
    unittest.main()
