"""Geri alma geçmişi (backend/undohist.py) birim testleri: çöp kaydı çözümleme, imzalama, zincir, diske yazma.

    python3 -m unittest tests.test_undohist -v

FileOps yerine sahte bir `ops` kullanılır: undohist'in ops'tan beklediği sözleşme (liste, sinyaller, `_enqueue`,
`_restore_trashed`) burada sabitlenir; ops.py bölünürken bu sözleşme bozulursa testler söyler. Uçtan uca
(gerçek FileOps ile) senaryolar tests/test_undolog.py'dedir. Yalnızca geçici klasörlerde çalışır.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QObject, Signal  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from backend import ops as O  # noqa: E402
from backend import undohist, undolog  # noqa: E402
from backend.undohist import UndoHistory, _trash_original  # noqa: E402

APP = QGuiApplication.instance() or QGuiApplication([])


def spin(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if cond():
            return True
        time.sleep(0.002)
    QCoreApplication.processEvents()
    return cond()


class FakeOps(QObject):
    """undohist'in FileOps'tan kullandığı yüzey; iş kuyruğu yerine gelen işleri biriktirir."""
    busyChanged = Signal()
    undoChanged = Signal()
    notify = Signal(str, bool)
    failed = Signal(str)
    infoChanged = Signal(str)

    def __init__(self):
        super().__init__()
        self._undo = []
        self.busy = False
        self.jobs, self.restored, self.notes, self.fails, self.undo_changes = [], [], [], [], 0
        self.restore_error = None
        self.notify.connect(lambda m, u: self.notes.append((m, u)))
        self.failed.connect(self.fails.append)
        self.undoChanged.connect(self._count)

    def _count(self):
        self.undo_changes += 1

    def _enqueue(self, job):
        self.jobs.append(job)
        self.busy = True
        self.busyChanged.emit()

    def finish_job(self):
        self.busy = False
        self.busyChanged.emit()

    def _restore_trashed(self, trashed, orig):
        if self.restore_error:
            raise self.restore_error
        os.rename(trashed, orig)
        self.restored.append((trashed, orig))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-undohist-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "ev")
        self.trash = os.path.join(self.home, ".local", "share", "Trash")
        for sub in ("files", "info"):
            os.makedirs(os.path.join(self.trash, sub))
        old = {k: os.environ.get(k) for k in ("HOME", "XDG_DATA_HOME")}
        os.environ["HOME"] = self.home
        os.environ["XDG_DATA_HOME"] = os.path.join(self.home, ".local", "share")

        def restore():
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.addCleanup(restore)
        self.dir = os.path.join(self.home, "klasor")
        os.makedirs(self.dir)
        self.ops = FakeOps()
        self.hist = UndoHistory(self.ops)

    def write(self, name, data="merhaba", base=None):
        p = os.path.join(base or self.dir, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(data)
        return p

    def push(self, rec):
        """FileOps._push_undo'nun yaptığı: hazırla, listeye ekle."""
        rec.setdefault("text", "x")
        self.hist.prepare(rec)
        self.ops._undo.append(rec)
        return rec

    def put_in_trash(self, name, original, data="çöp", info=True, raw_path=None, trash=None):
        """`original`den çöpe atılmış gibi files/ + info/ kaydı kurar; çöpteki yolu döndürür."""
        trash = trash or self.trash
        for sub in ("files", "info"):
            os.makedirs(os.path.join(trash, sub), exist_ok=True)
        trashed = self.write(name, data, base=os.path.join(trash, "files"))
        if info:
            with open(os.path.join(trash, "info", name + ".trashinfo"), "w", encoding="utf-8") as f:
                f.write("[Trash Info]\nPath=%s\nDeletionDate=2026-11-10T10:00:00\n"
                        % (quote(original) if raw_path is None else raw_path))
        return trashed


