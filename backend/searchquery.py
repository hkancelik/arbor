"""Arama sorgusu ayrıştırıcısı: serbest metin + süzgeçler (boyut, tarih, tür, uzantı, etiket).

    rapor size:>100M kind:belge modified:<7d        boyut:<1k   tarih:>2026-01-01   tür:video|resim   ext:pdf   tag:iş

Süzgeçler Türkçe ya da İngilizce yazılır ve birbirleriyle ya da serbest metinle birleşir (hepsi birden
sağlanmalı). Bilinmeyen `anahtar:değer` düz metin sayılır (dosya adında ":" olabilir). Bilinen bir anahtarın
değeri bozuksa süzgeç kullanılmaz ve `errors` içinde anlaşılır bir uyarı döner.

Süzgeçler `os.scandir` bilgisiyle ucuza uygulanır: önce ad (metin, uzantı, tür), sonra stat (boyut, tarih),
en son etiket (xattr okuması); sonraki adımlar yalnızca öncekilerden geçenler için çalışır.
"""
import os
import re
import time
from collections import namedtuple
from datetime import datetime, timedelta

from .i18n import tr
from .tags import read_tags
from .util import fold, natural_key

QueryError = namedtuple("QueryError", "token message")

KEY_ALIASES = {
    "size": ("size", "boyut"),
    "modified": ("modified", "date", "tarih", "mtime"),
    "kind": ("kind", "type", "tür", "tur"),
    "ext": ("ext", "extension", "uzantı", "uzanti"),
    "tag": ("tag", "etiket"),
}
_KEY = {fold(a): k for k, al in KEY_ALIASES.items() for a in al}
# öneride gösterilen anahtar adları: önce Türkçe, sonra İngilizce
_SHOWN = {"kind": ("tür", "kind"), "size": ("boyut", "size"), "modified": ("tarih", "modified"),
          "ext": ("uzantı", "ext"), "tag": ("etiket", "tag")}
_TURKISH_KEYS = {"tür", "tur", "boyut", "tarih", "uzantı", "uzanti", "etiket"}
_COST = {"ext": 0, "kind": 0, "size": 1, "modified": 1, "tag": 2}

# tür adı → kanonik tür
_KIND_NAMES = {}
for _k, _names in {
    "video": ("video",), "image": ("resim", "image", "img", "picture", "foto"),
    "audio": ("ses", "audio", "müzik", "muzik"), "document": ("belge", "document", "doc", "döküman", "dokuman"),
    "archive": ("arşiv", "arsiv", "archive"), "folder": ("klasör", "klasor", "folder", "dir", "directory"),
    "code": ("kod", "code", "source"),
}.items():
    for _n in _names:
        _KIND_NAMES[fold(_n)] = _k
_KIND_SHOWN_TR = ("video", "resim", "ses", "belge", "arşiv", "klasör", "kod")
_KIND_SHOWN_EN = ("video", "image", "audio", "document", "archive", "folder", "code")

_EXT = {
    "video": "mp4 mkv webm avi mov wmv flv m4v mpg mpeg 3gp ogv",
    "image": "png jpg jpeg gif webp bmp svg tif tiff ico avif heic heif raw cr2 nef arw dng xcf psd jxl",
    "audio": "mp3 flac wav ogg oga opus m4a aac wma aiff mid midi",
    "document": "pdf doc docx odt rtf txt md epub mobi djvu xls xlsx ods csv ppt pptx odp tex",
    "archive": "zip tar gz tgz bz2 xz zst 7z rar iso cab lz lzma z",
    "code": ("py js ts jsx tsx c h cpp hpp cc cs java kt go rs rb php sh bash fish zsh qml html htm css scss "
             "json xml yaml yml toml ini sql lua pl swift dart vue svelte cmake mk"),
}
KIND_EXTS = {k: frozenset(v.split()) for k, v in _EXT.items()}

