import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend import places  # noqa: E402

UDID_SERIAL = "00008120000174E01423A01E"
UDID = "00008120-000174E01423A01E"


def _mkdev(root, name, **attrs):
    d = os.path.join(root, name)
    os.makedirs(d)
    for k, v in attrs.items():
        with open(os.path.join(d, k), "w") as fh:
            fh.write(v + "\n")


class IosDeviceTests(unittest.TestCase):
    def setUp(self):
        places._IOS_USAGE.clear()
        self._run = mock.patch.object(places.subprocess, "run", return_value=mock.Mock(
            returncode=0, stdout="AmountDataAvailable: 9968173056\nTotalDiskCapacity: 128000000000\n"))
        self.run_mock = self._run.start()
        self.addCleanup(self._run.stop)
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        self.sysfs = os.path.join(self.root, "sys")
        self.run_dir = os.path.join(self.root, "run")
        os.makedirs(self.run_dir)
        _mkdev(self.sysfs, "1-3", idVendor="05ac", idProduct="12a8", serial=UDID_SERIAL, product="iPhone")
        _mkdev(self.sysfs, "1-4", idVendor="05ac", idProduct="0250", serial="X", product="Keyboard")

    def tearDown(self):
        self._tmp.cleanup()

    def test_iphone_detected_from_sysfs(self):
        devs = places._ios_devices(sysfs_dir=self.sysfs, runtime_dir=self.run_dir)
        self.assertEqual([d["device"] for d in devs], [f"afc://{UDID}"])
        self.assertFalse(devs[0]["mounted"])
        self.assertEqual(devs[0]["name"], "iPhone")
        self.assertTrue(places._is_portable_device(devs[0]["device"]))

    def test_iphone_mounted_via_kio_fuse_is_merged(self):
        os.makedirs(os.path.join(self.run_dir, "kio-fuse-abc", "afc", UDID))
        devs = places._ios_devices(sysfs_dir=self.sysfs, runtime_dir=self.run_dir)
        self.assertEqual(len(devs), 1)
        self.assertTrue(devs[0]["mounted"])
        self.assertEqual(devs[0]["name"], "iPhone")
        self.assertTrue(devs[0]["path"].endswith(os.path.join("afc", UDID)))

    def test_stale_kio_fuse_mount_hidden_after_unplug(self):
        os.makedirs(os.path.join(self.run_dir, "kio-fuse-abc", "afc", UDID.lower()))
        import shutil
        shutil.rmtree(os.path.join(self.sysfs, "1-3"))
        self.assertEqual(places._ios_devices(sysfs_dir=self.sysfs, runtime_dir=self.run_dir), [])

    def test_iphone_mounted_via_gvfs_is_merged(self):
        os.makedirs(os.path.join(self.run_dir, "gvfs", f"afc:host={UDID}"))
        devs = places._ios_devices(sysfs_dir=self.sysfs, runtime_dir=self.run_dir)
        self.assertEqual(len(devs), 1)
        self.assertTrue(devs[0]["mounted"])

    def test_iphone_not_listed_as_mtp(self):
        iface = os.path.join(self.sysfs, "1-3", "1-3:1.0")
        os.makedirs(iface)
        for k, v in (("bInterfaceClass", "06"), ("bInterfaceSubClass", "01"), ("bInterfaceProtocol", "01")):
            with open(os.path.join(iface, k), "w") as fh:
                fh.write(v + "\n")
        self.assertEqual(places._mtp_devices(sysfs_dir=self.sysfs, runtime_dir=self.run_dir), [])

    def test_iphone_capacity_shown(self):
        devs = places._ios_devices(sysfs_dir=self.sysfs, runtime_dir=self.run_dir)
        self.assertEqual(devs[0]["totalText"], places.fmt_size(128000000000))
        self.assertIn(places.fmt_size(9968173056), devs[0]["freeText"])
        self.assertAlmostEqual(devs[0]["used"], 1 - 9968173056 / 128000000000)
        path = os.path.join(self.run_dir, "kio-fuse-x", "afc", UDID.lower(), "DCIM")
        self.assertEqual(places.ios_volume_for_path(path), (128000000000, 9968173056))
        self.assertIsNone(places.ios_volume_for_path("/home/x"))

    def test_capacity_missing_tool_is_harmless(self):
        self.run_mock.side_effect = OSError
        devs = places._ios_devices(sysfs_dir=self.sysfs, runtime_dir=self.run_dir)
        self.assertEqual(devs[0]["freeText"], places.tr("bağlı değil"))


if __name__ == "__main__":
    unittest.main()