class TrashOriginalTests(Base):
    def test_home_trash_absolute_path(self):
        orig = os.path.join(self.dir, "rapor.txt")
        self.assertEqual(_trash_original(self.put_in_trash("rapor.txt", orig)), orig)

    def test_percent_encoded_turkish_and_spaces(self):
        orig = os.path.join(self.dir, "çalışma dosyası %20.txt")
        trashed = self.put_in_trash("c.txt", orig)
        with open(os.path.join(self.trash, "info", "c.txt.trashinfo"), encoding="utf-8") as f:
            self.assertNotIn(" ", f.read().split("Path=")[1].split("\n")[0])   # gerçekten kodlanmış
        self.assertEqual(_trash_original(trashed), orig)

    def test_path_is_normalized(self):
        trashed = self.put_in_trash("a.txt", "", raw_path=self.dir + "/alt/../a.txt")
        self.assertEqual(_trash_original(trashed), os.path.join(self.dir, "a.txt"))

    def test_missing_trashinfo(self):
        self.assertIsNone(_trash_original(self.put_in_trash("a.txt", "", info=False)))

    def test_trashinfo_without_path_line(self):
        trashed = self.put_in_trash("a.txt", "", info=False)
        with open(os.path.join(self.trash, "info", "a.txt.trashinfo"), "w") as f:
            f.write("[Trash Info]\nDeletionDate=2026-11-10T10:00:00\n")
        self.assertIsNone(_trash_original(trashed))

    def test_empty_path_value(self):
        self.assertIsNone(_trash_original(self.put_in_trash("a.txt", "", raw_path="")))

    def test_relative_path_refused_in_home_trash(self):
        # ev çöpünde göreli yol olmaz (topdir yok): saldırganın yazdığı kayıt başka yere çözülmesin
        self.assertIsNone(_trash_original(self.put_in_trash("a.txt", "", raw_path="belgeler/a.txt")))

    def test_topdir_trash_uid_relative_path(self):
        # takılı disk: $topdir/.Trash-1000/files/… içindeki göreli yol diskin köküne göre çözülür
        disk = os.path.join(self.tmp, "disk")
        trash = os.path.join(disk, ".Trash-1000")
        trashed = self.put_in_trash("a.txt", "", raw_path="belgeler/a.txt", trash=trash)
        self.assertEqual(_trash_original(trashed), os.path.join(disk, "belgeler", "a.txt"))

    def test_topdir_shared_trash_relative_path(self):
        # $topdir/.Trash/1000/files/… düzeni
        disk = os.path.join(self.tmp, "disk")
        trash = os.path.join(disk, ".Trash", "1000")
        trashed = self.put_in_trash("a.txt", "", raw_path="a.txt", trash=trash)
        self.assertEqual(_trash_original(trashed), os.path.join(disk, "a.txt"))

    def test_not_under_files_directory(self):
        # çöp düzeninde olmayan yol: info/ aranmaz bile
        p = self.write("a.txt", base=os.path.join(self.trash, "baska"))
        with open(os.path.join(self.trash, "info", "a.txt.trashinfo"), "w") as f:
            f.write("[Trash Info]\nPath=/etc/passwd\n")
        self.assertIsNone(_trash_original(p))

    def test_unknown_trash_directory_name(self):
        odd = os.path.join(self.tmp, "Cop")
        trashed = self.put_in_trash("a.txt", os.path.join(self.dir, "a.txt"), trash=odd)
        self.assertIsNone(_trash_original(trashed))

    def test_unreadable_info_is_none_not_crash(self):
        trashed = self.put_in_trash("a.txt", "", info=False)
        os.makedirs(os.path.join(self.trash, "info", "a.txt.trashinfo"))   # dosya yerine klasör
        self.assertIsNone(_trash_original(trashed))


