"""Başlatıcı (launcher.sh) testleri: çalışan Arbor'a Python açmadan iletim ve geri dönüş.

    python3 -m unittest discover -s tests -v

Gerçek oturum veri yoluna dokunulmaz: dbus-run-session ile özel bir oturum kurulur. Gerekli araçlar
(dbus-run-session, busctl) yoksa test atlanır.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LAUNCHER = os.path.join(ROOT, "launcher.sh")

NEED = unittest.skipUnless(shutil.which("dbus-run-session") and shutil.which("busctl"), "dbus-run-session/busctl yok")


def make_launcher(tmp, python):
    """launcher.sh'ın kopyası: @MAIN@ yerine, çağrıldığında kaydını bırakan sahte main.py yazılır."""
    main = os.path.join(tmp, "main.py")
    with open(main, "w") as fh:
        fh.write("import sys, json\nprint('PYTHON-STARTED ' + json.dumps(sys.argv[1:]))\n")
    out = os.path.join(tmp, "arbor")
    with open(LAUNCHER) as src, open(out, "w") as dst:
        dst.write(src.read().replace("@MAIN@", main))
    os.chmod(out, 0o755)
    return out


class LauncherSyntaxTests(unittest.TestCase):
    def test_bash_syntax(self):
        subprocess.run(["bash", "-n", LAUNCHER], check=True)

    def test_placeholder_present(self):
        with open(LAUNCHER) as fh:
            self.assertIn("@MAIN@", fh.read())

    def test_install_uses_launcher_and_warmup(self):
        with open(os.path.join(ROOT, "install.sh")) as fh:
            text = fh.read()
        self.assertIn('"$SRC/launcher.sh"', text)
        self.assertIn("--warmup", text)
        subprocess.run(["bash", "-n", os.path.join(ROOT, "install.sh")], check=True)


@NEED
class LauncherForwardTests(unittest.TestCase):
    def run_in_session(self, script, timeout=60):
        """Özel bir D-Bus oturumunda bash betiği çalıştırır; (stdout, stderr) döner."""
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=ROOT)
        env.pop("DBUS_SESSION_BUS_ADDRESS", None)
        r = subprocess.run(["dbus-run-session", "--", "bash", "-c", script], capture_output=True, text=True,
                           timeout=timeout, env=env)
        return r.stdout, r.stderr

    def test_forwards_without_starting_python_and_falls_back_otherwise(self):
        with tempfile.TemporaryDirectory(prefix="arbor-launch-") as tmp:
            launcher = make_launcher(tmp, sys.executable)
            awk = os.path.join(tmp, "dir with space and é")
            os.mkdir(awk)
            log = os.path.join(tmp, "server.log")
            script = f"""
set -u
export ARBOR_PYTHON={sys.executable!r}
{sys.executable!r} {os.path.join(HERE, '_dbus_server.py')!r} > {log!r} 2>&1 &
SRV=$!
for i in $(seq 1 100); do grep -q READY {log!r} 2>/dev/null && break; sleep 0.05; done
echo "--- sunucu hazir"
start=$(date +%s%N)
{launcher!r} {awk!r}
echo "rc=$?"
end=$(date +%s%N)
echo "ms=$(( (end - start) / 1000000 ))"
{launcher!r}
echo "rc-nopath=$?"
sleep 0.4
echo "--- secenekli cagri sunucuya gitmemeli, python baslamali"
{launcher!r} --resident
echo "--- sunucu oldur"
kill $SRV; wait $SRV 2>/dev/null
echo "--- sunucu yok: geri donus"
{launcher!r} {awk!r}
cat {log!r}
"""
            out, err = self.run_in_session(script)
            self.assertIn("--- sunucu hazir", out, err)
            body = out.split("--- sunucu hazir", 1)[1]
            before_option = body.split("--- secenekli", 1)[0]
            self.assertIn("rc=0", before_option)
            self.assertNotIn("PYTHON-STARTED", before_option, "çalışan Arbor varken Python başlatıldı")
            ms = int(next(ln for ln in before_option.splitlines() if ln.startswith("ms=")).split("=")[1])
            self.assertLess(ms, 1500, f"iletim {ms} ms sürdü")
            print(f"\n    çalışan Arbor'a iletim (bash+busctl): {ms} ms", end="")
            reqs = [json.loads(ln[4:]) for ln in out.splitlines() if ln.startswith("REQ ")]
            self.assertGreaterEqual(len(reqs), 2, out + err)
            self.assertEqual(reqs[0][0], "folders")
            self.assertEqual(reqs[0][1], [awk], "boşluklu ve Türkçe karakterli yol bozuldu")
            self.assertEqual(reqs[1][1], [os.path.expanduser("~")], "yol verilmeyince ev klasörü açılmalı")
            # seçenek içeren çağrı Python'a gider
            after = body.split("--- secenekli", 1)[1]
            opt_part = after.split("--- sunucu oldur", 1)[0]
            self.assertIn('PYTHON-STARTED ["--resident"]', opt_part)
            self.assertEqual(len([r for r in reqs if "--resident" in json.dumps(r)]), 0)
            # sunucu yokken Python başlar
            tail = after.split("--- sunucu yok", 1)[1]
            started = [json.loads(ln[len("PYTHON-STARTED "):]) for ln in tail.splitlines() if ln.startswith("PYTHON-STARTED ")]
            self.assertEqual(started, [[awk]], tail)

    def test_relative_path_is_made_absolute(self):
        with tempfile.TemporaryDirectory(prefix="arbor-launch-") as tmp:
            launcher = make_launcher(tmp, sys.executable)
            os.mkdir(os.path.join(tmp, "alt"))
            log = os.path.join(tmp, "server.log")
            script = f"""
export ARBOR_PYTHON={sys.executable!r}
{sys.executable!r} {os.path.join(HERE, '_dbus_server.py')!r} > {log!r} 2>&1 &
SRV=$!
for i in $(seq 1 100); do grep -q READY {log!r} 2>/dev/null && break; sleep 0.05; done
cd {tmp!r} && {launcher!r} alt
sleep 0.4
kill $SRV
cat {log!r}
"""
            out, err = self.run_in_session(script)
            reqs = [json.loads(ln[4:]) for ln in out.splitlines() if ln.startswith("REQ ")]
            self.assertEqual(len(reqs), 1, out + err)
            self.assertEqual(reqs[0][1], [os.path.join(tmp, "alt")])


class WarmupTests(unittest.TestCase):
    def test_warmup_exits_by_itself_and_fills_qml_cache(self):
        with tempfile.TemporaryDirectory(prefix="arbor-warm-") as root:
            env = dict(os.environ, XDG_CACHE_HOME=os.path.join(root, "cache"), XDG_CONFIG_HOME=os.path.join(root, "cfg"),
                       HOME=root, QT_QPA_PLATFORM="xcb")   # --warmup bunu offscreen yapmalı
            env.pop("WAYLAND_DISPLAY", None)
            env.pop("DISPLAY", None)
            t = time.perf_counter()
            r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "main.py"), "--warmup"], capture_output=True,
                               text=True, timeout=90, env=env, cwd=ROOT)
            dt = time.perf_counter() - t
            self.assertEqual(r.returncode, 0, r.stderr)
            cached = []
            for dp, _dn, fn in os.walk(os.path.join(root, "cache")):
                cached += [f for f in fn if f.endswith(".qmlc")]
            self.assertGreater(len(cached), 20, f"QML önbelleği dolmadı ({len(cached)} dosya)")
            print(f"\n    --warmup: {dt:.1f} sn, {len(cached)} derlenmiş QML", end="")


if __name__ == "__main__":
    unittest.main()
