"""Yalıtılmış resim çözücü testleri.

    python3 -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402

from backend import sandbox  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication([])


@unittest.skipUnless(sandbox.available(), "bubblewrap kurulu değil")
class DecoderIdleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="arbor-sandbox-")
        self.png = os.path.join(self.tmp.name, "a.png")
        img = QImage(40, 20, QImage.Format_ARGB32)
        img.fill(Qt.red)
        img.save(self.png)

    def tearDown(self):
        self.tmp.cleanup()

    def test_decoder_exits_when_idle_and_respawns(self):
        d = sandbox.Decoder(idle=0.3)
        self.assertEqual(d.size(self.png), (40, 20))
        proc = d._proc
        self.assertIsNotNone(proc)
        end = time.monotonic() + 5
        while d._proc is not None and time.monotonic() < end:
            time.sleep(0.05)
        self.assertIsNone(d._proc, "boşta kalan çözücü süreci kapanmadı")
        self.assertIsNotNone(proc.poll(), "çözücü süreci hâlâ yaşıyor")
        # yeni istek yeni bir süreç açar
        self.assertEqual(d.image(self.png, 16).width(), 16)
        d._kill()

    def test_busy_decoder_is_kept(self):
        d = sandbox.Decoder(idle=0.6)
        d.size(self.png)
        proc = d._proc
        for _ in range(6):
            time.sleep(0.2)
            d.size(self.png)
        self.assertIs(d._proc, proc, "kullanılan çözücü kapatıldı")
        d._kill()


if __name__ == "__main__":
    unittest.main()
