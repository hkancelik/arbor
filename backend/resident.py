"""Hızlı başlatma: Arbor pencere kapanınca çıkmaz, arka planda hazır bekler.

Açık kalan süreç Python'u, Qt'yi ve QML'i bir kez yüklemiş olur; sonraki `arbor yol` çağrıları ya da
başka uygulamaların "klasörde göster" istekleri (dbus_service.py) pencereyi yeniden kurmak yerine yalnızca
gizli pencereyi gösterir. Tercih QSettings'te durur; oturum açılışında başlaması için ~/.config/autostart'a
`arbor --resident` kısayolu yazılır.
"""
import ctypes
import ctypes.util
import gc
import os
import shlex
import shutil
import sys

from PySide6.QtCore import QObject, QSettings, Property, Signal, Slot

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _malloc_trim():
    try:
        return ctypes.CDLL(ctypes.util.find_library("c")).malloc_trim
    except (OSError, AttributeError, TypeError):
        return None     # glibc dışı (musl): boşalan bellek yine de yeniden kullanılır


_TRIM = _malloc_trim()


def autostart_file():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "autostart", "arbor-resident.desktop")


def launcher_command():
    """Kurulu `arbor` komutu varsa o, yoksa bu kaynak ağacındaki main.py."""
    found = shutil.which("arbor") or os.path.expanduser("~/.local/bin/arbor")
    if os.path.isfile(found) and os.access(found, os.X_OK):
        return shlex.quote(found)
    return f"{shlex.quote(sys.executable or 'python3')} {shlex.quote(os.path.join(HERE, 'main.py'))}"


def desktop_text():
    return ("[Desktop Entry]\nType=Application\nName=Arbor (arka planda hazır)\n"
            f"Exec={launcher_command()} --resident\nIcon=arbor\nTerminal=false\n"
            "X-GNOME-Autostart-enabled=true\nNoDisplay=true\n")


class Resident(QObject):
    changed = Signal()

    def __init__(self, app, force=False, allowed=True, parent=None):
        """force: bu oturum için zorla (`--resident`); tercihi kalıcı olarak değiştirmez.
        allowed=False: bu süreç hiçbir zaman arka planda kalmaz (dosya seçici penceresi gibi)."""
        super().__init__(parent)
        self._app = app
        self._allowed = allowed
        self._s = QSettings("Arbor", "arbor")
        self._force = force
        self._apply()

    def _stored(self):
        return self._s.value("resident/enabled", False, type=bool)

    def _get(self):
        return self._allowed and (self._force or self._stored())

    def _apply(self):
        # pencere gizlenince uygulama sonlanmasın
        self._app.setQuitOnLastWindowClosed(not self._get())

    enabled = Property(bool, _get, notify=changed)

    @Slot(bool)
    def setEnabled(self, on):
        self._force = False
        self._s.setValue("resident/enabled", bool(on))
        self._s.sync()
        path = autostart_file()
        try:
            if on:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(desktop_text())
            elif os.path.exists(path):
                os.remove(path)
        except OSError:
            pass    # tercih yine de kaydedildi; yalnızca oturum açılışında başlama çalışmaz
        self._apply()
        self.changed.emit()

    @Slot(result=bool)
    def trimMemory(self):
        """Gizli pencere arka planda beklerken boşalan belleği işletim sistemine geri verir. Python ve Qt
        boşalttıkları belleği süreçte tutar; gezinilen klasörlerin küçük resimleri böyle onlarca MB birikir."""
        gc.collect()
        if _TRIM is not None:
            _TRIM(0)
        return True

    @Slot()
    def quit(self):
        self._app.setQuitOnLastWindowClosed(True)
        self._app.quit()
