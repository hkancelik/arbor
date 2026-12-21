"""Çoklu disk çöp, MTP algılama/bağlama ve klasör görünüm hafızası testleri.

    QT_QPA_PLATFORM=offscreen python3 -m unittest tests.test_critical_trash_mtp -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_cfg = tempfile.TemporaryDirectory(prefix="arbor-crit-cfg-")
os.environ["XDG_CONFIG_HOME"] = _cfg.name

from PySide6.QtCore import QCoreApplication, QSettings  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(sys.argv)
app.setOrganizationName("Arbor")

from backend import places, trashkeeper, util  # noqa: E402
from backend.i18n import tr  # noqa: E402

DAY = trashkeeper.DAY
NOW = time.mktime((2026, 11, 10, 12, 0, 0, 0, 0, -1))


def spin(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if cond():
            return True
        time.sleep(0.005)
    QCoreApplication.processEvents()
    return cond()


def _make_trash_item(files_dir, name, age_days, size=100, directory=False):
    os.makedirs(files_dir, exist_ok=True)
    info_dir = os.path.join(os.path.dirname(os.path.normpath(files_dir)), "info")
    os.makedirs(info_dir, exist_ok=True)
    p = os.path.join(files_dir, name)
    if directory:
        os.makedirs(p, exist_ok=True)
        with open(os.path.join(p, "data"), "wb") as fh:
            fh.write(b"a" * size)
    else:
        with open(p, "wb") as fh:
            fh.write(b"a" * size)
    when = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(NOW - age_days * DAY))
    info_path = os.path.join(info_dir, name + ".trashinfo")
    with open(info_path, "w", encoding="utf-8") as fh:
        fh.write(f"[Trash Info]\nPath=/x/{name}\nDeletionDate={when}\n")
    return p, info_path


class MultiDiskTrashDirTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-trash-dirs-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.uid = os.getuid()
        self.home_trash = os.path.join(self.tmp, "home", ".local", "share", "Trash", "files")
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(util, "TRASH_FILES", self.home_trash).start()
        mock.patch.object(util, "EXTRA_TRASH_MOUNTS", []).start()
        self._old_env = os.environ.get("ARBOR_TRASH_MOUNTS")
        os.environ.pop("ARBOR_TRASH_MOUNTS", None)
        self.addCleanup(self._restore_env)

    def _restore_env(self):
        if self._old_env is None:
            os.environ.pop("ARBOR_TRASH_MOUNTS", None)
        else:
            os.environ["ARBOR_TRASH_MOUNTS"] = self._old_env

    def test_first_element_is_always_trash_files_even_when_missing(self):
        with mock.patch.object(util.QStorageInfo, "mountedVolumes", return_value=[]):
            dirs = util.all_trash_files_dirs()
        self.assertEqual(dirs, [self.home_trash])
        self.assertTrue(util.is_trash_dir(self.home_trash))
        self.assertTrue(util.is_trash_dir(self.home_trash + "/"))

    def test_detects_dot_trash_uid_variants_and_deduplicates_mounts(self):
        m1 = os.path.join(self.tmp, "mnt1")
        m2 = os.path.join(self.tmp, "mnt2")
        m1_alias = os.path.join(self.tmp, "mnt1_link")
        t1 = os.path.join(m1, f".Trash-{self.uid}", "files")
        t2 = os.path.join(m2, ".Trash", str(self.uid), "files")
        os.makedirs(t1)
        os.makedirs(t2)
        os.symlink(m1, m1_alias)

        # m3 içinde files dizin değil sıradan dosya: atlanmalı
        m3 = os.path.join(self.tmp, "mnt3")
        os.makedirs(os.path.join(m3, f".Trash-{self.uid}"))
        with open(os.path.join(m3, f".Trash-{self.uid}", "files"), "w") as fh:
            fh.write("not a dir")

        fake_vol = mock.Mock()
        fake_vol.isValid.return_value = True
        fake_vol.isReady.return_value = True
        fake_vol.rootPath.return_value = m1

        bad_vol = mock.Mock()
        bad_vol.isValid.return_value = True
        bad_vol.isReady.return_value = False
        bad_vol.rootPath.return_value = m3

        util.EXTRA_TRASH_MOUNTS[:] = [m1_alias, m3, ""]
        os.environ["ARBOR_TRASH_MOUNTS"] = f"{m2}{os.pathsep}{os.pathsep}{m1}"

        with mock.patch.object(util.QStorageInfo, "mountedVolumes", return_value=[fake_vol, bad_vol]):
            dirs = util.all_trash_files_dirs()

        self.assertEqual(dirs[0], self.home_trash)
        self.assertEqual(dirs[1:], [t1, t2])
        self.assertTrue(util.is_trash_dir(t1))
        self.assertTrue(util.is_trash_dir(t2))
        self.assertTrue(util.is_trash_dir(os.path.join(m1_alias, f".Trash-{self.uid}", "files")))
        self.assertFalse(util.is_trash_dir(os.path.dirname(t1)))
        self.assertFalse(util.is_trash_dir(""))
        self.assertFalse(util.is_trash_dir(None))
        self.assertFalse(util.is_trash_dir(os.path.join(t1, "inside")))


class MultiDiskSweepTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-sweep-multi-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.uid = os.getuid()
        self.home_trash = os.path.join(self.tmp, "home", "Trash", "files")
        self.disk_a = os.path.join(self.tmp, "diskA")
        self.disk_b = os.path.join(self.tmp, "diskB")
        self.trash_a = os.path.join(self.disk_a, f".Trash-{self.uid}", "files")
        self.trash_b = os.path.join(self.disk_b, ".Trash", str(self.uid), "files")
        os.makedirs(self.home_trash)
        os.makedirs(self.trash_a)
        os.makedirs(self.trash_b)

    def test_sweep_across_all_mounts_age_and_size_order(self):
        h_old, h_old_i = _make_trash_item(self.home_trash, "home_old", 40, 200)
        h_new, h_new_i = _make_trash_item(self.home_trash, "home_new", 2, 300)
        a_old, a_old_i = _make_trash_item(self.trash_a, "usb_very_old", 50, 250, directory=True)
        a_old_size = trashkeeper._size(a_old)
        a_mid, a_mid_i = _make_trash_item(self.trash_a, "usb_mid", 10, 300)
        b_mid, b_mid_i = _make_trash_item(self.trash_b, "sd_older", 15, 300)
        b_new, b_new_i = _make_trash_item(self.trash_b, "sd_newest", 1, 300)

        with mock.patch.object(util, "TRASH_FILES", self.home_trash), \
             mock.patch.object(trashkeeper, "TRASH_FILES", self.home_trash), \
             mock.patch.object(util, "EXTRA_TRASH_MOUNTS", [self.disk_a, self.disk_b]), \
             mock.patch.object(util.QStorageInfo, "mountedVolumes", return_value=[]):
            res = trashkeeper.sweep(30, 700, "delete", files_dir=None, now=NOW)

        # Yaş sınırından: home_old (40g, 200B) ve usb_very_old (50g, a_old_size) silinir -> kalan 1200B.
        # Boyut sınırından (700B): en eski kalan sd_older (15g, 300B) ve usb_mid (10g, 300B) silinir -> kalan 600B.
        self.assertEqual(res["removed"], 4)
        self.assertEqual(res["freed"], 200 + a_old_size + 300 + 300)
        self.assertEqual(res["size"], 600)
        self.assertEqual(res["over"], 0)
        for gone in (h_old, h_old_i, a_old, a_old_i, b_mid, b_mid_i, a_mid, a_mid_i):
            self.assertFalse(os.path.exists(gone), f"silinmeliydi: {gone}")
        for kept in (h_new, h_new_i, b_new, b_new_i):
            self.assertTrue(os.path.exists(kept), f"kalmalıydı: {kept}")

    def test_sweep_warn_mode_reports_total_over_across_disks(self):
        _make_trash_item(self.home_trash, "a", 3, 400)
        _make_trash_item(self.trash_a, "b", 4, 500)
        with mock.patch.object(util, "TRASH_FILES", self.home_trash), \
             mock.patch.object(util, "EXTRA_TRASH_MOUNTS", [self.disk_a]), \
             mock.patch.object(util.QStorageInfo, "mountedVolumes", return_value=[]):
            res = trashkeeper.sweep(0, 600, "warn", files_dir=None, now=NOW)
        self.assertEqual(res, {"removed": 0, "freed": 0, "size": 900, "over": 300})

    def test_sweep_with_explicit_files_dir_ignores_other_disks(self):
        _make_trash_item(self.home_trash, "h1", 90, 500)
        _make_trash_item(self.trash_a, "a1", 90, 500)
        with mock.patch.object(util, "TRASH_FILES", self.home_trash), \
             mock.patch.object(util, "EXTRA_TRASH_MOUNTS", [self.disk_a]):
            res = trashkeeper.sweep(30, 0, "delete", files_dir=self.trash_a, now=NOW)
        self.assertEqual(res["removed"], 1)
        self.assertTrue(os.path.exists(os.path.join(self.home_trash, "h1")))
        self.assertFalse(os.path.exists(os.path.join(self.trash_a, "a1")))


class MtpDetectionAndMountTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-mtp-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.sysfs = os.path.join(self.tmp, "sysfs")
        self.runtime = os.path.join(self.tmp, "runtime")
        os.makedirs(self.sysfs)
        os.makedirs(self.runtime)
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(places, "SYSFS_USB_DIR", self.sysfs).start()
        mock.patch.object(places, "RUNTIME_USER_DIR", self.runtime).start()

    def _make_usb(self, name, *, iface_text=None, cls=None, sub=None, proto=None,
                  manufacturer=None, product=None, busnum=None, devnum=None, serial=None,
                  sibling_iface=False):
        dev = os.path.join(self.sysfs, name)
        os.makedirs(dev, exist_ok=True)
        for fname, val in (("manufacturer", manufacturer), ("product", product),
                           ("busnum", busnum), ("devnum", devnum), ("serial", serial)):
            if val is not None:
                mode = "wb" if isinstance(val, bytes) else "w"
                kw = {} if isinstance(val, bytes) else {"encoding": "utf-8"}
                with open(os.path.join(dev, fname), mode, **kw) as fh:
                    fh.write(val)
        iface_dir = os.path.join(self.sysfs if sibling_iface else dev, f"{name}:1.0")
        os.makedirs(iface_dir, exist_ok=True)
        for fname, val in (("interface", iface_text), ("bInterfaceClass", cls),
                           ("bInterfaceSubClass", sub), ("bInterfaceProtocol", proto)):
            if val is not None:
                mode = "wb" if isinstance(val, bytes) else "w"
                kw = {} if isinstance(val, bytes) else {"encoding": "utf-8"}
                with open(os.path.join(iface_dir, fname), mode, **kw) as fh:
                    fh.write(val)

    def test_detects_unmounted_sysfs_by_interface_and_class_and_ignores_non_mtp(self):
        self._make_usb("1-2", iface_text="MTP\n", manufacturer="Google\n", product="Pixel 7\n",
                       busnum="1\n", devnum="5\n", serial="SER123\n")
        self._make_usb("2-1", cls="06", sub="01", proto="01", manufacturer="Xiaomi",
                       product="Xiaomi 14", busnum="2", devnum="3", sibling_iface=True)
        self._make_usb("3-1", iface_text="USB Mass Storage", cls="08", sub="06", proto="50",
                       manufacturer="SanDisk", product="Cruzer", busnum="3", devnum="2")

        devs = places._mtp_devices()
        self.assertEqual(len(devs), 2)
        by_name = {d["name"]: d for d in devs}
        self.assertIn("Google Pixel 7", by_name)
        self.assertIn("Xiaomi 14", by_name)
        for d in devs:
            self.assertFalse(d["mounted"])
            self.assertEqual(d["path"], "")
            self.assertTrue(d["device"].startswith("mtp://"))
            self.assertEqual(d["icon"], "smartphone|phone|drive-removable-media-usb")
            self.assertTrue(d["removable"])
            self.assertEqual(d["used"], 0)
            self.assertEqual(d["freeText"], tr("bağlı değil"))
            self.assertEqual(d["totalText"], "")

    def test_corrupt_sysfs_files_never_crash(self):
        self._make_usb("1-9", iface_text=b"\xff\xfe\x00bad", cls="06", sub="01", proto="01",
                       manufacturer=b"\xff\xfe", product=b"\x80\x81", busnum=b"\xff", devnum="7", serial=b"\xff")
        self._make_usb("1-8", iface_text=b"\xff\xfe", cls=b"\xff", sub="01", proto="01")
        devs = places._mtp_devices()
        self.assertEqual(len(devs), 1)
        self.assertEqual(devs[0]["device"], "mtp://1-9")
        self.assertFalse(devs[0]["mounted"])

    def test_mounted_gvfs_and_kio_fuse_deduplicate_sysfs(self):
        # 1) gvfs usb bus/dev kodlaması ile eşleşen sysfs aygıtı
        self._make_usb("1-2", iface_text="MTP", manufacturer="Google", product="Pixel 7",
                       busnum="1", devnum="5", serial="SER123")
        gvfs_dir = os.path.join(self.runtime, "gvfs", "mtp:host=%5Busb%3A001%2C005%5D")
        os.makedirs(gvfs_dir)

        # 2) kio-fuse isimle eşleşen sysfs aygıtı
        self._make_usb("2-4", cls="06", sub="01", proto="01", manufacturer="Samsung",
                       product="Galaxy S24", busnum="2", devnum="4", serial="SAM999")
        kio_dir = os.path.join(self.runtime, "kio-fuse-xyz", "mtp", "Galaxy S24")
        os.makedirs(kio_dir)

        devs = places._mtp_devices()
        self.assertEqual(len(devs), 2)
        self.assertTrue(all(d["mounted"] for d in devs))
        by_path = {d["path"]: d for d in devs}
        self.assertEqual(by_path[gvfs_dir]["device"], "mtp://[usb:001,005]")
        self.assertEqual(by_path[gvfs_dir]["name"], "Google Pixel 7")
        self.assertEqual(by_path[gvfs_dir]["freeText"], tr("bağlı"))
        self.assertEqual(by_path[gvfs_dir]["totalText"], "")
        self.assertEqual(by_path[kio_dir]["device"], "mtp://Galaxy S24")
        self.assertEqual(by_path[kio_dir]["icon"], "smartphone|phone|drive-removable-media-usb")

    def test_places_mount_mtp_async_success_and_failure(self):
        scan_calls = []

        def fake_compute(_self):
            scan_calls.append(1)
            return []

        with mock.patch.object(places.Places, "_compute_drives", fake_compute):
            p = places.Places()
            self.addCleanup(lambda obj=p: obj._timer.stop())
            self.assertTrue(spin(lambda: not p._scan_running))
            initial_scans = len(scan_calls)

            # Başarılı senaryo (gio mount yedeği üzerinden arka planda bağlama)
            mounted_ev = []
            failed_ev = []
            p.mounted.connect(lambda d, path: mounted_ev.append((d, path)))
            p.mountFailed.connect(lambda msg: failed_ev.append(msg))

            target_dir = os.path.join(self.runtime, "gvfs", "mtp:host=%5Busb%3A001%2C005%5D")
            main_tid = threading.get_ident()
            worker_tids = []

            def fake_gio(cmd, **_kw):
                self.assertEqual(cmd[:2], ["gio", "mount"])
                worker_tids.append(threading.get_ident())
                time.sleep(0.05)
                os.makedirs(target_dir, exist_ok=True)
                return subprocess.CompletedProcess(cmd, 0, "", "")

            fake_iface = mock.Mock()
            fake_iface.isValid.return_value = False
            with mock.patch("PySide6.QtDBus.QDBusInterface", return_value=fake_iface), \
                 mock.patch.object(places.subprocess, "run", side_effect=fake_gio):
                t0 = time.monotonic()
                p.mount("mtp://[usb:001,005]")
                dt = time.monotonic() - t0
                self.assertLess(dt, 0.04, "Places.mount arayüz iş parçacığını bloklamamalı")
                self.assertTrue(spin(lambda: len(mounted_ev) == 1 and not p._scan_running, timeout=3.0))

            self.assertEqual(mounted_ev[0], ("mtp://[usb:001,005]", target_dir))
            self.assertEqual(failed_ev, [])
            self.assertEqual(len(worker_tids), 1)
            self.assertNotEqual(worker_tids[0], main_tid)
            self.assertGreater(len(scan_calls), initial_scans)

            # Başarısız senaryo
            def fail_gio(cmd, **_kw):
                return subprocess.CompletedProcess(cmd, 1, "", "gio: aygıt bulunamadı\n")

            with mock.patch("PySide6.QtDBus.QDBusInterface", return_value=fake_iface), \
                 mock.patch.object(places.subprocess, "run", side_effect=fail_gio):
                p.mount("mtp://[usb:009,009]")
                self.assertTrue(spin(lambda: len(failed_ev) == 1, timeout=3.0))
            self.assertIn("aygıt bulunamadı", failed_ev[0])

            # gio kurulu değilken ham OS hata mesajı (Errno / No such file) sızmamalı
            with mock.patch("PySide6.QtDBus.QDBusInterface", return_value=fake_iface), \
                 mock.patch.object(places.subprocess, "run", side_effect=FileNotFoundError(2, "No such file", "gio")):
                p.mount("mtp://[usb:009,010]")
                self.assertTrue(spin(lambda: len(failed_ev) == 2, timeout=3.0))
            self.assertEqual(failed_ev[1], tr("Sürücü bağlanamadı"))
            self.assertNotIn("No such file", failed_ev[1])
            self.assertNotIn("Errno", failed_ev[1])

    def test_places_mount_mtp_via_kiofuse(self):
        with mock.patch.object(places.Places, "_compute_drives", return_value=[]):
            p = places.Places()
            self.addCleanup(lambda obj=p: obj._timer.stop())
            self.assertTrue(spin(lambda: not p._scan_running))

            kio_mount = os.path.join(self.runtime, "kio-fuse-1", "mtp", "Pixel_8")
            os.makedirs(kio_mount)
            fake_reply = mock.Mock()
            fake_reply.errorMessage.return_value = ""
            fake_reply.arguments.return_value = [kio_mount]
            fake_iface = mock.Mock()
            fake_iface.isValid.return_value = True
            fake_iface.call.return_value = fake_reply

            mounted_ev = []
            p.mounted.connect(lambda d, path: mounted_ev.append((d, path)))
            with mock.patch("PySide6.QtDBus.QDBusInterface", return_value=fake_iface), \
                 mock.patch("PySide6.QtDBus.QDBusConnection.sessionBus", side_effect=AssertionError("sessionBus kullanılmamalı")):
                p.mount("mtp://Pixel_8")
                self.assertTrue(spin(lambda: len(mounted_ev) == 1 and not p._scan_running, timeout=3.0))
            self.assertEqual(mounted_ev[0], ("mtp://Pixel_8", kio_mount))

    def test_places_unmount_mtp_via_gio_and_fusermount(self):
        scan_calls = []

        def fake_compute(_self):
            scan_calls.append(1)
            return []

        with mock.patch.object(places.Places, "_compute_drives", fake_compute):
            p = places.Places()
            self.addCleanup(lambda obj=p: obj._timer.stop())
            self.assertTrue(spin(lambda: not p._scan_running))

            failed_ev = []
            p.mountFailed.connect(failed_ev.append)

            # 1) gio mount -u başarılı akışı
            seen_cmds = []
            main_tid = threading.get_ident()
            worker_tids = []

            def gio_ok(cmd, **_kw):
                seen_cmds.append(cmd)
                worker_tids.append(threading.get_ident())
                return subprocess.CompletedProcess(cmd, 0, "", "")

            before_scans = len(scan_calls)
            with mock.patch.object(places.subprocess, "run", side_effect=gio_ok):
                p.unmount("mtp://[usb:001,005]")
                self.assertTrue(spin(lambda: len(scan_calls) > before_scans and not p._scan_running, timeout=3.0))
            self.assertEqual(seen_cmds, [["gio", "mount", "-u", "mtp://[usb:001,005]"]])
            self.assertNotEqual(worker_tids[0], main_tid)
            self.assertEqual(failed_ev, [])

            # 2) gio başarısız (yok) -> bağlı yerel yol üzerinden fusermount3 / fusermount yedeği
            kio_dir = os.path.join(self.runtime, "kio-fuse-2", "mtp", "Pixel_9")
            os.makedirs(kio_dir)
            seen_cmds2 = []

            def gio_then_fuse(cmd, **_kw):
                seen_cmds2.append(cmd)
                if cmd[0] == "gio":
                    return subprocess.CompletedProcess(cmd, 1, "", "gio başarısız")
                if cmd[0] == "fusermount3":
                    raise FileNotFoundError(2, "No such file", "fusermount3")
                return subprocess.CompletedProcess(cmd, 0, "", "")

            before_scans2 = len(scan_calls)
            with mock.patch.object(places.subprocess, "run", side_effect=gio_then_fuse):
                p.unmount("mtp://Pixel_9")
                self.assertTrue(spin(lambda: len(scan_calls) > before_scans2 and not p._scan_running, timeout=3.0))
            self.assertEqual(seen_cmds2, [
                ["gio", "mount", "-u", "mtp://Pixel_9"],
                ["fusermount3", "-u", kio_dir],
                ["fusermount", "-u", kio_dir],
            ])
            self.assertEqual(failed_ev, [])

            # 3) Hem gio hem fusermount başarısız -> temiz hata sinyali (ham Errno sızmamalı)
            with mock.patch.object(places.subprocess, "run", side_effect=FileNotFoundError(2, "No such file", "gio")):
                p.unmount("mtp://Pixel_9")
                self.assertTrue(spin(lambda: len(failed_ev) == 1 and not p._scan_running, timeout=3.0))
            self.assertEqual(failed_ev[0], tr("“%1” bağlantısı kesilemedi", "mtp://Pixel_9"))
            self.assertNotIn("No such file", failed_ev[0])

            # 4) MTP dışı aygıtlarda udisksctl yolu korunmalı
            with mock.patch.object(places.QProcess, "startDetached") as m_det:
                p.unmount("/dev/sdb1")
            m_det.assert_called_once_with("udisksctl", ["unmount", "-b", "/dev/sdb1"])

    def test_sysfs_symlink_loop_and_unreadable_dir_does_not_crash(self):
        # Döngüsel symlink
        os.symlink(os.path.join(self.sysfs, "loop_b"), os.path.join(self.sysfs, "loop_a"))
        os.symlink(os.path.join(self.sysfs, "loop_a"), os.path.join(self.sysfs, "loop_b"))
        # Kırık symlink
        os.symlink("/olmayan/hedef/usb", os.path.join(self.sysfs, "broken_dev"))

        # Okunamayan klasör
        unreadable = os.path.join(self.sysfs, "1-4")
        os.makedirs(unreadable)
        os.chmod(unreadable, 0o000)
        self.addCleanup(lambda d=unreadable: os.path.exists(d) and os.chmod(d, 0o755))

        # Geçerli MTP aygıtı + içinde FIFO attr (donmamalı) + geçerli başka MTP aygıtı
        self._make_usb("1-5", iface_text="MTP", busnum="1", devnum="5")
        os.mkfifo(os.path.join(self.sysfs, "1-5", "product"))
        self._make_usb("1-6", iface_text="MTP", manufacturer="Google", product="Pixel 8", busnum="1", devnum="6")

        t0 = time.monotonic()
        devs = places._mtp_devices()
        self.assertLess(time.monotonic() - t0, 0.5)
        by_dev = {d["device"]: d for d in devs}
        self.assertIn("mtp://[usb:001,005]", by_dev)
        self.assertIn("mtp://[usb:001,006]", by_dev)
        self.assertEqual(by_dev["mtp://[usb:001,006]"]["name"], "Google Pixel 8")

    def test_compute_drives_includes_mtp_and_non_mtp_uses_udisksctl(self):
        self._make_usb("1-3", iface_text="MTP", manufacturer="OnePlus", product="12",
                       busnum="1", devnum="3", serial="OP12")
        kio_dir = os.path.join(self.runtime, "kio-fuse-9", "mtp", "SonyPhone")
        os.makedirs(kio_dir)

        root_vol = mock.Mock()
        root_vol.isValid.return_value = True
        root_vol.isReady.return_value = True
        root_vol.fileSystemType.return_value = b"ext4"
        root_vol.device.return_value = b"/dev/nvme0n1p1"
        root_vol.rootPath.return_value = "/"
        root_vol.bytesTotal.return_value = 1000
        root_vol.bytesAvailable.return_value = 500
        root_vol.displayName.return_value = "Sistem"

        p = places.Places.__new__(places.Places)
        with mock.patch.object(places.QStorageInfo, "mountedVolumes", return_value=[root_vol]), \
             mock.patch.object(places, "_unmounted_devices", return_value=[]):
            drives = places.Places._compute_drives(p)

        self.assertEqual(drives[0]["path"], "/")
        self.assertEqual([d["device"] for d in drives[1:]], ["mtp://SonyPhone", "mtp://[usb:001,003]"])
        self.assertTrue(drives[1]["mounted"])
        self.assertFalse(drives[2]["mounted"])

        # Normal blok aygıtı hâlâ udisksctl kullanmalı
        with mock.patch.object(places.Places, "_compute_drives", return_value=[]):
            p2 = places.Places()
            self.addCleanup(lambda obj=p2: obj._timer.stop())
            self.assertTrue(spin(lambda: not p2._scan_running))
        fake_proc = mock.Mock()
        with mock.patch.object(places, "QProcess", return_value=fake_proc):
            p2.mount("/dev/sdb1")
        fake_proc.start.assert_called_once_with("udisksctl", ["mount", "-b", "/dev/sdb1"])


class FolderPropsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-fprops-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self._clear_settings()
        self.addCleanup(self._clear_settings)
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(places.Places, "_compute_drives", return_value=[]).start()

    def _clear_settings(self):
        s = QSettings("Arbor", "arbor")
        s.remove("folderProps")
        s.sync()

    def _make_places(self):
        p = places.Places()
        self.addCleanup(lambda obj=p: obj._timer.stop())
        spin(lambda: not p._scan_running)
        return p

    def test_set_merge_persist_and_clear(self):
        d = os.path.join(self.tmp, "projeler")
        os.makedirs(d)
        p = self._make_places()
        events = []
        p.folderPropsChanged.connect(events.append)

        self.assertFalse(p.hasFolderProps(d))
        self.assertEqual(p.folderProps(d), {})

        p.setFolderProps(d + "/", {"viewMode": "list", "iconSize": 96})  # ikon boyutu global: kaydedilmez
        self.assertTrue(p.hasFolderProps(d))
        self.assertEqual(events, [d])

        # Birleştirme: önceki alanlar korunmalı, yenisi eklenmeli
        p.setFolderProps(d, {"sortKey": "modified", "sortAscending": False, "showHidden": True,
                             "foldersFirst": False, "hiddenLast": True})
        want = {
            "viewMode": "list",
            "sortKey": "modified",
            "sortAscending": False,
            "showHidden": True,
            "foldersFirst": False,
            "hiddenLast": True,
        }
        self.assertEqual(p.folderProps(d), want)

        # Yeni Places örneğinde QSettings üzerinden kalıcı olmalı
        p2 = self._make_places()
        self.assertTrue(p2.hasFolderProps(d))
        self.assertEqual(p2.folderProps(d), want)

        # Tek klasör temizleme
        p2.clearFolderProps(d + "/")
        self.assertFalse(p2.hasFolderProps(d))
        self.assertEqual(p2.folderProps(d), {})

        # Tümünü temizleme
        d2 = os.path.join(self.tmp, "d2")
        os.makedirs(d2)
        p2.setFolderProps(d, {"viewMode": "media"})
        p2.setFolderProps(d2, {"viewMode": "columns"})
        ev2 = []
        p2.folderPropsChanged.connect(ev2.append)
        p2.clearFolderProps()
        self.assertFalse(p2.hasFolderProps(d))
        self.assertFalse(p2.hasFolderProps(d2))
        self.assertEqual(ev2, [""])

    def test_filters_invalid_keys_types_and_ranges(self):
        d = os.path.join(self.tmp, "filtre")
        os.makedirs(d)
        p = self._make_places()
        events = []
        p.folderPropsChanged.connect(events.append)

        p.setFolderProps(d, {
            "bogus": "x",
            "viewMode": "3d",
            "sortKey": "random",
            "sortAscending": "true",
            "showHidden": 1,
            "foldersFirst": None,
            "hiddenLast": "false",
            "iconSize": 16,
        })
        p.setFolderProps(d, {"iconSize": 256})
        p.setFolderProps(d, {"iconSize": True})
        p.setFolderProps(d, {"iconSize": "64"})
        self.assertFalse(p.hasFolderProps(d))
        self.assertEqual(events, [])

        p.setFolderProps(d, {"viewMode": "columns", "iconSize": 32, "bogus": 99})
        self.assertEqual(p.folderProps(d), {"viewMode": "columns"})

    def test_icon_size_is_global_not_per_folder(self):
        # Eski sürümlerin klasöre yazdığı ikon boyutu yok sayılmalı; yalnız iconSize olan kayıt düşmeli
        d = os.path.join(self.tmp, "resimler")
        d2 = os.path.join(self.tmp, "ev")
        os.makedirs(d)
        os.makedirs(d2)
        s = QSettings("Arbor", "arbor")
        s.setValue("folderProps", json.dumps({d: {"iconSize": 32}, d2: {"viewMode": "list", "iconSize": 192}}))
        s.sync()
        p = self._make_places()
        self.assertFalse(p.hasFolderProps(d))
        self.assertEqual(p.folderProps(d), {})
        self.assertEqual(p.folderProps(d2), {"viewMode": "list"})
        p.setFolderProps(d, {"iconSize": 128})
        self.assertFalse(p.hasFolderProps(d))

    def test_corrupt_qsettings_recovered_safely(self):
        s = QSettings("Arbor", "arbor")
        s.setValue("folderProps", "{bozuk json")
        s.sync()
        p = self._make_places()
        self.assertEqual(p._folder_props, {})

        s.setValue("folderProps", '["liste"]')
        s.sync()
        p2 = self._make_places()
        self.assertEqual(p2._folder_props, {})

    def test_dolphin_directory_fallback_and_corrupt_tolerance(self):
        d = os.path.join(self.tmp, "dolphin")
        os.makedirs(d)
        with open(os.path.join(d, ".directory"), "w", encoding="utf-8") as fh:
            fh.write(
                "[Dolphin]\n"
                "ViewMode=1\n"
                "SortRole=modificationtime\n"
                "SortOrder=1\n"
                "HiddenFilesShown=true\n"
                "SortFoldersFirst=false\n"
                "SortHiddenLast=true\n"
            )
        p = self._make_places()
        self.assertFalse(p.hasFolderProps(d))
        self.assertEqual(p.folderProps(d), {
            "viewMode": "list",
            "sortKey": "modified",
            "sortAscending": False,
            "showHidden": True,
            "foldersFirst": False,
            "hiddenLast": True,
        })

        # Kayıtlı ayar .directory'yi ezer; silinince tekrar .directory'ye düşer
        p.setFolderProps(d, {"viewMode": "grid"})
        self.assertEqual(p.folderProps(d), {"viewMode": "grid"})
        p.clearFolderProps(d)
        self.assertEqual(p.folderProps(d)["viewMode"], "list")

        # Bozuk .directory dosyası çökmemeli
        bad = os.path.join(self.tmp, "bad_dir")
        os.makedirs(bad)
        with open(os.path.join(bad, ".directory"), "wb") as fh:
            fh.write(b"\xff\xfe[Dolphin]\nbroken_line\n")
        self.assertEqual(p.folderProps(bad), {})

        # Başlıksız düz metin .directory
        bad2 = os.path.join(self.tmp, "bad_dir2")
        os.makedirs(bad2)
        with open(os.path.join(bad2, ".directory"), "w", encoding="utf-8") as fh:
            fh.write("ViewMode=1\n")
        self.assertEqual(p.folderProps(bad2), {})

        # Diğer Dolphin ViewMode / SortRole / SortOrder değerleri + boş/tilde yollar
        d_cols = os.path.join(self.tmp, "d_cols")
        os.makedirs(d_cols)
        with open(os.path.join(d_cols, ".directory"), "w", encoding="utf-8") as fh:
            fh.write("[Dolphin]\nViewMode=2\nSortRole=type\nSortOrder=0\n")
        self.assertEqual(p.folderProps(d_cols), {
            "viewMode": "columns",
            "sortKey": "type",
            "sortAscending": True,
        })
        self.assertEqual(p.folderProps(""), {})
        self.assertFalse(p.hasFolderProps(""))
        p.setFolderProps("", {"viewMode": "grid"})
        self.assertFalse(p.hasFolderProps(""))

        tilde_sub = os.path.join(self.tmp, "fakehome", "Belgeler")
        os.makedirs(tilde_sub)
        with mock.patch.dict(os.environ, {"HOME": os.path.join(self.tmp, "fakehome")}):
            p.setFolderProps("~/Belgeler", {"viewMode": "grid", "iconSize": 192})
            self.assertTrue(p.hasFolderProps(tilde_sub))
            self.assertEqual(p.folderProps("~/Belgeler"), {"viewMode": "grid"})

    def test_fifo_dot_directory_does_not_block(self):
        d = os.path.join(self.tmp, "fifo_dir")
        os.makedirs(d)
        os.mkfifo(os.path.join(d, ".directory"))
        p = self._make_places()

        t0 = time.monotonic()
        res = p.folderProps(d)
        dt = time.monotonic() - t0
        self.assertLess(dt, 0.5)
        self.assertEqual(res, {})

        # Sembolik bağ olan .directory de izlenmemeli
        target = os.path.join(self.tmp, "target.ini")
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("[Dolphin]\nViewMode=1\n")
        d_sym = os.path.join(self.tmp, "sym_dir")
        os.makedirs(d_sym)
        os.symlink(target, os.path.join(d_sym, ".directory"))
        self.assertEqual(p.folderProps(d_sym), {})


class BlockMountTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-bmnt-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(places.Places, "_compute_drives", return_value=[]).start()

    def _make_places(self):
        p = places.Places()
        self.addCleanup(lambda obj=p: obj._timer.stop())
        self.assertTrue(spin(lambda: not p._scan_running))
        return p

    @staticmethod
    def _fake_qprocess():
        callbacks = {"finished": [], "errorOccurred": []}

        class FakeSig:
            def __init__(self, key):
                self._key = key

            def connect(self, fn):
                callbacks[self._key].append(fn)

        proc = mock.Mock()
        proc.finished = FakeSig("finished")
        proc.errorOccurred = FakeSig("errorOccurred")
        proc.readAllStandardError.return_value = b""
        return proc, callbacks

    def test_already_mounted_emits_mounted_from_lsblk(self):
        p = self._make_places()
        mounted_ev, failed_ev = [], []
        p.mounted.connect(lambda d, path: mounted_ev.append((d, path)))
        p.mountFailed.connect(failed_ev.append)

        proc, cbs = self._fake_qprocess()
        proc.readAllStandardError.return_value = (
            b"Error mounting /dev/sda: GDBus.Error:org.freedesktop.UDisks2.Error.AlreadyMounted: "
            b"Device /dev/sda is already mounted at `/run/media/hakan/018A-570C'.\n"
        )
        lsblk_res = mock.Mock(returncode=0, stdout="\n/run/media/hakan/018A-570C\n")
        with mock.patch.object(places, "QProcess", return_value=proc), \
             mock.patch.object(places.subprocess, "run", return_value=lsblk_res):
            p.mount("/dev/sda")
            # Çift tıklama / eşzamanlı çağrı ikinci udisksctl başlatmamalı
            p.mount("/dev/sda")
            proc.start.assert_called_once_with("udisksctl", ["mount", "-b", "/dev/sda"])
            for fn in cbs["finished"]:
                fn(1, 0)

        self.assertEqual(mounted_ev, [("/dev/sda", "/run/media/hakan/018A-570C")])
        self.assertEqual(failed_ev, [])
        self.assertNotIn("/dev/sda", p._mounting)

    def test_already_mounted_fallback_to_existing_dir_or_fail_if_gone(self):
        p = self._make_places()
        mounted_ev, failed_ev = [], []
        p.mounted.connect(lambda d, path: mounted_ev.append((d, path)))
        p.mountFailed.connect(failed_ev.append)

        # 1) lsblk boş ama hata mesajındaki dizin mevcutsa başarılı sayılmalı
        mp_dir = os.path.join(self.tmp, "018A-570C")
        os.makedirs(mp_dir)
        proc1, cbs1 = self._fake_qprocess()
        proc1.readAllStandardError.return_value = (
            f"Error mounting /dev/sda: GDBus.Error:org.freedesktop.UDisks2.Error.AlreadyMounted: "
            f"Device /dev/sda is already mounted at `{mp_dir}'.\n"
        ).encode()
        with mock.patch.object(places, "QProcess", return_value=proc1), \
             mock.patch.object(places.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="")):
            p.mount("/dev/sda")
            for fn in cbs1["finished"]:
                fn(1, 0)
        self.assertEqual(mounted_ev, [("/dev/sda", mp_dir)])
        self.assertEqual(failed_ev, [])

        # 2) lsblk boş ve dizin de artık yoksa (düşen bellek) hata verilmeli
        gone_dir = os.path.join(self.tmp, "gone")
        proc2, cbs2 = self._fake_qprocess()
        proc2.readAllStandardError.return_value = (
            f"Error mounting /dev/sda: GDBus.Error:org.freedesktop.UDisks2.Error.AlreadyMounted: "
            f"Device /dev/sda is already mounted at `{gone_dir}'.\n"
        ).encode()
        with mock.patch.object(places, "QProcess", return_value=proc2), \
             mock.patch.object(places.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="")):
            p.mount("/dev/sda")
            for fn in cbs2["finished"]:
                fn(1, 0)
        self.assertEqual(len(mounted_ev), 1)
        self.assertEqual(len(failed_ev), 1)
        self.assertIn("AlreadyMounted", failed_ev[0])

    def test_mount_empty_mp_and_failed_to_start_emit_failure(self):
        p = self._make_places()
        mounted_ev, failed_ev = [], []
        p.mounted.connect(lambda d, path: mounted_ev.append((d, path)))
        p.mountFailed.connect(failed_ev.append)

        # code == 0 ama lsblk bağlanma noktası döndürmezse "bağlanıyor…" takılı kalmamalı
        proc1, cbs1 = self._fake_qprocess()
        with mock.patch.object(places, "QProcess", return_value=proc1), \
             mock.patch.object(places.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="")):
            p.mount("/dev/sdb1")
            for fn in cbs1["finished"]:
                fn(0, 0)
        self.assertEqual(mounted_ev, [])
        self.assertEqual(len(failed_ev), 1)
        self.assertNotIn("/dev/sdb1", p._mounting)

        # udisksctl hiç başlatılamazsa FailedToStart yakalanmalı
        proc2, cbs2 = self._fake_qprocess()
        with mock.patch.object(places, "QProcess", return_value=proc2):
            p.mount("/dev/sdb1")
            for fn in cbs2["errorOccurred"]:
                fn(places.QProcess.ProcessError.FailedToStart)
        self.assertEqual(len(failed_ev), 2)
        self.assertNotIn("/dev/sdb1", p._mounting)


if __name__ == "__main__":
    unittest.main()
