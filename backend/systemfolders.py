"""Klasörleri masaüstünde ve sistemde de Arbor gibi göstermek (Ayarlar → Tasarım → Cam).

Açınca:
  1. Arbor simge teması üretilir (icontheme.py) ve Plasma'nın simge teması yapılır; önceki tema saklanır ve klasör
     dışı simgeler ondan devralınır.
  2. Masaüstünün önizleme listesinde Plasma'nın klasör önizlemesi (directorythumbnail) Arbor'unkiyle
     (arbor-folder, deskthumb.py) değiştirilir; önceki liste saklanır.
  3. plasmashell küçük resimleyici listesini yalnız açılışta okur: Arbor'unki ondan sonra kurulduysa bir kez yeniden
     başlatılır.
Kapatınca hepsi saklanan değerlere döner. Arbor'un teması ya da klasör rengi/işareti değişince simgeler ve masaüstü
resimleri tazelenir.
"""
import json
import os
import subprocess
import threading

from PySide6.QtCore import (Property, QLibraryInfo, QObject, QSettings, QStandardPaths, QTimer, QUrl, Signal,
                            Slot)
from PySide6.QtDBus import QDBusConnection, QDBusMessage

from . import deskthumb, icontheme
from .i18n import tr

PLASMA_FOLDER_PREVIEW = "directorythumbnail"
PREF_ON = "systemFolders/enabled"
PREF_ICONS = "systemFolders/prevIconTheme"
PREF_PREVIEWS = "systemFolders/prevPreviewPlugins"


# ---- masaüstü önizleme listesi ----

def thumbnailer_file():
    return os.path.join(icontheme.data_home(), "thumbnailers", deskthumb.THUMBNAILER_ID + ".thumbnailer")


def available_preview_plugins():
    """KIO'nun varsayılan önizleme listesinin eşdeğeri: kurulu tüm thumbcreator eklentileri + standart
    küçük resimleyiciler (KIO::PreviewJob::defaultPlugins bunların hepsini döndürür)."""
    out = []
    plugdir = os.path.join(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath), "kf6", "thumbcreator")
    try:
        out += sorted(n[:-3] for n in os.listdir(plugdir) if n.endswith(".so"))
    except OSError:
        pass
    seen = set(out)
    for d in QStandardPaths.locateAll(QStandardPaths.GenericDataLocation, "thumbnailers",
                                      QStandardPaths.LocateOption.LocateDirectory):
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for n in names:
            if n.endswith(".thumbnailer") and n[:-12] not in seen:
                seen.add(n[:-12])
                out.append(n[:-12])
    return out


def arbor_preview_list(current):
    """Masaüstünün yeni önizleme listesi: mevcut (boşsa varsayılan) liste − directorythumbnail + arbor-folder."""
    base = list(current) if current else available_preview_plugins()
    out = [p for p in base if p not in (PLASMA_FOLDER_PREVIEW, deskthumb.THUMBNAILER_ID)]
    out.append(deskthumb.THUMBNAILER_ID)
    return out


def _shell_script(js):
    """plasmashell betiği çalıştırır (org.kde.PlasmaShell.evaluateScript); çıktısını ya da None döndürür."""
    msg = QDBusMessage.createMethodCall("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript")
    msg.setArguments([js])
    reply = QDBusConnection.sessionBus().call(msg, timeout=10000)
    if reply.type() != QDBusMessage.MessageType.ReplyMessage:
        return None
    args = reply.arguments()
    return str(args[0]) if args else ""


def read_desktop_previews():
    """Her masaüstünün previewPlugins listesi (yazılmamışsa boş liste); plasmashell yanıt vermezse None."""
    out = _shell_script("var o=[];desktops().forEach(function(d){d.currentConfigGroup=['General'];"
                        "var v=d.readConfig('previewPlugins','');o.push(v?String(v):'');});print(JSON.stringify(o));")
    if out is None:
        return None
    try:
        return [[p for p in s.split(",") if p] for s in json.loads(out.strip() or "[]")]
    except (ValueError, AttributeError):
        return None