_SIZE_UNITS = {"": 1, "b": 1, "k": 1 << 10, "kb": 1 << 10, "kib": 1 << 10, "m": 1 << 20, "mb": 1 << 20, "mib": 1 << 20,
               "g": 1 << 30, "gb": 1 << 30, "gib": 1 << 30, "t": 1 << 40, "tb": 1 << 40, "tib": 1 << 40}
_SIZE_RE = re.compile(r"^(\d+(?:[.,]\d+)?)\s*([a-z]*)$")
_OP_RE = re.compile(r"^(>=|<=|>|<|=)?(.*)$", re.S)

_DUR_UNITS = {"m": 60, "dk": 60, "min": 60, "h": 3600, "sa": 3600, "d": 86400, "g": 86400,
              "w": 7 * 86400, "hf": 7 * 86400, "mo": 30 * 86400, "ay": 30 * 86400,
              "y": 365 * 86400, "yıl": 365 * 86400, "yil": 365 * 86400}
_DUR_UNITS = {fold(k): v for k, v in _DUR_UNITS.items()}
_DUR_RE = re.compile(r"^(\d+(?:[.,]\d+)?)\s*([^\W\d_]+)$")
_DATE_ISO = re.compile(r"^(\d{4})(?:[-/.](\d{1,2})(?:[-/.](\d{1,2}))?)?$")
_DATE_TR = re.compile(r"^(\d{1,2})[./](\d{1,2})[./](\d{4})$")

def _hint(key):
    """Süzgeç türüne göre örnek metni (tr() yalnızca sabit metin alır)."""
    if key == "size":
        return tr("Örnek: size:>100M, boyut:<1k, size:1M..10M (birimler: k, M, G, T)")
    if key == "modified":
        return tr("Örnek: modified:<7d (son 7 gün), modified:>2026-01-01, tarih:bugün (d gün, h saat, w hafta, mo ay, y yıl)")
    if key == "kind":
        return tr("Türler: video, resim, ses, belge, arşiv, klasör, kod")
    if key == "ext":
        return tr("Örnek: ext:pdf, uzantı:docx|odt")
    return tr("Örnek: tag:iş, etiket:\"iş yeri\"")


class _Bad(Exception):
    pass


class _Ctx:
    """Bir öğenin süzgeç denetimi sırasında tembel okunan bilgileri: stat ve etiketler yalnızca gerekirse alınır."""
    __slots__ = ("low", "is_dir", "_size", "_mtime", "_stat", "_tags")

    def __init__(self, low, is_dir, size=None, mtime=None, stat=None, tags=()):
        self.low, self.is_dir, self._size, self._mtime, self._stat, self._tags = low, is_dir, size, mtime, stat, tags

    def _load(self):
        if self._size is None and self._stat is not None:
            self._size, self._mtime = self._stat()

    def size(self):
        self._load()
        return self._size

    def mtime(self):
        self._load()
        return self._mtime

    def tags(self):
        return self._tags() if callable(self._tags) else self._tags


def ctx_of(name, is_dir, size, mtime, tags=()):
    """Hazır bilgilerle (ör. listelenmiş bir öğe) süzgeç denetim bağlamı."""
    return _Ctx(fold(name), is_dir, size, mtime, tags=tags)


def _ext_of(low):
    i = low.rfind(".")
    return low[i + 1:] if i >= 0 else ""


def _split(text):
    toks, cur, inq = [], [], False
    for ch in text:
        if ch == '"':
            inq = not inq
            cur.append(ch)
        elif ch.isspace() and not inq:
            if cur:
                toks.append("".join(cur))
                cur = []
        else:
            cur.append(ch)
    if cur:
        toks.append("".join(cur))
    return toks


def _key_of(tok):
    """Süzgeç belirteci ise (kanonik anahtar, değer), değilse (None, None)."""
    key, sep, val = tok.partition(":")
    if sep and '"' not in key:
        k = _KEY.get(fold(key))
        if k:
            return k, val.replace('"', "")
    return None, None


