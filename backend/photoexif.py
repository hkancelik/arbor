"""Fotoğrafların EXIF bilgisi (çekim tarihi, kamera, konum) okunur ve konum yazılır.

exiv2 güvenilmeyen dosyayı çözdüğü için sandbox.py'deki gibi bubblewrap içinde çalışır: okurken dosya salt
okunur görünür; yazarken araç dosyanın geçici bir kopyasını görür, sonuç denetlendikten sonra orijinalin
yerine atomik olarak konur. bwrap ya da exiv2 yoksa hiçbir şey okunmaz/yazılmaz.
"""
import os
import re
import shutil
import subprocess
import tempfile

from . import sandbox
from .util import open_regular
from .i18n import tr, tr_noop

EXIV2 = shutil.which("exiv2")
MAX_INPUT = 256 << 20
TIMEOUT = 15

# Konum yazılabilen biçimler (exiv2'nin güvenle yazdıkları)
WRITABLE = ("image/jpeg", "image/png", "image/webp", "image/tiff")

_KEYS = ("Exif.GPSInfo.GPSLatitude", "Exif.GPSInfo.GPSLatitudeRef",
         "Exif.GPSInfo.GPSLongitude", "Exif.GPSInfo.GPSLongitudeRef",
         "Exif.Photo.DateTimeOriginal", "Exif.Image.Make", "Exif.Image.Model")
_cache = {}


def available():
    return EXIV2 is not None and sandbox.available()


def _dms(text):
    """'47/1 36/1 1234/100' → ondalık derece."""
    total = 0.0
    for i, part in enumerate(text.split()[:3]):
        n, _s, d = part.partition("/")
        try:
            total += (float(n) / (float(d) if d else 1.0)) / (60 ** i)
        except (ValueError, ZeroDivisionError):
            return None
    return total


def _meta(vals):
    out = {}
    taken = vals.get("Exif.Photo.DateTimeOriginal", "")
    m = re.match(r"(\d{4}):(\d\d):(\d\d) (\d\d:\d\d)(:\d\d)?", taken)
    if m:
        out["taken"] = f"{m[3]}.{m[2]}.{m[1]} {m[4]}"
        out["rawTaken"] = f"{m[1]}:{m[2]}:{m[3]} {m[4]}{m[5] or ':00'}"
    make, model = vals.get("Exif.Image.Make", ""), vals.get("Exif.Image.Model", "")
    if make or model:
        # üretici adı modelde zaten geçiyorsa tekrarlama ("Canon Canon EOS")
        cam = model if make and model.lower().startswith(make.lower()) else " ".join(x for x in (make, model) if x)
        out["camera"] = cam[:80]
    lat = _dms(vals.get("Exif.GPSInfo.GPSLatitude", ""))
    lon = _dms(vals.get("Exif.GPSInfo.GPSLongitude", ""))
    if lat is not None and lon is not None and abs(lat) <= 90 and abs(lon) <= 180 and (lat or lon):
        if vals.get("Exif.GPSInfo.GPSLatitudeRef", "N").upper().startswith("S"):
            lat = -lat
        if vals.get("Exif.GPSInfo.GPSLongitudeRef", "E").upper().startswith("W"):
            lon = -lon
        out["lat"], out["lon"] = lat, lon
    return out


def _run_read(paths):
    """Birkaç dosyanın EXIF'ini tek yalıtılmış exiv2 çağrısıyla okur → {yol: {anahtar: değer}}."""
    fds, cmd = [], sandbox._base_args()
    try:
        for i, p in enumerate(paths):
            f = open_regular(p)
            fds.append(f)
            cmd += ["--ro-bind-fd", str(f.fileno()), f"/in/{i}"]
        cmd += ["--chdir", "/tmp", EXIV2, "-q", "-Pkv"]
        for k in _KEYS:
            cmd += ["-g", "^" + k + "$"]
        cmd += [f"/in/{i}" for i in range(len(paths))]
        r = subprocess.run(cmd, pass_fds=[f.fileno() for f in fds], stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=TIMEOUT * 4, preexec_fn=sandbox._limits)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    finally:
        for f in fds:
            f.close()
    out = {}
    for line in r.stdout.decode(errors="replace").splitlines()[:len(paths) * 16]:
        if len(paths) == 1:               # tek dosyada exiv2 satır başına dosya adı yazmaz
            parts = ["/in/0"] + line.split(None, 1)
        else:
            parts = line.split(None, 2)
        if len(parts) < 2 or not parts[0].startswith("/in/"):
            continue
        try:
            path = paths[int(parts[0][4:])]
        except (ValueError, IndexError):
            continue
        out.setdefault(path, {})[parts[1]] = parts[2].strip() if len(parts) > 2 else ""
    return out


