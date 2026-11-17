"""Çöpün kendiliğinden temizlenmesi: yaşı ya da boyutu ayarlanan sınırı aşan öğeleri siler ya da uyarır.

Ev diskindeki çöp (`~/.local/share/Trash`) ile bağlı disklerdeki çöpler (`.Trash-<uid>`, `.Trash/<uid>`)
ele alınır. Öğenin yaşı `.trashinfo` içindeki `DeletionDate` değerinden gelir; o yoksa ya da bozuksa kayıt
dosyasının değişiklik tarihine düşülür.
"""
import os
import shutil
import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal

from . import util
from .util import TRASH_FILES, all_trash_files_dirs, fmt_size
from .i18n import tr

DAY = 86400
CHECK_EVERY_MS = 6 * 3600 * 1000     # uzun süre açık kalan oturumda da temizlik aksamasın
_ORIG_TRASH_FILES = TRASH_FILES
_ORIG_ALL_TRASH = all_trash_files_dirs


def _deletion_time(files_dir, name):
    base = os.path.dirname(os.path.normpath(files_dir))
    info = os.path.join(base, "info", name + ".trashinfo")
    try:
        with open(info, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("DeletionDate="):
                    return time.mktime(time.strptime(line.split("=", 1)[1].strip(), "%Y-%m-%dT%H:%M:%S"))
    except (OSError, ValueError, OverflowError):
        pass
    for p in (info, os.path.join(files_dir, name)):
        try:
            return os.lstat(p).st_mtime
        except OSError:
            continue
    return time.time()


def _size(path):
    try:
        st = os.lstat(path)
    except OSError:
        return 0
    total = st.st_size
    if os.path.isdir(path) and not os.path.islink(path):
        for root, dirs, files in os.walk(path):
            for n in dirs + files:
                try:
                    total += os.lstat(os.path.join(root, n)).st_size
                except OSError:
                    pass
    return total


def entries(files_dir=None):
    """[(silinme zamanı, ad, boyut)], en eskiden yeniye."""
    files_dir = files_dir or TRASH_FILES
    try:
        names = os.listdir(files_dir)
    except OSError:
        return []
    out = [(_deletion_time(files_dir, n), n, _size(os.path.join(files_dir, n))) for n in names]
    out.sort()
    return out


def _purge(files_dir, name):
    p = os.path.join(files_dir, name)
    try:
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p)
        else:
            os.unlink(p)
    except FileNotFoundError:
        pass
    except OSError:
        return False
    base = os.path.dirname(os.path.normpath(files_dir))
    try:
        os.unlink(os.path.join(base, "info", name + ".trashinfo"))
    except OSError:
        pass
    return True


def _target_dirs(files_dir):
    if files_dir is not None:
        return [files_dir] if os.path.isdir(files_dir) else []
    fn = all_trash_files_dirs if all_trash_files_dirs is not _ORIG_ALL_TRASH else util.all_trash_files_dirs
    dirs = list(fn())
    if TRASH_FILES != _ORIG_TRASH_FILES and util.TRASH_FILES == _ORIG_TRASH_FILES:
        if dirs and dirs[0] == _ORIG_TRASH_FILES:
            dirs[0] = TRASH_FILES
        else:
            dirs.insert(0, TRASH_FILES)
    out = []
    seen = set()
    for d in dirs:
        if not os.path.isdir(d):
            continue
        try:
            real = os.path.realpath(d)
        except OSError:
            real = os.path.abspath(d)
        if real not in seen:
            seen.add(real)
            out.append(d)
    return out


def sweep(max_days, max_bytes, overflow, files_dir=None, now=None):
    """Sınırları uygular. 0 = o sınır kapalı. overflow: "warn" ya da "delete".
    Dönüş: {"removed": silinen öğe, "freed": açılan bayt, "size": kalan bayt, "over": uyarı için aşım (bayt)}."""
    now = time.time() if now is None else now
    items = []
    for fdir in _target_dirs(files_dir):
        for ts, name, sz in entries(fdir):
            items.append((ts, name, sz, fdir))
    items.sort(key=lambda it: (it[0], it[1], it[3]))
    removed = freed = 0

    def drop(item):
        nonlocal removed, freed
        if _purge(item[3], item[1]):
            removed += 1
            freed += item[2]
            return True
        return False

    if max_days > 0:
        keep = []
        for it in items:
            if now - it[0] > max_days * DAY and drop(it):
                continue
            keep.append(it)
        items = keep
    size = sum(it[2] for it in items)
    over = 0
    if max_bytes > 0 and size > max_bytes:
        if overflow == "delete":
            for it in list(items):
                if size <= max_bytes:
                    break
                if drop(it):
                    size -= it[2]
        else:
            over = size - max_bytes
    return {"removed": removed, "freed": freed, "size": size, "over": over}


def message(res, max_bytes):
    """Kullanıcıya gösterilecek bildirim (gösterecek bir şey yoksa boş)."""
    parts = []
    if res["removed"]:
        parts.append(tr("%1 eski öğe çöpten silindi (%2)", res['removed'], fmt_size(res['freed'])))
    if res["over"]:
        parts.append(tr("Çöp %1; sınır %2", fmt_size(res['size']), fmt_size(max_bytes)))
    return ". ".join(parts)


class TrashKeeper(QObject):
    notify = Signal(str)
    _done = Signal(object, int)

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self._cfg = config
        self._lock = threading.Lock()
        self._done.connect(self._finished)
        self._timer = QTimer(self)
        self._timer.setInterval(CHECK_EVERY_MS)
        self._timer.timeout.connect(self.run)
        self._timer.start()

    def run(self):
        """Arka planda bir temizlik turu; kapalıysa ya da biri zaten çalışıyorsa hiçbir şey yapmaz."""
        days, mb, mode = self._cfg.trashMaxDays, self._cfg.trashMaxSizeMB, self._cfg.trashOverflow
        if days <= 0 and mb <= 0:
            return
        if not self._lock.acquire(blocking=False):
            return

        def work():
            try:
                res = sweep(days, mb * 1024 * 1024, mode)
            except Exception:
                res = None
            finally:
                self._lock.release()
            self._done.emit(res, mb * 1024 * 1024)

        threading.Thread(target=work, daemon=True).start()

    def _finished(self, res, max_bytes):
        msg = message(res, max_bytes) if res else ""
        if msg:
            self.notify.emit(msg)
