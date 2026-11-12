"""Tema paleti (backend/design.py) testleri.

    python3 -m unittest tests.test_design -v
"""
import glob
import os
import re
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
        self.assertEqual(design.current_theme(), "sut")
        cfg.setTheme("grafit")
        self.assertLess(app.palette().color(QPalette.Window).lightness(), 30)
        self.assertTrue(design.is_dark())
        self.assertEqual(design.current_theme(), "grafit")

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
        # Renkli cam: vurgu üstü yazı Theme.qml _onColor ile aynı kural (WCAG ≥ 4.5: beyaz, yetmezse koyu)
        cfg = Config(); cfg.reset(); cfg.setTheme("renk"); design.apply(app, cfg)
        self.assertEqual(app.palette().color(QPalette.HighlightedText).name().upper(), "#0B1A08")  # Arbor yeşili
        cfg.setGlassColor("violet")
        self.assertEqual(app.palette().color(QPalette.Highlight).name().upper(), "#9B6BDA")
        # mor üstünde beyaz 3.8:1'de kalıyordu (AA altı): koyu yazı 4.7:1 verir (tests/test_contrast.py)
        self.assertEqual(app.palette().color(QPalette.HighlightedText).name().upper(), "#0B1A08")
        self.assertEqual(design.on_color("#3B2A6E"), "#FFFFFF")     # koyu zeminde beyaz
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
        cfg.setShowFolderContents(False)  # klasör içeriği ayarı simgeleri etkiler: sürüm artar
        self.assertEqual(len(seen), 2)
        cfg.setShowFolderContents(False)  # değişmeyen ayar: sürüm artmaz
        self.assertEqual(len(seen), 2)

    def test_capture_is_idempotent_after_apply(self):
        p = QPalette(); p.setColor(QPalette.Highlight, QColor("#E5534B")); app.setPalette(p)
        design.capture_system(app)
        cfg = Config(); cfg.reset(); design.apply(app, cfg)
        design.capture_system(app)
        self.assertEqual(design.system_accent(), "#E5534B")


# ---------------------------------------------------------------------------------------------------------------------
# Statik tasarım koruması (Plan 8.3): qml/ altında Theme.qml dışında doğrudan renk ya da süre yazılmaz.
# Renkler Theme belirteçlerinden, süreler Theme.dur(...) içinden gelir ("Hareketleri azalt" hepsini sıfırlayabilsin).

QML_DIR = os.path.join(ROOT, "qml")
# belirteç kaynağı: sabit renkler yalnızca burada durur
LINT_SKIP_FILES = {"Theme.qml"}
# Belgelenmiş istisnalar: dosya → {renk (küçük harf): (en çok kaç kez, gerekçe)}. Yeni giriş gerekçesiz eklenmez.
COLOR_ALLOW = {
    "GlassPanel.qml": {
        "#ffffff": (2, "maske mürekkebi: MultiEffect maskesinin alfa kaynağı, ekranda görünen bir renk değil"
                       " (5305f9b beyaz sızıntı düzeltmesi opak beyaz ister)"),
    },
}
# tırnak içinde #rgb, #rgba, #rrggbb ya da #aarrggbb
_HEX_COLOR = re.compile(r"""["']\s*(#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4}))\s*["']""")
# `duration: <ifade>`: ifade satır sonuna, `;` ya da `}`'e dek
_DURATION = re.compile(r"\bduration\s*:\s*([^;}\n]+)")


def _strip_comment(line):
    """Satırdaki `//` yorumunu atar (tırnak içindekine dokunmaz: "image://icon/…" adresleri yorum değildir)."""
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote and line[i - 1] != "\\":
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "/" and line[i:i + 2] == "//":
            return line[:i]
    return line


def lint_colors(name, text):
    """(dosya, satır no, renk) üçlüleri: yorum dışındaki her sabit renk."""
    found, in_block = [], False
    for no, raw in enumerate(text.split("\n"), 1):
        line = raw
        if in_block:
            if "*/" not in line:
                continue
            line, in_block = line.split("*/", 1)[1], False
        if "/*" in line and "*/" not in line.split("/*", 1)[1]:
            line, in_block = line.split("/*", 1)[0], True
        for m in _HEX_COLOR.finditer(_strip_comment(line)):
            found.append((name, no, m.group(1).lower()))
    return found


