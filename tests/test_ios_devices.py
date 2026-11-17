import os
import sys
import tempfile
import unittest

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

    def test_iphone_mounted_via_gvfs_is_merged(self):
        os.makedirs(os.path.join(self.run_dir, "gvfs", f"afc:host={UDID}"))
        devs = places._ios_devices(sysfs_dir=self.sysfs, runtime_dir=self.run_dir)
        self.assertEqual(len(devs), 1)
        self.assertTrue(devs[0]["mounted"])


if __name__ == "__main__":
    unittest.main()
