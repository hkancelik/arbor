"""Disk kullanımı: klasör ağacını arka planda tarar, boyutları sunburst grafiği ve sıralı liste için hazırlar.

Boyut diskte kaplanan gerçek yerdir (st_blocks * 512); sert bağlar bir kez sayılır, sembolik bağlar izlenmez,
varsayılan olarak başka dosya sistemine geçilmez (st_dev). Okunamayan klasörler sayılır. Her klasörde yalnızca en
büyük KEEP dosya ayrı tutulur, gerisi tek toplam olarak (rest_*) saklanır: milyonlarca dosyalı ağaçlar bellekte
şişmez. Silme/geri alma sonrası `rescan` yalnızca ilgili klasörü yeniden okur. Tarama sürerken `view` her an
çağrılabilir; grafik kademeli dolar.
"""
import os
import shutil
import stat
import time

from PySide6.QtCore import Property, QObject, QThread, Signal, Slot

from .i18n import tr, trn

CATS = ("image", "video", "audio", "doc", "archive", "other")
CAT_INDEX = {c: i for i, c in enumerate(CATS)}
KEEP = 40               # klasör başına ayrı tutulan en büyük dosya sayısı
LIST_LIMIT = 500        # listede gösterilen en çok satır
MIN_FRAC = 0.006        # toplamın bundan küçük payı olan dilimler "diğer"de birleşir
RINGS = 3
UNREADABLE_CAP = 200

_EXT = {
    "image": "jpg jpeg png gif webp bmp tif tiff svg heic heif avif ico raw cr2 nef arw dng psd xcf kra",
    "video": "mp4 mkv webm mov avi wmv flv m4v mpg mpeg ts 3gp ogv",
    "audio": "mp3 flac ogg oga opus wav m4a aac wma aiff mid midi",
    "doc": "pdf doc docx odt rtf txt md xls xlsx ods csv ppt pptx odp epub mobi djvu tex html htm",
    "archive": "zip rar 7z tar gz bz2 xz zst tgz txz tbz tbz2 iso img cpio cab jar deb rpm appimage",
}
_BY_EXT = {e: c for c, exts in _EXT.items() for e in exts.split()}


def category(name):
    ext = os.path.splitext(name)[1][1:].lower()
    return _BY_EXT.get(ext, "other")


def _stat(entry):
    return entry.stat(follow_symlinks=False)


class Node:
    __slots__ = ("name", "parent", "dirs", "items", "size", "files", "cats", "own_size", "own_files", "own_cats",
                 "rest_size", "rest_count")

    def __init__(self, name, parent=None):
        self.name, self.parent = name, parent
        self.dirs = {}
        self.items = []          # (ad, boyut, tür indeksi): en büyük dosyalar
        self.size = 0
        self.files = 0
        self.cats = [0] * len(CATS)
        self.own_size = 0        # yalnızca bu klasörün kendisi ve doğrudan dosyaları
        self.own_files = 0
        self.own_cats = [0] * len(CATS)
        self.rest_size = 0
        self.rest_count = 0

    @property
    def path(self):
        parts, n = [], self
        while n.parent is not None:
            parts.append(n.name)
            n = n.parent
        parts.append(n.name)
        return os.path.join(*reversed(parts))

    def dominant(self):
        """Bayt olarak en çok yer kaplayan dosya türü; boş klasör "other"."""
        best = max(range(len(CATS)), key=lambda i: self.cats[i])
        return CATS[best] if self.cats[best] > 0 else "other"


