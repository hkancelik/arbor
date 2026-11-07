"""Dosya nesneleri (spec 5): kıvrık köşeli kâğıt, beyaz kenarlı baskı, film şeridi, albüm ve plak,
kod kâğıdı, cam kutu; sol altta tür etiketi hapı.

Nesne taslaktaki (dosya.html → fileSVG) 120×150 birimlik çerçevededir; kare görüntüde yatayda ortalanır.
QtSvg clip-path, feDropShadow ve <text>'e güvenilmediği için her şey QPainter ile çizilir: kırpma
setClipPath ya da maske görüntüsü, gölge = nesnenin alfa kopyası (bulanık, dy 5), yazı = yazı yolu.

Adres: PREFIX + "<mime>:<UZANTI>" (uzantı büyük harf, boş olabilir).
"""
import functools
import re

from PySide6.QtCore import QMimeDatabase, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QTransform

from . import design
from .glassfolder import (_cover_image, _grad, _image, _over, _qcolor, _radial, _rounded, _silhouette, blur,
                          masked, material)

PREFIX = "arbor-file:"
FAMILIES = ("doc", "pdf", "photo", "video", "audio", "code", "text", "archive", "sheet", "slides", "font",
            "package", "generic")
W, H = 120, 150  # taslak çerçevesi; kare görüntüde x + 15
# bu boy ve altında etiket çizilmez (fiziksel piksel; providers.LABEL_MIN ve FileIcon.qml `labeled` ile birlikte düşünülür)
TINY = 24
MAX_LABEL = 6

# ---- tür ailesi ----

_ARCHIVE = ("zip", "x-tar", "x-7z-compressed", "vnd.rar", "x-rar", "gzip", "x-gzip", "x-xz", "zstd", "x-zstd",
            "x-bzip", "x-bzip2", "x-lzma", "x-lzip", "x-compress", "x-compressed-tar", "x-xz-compressed-tar",
            "x-zstd-compressed-tar", "x-bzip-compressed-tar", "x-bzip2-compressed-tar", "x-lzma-compressed-tar",
            "x-tarz", "x-cpio", "x-archive", "x-ace", "x-arj", "x-lha", "x-cab", "vnd.ms-cab-compressed")
_PACKAGE = ("x-executable", "x-pie-executable", "x-sharedlib", "x-object", "vnd.appimage",
            "x-iso9660-appimage", "vnd.debian.binary-package", "x-deb", "x-rpm", "x-redhat-package-manager",
            "x-iso9660-image", "x-cd-image", "x-raw-disk-image", "vnd.efi.iso", "vnd.efi.img",
            "x-apple-diskimage", "x-msdownload", "x-ms-dos-executable", "x-msi", "vnd.flatpak", "vnd.snap",
            "java-archive", "vnd.android.package-archive")
_CODE = ("application/json", "text/html", "application/x-shellscript", "application/javascript",
         "application/xml", "text/xml", "text/css", "application/x-yaml", "application/yaml", "application/toml",
         "application/x-php", "application/x-perl", "application/x-ruby", "application/sql",
         "application/xhtml+xml", "text/javascript")
_TEXT = ("text/plain", "text/markdown", "text/x-markdown", "text/x-log", "text/x-readme", "text/x-changelog",
         "text/x-copying", "text/x-authors", "text/x-install",
         "text/vtt", "application/x-subrip", "text/x-subviewer", "text/x-microdvd", "text/x-ssa", "text/x-mpsub")


