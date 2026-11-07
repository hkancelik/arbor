"""Arşivin içini açmadan listeler (Hızlı Bakış ve ayrıntı paneli için).

zip, Python'un zipfile modülüyle okunur: yalnızca merkez dizin okunur, hiçbir şey açılmaz ve eski Windows
zip'lerindeki Türkçe adlar arşiv açmadaki aynı çözümlemeyle düzelir. Geri kalan her şey (tar.*, rar, 7z,
iso…) `bsdtar -tvf` ile, bubblewrap içinde listelenir: libarchive'deki bir hata ev klasörüne ulaşamaz.
Kötü niyetli arşivlere karşı süre, çıktı ve girdi sayısı sınırlıdır; gösterilen satır sayısı da sınırlıdır.
"""
import collections
import os
import re
import select
import shutil
import subprocess
import threading
import time
import zipfile

from PySide6.QtCore import QObject, Signal, Slot

from . import sandbox
from .util import fmt_size, is_regular, natural_key, open_regular

LIMIT = 500                 # gösterilen en çok satır; gerisi "ve X tane daha"
MAX_ENTRIES = 200000        # bundan fazla girdi okunmaz (liste "en az" diye işaretlenir)
OUT_CAP = 24 << 20          # bsdtar çıktısı en çok 24 MB
TIMEOUT = 15

# bsdtar -tv --numeric-owner: izinler, bağlantı, uid, gid, boyut, ay gün saat|yıl, ad
_LINE = re.compile(r"^(\S{10})\s+\d+\s+\S+\s+\S+\s+(\d+)\s+\S+\s+\d+\s+\S+ (.*)$")


def parse_bsdtar(text):
    """bsdtar -tv çıktısından [{path, isDir, size}]. Kök (".") ve çözülemeyen satırlar atlanır."""
    out = []
    for line in text.splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        perms, size, name = m.group(1), int(m.group(2)), m.group(3)
        if perms[0] == "l" and " -> " in name:
            name = name.rsplit(" -> ", 1)[0]
        is_dir = perms[0] == "d" or name.endswith("/")
        path = _clean(name)
        if not path:
            continue
        out.append({"path": path, "isDir": is_dir, "size": 0 if is_dir else size})
        if len(out) >= MAX_ENTRIES:
            break
    return out


def _clean(name):
    return "/".join(p for p in name.split("/") if p not in ("", "."))


def error_code(stderr):
    s = stderr.lower()
    if re.search(r"encrypt|passphrase|password", s):
        return "encrypted"
    if re.search(r"unrecognized archive format|not an archive|unsupported|damaged|truncated|bad archive", s):
        return "unsupported"
    return "failed"


def summarize(entries, packed, limit=LIMIT):
    """Girdilerden ağaç: yalnızca dosya olarak geçen klasörler de eklenir, her düzeyde önce klasörler.
    İlk `limit` satır derinlik-öncelikli sırayla döner."""
    root = {"kids": {}, "isDir": True, "size": 0}
    for e in entries:
        node = root
        parts = e["path"].split("/")
        for i, part in enumerate(parts):
            last = i == len(parts) - 1
            kid = node["kids"].get(part)
            if kid is None:
                kid = node["kids"][part] = {"kids": {}, "isDir": not last or e["isDir"], "size": 0}
            if last and not e["isDir"]:
                kid["size"] = e["size"]
            elif not last:
                kid["isDir"] = True
            node = kid
    files = dirs = size = 0
    rows = []
    total = 0
    # yığınla gezilir: çok derin iç içe adlar özyineleme sınırına takılmasın
    stack = [(root, -1, "")]
    while stack:
        node, depth, name = stack.pop()
        if depth >= 0:
            total += 1
            if node["isDir"]:
                dirs += 1
            else:
                files += 1
                size += node["size"]
            if len(rows) < limit:
                rows.append({"name": name, "depth": depth, "isDir": node["isDir"],
                             "sizeText": "" if node["isDir"] else fmt_size(node["size"])})
        kids = sorted(node["kids"].items(), key=lambda kv: (not kv[1]["isDir"], natural_key(kv[0])))
        for n, k in reversed(kids):
            stack.append((k, depth + 1, n))
    ratio = max(1, round(100 * packed / size)) if size > 0 and packed > 0 else -1
    return {"rows": rows, "more": total - len(rows), "files": files, "dirs": dirs, "size": size,
            "sizeText": fmt_size(size), "packed": packed, "ratio": ratio}