class Scanner:
    def __init__(self, root, cross_device=False):
        self.root_path = os.path.abspath(root)
        self.root = Node(self.root_path)
        self.cross_device = cross_device
        self.dev = None
        self.seen = set()            # (aygıt, inode): birden çok adı olan dosyalar
        self.files = 0               # ilerleme sayaçları (gerçek toplam root.files)
        self.bytes = 0
        self.unreadable = 0
        self.unreadable_paths = []
        self.skipped_mounts = []
        self.cancelled = False
        self.current = ""
        self._cancel = lambda: False
        self._progress = None
        self._interval = 0.2
        self._last = 0.0

    # ---- ağaç ----
    def find(self, path):
        path = os.path.normpath(path)
        if path == self.root_path:
            return self.root
        prefix = self.root_path.rstrip(os.sep) + os.sep
        if not path.startswith(prefix):
            return None
        node = self.root
        for part in path[len(prefix):].split(os.sep):
            node = node.dirs.get(part)
            if node is None:
                return None
        return node

    @staticmethod
    def _push(node, size, files, cats):
        while node is not None:
            node.size += size
            node.files += files
            for i, c in enumerate(cats):
                node.cats[i] += c
            node = node.parent

    def _remove(self, node):
        if node.parent is None:
            self._push(node, -node.size, -node.files, [-c for c in node.cats])
            node.dirs.clear()
            node.items = []
            node.own_size = node.own_files = node.rest_size = node.rest_count = 0
            node.own_cats = [0] * len(CATS)
            return
        self._push(node.parent, -node.size, -node.files, [-c for c in node.cats])
        node.parent.dirs.pop(node.name, None)

    # ---- tarama ----
    def run(self, cancel=None, progress=None, interval=0.2):
        """Kökten başlayarak tüm ağacı okur. progress(dosya, bayt, okunamayan, şimdiki yol)."""
        self._setup(cancel, progress, interval)
        try:
            st = os.lstat(self.root_path)
        except OSError:
            self.unreadable += 1
            self.unreadable_paths.append(self.root_path)
            return
        self.dev = st.st_dev
        self._walk([(self.root, self.root_path, st)], refresh=False)

    def rescan(self, path, cancel=None, progress=None, interval=0.2):
        """Tek klasörü yeniden okur (dosyalar + yeni/kaybolan alt klasörler); atalarının toplamı düzelir.
        Klasör artık yoksa ağaçtan çıkar. Yeni çıkan alt klasörler derinlemesine taranır."""
        node = self.find(path)
        if node is None:
            return False
        self._setup(cancel, progress, interval)
        real = node.path
        try:
            st = os.lstat(real)
        except OSError:
            self._remove(node)
            return True
        if self.dev is None:
            self.dev = st.st_dev
        self._walk([(node, real, st)], refresh=True)
        return True

    def _setup(self, cancel, progress, interval):
        self._cancel = cancel or (lambda: False)
        self._progress = progress
        self._interval = interval
        self._last = 0.0
        self.cancelled = False

    def _tick(self, force=False):
        if self._progress is None:
            return
        now = time.monotonic()
        if force or now - self._last >= self._interval:
            self._last = now
            self._progress(self.files, self.bytes, self.unreadable, self.current)

    def _walk(self, stack, refresh):
        while stack:
            if self._cancel():
                self.cancelled = True
                return
            node, path, st = stack.pop()
            self.current = path
            self._read_dir(node, path, st, stack, refresh)
            self._tick()
        self._tick(force=True)

    def _read_dir(self, node, path, st, stack, refresh):
        new_size = st.st_blocks * 512
        new_files = 0
        new_cats = [0] * len(CATS)
        found, seen_dirs = [], set()
        n = 0
        try:
            it = os.scandir(path)
        except OSError:
            it = None
            self.unreadable += 1
            if len(self.unreadable_paths) < UNREADABLE_CAP:
                self.unreadable_paths.append(path)
        if it is not None:
            with it:
                while True:
                    try:
                        entry = next(it)
                    except StopIteration:
                        break
                    except OSError:
                        break
                    n += 1
                    if n % 512 == 0:
                        if self._cancel():
                            self.cancelled = True
                            return
                        self._tick()
                    try:
                        est = _stat(entry)
                    except OSError:
                        continue
                    name = entry.name
                    if stat.S_ISDIR(est.st_mode):
                        if not self.cross_device and self.dev is not None and est.st_dev != self.dev:
                            if len(self.skipped_mounts) < UNREADABLE_CAP:
                                self.skipped_mounts.append(entry.path)
                            continue
                        seen_dirs.add(name)
                        child = node.dirs.get(name) if refresh else None
                        if child is None:
                            child = Node(name, node)
                            node.dirs[name] = child
                            stack.append((child, entry.path, est))
                        continue
                    if est.st_nlink > 1 and stat.S_ISREG(est.st_mode) and not refresh:
                        key = (est.st_dev, est.st_ino)
                        if key in self.seen:
                            continue
                        self.seen.add(key)
                    size = est.st_blocks * 512
                    ci = CAT_INDEX[category(name)]
                    new_size += size
                    new_files += 1
                    new_cats[ci] += size
                    found.append((name, size, ci))
                    self.files += 1
                    self.bytes += size
        # kaybolan alt klasörler (yenilemede)
        if refresh:
            for name in [k for k in node.dirs if k not in seen_dirs]:
                self._remove(node.dirs[name])
        found.sort(key=lambda t: -t[1])
        keep, rest = found[:KEEP], found[KEEP:]
        node.items = keep
        node.rest_size = sum(t[1] for t in rest)
        node.rest_count = len(rest)
        self._push(node, new_size - node.own_size, new_files - node.own_files,
                   [a - b for a, b in zip(new_cats, node.own_cats)])
        node.own_size, node.own_files, node.own_cats = new_size, new_files, new_cats