@functools.lru_cache(maxsize=1024)
def family(mime, ext):
    """Mime türünden (boşsa uzantıdan) nesne ailesi; bkz. FAMILIES."""
    db = QMimeDatabase()
    if not mime:
        if not ext:
            return "generic"
        mime = db.mimeTypeForFile("x." + ext.lower(), QMimeDatabase.MatchExtension).name()
    else:
        t = db.mimeTypeForName(mime)
        if t.isValid():
            mime = t.name()  # takma adlar (application/x-gzip …) asıl ada
    top, _, sub = mime.partition("/")
    if top == "image":
        return "photo"
    if top == "video":
        return "video"
    if top == "audio":
        return "audio"
    if mime == "application/pdf":
        return "pdf"
    if "spreadsheet" in sub or "ms-excel" in sub or sub in ("csv", "tab-separated-values"):
        return "sheet"
    if "presentation" in sub or "ms-powerpoint" in sub:
        return "slides"
    if ("wordprocessing" in sub or "opendocument.text" in sub or sub in ("msword", "rtf", "x-abiword")
            or "ms-word" in sub):
        return "doc"
    if top == "font" or sub.startswith("x-font-") or sub == "vnd.ms-opentype":
        return "font"
    if top == "application" and sub in _PACKAGE:
        return "package"
    if top == "application" and sub in _ARCHIVE:
        return "archive"
    if mime in _TEXT:
        return "text"
    # kalan her text/* (text/rust …), +json/+xml sonekli türler (ipynb, ld+json …) ve .bat kod sayılır
    if (mime in _CODE or top == "text" or sub.endswith("-script") or sub.endswith(("+json", "+xml"))
            or sub == "x-bat"):
        return "code"
    return "generic"


# ---- çizim yardımcıları ----

_PAPER = "M18,8 H80 L104,32 V136 Q104,144 96,144 H24 Q16,144 16,136 V16 Q16,8 24,8 Z"
_FOLD = "M80,8 V26 Q80,32 86,32 H104 Z"


def _path(d):
    """Taslaktaki basit yol sözdizimi (M H V L Q Z, mutlak) → QPainterPath."""
    toks = re.findall(r"[MLHVQZ]|-?[\d.]+", d)
    path, i, cmd = QPainterPath(), 0, ""
    x = y = 0.0

    def num():
        nonlocal i
        i += 1
        return float(toks[i - 1])
    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
            if cmd == "Z":
                path.closeSubpath()
                continue
        if cmd == "M":
            x, y = num(), num()
            path.moveTo(x, y)
        elif cmd == "L":
            x, y = num(), num()
            path.lineTo(x, y)
        elif cmd == "H":
            x = num()
            path.lineTo(x, y)
        elif cmd == "V":
            y = num()
            path.lineTo(x, y)
        elif cmd == "Q":
            cx, cy, x, y = num(), num(), num(), num()
            path.quadTo(cx, cy, x, y)
    return path


PAPER = _path(_PAPER)
FOLD = _path(_FOLD)


def _rect(p, x, y, w, h, r, color):
    p.fillPath(_rounded(x, y, w, h, r), _qcolor(color) if isinstance(color, str) else color)


def _painter(img, size):
    """Nesne çerçevesine (120×150, karede ortalı) ölçeklenmiş çizer."""
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
    p.scale(size / H, size / H)
    p.translate((H - W) / 2, 0)
    p.setPen(Qt.NoPen)
    return p


def _lines(p, color="#dedee3", n=7, y0=50):
    for i in range(n):
        _rect(p, 28, y0 + i * 10, (60, 52, 64, 44, 58, 50, 62)[i % 7], 4, 2, color)


def _page_image(p, img, rect):
    """Sayfa küçük resmi kâğıdın genişliğine oturur, üstten hizalanır; kısa kalırsa altı kâğıt rengi,
    uzunsa altı kırpılır (yanlardan kırpmak kenar boşluklarını yerdi)."""
    iw, ih = img.width(), img.height()
    if iw <= 0 or ih <= 0:
        return
    h = min(rect.height(), ih * rect.width() / iw)
    p.drawImage(QRectF(rect.x(), rect.y(), rect.width(), h), img, QRectF(0, 0, iw, h * iw / rect.width()))


def _paper(p, fill="#f6f6f8", fold="#dcdce1", thumb=None):
    p.fillPath(PAPER, _qcolor(fill))
    if thumb is not None:
        p.save()
        p.setClipPath(PAPER)
        _page_image(p, thumb, QRectF(16, 8, 88, 136))
        p.restore()
    p.fillPath(FOLD, _qcolor(fold))


# ---- aileler ----

def _pdf(p, thumb):
    _paper(p, thumb=thumb)
    if thumb is None:
        _rect(p, 28, 22, 40, 7, 3.5, "#c9c9cf")
        _lines(p)


