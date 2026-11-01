"""Kenar çubuğu verisi: standart klasörler, sabitlenenler, sürücüler, son gidilen klasörler."""
import json
import os
import subprocess

from PySide6.QtCore import QObject, QProcess, QSettings, QStorageInfo, QTimer, Property, Signal, Slot

from .util import HOME, SPECIAL_DIRS, TRASH_FILES, TRASH_ICON, display_name, fmt_size, special_icon

SKIP_FS = {"tmpfs", "devtmpfs", "squashfs", "overlay", "efivarfs", "proc", "sysfs", "cgroup2",
           "fuse.portal", "fuse.gvfsd-fuse", "ramfs", "autofs"}
SKIP_ROOTS = ("/boot", "/efi", "/var", "/snap", "/srv", "/root", "/tmp", "/opt", "/usr")


def _unmounted_devices(mounted_devs):
    """Dosya sistemi olan ama bağlı olmayan bölümler (lsblk)."""
    try:
        r = subprocess.run(["lsblk", "-J", "-b", "-o", "PATH,LABEL,FSTYPE,MOUNTPOINTS,SIZE,RM,HOTPLUG,TYPE,PARTLABEL,MODEL"],
                           capture_output=True, text=True, timeout=3)
        data = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    out = []

    def walk(devs, model=""):
        for d in devs:
            fs = d.get("fstype") or ""
            mps = [m for m in (d.get("mountpoints") or []) if m]
            if fs and fs not in ("swap", "crypto_LUKS", "LVM2_member", "linux_raid_member", "zfs_member") \
                    and not mps and d.get("path") not in mounted_devs and d.get("type") in ("part", "disk", "crypt", "lvm"):
                label = d.get("label") or d.get("partlabel") or ""
                size = int(d.get("size") or 0)
                if size >= 64 * 1024 * 1024:
                    out.append({"device": d["path"], "label": label, "fstype": fs, "size": size,
                                "removable": bool(d.get("rm") or d.get("hotplug")), "model": model})
            walk(d.get("children") or [], d.get("model") or model)
    walk(data.get("blockdevices", []))
    return out


