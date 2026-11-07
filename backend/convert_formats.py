"""Dönüştür menüsünün biçim tabloları, seçenekleri ve araç komutları.

Yalıtım, girdi/çıktı denetimi ve sınırlar convert.py'dedir; burada yalnızca hangi biçimin hangi araçla,
hangi ayarlarla üretileceği tanımlanır. Yeni biçim eklerken araca hiçbir zaman dosya adı ya da kullanıcının
yazdığı metin geçirilmez: girdi her zaman /in/girdi-N.<uzantı>, çıktı /out altındaki sabit bir addır.
Seçenekler yalnızca aşağıdaki sabit kümelerden seçilmiş değerlerdir (clean_options).
"""
import re
import shutil
import subprocess
from .i18n import tr, tr_noop

MAX_PAGES = 300                       # PDF → resim en çok bu kadar sayfa
MAX_MERGE = 200                       # tek PDF'te en çok bu kadar dosya

# girdi uzantısı → (tür, hedef biçimler). "-small" ile biten hedefler aynı biçimin küçültülmüş hâlidir.
KINDS = {
    "doc": ({"doc", "docx", "odt", "rtf", "txt", "md", "html", "htm", "wpd", "fodt"},
            ["pdf", "docx", "odt", "rtf", "txt", "html"]),
    "sheet": ({"xls", "xlsx", "ods", "csv", "fods"}, ["pdf", "xlsx", "ods", "csv"]),
    "slide": ({"ppt", "pptx", "odp", "fodp"}, ["pdf", "pptx", "odp"]),
    "pdf": ({"pdf"}, ["pdf-small", "docx", "odt", "txt", "png", "jpg"]),
    "image": ({"png", "jpg", "jpeg", "webp", "bmp", "gif", "tif", "tiff", "avif", "heic", "heif", "ico", "svg", "jxl"},
              ["png", "jpg", "webp", "avif", "tiff", "bmp", "ico", "pdf", "mp4", "webm"]),
    "audio": ({"mp3", "wav", "flac", "ogg", "oga", "opus", "m4a", "aac", "wma"},
              ["mp3", "m4a", "ogg", "opus", "flac", "wav"]),
    "video": ({"mp4", "mkv", "webm", "avi", "mov", "wmv", "flv", "m4v", "mpg", "mpeg", "3gp"},
              ["mp4-small", "mp4", "mkv", "webm", "mov", "gif", "mp3"]),
}
_EXT_KIND = {e: k for k, (exts, _t) in KINDS.items() for e in exts}
# aynı biçimin başka adları: "jpeg" dosyasına "jpg" önerilmez
_SAME = {"jpeg": "jpg", "tif": "tiff", "htm": "html", "heif": "heic", "oga": "ogg"}

LABELS = {
    "pdf": tr_noop("PDF"), "docx": tr_noop("Word (.docx)"), "odt": tr_noop("OpenDocument metin (.odt)"), "rtf": tr_noop("Zengin metin (.rtf)"),
    "txt": tr_noop("Düz metin (.txt)"), "html": tr_noop("Web sayfası (.html)"), "xlsx": tr_noop("Excel (.xlsx)"),
    "ods": tr_noop("OpenDocument tablo (.ods)"), "csv": tr_noop("CSV (UTF-8)"), "pptx": tr_noop("PowerPoint (.pptx)"),
    "odp": tr_noop("OpenDocument sunu (.odp)"), "png": tr_noop("PNG"), "jpg": tr_noop("JPEG"), "webp": tr_noop("WebP"), "avif": tr_noop("AVIF"),
    "tiff": tr_noop("TIFF"), "bmp": tr_noop("BMP"), "ico": tr_noop("Simge (.ico)"), "mp3": tr_noop("MP3"), "m4a": tr_noop("AAC (.m4a)"),
    "ogg": tr_noop("Ogg Vorbis"), "opus": tr_noop("Opus"), "flac": tr_noop("FLAC (kayıpsız)"), "wav": tr_noop("WAV (sıkıştırmasız)"),
    "mp4": tr_noop("MP4 (H.264)"), "mkv": tr_noop("MKV (yeniden kodlamadan)"), "webm": tr_noop("WebM (VP9)"), "mov": tr_noop("QuickTime (.mov)"),
    "gif": tr_noop("Hareketli GIF"), "pdf-small": tr_noop("Küçültülmüş PDF"), "mp4-small": tr_noop("Küçültülmüş MP4 (720p)"),
}

# ---- seçenekler ----
SIZES = (0, 3840, 2560, 1920, 1280, 800)       # en uzun kenar, 0 = özgün boyut
QUALITIES = ("low", "medium", "high")
_IMG_Q = {"low": 70, "medium": 85, "high": 95}
_X264_CRF = {"low": 30, "medium": 23, "high": 18}
_VP9_CRF = {"low": 40, "medium": 33, "high": 26}
_AAC = {"low": "128k", "medium": "160k", "high": "256k"}
_GS = {"low": "/screen", "medium": "/ebook", "high": "/printer"}


