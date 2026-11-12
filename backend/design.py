"""Uygulama paleti: Plasma'nın açık/koyu ayarından bağımsız, seçili temaya (grafit, süt, renk) göre kurulur.

Sistem vurgusu palet ezilmeden önce bir kez saklanır; "Plasma rengi" seçeneği onu kullanır.
"""
from PySide6.QtGui import QColor, QPalette

_FALLBACK_ACCENT = "#3DAEE9"
_system_accent = _FALLBACK_ACCENT
_dark = True
_theme = "grafit"  # o anki tema adı; cam simgeler malzemeyi buna göre seçer
_applied = None  # en son uygulanan palet; capture_system kendi paletimizi sistem sanmasın
_last = None  # (tema, vurgu, klasör içeriği): değişmediyse setPalette yeniden cilalama yapmasın
_bound = None  # changed sinyaline bağlı tek yapılandırma; eskisi bayat palet basmasın
_rev = 0  # palet her değiştiğinde artar; QML simge adresleri bunu taşır (Config.designRev)

# tema: (zemin, metin, ikincil, soluk, vurgu üstü yazı; None = vurgunun açıklığına göre, bkz. on_color)
_THEMES = {
    "grafit": ("#0A0A0B", "#F3F3F4", "#C6C6CA", "#7D7D84", "#111111"),
    "sut": ("#F2F2F4", "#141416", "#3B3B40", "#8A8A91", "#FFFFFF"),
    "renk": ("#0C0E0C", "#EEF3EC", "#C3CCC0", "#7C8779", None),
}


def on_color(accent):
    """Renkli zemin üstündeki yazı, Theme.qml _onColor ile aynı kural: WCAG karşıtlığı ≥ 4.5:1 olacak biçimde
    beyaz yetiyorsa beyaz, yetmiyorsa koyu yazı; ikisinin de yetmediği dar bantta tam siyah."""
    def lin(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    def lum(c):
        return 0.2126 * lin(c.redF()) + 0.7152 * lin(c.greenF()) + 0.0722 * lin(c.blueF())
    y = lum(QColor(accent))
    if 1.05 / (y + 0.05) >= 4.5:
        return "#FFFFFF"
    return "#0B1A08" if (y + 0.05) / (lum(QColor("#0B1A08")) + 0.05) >= 4.5 else "#000000"


def capture_system(app):
    global _system_accent
    if _applied is not None and app.palette() == _applied:
        return  # ikinci build(): palet zaten bizim, Plasma vurgusu ilkinde saklandı
    _system_accent = app.palette().color(QPalette.Highlight).name().upper()


def system_accent():
    return _system_accent


def is_dark():
    return _dark


def current_theme():
    return _theme


def revision():
    return _rev


def palette_for(theme, accent):
    """Her rol temadan kurulur: QPalette() uygulamanın o anki paletinden kopyalandığı için
    atlanan roller önceki temadan/sistemden sızardı."""
    bg, text, second, faint, on_accent = _THEMES.get(theme, _THEMES["grafit"])
    on_accent = on_accent or on_color(accent)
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
    global _dark, _theme, _applied, _last, _rev
    theme = config.theme
    _dark = theme != "sut"
    _theme = theme
    key = (theme, config.accentColor, config.showFolderContents)
    if not force and key == _last:
        return
    _last = key
    _applied = palette_for(theme, config.accentColor)
    app.setPalette(_applied)
    _applied = app.palette()  # Qt'nin tuttuğu hâli karşılaştır
    # simgeler ancak şimdi yeniden istensin: changed'e bağlı QML bağlamaları bu yuvadan önce çalışabilir,
    # o zaman sağlayıcı is_dark()'ın eski değeriyle eski temanın çizgisini çizerdi
    _rev += 1
    config.designChanged.emit()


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
