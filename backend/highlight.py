"""Önizlemede sözdizimi renklendirme: kod, yapılandırma, log, Markdown… dosyalarını renkli HTML'e çevirir.

Dış bağımlılık yok: her dil ailesi için küçük bir düzenli ifade kümesi var (tam bir ayrıştırıcı değil,
önizleme için yeterince doğru). JSON önce girintilenir; geçersizse ham metin renklendirilir.
Okuma ve renklendirme arka plandaki tek iş parçacığında yapılır; aynı kanaldaki yeni istek eskisini bayatlatır.
"""
import html
import json
import os
import re
import threading

from PySide6.QtCore import QObject, QThreadPool, Signal, Slot

from .util import open_regular

# girintilenecek JSON en fazla bu kadar okunur (daha büyüğü ham gösterilir)
JSON_MAX = 2 * 1024 * 1024

# ---- dil tanıma ----

_EXT = {}
for _lang, _exts in {
    "python": "py pyw pyi",
    "c": "c h cc cpp cxx hpp hh hxx ino java js mjs cjs jsx ts tsx rs go cs kt kts swift scala dart qml css scss "
         "less php m mm zig groovy gradle proto vala glsl frag vert",
    "shell": "sh bash zsh fish ksh",
    "json": "json jsonc json5 geojson webmanifest",
    "yaml": "yaml yml",
    "ini": "ini conf cfg toml desktop service timer socket mount properties env",
    "xml": "xml html htm xhtml svg ui qrc kcfg plist xsl xslt xsd rss atom",
    "markdown": "md markdown mdown mkd",
    "log": "log",
    "diff": "diff patch",
    "sql": "sql",
}.items():
    for _e in _exts.split():
        _EXT[_e] = _lang

_NAMES = {
    "makefile": "shell", "gnumakefile": "shell", "pkgbuild": "shell", "dockerfile": "shell", "containerfile": "shell",
    ".bashrc": "shell", ".bash_profile": "shell", ".zshrc": "shell", ".profile": "shell", ".xprofile": "shell",
    ".gitconfig": "ini", ".editorconfig": "ini", ".gitignore": "shell",
}

_MIME = {
    "application/json": "json", "application/x-shellscript": "shell", "application/xml": "xml", "text/xml": "xml",
    "text/html": "xml", "image/svg+xml": "xml", "text/markdown": "markdown", "text/x-log": "log",
    "application/javascript": "c", "text/javascript": "c", "application/x-yaml": "yaml", "application/yaml": "yaml",
    "application/toml": "ini", "text/x-patch": "diff", "text/x-diff": "diff", "application/sql": "sql",
    "text/x-csrc": "c", "text/x-chdr": "c", "text/x-c++src": "c", "text/x-c++hdr": "c", "text/x-java": "c",
    "text/x-go": "c", "text/x-rust": "c", "text/css": "c", "text/x-qml": "c",
}


def language_for(path, mime=""):
    """Dosyanın dil ailesi; renklendirilmeyecekse ""."""
    base = os.path.basename(path).lower()
    if base in _NAMES:
        return _NAMES[base]
    ext = base.rpartition(".")[2] if "." in base.lstrip(".") else ""
    if ext in _EXT:
        return _EXT[ext]
    if mime in _MIME:
        return _MIME[mime]
    if mime.startswith("text/x-python"):
        return "python"
    return ""


def pretty_json(text):
    """Geçerli JSON'u iki boşlukla girintiler; geçersizse None."""
    try:
        return json.dumps(json.loads(text), indent=2, ensure_ascii=False)
    except (ValueError, RecursionError):
        return None


# ---- renk paletleri (Theme.qml'in koyu/açık zeminine göre) ----

_PALETTE = {
    True: {"kw": "#C792EA", "type": "#E5C07B", "str": "#98C379", "num": "#F0A36C", "com": "#6D7487",
           "fn": "#61AFEF", "key": "#E5C07B", "tag": "#F07B7E", "head": "#61AFEF", "meta": "#56B6C2",
           "err": "#F07B7E", "warn": "#E3B341", "info": "#57C785", "add": "#57C785", "del": "#F07B7E"},
    False: {"kw": "#8A3FB8", "type": "#A0670A", "str": "#3D7F2F", "num": "#B4530F", "com": "#8F97AB",
            "fn": "#2F63C7", "key": "#A0670A", "tag": "#B8333A", "head": "#2F63C7", "meta": "#0F7C92",
            "err": "#C2383E", "warn": "#B7791F", "info": "#2F855A", "add": "#2F855A", "del": "#C2383E"},
}
_EXTRA = {"com": ";font-style:italic", "head": ";font-weight:600", "err": ";font-weight:600"}

# ---- dil kuralları: (sınıf, desen) sırayla denenir ----


def _words(ws):
    return r"\b(?:%s)\b" % "|".join(ws.split())


_DQ = r'"(?:[^"\\\n]|\\.)*"?'
_SQ = r"'(?:[^'\\\n]|\\.)*'?"
_NUM = r"\b(?:0[xX][0-9a-fA-F_]+|0[bB][01_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?)[a-zA-Z]*\b"