def _alternatives(val):
    parts = [p.strip() for p in re.split(r"[|,]", val)]
    if not parts or any(not p for p in parts):
        raise _Bad
    return parts


# ---- süzgeç kurucuları: her biri ctx -> bool döndüren bir işlev verir ----
def _num(s):
    return float(s.replace(",", "."))


def _build_size(val):
    def one(s):
        m = _SIZE_RE.match(fold(s.strip()))
        if not m or m.group(2) not in _SIZE_UNITS:
            raise _Bad
        return int(_num(m.group(1)) * _SIZE_UNITS[m.group(2)])

    if ".." in val:
        a, _, b = val.partition("..")
        lo, hi = one(a), one(b)
        if lo > hi:
            raise _Bad
        return lambda c: not c.is_dir and lo <= c.size() <= hi
    op, rest = _OP_RE.match(val.strip()).groups()
    n = one(rest)
    test = {None: lambda s: s == n, "=": lambda s: s == n, ">": lambda s: s > n, "<": lambda s: s < n,
            ">=": lambda s: s >= n, "<=": lambda s: s <= n}[op]
    return lambda c: not c.is_dir and c.size() >= 0 and test(c.size())


def _day_range(low, now):
    """bugün/dün anahtar sözcükleri ya da tarih → [başlangıç, bitiş) zaman damgaları; tanınmazsa None."""
    today = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
    if low in ("bugün", "bugun", "today"):
        s = today
    elif low in ("dün", "dun", "yesterday"):
        s = today - timedelta(days=1)
    else:
        m = _DATE_ISO.match(low)
        try:
            if m:
                y, mo, d = int(m.group(1)), m.group(2), m.group(3)
                if d:
                    s = datetime(y, int(mo), int(d))
                    return s.timestamp(), (s + timedelta(days=1)).timestamp()
                if mo:
                    s = datetime(y, int(mo), 1)
                    e = datetime(y + (int(mo) == 12), int(mo) % 12 + 1, 1)
                else:
                    s, e = datetime(y, 1, 1), datetime(y + 1, 1, 1)
                return s.timestamp(), e.timestamp()
            m = _DATE_TR.match(low)
            if not m:
                return None
            s = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            raise _Bad
        return s.timestamp(), (s + timedelta(days=1)).timestamp()
    return s.timestamp(), (s + timedelta(days=1)).timestamp()


def _build_modified(val, now):
    val = fold(val.strip())
    if ".." in val:
        a, _, b = val.partition("..")
        ra, rb = _day_range(a.strip(), now), _day_range(b.strip(), now)
        if not ra or not rb or ra[0] >= rb[1]:
            raise _Bad
        lo, hi = ra[0], rb[1]
        return lambda c: lo <= c.mtime() < hi
    op, rest = _OP_RE.match(val).groups()
    rest = rest.strip()
    m = _DUR_RE.match(rest)
    if m and m.group(2) in _DUR_UNITS:
        age = _num(m.group(1)) * _DUR_UNITS[m.group(2)]
        t = now - age
        # "<7d": son 7 gün içinde değişenler; ">30d": 30 günden eski
        return {None: lambda c: c.mtime() > t, "<": lambda c: c.mtime() > t, "<=": lambda c: c.mtime() >= t,
                ">": lambda c: c.mtime() < t, ">=": lambda c: c.mtime() <= t,
                "=": lambda c: c.mtime() > t}[op]
    r = _day_range(rest, now)
    if not r:
        raise _Bad
    s, e = r
    return {None: lambda c: s <= c.mtime() < e, "=": lambda c: s <= c.mtime() < e, ">": lambda c: c.mtime() >= e,
            ">=": lambda c: c.mtime() >= s, "<": lambda c: c.mtime() < s, "<=": lambda c: c.mtime() < e}[op]


