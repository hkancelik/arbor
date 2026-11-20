"""Dönüştür özelliğinin testleri.

    python3 -m unittest discover -s tests -v

İki bölüm: her dönüşüm türünün gerçekten çalıştığını gösteren duman testleri ve sızma testlerinde bulunan her
açık için birer gerileme testi (bir değişiklik eski bir açığı sessizce geri açmasın). Gerekli araç kurulu
değilse ilgili test atlanır. Örnek dosyalar geçici bir klasörde, Arbor'un kendisiyle değil doğrudan
araçlarla üretilir.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from backend import convert, convert_formats as F  # noqa: E402
from backend.sandbox import available  # noqa: E402


def need(*tools):
    missing = [t for t in tools if not shutil.which(t)]
    return unittest.skipIf(missing or not available(), f"gerekli araç yok: {', '.join(missing) or 'bwrap'}")


def run(*cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def conv(path, fmt, opts=None, dest=None, stop=lambda: False):
    return convert.convert(path, fmt, stop, lambda f: None, opts, dest)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="arbor-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self._plan = F.plan
        self.addCleanup(setattr, F, "plan", self._plan)

    def p(self, *names):
        return os.path.join(self.dir, *names)

    def text(self, name="not.txt", body="Başlık\n\nMerhaba dünya ığüşöç İ\n"):
        with open(self.p(name), "w") as f:
            f.write(body)
        return self.p(name)

    def office(self, src, fmt):
        run("soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{self.dir}/lo",
            "--convert-to", fmt, "--outdir", self.dir, src)
        return os.path.splitext(src)[0] + "." + fmt

    def media(self, name, *args):
        run("ffmpeg", "-loglevel", "error", "-y", *args, self.p(name))
        return self.p(name)

    def evil(self, payload, expect="cikti.pdf", mode=None):
        """Ele geçirilmiş bir dönüştürücüyü taklit eder: bwrap içinde araç yerine bu kabuk komutu çalışır."""
        F.plan = lambda *a, **k: (["/bin/sh", "-c", payload], expect, mode)


# ---------------------------------------------------------------- duman testleri
@need("soffice")
class Office(Base):
    def test_docx_to_pdf_keeps_turkish(self):
        docx = self.office(self.text(), "docx")
        out = conv(docx, "pdf")
        self.assertTrue(out.endswith("not (2).pdf") or out.endswith("not.pdf"))
        if shutil.which("pdftotext"):
            txt = subprocess.run(["pdftotext", out, "-"], capture_output=True, text=True).stdout
            self.assertIn("ığüşöç", txt)

    def test_csv_to_xlsx_and_back(self):
        csv = self.text("tablo.csv", "ad,yas\nAli,30\nAyşe,25\n")
        xlsx = conv(csv, "xlsx")
        back = conv(xlsx, "csv")
        with open(back) as f:
            self.assertIn("Ayşe", f.read())

    def test_markdown_as_text(self):
        out = conv(self.text("oku.md", "# Başlık\n\nmetin\n"), "odt")
        self.assertTrue(os.path.getsize(out) > 0)


@need("soffice", "pdftoppm", "pdfinfo", "pdftotext")
class Pdf(Base):
    def setUp(self):
        super().setUp()
        self.pdf = self.office(self.text("uzun.txt", "\n".join(f"satır {i}" for i in range(400))), "pdf")
        self.pages = int(subprocess.run(["pdfinfo", self.pdf], capture_output=True, text=True)
                         .stdout.split("Pages:")[1].split()[0])

    def test_all_pages_to_folder_in_order(self):
        progress = []
        out = convert.convert(self.pdf, "png", lambda: False, progress.append)
        self.assertTrue(os.path.isdir(out))
        names = sorted(os.listdir(out))
        self.assertEqual(len(names), self.pages)
        self.assertEqual(names[0], "uzun-1.png" if self.pages < 10 else "uzun-01.png")

    def test_page_range_and_size(self):
        out = conv(self.pdf, "jpg", {"first": 2, "last": 2, "size": 800, "quality": "low"})
        self.assertTrue(out.endswith(".jpg") and os.path.isfile(out))
        run("ffprobe", "-v", "error", out)

    def test_first_page_past_end(self):
        with self.assertRaises(convert.ConvertError):
            conv(self.pdf, "png", {"first": self.pages + 5, "last": self.pages + 6})

    def test_text(self):
        with open(conv(self.pdf, "txt")) as f:
            self.assertIn("satır 399", f.read())

    @need("gs")
    def test_shrink_or_refuse(self):
        # küçük bir PDF ya küçülür ya da "zaten küçük" denir; ikisinde de var olan dosya bozulmaz
        before = os.path.getsize(self.pdf)
        try:
            out = conv(self.pdf, "pdf-small", {"quality": "low"})
            self.assertTrue(out.endswith("(küçük).pdf"))
            self.assertLess(os.path.getsize(out), before)
        except convert.ConvertError as ex:
            self.assertIn("zaten küçük", str(ex))
        self.assertEqual(os.path.getsize(self.pdf), before)

    @need("pdfunite")
    def test_merge_pdfs(self):
        second = shutil.copy(self.pdf, self.p("b.pdf"))
        out = convert.merge([second, self.pdf], lambda: False, lambda f: None)
        n = int(subprocess.run(["pdfinfo", out], capture_output=True, text=True).stdout.split("Pages:")[1].split()[0])
        self.assertEqual(n, 2 * self.pages)


@need("ffmpeg", "ffprobe", "magick")
class Images(Base):
    def setUp(self):
        super().setUp()
        self.png = self.media("foto.png", "-f", "lavfi", "-i", "testsrc=size=800x600", "-frames:v", "1")

    def size_of(self, path):
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", path],
                           capture_output=True, text=True)
        return tuple(int(x) for x in r.stdout.strip().split(","))

    def test_png_to_jpg_resized(self):
        out = conv(self.png, "jpg", {"size": 1280})       # büyütmez
        self.assertEqual(self.size_of(out), (800, 600))
        out = conv(self.png, "webp", {"size": 800, "quality": "high"})
        self.assertEqual(self.size_of(out), (800, 600))

    def test_every_offered_target_works(self):
        for t in F.targets(self.png):
            with self.subTest(fmt=t):
                self.assertTrue(os.path.getsize(conv(self.png, t)) > 0)

    def test_gif_and_avif_via_ffmpeg(self):
        gif = self.media("a.gif", "-f", "lavfi", "-i", "testsrc=size=320x240:duration=1")
        self.assertIn("mp4", F.targets(gif))
        self.assertTrue(conv(gif, "png").endswith("a.png"))
        self.assertTrue(conv(gif, "mp4").endswith("a.mp4"))
        if "avif" in F.targets(self.png):
            avif = conv(self.png, "avif")
            self.assertTrue(conv(avif, "jpg").endswith(".jpg"))

    def test_merge_images_in_name_order(self):
        a = shutil.copy(self.png, self.p("sayfa 10.png"))
        b = shutil.copy(self.png, self.p("sayfa 2.png"))
        self.assertEqual(F.merge_kind([a, b]), "image")
        out = convert.merge([a, b], lambda: False, lambda f: None)
        self.assertTrue(out.endswith(".pdf"))


@need("ffmpeg", "ffprobe")
class Media(Base):
    def setUp(self):
        super().setUp()
        self.mp4 = self.media("video.mp4", "-f", "lavfi", "-i", "testsrc=duration=3:size=1280x720:rate=25",
                              "-f", "lavfi", "-i", "sine=duration=3", "-c:v", "libx264", "-c:a", "aac", "-shortest")

    def test_progress_is_reported(self):
        seen = []
        convert.convert(self.mp4, "webm", lambda: False, seen.append, {"size": 800})
        self.assertTrue(any(isinstance(x, float) and x > 0 for x in seen))

    def test_small_mp4_is_720p(self):
        out = conv(self.mp4, "mp4-small")
        self.assertTrue(out.endswith("video (küçük).mp4"))
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width",
                            "-of", "csv=p=0", out], capture_output=True, text=True)
        self.assertLessEqual(int(r.stdout.strip()), 1280)

    def test_audio(self):
        wav = self.media("ses.wav", "-f", "lavfi", "-i", "sine=duration=2")
        for t in ("mp3", "opus", "flac"):
            with self.subTest(fmt=t):
                self.assertTrue(conv(wav, t, {"quality": "low"}).endswith("." + t))

    def test_cancel_kills_everything(self):
        long = self.media("uzun.mp4", "-f", "lavfi", "-i", "testsrc2=duration=120:size=1920x1080:rate=30",
                          "-c:v", "libx264", "-preset", "ultrafast")
        t0 = time.monotonic()
        with self.assertRaises(convert.Stopped):
            conv(long, "webm", stop=lambda: time.monotonic() - t0 > 1.5)
        time.sleep(0.5)
        left = subprocess.run(["pgrep", "-f", "/in/girdi-1.mp4"], capture_output=True, text=True).stdout.split()
        self.assertEqual([p for p in left if int(p) != os.getpid()], [])
        self.assertFalse(any(n.startswith("uzun.") and n != "uzun.mp4" for n in os.listdir(self.dir)))


class MemoryLimit(unittest.TestCase):
    """Çok yazı tipli sistemlerde LibreOffice yazı tiplerini eşlerken sabit 3 GB sınıra takılıp docx'i
    açamıyordu ("source file could not be loaded"); belge sınırı yazı tipi boyutu kadar pay içermeli."""

    def test_doc_limit_grows_with_fonts_and_is_capped(self):
        from unittest import mock
        with mock.patch.object(convert, "_font_bytes", return_value=1 << 30):
            self.assertEqual(convert._mem_limit(False), (3 << 30) + 4 * (1 << 30))
        with mock.patch.object(convert, "_font_bytes", return_value=0):
            self.assertEqual(convert._mem_limit(False), 3 << 30)
        with mock.patch.object(convert, "_font_bytes", return_value=100 << 30):
            self.assertEqual(convert._mem_limit(False), (3 << 30) + convert._FONT_ALLOWANCE_CAP)

    def test_media_limit_unchanged(self):
        from unittest import mock
        with mock.patch.object(convert, "_font_bytes", side_effect=AssertionError("medyada taranmamalı")):
            self.assertEqual(convert._mem_limit(True), 4 << 30)


# ---------------------------------------------------------------- gerileme: sızma testi bulguları
@need("soffice")
class Security(Base):
    def test_symlink_to_secret_outside_folder_refused(self):
        os.makedirs(self.p("gizli"))
        with open(self.p("gizli", "id_ed25519"), "w") as f:
            f.write("CANARY-PRIVATE-KEY")
        os.makedirs(self.p("indirilen"))
        for name, target in (("rapor.txt", "../gizli/id_ed25519"), ("mutlak.txt", self.p("gizli", "id_ed25519")),
                             ("sistem.txt", "/etc/hostname")):
            link = self.p("indirilen", name)
            os.symlink(target, link)
            with self.subTest(link=name):
                self.assertEqual(convert.targets_for([link]), [])
                with self.assertRaisesRegex(convert.ConvertError, "başka bir klasördeki"):
                    conv(link, "pdf")
        self.assertEqual(sorted(os.listdir(self.p("indirilen"))), ["mutlak.txt", "rapor.txt", "sistem.txt"])

    def test_symlink_in_same_folder_allowed(self):
        self.text("asil.txt")
        os.symlink("asil.txt", self.p("kisayol.txt"))
        self.assertTrue(conv(self.p("kisayol.txt"), "pdf").endswith("kisayol.pdf"))

    def test_fifo_input_refused_without_hanging(self):
        os.mkfifo(self.p("boru.txt"))
        with self.assertRaisesRegex(convert.ConvertError, "sıradan"):
            conv(self.p("boru.txt"), "pdf")

    def test_unknown_format_refused(self):
        src = self.text()
        for fmt in ("../x", "pdf;rm", "PDF", "exe", "desktop", "pdf-small"):
            with self.subTest(fmt=fmt), self.assertRaises(convert.ConvertError):
                conv(src, fmt)

    def test_options_are_whitelisted(self):
        o = F.clean_options({"size": "999; rm -rf ~", "quality": "$(id)", "first": "-5", "last": 10 ** 9})
        self.assertEqual((o["size"], o["quality"], o["first"]), (0, "medium", 1))
        self.assertEqual(o["last"] - o["first"] + 1, F.MAX_PAGES)

    def test_dest_into_hidden_config_folder_refused(self):
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if not runtime or not os.path.isdir(runtime):
            self.skipTest("XDG_RUNTIME_DIR yok")
        hidden = tempfile.mkdtemp(prefix="arbor-test-", dir=runtime)   # is_sensitive: oturum klasörü
        self.addCleanup(shutil.rmtree, hidden, True)
        with self.assertRaisesRegex(convert.ConvertError, "Gizli ya da ayar"):
            conv(self.text(), "pdf", dest=hidden)
        self.assertEqual(os.listdir(hidden), [])

    def test_other_dest_folder(self):
        os.makedirs(self.p("hedef"))
        out = conv(self.text(), "pdf", dest=self.p("hedef"))
        self.assertEqual(os.path.dirname(out), os.path.realpath(self.p("hedef")))


@unittest.skipUnless(available(), "bwrap yok")
class CompromisedConverter(Base):
    """Sandbox içindeki araç tamamen ele geçirilmiş olsa bile Arbor'un aldığı şey sınırlı kalmalı."""

    def setUp(self):
        super().setUp()
        self.src = self.text()

    def test_symlink_fifo_dir_at_output_name_rejected(self):
        for payload in ("ln -s /etc/passwd /out/cikti.pdf", "mkfifo /out/cikti.pdf", "mkdir /out/cikti.pdf"):
            self.evil(payload)
            with self.subTest(payload=payload), self.assertRaisesRegex(convert.ConvertError, "geçerli bir çıktı"):
                conv(self.src, "pdf")

    def test_sparse_and_nested_output_limited(self):
        import collections
        du = collections.namedtuple("du", "total used free")
        real = convert.shutil.disk_usage
        convert.shutil.disk_usage = lambda p: du(1 << 40, 0, 100 << 20)        # 100 MB boş gibi
        self.addCleanup(setattr, convert.shutil, "disk_usage", real)
        for payload in ("truncate -s 300M /out/cikti.pdf; sleep 2",
                        "mkdir /out/d; head -c 200000000 /dev/zero > /out/d/b; sleep 2; echo x > /out/cikti.pdf"):
            self.evil(payload)
            with self.subTest(payload=payload), self.assertRaisesRegex(convert.ConvertError, "büyük"):
                conv(self.src, "pdf")
        self.assertEqual(os.listdir(self.dir), ["not.txt"])

    def test_locked_work_dirs_are_removed(self):
        root = convert._work_root()
        before = set(os.listdir(root))
        self.evil("mkdir /out/d; echo x > /out/d/b; chmod 000 /out/d; echo x > /out/cikti.pdf; chmod 000 /out")
        try:
            conv(self.src, "pdf")
        except convert.ConvertError:
            pass
        self.assertEqual(set(os.listdir(root)) - before, set())

    def test_output_flood_stopped(self):
        self.evil("yes AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA >&2")
        with self.assertRaisesRegex(convert.ConvertError, "anlamsız"):
            conv(self.src, "pdf")

    def test_folder_swapped_during_run(self):
        os.makedirs(self.p("ortak"))
        os.makedirs(self.p("baska"))
        src = self.text(os.path.join("ortak", "x.txt"))
        self.evil("sleep 2; echo saldirgan > /out/cikti.pdf")
        result = {}
        t = threading.Thread(target=lambda: result.setdefault("out", conv(src, "pdf")))
        t.start()
        time.sleep(1)
        os.rename(self.p("ortak"), self.p("ortak.eski"))
        os.symlink(self.p("baska"), self.p("ortak"))
        t.join()
        self.assertEqual(os.listdir(self.p("baska")), [])
        self.assertIn("x.pdf", os.listdir(self.p("ortak.eski")))

    def test_long_name(self):
        src = self.text("ş" * 125 + ".txt")
        open(self.p("ş" * 125 + ".pdf"), "w").close()
        self.evil("echo x > /out/cikti.pdf")
        out = conv(src, "pdf")
        self.assertLessEqual(len(os.path.basename(out).encode()), 255)


