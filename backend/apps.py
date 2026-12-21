"""'Birlikte aç' için .desktop dosyalarını okur ve uygulama başlatır."""
import hashlib
import json
import os
import shlex
import shutil
import subprocess

from PySide6.QtCore import QMimeDatabase, QObject, QProcess, QSettings, QUrl, Slot

from .util import open_regular

LANGS = []
_lang = os.environ.get("LANG", "").split(".")[0]
if _lang:
    LANGS = [_lang, _lang.split("_")[0]]


def _app_dirs():
    data_home = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
    dirs = [data_home] + os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
    # Flatpak'in kendisi gibi FLATPAK_USER_DIR / FLATPAK_SYSTEM_DIR'e uyulur (testler gerçek sistemi görmesin)
    dirs += [os.path.join(os.environ.get("FLATPAK_USER_DIR") or os.path.join(data_home, "flatpak"), "exports", "share"),
             os.path.join(os.environ.get("FLATPAK_SYSTEM_DIR") or "/var/lib/flatpak", "exports", "share")]
    seen, out = set(), []
    for d in dirs:
        p = os.path.join(d, "applications")
        if p not in seen and os.path.isdir(p):
            seen.add(p)
            out.append(p)
    return out


def _parse(path):
    entry, group = {}, None
    try:
        with open_regular(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("["):
                    group = line
                    continue
                if group != "[Desktop Entry]" or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                entry[k.strip()] = v.strip()
    except OSError:
        return None
    return entry


def desktop_entry(path):
    """Uygulama kısayolunun adını ve simgesini döndürür; uygulama değilse None."""
    try:
        if os.path.getsize(path) > 256 * 1024:
            return None
    except OSError:
        return None
    e = _parse(path)
    if not e or e.get("Type") != "Application":
        return None
    name = next((e[f"Name[{l}]"] for l in LANGS if f"Name[{l}]" in e), e.get("Name", ""))
    return {"name": name, "icon": e.get("Icon", ""), "exec": e.get("Exec", ""),
            "terminal": e.get("Terminal") == "true"}


def _trusted_dirs():
    """Kısayolların program çalıştırmasına izin verilen yerler: uygulama menüsü klasörleri ve masaüstü."""
    dirs = [os.path.realpath(d) for d in _app_dirs()]
    cfg = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    dirs.append(os.path.realpath(os.path.join(cfg, "autostart")))
    return dirs


TRUST_KEY = "trustedLaunchers"
MAX_TRUSTED = 200


def _digest(path):
    try:
        with open_regular(path) as fh:
            data = fh.read(256 * 1024 + 1)
    except OSError:
        return None
    return hashlib.sha256(data).hexdigest() if len(data) <= 256 * 1024 else None


def _approved():
    try:
        t = json.loads(QSettings("Arbor", "arbor").value(TRUST_KEY, "{}"))
    except (TypeError, ValueError):
        return {}
    return t if isinstance(t, dict) else {}


def remember_trusted(path):
    """Kullanıcının uyarıyı görüp çalıştırdığı kısayol, içeriği değişmediği sürece güvenilir sayılır."""
    real = os.path.realpath(path)
    digest = _digest(real)
    if not digest:
        return
    t = _approved()
    t.pop(real, None)
    t[real] = digest
    for old in list(t)[:-MAX_TRUSTED]:
        del t[old]
    QSettings("Arbor", "arbor").setValue(TRUST_KEY, json.dumps(t, ensure_ascii=False))


def is_trusted_desktop(path):
    """İndirilen, arşivden çıkan ya da takılı bir diskten gelen .desktop dosyası komut çalıştırabilir; ancak
    uygulama klasörlerindekilere ve sizin bir kez onaylayıp içeriği o günden beri değişmemiş olanlara güvenilir.
    Çalıştırılabilir izni tek başına yetmez: tar arşivinden çıkan ya da USB bellekten kopyalanan dosyada da vardır."""
    real = os.path.realpath(path)
    parent = os.path.dirname(real)
    if any(parent == d or parent.startswith(d + os.sep) for d in _trusted_dirs()):
        return True
    # Flatpak'ın dışa aktardığı kısayollar, uygulamanın kendi kurulum klasörüne giden bağlantılardır
    if parent.endswith("/export/share/applications") and any(
            real.startswith(os.path.realpath(r) + os.sep) for r in _flatpak_app_roots()):
        return True
    digest = _digest(real)
    if not digest:
        return False
    # Uygulama menüsünde aynı adlı ve birebir aynı içerikli bir eşi varsa (Steam, tarayıcı uygulamaları
    # kısayolu iki yere de koyar): oradakine zaten güveniliyor, içerik değişirse eşleşme bozulur
    name = os.path.basename(path)
    for d in _app_dirs():
        twin = os.path.join(d, name)
        if os.path.realpath(twin) != real and _digest(twin) == digest:
            return True
    return _approved().get(real) == digest


def _flatpak_app_roots():
    return ["/var/lib/flatpak/app", os.path.expanduser("~/.local/share/flatpak/app")]


def build_command(exec_line, paths, name="", icon="", terminal=False):
    try:
        parts = shlex.split(exec_line)
    except ValueError:
        return None
    args = []
    for p in parts:
        if p in ("%f", "%F"):
            args += paths
        elif p in ("%u", "%U"):
            args += [QUrl.fromLocalFile(x).toString() for x in paths]
        elif p == "%i":
            if icon:
                args += ["--icon", icon]
        elif p == "%c":
            args.append(name)
        elif (len(p) == 2 and p.startswith("%")) or p in ("@@", "@@u", "@@f"):
            continue
        else:
            args.append(p.replace("%%", "%"))
    if not args:
        return None
    if terminal and shutil.which("konsole"):
        args = ["konsole", "-e"] + args
    return args


def launch_desktop_file(path, trusted=None):
    if not (is_trusted_desktop(path) if trusted is None else trusted):
        return False
    d = desktop_entry(path)
    if not d or not d["exec"]:
        return False
    args = build_command(d["exec"], [], d["name"], d["icon"], d["terminal"])
    if not args:
        return False
    return QProcess.startDetached(args[0], args[1:], os.path.expanduser("~"))[0]


class Apps(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._apps = None
        self._mdb = QMimeDatabase()

    def _ensure(self):
        if self._apps is not None:
            return
        apps = {}
        for base in _app_dirs():
            for root, _dirs, files in os.walk(base):
                for f in files:
                    if not f.endswith(".desktop"):
                        continue
                    full = os.path.join(root, f)
                    app_id = os.path.relpath(full, base).replace("/", "-")
                    if app_id in apps:
                        continue
                    e = _parse(full)
                    if not e:
                        continue
                    if e.get("Type") != "Application" or e.get("Hidden") == "true" or not e.get("Exec"):
                        apps[app_id] = None
                        continue
                    name = next((e[f"Name[{l}]"] for l in LANGS if f"Name[{l}]" in e), e.get("Name", app_id))
                    apps[app_id] = {
                        "id": app_id, "name": name, "icon": e.get("Icon", "application-x-executable"),
                        "exec": e["Exec"], "terminal": e.get("Terminal") == "true",
                        "mimes": set(m for m in e.get("MimeType", "").split(";") if m),
                        "nodisplay": e.get("NoDisplay") == "true",
                    }
        self._apps = {k: v for k, v in apps.items() if v}

    def _default(self, mime):
        try:
            r = subprocess.run(["xdg-mime", "query", "default", mime], capture_output=True,
                               text=True, timeout=2)
            return r.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            return ""

    @Slot(str, result="QVariantList")
    def appsFor(self, path):
        self._ensure()
        mt = self._mdb.mimeTypeForFile(path)
        names = [mt.name()] + mt.allAncestors()
        default = self._default(mt.name())
        out = []
        for rank, m in enumerate(names):
            for a in self._apps.values():
                if m in a["mimes"] and all(o["id"] != a["id"] for o in out):
                    out.append({"id": a["id"], "name": a["name"], "icon": a["icon"],
                                "isDefault": a["id"] == default, "rank": rank})
        out.sort(key=lambda a: (not a["isDefault"], a["rank"], a["name"].casefold()))
        return out[:14]

    @Slot(str, "QVariantList")
    def launch(self, app_id, paths):
        self._ensure()
        a = self._apps.get(app_id)
        if not a or not paths:
            return
        codes = ("%f", "%F", "%u", "%U")
        multi = any(c in a["exec"] for c in ("%F", "%U"))
        batches = [list(paths)] if multi else [[p] for p in paths]
        for batch in batches:
            args = build_command(a["exec"], batch, a["name"], a["icon"], a["terminal"])
            if not args:
                return
            if not any(c in a["exec"] for c in codes):
                args += batch
            QProcess.startDetached(args[0], args[1:], os.path.dirname(batch[0]))
