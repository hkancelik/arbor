"""Klasör modelinin hız ve doğruluk testleri.

    python3 -m unittest discover -s tests -v

Hız testleri sabit sınırlara değil, iyileştirmenin kendisine bakar: ertelenen türün eskisiyle aynı sonucu
vermesi, git'in listeyi geciktirmemesi, yavaş klasörün parça parça görünmesi, toplu eklemenin tek sinyal
olması. Süre sınırları bilerek gevşektir (yavaş makinede de geçsin); asıl sınama sinyal sırası ve sayısıdır.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QMimeDatabase, QModelIndex  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from backend import model as M  # noqa: E402

APP = QGuiApplication.instance() or QGuiApplication([])

EXTS = ["txt", "png", "jpg", "pdf", "mp4", "tar.gz", "zip", "py", "md", "html", "svg", "odt", "so.6", "desktop-not", "bin", ""]


def spin(cond, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if cond():
            return True
        time.sleep(0.002)
    QCoreApplication.processEvents()
    return cond()


def make_files(root, n, start=0):
    for i in range(start, start + n):
        ext = EXTS[i % len(EXTS)]
        name = f"dosya_{i}" + (f".{ext}" if ext else "")
        with open(os.path.join(root, name), "wb") as fh:
            fh.write(b"x" * (i % 7))


def load(path, **props):
    m = M.FolderModel()
    for k, v in props.items():
        setattr(m, k, v)
    m.path = path
    assert spin(lambda: not m.loading), "klasör yüklenmedi"
    return m


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)


class LazyTypeTests(TempDirCase):
    """Ertelenen tür bilgisi, hemen hesaplananla her alanda birebir aynı olmalı."""

    def test_lazy_equals_eager(self):
        make_files(self.tmp, 200)
        os.mkdir(os.path.join(self.tmp, "klasor"))
        os.symlink("yok-boyle-bir-dosya", os.path.join(self.tmp, "kirik-baglanti"))
        os.symlink(os.path.join(self.tmp, "klasor"), os.path.join(self.tmp, "klasor-baglantisi"))
        mdb = QMimeDatabase()
        names = sorted(os.listdir(self.tmp))
        self.assertGreater(len(names), 200)
        for name in names:
            p = os.path.join(self.tmp, name)
            eager = M.build_entry(p, name, mdb)
            lazy = M.build_entry(p, name, mdb, lazy=True)
            if not eager.is_dir:
                self.assertTrue(lazy.pending, name)
            M.resolve(lazy)
            self.assertFalse(lazy.pending, name)
            for f in ("mime", "kind", "icon", "thumb", "label", "size", "is_dir", "link", "hidden", "tags"):
                self.assertEqual(getattr(eager, f), getattr(lazy, f), f"{name}: {f}")

    def test_lazy_equals_eager_on_system_dir(self):
        """Gerçek dosyalar: uzantısız, çok noktalı, içeriğiyle anlaşılan türler."""
        root = "/usr/lib"
        if not os.path.isdir(root):
            self.skipTest("/usr/lib yok")
        mdb = QMimeDatabase()
        checked = 0
        with os.scandir(root) as it:
            for de in it:
                eager = M.build_entry(de.path, de.name, mdb, de)
                lazy = M.build_entry(de.path, de.name, mdb, de, lazy=True)
                if eager is None:
                    self.assertIsNone(lazy)
                    continue
                M.resolve(lazy)
                for f in ("mime", "kind", "icon", "thumb", "label"):
                    self.assertEqual(getattr(eager, f), getattr(lazy, f), f"{de.name}: {f}")
                checked += 1
                if checked >= 1500:
                    break
        self.assertGreater(checked, 50)

    def test_desktop_files_are_never_lazy(self):
        """.desktop dosyasının görünen adı türüne bağlı: ertelenirse süzgeç ve sıralama yanlış etiketi görür."""
        p = os.path.join(self.tmp, "x.desktop")
        with open(p, "w") as fh:
            fh.write("[Desktop Entry]\nType=Application\nName=Ornek\nExec=true\n")
        e = M.build_entry(p, "x.desktop", QMimeDatabase(), lazy=True)
        self.assertFalse(e.pending)
        self.assertTrue(e.mime)

    def test_file_icon_is_arbor_object(self):
        """Dosya simgesi Arbor'un kendi nesnesi: "arbor-file:<mime>:<UZANTI>", sistem adları yedek."""
        p = os.path.join(self.tmp, "betik.py")
        with open(p, "w") as fh:
            fh.write("print(1)\n")
        e = M.build_entry(p, "betik.py", QMimeDatabase())
        self.assertTrue(e.icon.startswith("arbor-file:text/x-python:PY|"), e.icon)

    def test_untrusted_desktop_icon_is_arbor_object(self):
        p = os.path.join(self.tmp, "x.desktop")
        with open(p, "w") as fh:
            fh.write("[Desktop Entry]\nType=Application\nName=Ornek\nExec=true\nIcon=firefox\n")
        e = M.build_entry(p, "x.desktop", QMimeDatabase())
        self.assertIn("arbor-file:", e.icon)
        self.assertNotEqual(e.icon.split("|")[0], "application-x-executable")
        self.assertTrue(e.icon.startswith("arbor-file:"), e.icon)
        # "DESKTOP" hapa sığmaz ("DESKT…"): kısayol etiketi "APP"
        self.assertTrue(e.icon.startswith("arbor-file:application/x-executable:APP|"), e.icon)

    def test_trusted_desktop_own_icon_first(self):
        """Güvenilir kısayol kendi simgesini gösterir; yoksa (temada bulunmazsa) Arbor'un nesnesi gelir."""
        from unittest import mock
        p = os.path.join(self.tmp, "y.desktop")
        with open(p, "w") as fh:
            fh.write("[Desktop Entry]\nType=Application\nName=Ornek\nExec=true\nIcon=firefox\n")
        with mock.patch.object(M, "is_trusted_desktop", return_value=True):
            e = M.build_entry(p, "y.desktop", QMimeDatabase())
        names = e.icon.split("|")
        self.assertEqual(names[0], "firefox")
        self.assertTrue(names[1].startswith("arbor-file:"), e.icon)

    def test_roles_resolve_on_read(self):
        make_files(self.tmp, 40)
        m = load(self.tmp)
        self.assertTrue(any(e.pending for e in m._rows), "tür ertelenmemiş")
        for row in range(m.rowCount()):
            idx = m.index(row)
            e = m._rows[row]
            fresh = M.build_entry(e.path, e.name, QMimeDatabase())
            self.assertEqual(m.data(idx, M.ROLE_ID["kind"]), fresh.kind, e.name)
            self.assertEqual(m.data(idx, M.ROLE_ID["mime"]), fresh.mime, e.name)
            self.assertEqual(m.data(idx, M.ROLE_ID["icon"]), fresh.icon, e.name)
            self.assertEqual(m.data(idx, M.ROLE_ID["thumbable"]), fresh.thumb, e.name)
            self.assertFalse(e.pending)

    def test_untouched_rows_stay_pending(self):
        """Erteleme gerçekten iş kaydediyor mu: hiç okunmayan satırlar çözülmemiş kalır."""
        make_files(self.tmp, 300)
        m = load(self.tmp)
        m.data(m.index(0), M.ROLE_ID["kind"])
        pending = sum(1 for e in m._rows if e.pending)
        self.assertEqual(pending, len(m._rows) - 1)

    def test_sort_by_type_matches_eager_order(self):
        make_files(self.tmp, 120)
        mdb = QMimeDatabase()
        ref = sorted((M.build_entry(os.path.join(self.tmp, n), n, mdb) for n in os.listdir(self.tmp)),
                     key=lambda e: (e.kind.casefold(), M.natural_key(e.name)))
        m = load(self.tmp)
        m.sortKey = "type"          # yükleme sonrası değişim: _sorted tüm satırları çözmeli
        self.assertEqual([e.name for e in m._rows], [e.name for e in ref])
        m2 = load(self.tmp, sortKey="type")   # baştan türe göre: yükleyici hemen hesaplar
        self.assertEqual([e.name for e in m2._rows], [e.name for e in ref])
        self.assertFalse(any(e.pending for e in m2._rows))

    def test_filter_and_stats_do_not_resolve(self):
        make_files(self.tmp, 100)
        m = load(self.tmp)
        m.filterText = "dosya_1"
        self.assertGreater(len(m._rows), 0)
        self.assertTrue(all("dosya_1" in e.name for e in m._rows))
        self.assertTrue(any(e.pending for e in m._rows))


