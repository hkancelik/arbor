"""Arbor simge teması: Arbor'un cam klasörlerini sistemin geri kalanına (masaüstü, Dolphin, dosya pencereleri, KIO'nun
"Yeni Klasör Oluştur" penceresi) taşıyan, yalnızca klasör simgelerini içeren freedesktop simge teması.

Geri kalan her simge, etkinleştirmeden önceki sistem temasından (Inherits=) gelir. Simgeler Arbor'un o anki temasıyla
(Grafit/Süt/Renkli cam) çizilir; tema değişince yeniden üretilir.
"""
import configparser
import os
import shutil
import subprocess
import tempfile

from . import design, glassfolder
from .foldericons import COLORS, EMBLEMS

THEME_NAME = "Arbor"
CHANGEICONS = "/usr/lib/plasma-changeicons"

# simge adı → (işaret, renk adı). Renk adı boşsa temanın cam malzemesi.
ICONS = {"folder": ("", ""), "inode-directory": ("", ""), "folder-open": ("", "")}
ICONS.update({f"folder-{c}": ("", c) for c in COLORS})
ICONS.update({name: (glyph, "") for name, glyph in EMBLEMS.items()})
ICONS.update({
    "user-home": ("home", ""), "user-desktop": ("desktop", ""), "folder-documents": ("documents", ""),
    "folder-download": ("downloads", ""), "folder-pictures": ("pictures", ""), "folder-videos": ("videos", ""),
    "folder-templates": ("templates", ""), "folder-publicshare": ("public", ""), "folder-favorites": ("arbor", ""),
    "folder-git": ("git", ""), "user-trash": ("trash", ""), "user-trash-full": ("trash", ""),
})

SIZES = (16, 22, 24, 32, 48, 64, 96, 128, 256)
HIDPI = (16, 22, 24, 32, 48, 64)  # bu boylar için ayrıca @2x


def data_home():
    return os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")


def theme_dir():
    return os.path.join(data_home(), "icons", THEME_NAME)


def _kdeglobals():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "kdeglobals")


def system_theme():
    """Plasma'nın şu anki simge teması (kdeglobals [Icons] Theme); yazılmamışsa Plasma varsayılanı breeze."""
    cfg = configparser.RawConfigParser(strict=False, interpolation=None)
    try:
        cfg.read(_kdeglobals(), encoding="utf-8")
        return cfg.get("Icons", "Theme", fallback="breeze").strip() or "breeze"
    except (configparser.Error, OSError):
        return "breeze"


def is_active():
    return system_theme() == THEME_NAME


def _dirs():
    out = [(f"{s}x{s}/places", s, 1) for s in SIZES]
    out += [(f"{s}x{s}@2/places", s, 2) for s in HIDPI]
    return out


def index_theme(inherits):
    dirs = _dirs()
    lines = ["[Icon Theme]", f"Name={THEME_NAME}", "Comment=Arbor cam klasörleri",
             f"Inherits={inherits},hicolor" if inherits and inherits != "hicolor" else "Inherits=hicolor",
             "Hidden=true", "Directories=" + ",".join(d for d, _, _ in dirs), ""]
    for d, size, scale in dirs:
        lines += [f"[{d}]", f"Size={size}", f"Scale={scale}", "Context=Places", "Type=Fixed", ""]
    return "\n".join(lines)


def _glass_color(color_name, theme, glass_hex):
    if color_name:
        return COLORS[color_name]
    return glass_hex if theme == "renk" else ""


def generate(inherits, theme=None, glass_hex="", dest=None):
    """Temayı geçici bir dizinde üretip tek adımda yerine koyar (yarım tema görünmez). Üretilen dizini döndürür."""
    theme = theme or design.current_theme()
    dest = dest or theme_dir()
    parent = os.path.dirname(dest)
    os.makedirs(parent, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=".arbor-icons-", dir=parent)
    try:
        for d, size, scale in _dirs():
            os.makedirs(os.path.join(tmp, d))
            px = size * scale
            for name, (glyph, color) in ICONS.items():
                img = glassfolder.render(px, theme, glyph, _glass_color(color, theme, glass_hex))
                if not img.save(os.path.join(tmp, d, name + ".png"), "PNG"):
                    raise OSError(f"{name}.png yazılamadı")
        with open(os.path.join(tmp, "index.theme"), "w", encoding="utf-8") as fh:
            fh.write(index_theme(inherits))
        old = None
        if os.path.isdir(dest):
            old = dest + ".old"
            shutil.rmtree(old, ignore_errors=True)
            os.rename(dest, old)
        os.rename(tmp, dest)
        if old:
            shutil.rmtree(old, ignore_errors=True)
        # dizin zamanı yenilensin: simge yükleyicileri önbelleklerini buna göre geçersiz sayar
        os.utime(dest)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return dest


def apply_theme(name):
    """Plasma'nın simge temasını değiştirir (ayarı yazar, açık uygulamalara bildirir). Başarılıysa True."""
    # araç, "-" ile başlayan her şeyi de tema adı sayıp yazar ("--help" bile)
    if not name or name.startswith("-") or not os.access(CHANGEICONS, os.X_OK):
        return False
    try:
        return subprocess.run([CHANGEICONS, name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def remove():
    shutil.rmtree(theme_dir(), ignore_errors=True)
