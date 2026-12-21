"""QML görüntü sağlayıcıları: tema simgeleri ve küçük resimler (freedesktop önbelleğiyle uyumlu)."""
import functools
import hashlib
import os
import tempfile

from PySide6.QtCore import QMimeDatabase, QSize, QUrl, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QPalette, QImage, QImageReader, QPixmap
from PySide6.QtQuick import QQuickImageProvider

from . import design, fileicons, glassfolder
from .foldericons import ICON_DIR, PREFIX, line_color, own_line_svg, parse_name, render_svg
from .sandbox import DECODER, run_tool
from .util import is_regular

LINE_PREFIX = "arbor-line:"


def _on_primary():
    """Theme.qml onPrimary ile aynı: Grafit'te koyu, Süt'te beyaz, Renkli cam'da vurguya göre."""
    theme = design.current_theme()
    if theme == "grafit":
        return "#111111"
    if theme == "sut":
        return "#FFFFFF"
    return design.on_color(QGuiApplication.palette().color(QPalette.Accent).name())

_MDB = QMimeDatabase()
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "thumbnails")


class IconProvider(QQuickImageProvider):
    """image://icon/ad1|ad2|ad3 → temadaki ilk mevcut simge."""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Pixmap)

    def requestPixmap(self, id_, size, requested):
        side = requested.width() if requested.width() > 0 else 64
        icon = None
        for name in QUrl.fromPercentEncoding(id_.encode()).split("|"):
            if name.startswith(PREFIX):
                glyph, color = parse_name(name)
                # paylaşılan önbellek görüntüsüne çizilmez: pixmap'e kopyalanır
                return QPixmap.fromImage(glassfolder.cached_render(side, design.current_theme(), glyph, _glass_color(color)))
            if name.startswith(fileicons.PREFIX):
                mime, ext = _parse_file(name)
                return QPixmap.fromImage(fileicons.cached_render(side, fileicons.family(mime, ext), _label(ext, side),
                                                                 design.current_theme()))
            if name.startswith(LINE_PREFIX):
                # 'arbor-line:home[:sel]': qml/icons/place-home.svg; çizgi rengi temanın çizgisi, ":sel" ise seçili
                # çipin (ana düğme zemini) üstündeki yazı rengi. Renk QML'den gelmez: QML bağlamaları Python
                # temasından önce yenilenip eski paletle simge isteyebiliyordu (test_icons_follow_live_theme_switch)
                glyph, _, mode = name[len(LINE_PREFIX):].partition(":")
                path = os.path.join(ICON_DIR, "place-" + glyph + ".svg")
                if glyph.isalpha() and os.path.isfile(path):
                    with open(path, encoding="utf-8") as f:
                        svg = f.read().replace("currentColor", _on_primary() if mode == "sel" else line_color())
                    return QPixmap.fromImage(render_svg(svg, side))
                continue
            if name.startswith("/") and os.path.isfile(name):
                svg = own_line_svg(name)
                if svg is not None:  # Arbor'un çöp simgesi gibi: sabit renk değil temanın çizgisi
                    return QPixmap.fromImage(render_svg(svg, side))
                icon = QIcon(name)
                break
            if name and QIcon.hasThemeIcon(name):
                icon = QIcon.fromTheme(name)
                break
        if icon is None:
            icon = QIcon.fromTheme("unknown")
        pm = icon.pixmap(QSize(side, side))
        if pm.isNull():
            pm = QPixmap(side, side)
            pm.fill(Qt.transparent)
        return pm


# tür etiketi hapı bu boyun altında okunmaz (liste 30–34, sütun 24–26 px): etiketsiz çizilir.
# Birim: fiziksel piksel; FileIcon.qml `labeled >= 48` mantıksal piksel (ayrıca fileicons.TINY, glassfolder.TINY/SMALL)
LABEL_MIN = 48


def _label(ext, side):
    return ext if side >= LABEL_MIN else ""


def _parse_file(name):
    """'arbor-file:text/x-python:PY' → ('text/x-python', 'PY')"""
    mime, _, ext = name[len(fileicons.PREFIX):].rpartition(":")
    return mime, ext


def _cache_lookup(uri, mtime):
    h = hashlib.md5(uri.encode()).hexdigest() + ".png"
    for flavor in ("large", "x-large", "normal"):
        p = os.path.join(CACHE, flavor, h)
        if os.path.exists(p):
            r = QImageReader(p)
            if r.text("Thumb::MTime") == str(int(mtime)):
                img = r.read()
                if not img.isNull():
                    return img
    return None


