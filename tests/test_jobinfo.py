"""İş istatistikleri ve jobInfo özelliği testleri (FileOps ve Converter)."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication  # noqa: E402
app = QGuiApplication.instance() or QGuiApplication(sys.argv)

from backend import i18n  # noqa: E402
from backend.convertjobs import Converter, _ConvertJob  # noqa: E402
from backend.ops import FileOps, _Job  # noqa: E402


class JobInfoTests(unittest.TestCase):
    def setUp(self):
        i18n.apply("tr")
        self.dir = tempfile.mkdtemp(prefix="arbor-jobinfo-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def p(self, *parts):
        return os.path.join(self.dir, *parts)

    def _wait_ops(self, ops):
        for j in list(ops._alive):
            j.wait(5000)

    def test_copy_stats(self):
        src = self.p("kaynak")
        dst = self.p("hedef")
        os.makedirs(src)
        os.makedirs(dst)
        for name, kb in (("a.bin", 1), ("b.bin", 2), ("c.bin", 3)):
            with open(os.path.join(src, name), "wb") as fh:
                fh.write(b"x" * (kb * 1024))
        job = _Job("copy", [src], dst)
        events = []
        job.progress.connect(lambda frac, label, stats: events.append((frac, label, dict(stats))))
        job.run()
        self.assertTrue(events)
        last = events[-1][2]
        self.assertEqual(last["files"], 3)
        self.assertEqual(last["filesDone"], 3)
        self.assertEqual(last["bytes"], 6144)
        self.assertEqual(last["bytesDone"], 6144)
        self.assertTrue(bool(last["current"]))

    def test_jobinfo_same_device_move(self):
        src = self.p("kaynak")
        dst = self.p("hedef")
        os.makedirs(src)
        os.makedirs(dst)
        f1 = os.path.join(src, "a.txt")
        with open(f1, "wb") as fh:
            fh.write(b"merhaba")
        job = _Job("move", [f1], dst)
        events = []
        job.progress.connect(lambda frac, label, stats: events.append(dict(stats)))
        job.run()
        self.assertTrue(events)
        last = events[-1]
        self.assertEqual(last["bytes"], 0)
        ops = FileOps()
        ops._job = job
        ops._on_progress(0.5, "a.txt", last)
        ops._on_progress(1.0, "a.txt", last)
        info = ops.jobInfo
        self.assertEqual(info["bytes"], 0)
        self.assertEqual(info["sizeText"], "")
        self.assertEqual(info["speedText"], "")

    def test_jobinfo_fields(self):
        src = self.p("kaynak")
        dst = self.p("hedef")
        os.makedirs(src)
        os.makedirs(dst)
        a_jpg = os.path.join(src, "a.jpg")
        b_txt = os.path.join(src, "b.txt")
        for p in (a_jpg, b_txt):
            with open(p, "wb") as fh:
                fh.write(b"veri")
        ops = FileOps()
        self.addCleanup(self._wait_ops, ops)
        ops.copy([a_jpg, b_txt], dst)
        ops._on_progress(0.5, "a.jpg", {
            "files": 2, "filesDone": 1, "bytes": 8, "bytesDone": 4, "current": a_jpg,
        })
        ops._on_progress(1.0, "b.txt", {
            "files": 2, "filesDone": 2, "bytes": 8, "bytesDone": 8, "current": b_txt,
        })
        info = ops.jobInfo
        self.assertEqual(info["kind"], "copy")
        self.assertEqual(info["srcDir"], src)
        self.assertEqual(info["dstDir"], dst)
        self.assertTrue(info["srcIcon"].startswith("arbor-folder"))
        self.assertTrue(info["dstIcon"].startswith("arbor-folder"))
        self.assertTrue(len(info["icons"]) >= 1)
        for ic in info["icons"]:
            self.assertTrue(ic.startswith("arbor-file:"), ic)

    def test_jobinfo_delete_has_no_dest(self):
        f1 = self.p("silinecek.txt")
        with open(f1, "wb") as fh:
            fh.write(b"x")
        ops = FileOps()
        ops._job = _Job("delete", [f1])
        ops._on_progress(0.5, "silinecek.txt", {
            "files": 1, "filesDone": 0, "bytes": 0, "bytesDone": 0, "current": f1,
        })
        info = ops.jobInfo
        self.assertEqual(info["kind"], "delete")
        self.assertEqual(info["dstDir"], "")
        self.assertEqual(info["dstIcon"], "")

    def test_jobinfo_missing_source(self):
        missing = self.p("olmayan-klasor", "dosya.txt")
        dst = self.p("hedef")
        os.makedirs(dst)
        ops = FileOps()
        ops._job = _Job("copy", [missing], dst)
        info = ops.jobInfo
        self.assertTrue(info["srcIcon"].startswith("arbor-folder"))

    def test_jobinfo_empty_when_idle(self):
        ops = FileOps()
        self.assertEqual(ops.jobInfo, {})
        conv = Converter(ops)
        self.assertEqual(conv.jobInfo, {})

    def test_converter_jobinfo(self):
        src = self.p("foto.png")
        with open(src, "wb") as fh:
            fh.write(b"png")
        ops = FileOps()
        conv = Converter(ops)
        conv._job = _ConvertJob([src], "webp", {}, None, False)
        conv._on_progress(0.5, "foto.png", False)
        info = conv.jobInfo
        self.assertEqual(info["kind"], "convert")
        self.assertTrue(info["targetIcon"].startswith("arbor-file:image/webp:WEBP"))


if __name__ == "__main__":
    unittest.main()
