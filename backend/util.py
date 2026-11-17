"""Biçimlendirme ve yol yardımcıları."""
import os
import re
import stat
from datetime import datetime

from PySide6.QtCore import QObject, QStandardPaths, QStorageInfo, Signal
from .i18n import decimal_sep, tr, tr_dyn, tr_noop

AYLAR = [tr_noop("Oca"), tr_noop("Şub"), tr_noop("Mar"), tr_noop("Nis"), tr_noop("May"), tr_noop("Haz"), tr_noop("Tem"), tr_noop("Ağu"), tr_noop("Eyl"), tr_noop("Eki"), tr_noop("Kas"), tr_noop("Ara")]
AYLAR_UZUN = [tr_noop("Ocak"), tr_noop("Şubat"), tr_noop("Mart"), tr_noop("Nisan"), tr_noop("Mayıs"), tr_noop("Haziran"), tr_noop("Temmuz"),
              tr_noop("Ağustos"), tr_noop("Eylül"), tr_noop("Ekim"), tr_noop("Kasım"), tr_noop("Aralık")]

HOME = os.path.expanduser("~")
# sembolik bağ rozeti (Arbor'un çizgi simgesi; QML'e FileOps.linkIcon ile dosya yolu olarak verilir)
LINK_ICON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qml", "icons", "link-arrow.svg")
TRASH_FILES = os.path.join(
    os.environ.get("XDG_DATA_HOME", os.path.join(HOME, ".local", "share")), "Trash", "files")
EXTRA_TRASH_MOUNTS = []
# rclone bulut hesaplarının bağlandığı yer
CLOUD_ROOT = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "arbor-cloud")


def _real_or_abs(path):
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        return os.path.abspath(path)


def all_trash_files_dirs():
    """Ev çöpü ve bağlı/ek disklerdeki var olan `.Trash-<uid>/files` ile `.Trash/<uid>/files` dizinleri.

    İlk eleman her zaman `TRASH_FILES` olur; diğer kökler yalnızca dizin mevcutsa ve gerçek yolu
    daha önce eklenmemişse sırayla listeye girer."""
    out = [TRASH_FILES]
    seen = {_real_or_abs(TRASH_FILES)}
    mounts = []
    try:
        for v in QStorageInfo.mountedVolumes():
            if v.isValid() and v.isReady():
                rp = v.rootPath()
                if rp:
                    mounts.append(rp)
    except Exception:
        pass
    for mp in EXTRA_TRASH_MOUNTS:
        if mp:
            mounts.append(mp)
    env_mounts = os.environ.get("ARBOR_TRASH_MOUNTS", "")
    if env_mounts:
        for mp in env_mounts.split(os.pathsep):
            if mp:
                mounts.append(mp)
    uid = os.getuid()
    for mp in mounts:
        for cand in (
            os.path.join(mp, f".Trash-{uid}", "files"),
            os.path.join(mp, ".Trash", str(uid), "files"),
        ):
            if not os.path.isdir(cand):
                continue
            real = _real_or_abs(cand)
            if real not in seen:
                seen.add(real)
                out.append(cand)
    return out


def is_trash_dir(path):
    """Verilen yol ev çöpü ya da algılanan disk çöplerinden birinin `files` dizini mi?"""
    if not path:
        return False
    ap = os.path.abspath(path)
    if ap == os.path.abspath(TRASH_FILES):
        return True
    rp = _real_or_abs(ap)
    for d in all_trash_files_dirs():
        if ap == os.path.abspath(d) or rp == _real_or_abs(d):
            return True
    return False


def is_sensitive(path):
    """Ev klasöründe gizli bir yolda mı (~/.config, ~/.local, ~/.ssh, ~/.bashrc...) ya da ~/bin içinde mi?
    Buralardaki dosyalar oturum açılışında, bir sonraki terminalde ya da uygulama menüsünden kod çalıştırabilir;
    anahtarlar, parolalar ve tarayıcı verileri de buradadır."""
    try:
        real = os.path.realpath(path)
    except (OSError, ValueError):
        return True
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime and (real == runtime or real.startswith(runtime.rstrip("/") + "/")):
        return True
    rel = os.path.relpath(real, HOME)
    if rel == "." or rel.startswith(".." + os.sep) or rel == "..":
        return False
    parts = rel.split(os.sep)
    return parts[0] == "bin" or any(p.startswith(".") for p in parts)


