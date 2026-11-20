"""Klasörleri masaüstünde ve sistemde Arbor gibi gösterme: KIO işaretleri, simge teması, masaüstü küçük resimleyicisi.

    python3 -m unittest tests.test_systemfolders -v
"""
import configparser
import hashlib
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_cfg = tempfile.TemporaryDirectory(prefix="arbor-sysfolders-cfg-")
_cache = tempfile.TemporaryDirectory(prefix="arbor-sysfolders-cache-")
_data = tempfile.TemporaryDirectory(prefix="arbor-sysfolders-data-")
os.environ["XDG_CONFIG_HOME"] = _cfg.name
os.environ["XDG_CACHE_HOME"] = _cache.name
os.environ["XDG_DATA_HOME"] = _data.name

from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402
app = QGuiApplication.instance() or QGuiApplication(sys.argv)
app.setOrganizationName("Arbor")

from backend import deskthumb, foldericons, icontheme, systemfolders  # noqa: E402
from backend.foldericons import EMBLEMS, GLYPHS, folder_color, folder_glyph, set_folder_color, set_folder_glyph  # noqa: E402


def QUrl_local(path):
    from PySide6.QtCore import QUrl
    return QUrl.fromLocalFile(path).toString()


def _entry(path):
    cfg = configparser.RawConfigParser(strict=False, interpolation=None)
    cfg.optionxform = str
    cfg.read(os.path.join(path, ".directory"), encoding="utf-8")
    return dict(cfg.items("Desktop Entry")) if cfg.has_section("Desktop Entry") else {}


class EmblemTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, text):
        with open(os.path.join(self.dir, ".directory"), "w", encoding="utf-8") as fh:
            fh.write(text)

    def test_every_kio_emblem_has_a_glyph(self):
        # KIO "Yeni Klasör Oluştur" penceresinin 10 işaretinin hepsi
        kio = ["folder-bookmark", "folder-cloud", "folder-development", "folder-games", "folder-mail",
               "folder-music", "folder-print", "folder-tar", "folder-temp", "folder-important"]
        self.assertEqual(sorted(kio), sorted(EMBLEMS))
        for glyph in EMBLEMS.values():
            self.assertIn(glyph, GLYPHS)
            self.assertTrue(GLYPHS[glyph])

    def test_reads_kio_emblem_from_icon_key(self):
        self._write("[Desktop Entry]\nIcon=folder-cloud\n")
        self.assertEqual(folder_glyph(self.dir), "cloud")
        self.assertEqual(folder_color(self.dir), "")

    def test_arbor_glyph_wins_over_icon(self):
        self._write("[Desktop Entry]\nIcon=folder-cloud\nArborGlyph=code\n")
        self.assertEqual(folder_glyph(self.dir), "code")

    def test_glyph_without_color_writes_kio_name(self):
        set_folder_glyph(self.dir, "games")
        self.assertEqual(_entry(self.dir), {"Icon": "folder-games", "ArborGlyph": "games"})

    def test_glyph_keeps_color_icon(self):
        set_folder_color(self.dir, "red")
        set_folder_glyph(self.dir, "mail")
        self.assertEqual(_entry(self.dir), {"Icon": "folder-red", "ArborGlyph": "mail"})
        self.assertEqual(folder_color(self.dir), "red")
        self.assertEqual(folder_glyph(self.dir), "mail")

    def test_clearing_color_falls_back_to_emblem(self):
        set_folder_color(self.dir, "red")
        set_folder_glyph(self.dir, "mail")
        set_folder_color(self.dir, "")
        self.assertEqual(_entry(self.dir), {"Icon": "folder-mail", "ArborGlyph": "mail"})

    def test_clearing_glyph_removes_file_when_empty(self):
        set_folder_glyph(self.dir, "temp")
        set_folder_glyph(self.dir, "")
        self.assertFalse(os.path.exists(os.path.join(self.dir, ".directory")))

    def test_glyph_keeps_custom_icon_and_other_sections(self):
        self._write("[Desktop Entry]\nIcon=/home/x/logo.png\n\n[Dolphin]\nViewMode=1\n")
        set_folder_glyph(self.dir, "cloud")
        self.assertEqual(_entry(self.dir), {"Icon": "/home/x/logo.png", "ArborGlyph": "cloud"})
        cfg = configparser.RawConfigParser(strict=False, interpolation=None)
        cfg.read(os.path.join(self.dir, ".directory"), encoding="utf-8")
        self.assertEqual(cfg.get("Dolphin", "ViewMode"), "1")

    def test_glyph_without_kio_name(self):
        set_folder_glyph(self.dir, "git")
        self.assertEqual(_entry(self.dir), {"ArborGlyph": "git"})

    def test_unknown_glyph_rejected(self):
        with self.assertRaises(ValueError):
            set_folder_glyph(self.dir, "nope")


