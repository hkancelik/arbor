"""Klasör simgesi adları, klasör renkleri ve iç işaretler (çizim backend/glassfolder.py'de).

Simge adları "arbor-folder:<işaret>:<renk>" biçimindedir; renk boşsa temanın cam malzemesi, doluysa o
renkte cam klasör çizilir. Renkler Dolphin'in yaptığı gibi klasördeki .directory dosyasında
Icon=folder-<renk> olarak saklanır; iç işaret ArborGlyph= ile seçilir.
"""
import configparser
import os

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from . import design
from .util import open_regular
from .i18n import tr_noop

PREFIX = "arbor-folder:"

# Dolphin/Breeze klasör rengi adları → Arbor paleti
COLORS = {
    "red": "#E5534B", "orange": "#E8913A", "yellow": "#D9B53B", "green": "#4FB477",
    "cyan": "#3FA7C9", "blue": "#5B7FE6", "violet": "#9B6BDA", "magenta": "#D466A6",
    "brown": "#A87A55", "grey": "#8B929E",
}
COLOR_LABELS = {
    "red": tr_noop("Kırmızı"), "orange": tr_noop("Turuncu"), "yellow": tr_noop("Sarı"), "green": tr_noop("Yeşil"), "cyan": tr_noop("Camgöbeği"),
    "blue": tr_noop("Mavi"), "violet": tr_noop("Mor"), "magenta": tr_noop("Pembe"), "brown": tr_noop("Kahverengi"), "grey": tr_noop("Gri"),
}

GLYPHS = {
    "": "",
    "home": '<path d="M24 38.5l8-7 8 7V46H24z"/>',
    "desktop": '<rect x="22" y="29" width="20" height="13" rx="2"/><path d="M28 47h8M32 42v5"/>',
    "documents": '<path d="M26 28h8l5 5v13H26z"/><path d="M29 37h7M29 41h7"/>',
    "downloads": '<path d="M32 28v12M26.5 35l5.5 5.5 5.5-5.5"/><path d="M24 46h16"/>',
    "pictures": '<rect x="22" y="29" width="20" height="16" rx="2"/><path d="M24 43l6-6 4 4 3-3 4 5"/>',
    "music": '<path d="M28.5 44V31l10.5-2v12"/><circle cx="26.2" cy="44" r="2.4"/><circle cx="36.7" cy="41" r="2.4"/>',
    "videos": '<rect x="22" y="29" width="20" height="16" rx="2"/><path d="M30 33v8l6-4z"/>',
    "templates": '<rect x="23" y="29" width="18" height="16" rx="2" stroke-dasharray="3 3"/>',
    "public": '<circle cx="32" cy="37" r="8"/><path d="M24 37h16M32 29c3 3 3 13 0 16M32 29c-3 3-3 13 0 16"/>',
    "git": '<circle cx="27" cy="31" r="2.5"/><circle cx="27" cy="45" r="2.5"/><circle cx="38" cy="35" r="2.5"/><path d="M27 33.5v9M38 37.5c0 4-11 3-11 5"/>',
    "code": '<path d="M26 31.5L20.5 37.5L26 43.5M38 31.5L43.5 37.5L38 43.5M34.5 29.5L29.5 45.5"/>',
    "arbor": ('<path d="M32 48V36M32 43c1-5 5-7 10-7"/>'
              '<g stroke="#5FBF86" fill="#5FBF86" fill-opacity=".85" stroke-width="2">'
              '<path d="M32 36c-5 0-8-3-8-7 5 0 8 3 8 7z"/>'
              '<path d="M32 35c-3-3-3-7 0-10 3 3 3 7 0 10z"/>'
              '<path d="M42 36c0-4 2-6 6-6 0 4-2 6-6 6z"/></g>'),
    "trash": '<path d="M23.5 31h17M29 31v-2.6h6V31M25.6 31l1.3 14.2h10.2l1.3-14.2M30 35v6.5M34 35v6.5"/>',
    # KIO "Yeni Klasör Oluştur" penceresinin işaretleri (bkz. EMBLEMS)
    "bookmark": '<path d="M32 28.5l2.7 5.6 6.1.8-4.5 4.2 1.1 6.1L32 42.3l-5.4 2.9 1.1-6.1-4.5-4.2 6.1-.8z"/>',
    "cloud": '<path d="M27 44.5h11.5a4.8 4.8 0 0 0 .7-9.6 7 7 0 0 0-13.3 1.8A3.9 3.9 0 0 0 27 44.5z"/>',
    "games": ('<path d="M26 32h12a4.5 4.5 0 0 1 4.4 3.7l.9 5.2a2.5 2.5 0 0 1-4.3 2.1L36.6 40h-9.2L25 43a2.5 2.5 0 0 1-4.3-2.1'
              'l.9-5.2A4.5 4.5 0 0 1 26 32z"/><path d="M27 34.8v3.6M25.2 36.6h3.6M36.5 35.6h.01M38.5 37.6h.01"/>'),
    "mail": ('<circle cx="32" cy="37.5" r="3.4"/>'
             '<path d="M35.4 34.2v4.6c0 2 2.6 2.6 3.7.8 1.6-2.7 1-7.2-2.2-9.3-3.8-2.5-9.2-1-10.9 3.2-1.7 4.1.6 8.8 5 9.6 1.5.3 3 0 4.3-.6"/>'),
    "print": '<path d="M27 33v-4.5h10V33"/><rect x="22.5" y="33" width="19" height="8" rx="2"/><path d="M27 38.5h10v7.5H27z"/>',
    "archive": '<rect x="22.5" y="29" width="19" height="5.5" rx="1.2"/><path d="M24.3 34.5v10.5h15.4V34.5M29.5 38.5h5"/>',
    "temp": '<circle cx="32" cy="37.5" r="8.5"/><path d="M32 32.5v5l3.4 2.2"/>',
    "important": '<circle cx="32" cy="37.5" r="8.5"/><path d="M32 32.8v5.6M32 42.2h.01"/>',
}