class BigFolderTests(TempDirCase):
    def test_5000_files(self):
        make_files(self.tmp, 5000)
        t = time.perf_counter()
        m = load(self.tmp)
        dt = time.perf_counter() - t
        self.assertEqual(m.rowCount(), 5000)
        names = [e.name for e in m._rows]
        self.assertEqual(names, sorted(names, key=M.natural_key))
        self.assertLess(dt, 3.0, f"5000 dosya {dt:.2f} sn")
        print(f"\n    5000 dosyalık klasör, model hazır: {dt * 1000:.0f} ms", end="")

    def test_loader_scan_5000(self):
        """Arka plandaki tarama (ana iş parçacığını tutmaz) kendi başına hızlı olmalı."""
        make_files(self.tmp, 5000)
        got = {}
        ld = M._Loader(1, self.tmp)
        ld.loaded.connect(lambda g, items, err: got.update(items=items, err=err, t=time.perf_counter()))
        t0 = time.perf_counter()
        ld.start()
        self.assertTrue(spin(lambda: "items" in got))
        ld.wait()
        self.assertEqual(len(got["items"]), 5000)
        self.assertEqual(got["err"], "")
        dt = got["t"] - t0
        self.assertLess(dt, 2.0)
        print(f"\n    5000 dosyalık tarama (arka plan): {dt * 1000:.0f} ms", end="")


