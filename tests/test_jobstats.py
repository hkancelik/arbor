"""İş hızı ve kalan süre hesabı testleri (backend/jobstats.py)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication  # noqa: E402
app = QGuiApplication.instance() or QGuiApplication(sys.argv)

from backend import i18n  # noqa: E402
from backend.jobstats import Rate, fmt_eta, fmt_speed  # noqa: E402
from backend.util import fmt_size  # noqa: E402


class JobStatsTests(unittest.TestCase):
    def setUp(self):
        i18n.apply("tr")

    def test_rate_speed(self):
        r = Rate()
        r.update(0, 1000, 0)
        r.update(500, 1000, 1)
        r.update(1000, 1000, 2)
        self.assertGreaterEqual(r.speed, 450)
        self.assertLessEqual(r.speed, 550)
        self.assertEqual(r.eta, 0)

    def test_rate_zero_bytes(self):
        r = Rate()
        r.update(0, 0, 0)
        r.update(0, 0, 1)
        self.assertEqual(r.speed, 0)
        self.assertEqual(r.eta, -1)

    def test_rate_ignores_same_time(self):
        r = Rate()
        r.update(100, 1000, 5.0)
        r.update(200, 1000, 5.0)
        r.update(50, 1000, 6.0)
        self.assertEqual(r.speed, 0)

    def test_fmt_eta(self):
        self.assertEqual(fmt_eta(45), "45 sn kaldı")
        self.assertEqual(fmt_eta(125), "2 dk kaldı")
        self.assertEqual(fmt_eta(3720), "1 sa 2 dk kaldı")
        self.assertEqual(fmt_eta(-1), "")

    def test_fmt_speed(self):
        bps = 48 * 1024 * 1024
        self.assertEqual(fmt_speed(bps), fmt_size(bps) + "/sn")
        self.assertEqual(fmt_speed(0), "")


if __name__ == "__main__":
    unittest.main()