# KIO/Dolphin'in .directory Icon= değerine yazdığı işaretli klasör adları → Arbor işareti
EMBLEMS = {
    "folder-bookmark": "bookmark", "folder-cloud": "cloud", "folder-development": "code", "folder-games": "games",
    "folder-mail": "mail", "folder-music": "music", "folder-print": "print", "folder-tar": "archive",
    "folder-temp": "temp", "folder-important": "important",
}
EMBLEM_LABELS = {
    "bookmark": tr_noop("Yer imi"), "cloud": tr_noop("Bulut"), "code": tr_noop("Geliştirme"), "games": tr_noop("Oyunlar"),
    "mail": tr_noop("Posta"), "music": tr_noop("Müzik"), "print": tr_noop("Yazdırma"), "archive": tr_noop("Arşiv"),
    "temp": tr_noop("Geçici"), "important": tr_noop("Önemli"),
}
GLYPH_TO_EMBLEM = {v: k for k, v in EMBLEMS.items()}

# kenar çubuğunda eskiden kaydedilmiş Breeze klasör adları → Arbor'un kendi cam klasörü
LEGACY_NAMES = {
    "folder": "", "user-home": "home", "folder-documents": "documents", "folder-pictures": "pictures",
    "folder-music": "music", "folder-videos": "videos", "folder-download": "downloads",
    "folder-development": "code", "folder-favorites": "arbor",
}


def migrate_name(name):
    """Kayıtlı bir simge adındaki eski Breeze klasör adlarını arbor-folder:<işaret>: adına çevirir (özgün ad yedek kalır)."""
    out = []
    for part in name.split("|"):
        if part in LEGACY_NAMES:
            out.append(f"{PREFIX}{LEGACY_NAMES[part]}:")
        out.append(part)
    return "|".join(dict.fromkeys(out))


_DIRECTORY_CACHE = {}


def is_dark():
    return design.is_dark()


def line_color():
    # nötr çizgi: temanın ikincil metni, sistem mavisi değil
    return "#C6C6CA" if is_dark() else "#3B3B40"


# Arbor'un kendi çizgi simgeleri (qml/icons): çizgi rengi "currentColor", çizerken temanın çizgi rengi konur
ICON_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qml", "icons")


def own_line_svg(path):
    """qml/icons altındaki .svg ise temaya boyanmış SVG metni, değilse None (sistem/kullanıcı simgesi)."""
    if os.path.dirname(os.path.realpath(path)) != os.path.realpath(ICON_DIR) or not path.endswith(".svg"):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().replace("currentColor", line_color())
    except OSError:
        return None


def render_svg(svg, size):
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, size, size))
    p.end()
    return img


def parse_name(name):
    """'arbor-folder:pictures:#E3B341' → ('pictures', '#E3B341')"""
    parts = name[len(PREFIX):].split(":")
    return (parts[0] if parts else ""), (parts[1] if len(parts) > 1 else "")