class Places(QObject):
    changed = Signal()
    drivesChanged = Signal()
    recentChanged = Signal()
    mounted = Signal(str, str)        # aygıt, bağlanma yolu
    mountFailed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._s = QSettings("Pusula", "pusula")
        self._pinned = self._load("pinned")
        self._recent = self._load("recent")
        try:
            self._network = [n for n in json.loads(self._s.value("network", "[]")) if isinstance(n, dict)]
        except (TypeError, ValueError):
            self._network = []
        self._drives = []
        self._scan_drives()
        self._timer = QTimer(self)
        self._timer.setInterval(4000)
        self._timer.timeout.connect(self._scan_drives)
        self._timer.start()

    def _load(self, key):
        try:
            v = json.loads(self._s.value(key, "[]"))
            return [p for p in v if isinstance(p, str)]
        except (TypeError, ValueError):
            return []

    def _save(self, key, val):
        self._s.setValue(key, json.dumps(val))

    def _standard(self):
        out = [{"name": "Ev", "path": HOME, "icon": special_icon(HOME)}]
        for p, (_kind, label) in SPECIAL_DIRS.items():
            if os.path.isdir(p) and _kind not in ("templates", "public"):
                out.append({"name": label, "path": p, "icon": special_icon(p)})
        out.append({"name": "Çöp", "path": TRASH_FILES, "icon": TRASH_ICON + "|user-trash"})
        return out

    standard = Property("QVariantList", _standard, notify=changed)

    def _pinned_list(self):
        return [{"name": display_name(p), "path": p, "icon": special_icon(p),
                 "missing": not os.path.isdir(p)} for p in self._pinned]

    pinned = Property("QVariantList", _pinned_list, notify=changed)

    @Slot(str, result=bool)
    def isPinned(self, path):
        return path in self._pinned

    @Slot(str)
    def pin(self, path):
        if path and path not in self._pinned and os.path.isdir(path):
            self._pinned.append(path)
            self._save("pinned", self._pinned)
            self.changed.emit()

    @Slot(str)
    def unpin(self, path):
        if path in self._pinned:
            self._pinned.remove(path)
            self._save("pinned", self._pinned)
            self.changed.emit()

    @Slot(int, int)
    def movePinned(self, src, dst):
        if 0 <= src < len(self._pinned) and 0 <= dst < len(self._pinned) and src != dst:
            self._pinned.insert(dst, self._pinned.pop(src))
            self._save("pinned", self._pinned)
            self.changed.emit()

    # ---- ağ konumları ----
    networkChanged = Signal()
    network = Property("QVariantList", lambda s: list(s._network), notify=networkChanged)

    @Slot(str, str)
    def addNetwork(self, name, url):
        self._network = [n for n in self._network if n["url"] != url] + [{"name": name or url, "url": url}]
        self._s.setValue("network", json.dumps(self._network, ensure_ascii=False))
        self.networkChanged.emit()

    @Slot(str)
    def removeNetwork(self, url):
        self._network = [n for n in self._network if n["url"] != url]
        self._s.setValue("network", json.dumps(self._network, ensure_ascii=False))
        self.networkChanged.emit()

    # ---- son gidilenler ----
    recent = Property("QVariantList", lambda s: list(s._recent), notify=recentChanged)

    @Slot(str)
    def visit(self, path):
        if not path:
            return
        if path in self._recent:
            self._recent.remove(path)
        self._recent.insert(0, path)
        del self._recent[40:]
        self._save("recent", self._recent)
        self.recentChanged.emit()

    # ---- sürücüler ----
    def _scan_drives(self):
        by_dev = {}
        for v in QStorageInfo.mountedVolumes():
            if not v.isValid() or not v.isReady():
                continue
            fs = bytes(v.fileSystemType()).decode(errors="ignore")
            dev = bytes(v.device()).decode(errors="ignore")
            root = v.rootPath()
            if fs in SKIP_FS or not dev.startswith("/dev/"):
                continue
            if root != "/" and root.startswith(SKIP_ROOTS):
                continue
            if root == HOME:
                continue
            prev = by_dev.get(dev)
            if prev is None or len(root) < len(prev.rootPath()):
                by_dev[dev] = v
        drives = []
        for dev, v in by_dev.items():
            root = v.rootPath()
            total, free = v.bytesTotal(), v.bytesAvailable()
            removable = root.startswith(("/run/media/", "/media/", "/mnt/"))
            name = "Sistem" if root == "/" else (v.displayName() or os.path.basename(root))
            drives.append({
                "name": name, "path": root, "device": dev, "mounted": True,
                "icon": "drive-removable-media-usb|drive-removable-media|drive-harddisk" if removable
                        else "drive-harddisk-root|drive-harddisk" if root == "/" else "drive-harddisk",
                "removable": removable,
                "used": (total - free) / total if total else 0,
                "freeText": fmt_size(free) + " boş",
                "totalText": fmt_size(total),
            })
        for u in _unmounted_devices(set(by_dev)):
            name = u["label"] or (f"{u['model']} " if u["model"] else "") + fmt_size(u["size"]) + " birim"
            drives.append({
                "name": name.strip(), "path": "", "device": u["device"], "mounted": False,
                "icon": "drive-removable-media-usb|drive-removable-media" if u["removable"] else "drive-harddisk",
                "removable": u["removable"], "used": 0, "freeText": "bağlı değil", "totalText": fmt_size(u["size"]),
            })
        drives.sort(key=lambda d: (d["path"] != "/", not d.get("mounted", True), d["name"].casefold()))
        if drives != self._drives:
            self._drives = drives
            self.drivesChanged.emit()

    drives = Property("QVariantList", lambda s: s._drives, notify=drivesChanged)

    @Slot(str)
    def mount(self, device):
        p = QProcess(self)

        def done(code, _status):
            err = bytes(p.readAllStandardError()).decode(errors="ignore").strip()
            p.deleteLater()
            if code != 0:
                self.mountFailed.emit(err.splitlines()[-1] if err else "Sürücü bağlanamadı")
                return
            try:
                mp = subprocess.run(["lsblk", "-no", "MOUNTPOINT", device], capture_output=True,
                                    text=True, timeout=3).stdout.strip().splitlines()
            except (OSError, subprocess.TimeoutExpired):
                mp = []
            self._scan_drives()
            if mp:
                self.mounted.emit(device, mp[0])
        p.finished.connect(done)
        p.start("udisksctl", ["mount", "-b", device])

    @Slot(str)
    def unmount(self, device):
        from PySide6.QtCore import QProcess
        QProcess.startDetached("udisksctl", ["unmount", "-b", device])
        QTimer.singleShot(1500, self._scan_drives)
