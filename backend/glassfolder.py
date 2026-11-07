"""Cam klasör: gövde, cebin içi, camın arkasında içerik ve buzlu ön kapak (spec 4).

Çerçeve 200×184 birimdir; kare görüntüde dikeyde ortalanır (SVG viewBox "0 -8 200 200").
QtSvg clip-path'i ve feDropShadow'u yok saydığı için kırpma ve gölgeler QPainter'da yapılır:
maske görüntüsü + DestinationIn, gölge = şeklin alfa kopyası, bulanık ve kaydırılmış.

Katmanlar: "back" = gölge + gövde + cep karanlığı + içerik; "front" = kapakla sınırlı bulanık kopya,
cam katmanları ve kazınmış işaret (saydam zemin üstünde); "all" = back üstüne front.
"""
import functools
import re
from collections import namedtuple

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QGradient, QImage, QLinearGradient, QPainter, QPainterPath,
                           QRadialGradient)
from PySide6.QtSvg import QSvgRenderer

from . import design
from .foldericons import COLORS, GLYPHS

BODY = ("M32,22 H168 Q184,22 184,38 V134 C184,152 173,164 155,164 H45 C27,164 16,152 16,134 V38 "
        "Q16,22 32,22 Z")
COVER = ("M29,58 H100 Q109,58 114,65 L123,77 Q128,83 137,83 H172 Q186,83 185.5,97 L184,134 "
         "C184,152 173,164 155,164 H45 C27,164 16,152 16,134 L14.5,74 Q14,58 29,58 Z")
VIEWBOX = "0 -8 200 200"  # 184 birimlik çerçeve 200'lük karede ortalanır
# birim: fiziksel piksel (istenen kenar uzunluğu). FileIcon.qml'deki `size > 32` mantıksal pikseldir: içerik
# önizlemesi yalnızca ondan büyük simgelerde istenir; diğer eşikler: TINY (aşağıda), fileicons.TINY, providers.LABEL_MIN
SMALL = 32  # bu boy ve altında içerik ve bulanıklık atlanır (spec 4.6)

# klasör malzemesi (spec 3; taslaktaki T)
_T = {
    "grafit": {"b1": "#2a2a2d", "b2": "#121214", "paper": "#f2f2f4", "bar": "#cfcfd4", "line": "#e1e1e5",
               "g1": "rgba(70,70,76,0.30)", "g2": "rgba(34,34,38,0.48)", "g3": "rgba(18,18,20,0.97)",
               "edge": "rgba(0,0,0,0.30)", "hi": "rgba(255,255,255,0.65)", "sh": "rgba(0,0,0,0.7)"},
    "sut": {"b1": "#3a3a3e", "b2": "#1c1c1f", "paper": "#ffffff", "bar": "#d2d2d7", "line": "#e6e6ea",
            "g1": "rgba(84,84,90,0.30)", "g2": "rgba(48,48,52,0.46)", "g3": "rgba(28,28,31,0.97)",
            "edge": "rgba(0,0,0,0.25)", "hi": "rgba(255,255,255,0.55)", "sh": "rgba(30,30,40,0.35)"},
    "renk": {"b1": "#73b765", "b2": "#3b7232", "paper": "#f3f6f1", "bar": "#cbd6c7", "line": "#e0e7dd",
             "g1": "rgba(150,215,138,0.30)", "g2": "rgba(98,160,86,0.48)", "g3": "rgba(59,114,50,0.97)",
             "edge": "rgba(20,60,15,0.28)", "hi": "rgba(235,255,230,0.75)", "sh": "rgba(0,0,0,0.7)"},
}

Content = namedtuple("Content", "kind images")
EMPTY = Content("empty", [])


def _rgba(rgb, alpha):
    return f"rgba({','.join(str(round(v)) for v in rgb)},{alpha})"