class StampCheckTests(Base):
    """undohist'in dışa açtığı stamp/check (undolog'dan): geri almanın tek doğrulama kapısı."""

    def test_reexported_from_undolog(self):
        self.assertIs(undohist.stamp, undolog.stamp)
        self.assertIs(undohist.check, undolog.check)

    def test_unchanged(self):
        p = self.write("a.txt")
        self.assertEqual(undohist.check(p, undohist.stamp(p)), "")

    def test_changed_content(self):
        p = self.write("a.txt")
        sig = undohist.stamp(p)
        with open(p, "a") as f:
            f.write("ek")
        self.assertEqual(undohist.check(p, sig), "changed")

    def test_missing(self):
        p = self.write("a.txt")
        sig = undohist.stamp(p)
        os.remove(p)
        self.assertEqual(undohist.check(p, sig), "missing")
        self.assertIsNone(undohist.stamp(p))

    def test_nosig(self):
        p = self.write("a.txt")
        for bad in (None, "", [], 5):
            self.assertEqual(undohist.check(p, bad), "nosig")

    def test_different_inode_same_size_and_mtime(self):
        # yerine aynı boyutta, aynı zamanlı başka bir dosya konmuş: inode ele verir.
        # Eskisi açık tutulur ki dosya sistemi inode numarasını yeni dosyaya geri vermesin (tmpfs/ext4 verir)
        p = self.write("a.txt", "abc")
        sig = undohist.stamp(p)
        keep = os.path.join(self.dir, "eski")
        os.rename(p, keep)
        self.write("a.txt", "xyz")
        os.utime(p, ns=(sig["mtime"], sig["mtime"]))
        now = undohist.stamp(p)
        self.assertEqual((now["size"], now["mtime"]), (sig["size"], sig["mtime"]))
        self.assertNotEqual(now["ino"], sig["ino"])
        self.assertEqual(undohist.check(p, sig), "changed")

    def test_file_replaced_by_folder(self):
        p = self.write("a")
        sig = undohist.stamp(p)
        os.remove(p)
        os.makedirs(p)
        self.assertEqual(undohist.check(p, sig), "changed")

    def test_symlink_is_not_followed(self):
        target = self.write("hedef.txt")
        link = os.path.join(self.dir, "bag")
        os.symlink(target, link)
        sig = undohist.stamp(link)
        self.assertEqual(sig["t"], "l")
        self.assertEqual(sig["link"], target)
        with open(target, "a") as f:        # hedef değişse de bağın imzası aynı kalır
            f.write("ek")
        self.assertEqual(undohist.check(link, sig), "")
        os.remove(link)
        os.symlink(self.write("baska.txt"), link)
        self.assertEqual(undohist.check(link, sig), "changed")


class PrepareTests(Base):
    def test_create_gets_signature_count_and_names(self):
        paths = [self.write("a%d.txt" % i) for i in range(5)]
        rec = {"type": "create", "paths": paths}
        before = time.time()
        self.hist.prepare(rec)
        self.assertEqual(rec["op"], "create")
        self.assertEqual(rec["n"], 5)
        self.assertEqual(rec["names"], ["a0.txt", "a1.txt", "a2.txt"])       # en çok üç ad
        self.assertEqual(set(rec["sigs"]), set(paths))
        self.assertGreaterEqual(rec["ts"], before)

    def test_missing_paths_get_no_signature(self):
        p, gone = self.write("a.txt"), os.path.join(self.dir, "yok.txt")
        rec = {"type": "copy", "paths": [p, gone]}
        self.hist.prepare(rec)
        self.assertEqual(list(rec["sigs"]), [p])
        self.assertEqual(rec["n"], 2)

    def test_rename_signs_new_name_and_keeps_both_names(self):
        new = self.write("yeni.txt")
        rec = {"type": "rename", "from": new, "to": os.path.join(self.dir, "eski.txt")}
        self.hist.prepare(rec)
        self.assertEqual(list(rec["sigs"]), [new])
        self.assertEqual(rec["names"], ["eski.txt", "yeni.txt"])
        self.assertEqual(rec["n"], 1)

    def test_trash_signs_trashed_copy_and_names_original(self):
        orig = os.path.join(self.dir, "a.txt")
        trashed = self.put_in_trash("a.txt", orig)
        rec = {"type": "trash", "pairs": [(orig, trashed)]}
        self.hist.prepare(rec)
        self.assertEqual(list(rec["sigs"]), [trashed])
        self.assertEqual(rec["names"], ["a.txt"])

    def test_move_signs_current_location(self):
        cur = self.write("hedef/a.txt")
        rec = {"type": "move", "pairs": [(cur, os.path.join(self.dir, "a.txt"))]}
        self.hist.prepare(rec)
        self.assertEqual(list(rec["sigs"]), [cur])

    def test_batch_op_is_batchrename(self):
        cur = self.write("b.txt")
        rec = {"type": "batch", "pairs": [(cur, os.path.join(self.dir, "a.txt"))]}
        self.hist.prepare(rec)
        self.assertEqual(rec["op"], "batchrename")

    def test_callback_has_no_signatures(self):
        rec = {"type": "callback", "fn": lambda: None}
        self.hist.prepare(rec)
        self.assertEqual((rec["n"], rec["names"]), (1, []))
        self.assertNotIn("sigs", rec)

    def test_existing_fields_are_kept(self):
        p = self.write("a.txt")
        rec = {"type": "create", "paths": [p], "ts": 123.0, "op": "newfolder", "sigs": {}}
        self.hist.prepare(rec)
        self.assertEqual((rec["ts"], rec["op"], rec["sigs"]), (123.0, "newfolder", {}))