def _build_kind(val):
    kinds = set()
    for p in _alternatives(val):
        k = _KIND_NAMES.get(fold(p))
        if not k:
            raise _Bad
        kinds.add(k)
    want_dir = "folder" in kinds
    exts = frozenset().union(*(KIND_EXTS[k] for k in kinds if k != "folder"))

    def test(c):
        if c.is_dir:
            return want_dir
        return _ext_of(c.low) in exts if exts else False
    return test


def _build_ext(val):
    exts = []
    for p in _alternatives(val):
        p = fold(p).lstrip(".")
        if not p:
            raise _Bad
        exts.append("." + p)
    tail = tuple(exts)
    return lambda c: not c.is_dir and c.low.endswith(tail)


def _build_tag(val):
    want = {fold(p) for p in _alternatives(val)}
    return lambda c: any(fold(t) in want for t in c.tags())


class Query:
    """parse() sonucu. `terms` katlanmış serbest metin parçaları, `filters` geçerli süzgeçler,
    `errors` bozuk süzgeçler için uyarılar."""

    def __init__(self, terms, raw_terms, filters, errors):
        self.terms, self.raw_terms, self.errors = terms, raw_terms, errors
        self.filters = sorted(filters, key=lambda f: _COST[f[0]])
        self._tests = [f[2] for f in self.filters]

    @property
    def has_filters(self):
        return bool(self.filters)

    @property
    def empty(self):
        return not self.terms and not self.filters

    @property
    def text(self):
        """Süzgeçsiz serbest metin (içerik aramasında ripgrep'e verilir)."""
        return " ".join(self.raw_terms)

    def match_name(self, low):
        return all(t in low for t in self.terms)

    def match_filters(self, ctx):
        for t in self._tests:
            if not t(ctx):
                return False
        return True

    def matches(self, name, is_dir, size, mtime, tags=()):
        low = fold(name)
        if not self.match_name(low):
            return False
        return self.match_filters(_Ctx(low, is_dir, size, mtime, tags=tags))


def parse(text, now=None):
    now = now if now is not None else time.time()
    terms, raw_terms, filters, errors = [], [], [], []
    for tok in _split(text):
        key, val = _key_of(tok)
        if key is None:
            t = tok.replace('"', "")
            if t:
                raw_terms.append(t)
                terms.append(fold(t))
            continue
        try:
            if not val.strip():
                raise _Bad
            fn = {"size": lambda: _build_size(val), "modified": lambda: _build_modified(val, now),
                  "kind": lambda: _build_kind(val), "ext": lambda: _build_ext(val),
                  "tag": lambda: _build_tag(val)}[key]()
        except _Bad:
            errors.append(QueryError(tok, tr("Geçersiz süzgeç “%1”. %2", tok, _hint(key))))
            continue
        filters.append((key, tok, fn))
    return Query(terms, raw_terms, filters, errors)


def problem(text):
    """Sorgudaki ilk bozuk süzgecin uyarısı; sorun yoksa boş metin."""
    errs = parse(text).errors
    return errs[0].message if errs else ""


def walk(root, query, hidden, cancelled=None):
    """root altında sorguyu sağlayan öğeler: (os.DirEntry, üst klasörün root'a göre yolu). os.walk gibi üstten
    alta, klasörler doğal sırayla gezilir; yalnızca eşleşenler için stat alınır. Sembolik bağlantı klasörleri
    listelenir ama içine girilmez."""
    stack = [(root, "")]
    while stack:
        if cancelled and cancelled():
            return
        d, rel = stack.pop()
        try:
            with os.scandir(d) as it:
                entries = list(it)
        except OSError:
            continue
        dirs, files = [], []
        for de in entries:
            try:
                (dirs if de.is_dir() else files).append(de)
            except OSError:
                files.append(de)
        dirs.sort(key=lambda e: natural_key(e.name))
        for is_dir, de in [(True, e) for e in dirs] + [(False, e) for e in files]:
            if cancelled and cancelled():
                return
            name = de.name
            if not hidden and name.startswith("."):
                continue
            low = fold(name)
            if not query.match_name(low):
                continue
            if query.has_filters:
                ctx = _Ctx(low, is_dir, stat=_stat_fn(de), tags=_tags_fn(de))
                if not query.match_filters(ctx):
                    continue
            yield de, rel
        for de in reversed(dirs):
            if (hidden or not de.name.startswith(".")) and not _is_link(de):
                stack.append((de.path, os.path.join(rel, de.name) if rel else de.name))


