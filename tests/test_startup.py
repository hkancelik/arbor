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


class PerfBudgetTests(unittest.TestCase):
    """tools/benchmark_perf.py (Plan 10.3): 5000 dosyalık klasörde model, açılış ve kaydırma ölçümü.

    Aracın kendi bütçeleri (50 ms / 1200 ms / 55 kare/sn) hedef donanım içindir ve `--check` ile denetlenir;
    burada yavaş ve paylaşımlı CI makinesinde de geçecek gevşek üst sınırlar sınanır: asıl amaç ölçümün
    çalıştığını ve büyük klasörün açılışı ya da kaydırmayı çökertmediğini görmek."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import benchmark_perf
        cls.bench = benchmark_perf

    def test_budgets_are_the_documented_ones(self):
        b = self.bench.BUDGETS
        self.assertEqual({k: v[:2] for k, v in b.items()},
                         {"model_ms": (50, "max"), "open_ms": (1200, "max"), "scroll_fps": (55, "min")})

    def test_evaluate(self):
        rows = {r["key"]: r for r in self.bench.evaluate({"model_ms": 50, "open_ms": 1201, "scroll_fps": 54.9})}
        self.assertIs(rows["model_ms"]["ok"], True)             # sınırın kendisi geçer
        self.assertIs(rows["open_ms"]["ok"], False)
        self.assertIs(rows["scroll_fps"]["ok"], False)          # kare hızında yön ters: altı aşımdır
        rows = {r["key"]: r for r in self.bench.evaluate({"scroll_fps": 60})}
        self.assertIs(rows["scroll_fps"]["ok"], True)
        self.assertIsNone(rows["model_ms"]["ok"])               # ölçülemeyen ne geçti ne aşıldı sayılır

    def test_frame_stats(self):
        st = self.bench.frame_stats([i / 60 for i in range(121)])       # 2 sn boyunca 60 kare/sn
        self.assertEqual(st["frames"], 121)
        self.assertAlmostEqual(st["fps"], 60, places=3)
        self.assertAlmostEqual(st["median_ms"], 1000 / 60, places=3)
        self.assertAlmostEqual(st["worst_ms"], 1000 / 60, places=3)
        slow = self.bench.frame_stats([0, 0.016, 0.032, 0.232, 0.248])  # bir takılma
        self.assertAlmostEqual(slow["worst_ms"], 200, places=3)
        self.assertLess(slow["fps"], 20)
        self.assertIsNone(self.bench.frame_stats([0.0, 0.1])["fps"])    # iki kare ölçüm değildir
        self.assertIsNone(self.bench.frame_stats([])["fps"])

    def test_make_folder(self):
        with tempfile.TemporaryDirectory(prefix="arbor-bench-") as root:
            d = self.bench.make_folder(os.path.join(root, "k"), 100)
            names = os.listdir(d)
            self.assertEqual(len(names), 100)
            self.assertEqual(sum(os.path.isdir(os.path.join(d, n)) for n in names), 5)

    def test_check_exit_code_follows_budgets(self):
        real = self.bench.run
        self.addCleanup(setattr, self.bench, "run", real)
        import contextlib
        import io
        for results, code in (({"model_ms": 10, "open_ms": 500, "scroll_fps": 60}, 0),
                              ({"model_ms": 10, "open_ms": 5000, "scroll_fps": 60}, 1),
                              ({"model_ms": 10, "open_ms": 500, "scroll_fps": None}, 0)):
            self.bench.run = lambda *a, _r=results, **k: dict(_r, files=1, platform="offscreen")
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(self.bench.main(["--check"]), code, results)
                self.assertEqual(self.bench.main([]), 0)        # --check yoksa yalnızca rapor
            self.assertIn("bütçe", buf.getvalue())

    def test_5000_files_open_and_scroll(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "benchmark_perf.py"), "--files", "5000",
                            "--seconds", "0.8", "--opens", "1", "--json"],
                           capture_output=True, text=True, timeout=240, cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        import json
        data = json.loads(r.stdout)
        res = data["results"]
        self.assertEqual(res["rows"], 5000)
        self.assertEqual([b["key"] for b in data["budgets"]], ["model_ms", "open_ms", "scroll_fps"])
        # gevşek üst sınırlar (test_model ve test_build_time_budget ile aynı): Plan 5–10 sonrası da aşılmamalı
        self.assertLess(res["model_ms"], 3000, "5000 dosya, model")
        self.assertIsNotNone(res["open_ms"], "pencere hiç kare çizmedi")
        self.assertLess(res["open_ms"], 3000, "5000 dosyalık klasörde açılış")
        self.assertLess(res["ready_ms"], 6000, "5000 dosyalık klasörde içerik")
        self.assertGreater(res["scroll"]["frames"], 5, "kaydırırken kare çizilmedi")
        self.assertGreater(res["scroll_fps"], 10)
        print(f"\n    5000 dosya: model {res['model_ms']:.0f} ms, ilk kare {res['open_ms']:.0f} ms, içerik "
              f"{res['ready_ms']:.0f} ms, kaydırma {res['scroll_fps']:.0f} kare/sn", end="")


if __name__ == "__main__":
    unittest.main()
