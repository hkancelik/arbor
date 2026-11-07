"""Çeviri desteği: kaynak dil Türkçe; diğer diller Qt çeviri dosyalarıyla (translations/arbor_<dil>.qm) gelir.

Python tarafında metinler `tr("…%1…", değer)` ile yazılır (QML'deki `qsTr("…").arg()` ile aynı yer tutucular).
Sayıyla değişen metinler `trn("%n öğe", n)` kullanır. Modül düzeyinde sabit tutulan metinler `tr_noop` ile
işaretlenir, gösterileceği yerde `tr()` ile çevrilir. Yeni metin ekleyince `tools/i18n_update.py` çalıştırılır.
"""
import os
import re

from PySide6.QtCore import QCoreApplication, QLocale, QSettings, QTranslator

CONTEXT = "Arbor"
SOURCE_LANG = "tr"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(HERE, "translations")

# Dil seçicide gösterilen kendi adları; listede olmayan kod olduğu gibi gösterilir.
NATIVE_NAMES = {
    "tr": "Türkçe", "en": "English", "de": "Deutsch", "fr": "Français", "es": "Español", "it": "Italiano",
    "pt": "Português", "nl": "Nederlands", "ru": "Русский", "pl": "Polski", "ja": "日本語", "zh": "中文",
    "ko": "한국어", "ar": "العربية", "sv": "Svenska", "cs": "Čeština", "uk": "Українська",
}

_ARG = re.compile(r"%(?:n|(\d))")
_translator = None
_current = SOURCE_LANG


def _fill(text, args):
    if not args:
        return text
    return _ARG.sub(lambda m: str(args[int(m.group(1)) - 1]) if m.group(1) and int(m.group(1)) <= len(args) else m.group(0), text)


def tr(text, *args):
    """Çevrilmiş metin; %1, %2… yer tutucuları args ile dolar."""
    return _fill(QCoreApplication.translate(CONTEXT, text), args)


def trn(text, n, *args):
    """Sayıya göre çoğul biçimi seçilen metin; %n sayıyla, %1… args ile dolar."""
    out = QCoreApplication.translate(CONTEXT, text, None, int(n)).replace("%n", str(int(n)))
    return _fill(out, args)


def tr_dyn(text):
    """tr_noop ile işaretlenmiş bir metni gösterirken çevirir (metin değişkenden gelir)."""
    return QCoreApplication.translate(CONTEXT, text) if text else text


def tr_noop(text):
    """Çeviri aracının görmesi için işaretler; çeviriyi gösterileceği yerde tr() yapar."""
    return text


def available():
    """[(kod, kendi adı)]: kaynak dil ve translations/ içindeki derlenmiş diller."""
    codes = {SOURCE_LANG}
    try:
        for f in os.listdir(DIR):
            m = re.fullmatch(r"arbor_([A-Za-z_]+)\.qm", f)
            if m:
                codes.add(m.group(1))
    except OSError:
        pass
    return [(c, NATIVE_NAMES.get(c.split("_")[0], c)) for c in sorted(codes, key=lambda c: (c != SOURCE_LANG, c))]


def saved_language():
    """Ayarlarda seçili dil: "system" ya da bir dil kodu."""
    return str(QSettings("Arbor", "arbor").value("prefs/language", "system"))


def resolve(choice):
    """"system" → sistem dili (desteklenmiyorsa Türkçe); kod → o kod, derlenmişse."""
    have = {c for c, _ in available()}
    if choice in have:
        return choice
    if choice != "system":
        return SOURCE_LANG
    for name in QLocale.system().uiLanguages():
        base = name.replace("-", "_")
        for cand in (base, base.split("_")[0]):
            if cand in have:
                return cand
    return SOURCE_LANG


def current():
    return _current


_DECIMAL_COMMA = {"tr", "de", "fr", "es", "it", "pt", "nl", "ru", "pl", "cs", "sv", "uk"}


def decimal_sep():
    """Kullanılan dilin ondalık ayracı (boyut gösterimi için)."""
    return "," if _current.split("_")[0] in _DECIMAL_COMMA else "."


def apply(choice):
    """Çeviriciyi (yeniden) kurar; kullanılan dil kodunu döndürür."""
    global _translator, _current
    app = QCoreApplication.instance()
    if _translator is not None:
        app.removeTranslator(_translator)
        _translator = None
    lang = resolve(choice)
    if lang != SOURCE_LANG:
        t = QTranslator(app)
        if t.load(os.path.join(DIR, f"arbor_{lang}.qm")):
            app.installTranslator(t)
            _translator = t
        else:
            lang = SOURCE_LANG
    _current = lang
    return lang
