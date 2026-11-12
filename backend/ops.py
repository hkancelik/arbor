"""Dosya işlemleri: kopyala/taşı/sil (arka planda, ilerlemeli), çöp, pano, geri alma."""
import contextlib
import grp
import os
import pwd
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import threading
import time
import zipfile

from PySide6.QtCore import (QFile, QMimeData, QMimeDatabase, QObject, QProcess, QStorageInfo,
                            QThread, QUrl, Property, Signal, Slot)
from PySide6.QtGui import QDesktopServices, QGuiApplication

from .util import (HOME, LINK_ICON, is_regular, is_sensitive, open_regular, TRASH_FILES, display_name, fmt_size, fmt_time_long, natural_key,
                   remote_root, special_icon, unique_path)
from . import i18n
from .i18n import tr, tr_dyn, tr_noop, trn
from .jobstats import Rate, fmt_eta, fmt_speed
from . import undolog
from .undohist import UndoHistory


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
    progress = Signal(float, str, object)
    result = Signal(object)

    VERBS = {"copy": tr_noop("Kopyalanıyor"), "move": tr_noop("Taşınıyor"), "delete": tr_noop("Siliniyor"),
             "movepairs": tr_noop("Geri alınıyor"), "compress": tr_noop("Sıkıştırılıyor"), "extract": tr_noop("Açılıyor"),
             "duplicate": tr_noop("Çoğaltılıyor")}

    def __init__(self, kind, sources, dest=None, pairs=None, decisions=None):
        super().__init__()
        self.kind, self.sources, self.dest, self.pairs = kind, sources, dest, pairs or []
        self.decisions = decisions or {}
        self.cancelled = False
        self._done = 0
        self._total = 1
        self._files_total = 0
        self._files_done = 0
        self._bytes_total = 0
        self._bytes_done = 0
        self._current = ""
        self._last = 0.0
        self._label = ""

    def run(self):
        out = {"kind": self.kind, "pairs": [], "errors": [], "cancelled": False,
               "dest": self.dest, "sources": self.sources, "replaced": 0, "skipped": 0,
               "decisions_mount": bool(self.decisions.get("mount"))}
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
            self.progress.emit(min(1.0, self._done / max(1, self._total)), self._label, {
                "files": self._files_total, "filesDone": self._files_done,
                "bytes": self._bytes_total, "bytesDone": self._bytes_done,
                "current": self._current,
            })

    def _measure(self, paths):
        total = files = 0
        for p in paths:
            if os.path.isdir(p) and not os.path.islink(p):
                for root, _dirs, fs in os.walk(p):
                    for f in fs:
                        files += 1
                        try:
                            total += os.lstat(os.path.join(root, f)).st_size
                        except OSError:
                            pass
            else:
                files += 1
                try:
                    total += os.lstat(p).st_size
                except OSError:
                    pass
        self._files_total = files
        return total

    def _copy_file(self, s, d):
        self._current = s
        if os.path.islink(s):
            os.symlink(os.readlink(s), d)
            self._files_done += 1
            return
        mode = os.lstat(s).st_mode
        if stat.S_ISFIFO(mode):
            # boru açılırsa yazan biri gelene dek beklenir; içeriği değil kendisi yeniden oluşturulur
            os.mkfifo(d, stat.S_IMODE(mode))
            self._files_done += 1
            return
        if not stat.S_ISREG(mode):
            raise OSError(tr("“%1” özel bir dosya (aygıt ya da soket), kopyalanmadı", os.path.basename(s)))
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
                    self._bytes_done += n
            shutil.copystat(s, d, follow_symlinks=False)
            self._files_done += 1
        except BaseException:
            try:
                os.remove(d)
            except OSError:
                pass
            raise

    @staticmethod
    def _trash(path):
        if not QFile(path).moveToTrash():
            raise OSError(tr("“%1” değiştirilemedi: çöpe taşınamadı", os.path.basename(path)))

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
            self._current = s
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
                self._current = de.path
                os.rename(de.path, cd)
                self._done += 1
                self._files_done += 1
            else:
                self._copy_any(de.path, cd)
                if _is_dir(de.path):
                    shutil.rmtree(de.path)
                else:
                    os.remove(de.path)
            self._tick()
        os.rmdir(s)

    def _do_copy(self, out):
        self._bytes_total = self._measure(self.sources)
        self._total = max(1, self._bytes_total)
        for s in self.sources:
            if os.path.isdir(s) and _inside(self.dest, s):
                out["errors"].append(tr("“%1” kendi içine kopyalanamaz.", os.path.basename(s)))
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

    def _do_duplicate(self, out):
        """Aynı klasörde kopya: her öğe kendi klasöründe benzersiz ada ("ad (2).ext") kopyalanır, çakışma sorulmaz.
        Kopyalama _copy_any ile yapılır: bağlantılar izlenmez, FIFO yeniden oluşturulur, aygıt/soket kopyalanmaz."""
        self._bytes_total = self._measure(self.sources)
        self._total = max(1, self._bytes_total)
        for s in self.sources:
            s = s.rstrip("/")
            d = unique_path(os.path.dirname(s), os.path.basename(s))
            created = False
            try:
                try:
                    if _is_dir(s):
                        os.mkdir(d)          # var olan bir klasöre karışmasın: yoksa hata verir
                        created = True
                        self._copy_any(s, d, merge=True)
                    else:
                        self._copy_any(s, d)
                except BaseException:
                    if created:              # yarım kalan kopya (iptal ya da hata) geride kalmasın
                        shutil.rmtree(d, ignore_errors=True)
                    raise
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
                self._current = s
                os.rename(s, d)
                self._done += 1
                self._files_done += 1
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
        self._bytes_total = self._measure(cross)
        self._files_total += len(self.sources) - len(cross)
        self._total = self._bytes_total + len(self.sources)
        for s in self.sources:
            if os.path.dirname(s.rstrip("/")) == self.dest.rstrip("/"):
                continue
            if os.path.isdir(s) and _inside(self.dest, s):
                out["errors"].append(tr("“%1” kendi içine taşınamaz.", os.path.basename(s)))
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
        self._files_total = len(self.pairs)
        for cur, orig in self.pairs:
            target = orig if not os.path.lexists(orig) else unique_path(
                os.path.dirname(orig), os.path.basename(orig))
            self._move_one(cur, target, out)
            self._tick()
        self._tick(True)

    def _do_delete(self, out):
        self._total = max(1, len(self.sources))
        self._files_total = len(self.sources)
        for s in self.sources:
            self._label = os.path.basename(s)
            self._current = s
            try:
                if os.path.isdir(s) and not os.path.islink(s):
                    shutil.rmtree(s)
                else:
                    os.remove(s)
                out["pairs"].append((s, None))
            except OSError as ex:
                out["errors"].append(f"{os.path.basename(s)}: {ex.strerror or ex}")
            self._done += 1
            self._files_done += 1
            self._tick()
        self._tick(True)


    # ---- arşivler ----
    def _do_compress(self, out):
        fmt, target = self.decisions["format"], self.decisions["target"]
        self._bytes_total = self._measure(self.sources)
        self._total = max(1, self._bytes_total)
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
                        if not _is_dir(f):
                            self._current = f
                        if os.path.islink(f):
                            # bağlantının hedefini değil kendisini sakla: "notlar.txt → ~/.ssh/id_ed25519"
                            # gibi bir bağlantı paylaşılan arşive gizli dosyanın içeriğini sızdırmasın
                            zi = zipfile.ZipInfo(arc, time.localtime(os.lstat(f).st_mtime)[:6])
                            zi.create_system = 3
                            zi.external_attr = (stat.S_IFLNK | 0o777) << 16
                            z.writestr(zi, os.readlink(f))
                            self._files_done += 1
                            continue
                        z.write(f, arc)
                        if _is_dir(f):
                            self._done += 1
                        else:
                            sz = os.lstat(f).st_size
                            self._done += sz
                            self._bytes_done += sz
                            self._files_done += 1
                        self._tick()
            else:
                with _tar_writer(tmp, fmt) as t:
                    for f in files:
                        self._label = os.path.basename(f)
                        if not _is_dir(f):
                            self._current = f
                        t.add(f, os.path.relpath(f, base), recursive=False)
                        if _is_dir(f):
                            self._done += 1
                        else:
                            sz = os.lstat(f).st_size
                            self._done += sz
                            self._bytes_done += sz
                            self._files_done += 1
                        self._tick()
            os.replace(tmp, target)
            out["pairs"].append((self.sources[0], target))
            self._tick(True)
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
            raise OSError(tr("Arşiv açıldığında %1 yer kaplıyor, diskte %2 boş", fmt_size(self._total), fmt_size(free)))

    def _do_extract(self, out):
        archive = self.sources[0]
        dest = self.dest
        mount = self.decisions.get("mount")     # gezme için önbelleğe aç: kök klasör sarmalama/benzersiz ad yok
        tmp = tempfile.mkdtemp(prefix=".arbor-acilan-", dir=dest)
        try:
            low = archive.lower()
            if zipfile.is_zipfile(archive):
                with zipfile.ZipFile(archive) as z:
                    infos = z.infolist()
                    self._files_total = sum(1 for i in infos if not i.is_dir())
                    self._bytes_total = sum(i.file_size for i in infos)
                    self._total = max(1, self._bytes_total)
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
                        self._current = target
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        with z.open(i) as src, open(target, "wb") as dst:
                            while True:
                                self._tick()
                                buf = src.read(1 << 20)
                                if not buf:
                                    break
                                dst.write(buf)
                                self._done += len(buf)
                                self._bytes_done += len(buf)
                        self._files_done += 1
            elif tarfile.is_tarfile(archive):
                with tarfile.open(archive) as t:
                    members = t.getmembers()
                    self._files_total = sum(1 for m in members if not m.isdir())
                    self._bytes_total = sum(m.size for m in members)
                    self._total = max(1, self._bytes_total)
                    self._check_space(dest)
                    for m in members:
                        self._label = os.path.basename(m.name)
                        if not m.isdir():
                            self._current = os.path.join(tmp, m.name)
                        self._tick()
                        t.extract(m, tmp, filter="data")
                        self._done += m.size
                        self._bytes_done += m.size
                        if not m.isdir():
                            self._files_done += 1
            else:
                # rar, 7z, iso ve diğerleri: libarchive (bsdtar) güvenli varsayılanlarla açar
                self._label = os.path.basename(archive)
                self._current = archive
                self._files_total = 1
                self._tick(True)
                tool = shutil.which("bsdtar")
                if not tool:
                    raise OSError(tr("Bu arşiv türünü açmak için bsdtar gerekli"))
                self._bytes_total = _bsdtar_total(tool, archive)
                self._total = max(1, self._bytes_total)
                self._check_space(dest)
                r = subprocess.run([tool, "-xf", archive, "-C", tmp], capture_output=True, text=True)
                if r.returncode != 0:
                    raise OSError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else tr("Arşiv açılamadı"))
                self._done = self._total
                self._bytes_done = self._bytes_total
                self._files_done = 1
            self._tick(True)
            if mount:
                for root, dirs, fs in os.walk(tmp):
                    for f in fs:
                        fp = os.path.join(root, f)
                        if not os.path.islink(fp):
                            os.chmod(fp, os.stat(fp).st_mode & ~0o222)   # önbellekteki kopya düzenlenmesin
                os.rename(tmp, mount)
                out["pairs"].append((archive, mount))
                return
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


