"""Duvar kâğıdı (backend/wallpaper.py) testleri.

    python3 -m unittest tests.test_wallpaper -v

Plasma'ya, D-Bus'a ve kwriteconfig6'ya dokunulmaz: `_script`, `_kread`, `_kwrite`, `QDBusInterface` ve
`subprocess.run` yerine kaydeden sahteler konur; kopyalar geçici klasöre alınır.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from backend import wallpaper  # noqa: E402
from backend.wallpaper import Wallpaper  # noqa: E402

APP = QGuiApplication.instance() or QGuiApplication([])


class FakeOps:
    def __init__(self):
        self.undos = []

    def push_callback_undo(self, fn, text, op="callback"):
        self.undos.append((fn, text, op))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-wall-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.wall_dir = os.path.join(self.tmp, "veri", "wallpapers", "arbor")
        self.patch(wallpaper, "WALL_DIR", self.wall_dir)
        self.pics = os.path.join(self.tmp, "resimler")
        os.makedirs(self.pics)

    def patch(self, obj, name, value):
        old = getattr(obj, name)
        self.addCleanup(setattr, obj, name, old)
        setattr(obj, name, value)

    def picture(self, name="Manzara.JPG", data=b"resim baytlari"):
        p = os.path.join(self.pics, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def fake_plasma(self, current=None, screens=None, fail_on=None):
        """`_script`, `_kread`, `_kwrite` yerine kaydedenler. current: [[ekran, eklenti, resim, kip], …]."""
        self.scripts, self.kwrites, self.kreads = [], [], []
        current = current if current is not None else [[0, "org.kde.image", "file:///eski.png", "2"]]
        screens = screens if screens is not None else [[0, 0, 0, 1920, 1080]]

        def script(js):
            self.scripts.append(js)
            if fail_on and fail_on in js:
                raise OSError("plasmashell yanıt vermedi")
            if "screenGeometry" in js:
                return json.dumps(screens)
            if "readConfig" in js:
                return json.dumps(current)
            return ""

        def kread(key, groups, file="kscreenlockerrc"):
            self.kreads.append((key, list(groups), file))
            return {"Image": "file:///eski-kilit.png", "FillMode": "1", "WallpaperPlugin": "org.kde.color"}.get(key, "")

        def kwrite(key, value, groups, file="kscreenlockerrc"):
            if fail_on == "kwrite":
                raise subprocess.CalledProcessError(1, "kwriteconfig6")
            self.kwrites.append((key, value, list(groups), file))
        self.patch(wallpaper, "_script", script)
        self.patch(wallpaper, "_kread", kread)
        self.patch(wallpaper, "_kwrite", kwrite)

    def make(self, ops=None):
        w = Wallpaper(ops)
        self.done, self.failed = [], []
        w.done.connect(lambda m, u: self.done.append((m, u)))
        w.failed.connect(self.failed.append)
        return w


class FillModeTests(unittest.TestCase):
    def test_mapping_matches_plasma_fill_modes(self):
        # org.kde.image FillMode: 0 uzat, 1 sığdır (oranı koru), 2 kırparak doldur, 3 döşe, 6 ortala
        self.assertEqual(wallpaper.FILL_MODES, {"crop": 2, "fit": 1, "stretch": 0, "center": 6, "tile": 3})

    def test_lock_groups(self):
        self.assertEqual(wallpaper.LOCK_GROUPS, ["Greeter", "Wallpaper", "org.kde.image", "General"])


class KeepCopyTests(Base):
    def expected(self, src):
        with open(src, "rb") as f:
            digest = hashlib.sha1(f.read(1 << 20)).hexdigest()[:10]
        stem, ext = os.path.splitext(os.path.basename(src))
        return os.path.join(self.wall_dir, "%s-%s%s" % (stem, digest, ext.lower()))

    def test_copies_into_wallpaper_folder_with_content_digest(self):
        src = self.picture()
        kept = Wallpaper._keep_copy(src)
        self.assertEqual(kept, self.expected(src))
        self.assertTrue(kept.startswith(self.wall_dir + os.sep))
        self.assertTrue(os.path.basename(kept).startswith("Manzara-"))
        self.assertTrue(kept.endswith(".jpg"))                  # uzantı küçük harfe çevrilir
        with open(kept, "rb") as f:
            self.assertEqual(f.read(), b"resim baytlari")
        self.assertTrue(os.path.exists(src))                    # özgün dosya yerinde kalır

    def test_creates_folder_when_missing(self):
        self.assertFalse(os.path.exists(self.wall_dir))
        Wallpaper._keep_copy(self.picture())
        self.assertTrue(os.path.isdir(self.wall_dir))

    def test_same_content_is_copied_once(self):
        src = self.picture()
        kept = Wallpaper._keep_copy(src)
        os.utime(kept, (1, 1))
        self.assertEqual(Wallpaper._keep_copy(src), kept)
        self.assertEqual(os.stat(kept).st_mtime, 1)             # üzerine yeniden yazılmadı
        self.assertEqual(len(os.listdir(self.wall_dir)), 1)

    def test_same_name_different_content_gets_different_copy(self):
        a = Wallpaper._keep_copy(self.picture(data=b"birinci"))
        b = Wallpaper._keep_copy(self.picture(data=b"ikinci"))
        self.assertNotEqual(a, b)
        self.assertEqual(len(os.listdir(self.wall_dir)), 2)

    def test_digest_covers_first_megabyte_only(self):
        head = os.urandom(1 << 20)
        a = Wallpaper._keep_copy(self.picture("a.png", head + b"kuyruk-1"))
        os.remove(os.path.join(self.pics, "a.png"))
        b = Wallpaper._keep_copy(self.picture("a.png", head + b"kuyruk-2"))
        self.assertEqual(a, b)                                  # belgelenen davranış: ilk 1 MB'ın özeti

    def test_file_already_in_wallpaper_folder_is_used_as_is(self):
        os.makedirs(self.wall_dir)
        p = os.path.join(self.wall_dir, "eski.png")
        with open(p, "wb") as f:
            f.write(b"x")
        self.assertEqual(Wallpaper._keep_copy(p), p)
        self.assertEqual(os.listdir(self.wall_dir), ["eski.png"])

    def test_name_without_extension_and_turkish_name(self):
        kept = Wallpaper._keep_copy(self.picture("ğüşiöç resim"))
        self.assertTrue(os.path.basename(kept).startswith("ğüşiöç resim-"))
        self.assertEqual(os.path.splitext(kept)[1], "")

    def test_missing_file_raises_oserror(self):
        with self.assertRaises(OSError):
            Wallpaper._keep_copy(os.path.join(self.pics, "yok.png"))

    def test_fifo_is_refused_without_blocking(self):
        fifo = os.path.join(self.pics, "boru.png")
        os.mkfifo(fifo)
        with self.assertRaises(OSError):
            Wallpaper._keep_copy(fifo)
        self.assertEqual(os.listdir(self.wall_dir), [])


class DesktopScriptTests(unittest.TestCase):
    URL = "file:///home/k/.local/share/wallpapers/arbor/a-1234567890.jpg"

    def test_all_desktops(self):
        js = Wallpaper._desktop_js(None, self.URL, 2)
        self.assertIn("var ds=desktops();", js)
        self.assertIn("if (!(true)) continue;", js)
        self.assertIn('d.wallpaperPlugin="org.kde.image";', js)
        self.assertIn('d.currentConfigGroup=["Wallpaper","org.kde.image","General"];', js)
        self.assertIn('d.writeConfig("Image", "%s");' % self.URL, js)
        self.assertIn('d.writeConfig("FillMode", "2");', js)
        self.assertTrue(js.endswith("}"))
        self.assertEqual(js.count("{"), js.count("}"))

    def test_selected_screens(self):
        js = Wallpaper._desktop_js([0, 2], self.URL, 1)
        self.assertIn("if (!([0,2].indexOf(d.screen) >= 0)) continue;", js)
        self.assertIn('d.writeConfig("FillMode", "1");', js)

    def test_no_fill_mode_line_when_mode_unknown(self):
        js = Wallpaper._desktop_js([1], self.URL, None)
        self.assertNotIn("FillMode", js)
        self.assertEqual(js.count("{"), js.count("}"))

    def test_path_cannot_break_out_of_the_script(self):
        # dosya adı JS dizgisinden çıkıp komut ekleyemez: json.dumps kaçışları
        evil = 'file:///x/a"); d.writeConfig("Evil", "1.png'
        js = Wallpaper._desktop_js(None, evil, 2)
        self.assertIn(json.dumps(evil), js)
        self.assertNotIn('d.writeConfig("Evil"', js)
        js = Wallpaper._desktop_js(None, "file:///x/satır\nsonu\\.png", 2)
        self.assertNotIn("\n", js)

    def test_screen_numbers_are_forced_to_integers(self):
        self.assertIn("[1,3]", Wallpaper._desktop_js(["1", 3.0], self.URL, 2))
        with self.assertRaises(ValueError):
            Wallpaper._desktop_js(["0]; kotu(); ["], self.URL, 2)


class DBusScriptTests(Base):
    """`_script`: plasmashell'in evaluateScript arayüzü (sahte QDBusInterface ile)."""

    def fake_iface(self, valid=True, error="", reply=("çıktı",)):
        calls = self.calls = []

        class Reply:
            def errorMessage(self):
                return error

            def arguments(self):
                return list(reply)

        class Iface:
            def __init__(self, service, path, interface, bus):
                calls.append(("init", service, path, interface))

            def isValid(self):
                return valid

            def call(self, method, *args):
                calls.append(("call", method) + args)
                return Reply()
        self.patch(wallpaper, "QDBusInterface", Iface)

    def test_calls_evaluate_script_on_plasmashell(self):
        self.fake_iface()
        self.assertEqual(wallpaper._script("print(1)"), "çıktı")
        self.assertEqual(self.calls, [("init", "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell"),
                                      ("call", "evaluateScript", "print(1)")])

    def test_empty_reply_is_empty_string(self):
        self.fake_iface(reply=())
        self.assertEqual(wallpaper._script("x"), "")

    def test_plasma_not_running_raises_oserror(self):
        self.fake_iface(valid=False)
        with self.assertRaises(OSError):
            wallpaper._script("x")
        self.assertEqual([c[0] for c in self.calls], ["init"])      # geçersiz arayüze çağrı yapılmaz

    def test_script_error_raises_oserror(self):
        self.fake_iface(error="ReferenceError: x is not defined")
        with self.assertRaisesRegex(OSError, "ReferenceError"):
            wallpaper._script("x")

    def test_generated_script_reaches_dbus_unchanged(self):
        self.fake_iface()
        self.patch(wallpaper, "_kread", lambda *a, **k: "")
        w = self.make()
        w.screens = lambda: []
        src = self.picture()
        w.apply(src, [1], False, "fit")
        sent = [c[2] for c in self.calls if c[0] == "call"]
        kept = Wallpaper._keep_copy(src)
        self.assertEqual(sent[-1], Wallpaper._desktop_js([1], QUrl.fromLocalFile(kept).toString(), 1))
        self.assertIn("readConfig('Image')", sent[0])               # önce eski ayar okunur (geri alma için)

    def test_current_reads_plugin_image_and_fill_mode(self):
        self.fake_iface(reply=(json.dumps([[0, "org.kde.image", "file:///a.png", "2"]]),))
        self.assertEqual(self.make()._current(), [[0, "org.kde.image", "file:///a.png", "2"]])

    def test_current_is_empty_on_failure_or_bad_json(self):
        self.fake_iface(valid=False)
        self.assertEqual(self.make()._current(), [])
        self.fake_iface(reply=("json değil",))
        self.assertEqual(self.make()._current(), [])