_RULES = {
    "python": [
        ("str", r'(?i:[rbuf]{0,2})(?:"""[\s\S]*?(?:"""|\Z)|\'\'\'[\s\S]*?(?:\'\'\'|\Z))'),
        ("com", r"#.*"),
        ("str", r"(?i:[rbuf]{0,2})(?:%s|%s)" % (_DQ, _SQ)),
        ("meta", r"@[\w.]+"),
        ("kw", _words("and as assert async await break class continue def del elif else except finally for from "
                      "global if import in is lambda nonlocal not or pass raise return try while with yield match case")),
        ("fn", _words("True False None self cls print len range open isinstance super str int float list dict set "
                      "tuple bool type object Exception")),
        ("num", _NUM),
    ],
    "c": [
        ("com", r"//.*|/\*[\s\S]*?(?:\*/|\Z)"),
        ("str", r"%s|%s|`[^`]*`?" % (_DQ, _SQ)),
        ("meta", r"(?m:^[ \t]*#[ \t]*\w+)|@\w+"),
        ("kw", _words("if else for while do switch case default break continue return goto try catch finally throw "
                      "throws new delete class struct union enum interface extends implements public private protected "
                      "static const constexpr final virtual override abstract import export package namespace using "
                      "typedef typename template function var let fn mut impl trait pub use mod crate where match loop "
                      "func go defer chan select range type async await yield in of instanceof typeof sizeof as is "
                      "readonly property signal required component inline extern volatile unsafe dyn val object "
                      "fun when sealed data operator init deinit guard")),
        ("type", _words("void int char short long float double bool boolean byte unsigned signed auto string "
                        "size_t u8 u16 u32 u64 i8 i16 i32 i64 f32 f64 usize isize str uint var real") + r"|\b[A-Z][A-Za-z0-9_]*\b"),
        ("fn", _words("true false null nullptr undefined NaN this self super nil None Some Ok Err")),
        ("num", _NUM),
    ],
    "shell": [
        ("com", r"(?<![\w$#])#.*"),
        ("str", r'"(?:[^"\\]|\\.)*"?|\'[^\']*\'?'),
        ("fn", r"\$\{[^}\n]*\}?|\$\w+|\$[@#?$!*\-]"),
        ("kw", _words("if then else elif fi for while until do done case esac in function return local export "
                      "readonly declare set unset source alias exit shift break continue select time")),
        ("type", _words("echo printf cd test read eval exec trap wait kill true false")),
        ("num", r"\b\d+\b"),
    ],
    "json": [
        ("key", r'"(?:[^"\\\n]|\\.)*"(?=\s*:)'),
        ("str", _DQ),
        ("fn", _words("true false null")),
        ("num", r"-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b"),
        ("com", r"//.*|/\*[\s\S]*?(?:\*/|\Z)"),
    ],
    "yaml": [
        ("com", r"(?<!\S)#.*"),
        ("meta", r"(?m:^(?:---|\.\.\.)[ \t]*$)|[&*][\w-]+|!\S+"),
        ("key", r"(?m:^[ \t]*(?:-[ \t]+)?[^\s#:\-\"'][^#:\n]*?(?=[ \t]*:(?:[ \t]|$)))"),
        ("str", r"%s|%s" % (_DQ, _SQ)),
        ("fn", _words("true false null yes no on off True False Null")),
        ("num", r"-?\b\d+(?:\.\d+)?\b"),
    ],
    "ini": [
        ("com", r"(?m:^[ \t]*[#;].*)"),
        ("head", r"(?m:^[ \t]*\[[^\]\n]*\]+)"),
        ("key", r"(?m:^[ \t]*[^\s=:#;\[][^=:\n]*?(?=[ \t]*[=:]))"),
        ("str", r"%s|%s" % (_DQ, _SQ)),
        ("fn", _words("true false yes no on off")),
        ("num", r"-?\b\d+(?:\.\d+)?\b"),
    ],
    "xml": [
        ("com", r"<!--[\s\S]*?(?:-->|\Z)"),
        ("meta", r"<!\[CDATA\[|\]\]>|<![A-Za-z][^>]*>|<\?[\s\S]*?(?:\?>|\Z)"),
        ("tag", r"</?[\w:.\-]+|/?>"),
        ("key", r"\b[\w:.\-]+(?==)"),
        ("str", r'"[^"]*"|\'[^\']*\''),
        ("num", r"&#?\w+;"),
    ],
    "markdown": [
        ("str", r"(?m:^[ \t]*(?:```|~~~)[\s\S]*?(?:^[ \t]*(?:```|~~~)[ \t]*$|\Z))"),
        ("head", r"(?m:^#{1,6}[ \t].*|^#{1,6}$)"),
        ("com", r"(?m:^>.*)"),
        ("num", r"(?m:^[ \t]*(?:[-*+]|\d+[.)])(?=[ \t]))"),
        ("str", r"`[^`\n]+`"),
        ("kw", r"\*\*[^*\n]+\*\*|__[^_\n]+__"),
        ("fn", r"!?\[[^\]\n]*\]\([^)\n]*\)|<https?://[^>\s]+>"),
    ],
    "log": [
        ("num", r"\b\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d)?(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?)?\b"
                r"|\b\d\d:\d\d:\d\d(?:[.,]\d+)?\b"
                r"|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) [ \d]\d\b"),
        ("err", r"(?i:\b(?:ERROR|ERR|FATAL|CRITICAL|CRIT|PANIC|EMERG|ALERT|FAIL|FAILED|FAILURE|SEVERE|EXCEPTION)\b)"),
        ("warn", r"(?i:\b(?:WARN|WARNING)\b)"),
        ("info", r"(?i:\b(?:INFO|NOTICE|OK)\b)"),
        ("com", r"(?i:\b(?:DEBUG|TRACE|VERBOSE)\b)"),
        ("str", _DQ),
    ],
    "diff": [
        ("head", r"(?m:^(?:diff |index |\+\+\+ |--- ).*)"),
        ("meta", r"(?m:^@@.*)"),
        ("add", r"(?m:^\+.*)"),
        ("del", r"(?m:^-.*)"),
    ],
    "sql": [
        ("com", r"--.*|/\*[\s\S]*?(?:\*/|\Z)"),
        ("str", r"'(?:[^']|'')*'?|%s" % _DQ),
        ("kw", r"(?i:\b(?:select|from|where|insert|into|values|update|set|delete|create|table|index|view|drop|"
               r"alter|add|primary|key|foreign|references|join|left|right|inner|outer|on|and|or|not|null|is|as|"
               r"group|by|order|having|limit|offset|union|all|distinct|case|when|then|else|end|begin|commit|"
               r"default|unique|exists|in|like|between|with|returning)\b)"),
        ("type", r"(?i:\b(?:integer|int|text|varchar|char|real|blob|boolean|date|timestamp|numeric|serial)\b)"),
        ("num", _NUM),
    ],
}

