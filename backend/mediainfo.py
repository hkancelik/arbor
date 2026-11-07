"""Ayrıntı paneli ve Hızlı Bakış için ses/video bilgisi: süre, kapsayıcı, codec'ler, bit hızı, etiketler.

Bilgi ffprobe ile okunur. ffprobe da bir biçim çözücüdür (dönüştürücüdeki gibi): sandbox.py'deki bwrap
yalıtımıyla, ağsız, ev klasörünü görmeden ve dosyayı önceden açılmış salt okunur bir tanıtıcı üzerinden
görerek çalışır. Okuma arka plandaki tek bir iş parçacığında yapılır; hızlı gezinmede araya giren istekler
atlanır, yalnızca en son seçilen dosya okunur. Sonuç (yol, mtime, boyut) anahtarıyla bellekte tutulur.
ffprobe ya da bwrap yoksa hiçbir şey gösterilmez.
"""
import json
import os
import re
import shutil
import stat
import subprocess
import threading

from PySide6.QtCore import QObject, Signal, Slot

from . import sandbox
from .i18n import decimal_sep, tr, trn
from .util import _CONTROL_RE, open_regular

FFPROBE = shutil.which("ffprobe")
TIMEOUT = 10
_OUT_CAP = 8 << 20            # bundan büyük JSON çıktısına (binlerce etiket/iz) güvenilmez
_CACHE_MAX = 512
_OTHER_MEDIA = {"application/ogg", "application/x-matroska", "application/vnd.rn-realmedia",
                "application/x-flash-video", "application/mxf"}

_CODECS = {
    "h264": "H.264", "hevc": "H.265", "av1": "AV1", "vp9": "VP9", "vp8": "VP8", "mpeg4": "MPEG-4",
    "mpeg2video": "MPEG-2", "mpeg1video": "MPEG-1", "prores": "ProRes", "theora": "Theora", "wmv3": "WMV",
    "aac": "AAC", "mp3": "MP3", "mp2": "MP2", "opus": "Opus", "vorbis": "Vorbis", "flac": "FLAC",
    "alac": "ALAC", "ac3": "AC-3", "eac3": "E-AC-3", "dts": "DTS", "truehd": "TrueHD", "wmav2": "WMA",
    "amr_nb": "AMR", "amr_wb": "AMR-WB",
}
_CONTAINERS = {
    "mov,mp4,m4a,3gp,3g2,mj2": "MP4 / QuickTime", "matroska,webm": "Matroska / WebM", "mp3": "MP3",
    "ogg": "Ogg", "flac": "FLAC", "wav": "WAV", "avi": "AVI", "asf": "ASF", "mpegts": "MPEG-TS",
    "flv": "FLV", "aiff": "AIFF",
}


def available():
    return FFPROBE is not None and sandbox.available()


def is_media(mime):
    mime = str(mime or "")
    return mime.startswith("audio/") or mime.startswith("video/") or mime in _OTHER_MEDIA