class PartialTests(TempDirCase):
    def test_slow_scan_shows_first_chunk(self):
        make_files(self.tmp, 200)
        old = (M._Loader.PARTIAL_AFTER, M._Loader.PARTIAL_EVERY)
        M._Loader.PARTIAL_AFTER, M._Loader.PARTIAL_EVERY = 0.0, 16
        self.addCleanup(lambda: setattr(M._Loader, "PARTIAL_AFTER", old[0]) or setattr(M._Loader, "PARTIAL_EVERY", old[1]))
        # bağlantılar örnek yöntemlerine yapılır: sayım için model sınıfındaki yöntem sarılır
        seen = {"partial": 0, "rows_at_partial": -1, "loading_at_partial": None}
        real = M.FolderModel._on_partial

        def spy(self_, gen, items):
            real(self_, gen, items)
            seen["partial"] += 1
            seen["rows_at_partial"] = self_.rowCount()
            seen["loading_at_partial"] = self_.loading
        M.FolderModel._on_partial = spy
        self.addCleanup(setattr, M.FolderModel, "_on_partial", real)
        m = M.FolderModel()
        m.path = self.tmp
        self.assertTrue(spin(lambda: not m.loading and m.rowCount() > 0))
        self.assertEqual(seen["partial"], 1)
        self.assertTrue(seen["loading_at_partial"], "parça gösterilirken yükleme göstergesi sürmeli")
        self.assertGreater(seen["rows_at_partial"], 0)
        self.assertLess(seen["rows_at_partial"], 200)
        self.assertEqual(m.rowCount(), 200)
        names = [e.name for e in m._rows]
        self.assertEqual(len(set(names)), 200, "yinelenen satır")
        self.assertEqual(names, sorted(names, key=M.natural_key))

    def test_refresh_never_resets_view(self):
        """Yenilemede (izleyici) parça göstermek kaydırmayı sıfırlardı: yalnızca ilk yüklemede olur."""
        make_files(self.tmp, 100)
        m = load(self.tmp)
        M._Loader.PARTIAL_AFTER, M._Loader.PARTIAL_EVERY = 0.0, 8
        self.addCleanup(lambda: (setattr(M._Loader, "PARTIAL_AFTER", 0.12), setattr(M._Loader, "PARTIAL_EVERY", 256)))
        resets = []
        m.modelReset.connect(lambda: resets.append(1))
        m.refresh()
        self.assertTrue(spin(lambda: not m.loading))
        self.assertEqual(resets, [])
        self.assertEqual(m.rowCount(), 100)