def folder_color(path):
    """Klasörün .directory dosyasındaki Icon=folder-<renk> değerinden renk adı."""
    f = os.path.join(path, ".directory")
    try:
        mtime = os.stat(f).st_mtime
    except OSError:
        return ""
    hit = _DIRECTORY_CACHE.get(f)
    if hit and hit[0] == mtime:
        return hit[1]
    color = ""
    try:
        with open_regular(f, "r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if line.startswith("Icon="):
                    icon = line[5:].strip()
                    if icon.startswith("folder-") and icon[7:] in COLORS:
                        color = icon[7:]
                    break
    except OSError:
        pass
    _DIRECTORY_CACHE[f] = (mtime, color)
    return color


def _edit_directory(path, edit):
    """Klasörün .directory dosyasını okuyup [Desktop Entry] bölümünü edit(entry: dict) ile değiştirir; bölüm boşalırsa
    kaldırır, dosya boşalırsa siler. Diğer bölümler (Dolphin görünüm ayarları vb.) korunur."""
    f = os.path.join(path, ".directory")
    cfg = configparser.RawConfigParser(strict=False, interpolation=None)
    cfg.optionxform = str
    try:
        cfg.read(f, encoding="utf-8")
    except (configparser.Error, OSError):
        cfg = configparser.RawConfigParser(strict=False, interpolation=None)
        cfg.optionxform = str
    entry = dict(cfg.items("Desktop Entry")) if cfg.has_section("Desktop Entry") else {}
    edit(entry)
    if cfg.has_section("Desktop Entry"):
        cfg.remove_section("Desktop Entry")
    if entry:
        cfg.add_section("Desktop Entry")
        for k, v in entry.items():
            cfg.set("Desktop Entry", k, v)
    _DIRECTORY_CACHE.pop(f, None)
    _GLYPH_CACHE.pop(f, None)
    if not cfg.sections():
        try:
            os.remove(f)
        except OSError:
            pass
        return
    # yeni dosyaya yazıp yerine koy: hem yarım dosya kalmaz hem klasörün mtime'ı değişir; masaüstü (KIO) önizlemeyi
    # mtime'a göre geçerli saydığından, yerinde düzenlenen .directory'de eski renkli resim kalırdı
    tmp = f + ".arbor-tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            cfg.write(fh, space_around_delimiters=False)
        os.replace(tmp, f)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def set_folder_color(path, color):
    """Dolphin ile aynı biçim: [Desktop Entry] Icon=folder-<renk>. color boşsa rengi kaldırır; klasörün Arbor
    işareti KIO'nun da bildiği bir işaretse Icon= o işarete döner (Dolphin ve masaüstü de görsün)."""
    def edit(entry):
        if color:
            entry["Icon"] = f"folder-{color}"
            return
        emblem = GLYPH_TO_EMBLEM.get(entry.get("ArborGlyph", ""), "")
        if emblem:
            entry["Icon"] = emblem
        else:
            entry.pop("Icon", None)
    _edit_directory(path, edit)


def set_folder_glyph(path, glyph):
    """İç işaret: ArborGlyph=<ad>. Renk yoksa Icon= da KIO'nun işaretli klasör adına (folder-cloud…) çekilir; renk ya da
    kullanıcının kendi simgesi varsa Icon= olduğu gibi kalır. glyph boşsa işaret kaldırılır."""
    if glyph and glyph not in GLYPHS:
        raise ValueError(glyph)

    def edit(entry):
        icon = entry.get("Icon", "")
        ours = not icon or icon in EMBLEMS
        if glyph:
            entry["ArborGlyph"] = glyph
            if ours:
                emblem = GLYPH_TO_EMBLEM.get(glyph, "")
                if emblem:
                    entry["Icon"] = emblem
                else:
                    entry.pop("Icon", None)
        else:
            entry.pop("ArborGlyph", None)
            if icon in EMBLEMS:
                entry.pop("Icon", None)
    _edit_directory(path, edit)


_GLYPH_CACHE = {}


def folder_glyph(path):
    """Klasörün iç işareti: .directory'deki ArborGlyph=<ad>, yoksa KIO/Dolphin'in Icon=folder-<işaret> değeri."""
    f = os.path.join(path, ".directory")
    try:
        mtime = os.stat(f).st_mtime
    except OSError:
        return ""
    hit = _GLYPH_CACHE.get(f)
    if hit and hit[0] == mtime:
        return hit[1]
    glyph, emblem = "", ""
    try:
        with open_regular(f, "r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if line.startswith("ArborGlyph="):
                    name = line[len("ArborGlyph="):].strip()
                    if name in GLYPHS:
                        glyph = name
                elif line.startswith("Icon="):
                    emblem = EMBLEMS.get(line[5:].strip(), "")
    except OSError:
        pass
    glyph = glyph or emblem
    _GLYPH_CACHE[f] = (mtime, glyph)
    return glyph