# ---- ayrıştırma ----
def _num(v, kind=float):
    try:
        x = kind(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and x > 0 else None       # NaN, 0 ve eksi değerler yok sayılır


def _rate(v):
    """"30000/1001" → 29.97; "0/0" ya da bozuk değer → None."""
    a, _sl, b = str(v or "").partition("/")
    a, b = _num(a), _num(b) if b else 1.0
    return a / b if a and b else None


def _clean(v):
    s = re.sub(r"\s+", " ", _CONTROL_RE.sub("�", str(v))).strip()
    return s[:200]


def _tags(raw):
    return {str(k).lower(): v for k, v in raw.items()} if isinstance(raw, dict) else {}


def parse(data):
    """ffprobe JSON çıktısı → sade sözlük. Bilinmeyen ya da bozuk alanlar atlanır."""
    if not isinstance(data, dict):
        return {}
    streams = data.get("streams")
    streams = [s for s in streams if isinstance(s, dict)] if isinstance(streams, list) else []
    fmt = data.get("format") if isinstance(data.get("format"), dict) else {}
    out = {}
    dur = _num(fmt.get("duration"))
    if dur is None:
        dur = next((d for d in (_num(s.get("duration")) for s in streams) if d), None)
    if dur:
        out["duration"] = dur
    name = str(fmt.get("format_name") or "")
    container = _CONTAINERS.get(name) or fmt.get("format_long_name") or name
    if container:
        out["container"] = _clean(container)[:80]
    br = _num(fmt.get("bit_rate"), int)
    if br:
        out["bitrate"] = br

    disp = lambda s: s.get("disposition") if isinstance(s.get("disposition"), dict) else {}  # noqa: E731
    videos = [s for s in streams if s.get("codec_type") == "video" and not disp(s).get("attached_pic")]
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    subs = [s for s in streams if s.get("codec_type") == "subtitle"]
    if videos:
        s = videos[0]
        v = {"codec": str(s.get("codec_name") or "")}
        w, h = _num(s.get("width"), int), _num(s.get("height"), int)
        if w and h:
            v["width"], v["height"] = w, h
        fps = _rate(s.get("avg_frame_rate")) or _rate(s.get("r_frame_rate"))
        if fps and fps < 1000:
            v["fps"] = fps
        out["video"] = v
    if audios:
        s = audios[0]
        a = {"codec": str(s.get("codec_name") or "")}
        ch = _num(s.get("channels"), int)
        if ch:
            a["channels"] = ch
        if s.get("channel_layout"):
            a["layout"] = _clean(s["channel_layout"])[:40]
        rate = _num(s.get("sample_rate"), int)
        if rate:
            a["rate"] = rate
        out["audio"] = a
    if audios:
        out["audioCount"] = len(audios)
    if subs:
        out["subCount"] = len(subs)

    # etiketler kapsayıcıda ya da (Ogg/Opus gibi) ses izinde olabilir; anahtarlar büyük/küçük harf karışık
    merged = _tags(fmt.get("tags"))
    for s in audios[:1]:
        for k, v in _tags(s.get("tags")).items():
            merged.setdefault(k, v)
    tags = {}
    for key in ("artist", "album", "title"):
        if merged.get(key):
            tags[key] = _clean(merged[key])
    for key in ("date", "year", "tyer", "originaldate"):
        m = re.search(r"\b(\d{4})\b", str(merged.get(key) or ""))
        if m:
            tags["year"] = m.group(1)
            break
    tags = {k: v for k, v in tags.items() if v}
    if tags:
        out["tags"] = tags
    return out


# ---- biçimleme ----
def fmt_duration(sec):
    s = int(round(sec or 0)) if sec and sec >= 0.5 else 0
    h, m = divmod(s, 3600)
    m, s = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _dec(x, places):
    """Sondaki sıfırlar atılmış ondalık sayı, dilin ayracıyla: 29.97 → "29,97", 48.0 → "48"."""
    s = f"{x:.{places}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(".", decimal_sep())


def _codec(name):
    if name.startswith("pcm_"):
        return "PCM"
    return _CODECS.get(name, name.upper())


def _channels(a):
    layout = a.get("layout", "")
    if layout == "mono" or (not layout and a.get("channels") == 1):
        return tr("mono")
    if layout == "stereo" or (not layout and a.get("channels") == 2):
        return tr("stereo")
    if re.fullmatch(r"\d\.\d(\(\w+\))?", layout):
        return layout.split("(")[0]
    return trn("%n kanal", a["channels"]) if a.get("channels") else ""


def _bitrate(bps):
    if bps >= 1_000_000:
        return tr("%1 Mb/sn", _dec(bps / 1_000_000, 1))
    return tr("%1 kb/sn", round(bps / 1000))


def rows(m):
    """Panelde gösterilecek [başlık, değer] satırları."""
    out = []
    t = m.get("tags", {})
    if t.get("title"):
        out.append([tr("Başlık"), t["title"]])
    if t.get("artist"):
        out.append([tr("Sanatçı"), t["artist"]])
    if t.get("album"):
        out.append([tr("Albüm"), t["album"]])
    if t.get("year"):
        out.append([tr("Yıl"), t["year"]])
    if m.get("duration"):
        out.append([tr("Süre"), fmt_duration(m["duration"])])
    if m.get("container"):
        out.append([tr("Kapsayıcı"), m["container"]])
    v = m.get("video")
    if v:
        parts = [_codec(v["codec"])] if v.get("codec") else []
        if v.get("width"):
            parts.append(f"{v['width']} × {v['height']}")
        if v.get("fps"):
            parts.append(tr("%1 kare/sn", _dec(v["fps"], 2)))
        if parts:
            out.append([tr("Video"), ", ".join(parts)])
    a = m.get("audio")
    if a:
        parts = [_codec(a["codec"])] if a.get("codec") else []
        ch = _channels(a)
        if ch:
            parts.append(ch)
        if a.get("rate"):
            parts.append(_dec(a["rate"] / 1000, 1) + " kHz")
        if parts:
            out.append([tr("Ses"), ", ".join(parts)])
    if m.get("bitrate"):
        out.append([tr("Bit hızı"), _bitrate(m["bitrate"])])
    if m.get("audioCount", 0) > 1:
        out.append([tr("Ses izleri"), str(m["audioCount"])])
    if m.get("subCount"):
        out.append([tr("Altyazılar"), str(m["subCount"])])
    return out


def summary(m):
    """Hızlı Bakış başlığı için kısa satır: süre · çözünürlük · codec."""
    parts = [fmt_duration(m["duration"])] if m.get("duration") else []
    v, a = m.get("video"), m.get("audio")
    if v:
        if v.get("width"):
            parts.append(f"{v['width']} × {v['height']}")
        if v.get("codec"):
            parts.append(_codec(v["codec"]))
    elif a and a.get("codec"):
        parts.append(_codec(a["codec"]))
    return " · ".join(parts)


# ---- yalıtılmış okuma ----
def probe(path):
    """Dosyayı yalıtılmış ffprobe ile okur → parse() sözlüğü; okunamazsa {}."""
    if not available():
        return {}
    try:
        fh = open_regular(path)
    except (OSError, ValueError):
        return {}
    with fh:
        fd = fh.fileno()
        ext = os.path.splitext(path)[1].lower()
        inner = "/in/girdi" + (ext if re.fullmatch(r"\.[a-z0-9]{1,9}", ext) else "")
        cmd = sandbox._base_args() + ["--ro-bind-fd", str(fd), inner, "--chdir", "/tmp",
                                      "ffprobe", "-v", "error", "-protocol_whitelist", "file",
                                      "-print_format", "json", "-show_format", "-show_streams", inner]
        try:
            r = subprocess.run(cmd, pass_fds=(fd,), stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=TIMEOUT, preexec_fn=sandbox._limits)
        except (OSError, subprocess.TimeoutExpired):
            return {}
    if r.returncode != 0 or len(r.stdout) > _OUT_CAP:
        return {}
    try:
        return parse(json.loads(r.stdout.decode(errors="replace")))
    except ValueError:
        return {}


class MediaInfo(QObject):
    """QML'e açılan servis. fetch() önbellekte varsa satırları hemen döndürür; yoksa {} döndürüp arka
    planda okur ve bitince ready(yol) yayar. QML o yolu hâlâ gösteriyorsa fetch()'i yeniden çağırır."""
    ready = Signal(str)

    def __init__(self, probe=probe, enabled=None, parent=None):
        super().__init__(parent)
        self._probe = probe
        self._enabled = available() if enabled is None else enabled
        self._lock = threading.Lock()
        self._cache = {}
        self._pending = None
        self._busy = False

    @Slot(str, str, result="QVariantMap")
    def fetch(self, path, mime):
        if not self._enabled or not path or not is_media(mime):
            return {}
        try:
            st = os.stat(path)
        except (OSError, ValueError):
            return {}
        if not stat.S_ISREG(st.st_mode):
            return {}
        key = (path, st.st_mtime_ns, st.st_size)
        with self._lock:
            m = self._cache.get(key)
            if m is None:
                self._pending = key          # önceki bekleyen istek bayatladı: yerini en yenisi alır
                if not self._busy:
                    self._busy = True
                    threading.Thread(target=self._work, daemon=True).start()
                return {}
        return {"rows": rows(m), "summary": summary(m)} if m else {}

    def _work(self):
        while True:
            with self._lock:
                key, self._pending = self._pending, None
                if key is None or key in self._cache:
                    if key is None:
                        self._busy = False
                        return
                    continue
            try:
                m = self._probe(key[0]) or {}
            except Exception:  # noqa: BLE001  (bozuk bir dosya servisi durdurmasın)
                m = {}
            with self._lock:
                if len(self._cache) >= _CACHE_MAX:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[key] = m
            self.ready.emit(key[0])
