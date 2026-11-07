"""Hızlı Bakış için video zaman çizelgesi şeridi: videodan eşit aralıklı ~10 kare.

Kareler yalıtılmış ffmpeg ile (sandbox.run_tool: ağsız, ev klasörü görünmez, düşük öncelik, zaman aşımı)
tek tek çıkarılır; süre yalıtılmış ffprobe'dan (mediainfo.probe) gelir. Üretim arka plandaki tek bir iş
parçacığında yapılır: kullanıcı başka dosyaya geçince kalan kareler atlanır, en son istenen dosya işlenir.
Kareler diskte `~/.cache/arbor/seritler/<anahtar>/` altında JPEG olarak tutulur; anahtar (yol, mtime, boyut)
özetidir, dosya değişince yeni anahtar çıkar. Diskte en çok `KEEP` dosyanın şeridi saklanır (en eskisi silinir).
`image://strip/<yol>?<mtime>&<sıra>` sağlayıcısı kareleri QML'e verir. ffmpeg/ffprobe/bwrap yoksa bir şey
gösterilmez, Hızlı Bakış eski haline (tek küçük resim) döner.
"""
import hashlib
import json
import math
import os
import shutil
import stat
import tempfile
import threading
import time

from PySide6.QtCore import QObject, QUrl, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

from . import mediainfo, sandbox
from .sandbox import DECODER

FFMPEG = shutil.which("ffmpeg")
STRIP_FRAMES = 10
FRAME_WIDTH = 640
FRAME_TIMEOUT = 10
TOTAL_BUDGET = 60            # bir şerit için en çok bu kadar saniye harcanır
KEEP = 200
MIN_DURATION = 0.5
CACHE_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "arbor", "seritler")


def available():
    return FFMPEG is not None and mediainfo.available() and sandbox.available()


def frame_times(duration, n=STRIP_FRAMES):
    """Süreyi n eşit dilime böler, her dilimin ortasındaki anı verir. Süre geçersizse boş liste."""
    try:
        d = float(duration)
    except (TypeError, ValueError):
        return []
    if not (d == d) or d < MIN_DURATION or math.isinf(d):
        return []
    return [d * (i + 0.5) / n for i in range(n)]


def cache_key(path):
    st = os.stat(path)
    return hashlib.sha1(f"{path}\0{st.st_mtime_ns}\0{st.st_size}".encode()).hexdigest()


def _dir(path, cache_dir):
    return os.path.join(cache_dir, cache_key(path))


def load_frame(path, i, cache_dir=CACHE_DIR):
    """Diskteki i. kareyi yalıtılmış çözücüden geçirerek okur; yoksa None."""
    try:
        f = os.path.join(_dir(path, cache_dir), f"f{int(i)}.jpg")
    except (OSError, ValueError):
        return None
    if not os.path.isfile(f) or os.path.islink(f):
        return None
    return DECODER.image(f, 2048)


def prune(cache_dir, keep=KEEP):
    """En son kullanılan `keep` şeridi bırakır, kalanını siler."""
    try:
        ents = [e for e in os.scandir(cache_dir) if e.is_dir(follow_symlinks=False)]
    except OSError:
        return
    ents.sort(key=lambda e: e.stat().st_mtime, reverse=True)
    for e in ents[keep:]:
        shutil.rmtree(e.path, ignore_errors=True)


def extract_frame(path, t, side=FRAME_WIDTH):
    """Yalıtılmış, düşük öncelikli ffmpeg ile t. saniyedeki tek kare; olmazsa None."""
    sec = f"{max(0.0, float(t)):.3f}"
    scale = f"scale='min({side},iw)':-2"
    return sandbox.run_tool(
        lambda src, out: ["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-threads", "1",
                          "-protocol_whitelist", "file", "-ss", sec, "-i", src, "-frames:v", "1",
                          "-an", "-sn", "-vf", scale, "-y", out + "/f.png"],
        path, "f.png", timeout=FRAME_TIMEOUT)


def _probe_duration(path):
    return mediainfo.probe(path).get("duration") or 0


