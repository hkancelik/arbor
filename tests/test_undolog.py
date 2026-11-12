"""Kalıcı geri alma geçmişi: doğrulama imzaları, dosyaya yazma/okuma, atlanan öğeler, geçmiş penceresi.

    python3 -m unittest tests.test_undolog -v

Yalnızca geçici klasörlerde çalışır; çöp geçici ev klasörüne yönlendirilir, gerçek ~/.local/state'e yazılmaz.
"""
import json
import os
import stat
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from backend import ops as O  # noqa: E402
from backend import undolog  # noqa: E402
from test_duplicate_link import Base, spin  # noqa: E402


class StampTests(Base):
    def test_unchanged_file_passes(self):
        p = self.write("a.txt")
        self.assertEqual(undolog.check(p, undolog.stamp(p)), "")

    def test_modified_file_is_changed(self):
        p = self.write("a.txt")
        sig = undolog.stamp(p)
        with open(p, "a") as f:
            f.write("daha")
        self.assertEqual(undolog.check(p, sig), "changed")

    def test_replaced_file_same_size_is_changed(self):
        p = self.write("a.txt", "abc")
        sig = undolog.stamp(p)
        # eskisi silinmez, kenara alınır: silinirse bazı dosya sistemleri (tmpfs, ext4) aynı inode numarasını
        # yeni dosyaya verir ve test rastgele kırılır
        os.rename(p, p + ".eski")
        self.write("a.txt", "xyz")
        os.utime(p, ns=(sig["mtime"], sig["mtime"]))     # boyut ve zaman aynı olsa da inode farklı
        self.assertEqual(undolog.check(p, sig), "changed")

    def test_missing_and_nosig(self):
        p = self.write("a.txt")
        sig = undolog.stamp(p)
        os.remove(p)
        self.assertEqual(undolog.check(p, sig), "missing")
        self.assertEqual(undolog.check(p, None), "nosig")

    def test_folder_content_change_is_detected(self):
        self.write("k/x.txt")
        d = os.path.join(self.dir, "k")
        sig = undolog.stamp(d)
        self.assertEqual(undolog.check(d, sig), "")
        self.write("k/y.txt")
        self.assertEqual(undolog.check(d, sig), "changed")

    def test_signature_survives_json(self):
        p = self.write("a.txt")
        sig = json.loads(json.dumps(undolog.stamp(p)))
        self.assertEqual(undolog.check(p, sig), "")


class FileTests(Base):
    def setUp(self):
        super().setUp()
        self.file = os.path.join(self.tmp, "durum", "arbor", "undo.json")

    def rec(self, **kw):
        r = {"type": "create", "paths": [os.path.join(self.dir, "a")], "sigs": {}, "text": "x",
             "ts": time.time(), "op": "create", "n": 1, "names": ["a"]}
        r.update(kw)
        return r

    def test_roundtrip_drops_callbacks(self):
        recs = [self.rec(), {"type": "callback", "fn": lambda: None, "text": "duvar", "ts": time.time()}]
        undolog.save(self.file, recs)
        got = undolog.load(self.file)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["type"], "create")

    def test_write_is_atomic_and_private(self):
        undolog.save(self.file, [self.rec()])
        self.assertEqual(os.listdir(os.path.dirname(self.file)), ["undo.json"])
        self.assertEqual(stat.S_IMODE(os.stat(self.file).st_mode), 0o600)

    def test_corrupt_file_is_ignored(self):
        os.makedirs(os.path.dirname(self.file))
        with open(self.file, "w") as f:
            f.write("{bozuk")
        self.assertEqual(undolog.load(self.file), [])

    def test_unknown_version_is_ignored(self):
        os.makedirs(os.path.dirname(self.file))
        with open(self.file, "w") as f:
            json.dump({"version": 99, "records": [self.rec()]}, f)
        self.assertEqual(undolog.load(self.file), [])

    def test_malformed_records_are_dropped_individually(self):
        os.makedirs(os.path.dirname(self.file))
        bad = [5, {"type": "create"}, {"type": "move", "pairs": "x", "text": "t", "ts": 1},
               {"type": "rm-rf", "paths": ["/"], "text": "t", "ts": 1},
               self.rec(paths=["göreli/yol"]), self.rec(paths=["/a/../b"]), self.rec(paths=["/"])]
        with open(self.file, "w") as f:
            json.dump({"version": undolog.VERSION, "records": bad + [self.rec()]}, f)
        self.assertEqual(len(undolog.load(self.file)), 1)

    def test_old_and_excess_records_are_pruned(self):
        now = time.time()
        recs = [self.rec(ts=now - 40 * 86400)] + [self.rec(ts=now - i) for i in range(150, 0, -1)]
        undolog.save(self.file, recs)
        got = undolog.load(self.file)
        self.assertEqual(len(got), undolog.MAX_RECORDS)
        self.assertTrue(all(now - r["ts"] < 30 * 86400 for r in got))
        self.assertLessEqual(got[0]["ts"], got[-1]["ts"])      # sıra korunur (eskiden yeniye)

    def test_group_writable_file_is_ignored(self):
        undolog.save(self.file, [self.rec()])
        os.chmod(self.file, 0o666)
        self.assertEqual(undolog.load(self.file), [])


