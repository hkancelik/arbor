"""Açılış testleri: temiz başlangıç/kapanış ve açılışta beklemeye yol açan çağrıların kalkmış olması.

    python3 -m unittest discover -s tests -v
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def env_for(root):
    return dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_CONFIG_HOME=os.path.join(root, "cfg"),
                XDG_CACHE_HOME=os.path.join(root, "cache"), XDG_DATA_HOME=os.path.join(root, "data"), HOME=root)


class StartupTests(unittest.TestCase):
    def test_no_qml_errors_at_start_or_exit(self):
        """Pencere açılıp kapanırken QML hatası olmamalı. Kapanıştaki "null" hataları her çalıştırmada
        çıkmadığı için birkaç kez denenir."""
        with tempfile.TemporaryDirectory(prefix="arbor-start-") as root:
            os.mkdir(os.path.join(root, "klasor"))
            env = dict(env_for(root), ARBOR_SCREENSHOT=os.path.join(root, "x.png"), ARBOR_SCREENSHOT_DELAY="500")
            for i in range(6):
                r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "main.py"), "--standalone",
                                    os.path.join(root, "klasor")], capture_output=True, text=True, timeout=60,
                                   env=env, cwd=ROOT)
                self.assertEqual(r.returncode, 0, r.stderr)
                bad = [ln for ln in r.stderr.splitlines() if "Error" in ln or "null" in ln]
                self.assertEqual(bad, [], f"{i + 1}. çalıştırma")

    def test_no_subprocess_during_build(self):
        """Açılışta rclone/git gibi dış program ana iş parçacığında beklenmemeli (arka plana alındı)."""
        with tempfile.TemporaryDirectory(prefix="arbor-start-") as root:
            code = (
                "import sys, subprocess, os, json\n"
                "sys.path.insert(0, %r)\n"
                "import threading\n"
                "calls = []\n"
                "MAIN = threading.get_ident()\n"
                "for name in ('run', 'check_output', 'check_call', 'call'):\n"
                "    orig = getattr(subprocess, name)\n"
                "    def wrap(*a, _o=orig, _n=name, **k):\n"
                "        calls.append([threading.get_ident() == MAIN, str(a[0] if a else k.get('args'))])\n"
                "        return _o(*a, **k)\n"
                "    setattr(subprocess, name, wrap)\n"
                "orig_popen = subprocess.Popen.__init__\n"
                "def popen(self, args, *a, **k):\n"
                "    calls.append([threading.get_ident() == MAIN, str(args)]); return orig_popen(self, args, *a, **k)\n"
                "subprocess.Popen.__init__ = popen\n"
                "import main as m\n"
                "app, engine = m.build(['arbor', '--standalone', %r])\n"
                "print('CALLS ' + json.dumps(calls), flush=True)\n"
                "os._exit(0)\n" % (ROOT, root))
            r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60,
                               env=env_for(root), cwd=ROOT)
            line = next((ln for ln in r.stdout.splitlines() if ln.startswith("CALLS ")), None)
            self.assertIsNotNone(line, r.stdout + r.stderr)
            import json
            calls = json.loads(line[6:])
            on_main = [c[1] for c in calls if c[0]]
            self.assertEqual([c for c in on_main if "rclone" in c], [], "rclone ana iş parçacığında çalıştı")
            self.assertEqual([c for c in on_main if c.startswith("['git'")], [], "git ana iş parçacığında çalıştı")
            print(f"\n    açılışta ana iş parçacığında dış program: {len(on_main)}", end="")

    def test_build_time_budget(self):
        """Gevşek üst sınır: ölçülen ~0,5 sn; yavaş CI makinesi için 3 sn."""
        with tempfile.TemporaryDirectory(prefix="arbor-start-") as root:
            code = ("import sys, time, os\nt = time.perf_counter()\nsys.path.insert(0, %r)\nimport main as m\n"
                    "app, engine = m.build(['arbor', '--standalone', %r])\n"
                    "print('BUILD %%.0f' %% ((time.perf_counter() - t) * 1000), flush=True)\nos._exit(0)\n" % (ROOT, root))
            env = env_for(root)
            subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=90, env=env)  # önbellek
            best = None
            for _ in range(3):
                r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60, env=env)
                ms = float(next(ln for ln in r.stdout.splitlines() if ln.startswith("BUILD ")).split()[1])
                best = ms if best is None else min(best, ms)
            self.assertLess(best, 3000, f"açılış {best:.0f} ms")
            print(f"\n    açılış (import + QML, ekransız, en iyi 3): {best:.0f} ms", end="")


if __name__ == "__main__":
    unittest.main()
