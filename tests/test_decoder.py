"""Yalıtılmış resim çözücü (backend/decoder.py) ve istemcisi (backend/sandbox.py Decoder) testleri.

    python3 -m unittest tests.test_decoder -v

Çözücü ayrı süreçte, ikili protokolüyle (">BII" + ">Q" istek, ">B…" yanıt) sınanır; bozuk ve sınırı aşan
girdilerde çökmeden hata durumu döndürmesi ve sıradaki isteğe yanıt verebilmesi beklenir. İstemci tarafında
çözücünün yerine protokolü bilerek bozan sahte süreçler konur: istemci tutarsız yanıta güvenmemelidir.
"""
import os
import select
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage  # noqa: E402

from backend import sandbox  # noqa: E402

APP = QGuiApplication.instance() or QGuiApplication([])
DECODER_PY = os.path.join(ROOT, "backend", "decoder.py")
OP_DECODE, OP_SIZE = 1, 2


def request(op, side, data, fmt=b""):
    """İstek paketi: ">BII" (işlem, en uzun kenar, biçim uzunluğu) + ">Q" (veri uzunluğu) + biçim + veri."""
    return struct.pack(">BII", op, side, len(fmt)) + struct.pack(">Q", len(data)) + fmt + data


def image_bytes(w, h, color="#ff0000", fmt="PNG"):
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(QColor(color))
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    assert img.save(buf, fmt)
    return bytes(ba)


