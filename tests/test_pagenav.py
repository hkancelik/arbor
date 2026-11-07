"""Önizlemede PDF sayfa gezintisi (backend/pagenav.py) ve video kare şeridi (backend/videostrip.py) testleri.

    QT_QPA_PLATFORM=offscreen python3 -m unittest tests.test_pagenav -v
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QMarginsF, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QPageSize, QPainter, QPdfWriter  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(sys.argv)

from backend import pagenav, sandbox, videostrip  # noqa: E402

HAVE_PDF = bool(shutil.which("pdfinfo") and shutil.which("pdftoppm") and sandbox.available())
HAVE_VIDEO = bool(shutil.which("ffmpeg") and shutil.which("ffprobe") and sandbox.available())


def wait_for(cond, timeout=30):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


def make_pdf(path, pages):
    w = QPdfWriter(path)
    w.setPageSize(QPageSize(QPageSize.A6))
    w.setPageMargins(QMarginsF(0, 0, 0, 0))
    p = QPainter(w)
    for i in range(pages):
        if i:
            w.newPage()
        p.fillRect(0, 0, 2000, 3000, QColor(255, 0, 0) if i % 2 == 0 else QColor(0, 0, 255))
    p.end()


class ParseTests(unittest.TestCase):
    def test_parse_pages(self):
        self.assertEqual(pagenav.parse_pages("Title:  x\nPages:          42\nEncrypted: no\n"), 42)

    def test_parse_pages_bad(self):
        self.assertEqual(pagenav.parse_pages(""), 0)
        self.assertEqual(pagenav.parse_pages("Pages: abc"), 0)
        self.assertEqual(pagenav.parse_pages("Pages: -3"), 0)

    def test_parse_pages_absurd_is_rejected(self):
        self.assertEqual(pagenav.parse_pages("Pages: 99999999999"), 0)

    def test_frame_times_even(self):
        t = videostrip.frame_times(100, 10)
        self.assertEqual(len(t), 10)
        self.assertAlmostEqual(t[0], 5)
        self.assertAlmostEqual(t[-1], 95)
        self.assertEqual(t, sorted(t))

    def test_frame_times_invalid_duration(self):
        self.assertEqual(videostrip.frame_times(0, 10), [])
        self.assertEqual(videostrip.frame_times(float("nan"), 10), [])


class CacheTests(unittest.TestCase):
    def test_lru_evicts_oldest(self):
        c = pagenav.PageCache(2)
        c.put("a", 1)
        c.put("b", 2)
        c.get("a")               # a yeniden kullanıldı: b en eski olur
        c.put("c", 3)
        self.assertEqual(c.get("a"), 1)
        self.assertIsNone(c.get("b"))
        self.assertEqual(c.get("c"), 3)


@unittest.skipUnless(HAVE_PDF, "pdfinfo/pdftoppm/bwrap yok")
class PdfTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="arbor-test-")
        cls.pdf = os.path.join(cls.tmp, "belge.pdf")
        make_pdf(cls.pdf, 3)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_page_count(self):
        self.assertEqual(pagenav.pdf_pages(self.pdf), 3)

    def test_page_count_of_garbage_is_zero(self):
        bad = os.path.join(self.tmp, "bozuk.pdf")
        with open(bad, "wb") as f:
            f.write(b"bu bir pdf degil")
        self.assertEqual(pagenav.pdf_pages(bad), 0)

    def test_render_pages_differ_and_fit_side(self):
        a = pagenav.render_page(self.pdf, 1, 300)
        b = pagenav.render_page(self.pdf, 2, 300)
        self.assertIsNotNone(a)
        self.assertLessEqual(max(a.width(), a.height()), 300)
        self.assertGreater(a.pixelColor(a.width() // 2, a.height() // 2).red(), 200)
        self.assertGreater(b.pixelColor(b.width() // 2, b.height() // 2).blue(), 200)

    def test_render_out_of_range_page_is_none(self):
        self.assertIsNone(pagenav.render_page(self.pdf, 9, 300))

    def test_render_rejects_nonpositive_page(self):
        self.assertIsNone(pagenav.render_page(self.pdf, 0, 300))

    def test_provider_caches_pages(self):
        calls = []
        real = pagenav.render_page

        def counting(path, page, side):
            calls.append(page)
            return real(path, page, side)
        prov = pagenav.PageProvider(render=counting)
        enc = QUrl.toPercentEncoding(self.pdf).data().decode()
        mt = int(os.stat(self.pdf).st_mtime)
        from PySide6.QtCore import QSize
        i1 = prov.requestImage(f"{enc}?{mt}&2", QSize(), QSize(400, 400))
        i2 = prov.requestImage(f"{enc}?{mt}&2", QSize(), QSize(400, 400))
        self.assertFalse(i1.isNull())
        self.assertEqual(calls, [2])          # ikincisi bellekten
        self.assertEqual(i1.size(), i2.size())

    def test_service_counts_in_background_and_caches(self):
        calls = []

        def counting(path):
            calls.append(path)
            return 3
        svc = pagenav.PageNav(count=counting, enabled=True)
        got = []
        svc.ready.connect(got.append)
        self.assertEqual(svc.fetch(self.pdf, "application/pdf"), 0)      # henüz bilinmiyor
        self.assertTrue(wait_for(lambda: got))
        self.assertEqual(svc.fetch(self.pdf, "application/pdf"), 3)
        self.assertEqual(len(calls), 1)

    def test_service_ignores_non_pdf_and_disabled(self):
        svc = pagenav.PageNav(count=lambda p: 5, enabled=True)
        self.assertEqual(svc.fetch(self.pdf, "text/plain"), 0)
        self.assertEqual(pagenav.PageNav(count=lambda p: 5, enabled=False).fetch(self.pdf, "application/pdf"), 0)

    def test_service_skips_fifo(self):
        fifo = os.path.join(self.tmp, "boru.pdf")
        os.mkfifo(fifo)
        svc = pagenav.PageNav(count=lambda p: 5, enabled=True)
        self.assertEqual(svc.fetch(fifo, "application/pdf"), 0)


@unittest.skipUnless(HAVE_VIDEO, "ffmpeg/ffprobe/bwrap yok")
class VideoStripTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="arbor-test-")
        cls.video = os.path.join(cls.tmp, "klip.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=20:size=320x240:rate=10",
                        "-pix_fmt", "yuv420p", cls.video], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _svc(self, cache):
        return videostrip.VideoStrip(cache_dir=cache, enabled=True)

    def test_generates_ten_frames_and_caches_on_disk(self):
        cache = tempfile.mkdtemp(dir=self.tmp)
        svc = self._svc(cache)
        self.assertEqual(svc.fetch(self.video, "video/mp4"), {})
        self.assertTrue(wait_for(lambda: svc.fetch(self.video, "video/mp4").get("done")))
        m = svc.fetch(self.video, "video/mp4")
        self.assertEqual(len(m["frames"]), 10)
        self.assertTrue(all(m["frames"]))
        self.assertEqual(len(m["times"]), 10)
        self.assertAlmostEqual(m["duration"], 20, delta=1)
        img = videostrip.load_frame(self.video, 4, cache_dir=cache)
        self.assertIsNotNone(img)
        self.assertLessEqual(img.width(), videostrip.FRAME_WIDTH)
        # kareler zamana göre farklı: testsrc'de sayaç ilerler
        self.assertNotEqual(videostrip.load_frame(self.video, 0, cache_dir=cache),
                            videostrip.load_frame(self.video, 9, cache_dir=cache))

        # ikinci hizmet örneği diskten okur, ffmpeg çalıştırmaz
        calls = []
        svc2 = videostrip.VideoStrip(cache_dir=cache, enabled=True, extract=lambda *a: calls.append(a))
        m2 = svc2.fetch(self.video, "video/mp4")
        self.assertTrue(m2.get("done"))
        self.assertEqual(calls, [])

    def test_changed_file_gets_new_key(self):
        cache = tempfile.mkdtemp(dir=self.tmp)
        k1 = videostrip.cache_key(self.video)
        copy = os.path.join(self.tmp, "kopya.mp4")
        shutil.copy(self.video, copy)
        os.utime(copy, (1, 1))
        self.assertNotEqual(videostrip.cache_key(copy), k1)
        self.assertIsNone(videostrip.load_frame(copy, 0, cache_dir=cache))

    def test_non_video_and_disabled(self):
        svc = self._svc(tempfile.mkdtemp(dir=self.tmp))
        self.assertEqual(svc.fetch(self.video, "audio/mpeg"), {})
        off = videostrip.VideoStrip(cache_dir=self.tmp, enabled=False)
        self.assertEqual(off.fetch(self.video, "video/mp4"), {})

    def test_latest_request_wins_and_old_is_abandoned(self):
        cache = tempfile.mkdtemp(dir=self.tmp)
        other = os.path.join(self.tmp, "digeri.mp4")
        shutil.copy(self.video, other)
        order = []

        def slow(path, t, side):
            order.append(path)
            time.sleep(0.15)
            return None
        svc = videostrip.VideoStrip(cache_dir=cache, enabled=True, extract=slow, duration=lambda p: 20.0)
        svc.fetch(self.video, "video/mp4")
        wait_for(lambda: order, 5)
        svc.fetch(other, "video/mp4")                     # kullanıcı başka dosyaya geçti
        wait_for(lambda: other in order, 15)
        self.assertIn(other, order)
        self.assertLess(order.count(self.video), 10)       # eskisinin kalan kareleri atlandı

    def test_prune_keeps_newest(self):
        cache = tempfile.mkdtemp(dir=self.tmp)
        for i in range(5):
            d = os.path.join(cache, f"k{i}")
            os.makedirs(d)
            os.utime(d, (1000 + i, 1000 + i))
        videostrip.prune(cache, keep=2)
        self.assertEqual(sorted(os.listdir(cache)), ["k3", "k4"])


if __name__ == "__main__":
    unittest.main()
