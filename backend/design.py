"""Uygulama paleti: Plasma'nın açık/koyu ayarından bağımsız, seçili temaya (grafit, süt, renk) göre kurulur.

Sistem vurgusu palet ezilmeden önce bir kez saklanır; "Plasma rengi" seçeneği onu kullanır.
"""
from PySide6.QtGui import QColor, QPalette

_FALLBACK_ACCENT = "#3DAEE9"
_system_accent = _FALLBACK_ACCENT
_dark = True
_bound = None  # changed sinyaline bağlı tek yapılandırma; eskisi bayat palet basmasın

# tema: (zemin, metin, ikincil, soluk, vurgu üstü yazı)
_THEMES = {
    "grafit": ("#0A0A0B", "#F3F3F4", "#C6C6CA", "#7D7D84", "#111111"),
    "sut": ("#F2F2F4", "#141416", "#3B3B40", "#8A8A91", "#FFFFFF"),
    "renk": ("#0C0E0C", "#EEF3EC", "#C3CCC0", "#7C8779", "#0B1A08"),
}


def capture_system(app):
    global _system_accent
    _system_accent = app.palette().color(QPalette.Highlight).name().upper()


def system_accent():
    return _system_accent


def is_dark():
    return _dark


def palette_for(theme, accent):
    bg, text, second, faint, on_accent = _THEMES.get(theme, _THEMES["grafit"])
    p = QPalette()
    for role, color in (
        (QPalette.Window, bg), (QPalette.Base, bg), (QPalette.AlternateBase, bg),
        (QPalette.Button, bg),
        (QPalette.Text, text), (QPalette.WindowText, text), (QPalette.ButtonText, text),
        (QPalette.ToolTipText, text), (QPalette.PlaceholderText, faint),
        (QPalette.Highlight, accent), (QPalette.HighlightedText, on_accent),
        (QPalette.Link, accent), (QPalette.Mid, second),
    ):
        p.setColor(role, QColor(color))
    return p


def _refresh(app, config):
    global _dark
    theme = config.theme
    _dark = theme != "sut"
    app.setPalette(palette_for(theme, config.accentColor))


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
    _refresh(app, config)


def _bound_slot():
    if _bound is not None:
        _refresh(_bound_slot.app, _bound)
