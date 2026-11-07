"""Dönüştürme kuyruğu. Kopyalama/taşıma kuyruğundan (ops.py) ayrıdır: uzun bir video dönüşümü sürerken
dosya işlemleri beklemez. Dönüşümler kendi aralarında sırayla çalışır, böylece makineye binen yük sınırlı kalır."""
import os
import time

from PySide6.QtCore import QMimeDatabase, QObject, QThread, Property, Signal, Slot

from . import convert
from .i18n import tr, trn
from .jobstats import Rate, fmt_eta
from .model import file_icon
from .util import special_icon


class _ConvertJob(QThread):
    progress = Signal(float, str, bool)     # oran, etiket, ilerleme bilinmiyor mu
    result = Signal(object)

    def __init__(self, paths, fmt, opts, dest, merge):
        super().__init__()
        self.paths, self.fmt, self.opts, self.dest, self.merge = paths, fmt, opts, dest, merge
        self.cancelled = False
        self.index = 0

    def run(self):
        out = {"made": [], "errors": [], "cancelled": False}
        stop = lambda: self.cancelled   # noqa: E731
        try:
            if self.merge:
                self.progress.emit(0.0, trn("%n dosya", len(self.paths)), True)
                out["made"].append(convert.merge(self.paths, stop, lambda f: None, self.dest))
            else:
                n = len(self.paths)
                for i, p in enumerate(self.paths):
                    self.index = i
                    name = os.path.basename(p)

                    def step(frac, i=i, name=name):
                        # ilerleme bilinmiyorsa çok dosyalı işte en azından dosya sayısı ilerler
                        unknown = frac is None and n == 1
                        self.progress.emit((i + (frac or 0)) / n, name, unknown)
                    step(0.0)
                    try:
                        out["made"].append(convert.convert(p, self.fmt, stop, step, self.opts, self.dest))
                    except convert.ConvertError as ex:
                        out["errors"].append(str(ex))
                    except OSError as ex:
                        out["errors"].append(f"{name}: {ex.strerror or ex}")
        except convert.Stopped:
            out["cancelled"] = True
        except Exception as ex:  # beklenmeyen hata da kullanıcıya iletilsin
            out["errors"].append(str(ex))
        self.result.emit(out)


