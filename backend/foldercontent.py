"""Klasör içeriği: cam klasörün arkasında görünecek fotoğraf, albüm kapağı ya da belge kâğıtları."""
import functools
import os

from .glassfolder import Content, EMPTY

AUDIO_EXT = (".mp3", ".flac", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".wav", ".wma", ".ape", ".wv")
COVER_NAMES = ("cover.jpg", "folder.jpg", "front.jpg")


def find_cover(dir_path):
    """Klasördeki albüm kapağı dosyasının yolu (cover/folder/front.jpg, büyük/küçük harf duyarsız); yoksa ''."""
    try:
        with os.scandir(dir_path) as it:
            found = {de.name.lower(): de.path for de in it if de.name.lower() in COVER_NAMES and de.is_file()}
    except OSError:
        return ""
    for name in COVER_NAMES:  # öncelik sırası sabit
        if name in found:
            return found[name]
    return ""


@functools.lru_cache(maxsize=256)
def _cover_at(dir_path, mtime_ns):
    return find_cover(dir_path)


def cached_cover(dir_path):
    """find_cover, klasörün değişme zamanına göre önbellekli: büyük bir müzik klasöründe her ses dosyası için
    klasör yeniden taranmaz; kapak eklenip silinince klasörün mtime'ı değişir ve yeniden bakılır."""
    try:
        mtime = os.stat(dir_path).st_mtime_ns
    except OSError:
        return ""
    return _cover_at(dir_path, mtime)


def _thumb(path):
    """Küçük resim: önce freedesktop önbelleği, yoksa yalıtılmış süreçte üretilir (providers ile aynı yol)."""
    from .providers import _cache_lookup, _cache_store, _generate
    from PySide6.QtCore import QUrl
    try:
        mtime = os.stat(path).st_mtime
    except OSError:
        return None
    uri = QUrl.fromLocalFile(path).toString(QUrl.FullyEncoded)
    img = _cache_lookup(uri, mtime)
    if img is None:
        img = _generate(path, 256)
        if img is not None:
            _cache_store(uri, mtime, img)
    if img is not None and img.width() > 4 and img.height() > 4:
        return img
    return None


def _thumbs(paths, count):
    from .util import natural_key
    out = []
    # çözülemeyen dosyalar önbelleğe girmez: deneme sayısı sınırlı, yoksa her önizleme yüzlerce süreç başlatırdı
    for p in sorted(paths, key=lambda p: natural_key(os.path.basename(p)))[:count * 2]:
        img = _thumb(p)
        if img is not None:
            out.append(img)
        if len(out) == count:
            break
    return out


def pick(path, limit=400):
    """Klasörün içeriğine göre cam klasörün göstereceği şey. Gizli dosyalar sayılmaz, en çok `limit` girdi taranır."""
    from .providers import IMAGE_EXT
    pics, audio, pdfs, files = [], 0, [], 0
    try:
        with os.scandir(path) as it:
            for n, de in enumerate(it):
                if n >= limit:
                    break
                if de.name.startswith(".") or not de.is_file():
                    continue
                files += 1
                low = de.name.lower()
                if low.endswith(IMAGE_EXT):
                    pics.append(de.path)
                elif low.endswith(AUDIO_EXT):
                    audio += 1
                elif low.endswith(".pdf"):
                    pdfs.append(de.path)
    except OSError:
        return EMPTY
    if not files:
        return EMPTY
    if pics and len(pics) * 2 >= files:
        return Content("photo", _thumbs(pics, 3))
    if audio and audio * 2 >= files:
        cover = find_cover(path)
        img = _thumb(cover) if cover else None
        return Content("music", [img] if img is not None else [])
    return Content("doc", _thumbs(pdfs, 3) if pdfs else [])
