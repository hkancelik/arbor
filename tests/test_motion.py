"""Hareketli cam nesneleri testleri (LiquidBar, JobCard, QuickLook): gerçek pencerede ekransız prob ile.

    python3 -m unittest tests.test_motion -v
"""
import glob
import os
import re
import unittest

from tests.test_live import run_probe

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Sonsuz döngüsü `running:` ile değil betikle başlatılan animasyonlar: (dosya, bloktaki ayırt edici metin) → gerekçe
_LOOP_ALLOW = {
    ("JobCard.qml", "jobPaperLoop"): "papersActive (!Config.reduceMotion) kapatır; test_jobcard_reduce_motion sınar",
}
_REDUCE_GUARD = re.compile(r"running:[^\n]*(reduceMotion|Theme\.dur\()")


def _infinite_loop_blocks():
    """qml/ altındaki her `loops: Animation.Infinite` için (dosya, satır, çevreleyen animasyon bloğunun metni)."""
    for path in sorted(glob.glob(os.path.join(ROOT, "qml", "*.qml"))):
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
        for i, ln in enumerate(lines):
            if "loops: Animation.Infinite" not in ln:
                continue
            # bloğun başı: döngü satırından geriye doğru, açılmamış ilk "{"
            depth, start = 0, i
            for j in range(i, -1, -1):
                seg = lines[j] if j < i else ln.split("loops:")[0]
                depth += seg.count("}") - seg.count("{")
                if depth < 0:
                    start = j
                    break
            # bloğun sonu: başlangıçtan ileri, ayraçlar dengelenene dek
            depth, end = 0, start
            for j in range(start, len(lines)):
                depth += lines[j].count("{") - lines[j].count("}")
                if depth <= 0:
                    end = j
                    break
            yield os.path.basename(path), i + 1, "\n".join(lines[start:end + 1])


class InfiniteLoopGuardTests(unittest.TestCase):
    """Plan 8.2: sonsuz döngülü göstergeler "Hareketleri azalt" açıkken CPU/GPU döngüsüne girmez."""

    def test_infinite_loops_stop_with_reduce_motion(self):
        blocks = list(_infinite_loop_blocks())
        self.assertGreaterEqual(len(blocks), 5)
        bad = []
        for name, line, text in blocks:
            if any(name == f and mark in text for (f, mark) in _LOOP_ALLOW):
                continue
            if not _REDUCE_GUARD.search(text):
                bad.append("%s:%d" % (name, line))
        self.assertEqual(bad, [], "running koşulunda !Theme.reduceMotion yok")

    def test_allowlist_entries_still_exist(self):
        seen = {(n, m) for n, _l, t in _infinite_loop_blocks() for (f, m) in _LOOP_ALLOW if n == f and m in t}
        self.assertEqual(seen, set(_LOOP_ALLOW))

    def test_folder_load_bar_stops(self):
        o = run_probe("loadbar")
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["qmlErrors"], [])
        self.assertTrue(o["hasBar"])
        self.assertTrue(o["visibleNormal"])
        self.assertTrue(o["runningNormal"])
        self.assertAlmostEqual(o["widthNormal"], 0.25, places=2)
        # azaltılmış harekette çizgi görünür kalır (yükleme sürüyor) ama kıpırdamaz: tam genişlikte, yerinde
        self.assertTrue(o["visibleReduced"])
        self.assertFalse(o["runningReduced"])
        self.assertEqual(o["xReduced"], 0)
        self.assertAlmostEqual(o["widthReduced"], 1.0, places=2)
        self.assertTrue(o["runningBack"])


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


class JobCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_probe("jobcard")
        cls.out_del = run_probe("jobcard_delete")
        cls.out_conv = run_probe("jobcard_convert")

    def test_jobcard_layers_order(self):
        o = self.out
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["qmlErrors"], [])
        self.assertIsNotNone(o["srcBackZ"])
        self.assertIsNotNone(o["paper0Z"])
        self.assertIsNotNone(o["srcFrontZ"])
        self.assertLess(o["srcBackZ"], o["paper0Z"])
        self.assertLess(o["paper0Z"], o["srcFrontZ"])
        self.assertLess(o["dstBackZ"], o["paper0Z"])
        self.assertLess(o["paper0Z"], o["dstFrontZ"])
        self.assertTrue(len(o["images"]) >= 7)
        for img in o["images"]:
            self.assertEqual(img["s"], o["readyStatus"], img)

    def test_jobcard_liquid_follows_progress(self):
        o = self.out
        self.assertIsNotNone(o["tubeWidth"])
        self.assertEqual(o["fillWidth"], round(0.4 * o["tubeWidth"]))

    def test_jobcard_texts(self):
        o = self.out
        self.assertIn("3 / 10 dosya", o["titleText"] or "")
        self.assertEqual(o["etaText"], "2 sn kaldı")
        self.assertEqual(o["sizeText"], "400 B / 1,0 KB")
        self.assertEqual(o["speedText"], "500 B/sn")

    def test_jobcard_done(self):
        o = self.out
        self.assertEqual(o["doneTitle"], "Tamamlandı · 10 dosya")
        self.assertFalse(o["donePaperVisible"])
        self.assertFalse(o["afterDoneVisible"])

    def test_jobcard_cancel_no_done(self):
        o = self.out
        self.assertEqual(o["cancelCalls"], 1)
        self.assertFalse(o["cancelCardVisible"])
        self.assertNotIn("Tamamlandı", o["cancelTitle"] or "")

    def test_jobcard_short_job_hidden(self):
        o = self.out
        self.assertFalse(o["shortVisibleDuring"])
        self.assertFalse(o["shortVisibleAfter"])
        self.assertNotIn("Tamamlandı", o["shortTitle"] or "")

    def test_jobcard_indeterminate_static(self):
        o = self.out
        self.assertEqual(o["indeterminateFillWidth"], 0)
        self.assertEqual(o["nonPaperInfiniteLoops"], 0)

    def test_jobcard_reduce_motion(self):
        o = self.out
        self.assertTrue(o["paperVisibleNormal"])
        self.assertFalse(o["paperVisibleReduced"])

    def test_jobcard_delete_and_convert(self):
        d = self.out_del
        self.assertEqual(d["errors"], [])
        self.assertEqual(d["qmlErrors"], [])
        self.assertFalse(d["dstBackVisible"])
        self.assertFalse(d["dstFrontVisible"])
        c = self.out_conv
        self.assertEqual(c["errors"], [])
        self.assertEqual(c["qmlErrors"], [])
        self.assertTrue(c["hasTarget0"])


class QuickLookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_probe("quicklook")
        cls.out_large = run_probe("quicklook_large")

    def test_quicklook_scrim_blur(self):
        o = self.out
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["qmlErrors"], [])
        self.assertTrue(o["hasBlurScrim"])
        self.assertTrue(o["scrimHasBackdrop"])
        self.assertTrue(o["scrimBlurEnabled"])

    def test_quicklook_real_thumb(self):
        o = self.out
        self.assertTrue(o["iconHasThumb"])
        self.assertFalse(o["fallbackVisible"])

    def test_quicklook_strip(self):
        o = self.out
        self.assertEqual(o["stripCount"], 3)
        self.assertEqual(o["stripCurrentIndex"], 0)
        items = o["stripItems"]
        self.assertEqual(len(items), 3)
        self.assertTrue(items[0]["ring"])
        self.assertFalse(items[1]["ring"])
        self.assertEqual(items[0]["y"], items[1]["y"] - 2)

    def test_quicklook_nav(self):
        o = self.out
        self.assertIs(o["prevEnabledAt0"], False)
        self.assertIs(o["nextEnabledAt0"], True)
        self.assertEqual(o["rowAfterNext"], 1)

    def test_quicklook_edges(self):
        o = self.out
        self.assertIs(o["nextEnabledAtLast"], False)
        self.assertEqual(o["rowAfter99"], 2)

    def test_quicklook_open_with(self):
        o = self.out
        self.assertEqual(o["openWithCalls"], [[o["photoDir"] + "/p0.png"]])

    def test_quicklook_keys_unchanged(self):
        o = self.out
        self.assertEqual(o["rowAfterKeyRight"], 1)
        self.assertFalse(o["openedAfterEsc"])
        self.assertTrue(o["openedReopen"])
        self.assertFalse(o["openedAfterSpace"])

    def test_quicklook_reduce_motion(self):
        o = self.out
        self.assertGreater(o["enterNormalMaxDur"], 120)
        self.assertGreaterEqual(o["enterReducedMaxDur"], 0)
        self.assertLessEqual(o["enterReducedMaxDur"], 120)

    def test_quicklook_strip_large(self):
        o = self.out_large
        self.assertEqual(o["errors"], [])
        self.assertEqual(o["qmlErrors"], [])
        self.assertEqual(o["stripCount"], 600)
        self.assertGreater(o["stripDelegates"], 0)
        self.assertLess(o["stripDelegates"], 60)


if __name__ == "__main__":
    unittest.main()