# ---- görünüm: grafik dilimleri ve liste ----
def _entries(node):
    """Düğümün çocukları: [(ad, yol, boyut, tür, klasör mü, düğüm)]; yeni boyuta göre sıralı."""
    base = node.path
    out = [(c.name, os.path.join(base, c.name), c.size, c.dominant(), True, c) for c in list(node.dirs.values())]
    out += [(nm, os.path.join(base, nm), sz, CATS[ci], False, None) for nm, sz, ci in list(node.items)]
    out.sort(key=lambda t: -t[2])
    return out, node.rest_size, node.rest_count


def _other(parent_path, size, count, a0, a1, ring):
    return {"ring": ring, "a0": a0, "a1": a1, "name": trn("Diğer (%n öğe)", count), "path": parent_path + "\0other",
            "parent": parent_path, "size": size, "cat": "other", "isDir": False, "other": True, "count": count}


def arcs(node, rings=RINGS, min_frac=MIN_FRAC):
    """Sunburst dilimleri (düz liste). a0/a1: 0..1 arası tur kesri; ring 1 en içteki halka.
    Toplamın min_frac'ından küçük dilimler her ebeveynde tek "diğer" diliminde birleşir."""
    total = node.size
    out = []
    if total <= 0:
        return out

    def level(parent_node, parent_path, a0, a1, ring, parent_size):
        entries, rest_size, rest_count = _entries(parent_node)
        span = a1 - a0
        if parent_size <= 0 or span <= 0:
            return
        small, big = [], []
        for e in entries:
            (big if e[2] / total >= min_frac else small).append(e)
        osize = sum(e[2] for e in small) + rest_size
        ocount = len(small) + rest_count
        if len(small) == 1 and rest_count == 0:
            big.append(small[0])
            big.sort(key=lambda t: -t[2])
            osize, ocount = 0, 0
        pos = a0
        for name, path, size, cat, isdir, child in big:
            w = min(span * size / parent_size, a1 - pos)
            if w <= 0:
                continue
            out.append({"ring": ring, "a0": pos, "a1": pos + w, "name": name, "path": path, "parent": parent_path,
                        "size": size, "cat": cat, "isDir": isdir, "other": False, "count": 0})
            if isdir and ring < rings:
                level(child, path, pos, pos + w, ring + 1, size)
            pos += w
        if ocount > 0 and osize > 0:
            w = min(span * osize / parent_size, a1 - pos)
            if w > 0:
                out.append(_other(parent_path, osize, ocount, pos, pos + w, ring))

    level(node, node.path, 0.0, 1.0, 1, total)
    return out


def listing(node, limit=LIST_LIMIT):
    """Sıralı liste: ad, boyut, pay (0..1), tür; limit aşılırsa kalanlar tek "diğer" satırında."""
    entries, rest_size, rest_count = _entries(node)
    total = node.size or 1
    rows = [{"name": n, "path": p, "size": s, "pct": s / total, "cat": c, "isDir": d, "other": False, "count": 0}
            for n, p, s, c, d, _ in entries[:limit]]
    osize = sum(e[2] for e in entries[limit:]) + rest_size
    ocount = len(entries[limit:]) + rest_count
    if ocount:
        row = _other(node.path, osize, ocount, 0, 0, 0)
        row["name"] = tr("Diğer dosyalar ve küçük öğeler") if not entries[limit:] else row["name"]
        row["pct"] = osize / total
        rows.append(row)
        rows.sort(key=lambda r: -r["size"])
    return rows


def capsule_layers(cats, view_size, total, used):
    """Dikey kapsül katmanları (alttan üste): [{cat, frac}]. frac diskin toplamına oranıdır."""
    total, used, view_size = float(total), float(used), float(view_size)
    if total <= 0 or used <= 0:
        return []
    scale = 1.0 if view_size <= used else used / view_size
    out = []
    for c in CATS:
        v = float((cats or {}).get(c, 0.0)) * scale / total
        if v > 0:
            out.append({"cat": c, "frac": v})
    if view_size < used:
        outside = (used - max(0.0, view_size)) / total
        if outside > 0:
            out.append({"cat": "outside", "frac": outside})
    return out