def _cache_store(uri, mtime, img):
    d = os.path.join(CACHE, "large")
    try:
        os.makedirs(d, mode=0o700, exist_ok=True)
        img.setText("Thumb::URI", uri)
        img.setText("Thumb::MTime", str(int(mtime)))
        img.setText("Software", "Arbor")
        fd, tmp = tempfile.mkstemp(dir=d, suffix=".png")
        os.close(fd)
        if img.save(tmp, "PNG"):
            os.replace(tmp, os.path.join(d, hashlib.md5(uri.encode()).hexdigest() + ".png"))
        else:
            os.remove(tmp)
    except OSError:
        pass


def _generate(path, side):
    """Güvenilmeyen dosyadan küçük resim: çözme işi her zaman yalıtılmış süreçte yapılır (bkz. sandbox.py).
    bwrap yoksa küçük resim üretilmez; Arbor'un kendi sürecinde güvenilmeyen dosya çözülmez."""
    if not is_regular(path):
        return None
    mime = _MDB.mimeTypeForFile(path, QMimeDatabase.MatchMode.MatchExtension).name()
    if mime == "application/pdf":
        img = run_tool(lambda src, out: ["pdftoppm", "-png", "-singlefile", "-f", "1", "-l", "1",
                                         "-scale-to", str(side), src, out + "/p"], path, "p.png")
    elif mime.startswith("video/"):
        img = run_tool(lambda src, out: ["ffmpegthumbnailer", "-i", src, "-o", out + "/v.png", "-s", str(side),
                                         "-q", "8", "-t", "15%"], path, "v.png")
    else:
        return DECODER.image(path, side)
    if img is not None and (img.width() > side or img.height() > side):
        img = img.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return img


class ThumbProvider(QQuickImageProvider):
    """image://thumb/<yüzde-kodlu yol>?<mtime> → en çok 256 piksellik küçük resim."""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, id_, size, requested):
        enc = id_.rsplit("?", 1)[0]
        path = QUrl.fromPercentEncoding(enc.encode())
        try:
            mtime = os.stat(path).st_mtime
        except OSError:
            return QImage()
        uri = QUrl.fromLocalFile(path).toString(QUrl.FullyEncoded)
        img = _cache_lookup(uri, mtime)
        if img is None:
            img = _generate(path, 256)
            if img is None:
                return QImage()
            if not path.startswith(CACHE):
                _cache_store(uri, mtime, img)
        return img


class ViewProvider(QQuickImageProvider):
    """image://view/<yüzde-kodlu yol>?<mtime> → hızlı bakış ve önizleme için büyük resim (en çok 2048 piksel).
    Resim QML'e "file://" ile verilmez; Arbor'un sürecinde çözülmesin diye yalıtılmış çözücüden geçer."""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, id_, size, requested):
        path = QUrl.fromPercentEncoding(id_.rsplit("?", 1)[0].encode())
        side = max(requested.width(), requested.height())
        side = 2048 if side <= 0 else min(side, 4096)
        img = DECODER.image(path, side)
        return img if img is not None else QImage()


IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".heic", ".avif", ".jxl")


def _none():
    img = QImage(1, 1, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    return img


def _glass_color(color):
    """Klasör rengi: kullanıcının rengi (.directory) her zaman kazanır; yoksa Renkli temada seçili cam rengi."""
    if color or design.current_theme() != "renk":
        return color
    from PySide6.QtCore import QSettings
    from .prefs import ARBOR_GREEN, GLASS_COLORS, resolve_accent
    glass = str(QSettings("Arbor", "arbor").value("prefs/glassColor", "arbor"))
    accent = resolve_accent("renk", glass if glass in GLASS_COLORS else "arbor", design.system_accent())
    # varsayılan Arbor yeşilinde tablodaki Renkli malzeme (#73b765→#3b7232) kullanılır; yalnız başka renk boyar
    return "" if accent == ARBOR_GREEN.upper() else accent


class FolderPreviewProvider(QQuickImageProvider):
    """image://folderprev/<yol>?<simge adı>&<mtime>@<tema sürümü> → klasörün içeriği (fotoğraf, albüm, belge)
    cam klasörün arkasında görünen önizleme. İçerik yoksa ya da ayar kapalıysa boş döner; QML o zaman normal
    klasör simgesini gösterir."""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, id_, size, requested):
        from PySide6.QtCore import QSettings
        from .foldercontent import pick
        if not QSettings("Arbor", "arbor").value("prefs/showFolderContents", True, bool):
            return _none()
        enc, _, rest = id_.partition("?")
        path = QUrl.fromPercentEncoding(enc.encode())
        # "&" sonrası (mtime@sürüm) yalnızca önbellek anahtarı: yok sayılır
        icon = QUrl.fromPercentEncoding(rest.rsplit("&", 1)[0].encode())
        glyph, color = parse_name(icon.split("|")[0]) if icon.startswith(PREFIX) else ("", "")
        content = pick(path)
        if content.kind == "empty":
            return _none()
        side = requested.width() if requested.width() > 0 else 256
        return glassfolder.render(side, design.current_theme(), glyph, _glass_color(color), content)


