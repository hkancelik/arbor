"""Arşivi açmadan listeleme testleri (backend/archivelist.py).

    python3 -m unittest tests.test_archivelist -v
"""
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

# QGuiApplication: sonraki modüller (terminal, palet) GUI uygulaması bekler
app = QGuiApplication.instance() or QGuiApplication(sys.argv)

from backend import archivelist, sandbox  # noqa: E402

HAVE_BSDTAR = shutil.which("bsdtar") is not None
HAVE_SANDBOX = sandbox.available() and HAVE_BSDTAR


def put(path, data):
    with open(path, "wb" if isinstance(data, bytes) else "w") as f:
        f.write(data)


def legacy_zip(path, names):
    """UTF-8 bayrağı olmayan, adları cp857 baytlarıyla yazılmış (eski Windows) bir zip üretir."""
    fakes = []
    with zipfile.ZipFile(path, "w") as z:
        for i, n in enumerate(names):
            raw = n.encode("cp857")
            fake = (b"%d" % i).ljust(len(raw) - 4, b"Q") + b".txt" if len(raw) > 6 else raw
            fakes.append((fake, raw))
            z.writestr(fake.decode("ascii"), b"merhaba " * 10)
    with open(path, "rb") as f:
        data = f.read()
    for fake, raw in fakes:
        data = data.replace(fake, raw)
    put(path, data)


class ParseTests(unittest.TestCase):
    SAMPLE = (
        "drwxr-xr-x  0 1000   1000        0 Nov  6 17:14 ./\n"
        "-rw-r--r--  0 1000   1000     5000 Nov  6 17:14 ./z.bin\n"
        "drwxr-xr-x  0 1000   1000        0 Nov  6 17:14 ./a b/\n"
        "lrwxrwxrwx  0 1000   1000        0 Nov  6 17:14 ./a b/c/l -> x y.txt\n"
        "-rw-r--r--  0 1000   1000        3 Jan  2  2019 ./a b/c/x y.txt\n"
        "dr-xr-xr-x  3 1000   1000     2048 Nov  6 17:14 .\n"
        "bozuk satır\n"
    )

    def test_bsdtar_lines(self):
        es = archivelist.parse_bsdtar(self.SAMPLE)
        self.assertEqual([(e["path"], e["isDir"], e["size"]) for e in es], [
            ("z.bin", False, 5000), ("a b", True, 0), ("a b/c/l", False, 0), ("a b/c/x y.txt", False, 3)])

    def test_tree_has_implied_dirs_dirs_first(self):
        es = archivelist.parse_bsdtar(self.SAMPLE)
        r = archivelist.summarize(es, packed=1000, limit=100)
        self.assertEqual([(x["name"], x["depth"], x["isDir"]) for x in r["rows"]], [
            ("a b", 0, True), ("c", 1, True), ("l", 2, False), ("x y.txt", 2, False), ("z.bin", 0, False)])
        self.assertEqual((r["files"], r["dirs"], r["size"], r["more"]), (3, 2, 5003, 0))
        self.assertEqual(r["ratio"], 20)   # 1000 / 5003

    def test_limit_reports_rest(self):
        es = [{"path": "d/f%04d" % i, "isDir": False, "size": 1} for i in range(1000)]
        r = archivelist.summarize(es, packed=10, limit=50)
        self.assertEqual(len(r["rows"]), 50)
        self.assertEqual(r["more"], 1001 - 50)
        self.assertEqual(r["files"], 1000)

    def test_encrypted_message_detected(self):
        for err in ("bsdtar: Encrypted file is unsupported", "bsdtar: Passphrase required for this entry",
                    "7z: Wrong password"):
            self.assertEqual(archivelist.error_code(err), "encrypted", err)
        self.assertEqual(archivelist.error_code("bsdtar: Unrecognized archive format"), "unsupported")


class ZipTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-alist-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_turkish_legacy_names(self):
        p = os.path.join(self.tmp, "eski.zip")
        legacy_zip(p, ["Çalışma Öğrenci.txt", "şğüİ.txt"])
        r = archivelist.list_archive(p)
        self.assertTrue(r["ok"], r)
        self.assertEqual(sorted(x["name"] for x in r["rows"]), ["Çalışma Öğrenci.txt", "şğüİ.txt"])

    def test_zip_summary_and_ratio(self):
        p = os.path.join(self.tmp, "a.zip")
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("klasör/iç/dosya.txt", b"a" * 100000)
            z.writestr("kök.txt", b"b" * 10)
        r = archivelist.list_archive(p)
        self.assertEqual((r["files"], r["dirs"], r["size"]), (2, 2, 100010))
        self.assertGreater(r["ratio"], 0)
        self.assertLess(r["ratio"], 5)
        self.assertFalse(r["encrypted"])

    def test_many_entries_capped(self):
        p = os.path.join(self.tmp, "cok.zip")
        with zipfile.ZipFile(p, "w") as z:
            for i in range(3000):
                z.writestr("f%05d" % i, b"")
        r = archivelist.list_archive(p, limit=100)
        self.assertEqual(len(r["rows"]), 100)
        self.assertEqual(r["more"], 2900)

    @unittest.skipUnless(HAVE_BSDTAR, "bsdtar yok")
    def test_encrypted_zip_flagged(self):
        src = os.path.join(self.tmp, "src")
        os.makedirs(src)
        put(os.path.join(src, "gizli.txt"), "x")
        p = os.path.join(self.tmp, "sifreli.zip")
        subprocess.run(["bsdtar", "--format", "zip", "--options", "zip:encryption=zipcrypt", "--passphrase", "pw",
                        "-C", src, "-cf", p, "gizli.txt"], check=True)
        r = archivelist.list_archive(p)
        self.assertTrue(r["ok"])
        self.assertTrue(r["encrypted"])

    def test_not_regular_file(self):
        p = os.path.join(self.tmp, "boru.zip")
        os.mkfifo(p)
        t = time.monotonic()
        r = archivelist.list_archive(p)
        self.assertLess(time.monotonic() - t, 2)
        self.assertFalse(r["ok"])

    def test_garbage(self):
        p = os.path.join(self.tmp, "bozuk.zip")
        put(p, b"PK\x03\x04 bu bir arsiv degil")
        r = archivelist.list_archive(p)
        self.assertFalse(r["ok"])
        self.assertTrue(r["error"])