def read_many(paths):
    """{yol: meta} — önbellekte olmayanlar 48'lik gruplarla okunur. Okunamayanlar boş meta alır."""
    if not available():
        return {p: {} for p in paths}
    result, todo = {}, []
    for p in paths:
        try:
            st = os.stat(p)
        except OSError:
            result[p] = {}
            continue
        if st.st_size > MAX_INPUT:
            result[p] = {}
            continue
        key = (p, st.st_mtime_ns, st.st_size)
        if key in _cache:
            result[p] = _cache[key]
        else:
            todo.append((p, key))
    for i in range(0, len(todo), 48):
        chunk = todo[i:i + 48]
        vals = _run_read([p for p, _k in chunk])
        for p, key in chunk:
            result[p] = _cache[key] = _meta(vals.get(p, {}))
    if len(_cache) > 4096:
        _cache.clear()
    return result


def read(path):
    """{'taken','rawTaken','camera','lat','lon'} — olmayanlar anahtar olarak bulunmaz."""
    return read_many([path]).get(path, {})


def format_coords(lat, lon):
    return "%.5f° %s, %.5f° %s" % (abs(lat), tr("K", "kuzey enlem") if lat >= 0 else tr("G", "güney enlem"),
                                  abs(lon), tr("D", "doğu boylam") if lon >= 0 else tr("B", "batı boylam"))


def map_url(lat, lon):
    return f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=16/{lat:.6f}/{lon:.6f}"


def parse_coords(text):
    """'41.0082, 28.9784' (ya da boşlukla ayrılmış) → (enlem, boylam). Geçersizse None."""
    nums = re.findall(r"[-+]?\d+(?:\.\d+)?", text)
    if len(nums) != 2:
        return None
    lat, lon = float(nums[0]), float(nums[1])
    if abs(lat) > 90 or abs(lon) > 180:
        return None
    return lat, lon


def _rational(deg):
    deg = abs(deg)
    d = int(deg)
    m = int((deg - d) * 60)
    s = round(((deg - d) * 60 - m) * 60 * 10000)
    if s >= 600000:                    # yuvarlama 60 saniyeye taştıysa
        s -= 600000
        m += 1
    if m >= 60:
        m -= 60
        d += 1
    return f"{d}/1 {m}/1 {s}/10000"


GPS_KEYS = ("GPSVersionID", "GPSLatitudeRef", "GPSLatitude", "GPSLongitudeRef", "GPSLongitude",
            "GPSAltitudeRef", "GPSAltitude", "GPSTimeStamp", "GPSDateStamp", "GPSMapDatum", "GPSSpeed",
            "GPSSpeedRef", "GPSImgDirection", "GPSImgDirectionRef", "GPSProcessingMethod")


def gps_commands(lat, lon):
    return [
        "set Exif.GPSInfo.GPSVersionID 2 3 0 0",
        f"set Exif.GPSInfo.GPSLatitudeRef {'N' if lat >= 0 else 'S'}",
        f"set Exif.GPSInfo.GPSLatitude {_rational(lat)}",
        f"set Exif.GPSInfo.GPSLongitudeRef {'E' if lon >= 0 else 'W'}",
        f"set Exif.GPSInfo.GPSLongitude {_rational(lon)}",
    ]


def gps_remove_commands():
    return ["del Exif.GPSInfo." + k for k in GPS_KEYS]


# birimler Türkçe ve İngilizce yazılabilir (arayüz dilinden bağımsız)
_UNIT_RE = "weeks?|hafta|days?|gün|gun|hours?|hrs?|saat|minutes?|mins?|dakika|dk|w|d|h|m"


def _unit_minutes(u):
    if u.startswith(("dakika", "dk", "m")):
        return 1
    if u.startswith(("w", "hafta")):
        return 7 * 24 * 60
    if u.startswith(("d", "g")):
        return 24 * 60
    return 60


