"""Dosya işlemlerinin QML'e açılan yüzü: FileOps.

Bu modül bir cephedir (facade): QML slotları, özellikler, sinyaller, pano, geri alma kayıtları ve bildirimler
burada; işin kendisi alt modüllerdedir:

    ops_jobs.py     _Job (arka plan işi), _JobQueue (sıra + ilerleme), _RemoteJob, _SizeJob
    ops_file.py     kopyala / taşı / çoğalt / sil adımları, çöp, sembolik bağ, toplu adlandırma
    ops_archive.py  sıkıştırma, arşiv açma, gezme önbelleği
    ops_paths.py    dosya bilgisi, yol kırıntıları, yol tamamlama

`from backend.ops import FileOps` ve bu modülden okunan adlar (`_Job`, `QFile`, `TRASH_FILES`, `ARCHIVE_RE`…)
bölünmeden öncekiyle aynıdır."""
import os
import re
import shutil
import stat
import threading
import weakref

from PySide6.QtCore import (QFile, QMimeData, QMimeDatabase, QObject, QProcess, QStorageInfo,
                            QUrl, Property, Signal, Slot)
from PySide6.QtGui import QDesktopServices, QGuiApplication

from . import util
from .util import (HOME, LINK_ICON, is_sensitive, open_regular, TRASH_FILES, display_name, fmt_size,
                   remote_root, special_icon, unique_path)
from .i18n import tr, tr_dyn, trn
from . import undolog
from .undohist import UndoHistory
from .ops_archive import (ARCHIVE_CACHE, ARCHIVE_RE, _bsdtar_total, archive_cache_target, compress_target,
                          is_archive, prune_archive_cache)
from .ops_file import (Cancelled, _inside, _is_dir, _same_device, apply_chmod, batch_names, link_name, make_links,
                       rename_in_two_phases, restore_trashed, trash_contents, trash_paths, trashinfo_original)
from .ops_jobs import _Job, _JobQueue, _plural_items, _RemoteJob, _SizeJob
from .ops_paths import PROGRAM_MIMES, SCRIPT_MIMES, complete_path, crumbs, file_info, program_kind, subdirs

# Başka modüllerin ve testlerin bu modülden okuduğu adlar (undohist: O.QFile, O._Job; archivelist: _Job;
# testler: O.TRASH_FILES): bölünmeden sonra da buradan erişilir
__all__ = ["FileOps", "Cancelled", "ARCHIVE_RE", "TRASH_FILES", "QFile", "_Job", "_RemoteJob", "_SizeJob",
           "_bsdtar_total", "_same_device", "_is_dir", "_inside", "_plural_items"]


