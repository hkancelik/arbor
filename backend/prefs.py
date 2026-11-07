"""Ayarlar penceresinin tuttuğu tercihler (açılış klasörü, onay soruları, tarih biçimi, terminal).

Görünüm tercihleri (simge boyutu, sıralama, gizli dosyalar…) QML'deki `prefs` Settings nesnesinde durur;
burada yalnızca arka uçta da gereken ya da başka yerde saklanamayan tercihler bulunur. Güvenlik uyarıları
(program çalıştırma, dışarıdan yapıştırma, git deposu) bilerek burada yok: kapatılamazlar.
"""
import os

from PySide6.QtCore import QObject, QSettings, Property, Signal, Slot

from . import i18n
from .util import DATE_FORMATS, date_format, set_date_format

STARTUP_MODES = ("last", "home", "custom")
TRASH_OVERFLOW = ("warn", "delete")
FONT_MIN, FONT_MAX = 8, 32


class Config(QObject):
    changed = Signal()
    languageChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._s = QSettings("Arbor", "arbor")
        set_date_format(self._s.value("prefs/dateFormat", "relative"))

    def _str(self, key, default, allowed=None):
        v = str(self._s.value("prefs/" + key, default))
        return v if allowed is None or v in allowed else default

    def _bool(self, key, default):
        return self._s.value("prefs/" + key, default, type=bool)

    def _int(self, key, default, top):
        try:
            return max(0, min(top, int(self._s.value("prefs/" + key, default))))
        except (TypeError, ValueError):
            return default

    def _set(self, key, value):
        self._s.setValue("prefs/" + key, value)
        self._s.sync()
        self.changed.emit()

    startupMode = Property(str, lambda self: self._str("startupMode", "last", STARTUP_MODES), notify=changed)
    startupPath = Property(str, lambda self: self._str("startupPath", ""), notify=changed)
    confirmDelete = Property(bool, lambda self: self._bool("confirmDelete", True), notify=changed)
    confirmEmptyTrash = Property(bool, lambda self: self._bool("confirmEmptyTrash", True), notify=changed)
    trashMaxDays = Property(int, lambda self: self._int("trashMaxDays", 0, 3650), notify=changed)
    trashMaxSizeMB = Property(int, lambda self: self._int("trashMaxSizeMB", 0, 10_000_000), notify=changed)
    trashOverflow = Property(str, lambda self: self._str("trashOverflow", "warn", TRASH_OVERFLOW), notify=changed)
    dateFormat = Property(str, lambda self: date_format(), notify=changed)
    language = Property(str, lambda self: i18n.saved_language(), notify=languageChanged)
    terminalFont = Property(int, lambda self: self._font(), notify=changed)

    def _font(self):
        try:
            return max(FONT_MIN, min(FONT_MAX, int(self._s.value("prefs/terminalFont", 13))))
        except (TypeError, ValueError):
            return 13

    @Slot(str)
    def setStartupMode(self, mode):
        if mode in STARTUP_MODES:
            self._set("startupMode", mode)

    @Slot(str)
    def setStartupPath(self, path):
        self._set("startupPath", os.path.expanduser(path.strip()))

    @Slot(bool)
    def setConfirmDelete(self, on):
        self._set("confirmDelete", bool(on))

    @Slot(bool)
    def setConfirmEmptyTrash(self, on):
        self._set("confirmEmptyTrash", bool(on))

    @Slot(int)
    def setTrashMaxDays(self, days):
        self._set("trashMaxDays", max(0, min(3650, int(days))))

    @Slot(int)
    def setTrashMaxSizeMB(self, mb):
        self._set("trashMaxSizeMB", max(0, min(10_000_000, int(mb))))

    @Slot(str)
    def setTrashOverflow(self, mode):
        if mode in TRASH_OVERFLOW:
            self._set("trashOverflow", mode)

    @Slot(str)
    def setDateFormat(self, name):
        if name in DATE_FORMATS:
            self._s.setValue("prefs/dateFormat", name)
            self._s.sync()
            set_date_format(name)
            self.changed.emit()

    @Slot(str)
    def setLanguage(self, code):
        if code == "system" or code in {c for c, _ in i18n.available()}:
            self._s.setValue("prefs/language", code)
            self._s.sync()
            self.languageChanged.emit()
            self.changed.emit()

    @Slot(result="QVariantList")
    def languages(self):
        """Dil seçicisi için [{code, name}]; "system" satırının adını QML kendisi çevirir."""
        return [{"code": c, "name": n} for c, n in i18n.available()]

    @Slot(int)
    def setTerminalFont(self, px):
        self._set("terminalFont", max(FONT_MIN, min(FONT_MAX, int(px))))

    @Slot(str, result=str)
    def startFolder(self, last):
        """Açılışta hangi klasör: kipe göre son klasör, ev klasörü ya da seçilen klasör (yoksa son/ev)."""
        home = os.path.expanduser("~")
        mode = self.startupMode
        if mode == "custom" and os.path.isdir(self.startupPath):
            return self.startupPath
        if mode == "home":
            return home
        return last if last and os.path.isdir(last) else home

    @Slot()
    def reset(self):
        self._s.remove("prefs")
        self._s.sync()
        set_date_format("relative")
        self.languageChanged.emit()
        self.changed.emit()
