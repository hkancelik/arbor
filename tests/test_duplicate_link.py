"""Çoğalt ve Bağlantı oluştur: aynı klasörde kopya/sembolik bağ, geri alma, güvenlik kuralları, sürükle-bırak.

    python3 -m unittest tests.test_duplicate_link -v

Testler yalnızca geçici klasörlerde çalışır; geri alma testleri çöpü de geçici bir ev klasörüne yönlendirir.
"""
import os
import shutil
import stat
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from backend import ops as O  # noqa: E402

APP = QGuiApplication.instance() or QGuiApplication([])


def spin(cond, timeout=10.0):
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
        self.tmp = tempfile.mkdtemp(prefix="arbor-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        # çöp (geri alma) geçici ev klasörüne gitsin: QFile.moveToTrash ev ve XDG_DATA_HOME'a bakar
        self.home = os.path.join(self.tmp, "ev")
        for sub in ("files", "info"):    # Qt boş bir ev klasöründe çöp klasörünü kendisi kuramıyor
            os.makedirs(os.path.join(self.home, ".local", "share", "Trash", sub))
        old ={k: os.environ.get(k) for k in ("HOME", "XDG_DATA_HOME")}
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
        self.ops = O.FileOps()
        self.notes, self.fails, self.reveals = [], [], []
        self.ops.notify.connect(lambda m, u: self.notes.append((m, u)))
        self.ops.failed.connect(self.fails.append)
        self.ops.revealed.connect(lambda d, n: self.reveals.append((d, n)))

    def write(self, name, data="merhaba"):
        p = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(data)
        return p

    def wait_idle(self):
        self.assertTrue(spin(lambda: not self.ops.busy), "iş bitmedi")


class DuplicateTests(Base):
    def test_file_gets_numbered_copy_in_same_folder(self):
        src = self.write("rapor.txt", "içerik")
        self.ops.duplicate([src])
        self.wait_idle()
        dup = os.path.join(self.dir, "rapor (2).txt")
        self.assertTrue(os.path.isfile(dup))
        with open(dup) as f:
            self.assertEqual(f.read(), "içerik")
        self.assertTrue(os.path.isfile(src))
        self.assertEqual(self.fails, [])
        self.assertEqual(self.reveals, [(self.dir, "rapor (2).txt")])
        self.assertTrue(self.ops.canUndo)

    def test_second_duplicate_gets_next_number(self):
        src = self.write("a.tar.gz")
        self.ops.duplicate([src])
        self.wait_idle()
        self.ops.duplicate([src])
        self.wait_idle()
        self.assertTrue(os.path.exists(os.path.join(self.dir, "a (2).tar.gz")))
        self.assertTrue(os.path.exists(os.path.join(self.dir, "a (3).tar.gz")))

    def test_folder_is_copied_recursively_without_following_links(self):
        self.write("proje/alt/not.txt", "x")
        secret = os.path.join(self.tmp, "gizli.txt")
        with open(secret, "w") as f:
            f.write("gizli")
        os.symlink(secret, os.path.join(self.dir, "proje", "bag.txt"))
        os.mkfifo(os.path.join(self.dir, "proje", "boru"))
        self.ops.duplicate([os.path.join(self.dir, "proje")])
        self.wait_idle()
        dup = os.path.join(self.dir, "proje (2)")
        self.assertTrue(os.path.isfile(os.path.join(dup, "alt", "not.txt")))
        # bağlantı izlenmez, bağlantı olarak kopyalanır
        self.assertTrue(os.path.islink(os.path.join(dup, "bag.txt")))
        self.assertEqual(os.readlink(os.path.join(dup, "bag.txt")), secret)
        # FIFO açılmaz (iş takılmaz), yeniden oluşturulur
        self.assertTrue(stat.S_ISFIFO(os.lstat(os.path.join(dup, "boru")).st_mode))
        self.assertEqual(self.fails, [])

    def test_symlink_to_ancestor_folder_is_duplicated_as_link(self):
        link = os.path.join(self.dir, "yukari")
        os.symlink(self.home, link)
        self.ops.duplicate([link])
        self.wait_idle()
        dup = os.path.join(self.dir, "yukari (2)")
        self.assertTrue(os.path.islink(dup))
        self.assertEqual(os.readlink(dup), self.home)
        self.assertEqual(self.fails, [])

    def test_device_file_is_refused(self):
        if not os.path.exists("/dev/null"):
            self.skipTest("/dev/null yok")
        link_dir = os.path.join(self.dir, "aygitli")
        os.makedirs(link_dir)
        # aygıt dosyası oluşturmak yetki ister; sokete bakılır (aynı kural: "özel dosya")
        import socket
        sp = os.path.join(link_dir, "s.sock")
        s = socket.socket(socket.AF_UNIX)
        s.bind(sp)
        self.addCleanup(s.close)
        self.ops.duplicate([sp])
        self.wait_idle()
        self.assertFalse(os.path.lexists(os.path.join(link_dir, "s (2).sock")))
        self.assertEqual(len(self.fails), 1)

    def test_multiple_items_all_selected(self):
        a, b = self.write("a.txt"), self.write("b.txt")
        self.ops.duplicate([a, b])
        self.wait_idle()
        self.assertEqual(self.reveals, [(self.dir, "a (2).txt\nb (2).txt")])

    def test_undo_moves_copies_to_trash(self):
        src = self.write("rapor.txt")
        self.ops.duplicate([src])
        self.wait_idle()
        dup = os.path.join(self.dir, "rapor (2).txt")
        self.assertIn("çoğaltma", self.ops.undoText)
        self.ops.undo()
        self.assertFalse(os.path.lexists(dup))
        self.assertTrue(os.path.isfile(src))
        trash = os.path.join(os.environ["XDG_DATA_HOME"], "Trash", "files")
        self.assertIn("rapor (2).txt", os.listdir(trash))

    def test_read_only_folder_shows_error(self):
        if os.geteuid() == 0:
            self.skipTest("root her yere yazabilir")
        src = self.write("rapor.txt")
        os.chmod(self.dir, 0o555)
        self.addCleanup(os.chmod, self.dir, 0o755)
        self.ops.duplicate([src])
        self.assertFalse(self.ops.busy)
        self.assertEqual(len(self.fails), 1)
        self.assertIn("yazma izniniz yok", self.fails[0])

    def test_trash_items_are_refused(self):
        trash = os.path.join(self.tmp, "cop", "files")
        os.makedirs(trash)
        p = os.path.join(trash, "eski.txt")
        open(p, "w").close()
        old = O.TRASH_FILES
        O.TRASH_FILES = trash
        self.addCleanup(setattr, O, "TRASH_FILES", old)
        self.ops.duplicate([p])
        self.assertFalse(self.ops.busy)
        self.assertEqual(os.listdir(trash), ["eski.txt"])
        self.assertEqual(len(self.fails), 1)
        self.assertIn("Çöp", self.fails[0])


class LinkTests(Base):
    def test_file_link_keeps_extension_and_absolute_target(self):
        src = self.write("rapor.pdf")
        self.ops.makeLinks([src])
        link = os.path.join(self.dir, "rapor (bağlantı).pdf")
        self.assertTrue(os.path.islink(link))
        self.assertEqual(os.readlink(link), src)
        self.assertTrue(os.path.isabs(os.readlink(link)))
        self.assertEqual(self.reveals, [(self.dir, "rapor (bağlantı).pdf")])
        self.assertEqual(self.fails, [])

    def test_folder_link_and_repeat_gets_number(self):
        d = os.path.join(self.dir, "Belgeler.eski")
        os.makedirs(d)
        self.ops.makeLinks([d])
        self.ops.makeLinks([d])
        self.assertTrue(os.path.islink(os.path.join(self.dir, "Belgeler.eski (bağlantı)")))
        self.assertTrue(os.path.islink(os.path.join(self.dir, "Belgeler.eski (bağlantı) (2)")))

    def test_undo_removes_link_not_target(self):
        src = self.write("rapor.txt")
        self.ops.makeLinks([src])
        link = os.path.join(self.dir, "rapor (bağlantı).txt")
        self.assertTrue(self.ops.canUndo)
        self.ops.undo()
        self.assertFalse(os.path.lexists(link))
        self.assertTrue(os.path.isfile(src))

    def test_read_only_folder_shows_error(self):
        if os.geteuid() == 0:
            self.skipTest("root her yere yazabilir")
        src = self.write("rapor.txt")
        os.chmod(self.dir, 0o555)
        self.addCleanup(os.chmod, self.dir, 0o755)
        self.ops.makeLinks([src])
        self.assertEqual(len(self.fails), 1)
        self.assertIn("yazma izniniz yok", self.fails[0])
        self.assertFalse(self.ops.canUndo)

    def test_remote_location_is_refused(self):
        src = self.write("rapor.txt")
        self.ops._is_remote_dest = lambda d: True
        self.ops.makeLinks([src])
        self.assertEqual(os.listdir(self.dir), ["rapor.txt"])
        self.assertEqual(len(self.fails), 1)
        self.assertIn("ağ", self.fails[0])


class DropTests(Base):
    def test_ctrl_shift_drop_links_into_target(self):
        src = self.write("rapor.txt")
        dest = os.path.join(self.home, "hedef")
        os.makedirs(dest)
        self.ops._drop_with([src], dest, Qt.ControlModifier | Qt.ShiftModifier)
        link = os.path.join(dest, "rapor.txt")
        self.assertTrue(os.path.islink(link))
        self.assertEqual(os.readlink(link), src)
        self.assertTrue(os.path.isfile(src))
        self.assertFalse(self.ops.busy)

    def test_ctrl_shift_drop_name_clash_gets_number(self):
        src = self.write("rapor.txt")
        dest = os.path.join(self.home, "hedef")
        os.makedirs(dest)
        open(os.path.join(dest, "rapor.txt"), "w").close()
        self.ops._drop_with([src], dest, Qt.ControlModifier | Qt.ShiftModifier)
        self.assertTrue(os.path.islink(os.path.join(dest, "rapor (2).txt")))

    def test_ctrl_drop_still_copies(self):
        src = self.write("rapor.txt")
        dest = os.path.join(self.home, "hedef")
        os.makedirs(dest)
        self.ops._drop_with([src], dest, Qt.ControlModifier)
        self.wait_idle()
        p = os.path.join(dest, "rapor.txt")
        self.assertTrue(os.path.isfile(p) and not os.path.islink(p))
        self.assertTrue(os.path.isfile(src))


class FocusManyTests(Base):
    def test_focus_name_with_several_names_selects_all(self):
        from backend import model as M
        a, b = self.write("a.txt"), self.write("b.txt")
        self.write("c.txt")
        m = M.FolderModel()
        m.path = self.dir
        self.assertTrue(spin(lambda: not m.loading))
        m.focusName = "a.txt\nb.txt"
        m.refresh()
        self.assertTrue(spin(lambda: m.selectionCount == 2))
        self.assertEqual(sorted(m.selectedPaths()), [a, b])


if __name__ == "__main__":
    unittest.main()
