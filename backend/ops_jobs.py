"""İş kuyruğu: arka plan işi (_Job), sırası ve ilerleme ölçümü (_JobQueue), yan işler (uzak bağlama, boyut).

_Job bir QThread'dir; ne yapacağını `kind` söyler ("copy", "move", "extract"…) ve `_do_<kind>` yöntemine gider.
Adımların kendisi ops_file.FileJobMixin ve ops_archive.ArchiveJobMixin'dedir; burada yalnızca çatı vardır:
sinyaller, sayaçlar, iptal ve ilerleme bildirimi."""
import os
import time

from PySide6.QtCore import QMimeDatabase, QThread, Signal

from .i18n import tr, tr_dyn, tr_noop, trn
from .jobstats import Rate, fmt_eta, fmt_speed
from .ops_archive import ArchiveJobMixin
from .ops_file import Cancelled, FileJobMixin
from .util import fmt_size, special_icon


class _Job(FileJobMixin, ArchiveJobMixin, QThread):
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


class _JobQueue:
    """FileOps'un iş sırası ve ilerleme durumu. QObject değildir: sinyaller (busyChanged, progressChanged) ve
    sonuç işleme (`_on_result`) FileOps'tadır; bu sınıf ona karışır ve aynı öznitelikleri (`_job`, `_queue`,
    `_alive`…) kullanır. İşler sırayla, birer birer çalışır."""

    def _init_queue(self):
        self._queue = []
        self._job = None
        self._alive = set()         # bitene dek tutulur: çalışan QThread çöpe gitmesin
        self._reset_progress()

    def _reset_progress(self):
        self._progress, self._label = 0.0, ""
        self._rate = Rate()
        self._stats = {"files": 0, "filesDone": 0, "bytes": 0, "bytesDone": 0}
        self._icons = []
        self._last_current = ""

    def _job_title(self):
        if not self._job:
            return ""
        n = len(self._job.sources or self._job.pairs)
        return tr("%1: %2", tr_dyn(_Job.VERBS.get(self._job.kind, "")), _plural_items(n))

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
        self._reset_progress()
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

    def _cancel_jobs(self):
        """Çalışan işi durdurur (bir sonraki _tick'te Cancelled) ve sıradakileri atar."""
        if self._job:
            self._job.cancelled = True
        self._queue.clear()
