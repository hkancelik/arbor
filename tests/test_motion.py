"""Hareketli cam nesneleri testleri (LiquidBar, JobCard, QuickLook): gerçek pencerede ekransız prob ile.

    python3 -m unittest tests.test_motion -v
"""
import unittest

from tests.test_live import run_probe


class LiquidBarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_probe("liquid")

    def test_liquid_fill_width(self):
        o = self.out
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["qmlErrors"], [])
        self.assertEqual(o["fillWidth"], 64)
        self.assertTrue(o["hasGlow"])

    def test_liquid_no_loops(self):
        o = self.out
        self.assertEqual(o["infiniteLoops"], 0)

    def test_liquid_theme_colors(self):
        o = self.out
        self.assertEqual(o["grafitTop"], "#f4f4f6")
        self.assertEqual(o["grafitBottom"], "#a9a9b0")
        self.assertEqual(o["sutTop"], "#56565c")
        self.assertEqual(o["sutBottom"], "#18181b")

    def test_sidebar_capsule(self):
        o = self.out
        self.assertEqual(o["qmlErrors"], [])
        sb = o["sidebar"]
        self.assertGreaterEqual(sb["drives"], 1)
        self.assertEqual(sb["liquidCount"], sb["drives"])
        self.assertEqual(sb["rect4Count"], 0)


if __name__ == "__main__":
    unittest.main()
