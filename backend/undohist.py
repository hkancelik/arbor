"""Geri alma geçmişi: kayıtları imzalar, geri almadan önce doğrular, diske yazar, geçmiş penceresini besler.

FileOps'un `_undo` listesini (eskiden yeniye) sahiplenmez, yalnızca onun üzerinde çalışır. Güvenlik kuralları:
  * Geri alma, işlemin bittiği andaki imzayla (undolog.stamp) uyuşmayan öğeye dokunmaz; atlananlar ve nedenleri
    kullanıcıya bildirilir.
  * Kayıtlar yalnızca kendi yarattığı/taşıdığı yollar üzerinde işlem yapar; silme yalnızca çöpe taşımadır,
    çöpten geri yükleme de çöp kaydının (.trashinfo) özgün yolu doğrulamasına bağlıdır.
  * Geçmiş penceresinden geri alma en yeniden başlayıp seçili kayda kadar sırayla gider; bir adımda öğe
    atlanırsa ya da araya başka bir işlem girerse zincir durur (araya kayıt atlayarak geri alma yoktur).
"""
import os
import subprocess
import time
from urllib.parse import unquote

from PySide6.QtCore import QObject, QTimer

from . import undolog
from .i18n import tr, tr_dyn, tr_noop, trn
from .undolog import PERSIST_TYPES, check, safe_path, stamp
from .util import fmt_time

FLUSH_MS = 2000

KINDS = {
    "copy": tr_noop("Kopyalama"), "move": tr_noop("Taşıma"), "trash": tr_noop("Çöpe taşıma"),
    "rename": tr_noop("Yeniden adlandırma"), "batchrename": tr_noop("Toplu adlandırma"),
    "compress": tr_noop("Sıkıştırma"), "extract": tr_noop("Arşivi açma"), "duplicate": tr_noop("Çoğaltma"),
    "link": tr_noop("Bağlantı oluşturma"), "convert": tr_noop("Dönüştürme"),
    "newfolder": tr_noop("Yeni klasör"), "newfile": tr_noop("Yeni dosya"),
    "exif": tr_noop("Fotoğraf bilgisi"), "wallpaper": tr_noop("Duvar kâğıdı"),
}
REASONS = {
    "missing": tr_noop("artık yok"),
    "changed": tr_noop("sonradan değişmiş"),
    "nosig": tr_noop("doğrulama bilgisi yok"),
    "unsafe": tr_noop("güvenli olmayan yol"),
    "occupied": tr_noop("özgün adda başka bir öğe var"),
    "trash": tr_noop("çöp kaydı uyuşmuyor"),
    "gone": tr_noop("çöpte bulunamadı"),
    "failed": tr_noop("çöpe taşınamadı"),
    "backup": tr_noop("yedek bulunamadı"),
}


def _plural_items(n):
    return trn("%n öğe", n)


def _trash_original(trashed):
    """Çöpteki öğenin .trashinfo dosyasında yazan özgün yol; çöp düzeni geçerli değilse ya da kayıt yoksa None."""
    files = os.path.dirname(trashed)
    base = os.path.dirname(files)
    if os.path.basename(files) != "files":
        return None
    name = os.path.basename(base)
    if name == "Trash":
        topdir = None
    elif name.startswith(".Trash-"):
        topdir = os.path.dirname(base)
    elif os.path.basename(os.path.dirname(base)) == ".Trash":
        topdir = os.path.dirname(os.path.dirname(base))
    else:
        return None
    try:
        with open(os.path.join(base, "info", os.path.basename(trashed) + ".trashinfo"), encoding="utf-8") as fh:
            raw = next((unquote(line[5:].strip()) for line in fh if line.startswith("Path=")), None)
    except OSError:
        return None
    if not raw:
        return None
    if not os.path.isabs(raw):
        if topdir is None:
            return None
        raw = os.path.join(topdir, raw)
    return os.path.normpath(raw)


