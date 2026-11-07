"""Önizlemede PDF sayfa gezintisi: sayfa sayısı (pdfinfo) ve istenen sayfanın resmi (pdftoppm).

İkisi de güvenilmeyen dosyayı çözen araçlardır; sandbox.py'deki bwrap yalıtımıyla (ağsız, ev klasörü
görünmez) çalışır. Sayfa sayısı arka plandaki tek bir iş parçacığında okunur (MediaInfo ile aynı desen:
araya giren istekler atlanır, sonuç (yol, mtime, boyut) anahtarıyla bellekte tutulur). Sayfa resimleri
`image://page/<yol>?<mtime>&<sayfa>` ile istek üzerine üretilir; son birkaç sayfa bellekte önbelleklenir.
pdfinfo, pdftoppm ya da bwrap yoksa sayfa sayısı 0 döner ve QML eski davranışa (yalnızca ilk sayfa) düşer.
"""
import os
import re
import shutil
import stat
import subprocess
import threading
from collections import OrderedDict

from PySide6.QtCore import QObject, QUrl, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

from . import sandbox
from .util import is_regular, open_regular

PDFINFO = shutil.which("pdfinfo")
PDFTOPPM = shutil.which("pdftoppm")
TIMEOUT = 10
MAX_PAGES = 1_000_000          # bundan büyük sayfa sayısı bozuk dosya sayılır
MAX_SIDE = 4096
DEFAULT_SIDE = 1600
_CACHE_MAX = 512


def available():
    return PDFINFO is not None and PDFTOPPM is not None and sandbox.available()


def parse_pages(text):
    """pdfinfo çıktısındaki "Pages: N" satırı → N; bulunamazsa ya da saçmaysa 0."""
    m = re.search(r"^Pages:\s+(\d+)\s*$", str(text), re.M)
    if not m:
        return 0
    n = int(m.group(1))
    return n if 0 < n <= MAX_PAGES else 0


def pdf_pages(path):
    """Yalıtılmış pdfinfo ile sayfa sayısı; okunamazsa 0."""
    if not available():
        return 0
    try:
        fh = open_regular(path)
    except (OSError, ValueError):
        return 0
    with fh:
        fd = fh.fileno()
        cmd = sandbox._base_args() + ["--ro-bind-fd", str(fd), "/in/girdi.pdf", "--chdir", "/tmp",
                                      "pdfinfo", "/in/girdi.pdf"]
        try:
            r = subprocess.run(cmd, pass_fds=(fd,), stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=TIMEOUT, preexec_fn=sandbox._limits)
        except (OSError, subprocess.TimeoutExpired):
            return 0
    if r.returncode != 0 or len(r.stdout) > (1 << 20):
        return 0
    return parse_pages(r.stdout.decode(errors="replace"))


def render_page(path, page, side):
    """Tek sayfayı yalıtılmış pdftoppm ile en uzun kenarı `side` olacak biçimde çizer; olmazsa None."""
    if not available() or page < 1 or not is_regular(path):
        return None
    side = max(64, min(int(side), MAX_SIDE))
    p = str(int(page))
    return sandbox.run_tool(lambda src, out: ["pdftoppm", "-png", "-singlefile", "-f", p, "-l", p,
                                              "-scale-to", str(side), src, out + "/p"], path, "p.png")


class PageCache:
    """Küçük LRU önbellek (en çok `size` kayıt)."""

    def __init__(self, size=8):
        self._size = size
        self._d = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            if key in self._d:
                self._d.move_to_end(key)
                return self._d[key]
        return None

    def put(self, key, value):
        with self._lock:
            self._d[key] = value
            self._d.move_to_end(key)
            while len(self._d) > self._size:
                self._d.popitem(last=False)


class PageProvider(QQuickImageProvider):
    """image://page/<yüzde-kodlu yol>?<mtime>&<sayfa> → o sayfanın resmi; istenen boyut kadar çözünürlükte."""

    def __init__(self, render=render_page, cache_size=8):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._render = render
        self._cache = PageCache(cache_size)

    def requestImage(self, id_, size, requested):
        enc, _sep, rest = id_.rpartition("?")
        path = QUrl.fromPercentEncoding(enc.encode())
        try:
            page = int(rest.split("&")[1])
            st = os.stat(path)
        except (IndexError, ValueError, OSError):
            return QImage()
        side = max(requested.width(), requested.height())
        side = DEFAULT_SIDE if side <= 0 else min(side, MAX_SIDE)
        key = (path, st.st_mtime_ns, st.st_size, page, side)
        img = self._cache.get(key)
        if img is None:
            img = self._render(path, page, side)
            if img is None:
                return QImage()
            self._cache.put(key, img)
        return img


class PageNav(QObject):
    """QML'e açılan servis. fetch() sayfa sayısını önbellekten hemen döndürür; yoksa 0 döndürüp arka planda
    okur ve bitince ready(yol) yayar. QML o yol hâlâ gösteriliyorsa fetch()'i yeniden çağırır."""
    ready = Signal(str)

    def __init__(self, count=pdf_pages, enabled=None, parent=None):
        super().__init__(parent)
        self._count = count
        self._enabled = available() if enabled is None else enabled
        self._lock = threading.Lock()
        self._cache = {}
        self._pending = None
        self._busy = False

    @Slot(str, str, result=int)
    def fetch(self, path, mime):
        if not self._enabled or not path or mime != "application/pdf":
            return 0
        try:
            st = os.stat(path)
        except (OSError, ValueError):
            return 0
        if not stat.S_ISREG(st.st_mode):
            return 0
        key = (path, st.st_mtime_ns, st.st_size)
        with self._lock:
            n = self._cache.get(key)
            if n is None:
                self._pending = key          # önceki bekleyen istek bayatladı: yerini en yenisi alır
                if not self._busy:
                    self._busy = True
                    threading.Thread(target=self._work, daemon=True).start()
                return 0
        return n

    def _work(self):
        while True:
            with self._lock:
                key, self._pending = self._pending, None
                if key is None:
                    self._busy = False
                    return
                if key in self._cache:
                    continue
            try:
                n = int(self._count(key[0]) or 0)
            except Exception:  # noqa: BLE001  (bozuk bir dosya servisi durdurmasın)
                n = 0
            with self._lock:
                if len(self._cache) >= _CACHE_MAX:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[key] = n
            self.ready.emit(key[0])
