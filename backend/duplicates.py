"""Kopya dosya bulucu: bir klasörde (alt klasörler dahil) içeriği birebir aynı dosyaları arka planda bulur.

Üç aşama, her biri öncekinin adaylarını daraltır, böylece büyük klasörlerde bile çoğu dosya hiç okunmaz:
  1. boyuta göre grupla (0 bayt ve alt sınırın altındakiler dışarıda),
  2. ilk ve son 64 KB'ın özeti,
  3. tam içerik özeti (blake2b, 1 MiB bloklar).
Sembolik bağlar izlenmez; FIFO, aygıt ve soketler açılmaz (open_regular); aynı inode'a giden sert bağlar
kopya sayılmaz. Çöpe atma `FileOps.trash` ile yapılır (geri alınabilir); bir gruptaki tüm kopyalar silinemez.
"""
import hashlib
import os
import threading
import time

from PySide6.QtCore import QMimeDatabase, QObject, QThread, Property, Signal, Slot

from .i18n import tr, trn
from .util import CLOUD_ROOT, fmt_size, fmt_time, open_regular, remote_root

PART = 64 * 1024            # aşama 2: dosyanın başından ve sonundan okunan miktar
BLOCK = 1 << 20             # aşama 3: blok boyu
DEFAULT_MIN_SIZE = 1024     # varsayılan alt sınır (bayt)


class Cancelled(Exception):
    pass


def _walk(root, include_hidden, cancelled):
    """Sıradan dosyaları (boyut, aygıt, inode, mtime) ile döndürür; sembolik bağları izlemez."""
    stack = [root]
    seen_inodes = set()
    while stack:
        if cancelled():
            raise Cancelled()
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                name = e.name
                if not include_hidden and (name.startswith(".") or name == ".git"):
                    continue
                try:
                    if e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                        continue
                    if not e.is_file(follow_symlinks=False):   # FIFO, aygıt, soket
                        continue
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                key = (st.st_dev, st.st_ino)
                if key in seen_inodes:      # sert bağ: aynı dosyanın ikinci adı
                    continue
                seen_inodes.add(key)
                yield e.path, st


def _partial_digest(path, size):
    """(özet, tam mı): küçük dosyalarda ilk+son parçalar dosyanın tamamını kapsar, aşama 3 gerekmez."""
    h = hashlib.blake2b(digest_size=20)
    with open_regular(path) as f:
        if size <= 2 * PART:
            data = f.read(size + 1)
            if len(data) != size:
                return None, False
            h.update(data)
            return h.digest(), True
        h.update(f.read(PART))
        f.seek(size - PART)
        h.update(f.read(PART))
    return h.digest(), False


def _full_digest(path, size, cancelled, add_bytes):
    h = hashlib.blake2b(digest_size=32)
    read = 0
    with open_regular(path) as f:
        while True:
            if cancelled():
                raise Cancelled()
            block = f.read(BLOCK)
            if not block:
                break
            read += len(block)
            h.update(block)
            add_bytes(len(block))
    return h.digest() if read == size else None     # okunurken değiştiyse aday olmaktan çıkar


_mdb = None


def _describe(path, size, mtime):
    global _mdb
    from .model import is_thumbable
    if _mdb is None:
        _mdb = QMimeDatabase()
    mt = _mdb.mimeTypeForFile(path, QMimeDatabase.MatchMode.MatchExtension)
    return {"path": path, "name": os.path.basename(path), "dir": os.path.dirname(path),
            "size": size, "sizeText": fmt_size(size), "mtime": mtime, "mtimeText": fmt_time(mtime),
            "icon": f"{mt.iconName()}|{mt.genericIconName()}|text-x-generic",
            "thumbable": is_thumbable(mt.name(), size)}