def is_regular(path):
    """Okunabilecek sıradan bir dosya mı? Adlandırılmış boru (FIFO), aygıt ya da soket açmak sonsuza kadar
    bekletebilir ya da sonsuz veri akıtabilir; arşivden, USB bellekten ya da ağdan böyle dosyalar gelebilir."""
    try:
        return stat.S_ISREG(os.stat(path).st_mode)
    except (OSError, ValueError):
        return False


def open_regular(path, mode="rb", **kw):
    """Yalnızca sıradan dosyayı açar; denetimle açma arasında dosya FIFO'ya çevrilse de beklemez."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(tr("sıradan bir dosya değil: %1", path))
        os.set_blocking(fd, True)
        return os.fdopen(fd, mode, **kw)
    except BaseException:
        os.close(fd)
        raise


# Ekranda görünüşü değiştiren denetim karakterleri: yön değiştirme ("‮fdp.exe" → "exe.pdf"), satır sonu, sekme…
_CONTROL_RE = re.compile("[\x00-\x1f\x7f\u200e\u200f\u202a-\u202e\u2066-\u2069\u061c]")


def display_label(name, limit=80):
    """Dosya adının gösterilen biçimi: denetim karakterleri görünür işarete çevrilir, çok uzun adlar
    ortadan kısaltılır ki gerçek uzantı her zaman görünsün ("fatura.pdf      …      .sh")."""
    shown = _CONTROL_RE.sub("\ufffd", name)
    shown = re.sub(r"\s{3,}", lambda m: "\u2423" * min(len(m.group(0)), 3), shown)
    if len(shown) > limit:
        stem, dot, ext = shown.rpartition(".")
        tail = ("." + ext) if dot and 0 < len(ext) <= 12 else shown[-12:]
        shown = shown[:limit - len(tail) - 1] + "…" + tail
    return shown


def fmt_size(n):
    if n is None or n < 0:
        return ""
    if n < 1024:
        return f"{n} B"
    x = float(n)
    for unit in ("KB", "MB", "GB", "TB", "PB"):
        x /= 1024.0
        if x < 1024 or unit == "PB":
            s = f"{x:.1f}" if x < 100 else f"{x:.0f}"
            return s.replace(".", decimal_sep()) + " " + unit
    return ""


DATE_FORMATS = ("relative", "short", "iso")
_date_format = "relative"


class _Bus(QObject):
    """Ayarlar penceresinden değişen biçimleri, açık klasör modellerine duyurur."""
    dateFormatChanged = Signal()


bus = _Bus()


def date_format():
    return _date_format


def set_date_format(name):
    global _date_format
    name = name if name in DATE_FORMATS else "relative"
    if name != _date_format:
        _date_format = name
        bus.dateFormatChanged.emit()


def fmt_time(ts):
    if not ts:
        return ""
    d = datetime.fromtimestamp(ts)
    if _date_format == "iso":
        return f"{d:%Y-%m-%d %H:%M}"
    if _date_format == "short":
        return f"{d.day} {tr_dyn(AYLAR[d.month - 1])} {d.year} {d:%H:%M}"
    now = datetime.now()
    days = (now.date() - d.date()).days
    if days == 0:
        return tr("Bugün %1", d.strftime("%H:%M"))
    if days == 1:
        return tr("Dün %1", d.strftime("%H:%M"))
    if d.year == now.year:
        return f"{d.day} {tr_dyn(AYLAR[d.month - 1])} {d:%H:%M}"
    return f"{d.day} {tr_dyn(AYLAR[d.month - 1])} {d.year}"


def fmt_time_long(ts):
    if not ts:
        return ""
    d = datetime.fromtimestamp(ts)
    return f"{d.day} {tr_dyn(AYLAR_UZUN[d.month - 1])} {d.year}, {d:%H:%M}"


_I_TABLE = str.maketrans({"İ": "i", "I": "i", "ı": "i"})


def fold(s):
    """Türkçe dostu karşılaştırma: i/ı/İ/I aynı sayılır, sonra küçük harfe çevrilir."""
    return s.translate(_I_TABLE).casefold().replace("i\u0307", "i")


def fold_regex(s):
    """ripgrep için: harfleri olduğu gibi kaçırır, i ailesini tek sınıfa çevirir."""
    out = []
    for ch in s:
        out.append("[iıIİ]" if ch in "iıIİ" else re.escape(ch))
    return "".join(out)


_num = re.compile(r"(\d+)")


def natural_key(s):
    # re.split her zaman metin/sayı/metin... sırasıyla döner, tipler hizalı kalır
    return [int(t) if i % 2 else t.casefold() for i, t in enumerate(_num.split(s))]


def _std(loc):
    p = QStandardPaths.writableLocation(loc)
    return p if p and p != HOME else None


L = QStandardPaths.StandardLocation
SPECIAL_DIRS = {}
_SPECIALS = [
    (L.DesktopLocation, "desktop", tr_noop("Masaüstü")),
    (L.DocumentsLocation, "documents", tr_noop("Belgeler")),
    (L.DownloadLocation, "downloads", tr_noop("İndirilenler")),
    (L.PicturesLocation, "pictures", tr_noop("Resimler")),
    (L.MusicLocation, "music", tr_noop("Müzik")),
    (L.MoviesLocation, "videos", tr_noop("Videolar")),
]
if hasattr(L, "TemplatesLocation"):
    _SPECIALS.append((L.TemplatesLocation, "templates", tr_noop("Şablonlar")))
if hasattr(L, "PublicShareLocation"):
    _SPECIALS.append((L.PublicShareLocation, "public", tr_noop("Genel")))
for _loc, _kind, _label in _SPECIALS:
    _p = _std(_loc)
    if _p:
        SPECIAL_DIRS[_p] = (_kind, _label)


def special_icon(path):
    """Klasör simgesi adı: Arbor'un çizgi klasörü, türüne göre işaret, varsa kullanıcının rengi."""
    from .foldericons import COLORS, PREFIX, folder_color, folder_glyph
    if path == TRASH_FILES:
        return "arbor-folder:trash:|user-trash"
    if path == HOME:
        kind = "home"
    elif path in SPECIAL_DIRS:
        kind = SPECIAL_DIRS[path][0]
    elif os.path.basename(path) == ".git":
        kind = "git"
    else:
        kind = folder_glyph(path)
    color = COLORS.get(folder_color(path), "")
    return f"{PREFIX}{kind}:{color}|folder"


