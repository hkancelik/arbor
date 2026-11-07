"""Uygulama paleti: Plasma'nın açık/koyu ayarından bağımsız, seçili temaya (grafit, süt, renk) göre kurulur.

Sistem vurgusu palet ezilmeden önce bir kez saklanır; "Plasma rengi" seçeneği onu kullanır.
"""
from PySide6.QtGui import QColor, QPalette

_FALLBACK_ACCENT = "#3DAEE9"
_system_accent = _FALLBACK_ACCENT
_dark = True
_applied = None  # en son uygulanan palet; capture_system kendi paletimizi sistem sanmasın
_last = None  # (tema, vurgu): değişmediyse setPalette yeniden cilalama yapmasın
_bound = None  # changed sinyaline bağlı tek yapılandırma; eskisi bayat palet basmasın

# tema: (zemin, metin, ikincil, soluk, vurgu üstü yazı)
_THEMES = {
    "grafit": ("#0A0A0B", "#F3F3F4", "#C6C6CA", "#7D7D84", "#111111"),
    "sut": ("#F2F2F4", "#141416", "#3B3B40", "#8A8A91", "#FFFFFF"),
    "renk": ("#0C0E0C", "#EEF3EC", "#C3CCC0", "#7C8779", "#0B1A08"),
}


def capture_system(app):
    global _system_accent
    if _applied is not None and app.palette() == _applied:
        return  # ikinci build(): palet zaten bizim, Plasma vurgusu ilkinde saklandı
    _system_accent = app.palette().color(QPalette.Highlight).name().upper()


def system_accent():
    return _system_accent


def is_dark():
    return _dark


def palette_for(theme, accent):
    """Her rol temadan kurulur: QPalette() uygulamanın o anki paletinden kopyalandığı için
    atlanan roller önceki temadan/sistemden sızardı."""
    bg, text, second, faint, on_accent = _THEMES.get(theme, _THEMES["grafit"])
    base = QColor(bg)
    dark = theme != "sut"
    p = QPalette()
    roles = (
        (QPalette.Window, bg), (QPalette.Base, bg), (QPalette.AlternateBase, bg),
        (QPalette.Button, bg), (QPalette.ToolTipBase, bg),
        (QPalette.Text, text), (QPalette.WindowText, text), (QPalette.ButtonText, text),
        (QPalette.ToolTipText, text), (QPalette.BrightText, "#FFFFFF" if dark else "#000000"),
        (QPalette.PlaceholderText, faint),
        (QPalette.Highlight, accent), (QPalette.HighlightedText, on_accent),
        (QPalette.Accent, accent), (QPalette.Link, accent), (QPalette.LinkVisited, second),
        # bevel rolleri: zeminden türetilir (açık/koyu tonlar)
        (QPalette.Light, base.lighter(160 if dark else 105).name()),
        (QPalette.Midlight, base.lighter(130 if dark else 103).name()),
        (QPalette.Mid, base.lighter(180 if dark else 90).name()),
        (QPalette.Dark, base.darker(150).name()),
        (QPalette.Shadow, "#000000"),
    )
    for role, color in roles:
        p.setColor(role, QColor(color))
    # devre dışı: metinler soluk renkte
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(faint))
    return p


def _refresh(app, config, force=False):
    global _dark, _applied, _last
    theme = config.theme
    _dark = theme != "sut"
    key = (theme, config.accentColor)
    if not force and key == _last:
        return
    _last = key
    _applied = palette_for(*key)
    app.setPalette(_applied)
    _applied = app.palette()  # Qt'nin tuttuğu hâli karşılaştır


def apply(app, config):
    global _bound
    if _bound is not None and _bound is not config:
        try:
            _bound.changed.disconnect(_bound_slot)
        except (RuntimeError, TypeError):
            pass
    if _bound is not config:
        config.changed.connect(_bound_slot)
    _bound = config
    _bound_slot.app = app
    _refresh(app, config, force=True)


def _bound_slot():
    if _bound is not None:
        _refresh(_bound_slot.app, _bound)
