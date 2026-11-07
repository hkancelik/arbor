"""Kopya dosya bulucu testleri (backend/duplicates.py).

    QT_QPA_PLATFORM=offscreen python3 -m unittest tests.test_duplicates -v
"""
import os
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(sys.argv)

from backend import duplicates  # noqa: E402


def put(path, data, mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    if mtime:
        os.utime(path, (mtime, mtime))


def scan(root, **kw):
    opts = {"minSize": 1}
    opts.update(kw)
    return duplicates.scan(root, opts, threading.Event().is_set, lambda *a: None)


def names(group):
    return sorted(os.path.basename(f["path"]) for f in group["files"])


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.r = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def p(self, *a):
        return os.path.join(self.r, *a)

    def test_finds_identical_files_in_subfolders(self):
        put(self.p("a.bin"), b"x" * 5000)
        put(self.p("alt", "b.bin"), b"x" * 5000)
        put(self.p("c.bin"), b"y" * 5000)
        groups = scan(self.r)
        self.assertEqual(len(groups), 1)
        self.assertEqual(names(groups[0]), ["a.bin", "b.bin"])
        self.assertEqual(groups[0]["size"], 5000)

    def test_same_size_different_content_is_not_a_duplicate(self):
        put(self.p("a"), b"a" * 100 + b"1" + b"a" * 100)
        put(self.p("b"), b"a" * 100 + b"2" + b"a" * 100)
        self.assertEqual(scan(self.r), [])

    def test_difference_in_the_middle_of_a_big_file_is_caught_by_full_hash(self):
        size = 1 << 20
        a = bytearray(b"z" * size)
        b = bytearray(a)
        b[size // 2] = 0   # ilk/son 64 KB aynı, fark ortada
        put(self.p("a"), bytes(a))
        put(self.p("b"), bytes(b))
        put(self.p("c"), bytes(a))
        groups = scan(self.r)
        self.assertEqual(len(groups), 1)
        self.assertEqual(names(groups[0]), ["a", "c"])

    def test_empty_files_are_never_duplicates_and_min_size_applies(self):
        put(self.p("e1"), b"")
        put(self.p("e2"), b"")
        put(self.p("s1"), b"abc")
        put(self.p("s2"), b"abc")
        self.assertEqual([names(g) for g in scan(self.r, minSize=0)], [["s1", "s2"]])
        self.assertEqual(scan(self.r, minSize=4), [])

    def test_hard_links_are_not_counted_as_copies(self):
        put(self.p("a"), b"q" * 3000)
        os.link(self.p("a"), self.p("b"))
        self.assertEqual(scan(self.r), [])
        put(self.p("c"), b"q" * 3000)
        groups = scan(self.r)
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]["files"]), 2)

    def test_symlinks_are_not_followed(self):
        put(self.p("a"), b"k" * 3000)
        os.symlink(self.p("a"), self.p("link"))
        os.symlink(self.r, self.p("dir_link"))
        self.assertEqual(scan(self.r), [])

    def test_fifo_is_ignored_and_does_not_block(self):
        put(self.p("a"), b"1234")
        os.mkfifo(self.p("pipe"))
        t0 = time.time()
        self.assertEqual(scan(self.r), [])
        self.assertLess(time.time() - t0, 5)

    def test_hidden_and_git_skipped_unless_included(self):
        put(self.p("a"), b"h" * 2000)
        put(self.p(".gizli", "b"), b"h" * 2000)
        put(self.p(".git", "c"), b"h" * 2000)
        self.assertEqual(scan(self.r), [])
        groups = scan(self.r, includeHidden=True)
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]["files"]), 3)

    def test_groups_sorted_by_wasted_space_and_wasted_total(self):
        put(self.p("k1"), b"a" * 100)
        put(self.p("k2"), b"a" * 100)
        put(self.p("b1"), b"b" * 1000)
        put(self.p("b2"), b"b" * 1000)
        put(self.p("b3"), b"b" * 1000)
        groups = scan(self.r)
        self.assertEqual([g["size"] for g in groups], [1000, 100])
        self.assertEqual([g["wasted"] for g in groups], [2000, 100])

    def test_cancel_returns_none(self):
        put(self.p("a"), b"x" * 3000)
        put(self.p("b"), b"x" * 3000)
        self.assertIsNone(duplicates.scan(self.r, {"minSize": 1}, lambda: True, lambda *a: None))

    def test_file_entries_carry_display_fields(self):
        put(self.p("a.txt"), b"x" * 3000, mtime=1_700_000_000)
        put(self.p("alt", "b.txt"), b"x" * 3000, mtime=1_700_000_100)
        g = scan(self.r)[0]
        f = g["files"][0]
        for key in ("path", "name", "dir", "size", "sizeText", "mtime", "mtimeText", "thumbable"):
            self.assertIn(key, f)
        self.assertTrue(g["wastedText"])