class FolderLayerProvider(QQuickImageProvider):
    """image://folderlayer/<yol>?<simge adı>&<katman>&<mtime>@<sürüm> → cam klasörün tek katmanı
    (body, content, glass, mask). content katmanı klasör içeriğinden (ayar kapalıysa ya da içerik yoksa
    1×1 boş); diğerleri içeriksiz ve önbellekli."""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, id_, size, requested):
        from PySide6.QtCore import QSettings
        from .foldercontent import pick
        enc, _, rest = id_.partition("?")
        path = QUrl.fromPercentEncoding(enc.encode())
        parts = rest.split("&")
        icon = QUrl.fromPercentEncoding(parts[0].encode())
        layer = parts[1] if len(parts) > 1 else "all"
        glyph, color = parse_name(icon.split("|")[0]) if icon.startswith(PREFIX) else ("", "")
        side = requested.width() if requested.width() > 0 else 256
        theme, tint = design.current_theme(), _glass_color(color)
        if layer in ("back", "front"):
            show = bool(path) and QSettings("Arbor", "arbor").value("prefs/showFolderContents", True, bool)
            content = pick(path) if show else glassfolder.EMPTY
            return glassfolder.cached_render(side, theme, glyph, tint, content, layer=layer)
        if layer != "content":
            return glassfolder.cached_render(side, theme, glyph, tint, layer=layer)
        if not QSettings("Arbor", "arbor").value("prefs/showFolderContents", True, bool):
            return _none()
        content = pick(path)
        if content.kind == "empty":
            return _none()
        return glassfolder.render(side, theme, glyph, tint, content, "content")


@functools.lru_cache(maxsize=32)
def _audio_cover_object(cover, mtime, side, label, theme, revision):
    """Albüm nesnesi: aynı klasördeki her parça aynı kapağı çizer; (kapak, mtime, boy, etiket, tema, tasarım
    sürümü) anahtarıyla bir kez çizilir. Dönen görüntü paylaşılır: üzerine çizilmemeli. Kapak çözülemezse None."""
    from .foldercontent import _thumb
    thumb = _thumb(cover)
    if thumb is None:
        return None
    return fileicons.render(side, "audio", label, theme, thumb)


class FilePreviewProvider(QQuickImageProvider):
    """image://fileprev/<yol>?<mime>:<UZANTI>&<mtime>@<tema sürümü> → gerçek küçük resimli dosya nesnesi
    (baskıdaki fotoğraf, film karesi, kâğıttaki ilk sayfa, albüm kapağı). Küçük resim yoksa boş döner; QML o
    zaman image://icon/ ile çizilmiş nesneyi gösterir. Ses için gömülü kapak aranmaz: klasördeki cover.jpg vb."""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, id_, size, requested):
        from .foldercontent import _thumb, cached_cover
        enc, _, rest = id_.partition("?")
        path = QUrl.fromPercentEncoding(enc.encode())
        # "&" sonrası (mtime@sürüm) yalnızca önbellek anahtarı: yok sayılır
        mime, ext = _parse_file(fileicons.PREFIX + QUrl.fromPercentEncoding(rest.rsplit("&", 1)[0].encode()))
        fam = fileicons.family(mime, ext)
        if fam in ("code", "archive", "package"):  # bu nesneler küçük resim taşımaz
            return _none()
        side = requested.width() if requested.width() > 0 else 256
        if fam == "audio":
            cover = cached_cover(os.path.dirname(path))
            try:
                cover_mtime = os.stat(cover).st_mtime_ns if cover else 0
            except OSError:
                cover_mtime = 0
            img = (_audio_cover_object(cover, cover_mtime, side, _label(ext, side), design.current_theme(),
                                       design.revision()) if cover else None)
            return img if img is not None else _none()
        thumb = _thumb(path)
        if thumb is None:
            return _none()
        return fileicons.render(side, fam, _label(ext, side), design.current_theme(), thumb)