class KConfigTests(Base):
    def capture(self, stdout="", error=None):
        runs = self.runs = []

        def run(cmd, **kw):
            runs.append((cmd, kw))
            if error:
                raise error
            return subprocess.CompletedProcess(cmd, 0, stdout, "")
        self.patch(wallpaper.subprocess, "run", run)

    def test_kwrite_command(self):
        self.capture()
        wallpaper._kwrite("Image", "file:///a.png", wallpaper.LOCK_GROUPS)
        cmd, kw = self.runs[0]
        self.assertEqual(cmd, ["kwriteconfig6", "--file", "kscreenlockerrc", "--group", "Greeter",
                               "--group", "Wallpaper", "--group", "org.kde.image", "--group", "General",
                               "--key", "Image", "file:///a.png"])
        self.assertTrue(kw["check"])
        self.assertEqual(kw["timeout"], 5)
        self.assertNotIn("shell", kw)                               # kabuk yok: değer tek argüman

    def test_kread_command_and_strip(self):
        self.capture(stdout="file:///a.png\n")
        self.assertEqual(wallpaper._kread("Image", ["Greeter"]), "file:///a.png")
        self.assertEqual(self.runs[0][0], ["kreadconfig6", "--file", "kscreenlockerrc", "--group", "Greeter",
                                           "--key", "Image"])

    def test_kread_missing_tool_or_timeout_is_empty(self):
        self.capture(error=FileNotFoundError("kreadconfig6"))
        self.assertEqual(wallpaper._kread("Image", ["Greeter"]), "")
        self.capture(error=subprocess.TimeoutExpired("kreadconfig6", 5))
        self.assertEqual(wallpaper._kread("Image", ["Greeter"]), "")