class OpsUndoTests(Base):
    def trash_dir(self):
        return os.path.join(os.environ["XDG_DATA_HOME"], "Trash", "files")

    def test_copy_undo_skips_modified_copy(self):
        src = self.write("a.txt", "içerik")
        dst = os.path.join(self.dir, "hedef")
        os.makedirs(dst)
        self.ops.copy([src], dst)
        self.wait_idle()
        made = os.path.join(dst, "a.txt")
        with open(made, "a") as f:
            f.write(" kullanıcı bunu düzenledi")
        self.ops.undo()
        self.assertTrue(os.path.exists(made))
        self.assertTrue(any("atlandı" in m for m, _u in self.notes), self.notes)

    def test_copy_undo_trashes_untouched_copy(self):
        src = self.write("a.txt")
        dst = os.path.join(self.dir, "hedef")
        os.makedirs(dst)
        self.ops.copy([src], dst)
        self.wait_idle()
        self.ops.undo()
        self.assertFalse(os.path.lexists(os.path.join(dst, "a.txt")))
        self.assertIn("a.txt", os.listdir(self.trash_dir()))

    def test_move_undo_skips_changed_and_restores_unchanged(self):
        a, b = self.write("a.txt"), self.write("b.txt")
        dst = os.path.join(self.dir, "hedef")
        os.makedirs(dst)
        self.ops.move([a, b], dst)
        self.wait_idle()
        with open(os.path.join(dst, "b.txt"), "a") as f:
            f.write("degisti")
        self.ops.undo()
        self.wait_idle()
        self.assertTrue(os.path.exists(a))
        self.assertFalse(os.path.exists(b))
        self.assertTrue(os.path.exists(os.path.join(dst, "b.txt")))
        msg = " ".join(m for m, _u in self.notes)
        self.assertIn("b.txt", msg)

    def test_trash_undo_restores(self):
        p = self.write("a.txt")
        self.ops.trash([p])
        self.assertFalse(os.path.exists(p))
        self.ops.undo()
        self.assertTrue(os.path.exists(p))

    def test_trash_undo_refuses_when_trashinfo_points_elsewhere(self):
        p = self.write("a.txt")
        self.ops.trash([p])
        info = os.path.join(os.path.dirname(self.trash_dir()), "info", "a.txt.trashinfo")
        with open(info) as f:
            txt = f.read()
        with open(info, "w") as f:
            f.write(txt.replace(self.dir, os.path.join(self.dir, "baska")))
        self.ops.undo()
        self.assertFalse(os.path.exists(p))
        self.assertIn("a.txt", os.listdir(self.trash_dir()))

    def test_trash_undo_skips_when_trash_emptied(self):
        p = self.write("a.txt")
        self.ops.trash([p])
        os.remove(os.path.join(self.trash_dir(), "a.txt"))
        self.ops.undo()
        self.assertFalse(os.path.exists(p))
        self.assertTrue(self.notes)

    def test_rename_undo_refuses_to_overwrite(self):
        p = self.write("a.txt")
        self.assertEqual(self.ops.rename(p, "b.txt"), "")
        self.write("a.txt", "başka")        # özgün ad sonradan doldu
        self.ops.undo()
        b = os.path.join(self.dir, "b.txt")
        self.assertTrue(os.path.exists(b))
        with open(p) as f:
            self.assertEqual(f.read(), "başka")

    def test_rename_undo_skips_changed(self):
        p = self.write("a.txt")
        self.ops.rename(p, "b.txt")
        with open(os.path.join(self.dir, "b.txt"), "a") as f:
            f.write("x")
        self.ops.undo()
        self.assertTrue(os.path.exists(os.path.join(self.dir, "b.txt")))
        self.assertFalse(os.path.exists(p))

    def test_rename_undo_works(self):
        p = self.write("a.txt")
        self.ops.rename(p, "b.txt")
        self.ops.undo()
        self.assertTrue(os.path.exists(p))

    def test_batch_rename_swap_can_be_undone(self):
        a, b = self.write("a.txt", "A"), self.write("b.txt", "B")
        t = os.path.join(self.dir, "t")
        os.rename(a, t)
        os.rename(b, a)
        os.rename(t, b)         # içerikler yer değiştirdi
        self.ops._push_undo({"type": "batch", "pairs": [(b, a), (a, b)], "text": "toplu"})
        self.ops.undo()
        with open(a) as f:
            self.assertEqual(f.read(), "A")

    def test_new_folder_undo_skips_once_it_has_content(self):
        self.ops.newFolder(self.dir, "yeni")
        d = os.path.join(self.dir, "yeni")
        self.write("yeni/icerik.txt")
        self.ops.undo()
        self.assertTrue(os.path.isdir(d))

    def test_symlink_replaced_by_other_link_is_kept(self):
        src = self.write("a.txt")
        self.ops.makeLinks([src])
        link = os.path.join(self.dir, "a (bağlantı).txt")
        os.remove(link)
        os.symlink("/etc/hostname", link)
        self.ops.undo()
        self.assertTrue(os.path.islink(link))

    def test_old_in_memory_record_without_signature_is_not_executed(self):
        p = self.write("a.txt")
        self.ops._undo.append({"type": "create", "paths": [p], "text": "x"})
        self.ops.undo()
        self.assertTrue(os.path.exists(p))