def run_capped(cmd, timeout=TIMEOUT, cap=OUT_CAP, cancel=None, preexec=None):
    """Komutu çalıştırır; süre, çıktı sınırı aşılınca ya da iptal edilince öldürür.
    (stdout baytları, stderr baytları, çıkış kodu, yarıda kaldı mı) döner."""
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             preexec_fn=preexec)
    except OSError as ex:
        return b"", str(ex).encode(), -1, False
    out, err = bytearray(), bytearray()
    deadline = time.monotonic() + timeout
    partial = False
    fds = {p.stdout.fileno(): out, p.stderr.fileno(): err}
    try:
        while fds:
            left = deadline - time.monotonic()
            if left <= 0 or (cancel is not None and cancel.is_set()) or len(out) > cap:
                partial = True
                break
            r, _w, _x = select.select(list(fds), [], [], min(left, 0.1))
            for fd in r:
                chunk = os.read(fd, 1 << 16)
                if not chunk:
                    del fds[fd]
                elif len(fds[fd]) < cap + (1 << 16):
                    fds[fd] += chunk
    finally:
        if partial:
            p.kill()
        try:
            rc = p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            p.kill()
            rc = -1
        p.stdout.close()
        p.stderr.close()
    return bytes(out[:cap] if partial else out), bytes(err[-65536:]), rc, partial


def _fail(code, detail=""):
    return {"ok": False, "error": code, "detail": detail, "encrypted": code == "encrypted"}


def _list_zip(fh, archive_size, limit):
    from .ops import _Job       # arşiv açmayla aynı ad çözümlemesi (cp857)
    with zipfile.ZipFile(fh) as z:
        infos = z.infolist()
    partial = len(infos) > MAX_ENTRIES
    infos = infos[:MAX_ENTRIES]
    entries = [{"path": _clean(_Job._zip_name(i)), "isDir": i.is_dir(), "size": 0 if i.is_dir() else i.file_size}
               for i in infos]
    entries = [e for e in entries if e["path"]]
    packed = sum(i.compress_size for i in infos) or archive_size
    r = summarize(entries, packed, limit)
    r.update(ok=True, error="", detail="", partial=partial, encrypted=any(i.flag_bits & 0x1 for i in infos))
    return r


def _list_bsdtar(path, archive_size, limit, cancel):
    tool = shutil.which("bsdtar")
    if not tool:
        return _fail("notool")
    if not sandbox.available():
        return _fail("nosandbox")
    ext = os.path.splitext(path)[1][:10]
    inner = "/in/arsiv" + ext
    cmd = sandbox._base_args() + ["--ro-bind", path, inner, "--chdir", "/tmp",
                                  "/usr/bin/bsdtar", "-tvf", inner, "--numeric-owner"]
    out, err, rc, partial = run_capped(cmd, cancel=cancel, preexec=sandbox._limits)
    entries = parse_bsdtar(out.decode("utf-8", "replace"))
    stderr = err.decode("utf-8", "replace").strip()
    code = error_code(stderr) if rc != 0 and not partial else ""
    if not entries:
        if partial:
            return _fail("timeout")
        return _fail(code or "empty", stderr.splitlines()[-1] if stderr else "")
    r = summarize(entries, archive_size, limit)
    r.update(ok=True, error="", detail="", partial=partial or bool(code) or len(entries) >= MAX_ENTRIES,
             encrypted=code == "encrypted")
    return r


def list_archive(path, limit=LIMIT, cancel=None):
    """Arşivin içeriği, açmadan. Sonuç QML'e doğrudan verilebilecek bir sözlüktür."""
    if not is_regular(path):
        return _fail("notfile")
    try:
        with open_regular(path) as fh:
            size = os.fstat(fh.fileno()).st_size
            if zipfile.is_zipfile(fh):
                try:
                    return _list_zip(fh, size, limit)
                except (zipfile.BadZipFile, OSError, ValueError, EOFError, NotImplementedError):
                    pass        # bozuk merkez dizin: libarchive akış olarak okumayı dener
    except OSError as ex:
        return _fail("failed", ex.strerror or str(ex))
    return _list_bsdtar(path, size, limit, cancel)


class ArchiveLister(QObject):
    """QML: Archives.request(jeton, yol) → ready(jeton, sonuç). Eski istek cancel(jeton) ile iptal edilir;
    iptal edilen istek hiçbir zaman sonuç bildirmez, böylece hızlı gezinmede bayat liste görünmez."""
    ready = Signal(str, "QVariantMap")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lock = threading.Lock()
        self._jobs = {}                                 # jeton -> iptal olayı
        self._cache = collections.OrderedDict()        # (yol, boyut, mtime) -> sonuç

    @Slot(str, str)
    def request(self, token, path):
        ev = threading.Event()
        with self._lock:
            self._jobs[token] = ev
        threading.Thread(target=self._work, args=(token, path, ev), daemon=True).start()

    @Slot(str)
    def cancel(self, token):
        with self._lock:
            ev = self._jobs.pop(token, None)
        if ev is not None:
            ev.set()

    def _work(self, token, path, ev):
        try:
            st = os.stat(path)
            key = (os.path.realpath(path), st.st_size, st.st_mtime_ns)
        except OSError:
            key = None
        with self._lock:
            res = self._cache.get(key) if key else None
        if res is None:
            res = list_archive(path, cancel=ev)
            if key and res.get("ok") and not ev.is_set():
                with self._lock:
                    self._cache[key] = res
                    while len(self._cache) > 12:
                        self._cache.popitem(last=False)
        with self._lock:
            if ev.is_set() or self._jobs.get(token) is not ev:
                return
            del self._jobs[token]
        self.ready.emit(token, res)
