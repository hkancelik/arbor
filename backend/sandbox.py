"""Güvenilmeyen dosyaları çözen kodu bubblewrap (bwrap) ile yalıtır.

İndirilenler'e düşen bir resim, PDF ya da video, siz tıklamadan yalnızca klasör açıldığında işlenir. Bu
dosyaları çözen kitaplıklardaki bir hata kod çalıştırmaya varabilir; o yüzden çözme işi ağı olmayan, ev
klasörünü göremeyen, yalnızca /usr'yi salt okunur gören ayrı bir süreçte yapılır.
"""
import os
import select
import shutil
import struct
import subprocess
import tempfile
import threading
import time

from PySide6.QtGui import QImage

from .util import open_regular

HERE = os.path.dirname(os.path.abspath(__file__))
BWRAP = shutil.which("bwrap")
MAX_INPUT = 256 << 20          # 256 MB'tan büyük resimler çözülmez
TIMEOUT = 12
IDLE = 60                      # bu kadar saniye istek gelmeyen çözücü kapanır (~50 MB bellek)


def _base_args():
    # --disable-userns: içeride yeni kullanıcı ad alanı açılamaz (çekirdek açıklarına giden yaygın bir yol)
    args = [BWRAP, "--unshare-all", "--unshare-user", "--disable-userns", "--die-with-parent", "--new-session",
            "--cap-drop", "ALL",
            "--ro-bind", "/usr", "/usr",
            "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/bin", "/sbin",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--clearenv", "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/tmp",
            "--setenv", "LANG", "C.UTF-8", "--setenv", "QT_QPA_PLATFORM", "offscreen"]
    # yazı tipleri (SVG ve PDF'deki metin için) salt okunur. /etc/alternatives: Debian/Ubuntu'da /usr altındaki
    # kitaplık ve araçların bir kısmı (libblas, python3…) oradaki bağlantılar üzerinden çözülür; içinde yalnızca
    # /usr'a giden bağlantılar vardır, yoksa ffmpeg ve çözücü yalıtımın içinde hiç başlayamaz. /etc/libreoffice:
    # aynı dağıtımlarda LibreOffice'in /usr/lib/libreoffice altındaki ayar dosyaları oraya bağlantıdır
    for d in ("/etc/fonts", "/etc/ld.so.cache", "/etc/alternatives", "/etc/libreoffice"):
        if os.path.exists(d):
            args += ["--ro-bind", d, d]
    return args