def _is_link(de):
    try:
        return de.is_symlink()
    except OSError:
        return True


def _stat_fn(de):
    def get():
        try:
            st = de.stat()
        except OSError:
            try:
                st = de.stat(follow_symlinks=False)
            except OSError:
                return -1, 0.0
        return st.st_size, st.st_mtime
    return get


def _tags_fn(de):
    return lambda: read_tags(de.path)


# ---- yazarken öneri ve menüden süzgeç ekleme ----
def _key_hint(k):
    return {"size": tr("Dosya boyutuna göre"), "modified": tr("Değişme tarihine göre"), "kind": tr("Dosya türüne göre"),
            "ext": tr("Uzantıya göre"), "tag": tr("Etikete göre")}[k]


def suggest(text):
    """Yazılmakta olan son belirteç için öneriler: [{insert, label, hint, start}]. `start`, belirtecin metindeki
    başlangıcı; `insert` onun yerine konacak metin."""
    if not text or text[-1].isspace() or text.count('"') % 2:
        return []
    start = max(text.rfind(" "), text.rfind("\t")) + 1
    tok = text[start:]
    out = []
    if ":" not in tok:
        pre = fold(tok)
        if not pre:
            return []
        for k, shown in _SHOWN.items():
            for a in shown:
                if fold(a).startswith(pre):
                    out.append({"insert": a + ":", "label": a + ":", "hint": _key_hint(k), "start": start})
                    break
        return out
    key, _, val = tok.partition(":")
    k = _KEY.get(fold(key))
    if not k:
        return []
    turkish = fold(key) in {fold(a) for a in _TURKISH_KEYS}
    head = tok[:len(tok) - len(re.split(r"[|,]", val)[-1])]     # "tür:video|" gibi öncesi
    cur = fold(re.split(r"[|,]", val)[-1])
    if k == "kind":
        cands = [(n, "") for n in (_KIND_SHOWN_TR if turkish else _KIND_SHOWN_EN)]
    elif k == "size":
        cands = [(">1G", tr("1 GB'tan büyük")), (">100M", tr("100 MB'tan büyük")), (">1M", tr("1 MB'tan büyük")),
                 ("<1M", tr("1 MB'tan küçük")), ("<1k", tr("1 KB'tan küçük"))]
    elif k == "modified":
        today = "bugün" if turkish else "today"
        cands = [("<1d", tr("Son 1 gün")), ("<7d", tr("Son 7 gün")), ("<30d", tr("Son 30 gün")),
                 ("<1y", tr("Son 1 yıl")), (">1y", tr("1 yıldan eski")), (today, tr("Bugün"))]
    else:
        return []
    for v, hint in cands:
        if fold(v).startswith(cur):
            out.append({"insert": head + v, "label": head + v, "hint": hint, "start": start})
    return out


def with_filter(text, token):
    """Süzgeç belirtecini sorguya ekler; aynı anahtarlı eski süzgeç varsa onun yerine geçer."""
    key, _ = _key_of(token)
    toks = [t for t in _split(text) if key is None or _key_of(t)[0] != key]
    toks.append(token)
    return " ".join(toks)


def without_filters(text):
    """Sorgudan süzgeç belirteçlerini atar, serbest metni olduğu gibi bırakır."""
    return " ".join(t for t in _split(text) if _key_of(t)[0] is None)