def gray_png(w, h):
    """Geçerli, tek renk 8 bit gri PNG'yi pikselleri bellekte tutmadan üretir (büyük boyutlar için)."""
    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xffffffff)
    comp = zlib.compressobj(1)
    row = b"\0" * (w + 1)                   # süzgeç baytı + satır
    parts, block = [], row * max(1, (1 << 20) // len(row))
    rows_per_block = len(block) // len(row)
    left = h
    while left > 0:
        n = min(left, rows_per_block)
        parts.append(comp.compress(block[: n * len(row)]))
        left -= n
    parts.append(comp.flush())
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", b"".join(parts)) + chunk(b"IEND", b"")


class DecoderProcess:
    """decoder.py'yi yalıtımsız ama aynı protokolle çalıştırır (bwrap'ı sandbox.py ekler)."""

    def __init__(self):
        self.p = subprocess.Popen([sys.executable, "-I", DECODER_PY], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)

    def read(self, n, timeout=30):
        buf, fd = b"", self.p.stdout.fileno()
        end = time.monotonic() + timeout
        while len(buf) < n:
            r, _w, _x = select.select([fd], [], [], max(0, end - time.monotonic()))
            if not r:
                raise TimeoutError("çözücü yanıt vermedi (%d/%d bayt)" % (len(buf), n))
            chunk = os.read(fd, n - len(buf))
            if not chunk:
                raise EOFError("çözücü kapandı (%d/%d bayt)" % (len(buf), n))
            buf += chunk
        return buf

    def ask(self, op, side, data, fmt=b""):
        """Yanıt: işlem 2 için (durum, w, h); işlem 1 için (durum, w, h, satır baytı, pikseller). Hata: (1,)."""
        self.p.stdin.write(request(op, side, data, fmt))
        self.p.stdin.flush()
        status = self.read(1)[0]
        if status != 0:
            return (status,)
        if op == OP_SIZE:
            return (0,) + struct.unpack(">II", self.read(8))
        w, h, bpl = struct.unpack(">III", self.read(12))
        return (0, w, h, bpl, self.read(bpl * h))

    def alive(self):
        return self.p.poll() is None

    def close(self):
        for s in (self.p.stdin, self.p.stdout):
            try:
                s.close()
            except OSError:
                pass
        try:
            self.p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()


class ProtocolTests(unittest.TestCase):
    def test_request_header_layout(self):
        self.assertEqual(struct.calcsize(">BII"), 9)        # işlem, kenar, biçim uzunluğu
        self.assertEqual(struct.calcsize(">Q"), 8)          # veri uzunluğu: 4 GB üstü de sığar
        pkt = request(OP_DECODE, 256, b"VERI", b"png")
        self.assertEqual(pkt[:9], b"\x01\x00\x00\x01\x00\x00\x00\x00\x03")
        self.assertEqual(pkt[9:17], b"\x00\x00\x00\x00\x00\x00\x00\x04")
        self.assertEqual(pkt[17:], b"pngVERI")
        self.assertEqual(struct.unpack(">BII", pkt[:9]), (1, 256, 3))
        self.assertEqual(struct.unpack(">Q", pkt[9:17]), (4,))

    def test_reply_header_layout(self):
        self.assertEqual(struct.calcsize(">BIII"), 13)      # çöz: durum, w, h, satır baytı
        self.assertEqual(struct.calcsize(">BII"), 9)        # boyut: durum, w, h
        self.assertEqual(struct.unpack(">BIII", struct.pack(">BIII", 0, 64, 43, 256)), (0, 64, 43, 256))

    def test_client_and_decoder_agree_on_formats(self):
        # istemci (sandbox.py) ile çözücü (decoder.py) aynı biçim dizgilerini kullanmalı
        with open(DECODER_PY, encoding="utf-8") as f:
            dec = f.read()
        with open(os.path.join(ROOT, "backend", "sandbox.py"), encoding="utf-8") as f:
            cli = f.read()
        for fmt in ('">BII"', '">Q"'):
            self.assertIn("struct.unpack(%s" % fmt, dec)
            self.assertIn("struct.pack(%s" % fmt, cli)
        self.assertIn('struct.pack(">BIII"', dec)
        self.assertIn('struct.unpack(">III"', cli)
        self.assertIn('struct.unpack(">II"', cli)


class DecoderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dec = DecoderProcess()
        cls.png = image_bytes(300, 200)

    @classmethod
    def tearDownClass(cls):
        cls.dec.close()

    def setUp(self):
        if not self.dec.alive():            # önceki test çözücüyü düşürdüyse sonrakiler temiz başlasın
            type(self).dec = DecoderProcess()

    def test_size(self):
        self.assertEqual(self.dec.ask(OP_SIZE, 1, self.png), (0, 300, 200))

    def test_decode_scales_to_longest_side(self):
        st, w, h, bpl, bits = self.dec.ask(OP_DECODE, 60, self.png)
        self.assertEqual((st, w, h), (0, 60, 40))           # 300×200 → oran korunur
        self.assertEqual(bpl, w * 4)
        self.assertEqual(len(bits), bpl * h)
        # ARGB32 (önceden çarpılmış), küçük uçlu: B, G, R, A
        self.assertEqual(bits[:4], b"\x00\x00\xff\xff")
        self.assertEqual(bits[-4:], b"\x00\x00\xff\xff")

    def test_decode_never_upscales(self):
        st, w, h, _bpl, bits = self.dec.ask(OP_DECODE, 256, image_bytes(10, 6, "#00ff00"))
        self.assertEqual((st, w, h), (0, 10, 6))
        self.assertEqual(bits[:4], b"\x00\xff\x00\xff")

    def test_tall_image(self):
        st, w, h, _bpl, _bits = self.dec.ask(OP_DECODE, 100, image_bytes(50, 1000))
        self.assertEqual((st, w, h), (0, 5, 100))

    def test_extreme_aspect_keeps_at_least_one_pixel(self):
        st, w, h, _bpl, _bits = self.dec.ask(OP_DECODE, 16, image_bytes(4000, 2))
        self.assertEqual((st, w, h), (0, 16, 1))

    def test_jpeg(self):
        st, w, h, _bpl, bits = self.dec.ask(OP_DECODE, 32, image_bytes(64, 64, "#0000ff", "JPG"))
        self.assertEqual((st, w, h), (0, 32, 32))
        b, g, r, a = bits[:4]
        self.assertGreater(b, 240)
        self.assertLess(max(g, r), 16)
        self.assertEqual(a, 255)

    def test_side_zero_is_clamped_to_one(self):
        st, w, h, _bpl, _bits = self.dec.ask(OP_DECODE, 0, self.png)
        self.assertEqual((st, w, h), (0, 1, 1))

    def test_side_is_clamped_to_4096(self):
        st, w, h, _bpl, bits = self.dec.ask(OP_DECODE, 1_000_000, gray_png(5000, 10))
        self.assertEqual((st, w, h), (0, 4096, 8))
        self.assertEqual(len(bits), 4096 * 4 * 8)

    def test_format_hint_does_not_override_content(self):
        # uzantı yanlış olsa da içerik tanınıyorsa çözülür
        self.assertEqual(self.dec.ask(OP_SIZE, 1, self.png, b"jpg"), (0, 300, 200))
        self.assertEqual(self.dec.ask(OP_DECODE, 8, self.png, b"olmayanbicim")[:3], (0, 8, 5))

    def test_non_utf8_format_hint(self):
        self.assertEqual(self.dec.ask(OP_SIZE, 1, self.png, b"\xff\xfe\x00"), (0, 300, 200))
        self.assertEqual(self.dec.ask(OP_DECODE, 8, b"resim degil", b"\xff\xfe"), (1,))

    def test_garbage_returns_error_and_decoder_survives(self):
        for junk in (b"bu bir resim degil", os.urandom(4096), b"\0" * 1024, b"GIF89a" + b"\xff" * 64,
                     b"\x89PNG\r\n\x1a\n" + b"\0" * 64, b"\xff\xd8\xff\xe0" + os.urandom(256)):
            self.assertEqual(self.dec.ask(OP_DECODE, 256, junk), (1,), junk[:12])
            self.assertEqual(self.dec.ask(OP_SIZE, 1, junk, b"png")[0] in (0, 1), True)
        self.assertTrue(self.dec.alive())
        self.assertEqual(self.dec.ask(OP_SIZE, 1, self.png), (0, 300, 200))      # sıradaki istek yanıtlanır

    def test_empty_data(self):
        self.assertEqual(self.dec.ask(OP_DECODE, 256, b""), (1,))
        self.assertEqual(self.dec.ask(OP_SIZE, 1, b""), (1,))
        self.assertTrue(self.dec.alive())

    def test_truncated_image_answers_and_stays_in_sync(self):
        # yarım dosya: çözülse de çözülmese de yanıt çerçevesi bozulmaz
        r = self.dec.ask(OP_DECODE, 64, self.png[: len(self.png) // 2])
        self.assertIn(r[0], (0, 1))
        self.assertEqual(self.dec.ask(OP_SIZE, 1, self.png), (0, 300, 200))

    def test_png_with_lying_header_is_refused(self):
        # başlıkta dev boyut, gövdede veri yok: bellek ayırmadan hata
        ihdr = struct.pack(">IIBBBBB", 60000, 60000, 8, 6, 0, 0, 0)
        fake = (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr
                + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xffffffff))
        self.assertEqual(self.dec.ask(OP_DECODE, 256, fake), (1,))
        self.assertTrue(self.dec.alive())

    def test_allocation_limit_256mb(self):
        # denetim: aynı üreticinin küçük PNG'si çözülür (PNG geçerli); 17000×17000 gri = 289 MB > 256 MB sınırı
        ok = self.dec.ask(OP_DECODE, 64, gray_png(2000, 2000))
        self.assertEqual(ok[:3], (0, 64, 64))
        big = gray_png(17000, 17000)
        self.assertLess(len(big), 4 << 20)                  # sıkıştırılmış hâli küçük: tipik "bomba"
        self.assertEqual(self.dec.ask(OP_SIZE, 1, big), (0, 17000, 17000))      # boyutu okumak serbest
        self.assertEqual(self.dec.ask(OP_DECODE, 256, big), (1,))               # çözmek değil
        self.assertTrue(self.dec.alive())
        self.assertEqual(self.dec.ask(OP_SIZE, 1, self.png), (0, 300, 200))

    def test_many_requests_stay_framed(self):
        for i in range(1, 8):
            w, h = 10 * i, 7 * i
            self.assertEqual(self.dec.ask(OP_SIZE, 1, image_bytes(w, h)), (0, w, h))
            st, dw, dh, bpl, bits = self.dec.ask(OP_DECODE, 4096, image_bytes(w, h))
            self.assertEqual((st, dw, dh, len(bits)), (0, w, h, bpl * h))

    def test_resource_limits_are_applied(self):
        with open("/proc/%d/limits" % self.dec.p.pid) as f:
            limits = {ln[:25].strip(): ln[25:].split() for ln in f.read().splitlines()[1:]}
        self.assertEqual(limits["Max file size"][:2], ["0", "0"])           # hiçbir dosyaya yazamaz
        self.assertEqual(limits["Max core file size"][:2], ["0", "0"])
        self.assertEqual(limits["Max address space"][:2], [str(2 << 30)] * 2)


class LifecycleTests(unittest.TestCase):
    def test_eof_exits_cleanly(self):
        d = DecoderProcess()
        self.assertEqual(d.ask(OP_SIZE, 1, image_bytes(4, 4)), (0, 4, 4))
        d.p.stdin.close()
        self.assertEqual(d.p.wait(timeout=10), 0)
        d.close()

    def test_eof_in_the_middle_of_a_request_exits_cleanly(self):
        d = DecoderProcess()
        d.p.stdin.write(request(OP_DECODE, 64, b"x" * 100)[:30])    # başlık tam, veri yarım
        d.p.stdin.close()
        self.assertEqual(d.p.wait(timeout=10), 0)
        self.assertEqual(d.p.stdout.read(), b"")                    # yarım isteğe yanıt yazılmaz
        d.close()


# ---- istemci: sandbox.Decoder ----
_FAKE = r'''
import struct, sys, time
mode = sys.argv[1]
inp, out = sys.stdin.buffer, sys.stdout.buffer
def rd(n):
    b = b""
    while len(b) < n:
        c = inp.read(n - len(b))
        if not c:
            sys.exit(0)
        b += c
    return b
while True:
    op, side, flen = struct.unpack(">BII", rd(9))
    (dlen,) = struct.unpack(">Q", rd(8))
    rd(flen); rd(dlen)
    if mode == "eof":
        sys.exit(3)
    if mode == "hang":
        time.sleep(60)
    if mode == "status1":
        out.write(b"\1")
    elif mode == "wider":          # istenenden geniş resim
        out.write(struct.pack(">BIII", 0, side + 1, 1, (side + 1) * 4) + b"\0" * (side + 1) * 4)
    elif mode == "badbpl":         # satır baytı genişlikle tutmuyor
        out.write(struct.pack(">BIII", 0, 2, 2, 12) + b"\0" * 24)
    elif mode == "zero":           # sıfır boyut
        out.write(struct.pack(">BIII", 0, 0, 0, 0))
    elif mode == "short":          # söz verdiğinden az piksel gönderip kapanır
        out.write(struct.pack(">BIII", 0, 2, 2, 8) + b"\0" * 5)
        out.flush()
        sys.exit(0)
    elif mode == "good":
        out.write(struct.pack(">BII", 0, 7, 9) if op == 2 else struct.pack(">BIII", 0, 2, 2, 8) + b"\x10\x20\x30\xff" * 4)
    out.flush()
'''


class ClientTests(unittest.TestCase):
    """sandbox.Decoder çözücüye güvenmez: tutarsız yanıtta resim üretmez, süreci öldürür."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-decoder-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.script = os.path.join(self.tmp, "sahte.py")
        with open(self.script, "w") as f:
            f.write(_FAKE)
        self.png = os.path.join(self.tmp, "a.png")
        with open(self.png, "wb") as f:
            f.write(image_bytes(8, 8))
        self.spawns = []

    def client(self, mode):
        d = sandbox.Decoder()

        def spawn():
            p = subprocess.Popen([sys.executable, "-I", self.script, mode], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
            os.set_blocking(p.stdin.fileno(), False)
            self.spawns.append(p)
            return p
        d._spawn = spawn
        self.addCleanup(d._kill)
        return d

    def tearDown(self):
        for p in self.spawns:
            if p.poll() is None:
                p.kill()
            p.wait()
            for s in (p.stdin, p.stdout):
                try:
                    s.close()
                except OSError:
                    pass

    def test_good_reply(self):
        d = self.client("good")
        self.assertEqual(d.size(self.png), (7, 9))
        img = d.image(self.png, 64)
        self.assertEqual((img.width(), img.height()), (2, 2))
        c = img.pixelColor(0, 0)
        self.assertEqual((c.red(), c.green(), c.blue()), (0x30, 0x20, 0x10))
        self.assertEqual(len(self.spawns), 1)               # süreç kalıcıdır: istek başına açılmaz

    def test_error_status_is_none_and_keeps_process(self):
        d = self.client("status1")
        self.assertIsNone(d.image(self.png, 64))
        self.assertIsNone(d.size(self.png))
        self.assertEqual(len(self.spawns), 1)

    def test_wider_than_requested_is_rejected(self):
        d = self.client("wider")
        self.assertIsNone(d.image(self.png, 64))
        self.assertEqual(len(self.spawns), 2)               # güvenilmeyen süreç öldürülür, bir kez daha denenir
        self.assertIsNone(d._proc)

    def test_inconsistent_stride_is_rejected(self):
        self.assertIsNone(self.client("badbpl").image(self.png, 64))

    def test_zero_size_is_rejected(self):
        self.assertIsNone(self.client("zero").image(self.png, 64))

    def test_short_pixel_data_is_rejected(self):
        d = self.client("short")
        self.assertIsNone(d.image(self.png, 64))
        self.assertEqual(len(self.spawns), 2)

    def test_crashing_decoder_is_retried_once(self):
        d = self.client("eof")
        self.assertIsNone(d.image(self.png, 64))
        self.assertEqual(len(self.spawns), 2)
        self.assertEqual([p.wait(timeout=5) for p in self.spawns], [3, 3])

    def test_hanging_decoder_times_out_without_retry(self):
        old = sandbox.TIMEOUT
        sandbox.TIMEOUT = 0.3
        self.addCleanup(setattr, sandbox, "TIMEOUT", old)
        d = self.client("hang")
        t0 = time.monotonic()
        self.assertIsNone(d.image(self.png, 64))
        self.assertLess(time.monotonic() - t0, 5)
        self.assertEqual(len(self.spawns), 1)               # takılan resim yeniden denenmez
        self.assertIsNotNone(self.spawns[0].wait(timeout=5))    # süreç öldürüldü

    def test_oversized_input_is_never_sent(self):
        old = sandbox.MAX_INPUT
        sandbox.MAX_INPUT = 16
        self.addCleanup(setattr, sandbox, "MAX_INPUT", old)
        d = self.client("good")
        self.assertIsNone(d.image(self.png, 64))
        self.assertEqual(self.spawns, [])

    def test_max_input_is_256mb(self):
        self.assertEqual(sandbox.MAX_INPUT, 256 << 20)

    def test_missing_file_and_fifo_are_none(self):
        d = self.client("good")
        self.assertIsNone(d.image(os.path.join(self.tmp, "yok.png"), 64))
        fifo = os.path.join(self.tmp, "boru.png")
        os.mkfifo(fifo)
        self.assertIsNone(d.image(fifo, 64))                # beklemeden döner
        self.assertEqual(self.spawns, [])

    def test_spawn_failure_is_none(self):
        d = sandbox.Decoder()
        d._spawn = lambda: None
        self.assertIsNone(d.image(self.png, 64))
        self.assertIsNone(d.size(self.png))


def _sandbox_works():
    if not sandbox.available():
        return False
    try:
        return subprocess.run(sandbox._base_args() + ["/usr/bin/python3", "-I", "-c", "import PySide6.QtGui"],
                              capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


@unittest.skipUnless(_sandbox_works(), "bwrap bu ortamda çalışmıyor")
class SandboxedRoundTripTests(unittest.TestCase):
    """Gerçek yol: bwrap içinde decoder.py; dosya içeriği boruyla gider."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-decoder-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dec = sandbox.Decoder()
        self.addCleanup(self.dec._kill)

    def put(self, name, data):
        p = os.path.join(self.tmp, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def test_size_and_image(self):
        p = self.put("a.png", image_bytes(300, 200, "#336699"))
        self.assertEqual(self.dec.size(p), (300, 200))
        img = self.dec.image(p, 60)
        self.assertEqual((img.width(), img.height()), (60, 40))
        c = img.pixelColor(10, 10)
        self.assertEqual((c.red(), c.green(), c.blue()), (0x33, 0x66, 0x99))

    def test_garbage_is_none_and_next_request_works(self):
        bad = self.put("bozuk.png", os.urandom(2048))
        good = self.put("iyi.png", image_bytes(20, 10))
        self.assertIsNone(self.dec.image(bad, 64))
        self.assertIsNone(self.dec.size(bad))
        self.assertEqual(self.dec.size(good), (20, 10))

    def test_sandbox_has_no_network_or_home(self):
        args = sandbox._base_args()
        self.assertIn("--unshare-all", args)
        self.assertIn("--disable-userns", args)
        self.assertEqual(args[args.index("--cap-drop") + 1], "ALL")
        self.assertIn("--clearenv", args)
        self.assertNotIn(os.path.expanduser("~"), args)


if __name__ == "__main__":
    unittest.main()
