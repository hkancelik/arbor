"""Kritik dosya işlemleri, izin yönetimi, birleşik çöp ve FolderModel sıralama testleri.

    python3 -m unittest tests.test_critical_ops_model -v
"""
import gc
import os
import shutil
import stat
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_cfg = tempfile.TemporaryDirectory(prefix="arbor-crit-cfg-")
os.environ["XDG_CONFIG_HOME"] = _cfg.name

from PySide6.QtCore import QCoreApplication, QMimeData, QMimeDatabase, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from backend import i18n, model as M, ops as O, ops_file, prefs, undohist, util  # noqa: E402
from backend.convertjobs import Converter, _ConvertJob  # noqa: E402
from backend.ops_paths import file_info  # noqa: E402

APP = QGuiApplication.instance() or QGuiApplication([])
APP.setOrganizationName("Arbor")


def spin(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if cond():
            return True
        time.sleep(0.002)
    QCoreApplication.processEvents()
    return cond()


class Base(unittest.TestCase):
    def setUp(self):
        i18n.apply("tr")
        self.tmp = tempfile.mkdtemp(prefix="arbor-crit-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "ev")
        self.dir = os.path.join(self.home, "klasor")
        os.makedirs(self.dir)
        self.old_env = {k: os.environ.get(k) for k in ("HOME", "XDG_DATA_HOME")}
        os.environ["HOME"] = self.home
        os.environ["XDG_DATA_HOME"] = os.path.join(self.home, ".local", "share")

        def restore_env():
            for k, v in self.old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.addCleanup(restore_env)

    def write(self, path, data=b"veri"):
        p = path if os.path.isabs(path) else os.path.join(self.dir, path)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        mode = "wb" if isinstance(data, bytes) else "w"
        with open(p, mode) as fh:
            fh.write(data)
        return p

    def track_model(self, m):
        def cleanup():
            for t in list(m._threads):
                t.wait(2000)
            m._debounce.stop()
            m._dates_timer.stop()
            m.deleteLater()
            QCoreApplication.processEvents()
            gc.collect()
        self.addCleanup(cleanup)
        return m

    def track_ops(self, ops):
        def cleanup():
            for j in list(ops._alive):
                j.wait(2000)
            ops._hist._timer.stop()
            ops._undo.clear()
            ops.deleteLater()
            QCoreApplication.processEvents()
            gc.collect()
        self.addCleanup(cleanup)
        return ops


class FolderModelSortingTests(Base):
    def _setup_entries(self):
        for d in ("b_klasor", "a_klasor", ".h_klasor2", ".h_klasor1"):
            os.makedirs(os.path.join(self.dir, d))
        for f in ("b_dosya.txt", "a_dosya.txt", ".h_dosya2.txt", ".h_dosya1.txt"):
            self.write(f, "x")

    def _load(self, **props):
        m = self.track_model(M.FolderModel())
        m.showHidden = True
        for k, v in props.items():
            setattr(m, k, v)
        m.path = self.dir
        self.assertTrue(spin(lambda: not m.loading))
        return m

    def _names(self, m):
        return [m._rows[i].name for i in range(m.rowCount())]

    def test_defaults_and_signals(self):
        m = self.track_model(M.FolderModel())
        self.assertTrue(m.foldersFirst)
        self.assertFalse(m.hiddenLast)
        hits = []
        m.optionsChanged.connect(lambda: hits.append(1))
        m.foldersFirst = True
        m.hiddenLast = False
        self.assertEqual(hits, [])
        m.foldersFirst = False
        m.hiddenLast = True
        self.assertEqual(len(hits), 2)

    def test_folders_first_asc_and_desc(self):
        self._setup_entries()
        m = self._load(foldersFirst=True, hiddenLast=False, sortAscending=True)
        self.assertEqual(
            self._names(m),
            [".h_klasor1", ".h_klasor2", "a_klasor", "b_klasor",
             ".h_dosya1.txt", ".h_dosya2.txt", "a_dosya.txt", "b_dosya.txt"],
        )
        m.sortAscending = False
        self.assertEqual(
            self._names(m),
            ["b_klasor", "a_klasor", ".h_klasor2", ".h_klasor1",
             "b_dosya.txt", "a_dosya.txt", ".h_dosya2.txt", ".h_dosya1.txt"],
        )

    def test_folders_mixed_when_folders_first_false(self):
        self._setup_entries()
        m = self._load(foldersFirst=False, hiddenLast=False, sortAscending=True)
        self.assertEqual(
            self._names(m),
            [".h_dosya1.txt", ".h_dosya2.txt", ".h_klasor1", ".h_klasor2",
             "a_dosya.txt", "a_klasor", "b_dosya.txt", "b_klasor"],
        )
        m.sortAscending = False
        self.assertEqual(
            self._names(m),
            ["b_klasor", "b_dosya.txt", "a_klasor", "a_dosya.txt",
             ".h_klasor2", ".h_klasor1", ".h_dosya2.txt", ".h_dosya1.txt"],
        )

    def test_hidden_last_with_folders_first_true(self):
        self._setup_entries()
        m = self._load(foldersFirst=True, hiddenLast=True, sortAscending=True)
        self.assertEqual(
            self._names(m),
            ["a_klasor", "b_klasor", ".h_klasor1", ".h_klasor2",
             "a_dosya.txt", "b_dosya.txt", ".h_dosya1.txt", ".h_dosya2.txt"],
        )
        m.sortAscending = False
        self.assertEqual(
            self._names(m),
            ["b_klasor", "a_klasor", ".h_klasor2", ".h_klasor1",
             "b_dosya.txt", "a_dosya.txt", ".h_dosya2.txt", ".h_dosya1.txt"],
        )

    def test_hidden_last_with_folders_first_false(self):
        self._setup_entries()
        m = self._load(foldersFirst=False, hiddenLast=True, sortAscending=True)
        self.assertEqual(
            self._names(m),
            ["a_dosya.txt", "a_klasor", "b_dosya.txt", "b_klasor",
             ".h_dosya1.txt", ".h_dosya2.txt", ".h_klasor1", ".h_klasor2"],
        )
        m.sortAscending = False
        self.assertEqual(
            self._names(m),
            ["b_klasor", "b_dosya.txt", "a_klasor", "a_dosya.txt",
             ".h_klasor2", ".h_klasor1", ".h_dosya2.txt", ".h_dosya1.txt"],
        )

    def test_sort_by_size_and_type_with_folders_first_false_hidden_last_true(self):
        os.makedirs(os.path.join(self.dir, "z_kl"))
        self.write("kucuk.txt", "1")
        self.write("buyuk.txt", "123456")
        self.write(".gizli.txt", "123456789")
        m = self._load(foldersFirst=False, hiddenLast=True, sortKey="size", sortAscending=True)
        self.assertEqual(self._names(m), ["z_kl", "kucuk.txt", "buyuk.txt", ".gizli.txt"])
        m.sortAscending = False
        self.assertEqual(self._names(m), ["buyuk.txt", "kucuk.txt", "z_kl", ".gizli.txt"])
        m.sortKey = "type"
        self.assertEqual(self._names(m)[-1], ".gizli.txt")


class FileInfoPermissionsTests(Base):
    def test_file_dir_symlink_and_owner(self):
        mdb = QMimeDatabase()
        f = self.write("betik.sh", "#!/bin/sh\n")
        os.chmod(f, 0o644)
        info = file_info(f, mdb)
        self.assertEqual(info["mode"], 0o644)
        self.assertEqual(info["octal"], "644")
        self.assertFalse(info["executable"])
        self.assertTrue(info["canChmod"])

        os.chmod(f, 0o4750)
        info = file_info(f, mdb)
        self.assertEqual(info["mode"], 0o4750)
        self.assertEqual(info["octal"], "750")
        self.assertTrue(info["executable"])

        d = os.path.join(self.dir, "kl")
        os.makedirs(d)
        os.chmod(d, 0o755)
        dinfo = file_info(d, mdb)
        self.assertEqual(dinfo["mode"], 0o755)
        self.assertEqual(dinfo["octal"], "755")
        self.assertFalse(dinfo["executable"])
        self.assertTrue(dinfo["canChmod"])

        link = os.path.join(self.dir, "bag.sh")
        os.symlink(f, link)
        linfo = file_info(link, mdb)
        self.assertFalse(linfo["executable"])
        self.assertFalse(linfo["canChmod"])

        real_lstat = os.lstat

        def other_uid_lstat(p):
            st = real_lstat(p)
            fake = list(st)
            fake[4] = st.st_uid + 1  # st_uid
            return os.stat_result(fake)

        if os.geteuid() != 0:
            with mock.patch("backend.ops_paths.os.lstat", side_effect=other_uid_lstat):
                oinfo = file_info(f, mdb)
            self.assertFalse(oinfo["canChmod"])


class ChmodAndToggleTests(Base):
    def setUp(self):
        super().setUp()
        self.ops = self.track_ops(O.FileOps())
        self.notes, self.fails, self.items_changed, self.info_changed = [], [], [], []
        self.ops.notify.connect(lambda m, u: self.notes.append((m, u)))
        self.ops.failed.connect(self.fails.append)
        self.ops.itemsChanged.connect(self.items_changed.append)
        self.ops.infoChanged.connect(self.info_changed.append)

    def test_set_permissions_file_and_undo(self):
        f = self.write("a.txt", "x")
        os.chmod(f, 0o1644)
        self.assertFalse(self.ops.setPermissions([], 0o755))
        self.assertTrue(self.ops.setPermissions([f], 0o755))
        self.assertEqual(stat.S_IMODE(os.lstat(f).st_mode), 0o1755)
        self.assertTrue(self.ops.canUndo)
        self.assertEqual(self.ops.undoHistory()[0]["kind"], "İzin değişikliği")
        self.assertIn([f], self.items_changed)
        self.assertIn(f, self.info_changed)
        self.assertEqual(self.notes[-1], ("İzinler güncellendi", True))

        self.ops.undo()
        self.assertEqual(stat.S_IMODE(os.lstat(f).st_mode), 0o1644)
        self.assertEqual(len(self.items_changed), 2)
        self.assertEqual(len(self.info_changed), 2)

    def test_set_permissions_recursive_skips_symlinks_and_undoes(self):
        outside = self.write(os.path.join(self.tmp, "disari.txt"), "sabit")
        os.chmod(outside, 0o600)
        outside_dir = os.path.join(self.tmp, "disari_kl")
        os.makedirs(outside_dir)
        outside_inner = self.write(os.path.join(outside_dir, "ic.txt"), "sabit")
        os.chmod(outside_dir, 0o755)
        os.chmod(outside_inner, 0o600)

        root = os.path.join(self.dir, "proje")
        sub = os.path.join(root, "alt")
        os.makedirs(sub)
        f1 = self.write(os.path.join(root, "bir.txt"), "1")
        f2 = self.write(os.path.join(sub, "iki.txt"), "2")
        os.chmod(root, 0o755)
        os.chmod(sub, 0o755)
        os.chmod(f1, 0o644)
        os.chmod(f2, 0o640)
        link_file = os.path.join(root, "bag_dosya")
        link_dir = os.path.join(root, "bag_kl")
        os.symlink(outside, link_file)
        os.symlink(outside_dir, link_dir)

        # Sembolik bağ doğrudan verilse de dokunulmaz
        self.assertFalse(self.ops.setPermissions([link_file, link_dir], 0o777, True))
        self.assertEqual(stat.S_IMODE(os.lstat(outside).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.lstat(outside_inner).st_mode), 0o600)

        # Özyinelemeli kilitli izin + geri alma
        self.assertTrue(self.ops.setPermissions([root], 0o500, True))
        self.assertEqual(stat.S_IMODE(os.lstat(root).st_mode), 0o500)
        self.assertEqual(stat.S_IMODE(os.lstat(sub).st_mode), 0o500)
        self.assertEqual(stat.S_IMODE(os.lstat(f1).st_mode), 0o500)
        self.assertEqual(stat.S_IMODE(os.lstat(f2).st_mode), 0o500)
        # Sembolik bağların hedefleri asla değişmedi
        self.assertEqual(stat.S_IMODE(os.lstat(outside).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.lstat(outside_dir).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.lstat(outside_inner).st_mode), 0o600)

        self.ops.undo()
        self.assertEqual(stat.S_IMODE(os.lstat(root).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.lstat(sub).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.lstat(f1).st_mode), 0o644)
        self.assertEqual(stat.S_IMODE(os.lstat(f2).st_mode), 0o640)

    def test_set_permissions_missing_and_permission_error(self):
        missing = os.path.join(self.dir, "yok.txt")
        self.assertFalse(self.ops.setPermissions([missing], 0o644))
        self.assertEqual(len(self.fails), 1)
        self.assertIn("yok.txt", self.fails[0])

        f = self.write("yetkisiz.txt", "x")
        os.chmod(f, 0o644)
        with mock.patch("backend.ops_file.os.chmod", side_effect=PermissionError(13, "İzin verilmedi")):
            self.assertFalse(self.ops.setPermissions([f], 0o755))
        self.assertEqual(len(self.fails), 2)
        self.assertIn("İzin verilmedi", self.fails[1])

    def test_toggle_executable_and_undo(self):
        d = os.path.join(self.dir, "kl")
        os.makedirs(d)
        self.assertFalse(self.ops.toggleExecutable([d]))

        a = self.write("a.sh", "echo a")
        b = self.write("b.sh", "echo b")
        os.chmod(a, 0o640)
        os.chmod(b, 0o200)
        self.assertTrue(self.ops.toggleExecutable([a, b]))
        self.assertEqual(stat.S_IMODE(os.lstat(a).st_mode), 0o750)
        self.assertEqual(stat.S_IMODE(os.lstat(b).st_mode), 0o300)

        # Hepsi çalıştırılabilir: şimdi kaldırmalı
        self.assertTrue(self.ops.toggleExecutable([a, b]))
        self.assertEqual(stat.S_IMODE(os.lstat(a).st_mode), 0o640)
        self.assertEqual(stat.S_IMODE(os.lstat(b).st_mode), 0o200)

        # Ctrl+Z ile geri alma
        self.ops.undo()
        self.assertEqual(stat.S_IMODE(os.lstat(a).st_mode), 0o750)
        self.assertEqual(stat.S_IMODE(os.lstat(b).st_mode), 0o300)
        self.ops.undo()
        self.assertEqual(stat.S_IMODE(os.lstat(a).st_mode), 0o640)
        self.assertEqual(stat.S_IMODE(os.lstat(b).st_mode), 0o200)

        # Karışık liste (biri çalıştırılabilir, diğeri değil): önce hepsi açılır, sonra hepsi kapanır
        os.chmod(a, 0o755)
        os.chmod(b, 0o640)
        self.assertTrue(self.ops.toggleExecutable([a, b]))
        self.assertEqual(stat.S_IMODE(os.lstat(a).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.lstat(b).st_mode), 0o750)
        self.ops.undo()
        self.assertEqual(stat.S_IMODE(os.lstat(a).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.lstat(b).st_mode), 0o640)

    def test_chmod_undo_partial_failure_still_restores_remaining_and_emits(self):
        f1 = self.write("u1.txt", "1")
        f2 = self.write("u2.txt", "2")
        f3 = self.write("u3.txt", "3")
        for f in (f1, f2, f3):
            os.chmod(f, 0o644)
        self.assertTrue(self.ops.setPermissions([f1, f2, f3], 0o755))
        self.items_changed.clear()
        self.info_changed.clear()
        self.fails.clear()

        real_chmod = os.chmod

        def flaky_chmod(path, mode):
            if os.path.abspath(path) == os.path.abspath(f2):
                raise PermissionError(13, "İzin verilmedi")
            return real_chmod(path, mode)

        with mock.patch("backend.ops.os.chmod", side_effect=flaky_chmod):
            self.ops.undo()

        self.assertEqual(stat.S_IMODE(os.lstat(f1).st_mode), 0o644)
        self.assertEqual(stat.S_IMODE(os.lstat(f2).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.lstat(f3).st_mode), 0o644)
        self.assertEqual(len(self.fails), 1)
        self.assertIn("u2.txt", self.fails[0])
        self.assertEqual(len(self.items_changed), 1)
        self.assertEqual(set(self.items_changed[0]), {f1, f3})
        self.assertEqual(set(self.info_changed), {f1, f2, f3})

    def test_apply_chmod_overlapping_paths_deduplicates_for_undo(self):
        root = os.path.join(self.dir, "tekil")
        sub = os.path.join(root, "alt")
        os.makedirs(sub)
        a = self.write(os.path.join(root, "a.txt"), "a")
        b = self.write(os.path.join(sub, "b.txt"), "b")
        os.chmod(root, 0o755)
        os.chmod(sub, 0o755)
        os.chmod(a, 0o644)
        os.chmod(b, 0o640)

        changed, errors = ops_file.apply_chmod([root, root + "/", a, a], 0o750, recursive=True)
        self.assertEqual(errors, [])
        changed_paths = [p for p, _old, _new in changed]
        self.assertEqual(len(changed_paths), len(set(changed_paths)))
        self.assertEqual(set(changed_paths), {root, sub, a, b})
        self.assertEqual([old for p, old, _new in changed if p == a], [0o644])

        # Çakışmalı + çocuk önce sıra ile setPermissions ve geri alma
        for p, m in ((root, 0o755), (sub, 0o755), (a, 0o644), (b, 0o640)):
            os.chmod(p, m)
        self.assertTrue(self.ops.setPermissions([a, root, root + "/", sub], 0o750, True))
        self.ops.undo()
        self.assertEqual(stat.S_IMODE(os.lstat(root).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.lstat(sub).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.lstat(a).st_mode), 0o644)
        self.assertEqual(stat.S_IMODE(os.lstat(b).st_mode), 0o640)


class PasteRaceAndExtractAndUndoTests(Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(QGuiApplication.clipboard().clear)

    def test_paste_confirmed_uses_confirmed_paths_not_changed_clipboard(self):
        src_a = self.write("onaylanan.txt", "birinci")
        src_b = self.write("sonraki.txt", "ikinci")
        dest = os.path.join(self.dir, "hedef")
        os.makedirs(dest)

        ops = self.track_ops(O.FileOps())
        confirms = []
        ops.pasteConfirm.connect(lambda d, p, c: confirms.append((d, list(p), c)))

        md1 = QMimeData()
        md1.setUrls([QUrl.fromLocalFile(src_a)])
        md1.setData("application/x-kde-cutselection", b"1")
        QGuiApplication.clipboard().setMimeData(md1)

        ops.paste(dest)
        self.assertEqual(confirms, [(dest, [src_a], True)])

        # Onay beklenirken pano başka bir dosyayla değiştiriliyor
        md2 = QMimeData()
        md2.setUrls([QUrl.fromLocalFile(src_b)])
        QGuiApplication.clipboard().setMimeData(md2)

        ops.pasteConfirmed(dest)
        self.assertTrue(spin(lambda: not ops.busy))
        self.assertTrue(os.path.exists(os.path.join(dest, "onaylanan.txt")))
        self.assertFalse(os.path.exists(src_a))
        self.assertFalse(os.path.exists(os.path.join(dest, "sonraki.txt")))
        self.assertTrue(os.path.exists(src_b))

    def test_paste_confirmed_without_pending_or_wrong_dest_does_nothing(self):
        src = self.write("sizma.txt", "gizli")
        dest = os.path.join(self.dir, "hedef")
        wrong_dest = os.path.join(self.dir, "yanlis")
        os.makedirs(dest)
        os.makedirs(wrong_dest)

        ops = self.track_ops(O.FileOps())
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(src)])
        md.setData("application/x-kde-cutselection", b"1")
        QGuiApplication.clipboard().setMimeData(md)

        # 1) Bekleyen onay yokken pasteConfirmed panodan hiçbir şey yapıştırmamalı
        ops.pasteConfirmed(dest)
        self.assertFalse(ops.busy)
        self.assertEqual(os.listdir(dest), [])
        self.assertTrue(os.path.exists(src))

        # 2) Onay dest için istendiyse wrong_dest ile çağrıldığında hiçbir şey olmamalı
        ops.paste(dest)
        ops.pasteConfirmed(wrong_dest)
        self.assertFalse(ops.busy)
        self.assertEqual(os.listdir(wrong_dest), [])
        self.assertEqual(os.listdir(dest), [])
        self.assertTrue(os.path.exists(src))

    def test_multi_item_archive_extract_uses_umask_not_0700(self):
        arc = os.path.join(self.dir, "paket.zip")
        with zipfile.ZipFile(arc, "w") as z:
            z.writestr("bir.txt", "1")
            z.writestr("iki.txt", "2")
        dest = os.path.join(self.dir, "cikti")
        os.makedirs(dest)

        old_umask = os.umask(0o022)
        try:
            job = O._Job("extract", [arc], dest)
            out = {"pairs": [], "errors": [], "cancelled": False, "decisions_mount": False}
            job._do_extract(out)
        finally:
            os.umask(old_umask)

        extracted = os.path.join(dest, "paket")
        self.assertTrue(os.path.isdir(extracted))
        self.assertEqual(stat.S_IMODE(os.stat(extracted).st_mode), 0o755)
        self.assertEqual(sorted(os.listdir(extracted)), ["bir.txt", "iki.txt"])

    def test_batch_undo_failure_rolls_back_without_temp_files(self):
        a = self.write("a.txt", "A")
        b = self.write("b.txt", "B")
        ops = self.track_ops(O.FileOps())
        fails = []
        ops.failed.connect(fails.append)
        ops.batchRename([a, b], {"mode": "template", "template": "y_{n}", "start": 1})
        ya, yb = os.path.join(self.dir, "y_1.txt"), os.path.join(self.dir, "y_2.txt")
        self.assertTrue(os.path.exists(ya) and os.path.exists(yb))

        real_rename = os.rename
        tripped = []

        def flaky(src, dst):
            if not tripped and os.path.basename(src).startswith(".arbor-ad-") and os.path.basename(dst) == "b.txt":
                tripped.append(dst)
                raise PermissionError(13, "izin yok")
            return real_rename(src, dst)

        with mock.patch.object(ops_file.os, "rename", flaky):
            ops.undo()
        self.assertEqual(sorted(os.listdir(self.dir)), ["y_1.txt", "y_2.txt"])
        self.assertTrue(fails)
        with open(ya) as fh:
            self.assertEqual(fh.read(), "A")
        with open(yb) as fh:
            self.assertEqual(fh.read(), "B")


class UnifiedTrashTests(Base):
    def setUp(self):
        super().setUp()
        self.home_trash = os.path.join(self.home, ".local", "share", "Trash")
        self.home_files = os.path.join(self.home_trash, "files")
        self.disk1 = os.path.join(self.tmp, "disk1")
        self.disk2 = os.path.join(self.tmp, "disk2")
        uid = os.getuid()
        self.ext1_trash = os.path.join(self.disk1, f".Trash-{uid}")
        self.ext1_files = os.path.join(self.ext1_trash, "files")
        self.ext2_trash = os.path.join(self.disk2, ".Trash", str(uid))
        self.ext2_files = os.path.join(self.ext2_trash, "files")

        old_trash = util.TRASH_FILES
        old_ops_trash = O.TRASH_FILES
        old_mounts = list(util.EXTRA_TRASH_MOUNTS)
        util.TRASH_FILES = self.home_files
        O.TRASH_FILES = self.home_files
        util.EXTRA_TRASH_MOUNTS[:] = [self.disk1, self.disk2]

        def restore():
            util.TRASH_FILES = old_trash
            O.TRASH_FILES = old_ops_trash
            util.EXTRA_TRASH_MOUNTS[:] = old_mounts
        self.addCleanup(restore)

    def _put_trash(self, trash_root, name, rel_or_abs_path):
        fdir = os.path.join(trash_root, "files")
        idir = os.path.join(trash_root, "info")
        os.makedirs(fdir, exist_ok=True)
        os.makedirs(idir, exist_ok=True)
        trashed = self.write(os.path.join(fdir, name), f"icerik-{name}")
        with open(os.path.join(idir, name + ".trashinfo"), "w", encoding="utf-8") as fh:
            fh.write(f"[Trash Info]\nPath={rel_or_abs_path}\nDeletionDate=2026-11-16T08:00:00\n")
        return trashed

    def test_missing_trash_dirs_return_empty_without_error(self):
        m = self.track_model(M.FolderModel())
        m.path = self.home_files
        self.assertTrue(spin(lambda: not m.loading))
        self.assertEqual(m.error, "")
        self.assertEqual(m.rowCount(), 0)

    def test_only_external_trash_exists_when_home_trash_missing(self):
        self._put_trash(self.ext1_trash, "sadece_usb.txt", "usb.txt")
        m = self.track_model(M.FolderModel())
        m.path = self.home_files
        self.assertTrue(spin(lambda: not m.loading))
        self.assertEqual(m.error, "")
        self.assertEqual([m._rows[i].name for i in range(m.rowCount())], ["sadece_usb.txt"])

    def test_unified_listing_watch_count_restore_and_empty(self):
        t_home = self._put_trash(self.home_trash, "ev.txt", os.path.join(self.dir, "ev.txt"))
        t_ext1 = self._put_trash(self.ext1_trash, "harici.txt", "belgeler/harici.txt")
        t_ext2 = self._put_trash(self.ext2_trash, "paylasilan.txt", "alt/paylasilan.txt")
        # Ev çöpünde göreli Path= reddedilmeli
        t_bad = self._put_trash(self.home_trash, "kotu.txt", "goreli/kotu.txt")

        ops = self.track_ops(O.FileOps())
        self.assertTrue(ops.isTrash(self.home_files))
        self.assertTrue(ops.isTrash(self.ext1_files))
        self.assertTrue(ops.isTrash(self.ext2_files))
        self.assertFalse(ops.isTrash(self.dir))
        self.assertEqual(ops.trashCount(), 4)

        m = self.track_model(M.FolderModel())
        m.path = self.home_files
        self.assertTrue(spin(lambda: not m.loading))
        self.assertEqual(m.error, "")
        names = sorted(m._rows[i].name for i in range(m.rowCount()))
        self.assertEqual(names, ["ev.txt", "harici.txt", "kotu.txt", "paylasilan.txt"])
        watched = set(m._watcher.directories())
        self.assertTrue({self.home_files, self.ext1_files, self.ext2_files}.issubset(watched))

        # Başka klasöre geçince tüm çöp izleyicileri temizlenir
        m.path = self.dir
        self.assertTrue(spin(lambda: not m.loading))
        self.assertEqual(m._watcher.directories(), [self.dir])

        # Geri yükleme (harici disklerde göreli yol disk köküne göre çözülür, ev çöpünde göreli yol atlanır)
        self.assertIsNone(ops_file.trashinfo_original(t_bad))
        ops.restoreFromTrash([t_ext1, t_ext2, t_bad])
        self.assertTrue(os.path.exists(os.path.join(self.disk1, "belgeler", "harici.txt")))
        self.assertTrue(os.path.exists(os.path.join(self.disk2, "alt", "paylasilan.txt")))
        self.assertTrue(os.path.exists(t_bad))
        self.assertEqual(ops.trashCount(), 2)

        # Çöpü boşaltma tüm çöp klasörlerini (files, info, expunged, directorysizes) temizler
        os.makedirs(os.path.join(self.ext1_trash, "expunged"), exist_ok=True)
        self.write(os.path.join(self.ext1_trash, "expunged", "artik"), "x")
        self.write(os.path.join(self.home_trash, "directorysizes"), "10 ev.txt\n")
        self.assertTrue(os.path.exists(t_home))

        ops.emptyTrash()
        self.assertTrue(spin(lambda: not ops.busy))
        self.assertEqual(ops.trashCount(), 0)
        self.assertEqual(os.listdir(self.home_files), [])
        self.assertEqual(os.listdir(os.path.join(self.ext1_trash, "expunged")), [])
        self.assertFalse(os.path.exists(os.path.join(self.home_trash, "directorysizes")))

    def test_unified_trash_same_filename_in_different_disks(self):
        orig_home = os.path.join(self.dir, "ev_ic", "ortak.txt")
        t_home = self._put_trash(self.home_trash, "ortak.txt", orig_home)
        t_ext = self._put_trash(self.ext1_trash, "ortak.txt", "usb/ortak.txt")
        with open(t_home, "w") as fh:
            fh.write("ev-icerik")
        with open(t_ext, "w") as fh:
            fh.write("usb-icerik")

        m = self.track_model(M.FolderModel())
        m.path = self.home_files
        self.assertTrue(spin(lambda: not m.loading))
        self.assertEqual(m.rowCount(), 2)
        self.assertEqual(sorted(e.path for e in m._rows), sorted([t_home, t_ext]))

        ops = self.track_ops(O.FileOps())
        ops.restoreFromTrash([t_ext])
        restored_ext = os.path.join(self.disk1, "usb", "ortak.txt")
        self.assertTrue(os.path.exists(restored_ext))
        with open(restored_ext) as fh:
            self.assertEqual(fh.read(), "usb-icerik")
        self.assertTrue(os.path.exists(t_home))
        with open(t_home) as fh:
            self.assertEqual(fh.read(), "ev-icerik")
        self.assertFalse(os.path.exists(orig_home))

        m.refresh()
        self.assertTrue(spin(lambda: not m.loading and m.rowCount() == 1))
        self.assertEqual(m._rows[0].path, t_home)

    def test_trashinfo_fifo_is_refused_without_blocking(self):
        fdir = os.path.join(self.ext1_trash, "files")
        idir = os.path.join(self.ext1_trash, "info")
        os.makedirs(fdir, exist_ok=True)
        os.makedirs(idir, exist_ok=True)
        trashed = self.write(os.path.join(fdir, "boru.txt"), "x")
        fifo_info = os.path.join(idir, "boru.txt.trashinfo")
        os.mkfifo(fifo_info)

        with self.assertRaises(OSError):
            ops_file.trashinfo_original(trashed)

        ops = self.track_ops(O.FileOps())
        fails = []
        ops.failed.connect(fails.append)
        ops.restoreFromTrash([trashed])
        self.assertEqual(len(fails), 1)
        self.assertTrue(os.path.exists(trashed))

        # Sembolik bağ .trashinfo da reddedilmeli
        real_info = self.write(os.path.join(self.tmp, "sahte.trashinfo"), "[Trash Info]\nPath=/etc/passwd\n")
        sym_trashed = self.write(os.path.join(fdir, "bag.txt"), "y")
        os.symlink(real_info, os.path.join(idir, "bag.txt.trashinfo"))
        self.assertIsNone(ops_file.trashinfo_original(sym_trashed))


class PrefsAndJobInfoFixTests(Base):
    def test_per_folder_view_pref(self):
        c = prefs.Config()
        c.reset()
        self.addCleanup(c.reset)
        self.assertTrue(c.perFolderView)
        c.setPerFolderView(False)
        c2 = prefs.Config()
        self.assertFalse(c2.perFolderView)
        c.reset()
        self.assertTrue(prefs.Config().perFolderView)

    def test_jobinfo_does_not_call_self_info(self):
        src = self.write("a.jpg", b"jpg")
        dst = os.path.join(self.dir, "hedef")
        os.makedirs(dst)
        ops = self.track_ops(O.FileOps())
        ops._job = O._Job("copy", [src], dst)
        with mock.patch.object(ops, "info", side_effect=AssertionError("info çağrılmamalı")):
            info = ops.jobInfo
        self.assertTrue(info["srcIcon"].startswith("arbor-folder"))
        self.assertTrue(info["dstIcon"].startswith("arbor-folder"))

        conv = Converter(ops)
        conv._job = _ConvertJob([src], "webp", {}, dst, False)
        with mock.patch.object(ops, "info", side_effect=AssertionError("info çağrılmamalı")):
            cinfo = conv.jobInfo
        self.assertTrue(cinfo["srcIcon"].startswith("arbor-folder"))
        self.assertTrue(cinfo["dstIcon"].startswith("arbor-folder"))


if __name__ == "__main__":
    unittest.main()