class VideoStrip(QObject):
    """QML'e açılan servis. fetch() hazır olanı döndürür: {duration, times, frames:[bool], done}. Süre henüz
    bilinmiyorsa {} döner ve arka planda üretim başlar; her değişimde ready(yol) yayılır, QML fetch()'i
    yeniden çağırır."""
    ready = Signal(str)

    def __init__(self, cache_dir=CACHE_DIR, enabled=None, extract=extract_frame, duration=_probe_duration,
                 parent=None):
        super().__init__(parent)
        self._dir = cache_dir
        self._enabled = available() if enabled is None else enabled
        self._extract = extract
        self._duration = duration
        self._lock = threading.Lock()
        self._state = {}
        self._pending = None
        self._running = None
        self._busy = False

    @staticmethod
    def _view(s):
        return {"duration": s["duration"], "times": list(s["times"]), "frames": list(s["frames"]), "done": s["done"]}

    def _from_disk(self, path):
        try:
            d = _dir(path, self._dir)
            with open(os.path.join(d, "meta.json")) as fh:
                meta = json.load(fh)
            dur = float(meta["duration"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        times = frame_times(dur)
        if not times:
            return None
        frames = [os.path.isfile(os.path.join(d, f"f{i}.jpg")) for i in range(len(times))]
        try:
            os.utime(d)            # son kullanılan: temizlikte en son silinir
        except OSError:
            pass
        return {"duration": dur, "times": times, "frames": frames, "done": all(frames)}

    @Slot(str, str, result="QVariantMap")
    def fetch(self, path, mime):
        if not self._enabled or not path or not str(mime).startswith("video/"):
            return {}
        try:
            st = os.stat(path)
        except (OSError, ValueError):
            return {}
        if not stat.S_ISREG(st.st_mode):
            return {}
        key = (path, st.st_mtime_ns, st.st_size)
        with self._lock:
            s = self._state.get(key)
            if s is None:
                s = self._from_disk(path)
                if s is not None:
                    self._state[key] = s
            if s is not None and (s["done"] or key in (self._pending, self._running)):
                return self._view(s)
            self._pending = key              # önceki bekleyen istek bayatladı: yerini en yenisi alır
            if not self._busy:
                self._busy = True
                threading.Thread(target=self._work, daemon=True).start()
            return self._view(s) if s is not None else {}

    def _work(self):
        while True:
            with self._lock:
                key, self._pending = self._pending, None
                if key is None:
                    self._busy = False
                    self._running = None
                    return
                self._running = key
            try:
                self._generate(key)
            except Exception:  # noqa: BLE001  (bozuk bir dosya servisi durdurmasın)
                pass

    def _superseded(self, key):
        with self._lock:
            return self._pending is not None and self._pending != key

    def _generate(self, key):
        path = key[0]
        with self._lock:
            s = self._state.get(key)
        d = _dir(path, self._dir)
        if s is None:
            dur = self._duration(path)
            times = frame_times(dur)
            if not times:
                return
            os.makedirs(d, mode=0o700, exist_ok=True)
            tmp = os.path.join(d, "meta.tmp")
            with open(tmp, "w") as fh:
                json.dump({"duration": float(dur), "n": len(times)}, fh)
            os.replace(tmp, os.path.join(d, "meta.json"))
            s = {"duration": float(dur), "times": times, "frames": [False] * len(times), "done": False}
            with self._lock:
                self._state[key] = s
            self.ready.emit(path)
        deadline = time.monotonic() + TOTAL_BUDGET
        for i, t in enumerate(s["times"]):
            if s["frames"][i]:
                continue
            if self._superseded(key) or time.monotonic() > deadline:
                return                       # kalan kareler atlanır; dosya yeniden istenirse kaldığı yerden sürer
            img = self._extract(path, t, FRAME_WIDTH)
            if img is None or img.isNull():
                continue
            os.makedirs(d, mode=0o700, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=d, suffix=".jpg")
            os.close(fd)
            if img.convertToFormat(QImage.Format_RGB32).save(tmp, "JPG", 85):
                os.replace(tmp, os.path.join(d, f"f{i}.jpg"))
                with self._lock:
                    s["frames"][i] = True
                self.ready.emit(path)
            else:
                os.remove(tmp)
        with self._lock:
            s["done"] = True
        self.ready.emit(path)
        prune(self._dir)


class StripProvider(QQuickImageProvider):
    """image://strip/<yüzde-kodlu yol>?<mtime>&<sıra> → şeridin o karesi (diskteki önbellekten)."""

    def __init__(self, cache_dir=CACHE_DIR):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._dir = cache_dir

    def requestImage(self, id_, size, requested):
        enc, _sep, rest = id_.rpartition("?")
        path = QUrl.fromPercentEncoding(enc.encode())
        try:
            i = int(rest.split("&")[1])
        except (IndexError, ValueError):
            return QImage()
        img = load_frame(path, i, self._dir)
        return img if img is not None else QImage()