@need("ffmpeg", "ffprobe")
class MediaBombs(Base):
    def test_8k_plus_video_refused_fast(self):
        bomb = self.media("bomba.mkv", "-f", "lavfi", "-i", "color=c=red:size=8192x8192:duration=1",
                          "-c:v", "libx264", "-preset", "ultrafast")
        t0 = time.monotonic()
        with self.assertRaisesRegex(convert.ConvertError, "8K"):
            conv(bomb, "webm")
        self.assertLess(time.monotonic() - t0, 10)

    def test_not_really_a_video(self):
        src = os.path.join(self.dir, "sahte.mp4")
        with open(src, "w") as f:
            f.write("ffconcat version 1.0\nfile '/etc/hostname'\n")
        with self.assertRaises(convert.ConvertError):
            conv(src, "mp3")


class Undo(unittest.TestCase):
    def test_undo_skips_replaced_file(self):
        from PySide6.QtGui import QGuiApplication
        from backend.ops import FileOps
        app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841
        d = tempfile.mkdtemp(prefix="arbor-test-")
        self.addCleanup(shutil.rmtree, d, True)
        made = os.path.join(d, "x.pdf")
        open(made, "w").close()
        ops = FileOps()
        ops.push_created([made], "dönüştürmeyi")
        os.remove(made)
        with open(made, "w") as f:          # sonradan yerine konmuş başka bir dosya
            f.write("baska")
        ops.undo()
        self.assertTrue(os.path.exists(made))


if __name__ == "__main__":
    unittest.main()