def write_desktop_previews(lists):
    """lists: masaüstü sırasıyla önizleme listeleri; masaüstü listeden çoksa sonuncusu kullanılır."""
    if not lists:
        return False
    js = ("var l=%s;desktops().forEach(function(d,i){d.currentConfigGroup=['General'];"
          "d.writeConfig('previewPlugins',l[Math.min(i,l.length-1)]);d.reloadConfig();});" % json.dumps(lists))
    return _shell_script(js) is not None


def _process_start(pid):
    """Sürecin başlangıç zamanı (epoch saniye) ya da None."""
    try:
        with open(f"/proc/{pid}/stat") as fh:
            ticks = int(fh.read().rsplit(")", 1)[1].split()[19])
        with open("/proc/stat") as fh:
            btime = next(int(line.split()[1]) for line in fh if line.startswith("btime"))
        return btime + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return None


def shell_knows_thumbnailer():
    """Çalışan plasmashell Arbor'un küçük resimleyicisini görüyor mu (dosyadan sonra mı açıldı)?"""
    try:
        since = os.stat(thumbnailer_file()).st_mtime
    except OSError:
        return False
    try:
        pids = subprocess.run(["pidof", "plasmashell"], capture_output=True, text=True, timeout=5).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return True
    starts = [s for s in (_process_start(p) for p in pids) if s is not None]
    return bool(starts) and min(starts) > since


def restart_shell():
    try:
        subprocess.run(["systemctl", "--user", "restart", "plasma-plasmashell.service"], timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


# ---- tazeleme ----

def notify_icons_changed():
    """KIconLoader::emitChange eşdeğeri: açık KDE uygulamaları simgeleri yeniden yükler."""
    msg = QDBusMessage.createSignal("/KIconLoader", "org.kde.KIconLoader", "iconChanged")
    msg.setArguments([0])
    QDBusConnection.sessionBus().send(msg)


def notify_files_changed(paths):
    """KDirNotify::FilesChanged: masaüstü ve Dolphin bu öğeleri (ve önizlemelerini) yeniden ister."""
    urls = []
    desk = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation).rstrip("/")
    for p in paths:
        urls.append(QUrl.fromLocalFile(p).toString())
        # Plasma masaüstü klasörü desktop:/ adresiyle listeler; file:// sinyalini kendine ait saymaz
        if desk and p.startswith(desk + "/"):
            urls.append("desktop:/" + p[len(desk) + 1:])
    if not urls:
        return
    msg = QDBusMessage.createSignal("/", "org.kde.KDirNotify", "FilesChanged")
    msg.setArguments([urls])
    QDBusConnection.sessionBus().send(msg)


def forget_desktop_thumbs(paths):
    """Klasörlerin KIO önbelleğindeki resimlerini siler; yeniden istendiklerinde Arbor yeniden çizer."""
    for p in paths:
        for f in deskthumb.cache_files(p):
            try:
                os.remove(f)
            except OSError:
                pass


def refresh_folders(paths):
    paths = [p for p in paths if p]
    forget_desktop_thumbs(paths)
    notify_files_changed(paths)


def restore(settings=None):
    """Anahtarı kapatmanın işi (Arbor'u kaldırırken install.sh de çağırır): önceki simge teması ve masaüstü önizleme
    listesi geri gelir, Arbor teması ve masaüstü resimleri silinir."""
    settings = settings or QSettings("Arbor", "arbor")
    if icontheme.is_active():
        icontheme.apply_theme(str(settings.value(PREF_ICONS, "breeze")))
    icontheme.remove()
    raw = settings.value(PREF_PREVIEWS, None)
    if raw is not None:
        try:
            write_desktop_previews(json.loads(raw))
        except ValueError:
            pass
    forget_desktop_thumbs(deskthumb.read_ledger())
    deskthumb.clear_ledger()
    for k in (PREF_ON, PREF_PREVIEWS):
        settings.remove(k)
    settings.sync()