class UndoOneTests(Base):
    def test_create_goes_to_trash(self):
        p = self.write("yeni.txt")
        self.push({"type": "create", "paths": [p]})
        rec, clean = self.hist.undo_one()
        self.assertTrue(clean)
        self.assertEqual(rec["type"], "create")
        self.assertFalse(os.path.exists(p))
        self.assertEqual(os.listdir(os.path.join(self.trash, "files")), ["yeni.txt"])   # silinmedi, çöpte
        self.assertEqual(self.ops._undo, [])
        self.assertEqual(len(self.ops.notes), 1)
        self.assertEqual(self.ops.fails, [])

    def test_changed_item_is_skipped_and_reported(self):
        p = self.write("yeni.txt")
        self.push({"type": "create", "paths": [p]})
        with open(p, "a") as f:
            f.write("kullanıcı düzenledi")
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        self.assertTrue(os.path.exists(p))
        self.assertEqual(self.ops._undo, [])            # kayıt her durumda listeden çıkar
        self.assertIn("yeni.txt", self.ops.notes[0][0])
        self.assertIn("sonradan değişmiş", self.ops.notes[0][0])

    def test_partial_undo_reports_both_counts(self):
        a, b = self.write("a.txt"), self.write("b.txt")
        self.push({"type": "copy", "paths": [a, b]})
        os.remove(b)
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        self.assertFalse(os.path.exists(a))
        msg = self.ops.notes[0][0]
        self.assertIn("1 öğe geri alındı", msg)
        self.assertIn("1 öğe atlandı", msg)
        self.assertIn("artık yok", msg)

    def test_record_without_signature_is_never_executed(self):
        p = self.write("a.txt")
        self.ops._undo.append({"type": "create", "paths": [p], "text": "x"})   # prepare'siz, imzasız kayıt
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        self.assertTrue(os.path.exists(p))
        self.assertIn("doğrulama bilgisi yok", self.ops.notes[0][0])

    def test_unsafe_path_is_refused(self):
        for bad in ("/", self.home, "goreli/yol", self.dir + "/../klasor/a.txt"):
            self.ops._undo.append({"type": "create", "paths": [bad], "sigs": {bad: {"t": "d"}}, "text": "x"})
            _rec, clean = self.hist.undo_one()
            self.assertFalse(clean, bad)
            self.assertIn("güvenli olmayan yol", self.ops.notes[-1][0])
        self.assertTrue(os.path.isdir(self.dir))

    def test_rename_back(self):
        new = self.write("yeni.txt")
        old = os.path.join(self.dir, "eski.txt")
        self.push({"type": "rename", "from": new, "to": old})
        _rec, clean = self.hist.undo_one()
        self.assertTrue(clean)
        self.assertEqual(os.listdir(self.dir), ["eski.txt"])

    def test_rename_never_overwrites(self):
        new = self.write("yeni.txt", "yeni")
        old = os.path.join(self.dir, "eski.txt")
        self.push({"type": "rename", "from": new, "to": old})
        self.write("eski.txt", "sonradan gelen")
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        with open(old) as f:
            self.assertEqual(f.read(), "sonradan gelen")
        self.assertIn("özgün adda başka bir öğe var", self.ops.notes[0][0])

    def test_rename_across_directories_is_unsafe(self):
        new = self.write("yeni.txt")
        self.push({"type": "rename", "from": new, "to": os.path.join(self.home, "eski.txt")})
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        self.assertTrue(os.path.exists(new))

    def test_batch_swap(self):
        # a↔b takası: geçici adlarla iki aşamada geri alınır, çakışma sayılmaz
        a, b = self.write("a.txt", "eski-b"), self.write("b.txt", "eski-a")
        self.push({"type": "batch", "pairs": [(a, b), (b, a)]})
        _rec, clean = self.hist.undo_one()
        self.assertTrue(clean)
        with open(a) as f:
            self.assertEqual(f.read(), "eski-a")
        with open(b) as f:
            self.assertEqual(f.read(), "eski-b")
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.txt", "b.txt"])    # geçici ad kalmadı

    def test_batch_skips_occupied_target(self):
        cur = self.write("yeni.txt")
        orig = os.path.join(self.dir, "eski.txt")
        self.push({"type": "batch", "pairs": [(cur, orig)]})
        self.write("eski.txt", "başkası")
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        self.assertTrue(os.path.exists(cur))

    def test_trash_restore_requires_matching_trashinfo(self):
        orig = os.path.join(self.dir, "a.txt")
        trashed = self.put_in_trash("a.txt", os.path.join(self.dir, "baska.txt"))
        self.push({"type": "trash", "pairs": [(orig, trashed)]})
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        self.assertEqual(self.ops.restored, [])
        self.assertIn("çöp kaydı uyuşmuyor", self.ops.notes[0][0])

    def test_trash_restore_ok(self):
        orig = os.path.join(self.dir, "a.txt")
        trashed = self.put_in_trash("a.txt", orig)
        self.push({"type": "trash", "pairs": [(orig, trashed)]})
        _rec, clean = self.hist.undo_one()
        self.assertTrue(clean)
        self.assertEqual(self.ops.restored, [(trashed, orig)])
        self.assertIn("1 öğe geri yüklendi", self.ops.notes[0][0])

    def test_trash_emptied_is_gone(self):
        orig = os.path.join(self.dir, "a.txt")
        trashed = self.put_in_trash("a.txt", orig)
        self.push({"type": "trash", "pairs": [(orig, trashed)]})
        os.remove(trashed)
        os.remove(os.path.join(self.trash, "info", "a.txt.trashinfo"))
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        self.assertIn("çöpte bulunamadı", self.ops.notes[0][0])

    def test_trash_content_swapped_is_changed(self):
        orig = os.path.join(self.dir, "a.txt")
        trashed = self.put_in_trash("a.txt", orig)
        self.push({"type": "trash", "pairs": [(orig, trashed)]})
        with open(trashed, "a") as f:
            f.write("değişti")
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        self.assertEqual(self.ops.restored, [])

    def test_trash_restore_error_is_reported_not_raised(self):
        orig = os.path.join(self.dir, "a.txt")
        trashed = self.put_in_trash("a.txt", orig)
        self.push({"type": "trash", "pairs": [(orig, trashed)]})
        self.ops.restore_error = PermissionError(13, "İzin verilmedi")
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        self.assertIn("İzin verilmedi", self.ops.notes[0][0])

    def test_move_is_queued_as_movepairs(self):
        cur = self.write("hedef/a.txt")
        orig = os.path.join(self.dir, "a.txt")
        self.push({"type": "move", "pairs": [(cur, orig)]})
        _rec, clean = self.hist.undo_one()
        self.assertTrue(clean)
        self.assertEqual(len(self.ops.jobs), 1)
        job = self.ops.jobs[0]
        self.assertIsInstance(job, O._Job)
        self.assertEqual(job.kind, "movepairs")
        self.assertEqual(job.pairs, [(cur, orig)])
        self.assertEqual(self.ops.notes, [])            # iletiyi taşıma işi verir

    def test_move_skip_notice_waits_for_job(self):
        a, b = self.write("hedef/a.txt"), self.write("hedef/b.txt")
        self.push({"type": "move", "pairs": [(a, os.path.join(self.dir, "a.txt")),
                                             (b, os.path.join(self.dir, "b.txt"))]})
        os.remove(b)
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        self.assertEqual(self.ops.jobs[0].pairs, [(a, os.path.join(self.dir, "a.txt"))])
        self.assertEqual(self.ops.notes, [])            # iş sürerken gösterilmez
        self.ops.finish_job()
        self.assertEqual(len(self.ops.notes), 1)
        self.assertIn("b.txt", self.ops.notes[0][0])

    def test_callback_runs_function(self):
        calls = []
        self.push({"type": "callback", "fn": lambda: calls.append(1)})
        _rec, clean = self.hist.undo_one()
        self.assertTrue(clean)
        self.assertEqual(calls, [1])

    def test_callback_without_function_is_skipped(self):
        self.push({"type": "callback", "fn": None, "text": "duvar kâğıdı"})
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)

    def test_callback_error_is_reported(self):
        def boom():
            raise OSError(5, "G/Ç hatası")
        self.push({"type": "callback", "fn": boom})
        rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        self.assertEqual(len(self.ops.fails), 1)
        self.assertIn("G/Ç hatası", self.ops.fails[0])
        self.assertEqual(self.ops._undo, [])

    def test_unknown_type_does_nothing(self):
        p = self.write("a.txt")
        self.ops._undo.append({"type": "sil-hepsini", "paths": [p], "text": "x"})
        _rec, clean = self.hist.undo_one()
        self.assertFalse(clean)
        self.assertTrue(os.path.exists(p))


