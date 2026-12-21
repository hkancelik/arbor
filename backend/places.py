"""Kenar çubuğu verisi: standart klasörler, sabitlenenler, sürücüler, son gidilen klasörler."""
import configparser
import glob
import json
import os
import re
import subprocess
import threading
from urllib.parse import unquote

from PySide6.QtCore import QObject, QProcess, QSettings, QStorageInfo, QTimer, Property, Signal, Slot

from .foldericons import migrate_name
from .util import HOME, SPECIAL_DIRS, TRASH_FILES, display_name, fmt_size, open_regular, special_icon
from .i18n import tr

SKIP_FS = {"tmpfs", "devtmpfs", "squashfs", "overlay", "efivarfs", "proc", "sysfs", "cgroup2",
           "fuse.portal", "fuse.gvfsd-fuse", "ramfs", "autofs"}
SKIP_ROOTS = ("/boot", "/efi", "/var", "/snap", "/srv", "/root", "/tmp", "/opt", "/usr")

SYSFS_USB_DIR = "/sys/bus/usb/devices"
_DEFAULT_RUNTIME_DIR = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
RUNTIME_USER_DIR = _DEFAULT_RUNTIME_DIR

_MTP_ICON = "smartphone|phone|drive-removable-media-usb"
_IOS_ICON = "phone-apple-iphone|smartphone|phone|drive-removable-media-usb"
_VIEW_MODES = frozenset({"grid", "list", "columns", "media"})
_SORT_KEYS = frozenset({"name", "modified", "size", "type"})
_BOOL_FOLDER_KEYS = frozenset({"sortAscending", "showHidden", "foldersFirst", "hiddenLast"})
_DOLPHIN_VIEW_MODES = {"0": "grid", "1": "list", "2": "columns"}
_DOLPHIN_SORT_ROLES = {
    "name": "name",
    "modificationtime": "modified",
    "size": "size",
    "type": "type",
}


def _runtime_user_dir():
    if RUNTIME_USER_DIR != _DEFAULT_RUNTIME_DIR:
        return RUNTIME_USER_DIR
    return os.environ.get("XDG_RUNTIME_DIR") or RUNTIME_USER_DIR


def _read_sysfs(path):
    try:
        with open_regular(path, "r", encoding="utf-8") as fh:
            return fh.read(512).strip()
    except (OSError, UnicodeDecodeError, ValueError):
        return ""


def _is_mtp_interface(iface_dir):
    if not os.path.isdir(iface_dir):
        return False
    if "mtp" in _read_sysfs(os.path.join(iface_dir, "interface")).casefold():
        return True
    cls = _read_sysfs(os.path.join(iface_dir, "bInterfaceClass")).lower()
    sub = _read_sysfs(os.path.join(iface_dir, "bInterfaceSubClass")).lower()
    proto = _read_sysfs(os.path.join(iface_dir, "bInterfaceProtocol")).lower()
    return cls in ("06", "6") and sub in ("01", "1") and proto in ("01", "1")


def _norm_token(s):
    return re.sub(r"[^a-z0-9]+", "", s.casefold())


def _scan_mounted_mtp(runtime_dir):
    if not runtime_dir:
        return []
    out = []
    seen_paths = set()
    esc = glob.escape(runtime_dir)

    def add_mount(path, ident):
        if not os.path.isdir(path):
            return
        try:
            real = os.path.realpath(path)
        except OSError:
            real = os.path.abspath(path)
        if real in seen_paths:
            return
        seen_paths.add(real)
        clean = unquote(ident)
        name = clean if clean.startswith("[usb:") else (clean.replace("_", " ").strip() or clean)
        out.append({
            "name": name,
            "path": path,
            "device": "mtp://" + clean,
            "mounted": True,
            "icon": _MTP_ICON,
            "removable": True,
            "used": 0,
            "freeText": tr("bağlı"),
            "totalText": "",
            "_ident": clean,
        })

    for p in sorted(glob.glob(os.path.join(esc, "kio-fuse-*", "mtp", "*"))):
        add_mount(p, os.path.basename(p))
    for p in sorted(glob.glob(os.path.join(esc, "gvfs", "mtp:*"))):
        rest = os.path.basename(p)[4:]
        ident = rest[5:] if rest.startswith("host=") else rest
        if ident:
            add_mount(p, ident)
    return out


_IOS_PRODUCT_RE = re.compile(r"^12[9a][0-9a-f]$")


def _is_ios_sysfs(dev_dir):
    return (_read_sysfs(os.path.join(dev_dir, "idVendor")).lower() == "05ac"
            and bool(_IOS_PRODUCT_RE.match(_read_sysfs(os.path.join(dev_dir, "idProduct")).lower())))


