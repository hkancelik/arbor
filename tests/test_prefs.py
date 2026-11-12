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

from PySide6.QtGui import QGuiApplication  # noqa: E402
app = QGuiApplication.instance() or QGuiApplication(sys.argv)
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

    def test_design_defaults(self):
        self.assertEqual(self.c.theme, "grafit")
        self.assertEqual(self.c.glassColor, "arbor")
        self.assertTrue(self.c.showFolderContents)
        self.assertEqual(self.c.transparency, "normal")
        self.assertTrue(self.c.windowGlow)
        self.assertFalse(self.c.reduceMotion)

    def test_design_invalid_values_fall_back(self):
        self.c.setTheme("blue"); self.c.setGlassColor("pink"); self.c.setTransparency("max")
        self.assertEqual((self.c.theme, self.c.glassColor, self.c.transparency), ("grafit", "arbor", "normal"))

    def test_transparency_off_for_weak_gpus(self):
        # Plan 10.2: "off" bulanıklığı ve gölgeleri tümüyle kapatır; "none" aynı anlama gelir
        for level in ("off", "low", "high", "normal"):
            self.c.setTransparency(level)
            self.assertEqual(self.c.transparency, level)
        self.c.setTransparency("none")
        self.assertEqual(self.c.transparency, "off")
        self.c.setTransparency("bilinmeyen")
        self.assertEqual(self.c.transparency, "off")
        from PySide6.QtCore import QSettings
        s = QSettings("Arbor", "arbor"); s.setValue("prefs/theme", "neon"); s.setValue("prefs/glassColor", 42); s.sync()
        c2 = Config()
        self.assertEqual((c2.theme, c2.glassColor), ("grafit", "arbor"))

    def test_design_persists_and_resets(self):
        self.c.setTheme("renk"); self.c.setGlassColor("orange"); self.c.setReduceMotion(True)
        c2 = Config()
        self.assertEqual((c2.theme, c2.glassColor, c2.reduceMotion), ("renk", "orange", True))
        self.c.reset()
        self.assertEqual((Config().theme, Config().glassColor, Config().reduceMotion), ("grafit", "arbor", False))

    def test_glass_accent_independent_of_theme(self):
        # Ayarlar'daki Renkli cam önizlemesi, tema Grafit iken de cam rengini göstermeli
        self.c.setGlassColor("orange")
        self.assertEqual(self.c.accentColor, "#F2F2F4")
        self.assertEqual(self.c.glassAccent, "#E8913A")

    def test_accent_resolution(self):
        from backend.prefs import resolve_accent
        self.assertEqual(resolve_accent("grafit", "plasma", "#3DAEE9"), "#F2F2F4")
        self.assertEqual(resolve_accent("sut", "orange", "#3DAEE9"), "#18181A")
        self.assertEqual(resolve_accent("renk", "arbor", "#3DAEE9"), "#5FAE52")
        self.assertEqual(resolve_accent("renk", "plasma", "#3daee9"), "#3DAEE9")
        self.assertEqual(resolve_accent("renk", "orange", "#3DAEE9"), "#E8913A")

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