class ApplyTests(Base):
    def written(self):
        """Masaüstüne yazan betik (öncesinde eski ayar okunur, sonrasında ekran adları sorulur)."""
        hits = [js for js in self.scripts if "writeConfig" in js]
        self.assertEqual(len(hits), 1)
        return hits[0]

    def test_nothing_selected_does_nothing(self):
        self.fake_plasma()
        w = self.make(FakeOps())
        w.apply(self.picture(), [], False, "crop")
        self.assertEqual((self.scripts, self.kwrites, self.done, self.failed), ([], [], [], []))
        self.assertFalse(os.path.exists(self.wall_dir))

    def test_all_desktops(self):
        self.fake_plasma()
        ops = FakeOps()
        w = self.make(ops)
        src = self.picture()
        w.apply(src, [-1], False, "crop")
        url = QUrl.fromLocalFile(Wallpaper._keep_copy(src)).toString()
        self.assertEqual(self.scripts[-1], Wallpaper._desktop_js(None, url, 2))
        self.assertEqual(self.kwrites, [])
        self.assertEqual(self.failed, [])
        self.assertEqual(len(self.done), 1)
        self.assertIn("tüm masaüstleri", self.done[0][0])
        self.assertTrue(self.done[0][1])                            # geri alınabilir
        self.assertEqual(len(ops.undos), 1)
        self.assertEqual(ops.undos[0][2], "wallpaper")

    def test_each_fill_mode_is_written(self):
        for fill, mode in wallpaper.FILL_MODES.items():
            self.fake_plasma()
            self.make().apply(self.picture(), [0], False, fill)
            self.assertIn('d.writeConfig("FillMode", "%d");' % mode, self.written(), fill)

    def test_unknown_fill_mode_falls_back_to_crop(self):
        self.fake_plasma()
        self.make().apply(self.picture(), [0], False, "bilinmeyen")
        self.assertIn('d.writeConfig("FillMode", "2");', self.written())

    def test_selected_screens_are_named_in_message(self):
        self.fake_plasma(screens=[[0, 0, 0, 1920, 1080], [1, 1920, 0, 1280, 1024]])
        w = self.make()
        w.apply(self.picture(), [1], False, "fit")
        self.assertIn("[1].indexOf(d.screen) >= 0", self.scripts[1])
        self.assertIn("Ekran 2", self.done[0][0])                   # Qt ekranıyla eşleşmeyen: sıra numarası
        self.assertFalse(self.done[0][1])                           # ops yoksa geri alınamaz

    def test_lock_screen_only(self):
        self.fake_plasma()
        src = self.picture()
        self.make(FakeOps()).apply(src, [], True, "center")
        url = QUrl.fromLocalFile(Wallpaper._keep_copy(src)).toString()
        self.assertEqual(self.scripts, [])                          # masaüstüne dokunulmaz
        self.assertEqual(self.kwrites, [
            ("WallpaperPlugin", "org.kde.image", ["Greeter"], "kscreenlockerrc"),
            ("Image", url, wallpaper.LOCK_GROUPS, "kscreenlockerrc"),
            ("FillMode", "6", wallpaper.LOCK_GROUPS, "kscreenlockerrc"),
        ])
        self.assertIn("kilit ekranı", self.done[0][0])
        self.assertEqual([k[0] for k in self.kreads], ["Image", "FillMode", "WallpaperPlugin"])

    def test_string_screen_numbers_from_qml(self):
        self.fake_plasma()
        self.make().apply(self.picture(), ["0", 1.0], False, "crop")
        self.assertIn("[0,1].indexOf(d.screen) >= 0", self.scripts[1])

    def test_copy_failure_is_reported_and_nothing_changes(self):
        self.fake_plasma()
        ops = FakeOps()
        w = self.make(ops)
        w.apply(os.path.join(self.pics, "yok.png"), [-1], True, "crop")
        self.assertEqual(len(self.failed), 1)
        self.assertIn("Resim kopyalanamadı", self.failed[0])
        self.assertEqual((self.scripts, self.kwrites, self.done, ops.undos), ([], [], [], []))

    def test_plasma_failure_is_reported_without_undo_record(self):
        self.fake_plasma(fail_on="writeConfig")
        ops = FakeOps()
        w = self.make(ops)
        w.apply(self.picture(), [-1], False, "crop")
        self.assertEqual(len(self.failed), 1)
        self.assertIn("Duvar kâğıdı ayarlanamadı", self.failed[0])
        self.assertEqual((self.done, ops.undos), ([], []))

    def test_kwrite_failure_is_reported(self):
        self.fake_plasma(fail_on="kwrite")
        ops = FakeOps()
        w = self.make(ops)
        w.apply(self.picture(), [], True, "crop")
        self.assertEqual(len(self.failed), 1)
        self.assertEqual((self.done, ops.undos), ([], []))

    def test_undo_restores_previous_desktop_wallpapers(self):
        self.fake_plasma(current=[[0, "org.kde.image", "file:///eski0.png", "1"],
                                  [1, "org.kde.slideshow", "file:///slayt", "2"],
                                  [2, "org.kde.image", "", "2"],
                                  [3, "org.kde.image", "file:///eski3.png", "bozuk"]])
        ops = FakeOps()
        self.make(ops).apply(self.picture(), [-1], False, "crop")
        del self.scripts[:]
        ops.undos[0][0]()
        # yalnızca resim eklentisi olan ve resmi bilinen ekranlar geri yazılır; kip sayı değilse yazılmaz
        self.assertEqual(self.scripts, [Wallpaper._desktop_js([0], "file:///eski0.png", 1),
                                        Wallpaper._desktop_js([3], "file:///eski3.png", None)])
        self.assertEqual(self.kwrites, [])

    def test_undo_restores_lock_screen(self):
        self.fake_plasma()
        ops = FakeOps()
        self.make(ops).apply(self.picture(), [], True, "crop")
        del self.kwrites[:]
        ops.undos[0][0]()
        self.assertEqual(self.kwrites, [
            ("WallpaperPlugin", "org.kde.color", ["Greeter"], "kscreenlockerrc"),
            ("Image", "file:///eski-kilit.png", wallpaper.LOCK_GROUPS, "kscreenlockerrc"),
            ("FillMode", "1", wallpaper.LOCK_GROUPS, "kscreenlockerrc"),
        ])
        self.assertEqual(self.scripts, [])