_COMPILED = {}


def _regex(lang):
    rx = _COMPILED.get(lang)
    if rx is None:
        rx = _COMPILED[lang] = re.compile("|".join("(?P<%s_%d>%s)" % (cls, i, pat)
                                                   for i, (cls, pat) in enumerate(_RULES[lang])))
    return rx


def _esc(s):
    return html.escape(s, quote=False)


def to_html(text, lang, dark):
    """Metni Qt zengin metni olarak renklendirir; dil bilinmiyorsa ""."""
    if lang not in _RULES:
        return ""
    pal = _PALETTE[bool(dark)]
    out, pos = ['<pre style="white-space:pre-wrap;margin:0">'], 0
    for m in _regex(lang).finditer(text):
        if m.start() == m.end():
            continue
        if m.start() > pos:
            out.append(_esc(text[pos:m.start()]))
        cls = m.lastgroup.split("_")[0]
        out.append('<span style="color:%s%s">%s</span>' % (pal[cls], _EXTRA.get(cls, ""), _esc(m.group())))
        pos = m.end()
    out.append(_esc(text[pos:]))
    out.append("</pre>")
    return "".join(out)


def render(path, mime, limit, dark):
    """Dosyanın ilk `limit` karakterini renkli HTML olarak döndürür; renklendirilemiyorsa ""."""
    lang = language_for(path, mime)
    if not lang:
        return ""
    want = JSON_MAX if lang == "json" else limit
    try:
        with open_regular(path) as fh:
            raw = fh.read(want + 1)
    except OSError:
        return ""
    if b"\0" in raw:
        return ""
    whole = len(raw) <= want
    text = raw[:want].decode("utf-8", errors="replace")
    if lang == "json" and whole:
        text = pretty_json(text) or text
    return to_html(text[:limit], lang, dark)


class Highlighter(QObject):
    """QML'e açılan arka plan renklendiricisi. request() bir jeton döndürür; sonuç ready(jeton, html) ile gelir.
    Aynı kanaldan (ör. "ql", "pane") yeni istek gelince sıradaki eskiler hiç çalıştırılmaz."""
    ready = Signal(int, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._lock = threading.Lock()
        self._latest = {}
        self._seq = 0

    def _current(self, channel, tok):
        with self._lock:
            return self._latest.get(channel) == tok

    @Slot(str, str, str, int, bool, result=int)
    def request(self, channel, path, mime, limit, dark):
        with self._lock:
            self._seq += 1
            tok = self._seq
            self._latest[channel] = tok

        def job():
            if not self._current(channel, tok):
                return
            try:
                out = render(path, mime, limit, dark)
            except Exception:  # noqa: BLE001  (önizleme hiçbir dosyada uygulamayı düşürmemeli)
                out = ""
            if self._current(channel, tok):
                self.ready.emit(tok, out)
        self._pool.start(job)
        return tok

    @Slot(str)
    def cancel(self, channel):
        with self._lock:
            self._latest.pop(channel, None)

    def shutdown(self):
        self._pool.clear()
        self._pool.waitForDone()