@unittest.skipUnless(shutil.which("git"), "git yok")
class GitTests(TempDirCase):
    def git(self, *a):
        subprocess.run(["git", "-C", self.tmp, "-c", "user.email=t@t", "-c", "user.name=t", *a], check=True,
                       capture_output=True)

    def make_repo(self):
        self.git("init", "-q", "-b", "ana")
        with open(os.path.join(self.tmp, "izlenen.txt"), "w") as fh:
            fh.write("a")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "ilk")
        with open(os.path.join(self.tmp, "izlenen.txt"), "w") as fh:
            fh.write("degisti")
        with open(os.path.join(self.tmp, "yeni.txt"), "w") as fh:
            fh.write("y")

    def test_list_arrives_before_git(self):
        self.make_repo()
        order = []
        m = M.FolderModel()
        m.statsChanged.connect(lambda: order.append(("rows", m.rowCount())) if m.rowCount() else None)
        m.gitChanged.connect(lambda: order.append(("git", m.gitBranch)) if m.gitBranch else None)
        m.path = self.tmp
        self.assertTrue(spin(lambda: m.gitBranch == "ana"))
        kinds = [k for k, _ in order]
        self.assertIn("rows", kinds)
        self.assertLess(kinds.index("rows"), kinds.index("git"), "liste git'ten önce görünmeli")
        st = {e.name: e.git for e in m._rows}
        self.assertEqual(st["izlenen.txt"], "modified")
        self.assertEqual(st["yeni.txt"], "new")

    def test_git_badges_emit_datachanged_for_git_role(self):
        self.make_repo()
        m = M.FolderModel()
        roles = []
        m.dataChanged.connect(lambda a, b, r=None: roles.append(list(r or [])))
        m.path = self.tmp
        self.assertTrue(spin(lambda: m.gitBranch == "ana"))
        self.assertTrue(any(M.ROLE_ID["git"] in r for r in roles), "git rolü için dataChanged yok")

    def test_not_a_repo_has_no_branch(self):
        make_files(self.tmp, 5)
        m = load(self.tmp)
        spin(lambda: False, 0.3)
        self.assertEqual(m.gitBranch, "")

    def test_refresh_keeps_badges_without_flicker(self):
        self.make_repo()
        m = M.FolderModel()
        m.path = self.tmp
        self.assertTrue(spin(lambda: m.gitBranch == "ana"))
        gits = []
        m.dataChanged.connect(lambda a, b, r=None: gits.append((a.row(), b.row(), list(r or []))))
        seen = []
        orig = M.FolderModel._on_git

        def spy(self_, gen, gi):
            seen.append({e.name: e.git for e in self_._rows})   # git sonucu gelmeden önceki rozetler
            orig(self_, gen, gi)
        M.FolderModel._on_git = spy
        self.addCleanup(setattr, M.FolderModel, "_on_git", orig)
        m = M.FolderModel()
        m.path = self.tmp
        self.assertTrue(spin(lambda: m.gitBranch == "ana"))
        seen.clear()
        m.refresh()
        self.assertTrue(spin(lambda: bool(seen)))
        self.assertEqual(seen[0]["izlenen.txt"], "modified", "yenilemede rozet git sonucundan önce kayboldu")
        self.assertEqual(seen[0]["yeni.txt"], "new")

    def test_branch_cleared_when_leaving_repo(self):
        self.make_repo()
        m = M.FolderModel()
        m.path = self.tmp
        self.assertTrue(spin(lambda: m.gitBranch == "ana"))
        other = tempfile.mkdtemp(prefix="arbor-nogit-")
        self.addCleanup(shutil.rmtree, other, True)
        m.path = other
        self.assertEqual(m.gitBranch, "", "dal adı eski klasörden kaldı")
        self.assertTrue(spin(lambda: not m.loading))
        spin(lambda: False, 0.3)
        self.assertEqual(m.gitBranch, "")

    def test_stale_git_result_is_ignored(self):
        self.make_repo()
        m = M.FolderModel()
        m.path = self.tmp
        self.assertTrue(spin(lambda: m.gitBranch == "ana"))
        before = {e.name: e.git for e in m._rows}
        m._on_git(m._gen - 1, {"branch": "eski", "status": {"izlenen.txt": "conflict"}})
        self.assertEqual({e.name: e.git for e in m._rows}, before)
        self.assertEqual(m.gitBranch, "ana")