def clean_options(raw):
    """QML'den gelen seçenekleri sabit kümelere indirger; tanımadığı her şeyi varsayılana çevirir."""
    raw = raw or {}
    o = {"size": 0, "quality": "medium", "first": 1, "last": MAX_PAGES}
    try:
        if int(raw.get("size", 0)) in SIZES:
            o["size"] = int(raw.get("size", 0))
    except (TypeError, ValueError):
        pass
    if raw.get("quality") in QUALITIES:
        o["quality"] = raw["quality"]
    try:
        first = max(1, min(100000, int(raw.get("first", 1))))
        last = max(first, min(100000, int(raw.get("last", first + MAX_PAGES - 1))))
        o["first"], o["last"] = first, min(last, first + MAX_PAGES - 1)
    except (TypeError, ValueError):
        pass
    return o


def options_for(kind, fmt):
    """Bu dönüşümde anlamı olan seçenekler (pencere yalnızca bunları gösterir)."""
    if kind == "pdf" and fmt in ("png", "jpg"):
        return ["size", "quality", "pages"] if fmt == "jpg" else ["size", "pages"]
    if kind == "pdf" and fmt == "pdf-small":
        return ["quality"]
    if kind == "image" and fmt in ("mp4", "webm"):
        return ["size", "quality"]
    if kind == "image":
        return ["size", "quality"] if fmt in ("jpg", "webp", "avif") else (["size"] if fmt != "ico" else [])
    if kind == "video":
        if fmt == "mkv":
            return []
        if fmt == "mp3":
            return ["quality"]
        if fmt == "gif":
            return ["size"]
        return ["size", "quality"] if fmt != "mp4-small" else []
    if kind == "audio":
        return ["quality"] if fmt not in ("flac", "wav") else []
    return []


# ---- araç desteği ----
# ImageMagick'e girdi biçimi açıkça söylenir: içerik başka bir biçim gibi davranıp (MSL, MVG, PS, "text:")
# beklenmedik bir çözücüyü devreye sokamaz
IM_CODER = {"png": "PNG", "jpg": "JPEG", "jpeg": "JPEG", "webp": "WEBP", "bmp": "BMP", "gif": "GIF",
            "tif": "TIFF", "tiff": "TIFF", "avif": "AVIF", "heic": "HEIC", "heif": "HEIC", "ico": "ICO",
            "svg": "SVG", "jxl": "JXL"}
# ImageMagick bir biçimi okuyamıyor ya da yazamıyorsa ffmpeg'in resim çözücüleri yedek yoldur
_FF_IMG_IN = {"gif", "avif", "png", "jpg", "jpeg", "webp", "bmp"}
_FF_IMG_OUT = {"png": "png", "jpg": "mjpeg", "webp": "libwebp", "bmp": "bmp", "avif": "libaom-av1"}

_IM_MODES = None
_FF_ENCODERS = None


def _im_modes():
    """ImageMagick'in bu sistemde okuyup yazabildiği biçimler ({"PNG": "rw+"}); kuruluma göre değişir."""
    global _IM_MODES
    if _IM_MODES is None:
        _IM_MODES = {}
        try:
            r = subprocess.run(["magick", "-list", "format"], capture_output=True, text=True, timeout=10,
                               stdin=subprocess.DEVNULL)
            for line in r.stdout.splitlines():
                m = re.match(r"^\s*(\w+)\*?\s+\w+\s+([r-][w-][+-])", line)
                if m:
                    _IM_MODES[m[1].upper()] = m[2]
        except (OSError, subprocess.TimeoutExpired):
            pass
    return _IM_MODES


def _ff_encoders():
    global _FF_ENCODERS
    if _FF_ENCODERS is None:
        _FF_ENCODERS = set()
        try:
            r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True,
                               timeout=10, stdin=subprocess.DEVNULL)
            for line in r.stdout.splitlines():
                m = re.match(r"^\s[VAS][\w.]{5}\s+(\S+)", line)
                if m:
                    _FF_ENCODERS.add(m[1])
        except (OSError, subprocess.TimeoutExpired):
            pass
    return _FF_ENCODERS


def _im_can(src_ext, fmt):
    modes = _im_modes()
    out = "JPEG" if fmt == "jpg" else fmt.upper()
    return "r" in modes.get(IM_CODER.get(src_ext, ""), "") and "w" in modes.get(out, "")