def _doc(p, thumb):
    _paper(p, "#ffffff", thumb=thumb)
    if thumb is None:
        _rect(p, 26, 20, 44, 6, 3, "#2b2b30")
        _rect(p, 26, 31, 30, 3.5, 1.75, "#9a9aa2")
        _rect(p, 26, 42, 68, 38, 3, _grad([(0, "#bcd8ff"), (1, "#4a6fb0")], x2=1))
        for i, w in enumerate((66, 58, 68, 40)):
            _rect(p, 26, 88 + i * 9, w, 3.5, 1.75, "#d6d6dc")


def _text(p, thumb):
    _paper(p, thumb=thumb)
    if thumb is None:
        _lines(p, "#d9d9de", 9, 24)


def _sheet(p, thumb):
    _paper(p, thumb=thumb)
    if thumb is not None:
        return
    _rect(p, 28, 22, 34, 7, 3.5, "#c9c9cf")
    # ızgara: başlık satırı açık yeşil, ilk sütun açık gri, çizgiler ince
    _rect(p, 26, 40, 68, 12, 2, "#d6efd9")
    _rect(p, 26, 52, 18, 72, 0, "#ececf0")
    pen = QPen(_qcolor("#c4c4cb"), 1.2)
    p.setPen(pen)
    for y in range(40, 125, 12):
        p.drawLine(QPointF(26, y), QPointF(94, y))
    for x in (26, 44, 69, 94):
        p.drawLine(QPointF(x, 40), QPointF(x, 124))
    p.setPen(Qt.NoPen)


def _slides(p, thumb):
    _paper(p, thumb=thumb)
    if thumb is not None:
        return
    # yatay slayt karesi ve altında küçük slaytlar
    _rect(p, 24, 24, 72, 44, 3, _grad([(0, "#ffd9a0"), (0.5, "#e07a58"), (1, "#34405e")], x2=0.4))
    _rect(p, 32, 34, 34, 5, 2.5, QColor(255, 255, 255, 220))
    _rect(p, 32, 44, 22, 3.5, 1.75, QColor(255, 255, 255, 150))
    for i in range(3):
        _rect(p, 24 + i * 25, 80, 22, 14, 2, "#d6d6dc")
    _lines(p, "#dedee3", 3, 104)


def _font(p, thumb):
    _paper(p, thumb=thumb)
    if thumb is not None:
        return
    p.fillPath(_text_path("Aa", 46, QFont.DemiBold, 60, 96, center=True)[0], _qcolor("#2b2b30"))
    _rect(p, 36, 110, 48, 4, 2, "#dedee3")
    _rect(p, 42, 120, 36, 4, 2, "#dedee3")


_CODE_COLORS = ("#c792ea", "#82aaff", "#c3e88d", "#f78c6c", "#89ddff", "#ffcb6b")
_CODE_ROWS = ((28, 22, 18, 0), (50, 22, 30, 1), (34, 34, 24, 2), (62, 34, 20, 3), (34, 46, 40, 4), (28, 58, 14, 0),
              (46, 58, 34, 5), (34, 70, 28, 1), (66, 70, 18, 2), (34, 82, 46, 3), (28, 94, 12, 0), (28, 106, 38, 4))


def _code(p, thumb):
    _paper(p, "#1d1f27", "#33364a")
    for x, y, w, k in _CODE_ROWS:
        c = _qcolor(_CODE_COLORS[k])
        c.setAlphaF(0.9)
        _rect(p, x, y, w, 4.5, 2.25, c)


def _photo(p, thumb):
    p.translate(60, 80)
    p.rotate(-3)
    p.translate(-60, -80)
    _rect(p, 12, 22, 96, 112, 5, "#ffffff")
    if thumb is not None:
        _cover_image(p, thumb, QRectF(19, 29, 82, 86), 2)
        return
    _rect(p, 19, 29, 82, 86, 2, _grad([(0, "#ffd9a0"), (0.5, "#e07a58"), (1, "#34405e")], x2=0.4))
    p.setBrush(QColor(255, 240, 210, 217))
    p.drawEllipse(QPointF(78, 52), 9, 9)
    p.fillPath(_path("M19 100 L45 76 L64 94 L78 82 L101 104 V115 H19 Z"), QColor(20, 25, 45, 140))