def _zst_native():
    """tarfile "w:zst" kipini Python 3.14'ten beri tanır; öncesinde zstd aracına boru açılır."""
    try:
        import compression.zstd  # noqa: F401
        return True
    except ImportError:
        return False


@contextlib.contextmanager
def _tar_writer(path, fmt):
    """Yazmak için tar arşivi açar. tar.zst, tarfile zstd'yi tanımıyorsa `zstd` aracına borulanır."""
    if fmt != "tar.zst" or _zst_native():
        with tarfile.open(path, {"tar.gz": "w:gz", "tar.xz": "w:xz", "tar.zst": "w:zst"}[fmt]) as t:
            yield t
        return
    tool = shutil.which("zstd")
    if not tool:
        raise OSError(tr("tar.zst oluşturmak için zstd aracı (ya da Python 3.14) gerekli"))
    with open(path, "wb") as out:
        proc = subprocess.Popen([tool, "-q", "-T0", "-c"], stdin=subprocess.PIPE, stdout=out,
                                stderr=subprocess.PIPE)
    ok = False
    try:
        with tarfile.open(fileobj=proc.stdin, mode="w|") as t:
            yield t
        ok = True
    finally:
        try:
            proc.stdin.close()
        except OSError:
            ok = False
        if not ok:
            proc.kill()
        err = proc.stderr.read().decode(errors="replace").strip()
        proc.stderr.close()
        code = proc.wait()
    if code != 0:
        raise OSError(err.splitlines()[-1] if err else tr("Arşiv oluşturulamadı"))