def _limits():
    """bwrap ve içindeki her şey için: en çok 2 GB bellek, 30 sn işlemci, dosya boyutu 512 MB, çekirdek dökümü yok."""
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))
    resource.setrlimit(resource.RLIMIT_CPU, (30, 30))
    resource.setrlimit(resource.RLIMIT_FSIZE, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _decoder_limits():
    # kalıcı çözücü uzun yaşar; işlemci sınırı yerine her istek için çözücünün kendi 20 sn alarmı geçerli
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def available():
    return BWRAP is not None


class Decoder:
    """Kalıcı yalıtılmış çözücü süreci. Çökerse ya da takılırsa öldürülüp yenisi açılır.
    Bir süre istek gelmezse kapanır: hızlı başlatmada Arbor saatlerce arka planda bekleyebilir."""

    def __init__(self, idle=IDLE):
        self._lock = threading.Lock()
        self._proc = None
        self._idle = idle
        self._last = 0.0
        self._reaper = None

    def _reap(self):
        while True:
            with self._lock:
                left = self._last + self._idle - time.monotonic()
                if self._proc is None or left <= 0:
                    self._kill()
                    self._reaper = None
                    return
            time.sleep(left)

    def _spawn(self):
        if not available():
            return None
        script = os.path.join(HERE, "decoder.py")
        cmd = _base_args() + ["--ro-bind", script, "/decoder.py", "/usr/bin/python3", "-I", "/decoder.py"]
        try:
            p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, bufsize=0, preexec_fn=_decoder_limits)
            os.set_blocking(p.stdin.fileno(), False)
            return p
        except OSError:
            return None

    def _kill(self):
        if self._proc is not None:
            try:
                self._proc.kill()
                self._proc.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                pass
            for pipe in (self._proc.stdin, self._proc.stdout):   # öldürülen sürecin boruları açık kalmasın
                try:
                    pipe.close()
                except OSError:
                    pass
            self._proc = None

    def _write(self, data):
        """Çözücü takılırsa boru dolar; yazma da zaman aşımına uğramalı, yoksa Arbor sonsuza dek bekler."""
        fd = self._proc.stdin.fileno()
        view = memoryview(data)
        while view:
            _r, w, _x = select.select([], [fd], [], TIMEOUT)
            if not w:
                raise TimeoutError
            try:
                n = os.write(fd, view[: 1 << 16])
            except BlockingIOError:
                continue
            view = view[n:]

    def _read(self, n, deadline_fd):
        buf = b""
        while len(buf) < n:
            r, _w, _x = select.select([deadline_fd], [], [], TIMEOUT)
            if not r:
                raise TimeoutError
            chunk = os.read(deadline_fd, n - len(buf))
            if not chunk:
                raise EOFError
            buf += chunk
        return buf

    def _call(self, op, path, side):
        try:
            with open_regular(path) as fh:
                if os.fstat(fh.fileno()).st_size > MAX_INPUT:
                    return None
                data = fh.read(MAX_INPUT + 1)
        except OSError:
            return None
        if len(data) > MAX_INPUT:
            return None
        fmt = os.path.splitext(path)[1].lstrip(".").lower()[:10].encode()
        with self._lock:
            self._last = time.monotonic()
            if self._reaper is None:
                self._reaper = threading.Thread(target=self._reap, name="arbor-decoder-reaper", daemon=True)
                self._reaper.start()
            for _attempt in (1, 2):
                if self._proc is None or self._proc.poll() is not None:
                    self._proc = self._spawn()
                    if self._proc is None:
                        return None
                try:
                    self._write(struct.pack(">BII", op, side, len(fmt)) + struct.pack(">Q", len(data)) + fmt + data)
                    fd = self._proc.stdout.fileno()
                    status = self._read(1, fd)[0]
                    if status != 0:
                        return None
                    if op == 2:
                        return struct.unpack(">II", self._read(8, fd))
                    w, h, bpl = struct.unpack(">III", self._read(12, fd))
                    if not (0 < w <= side and 0 < h <= side and bpl == w * 4):
                        raise EOFError       # çözücü beklenmedik bir şey döndürdüyse güvenme
                    bits = self._read(bpl * h, fd)
                    return QImage(bits, w, h, bpl, QImage.Format_ARGB32_Premultiplied).copy()
                except TimeoutError:
                    # takılan resim yeniden denenmez: kuyruğu bir kez daha bekletmesin
                    self._kill()
                    return None
                except (OSError, EOFError, struct.error):
                    # çözücü çöktü ya da tutarsız yanıt verdi: öldür, yeni süreçle bir kez daha dene
                    self._kill()
        return None

    def image(self, path, side):
        return self._call(1, path, side)

    def size(self, path):
        return self._call(2, path, 1)


DECODER = Decoder()


def run_tool(argv_for, path, out_name, timeout=15):
    """pdftoppm / ffmpegthumbnailer gibi bir aracı yalıtılmış çalıştırır. Araç yalnızca girdi dosyasını
    (salt okunur) ve boş bir çıktı klasörünü görür. argv_for(girdi, çıktı_klasörü) komutu döndürür."""
    if not available():
        return None
    ext = os.path.splitext(path)[1][:10]
    with tempfile.TemporaryDirectory(prefix="arbor-cikti-") as outdir:
        inner_in, inner_out = "/in/girdi" + ext, "/out"
        cmd = _base_args() + ["--ro-bind", path, inner_in, "--bind", outdir, inner_out,
                              "--chdir", "/tmp"] + argv_for(inner_in, inner_out)
        try:
            subprocess.run(cmd, timeout=timeout, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=_limits)
        except (OSError, subprocess.TimeoutExpired):
            return None
        out = os.path.join(outdir, out_name)
        if not os.path.isfile(out) or os.path.islink(out):
            return None
        # aracın ürettiği PNG de yalıtılmış çözücüden geçer
        return DECODER.image(out, 4096)
