"""Ses/video bilgisi (ffprobe) testleri: ayrıştırma, biçimleme, yalıtılmış okuma, arka plan ve önbellek.

    python3 -m unittest tests.test_mediainfo -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from backend import i18n  # noqa: E402
from backend import mediainfo as M  # noqa: E402

APP = QGuiApplication.instance() or QGuiApplication([])

# ffprobe çıktısının kısaltılmış örneği: bir video izi, iki ses izi, iki altyazı, bir kapak resmi
SAMPLE = {
    "streams": [
        {"index": 0, "codec_name": "h264", "codec_type": "video", "width": 1920, "height": 1080,
         "r_frame_rate": "30000/1001", "avg_frame_rate": "30000/1001", "disposition": {"attached_pic": 0}},
        {"index": 1, "codec_name": "aac", "codec_type": "audio", "sample_rate": "44100", "channels": 2,
         "channel_layout": "stereo", "disposition": {"attached_pic": 0}},
        {"index": 2, "codec_name": "ac3", "codec_type": "audio", "sample_rate": "48000", "channels": 6,
         "channel_layout": "5.1(side)", "disposition": {"attached_pic": 0}},
        {"index": 3, "codec_name": "subrip", "codec_type": "subtitle"},
        {"index": 4, "codec_name": "subrip", "codec_type": "subtitle"},
        {"index": 5, "codec_name": "mjpeg", "codec_type": "video", "width": 600, "height": 600,
         "disposition": {"attached_pic": 1}},
    ],
    "format": {"format_name": "matroska,webm", "format_long_name": "Matroska / WebM",
               "duration": "3723.400000", "bit_rate": "5234000"},
}

SONG = {
    "streams": [
        {"index": 0, "codec_name": "mp3", "codec_type": "audio", "sample_rate": "44100", "channels": 2,
         "channel_layout": "stereo"},
        {"index": 1, "codec_name": "png", "codec_type": "video", "width": 500, "height": 500,
         "disposition": {"attached_pic": 1}},
    ],
    "format": {"format_name": "mp3", "format_long_name": "MP2/3 (MPEG audio layer 2/3)",
               "duration": "185.2", "bit_rate": "320000",
               "tags": {"artist": "Barış Manço", "album": "Darısı Başınıza", "title": "Dönence",
                        "date": "1981-01-01"}},
}


def wait_for(cond, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


class Parse(unittest.TestCase):
    def test_video_fields(self):
        m = M.parse(SAMPLE)
        self.assertAlmostEqual(m["duration"], 3723.4)
        self.assertEqual(m["container"], "Matroska / WebM")
        self.assertEqual(m["video"], {"codec": "h264", "width": 1920, "height": 1080, "fps": 30000 / 1001})
        self.assertEqual(m["audio"], {"codec": "aac", "channels": 2, "layout": "stereo", "rate": 44100})
        self.assertEqual(m["bitrate"], 5234000)
        self.assertEqual(m["audioCount"], 2)
        self.assertEqual(m["subCount"], 2)

    def test_cover_art_is_not_video(self):
        m = M.parse(SONG)
        self.assertNotIn("video", m)
        self.assertEqual(m["tags"], {"artist": "Barış Manço", "album": "Darısı Başınıza", "title": "Dönence",
                                     "year": "1981"})

    def test_stream_tags_and_upper_case_keys(self):
        # Ogg/Opus etiketleri iz üzerinde ve büyük harfli gelir
        data = {"streams": [{"codec_type": "audio", "codec_name": "opus", "sample_rate": "48000", "channels": 1,
                             "tags": {"ARTIST": "Sezen Aksu", "YEAR": "1991"}}],
                "format": {"format_name": "ogg", "duration": "5"}}
        self.assertEqual(M.parse(data)["tags"], {"artist": "Sezen Aksu", "year": "1991"})

    def test_garbage_is_tolerated(self):
        self.assertEqual(M.parse({}), {})
        self.assertEqual(M.parse({"streams": "x", "format": []}), {})
        m = M.parse({"streams": [{"codec_type": "video", "width": "abc", "r_frame_rate": "0/0"}],
                     "format": {"duration": "N/A", "bit_rate": "N/A"}})
        self.assertNotIn("duration", m)
        self.assertNotIn("bitrate", m)

    def test_control_characters_in_tags_are_neutralised(self):
        data = {"streams": [], "format": {"tags": {"title": "a‮gpj.exe\nb" + "x" * 500}}}
        t = M.parse(data)["tags"]["title"]
        self.assertNotIn("‮", t)
        self.assertNotIn("\n", t)
        self.assertLessEqual(len(t), 200)


class Format(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, i18n, "_current", i18n._current)
        i18n._current = "tr"

    def test_duration(self):
        self.assertEqual(M.fmt_duration(3723.4), "1:02:03")
        self.assertEqual(M.fmt_duration(185.2), "3:05")
        self.assertEqual(M.fmt_duration(5), "0:05")
        self.assertEqual(M.fmt_duration(0.4), "0:00")

    def test_rows_turkish(self):
        rows = dict(M.rows(M.parse(SAMPLE)))
        self.assertEqual(rows["Süre"], "1:02:03")
        self.assertEqual(rows["Kapsayıcı"], "Matroska / WebM")
        self.assertEqual(rows["Video"], "H.264, 1920 × 1080, 29,97 kare/sn")
        self.assertEqual(rows["Ses"], "AAC, stereo, 44,1 kHz")
        self.assertEqual(rows["Bit hızı"], "5,2 Mb/sn")
        self.assertEqual(rows["Ses izleri"], "2")
        self.assertEqual(rows["Altyazılar"], "2")

    def test_rows_english_decimal_point(self):
        i18n._current = "en"
        rows = dict(M.rows(M.parse(SAMPLE)))
        self.assertTrue(rows["Video"].endswith("29.97 kare/sn"), rows["Video"])
        self.assertEqual(rows["Ses"], "AAC, stereo, 44.1 kHz")

    def test_rows_song(self):
        rows = M.rows(M.parse(SONG))
        d = dict(rows)
        self.assertEqual(d["Sanatçı"], "Barış Manço")
        self.assertEqual(d["Albüm"], "Darısı Başınıza")
        self.assertEqual(d["Başlık"], "Dönence")
        self.assertEqual(d["Yıl"], "1981")
        self.assertEqual(d["Bit hızı"], "320 kb/sn")
        self.assertNotIn("Video", d)
        self.assertNotIn("Ses izleri", d)     # tek iz: sayı gösterilmez

    def test_summary(self):
        self.assertEqual(M.summary(M.parse(SAMPLE)), "1:02:03 · 1920 × 1080 · H.264")
        self.assertEqual(M.summary(M.parse(SONG)), "3:05 · MP3")
        self.assertEqual(M.summary({}), "")

    def test_is_media(self):
        self.assertTrue(M.is_media("video/mp4"))
        self.assertTrue(M.is_media("audio/flac"))
        self.assertTrue(M.is_media("application/ogg"))
        self.assertFalse(M.is_media("image/png"))
        self.assertFalse(M.is_media(""))


@unittest.skipUnless(M.available() and shutil.which("ffmpeg"), "ffprobe, ffmpeg ya da bwrap yok")
class RealProbe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="arbor-media-")
        cls.mp4 = os.path.join(cls.dir, "klip.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25",
                        "-f", "lavfi", "-i", "sine=f=440:sample_rate=48000", "-t", "2",
                        "-c:v", "libx264", "-c:a", "aac", "-ac", "2", cls.mp4], check=True)
        cls.mp3 = os.path.join(cls.dir, "şarkı.mp3")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:sample_rate=44100",
                        "-t", "1", "-metadata", "artist=Sanatçı Adı", "-metadata", "album=Albüm",
                        "-metadata", "title=Başlık", "-metadata", "date=2003", cls.mp3], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, True)

    def test_video(self):
        m = M.probe(self.mp4)
        self.assertAlmostEqual(m["duration"], 2, delta=0.2)
        self.assertEqual(m["video"]["codec"], "h264")
        self.assertEqual((m["video"]["width"], m["video"]["height"]), (320, 240))
        self.assertAlmostEqual(m["video"]["fps"], 25)
        self.assertEqual(m["audio"]["rate"], 48000)
        self.assertEqual(m["audio"]["channels"], 2)

    def test_audio_tags(self):
        m = M.probe(self.mp3)
        self.assertEqual(m["tags"], {"artist": "Sanatçı Adı", "album": "Albüm", "title": "Başlık", "year": "2003"})

    def test_not_media_returns_empty(self):
        p = os.path.join(self.dir, "metin.mp4")
        with open(p, "w") as f:
            f.write("bu bir video değil\n" * 20)
        self.assertEqual(M.probe(p), {})

    def test_fifo_is_not_opened(self):
        p = os.path.join(self.dir, "boru.mp3")
        os.mkfifo(p)
        t = time.monotonic()
        self.assertEqual(M.probe(p), {})
        self.assertLess(time.monotonic() - t, 2)

    def test_runs_inside_sandbox(self):
        """ffprobe ev klasörünü görmemeli: komut bwrap ile başlar ve dosyanın gerçek yolu araca verilmez."""
        seen = []
        orig = subprocess.run

        def spy(cmd, *a, **k):
            seen.append(list(cmd))
            return orig(cmd, *a, **k)
        subprocess.run = spy
        try:
            M.probe(self.mp4)
        finally:
            subprocess.run = orig
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][0], M.sandbox.BWRAP)
        self.assertIn("ffprobe", seen[0])
        self.assertNotIn(self.mp4, seen[0])


class Service(unittest.TestCase):
    """MediaInfo: ilk çağrı boş döner ve arka planda okur; bitince ready(yol) gelir, sonuç önbellekten okunur."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="arbor-media-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "a.mkv")
        with open(self.path, "wb") as f:
            f.write(b"x" * 100)
        self.calls = []
        self.gate = threading.Event()
        self.gate.set()

        def fake_probe(path):
            self.gate.wait(10)
            self.calls.append(path)
            return M.parse(SAMPLE)
        self.svc = M.MediaInfo(probe=fake_probe, enabled=True)
        self.ready = []
        self.svc.ready.connect(self.ready.append)

    def test_async_then_cached(self):
        self.assertEqual(self.svc.fetch(self.path, "video/x-matroska"), {})
        self.assertTrue(wait_for(lambda: self.ready == [self.path]))
        res = self.svc.fetch(self.path, "video/x-matroska")
        self.assertEqual(res["summary"], "1:02:03 · 1920 × 1080 · H.264")
        self.assertIn(["Süre", "1:02:03"], res["rows"])
        self.svc.fetch(self.path, "video/x-matroska")
        self.assertEqual(self.calls, [self.path])          # önbellekten: yeniden okunmadı

    def test_changed_file_is_read_again(self):
        self.svc.fetch(self.path, "video/x-matroska")
        self.assertTrue(wait_for(lambda: len(self.ready) == 1))
        with open(self.path, "ab") as f:
            f.write(b"y")                                   # boyut değişti → anahtar değişti
        self.assertEqual(self.svc.fetch(self.path, "video/x-matroska"), {})
        self.assertTrue(wait_for(lambda: len(self.ready) == 2))
        self.assertEqual(len(self.calls), 2)

    def test_fast_navigation_skips_stale_requests(self):
        """Okuma sürerken art arda seçilen dosyalardan yalnızca en sonuncusu okunur."""
        others = []
        for i in range(5):
            p = os.path.join(self.dir, f"{i}.mkv")
            with open(p, "wb") as f:
                f.write(b"z")
            others.append(p)
        self.gate.clear()
        self.svc.fetch(self.path, "video/x-matroska")      # bu okunmaya başladı, kapıda bekliyor
        time.sleep(0.05)
        for p in others:
            self.svc.fetch(p, "video/x-matroska")
        self.gate.set()
        self.assertTrue(wait_for(lambda: others[-1] in self.ready))
        self.assertEqual(self.calls, [self.path, others[-1]])

    def test_non_media_and_missing_ffprobe(self):
        self.assertEqual(self.svc.fetch(self.path, "image/png"), {})
        off = M.MediaInfo(probe=lambda p: self.fail("çağrılmamalı"), enabled=False)
        self.assertEqual(off.fetch(self.path, "video/mp4"), {})
        QCoreApplication.processEvents()
        time.sleep(0.05)
        self.assertEqual(self.calls, [])

    def test_failed_probe_is_cached_as_empty(self):
        svc = M.MediaInfo(probe=lambda p: (self.calls.append(p), {})[1], enabled=True)
        ready = []
        svc.ready.connect(ready.append)
        self.assertEqual(svc.fetch(self.path, "video/mp4"), {})
        self.assertTrue(wait_for(lambda: ready))
        self.assertEqual(svc.fetch(self.path, "video/mp4"), {})
        time.sleep(0.05)
        self.assertEqual(len(self.calls), 1)


if __name__ == "__main__":
    unittest.main()