class IconThemeTests(unittest.TestCase):
    def test_index_theme_inherits_previous(self):
        text = icontheme.index_theme("Papirus-Dark")
        self.assertIn("Inherits=Papirus-Dark,hicolor", text)
        self.assertIn("[16x16@2/places]", text)
        self.assertIn("Scale=2", text)

    def test_generate_writes_every_name_and_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = os.path.join(tmp, "Arbor")
            icontheme.generate("breeze", "grafit", dest=dest)
            for d, size, scale in icontheme._dirs():
                for name in icontheme.ICONS:
                    f = os.path.join(dest, d, name + ".png")
                    self.assertTrue(os.path.isfile(f), f)
                img = QImage(os.path.join(dest, d, "folder-red.png"))
                self.assertEqual(img.width(), size * scale)
            # yeniden üretim yerinde: artık geçici dizin kalmaz
            icontheme.generate("breeze", "sut", dest=dest)
            self.assertEqual(sorted(os.listdir(tmp)), ["Arbor"])

    def test_dialog_names_present(self):
        for name in ["inode-directory", "folder-red", "folder-grey", "folder-bookmark", "folder-important",
                     "folder-tar", "user-home", "user-trash"]:
            self.assertIn(name, icontheme.ICONS)

    def test_refuses_option_like_theme_name(self):
        self.assertFalse(icontheme.apply_theme("--help"))
        self.assertFalse(icontheme.apply_theme(""))

    def test_system_theme_reads_kdeglobals(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
            self.assertEqual(icontheme.system_theme(), "breeze")  # yazılmamışsa Plasma varsayılanı
            with open(os.path.join(tmp, "kdeglobals"), "w") as fh:
                fh.write("[Icons]\nTheme=Papirus-Dark\n")
            self.assertEqual(icontheme.system_theme(), "Papirus-Dark")
            self.assertFalse(icontheme.is_active())


class DeskThumbTests(unittest.TestCase):
    def test_tier_size(self):
        self.assertEqual(deskthumb.tier_size(22), 128)
        self.assertEqual(deskthumb.tier_size(128), 128)
        self.assertEqual(deskthumb.tier_size(129), 256)
        self.assertEqual(deskthumb.tier_size(5000), 1024)

    def test_cache_files_follow_freedesktop_naming(self):
        files = deskthumb.cache_files("/tmp/a b")
        h = hashlib.md5(b"file:///tmp/a%20b").hexdigest() + ".png"
        self.assertEqual([os.path.basename(f) for f in files], [h] * 4)
        self.assertEqual([os.path.basename(os.path.dirname(f)) for f in files], list(deskthumb.TIER_DIRS))

    def test_main_renders_at_tier_and_records(self):
        deskthumb.clear_ledger()
        with tempfile.TemporaryDirectory() as tmp:
            folder = os.path.join(tmp, "Klasör")
            os.mkdir(folder)
            out = os.path.join(tmp, "out.png")
            url = "file://" + folder.replace(" ", "%20").replace("ö", "%C3%B6")
            self.assertEqual(deskthumb.main([url, out, "32"]), 0)
            self.assertEqual(QImage(out).width(), 128)
            self.assertEqual(deskthumb.read_ledger(), [folder])
            deskthumb.main([folder, out, "256"])
            self.assertEqual(deskthumb.read_ledger(), [folder])  # iki kez yazılmaz
        deskthumb.clear_ledger()

    def test_main_rejects_files(self):
        with tempfile.NamedTemporaryFile(suffix=".txt") as f:
            self.assertEqual(deskthumb.main([f.name, f.name + ".png", "64"]), 1)


class PreviewListTests(unittest.TestCase):
    def test_replaces_plasma_folder_preview(self):
        out = systemfolders.arbor_preview_list(["imagethumbnail", "directorythumbnail", "jpegthumbnail"])
        self.assertEqual(out, ["imagethumbnail", "jpegthumbnail", "arbor-folder"])

    def test_empty_means_defaults(self):
        out = systemfolders.arbor_preview_list([])
        self.assertNotIn("directorythumbnail", out)
        self.assertEqual(out[-1], "arbor-folder")
        self.assertEqual(out.count("arbor-folder"), 1)

    def test_files_changed_also_names_desktop_url(self):
        from unittest import mock
        from PySide6.QtCore import QStandardPaths
        sent = []
        desk = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
        with mock.patch.object(systemfolders.QDBusConnection, "sessionBus") as bus:
            bus.return_value.send.side_effect = lambda m: sent.append(m.arguments()[0])
            systemfolders.notify_files_changed([os.path.join(desk, "Yeni Klasör"), "/tmp/x"])
        self.assertEqual(sent, [[QUrl_local(os.path.join(desk, "Yeni Klasör")), "desktop:/Yeni Klasör",
                                 "file:///tmp/x"]])

    def test_forget_desktop_thumbs(self):
        folder = "/tmp/arbor-test-folder"
        files = deskthumb.cache_files(folder)
        for f in files:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            open(f, "wb").close()
        systemfolders.forget_desktop_thumbs([folder])
        self.assertFalse(any(os.path.exists(f) for f in files))


if __name__ == "__main__":
    unittest.main()
