"""Arama süzgeçlerinin klasör modeline bağlanması (özyinelemeli arama + yazarken süzme).

    python3 -m unittest tests.test_search_filters_model -v
"""
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from backend import model as M  # noqa: E402

APP = QGuiApplication.instance() or QGuiApplication([])
MB = 1024 ** 2


def spin(cond, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if cond():
            return True
        time.sleep(0.002)
    QCoreApplication.processEvents()
    return cond()


class FilterModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-sfm-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.makedirs(os.path.join(self.tmp, "alt"))
        self.mk("rapor.pdf", 2 * MB)
        self.mk("küçük.txt", 5)
        self.mk("alt/film.mkv", 9 * MB)
        self.mk("alt/Rapor eski.pdf", 3 * MB, age_days=60)
        self.mk("alt/ışık notu.txt", 10)
        self.m = M.FolderModel()
        self.m.path = self.tmp
        assert spin(lambda: not self.m.loading)

    def mk(self, rel, size, age_days=0):
        p = os.path.join(self.tmp, rel)
        with open(p, "wb") as fh:
            fh.truncate(size)
        t = time.time() - age_days * 86400
        os.utime(p, (t, t))

    def search(self, q, content=False):
        (self.m.searchContent if content else self.m.searchRecursive)(q)
        self.assertTrue(spin(lambda: not self.m.searchBusy))
        return sorted(e.name for e in self.m._rows)

    def test_filter_only_search(self):
        self.assertEqual(self.search("size:>1M"), ["Rapor eski.pdf", "film.mkv", "rapor.pdf"])
        self.assertTrue(self.m.searching)
        self.assertEqual(self.m.searchQuery, "size:>1M")

    def test_text_plus_filter_and_turkish_i(self):
        self.assertEqual(self.search("RAPOR modified:>30d"), ["Rapor eski.pdf"])
        self.assertEqual(self.search("IŞIK"), ["ışık notu.txt"])

    def test_plain_text_search_unchanged(self):
        self.assertEqual(self.search("rapor"), ["Rapor eski.pdf", "rapor.pdf"])

    def test_results_carry_relative_folder(self):
        self.search("kind:video")
        self.assertEqual([(e.name, e.rel) for e in self.m._rows], [("film.mkv", "alt")])

    def test_content_search_with_filter(self):
        with open(os.path.join(self.tmp, "alt", "ışık notu.txt"), "w") as fh:
            fh.write("merhaba dünya\n")
        with open(os.path.join(self.tmp, "küçük.txt"), "w") as fh:
            fh.write("merhaba dünya\n")
        self.assertEqual(self.search("merhaba ext:txt", content=True), ["küçük.txt", "ışık notu.txt"])
        self.assertEqual(self.search("merhaba modified:>30d", content=True), [])

    def test_query_problem_slot(self):
        self.assertEqual(self.m.queryProblem("rapor size:>1M"), "")
        self.assertIn("size:>x", self.m.queryProblem("size:>x"))

    def test_invalid_filter_does_not_start_search(self):
        self.m.searchRecursive("size:>x")
        QCoreApplication.processEvents()
        self.assertFalse(self.m.searching)

    def test_live_filter_applies_filters_in_current_folder(self):
        self.m.filterText = "ext:pdf"
        self.assertEqual([e.name for e in self.m._rows], ["rapor.pdf"])
        self.m.filterText = "size:>1M"
        self.assertEqual([e.name for e in self.m._rows if not e.is_dir], ["rapor.pdf"])
        self.m.filterText = "kind:klasör"
        self.assertEqual([e.name for e in self.m._rows], ["alt"])

    def test_live_filter_ignores_broken_filter(self):
        self.m.filterText = "rapor size:>x"
        self.assertEqual([e.name for e in self.m._rows], ["rapor.pdf"])


if __name__ == "__main__":
    unittest.main()
