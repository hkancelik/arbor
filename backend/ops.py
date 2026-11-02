"""Dosya işlemleri: kopyala/taşı/sil (arka planda, ilerlemeli), çöp, pano, geri alma."""
import grp
import os
import pwd
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time
import zipfile

from PySide6.QtCore import (QFile, QMimeData, QMimeDatabase, QObject, QProcess, QStorageInfo,
                            QThread, QUrl, Property, Signal, Slot)
from PySide6.QtGui import QDesktopServices, QGuiApplication

from .util import (HOME, is_regular, is_sensitive, open_regular, TRASH_FILES, display_name, fmt_size, fmt_time_long, natural_key,
                   remote_root, special_icon, unique_path)


class Cancelled(Exception):
    pass


def _same_device(a, b):
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return False


def _is_dir(p):
    return os.path.isdir(p) and not os.path.islink(p)


def _inside(child, parent):
    child, parent = os.path.realpath(child), os.path.realpath(parent)
    return child == parent or child.startswith(parent.rstrip("/") + "/")


class _Job(QThread):
    progress = Signal(float, str)
    result = Signal(object)

    VERBS = {"copy": "Kopyalanıyor", "move": "Taşınıyor", "delete": "Siliniyor",
             "movepairs": "Geri alınıyor", "compress": "Sıkıştırılıyor", "extract": "Açılıyor"}

    def __init__(self, kind, sources, dest=None, pairs=None, decisions=None):
        super().__init__()
        self.kind, self.sources, self.dest, self.pairs = kind, sources, dest, pairs or []
        self.decisions = decisions or {}
        self.cancelled = False
        self._done = 0
        self._total = 1
        self._last = 0.0
        self._label = ""

    def run(self):
        out = {"kind": self.kind, "pairs": [], "errors": [], "cancelled": False,
               "dest": self.dest, "sources": self.sources, "replaced": 0, "skipped": 0}
        try:
            getattr(self, "_do_" + self.kind)(out)
        except Cancelled:
            out["cancelled"] = True
        except Exception as ex:  # beklenmeyen hata da kullanıcıya iletilsin
            out["errors"].append(str(ex))
        self.result.emit(out)

    def _tick(self, force=False):
        if self.cancelled:
            raise Cancelled()
        now = time.monotonic()
        if force or now - self._last > 0.06:
            self._last = now
            self.progress.emit(min(1.0, self._done / max(1, self._total)), self._label)

    @staticmethod
    def _measure(paths):
        total = 0
        for p in paths:
            if os.path.isdir(p) and not os.path.islink(p):
                for root, _dirs, files in os.walk(p):
                    for f in files:
                        try:
                            total += os.lstat(os.path.join(root, f)).st_size
                        except OSError:
                            pass
                    total += 1
            else:
                try:
                    total += os.lstat(p).st_size
                except OSError:
                    pass
        return max(1, total)

    def _copy_file(self, s, d):
        if os.path.islink(s):
            os.symlink(os.readlink(s), d)
            return
        mode = os.lstat(s).st_mode
        if stat.S_ISFIFO(mode):
            # boru açılırsa yazan biri gelene dek beklenir; içeriği değil kendisi yeniden oluşturulur
            os.mkfifo(d, stat.S_IMODE(mode))
            return
        if not stat.S_ISREG(mode):
            raise OSError(f"“{os.path.basename(s)}” özel bir dosya (aygıt ya da soket), kopyalanmadı")
        try:
            with open_regular(s) as fi, open(d, "wb") as fo:
                fdi, fdo = fi.fileno(), fo.fileno()
                use_range = True
                while True:
                    self._tick()
                    n = 0
                    if use_range:
                        try:
                            n = os.copy_file_range(fdi, fdo, 8 << 20)
                        except OSError:
                            use_range = False
                    if not use_range:
                        buf = fi.read(1 << 20)
                        n = len(buf)
                        if n:
                            fo.write(buf)
                    if n == 0:
                        break
                    self._done += n
            shutil.copystat(s, d, follow_symlinks=False)
        except BaseException:
            try:
                os.remove(d)
            except OSError:
                pass
            raise

    @staticmethod
    def _trash(path):
        if not QFile(path).moveToTrash():
            raise OSError(f"“{os.path.basename(path)}” değiştirilemedi: çöpe taşınamadı")

    def _target(self, s, out):
        """Hedef yolu ve birleştirme gerekip gerekmediğini döndürür; atlanacaksa (None, False)."""
        name = os.path.basename(s.rstrip("/"))
        d = os.path.join(self.dest, name)
        if not os.path.lexists(d):
            return d, False
        if os.path.abspath(d) == os.path.abspath(s):
            return unique_path(self.dest, name), False
        act = self.decisions.get(name, "keep")
        if act == "skip":
            out["skipped"] += 1
            return None, False
        if act == "replace":
            out["replaced"] += 1
            if _is_dir(s) and _is_dir(d):
                return d, True
            self._trash(d)
            return d, False
        return unique_path(self.dest, name), False

    def _copy_any(self, s, d, merge=False):
        """merge: d zaten var olan bir klasör; içerik birleştirilir, çakışan dosyalar çöpe gider."""
        self._label = os.path.basename(s)
        if _is_dir(s):
            if not (merge and _is_dir(d)):
                os.makedirs(d)
            self._done += 1
            with os.scandir(s) as it:
                children = list(it)
            for de in children:
                cd = os.path.join(d, de.name)
                child_merge = False
                if merge and os.path.lexists(cd):
                    if _is_dir(de.path) and _is_dir(cd):
                        child_merge = True
                    else:
                        self._trash(cd)
                self._copy_any(de.path, cd, child_merge)
            shutil.copystat(s, d)
        else:
            self._copy_file(s, d)

    def _merge_move(self, s, d):
        with os.scandir(s) as it:
            children = list(it)
        same = _same_device(s, d)
        for de in children:
            cd = os.path.join(d, de.name)
            if os.path.lexists(cd):
                if _is_dir(de.path) and _is_dir(cd):
                    self._merge_move(de.path, cd)
                    continue
                self._trash(cd)
            if same:
                os.rename(de.path, cd)
                self._done += 1
            else:
                self._copy_any(de.path, cd)
                if _is_dir(de.path):
                    shutil.rmtree(de.path)
                else:
                    os.remove(de.path)
            self._tick()
        os.rmdir(s)

    def _do_copy(self, out):
        self._total = self._measure(self.sources)
        for s in self.sources:
            if os.path.isdir(s) and _inside(self.dest, s):
                out["errors"].append(f"“{os.path.basename(s)}” kendi içine kopyalanamaz.")
                continue
            try:
                d, merge = self._target(s, out)
                if d is None:
                    continue
                self._copy_any(s, d, merge)
                out["pairs"].append((s, d))
            except Cancelled:
                raise
            except OSError as ex:
                out["errors"].append(f"{os.path.basename(s)}: {ex.strerror or ex}")
        self._tick(True)

    def _move_one(self, s, d, out, merge=False):
        try:
            if merge:
                self._merge_move(s, d)
            elif _same_device(s, os.path.dirname(d)):
                os.rename(s, d)
                self._done += 1
            else:
                self._copy_any(s, d)
                if os.path.isdir(s) and not os.path.islink(s):
                    shutil.rmtree(s)
                else:
                    os.remove(s)
            out["pairs"].append((s, d))
        except Cancelled:
            raise
        except OSError as ex:
            out["errors"].append(f"{os.path.basename(s)}: {ex.strerror or ex}")

    def _do_move(self, out):
        cross = [s for s in self.sources if not _same_device(s, self.dest)]
        self._total = self._measure(cross) + len(self.sources)
        for s in self.sources:
            if os.path.dirname(s.rstrip("/")) == self.dest.rstrip("/"):
                continue
            if os.path.isdir(s) and _inside(self.dest, s):
                out["errors"].append(f"“{os.path.basename(s)}” kendi içine taşınamaz.")
                continue
            self._label = os.path.basename(s)
            try:
                d, merge = self._target(s, out)
            except OSError as ex:
                out["errors"].append(str(ex))
                continue
            if d is not None:
                self._move_one(s, d, out, merge)
            self._tick()
        self._tick(True)

    def _do_movepairs(self, out):
        self._total = len(self.pairs)
        for cur, orig in self.pairs:
            target = orig if not os.path.lexists(orig) else unique_path(
                os.path.dirname(orig), os.path.basename(orig))
            self._move_one(cur, target, out)
            self._tick()

    def _do_delete(self, out):
        self._total = max(1, len(self.sources))
        for s in self.sources:
            self._label = os.path.basename(s)
            try:
                if os.path.isdir(s) and not os.path.islink(s):
                    shutil.rmtree(s)
                else:
                    os.remove(s)
                out["pairs"].append((s, None))
            except OSError as ex:
                out["errors"].append(f"{os.path.basename(s)}: {ex.strerror or ex}")
            self._done += 1
            self._tick()


    # ---- arşivler ----
    def _do_compress(self, out):
        fmt, target = self.decisions["format"], self.decisions["target"]
        self._total = self._measure(self.sources)
        base = os.path.dirname(self.sources[0])
        files = []
        for s in self.sources:
            if _is_dir(s):
                for root, dirs, fs in os.walk(s):
                    dirs.sort()
                    files.append(root)
                    files += [os.path.join(root, f) for f in sorted(fs)]
            else:
                files.append(s)
        tmp = target + ".part"
        try:
            if fmt == "zip":
                with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
                    for f in files:
                        self._label = os.path.basename(f)
                        arc = os.path.relpath(f, base)
                        if not os.path.islink(f) and not _is_dir(f) and not is_regular(f):
                            continue      # FIFO, aygıt, soket: ZIP'e konamaz, açmaya çalışmak bekletir
                        if os.path.islink(f):
                            # bağlantının hedefini değil kendisini sakla: "notlar.txt → ~/.ssh/id_ed25519"
                            # gibi bir bağlantı paylaşılan arşive gizli dosyanın içeriğini sızdırmasın
                            zi = zipfile.ZipInfo(arc, time.localtime(os.lstat(f).st_mtime)[:6])
                            zi.create_system = 3
                            zi.external_attr = (stat.S_IFLNK | 0o777) << 16
                            z.writestr(zi, os.readlink(f))
                            continue
                        z.write(f, arc)
                        self._done += 1 if _is_dir(f) else os.lstat(f).st_size
                        self._tick()
            else:
                mode = {"tar.gz": "w:gz", "tar.xz": "w:xz", "tar.zst": "w:zst"}[fmt]
                with tarfile.open(tmp, mode) as t:
                    for f in files:
                        self._label = os.path.basename(f)
                        t.add(f, os.path.relpath(f, base), recursive=False)
                        self._done += 1 if _is_dir(f) else os.lstat(f).st_size
                        self._tick()
            os.replace(tmp, target)
            out["pairs"].append((self.sources[0], target))
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise

    @staticmethod
    def _zip_name(info):
        # UTF-8 bayrağı olmayan eski arşivlerde (Windows) adlar çoğunlukla cp857/cp437'dir
        if info.flag_bits & 0x800:
            return info.filename
        try:
            return info.filename.encode("cp437").decode("cp857")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return info.filename

    def _check_space(self, dest):
        """Sıkıştırma bombası diski doldurmasın: açılmış boyut boş alanı aşıyorsa hiç başlama."""
        free = shutil.disk_usage(dest).free
        if self._total > free * 0.95:
            raise OSError(f"Arşiv açıldığında {fmt_size(self._total)} yer kaplıyor, diskte {fmt_size(free)} boş")

    def _do_extract(self, out):
        archive = self.sources[0]
        dest = self.dest
        tmp = tempfile.mkdtemp(prefix=".tether-acilan-", dir=dest)
        try:
            low = archive.lower()
            if zipfile.is_zipfile(archive):
                with zipfile.ZipFile(archive) as z:
                    infos = z.infolist()
                    self._total = max(1, sum(i.file_size for i in infos))
                    self._check_space(dest)
                    for i in infos:
                        name = self._zip_name(i)
                        self._label = os.path.basename(name.rstrip("/"))
                        target = os.path.realpath(os.path.join(tmp, name))
                        if not target.startswith(os.path.realpath(tmp) + os.sep):
                            continue
                        if i.is_dir():
                            os.makedirs(target, exist_ok=True)
                            continue
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        with z.open(i) as src, open(target, "wb") as dst:
                            while True:
                                self._tick()
                                buf = src.read(1 << 20)
                                if not buf:
                                    break
                                dst.write(buf)
                                self._done += len(buf)
            elif tarfile.is_tarfile(archive):
                with tarfile.open(archive) as t:
                    members = t.getmembers()
                    self._total = max(1, sum(m.size for m in members))
                    self._check_space(dest)
                    for m in members:
                        self._label = os.path.basename(m.name)
                        self._tick()
                        t.extract(m, tmp, filter="data")
                        self._done += m.size
            else:
                # rar, 7z, iso ve diğerleri: libarchive (bsdtar) güvenli varsayılanlarla açar
                self._label = os.path.basename(archive)
                self._tick(True)
                tool = shutil.which("bsdtar")
                if not tool:
                    raise OSError("Bu arşiv türünü açmak için bsdtar gerekli")
                self._total = max(1, _bsdtar_total(tool, archive))
                self._check_space(dest)
                r = subprocess.run([tool, "-xf", archive, "-C", tmp], capture_output=True, text=True)
                if r.returncode != 0:
                    raise OSError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "Arşiv açılamadı")
            entries = os.listdir(tmp)
            if len(entries) == 1:
                final = unique_path(dest, entries[0])
                os.rename(os.path.join(tmp, entries[0]), final)
                os.rmdir(tmp)
            else:
                stem = os.path.basename(archive)
                stem = re.sub(r"\.(tar\.(gz|bz2|xz|zst)|t[gx]z|zip|rar|7z|tar|iso)$", "", stem, flags=re.I) or stem
                final = unique_path(dest, stem)
                os.rename(tmp, final)
            out["pairs"].append((archive, final))
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise


