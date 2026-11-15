"""Resimleri Plasma duvar kâğıdı yapar: tüm masaüstleri, tek monitör ya da kilit ekranı.

Masaüstü için plasmashell betik arayüzü (evaluateScript), kilit ekranı için kscreenlockerrc kullanılır.
Resim önce ~/.local/share/wallpapers/arbor altına kopyalanır; özgün dosya silinse ya da taşınsa da
duvar kâğıdı kaybolmaz. Önceki ayarlar saklanır, Ctrl+Z ile geri alınabilir.
"""
import hashlib
import json
import os
import shutil
import subprocess

from PySide6.QtCore import QObject, QUrl, Signal, Slot
from PySide6.QtDBus import QDBusConnection, QDBusInterface
from PySide6.QtGui import QGuiApplication

from .util import is_regular, open_regular
from .i18n import tr

WALL_DIR = os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "wallpapers", "arbor")
FILL_MODES = {"crop": 2, "fit": 1, "stretch": 0, "center": 6, "tile": 3}


def _script(js):
    iface = QDBusInterface("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell",
                           QDBusConnection.sessionBus())
    if not iface.isValid():
        raise OSError(tr("Plasma masaüstüne ulaşılamadı"))
    r = iface.call("evaluateScript", js)
    if r.errorMessage():
        raise OSError(r.errorMessage())
    args = r.arguments()
    return args[0] if args else ""


def _kwrite(key, value, groups, file="kscreenlockerrc"):
    cmd = ["kwriteconfig6", "--file", file]
    for g in groups:
        cmd += ["--group", g]
    cmd += ["--key", key, value]
    subprocess.run(cmd, check=True, timeout=5)


def _kread(key, groups, file="kscreenlockerrc"):
    cmd = ["kreadconfig6", "--file", file]
    for g in groups:
        cmd += ["--group", g]
    cmd += ["--key", key]
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


LOCK_GROUPS = ["Greeter", "Wallpaper", "org.kde.image", "General"]