def image_tool(src_ext, fmt):
    """Bir resim dönüşümünü hangi araç yapar: "im" (ImageMagick), "ff" (ffmpeg) ya da None."""
    if fmt in ("mp4", "webm"):
        return "ff" if src_ext == "gif" and shutil.which("ffmpeg") else None
    if _im_can(src_ext, fmt):
        return "im"
    if src_ext in _FF_IMG_IN and _FF_IMG_OUT.get(fmt) in _ff_encoders():
        return "ff"
    return None


def ext_of(path):
    name = path.rsplit("/", 1)[-1].lower()
    return name.rsplit(".", 1)[1] if "." in name else ""


def kind_of(path):
    return _EXT_KIND.get(ext_of(path))


def out_ext(fmt):
    return fmt.split("-", 1)[0]


def is_media(kind, fmt):
    """ffmpeg ile ses/video kodlaması mı (uzun sürebilir, daha geniş sınırlar)?"""
    return kind in ("audio", "video") or (kind == "image" and fmt in ("mp4", "webm"))


def targets(path):
    """Tek bir dosya için önerilecek hedefler (sırasıyla)."""
    kind, src = kind_of(path), ext_of(path)
    if kind is None:
        return []
    own = _SAME.get(src, src)
    out = []
    for f in KINDS[kind][1]:
        if f == own or (f == "pdf-small" and kind != "pdf"):
            continue
        if kind == "image" and not image_tool(src, f):
            continue
        out.append(f)
    return out


def merge_kind(paths):
    """Seçilenler tek PDF'te birleştirilebilir mi: "image", "pdf" ya da None."""
    if not 2 <= len(paths) <= MAX_MERGE:
        return None
    kinds = {kind_of(p) for p in paths}
    if kinds == {"pdf"} and shutil.which("pdfunite"):
        return "pdf"
    if kinds == {"image"} and all(_im_can(ext_of(p), "pdf") for p in paths):
        return "image"
    return None


def output_name(stem, fmt):
    if fmt == "pdf-small" or fmt == "mp4-small":
        return tr("%1 (küçük).%2", stem, out_ext(fmt))
    return f"{stem}.{fmt}"


def pages_folder(stem, fmt):
    return tr("%1 (%2 sayfalar)", stem, fmt.upper())


# ---- komutlar ----
def _fit(size):
    """Görüntüyü en uzun kenarı size olacak biçimde küçültür (büyütmez), çift boyut korunur."""
    return (f"scale=w='if(gte(iw,ih),min({size},iw),-2)':h='if(gte(iw,ih),-2,min({size},ih))'"
            ":flags=lanczos")


def _ffmpeg(inner_in, threads, tail, out):
    return ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-progress", "pipe:1", "-nostats",
            "-protocol_whitelist", "file", "-threads", threads, "-i", inner_in, "-map_metadata", "0",
            "-threads", threads] + tail + ["-y", out]


def _video_tail(fmt, o):
    size = 1280 if fmt == "mp4-small" else o["size"]
    q = "low" if fmt == "mp4-small" else o["quality"]
    vf = ["-vf", _fit(size)] if size else ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2"]
    if fmt in ("mp4", "mp4-small", "mov"):
        tail = vf + ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(_X264_CRF[q]), "-pix_fmt", "yuv420p",
                     "-c:a", "aac", "-b:a", _AAC[q]]
        return tail + (["-movflags", "+faststart"] if fmt != "mov" else [])
    if fmt == "webm":
        return vf + ["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", str(_VP9_CRF[q]), "-deadline", "realtime",
                     "-cpu-used", "8", "-row-mt", "1", "-c:a", "libopus", "-b:a", "128k"]
    if fmt == "mkv":
        return ["-map", "0", "-c", "copy"]
    if fmt == "gif":
        size = o["size"] or 640
        return ["-an", "-vf", f"fps=12,{_fit(size)},split[a][b];[a]palettegen[p];[b][p]paletteuse"]
    return _audio_tail(fmt, o)


def _audio_tail(fmt, o):
    q = o["quality"]
    return {
        "mp3": ["-vn", "-c:a", "libmp3lame", "-q:a", {"low": "6", "medium": "2", "high": "0"}[q]],
        "m4a": ["-vn", "-c:a", "aac", "-b:a", {"low": "128k", "medium": "192k", "high": "256k"}[q]],
        "ogg": ["-vn", "-c:a", "libvorbis", "-q:a", {"low": "3", "medium": "5", "high": "8"}[q]],
        "opus": ["-vn", "-c:a", "libopus", "-b:a", {"low": "64k", "medium": "128k", "high": "192k"}[q]],
        "flac": ["-vn", "-c:a", "flac"],
        "wav": ["-vn", "-c:a", "pcm_s16le"],
    }[fmt]