class PersistTests(Base):
    def setUp(self):
        super().setUp()
        self.state = os.path.join(self.tmp, "durum", "undo.json")

    def new_ops(self):
        ops = O.FileOps()
        self.notes2 = []
        ops.notify.connect(lambda m, u: self.notes2.append(m))
        ops.enable_undo_persistence(self.state)
        return ops

    def test_nothing_is_written_unless_enabled(self):
        self.ops.newFolder(self.dir, "x")
        self.ops.flush_undo()
        self.assertFalse(os.path.exists(self.state))

    def test_history_survives_restart_and_undo_works(self):
        ops = self.new_ops()
        src = self.write("a.txt")
        dst = os.path.join(self.dir, "hedef")
        os.makedirs(dst)
        ops.move([src], dst)
        spin(lambda: not ops.busy)
        ops.trash([os.path.join(dst, "a.txt")])
        ops.flush_undo()
        self.assertTrue(os.path.exists(self.state))

        ops2 = self.new_ops()
        self.assertTrue(ops2.canUndo)
        self.assertEqual(len(ops2.undoHistory()), 2)
        ops2.undo()                          # çöpten geri
        self.assertTrue(os.path.exists(os.path.join(dst, "a.txt")))
        ops2.undo()                          # taşımayı geri al
        spin(lambda: not ops2.busy)
        self.assertTrue(os.path.exists(src))

    def test_restarted_history_still_refuses_changed_files(self):
        ops = self.new_ops()
        self.ops = ops
        self.ops.newFolder(self.dir, "yeni")
        ops.flush_undo()
        self.write("yeni/icerik.txt")
        ops2 = self.new_ops()
        ops2.undo()
        self.assertTrue(os.path.isdir(os.path.join(self.dir, "yeni")))

    def test_callback_records_are_session_only(self):
        ops = self.new_ops()
        ops.push_callback_undo(lambda: None, "duvar kâğıdı")
        ops.newFolder(self.dir, "x")
        ops.flush_undo()
        ops2 = self.new_ops()
        self.assertEqual(len(ops2.undoHistory()), 1)

    def test_writes_are_coalesced(self):
        ops = self.new_ops()
        writes = []
        real = undolog.save
        undolog.save = lambda *a, **k: (writes.append(1), real(*a, **k))
        self.addCleanup(setattr, undolog, "save", real)
        for i in range(5):
            ops.newFolder(self.dir, f"k{i}")
        self.assertEqual(writes, [])          # zamanlayıcı dolmadan yazılmaz
        ops.flush_undo()
        self.assertEqual(len(writes), 1)

    def test_corrupt_state_file_does_not_crash(self):
        os.makedirs(os.path.dirname(self.state))
        with open(self.state, "w") as f:
            f.write("\x00\x01 bozuk")
        ops = self.new_ops()
        self.assertFalse(ops.canUndo)
        ops.newFolder(self.dir, "x")
        ops.flush_undo()
        self.assertEqual(len(undolog.load(self.state)), 1)

    def test_clear_removes_file_content(self):
        ops = self.new_ops()
        ops.newFolder(self.dir, "x")
        ops.flush_undo()
        ops.clearUndoHistory()
        ops.flush_undo()
        self.assertFalse(ops.canUndo)
        self.assertEqual(undolog.load(self.state), [])

    def test_limit_is_100(self):
        ops = self.new_ops()
        for i in range(120):
            ops._push_undo({"type": "create", "paths": [os.path.join(self.dir, f"x{i}")], "text": "t"})
        self.assertEqual(len(ops._undo), 100)