class ChainTests(Base):
    def three(self):
        paths = [self.write("d%d.txt" % i) for i in range(3)]
        for p in paths:
            self.push({"type": "create", "paths": [p]})
        return paths

    def test_undo_to_goes_newest_first_down_to_selected(self):
        paths = self.three()
        self.hist.undo_to(1)
        self.assertEqual([os.path.exists(p) for p in paths], [True, False, False])
        self.assertEqual(len(self.ops._undo), 1)
        self.assertIsNone(self.hist._until)

    def test_undo_to_oldest_undoes_everything(self):
        paths = self.three()
        self.hist.undo_to(0)
        self.assertEqual([os.path.exists(p) for p in paths], [False, False, False])

    def test_invalid_index_does_nothing(self):
        paths = self.three()
        for bad in (-1, 3, 99):
            self.hist.undo_to(bad)
        self.assertTrue(all(os.path.exists(p) for p in paths))
        self.assertEqual(len(self.ops._undo), 3)

    def test_chain_stops_at_skipped_step(self):
        paths = self.three()
        with open(paths[1], "a") as f:      # ortadaki sonradan değişmiş
            f.write("x")
        self.hist.undo_to(0)
        # en yeni geri alındı, ortadaki atlandı ve zincir durdu: en eskiye dokunulmadı
        self.assertEqual([os.path.exists(p) for p in paths], [True, True, False])
        self.assertEqual(len(self.ops._undo), 1)
        self.assertIsNone(self.hist._until)

    def test_chain_waits_while_busy_then_resumes(self):
        a = self.write("a.txt")
        self.push({"type": "create", "paths": [a]})
        cur = self.write("hedef/b.txt")
        self.push({"type": "move", "pairs": [(cur, os.path.join(self.dir, "b.txt"))]})
        self.hist.undo_to(0)
        self.assertEqual(len(self.ops.jobs), 1)
        self.assertTrue(os.path.exists(a))              # taşıma bitmeden sıradaki adım başlamaz
        self.assertEqual(len(self.ops._undo), 1)
        self.ops.finish_job()
        self.assertFalse(os.path.exists(a))
        self.assertEqual(self.ops._undo, [])

    def test_chain_stops_when_foreign_operation_arrives(self):
        a = self.write("a.txt")
        self.push({"type": "create", "paths": [a]})
        cur = self.write("hedef/b.txt")
        self.push({"type": "move", "pairs": [(cur, os.path.join(self.dir, "b.txt"))]})
        self.hist.undo_to(0)
        # taşıma sürerken kullanıcı başka bir iş yaptı: listeye yabancı kayıt girdi
        c = self.write("c.txt")
        self.push({"type": "create", "paths": [c]})
        self.ops.finish_job()
        self.assertTrue(os.path.exists(a))
        self.assertTrue(os.path.exists(c))
        self.assertEqual(len(self.ops._undo), 2)
        self.assertIsNone(self.hist._until)

    def test_chain_stops_when_target_record_disappears(self):
        a = self.write("a.txt")
        self.push({"type": "create", "paths": [a]})
        cur = self.write("hedef/b.txt")
        self.push({"type": "move", "pairs": [(cur, os.path.join(self.dir, "b.txt"))]})
        self.hist.undo_to(0)
        # hedef kayıt yerine aynı sayıda başka kayıt: sayı tutsa da kimlik tutmaz
        self.ops._undo[0] = dict(self.ops._undo[0])
        self.ops.finish_job()
        self.assertTrue(os.path.exists(a))
        self.assertIsNone(self.hist._until)

    def test_second_chain_ignored_while_one_runs(self):
        a = self.write("a.txt")
        self.push({"type": "create", "paths": [a]})
        cur = self.write("hedef/b.txt")
        self.push({"type": "move", "pairs": [(cur, os.path.join(self.dir, "b.txt"))]})
        self.hist.undo_to(0)                # taşıma kuyruğa girdi, zincir en eski kaydı bekliyor
        until = self.hist._until
        self.assertIs(until, self.ops._undo[0])
        self.hist.undo_to(0)                # ikinci istek: sürmekte olan zincir bozulmaz, adım atılmaz
        self.assertIs(self.hist._until, until)
        self.assertEqual(len(self.ops._undo), 1)
        self.assertTrue(os.path.exists(a))

    def test_clear_cancels_chain_and_empties_list(self):
        self.three()
        self.hist._until = self.ops._undo[0]
        self.hist.clear()
        self.assertEqual(self.ops._undo, [])
        self.assertIsNone(self.hist._until)