def tinted(base, color):
    """Kullanıcı rengiyle boyanmış malzeme: gövde = renk, koyu = renk × 0.55, açık = renge %35 beyaz."""
    c = QColor(color)
    rgb = (c.red(), c.green(), c.blue())
    lo = [v * 0.55 for v in rgb]
    hi = [v + (255 - v) * 0.35 for v in rgb]
    out = dict(base)
    out.update(b1=c.name(), b2=_rgba(lo, 1), g1=_rgba(hi, 0.30), g2=_rgba([v * 0.8 for v in rgb], 0.48),
               g3=_rgba(lo, 0.97), edge=_rgba([v * 0.4 for v in lo], 0.28),
               hi=_rgba([v + (255 - v) * 0.6 for v in hi], 0.75))
    return out


def material(theme, color=""):
    """Temanın klasör malzemesi; color (ad ya da #rrggbb) verilirse ona boyanır."""
    base = _T.get(theme, _T["grafit"])
    if color:
        return tinted(base, COLORS.get(color, color))
    return dict(base)


def _qcolor(value):
    """'#rrggbb' ya da 'rgba(r,g,b,a)' → QColor."""
    m = re.fullmatch(r"rgba\(([^)]*)\)", value)
    if not m:
        return QColor(value)
    r, g, b, a = (float(v) for v in m.group(1).split(","))
    return QColor(round(r), round(g), round(b), round(a * 255))


def _stop(offset, value):
    c = _qcolor(value)
    return f'<stop offset="{offset}" stop-color="{c.name()}" stop-opacity="{c.alphaF():.3f}"/>'


def _image(size):
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    return img


def _svg(body, size, defs=""):
    img = _image(size)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{VIEWBOX}"><defs>{defs}</defs>{body}</svg>')
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, size, size))
    p.end()
    return img


@functools.lru_cache(maxsize=64)
def _mask(path, size):
    return _svg(f'<path d="{path}" fill="#000"/>', size)


