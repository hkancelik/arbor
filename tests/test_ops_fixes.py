"""Toplu yeniden adlandırmada ya hep ya hiç, tar.zst'nin zstd aracına borulanması, ad aramasında erken sonuç.

    python3 -m unittest tests.test_ops_fixes -v

Testler yalnızca geçici klasörlerde çalışır.
"""
import os
import shutil
import stat
import sys
import tarfile
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication  # noqa: E402

from backend import model as M  # noqa: E402
from backend import ops as O  # noqa: E402
from backend import ops_archive as A  # noqa: E402

APP = QGuiApplication.instance() or QGuiApplication([])


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="arbor-test-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def write(self, name, text="x"):
        p = os.path.join(self.dir, name)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        return p


class BatchRenameTests(Base):
    def setUp(self):
        super().setUp()
        self.ops = O.FileOps()
        self.paths = [self.write(f"{n}.txt", n) for n in ("a", "b", "c")]
        self.opts = {"mode": "template", "template": "yeni {n}", "start": 1}

    def names(self):
        return sorted(os.listdir(self.dir))

    def test_renames_and_records_undo(self):
        self.assertEqual(self.ops.batchRename(self.paths, self.opts), "")
        self.assertEqual(self.names(), ["yeni 1.txt", "yeni 2.txt", "yeni 3.txt"])
        self.assertTrue(self.ops.canUndo)

    def test_failure_midway_restores_every_name(self):
        real, calls = os.rename, []

        def flaky(src, dst):
            calls.append(dst)
            if os.path.basename(dst) == "yeni 2.txt":
                raise PermissionError(13, "izin yok")
            return real(src, dst)

        with mock.patch.object(O.os, "rename", flaky):
            err = self.ops.batchRename(self.paths, self.opts)
        self.assertTrue(err)
        self.assertIn(os.path.join(self.dir, "yeni 1.txt"), calls)      # ilki hedefe ulaşmıştı
        self.assertEqual(self.names(), ["a.txt", "b.txt", "c.txt"])
        for n in ("a", "b", "c"):                                       # içerikler karışmadı
            with open(os.path.join(self.dir, n + ".txt"), encoding="utf-8") as fh:
                self.assertEqual(fh.read(), n)
        self.assertFalse(self.ops.canUndo)

    def test_swapped_names_are_restored_without_overwriting(self):
        a, b = self.write("1.txt", "bir"), self.write("2.txt", "iki")
        real, failed = os.rename, []

        def flaky(src, dst):
            # yalnızca ilk deneme (ikinci aşamadaki "2.txt → 1.txt") başarısız olur, geri dönüş serbesttir
            if not failed and os.path.basename(src).startswith(".arbor-ad-") and os.path.basename(dst) == "1.txt":
                failed.append(dst)
                raise PermissionError(13, "izin yok")
            return real(src, dst)

        plan = [{"old": "1.txt", "new": "2.txt", "error": ""}, {"old": "2.txt", "new": "1.txt", "error": ""}]
        with mock.patch.object(O.FileOps, "_batch_names", staticmethod(lambda p, o: plan)), \
                mock.patch.object(O.os, "rename", flaky):
            err = self.ops.batchRename([a, b], {})
        self.assertTrue(err)
        with open(a, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "bir")
        with open(b, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "iki")

    def test_target_that_appeared_after_preview_is_not_overwritten(self):
        plan = [{"old": "a.txt", "new": "z.txt", "error": ""}]
        other = self.write("z.txt", "başkası")
        with mock.patch.object(O.FileOps, "_batch_names", staticmethod(lambda p, o: plan)):
            err = self.ops.batchRename(self.paths[:1], {})
        self.assertTrue(err)
        with open(other, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "başkası")
        self.assertTrue(os.path.exists(self.paths[0]))

    def test_bad_replacement_is_reported_not_raised(self):
        rows = O.FileOps._batch_names(self.paths, {"mode": "replace", "find": "a", "regex": True, "replace": "\\1"})
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r["error"] for r in rows))
        self.assertEqual([r["new"] for r in rows], ["a.txt", "b.txt", "c.txt"])
        self.assertTrue(self.ops.batchRename(self.paths, {"mode": "replace", "find": "a", "regex": True,
                                                          "replace": "\\1"}))
        self.assertEqual(self.names(), ["a.txt", "b.txt", "c.txt"])


class TarZstTests(Base):
    def fake_zstd(self, body="exec cat"):
        tool = os.path.join(self.dir, "zstd")
        with open(tool, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\n" + body + "\n")
        os.chmod(tool, os.stat(tool).st_mode | stat.S_IXUSR)
        return tool

    def compress(self, tool):
        src = os.path.join(self.dir, "kaynak")
        os.mkdir(src)
        with open(os.path.join(src, "not.txt"), "w", encoding="utf-8") as fh:
            fh.write("merhaba")
        target = os.path.join(self.dir, "kaynak.tar.zst")
        job = O._Job("compress", [src], self.dir, decisions={"format": "tar.zst", "target": target})
        out = {"pairs": [], "errors": []}
        with mock.patch.object(A, "_zst_native", lambda: False), \
                mock.patch.object(A.shutil, "which", lambda n: tool if n == "zstd" else None):
            job._do_compress(out)
        return target, out

    def test_pipes_through_zstd_when_tarfile_lacks_it(self):
        target, out = self.compress(self.fake_zstd())       # sahte araç veriyi olduğu gibi geçirir
        self.assertEqual(out["pairs"][0][1], target)
        with tarfile.open(target) as t:
            self.assertIn("kaynak/not.txt", t.getnames())
        self.assertFalse(os.path.exists(target + ".part"))

    def test_missing_tool_is_an_error_and_leaves_nothing(self):
        with self.assertRaises(OSError):
            self.compress(None)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "kaynak.tar.zst")))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "kaynak.tar.zst.part")))

    def test_failing_tool_is_an_error_and_leaves_nothing(self):
        with self.assertRaises(OSError):
            self.compress(self.fake_zstd("cat >/dev/null; echo bozuk >&2; exit 3"))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "kaynak.tar.zst")))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "kaynak.tar.zst.part")))

    @unittest.skipUnless(A._zst_native() or shutil.which("zstd"), "zstd yok")
    def test_real_tar_zst(self):
        src = self.write("gercek.txt", "veri")
        target = os.path.join(self.dir, "gercek.tar.zst")
        out = {"pairs": [], "errors": []}
        O._Job("compress", [src], self.dir, decisions={"format": "tar.zst", "target": target})._do_compress(out)
        with open(target, "rb") as fh:
            self.assertEqual(fh.read(4), b"\x28\xb5\x2f\xfd")      # zstd çerçeve imzası


class NameSearchTests(Base):
    def test_few_matches_are_shown_before_the_walk_ends(self):
        self.write("aranan.txt")
        events = []

        def slow_walk(root):
            yield root, [], ["aranan.txt"]
            time.sleep(0.2)
            yield os.path.join(root, "alt"), [], ["baska.txt"]
            events.append("yürüyüş bitti")

        s = M._Searcher(1, self.dir, "aranan", False)
        s.batch.connect(lambda _g, items: events.append([e.name for e in items]))
        s.done.connect(lambda _g, _t: events.append("bitti"))
        with mock.patch.object(M.os, "walk", slow_walk):
            s._run_name()
        self.assertEqual(events, [["aranan.txt"], "yürüyüş bitti", "bitti"])


if __name__ == "__main__":
    unittest.main()
