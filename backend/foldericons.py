"""Arbor'un çizgi klasör simgeleri, klasör renkleri ve resim klasörü önizlemeleri.

Simge adları "arbor-folder:<tür>:<renk>" biçimindedir; renk boşsa ince çizgi, doluysa o renkte
yumuşak dolgulu klasör çizilir. Renkler Dolphin'in yaptığı gibi klasördeki .directory dosyasında
Icon=folder-<renk> olarak saklanır.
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

BODY = "M8 18a4 4 0 0 1 4-4h12l5 5h23a4 4 0 0 1 4 4v25a4 4 0 0 1-4 4H12a4 4 0 0 1-4-4z"
FRONT = "M8 35h48v12a4 4 0 0 1-4 4H12a4 4 0 0 1-4-4z"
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
}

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


def folder_svg(kind="", color="", open_front=False):
    """open_front: önizleme için yalnızca klasörün ön yüzü (resimler arkasından çıkar)."""
    glyph = GLYPHS.get(kind, "")
    if color:
        stroke = color
        fill = f'fill="{color}" fill-opacity="{0.30 if is_dark() else 0.22}"'
    else:
        stroke = line_color()
        fill = 'fill="none"'
    shape = FRONT if open_front else BODY
    bg = ""
    if open_front:
        # resimlerin alt kısmını örtmek için ön yüzü zemin rengiyle doldur
        bg = f'<path d="{FRONT}" fill="{"#1B1D23" if is_dark() else "#FCFCFD"}"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">{bg}'
            f'<path d="{shape}" {fill} stroke="{stroke}" stroke-width="3.2" stroke-linejoin="round"/>'
            f'<g fill="none" stroke="{stroke}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">'
            f'{"" if open_front else glyph}</g></svg>')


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


def set_folder_color(path, color):
    """Dolphin ile aynı biçim: [Desktop Entry] Icon=folder-<renk>. color boşsa kaldırır."""
    f = os.path.join(path, ".directory")
    cfg = configparser.RawConfigParser(strict=False)
    cfg.optionxform = str
    try:
        cfg.read(f, encoding="utf-8")
    except (configparser.Error, OSError):
        cfg = configparser.RawConfigParser(strict=False)
        cfg.optionxform = str
    if color:
        if not cfg.has_section("Desktop Entry"):
            cfg.add_section("Desktop Entry")
        cfg.set("Desktop Entry", "Icon", f"folder-{color}")
    elif cfg.has_section("Desktop Entry"):
        cfg.remove_option("Desktop Entry", "Icon")
        if not cfg.items("Desktop Entry"):
            cfg.remove_section("Desktop Entry")
    _DIRECTORY_CACHE.pop(f, None)
    if not cfg.sections():
        try:
            os.remove(f)
        except OSError:
            pass
        return
    with open(f, "w", encoding="utf-8") as fh:
        cfg.write(fh, space_around_delimiters=False)


_GLYPH_CACHE = {}


def folder_glyph(path):
    """Klasördeki .directory dosyasında ArborGlyph=<ad> ile seçilen iç işaret (örn. code)."""
    f = os.path.join(path, ".directory")
    try:
        mtime = os.stat(f).st_mtime
    except OSError:
        return ""
    hit = _GLYPH_CACHE.get(f)
    if hit and hit[0] == mtime:
        return hit[1]
    glyph = ""
    try:
        with open_regular(f, "r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if line.startswith("ArborGlyph="):
                    name = line[len("ArborGlyph="):].strip()
                    if name in GLYPHS:
                        glyph = name
                    break
    except OSError:
        pass
    _GLYPH_CACHE[f] = (mtime, glyph)
    return glyph