def blur(img, radius):
    """Yaklaşık Gauss bulanıklığı (radius ≈ σ, piksel): küçült/büyüt iki kez; SmoothTransformation
    küçültürken alan ortalaması alır, büyütürken çift doğrusal süzer."""
    if radius < 0.5:
        return img.copy()
    w, h = img.width(), img.height()
    out = img
    for k in (radius * 1.1, radius * 0.8):
        k = max(1.0, k)
        small = out.scaled(max(1, round(w / k)), max(1, round(h / k)), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        out = small.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return out.convertToFormat(QImage.Format_ARGB32_Premultiplied)


def masked(img, mask):
    """img'in yalnızca maskenin opak olduğu kısmı."""
    out = img.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    p = QPainter(out)
    p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    p.drawImage(0, 0, mask)
    p.end()
    return out


def _over(dst, src, dx=0.0, dy=0.0, opacity=1.0):
    p = QPainter(dst)
    p.setOpacity(opacity)
    p.drawImage(QPointF(dx, dy), src)
    p.end()


def _silhouette(img, color):
    """Şeklin alfa kopyası, tek renge boyanmış (gölge için)."""
    out = img.copy()
    p = QPainter(out)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.fillRect(out.rect(), color)
    p.end()
    return out


# ---- içerik: taslaktaki yerler ve eğimler ----

def _rot(p, deg, cx, cy):
    p.translate(cx, cy)
    p.rotate(deg)
    p.translate(-cx, -cy)


def _rounded(x, y, w, h, r):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


def _cover_image(p, img, rect, radius, top=False):
    """Resmi dikdörtgeni dolduracak biçimde kırparak çiz (top: belgede üst kısım görünsün)."""
    iw, ih = img.width(), img.height()
    if iw <= 0 or ih <= 0:
        return
    scale = max(rect.width() / iw, rect.height() / ih)
    sw, sh = rect.width() / scale, rect.height() / scale
    sx = (iw - sw) / 2
    sy = 0 if top else (ih - sh) / 2
    p.save()
    p.setClipPath(_rounded(rect.x(), rect.y(), rect.width(), rect.height(), radius))
    p.drawImage(rect, img, QRectF(sx, sy, sw, sh))
    p.restore()


def _grad(stops, x2=0.0, y2=1.0):
    g = QLinearGradient(0, 0, x2, y2)
    g.setCoordinateMode(QGradient.ObjectBoundingMode)
    for off, col in stops:
        g.setColorAt(off, QColor(col))
    return QBrush(g)


def _radial(cx, cy, r, stops):
    g = QRadialGradient(cx, cy, r)
    g.setCoordinateMode(QGradient.ObjectBoundingMode)
    for off, col in stops:
        g.setColorAt(off, QColor(col))
    return QBrush(g)


def _doc_paper(p, x, y, w, h, deg, m, img):
    p.save()
    _rot(p, deg, x + w / 2, y + h)
    p.setPen(Qt.NoPen)
    shape = _rounded(x, y, w, h, 7)
    p.fillPath(shape, _qcolor(m["paper"]))
    if img is not None:
        _cover_image(p, img, QRectF(x, y, w, h), 7, top=True)
    else:
        p.fillPath(_rounded(x + 9, y + 12, w * 0.62, 6, 3), _qcolor(m["bar"]))
        for i in range(6):
            p.fillPath(_rounded(x + 9, y + 27 + i * 9, w * (0.55 if i % 2 else 0.72), 3.5, 1.75), _qcolor(m["line"]))
    # dibe doğru %16 koyulaşma
    p.fillPath(shape, _grad([(0.45, QColor(0, 0, 0, 0)), (1, QColor(0, 0, 0, 41))]))
    p.restore()


_PHOTO_GRADS = (
    ("#bcd8ff", "#6d8fc7", "#2b3550", 0.55),
    ("#ffd9a0", "#e07a58", "#34405e", 0.5),
    ("#9fd6c9", "#3e7b6b", "#1c2a28", 0.6),
)


def _photo(p, x, y, w, h, deg, grad, img):
    p.save()
    _rot(p, deg, x + w / 2, y + h)
    p.fillPath(_rounded(x - 2, y - 2, w + 4, h + 4, 8), QColor("#ffffff"))
    if img is not None:
        _cover_image(p, img, QRectF(x, y, w, h), 6)
    else:
        a, b, c, mid = grad
        p.fillPath(_rounded(x, y, w, h, 6), _grad([(0, a), (mid, b), (1, c)], x2=0.4))
    p.restore()


_MUSIC_GRADS = (
    (0.35, 0.35, ("#ff86b0", "#6d3bd6", "#1a1340"), 0.6),
    (0.6, 0.4, ("#ffe17a", "#e06e2a", "#3a1a0e"), 0.55),
)


def _album(p, x, y, w, deg, cx, cy, grad, img):
    p.save()
    _rot(p, deg, cx, cy)
    if img is not None:
        _cover_image(p, img, QRectF(x, y, w, w), 6)
    else:
        gx, gy, (a, b, c), mid = grad
        p.fillPath(_rounded(x, y, w, w, 6), _radial(gx, gy, 0.8, [(0, a), (mid, b), (1, c)]))
    p.restore()


def _content(size, content, m):
    """İçerik katmanı (gölgesiz). Gerçek resimler yoksa taslaktaki çizim kâğıtları/degradeler."""
    img = _image(size)
    kind, images = content.kind, list(content.images or [])
    if kind not in ("doc", "photo", "music"):
        return img
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    s = size / 200
    p.scale(s, s)
    p.translate(0, 8)
    p.setPen(Qt.NoPen)
    if kind == "photo":
        # öndeki ilk resim; arkadakiler önce çizilir
        slots = ((44, 10, 70, 98, -4), (92, 18, 62, 90, 3), (120, 30, 52, 82, 8))
        n = min(3, len(images)) if images else 3
        for i in reversed(range(n)):
            _photo(p, *slots[i], _PHOTO_GRADS[i], images[i] if images else None)
    elif kind == "music":
        slots = ((46, 22, 80, -4, 90, 110), (104, 34, 70, 6, 140, 110))
        n = min(2, len(images)) if images else 2
        for i in reversed(range(n)):
            _album(p, *slots[i], _MUSIC_GRADS[i], images[i] if images else None)
    else:
        slots = ((44, 8, 72, 104, -4), (94, 18, 60, 94, 3), (122, 30, 52, 86, 8))
        n = min(3, len(images)) if images else 3
        for i in reversed(range(n)):
            _doc_paper(p, *slots[i], m, images[i] if images else None)
    p.end()
    return img


# ---- klasör ----

def _body(size, m):
    """Gövde: dikey degrade + iç kenar çizgisi (beyaz %8); çizginin dış yarısı maskeyle atılır."""
    defs = f'<linearGradient id="b" x1="0" y1="0" x2="0" y2="1">{_stop(0, m["b1"])}{_stop(1, m["b2"])}</linearGradient>'
    img = _svg(f'<path d="{BODY}" fill="url(#b)"/>'
               f'<path d="{BODY}" fill="none" stroke="#ffffff" stroke-opacity="0.08" stroke-width="2"/>', size, defs)
    return masked(img, _mask(BODY, size))


def _pocket(size):
    """Cebin içi karanlığı: gövdenin üst 64 biriminde aşağı doğru %35 siyaha koyulaşır."""
    defs = ('<linearGradient id="in" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-opacity="0"/>'
            '<stop offset=".7" stop-opacity="0"/><stop offset="1" stop-opacity="0.35"/></linearGradient>')
    img = _svg('<rect x="16" y="22" width="168" height="64" fill="url(#in)"/>', size, defs)
    return masked(img, _mask(BODY, size))


def _ground_shadow(size, m):
    defs = (f'<radialGradient id="s" cx=".5" cy=".5" r=".5">{_stop(0, m["sh"])}'
            '<stop offset="1" stop-opacity="0"/></radialGradient>')
    return _svg('<ellipse cx="100" cy="168" rx="88" ry="10" fill="url(#s)"/>', size, defs)


def _glass(size, m):
    """Cam katmanları: degrade g, kenar kırılması e, çapraz parıltı sh, üst kenar ışığı h (kapakla kırpılır)."""
    defs = (f'<linearGradient id="g" x1="0" y1="0" x2="0" y2="1">{_stop(0, m["g1"])}{_stop(0.62, m["g2"])}'
            f'{_stop(1, m["g3"])}</linearGradient>'
            f'<linearGradient id="e" x1="0" y1="0" x2="1" y2="0">{_stop(0, m["edge"])}'
            '<stop offset=".09" stop-opacity="0"/><stop offset=".91" stop-opacity="0"/>'
            f'{_stop(1, m["edge"])}</linearGradient>'
            '<linearGradient id="sh" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.16"/>'
            '<stop offset=".38" stop-color="#fff" stop-opacity="0"/></linearGradient>'
            f'<linearGradient id="h" x1="0" y1="0" x2="0" y2="1">{_stop(0, m["hi"])}'
            '<stop offset=".14" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    img = _svg(f'<path d="{COVER}" fill="url(#g)"/><path d="{COVER}" fill="url(#e)"/>'
               f'<path d="{COVER}" fill="url(#sh)"/>'
               f'<path d="{COVER}" fill="none" stroke="url(#h)" stroke-width="3.5"/>', size, defs)
    return masked(img, _mask(COVER, size))


def _etch(size, glyph):
    """Kazınmış işaret: açık oyma beyaz %72, altında 0.7 aşağı siyah %38; merkez (100,122), ×2.3."""
    g = GLYPHS.get(glyph, "")
    if not g:
        return None
    return _svg('<g transform="translate(100 122) scale(2.3) translate(-32 -37.5)" fill="none" '
                'stroke-linecap="round" stroke-linejoin="round" stroke-width="2.6">'
                f'<g stroke="#000" stroke-opacity="0.38" transform="translate(0 0.7)">{g}</g>'
                f'<g stroke="#fff" stroke-opacity="0.72">{g}</g></g>', size)


# birim: fiziksel piksel (SMALL gibi; ayrıca fileicons.TINY, providers.LABEL_MIN ve FileIcon.qml eşikleri)
# bu boy ve altında kazıma okunmaz: işaret büyük ve açık çizilir. Kenar çubuğu 16–20 px simgeyi 2× (32–40 px)
# ister; sağlayıcı yalnız istenen boyu bilir, bu yüzden sınır 2× boya göre
TINY = 40


def _bold_mark(size, glyph):
    """Küçük boy işareti (kenar çubuğu, liste): ön kapağın çoğunu kaplayan, beyaz %90, kalın çizgili, gölgesiz
    işaret. Çizgi çerçevede 14 birim: 16 px'te ~1.1, 36 px'te ~2.5 piksel (yarıya küçültülünce ~1.25)."""
    g = GLYPHS.get(glyph, "")
    if not g:
        return None
    k = 3.3  # 64'lük kutu → kapağın ortasında ~100 birimlik işaret, alt kenara taşmadan
    return _svg(f'<g transform="translate(100 113) scale({k}) translate(-32 -37.5)" fill="none" '
                f'stroke-linecap="round" stroke-linejoin="round" stroke-width="{14 / k:.2f}">'
                f'<g stroke="#fff" stroke-opacity="0.9">{g}</g></g>', size)


def render(size, theme, glyph="", color="", content=EMPTY, layer="all"):
    """size × size cam klasör. layer: "all", "back" (gölge+gövde+cep+içerik) ya da "front"
    (kapakla sınırlı bulanık kopya + cam + işaret, saydam zemin üstünde). QML'in kendi bulanıklığını
    uyguladığı katmanlar: "body" (gölge+gövde+cep), "content" (yalnız içerik, gölgeli), "glass" (cam+işaret,
    bulanık kopyasız), "mask" (kapak şekli opak beyaz)."""
    m = material(theme, color)
    s = size / 200
    small = size <= SMALL
    out = _image(size)
    if layer == "mask":
        _over(out, _silhouette(_mask(COVER, size), QColor(255, 255, 255)))
        return out
    if layer == "glass":
        _over(out, _glass(size, m))
        mark = _bold_mark(size, glyph) if size <= TINY else _etch(size, glyph)
        if mark is not None:
            _over(out, mark)
        return out
    body = _body(size, m)
    stuff = _content(size, content, m) if not small and content.kind != "empty" else None
    if layer == "body":
        _over(out, _ground_shadow(size, m))
        _over(out, body)
        _over(out, _pocket(size))
        return out
    if layer == "content":
        if stuff is not None:
            shade = blur(_silhouette(stuff, QColor(0, 0, 0)), 2.5 * s)
            _over(out, shade, dy=2 * s, opacity=0.28)
            _over(out, stuff)
        return out
    if layer in ("all", "back"):
        _over(out, _ground_shadow(size, m))
        _over(out, body)
        _over(out, _pocket(size))
        if stuff is not None:
            # içerik gölgesi: alfa kopyası, bulanık, dy 2, %28
            shade = blur(_silhouette(stuff, QColor(0, 0, 0)), 2.5 * s)
            _over(out, shade, dy=2 * s, opacity=0.28)
            _over(out, stuff)
    if layer in ("all", "front"):
        behind = body.copy()
        if stuff is not None:
            _over(behind, stuff)
        if not small:
            behind = blur(behind, 5 * s)
        _over(out, masked(behind, _mask(COVER, size)))
        _over(out, _glass(size, m))
        mark = _bold_mark(size, glyph) if size <= TINY else _etch(size, glyph)
        if mark is not None:
            _over(out, mark)
    return out


@functools.lru_cache(maxsize=256)
def _cached(size, theme, glyph, color, layer, rev):
    return render(size, theme, glyph, color, EMPTY, layer)


def cached_render(size, theme, glyph="", color="", content=EMPTY, layer="all"):
    """render ile aynı; içerik boşken önbellekten (anahtar tema, renk ve palet sürümünü içerir).
    Dönen görüntü paylaşılır, üzerine çizilmemeli."""
    if content.kind != "empty":
        return render(size, theme, glyph, color, content, layer)
    return _cached(size, theme, glyph, color, layer, design.revision())
