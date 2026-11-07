"""Dosya nesneleri çizici (backend/fileicons.py) testleri.

    python3 -m unittest tests.test_fileicons -v

Nesne 120×150 birimlik çerçevededir; kare görüntüde yatayda ortalanır (x + 15), 150 birim = boy.
"""
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QGuiApplication, QImage  # noqa: E402
app = QGuiApplication.instance() or QGuiApplication(sys.argv)

from backend import fileicons  # noqa: E402

FAMILIES = "doc pdf photo video audio code text archive sheet slides font package generic".split()


def _opaque_ratio(img):
    w, h = img.width(), img.height()
    n = sum(1 for y in range(h) for x in range(w) if img.pixelColor(x, y).alpha() >= 128)
    return n / (w * h)


def _lum(c):
    return (0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue()) / 255


def _badge_fill_point(size):
    # hap taslakta translate(14 118), 18 yükseklik; kâğıt x=16'da başlar. Hapın kâğıdın soluna taşan
    # şeridi (x 15–16, kenar çizgisinin içi) yalnızca hap dolgusunu gösterir; dikeyde hapın ortası (127)
    s = size / 150
    return int((15 + 15.2) * s), int(127 * s)


def _count_near(img, color, tol=60):
    n = 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if c.alpha() > 200 and (abs(c.red() - color.red()) + abs(c.green() - color.green())
                                    + abs(c.blue() - color.blue())) < tol:
                n += 1
    return n


class FamilyTests(unittest.TestCase):
    def test_family_table(self):
        cases = {("image/jpeg", "JPG"): "photo", ("video/mp4", "MP4"): "video", ("audio/flac", "FLAC"): "audio",
                 ("application/pdf", "PDF"): "pdf", ("text/x-python", "PY"): "code", ("text/plain", "TXT"): "text",
                 ("application/zip", "ZIP"): "archive",
                 ("application/vnd.oasis.opendocument.spreadsheet", "ODS"): "sheet",
                 ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "PPTX"): "slides",
                 ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "DOCX"): "doc",
                 ("font/ttf", "TTF"): "font", ("application/vnd.debian.binary-package", "DEB"): "package",
                 ("application/x-iso9660-image", "ISO"): "package", ("application/octet-stream", "XYZ"): "generic",
                 ("", "PNG"): "photo",
                 ("text/rust", "RS"): "code", ("application/x-ipynb+json", "IPYNB"): "code",
                 ("application/x-bat", "BAT"): "code", ("text/vtt", "VTT"): "text",
                 ("application/x-subrip", "SRT"): "text", ("application/java-archive", "JAR"): "package",
                 ("application/vnd.android.package-archive", "APK"): "package",
                 ("image/svg+xml", "SVG"): "photo"}
        for (m, e), fam in cases.items():
            self.assertEqual(fileicons.family(m, e), fam, (m, e))

    def test_family_more(self):
        cases = {("text/markdown", "MD"): "text", ("application/json", "JSON"): "code",
                 ("text/html", "HTML"): "code", ("application/x-shellscript", "SH"): "code",
                 ("text/csv", "CSV"): "sheet", ("application/x-compressed-tar", "GZ"): "archive",
                 ("application/x-executable", ""): "package", ("application/x-rpm", "RPM"): "package",
                 ("", ""): "generic", ("", "MP3"): "audio"}
        for (m, e), fam in cases.items():
            self.assertEqual(fileicons.family(m, e), fam, (m, e))


class RenderTests(unittest.TestCase):
    def test_every_family_renders_every_theme(self):
        for fam in FAMILIES:
            for theme in ("grafit", "sut", "renk"):
                img = fileicons.render(96, fam, "ABC", theme)
                self.assertFalse(img.isNull())
                self.assertEqual((img.width(), img.height()), (96, 96))
                self.assertGreater(_opaque_ratio(img), 0.15, (fam, theme))

    def test_badge_dark_with_white_text(self):
        img = fileicons.render(150, "text", "TXT", "sut")
        # hap dolgusu sol altta koyu (taslakta translate(14 118) / 150 birim yükseklik → ölçeğe göre)
        self.assertLess(_lum(img.pixelColor(*_badge_fill_point(150))), 0.25)
        # yazı beyaz: hapın yazı bölgesinde beyaza yakın pikseller var, etiketsiz çizimde yok
        plain = fileicons.render(150, "text", "", "sut")
        self.assertNotEqual(img, plain)
        # hapın yazı bölgesi (150 px'te birim = piksel; x + 15): koyu dolgu ve beyaz harfler
        area = [img.pixelColor(x, y) for y in range(120, 134) for x in range(36, 64)]
        self.assertGreater(sum(1 for c in area if _lum(c) < 0.45), 100)
        self.assertGreater(sum(1 for c in area if _lum(c) > 0.9 and c.alpha() > 200), 10)

    def test_long_label_shortened(self):
        short = fileicons.render(150, "generic", "ABCDEF", "grafit")
        longer = fileicons.render(150, "generic", "ABCDEFGHIJKL", "grafit")
        # 6 karakteri aşan etiket kısaltılır: hap kâğıdın sağ kenarını aşmaz
        right = int((15 + 104) * 150 / 150)
        for im in (short, longer):
            col = [im.pixelColor(right + 4, y) for y in range(118, 136)]
            self.assertTrue(all(c.alpha() < 120 for c in col))

    def test_thumb_is_used(self):
        red = QImage(64, 64, QImage.Format_ARGB32); red.fill(QColor("#ff0000"))
        a = fileicons.render(150, "photo", "JPG", "grafit"); b = fileicons.render(150, "photo", "JPG", "grafit", red)
        self.assertNotEqual(a, b)
        self.assertGreater(_count_near(b, QColor("#ff0000")), 500)

    def test_thumb_other_families(self):
        red = QImage(40, 60, QImage.Format_ARGB32); red.fill(QColor("#ff0000"))
        for fam in ("video", "audio", "pdf", "doc"):
            b = fileicons.render(120, fam, "X", "sut", red)
            self.assertGreater(_count_near(b, QColor("#ff0000")), 300, fam)

    def test_no_label_tiny(self):
        self.assertEqual(fileicons.render(22, "text", "", "grafit").width(), 22)

    def test_tiny_skips_label(self):
        self.assertEqual(fileicons.render(22, "text", "TXT", "grafit"), fileicons.render(22, "text", "", "grafit"))

    def test_unknown_family_falls_back(self):
        self.assertEqual(fileicons.render(64, "nope", "", "grafit"), fileicons.render(64, "generic", "", "grafit"))

    def test_cached_render(self):
        a = fileicons.cached_render(72, "pdf", "PDF", "grafit")
        self.assertIs(a, fileicons.cached_render(72, "pdf", "PDF", "grafit"))
        self.assertIsNot(a, fileicons.cached_render(72, "pdf", "PDF", "sut"))
        t = time.perf_counter()
        for _ in range(200):
            fileicons.cached_render(72, "pdf", "PDF", "grafit")
        self.assertLess(time.perf_counter() - t, 0.2)

    def test_prefix(self):
        self.assertEqual(fileicons.PREFIX, "arbor-file:")


if __name__ == "__main__":
    unittest.main()