_BSDTAR_SIZE = re.compile(r"^\S+\s+\d+\s+\d+\s+\d+\s+(\d+)\s")


def _bsdtar_total(tool, archive):
    """Arşivin açılmış boyutu, bsdtar'ın listesinden. --numeric-owner: sahip adında boşluk olsa da sütunlar kaymaz."""
    r = subprocess.run([tool, "-tvf", archive, "--numeric-owner"], capture_output=True, text=True,
                       errors="replace", env=dict(os.environ, LC_ALL="C.UTF-8"), timeout=120)
    if r.returncode != 0:
        raise OSError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "Arşiv okunamadı")
    total = 0
    for line in r.stdout.splitlines():
        m = _BSDTAR_SIZE.match(line)
        if m:
            total += int(m.group(1))
    return total


ARCHIVE_RE = re.compile(r"\.(zip|tar|tar\.(gz|bz2|xz|zst)|tgz|txz|tbz2?|rar|7z|iso|cpio|xar|cab|jar)$", re.I)


class _RemoteJob(QThread):
    """kio-fuse ile uzak adresi yerel bir yola bağlar (parola sorusu KIO'nun kendi penceresiyle gelir)."""
    done = Signal(str, str, str)   # url, yerel yol, hata

    def __init__(self, url):
        super().__init__()
        self.url = url

    def run(self):
        from PySide6.QtDBus import QDBusConnection, QDBusInterface
        iface = QDBusInterface("org.kde.KIOFuse", "/org/kde/KIOFuse", "org.kde.KIOFuse.VFS",
                               QDBusConnection.sessionBus())
        iface.setTimeout(180000)
        if not iface.isValid():
            self.done.emit(self.url, "", "KIO-FUSE hizmetine ulaşılamadı (kio-fuse paketi kurulu mu?)")
            return
        reply = iface.call("mountUrl", self.url)
        err = reply.errorMessage()
        args = reply.arguments()
        local = args[0] if args and not err else ""
        self.done.emit(self.url, local, err or ("" if local else "Bağlanılamadı"))