def _scan_sysfs_mtp(sysfs_dir):
    if not sysfs_dir or not os.path.isdir(sysfs_dir):
        return []
    try:
        top_entries = sorted(os.listdir(sysfs_dir))
    except OSError:
        return []
    out = []
    for dev_name in top_entries:
        if ":" in dev_name:
            continue
        dev_dir = os.path.join(sysfs_dir, dev_name)
        if not os.path.isdir(dev_dir):
            continue
        if _is_ios_sysfs(dev_dir):
            continue  # iPhone/iPad PTP kamera arayüzü de sunar; AFC ile ayrıca listelenir
        cand_ifaces = []
        try:
            for sub in sorted(os.listdir(dev_dir)):
                sp = os.path.join(dev_dir, sub)
                if os.path.isdir(sp) and (
                    ":" in sub
                    or os.path.isfile(os.path.join(sp, "bInterfaceClass"))
                    or os.path.isfile(os.path.join(sp, "interface"))
                ):
                    cand_ifaces.append(sp)
        except OSError:
            pass
        if not any(_is_mtp_interface(d) for d in cand_ifaces):
            sibling_ifaces = [os.path.join(sysfs_dir, s) for s in top_entries if s.startswith(dev_name + ":")]
            if not any(_is_mtp_interface(d) for d in sibling_ifaces):
                continue
        manufacturer = _read_sysfs(os.path.join(dev_dir, "manufacturer"))
        product = _read_sysfs(os.path.join(dev_dir, "product"))
        busnum = _read_sysfs(os.path.join(dev_dir, "busnum"))
        devnum = _read_sysfs(os.path.join(dev_dir, "devnum"))
        serial = _read_sysfs(os.path.join(dev_dir, "serial"))
        if manufacturer and product:
            label = product if product.casefold().startswith(manufacturer.casefold()) else f"{manufacturer} {product}"
        else:
            label = product or manufacturer or f"MTP ({dev_name})"
        if busnum.isdigit() and devnum.isdigit():
            bus_i, dev_i = int(busnum), int(devnum)
            dev_id = f"[usb:{bus_i:03d},{dev_i:03d}]"
        else:
            bus_i = dev_i = None
            dev_id = serial or dev_name
        out.append({
            "name": label,
            "device": f"mtp://{dev_id}",
            "serial": serial,
            "product": product,
            "bus": bus_i,
            "dev": dev_i,
        })
    return out


def _mtp_matches_sysfs(mounted_entry, sysfs_dev):
    ident = mounted_entry["_ident"]
    if sysfs_dev["bus"] is not None and sysfs_dev["dev"] is not None:
        pat = rf"usb[:_-]*0*{sysfs_dev['bus']}[:,_-]+0*{sysfs_dev['dev']}(?:\D|$)"
        if re.search(pat, ident.casefold()):
            return True
    serial = sysfs_dev["serial"]
    if serial:
        if serial.casefold() in ident.casefold():
            return True
        ns = _norm_token(serial)
        if len(ns) >= 3 and ns in _norm_token(ident):
            return True
    m_norm = _norm_token(ident)
    if m_norm:
        for cand in (sysfs_dev["name"], sysfs_dev["product"]):
            c_norm = _norm_token(cand)
            if c_norm and (c_norm == m_norm or (len(c_norm) >= 4 and (c_norm in m_norm or m_norm in c_norm))):
                return True
    return False


def _mtp_devices(sysfs_dir=None, runtime_dir=None):
    """Bağlı (kio-fuse/gvfs) ve henüz bağlanmamış (sysfs) MTP aygıtlarını döndürür."""
    sdir = SYSFS_USB_DIR if sysfs_dir is None else sysfs_dir
    rdir = _runtime_user_dir() if runtime_dir is None else runtime_dir
    mounted = _scan_mounted_mtp(rdir)
    sysfs = _scan_sysfs_mtp(sdir)
    unmounted = []
    for s in sysfs:
        matched = False
        for m in mounted:
            if _mtp_matches_sysfs(m, s):
                matched = True
                if m["name"].startswith("[usb:"):
                    m["name"] = s["name"]
                break
        if not matched:
            unmounted.append({
                "name": s["name"],
                "path": "",
                "device": s["device"],
                "mounted": False,
                "icon": _MTP_ICON,
                "removable": True,
                "used": 0,
                "freeText": tr("bağlı değil"),
                "totalText": "",
            })
    for m in mounted:
        m.pop("_ident", None)
    return mounted + unmounted


def _ios_udid(serial):
    """sysfs seri numarasını libimobiledevice UDID biçimine çevirir (yeni aygıtlarda 8-16 tireli)."""
    s = serial.strip()
    if re.fullmatch(r"[0-9A-Fa-f]{24}", s):
        return f"{s[:8]}-{s[8:]}"
    return s


def _scan_sysfs_ios(sysfs_dir):
    if not sysfs_dir or not os.path.isdir(sysfs_dir):
        return []
    try:
        entries = sorted(os.listdir(sysfs_dir))
    except OSError:
        return []
    out = []
    for dev_name in entries:
        if ":" in dev_name:
            continue
        dev_dir = os.path.join(sysfs_dir, dev_name)
        if not _is_ios_sysfs(dev_dir):
            continue
        serial = _read_sysfs(os.path.join(dev_dir, "serial"))
        if not serial:
            continue
        product = _read_sysfs(os.path.join(dev_dir, "product")) or "iPhone"
        udid = _ios_udid(serial)
        out.append({"name": product, "device": f"afc://{udid}", "_key": _norm_token(udid)})
    return out


