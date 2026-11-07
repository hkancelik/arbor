"""Fotoğraf EXIF okuma ve konum yazma testleri."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from backend import photoexif as P  # noqa: E402


class Coords(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(P.parse_coords("41.0082, 28.9784"), (41.0082, 28.9784))
        self.assertEqual(P.parse_coords("-33.86 151.2"), (-33.86, 151.2))
        for bad in ("", "x", "91, 10", "10, 181", "1 2 3"):
            self.assertIsNone(P.parse_coords(bad))


@unittest.skipUnless(P.available() and shutil.which("magick"), "exiv2, bwrap ya da magick yok")
class Roundtrip(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="arbor-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.jpg = os.path.join(self.dir, "a.jpg")
        subprocess.run(["magick", "-size", "20x20", "xc:red", self.jpg], check=True)

    def test_write_then_read(self):
        self.assertEqual(P.read(self.jpg).get("lat"), None)
        self.assertEqual(P.write_gps(self.jpg, -33.8688, -70.5), "")
        m = P.read(self.jpg)
        self.assertAlmostEqual(m["lat"], -33.8688, 4)
        self.assertAlmostEqual(m["lon"], -70.5, 4)

    def test_unsupported_file_left_untouched(self):
        txt = os.path.join(self.dir, "b.txt")
        open(txt, "w").write("merhaba" * 10)
        self.assertNotEqual(P.write_gps(txt, 1, 1), "")
        self.assertEqual(open(txt).read(), "merhaba" * 10)

    def test_remove_and_restore(self):
        orig = open(self.jpg, "rb").read()
        bak = P.backup(self.jpg)
        self.addCleanup(lambda: bak and os.path.exists(bak) and os.unlink(bak))
        self.assertEqual(P.write_gps(self.jpg, 10.5, 20.25), "")
        self.assertEqual(P.modify(self.jpg, P.gps_remove_commands()), "")
        self.assertNotIn("lat", P.read(self.jpg))
        self.assertEqual(P.restore(self.jpg, bak), "")
        self.assertEqual(open(self.jpg, "rb").read(), orig)

    def test_date_set_and_shift(self):
        ch = P.parse_date_change("05.11.2026 14:30")
        cmds, err = P.date_commands(self.jpg, ch)
        self.assertEqual(P.modify(self.jpg, cmds), "")
        self.assertEqual(P.read(self.jpg)["rawTaken"], "2026:11:05 14:30:00")
        cmds, err = P.date_commands(self.jpg, P.parse_date_change("-1 gün 2 saat"))
        P.modify(self.jpg, cmds)
        self.assertEqual(P.read(self.jpg)["rawTaken"], "2026:11:04 12:30:00")

    def test_shift_without_date_is_refused(self):
        cmds, err = P.date_commands(self.jpg, P.parse_date_change("+1 saat"))
        self.assertIsNone(cmds)
        self.assertTrue(err)

    def test_many_nearby_and_without_location(self):
        other = os.path.join(self.dir, "b.jpg")
        subprocess.run(["magick", "-size", "20x20", "xc:blue", other], check=True)
        P.write_gps(other, 39.7, 27.95)
        self.assertEqual(P.without_location(self.dir), [self.jpg])
        near = P.nearby(self.jpg)
        self.assertEqual(near["name"], "b.jpg")
        self.assertAlmostEqual(near["lat"], 39.7, 3)


class DateParse(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(P.parse_date_change("+2 saat")[0], "shift")
        self.assertEqual(P.parse_date_change("05.11.2026")[0], "set")
        for bad in ("", "yarın", "31.02.2026 10:00", "+ x"):
            self.assertIsNone(P.parse_date_change(bad))


if __name__ == "__main__":
    unittest.main()
