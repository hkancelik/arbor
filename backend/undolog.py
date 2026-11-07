"""Geri alma geçmişinin kalıcı kaydı ve geri almadan önceki doğrulama ("preflight").

Kayıt $XDG_STATE_HOME/arbor/undo.json dosyasındadır (~/.local/state/arbor). Qt'ye bağlı değildir.

Her kayıt, işlem bittiği andaki durumun bir imzasını (`stamp`) taşır: tür, aygıt, inode, boyut, değişme
zamanı; klasörlerde içindekilerin toplu imzası. Geri alırken `check` imzayı yeniden hesaplar ve uyuşmayan
öğeye dokunulmaz. Diskten okunan kayıtlar güvenilmez girdi sayılır: `clean` türü, alanları ve yolları
denetler, biçimi bozuk kaydı atar. Kayıtlar yalnızca kendi yarattığı/taşıdığı yollara işlem yapar, silme
yalnızca çöpe taşımadır; bu kuralları uygulayan yer undohist.py'dir.
"""
import json
import os
import stat
import tempfile
import time

VERSION = 1
MAX_RECORDS = 100
MAX_DAYS = 30
MAX_FILE_BYTES = 4 * 1024 * 1024
TREE_LIMIT = 20000        # klasör imzası için en çok bu kadar girdi taranır; aşılırsa yalnızca inode denetlenir

# diske yazılan kayıt türleri; "callback" (duvar kâğıdı gibi bellek içi işlev) yalnızca oturumluktır
PERSIST_TYPES = ("copy", "create", "move", "trash", "rename", "batch", "exif")
_KEYS = ("type", "text", "ts", "op", "n", "names", "paths", "pairs", "from", "to", "sigs")


def default_file():
    state = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(state, "arbor", "undo.json")


# ---- imza ----
def _tree(path):
    """Klasörün içeriğinin imzası: [girdi sayısı, toplam boyut, en yeni değişme zamanı]; çok büyükse None."""
    count = size = newest = 0
    todo = [path]
    while todo:
        d = todo.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    count += 1
                    if count > TREE_LIMIT:
                        return None
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    size += st.st_size
                    newest = max(newest, st.st_mtime_ns)
                    if stat.S_ISDIR(st.st_mode):
                        todo.append(e.path)
        except OSError:
            continue
    return [count, size, newest]


def stamp(path):
    """Öğenin şimdiki imzası ({t, dev, ino, ...}); öğe yoksa None. Bağlantılar izlenmez."""
    try:
        st = os.lstat(path)
    except OSError:
        return None
    sig = {"dev": st.st_dev, "ino": st.st_ino}
    if stat.S_ISDIR(st.st_mode):
        sig.update(t="d", tree=_tree(path))
    elif stat.S_ISLNK(st.st_mode):
        try:
            target = os.readlink(path)
        except OSError:
            target = ""
        sig.update(t="l", size=st.st_size, mtime=st.st_mtime_ns, link=target)
    else:
        sig.update(t="f", size=st.st_size, mtime=st.st_mtime_ns)
    return sig


def check(path, sig):
    """'' = kayıttaki öğenin aynısı; 'missing' = yok; 'changed' = sonradan değişmiş; 'nosig' = imza yok."""
    if not isinstance(sig, dict):
        return "nosig"
    now = stamp(path)
    if now is None:
        return "missing"
    return "" if now == sig else "changed"


# ---- yol ve kayıt denetimi ----
def safe_path(p):
    """Mutlak, normalleşmiş, kök ya da ev klasörü olmayan yol."""
    if not isinstance(p, str) or not p or "\0" in p or not os.path.isabs(p):
        return False
    if os.path.normpath(p) != p.rstrip("/") and p != "/":
        return False
    p = p.rstrip("/") or "/"
    return p.count("/") >= 2 and p != os.path.expanduser("~")


def _paths_ok(v):
    return isinstance(v, list) and bool(v) and all(safe_path(p) for p in v)


def _pairs_ok(v):
    return isinstance(v, list) and bool(v) and all(
        isinstance(x, (list, tuple)) and len(x) == 2 and safe_path(x[0]) and safe_path(x[1]) for x in v)


def clean(rec):
    """Diskten okunan kaydı doğrular; temiz bir kopya ya da (biçim bozuksa) None döndürür."""
    if not isinstance(rec, dict):
        return None
    t = rec.get("type")
    text, ts = rec.get("text"), rec.get("ts")
    if t not in PERSIST_TYPES or not isinstance(text, str) or len(text) > 500 \
            or isinstance(ts, bool) or not isinstance(ts, (int, float)):
        return None
    out = {"type": t, "text": text, "ts": float(ts)}
    if t in ("copy", "create"):
        if not _paths_ok(rec.get("paths")):
            return None
        out["paths"] = list(rec["paths"])
    elif t in ("move", "trash", "batch", "exif"):
        if not _pairs_ok(rec.get("pairs")):
            return None
        out["pairs"] = [tuple(x) for x in rec["pairs"]]
    elif t == "rename":
        if not (safe_path(rec.get("from")) and safe_path(rec.get("to"))):
            return None
        out["from"], out["to"] = rec["from"], rec["to"]
    sigs = rec.get("sigs")
    out["sigs"] = {k: v for k, v in sigs.items() if isinstance(k, str) and isinstance(v, dict)} \
        if isinstance(sigs, dict) else {}
    op = rec.get("op")
    out["op"] = op if isinstance(op, str) and len(op) < 40 else t
    n = rec.get("n")
    out["n"] = n if isinstance(n, int) and not isinstance(n, bool) and 0 <= n < 10**7 else 1
    names = rec.get("names")
    out["names"] = [x[:255] for x in names[:4] if isinstance(x, str)] if isinstance(names, list) else []
    return out


def prune(records, now=None):
    """Eski (MAX_DAYS günden önceki) kayıtları atar, en çok MAX_RECORDS kayıt (en yeniler) bırakır."""
    now = time.time() if now is None else now
    keep = [r for r in records if now - r.get("ts", 0) < MAX_DAYS * 86400]
    return keep[-MAX_RECORDS:]


# ---- dosya ----
def load(path, now=None):
    """Kayıtlar (eskiden yeniye). Dosya yok, bozuk, başka sürüm, bize ait değil ya da başkalarınca yazılabilir
    ise boş liste; tek tek bozuk kayıtlar atlanır."""
    try:
        st = os.lstat(path)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o022 \
                or st.st_size > MAX_FILE_BYTES:
            return []
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError, RecursionError):
        return []
    if not isinstance(raw, dict) or raw.get("version") != VERSION or not isinstance(raw.get("records"), list):
        return []
    recs = [r for r in (clean(x) for x in raw["records"]) if r]
    return prune(recs, now)


def save(path, records, now=None):
    """Kalıcı kayıtları atomik yazar (geçici dosya + fsync + rename, 0600). Başarılıysa True."""
    keep = prune([r for r in records if r.get("type") in PERSIST_TYPES], now)
    data = {"version": VERSION,
            "records": [{k: r[k] for k in _KEYS if k in r} for r in keep]}
    d = os.path.dirname(path)
    tmp = None
    try:
        os.makedirs(d, mode=0o700, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".undo-", suffix=".tmp", dir=d)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        return True
    except (OSError, TypeError, ValueError):
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        return False
