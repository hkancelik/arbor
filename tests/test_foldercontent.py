"""Klasör içeriği taraması ve cam klasör sağlayıcıları.

    python3 -m unittest tests.test_foldercontent -v
"""
import os
import shutil
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_cfg = tempfile.TemporaryDirectory(prefix="arbor-foldercontent-cfg-")
_cache = tempfile.TemporaryDirectory(prefix="arbor-foldercontent-cache-")
os.environ["XDG_CONFIG_HOME"] = _cfg.name
os.environ["XDG_CACHE_HOME"] = _cache.name

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage  # noqa: E402
app = QGuiApplication.instance() or QGuiApplication(sys.argv)
app.setOrganizationName("Arbor")

from backend import design, foldercontent, providers, util  # noqa: E402


def _png(path, color="#c03030"):
    img = QImage(32, 32, QImage.Format_RGB32)
    img.fill(QColor(color))
    assert img.save(path, "PNG")


def _write(path, data=b"x"):
    with open(path, "wb") as f:
        f.write(data)


def _set(key, value):
    s = QSettings("Arbor", "arbor")
    s.setValue("prefs/" + key, value)
    s.sync()


def tearDownModule():
    _cfg.cleanup()
    _cache.cleanup()


class PickTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="arbor-fc-")

    def tearDown(self):
        os.chmod(self.d, 0o700)
        shutil.rmtree(self.d, ignore_errors=True)

    def test_photo_folder(self):
        for i in range(3):
            _png(os.path.join(self.d, f"{i}.png"), "#%02x3030" % (60 * i + 60))
        _write(os.path.join(self.d, "not.txt"))
        c = foldercontent.pick(self.d)
        self.assertEqual(c.kind, "photo")
        self.assertEqual(len(c.images), 3)

    def test_music_folder(self):
        for n in ("a.flac", "b.flac"):
            _write(os.path.join(self.d, n), b"")
        c = foldercontent.pick(self.d)
        self.assertEqual(c.kind, "music")
        self.assertEqual(c.images, [])

    def test_music_cover_case_insensitive(self):
        _write(os.path.join(self.d, "a.flac"), b"")
        _png(os.path.join(self.d, "Cover.JPG"))
        self.assertTrue(foldercontent.find_cover(self.d).endswith("Cover.JPG"))
        self.assertEqual(foldercontent.find_cover(tempfile.gettempdir() + "/yok-" + str(time.time())), "")

    def test_undecodable_attempts_bounded(self):
        # çözülemeyen çok sayıda dosya: sınırlı sayıda _generate denemesi, hızlı dönüş
        for i in range(300):
            _write(os.path.join(self.d, f"{i}.png"), b"garbage")
        calls = []
        orig = providers._generate
        providers._generate = lambda p, side: calls.append(p)
        try:
            t = time.monotonic()
            c = foldercontent.pick(self.d)
            elapsed = time.monotonic() - t
        finally:
            providers._generate = orig
        self.assertEqual(c.kind, "photo")
        self.assertEqual(c.images, [])
        self.assertLessEqual(len(calls), 6)
        self.assertLess(elapsed, 1)

    def test_doc_folder(self):
        for n in ("a.txt", "b.txt"):
            _write(os.path.join(self.d, n))
        self.assertEqual(foldercontent.pick(self.d).kind, "doc")

    def test_empty_folder(self):
        os.mkdir(os.path.join(self.d, "alt"))
        _write(os.path.join(self.d, ".gizli"))
        self.assertEqual(foldercontent.pick(self.d).kind, "empty")

    @unittest.skipIf(os.geteuid() == 0, "root izinleri yok sayar")
    def test_unreadable(self):
        _write(os.path.join(self.d, "a.txt"))
        os.chmod(self.d, 0)
        self.assertEqual(foldercontent.pick(self.d).kind, "empty")

    def test_scan_limit(self):
        for i in range(1000):
            _write(os.path.join(self.d, f"{i}.txt"))
        t = time.monotonic()
        c = foldercontent.pick(self.d)
        self.assertLess(time.monotonic() - t, 1)
        self.assertEqual(c.kind, "doc")


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="arbor-fc-")
        QSettings("Arbor", "arbor").clear()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)
        QSettings("Arbor", "arbor").clear()

    def _pics(self):
        for i in range(3):
            _png(os.path.join(self.d, f"{i}.png"))

    def _req(self, icon):
        from PySide6.QtCore import QSize, QUrl
        ident = QUrl.toPercentEncoding(self.d).data().decode() + "?" + QUrl.toPercentEncoding(icon).data().decode() + "&1@0"
        return providers.FolderPreviewProvider().requestImage(ident, QSize(), QSize(256, 256))

    def test_trash_icon_name(self):
        self.assertTrue(util.special_icon(util.TRASH_FILES).startswith("arbor-folder:trash:"))

    def test_preview_respects_setting(self):
        self._pics()
        self.assertGreater(self._req("arbor-folder::").width(), 1)
        _set("showFolderContents", False)
        self.assertEqual(self._req("arbor-folder::").width(), 1)

    def test_preview_for_special_glyph(self):
        self._pics()
        self.assertGreater(self._req("arbor-folder:music:").width(), 1)

    def test_preview_empty_folder_is_none(self):
        self.assertEqual(self._req("arbor-folder::").width(), 1)

    def test_renk_theme_follows_glass_color(self):
        old = design._theme
        try:
            design._theme = "renk"
            _set("glassColor", "blue")
            from backend.prefs import resolve_accent
            blue = resolve_accent("renk", "blue", design.system_accent())
            self.assertEqual(providers._glass_color(""), blue)
            self.assertNotEqual(blue, resolve_accent("renk", "arbor", design.system_accent()))
            _set("glassColor", "arbor")  # varsayılan yeşil: tablodaki Renkli malzeme (renk boş)
            self.assertEqual(providers._glass_color(""), "")
            # kullanıcının .directory rengi kazanır
            self.assertEqual(providers._glass_color("red"), "red")
            design._theme = "grafit"
            self.assertEqual(providers._glass_color(""), "")
        finally:
            design._theme = old


if __name__ == "__main__":
    unittest.main()