class UndoHistory(QObject):
    def __init__(self, ops):
        super().__init__(ops)
        self.ops = ops
        self._file = None
        self._dirty = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(FLUSH_MS)
        self._timer.timeout.connect(self.flush)
        self._until = None          # zincirle geri alma: bu kayıt geri alınınca biter
        self._expect = 0            # zincirde sıradaki adımdan önce listede kalması gereken kayıt sayısı
        self._notice = ""           # eşzamansız taşıma bitince gösterilecek "atlandı" iletisi
        ops.busyChanged.connect(self._resume)

    # ---- kayıt ----
    @staticmethod
    def _items(rec):
        """Kaydın imzalanacak yolları ve gösterilecek adları: (imzalanacaklar, adlar)."""
        t = rec["type"]
        if t in ("copy", "create"):
            paths = list(rec["paths"])
            return paths, [os.path.basename(p) for p in paths]
        if t == "rename":
            return [rec["from"]], [os.path.basename(rec["to"]), os.path.basename(rec["from"])]
        pairs = rec.get("pairs") or []
        if t == "trash":                 # (özgün, çöpteki)
            return [b for _a, b in pairs], [os.path.basename(a) for a, _b in pairs]
        if t in ("move", "batch", "exif"):   # (şimdiki yer, özgün) / (dosya, yedek)
            return [a for a, _b in pairs], [os.path.basename(a) for a, _b in pairs]
        return [], []

    def prepare(self, rec):
        """Yeni kayda zaman, tür, sayı, adlar ve doğrulama imzalarını ekler (işlem bittiği anda çağrılır)."""
        rec.setdefault("ts", time.time())
        rec.setdefault("op", "batchrename" if rec["type"] == "batch" else rec["type"])
        if rec["type"] == "callback":
            rec.setdefault("n", 1)
            rec.setdefault("names", [])
            return
        paths, names = self._items(rec)
        if "sigs" not in rec:
            rec["sigs"] = {p: s for p, s in ((p, stamp(p)) for p in paths) if s}
        rec["n"] = len(paths)
        rec["names"] = names[:3] if rec["type"] != "rename" else names

    # ---- kalıcılık ----
    def enable(self, path=None):
        """Geçmişi diske yazmaya başlar ve önceki oturumlardan kalanı (varsa) yükler."""
        self._file = path or undolog.default_file()
        loaded = undolog.load(self._file)
        ops = self.ops
        if loaded:
            ops._undo[:0] = loaded
            del ops._undo[:-undolog.MAX_RECORDS]
            ops.undoChanged.emit()

    def changed(self):
        self._dirty = True
        if self._file and not self._timer.isActive():
            self._timer.start()

    def flush(self):
        self._timer.stop()
        if self._file and self._dirty:
            if undolog.save(self._file, self.ops._undo):
                self._dirty = False

    def clear(self):
        self._until = None
        self.ops._undo.clear()
        self.ops.undoChanged.emit()
        self.changed()

    # ---- geçmiş penceresi ----
    def rows(self):
        out = []
        undo = self.ops._undo
        for i in range(len(undo) - 1, -1, -1):
            rec = undo[i]
            names, n = rec.get("names") or [], rec.get("n", 1)
            if rec["type"] == "rename" and len(names) == 2:
                desc = tr("%1 → %2", names[0], names[1])
            else:
                desc = ", ".join(names[:3])
                if n > len(names[:3]) and names:
                    desc += trn(" (+%n daha)", n - len(names[:3]))
            kind = KINDS.get(rec.get("op"))
            out.append({"index": i, "ts": rec.get("ts", 0), "when": fmt_time(rec.get("ts", 0)),
                        "kind": tr_dyn(kind) if kind else tr("Diğer işlem"), "count": n,
                        "desc": desc or rec.get("text", ""), "saved": rec["type"] in PERSIST_TYPES})
        return out

    def undo_to(self, index):
        ops = self.ops
        if not 0 <= index < len(ops._undo) or self._until is not None:
            return
        self._until = ops._undo[index]
        self._expect = len(ops._undo)
        self._step()

    def _step(self):
        ops = self.ops
        while self._until is not None:
            if ops.busy:
                return                  # taşıma bitince busyChanged → _resume devam ettirir
            if len(ops._undo) != self._expect or not any(r is self._until for r in ops._undo):
                self._until = None      # araya başka bir işlem girdi: zinciri bırak
                return
            rec, clean = self.undo_one()
            self._expect = len(ops._undo)
            if rec is self._until or not clean:
                self._until = None

    def _resume(self):
        if self.ops.busy:
            return
        if self._notice:
            msg, self._notice = self._notice, ""
            self.ops.notify.emit(msg, False)
        if self._until is not None:
            self._step()

    # ---- geri alma ----
    def undo_one(self):
        """En yeni kaydı doğrulayıp geri alır. (kayıt, tamamı yapıldı mı) döndürür; kayıt her durumda listeden çıkar."""
        ops = self.ops
        rec = ops._undo.pop()
        ops.undoChanged.emit()
        self.changed()
        skipped, did, ok_msg, queued = [], 0, "", False
        try:
            skipped, did, ok_msg, queued = self._run(rec)
        except (OSError, subprocess.SubprocessError) as ex:
            ops.failed.emit(tr("Geri alınamadı: %1", getattr(ex, "strerror", None) or ex))
            return rec, False
        if skipped:
            parts = []
            if did and not queued:
                parts.append(tr("%1 geri alındı", _plural_items(did)))
            parts.append(tr("%1 atlandı", _plural_items(len(skipped))))
            name, why = skipped[0]
            msg = "; ".join(parts) + tr(": “%1” %2", name, tr_dyn(REASONS.get(why, why)))
            if len(skipped) > 1:
                msg += trn(" (+%n öğe daha)", len(skipped) - 1)
            if queued:
                self._notice = msg      # taşıma işi kendi iletisini verir; bu ondan sonra gösterilir
            else:
                ops.notify.emit(msg, False)
        elif ok_msg:
            ops.notify.emit(ok_msg, False)
        return rec, not skipped

    def _run(self, rec):
        """Kaydın türüne göre doğrular ve uygular: (atlananlar [(ad, neden)], yapılan, başarı iletisi, iş kuyruğa alındı mı)."""
        from . import ops as O
        ops, t = self.ops, rec["type"]
        sigs = rec.get("sigs") or {}
        skipped, did = [], 0

        def skip(path, why):
            skipped.append((os.path.basename(path.rstrip("/")) or path, why))

        def verify(path, same_dir_as=None):
            if not safe_path(path) or (same_dir_as and os.path.dirname(path) != os.path.dirname(same_dir_as)):
                skip(path, "unsafe")
                return False
            why = check(path, sigs.get(path))
            if why:
                skip(path, why)
                return False
            return True

        if t == "callback":
            fn = rec.get("fn")
            if fn is None:
                return [(rec.get("text", ""), "nosig")], 0, "", False
            fn()
            return [], 1, tr("Geri alındı"), False
        if t in ("copy", "create"):
            for p in rec["paths"]:
                if not verify(p):
                    continue
                if O.QFile(p).moveToTrash():
                    did += 1
                else:
                    skip(p, "failed")
            return skipped, did, tr("Geri alındı, oluşturulanlar çöpe taşındı"), False
        if t == "move":
            ok = []
            for cur, orig in rec["pairs"]:
                if not safe_path(orig):
                    skip(cur, "unsafe")
                elif verify(cur):
                    ok.append((cur, orig))
            if ok:
                ops._enqueue(O._Job("movepairs", [], pairs=ok))
            return skipped, len(ok), "", bool(ok)
        if t == "trash":
            for orig, trashed in rec["pairs"]:
                if not (safe_path(orig) and safe_path(trashed)):
                    skip(orig, "unsafe")
                    continue
                if _trash_original(trashed) != os.path.normpath(orig):
                    skip(orig, "gone" if not os.path.lexists(trashed) else "trash")
                    continue
                why = check(trashed, sigs.get(trashed))
                if why:
                    skip(orig, "gone" if why == "missing" else why)
                    continue
                try:
                    ops._restore_trashed(trashed, orig)
                    did += 1
                except OSError as ex:
                    skipped.append((os.path.basename(orig), ex.strerror or str(ex)))
            return skipped, did, tr("%1 geri yüklendi", _plural_items(did)), False
        if t == "rename":
            src, dst = rec["from"], rec["to"]
            if verify(src, same_dir_as=dst):
                if os.path.lexists(dst):
                    skip(dst, "occupied")
                else:
                    os.rename(src, dst)
                    did = 1
            return skipped, did, tr("Ad geri alındı"), False
        if t == "batch":
            ok = [(cur, orig) for cur, orig in rec["pairs"]
                  if safe_path(orig) and verify(cur, same_dir_as=orig)]
            curs = {c for c, _o in ok}
            final = []
            for cur, orig in ok:
                if os.path.lexists(orig) and orig not in curs:
                    skip(orig, "occupied")
                else:
                    final.append((cur, orig))
            temps = []
            for i, (cur, orig) in enumerate(final):
                tmp = os.path.join(os.path.dirname(cur), f".arbor-ad-geri-{i}")
                os.rename(cur, tmp)
                temps.append((tmp, orig))
            for tmp, orig in temps:
                os.rename(tmp, orig)
            return skipped, len(final), tr("Adlar geri alındı"), False
        if t == "exif":
            from . import photoexif
            root = os.path.realpath(photoexif.BACKUP_DIR)
            for path, bak in rec["pairs"]:
                if not os.path.realpath(bak).startswith(root + os.sep) or not os.path.isfile(bak):
                    skip(path, "backup")
                    continue
                if not verify(path):
                    continue
                err = photoexif.restore(path, bak)
                if err:
                    skipped.append((os.path.basename(path), err))
                else:
                    did += 1
                    ops.infoChanged.emit(path)
            return skipped, did, tr("Geri alındı"), False
        return [(rec.get("text", ""), "nosig")], 0, "", False