# LibreOffice'in çıktı süzgeçleri
_LO_FILTER = {"txt": "txt:Text (encoded):UTF8", "csv": "csv:Text - txt - csv (StarCalc):44,34,76",
              "html": "html:XHTML Writer File:UTF8"}


def plan(kind, src_ext, fmt, inner_in, opts, threads):
    """Tek dosyalık dönüşümün komutu. Döner: cmd, expect (beklenen çıktı adı ya da sayfa deseni),
    progress ("ffmpeg", "pages" ya da None = süre bilinmiyor)."""
    o = opts
    if kind in ("doc", "sheet", "slide") or (kind == "pdf" and fmt in ("docx", "odt")):
        cmd = ["soffice", "--headless", "--norestore", "--nolockcheck", "--nodefault", "--nologo",
               "-env:UserInstallation=file:///tmp/lo"]
        if kind == "pdf":
            cmd.append("--infilter=writer_pdf_import")
        stem = inner_in.rsplit("/", 1)[1].rsplit(".", 1)[0]
        cmd += ["--convert-to", _LO_FILTER.get(fmt, fmt), "--outdir", "/out", inner_in]
        return cmd, f"{stem}.{fmt}", None
    if kind == "pdf" and fmt == "txt":
        return ["pdftotext", "-enc", "UTF-8", inner_in, "/out/cikti.txt"], "cikti.txt", None
    if kind == "pdf" and fmt == "pdf-small":
        return ["gs", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dQUIET", "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5",
                f"-dPDFSETTINGS={_GS[o['quality']]}", "-sOutputFile=/out/cikti.pdf", inner_in], "cikti.pdf", None
    if kind == "pdf":
        dev = ["-png"] if fmt == "png" else ["-jpeg", "-jpegopt", f"quality={_IMG_Q[o['quality']]}"]
        cmd = ["pdftoppm"] + dev + ["-scale-to", str(o["size"] or 2000), "-f", str(o["first"]), "-l", str(o["last"]),
                                    inner_in, "/out/sayfa"]
        return cmd, re.compile(r"^sayfa-\d+\." + ("png" if fmt == "png" else "jpg") + "$"), "pages"
    if kind == "image" and image_tool(src_ext, fmt) == "ff":
        if fmt in ("mp4", "webm"):
            return _ffmpeg(inner_in, threads, _video_tail(fmt, o), "/out/cikti." + fmt), "cikti." + fmt, "ffmpeg"
        tail = ["-frames:v", "1"] + (["-vf", _fit(o["size"])] if o["size"] else []) + ["-c:v", _FF_IMG_OUT[fmt]]
        if fmt == "jpg":
            tail += ["-q:v", {"low": "6", "medium": "3", "high": "2"}[o["quality"]]]
        elif fmt == "webp":
            tail += ["-quality", str(_IMG_Q[o["quality"]])]
        elif fmt == "avif":
            tail += ["-still-picture", "1", "-crf", {"low": "40", "medium": "30", "high": "20"}[o["quality"]]]
        return _ffmpeg(inner_in, threads, tail + ["-f", "image2"], "/out/cikti." + fmt), "cikti." + fmt, None
    if kind == "image":
        frame = "" if fmt == "pdf" else "[0]"
        cmd = _magick() + [f"{IM_CODER[src_ext]}:{inner_in}{frame}", "-auto-orient"]
        if o["size"]:
            cmd += ["-resize", f"{o['size']}x{o['size']}>"]
        if fmt == "ico":
            cmd += ["-resize", "256x256>"]
        if fmt == "jpg":
            cmd += ["-background", "white", "-alpha", "remove"]
        if fmt in ("jpg", "webp", "avif"):
            cmd += ["-quality", str(_IMG_Q[o["quality"]])]
        return cmd + [f"{'JPEG' if fmt == 'jpg' else fmt.upper()}:/out/cikti.{fmt}"], "cikti." + fmt, None
    # ses ve video
    return _ffmpeg(inner_in, threads, _video_tail(fmt, o), "/out/cikti." + out_ext(fmt)), \
        "cikti." + out_ext(fmt), "ffmpeg"


def _magick():
    return ["magick", "-limit", "memory", "1GiB", "-limit", "map", "2GiB", "-limit", "disk", "1GiB",
            "-limit", "area", "256MP", "-limit", "width", "65000", "-limit", "height", "65000",
            "-limit", "time", "120"]


def merge_plan(kind, inner_ins):
    """Birden çok dosyayı tek PDF'te birleştirme komutu."""
    if kind == "pdf":
        return ["pdfunite"] + inner_ins + ["/out/cikti.pdf"], "cikti.pdf", None
    cmd = _magick()
    for p in inner_ins:
        cmd.append(f"{IM_CODER[ext_of(p)]}:{p}[0]")
    return cmd + ["-auto-orient", "PDF:/out/cikti.pdf"], "cikti.pdf", None
