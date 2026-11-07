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

    def _layer(self, layer, icon="arbor-folder::"):
        from PySide6.QtCore import QSize, QUrl
        ident = (QUrl.toPercentEncoding(self.d).data().decode() + "?" + QUrl.toPercentEncoding(icon).data().decode()
                 + "&" + layer + "&1@0")
        return providers.FolderLayerProvider().requestImage(ident, QSize(), QSize(256, 256))

    def test_folderlayer_provider_content(self):
        self._pics()
        self.assertGreater(self._layer("content").width(), 1)
        self.assertEqual(self._layer("body").width(), 256)
        self.assertEqual(self._layer("glass").width(), 256)
        self.assertEqual(self._layer("mask").width(), 256)
        _set("showFolderContents", False)
        self.assertEqual(self._layer("content").width(), 1)

    def test_folderlayer_back_front_have_content(self):
        from backend import glassfolder
        self._pics()
        theme = design.current_theme()
        empty_back = glassfolder.cached_render(256, theme, "", "", layer="back")
        empty_front = glassfolder.cached_render(256, theme, "", "", layer="front")
        back = self._layer("back")
        front = self._layer("front")
        self.assertGreater(_mean_diff(back, empty_back), 3)
        self.assertNotEqual(front, empty_front)
        _set("showFolderContents", False)
        self.assertEqual(self._layer("back"), empty_back)
        self.assertEqual(self._layer("front"), empty_front)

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


class FileProviderTests(unittest.TestCase):
    """image://icon/arbor-file:… ve image://fileprev/…: Arbor'un dosya nesneleri."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="arbor-fp-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _prev(self, path, spec, side=256):
        from PySide6.QtCore import QSize, QUrl
        ident = QUrl.toPercentEncoding(path).data().decode() + "?" + QUrl.toPercentEncoding(spec).data().decode() + "&1@0"
        return providers.FilePreviewProvider().requestImage(ident, QSize(), QSize(side, side))

    def _icon(self, name, side):
        from PySide6.QtCore import QSize
        return providers.IconProvider().requestPixmap(name + "|text-x-generic|@0", QSize(), QSize(side, side)).toImage()

    def test_icon_draws_file_object(self):
        from backend import fileicons
        theme = design.current_theme()
        got = self._icon("arbor-file:application/pdf:PDF", 64)
        self.assertEqual(got, fileicons.render(64, "pdf", "PDF", theme).convertToFormat(got.format()))

    def test_icon_label_only_from_48(self):
        # liste (30–34) ve sütun (24–26) boyunda hap okunmaz: etiketsiz çizilir
        from backend import fileicons
        theme = design.current_theme()
        small = self._icon("arbor-file:text/x-python:PY", 40)
        self.assertEqual(small, fileicons.render(40, "code", "", theme).convertToFormat(small.format()))
        big = self._icon("arbor-file:text/x-python:PY", 48)
        self.assertEqual(big, fileicons.render(48, "code", "PY", theme).convertToFormat(big.format()))

    def test_fileprev_photo_uses_thumb(self):
        p = os.path.join(self.d, "a.png")
        _png(p)
        img = self._prev(p, "image/png:PNG")
        self.assertEqual(img.width(), 256)
        self.assertNotEqual(img, fileicons_plain("photo", "PNG"))

    def test_fileprev_without_thumb_is_none(self):
        p = os.path.join(self.d, "a.flac")
        _write(p)
        self.assertEqual(self._prev(p, "audio/flac:FLAC").width(), 1)
        q = os.path.join(self.d, "b.png")
        _write(q, b"bozuk")
        self.assertEqual(self._prev(q, "image/png:PNG").width(), 1)

    def test_fileprev_audio_uses_folder_cover(self):
        p = os.path.join(self.d, "a.flac")
        _write(p)
        _png(os.path.join(self.d, "cover.png"))
        os.rename(os.path.join(self.d, "cover.png"), os.path.join(self.d, "cover.jpg"))
        img = self._prev(p, "audio/flac:FLAC")
        self.assertEqual(img.width(), 256)

    def test_fileprev_audio_cover_rendered_once_per_folder(self):
        # aynı klasördeki parçalar aynı albüm nesnesini paylaşır: kapak bir kez çizilir
        from unittest import mock
        _png(os.path.join(self.d, "cover.jpg"))
        for n in ("a.flac", "b.flac", "c.flac"):
            _write(os.path.join(self.d, n))
        providers._audio_cover_object.cache_clear()
        with mock.patch.object(providers.fileicons, "render", wraps=providers.fileicons.render) as r:
            imgs = [self._prev(os.path.join(self.d, n), "audio/flac:FLAC") for n in ("a.flac", "b.flac", "c.flac")]
        self.assertEqual(r.call_count, 1)
        self.assertTrue(all(i.width() == 256 for i in imgs))

    def test_cover_lookup_cached_per_folder_mtime(self):
        # büyük müzik klasörü: her ses dosyası için klasör yeniden taranmaz; kapak eklenince yeniden bakılır
        from unittest import mock
        real = os.scandir
        with mock.patch.object(foldercontent.os, "scandir", side_effect=real) as scan:
            for _ in range(5):
                self.assertEqual(foldercontent.cached_cover(self.d), "")
            self.assertEqual(scan.call_count, 1)
        _png(os.path.join(self.d, "cover.jpg"))
        st = os.stat(self.d)
        os.utime(self.d, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))  # aynı saniyede de değişsin
        self.assertEqual(foldercontent.cached_cover(self.d), os.path.join(self.d, "cover.jpg"))


def _mean_diff(a, b):
    w, h = a.width(), a.height()
    total = 0.0
    count = 0
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            ca, cb = a.pixelColor(x, y), b.pixelColor(x, y)
            total += (abs(ca.red() - cb.red()) + abs(ca.green() - cb.green()) + abs(ca.blue() - cb.blue())) / 3.0
            count += 1
    return total / max(1, count)


def fileicons_plain(fam, label):
    from backend import fileicons
    return fileicons.render(256, fam, label, design.current_theme())

if __name__ == "__main__":
    unittest.main()