class BulkInsertTests(TempDirCase):
    def test_many_new_files_insert_in_few_signals(self):
        make_files(self.tmp, 50)
        m = load(self.tmp)
        inserts, resets = [], []
        m.rowsAboutToBeInserted.connect(lambda p, a, b: inserts.append((a, b)))
        m.modelReset.connect(lambda: resets.append(1))
        make_files(self.tmp, 3000, start=1000)
        m.refresh()
        self.assertTrue(spin(lambda: not m.loading and m.rowCount() == 3050))
        self.assertEqual(resets, [])
        self.assertLessEqual(len(inserts), 60, f"{len(inserts)} ayrı ekleme sinyali")
        names = [e.name for e in m._rows]
        self.assertEqual(names, sorted(names, key=M.natural_key))
        self.assertEqual(len(set(names)), 3050)

    def test_insert_and_remove_mix_keeps_order(self):
        make_files(self.tmp, 80)
        m = load(self.tmp)
        for i in range(0, 80, 3):
            for n in os.listdir(self.tmp):
                if n.startswith(f"dosya_{i}."):
                    os.remove(os.path.join(self.tmp, n))
        make_files(self.tmp, 40, start=500)
        m.refresh()
        want = sorted(os.listdir(self.tmp), key=M.natural_key)
        self.assertTrue(spin(lambda: not m.loading and m.rowCount() == len(want)))
        self.assertEqual([e.name for e in m._rows], want)

    def test_rowcount_matches_signals(self):
        """beginInsertRows/endInsertRows ile rowCount tutarlı mı (QAbstractItemModelTester)."""
        try:
            from PySide6.QtTest import QAbstractItemModelTester
        except ImportError:
            self.skipTest("QtTest yok")
        make_files(self.tmp, 30)
        m = M.FolderModel()
        QAbstractItemModelTester(m, QAbstractItemModelTester.FailureReportingMode.Fatal)
        m.path = self.tmp
        self.assertTrue(spin(lambda: not m.loading))
        make_files(self.tmp, 200, start=100)
        m.refresh()
        self.assertTrue(spin(lambda: not m.loading and m.rowCount() == 230))
        self.assertEqual(m.rowCount(QModelIndex()), 230)


class PlacesScanTests(unittest.TestCase):
    """Sürücü taraması (statfs/lsblk) arayüz iş parçacığını tutmamalı."""

    def make(self, compute):
        from backend import places
        orig = places.Places._compute_drives
        places.Places._compute_drives = compute
        self.addCleanup(setattr, places.Places, "_compute_drives", orig)
        return places.Places

    def test_slow_scan_does_not_block_constructor(self):
        calls = []

        def slow(self_):
            calls.append(threading.get_ident())
            time.sleep(0.4)
            return [{"name": "Disk", "path": "/x", "device": "/dev/x", "mounted": True, "icon": "drive-harddisk",
                     "removable": False, "used": 0.5, "freeText": "", "totalText": ""}]
        P = self.make(slow)
        t = time.perf_counter()
        p = P()
        dt = time.perf_counter() - t
        self.assertLess(dt, 0.2, f"Places() {dt * 1000:.0f} ms bekledi")
        self.assertEqual(p.drives, [])
        self.assertTrue(spin(lambda: len(p.drives) == 1, 3.0))
        self.assertNotEqual(calls[0], threading.get_ident(), "tarama ana iş parçacığında çalıştı")
        p._timer.stop()

    def test_overlapping_requests_coalesce(self):
        runs = []

        def slow(self_):
            runs.append(1)
            time.sleep(0.15)
            return []
        P = self.make(slow)
        p = P()
        p._timer.stop()
        for _ in range(10):
            p._scan_drives()
        self.assertTrue(spin(lambda: len(runs) >= 2 and not p._scan_running, 3.0))
        spin(lambda: False, 0.3)
        self.assertEqual(len(runs), 2, "10 istek tek bir ek taramaya birleşmeli")

    def test_scan_error_does_not_wedge_scanner(self):
        n = []

        def flaky(self_):
            n.append(1)
            if len(n) == 1:
                raise RuntimeError("lsblk yok")
            return []
        P = self.make(flaky)
        p = P()
        p._timer.stop()
        self.assertTrue(spin(lambda: len(n) >= 1 and not p._scan_running, 3.0))
        p._scan_drives()
        self.assertTrue(spin(lambda: len(n) == 2, 3.0), "hatadan sonra tarama bir daha çalışmadı")

    def test_paused_stops_scanning_and_resume_rescans(self):
        n = []

        def count(self_):
            n.append(1)
            return []
        P = self.make(count)
        p = P()
        self.assertTrue(spin(lambda: len(n) == 1 and not p._scan_running, 3.0))
        p.setPaused(True)
        p._scan_drives()
        spin(lambda: False, 0.2)
        self.assertEqual(len(n), 1)
        self.assertFalse(p._timer.isActive())
        p.setPaused(False)
        self.assertTrue(spin(lambda: len(n) == 2, 3.0))
        self.assertTrue(p._timer.isActive())
        p._timer.stop()

    def test_real_scan_matches_shape(self):
        from backend import places
        p = places.Places()
        p._timer.stop()
        self.assertTrue(spin(lambda: not p._scan_running, 10.0))
        self.assertTrue(p.drives, "gerçek tarama hiç sürücü bulmadı")
        for d in p.drives:
            for k in ("name", "path", "device", "mounted", "icon", "used", "freeText"):
                self.assertIn(k, d)