def _scan_mounted_afc(runtime_dir):
    if not runtime_dir:
        return []
    esc = glob.escape(runtime_dir)
    out, seen = [], set()
    cands = [(p, os.path.basename(p)) for p in sorted(glob.glob(os.path.join(esc, "kio-fuse-*", "afc", "*")))]
    for p in sorted(glob.glob(os.path.join(esc, "gvfs", "afc:host=*"))):
        cands.append((p, os.path.basename(p)[len("afc:host="):].split(",")[0]))
    for path, ident in cands:
        ident = unquote(ident).split(":")[0]
        if not ident or not os.path.isdir(path):
            continue
        real = os.path.realpath(path)
        if real in seen:
            continue
        seen.add(real)
        out.append({
            "name": ident, "path": path, "device": f"afc://{ident}", "mounted": True,
            "icon": _IOS_ICON, "removable": True, "used": 0,
            "freeText": tr("bağlı"), "totalText": "", "_key": _norm_token(ident),
        })
    return out


_IOS_USAGE = {}
_IOS_USAGE_TTL = 30.0
_IOS_USAGE_LOCK = threading.Lock()


def _ios_disk_usage(udid, fetch=True):
    """(toplam, boş) bayt; libimobiledevice'in ideviceinfo aracıyla okunur, 30 sn önbelleklenir.
    fetch=False yalnızca önbelleğe bakar (ana iş parçacığında dış program çalışmasın)."""
    import time
    key = _norm_token(udid)
    now = time.monotonic()
    with _IOS_USAGE_LOCK:
        hit = _IOS_USAGE.get(key)
    if hit and (not fetch or now - hit[0] < _IOS_USAGE_TTL):
        return hit[1], hit[2]
    if not fetch:
        return None
    try:
        r = subprocess.run(["ideviceinfo", "-u", udid, "-q", "com.apple.disk_usage"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return (hit[1], hit[2]) if hit else None
    vals = {}
    for line in r.stdout.splitlines():
        k, _, v = line.partition(":")
        v = v.strip()
        if v.isdigit():
            vals[k.strip()] = int(v)
    total = vals.get("TotalDiskCapacity") or vals.get("TotalDataCapacity")
    free = vals.get("AmountDataAvailable", vals.get("TotalDataAvailable"))
    if r.returncode != 0 or not total or free is None:
        return (hit[1], hit[2]) if hit else None
    with _IOS_USAGE_LOCK:
        _IOS_USAGE[key] = (now, total, free)
    return total, free


_AFC_PATH_RE = re.compile(r"/(?:afc/|gvfs/afc:host=)([^/,]+)")


def ios_volume_for_path(path):
    """iPhone içindeki bir yol için önbellekteki (toplam, boş) değerini döndürür; değilse None."""
    m = _AFC_PATH_RE.search(path or "")
    if not m:
        return None
    return _ios_disk_usage(unquote(m.group(1)).split(":")[0], fetch=False)


def _apply_ios_usage(entry, udid):
    usage = _ios_disk_usage(udid)
    if not usage:
        return
    total, free = usage
    entry["used"] = (total - free) / total if total else 0
    entry["freeText"] = fmt_size(free) + tr(" boş")
    entry["totalText"] = fmt_size(total)


def _ios_devices(sysfs_dir=None, runtime_dir=None):
    """USB ile bağlı iPhone/iPad aygıtları (AFC, kio-fuse/gvfs üzerinden)."""
    sdir = SYSFS_USB_DIR if sysfs_dir is None else sysfs_dir
    rdir = _runtime_user_dir() if runtime_dir is None else runtime_dir
    mounted = _scan_mounted_afc(rdir)
    # kio-fuse, aygıt çıkarıldıktan sonra da afc/<udid> dizinini bırakır; bu yüzden yalnızca
    # USB'de (sysfs) gerçekten bulunan aygıtlar listelenir, eşi olmayan bağlama kalıntıları atlanır.
    live, out = [], []
    for s in _scan_sysfs_ios(sdir):
        m = next((m for m in mounted if m["_key"] == s["_key"]), None)
        udid = s["device"][len("afc://"):]
        if m:
            m["name"] = s["name"]
            m["device"] = s["device"]
            m.pop("_key", None)
            _apply_ios_usage(m, udid)
            live.append(m)
            continue
        entry = {
            "name": s["name"], "path": "", "device": s["device"], "mounted": False,
            "icon": _IOS_ICON, "removable": True, "used": 0,
            "freeText": tr("bağlı değil"), "totalText": "",
        }
        _apply_ios_usage(entry, udid)
        out.append(entry)
    return live + out


def _is_portable_device(device):
    return isinstance(device, str) and device.startswith(("mtp://", "afc://"))


def _scan_mounted_portable(device):
    rdir = _runtime_user_dir()
    return _scan_mounted_afc(rdir) if device.startswith("afc://") else _scan_mounted_mtp(rdir)


def _find_mounted_mtp_path(device, before=None):
    if device.startswith("afc://"):
        key = _norm_token(device[len("afc://"):].split("/")[0])
        cur = _scan_mounted_afc(_runtime_user_dir())
        for m in cur:
            if m["_key"] == key:
                return m["path"]
        if before is not None:
            for m in cur:
                if m["path"] not in before:
                    return m["path"]
        return ""
    cur = _scan_mounted_mtp(_runtime_user_dir())
    target = unquote(device)
    for m in cur:
        if m["device"] == device or unquote(m["device"]) == target:
            return m["path"]
    if before is not None:
        for m in cur:
            if m["path"] not in before:
                return m["path"]
    return ""


def _mount_mtp_backend(device):
    kio_err = ""
    is_afc = device.startswith("afc://")
    root_url = "afc:/" if is_afc else "mtp:/"
    root_name = "afc" if is_afc else "mtp"
    if is_afc and not device.endswith("/"):
        device = device + "/"
    before = {m["path"] for m in _scan_mounted_portable(device)}
    conn_name = f"arbor-mtp-{threading.get_ident()}"
    try:
        from PySide6.QtDBus import QDBusConnection, QDBusInterface
        bus = QDBusConnection.connectToBus(QDBusConnection.BusType.SessionBus, conn_name)
        iface = None
        try:
            iface = QDBusInterface("org.kde.KIOFuse", "/org/kde/KIOFuse", "org.kde.KIOFuse.VFS", bus)
            iface.setTimeout(15000)
            if iface.isValid():
                for url in (device, root_url):
                    reply = iface.call("mountUrl", url)
                    err = reply.errorMessage()
                    args = reply.arguments()
                    local = args[0] if args and not err else ""
                    if local and isinstance(local, str):
                        if url == root_url and os.path.isdir(local) and os.path.basename(local.rstrip("/")) == root_name:
                            matched = _find_mounted_mtp_path(device, before=before)
                            if matched:
                                return matched, ""
                            try:
                                subs = [os.path.join(local, d) for d in sorted(os.listdir(local))
                                        if os.path.isdir(os.path.join(local, d))]
                            except OSError:
                                subs = []
                            if len(subs) == 1:
                                return subs[0], ""
                            continue
                        return local, ""
                    if err:
                        kio_err = err
        finally:
            del iface
            QDBusConnection.disconnectFromBus(conn_name)
    except Exception:
        pass

    try:
        r = subprocess.run(["gio", "mount", device], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return "", kio_err or tr("Sürücü bağlanamadı")
    if r.returncode == 0:
        local = _find_mounted_mtp_path(device, before=before)
        if local:
            return local, ""
        return "", kio_err or tr("Sürücü bağlanamadı")
    err = (r.stderr or r.stdout or "").strip()
    err_line = err.splitlines()[-1] if err else ""
    return "", err_line or kio_err or tr("Sürücü bağlanamadı")


def _unmount_mtp_backend(device):
    local_path = _find_mounted_mtp_path(device)
    gio_err = ""
    try:
        r = subprocess.run(["gio", "mount", "-u", device], capture_output=True, text=True, timeout=15)
        if r.returncode == 0:
            return ""
        raw = (r.stderr or r.stdout or "").strip()
        if raw:
            gio_err = raw.splitlines()[-1]
    except (OSError, subprocess.TimeoutExpired):
        pass

    local_path = local_path or _find_mounted_mtp_path(device)
    fuse_err = ""
    if local_path:
        for cmd in ("fusermount3", "fusermount"):
            try:
                r = subprocess.run([cmd, "-u", local_path], capture_output=True, text=True, timeout=15)
            except FileNotFoundError:
                continue
            except (OSError, subprocess.TimeoutExpired):
                break
            if r.returncode == 0:
                return ""
            raw = (r.stderr or r.stdout or "").strip()
            if raw:
                fuse_err = raw.splitlines()[-1]
            break
    return fuse_err or gio_err or tr("“%1” bağlantısı kesilemedi", device)


def _norm_folder_path(path):
    if not path or not isinstance(path, str):
        return ""
    return os.path.abspath(os.path.expanduser(path))


def _sanitize_folder_props(props):
    if not isinstance(props, dict):
        return {}
    out = {}
    vm = props.get("viewMode")
    if isinstance(vm, str) and vm in _VIEW_MODES:
        out["viewMode"] = vm
    sk = props.get("sortKey")
    if isinstance(sk, str) and sk in _SORT_KEYS:
        out["sortKey"] = sk
    for bk in _BOOL_FOLDER_KEYS:
        bv = props.get(bk)
        if isinstance(bv, bool):
            out[bk] = bv
    # ikon boyutu bilerek kaydedilmez: yakınlaştırma çubuğu tüm klasörlerde ortak (global) tercihtir;
    # eski sürümlerin klasöre yazdığı "iconSize" değerleri de burada düşer
    return out


def _read_dolphin_directory(folder_path):
    dot_dir = os.path.join(folder_path, ".directory")
    if os.path.islink(dot_dir) or not os.path.lexists(dot_dir):
        return {}
    cp = configparser.RawConfigParser(interpolation=None, strict=False)
    try:
        with open_regular(dot_dir, "r", encoding="utf-8-sig", errors="replace") as fh:
            cp.read_string(fh.read(65536))
        if not cp.has_section("Dolphin"):
            return {}
        items = {k.casefold(): v.strip() for k, v in cp.items("Dolphin")}
    except (OSError, UnicodeDecodeError, configparser.Error, ValueError):
        return {}
    out = {}
    vm = _DOLPHIN_VIEW_MODES.get(items.get("viewmode", ""))
    if vm:
        out["viewMode"] = vm
    sr = _DOLPHIN_SORT_ROLES.get(items.get("sortrole", "").casefold())
    if sr:
        out["sortKey"] = sr
    so = items.get("sortorder", "")
    if so == "0":
        out["sortAscending"] = True
    elif so == "1":
        out["sortAscending"] = False
    for ini_key, prop_key in (
        ("hiddenfilesshown", "showHidden"),
        ("sortfoldersfirst", "foldersFirst"),
        ("sorthiddenlast", "hiddenLast"),
    ):
        raw = items.get(ini_key, "").casefold()
        if raw == "true":
            out[prop_key] = True
        elif raw == "false":
            out[prop_key] = False
    return out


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


_ALREADY_MOUNTED_RE = re.compile(r"already mounted at [`']([^`']+)'", re.IGNORECASE)


def _block_mountpoint(device):
    """Blok aygıtın geçerli bağlanma noktasını (lsblk) döndürür; bağlı değilse boş dizge."""
    try:
        lines = subprocess.run(["lsblk", "-no", "MOUNTPOINT", device], capture_output=True,
                               text=True, timeout=3).stdout.splitlines()
    except (OSError, subprocess.TimeoutExpired):
        return ""
    for line in lines:
        mp = line.strip()
        if mp:
            return mp
    return ""


def _parse_already_mounted(err):
    """udisksctl AlreadyMounted hatasından mevcut bağlanma dizinini ayıklar."""
    if "AlreadyMounted" not in (err or ""):
        return ""
    m = _ALREADY_MOUNTED_RE.search(err)
    if m and os.path.isdir(m.group(1)):
        return m.group(1)
    return ""


def _udisks_call(device, method, *args):
    """udisks2'ye D-Bus çağrısı (busctl). Hata iletisini ya da boş dizgeyi döndürür."""
    obj = "/org/freedesktop/UDisks2/block_devices/" + os.path.basename(device)
    try:
        r = subprocess.run(["busctl", "--system", "call", "org.freedesktop.UDisks2", obj, *args],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    return "" if r.returncode == 0 else (r.stderr.strip().splitlines() or [tr("Etiket değiştirilemedi")])[-1]


def _relabel_block_device(device, label):
    def set_label():
        return _udisks_call(device, "", "org.freedesktop.UDisks2.Filesystem", "SetLabel", "sa{sv}", label, "0")

    err = set_label()
    if not err:
        return ""
    try:
        mounted = bool(subprocess.run(["lsblk", "-no", "MOUNTPOINT", device], capture_output=True, text=True,
                                      timeout=3).stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        mounted = False
    if not mounted:
        return err
    # bağlıyken yazılamıyor: ayır, yaz, yeniden bağla
    um = subprocess.run(["udisksctl", "unmount", "-b", device], capture_output=True, text=True)
    if um.returncode != 0:
        return (um.stderr.strip().splitlines() or [err])[-1]
    err2 = set_label()
    subprocess.run(["udisksctl", "mount", "-b", device], capture_output=True, text=True)
    return err2


def _is_removable_block(device):
    """Aygıt ya da üst diski çıkarılabilir/sıcak takılır mı (sistem diskinin biçimlendirilmesini engeller)."""
    if not device.startswith("/dev/"):
        return False
    try:
        out = subprocess.run(["lsblk", "-nsro", "RM,HOTPLUG", device], capture_output=True, text=True,
                             timeout=3).stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "1" in out


def _format_block_device(device, fstype, label):
    """Ayır → udisks Format → yeniden bağla. Hata iletisini ya da boş dizgeyi döndürür."""
    def lsblk_mp():
        try:
            return bool(subprocess.run(["lsblk", "-no", "MOUNTPOINT", device], capture_output=True, text=True,
                                       timeout=3).stdout.strip())
        except (OSError, subprocess.TimeoutExpired):
            return False

    if lsblk_mp():
        um = subprocess.run(["udisksctl", "unmount", "-b", device], capture_output=True, text=True)
        if um.returncode != 0:
            return (um.stderr.strip().splitlines() or [tr("Bellek ayrılamadı (açık dosya olabilir)")])[-1]
    opts = []
    if label:
        opts += ["label", "s", label]
    if fstype in ("ext4", "ext3", "ext2", "btrfs", "xfs"):
        opts += ["take-ownership", "b", "true"]
    err = _udisks_call(device, "", "org.freedesktop.UDisks2.Block", "Format", "sa{sv}", fstype,
                       str(len(opts) // 3), *opts)
    subprocess.run(["udisksctl", "mount", "-b", device], capture_output=True, text=True)
    return err


class Places(QObject):
    changed = Signal()
    drivesChanged = Signal()
    recentChanged = Signal()
    visited = Signal(str)             # her klasöre girişte (sık gidilenler sayacı dinler)
    smartChanged = Signal()
    folderPropsChanged = Signal(str)
    mounted = Signal(str, str)        # aygıt, bağlanma yolu
    mountFailed = Signal(str)
    labelDone = Signal(str, str)      # yeni etiket, hata (boşsa başarılı)
    _labelResult = Signal(str, str)
    formatDone = Signal(str)          # hata (boşsa başarılı)
    _formatResult = Signal(str)
    _scanned = Signal(object)
    _mtpDone = Signal(str, str, str)
    _mtpUnmountDone = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._s = QSettings("Arbor", "arbor")
        self._pinned = self._load("pinned")
        self._recent = self._load("recent")
        try:
            self._network = [n for n in json.loads(self._s.value("network", "[]")) if isinstance(n, dict)]
        except (TypeError, ValueError):
            self._network = []
        try:
            o = json.loads(self._s.value("sidebarOver", "{}"))
            self._over = {k: v for k, v in o.items() if isinstance(v, dict)}
        except (TypeError, ValueError, AttributeError):
            self._over = {}
        self._folder_props = self._load_folder_props()
        self._drives = []
        self._mounting = set()
        self._scan_running = self._scan_again = self._paused = False
        self._scanned.connect(self._on_scanned)
        self._mtpDone.connect(self._on_mtp_mounted)
        self._mtpUnmountDone.connect(self._on_mtp_unmounted)
        self._labelResult.connect(self._on_label_result)
        self._formatResult.connect(self._on_format_result)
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

    def _load_folder_props(self):
        out = {}
        try:
            raw = json.loads(self._s.value("folderProps", "{}"))
        except (TypeError, ValueError, AttributeError):
            return out
        if not isinstance(raw, dict):
            return out
        for k, v in raw.items():
            norm = _norm_folder_path(k)
            if norm and isinstance(v, dict):
                clean = _sanitize_folder_props(v)
                if clean:
                    out[norm] = clean
        return out

    def _save_folder_props(self):
        self._s.setValue("folderProps", json.dumps(self._folder_props, ensure_ascii=False))
        self._s.sync()

    @Slot(str, result="QVariantMap")
    def folderProps(self, path):
        """Klasörün kayıtlı görünüm ayarlarını ya da `.directory` [Dolphin] özelliklerini döndürür."""
        norm = _norm_folder_path(path)
        if not norm:
            return {}
        saved = self._folder_props.get(norm)
        if saved:
            return dict(saved)
        return _read_dolphin_directory(norm)

    @Slot(str, "QVariantMap")
    def setFolderProps(self, path, props):
        """Geçerli klasör görünüm ayarlarını birleştirip kalıcı olarak kaydeder."""
        norm = _norm_folder_path(path)
        if not norm:
            return
        clean = _sanitize_folder_props(props)
        if not clean:
            return
        merged = dict(self._folder_props.get(norm, {}), **clean)
        if merged == self._folder_props.get(norm):
            return
        self._folder_props[norm] = merged
        self._save_folder_props()
        self.folderPropsChanged.emit(norm)

    @Slot()
    @Slot(str)
    def clearFolderProps(self, path=""):
        """Belirli bir klasörün (boşsa tüm klasörlerin) kayıtlı görünüm ayarlarını temizler."""
        if path:
            norm = _norm_folder_path(path)
            if norm in self._folder_props:
                self._folder_props.pop(norm, None)
                self._save_folder_props()
                self.folderPropsChanged.emit(norm)
        else:
            if self._folder_props:
                self._folder_props.clear()
                self._save_folder_props()
            self.folderPropsChanged.emit("")

    @Slot(str, result=bool)
    def hasFolderProps(self, path):
        norm = _norm_folder_path(path)
        return bool(norm and self._folder_props.get(norm))

    @Slot(str, result=bool)
    def smartOff(self, path):
        """Akıllı görünümü kapattığı klasörlerde kullanıcının kendi sıralaması geçerlidir."""
        return path in self._load("smartOff")

    @Slot(str, bool)
    def setSmartOff(self, path, off):
        cur = [p for p in self._load("smartOff") if p != path]
        if off:
            cur.append(path)
        self._save("smartOff", cur)
        self.smartChanged.emit()

    def _save(self, key, val):
        self._s.setValue(key, json.dumps(val))

    def _standard_raw(self):
        out = [{"name": tr("Ev"), "path": HOME, "icon": special_icon(HOME)}]
        for p, (_kind, label) in SPECIAL_DIRS.items():
            if os.path.isdir(p) and _kind not in ("templates", "public"):
                out.append({"name": label, "path": p, "icon": special_icon(p)})
        out.append({"name": tr("Çöp"), "path": TRASH_FILES, "icon": special_icon(TRASH_FILES)})
        return out

    # ---- kenar çubuğu girişlerini özelleştirme (ad, simge, gizleme) ----
    @staticmethod
    def _key(e):
        return "d:" + e["device"] if "device" in e else "p:" + e["path"]

    def _decorate(self, items, keep_hidden=False):
        out = []
        for e in items:
            k = self._key(e)
            o = self._over.get(k, {})
            if o.get("hidden") and not keep_hidden:
                continue
            e = dict(e, key=k, hidden=bool(o.get("hidden")))
            if o.get("name"):
                e["name"] = o["name"]
            if o.get("icon"):
                e["icon"] = migrate_name(o["icon"]) + "|" + e["icon"]
            out.append(e)
        return out

    def _set_over(self, key, **kw):
        o = dict(self._over.get(key, {}), **kw)
        o = {k: v for k, v in o.items() if v}
        if o:
            self._over[key] = o
        else:
            self._over.pop(key, None)
        self._s.setValue("sidebarOver", json.dumps(self._over, ensure_ascii=False))
        self.changed.emit()
        self.drivesChanged.emit()

    @Slot(str, str)
    def setEntryName(self, key, name):
        self._set_over(key, name=name.strip())

    @Slot(str, str)
    def setEntryIcon(self, key, icon):
        self._set_over(key, icon=icon)

    @Slot(str, bool)
    def setEntryHidden(self, key, hidden):
        self._set_over(key, hidden=hidden)

    def _hidden_entries(self):
        every = self._decorate(self._standard_raw() + self._pinned_raw() + self._drives, True)
        return [{"key": e["key"], "name": e["name"], "icon": e["icon"]} for e in every if e["hidden"]]

    hiddenEntries = Property("QVariantList", _hidden_entries, notify=changed)

    def _standard_list(self):
        return self._decorate(self._standard_raw())

    standard = Property("QVariantList", _standard_list, notify=changed)

    def _pinned_list(self):
        return self._decorate(self._pinned_raw())

    def _pinned_raw(self):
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
        self.visited.emit(path)
        if path in self._recent:
            self._recent.remove(path)
        self._recent.insert(0, path)
        del self._recent[40:]
        self._save("recent", self._recent)
        self.recentChanged.emit()

    # ---- sürücüler ----
    def retranslate(self):
        """Dil değişince listelenen adları (Ev, Çöp, Sistem, "boş"…) yeniden üretir."""
        self.changed.emit()
        self._scan_drives()

    def _scan_drives(self):
        """Sürücü taraması (statfs ve lsblk) arka planda: takılan bir ağ bağlantısı arayüzü dondurmasın.
        Tarama sürerken gelen istekler birleşir ve bitince bir kez daha çalışır."""
        if self._paused:
            return
        if self._scan_running:
            self._scan_again = True
            return
        self._scan_running = True

        def work():
            try:
                drives = self._compute_drives()
            except Exception:
                drives = None
            self._scanned.emit(drives)
        threading.Thread(target=work, daemon=True).start()

    def _on_scanned(self, drives):
        self._scan_running = False
        if drives is not None and drives != self._drives:
            self._drives = drives
            self.drivesChanged.emit()
        if self._scan_again:
            self._scan_again = False
            self._scan_drives()

    @Slot(bool)
    def setPaused(self, paused):
        """Pencere gizliyken (arka planda hazır bekleme) sürücü taraması durur; gösterilince hemen yenilenir."""
        if paused == self._paused:
            return
        self._paused = paused
        if paused:
            self._timer.stop()
        else:
            self._timer.start()
            self._scan_drives()

    def _compute_drives(self):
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
            if root == "/":
                name = tr("Sistem")
            else:
                name = v.name()  # gerçek birim etiketi; yoksa boş
                if not name:
                    name = tr("%1 birim", fmt_size(total)) if not removable else tr("USB bellek %1", fmt_size(total))
            drives.append({
                "name": name, "label": v.name(), "path": root, "device": dev, "mounted": True,
                "icon": "drive-removable-media-usb|drive-removable-media|drive-harddisk" if removable
                        else "drive-harddisk-root|drive-harddisk" if root == "/" else "drive-harddisk",
                "removable": removable,
                "used": (total - free) / total if total else 0,
                "freeText": fmt_size(free) + tr(" boş"),
                "totalText": fmt_size(total),
            })
        for u in _unmounted_devices(set(by_dev)):
            name = u["label"] or (f"{u['model']} " if u["model"] else "") + tr("%1 birim", fmt_size(u["size"]))
            drives.append({
                "name": name.strip(), "label": u["label"], "path": "", "device": u["device"], "mounted": False,
                "icon": "drive-removable-media-usb|drive-removable-media" if u["removable"] else "drive-harddisk",
                "removable": u["removable"], "used": 0, "freeText": tr("bağlı değil"), "totalText": fmt_size(u["size"]),
            })
        drives.extend(_mtp_devices())
        drives.extend(_ios_devices())
        drives.sort(key=lambda d: (d["path"] != "/", not d.get("mounted", True), d["name"].casefold()))
        return drives

    drives = Property("QVariantList", lambda s: s._decorate(s._drives), notify=drivesChanged)

    def _mount_mtp(self, device):
        def work():
            local_path, err = _mount_mtp_backend(device)
            self._mtpDone.emit(device, local_path, err)

        threading.Thread(target=work, daemon=True).start()

    def _on_mtp_mounted(self, device, local_path, err):
        self._mounting.discard(device)
        if local_path:
            self._scan_drives()
            self.mounted.emit(device, local_path)
        else:
            self.mountFailed.emit(err or tr("Sürücü bağlanamadı"))

    @Slot(str)
    def mount(self, device):
        if not device or device in self._mounting:
            return
        self._mounting.add(device)
        if _is_portable_device(device):
            self._mount_mtp(device)
            return
        p = QProcess(self)
        settled = False

        def finish(code, err_text):
            nonlocal settled
            if settled:
                return
            settled = True
            self._mounting.discard(device)
            p.deleteLater()
            if code != 0:
                if "AlreadyMounted" in err_text:
                    mp = _block_mountpoint(device) or _parse_already_mounted(err_text)
                    self._scan_drives()
                    if mp:
                        self.mounted.emit(device, mp)
                        return
                self._scan_drives()
                self.mountFailed.emit(err_text.splitlines()[-1] if err_text else tr("Sürücü bağlanamadı"))
                return
            mp = _block_mountpoint(device)
            self._scan_drives()
            if mp:
                self.mounted.emit(device, mp)
            else:
                self.mountFailed.emit(tr("Sürücü bağlanamadı"))

        def on_finished(code, _status):
            err = bytes(p.readAllStandardError()).decode(errors="ignore").strip()
            finish(code, err)

        def on_error(proc_err):
            if proc_err == QProcess.ProcessError.FailedToStart:
                finish(-1, "")

        p.finished.connect(on_finished)
        p.errorOccurred.connect(on_error)
        p.start("udisksctl", ["mount", "-b", device])

    def _unmount_mtp(self, device):
        def work():
            err = _unmount_mtp_backend(device)
            self._mtpUnmountDone.emit(device, err)

        threading.Thread(target=work, daemon=True).start()

    def _on_mtp_unmounted(self, _device, err):
        self._scan_drives()
        if err:
            self.mountFailed.emit(err)

    @Slot(str, result=bool)
    def canRelabel(self, device):
        """Gerçek birim etiketi yalnızca /dev altındaki blok aygıtlarda yazılabilir (MTP/iPhone değil)."""
        return device.startswith("/dev/") and not _is_portable_device(device)

    @Slot(str, result=bool)
    def canFormat(self, device):
        return self.canRelabel(device) and _is_removable_block(device)

    @Slot(str, str, str)
    def formatVolume(self, device, fstype, label):
        """Çıkarılabilir belleği biçimlendirir (tüm veriler silinir). Yalnızca vfat/exfat/ext4."""
        if fstype not in ("vfat", "exfat", "ext4") or not self.canFormat(device):
            self.formatDone.emit(tr("Bu aygıt biçimlendirilemez"))
            return
        label = label.strip()

        def work():
            self._formatResult.emit(_format_block_device(device, fstype, label))

        threading.Thread(target=work, daemon=True).start()

    def _on_format_result(self, err):
        self._scan_drives()
        self.formatDone.emit(err)

    @Slot(str, str)
    def setVolumeLabel(self, device, label):
        """Belleğin kendi etiketini udisks ile yazar. Bağlıyken yazılamayan dosya sistemlerinde (FAT/exFAT)
        bellek önce ayrılır, etiket yazılır, sonra yeniden bağlanır."""
        label = label.strip()
        if not label or not self.canRelabel(device):
            return

        def work():
            self._labelResult.emit(label, _relabel_block_device(device, label))

        threading.Thread(target=work, daemon=True).start()

    def _on_label_result(self, label, err):
        self._scan_drives()
        self.labelDone.emit(label, err)

    @Slot(str)
    def unmount(self, device):
        if _is_portable_device(device):
            self._unmount_mtp(device)
            return
        QProcess.startDetached("udisksctl", ["unmount", "-b", device])
        QTimer.singleShot(1500, self._scan_drives)