class Converter(QObject):
    busyChanged = Signal()
    progressChanged = Signal()

    def __init__(self, ops, parent=None):
        super().__init__(parent)
        self._ops = ops
        self._queue = []
        self._job = None
        self._alive = set()
        self._progress, self._label, self._unknown = 0.0, "", False
        self._rate = Rate()
        self._icons = []
        self._last_current = ""
        self._mdb = QMimeDatabase()

    # ---- durum (JobCard bu özellikleri FileOps'takilerle aynı adlarla okur) ----
    busy = Property(bool, lambda s: s._job is not None, notify=busyChanged)
    progress = Property(float, lambda s: s._progress, notify=progressChanged)
    progressLabel = Property(str, lambda s: s._label, notify=progressChanged)
    indeterminate = Property(bool, lambda s: s._unknown, notify=progressChanged)

    def _title(self):
        if not self._job:
            return ""
        j = self._job
        if j.merge:
            t = tr("Birleştiriliyor: %1 dosya", len(j.paths))
        elif len(j.paths) > 1:
            t = tr("Dönüştürülüyor: %1/%2", j.index + 1, len(j.paths))
        else:
            t = tr("Dönüştürülüyor")
        return t + (tr(" (+%1 sırada)", len(self._queue)) if self._queue else "")

    jobTitle = Property(str, _title, notify=progressChanged)

    def _file_icon_for(self, path):
        name = os.path.basename(path.rstrip("/"))
        mt = self._mdb.mimeTypeForFile(name, QMimeDatabase.MatchMode.MatchExtension)
        return file_icon(mt, name)

    def _job_info(self):
        j = self._job
        if not j:
            return {}
        src_dir = os.path.dirname(j.paths[0].rstrip("/")) if j.paths else ""
        src_icon = (self._ops.info(src_dir).get("icon") or special_icon(src_dir)) if src_dir else ""
        dst_dir = j.dest or src_dir
        dst_icon = (self._ops.info(dst_dir).get("icon") or special_icon(dst_dir)) if dst_dir else ""
        icons = list(self._icons)
        if not icons and j.paths:
            idx = max(0, min(j.index, len(j.paths) - 1))
            icons = [self._file_icon_for(j.paths[idx])]
        ext = convert.F.out_ext(j.fmt or "pdf")
        return {
            "kind": "merge" if j.merge else "convert",
            "srcDir": src_dir,
            "srcIcon": src_icon,
            "dstDir": dst_dir,
            "dstIcon": dst_icon,
            "files": len(j.paths),
            "filesDone": j.index,
            "bytes": 0,
            "bytesDone": 0,
            "sizeText": "",
            "speedText": "",
            "etaText": "" if self._unknown else fmt_eta(self._rate.eta),
            "icons": icons,
            "targetIcon": self._file_icon_for(f"x.{ext}"),
        }

    jobInfo = Property("QVariantMap", _job_info, notify=progressChanged)

    # ---- QML ----
    @Slot("QVariantList", result="QVariantMap")
    def info(self, paths):
        return convert.info(list(paths))

    @Slot("QVariantList", str, "QVariantMap")
    def convert(self, paths, fmt, opts):
        paths = [p for p in paths if fmt in convert.F.targets(p)]
        if paths:
            dest = (opts or {}).get("dest") or None
            self._enqueue(_ConvertJob(list(paths), fmt, dict(opts or {}), dest, False))

    @Slot("QVariantList", "QVariantMap")
    def merge(self, paths, opts):
        if convert.F.merge_kind(list(paths)):
            self._enqueue(_ConvertJob(list(paths), "pdf", {}, (opts or {}).get("dest") or None, True))

    @Slot()
    def cancel(self):
        if self._job:
            self._job.cancelled = True
        self._queue.clear()
        self.progressChanged.emit()

    # ---- kuyruk ----
    def _enqueue(self, job):
        self._queue.append(job)
        if not self._job:
            self._next()
        else:
            self.progressChanged.emit()

    def _next(self):
        if not self._queue:
            self._job = None
            self.busyChanged.emit()
            self.progressChanged.emit()
            return
        job = self._job = self._queue.pop(0)
        self._progress, self._label, self._unknown = 0.0, "", False
        self._rate = Rate()
        self._icons = []
        self._last_current = ""
        job.progress.connect(self._on_progress)
        job.result.connect(self._on_result)
        self._alive.add(job)
        job.finished.connect(lambda: self._alive.discard(job))
        self.busyChanged.emit()
        self.progressChanged.emit()
        job.start()

    def _on_progress(self, frac, label, unknown):
        self._progress, self._label, self._unknown = frac, label, unknown
        j = self._job
        if j and j.paths:
            if not unknown:
                self._rate.update(frac * len(j.paths), len(j.paths), time.monotonic())
            idx = max(0, min(j.index, len(j.paths) - 1))
            cur = j.paths[idx]
            if cur and cur != self._last_current:
                self._last_current = cur
                ic = self._file_icon_for(cur)
                self._icons = [ic] + [x for x in self._icons if x != ic][:2]
        self.progressChanged.emit()

    def _on_result(self, out):
        made, errors = out["made"], out["errors"]
        ops = self._ops
        if made:
            ops.push_created(made, tr("birleştirmeyi") if self._job.merge else tr("dönüştürmeyi"), "convert")
            if len(made) == 1:
                ops.revealed.emit(os.path.dirname(made[0]), os.path.basename(made[0]))
                ops.notify.emit(tr("“%1” oluşturuldu", os.path.basename(made[0])), True)
            else:
                ops.notify.emit(tr("%1 dosya dönüştürüldü", len(made)), True)
            for d in {os.path.dirname(m) for m in made}:
                ops.changed.emit(d)
        if out["cancelled"]:
            ops.notify.emit(tr("Dönüştürme durduruldu"), False)
        if errors:
            more = trn(" (+%n hata daha)", len(errors) - 1) if len(errors) > 1 else ""
            ops.failed.emit(errors[0] + more)
        self._next()
