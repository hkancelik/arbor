"""Plasma ile bütünleşme: Dolphin servis menüleri ve KDE Connect ile telefona gönderme."""
import fnmatch
import os
import shutil

from PySide6.QtCore import QMimeDatabase, QObject, QProcess, Signal, Slot

from .apps import LANGS, build_command
from .util import open_regular
from .i18n import tr


def _menu_dirs():
    """Önce kullanıcı klasörü (aynı adlı dosya sistemdekini gizler)."""
    data_home = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
    out = []
    for i, d in enumerate([data_home] + os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")):
        for sub in ("kio/servicemenus", "kservices5/ServiceMenus"):
            p = os.path.join(d, sub)
            if os.path.isdir(p) and p not in (x for x, _ in out):
                # sizin yazabildiğiniz her klasör (ör. ~/.local/share/flatpak/exports/share) kullanıcı klasörü sayılır
                out.append((p, i == 0 or os.access(p, os.W_OK) or os.stat(p).st_uid == os.getuid()))
    return out


def _parse_groups(path):
    groups, cur = {}, None
    try:
        with open_regular(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("[") and line.endswith("]"):
                    cur = groups.setdefault(line[1:-1], {})
                elif cur is not None and "=" in line:
                    k, v = line.split("=", 1)
                    cur[k.strip()] = v.strip()
    except OSError:
        return {}
    return groups


def _loc(g, key):
    return next((g[f"{key}[{l}]"] for l in LANGS if f"{key}[{l}]" in g), g.get(key, ""))


def _split(v):
    return [x.strip() for x in v.replace(",", ";").split(";") if x.strip()]


def _try_exec(v):
    if not v:
        return True
    return os.access(v, os.X_OK) if os.path.isabs(v) else shutil.which(v) is not None


def _load_menus():
    menus, seen = [], set()
    for d, user in _menu_dirs():
        for f in sorted(os.listdir(d)):
            if not f.endswith(".desktop") or f in seen:
                continue
            seen.add(f)
            full = os.path.join(d, f)
            # Dolphin'de olduğu gibi: kullanıcı klasöründeki menüler ancak çalıştırılabilirse yüklenir
            if user and not os.access(full, os.X_OK):
                continue
            g = _parse_groups(full)
            e = g.get("Desktop Entry", {})
            if e.get("Type", "Service") != "Service" or e.get("Hidden") == "true" or not _try_exec(e.get("TryExec")):
                continue
            mimes = _split(e.get("MimeType", ""))
            mimes += [m for m in _split(e.get("X-KDE-ServiceTypes", "")) if "/" in m and not m.startswith("KonqPopupMenu")]
            if not mimes:
                continue
            protos = _split(e.get("X-KDE-Protocols", ""))
            if protos and "file" not in protos:
                continue
            excluded = _split(e.get("ExcludeServiceTypes", "")) + _split(e.get("X-KDE-ExcludeServiceTypes", ""))
            actions = []
            for a in _split(e.get("Actions", "")):
                if a == "_SEPARATOR_":
                    continue
                ag = g.get(f"Desktop Action {a}")
                if not ag or not ag.get("Exec") or not _try_exec(ag.get("TryExec")):
                    continue
                actions.append({"name": _loc(ag, "Name") or a, "icon": ag.get("Icon", ""), "exec": ag["Exec"]})
            if not actions:
                continue
            def num(k):
                try:
                    return int(e.get(k, ""))
                except ValueError:
                    return None
            menus.append({
                "id": f, "mimes": mimes, "excluded": excluded, "actions": actions,
                "submenu": _loc(e, "X-KDE-Submenu"),
                "exact": num("X-KDE-RequiredNumberOfUrls"),
                "min": num("X-KDE-MinNumberOfUrls"), "max": num("X-KDE-MaxNumberOfUrls"),
            })
    return menus


def _mime_matches(patterns, names, is_dir):
    for p in patterns:
        if p == "all/all":
            return True
        if p == "all/allfiles" and not is_dir:
            return True
        if any(fnmatch.fnmatchcase(n, p) for n in names):
            return True
    return False


class Plasma(QObject):
    failed = Signal(str)
    notify = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mdb = QMimeDatabase()
        self._menus = None
        self._mtime = None
        self._flat = {}

    def _ensure(self):
        stamp = tuple(os.stat(d).st_mtime for d, _ in _menu_dirs())
        if self._menus is None or stamp != self._mtime:
            self._menus, self._mtime = _load_menus(), stamp

    # ---- servis menüleri ----
    @Slot("QVariantList", result="QVariantList")
    def serviceActions(self, paths):
        """Seçime uyan eylemler; alt menülüler {"submenu": ad, "items": [...]} olarak gruplanır."""
        paths = [p for p in paths if p]
        if not paths:
            return []
        self._ensure()
        infos = []
        for p in paths:
            mt = self._mdb.mimeTypeForFile(p)
            infos.append(([mt.name()] + mt.allAncestors(), os.path.isdir(p)))
        n = len(paths)
        top, subs, self._flat = [], {}, {}
        for m in self._menus:
            if m["exact"] is not None and n != m["exact"]:
                continue
            if (m["min"] is not None and n < m["min"]) or (m["max"] is not None and n > m["max"]):
                continue
            if not all(_mime_matches(m["mimes"], names, d) and not _mime_matches(m["excluded"], names, d)
                       for names, d in infos):
                continue
            for i, a in enumerate(m["actions"]):
                key = f"{m['id']}#{i}"
                self._flat[key] = a
                item = {"key": key, "name": a["name"], "icon": a["icon"]}
                if m["submenu"]:
                    subs.setdefault(m["submenu"], []).append(item)
                else:
                    top.append(item)
        top.sort(key=lambda a: a["name"].casefold())
        return top + [{"submenu": k, "items": v} for k, v in sorted(subs.items())]

    @Slot(str, "QVariantList")
    def runServiceAction(self, key, paths):
        a = self._flat.get(key)
        if not a or not paths:
            return
        multi = any(c in a["exec"] for c in ("%F", "%U"))
        batches = [list(paths)] if multi else [[p] for p in paths]
        cwd = os.path.dirname(paths[0])
        for batch in batches:
            args = build_command(a["exec"], batch, a["name"], a["icon"])
            if not args or not QProcess.startDetached(args[0], args[1:], cwd)[0]:
                self.failed.emit(tr("“%1” başlatılamadı", a['name']))
                return

    # ---- KDE Connect ----
    @Slot(result="QVariantList")
    def phones(self):
        """Eşleşmiş KDE Connect aygıtları; erişilemeyenler de listelenir ama devre dışı görünür."""
        from PySide6.QtDBus import QDBusConnection, QDBusInterface
        bus = QDBusConnection.sessionBus()
        daemon = QDBusInterface("org.kde.kdeconnect", "/modules/kdeconnect", "org.kde.kdeconnect.daemon", bus)
        if not daemon.isValid():
            return []
        reply = daemon.call("devices", False, True)
        ids = reply.arguments()[0] if reply.arguments() else []
        out = []
        for dev in ids or []:
            d = QDBusInterface("org.kde.kdeconnect", f"/modules/kdeconnect/devices/{dev}",
                               "org.kde.kdeconnect.device", bus)
            if not d.isValid():
                continue
            kind = d.property("type") or "phone"
            out.append({"id": dev, "name": d.property("name") or dev, "reachable": bool(d.property("isReachable")),
                        "icon": ("tablet" if kind == "tablet" else "smartphone") + "|phone|kdeconnect"})
        out.sort(key=lambda x: (not x["reachable"], x["name"].casefold()))
        return out

    @Slot(str, str, "QVariantList")
    def sendToPhone(self, dev, name, paths):
        cli = shutil.which("kdeconnect-cli")
        files = [p for p in paths if os.path.isfile(p)]
        if not cli or not files:
            self.failed.emit(tr("Yalnızca dosyalar gönderilebilir") if cli else tr("kdeconnect-cli bulunamadı"))
            return
        for p in files:
            QProcess.startDetached(cli, ["-d", dev, "--share", p])
        self.notify.emit(tr("%1 dosya %2 aygıtına gönderiliyor", len(files), name) if len(files) > 1
                         else tr("“%1” %2 aygıtına gönderiliyor", os.path.basename(files[0]), name))
