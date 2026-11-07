"""Tema paleti (backend/design.py) testleri.

    python3 -m unittest tests.test_design -v
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_cfg = tempfile.TemporaryDirectory(prefix="arbor-design-")
os.environ["XDG_CONFIG_HOME"] = _cfg.name

from PySide6.QtGui import QColor, QGuiApplication, QPalette  # noqa: E402
app = QGuiApplication.instance() or QGuiApplication(sys.argv)
app.setOrganizationName("Arbor")

from backend import design  # noqa: E402
from backend.prefs import Config  # noqa: E402


class DesignTests(unittest.TestCase):
    def test_palette_follows_theme_not_system(self):
        dark_sys = QPalette()
        dark_sys.setColor(QPalette.Window, QColor("#1b1e24"))
        dark_sys.setColor(QPalette.Highlight, QColor("#3daee9"))
        app.setPalette(dark_sys)
        design.capture_system(app)
        cfg = Config(); cfg.reset(); cfg.setTheme("sut"); design.apply(app, cfg)
        self.assertGreater(app.palette().color(QPalette.Window).lightness(), 200)
        self.assertLess(app.palette().color(QPalette.WindowText).lightness(), 60)
        self.assertEqual(app.palette().color(QPalette.Highlight).name().upper(), "#18181A")
        self.assertFalse(design.is_dark())
        cfg.setTheme("grafit")
        self.assertLess(app.palette().color(QPalette.Window).lightness(), 30)
        self.assertTrue(design.is_dark())

    def test_system_accent_captured_before_override(self):
        p = QPalette(); p.setColor(QPalette.Highlight, QColor("#E5534B")); app.setPalette(p)
        design.capture_system(app)
        cfg = Config(); cfg.reset(); cfg.setTheme("renk"); cfg.setGlassColor("plasma"); design.apply(app, cfg)
        self.assertEqual(design.system_accent(), "#E5534B")
        self.assertEqual(cfg.accentColor, "#E5534B")
        self.assertEqual(app.palette().color(QPalette.Highlight).name().upper(), "#E5534B")

    def test_line_icons_not_blue(self):
        from backend import foldericons
        cfg = Config(); cfg.reset(); design.apply(app, cfg)
        self.assertEqual(foldericons.line_color(), "#C6C6CA")
        cfg.setTheme("sut")
        self.assertEqual(foldericons.line_color(), "#3B3B40")

    def test_repeated_apply_uses_latest_config(self):
        a = Config(); a.reset(); a.setTheme("sut"); design.apply(app, a)
        b = Config(); b.reset(); design.apply(app, b)
        self.assertTrue(design.is_dark())
        a.setTheme("sut")  # eski yapılandırma artık paleti sürmemeli
        self.assertTrue(design.is_dark())

    def test_palette_for_independent_of_app_palette(self):
        def roles(p):
            return [(g, r, p.color(g, r).name()) for g in (QPalette.Active, QPalette.Disabled)
                    for r in list(QPalette.ColorRole)[:-1]]
        app.setPalette(design.palette_for("grafit", "#F2F2F4"))
        a = design.palette_for("sut", "#18181A")
        light = QPalette(); light.setColor(QPalette.Window, QColor("#ffffff")); light.setColor(QPalette.Shadow, QColor("#123456"))
        app.setPalette(light)
        b = design.palette_for("sut", "#18181A")
        self.assertEqual(roles(a), roles(b))
        self.assertEqual(a.color(QPalette.Disabled, QPalette.Text).name().upper(), "#8A8A91")
        self.assertEqual(a.color(QPalette.Shadow).name(), "#000000")

    def test_capture_is_idempotent_after_apply(self):
        p = QPalette(); p.setColor(QPalette.Highlight, QColor("#E5534B")); app.setPalette(p)
        design.capture_system(app)
        cfg = Config(); cfg.reset(); design.apply(app, cfg)
        design.capture_system(app)
        self.assertEqual(design.system_accent(), "#E5534B")


if __name__ == "__main__":
    unittest.main()