KIOFUSE_RE = re.compile(r"^(/run/user/\d+/kio-fuse-[^/]+)/([^/]+)/([^/]+)")


def remote_root(path):
    """kio-fuse ile bağlanmış bir yolsa (kök yol, "protokol://sunucu") döndürür."""
    m = KIOFUSE_RE.match(path or "")
    if not m:
        return None
    return m.group(0), f"{m.group(2)}://{m.group(3)}"


def display_name(path):
    if not path:
        return ""
    rr = remote_root(path)
    if rr and path.rstrip("/") == rr[0]:
        return rr[1].split("://", 1)[1]
    if path == HOME:
        return tr("Ev")
    if path == "/":
        return tr("Sistem")
    if path == TRASH_FILES:
        return tr("Çöp")
    hit = SPECIAL_DIRS.get(path)
    if hit and hit[1]:
        return tr_dyn(hit[1])
    return os.path.basename(path.rstrip("/")) or path


def unique_path(dest_dir, name):
    cand = os.path.join(dest_dir, name)
    if not os.path.lexists(cand):
        return cand
    if os.path.isdir(cand) or name.startswith(".") and name.count(".") == 1:
        stem, ext = name, ""
    else:
        stem, ext = os.path.splitext(name)
        if stem.endswith(".tar"):
            stem, ext = stem[:-4], ".tar" + ext
    m = re.match(r"^(.*) \((\d+)\)$", stem)
    if m:
        stem, n = m.group(1), int(m.group(2)) + 1
    else:
        n = 2
    while True:
        cand = os.path.join(dest_dir, f"{stem} ({n}){ext}")
        if not os.path.lexists(cand):
            return cand
        n += 1
