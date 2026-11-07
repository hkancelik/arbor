"""Sütun (Miller) ve medya görünümünün arka uç testleri.

    python3 -m unittest tests.test_viewmodes -v
"""
import os
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from backend import mediadates  # noqa: E402
from backend import model as M  # noqa: E402

APP = QGuiApplication.instance() or QGuiApplication([])


def spin(cond, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if cond():
            return True
        time.sleep(0.002)
    QCoreApplication.processEvents()
    return cond()


def ts(y, mo, d, h=12):
    return datetime(y, mo, d, h).timestamp()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-vm-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self._orig = mediadates.read_dates
        self.addCleanup(setattr, mediadates, "read_dates", self._orig)
        mediadates.read_dates = lambda paths: {}

    def touch(self, name, when=None):
        p = os.path.join(self.tmp, name)
        with open(p, "wb") as fh:
            fh.write(b"x")
        if when:
            os.utime(p, (when, when))
        return p

    def load(self, **props):
        m = M.FolderModel()
        for k, v in props.items():
            setattr(m, k, v)
        m.path = self.tmp
        self.assertTrue(spin(lambda: not m.loading), "klasör yüklenmedi")
        return m

    def names(self, m):
        return [m._rows[i].name for i in range(m.rowCount())]


class MediaFilterTests(Base):
    def test_only_images_and_videos_are_shown(self):
        for n in ("a.jpg", "b.png", "c.mp4", "d.txt", "e.pdf", "f.zip"):
            self.touch(n)
        os.mkdir(os.path.join(self.tmp, "altklasor"))
        self.touch("altklasor/ic.jpg")
        m = self.load(mediaMode=True)
        self.assertEqual(sorted(self.names(m)), ["a.jpg", "b.png", "c.mp4"])

    def test_hidden_count_reports_everything_else(self):
        for n in ("a.jpg", "d.txt", "e.pdf"):
            self.touch(n)
        os.mkdir(os.path.join(self.tmp, "altklasor"))
        m = self.load(mediaMode=True)
        self.assertEqual(m.mediaHidden, 3)        # iki dosya + bir klasör
        m.mediaMode = False
        self.assertEqual(m.mediaHidden, 0)
        self.assertEqual(m.rowCount(), 4)

    def test_hidden_dotfiles_follow_show_hidden_in_count(self):
        self.touch(".gizli.jpg")
        self.touch("a.jpg")
        m = self.load(mediaMode=True)
        self.assertEqual(self.names(m), ["a.jpg"])
        self.assertEqual(m.mediaHidden, 0)        # gizli dosya zaten gizli ayarıyla saklı, "diğer" sayılmaz
        m.showHidden = True
        self.assertEqual(sorted(self.names(m)), [".gizli.jpg", "a.jpg"])


class MediaOrderTests(Base):
    def test_newest_first_by_mtime_with_month_headers(self):
        self.touch("eski.jpg", ts(2023, 3, 5))
        self.touch("orta.jpg", ts(2024, 7, 1))
        self.touch("yeni.jpg", ts(2024, 7, 20))
        m = self.load(mediaMode=True)
        self.assertEqual(self.names(m), ["yeni.jpg", "orta.jpg", "eski.jpg"])
        heads = [m.data(m.index(i), M.ROLE_ID["groupLabel"]) for i in range(3)]
        self.assertTrue(heads[0].endswith("2024") and heads[1] == "" and heads[2].endswith("2023"), heads)

    def test_exif_date_overrides_mtime(self):
        a = self.touch("a.jpg", ts(2024, 1, 2))
        b = self.touch("b.jpg", ts(2024, 1, 1))
        mediadates.read_dates = lambda paths: {a: ts(2020, 5, 5)} if a in paths else {}
        m = self.load(mediaMode=True)
        self.assertEqual(self.names(m), ["a.jpg", "b.jpg"])      # EXIF gelmeden değişme tarihi
        self.assertTrue(spin(lambda: self.names(m) == ["b.jpg", "a.jpg"]), self.names(m))
        row = self.names(m).index("a.jpg")
        self.assertTrue(m.data(m.index(row), M.ROLE_ID["groupLabel"]).endswith("2020"))
        self.assertEqual(os.path.basename(b), "b.jpg")

    def test_exif_only_read_for_images_not_videos(self):
        seen = []
        mediadates.read_dates = lambda paths: seen.extend(paths) or {}
        self.touch("a.jpg")
        self.touch("v.mp4")
        m = self.load(mediaMode=True)
        spin(lambda: bool(seen))
        spin(lambda: False, 0.2)
        self.assertEqual([os.path.basename(p) for p in seen], ["a.jpg"])
        self.assertEqual(m.rowCount(), 2)

    def test_ascending_flag_reverses_when_sorted_by_date(self):
        self.touch("eski.jpg", ts(2023, 3, 5))
        self.touch("yeni.jpg", ts(2024, 7, 20))
        m = self.load(mediaMode=True, sortKey="modified", sortAscending=True)
        self.assertEqual(self.names(m), ["eski.jpg", "yeni.jpg"])


class MediaLayoutTests(Base):
    def test_layout_rows_wrap_at_columns_with_headers(self):
        for i in range(5):
            self.touch(f"a{i}.jpg", ts(2024, 7, 10 + i))
        for i in range(2):
            self.touch(f"b{i}.jpg", ts(2023, 1, 1 + i))
        m = self.load(mediaMode=True)
        lay = m.mediaLayout(3)
        kinds = [("head" if r.get("head") else "row") for r in lay]
        self.assertEqual(kinds, ["head", "row", "row", "head", "row"])
        self.assertEqual([r["n"] for r in lay if not r.get("head")], [3, 2, 2])
        self.assertEqual([r["start"] for r in lay if not r.get("head")], [0, 3, 5])

    def test_layout_empty_when_not_media_mode(self):
        self.touch("a.jpg")
        m = self.load()
        self.assertEqual(m.mediaLayout(4), [])


class ColumnModelTests(Base):
    def test_independent_models_for_each_column(self):
        sub = os.path.join(self.tmp, "alt")
        os.mkdir(sub)
        self.touch("ust.txt")
        self.touch("alt/ic.txt")
        a, b = M.FolderModel(), M.FolderModel()
        a.path, b.path = self.tmp, sub
        self.assertTrue(spin(lambda: not a.loading and not b.loading))
        self.assertEqual(sorted(e.name for e in a._rows), ["alt", "ust.txt"])
        self.assertEqual([e.name for e in b._rows], ["ic.txt"])
        a.select(0, 0)
        self.assertEqual(b.selectionCount, 0)


if __name__ == "__main__":
    unittest.main()