class HistoryTests(Base):
    def test_rows_are_newest_first_with_fields(self):
        a = self.write("a.txt")
        self.ops.rename(a, "b.txt")
        self.ops.newFolder(self.dir, "kl")
        rows = self.ops.undoHistory()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["index"], 1)
        for k in ("when", "kind", "count", "desc", "saved"):
            self.assertIn(k, rows[0])
        self.assertEqual(rows[0]["count"], 1)
        self.assertIn("kl", rows[0]["desc"])

    def test_undo_to_goes_newest_first_through_selected(self):
        self.ops.newFolder(self.dir, "bir")
        self.ops.newFolder(self.dir, "iki")
        self.ops.newFolder(self.dir, "uc")
        self.ops.undoTo(1)          # uc ve iki geri alınır, bir kalır
        self.assertFalse(os.path.exists(os.path.join(self.dir, "uc")))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "iki")))
        self.assertTrue(os.path.exists(os.path.join(self.dir, "bir")))
        self.assertEqual(len(self.ops.undoHistory()), 1)

    def test_undo_to_stops_when_a_step_is_skipped(self):
        self.ops.newFolder(self.dir, "bir")
        self.ops.newFolder(self.dir, "iki")
        self.write("iki/x.txt")           # en yeni kayıt atlanacak
        self.ops.undoTo(0)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "bir")))      # zincir durdu
        self.assertEqual(len(self.ops.undoHistory()), 1)

    def test_undo_to_waits_for_async_move_before_next_step(self):
        a = self.write("a.txt")
        dst = os.path.join(self.dir, "hedef")
        os.makedirs(dst)
        self.ops.move([a], dst)
        self.wait_idle()
        self.ops.rename(os.path.join(dst, "a.txt"), "b.txt")
        self.ops.undoTo(0)                 # önce ad geri, sonra taşıma geri
        spin(lambda: not self.ops.busy and os.path.exists(a))
        self.assertTrue(os.path.exists(a))
        self.assertEqual(self.ops.undoHistory(), [])

    def test_clear(self):
        self.ops.newFolder(self.dir, "x")
        self.ops.clearUndoHistory()
        self.assertFalse(self.ops.canUndo)
        self.assertEqual(self.ops.undoHistory(), [])

    def test_undo_to_invalid_index_does_nothing(self):
        self.ops.newFolder(self.dir, "x")
        self.ops.undoTo(7)
        self.ops.undoTo(-1)
        self.assertTrue(self.ops.canUndo)

    def test_duplicate_and_link_still_undoable(self):
        src = self.write("r.txt")
        self.ops.duplicate([src])
        self.wait_idle()
        self.ops.makeLinks([src])
        kinds = [r["kind"] for r in self.ops.undoHistory()]
        self.assertEqual(len(kinds), 2)
        self.ops.undoTo(0)
        self.assertEqual(sorted(os.listdir(self.dir)), ["r.txt"])


if __name__ == "__main__":
    unittest.main()