def scan(root, opts, cancelled, progress, meta_out=None):
    """Kopya gruplarını döndürür (en çok yer kaplayan önce); iptal edilirse None.
    opts: minSize (bayt, en az 1), includeHidden. progress(aşama 1-3, oran ya da -1, ayrıntı).
    meta_out verilirse yol → (boyut, mtime_ns) ile doldurulur (çöpe atmadan önce değişmediği doğrulanır)."""
    min_size = max(1, int(opts.get("minSize", DEFAULT_MIN_SIZE)))
    include_hidden = bool(opts.get("includeHidden", False))
    meta = {}                       # yol → (boyut, mtime_ns)
    by_size = {}
    count = 0

    try:
        # aşama 1: boyuta göre
        for path, st in _walk(root, include_hidden, cancelled):
            count += 1
            if count % 200 == 0:
                progress(1, -1.0, count)
            if st.st_size < min_size:
                continue
            by_size.setdefault(st.st_size, []).append(path)
            meta[path] = (st.st_size, st.st_mtime_ns, st.st_mtime)
        progress(1, -1.0, count)
        cands = [(s, ps) for s, ps in by_size.items() if len(ps) > 1]
        total = sum(len(ps) for _s, ps in cands)

        # aşama 2: ilk+son 64 KB
        stage3, final = [], []
        done = 0
        for size, paths in cands:
            by_part = {}
            for p in paths:
                if cancelled():
                    raise Cancelled()
                done += 1
                if done % 20 == 0 or done == total:
                    progress(2, done / max(1, total), total)
                try:
                    dg, full = _partial_digest(p, size)
                except OSError:
                    continue
                if dg is None:
                    continue
                by_part.setdefault((dg, full), []).append(p)
            for (dg, full), ps in by_part.items():
                if len(ps) > 1:
                    (final if full else stage3).append((size, dg, ps))

        # aşama 3: tam içerik
        todo = sum(size * len(ps) for size, _dg, ps in stage3)
        read = [0]

        def add(n):
            read[0] += n
            progress(3, min(1.0, read[0] / max(1, todo)), todo)
        groups = [(size, dg, ps) for size, dg, ps in final]
        for size, _dg, paths in stage3:
            by_full = {}
            for p in paths:
                try:
                    dg = _full_digest(p, size, cancelled, add)
                except OSError:
                    continue
                if dg is not None:
                    by_full.setdefault(dg, []).append(p)
            for dg, ps in by_full.items():
                if len(ps) > 1:
                    groups.append((size, dg, ps))
    except Cancelled:
        return None

    out = []
    for size, dg, paths in groups:
        files = []
        for p in sorted(paths):
            sz, _ns, mt = meta[p]
            files.append(_describe(p, sz, mt))
        wasted = size * (len(files) - 1)
        out.append({"size": size, "sizeText": fmt_size(size), "wasted": wasted, "wastedText": fmt_size(wasted),
                    "hash": dg.hex(), "files": files})
    out.sort(key=lambda g: (-g["wasted"], g["files"][0]["path"]))
    for i, g in enumerate(out):
        g["id"] = i
    if meta_out is not None:
        meta_out.update({p: (m[0], m[1]) for p, m in meta.items()})
    return out


def pick_keep(files, rule):
    """Hızlı seçim kuralı: gruptan saklanacak dosyanın yolu. newest | oldest | shortest."""
    if rule == "newest":
        return max(files, key=lambda f: (f["mtime"], -len(f["path"])))["path"]
    if rule == "oldest":
        return min(files, key=lambda f: (f["mtime"], len(f["path"])))["path"]
    if rule == "shortest":
        return min(files, key=lambda f: (len(f["path"]), f["path"]))["path"]
    raise ValueError(rule)


def _summary(groups, scanned, seconds):
    files = sum(len(g["files"]) for g in groups)
    wasted = sum(g["wasted"] for g in groups)
    return {"groups": len(groups), "files": files, "extra": files - len(groups), "wasted": wasted,
            "wastedText": fmt_size(wasted), "scanned": scanned, "seconds": round(seconds, 1)}


class _ScanThread(QThread):
    progress = Signal(int, float, int)
    result = Signal(object, float, object)

    def __init__(self, root, opts):
        super().__init__()
        self.root, self.opts = root, opts
        self.meta = {}
        self._stop = threading.Event()

    def cancel(self):
        self._stop.set()

    def run(self):
        t0 = time.time()
        last = [0.0]

        def prog(stage, frac, n):
            now = time.monotonic()
            if now - last[0] > 0.1:
                last[0] = now
                self.progress.emit(stage, frac, n)
        res = None
        try:
            res = scan(self.root, self.opts, self._stop.is_set, prog, self.meta)
        except Exception:   # beklenmeyen hata: sonuç boş döner, arayüz takılı kalmaz
            res = []
        self.result.emit(res, time.time() - t0, self.meta)