class QuickPickTests(unittest.TestCase):
    FILES = [{"path": "/a/uzun/yol/x", "mtime": 100}, {"path": "/b/x", "mtime": 300}, {"path": "/c/orta/x", "mtime": 200}]

    def test_newest(self):
        self.assertEqual(duplicates.pick_keep(self.FILES, "newest"), "/b/x")

    def test_oldest(self):
        self.assertEqual(duplicates.pick_keep(self.FILES, "oldest"), "/a/uzun/yol/x")

    def test_shortest_path(self):
        self.assertEqual(duplicates.pick_keep(self.FILES, "shortest"), "/b/x")


class FinderTests(unittest.TestCase):
    """DuplicateFinder: arka plan taraması ve çöpe atma kuralları."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.r = self.tmp.name
        self.trashed = []

        class FakeOps:
            def trash(inner, paths):
                self.trashed.append(list(paths))
                for p in paths:
                    os.remove(p)
        self.finder = duplicates.DuplicateFinder(FakeOps())

    def tearDown(self):
        self.tmp.cleanup()

    def run_scan(self, **opts):
        loop = QEventLoop()
        got = {}
        self.finder.finished.connect(lambda g, st: (got.update(groups=g, stats=st), loop.quit()))
        QTimer.singleShot(15000, loop.quit)
        o = {"minSize": 1}
        o.update(opts)
        self.finder.start(self.r, o)
        loop.exec()
        return got

    def test_background_scan_reports_groups_and_stats(self):
        put(os.path.join(self.r, "a"), b"x" * 4000)
        put(os.path.join(self.r, "s", "b"), b"x" * 4000)
        got = self.run_scan()
        self.assertEqual(len(got["groups"]), 1)
        self.assertEqual(got["stats"]["wasted"], 4000)
        self.assertEqual(got["stats"]["groups"], 1)
        self.assertFalse(self.finder.running)

    def test_trash_keeps_at_least_one_per_group(self):
        a, b, c = (os.path.join(self.r, n) for n in ("a", "b", "c"))
        for p in (a, b, c):
            put(p, b"x" * 4000)
        self.run_scan()
        self.assertEqual(self.finder.trashSelected([a, b, c]), [])
        self.assertEqual(self.trashed, [])
        self.assertEqual(len(self.finder.trashSelected([a, b])), 2)
        self.assertEqual(sorted(self.trashed[0]), sorted([a, b]))
        self.assertTrue(os.path.exists(c))

    def test_trash_refuses_paths_that_were_not_found_as_duplicates(self):
        a, b, z = (os.path.join(self.r, n) for n in ("a", "b", "z"))
        put(a, b"x" * 4000)
        put(b, b"x" * 4000)
        put(z, b"unique-file")
        self.run_scan()
        self.assertEqual(self.finder.trashSelected([z]), [])
        self.assertTrue(os.path.exists(z))

    def test_trash_skips_file_changed_since_scan(self):
        a, b = (os.path.join(self.r, n) for n in ("a", "b"))
        put(a, b"x" * 4000)
        put(b, b"x" * 4000)
        self.run_scan()
        put(b, b"y" * 4001)   # tarama sonrası değişti
        self.assertEqual(self.finder.trashSelected([b]), [])
        self.assertTrue(os.path.exists(b))

    def test_trash_does_not_leave_a_missing_survivor(self):
        a, b = (os.path.join(self.r, n) for n in ("a", "b"))
        put(a, b"x" * 4000)
        put(b, b"x" * 4000)
        self.run_scan()
        os.remove(a)     # saklanacak olan tarama sonrası yok oldu
        self.assertEqual(self.finder.trashSelected([b]), [])
        self.assertTrue(os.path.exists(b))

    def test_scan_rejects_non_directory(self):
        loop = QEventLoop()
        errs = []
        self.finder.failed.connect(lambda m: (errs.append(m), loop.quit()))
        QTimer.singleShot(3000, loop.quit)
        self.finder.start(os.path.join(self.r, "yok"), {})
        loop.exec()
        self.assertEqual(len(errs), 1)


if __name__ == "__main__":
    unittest.main()