def parse_date_change(text):
    """'05.11.2026 14:30' → ('set', datetime); '+2 saat', '-1 gün 30 dk' → ('shift', timedelta); yoksa None."""
    import datetime as dt
    text = text.strip().lower()
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})(?:\s+(\d{1,2}):(\d\d)(?::(\d\d))?)?", text)
    if m:
        d, mo, y, h, mi, sec = m.groups()
        try:
            return "set", dt.datetime(int(y), int(mo), int(d), int(h or 12), int(mi or 0), int(sec or 0)), h is None
        except ValueError:
            return None
    m = re.fullmatch(r"([+-])\s*((?:\d+\s*(?:" + _UNIT_RE + r")\s*)+)", text)
    if m:
        mins = sum(int(n) * _unit_minutes(u) for n, u in re.findall(r"(\d+)\s*(" + _UNIT_RE + ")", m[2]))
        if mins:
            return "shift", dt.timedelta(minutes=-mins if m[1] == "-" else mins), False
    return None


def date_commands(path, change):
    """Değişikliği bu dosya için exiv2 komutlarına çevirir → (komutlar, hata)."""
    import datetime as dt
    kind, val, date_only = change
    raw = read(path).get("rawTaken")
    if kind == "shift":
        if not raw:
            return None, tr("Çekim tarihi olmayan dosya kaydırılamaz")
        new = dt.datetime.strptime(raw, "%Y:%m:%d %H:%M:%S") + val
    elif date_only and raw:
        old = dt.datetime.strptime(raw, "%Y:%m:%d %H:%M:%S")
        new = val.replace(hour=old.hour, minute=old.minute, second=old.second)
    else:
        new = val
    stamp = new.strftime("%Y:%m:%d %H:%M:%S")
    return [f"set Exif.Photo.DateTimeOriginal {stamp}", f"set Exif.Photo.DateTimeDigitized {stamp}"], ""


BACKUP_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "arbor", "exif-yedek")
BACKUP_DAYS = 14


def backup(path):
    """Yazmadan önce özgün dosyanın kopyasını önbelleğe alır (geri alma için). Yolu ya da None döndürür."""
    import time
    import uuid
    try:
        os.makedirs(BACKUP_DIR, mode=0o700, exist_ok=True)
        cutoff = time.time() - BACKUP_DAYS * 86400
        for n in os.listdir(BACKUP_DIR):
            q = os.path.join(BACKUP_DIR, n)
            if os.lstat(q).st_mtime < cutoff:
                os.unlink(q)
        dst = os.path.join(BACKUP_DIR, uuid.uuid4().hex)
        with open_regular(path) as i, open(dst, "xb") as o:
            shutil.copyfileobj(i, o)
        return dst
    except OSError:
        return None


def _replace(src, path):
    """src'nin içeriğini path'in yerine atomik koyar; izinler ve zamanlar path'ten korunur."""
    fd, new = tempfile.mkstemp(prefix=".arbor-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "wb") as o, open(src, "rb") as i:
            shutil.copyfileobj(i, o)
        shutil.copystat(path, new)
        os.replace(new, path)
    except BaseException:
        if os.path.exists(new):
            os.unlink(new)
        raise


def restore(path, backup_path):
    """Yedeği özgün yerine koyar. Başarılıysa '', değilse hata iletisi."""
    try:
        _replace(backup_path, path)
    except OSError as e:
        return tr("Geri alınamadı: %1", e.strerror or e)
    _cache.clear()
    return ""


def modify(path, cmds):
    """exiv2 komutlarını yalıtılmış çalıştırıp sonucu denetleyerek dosyanın yerine koyar. '' ya da hata iletisi."""
    if not available():
        return tr("exiv2 ya da bubblewrap kurulu değil")
    try:
        st = os.stat(path)
        if st.st_size > MAX_INPUT:
            return tr("Dosya çok büyük")
        with open_regular(path) as f, tempfile.TemporaryDirectory(prefix="arbor-exif-") as work:
            tmp = os.path.join(work, "girdi")
            with open(tmp, "wb") as o:
                shutil.copyfileobj(f, o)
            cmd = sandbox._base_args() + ["--bind", work, "/w", "--chdir", "/tmp", EXIV2, "-q"]
            for c in cmds:
                cmd += ["-M", c]
            cmd.append("/w/girdi")
            try:
                r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT,
                                   preexec_fn=sandbox._limits)
            except subprocess.TimeoutExpired:
                return tr("Zaman aşımı")
            if r.returncode != 0:
                return tr("Bu dosya türüne yazılamadı")
            if not os.path.isfile(tmp) or os.path.islink(tmp) or os.path.getsize(tmp) < 16:
                return tr("Yazma sonucu geçersiz")
            _replace(tmp, path)
    except OSError as e:
        return tr("Yazılamadı: %1", e.strerror or e)
    _cache.clear()
    return ""