class DuplicateFinder(QObject):
    runningChanged = Signal()
    progressChanged = Signal()
    finished = Signal("QVariantList", "QVariantMap")   # gruplar, özet
    failed = Signal(str)
    cancelled = Signal()
    trashed = Signal("QVariantList")                   # çöpe taşınan yollar

    def __init__(self, ops, parent=None):
        super().__init__(parent)
        self._ops = ops
        self._job = None
        self._progress, self._label = -1.0, ""
        self._groups = []
        self._meta = {}
        self._root = ""

    running = Property(bool, lambda s: s._job is not None, notify=runningChanged)
    progress = Property(float, lambda s: s._progress, notify=progressChanged)
    progressLabel = Property(str, lambda s: s._label, notify=progressChanged)
    root = Property(str, lambda s: s._root, notify=runningChanged)

    @Slot(str, "QVariantMap")
    def start(self, path, opts):
        if self._job is not None:
            return
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            self.failed.emit(tr("“%1” bir klasör değil ya da erişilemiyor.", path))
            return
        if path.startswith(CLOUD_ROOT + "/") or path == CLOUD_ROOT or remote_root(path) is not None:
            self.failed.emit(tr("Bulut ve ağ klasörlerinde kopya aranmaz: her dosyanın indirilmesi gerekirdi."))
            return
        self._root = path
        self._groups, self._meta = [], {}
        self._set_progress(-1.0, tr("Klasörler okunuyor…"))
        job = self._job = _ScanThread(path, dict(opts or {}))
        job.progress.connect(self._on_progress)
        job.result.connect(self._on_result)
        job.finished.connect(job.deleteLater)
        job.start()
        self.runningChanged.emit()

    @Slot()
    def cancel(self):
        if self._job is not None:
            self._job.cancel()

    def _set_progress(self, frac, label):
        self._progress, self._label = frac, label
        self.progressChanged.emit()

    def _on_progress(self, stage, frac, n):
        if stage == 1:
            label = tr("1/3 Dosyalar taranıyor: %1", trn("%n dosya", n))
        elif stage == 2:
            label = tr("2/3 Adaylar eleniyor: %1", trn("%n dosya", n))
        else:
            label = tr("3/3 Tam içerik karşılaştırılıyor: %1", fmt_size(n))
        self._set_progress(frac, label)

    def _on_result(self, groups, seconds, meta):
        self._job = None
        self._set_progress(-1.0, "")
        self.runningChanged.emit()
        if groups is None:
            self.cancelled.emit()
            return
        self._groups = groups
        self._meta = meta
        self.finished.emit(groups, _summary(groups, len(self._meta), seconds))

    @Slot("QVariantList", str, result=str)
    def keepFor(self, files, rule):
        """Hızlı seçim: dosya listesinden saklanacak yolu seçer (arayüzdeki grup satırları için)."""
        return pick_keep(files, rule)

    def _unchanged(self, path):
        """Tarama anındaki boyut ve zaman damgasıyla aynı sıradan dosya mı?"""
        want = self._meta.get(path)
        try:
            st = os.lstat(path)
        except OSError:
            return False
        return want is not None and os.path.isfile(path) and not os.path.islink(path) \
            and (st.st_size, st.st_mtime_ns) == want

    @Slot("QVariantList", result="QVariantList")
    def trashSelected(self, paths):
        """Seçilenleri çöpe taşır (geri alınabilir). Tarama sonucunda olmayan ya da sonradan değişen dosyalar
        ve her grupta en az bir sağlam kopyayı bırakmayan seçimler atlanır. Çöpe giden yolları döndürür."""
        chosen = set(paths)
        ok = []
        for g in self._groups:
            gp = [f["path"] for f in g["files"]]
            sel = [p for p in gp if p in chosen]
            if not sel:
                continue
            keepers = [p for p in gp if p not in chosen and self._unchanged(p)]
            if not keepers:
                continue
            ok.extend(p for p in sel if self._unchanged(p))
        if not ok:
            return []
        self._ops.trash(ok)
        gone = [p for p in ok if not os.path.lexists(p)]
        if gone:
            gset = set(gone)
            for g in self._groups:
                g["files"] = [f for f in g["files"] if f["path"] not in gset]
            self._groups = [g for g in self._groups if len(g["files"]) > 1]
            self.trashed.emit(gone)
        return gone