def _video(p, thumb):
    _rect(p, 8, 34, 104, 84, 8, "#141418")
    for y in (39, 108):
        for i in range(7):
            _rect(p, 16 + i * 13.5, y, 7, 5, 1.5, QColor(255, 255, 255, 140))
    if thumb is not None:
        _rect(p, 12, 48, 96, 56, 2, "#000000")
        _cover_image(p, thumb, QRectF(12, 48, 96, 56), 2)
    else:
        _rect(p, 12, 48, 96, 56, 2, _grad([(0, "#9fd6c9"), (0.6, "#3e7b6b"), (1, "#1c2a28")], x2=1))
    p.setBrush(QColor(255, 255, 255, 56))
    p.setPen(QPen(QColor(255, 255, 255, 140), 1))
    p.drawEllipse(QPointF(60, 76), 15, 15)
    p.setPen(Qt.NoPen)
    p.fillPath(_path("M55 68 V84 L68 76 Z"), QColor("#ffffff"))


def _audio(p, thumb):
    # plak: kapağın arkasından çıkar
    p.setBrush(_qcolor("#121214"))
    p.drawEllipse(QPointF(78, 72), 38, 38)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 20), 1))
    for r in (30, 24, 18):
        p.drawEllipse(QPointF(78, 72), r, r)
    p.setPen(Qt.NoPen)
    p.setBrush(_qcolor("#e06e2a"))
    p.drawEllipse(QPointF(78, 72), 9, 9)
    if thumb is not None:
        _rect(p, 10, 32, 80, 80, 5, "#000000")
        _cover_image(p, thumb, QRectF(10, 32, 80, 80), 5)
    else:
        _rect(p, 10, 32, 80, 80, 5, _radial(0.35, 0.35, 0.8, [(0, "#ff86b0"), (0.6, "#6d3bd6"), (1, "#1a1340")]))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 51), 1))
    p.drawRoundedRect(QRectF(10.5, 32.5, 79, 79), 4.5, 4.5)
    p.setPen(Qt.NoPen)


_BOX = (12, 30, 96, 104, 14)


def _archive_inner(size, theme):
    """Kutunun içindeki dosyalar (bulanıklaştırılacak)."""
    paper = material("grafit" if theme == "renk" else theme)["paper"]
    img = _image(size)
    p = _painter(img, size)
    for x, y, w, h, r, deg, cx, cy, fill in (
            (34, 40, 34, 44, 4, -8, 51, 62, paper), (58, 36, 34, 46, 4, 6, 75, 59, paper),
            (46, 44, 30, 40, 3, -1, 61, 64, None)):
        p.save()
        p.translate(cx, cy)
        p.rotate(deg)
        p.translate(-cx, -cy)
        brush = _grad([(0, "#ffd9a0"), (0.5, "#e07a58"), (1, "#34405e")], x2=0.4) if fill is None else _qcolor(fill)
        _rect(p, x, y, w, h, r, brush)
        p.restore()
    p.end()
    return img


def _box_mask(size):
    img = _image(size)
    p = _painter(img, size)
    _rect(p, *_BOX, "#000000")
    p.end()
    return img


def _archive(p, size, theme):
    dark = theme != "sut"
    x, y, w, h, r = _BOX
    _rect(p, x, y, w, h, r, "#1b1b1e" if dark else "#2a2a2e")
    # içerik bulanık, kutunun yuvarlak dikdörtgeniyle sınırlı
    inside = masked(blur(_archive_inner(size, theme), 3.5 * size / H), _box_mask(size))
    p.save()
    p.resetTransform()
    p.drawImage(0, 0, inside)
    p.restore()
    top, bottom = ((QColor(255, 255, 255, 41), QColor(255, 255, 255, 10)) if dark
                   else (QColor(80, 80, 86, 115), QColor(30, 30, 34, 179)))
    _rect(p, x, y, w, h, r, _grad([(0, top), (1, bottom)]))
    p.setPen(QPen(QColor(255, 255, 255, 56), 1))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(x + 0.5, y + 0.5, w - 1, h - 1), r - 0.5, r - 0.5)
    p.setPen(Qt.NoPen)
    # fermuar şeridi
    p.fillRect(QRectF(54, 30, 12, 40), QColor(255, 255, 255, 26))
    for i in range(5):
        _rect(p, 58 if i % 2 else 54, 33 + i * 7, 8, 4, 1, QColor(255, 255, 255, 115))