class FileOps(_JobQueue, QObject):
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
        self._init_queue()
        self._undo = []
        self._hist = UndoHistory(self)      # imza, doğrulama, kalıcılık ve geçmiş penceresi (undohist.py)
        self._exifDone.connect(self._exif_finished)
        self._size_jobs = {}
        self._pending = {}
        self._pending_id = 0
        self._pending_paste = None
        self._mdb = QMimeDatabase()
        QGuiApplication.clipboard().dataChanged.connect(self.clipboardChanged)

    # ---- durum ----
    busy = Property(bool, lambda s: s._job is not None, notify=busyChanged)
    # Arbor'un kendi simgelerinin dosya yolları (Theme.icon'a verilir; URL değil, düz yol)
    linkIcon = Property(str, lambda s: LINK_ICON, constant=True)
    progress = Property(float, lambda s: s._progress, notify=progressChanged)
    progressLabel = Property(str, lambda s: s._label, notify=progressChanged)

    jobTitle = Property(str, lambda s: s._job_title(), notify=busyChanged)
    jobInfo = Property("QVariantMap", lambda s: s._job_info(), notify=progressChanged)
    canUndo = Property(bool, lambda s: bool(s._undo), notify=undoChanged)
    undoText = Property(str, lambda s: s._undo[-1]["text"] if s._undo else "", notify=undoChanged)

    # ---- iş kuyruğu (sıra, ilerleme ve iş kartı bilgisi ops_jobs._JobQueue'da) ----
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
        self._cancel_jobs()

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
            if _inside(parent, TRASH_FILES) or util.is_trash_dir(parent):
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

    _link_name = staticmethod(link_name)

    def _make_links(self, pairs):
        """pairs: [(kaynak, hedef klasör, ad)]. Mutlak hedefli sembolik bağlar; geri alma kaydı ve seçim."""
        made, errors = make_links(pairs)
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
        done, errors = trash_paths(paths)
        if done:
            self._push_undo({"type": "trash", "pairs": done,
                             "text": tr("%1 çöpe taşımayı", _plural_items(len(done)))})
            self.notify.emit(tr("%1 çöpe taşındı", _plural_items(len(done))), True)
        if errors:
            self.failed.emit(tr("“%1” çöpe taşınamadı. Kalıcı silmek için Shift+Delete kullanın.", errors[0]))

    def _restore_trashed(self, trashed, orig):
        return restore_trashed(trashed, orig)

    @Slot(str, result=bool)
    def isTrash(self, path):
        return util.is_trash_dir(path)

    @Slot("QVariantList")
    def restoreFromTrash(self, paths):
        n = 0
        for p in paths:
            try:
                orig = trashinfo_original(p)
                if orig:
                    self._restore_trashed(p, orig)
                    n += 1
            except OSError as ex:
                self.failed.emit(f"{os.path.basename(p)}: {ex.strerror or ex}")
        if n:
            self.notify.emit(tr("%1 geri yüklendi", _plural_items(n)), False)

    # ---- toplu yeniden adlandırma ----
    _batch_names = staticmethod(batch_names)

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
        err = rename_in_two_phases(moves)
        if err:
            return err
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

    @Slot(result="QVariantList")
    def folderGlyphs(self):
        from .foldericons import EMBLEM_LABELS
        return [{"name": k, "label": tr_dyn(v)} for k, v in EMBLEM_LABELS.items()]

    @Slot("QVariantList", str)
    def setFolderGlyph(self, paths, glyph):
        from .foldericons import set_folder_glyph
        done = []
        for p in paths:
            if not os.path.isdir(p):
                continue
            try:
                set_folder_glyph(p, glyph)
                done.append(p)
            except OSError as ex:
                self.failed.emit(tr("%1: işaret kaydedilemedi (%2)", os.path.basename(p), ex.strerror or ex))
        if done:
            self.itemsChanged.emit(done)

    @Slot(str, result=str)
    def folderGlyphOf(self, path):
        from .foldericons import folder_glyph
        return folder_glyph(path)

    @Slot(str, result=bool)
    def isArchive(self, path):
        return is_archive(path)

    @Slot("QVariantList", str)
    def compress(self, paths, fmt):
        if not paths:
            return
        parent, target = compress_target(list(paths), fmt)
        self._enqueue(_Job("compress", list(paths), parent, decisions={"format": fmt, "target": target}))

    ARCHIVE_CACHE = ARCHIVE_CACHE

    @Slot(str)
    def browseArchive(self, path):
        """Arşivi klasör gibi gez: önbelleğe (salt okunur) açılır, yan yana açılan kopya yeniden kullanılır."""
        if not self.isArchive(path):
            return
        root = self.ARCHIVE_CACHE
        os.makedirs(root, exist_ok=True)
        slot, target = archive_cache_target(path, root)
        if os.path.isdir(target):
            self.archiveReady.emit(target)
            return
        prune_archive_cache(root)
        os.makedirs(slot, exist_ok=True)
        self._enqueue(_Job("extract", [path], slot, decisions={"mount": target}))

    @Slot("QVariantList")
    def extractHere(self, paths):
        for p in paths:
            if self.isArchive(p):
                self._enqueue(_Job("extract", [p], os.path.dirname(p)))

    @Slot()
    def emptyTrash(self):
        targets = trash_contents()
        if targets:
            self._enqueue(_Job("delete", targets))

    @Slot(result=int)
    def trashCount(self):
        total = 0
        for d in util.all_trash_files_dirs():
            try:
                total += len(os.listdir(d))
            except OSError:
                pass
        return total

    def _finish_chmod(self, undo_pairs, top_paths, errors):
        if undo_pairs:
            saved = list(undo_pairs)
            tops = list(top_paths)
            self_ref = weakref.ref(self)

            def undo_fn():
                restored, undo_errors = [], []
                for p, old in reversed(saved):
                    if os.path.islink(p) or not os.path.lexists(p):
                        continue
                    try:
                        os.chmod(p, old)
                        restored.append(p)
                    except OSError as ex:
                        undo_errors.append(f"{os.path.basename(p.rstrip('/')) or p}: {ex.strerror or ex}")
                ops = self_ref()
                if ops is not None:
                    ops.itemsChanged.emit(list(reversed(restored)))
                    for p in tops:
                        ops.infoChanged.emit(p)
                    if undo_errors:
                        more = trn(" (+%n hata daha)", len(undo_errors) - 1) if len(undo_errors) > 1 else ""
                        ops.failed.emit(undo_errors[0] + more)

            self.push_callback_undo(undo_fn, tr("izin değişikliğini"), "chmod")
            self.itemsChanged.emit(tops)
            for p in tops:
                self.infoChanged.emit(p)
            self.notify.emit(tr("İzinler güncellendi"), True)
        if errors:
            more = trn(" (+%n hata daha)", len(errors) - 1) if len(errors) > 1 else ""
            self.failed.emit(errors[0] + more)
        return bool(undo_pairs) and not errors

    @Slot("QVariantList", int, bool, result=bool)
    def setPermissions(self, paths, mode, recursive=False):
        norm = list(dict.fromkeys(os.path.abspath(p) for p in (paths or []) if isinstance(p, str) and p))
        if not norm:
            return False
        changed, errors = apply_chmod(norm, int(mode), bool(recursive))
        return self._finish_chmod([(p, old) for p, old, _new in changed], norm, errors)

    @Slot("QVariantList", result=bool)
    def toggleExecutable(self, paths):
        files = []
        for p in dict.fromkeys(os.path.abspath(x) for x in (paths or []) if isinstance(x, str) and x):
            if os.path.isfile(p) and not os.path.islink(p):
                files.append(p)
        if not files:
            return False
        modes, errors = [], []
        for p in files:
            try:
                modes.append((p, stat.S_IMODE(os.lstat(p).st_mode)))
            except OSError as ex:
                errors.append(f"{os.path.basename(p.rstrip('/')) or p}: {ex.strerror or ex}")
        if not modes:
            return self._finish_chmod([], [], errors)
        all_exec = all(m & 0o111 for _p, m in modes)
        changed = []
        for p, old_mode in modes:
            new_mode = (old_mode & ~0o111) if all_exec else (old_mode | ((old_mode & 0o444) >> 2 or 0o100))
            if new_mode != old_mode:
                try:
                    os.chmod(p, new_mode)
                    changed.append((p, old_mode))
                except OSError as ex:
                    errors.append(f"{os.path.basename(p.rstrip('/')) or p}: {ex.strerror or ex}")
        return self._finish_chmod(changed, [p for p, _ in changed], errors)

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
            self._pending_paste = (dest, list(paths), bool(cut))
            self.pasteConfirm.emit(dest, paths, cut)
            return
        self._pending_paste = None
        self._paste(dest, paths, cut)

    def _is_remote_dest(self, dest):
        from .util import CLOUD_ROOT
        return dest.startswith(CLOUD_ROOT + "/") or remote_root(dest) is not None

    @Slot(str)
    def pasteConfirmed(self, dest):
        pending = self._pending_paste
        if not pending or pending[0] != dest:
            return
        self._pending_paste = None
        _, paths, cut = pending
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
        if util.is_trash_dir(dest) or os.path.abspath(dest) == os.path.abspath(TRASH_FILES):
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

    PROGRAM_MIMES = PROGRAM_MIMES
    SCRIPT_MIMES = SCRIPT_MIMES

    def _program_kind(self, path):
        return program_kind(path, self._mdb)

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
        return crumbs(path)

    @Slot(str, bool, result="QVariantList")
    def subdirs(self, path, hidden):
        return subdirs(path, hidden)

    @Slot(str, result=str)
    def complete(self, text):
        return complete_path(text)

    @Slot(str, result="QVariantMap")
    def info(self, path):
        return file_info(path, self._mdb)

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
        from .places import ios_volume_for_path
        ios = ios_volume_for_path(path)
        if ios:
            total, free = ios
            return {"name": "iPhone", "total": fmt_size(total), "free": fmt_size(free),
                    "used": (total - free) / total if total else 0}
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
