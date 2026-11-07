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

from PySide6.QtCore import QSize, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPainter, QPalette  # noqa: E402
app = QGuiApplication.instance() or QGuiApplication(sys.argv)
app.setOrganizationName("Arbor")

from backend import design, providers  # noqa: E402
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

    def test_highlighted_text_matches_theme_rule(self):
        # Renkli cam: vurgu üstü yazı Theme.qml _onColor ile aynı kural (L* > 0.55 koyu, değilse beyaz)
        cfg = Config(); cfg.reset(); cfg.setTheme("renk"); design.apply(app, cfg)
        self.assertEqual(app.palette().color(QPalette.HighlightedText).name().upper(), "#0B1A08")  # Arbor yeşili
        cfg.setGlassColor("violet")
        self.assertEqual(app.palette().color(QPalette.Highlight).name().upper(), "#9B6BDA")
        self.assertEqual(app.palette().color(QPalette.HighlightedText).name().upper(), "#FFFFFF")
        cfg.setGlassColor("yellow")
        self.assertEqual(app.palette().color(QPalette.HighlightedText).name().upper(), "#0B1A08")

    def test_neutral_themes_ignore_glass_color(self):
        # Grafit ve Süt'te "Plasma rengi" seçili olsa da vurgu ve üstündeki yazı nötr kalır
        p = QPalette(); p.setColor(QPalette.Highlight, QColor("#3DAEE9")); app.setPalette(p)
        design.capture_system(app)
        cfg = Config(); cfg.reset(); cfg.setGlassColor("plasma"); design.apply(app, cfg)
        for theme, hl, on in (("grafit", "#F2F2F4", "#111111"), ("sut", "#18181A", "#FFFFFF")):
            cfg.setTheme(theme)
            self.assertEqual(app.palette().color(QPalette.Highlight).name().upper(), hl)
            self.assertEqual(app.palette().color(QPalette.HighlightedText).name().upper(), on)

    def test_revision_bumps_after_palette(self):
        # simge sürümü palet uygulandıktan sonra artar ve Config.designRev'den okunur
        cfg = Config(); cfg.reset(); design.apply(app, cfg)
        seen = []
        cfg.designChanged.connect(lambda: seen.append((design.is_dark(), cfg.designRev)))
        before = cfg.designRev
        cfg.setTheme("sut")
        self.assertEqual(seen, [(False, before + 1)])
        cfg.setShowFolderContents(False)  # palet değişmedi: sürüm de değişmez
        self.assertEqual(len(seen), 1)

    def test_capture_is_idempotent_after_apply(self):
        p = QPalette(); p.setColor(QPalette.Highlight, QColor("#E5534B")); app.setPalette(p)
        design.capture_system(app)
        cfg = Config(); cfg.reset(); design.apply(app, cfg)
        design.capture_system(app)
        self.assertEqual(design.system_accent(), "#E5534B")


def _ink(img):
    """Opak piksellerin ortalama açıklığı (simge çizgisinin rengi)."""
    img = img.convertToFormat(QImage.Format_ARGB32)
    vals = [img.pixelColor(x, y).lightness() for y in range(img.height()) for x in range(img.width())
            if img.pixelColor(x, y).alpha() > 128]
    return sum(vals) / len(vals) if vals else None


def _solid(size, colors):
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    w = size // len(colors)
    for i, c in enumerate(colors):
        p.fillRect(i * w, 2, w, size - 4, QColor(c))
    p.end()
    return img


class SymbolicIconTests(unittest.TestCase):
    """Sistem simge motoru (KIconEngine) yoksa tek renkli simgeleri tema metin rengine boyayan yol."""

    def test_monochrome_icon_takes_text_color(self):
        out = providers.tint_symbolic(_solid(16, ["#232629"]), QColor("#F3F3F4"))
        self.assertGreater(_ink(out), 200)
        self.assertEqual(out.pixelColor(8, 0).alpha(), 0)  # saydam kenar saydam kalır

    def test_multicolor_and_saturated_icons_untouched(self):
        for colors in (["#232629", "#3DAEE9"], ["#E5534B"]):
            src = _solid(16, colors)
            out = providers.tint_symbolic(src, QColor("#F3F3F4"))
            self.assertEqual(out.convertToFormat(QImage.Format_ARGB32), src.convertToFormat(QImage.Format_ARGB32))

    @unittest.skipUnless(os.path.isfile("/usr/share/icons/breeze/actions/16/go-previous.svg"), "breeze yok")
    def test_provider_follows_theme_with_qt_engine(self):
        # ekransız ortamda KDE platform teması yok: Qt'nin kendi motoru boyamadan çizer (gerçek oturumda
        # simge teması bulunamayınca ya da Plasma dışında olan budur); sağlayıcı yine tema rengini vermeli
        old = (QIcon.themeSearchPaths(), QIcon.themeName())
        QIcon.setThemeSearchPaths(["/usr/share/icons"])
        QIcon.setThemeName("breeze")
        prov = providers.IconProvider()
        cfg = Config(); cfg.reset(); design.apply(app, cfg)
        try:
            for theme, light in (("grafit", True), ("sut", False), ("renk", True)):
                cfg.setTheme(theme)
                ink = _ink(prov.requestPixmap("go-previous|@%d" % cfg.designRev, QSize(), QSize(32, 32)).toImage())
                if light:
                    self.assertGreater(ink, 200, theme)
                else:
                    self.assertLess(ink, 60, theme)
        finally:
            cfg.reset()
            QIcon.setThemeSearchPaths(old[0]); QIcon.setThemeName(old[1])


if __name__ == "__main__":
    unittest.main()