class RowsTests(Base):
    def test_rows_newest_first(self):
        a = self.write("a.txt")
        self.push({"type": "create", "paths": [a], "op": "newfile"})
        new = self.write("yeni.txt")
        self.push({"type": "rename", "from": new, "to": os.path.join(self.dir, "eski.txt")})
        rows = self.hist.rows()
        self.assertEqual([r["index"] for r in rows], [1, 0])
        self.assertEqual(rows[0]["kind"], "Yeniden adlandırma")
        self.assertEqual(rows[0]["desc"], "eski.txt → yeni.txt")
        self.assertEqual(rows[1]["kind"], "Yeni dosya")
        self.assertEqual(rows[1]["desc"], "a.txt")
        self.assertTrue(all(r["saved"] for r in rows))

    def test_rows_more_than_three_names(self):
        paths = [self.write("d%d.txt" % i) for i in range(5)]
        self.push({"type": "copy", "paths": paths})
        row = self.hist.rows()[0]
        self.assertEqual(row["count"], 5)
        self.assertTrue(row["desc"].startswith("d0.txt, d1.txt, d2.txt"))
        self.assertIn("+2", row["desc"])

    def test_callback_row_is_session_only_and_uses_text(self):
        self.push({"type": "callback", "fn": lambda: None, "op": "wallpaper", "text": "duvar kâğıdı değişikliğini"})
        row = self.hist.rows()[0]
        self.assertFalse(row["saved"])
        self.assertEqual(row["kind"], "Duvar kâğıdı")
        self.assertEqual(row["desc"], "duvar kâğıdı değişikliğini")

    def test_unknown_op_falls_back(self):
        self.push({"type": "create", "paths": [self.write("a.txt")], "op": "bilinmeyen"})
        self.assertEqual(self.hist.rows()[0]["kind"], "Diğer işlem")

    def test_every_kind_and_reason_has_a_label(self):
        for op in ("copy", "move", "trash", "rename", "batchrename", "newfolder", "newfile", "wallpaper"):
            self.assertIn(op, undohist.KINDS)
        for why in ("missing", "changed", "nosig", "unsafe", "occupied", "trash", "gone", "failed", "backup"):
            self.assertIn(why, undohist.REASONS)