_DRAW = {"pdf": _pdf, "doc": _doc, "text": _text, "generic": _text, "sheet": _sheet, "slides": _slides,
         "font": _font, "code": _code, "photo": _photo, "video": _video, "audio": _audio}


# ---- etiket ----

def _text_path(text, px, weight, x, baseline, center=False, spacing=0.0):
    """Yazının yolu ve ilerleme genişliği (yol QPainter ile doldurulur); px birim boyunda.
    Büyük boyda kurulup ölçeklenir ki ipucu (hinting) küçük boyda harfleri bozmasın."""
    big = 100.0
    font = QFont("Inter")
    font.setPixelSize(int(big))
    font.setWeight(weight)
    if spacing:
        font.setLetterSpacing(QFont.AbsoluteSpacing, spacing * big / px)
    path = QPainterPath()
    path.addText(0, 0, font, text)
    k = px / big
    advance = QFontMetricsF(font).horizontalAdvance(text) * k
    if center:
        x -= advance / 2
    return QTransform(k, 0, 0, k, x, baseline).map(path), advance


def _label_text(label):
    label = label.strip()
    return label if len(label) <= MAX_LABEL else label[:MAX_LABEL - 1] + "…"


def _badge(p, text, dark):
    """Sol altta koyu cam hap: dolgu siyah %62 (Süt %70), beyaz %18 kenar, kalın beyaz yazı."""
    glyphs, advance = _text_path(text, 10.5, QFont.Bold, 21, 131, spacing=0.4)
    w = max(18.0, advance + 14)  # taslakta yazı 7 içeriden başlar, sağda da 7 pay
    p.fillPath(_rounded(14, 118, w, 18, 9), QColor(20, 20, 22, round((0.62 if dark else 0.70) * 255)))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 46), 1))
    p.drawRoundedRect(QRectF(14.5, 118.5, w - 1, 17), 8.5, 8.5)
    p.setPen(Qt.NoPen)
    p.fillPath(glyphs, QColor("#ffffff"))


# ---- giriş ----

def render(size, fam, label, theme, thumb=None):
    """size × size dosya nesnesi. thumb verilirse baskıya / film karesine / albüm kapağına / kâğıda
    kırpılarak yerleştirilir. Etiket boşsa ya da boy ≤ 24 px ise çizilmez."""
    fam = fam if fam in FAMILIES else "generic"
    dark = theme != "sut"
    if thumb is not None and (thumb.isNull() or fam in ("code", "archive", "package")):
        thumb = None

    obj = _image(size)
    p = _painter(obj, size)
    if fam in ("archive", "package"):
        _archive(p, size, theme)
    else:
        _DRAW[fam](p, thumb)
    p.end()

    # gölge: nesnenin alfa kopyası, bulanık (σ 5), 5 aşağı; koyu temada %50, Süt'te %18
    s = size / H
    out = _image(size)
    _over(out, blur(_silhouette(obj, QColor(0, 0, 0)), 5 * s), dy=5 * s, opacity=0.5 if dark else 0.18)
    _over(out, obj)

    text = _label_text(label or "")
    if text and size > TINY:
        p = _painter(out, size)
        _badge(p, text, dark)
        p.end()
    return out


@functools.lru_cache(maxsize=512)
def _cached(size, fam, label, theme, rev):
    return render(size, fam, label, theme)


def cached_render(size, fam, label, theme, thumb=None):
    """render ile aynı; thumb yokken önbellekten (anahtar tema ve palet sürümünü içerir).
    Dönen görüntü paylaşılır, üzerine çizilmemeli."""
    if thumb is not None:
        return render(size, fam, label, theme, thumb)
    return _cached(size, fam, label, theme, design.revision())