class SystemFolders(QObject):
    changed = Signal()
    busyChanged = Signal()
    notice = Signal(str)
    _done = Signal(str)

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self._config = config
        self._busy = False
        self._settings = QSettings("Arbor", "arbor")
        self._done.connect(self._finish)
        self._regen = QTimer(self)
        self._regen.setSingleShot(True)
        self._regen.setInterval(600)
        self._regen.timeout.connect(self._regenerate)
        self._key = self._design_key()
        config.changed.connect(self._on_config)

    # ---- QML ----
    def _enabled(self):
        # kullanıcı Plasma ayarlarından başka bir tema seçtiyse kapalı sayılır
        return bool(self._settings.value(PREF_ON, False, bool)) and icontheme.is_active()

    enabled = Property(bool, _enabled, notify=changed)
    busy = Property(bool, lambda self: self._busy, notify=busyChanged)
    available = Property(bool, lambda self: os.access(icontheme.CHANGEICONS, os.X_OK), constant=True)

    @Slot(bool)
    def setEnabled(self, on):
        if self._busy or on == self._enabled():
            return
        self._set_busy(True)
        threading.Thread(target=self._enable if on else self._disable, daemon=True).start()

    @Slot("QVariantList")
    def foldersChanged(self, paths):
        """Arbor'da klasör rengi/işareti değişti: masaüstü resimleri tazelenir (anahtar kapalıysa da zararsız)."""
        if self._enabled():
            refresh_folders([p for p in paths if os.path.isdir(p)])

    # ---- iş parçacıkları ----
    def _set_busy(self, b):
        self._busy = b
        self.busyChanged.emit()

    def _design(self):
        from .providers import _glass_color
        return self._config.theme, _glass_color("")

    def _design_key(self):
        return (self._config.theme, self._config.glassColor, self._config.showFolderContents)

    def _enable(self):
        try:
            prev = icontheme.system_theme()
            if prev != icontheme.THEME_NAME:
                self._settings.setValue(PREF_ICONS, prev)
            prev = str(self._settings.value(PREF_ICONS, "breeze"))
            theme, glass = self._design()
            icontheme.generate(prev, theme, glass)
            if not icontheme.apply_theme(icontheme.THEME_NAME):
                self._done.emit(tr("Simge teması uygulanamadı (plasma-changeicons yok)."))
                return
            self._settings.setValue(PREF_ON, True)
            lists = read_desktop_previews()
            if lists is not None:
                if not self._settings.contains(PREF_PREVIEWS):
                    self._settings.setValue(PREF_PREVIEWS, json.dumps(lists))
                write_desktop_previews([arbor_preview_list(cur) for cur in lists] or [arbor_preview_list([])])
                if os.path.exists(thumbnailer_file()) and not shell_knows_thumbnailer():
                    restart_shell()
            self._settings.sync()
            self._done.emit(tr("Klasörler artık masaüstünde ve sistemde de Arbor gibi."))
        except OSError as ex:
            self._done.emit(tr("Klasör simgeleri üretilemedi (%1)", ex.strerror or str(ex)))

    def _disable(self):
        restore(self._settings)
        self._done.emit(tr("Klasörler masaüstünde ve sistemde eski hâline döndü."))

    @Slot(str)
    def _finish(self, message):
        self._set_busy(False)
        self.changed.emit()
        if message:
            self.notice.emit(message)

    def _on_config(self):
        key = self._design_key()
        if key != self._key:
            self._key = key
            if self._enabled():
                self._regen.start()

    def _regenerate(self):
        if self._busy:
            self._regen.start()
            return
        theme, glass = self._design()
        prev = str(self._settings.value(PREF_ICONS, "breeze"))

        def work():
            try:
                icontheme.generate(prev, theme, glass)
                notify_icons_changed()
                folders = deskthumb.read_ledger()
                deskthumb.clear_ledger()
                refresh_folders(folders)
            except OSError:
                pass
        threading.Thread(target=work, daemon=True).start()