def write_gps(path, lat, lon):
    return modify(path, gps_commands(lat, lon))


IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff")


def folder_images(folder, limit=1500):
    try:
        names = sorted(n for n in os.listdir(folder) if n.lower().endswith(IMAGE_EXT))[:limit]
    except OSError:
        return []
    return [os.path.join(folder, n) for n in names if os.path.isfile(os.path.join(folder, n))]


def without_location(folder):
    """Klasördeki konumsuz fotoğrafların yolları."""
    paths = folder_images(folder)
    metas = read_many(paths)
    return [p for p in paths if "lat" not in metas.get(p, {})]


def nearby(path, max_hours=12):
    """Aynı klasörde, çekim saati bu fotoğrafa en yakın konumlu fotoğraf → {name, lat, lon, minutes} ya da {}."""
    import datetime as dt
    siblings = [p for p in folder_images(os.path.dirname(path)) if p != path]
    metas = read_many([path] + siblings)

    def when(p):
        raw = metas.get(p, {}).get("rawTaken")
        try:
            return dt.datetime.strptime(raw, "%Y:%m:%d %H:%M:%S") if raw else dt.datetime.fromtimestamp(os.stat(p).st_mtime)
        except (ValueError, OSError):
            return None
    me = when(path)
    if me is None:
        return {}
    best = None
    for p in siblings:
        m = metas.get(p, {})
        if "lat" not in m:
            continue
        t = when(p)
        if t is None:
            continue
        gap = abs((t - me).total_seconds())
        if gap <= max_hours * 3600 and (best is None or gap < best[0]):
            best = (gap, p, m)
    if not best:
        return {}
    return {"name": os.path.basename(best[1]), "lat": best[2]["lat"], "lon": best[2]["lon"],
            "minutes": int(best[0] // 60)}


def search_places(query, limit=5):
    """Nominatim'de yer arar → [{name, lat, lon}]. Ağa çıkar; yalnızca kullanıcı Ara'ya bastığında çağrılır."""
    import json
    import urllib.parse
    import urllib.request
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": query[:200], "format": "jsonv2", "limit": limit, "accept-language": "tr"})
    req = urllib.request.Request(url, headers={"User-Agent": "Arbor/1.0 (dosya yoneticisi)"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read(262144))
        out = []
        for hit in data[:limit]:
            lat, lon = float(hit["lat"]), float(hit["lon"])
            if abs(lat) <= 90 and abs(lon) <= 180:
                out.append({"name": str(hit.get("display_name", query))[:140], "lat": lat, "lon": lon})
        return out
    except (OSError, ValueError, KeyError, TypeError):
        return []


def reverse_place(lat, lon):
    """Koordinatın adresini Nominatim'den alır → metin ('' bulunamazsa). Yalnızca kullanıcı haritada tıkladığında çağrılır."""
    import json
    import urllib.parse
    import urllib.request
    url = "https://nominatim.openstreetmap.org/reverse?" + urllib.parse.urlencode(
        {"lat": f"{lat:.6f}", "lon": f"{lon:.6f}", "format": "jsonv2", "zoom": 16, "accept-language": "tr"})
    req = urllib.request.Request(url, headers={"User-Agent": "Arbor/1.0 (dosya yoneticisi)"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return str(json.loads(r.read(65536)).get("display_name", ""))[:160]
    except (OSError, ValueError, TypeError, AttributeError):
        return ""


def folder_locations(path, limit=200):
    """Fotoğrafın klasöründeki konumlu fotoğrafların yerleri; aynı yerdekiler tek işaret olur:
    [{name, lat, lon}]. Haritada 'burada başka fotoğraflar çekilmiş' göstermek için."""
    paths = [p for p in folder_images(os.path.dirname(path)) if p != path]
    metas = read_many(paths)
    groups = {}
    for p in paths:
        m = metas.get(p, {})
        if "lat" in m:
            groups.setdefault((round(m["lat"], 3), round(m["lon"], 3)), []).append((p, m))
    out = []
    for items in list(groups.values())[:limit]:
        p, m = items[0]
        name = os.path.basename(p) + (tr(" ve %1 fotoğraf daha", len(items) - 1) if len(items) > 1 else "")
        out.append({"name": name, "lat": m["lat"], "lon": m["lon"]})
    return out
