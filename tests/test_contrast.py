"""Renk karşıtlığı (Plan 9.3): tema belirteçleri WCAG 2.1 AA eşiklerini sağlar.

    python3 -m unittest tests.test_contrast -v

Bağıl parlaklık  L = 0.2126·R + 0.7152·G + 0.0722·B  (sRGB doğrusallaştırılmış),
karşıtlık oranı  (L1 + 0.05) / (L2 + 0.05). Normal metin ≥ 4.5:1; büyük metin, simge ve arayüz parçaları ≥ 3:1.

Renkler gerçek Theme.qml'den, üç temada (Grafit, Süt, Renkli cam) ekransız prob ile okunur; Renkli cam'da ana
düğme her cam rengi için ayrıca ölçülür. Bir renk eşiğin altına düşerse test hangi tema ve hangi çift olduğunu söyler.
"""
import unittest

from tests.test_theme import run_probe

THEMES = ("grafit", "sut", "renk")
AA_TEXT = 4.5       # normal metin
AA_LARGE = 3.0      # büyük metin, simgeler, arayüz parçaları (WCAG 1.4.11)

# (ön plan, zemin, eşik, ne için)
PAIRS = [
    ("text", "canvas", AA_TEXT, "ana metin"),
    ("dim", "canvas", AA_TEXT, "ikincil metin"),
    ("danger", "canvas", AA_TEXT, "hata iletileri"),
    ("onPrimary", "primary", AA_TEXT, "ana düğme yazısı"),
    ("dangerText", "danger", AA_TEXT, "tehlikeli eylem düğmesi yazısı"),
    ("ringText", "ring", AA_TEXT, "halka üstündeki yazı"),
    ("primary", "canvas", AA_LARGE, "ana düğme / seçim"),
    ("faint", "canvas", AA_LARGE, "yer tutucu ve üçüncül metin"),
    ("gitModified", "canvas", AA_LARGE, "git rozeti"),
    ("gitNew", "canvas", AA_LARGE, "git rozeti"),
    ("gitStaged", "canvas", AA_LARGE, "git rozeti"),
]


def luminance(hex_color):
    """WCAG bağıl parlaklığı: "#rrggbb" → 0 (siyah) … 1 (beyaz)."""
    def lin(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a, b):
    """İki rengin karşıtlık oranı: 1 (aynı) … 21 (siyah-beyaz); sıradan bağımsız."""
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class FormulaTests(unittest.TestCase):
    def test_known_values(self):
        self.assertAlmostEqual(luminance("#000000"), 0.0)
        self.assertAlmostEqual(luminance("#ffffff"), 1.0)
        self.assertAlmostEqual(contrast("#000000", "#ffffff"), 21.0)
        self.assertAlmostEqual(contrast("#ffffff", "#ffffff"), 1.0)
        # WCAG'nin bilinen sınır örneği: beyaz üstünde #767676 tam 4.5'i geçer, #777777 geçmez
        self.assertGreaterEqual(contrast("#767676", "#ffffff"), 4.5)
        self.assertLess(contrast("#777777", "#ffffff"), 4.5)

    def test_symmetric(self):
        self.assertAlmostEqual(contrast("#123456", "#fedcba"), contrast("#fedcba", "#123456"))


class ThemeContrastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_probe("tokens")

    def test_probe_ran_clean(self):
        self.assertEqual(self.out["errors"], [])
        self.assertEqual(self.out["qmlErrors"], [])

    def test_token_pairs_meet_aa(self):
        low = []
        for theme in THEMES:
            t = self.out["themes"][theme]["all"]
            for fg, bg, need, what in PAIRS:
                ratio = contrast(t[fg], t[bg])
                if ratio < need:
                    low.append("%s: %s (%s) / %s (%s) = %.2f < %.1f — %s" % (theme, fg, t[fg], bg, t[bg], ratio, need, what))
        self.assertEqual(low, [], "WCAG AA eşiğinin altında")

    def test_plan_pairs_per_theme(self):
        # yol haritasındaki dört çift, tema tema (iletide oranlar görünsün)
        for theme in THEMES:
            t = self.out["themes"][theme]["all"]
            with self.subTest(theme=theme):
                self.assertGreaterEqual(contrast(t["text"], t["canvas"]), AA_TEXT)
                self.assertGreaterEqual(contrast(t["dim"], t["canvas"]), AA_TEXT)
                self.assertGreaterEqual(contrast(t["primary"], t["canvas"]), AA_LARGE)
                self.assertGreaterEqual(contrast(t["onPrimary"], t["primary"]), AA_TEXT)

    def test_every_glass_color_keeps_primary_button_readable(self):
        glass = self.out["glass"]
        self.assertGreaterEqual(len(glass), 11)             # Arbor yeşili + on klasör rengi
        low = []
        for name, t in glass.items():
            for fg, bg, need in (("onPrimary", "primary", AA_TEXT), ("ringText", "ring", AA_TEXT),
                                 ("primary", "canvas", AA_LARGE), ("text", "canvas", AA_TEXT)):
                ratio = contrast(t[fg], t[bg])
                if ratio < need:
                    low.append("renk/%s: %s (%s) / %s (%s) = %.2f < %.1f" % (name, fg, t[fg], bg, t[bg], ratio, need))
        self.assertEqual(low, [])

    def test_glass_colors_differ(self):
        # prob gerçekten renk değiştiriyor mu: hepsi aynı çıkarsa üstteki test boşuna geçer
        self.assertGreaterEqual(len({t["primary"] for t in self.out["glass"].values()}), 10)


class OnColorRuleTests(unittest.TestCase):
    """backend/design.py on_color (Qt paletindeki HighlightedText) Theme._onColor ile aynı kuralı uygular."""

    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from backend import design
        cls.design = design

    def test_any_accent_gets_readable_text(self):
        # sistemin vurgu rengi ("Plasma" seçeneği) herhangi bir renk olabilir: kural her renkte 4.5'i tutmalı
        low = []
        for r in range(0, 256, 15):
            for g in range(0, 256, 15):
                for b in range(0, 256, 15):
                    c = "#%02x%02x%02x" % (r, g, b)
                    ratio = contrast(self.design.on_color(c).lower(), c)
                    if ratio < AA_TEXT:
                        low.append("%s → %.2f" % (c, ratio))
        self.assertEqual(low, [])

    def test_keeps_the_design_choices(self):
        on = self.design.on_color
        self.assertEqual(on("#5FAE52"), "#0B1A08")          # Arbor yeşili: koyu yazı (spec)
        self.assertEqual(on("#18181A"), "#FFFFFF")
        self.assertEqual(on("#F2F2F4"), "#0B1A08")
        self.assertEqual(on("#9B6BDA"), "#0B1A08")          # mor: beyaz 3.8'de kalıyordu

    def test_matches_theme_qml_for_every_glass_color(self):
        out = run_probe("tokens")
        for name, t in out["glass"].items():
            self.assertEqual(self.design.on_color(t["primary"]).lower(), t["onPrimary"], name)


if __name__ == "__main__":
    unittest.main()
