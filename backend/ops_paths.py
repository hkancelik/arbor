"""Yol ve dosya bilgisi sorguları: ayrıntı paneli (file_info), yol kırıntıları, alt klasörler, yol tamamlama,
"bu dosya bir program mı" denetimi. Hiçbiri dosya sistemini değiştirmez; FileOps (ops.py) bunları QML'e sunar."""
import grp
import os
import pwd
import stat

from . import i18n
from .i18n import tr
from .util import HOME, fmt_size, fmt_time_long, is_regular, natural_key, remote_root, special_icon


def crumbs(path):
    """Ev klasörü altındaysa 'Ev'den başlayan yol parçaları."""
    out = []
    rr = remote_root(path)
    if rr:
        root, label = rr
        out.append({"name": label, "path": root})
        cur = root
        for part in [p for p in path[len(root):].split("/") if p]:
            cur = cur + "/" + part
            out.append({"name": part, "path": cur})
        return out
    if path == HOME or path.startswith(HOME + "/"):
        out.append({"name": tr("Ev"), "path": HOME})
        rest = path[len(HOME):]
        cur = HOME
    else:
        out.append({"name": tr("Sistem"), "path": "/"})
        rest = path
        cur = ""
    for part in [p for p in rest.split("/") if p]:
        cur = cur + "/" + part
        out.append({"name": part, "path": cur})
    return out


def subdirs(path, hidden):
    try:
        names = [de.name for de in os.scandir(path)
                 if de.is_dir() and (hidden or not de.name.startswith("."))]
    except OSError:
        return []
    names.sort(key=natural_key)
    return [{"name": n, "path": os.path.join(path, n)} for n in names[:300]]


def complete_path(text):
    t = os.path.expanduser(text)
    base, frag = os.path.split(t)
    if not os.path.isdir(base or "/"):
        return text
    try:
        cands = [n for n in os.listdir(base or "/")
                 if n.startswith(frag) and os.path.isdir(os.path.join(base or "/", n))]
    except OSError:
        return text
    if not cands:
        return text
    common = os.path.commonprefix(cands)
    res = os.path.join(base, common)
    if len(cands) == 1:
        res += "/"
    if text.startswith("~"):
        res = "~" + res[len(HOME):] if res.startswith(HOME) else res
    return res


def file_info(path, mdb):
    try:
        st = os.lstat(path)
    except OSError:
        return {}
    is_dir = os.path.isdir(path)
    is_link = os.path.islink(path)
    imode = stat.S_IMODE(st.st_mode)
    uid = os.geteuid()
    d = {
        "mtime": st.st_mtime,
        "path": path,
        "name": os.path.basename(path) or "/",
        "parent": os.path.dirname(path),
        "isDir": is_dir,
        "modified": fmt_time_long(st.st_mtime),
        "accessed": fmt_time_long(st.st_atime),
        "permissions": stat.filemode(st.st_mode),
        "mode": imode,
        "octal": f"{imode & 0o777:03o}",
        "executable": bool(st.st_mode & 0o111) and not is_dir and not is_link,
        "canChmod": not is_link and (st.st_uid == uid or uid == 0),
        "link": os.readlink(path) if is_link else "",
    }
    try:
        d["owner"] = pwd.getpwuid(st.st_uid).pw_name + ":" + grp.getgrgid(st.st_gid).gr_name
    except KeyError:
        d["owner"] = f"{st.st_uid}:{st.st_gid}"
    if is_dir:
        try:
            names = os.listdir(path)
            d["children"] = len([n for n in names if not n.startswith(".")])
            d["hiddenChildren"] = len(names) - d["children"]
        except OSError:
            d["children"] = -1
        d["kind"] = tr("Klasör")
        d["icon"] = special_icon(path)
        d["thumbable"] = False
    else:
        d["size"] = fmt_size(st.st_size)
        d["bytes"] = tr("%1 bayt", f"{st.st_size:,}".replace(",", "." if i18n.decimal_sep() == "," else ","))
        mt = mdb.mimeTypeForFile(path)
        d["kind"] = mt.comment()
        d["mime"] = mt.name()
        from .model import desktop_file_icon, file_icon, is_thumbable
        d["icon"] = file_icon(mt, os.path.basename(path))
        if mt.name() == "application/x-desktop":
            from .apps import desktop_entry, is_trusted_desktop
            d["icon"] = desktop_file_icon(mt, os.path.basename(path))
            de = desktop_entry(path)
            if de and not is_trusted_desktop(path):
                d["kind"] = tr("Güvenilmeyen uygulama kısayolu")
                d["command"] = de["exec"]
            elif de:
                d["kind"] = tr("Uygulama kısayolu: ") + de["name"]
                if de["icon"]:
                    d["icon"] = de["icon"] + "|" + d["icon"]
        d["regular"] = is_regular(path)
        d["thumbable"] = is_thumbable(mt.name(), st.st_size) and d["regular"]
        d["mtime"] = st.st_mtime
        if mt.name().startswith("image/") and is_regular(path):
            from .sandbox import DECODER
            s = DECODER.size(path)
            if s:
                d["dimensions"] = tr("%1 × %2 piksel", s[0], s[1])
            from . import photoexif
            meta = photoexif.read(path)
            if meta.get("taken"):
                d["taken"] = meta["taken"]
            if meta.get("camera"):
                d["camera"] = meta["camera"]
            if "lat" in meta:
                d["gps"] = photoexif.format_coords(meta["lat"], meta["lon"])
                d["gpsUrl"] = photoexif.map_url(meta["lat"], meta["lon"])
                d["gpsLat"], d["gpsLon"] = meta["lat"], meta["lon"]
        d["isText"] = mt.inherits("text/plain") or mt.name() in (
            "application/json", "application/x-shellscript", "application/xml",
            "application/javascript", "application/x-yaml", "application/toml")
    return d


# Varsayılan uygulaması dosyayı açmak yerine doğrudan çalıştıran türler (wine, AppImage başlatıcıları, java)
PROGRAM_MIMES = ("application/x-executable", "application/x-pie-executable", "application/x-sharedlib",
                 "application/vnd.appimage", "application/x-iso9660-appimage", "application/x-ms-dos-executable",
                 "application/x-msdownload", "application/vnd.microsoft.portable-executable", "application/x-msi",
                 "application/x-ms-shortcut", "application/x-java-archive", "application/x-java-jnlp-file",
                 "application/x-flatpak-ref", "application/vnd.flatpak.ref", "application/x-bat")
SCRIPT_MIMES = ("application/x-shellscript", "text/x-python", "text/x-python3", "application/x-perl",
                "application/x-ruby", "text/x-tcl", "application/javascript")

def program_kind(path, mdb):
    if not is_regular(path):
        return ""
    mt = mdb.mimeTypeForFile(path)
    # betik yalnızca çalıştırılabilir işaretliyse çalışabilir (tar ve USB bellekten öyle gelir); kabuk
    # betiği türü x-executable'dan türediği için önce bakılır, yoksa her .sh uyarı verirdi
    if any(mt.inherits(m) for m in SCRIPT_MIMES):
        return (mt.comment() or mt.name()) + tr(" (çalıştırılabilir)") if os.access(path, os.X_OK) else ""
    if any(mt.inherits(m) for m in PROGRAM_MIMES):
        return mt.comment() or mt.name()
    return ""