_BSDTAR_SIZE = re.compile(r"^\S+\s+\d+\s+\d+\s+\d+\s+(\d+)\s")


def _bsdtar_total(tool, archive):
    """Arşivin açılmış boyutu, bsdtar'ın listesinden. --numeric-owner: sahip adında boşluk olsa da sütunlar kaymaz."""
    r = subprocess.run([tool, "-tvf", archive, "--numeric-owner"], capture_output=True, text=True,
                       errors="replace", env=dict(os.environ, LC_ALL="C.UTF-8"), timeout=120)
    if r.returncode != 0:
        raise OSError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else tr("Arşiv okunamadı"))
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
            self.done.emit(self.url, "", tr("KIO-FUSE hizmetine ulaşılamadı (kio-fuse paketi kurulu mu?)"))
            return
        reply = iface.call("mountUrl", self.url)
        err = reply.errorMessage()
        args = reply.arguments()
        local = args[0] if args and not err else ""
        self.done.emit(self.url, local, err or ("" if local else tr("Bağlanılamadı")))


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
    return trn("%n öğe", n)


class FileOps(QObject):
    busyChanged = Signal()
    progressChanged = Signal()
    undoChanged = Signal()
    clipboardChanged = Signal()
    notify = Signal(str, bool)        # mesaj, geri alınabilir mi
    conflictsFound = Signal(int, str, "QVariantList")
    failed = Signal(str)
    nearbyFound = Signal(str, "QVariantMap")
    placesFound = Signal(str, "QVariantList")
    folderLocationsFound = Signal(str, "QVariantList")
    placeResolved = Signal(float, float, str)
    withoutLocationFound = Signal(str, "QVariantList")
    _exifDone = Signal(list, list, str, str)
    infoChanged = Signal(str)         # dosyanın içindeki bilgi değişti (panel yenilensin)
    sizeReady = Signal(str, float, int, int)
    revealed = Signal(str, str)       # klasör, seçilecek ad
    archiveReady = Signal(str)        # gezilecek açılmış arşiv klasörü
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
        self._rate = Rate()
        self._stats = {"files": 0, "filesDone": 0, "bytes": 0, "bytesDone": 0}
        self._icons = []
        self._last_current = ""
        self._undo = []
        self._hist = UndoHistory(self)      # imza, doğrulama, kalıcılık ve geçmiş penceresi (undohist.py)
        self._exifDone.connect(self._exif_finished)
        self._size_jobs = {}
        self._alive = set()
        self._pending = {}
        self._pending_id = 0
        self._mdb = QMimeDatabase()
        QGuiApplication.clipboard().dataChanged.connect(self.clipboardChanged)

    # ---- durum ----
    busy = Property(bool, lambda s: s._job is not None, notify=busyChanged)
    # Arbor'un kendi simgelerinin dosya yolları (Theme.icon'a verilir; URL değil, düz yol)
    linkIcon = Property(str, lambda s: LINK_ICON, constant=True)
    progress = Property(float, lambda s: s._progress, notify=progressChanged)
    progressLabel = Property(str, lambda s: s._label, notify=progressChanged)

    def _job_title(self):
        if not self._job:
            return ""
        n = len(self._job.sources or self._job.pairs)
        return tr("%1: %2", tr_dyn(_Job.VERBS.get(self._job.kind, "")), _plural_items(n))

    jobTitle = Property(str, _job_title, notify=busyChanged)

    def _file_icon_for(self, path):
        from .model import file_icon
        name = os.path.basename(path.rstrip("/"))
        mt = self._mdb.mimeTypeForFile(name, QMimeDatabase.MatchMode.MatchExtension)
        return file_icon(mt, name)

    def _job_info(self):
        job = self._job
        if not job:
            return {}
        first_src = job.sources[0] if job.sources else (job.pairs[0][0] if job.pairs else "")
        src_dir = os.path.dirname(first_src.rstrip("/")) if first_src else ""
        src_icon = (self.info(src_dir).get("icon") or special_icon(src_dir)) if src_dir else ""
        if job.kind == "delete":
            dst_dir, dst_icon = "", ""
        elif job.kind == "movepairs":
            dst_dir = os.path.dirname(job.pairs[0][1].rstrip("/")) if job.pairs else ""
            dst_icon = (self.info(dst_dir).get("icon") or special_icon(dst_dir)) if dst_dir else ""
        else:
            dst_dir = job.dest or src_dir
            dst_icon = (self.info(dst_dir).get("icon") or special_icon(dst_dir)) if dst_dir else ""
        files = int(self._stats.get("files", 0))
        files_done = int(self._stats.get("filesDone", 0))
        bytes_total = int(self._stats.get("bytes", 0))
        bytes_done = int(self._stats.get("bytesDone", 0))
        return {
            "kind": job.kind,
            "srcDir": src_dir,
            "srcIcon": src_icon,
            "dstDir": dst_dir,
            "dstIcon": dst_icon,
            "files": files,
            "filesDone": files_done,
            "bytes": bytes_total,
            "bytesDone": bytes_done,
            "sizeText": f"{fmt_size(bytes_done)} / {fmt_size(bytes_total)}" if bytes_total > 0 else "",
            "speedText": fmt_speed(self._rate.speed) if bytes_total > 0 else "",
            "etaText": fmt_eta(self._rate.eta),
            "icons": list(self._icons),
        }

    jobInfo = Property("QVariantMap", _job_info, notify=progressChanged)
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
            self.progressChanged.emit()
            return
        self._job = self._queue.pop(0)
        self._progress, self._label = 0.0, ""
        self._rate = Rate()
        self._stats = {"files": 0, "filesDone": 0, "bytes": 0, "bytesDone": 0}
        self._icons = []
        self._last_current = ""
        self._job.progress.connect(self._on_progress)
        self._job.result.connect(self._on_result)
        job = self._job
        self._alive.add(job)
        job.finished.connect(lambda: self._alive.discard(job))
        self.busyChanged.emit()
        self.progressChanged.emit()
        self._job.start()

    def _on_progress(self, frac, label, stats=None):
        self._progress, self._label = frac, label
        if stats is not None:
            files = int(stats.get("files", 0))
            files_done = int(stats.get("filesDone", 0))
            bytes_total = int(stats.get("bytes", 0))
            bytes_done = int(stats.get("bytesDone", 0))
            self._stats = {"files": files, "filesDone": files_done, "bytes": bytes_total, "bytesDone": bytes_done}
            if bytes_total > 0:
                self._rate.update(bytes_done, bytes_total, time.monotonic())
            else:
                self._rate.update(files_done, files, time.monotonic())
            cur = stats.get("current") or ""
            if cur and cur != self._last_current:
                self._last_current = cur
                ic = self._file_icon_for(cur)
                self._icons = [ic] + [x for x in self._icons if x != ic][:2]
        self.progressChanged.emit()

    def _on_result(self, out):
        kind, pairs, errors = out["kind"], out["pairs"], out["errors"]
        n = len(pairs)
        if out["replaced"] and n and kind in ("copy", "move"):
            verb = tr("kopyalandı") if kind == "copy" else tr("taşındı")
            self.notify.emit(tr("%1 %2, eşleşen eski öğeler çöpe taşındı", _plural_items(n), verb), False)
        elif kind == "copy" and n:
            self._push_undo({"type": "copy", "paths": [d for _s, d in pairs],
                             "text": tr("%1 kopyalamayı", _plural_items(n))})
            self.notify.emit(tr("%1 kopyalandı", _plural_items(n)), True)
        elif kind == "move" and n:
            self._push_undo({"type": "move", "pairs": [(d, s) for s, d in pairs],
                             "text": tr("%1 taşımayı", _plural_items(n))})
            self.notify.emit(tr("%1 taşındı", _plural_items(n)), True)
        elif kind == "delete" and n:
            self.notify.emit(tr("%1 kalıcı olarak silindi", _plural_items(n)), False)
        elif kind == "compress" and n:
            made = pairs[0][1]
            self._push_undo({"type": "create", "paths": [made], "op": "compress", "text": tr("sıkıştırmayı")})
            self.revealed.emit(os.path.dirname(made), os.path.basename(made))
            self.notify.emit(tr("“%1” oluşturuldu", os.path.basename(made)), True)
        elif kind == "extract" and n and out["decisions_mount"]:
            self.archiveReady.emit(pairs[0][1])
        elif kind == "extract" and n:
            made = pairs[0][1]
            self._push_undo({"type": "create", "paths": [made], "op": "extract", "text": tr("arşivi açmayı")})
            self.revealed.emit(os.path.dirname(made), os.path.basename(made))
            self.notify.emit(tr("“%1” olarak açıldı", os.path.basename(made)), True)
        elif kind == "duplicate" and n:
            made = [d for _s, d in pairs]
            self.push_created(made, tr("%1 çoğaltmayı", _plural_items(n)), "duplicate")
            self._reveal_many(made)
            self.notify.emit(tr("%1 çoğaltıldı", _plural_items(n)), True)
        elif kind == "movepairs" and n:
            self.notify.emit(tr("Geri alındı"), False)
        if out["skipped"] and not n and not errors:
            self.notify.emit(tr("%1 atlandı, hiçbir şey değişmedi", _plural_items(out['skipped'])), False)
        if out["cancelled"]:
            self.notify.emit(tr("İşlem durduruldu"), False)
        if errors:
            more = trn(" (+%n hata daha)", len(errors) - 1) if len(errors) > 1 else ""
            self.failed.emit(errors[0] + more)
        self._next()

    @Slot()
    def cancel(self):
        if self._job:
            self._job.cancelled = True
        self._queue.clear()

    def push_created(self, paths, text, op="create"):
        """Başka bir işin (dönüştürme gibi) oluşturduğu dosyalar için geri alma kaydı. Geri alırken yalnızca
        gerçekten oluşturulan şey çöpe gitsin, sonradan yerine konmuş ya da değiştirilmiş başka bir şey değil
        (kayıt anındaki imza _push_undo'da alınır)."""
        self._push_undo({"type": "create", "paths": list(paths), "op": op, "text": text})

    def _reveal_many(self, paths):
        """Oluşan öğeler seçili gelsin: ilk öğenin klasöründekiler, adları satır satır (revealed → focusName)."""
        if paths:
            parent = os.path.dirname(paths[0])
            self.revealed.emit(parent, "\n".join(os.path.basename(p) for p in paths
                                                 if os.path.dirname(p) == parent))

    def push_callback_undo(self, fn, text, op="callback"):
        """Dosya dışı işlemler (duvar kâğıdı gibi) için geri alma kaydı. İşlev diske yazılamaz:
        bu kayıtlar yalnızca açık oturumda geçerlidir."""
        self._push_undo({"type": "callback", "fn": fn, "op": op, "text": text})

    def _push_undo(self, rec):
        self._hist.prepare(rec)
        self._undo.append(rec)
        del self._undo[:-undolog.MAX_RECORDS]
        self.undoChanged.emit()
        self._hist.changed()

    # ---- kalıcı geçmiş ve geçmiş penceresi (ayrıntılar undohist.py'de) ----
    def enable_undo_persistence(self, path=None):
        """Geri alma geçmişini $XDG_STATE_HOME/arbor/undo.json'a yazmaya başlar, öncekini yükler."""
        self._hist.enable(path)

    def flush_undo(self):
        self._hist.flush()

    @Slot(result="QVariantList")
    def undoHistory(self):
        """Geçmiş penceresi için satırlar, en yeniden eskiye: {index, ts, when, kind, count, desc, saved}."""
        return self._hist.rows()

    @Slot(int)
    def undoTo(self, index):
        """En yeniden başlayıp index'teki kayda kadar (o dahil) sırayla geri alır; bir adımda öğe atlanırsa durur."""
        self._hist.undo_to(index)

    @Slot()
    def clearUndoHistory(self):
        self._hist.clear()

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
            self.notify.emit(tr("İşlem iptal edildi"), False)

    @Slot("QVariantList", str)
    def copy(self, paths, dest):
        if paths:
            self._start("copy", list(paths), dest)

    @Slot("QVariantList", str)
    def move(self, paths, dest):
        paths = [p for p in paths if os.path.dirname(p.rstrip("/")) != dest.rstrip("/")]
        if paths:
            self._start("move", list(paths), dest)

    def _here_error(self, paths, link=False):
        """Çoğaltma/bağlantı öğenin kendi klasöründe yapılır: çöp, yazılamayan klasör (bağlantıda ağ/bulut da)
        için gösterilecek hata; sorun yoksa boş."""
        for p in paths:
            parent = os.path.dirname(p.rstrip("/"))
            if _inside(parent, TRASH_FILES):
                return tr("Çöpteki öğelere bağlantı oluşturulamaz.") if link else \
                    tr("Çöpteki öğeler çoğaltılamaz; önce geri yükleyin.")
            if link and self._is_remote_dest(parent):
                return tr("Bulut ve ağ konumlarında bağlantı oluşturulamaz.")
            if not os.access(parent, os.W_OK):
                return tr("“%1” klasörüne yazma izniniz yok.", os.path.basename(parent) or "/")
        return ""

    @Slot("QVariantList")
    def duplicate(self, paths):
        """Seçili öğelerin aynı klasörde kopyası; iş kuyruğundan geçer, geri alınabilir."""
        paths = [p for p in paths if isinstance(p, str) and os.path.lexists(p)]
        if not paths:
            return
        err = self._here_error(paths)
        if err:
            self.failed.emit(err)
            return
        self._enqueue(_Job("duplicate", paths))

    @staticmethod
    def _link_name(path):
        """"rapor.pdf" → "rapor (bağlantı).pdf": uzantı korunur ki bağlantı aynı uygulamayla açılsın."""
        name = os.path.basename(path.rstrip("/"))
        if _is_dir(path) or name.startswith(".") and name.count(".") == 1:
            stem, ext = name, ""
        else:
            stem, ext = os.path.splitext(name)
            if stem.endswith(".tar"):
                stem, ext = stem[:-4], ".tar" + ext
        return f"{stem} ({tr('bağlantı')}){ext}"

    def _make_links(self, pairs):
        """pairs: [(kaynak, hedef klasör, ad)]. Mutlak hedefli sembolik bağlar; geri alma kaydı ve seçim."""
        made, errors = [], []
        for src, dest, name in pairs:
            link = unique_path(dest, name)
            try:
                os.symlink(os.path.abspath(src), link)
                made.append(link)
            except OSError as ex:
                errors.append(f"{os.path.basename(src)}: {ex.strerror or ex}")
        if made:
            self.push_created(made, tr("bağlantı oluşturmayı"), "link")
            self._reveal_many(made)
            self.notify.emit(tr("“%1” oluşturuldu", os.path.basename(made[0])) if len(made) == 1
                             else trn("%n bağlantı oluşturuldu", len(made)), True)
        if errors:
            more = trn(" (+%n hata daha)", len(errors) - 1) if len(errors) > 1 else ""
            self.failed.emit(errors[0] + more)

    @Slot("QVariantList")
    def makeLinks(self, paths):
        """Seçili öğelere aynı klasörde sembolik bağ ("ad (bağlantı).ext")."""
        paths = [p for p in paths if isinstance(p, str) and os.path.lexists(p)]
        if not paths:
            return
        err = self._here_error(paths, link=True)
        if err:
            self.failed.emit(err)
            return
        self._make_links([(p, os.path.dirname(p.rstrip("/")), self._link_name(p)) for p in paths])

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
                             "text": tr("%1 çöpe taşımayı", _plural_items(len(done)))})
            self.notify.emit(tr("%1 çöpe taşındı", _plural_items(len(done))), True)
        if errors:
            self.failed.emit(tr("“%1” çöpe taşınamadı. Kalıcı silmek için Shift+Delete kullanın.", errors[0]))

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
            self.notify.emit(tr("%1 geri yüklendi", _plural_items(n)), False)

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
                return [{"old": os.path.basename(p), "new": os.path.basename(p), "error": tr("Geçersiz desen: %1", ex)} for p in paths]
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
                new_stem = (o.get("template") or "{ad}").replace("{ad}", stem).replace("{name}", stem).replace("{n}", num).replace("{tarih}", mtime).replace("{date}", mtime)
            elif rx is not None:
                try:
                    new_stem = rx.sub(o.get("replace", ""), stem)
                except (re.error, IndexError) as ex:      # "\\1" gibi olmayan bir gruba başvuru
                    return [{"old": os.path.basename(q.rstrip("/")), "new": os.path.basename(q.rstrip("/")),
                             "error": tr("Geçersiz desen: %1", ex)} for q in paths]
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
                r["error"] = tr("Geçersiz ad")
            elif key in seen:
                r["error"] = tr("Aynı ad iki kez çıkıyor")
                seen[key]["error"] = r["error"]
            else:
                seen[key] = r
                others = {os.path.basename(x.rstrip("/")) for x in paths if os.path.dirname(x.rstrip("/")) == parent}
                if r["new"] != r["old"] and os.path.lexists(os.path.join(parent, r["new"])) and r["new"] not in others:
                    r["error"] = tr("Bu adda bir öğe zaten var")
        return out

    @Slot("QVariantList", "QVariantMap", result="QVariantList")
    def batchPreview(self, paths, opts):
        return self._batch_names(list(paths), dict(opts))

    @Slot("QVariantList", "QVariantMap", result=str)
    def batchRename(self, paths, opts):
        paths = list(paths)
        plan = self._batch_names(paths, dict(opts))
        if any(r["error"] for r in plan):
            return tr("Önce işaretli sorunları düzeltin.")
        moves = [(p, os.path.join(os.path.dirname(p.rstrip("/")), r["new"]))
                 for p, r in zip(paths, plan) if r["new"] != r["old"]]
        if not moves:
            return ""
        # iki aşamalı: önce geçici adlara, sonra hedeflere; böylece adlar yer değiştirebilir
        temps, placed = [], []
        try:
            for i, (src, dst) in enumerate(moves):
                tmp = os.path.join(os.path.dirname(src), f".arbor-ad-{os.getpid()}-{i}")
                if os.path.lexists(tmp):
                    raise FileExistsError(17, os.strerror(17), tmp)
                os.rename(src, tmp)
                temps.append((tmp, src, dst))
            for tmp, _src, dst in temps:
                if os.path.lexists(dst):        # önizlemeden sonra araya giren bir dosyanın üzerine yazılmasın
                    raise FileExistsError(17, os.strerror(17), dst)
                os.rename(tmp, dst)
                placed.append((tmp, dst))
        except OSError as ex:
            # ya hep ya hiç: hedefe ulaşmış olanlar da geri alınır. Adlar yer değiştirmiş olabileceği için
            # geri dönüş de iki aşamalıdır (önce hepsi geçici ada, sonra özgün ada)
            stuck = 0
            for tmp, dst in reversed(placed):
                try:
                    os.rename(dst, tmp)
                except OSError:
                    stuck += 1
            for tmp, src, _dst in temps:
                try:
                    if os.path.lexists(tmp) and not os.path.lexists(src):
                        os.rename(tmp, src)
                    elif os.path.lexists(tmp):
                        stuck += 1
                except OSError:
                    stuck += 1
            msg = ex.strerror or str(ex)
            return msg + (trn(" (%n öğe eski adına döndürülemedi)", stuck) if stuck else "")
        self._push_undo({"type": "batch", "pairs": [(dst, src) for src, dst in moves], "op": "batchrename",
                         "text": tr("%1 yeniden adlandırmayı", _plural_items(len(moves)))})
        self.notify.emit(tr("%1 yeniden adlandırıldı", _plural_items(len(moves))), True)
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
                self.failed.emit(tr("%1 açılamadı: %2", u, err or tr("klasör bulunamadı")))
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
        return [{"name": k, "label": tr_dyn(COLOR_LABELS[k]), "hex": v} for k, v in COLORS.items()]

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
                self.failed.emit(tr("%1: renk kaydedilemedi (%2)", os.path.basename(p), ex.strerror or ex))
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
        stem = os.path.basename(paths[0].rstrip("/")) if len(paths) == 1 else (os.path.basename(parent) or tr("Arşiv"))
        if len(paths) == 1 and not _is_dir(paths[0]):
            stem = os.path.splitext(stem)[0] or stem
        target = unique_path(parent, f"{stem}.{fmt}")
        self._enqueue(_Job("compress", list(paths), parent, decisions={"format": fmt, "target": target}))

    ARCHIVE_CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                                 "arbor", "archives")

    @Slot(str)
    def browseArchive(self, path):
        """Arşivi klasör gibi gez: önbelleğe (salt okunur) açılır, yan yana açılan kopya yeniden kullanılır."""
        if not self.isArchive(path):
            return
        import hashlib
        st = os.stat(path)
        key = hashlib.sha1(f"{os.path.realpath(path)}\0{st.st_size}\0{st.st_mtime_ns}".encode()).hexdigest()[:20]
        root = self.ARCHIVE_CACHE
        os.makedirs(root, exist_ok=True)
        target = os.path.join(root, key, os.path.basename(path))
        if os.path.isdir(target):
            self.archiveReady.emit(target)
            return
        # bir haftadan eski önbellek kopyalarını sil
        cutoff = time.time() - 7 * 86400
        for n in os.listdir(root):
            d = os.path.join(root, n)
            try:
                if os.path.getmtime(d) < cutoff:
                    for r, ds, _fs in os.walk(d):
                        for x in ds:
                            os.chmod(os.path.join(r, x), 0o700)
                    shutil.rmtree(d, ignore_errors=True)
            except OSError:
                pass
        os.makedirs(os.path.join(root, key), exist_ok=True)
        self._enqueue(_Job("extract", [path], os.path.join(root, key), decisions={"mount": target}))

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
            return tr("Ad “/” içeremez.")
        dest = os.path.join(os.path.dirname(path), new_name)
        if os.path.lexists(dest) and os.path.normcase(dest) != os.path.normcase(path):
            return tr("“%1” adında bir öğe zaten var.", new_name)
        try:
            os.rename(path, dest)
        except OSError as ex:
            return ex.strerror or str(ex)
        self._push_undo({"type": "rename", "from": dest, "to": path, "op": "rename", "text": tr("yeniden adlandırmayı")})
        return ""

    @Slot(str, str, result=str)
    def newFolder(self, parent, name):
        path = unique_path(parent, name.strip() or tr("Yeni klasör"))
        try:
            os.mkdir(path)
        except OSError as ex:
            self.failed.emit(ex.strerror or str(ex))
            return ""
        self._push_undo({"type": "create", "paths": [path], "op": "newfolder", "text": tr("klasör oluşturmayı")})
        return os.path.basename(path)

    @Slot(str, str, result=str)
    def newFile(self, parent, name):
        path = unique_path(parent, name.strip() or tr("Yeni metin dosyası.txt"))
        try:
            with open(path, "x"):
                pass
        except OSError as ex:
            self.failed.emit(ex.strerror or str(ex))
            return ""
        self._push_undo({"type": "create", "paths": [path], "op": "newfile", "text": tr("dosya oluşturmayı")})
        return os.path.basename(path)

    @Slot()
    def undo(self):
        """En yeni kaydı geri alır; kayıt anındaki imzayla uyuşmayan öğelere dokunulmaz (undohist.py)."""
        if self._undo:
            self._hist.undo_one()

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
        n = len(paths)
        self.notify.emit(trn("%n öğe kesildi", n) if cut else trn("%n öğe panoya kopyalandı", n), False)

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
        self.notify.emit(tr("Panoya kopyalandı"), False)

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
        self._drop_with(paths, dest, QGuiApplication.queryKeyboardModifiers())

    def _drop_with(self, paths, dest, mods):
        """Bırakılan öğeler: Ctrl+Shift bağlantı (KDE geleneği), Ctrl kopya, Shift ya da aynı disk taşıma."""
        from PySide6.QtCore import Qt
        if mods & Qt.ControlModifier and mods & Qt.ShiftModifier:
            if self._is_remote_dest(dest):
                self.failed.emit(tr("Bulut ve ağ konumlarında bağlantı oluşturulamaz."))
            elif not os.access(dest, os.W_OK):
                self.failed.emit(tr("“%1” klasörüne yazma izniniz yok.", os.path.basename(dest.rstrip("/")) or "/"))
            else:
                same = dest.rstrip("/")
                self._make_links([(p, dest, self._link_name(p) if os.path.dirname(p.rstrip("/")) == same
                                   else os.path.basename(p.rstrip("/"))) for p in paths])
        elif mods & Qt.ControlModifier:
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
            self.failed.emit(tr("“%1” için açacak uygulama bulunamadı.", os.path.basename(path)))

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
            return (mt.comment() or mt.name()) + tr(" (çalıştırılabilir)") if os.access(path, os.X_OK) else ""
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
            self.failed.emit(tr("“%1” onaydan sonra değişti, çalıştırılmadı.", os.path.basename(path)))
            return
        if not launch_desktop_file(path, trusted=True):
            self.failed.emit(tr("“%1” başlatılamadı.", os.path.basename(path)))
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
        self.failed.emit(tr("Terminal uygulaması bulunamadı."))

    # ---- yol yardımcıları ----
    @Slot(result=str)
    def homePath(self):
        return HOME

    @Slot(result=str)
    def trashIcon(self):
        return special_icon(TRASH_FILES)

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
            d["kind"] = tr("Klasör")
            d["icon"] = special_icon(path)
            d["thumbable"] = False
        else:
            d["size"] = fmt_size(st.st_size)
            d["bytes"] = tr("%1 bayt", f"{st.st_size:,}".replace(",", "." if i18n.decimal_sep() == "," else ","))
            mt = self._mdb.mimeTypeForFile(path)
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

    # ---- fotoğraf konumu / çekim tarihi (EXIF) ----
    @Slot("QVariantList", result=bool)
    def canGeotag(self, paths):
        from . import photoexif
        if not paths or not photoexif.available():
            return False
        return all(os.path.isfile(p) and p.lower().endswith(photoexif.IMAGE_EXT) and os.access(p, os.W_OK)
                   for p in paths)

    @Slot(str)
    def findNearbyLocation(self, path):
        """Aynı klasörde çekim saati yakın, konumlu bir fotoğraf arar; sonuç nearbyFound ile gelir."""
        from . import photoexif
        threading.Thread(target=lambda: self.nearbyFound.emit(path, photoexif.nearby(path)), daemon=True).start()

    @Slot(str)
    def findFolderLocations(self, path):
        """Fotoğrafın klasöründeki konumlu fotoğrafların yerleri; sonuç folderLocationsFound ile gelir."""
        from . import photoexif
        threading.Thread(target=lambda: self.folderLocationsFound.emit(path, photoexif.folder_locations(path)),
                         daemon=True).start()

    @Slot(float, float)
    def reversePlace(self, lat, lon):
        """Koordinatın adresini ağdan sorar (OpenStreetMap Nominatim); sonuç placeResolved ile gelir."""
        from . import photoexif
        threading.Thread(target=lambda: self.placeResolved.emit(lat, lon, photoexif.reverse_place(lat, lon)),
                         daemon=True).start()

    @Slot(str)
    def searchPlaces(self, query):
        """Yer adını ağda arar (OpenStreetMap Nominatim); sonuç placesFound ile gelir."""
        from . import photoexif
        threading.Thread(target=lambda: self.placesFound.emit(query, photoexif.search_places(query)),
                         daemon=True).start()

    @Slot(str)
    def selectPhotosWithoutLocation(self, folder):
        """Klasördeki konumsuz fotoğrafları bulur; sonuç withoutLocationFound ile gelir."""
        from . import photoexif
        threading.Thread(target=lambda: self.withoutLocationFound.emit(folder, photoexif.without_location(folder)),
                         daemon=True).start()

    @Slot(str, result="QVariantMap")
    def parseCoords(self, text):
        from . import photoexif
        c = photoexif.parse_coords(text)
        return {"ok": True, "lat": c[0], "lon": c[1]} if c else {"ok": False}

    @Slot("QVariantList", float, float)
    def setPhotoLocation(self, paths, lat, lon):
        from . import photoexif
        label = photoexif.format_coords(lat, lon)
        self._exif_job(paths, lambda p: (photoexif.gps_commands(lat, lon), ""), tr("Konum eklendi: %1", label),
                       tr("konum eklemeyi"))

    @Slot("QVariantList")
    def removePhotoLocation(self, paths):
        from . import photoexif
        self._exif_job(paths, lambda p: (photoexif.gps_remove_commands(), ""), tr("Konum kaldırıldı"),
                       tr("konum kaldırmayı"))

    @Slot("QVariantList", str)
    def changePhotoDate(self, paths, text):
        """text: '05.11.2026 14:30' (tam tarih) ya da '+2 saat', '-1 gün 30 dk' (kaydırma)."""
        from . import photoexif
        change = photoexif.parse_date_change(text)
        if not change:
            self.failed.emit(tr("Tarih anlaşılamadı. Örnek: 05.11.2026 14:30 ya da +2 saat, -1 gün"))
            return
        self._exif_job(paths, lambda p: photoexif.date_commands(p, change), tr("Çekim tarihi güncellendi"),
                       tr("çekim tarihini değiştirmeyi"))

    def _exif_job(self, paths, make_cmds, done_msg, undo_text):
        """Seçili fotoğraflara EXIF değişikliği uygular: önce yedek, sonra yalıtılmış yazma; geri alınabilir."""
        from . import photoexif
        paths = [p for p in paths if isinstance(p, str)]
        self.notify.emit(tr("Yazılıyor…") if len(paths) > 1 else tr("Yazılıyor"), False)

        def work():
            done, errors = [], []
            for p in paths:
                cmds, err = make_cmds(p)
                if err:
                    errors.append(f"{os.path.basename(p)}: {err}")
                    continue
                bak = photoexif.backup(p)
                err = photoexif.modify(p, cmds)
                if err:
                    errors.append(f"{os.path.basename(p)}: {err}")
                    if bak:
                        os.unlink(bak)
                else:
                    done.append((p, bak))
            self._exifDone.emit(done, errors, done_msg, undo_text)
        threading.Thread(target=work, daemon=True).start()

    def _exif_finished(self, done, errors, done_msg, undo_text):
        from . import photoexif
        if done:
            pairs = [(p, b) for p, b in done if b]

            if pairs:       # yedekler kalıcı önbellekte: kayıt diske yazılabilir (undohist.py geri yükler)
                self._push_undo({"type": "exif", "pairs": pairs, "op": "exif", "text": undo_text})
            n = len(done)
            self.notify.emit(done_msg + (tr(" (%1 fotoğraf)", n) if n > 1 else ""), bool(pairs))
            for p, _b in done:
                self.infoChanged.emit(p)
        if errors:
            more = f" (+{len(errors) - 1})" if len(errors) > 1 else ""
            self.failed.emit(errors[0] + more)

    @Slot(str, result=bool)
    def openUrl(self, url):
        """Yalnızca https adreslerini varsayılan tarayıcıda açar."""
        return url.startswith("https://") and QDesktopServices.openUrl(QUrl(url))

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
