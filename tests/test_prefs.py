"""Ayarlar (backend/prefs.py) ve tarih biçimi testleri.

    python3 -m unittest tests.test_prefs -v
"""
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_cfg = tempfile.TemporaryDirectory(prefix="arbor-prefs-")
os.environ["XDG_CONFIG_HOME"] = _cfg.name

from PySide6.QtCore import QCoreApplication  # noqa: E402

app = QCoreApplication.instance() or QCoreApplication(sys.argv)
app.setOrganizationName("Arbor")

from backend import util  # noqa: E402
from backend.prefs import Config  # noqa: E402


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.c = Config()
        self.c.reset()

    def tearDown(self):
        self.c.reset()

    def test_defaults(self):
        self.assertEqual(self.c.startupMode, "last")
        self.assertTrue(self.c.confirmDelete)
        self.assertTrue(self.c.confirmEmptyTrash)
        self.assertEqual(self.c.dateFormat, "relative")
        self.assertEqual(self.c.terminalFont, 13)

    def test_invalid_values_ignored(self):
        self.c.setStartupMode("bogus")
        self.c.setDateFormat("bogus")
        self.assertEqual(self.c.startupMode, "last")
        self.assertEqual(self.c.dateFormat, "relative")

    def test_font_clamped(self):
        self.c.setTerminalFont(500)
        self.assertEqual(self.c.terminalFont, 32)
        self.c.setTerminalFont(1)
        self.assertEqual(self.c.terminalFont, 8)

    def test_persists(self):
        self.c.setConfirmDelete(False)
        self.c.setDateFormat("iso")
        c2 = Config()
        self.assertFalse(c2.confirmDelete)
        self.assertEqual(c2.dateFormat, "iso")

    def test_start_folder(self):
        home = os.path.expanduser("~")
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.c.startFolder(d), d)
            self.assertEqual(self.c.startFolder("/yok/boyle/bir/yer"), home)
            self.c.setStartupMode("home")
            self.assertEqual(self.c.startFolder(d), home)
            self.c.setStartupMode("custom")
            self.c.setStartupPath(d)
            self.assertEqual(self.c.startFolder("/"), d)
            self.c.setStartupPath(os.path.join(d, "yok"))
            self.assertEqual(self.c.startFolder(d), d)   # seçilen klasör yoksa son klasöre düşer


class DateFormatTests(unittest.TestCase):
    def tearDown(self):
        util.set_date_format("relative")

    def test_formats(self):
        ts = time.mktime((2020, 3, 5, 14, 30, 0, 0, 0, -1))
        util.set_date_format("iso")
        self.assertEqual(util.fmt_time(ts), "2020-03-05 14:30")
        util.set_date_format("short")
        self.assertEqual(util.fmt_time(ts), "5 Mar 2020 14:30")
        util.set_date_format("relative")
        self.assertEqual(util.fmt_time(ts), "5 Mar 2020")
        self.assertTrue(util.fmt_time(time.time()).startswith("Bugün"))

    def test_unknown_falls_back(self):
        util.set_date_format("iso")
        util.set_date_format("nope")
        self.assertEqual(util.date_format(), "relative")


if __name__ == "__main__":
    unittest.main()