# ---- Qt hizmeti ----
class _Worker(QThread):
    progress = Signal(int, float, int, str)

    def __init__(self, scanner, path=None):
        super().__init__()
        self.scanner, self.path = scanner, path
        self.cancelled = False

    def run(self):
        cb = lambda f, b, u, p: self.progress.emit(f, float(b), u, p)    # noqa: E731
        if self.path is None:
            self.scanner.run(cancel=lambda: self.cancelled, progress=cb)
        else:
            self.scanner.rescan(self.path, cancel=lambda: self.cancelled, progress=cb)


class DiskUsage(QObject):
    stateChanged = Signal()
    updated = Signal()          # tarama ilerledi: görünüm yenilenebilir
    finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sc = None
        self._worker = None
        self._pending = []
        self._alive = set()
        self._cross = False

    def _running(self):
        return self._worker is not None

    running = Property(bool, _running, notify=stateChanged)
    root = Property(str, lambda s: s._sc.root_path if s._sc else "", notify=stateChanged)
    files = Property(int, lambda s: s._sc.files if s._sc else 0, notify=updated)
    bytes = Property(float, lambda s: float(s._sc.bytes) if s._sc else 0.0, notify=updated)
    unreadable = Property(int, lambda s: s._sc.unreadable if s._sc else 0, notify=updated)
    skipped = Property(int, lambda s: len(s._sc.skipped_mounts) if s._sc else 0, notify=updated)
    current = Property(str, lambda s: s._sc.current if s._sc else "", notify=updated)
    cancelled = Property(bool, lambda s: bool(s._sc and s._sc.cancelled), notify=stateChanged)

    @Slot(str, bool)
    def start(self, path, cross_device=False):
        self.cancel(wait=True)
        self._pending = []
        self._cross = bool(cross_device)
        self._sc = Scanner(path, cross_device)
        self._launch(None)

    def _launch(self, path):
        w = _Worker(self._sc, path)
        w.progress.connect(lambda *_: self.updated.emit())
        w.finished.connect(lambda w=w: self._done(w))
        self._worker = w
        self._alive.add(w)
        self.stateChanged.emit()
        w.start()

    def _done(self, w):
        self._alive.discard(w)
        if w is not self._worker:
            return
        self._worker = None
        self.stateChanged.emit()
        self.updated.emit()
        if self._pending and self._sc is not None and not self._sc.cancelled:
            self._launch(self._pending.pop(0))
            return
        self.finished.emit()

    @Slot()
    def cancel(self, wait=False):
        if self._worker:
            self._worker.cancelled = True
            if wait:
                self._worker.wait()
                self._alive.discard(self._worker)
                self._worker = None
        self._pending = []

    @Slot(str)
    def rescan(self, path):
        """Silme/geri alma sonrası: klasörü (yoksa var olan en yakın atasını) yeniden okur."""
        if self._sc is None:
            return
        while path and self._sc.find(path) is None and path != self._sc.root_path:
            path = os.path.dirname(path)
        if self._sc.find(path) is None:
            return
        if self._worker:
            if path not in self._pending:
                self._pending.append(path)
            return
        self._launch(path)

    @Slot(str, result="QVariantMap")
    def view(self, path):
        node = self._sc.find(path) if self._sc else None
        if node is None:
            return {"ok": False}
        return {"ok": True, "path": node.path, "name": node.name if node.parent else node.path,
                "size": float(node.size), "files": node.files, "dirs": len(node.dirs),
                "parent": node.parent.path if node.parent else "",
                "cats": {c: float(node.cats[i]) for i, c in enumerate(CATS)},
                "arcs": arcs(node), "items": listing(node)}

    @Slot(result="QVariantList")
    def unreadablePaths(self):
        return list(self._sc.unreadable_paths) if self._sc else []

    @Slot(str, result="QVariantMap")
    def space(self, path):
        try:
            u = shutil.disk_usage(path)
        except OSError:
            return {"ok": False, "total": 0.0, "used": 0.0}
        return {"ok": u.total > 0, "total": float(u.total), "used": float(u.used)}

    @Slot("QVariantMap", float, float, float, result="QVariantList")
    def capsuleLayers(self, cats, view_size, total, used):
        return capsule_layers(cats, view_size, total, used)
