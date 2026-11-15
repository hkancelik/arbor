"""Hızlı başlatma (arka planda hazır bekleme) testleri.

    python3 -m unittest discover -s tests -v

Gerçek QML penceresi ayrı bir süreçte (tests/_resident_probe.py) denenir; ayarlar ve önbellek geçici klasöre
yönlendirildiği için kullanıcının kendi Arbor ayarlarına dokunulmaz.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class ResidentFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="arbor-resident-")
        root = cls.tmp.name
        dirs = [os.path.join(root, n) for n in ("a", "b", "c")]
        for d in dirs:
            os.mkdir(d)
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_CONFIG_HOME=os.path.join(root, "cfg"),
                   XDG_CACHE_HOME=os.path.join(root, "cache"), XDG_DATA_HOME=os.path.join(root, "data"),
                   HOME=os.path.join(root, "home"))
        os.makedirs(env["HOME"])
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "_resident_probe.py"), *dirs],
                           capture_output=True, text=True, timeout=120, env=env, cwd=ROOT)
        line = next((ln for ln in r.stdout.splitlines() if ln.startswith("RESULT ")), None)
        if line is None:
            raise AssertionError(f"yardımcı süreç sonuç vermedi\nstdout:\n{r.stdout}\nstderr:\n{r.stderr}")
        cls.out = json.loads(line[len("RESULT "):])
        cls.dirs = dirs
        cls.stderr = r.stderr

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_starts_hidden_and_stays_alive(self):
        self.assertTrue(self.out["starts_hidden"])
        self.assertTrue(self.out["resident_enabled"])
        self.assertFalse(self.out["quit_on_last_closed"], "pencere kapanınca uygulama çıkardı")

    def test_request_shows_window_in_requested_folder(self):
        self.assertTrue(self.out["shown_after_request"])
        self.assertEqual(self.out["path_after_request"], self.dirs[0])
        self.assertEqual(self.out["tabs_after_request"], 1)

    def test_close_hides_instead_of_quitting(self):
        self.assertTrue(self.out["hidden_after_close"])
        self.assertTrue(self.out["fresh_after_close"])

    def test_close_drops_extra_tabs_while_hidden(self):
        self.assertEqual(self.out["tabs_after_close"], 1, "gizli pencerede eski sekmeler bellekte kaldı")

    def test_trim_memory_runs(self):
        self.assertTrue(self.out["trim_result"])

    def test_reopen_resets_session(self):
        self.assertTrue(self.out["shown_again"])
        self.assertEqual(self.out["path_second"], self.dirs[1])
        self.assertEqual(self.out["tabs_second"], 1, "eski sekmeler kaldı")
        self.assertTrue(self.out["fresh_cleared"])

    def test_request_while_visible_adds_tab(self):
        self.assertEqual(self.out["path_third"], self.dirs[2])
        self.assertEqual(self.out["tabs_third"], 2)

    def test_disable_restores_quit_on_close_and_removes_autostart(self):
        self.assertTrue(self.out["quit_on_last_closed_after_disable"])
        self.assertFalse(self.out["enabled_after_disable"])
        self.assertFalse(self.out["autostart_after_disable"])
        self.assertTrue(self.out["autostart_after_enable"])
        self.assertTrue(self.out["autostart_removed"])

    def test_autostart_entry_is_valid(self):
        text = self.out["autostart_text"]
        self.assertIn("[Desktop Entry]", text)
        self.assertIn("--resident", text)
        exec_line = next(ln for ln in text.splitlines() if ln.startswith("Exec="))
        self.assertTrue(exec_line.endswith("--resident"))

    def test_no_qml_errors(self):
        errs = [ln for ln in self.stderr.splitlines() if "TypeError" in ln or "ReferenceError" in ln or "Error:" in ln]
        self.assertEqual(errs, [])


class NeverResidentTests(unittest.TestCase):
    """Dosya seçici penceresi (--pick) tercih açık olsa bile kapanınca çıkmalı."""

    def test_picker_never_resident(self):
        with tempfile.TemporaryDirectory() as root:
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_CONFIG_HOME=root, XDG_CACHE_HOME=root,
                       HOME=root)
            code = (
                "import sys,os; sys.path.insert(0,%r)\n"
                "from PySide6.QtCore import QSettings\n"
                "QSettings('Arbor','arbor').setValue('resident/enabled', True)\n"
                "import main as m\n"
                "app, engine = m.build(['arbor','--standalone','--pick','{\"mode\":\"open\"}'])\n"
                "r = app._keep[-1]\n"
                "print('ENABLED', bool(r.property('enabled')), app.quitOnLastWindowClosed(), flush=True)\n"
                "os._exit(0)\n" % ROOT)
            r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, env=env,
                               timeout=60, cwd=ROOT)
            self.assertIn("ENABLED False True", r.stdout, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