class _SizeJob(QThread):
    done = Signal(str, float, int, int)

    def __init__(self, token, paths):
        super().__init__()
        self.token, self.paths = token, paths
        self.cancelled = False

    def run(self):
        size = files = dirs = 0
        for p in self.paths:
            if os.path.isdir(p) and not os.path.islink(p):
                for root, ds, fs in os.walk(p):
                    if self.cancelled:
                        return
                    dirs += len(ds)
                    for f in fs:
                        try:
                            size += os.lstat(os.path.join(root, f)).st_size
                            files += 1
                        except OSError:
                            pass
            else:
                try:
                    size += os.lstat(p).st_size
                    files += 1
                except OSError:
                    pass
        self.done.emit(self.token, float(size), files, dirs)


def _plural_items(n):
    return f"{n} öğe"


class FileOps(QObject):
    busyChanged = Signal()
    progressChanged = Signal()
    undoChanged = Signal()
    clipboardChanged = Signal()
    notify = Signal(str, bool)        # mesaj, geri alınabilir mi
    conflictsFound = Signal(int, str, "QVariantList")
    failed = Signal(str)
    sizeReady = Signal(str, float, int, int)
    revealed = Signal(str, str)       # klasör, seçilecek ad
    remoteReady = Signal(str, str)    # url, yerel yol
    itemsChanged = Signal("QVariantList")   # içerik dışı değişiklik (klasör rengi gibi)
    remoteBusyChanged = Signal()
    changed = Signal(str)             # klasör içeriği değişti
    untrustedLauncher = Signal(str, str, str)   # yol, kısayolun adı, çalıştıracağı komut
    pasteConfirm = Signal(str, "QVariantList", bool)   # hedef, panodaki yollar, taşıma mı
    untrustedProgram = Signal(str, str)       # yol, türü: çift tıklama onu doğrudan çalıştırabilir
    unsafeTerminal = Signal(str)              # klasör: terminal istemi depodaki komutu çalıştırabilir

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = []
        self._job = None
        self._progress = 0.0
        self._label = ""
        self._undo = []
        self._size_jobs = {}
        self._alive = set()
        self._pending = {}
        self._pending_id = 0
        self._mdb = QMimeDatabase()
        QGuiApplication.clipboard().dataChanged.connect(self.clipboardChanged)

    # ---- durum ----
    busy = Property(bool, lambda s: s._job is not None, notify=busyChanged)
    progress = Property(float, lambda s: s._progress, notify=progressChanged)
    progressLabel = Property(str, lambda s: s._label, notify=progressChanged)

    def _job_title(self):
        if not self._job:
            return ""
        n = len(self._job.sources or self._job.pairs)
        return f"{_Job.VERBS.get(self._job.kind, '')}: {_plural_items(n)}"

    jobTitle = Property(str, _job_title, notify=busyChanged)
    canUndo = Property(bool, lambda s: bool(s._undo), notify=undoChanged)
    undoText = Property(str, lambda s: s._undo[-1]["text"] if s._undo else "", notify=undoChanged)

    # ---- iş kuyruğu ----
    def _enqueue(self, job):
        self._queue.append(job)
        if not self._job:
            self._next()

    def _next(self):
        if not self._queue:
            self._job = None
            self.busyChanged.emit()
            return
        self._job = self._queue.pop(0)
        self._progress, self._label = 0.0, ""
        self._job.progress.connect(self._on_progress)
        self._job.result.connect(self._on_result)
        job = self._job
        self._alive.add(job)
        job.finished.connect(lambda: self._alive.discard(job))
        self.busyChanged.emit()
        self.progressChanged.emit()
        self._job.start()

    def _on_progress(self, frac, label):
        self._progress, self._label = frac, label
        self.progressChanged.emit()

    def _on_result(self, out):
        kind, pairs, errors = out["kind"], out["pairs"], out["errors"]
        n = len(pairs)
        if out["replaced"] and n and kind in ("copy", "move"):
            verb = "kopyalandı" if kind == "copy" else "taşındı"
            self.notify.emit(f"{_plural_items(n)} {verb}, eşleşen eski öğeler çöpe taşındı", False)
        elif kind == "copy" and n:
            self._push_undo({"type": "copy", "paths": [d for _s, d in pairs],
                             "text": f"{_plural_items(n)} kopyalamayı"})
            self.notify.emit(f"{_plural_items(n)} kopyalandı", True)
        elif kind == "move" and n:
            self._push_undo({"type": "move", "pairs": [(d, s) for s, d in pairs],
                             "text": f"{_plural_items(n)} taşımayı"})
            self.notify.emit(f"{_plural_items(n)} taşındı", True)
        elif kind == "delete" and n:
            self.notify.emit(f"{_plural_items(n)} kalıcı olarak silindi", False)
        elif kind == "compress" and n:
            made = pairs[0][1]
            self._push_undo({"type": "create", "paths": [made], "text": "sıkıştırmayı"})
            self.revealed.emit(os.path.dirname(made), os.path.basename(made))
            self.notify.emit(f"“{os.path.basename(made)}” oluşturuldu", True)
        elif kind == "extract" and n:
            made = pairs[0][1]
            self._push_undo({"type": "create", "paths": [made], "text": "arşivi açmayı"})
            self.revealed.emit(os.path.dirname(made), os.path.basename(made))
            self.notify.emit(f"“{os.path.basename(made)}” olarak açıldı", True)
        elif kind == "movepairs" and n:
            self.notify.emit("Geri alındı", False)
        if out["skipped"] and not n and not errors:
            self.notify.emit(f"{_plural_items(out['skipped'])} atlandı, hiçbir şey değişmedi", False)
        if out["cancelled"]:
            self.notify.emit("İşlem durduruldu", False)
        if errors:
            more = f" (+{len(errors) - 1} hata daha)" if len(errors) > 1 else ""
            self.failed.emit(errors[0] + more)
        self._next()

    @Slot()
    def cancel(self):
        if self._job:
            self._job.cancelled = True
        self._queue.clear()

    def push_created(self, paths, text):
        """Başka bir işin (dönüştürme gibi) oluşturduğu dosyalar için geri alma kaydı. Geri alırken yalnızca
        gerçekten oluşturulan şey çöpe gitsin, sonradan yerine konmuş başka bir şey değil."""
        ids = {}
        for p in paths:
            try:
                st = os.lstat(p)
                ids[p] = (st.st_dev, st.st_ino)
            except OSError:
                pass
        self._push_undo({"type": "create", "paths": list(paths), "ids": ids, "text": text})

    def push_callback_undo(self, fn, text):
        """Dosya dışı işlemler (duvar kâğıdı gibi) için geri alma kaydı."""
        self._push_undo({"type": "callback", "fn": fn, "text": text})

    def _push_undo(self, rec):
        self._undo.append(rec)
        del self._undo[:-30]
        self.undoChanged.emit()

    # ---- temel işlemler ----
    def _start(self, kind, paths, dest):
        """Hedefte aynı adlı öğe varsa önce kullanıcıya sorulur (conflictsFound → resolveConflicts)."""
        conflicts = []
        for p in paths:
            d = os.path.join(dest, os.path.basename(p.rstrip("/")))
            if os.path.lexists(d) and os.path.abspath(d) != os.path.abspath(p):
                conflicts.append({"name": os.path.basename(d), "src": self.info(p), "dst": self.info(d)})
        if not conflicts:
            self._enqueue(_Job(kind, paths, dest))
            return
        self._pending_id += 1
        self._pending[self._pending_id] = (kind, paths, dest)
        self.conflictsFound.emit(self._pending_id, kind, conflicts)

    @Slot(int, "QVariantMap")
    def resolveConflicts(self, job_id, decisions):
        job = self._pending.pop(job_id, None)
        if job:
            kind, paths, dest = job
            self._enqueue(_Job(kind, paths, dest, decisions=dict(decisions)))

    @Slot(int)
    def cancelConflicts(self, job_id):
        if self._pending.pop(job_id, None):
            self.notify.emit("İşlem iptal edildi", False)

    @Slot("QVariantList", str)
    def copy(self, paths, dest):
        if paths:
            self._start("copy", list(paths), dest)

    @Slot("QVariantList", str)
    def move(self, paths, dest):
        paths = [p for p in paths if os.path.dirname(p.rstrip("/")) != dest.rstrip("/")]
        if paths:
            self._start("move", list(paths), dest)

    @Slot("QVariantList")
    def deletePermanently(self, paths):
        if paths:
            self._enqueue(_Job("delete", list(paths)))

    @Slot("QVariantList")
    def trash(self, paths):
        done, errors = [], []
        for p in paths:
            f = QFile(p)
            if f.moveToTrash():
                done.append((p, f.fileName()))
            else:
                errors.append(os.path.basename(p))
        if done:
            self._push_undo({"type": "trash", "pairs": done,
                             "text": f"{_plural_items(len(done))} çöpe taşımayı"})
            self.notify.emit(f"{_plural_items(len(done))} çöpe taşındı", True)
        if errors:
            self.failed.emit(f"“{errors[0]}” çöpe taşınamadı. Kalıcı silmek için Shift+Delete kullanın.")

    def _restore_trashed(self, trashed, orig):
        target = orig if not os.path.lexists(orig) else unique_path(
            os.path.dirname(orig), os.path.basename(orig))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if _same_device(trashed, os.path.dirname(target)):
            os.rename(trashed, target)
        else:
            shutil.move(trashed, target)
        info = os.path.join(os.path.dirname(os.path.dirname(trashed)), "info",
                            os.path.basename(trashed) + ".trashinfo")
        try:
            os.remove(info)
        except OSError:
            pass
        return target

    @Slot(str, result=bool)
    def isTrash(self, path):
        return os.path.abspath(path) == TRASH_FILES

    @Slot("QVariantList")
    def restoreFromTrash(self, paths):
        n = 0
        for p in paths:
            info = os.path.join(os.path.dirname(os.path.dirname(p)), "info",
                                os.path.basename(p) + ".trashinfo")
            try:
                with open(info, encoding="utf-8") as fh:
                    orig = next((QUrl.fromPercentEncoding(l[5:].strip().encode())
                                 for l in fh if l.startswith("Path=")), None)
                if orig:
                    self._restore_trashed(p, orig)
                    n += 1
            except OSError as ex:
                self.failed.emit(f"{os.path.basename(p)}: {ex.strerror or ex}")
        if n:
            self.notify.emit(f"{_plural_items(n)} geri yüklendi", False)

    # ---- toplu yeniden adlandırma ----
    @staticmethod
    def _batch_names(paths, o):
        """o: mode ("replace"|"template"), find, replace, regex, case, template, start, pad, keepExt"""
        out = []
        n = int(o.get("start", 1) or 1)
        pad = int(o.get("pad", 0) or 0)
        keep_ext = o.get("keepExt", True)
        rx = None
        if o.get("mode") == "replace" and o.get("find"):
            flags = 0 if o.get("case") else re.IGNORECASE
            try:
                rx = re.compile(o["find"] if o.get("regex") else re.escape(o["find"]), flags)
            except re.error as ex:
                return [{"old": os.path.basename(p), "new": os.path.basename(p), "error": f"Geçersiz desen: {ex}"} for p in paths]
        for i, p in enumerate(paths):
            old = os.path.basename(p.rstrip("/"))
            is_dir = os.path.isdir(p)
            stem, ext = (old, "") if is_dir or not keep_ext else os.path.splitext(old)
            if o.get("mode") == "template":
                try:
                    mtime = time.strftime("%Y-%m-%d", time.localtime(os.lstat(p).st_mtime))
                except OSError:
                    mtime = ""
                num = str(n + i).zfill(pad) if pad else str(n + i)
                new_stem = (o.get("template") or "{ad}").replace("{ad}", stem).replace("{n}", num).replace("{tarih}", mtime)
            elif rx is not None:
                new_stem = rx.sub(o.get("replace", ""), stem)
            else:
                new_stem = stem
            case = o.get("caseMode", "")
            if case == "lower":
                new_stem = new_stem.lower()
            elif case == "upper":
                new_stem = new_stem.upper()
            elif case == "title":
                new_stem = new_stem.title()
            out.append({"old": old, "new": (new_stem + ext).strip(), "error": ""})
        seen = {}
        for p, r in zip(paths, out):
            parent = os.path.dirname(p.rstrip("/"))
            key = (parent, r["new"])
            if not r["new"] or "/" in r["new"]:
                r["error"] = "Geçersiz ad"
            elif key in seen:
                r["error"] = "Aynı ad iki kez çıkıyor"
                seen[key]["error"] = r["error"]
            else:
                seen[key] = r
                others = {os.path.basename(x.rstrip("/")) for x in paths if os.path.dirname(x.rstrip("/")) == parent}
                if r["new"] != r["old"] and os.path.lexists(os.path.join(parent, r["new"])) and r["new"] not in others:
                    r["error"] = "Bu adda bir öğe zaten var"
        return out

    @Slot("QVariantList", "QVariantMap", result="QVariantList")
    def batchPreview(self, paths, opts):
        return self._batch_names(list(paths), dict(opts))

    @Slot("QVariantList", "QVariantMap", result=str)
    def batchRename(self, paths, opts):
        paths = list(paths)
        plan = self._batch_names(paths, dict(opts))
        if any(r["error"] for r in plan):
            return "Önce işaretli sorunları düzeltin."
        moves = [(p, os.path.join(os.path.dirname(p.rstrip("/")), r["new"]))
                 for p, r in zip(paths, plan) if r["new"] != r["old"]]
        if not moves:
            return ""
        # iki aşamalı: önce geçici adlara, sonra hedeflere; böylece adlar yer değiştirebilir
        temps = []
        try:
            for i, (src, dst) in enumerate(moves):
                tmp = os.path.join(os.path.dirname(src), f".tether-ad-{os.getpid()}-{i}")
                os.rename(src, tmp)
                temps.append((tmp, src, dst))
            for tmp, _src, dst in temps:
                os.rename(tmp, dst)
        except OSError as ex:
            for tmp, src, _dst in temps:
                if os.path.lexists(tmp):
                    os.rename(tmp, src)
            return ex.strerror or str(ex)
        self._push_undo({"type": "batch", "pairs": [(dst, src) for src, dst in moves],
                         "text": f"{_plural_items(len(moves))} yeniden adlandırmayı"})
        self.notify.emit(f"{_plural_items(len(moves))} yeniden adlandırıldı", True)
        return ""

    # ---- ağ konumları ----
    @Slot(str, result=bool)
    def isRemoteUrl(self, text):
        return bool(re.match(r"^[a-z][a-z0-9+.-]*://", text.strip(), re.I)) and not text.strip().lower().startswith("file://")

    @Slot(str)
    def openRemote(self, url):
        url = url.strip()
        job = _RemoteJob(url)
        self._alive.add(job)
        self._remote_busy = getattr(self, "_remote_busy", 0) + 1
        self.remoteBusyChanged.emit()

        def finished(u, local, err):
            self._remote_busy -= 1
            self.remoteBusyChanged.emit()
            if local and os.path.isdir(local):
                self.remoteReady.emit(u, local)
            else:
                self.failed.emit(f"{u} açılamadı: {err or 'klasör bulunamadı'}")
        job.done.connect(finished)
        job.finished.connect(lambda: self._alive.discard(job))
        job.start()

    remoteBusy = Property(bool, lambda s: getattr(s, "_remote_busy", 0) > 0, notify=remoteBusyChanged)

    @Slot(str, result=str)
    def remoteLabel(self, path):
        rr = remote_root(path)
        return rr[1] if rr else ""

    @Slot(str, result=bool)
    def isWallpaperImage(self, path):
        if not os.path.isfile(path):
            return False
        mt = self._mdb.mimeTypeForFile(path, QMimeDatabase.MatchMode.MatchExtension)
        return mt.name() in ("image/jpeg", "image/png", "image/webp", "image/bmp", "image/gif", "image/tiff",
                             "image/avif", "image/heif", "image/jxl", "image/svg+xml")

    # ---- klasör rengi ----
    @Slot(result="QVariantList")
    def folderColors(self):
        from .foldericons import COLOR_LABELS, COLORS
        return [{"name": k, "label": COLOR_LABELS[k], "hex": v} for k, v in COLORS.items()]

    @Slot("QVariantList", str)
    def setFolderColor(self, paths, color):
        from .foldericons import set_folder_color
        done = []
        for p in paths:
            if not os.path.isdir(p):
                continue
            try:
                set_folder_color(p, color)
                done.append(p)
            except OSError as ex:
                self.failed.emit(f"{os.path.basename(p)}: renk kaydedilemedi ({ex.strerror or ex})")
        if done:
            self.itemsChanged.emit(done)

    @Slot(str, result=str)
    def folderColorOf(self, path):
        from .foldericons import folder_color
        return folder_color(path)

    @Slot(str, result=bool)
    def isArchive(self, path):
        return bool(ARCHIVE_RE.search(path)) and os.path.isfile(path)

    @Slot("QVariantList", str)
    def compress(self, paths, fmt):
        if not paths:
            return
        parent = os.path.dirname(paths[0])
        stem = os.path.basename(paths[0].rstrip("/")) if len(paths) == 1 else (os.path.basename(parent) or "Arşiv")
        if len(paths) == 1 and not _is_dir(paths[0]):
            stem = os.path.splitext(stem)[0] or stem
        target = unique_path(parent, f"{stem}.{fmt}")
        self._enqueue(_Job("compress", list(paths), parent, decisions={"format": fmt, "target": target}))

    @Slot("QVariantList")
    def extractHere(self, paths):
        for p in paths:
            if self.isArchive(p):
                self._enqueue(_Job("extract", [p], os.path.dirname(p)))

    @Slot()
    def emptyTrash(self):
        base = os.path.dirname(TRASH_FILES)
        targets = []
        for sub in ("files", "info", "expunged"):
            d = os.path.join(base, sub)
            if os.path.isdir(d):
                targets += [os.path.join(d, n) for n in os.listdir(d)]
        dirsizes = os.path.join(base, "directorysizes")
        if os.path.exists(dirsizes):
            targets.append(dirsizes)
        if targets:
            self._enqueue(_Job("delete", targets))

    @Slot(result=int)
    def trashCount(self):
        try:
            return len(os.listdir(TRASH_FILES))
        except OSError:
            return 0

    @Slot(str, str, result=str)
    def rename(self, path, new_name):
        new_name = new_name.strip()
        if not new_name or new_name == os.path.basename(path):
            return ""
        if "/" in new_name or new_name in (".", ".."):
            return "Ad “/” içeremez."
        dest = os.path.join(os.path.dirname(path), new_name)
        if os.path.lexists(dest) and os.path.normcase(dest) != os.path.normcase(path):
            return f"“{new_name}” adında bir öğe zaten var."
        try:
            os.rename(path, dest)
        except OSError as ex:
            return ex.strerror or str(ex)
        self._push_undo({"type": "rename", "from": dest, "to": path, "text": "yeniden adlandırmayı"})
        return ""

    @Slot(str, str, result=str)
    def newFolder(self, parent, name):
        path = unique_path(parent, name.strip() or "Yeni klasör")
        try:
            os.mkdir(path)
        except OSError as ex:
            self.failed.emit(ex.strerror or str(ex))
            return ""
        self._push_undo({"type": "create", "paths": [path], "text": "klasör oluşturmayı"})
        return os.path.basename(path)

    @Slot(str, str, result=str)
    def newFile(self, parent, name):
        path = unique_path(parent, name.strip() or "Yeni metin dosyası.txt")
        try:
            with open(path, "x"):
                pass
        except OSError as ex:
            self.failed.emit(ex.strerror or str(ex))
            return ""
        self._push_undo({"type": "create", "paths": [path], "text": "dosya oluşturmayı"})
        return os.path.basename(path)

    @Slot()
    def undo(self):
        if not self._undo:
            return
        rec = self._undo.pop()
        self.undoChanged.emit()
        t = rec["type"]
        try:
            if t == "callback":
                rec["fn"]()
                self.notify.emit("Geri alındı", False)
            elif t == "rename":
                os.rename(rec["from"], rec["to"])
                self.notify.emit("Ad geri alındı", False)
            elif t == "batch":
                temps = []
                for i, (cur, orig) in enumerate(rec["pairs"]):
                    tmp = os.path.join(os.path.dirname(cur), f".tether-ad-geri-{i}")
                    os.rename(cur, tmp)
                    temps.append((tmp, orig))
                for tmp, orig in temps:
                    os.rename(tmp, orig)
                self.notify.emit("Adlar geri alındı", False)
            elif t in ("copy", "create"):
                ids = rec.get("ids")
                for p in rec["paths"]:
                    if not os.path.lexists(p):
                        continue
                    if ids is not None:
                        st = os.lstat(p)
                        if ids.get(p) != (st.st_dev, st.st_ino):
                            continue
                    QFile(p).moveToTrash()
                self.notify.emit("Geri alındı, oluşturulanlar çöpe taşındı", False)
            elif t == "move":
                self._enqueue(_Job("movepairs", [], pairs=rec["pairs"]))
            elif t == "trash":
                for orig, trashed in rec["pairs"]:
                    self._restore_trashed(trashed, orig)
                self.notify.emit(f"{_plural_items(len(rec['pairs']))} geri yüklendi", False)
        except (OSError, subprocess.SubprocessError) as ex:
            self.failed.emit(f"Geri alınamadı: {getattr(ex, 'strerror', None) or ex}")

    # ---- pano ----
    @Slot("QVariantList", bool)
    def setClipboard(self, paths, cut):
        if not paths:
            return
        md = QMimeData()
        urls = [QUrl.fromLocalFile(p) for p in paths]
        md.setUrls(urls)
        md.setText("\n".join(paths))
        if cut:
            md.setData("application/x-kde-cutselection", b"1")
        gnome = ("cut" if cut else "copy") + "\n" + "\n".join(u.toString(QUrl.FullyEncoded) for u in urls)
        md.setData("x-special/gnome-copied-files", gnome.encode())
        QGuiApplication.clipboard().setMimeData(md)
        self._own_clip = (sorted(paths), bool(cut))
        verb = "kesildi" if cut else "panoya kopyalandı"
        self.notify.emit(f"{_plural_items(len(paths))} {verb}", False)

    def _clip(self):
        md = QGuiApplication.clipboard().mimeData()
        if md is None:
            return [], False
        paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
        cut = bytes(md.data("application/x-kde-cutselection")).strip() == b"1"
        if not cut:
            g = bytes(md.data("x-special/gnome-copied-files"))
            cut = g.startswith(b"cut")
        return paths, cut

    def _can_paste(self):
        return bool(self._clip()[0])

    canPaste = Property(bool, _can_paste, notify=clipboardChanged)

    @Slot(str)
    def paste(self, dest):
        paths, cut = self._clip()
        if not paths:
            return
        # Pano başka bir uygulamadan (ör. bir web sayfasından) geldiyse ve dosyaları taşıyacak ya da
        # bulut/ağ klasörüne gönderecekse önce sorulur: "Ctrl+V'ye basın" tuzağı dosyaları yerinden etmesin
        foreign = getattr(self, "_own_clip", None) != (sorted(paths), bool(cut))
        # bir web sayfası panoya file:///home/siz/.ssh gibi yollar koyabilir: Ctrl+V bunları paylaşılan ya da
        # eşitlenen bir klasöre kopyalayıp sızdırmasın
        if foreign and (cut or self._is_remote_dest(dest) or any(is_sensitive(p) for p in paths)):
            self.pasteConfirm.emit(dest, paths, cut)
            return
        self._paste(dest, paths, cut)

    def _is_remote_dest(self, dest):
        from .util import CLOUD_ROOT
        return dest.startswith(CLOUD_ROOT + "/") or remote_root(dest) is not None

    @Slot(str)
    def pasteConfirmed(self, dest):
        paths, cut = self._clip()
        if paths:
            self._paste(dest, paths, cut)

    def _paste(self, dest, paths, cut):
        if cut:
            self.move(paths, dest)
            QGuiApplication.clipboard().clear()
        else:
            self.copy(paths, dest)

    @Slot(str)
    def copyText(self, text):
        QGuiApplication.clipboard().setText(text)
        self.notify.emit("Panoya kopyalandı", False)

    @Slot("QVariantList", str, int)
    def drop(self, urls, dest, proposed):
        paths = []
        for u in urls:
            q = QUrl(u) if isinstance(u, str) else u
            if q.isLocalFile():
                paths.append(q.toLocalFile())
        paths = [p for p in paths if os.path.abspath(p) != os.path.abspath(dest)]
        if not paths:
            return
        if os.path.abspath(dest) == TRASH_FILES:
            self.trash(paths)
            return
        from PySide6.QtCore import Qt
        mods = QGuiApplication.queryKeyboardModifiers()
        if mods & Qt.ControlModifier:
            self.copy(paths, dest)
        elif mods & Qt.ShiftModifier or all(_same_device(p, dest) for p in paths):
            self.move(paths, dest)
        else:
            self.copy(paths, dest)

    # ---- açma ----
    @Slot(str)
    def openFile(self, path):
        from .apps import desktop_entry, is_trusted_desktop, launch_desktop_file
        is_launcher = path.endswith(".desktop") or self._mdb.mimeTypeForFile(path).name() == "application/x-desktop"
        if is_launcher and desktop_entry(path):
            if is_trusted_desktop(path):
                launch_desktop_file(path)
            else:
                de = desktop_entry(path)
                self.untrustedLauncher.emit(path, de["name"], de["exec"])
            return
        kind = self._program_kind(path)
        if kind:
            self.untrustedProgram.emit(path, kind)
            return
        self._open_default(path)

    def _open_default(self, path):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            self.failed.emit(f"“{os.path.basename(path)}” için açacak uygulama bulunamadı.")

    # Varsayılan uygulaması dosyayı açmak yerine doğrudan çalıştıran türler (wine, AppImage başlatıcıları, java)
    PROGRAM_MIMES = ("application/x-executable", "application/x-pie-executable", "application/x-sharedlib",
                     "application/vnd.appimage", "application/x-iso9660-appimage", "application/x-ms-dos-executable",
                     "application/x-msdownload", "application/vnd.microsoft.portable-executable", "application/x-msi",
                     "application/x-ms-shortcut", "application/x-java-archive", "application/x-java-jnlp-file",
                     "application/x-flatpak-ref", "application/vnd.flatpak.ref", "application/x-bat")
    SCRIPT_MIMES = ("application/x-shellscript", "text/x-python", "text/x-python3", "application/x-perl",
                    "application/x-ruby", "text/x-tcl", "application/javascript")

    def _program_kind(self, path):
        if not is_regular(path):
            return ""
        mt = self._mdb.mimeTypeForFile(path)
        # betik yalnızca çalıştırılabilir işaretliyse çalışabilir (tar ve USB bellekten öyle gelir); kabuk
        # betiği türü x-executable'dan türediği için önce bakılır, yoksa her .sh uyarı verirdi
        if any(mt.inherits(m) for m in self.SCRIPT_MIMES):
            return (mt.comment() or mt.name()) + " (çalıştırılabilir)" if os.access(path, os.X_OK) else ""
        if any(mt.inherits(m) for m in self.PROGRAM_MIMES):
            return mt.comment() or mt.name()
        return ""

    @Slot(str)
    def openProgramAnyway(self, path):
        """Kullanıcı "bu dosya program" uyarısını gördü ve onayladı."""
        self._open_default(path)

    @Slot(str, str)
    def runUntrustedLauncher(self, path, command):
        """Kullanıcı uyarıyı gördükten sonra açıkça onayladı. Uyarıda gösterilen komut o arada değiştiyse
        çalıştırılmaz."""
        from .apps import desktop_entry, launch_desktop_file, remember_trusted
        de = desktop_entry(path)
        if not de or de["exec"] != command:
            self.failed.emit(f"“{os.path.basename(path)}” onaydan sonra değişti, çalıştırılmadı.")
            return
        if not launch_desktop_file(path, trusted=True):
            self.failed.emit(f"“{os.path.basename(path)}” başlatılamadı.")
            return
        remember_trusted(path)

    @Slot(str)
    def openTerminal(self, path):
        from .gitinfo import unsafe_repo
        if unsafe_repo(path):
            self.unsafeTerminal.emit(path)
            return
        self.openTerminalAnyway(path)

    @Slot(str)
    def openTerminalAnyway(self, path):
        for cmd, args in (("konsole", ["--workdir", path]), ("kitty", ["--directory", path]),
                          ("alacritty", ["--working-directory", path]), ("foot", ["-D", path]),
                          ("wezterm", ["start", "--cwd", path]),
                          ("gnome-terminal", [f"--working-directory={path}"]),
                          ("xterm", [])):
            if shutil.which(cmd):
                QProcess.startDetached(cmd, args, path)
                return
        self.failed.emit("Terminal uygulaması bulunamadı.")

    # ---- yol yardımcıları ----
    @Slot(result=str)
    def homePath(self):
        return HOME

    @Slot(result=str)
    def trashIcon(self):
        from .util import TRASH_ICON
        return TRASH_ICON + "|user-trash"

    @Slot(result=str)
    def trashPath(self):
        os.makedirs(TRASH_FILES, exist_ok=True)
        return TRASH_FILES

    @Slot(str, result=str)
    def displayName(self, path):
        return display_name(path)

    @Slot(str, result=str)
    def baseName(self, path):
        return os.path.basename(path.rstrip("/")) or "/"

    @Slot(str, result=str)
    def parentOf(self, path):
        return os.path.dirname(path.rstrip("/")) or "/"

    @Slot(str, result=str)
    def normalize(self, text):
        t = text.strip()
        if t.startswith("file://"):
            t = QUrl(t).toLocalFile()
        return os.path.abspath(os.path.expanduser(t)) if t else ""

    @Slot(str, result=bool)
    def isDir(self, path):
        return bool(path) and os.path.isdir(path)

    @Slot(str, result=bool)
    def exists(self, path):
        return bool(path) and os.path.lexists(path)

    @Slot(str, result="QVariantList")
    def crumbs(self, path):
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
            out.append({"name": "Ev", "path": HOME})
            rest = path[len(HOME):]
            cur = HOME
        else:
            out.append({"name": "Sistem", "path": "/"})
            rest = path
            cur = ""
        for part in [p for p in rest.split("/") if p]:
            cur = cur + "/" + part
            out.append({"name": part, "path": cur})
        return out

    @Slot(str, bool, result="QVariantList")
    def subdirs(self, path, hidden):
        try:
            names = [de.name for de in os.scandir(path)
                     if de.is_dir() and (hidden or not de.name.startswith("."))]
        except OSError:
            return []
        names.sort(key=natural_key)
        return [{"name": n, "path": os.path.join(path, n)} for n in names[:300]]

    @Slot(str, result=str)
    def complete(self, text):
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

    @Slot(str, result="QVariantMap")
    def info(self, path):
        try:
            st = os.lstat(path)
        except OSError:
            return {}
        is_dir = os.path.isdir(path)
        d = {
            "mtime": st.st_mtime,
            "path": path,
            "name": os.path.basename(path) or "/",
            "parent": os.path.dirname(path),
            "isDir": is_dir,
            "modified": fmt_time_long(st.st_mtime),
            "accessed": fmt_time_long(st.st_atime),
            "permissions": stat.filemode(st.st_mode),
            "link": os.readlink(path) if os.path.islink(path) else "",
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
            d["kind"] = "Klasör"
            d["icon"] = special_icon(path)
            d["thumbable"] = False
        else:
            d["size"] = fmt_size(st.st_size)
            d["bytes"] = f"{st.st_size:,}".replace(",", ".") + " bayt"
            mt = self._mdb.mimeTypeForFile(path)
            d["kind"] = mt.comment()
            d["mime"] = mt.name()
            d["icon"] = f"{mt.iconName()}|{mt.genericIconName()}|text-x-generic"
            if mt.name() == "application/x-desktop":
                from .apps import desktop_entry, is_trusted_desktop
                de = desktop_entry(path)
                if de and not is_trusted_desktop(path):
                    d["kind"] = "Güvenilmeyen uygulama kısayolu"
                    d["command"] = de["exec"]
                elif de:
                    d["kind"] = "Uygulama kısayolu: " + de["name"]
                    if de["icon"]:
                        d["icon"] = de["icon"] + "|application-x-executable|" + d["icon"]
            from .model import is_thumbable
            d["regular"] = is_regular(path)
            d["thumbable"] = is_thumbable(mt.name(), st.st_size) and d["regular"]
            d["mtime"] = st.st_mtime
            if mt.name().startswith("image/") and is_regular(path):
                from .sandbox import DECODER
                s = DECODER.size(path)
                if s:
                    d["dimensions"] = f"{s[0]} × {s[1]} piksel"
            d["isText"] = mt.inherits("text/plain") or mt.name() in (
                "application/json", "application/x-shellscript", "application/xml",
                "application/javascript", "application/x-yaml", "application/toml")
        return d

    @Slot(str, int, result=str)
    def readText(self, path, limit):
        try:
            with open_regular(path) as fh:
                raw = fh.read(limit)
        except OSError:
            return ""
        if b"\0" in raw:
            return ""
        return raw.decode("utf-8", errors="replace")

    @Slot(str, result="QVariantMap")
    def volume(self, path):
        v = QStorageInfo(path)
        if not v.isValid():
            return {}
        total, free = v.bytesTotal(), v.bytesAvailable()
        return {"name": v.displayName(), "total": fmt_size(total), "free": fmt_size(free),
                "used": (total - free) / total if total else 0}

    @Slot(str, "QVariantList")
    def computeSize(self, token, paths):
        for j in self._size_jobs.values():
            j.cancelled = True
        job = _SizeJob(token, list(paths))
        job.done.connect(self.sizeReady)
        self._alive.add(job)
        job.finished.connect(lambda: (self._alive.discard(job),
                                      self._size_jobs.pop(token, None) if self._size_jobs.get(token) is job else None))
        self._size_jobs[token] = job
        job.start()

    @Slot(float, result=str)
    def formatSize(self, n):
        return fmt_size(int(n))
