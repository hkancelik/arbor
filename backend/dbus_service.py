"""org.freedesktop.FileManager1: diğer uygulamaların "klasörde göster" isteklerini Arbor'a getirir.

Aynı nesne io.github.arbor adıyla da yayınlanır; ikinci bir `arbor yol` çağrısı yeni pencere
açmak yerine isteği çalışan örneğe iletir.
"""
import os

from PySide6.QtCore import ClassInfo, QObject, QUrl, Signal, Slot
from PySide6.QtDBus import QDBusConnection, QDBusInterface

FM1_NAME = "org.freedesktop.FileManager1"
OWN_NAME = "io.github.arbor"
OBJ_PATH = "/org/freedesktop/FileManager1"


def _to_paths(uris):
    out = []
    for u in uris:
        q = QUrl(u)
        p = q.toLocalFile() if q.isLocalFile() else (u if u.startswith("/") else "")
        if p:
            out.append(os.path.abspath(p))
    return out


@ClassInfo({"D-Bus Interface": FM1_NAME})
class FileManager1(QObject):
    # mode: "folders" klasörün kendisini açar, "items" üst klasörü açıp öğeyi seçer,
    # "properties" öğeyi seçip ayrıntı panelini gösterir
    requested = Signal(str, "QVariantList", str)

    def _emit(self, mode, uris, startup_id):
        paths = _to_paths(uris)
        if paths:
            self.requested.emit(mode, paths, startup_id)

    @Slot("QStringList", str)
    def ShowFolders(self, uris, startup_id):
        self._emit("folders", uris, startup_id)

    @Slot("QStringList", str)
    def ShowItems(self, uris, startup_id):
        self._emit("items", uris, startup_id)

    @Slot("QStringList", str)
    def ShowItemProperties(self, uris, startup_id):
        self._emit("properties", uris, startup_id)


def running_instance():
    """Oturumda çalışan bir Arbor var mı?"""
    bus = QDBusConnection.sessionBus()
    return bus.isConnected() and bus.interface().isServiceRegistered(OWN_NAME).value()


def forward_to_running(paths):
    """Çalışan bir Arbor varsa klasörleri ona gönderir; başarılıysa True."""
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        return False
    iface = bus.interface()
    if not iface.isServiceRegistered(OWN_NAME).value():
        return False
    remote = QDBusInterface(OWN_NAME, OBJ_PATH, FM1_NAME, bus)
    uris = [QUrl.fromLocalFile(p).toString() for p in paths] or [QUrl.fromLocalFile(os.path.expanduser("~")).toString()]
    token = os.environ.get("XDG_ACTIVATION_TOKEN", "")
    reply = remote.call("ShowFolders", uris, token)
    return reply.errorMessage() == ""


def register(obj):
    """Nesneyi yayınlar. FileManager1 adını başka biri (ör. Dolphin) tutuyorsa yalnızca kendi adımızı alırız."""
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        return {"own": False, "fm1": False}
    bus.registerObject(OBJ_PATH, obj, QDBusConnection.RegisterOption.ExportAllSlots)
    own = bus.registerService(OWN_NAME)
    fm1 = bus.registerService(FM1_NAME)
    return {"own": own, "fm1": fm1}