class ScreensTests(Base):
    def test_unmatched_plasma_screens_get_numbered_labels_sorted_by_position(self):
        self.fake_plasma(screens=[[1, 5000, 0, 1280, 1024], [0, 4000, 0, 1000, 800]])
        got = self.make().screens()
        self.assertEqual([s["index"] for s in got], [0, 1])         # soldan sağa
        self.assertEqual([s["label"] for s in got], ["Ekran 1", "Ekran 2"])
        self.assertEqual((got[0]["width"], got[0]["height"]), (1000, 800))
        self.assertEqual(set(got[0]), {"index", "label", "model", "x", "y", "width", "height", "primary", "internal"})
        self.assertFalse(got[0]["primary"])

    def test_screen_matching_qt_geometry_uses_qt_details(self):
        g = QGuiApplication.primaryScreen().geometry()
        self.fake_plasma(screens=[[0, g.x(), g.y(), g.width(), g.height()]])
        got = self.make().screens()
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0]["primary"])
        self.assertTrue(got[0]["label"])                             # Qt ad vermese de etiket boş kalmaz
        ratio = QGuiApplication.primaryScreen().devicePixelRatio()
        self.assertEqual(got[0]["width"], round(g.width() * ratio))

    def test_no_plasma_gives_empty_list(self):
        self.fake_plasma(fail_on="screenGeometry")
        self.assertEqual(self.make().screens(), [])

    def test_bad_json_gives_empty_list(self):
        self.patch(wallpaper, "_script", lambda js: "json değil")
        self.assertEqual(self.make().screens(), [])

    def test_image_info_refuses_non_regular_files(self):
        w = self.make()
        self.assertEqual(w.imageInfo(os.path.join(self.pics, "yok.png")), {})
        fifo = os.path.join(self.pics, "boru.png")
        os.mkfifo(fifo)
        self.assertEqual(w.imageInfo(fifo), {})
        self.assertEqual(w.imageInfo(self.pics), {})

    def test_image_info_uses_sandboxed_decoder(self):
        from backend import sandbox

        class FakeDecoder:
            def size(self, path):
                return (640, 480) if path.endswith("iyi.png") else None
        self.patch(sandbox, "DECODER", FakeDecoder())
        w = self.make()
        self.assertEqual(w.imageInfo(self.picture("iyi.png")), {"width": 640, "height": 480})
        self.assertEqual(w.imageInfo(self.picture("bozuk.png")), {})


if __name__ == "__main__":
    unittest.main()
