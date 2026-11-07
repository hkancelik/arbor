"""Cam klasör çizici (backend/glassfolder.py) testleri.

    python3 -m unittest tests.test_glassfolder -v

Piksel koordinatları 200 px çizimdedir; 200×184 çerçeve kare içinde dikeyde ortalanır (y + 8).
"""
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QGuiApplication  # noqa: E402
app = QGuiApplication.instance() or QGuiApplication(sys.argv)

from backend import foldericons, glassfolder  # noqa: E402


def _dist(a, b):
    return abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue())


# gövdenin üstü, kapağın üstünde (çerçeve y=26: üst kenarın antialias çizgisinden biraz içeride)
BODY_TOP = (100, 34)


class GlassFolderTests(unittest.TestCase):
    def test_body_color_per_theme(self):
        for theme, top in (("grafit", "#2a2a2d"), ("sut", "#3a3a3e"), ("renk", "#73b765")):
            img = glassfolder.render(200, theme)
            c = img.pixelColor(*BODY_TOP)
            self.assertLess(_dist(c, QColor(top)), 40, theme)

    def test_user_color_overrides_theme(self):
        img = glassfolder.render(200, "renk", color="#E5534B")
        c = img.pixelColor(*BODY_TOP)
        self.assertGreater(c.red(), c.green() + 60)

    def test_blur_only_inside_cover(self):
        # basamağın üstünde (x=160,y=70) kâğıt net, kapağın içinde (x=60,y=100) bulanık
        doc = glassfolder.Content("doc", [])
        sharp = glassfolder.render(200, "grafit", content=doc, layer="back")
        full = glassfolder.render(200, "grafit", content=doc)
        self.assertEqual(sharp.pixelColor(160, 70), full.pixelColor(160, 70))
        self.assertNotEqual(sharp.pixelColor(60, 100), full.pixelColor(60, 100))

    def test_no_haze_outside_folder(self):
        img = glassfolder.render(200, "grafit", content=glassfolder.Content("doc", []))
        for x, y in ((2, 2), (197, 2), (2, 60), (197, 60)):
            self.assertEqual(img.pixelColor(x, y).alpha(), 0, (x, y))

    def test_front_layer_is_transparent_above_cover(self):
        front = glassfolder.render(200, "grafit", layer="front")
        self.assertEqual(front.pixelColor(*BODY_TOP).alpha(), 0)
        self.assertGreater(front.pixelColor(100, 140).alpha(), 0)

    def test_etched_glyph_drawn(self):
        # ev işaretinin alt çizgisi: 64'lük kutuda y=46 → çerçeve 122 + 2.3 × 8.5 ≈ 141.5 → piksel ≈ 150
        plain = glassfolder.render(200, "grafit")
        home = glassfolder.render(200, "grafit", glyph="home")
        self.assertNotEqual(plain.pixelColor(100, 150), home.pixelColor(100, 150))
        self.assertTrue(foldericons.GLYPHS["trash"])

    def test_tiny_glyph_is_bold_and_bright(self):
        # R6: küçük boyda kazınmış işaret okunmaz; büyük ve açık (beyaz ~%90) çizilir. Her temada,
        # işaretli ve işaretsiz çizim birkaç pikselde ayrışmalı ve ayrışan piksellerin çoğu parlak olmalı
        # 36: kenar çubuğunun 18 px simgesi 2× istenir
        for theme, n in (("grafit", 16), ("sut", 16), ("renk", 16), ("grafit", 36)):
            plain = glassfolder.render(n, theme)
            home = glassfolder.render(n, theme, glyph="music")
            changed = bright = 0
            for y in range(n):
                for x in range(n):
                    a, b = plain.pixelColor(x, y), home.pixelColor(x, y)
                    if _dist(a, b) > 60:
                        changed += 1
                        if min(b.red(), b.green(), b.blue()) >= 200:
                            bright += 1
            self.assertGreaterEqual(changed, 6, (theme, n))
            # kazıma (%72 beyaz, ince) 36 px'te yalnız ~3 parlak piksel verir; kalın işaret çok daha fazla
            self.assertGreaterEqual(bright, n * n // 50, (theme, n))

    def test_small_size_renders(self):
        img = glassfolder.render(22, "sut", content=glassfolder.Content("photo", []))
        self.assertFalse(img.isNull()); self.assertEqual(img.width(), 22)

    def test_real_images_drawn(self):
        pic = glassfolder.QImage(40, 30, glassfolder.QImage.Format_ARGB32_Premultiplied)
        pic.fill(QColor("#ff0000"))
        for kind in ("doc", "photo", "music"):
            drawn = glassfolder.render(200, "grafit", content=glassfolder.Content(kind, []), layer="back")
            real = glassfolder.render(200, "grafit", content=glassfolder.Content(kind, [pic]), layer="back")
            self.assertNotEqual(drawn, real, kind)

    def _pic(self):
        pic = glassfolder.QImage(40, 30, glassfolder.QImage.Format_ARGB32_Premultiplied)
        pic.fill(QColor("#ff0000"))
        return pic

    def test_layers_compose_to_all(self):
        # gövde + içerik + (bulanık içeriğin maskeyle kırpılmışı) + cam, "all" ile yaklaşık aynı olmalı
        size = 200
        content = glassfolder.Content("photo", [self._pic()])
        full = glassfolder.render(size, "grafit", content=content, layer="all")
        out = glassfolder.render(size, "grafit", content=content, layer="body")
        stuff = glassfolder.render(size, "grafit", content=content, layer="content")
        mask = glassfolder.render(size, "grafit", content=content, layer="mask")
        glassfolder._over(out, stuff)
        glassfolder._over(out, glassfolder.masked(glassfolder.blur(stuff, 5), mask))
        glassfolder._over(out, glassfolder.render(size, "grafit", content=content, layer="glass"))
        total = 0
        for y in range(0, size, 4):
            for x in range(0, size, 4):
                a, b = full.pixelColor(x, y), out.pixelColor(x, y)
                total += (abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue())) / 3
        self.assertLess(total / (50 * 50), 6)

    def test_mask_layer(self):
        m = glassfolder.render(200, "grafit", layer="mask")
        self.assertEqual(m.pixelColor(100, 30 + 8).alpha(), 0)
        self.assertEqual(m.pixelColor(100, 140 + 8).alpha(), 255)

    def test_glass_has_no_blurred_copy(self):
        a = glassfolder.render(200, "grafit", content=glassfolder.Content("doc", [self._pic()]), layer="glass")
        b = glassfolder.render(200, "grafit", layer="glass")
        self.assertEqual(a, b)

    def test_cache_is_fast(self):
        t = time.perf_counter()
        for _ in range(200):
            glassfolder.cached_render(72, "grafit", "documents")
        self.assertLess(time.perf_counter() - t, 0.5)


if __name__ == "__main__":
    unittest.main()