def lint_durations(name, text):
    """(dosya, satır no, ifade) üçlüleri: Theme.dur(...) içinden geçmeyen her animasyon süresi."""
    found = []
    for no, raw in enumerate(text.split("\n"), 1):
        for m in _DURATION.finditer(_strip_comment(raw)):
            expr = m.group(1).strip()
            # 0 zaten "anında"; kalan her şey Theme.dur ile başlamalı (Theme.dur(a) + 20 gibi sızıntılar da yakalanır)
            if expr == "0" or re.fullmatch(r"Theme\.dur\((?:[^()]|\([^()]*\))*\)", expr):
                continue
            found.append((name, no, expr))
    return found


def _qml_sources():
    for path in sorted(glob.glob(os.path.join(QML_DIR, "*.qml"))):
        name = os.path.basename(path)
        if name in LINT_SKIP_FILES:
            continue
        with open(path, encoding="utf-8") as f:
            yield name, f.read()


class QmlLintTests(unittest.TestCase):
    def test_no_hardcoded_colors_in_qml(self):
        bad, used = [], {}
        for name, text in _qml_sources():
            for f, no, color in lint_colors(name, text):
                if color in COLOR_ALLOW.get(f, {}):
                    used[(f, color)] = used.get((f, color), 0) + 1
                    continue
                bad.append("qml/%s:%d: %s" % (f, no, color))
        self.assertEqual(bad, [], "QML'de sabit renk: Theme.qml'e belirteç ekleyip onu kullanın")
        for f, colors in COLOR_ALLOW.items():
            for color, (limit, _why) in colors.items():
                n = used.get((f, color), 0)
                self.assertGreater(n, 0, "kullanılmayan istisna: %s %s (listeden çıkarın)" % (f, color))
                self.assertLessEqual(n, limit, "istisna sınırı aşıldı: %s %s" % (f, color))

    def test_no_hardcoded_durations_in_qml(self):
        bad = ["qml/%s:%d: duration: %s" % hit for name, text in _qml_sources() for hit in lint_durations(name, text)]
        self.assertEqual(bad, [], "QML'de sabit süre: duration: Theme.dur(<ms>) yazın")

    def test_theme_is_the_only_skipped_file(self):
        # izinli liste genişlerse bilerek genişlesin
        self.assertEqual(LINT_SKIP_FILES, {"Theme.qml"})
        self.assertEqual(sorted(COLOR_ALLOW), ["GlassPanel.qml"])

    def test_linter_catches_violations(self):
        # negatif test: denetimin kendisi kör olmasın
        sample = "\n".join([
            'Rectangle { color: "#E5534B" }',
            "Text { color: '#fff'; styleColor: \"#55000000\" }",
            '// color: "#123456" yorumda sayılmaz',
            'Image { source: "image://icon/x|#notacolor" }   // "#abcdef" yorumda',
            '/* blok yorum: "#00ff00"',
            '   "#0000ff" */ Rectangle { color: "#ABCDEF" }',
            'Rectangle { color: Theme.accent }',
        ])
        self.assertEqual(lint_colors("X.qml", sample),
                         [("X.qml", 1, "#e5534b"), ("X.qml", 2, "#fff"), ("X.qml", 2, "#55000000"),
                          ("X.qml", 6, "#abcdef")])
        sample = "\n".join([
            "NumberAnimation { duration: 900; easing.type: Easing.InOutQuad }",
            "PauseAnimation { duration: Theme.dur(1600) }",
            "NumberAnimation { duration: Theme.dur(paper.index * 900) }",
            "NumberAnimation { duration: Theme.normal }",
            "NumberAnimation { duration: Theme.dur(120) + 40 }",
            "NumberAnimation { duration: 0 }",
            "// duration: 300 yorumda sayılmaz",
            "NumberAnimation { duration: Theme.dur(Math.max(a, b)) }",
        ])
        self.assertEqual(lint_durations("X.qml", sample),
                         [("X.qml", 1, "900"), ("X.qml", 4, "Theme.normal"), ("X.qml", 5, "Theme.dur(120) + 40")])


if __name__ == "__main__":
    unittest.main()
