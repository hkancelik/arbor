"""Gömülü terminal: VT öykünücüsü ve pty üzerinden gerçek kabuk ile klasör eşlemesi."""
import os
import shutil
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from backend import vt  # noqa: E402
from backend.terminal import Terminal, key_bytes  # noqa: E402


def rows(s):
    return ["".join(c[0] for c in r).rstrip() for r in s.cells]


class VT(unittest.TestCase):
    def test_text_colors_and_cursor(self):
        s = vt.Screen(20, 4)
        s.feed("ab\r\n\x1b[31mred\x1b[0m\x1b[1;2HZ")
        self.assertEqual(rows(s)[:2], ["aZ", "red"])
        self.assertEqual(s.cells[1][0][1], 1)
        self.assertEqual(s.cells[1][3][1], vt.DEFAULT)

    def test_truecolor_and_256(self):
        s = vt.Screen(10, 2)
        s.feed("\x1b[38;2;10;20;30mA\x1b[48;5;200mB")
        self.assertEqual(s.cells[0][0][1], vt.TRUE | (10 << 16) | (20 << 8) | 30)
        self.assertEqual(s.cells[0][1][2], 200)

    def test_wrap_scroll_and_history(self):
        s = vt.Screen(5, 2)
        s.feed("abcdefgh\r\nxyz")
        self.assertEqual(rows(s), ["fgh", "xyz"])
        self.assertEqual(s.text_of(s.line(0)), "abcde")
        self.assertEqual(s.pushed, 1)

    def test_alt_screen_restores_main(self):
        s = vt.Screen(10, 3)
        s.feed("main\x1b[?1049h\x1b[2Jvim\x1b[?1049l")
        self.assertEqual(rows(s)[0], "main")
        self.assertFalse(s.alt)

    def test_wide_and_dsr(self):
        out = []
        s = vt.Screen(10, 2, reply=out.append)
        s.feed("日\x1b[6n")
        self.assertEqual(s.cells[0][1][0], "")
        self.assertEqual(out, [b"\x1b[1;3R"])

    def test_scroll_region_and_erase(self):
        s = vt.Screen(4, 4)
        s.feed("1\r\n2\r\n3\r\n4\x1b[2;3r\x1b[3;1H\n")
        self.assertEqual(rows(s), ["1", "3", "", "4"])
        s.feed("\x1b[2J")
        self.assertEqual(rows(s), ["", "", "", ""])

    def test_keys(self):
        self.assertEqual(key_bytes(Qt.Key_Up, "", Qt.NoModifier), b"\x1b[A")
        self.assertEqual(key_bytes(Qt.Key_Up, "", Qt.NoModifier, True), b"\x1bOA")
        self.assertEqual(key_bytes(Qt.Key_C, "\x03", Qt.ControlModifier), b"\x03")
        self.assertEqual(key_bytes(Qt.Key_Right, "", Qt.ControlModifier), b"\x1b[1;5C")
        self.assertEqual(key_bytes(Qt.Key_F5, "", Qt.NoModifier), b"\x1b[15~")
        self.assertEqual(key_bytes(Qt.Key_A, "ş", Qt.NoModifier), "ş".encode())


@unittest.skipUnless(shutil.which("bash"), "bash yok")
class Pty(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="arbor-term-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        os.mkdir(os.path.join(self.dir, "alt klasör"))
        self.old_shell = os.environ.get("SHELL")
        os.environ["SHELL"] = shutil.which("bash")
        self.addCleanup(lambda: os.environ.__setitem__("SHELL", self.old_shell) if self.old_shell else os.environ.pop("SHELL", None))
        self.t = Terminal()
        self.t.setWidth(800)
        self.t.setHeight(400)
        self.t.setProperty("active", True)
        self.addCleanup(self.t.shutdown)
        self.cwds = []
        self.t.cwdChanged.connect(self.cwds.append)

    def pump(self, cond, timeout=5):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            if cond():
                return True
            time.sleep(0.02)
        return False

    def text(self):
        s = self.t.screen
        return "\n".join(s.text_of(s.line(i)) for i in range(len(s.history) + s.rows))

    def test_command_output(self):
        self.t.start(self.dir)
        self.assertTrue(self.t.property("running"))
        self.t.sendText("echo merhaba-$((6*7))\r")
        self.assertTrue(self.pump(lambda: "merhaba-42" in self.text()), self.text())

    def test_view_to_shell_cd(self):
        self.t.start(self.dir)
        self.pump(lambda: "$" in self.text() or "#" in self.text())
        time.sleep(0.3)
        QCoreApplication.processEvents()
        sub = os.path.join(self.dir, "alt klasör")
        self.t.syncTo(sub)
        self.t.sendText("pwd\r")
        self.assertTrue(self.pump(lambda: self.text().count(sub) >= 1 and "pwd" in self.text()), self.text())
        self.assertEqual(self.cwds, [], "Arbor'un kendi cd'si görünüme geri bildirilmemeli")

    def test_shell_cd_to_view(self):
        self.t.start(self.dir)
        time.sleep(0.3)
        self.t.sendText("cd 'alt klasör'\r")
        self.assertTrue(self.pump(lambda: self.cwds), self.text())
        self.assertEqual(self.cwds[-1], os.path.join(self.dir, "alt klasör"))

    def test_exit_and_restart(self):
        self.t.start(self.dir)
        time.sleep(0.3)
        self.t.sendText("exit\r")
        self.assertTrue(self.pump(lambda: not self.t.property("running")))
        self.assertIn("Kabuk kapandı", self.text())


class SendQueue(unittest.TestCase):
    """Bloklamayan pty'ye sığmayan veri kuyrukta bekler; büyük yapıştırma kesilmez."""

    def test_large_write_is_delivered_completely(self):
        app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841
        t = Terminal()
        r, w = os.pipe()
        os.set_blocking(r, False)
        os.set_blocking(w, False)
        t._fd = w
        data = bytes(range(256)) * 4096          # 1 MB: boru arabelleğinden (64 KB) çok büyük
        got = bytearray()
        try:
            t._send(data)
            self.assertTrue(t._out)              # hepsi tek seferde yazılamadı
            end = time.monotonic() + 10
            while len(got) < len(data) and time.monotonic() < end:
                QCoreApplication.processEvents()
                try:
                    got += os.read(r, 1 << 16)
                except BlockingIOError:
                    pass
            self.assertEqual(bytes(got), data)
            self.assertFalse(t._out)
        finally:
            t._drop_out()
            t._fd = -1
            os.close(r)
            os.close(w)

    def test_oversized_text_is_refused_with_a_notice(self):
        app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841
        t = Terminal()
        r, w = os.pipe()
        os.set_blocking(w, False)
        t._fd = w
        notes = []
        t.notice.connect(notes.append)
        try:
            t._send(b"x" * (9 << 20))
            self.assertEqual(len(notes), 1)
            self.assertFalse(t._out)
        finally:
            t._fd = -1
            os.close(r)
            os.close(w)


if __name__ == "__main__":
    unittest.main()
