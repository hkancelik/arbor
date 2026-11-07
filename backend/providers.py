"""QML görüntü sağlayıcıları: tema simgeleri ve küçük resimler (freedesktop önbelleğiyle uyumlu)."""
import hashlib
import os
import tempfile

from PySide6.QtCore import QMimeDatabase, QSize, QUrl, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QImageReader, QPainter, QPalette, QPixmap
from PySide6.QtQuick import QQuickImageProvider

from .foldericons import PREFIX, folder_svg, own_line_svg, parse_name, render_svg
from .sandbox import DECODER, run_tool
from .util import is_regular

_MDB = QMimeDatabase()
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "thumbnails")


def tint_symbolic(img, color):
    """Tek renkli, gri (sembolik) simgeyi verilen renge boyar; çok renkli ya da renkli simge olduğu gibi kalır.
    Plasma'da KIconEngine bunu uygulama paletiyle zaten yapar (o zaman renk aynıdır); ama simge teması
    bulunamayınca ya da Plasma dışında Qt'nin kendi motoru SVG'yi gömülü rengiyle çizer (koyu temada koyu çizgi)."""
    src = img.convertToFormat(QImage.Format_ARGB32)
    data = bytes(src.constBits())  # bayt sırası B, G, R, A; satırlar 4 bayta hizalı, dolgu yok
    ink = None
    for i in range(0, len(data), 4):
        if data[i + 3] < 96:
            continue  # kenar yumuşatması: yuvarlama rengi oynatır
        b, g, r = data[i], data[i + 1], data[i + 2]
        if ink is None:
            if max(r, g, b) - min(r, g, b) > 24:
                return img  # renkli (uyarı kırmızısı, vurgu mavisi…): bilerek renkli
            ink = (r, g, b)
        elif abs(r - ink[0]) > 24 or abs(g - ink[1]) > 24 or abs(b - ink[2]) > 24:
            return img  # birden çok renk: dosya türü/uygulama simgesi
    if ink is None:
        return img
    out = QImage(src.size(), QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.drawImage(0, 0, src)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)  # saydamlık korunur, yalnızca renk değişir
    p.fillRect(out.rect(), QColor(color))
    p.end()
    return out


class IconProvider(QQuickImageProvider):
    """image://icon/ad1|ad2|ad3 → temadaki ilk mevcut simge."""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Pixmap)

    def requestPixmap(self, id_, size, requested):
        side = requested.width() if requested.width() > 0 else 64
        icon = None
        for name in QUrl.fromPercentEncoding(id_.encode()).split("|"):
            if name.startswith(PREFIX):
                kind, color = parse_name(name)
                return QPixmap.fromImage(render_svg(folder_svg(kind, color), side))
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
        # paletin o anki metin rengi: design.py paleti simge sürümünü artırmadan önce kurar
        tinted = tint_symbolic(pm.toImage(), QGuiApplication.palette().color(QPalette.WindowText))
        return QPixmap.fromImage(tinted)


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


class FolderPreviewProvider(QQuickImageProvider):
    """image://folderprev/<yol>?<simge adı>&<mtime>@<tema sürümü> → klasörün ağzından ilk üç resim çıkan önizleme.
    Klasörde resim yoksa boş döner; QML o zaman normal klasör simgesini gösterir."""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, id_, size, requested):
        enc, _, rest = id_.partition("?")
        path = QUrl.fromPercentEncoding(enc.encode())
        # "&" sonrası (mtime@sürüm) yalnızca önbellek anahtarı: yok sayılır
        icon = QUrl.fromPercentEncoding(rest.rsplit("&", 1)[0].encode())
        kind, color = parse_name(icon.split("|")[0]) if icon.startswith(PREFIX) else ("", "")
        # özel klasörler (İndirilenler, Masaüstü…) kendi işaretini korur; Resimler hariç
        if kind not in ("", "pictures"):
            return _none()
        pics, files = [], 0
        try:
            with os.scandir(path) as it:
                for n, de in enumerate(it):
                    if n > 400:
                        break
                    if de.name.startswith(".") or not de.is_file():
                        continue
                    files += 1
                    if de.name.lower().endswith(IMAGE_EXT):
                        pics.append(de.path)
        except OSError:
            return _none()
        # yalnızca gerçekten resim klasörü olanlar: dosyaların en az yarısı resim
        if not pics or len(pics) * 2 < files:
            return _none()
        from .util import natural_key
        pics.sort(key=lambda p: natural_key(os.path.basename(p)))
        thumbs = []
        for p in pics[:6]:
            try:
                mtime = os.stat(p).st_mtime
            except OSError:
                continue
            uri = QUrl.fromLocalFile(p).toString(QUrl.FullyEncoded)
            img = _cache_lookup(uri, mtime)
            if img is None:
                img = _generate(p, 256)
                if img is not None:
                    _cache_store(uri, mtime, img)
            if img is not None and img.width() > 4 and img.height() > 4:
                thumbs.append(img)
            if len(thumbs) == 3:
                break
        if not thumbs:
            return _none()
        return _compose(thumbs, kind, color)


def _compose(thumbs, kind, color):
    from PySide6.QtGui import QColor, QPainterPath, QPen
    from PySide6.QtCore import QRectF as R
    S = 256
    canvas = QImage(S, S, QImage.Format_ARGB32_Premultiplied)
    canvas.fill(Qt.transparent)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    n = len(thumbs)
    # en arkadaki önce çizilir; ortadaki en önde dursun
    slots = {1: [(0, 0)], 2: [(-26, -8), (26, 8)], 3: [(-40, -10), (40, 10), (0, 0)]}[n]
    order = list(range(n))
    for idx, (dx, rot) in zip(order, slots):
        img = thumbs[idx]
        w, h = 124, 92
        # kırparak doldur
        src = img.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        sx, sy = (src.width() - w) // 2, (src.height() - h) // 2
        src = src.copy(sx, sy, w, h)
        p.save()
        p.translate(S / 2 + dx, 96 + abs(dx) * 0.12)
        p.rotate(rot)
        frame = QPainterPath()
        frame.addRoundedRect(R(-w / 2 - 5, -h / 2 - 5, w + 10, h + 10), 8, 8)
        p.fillPath(frame, QColor("#EEF0F4"))
        clip = QPainterPath()
        clip.addRoundedRect(R(-w / 2, -h / 2, w, h), 5, 5)
        p.setClipPath(clip)
        p.drawImage(int(-w / 2), int(-h / 2), src)
        p.restore()
    p.end()
    front = render_svg(folder_svg(kind, color, open_front=True), S)
    p = QPainter(canvas)
    p.drawImage(0, 0, front)
    p.end()
    return canvas