class PersistTests(Base):
    def setUp(self):
        super().setUp()
        self.file = os.path.join(self.tmp, "durum", "arbor", "undo.json")

    def records_on_disk(self):
        with open(self.file, encoding="utf-8") as f:
            return json.load(f)["records"]

    def test_flush_interval_is_two_seconds(self):
        self.assertEqual(undohist.FLUSH_MS, 2000)
        self.assertEqual(self.hist._timer.interval(), 2000)
        self.assertTrue(self.hist._timer.isSingleShot())

    def test_nothing_written_until_enabled(self):
        self.push({"type": "create", "paths": [self.write("a.txt")]})
        self.hist.changed()
        self.assertFalse(self.hist._timer.isActive())
        self.hist.flush()
        self.assertFalse(os.path.exists(self.file))

    def test_written_only_after_timer_fires(self):
        self.hist.enable(self.file)
        self.hist._timer.setInterval(40)        # FLUSH_MS'i beklemeden aynı yolu sına
        self.push({"type": "create", "paths": [self.write("a.txt")]})
        self.hist.changed()
        self.assertTrue(self.hist._timer.isActive())
        self.assertFalse(os.path.exists(self.file))             # hemen yazılmaz
        self.assertTrue(spin(lambda: os.path.exists(self.file)))
        self.assertEqual(len(self.records_on_disk()), 1)
        self.assertFalse(self.hist._dirty)

    def test_changes_are_coalesced_into_one_write(self):
        saves = []
        real = undolog.save
        self.addCleanup(setattr, undolog, "save", real)
        undolog.save = lambda path, recs, now=None: saves.append(len(recs)) or real(path, recs, now)
        self.hist.enable(self.file)
        self.hist._timer.setInterval(40)
        for i in range(5):
            self.push({"type": "create", "paths": [self.write("a%d.txt" % i)]})
            self.hist.changed()
        self.assertTrue(spin(lambda: bool(saves)))
        spin(lambda: False, timeout=0.15)
        self.assertEqual(saves, [5])

    def test_flush_writes_immediately_and_stops_timer(self):
        self.hist.enable(self.file)
        self.push({"type": "create", "paths": [self.write("a.txt")]})
        self.hist.changed()
        self.hist.flush()
        self.assertFalse(self.hist._timer.isActive())
        self.assertEqual(len(self.records_on_disk()), 1)

    def test_failed_save_stays_dirty(self):
        blocker = os.path.join(self.tmp, "engel")
        with open(blocker, "w") as f:
            f.write("x")
        self.hist.enable(os.path.join(blocker, "undo.json"))    # üst "klasör" bir dosya: yazılamaz
        self.push({"type": "create", "paths": [self.write("a.txt")]})
        self.hist.changed()
        self.hist.flush()
        self.assertTrue(self.hist._dirty)

    def test_callbacks_are_not_persisted(self):
        self.hist.enable(self.file)
        self.push({"type": "callback", "fn": lambda: None})
        self.push({"type": "create", "paths": [self.write("a.txt")]})
        self.hist.changed()
        self.hist.flush()
        self.assertEqual([r["type"] for r in self.records_on_disk()], ["create"])

    def test_enable_loads_previous_session_before_current(self):
        other = FakeOps()
        h1 = UndoHistory(other)
        h1.enable(self.file)
        p = self.write("eski.txt")
        rec = {"type": "create", "paths": [p], "text": "x"}
        h1.prepare(rec)
        other._undo.append(rec)
        h1.changed()
        h1.flush()

        cur = self.write("simdiki.txt")
        self.push({"type": "create", "paths": [cur]})
        before = self.ops.undo_changes
        self.hist.enable(self.file)
        self.assertEqual([r["paths"][0] for r in self.ops._undo], [p, cur])   # eski kayıtlar başa gelir
        self.assertEqual(self.ops.undo_changes, before + 1)
        # yüklenen kayıt imzasıyla gelir ve geri alınabilir
        self.hist.undo_one()
        self.hist.undo_one()
        self.assertFalse(os.path.exists(p))

    def test_enable_with_corrupt_file_loads_nothing(self):
        os.makedirs(os.path.dirname(self.file))
        with open(self.file, "w") as f:
            f.write("{bozuk")
        self.hist.enable(self.file)
        self.assertEqual(self.ops._undo, [])

    def test_undo_marks_dirty_and_clear_empties_file(self):
        self.hist.enable(self.file)
        self.push({"type": "create", "paths": [self.write("a.txt")]})
        self.hist.changed()
        self.hist.flush()
        self.hist.clear()
        self.assertTrue(self.hist._dirty)
        self.hist.flush()
        self.assertEqual(self.records_on_disk(), [])


if __name__ == "__main__":
    unittest.main()