@unittest.skipUnless(HAVE_SANDBOX, "bwrap ya da bsdtar yok")
class SandboxedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-alist-")
        self.src = os.path.join(self.tmp, "src")
        os.makedirs(os.path.join(self.src, "üst klasör", "alt"))
        put(os.path.join(self.src, "üst klasör", "alt", "not.txt"), "merhaba")
        put(os.path.join(self.src, "büyük.bin"), b"\0" * 50000)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def check(self, p):
        r = archivelist.list_archive(p)
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["files"], r["dirs"], r["size"]), (2, 2, 50007))
        self.assertIn("not.txt", [x["name"] for x in r["rows"]])
        return r

    def test_tar_gz(self):
        p = os.path.join(self.tmp, "a.tar.gz")
        with tarfile.open(p, "w:gz") as t:
            t.add(self.src, ".")
        r = self.check(p)
        self.assertLess(r["ratio"], 10)

    def test_tar_zst_and_7z(self):
        for name, fmt in (("a.tar.zst", ["-caf"]), ("a.7z", ["--format", "7zip", "-cf"])):
            p = os.path.join(self.tmp, name)
            subprocess.run(["bsdtar", "-C", self.src] + fmt + [p, "."], check=True)
            self.check(p)

    def test_unsupported(self):
        p = os.path.join(self.tmp, "x.rar")
        put(p, os.urandom(4096))
        r = archivelist.list_archive(p)
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"], "unsupported")


class CappedRunTests(unittest.TestCase):
    def test_output_cap(self):
        out, err, rc, partial = archivelist.run_capped(["yes"], timeout=5, cap=100000)
        self.assertTrue(partial)
        self.assertLessEqual(len(out), 100000 + 65536)

    def test_timeout(self):
        t = time.monotonic()
        out, err, rc, partial = archivelist.run_capped(["sleep", "5"], timeout=0.5, cap=1000)
        self.assertTrue(partial)
        self.assertLess(time.monotonic() - t, 2)

    def test_cancel(self):
        import threading
        ev = threading.Event()
        threading.Timer(0.3, ev.set).start()
        t = time.monotonic()
        archivelist.run_capped(["sleep", "5"], timeout=10, cap=1000, cancel=ev)
        self.assertLess(time.monotonic() - t, 2)


class ListerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-alist-")
        self.zip = os.path.join(self.tmp, "a.zip")
        with zipfile.ZipFile(self.zip, "w") as z:
            z.writestr("x.txt", b"x")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def wait(self, got, n):
        loop = QEventLoop()
        timer = QTimer()
        timer.timeout.connect(lambda: loop.quit() if len(got) >= n else None)
        timer.start(20)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()

    def test_ready_in_background(self):
        lister = archivelist.ArchiveLister()
        got = []
        lister.ready.connect(lambda tok, r: got.append((tok, r)))
        lister.request("t1", self.zip)
        self.assertEqual(got, [])          # sonuç çağrının içinde değil, arka plandan gelir
        self.wait(got, 1)
        self.assertEqual(got[0][0], "t1")
        self.assertEqual(got[0][1]["files"], 1)

    def test_cancelled_request_never_reports(self):
        lister = archivelist.ArchiveLister()
        got = []
        lister.ready.connect(lambda tok, r: got.append(tok))
        lister.request("eski", self.zip)
        lister.cancel("eski")
        lister.request("yeni", self.zip)
        self.wait(got, 1)
        QCoreApplication.processEvents()
        self.assertEqual(got, ["yeni"])


class QmlTests(unittest.TestCase):
    """ArchiveListing.qml ayrı süreçte, ekransız yüklenir (QGuiApplication gerekir)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-alist-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def probe(self, *paths):
        import json
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tests", "_archive_qml_probe.py"), *paths],
                           capture_output=True, text=True, timeout=30, cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])

    def make_zip(self, name, members):
        p = os.path.join(self.tmp, name)
        with zipfile.ZipFile(p, "w") as z:
            for m in members:
                z.writestr(m, b"x" * 1000)
        return p

    def test_lists_and_summarizes(self):
        p = self.make_zip("a.zip", ["k/bir.txt", "iki.txt"])
        out = self.probe(p)
        self.assertEqual(out["warnings"], [])
        self.assertEqual(out["rows"], ["k", "bir.txt", "iki.txt"])
        self.assertIn("2 dosya", out["summary"])
        self.assertIn("1 klasör", out["summary"])

    def test_path_change_shows_only_latest(self):
        a = self.make_zip("eski.zip", ["eski.txt"])
        b = self.make_zip("yeni.zip", ["yeni.txt"])
        out = self.probe(a, b)
        self.assertEqual(out["rows"], ["yeni.txt"])

    def test_error_text(self):
        p = os.path.join(self.tmp, "bozuk.7z")
        put(p, os.urandom(2048))
        out = self.probe(p)
        self.assertFalse(out["ok"])
        self.assertTrue(out["summary"])


if __name__ == "__main__":
    unittest.main()