class PlacesLegacyIconTests(unittest.TestCase):
    def test_saved_breeze_names_become_own_folders(self):
        from backend import foldericons, places
        self.assertEqual(foldericons.migrate_name("folder-documents"), "arbor-folder:documents:|folder-documents")
        self.assertEqual(foldericons.migrate_name("folder-development|text-x-script"),
                         "arbor-folder:code:|folder-development|text-x-script")
        self.assertEqual(foldericons.migrate_name("arbor-folder:music:"), "arbor-folder:music:")
        self.assertEqual(foldericons.migrate_name("drive-harddisk"), "drive-harddisk")
        p = places.Places.__new__(places.Places)
        p._over = {"k": {"icon": "folder-pictures"}}
        p._key = lambda e: "k"
        out = places.Places._decorate(p, [{"name": "x", "path": "/x", "icon": "arbor-folder:pictures:|folder"}])
        self.assertTrue(out[0]["icon"].startswith("arbor-folder:pictures:|folder-pictures|"), out[0]["icon"])


class CloudStartupTests(unittest.TestCase):
    def test_conf_path_guess(self):
        from backend import cloud
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ)
            try:
                os.environ["RCLONE_CONFIG"] = os.path.join(d, "ozel.conf")
                self.assertEqual(cloud._guess_conf_path(), os.path.join(d, "ozel.conf"))
                del os.environ["RCLONE_CONFIG"]
                os.environ["XDG_CONFIG_HOME"] = d
                default = os.path.join(d, "rclone", "rclone.conf")
                self.assertEqual(cloud._guess_conf_path(), default)   # dosya yok: rclone'un varsayılan yolu
                with open(os.path.join(d, "eski.conf"), "w") as fh:
                    fh.write("[a]\n")
                home = os.environ.get("HOME")
                os.environ["HOME"] = d
                try:
                    os.replace(os.path.join(d, "eski.conf"), os.path.join(d, ".rclone.conf"))
                    self.assertEqual(cloud._guess_conf_path(), os.path.join(d, ".rclone.conf"))
                finally:
                    os.environ["HOME"] = home
                os.remove(os.path.join(d, ".rclone.conf"))
                os.makedirs(os.path.join(d, "rclone"))
                with open(os.path.join(d, "rclone", "rclone.conf"), "w") as fh:
                    fh.write("[a]\ntype = drive\n")
                self.assertEqual(cloud._guess_conf_path(), os.path.join(d, "rclone", "rclone.conf"))
            finally:
                os.environ.clear()
                os.environ.update(env)

    def test_constructor_does_not_wait_for_rclone(self):
        from backend import cloud
        if not shutil.which("rclone"):
            self.skipTest("rclone yok")
        main_thread = threading.get_ident()
        calls = []
        real = cloud.Cloud._query_remotes

        def slow(self_):
            calls.append(threading.get_ident())
            time.sleep(0.4)
            return [("deneme", "drive")], True
        cloud.Cloud._query_remotes = slow
        self.addCleanup(setattr, cloud.Cloud, "_query_remotes", real)
        saved = {}
        orig_run = cloud.subprocess.run

        def no_subprocess(*a, **k):
            saved["called"] = a
            raise AssertionError("açılışta rclone çalıştırılmamalı")
        cloud.subprocess.run = no_subprocess
        self.addCleanup(setattr, cloud.subprocess, "run", orig_run)
        t = time.perf_counter()
        c = cloud.Cloud()
        dt = time.perf_counter() - t
        self.assertLess(dt, 0.2, f"Cloud() {dt * 1000:.0f} ms bekledi")
        if calls:   # kilitli değilse arka plan çağrısı ana iş parçacığında olmamalı
            self.assertTrue(spin(lambda: any(r["name"] == "deneme" for r in c._remotes), 3.0))
            self.assertNotIn(main_thread, calls)
        self.assertNotIn("called", saved)


if __name__ == "__main__":
    unittest.main()
