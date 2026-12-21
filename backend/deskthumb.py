"""Masaüstü küçük resimleyicisi: Plasma (KIO) klasör önizlemesi istediğinde Arbor'un cam klasörünü, içeriği camın
arkasında olacak biçimde çizer. Freedesktop .thumbnailer olarak kurulur (install.sh):

    Exec=python3 <arbor>/deskthumb.py %i %o %s

KIO sonucu kendi önbelleğine (~/.cache/thumbnails) yazar ve klasörün mtime'ı değişene kadar yeniden sormaz. Bu
yüzden üretilen her klasör bir deftere yazılır; Arbor'da renk/işaret ya da tema değişince systemfolders.py o
klasörlerin önbellek resimlerini siler ve masaüstüne yeniden çizmesini söyler.
"""
import hashlib
import os

from PySide6.QtCore import QSettings, QUrl

THUMBNAILER_ID = "arbor-folder"
TIERS = (128, 256, 512, 1024)  # freedesktop önbellek katmanları: normal, large, x-large, xx-large
TIER_DIRS = ("normal", "large", "x-large", "xx-large")


def cache_home():
    return os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")


def ledger_path():
    return os.path.join(cache_home(), "arbor", "deskthumbs")


def tier_size(requested):
    """İstenen boyu kapsayan önbellek katmanı. KIO resmi istenen boyda saklar; küçük bir istek (masaüstü 32 px)
    önbelleğe minik resim bırakırsa sonraki büyük istek de onu kullanır. Hep katman boyunda çizilir, KIO küçültür."""
    for t in TIERS:
        if requested <= t:
            return t
    return TIERS[-1]


def uri_of(path):
    return QUrl.fromLocalFile(path).toString(QUrl.FullyEncoded)


def cache_files(path):
    """KIO'nun bu klasör için tutabileceği önbellek resimleri (freedesktop: md5(URI).png, her katmanda)."""
    name = hashlib.md5(uri_of(path).encode()).hexdigest() + ".png"
    root = os.path.join(cache_home(), "thumbnails")
    return [os.path.join(root, d, name) for d in TIER_DIRS]


def _record(path):
    f = ledger_path()
    try:
        with open(f, encoding="utf-8") as fh:
            if path + "\n" in fh.read():
                return
    except OSError:
        pass
    try:
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "a", encoding="utf-8") as fh:
            fh.write(path + "\n")
    except OSError:
        pass


def read_ledger():
    try:
        with open(ledger_path(), encoding="utf-8") as fh:
            return [line.rstrip("\n") for line in fh if line.strip()]
    except OSError:
        return []


def clear_ledger():
    try:
        os.remove(ledger_path())
    except OSError:
        pass


def render(path, requested):
    """Klasörün masaüstü resmi (QImage) ya da çizilemiyorsa None."""
    from . import design, glassfolder, providers
    from .foldercontent import pick
    from .foldericons import parse_name
    from .glassfolder import EMPTY
    from .prefs import THEMES
    from .util import special_icon
    if not os.path.isdir(path):
        return None
    settings = QSettings("Arbor", "arbor")
    theme = str(settings.value("prefs/theme", "grafit"))
    theme = theme if theme in THEMES else "grafit"
    # Arbor açık olmayabilir: çizicinin baktığı tema bilgisini ayarlardan kur
    design._theme = theme
    design._dark = theme != "sut"
    glyph, color = parse_name(special_icon(path).split("|")[0])
    content = pick(path) if settings.value("prefs/showFolderContents", True, bool) else EMPTY
    return glassfolder.render(tier_size(requested), theme, glyph, providers._glass_color(color), content)


def main(argv):
    if len(argv) < 3:
        return 2
    src, out = argv[0], argv[1]
    try:
        requested = int(argv[2])
    except ValueError:
        requested = 256
    if src.startswith("file:"):
        src = QUrl(src).toLocalFile()
    src = os.path.abspath(src)
    img = render(src, requested)
    if img is None or not img.save(out, "PNG"):
        return 1
    _record(src)
    return 0