class Wallpaper(QObject):
    done = Signal(str, bool)      # mesaj, geri alınabilir mi
    failed = Signal(str)

    def __init__(self, ops=None, parent=None):
        super().__init__(parent)
        self._ops = ops

    # ---- bilgi ----
    def _plasma_screens(self):
        out = _script("var o=[]; for (var i=0;i<screenCount;i++){var g=screenGeometry(i);"
                      "o.push([i,g.x,g.y,g.width,g.height]);} print(JSON.stringify(o));")
        return json.loads(out or "[]")

    @Slot(result="QVariantList")
    def screens(self):
        """Plasma ekran numaraları, Qt'den alınan adlarla eşleştirilmiş hâlde."""
        try:
            plasma = self._plasma_screens()
        except (OSError, ValueError):
            return []
        qs = QGuiApplication.screens()
        primary = QGuiApplication.primaryScreen()
        res = []
        for idx, x, y, w, h in plasma:
            match = next((s for s in qs if s.geometry().x() == x and s.geometry().y() == y), None)
            if match:
                conn = match.name()
                model = " ".join(p for p in (match.manufacturer(), match.model()) if p and p != conn)
                internal = conn.startswith(("eDP", "LVDS", "DSI"))
                brand = (match.manufacturer() or "").split()[0] if match.manufacturer() else ""
                name = match.model() or conn
                if brand and brand.lower() not in name.lower():
                    name = f"{brand} {name}"
                # Qt bağlantı ve model adı vermezse (sanal/uzak ekran) etiket boş kalmasın
                label = tr("Dizüstü ekranı") if internal else (name or tr("Ekran %1", idx + 1))
                ratio = match.devicePixelRatio()
                pw, ph = round(w * ratio), round(h * ratio)
                is_primary = match == primary
            else:
                label, model, pw, ph, is_primary, internal = tr("Ekran %1", idx + 1), "", w, h, False, False
            res.append({"index": idx, "label": label, "model": model, "x": x, "y": y,
                        "width": pw, "height": ph, "primary": is_primary, "internal": internal})
        res.sort(key=lambda s: (s["x"], s["y"]))
        return res

    @Slot(str, result="QVariantMap")
    def imageInfo(self, path):
        if not is_regular(path):
            return {}
        from .sandbox import DECODER
        s = DECODER.size(path)
        return {"width": s[0], "height": s[1]} if s else {}

    def _current(self):
        js = ("var ds=desktops(); var w=[]; for (var j=0;j<ds.length;j++){var d=ds[j];"
              "d.currentConfigGroup=['Wallpaper','org.kde.image','General'];"
              "w.push([d.screen,d.wallpaperPlugin,d.readConfig('Image'),d.readConfig('FillMode')]);}"
              "print(JSON.stringify(w));")
        try:
            return json.loads(_script(js) or "[]")
        except (OSError, ValueError):
            return []

    # ---- uygulama ----
    @staticmethod
    def _keep_copy(path):
        os.makedirs(WALL_DIR, exist_ok=True)
        if os.path.dirname(os.path.abspath(path)) == WALL_DIR:
            return path
        with open_regular(path) as fh:
            digest = hashlib.sha1(fh.read(1 << 20)).hexdigest()[:10]
        stem, ext = os.path.splitext(os.path.basename(path))
        target = os.path.join(WALL_DIR, f"{stem}-{digest}{ext.lower()}")
        if not os.path.exists(target):
            shutil.copy2(path, target)
        return target

    @staticmethod
    def _desktop_js(screens, url, mode):
        sel = "true" if screens is None else "[" + ",".join(str(int(s)) for s in screens) + "].indexOf(d.screen) >= 0"
        mode_line = f'd.writeConfig("FillMode", "{int(mode)}");' if mode is not None else ""
        return ("var ds=desktops(); for (var i=0;i<ds.length;i++){var d=ds[i];"
                f"if (!({sel})) continue;"
                'd.wallpaperPlugin="org.kde.image";'
                'd.currentConfigGroup=["Wallpaper","org.kde.image","General"];'
                f'd.writeConfig("Image", {json.dumps(url)});{mode_line}}}')

    @Slot(str, "QVariantList", bool, str)
    def apply(self, path, screens, lock, fill):
        """screens: Plasma ekran numaraları; boş liste ve lock=False ise hiçbir şey yapmaz.
        screens içinde -1 varsa tüm masaüstleri. fill: crop/fit/stretch/center/tile."""
        screens = [int(s) for s in screens]
        if not screens and not lock:
            return
        try:
            kept = self._keep_copy(path)
        except OSError as ex:
            self.failed.emit(tr("Resim kopyalanamadı: %1", ex.strerror or ex))
            return
        url = QUrl.fromLocalFile(kept).toString()
        mode = FILL_MODES.get(fill, 2)
        before_desk = self._current() if screens else []
        before_lock = (_kread("Image", LOCK_GROUPS), _kread("FillMode", LOCK_GROUPS),
                       _kread("WallpaperPlugin", ["Greeter"])) if lock else None
        try:
            if screens:
                _script(self._desktop_js(None if -1 in screens else screens, url, mode))
            if lock:
                _kwrite("WallpaperPlugin", "org.kde.image", ["Greeter"])
                _kwrite("Image", url, LOCK_GROUPS)
                _kwrite("FillMode", str(mode), LOCK_GROUPS)
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as ex:
            self.failed.emit(tr("Duvar kâğıdı ayarlanamadı: %1", ex))
            return

        def undo():
            for scr, plugin, image, fmode in before_desk:
                if plugin == "org.kde.image" and image:
                    _script(self._desktop_js([scr], image, int(fmode) if str(fmode).isdigit() else None))
            if before_lock is not None:
                img, fm, plugin = before_lock
                _kwrite("WallpaperPlugin", plugin or "org.kde.image", ["Greeter"])
                if img:
                    _kwrite("Image", img, LOCK_GROUPS)
                if fm:
                    _kwrite("FillMode", fm, LOCK_GROUPS)

        parts = []
        if screens:
            if -1 in screens:
                parts.append(tr("tüm masaüstleri"))
            else:
                names = {s["index"]: s["label"] for s in self.screens()}
                parts += [names.get(s, tr("Ekran %1", s + 1)) for s in screens]
        if lock:
            parts.append(tr("kilit ekranı"))
        text = tr("Duvar kâğıdı ayarlandı: %1", ", ".join(parts))
        if self._ops is not None:
            self._ops.push_callback_undo(undo, tr("duvar kâğıdı değişikliğini"), "wallpaper")
        self.done.emit(text, self._ops is not None)
