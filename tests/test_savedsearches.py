"""Kayıtlı aramalar (backend/searches.py) testleri.

    python3 -m unittest tests.test_savedsearches -v
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_cfg = tempfile.TemporaryDirectory(prefix="arbor-searches-")
os.environ["XDG_CONFIG_HOME"] = _cfg.name

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(sys.argv)
app.setOrganizationName("Arbor")

from backend.searches import Searches  # noqa: E402


class SavedSearchTests(unittest.TestCase):
    def setUp(self):
        QSettings("Arbor", "arbor").remove("savedSearches")
        self.s = Searches()
        self.home = tempfile.TemporaryDirectory(prefix="arbor-ss-root-")
        self.addCleanup(self.home.cleanup)
        self.root = self.home.name

    def test_save_and_list(self):
        self.assertTrue(self.s.save("Büyük videolar", self.root, "kind:video size:>1G", "name"))
        items = self.s.items
        self.assertEqual(len(items), 1)
        self.assertEqual((items[0]["name"], items[0]["root"], items[0]["query"], items[0]["kind"]),
                         ("Büyük videolar", self.root, "kind:video size:>1G", "name"))
        self.assertTrue(items[0]["id"])
        self.assertFalse(items[0]["missing"])

    def test_changed_signal(self):
        hits = []
        self.s.changed.connect(lambda: hits.append(1))
        self.s.save("a", self.root, "x", "name")
        self.assertEqual(len(hits), 1)

    def test_rejects_empty_name_or_query(self):
        self.assertFalse(self.s.save("   ", self.root, "x", "name"))
        self.assertFalse(self.s.save("a", self.root, "  ", "name"))
        self.assertFalse(self.s.save("a", "", "x", "name"))
        self.assertEqual(self.s.items, [])

    def test_unknown_kind_becomes_name(self):
        self.s.save("a", self.root, "x", "bogus")
        self.assertEqual(self.s.items[0]["kind"], "name")
        self.s.save("b", self.root, "x", "content")
        self.assertEqual(self.s.items[1]["kind"], "content")

    def test_same_name_replaces(self):
        self.s.save("Foto", self.root, "kind:resim", "name")
        self.s.save("foto", self.root, "ext:png", "name")
        self.assertEqual(len(self.s.items), 1)
        self.assertEqual(self.s.items[0]["query"], "ext:png")

    def test_persists_across_instances(self):
        self.s.save("a", self.root, "size:>1M", "name")
        again = Searches()
        self.assertEqual([i["query"] for i in again.items], ["size:>1M"])
        self.assertEqual(again.items[0]["id"], self.s.items[0]["id"])

    def test_rename(self):
        self.s.save("a", self.root, "x", "name")
        sid = self.s.items[0]["id"]
        self.assertTrue(self.s.rename(sid, "  Yeni ad "))
        self.assertEqual(self.s.items[0]["name"], "Yeni ad")
        self.assertFalse(self.s.rename(sid, "  "))
        self.assertFalse(self.s.rename("yok", "b"))
        self.assertEqual(Searches().items[0]["name"], "Yeni ad")

    def test_rename_to_existing_name_refused(self):
        self.s.save("a", self.root, "x", "name")
        self.s.save("b", self.root, "y", "name")
        self.assertFalse(self.s.rename(self.s.items[1]["id"], "A"))

    def test_remove(self):
        self.s.save("a", self.root, "x", "name")
        self.s.save("b", self.root, "y", "name")
        self.s.remove(self.s.items[0]["id"])
        self.assertEqual([i["name"] for i in self.s.items], ["b"])
        self.assertEqual([i["name"] for i in Searches().items], ["b"])
        self.s.remove("yok")
        self.assertEqual(len(self.s.items), 1)

    def test_missing_root_flagged(self):
        self.s.save("a", os.path.join(self.root, "silinmis"), "x", "name")
        self.assertTrue(self.s.items[0]["missing"])

    def test_corrupt_storage_is_ignored(self):
        QSettings("Arbor", "arbor").setValue("savedSearches", "{bozuk")
        self.assertEqual(Searches().items, [])
        QSettings("Arbor", "arbor").setValue("savedSearches", '[1, {"name": "a"}, {"id": "i", "name": "n", "root": "/", "query": "q"}]')
        got = Searches().items
        self.assertEqual([g["id"] for g in got], ["i"])
        self.assertEqual(got[0]["kind"], "name")

    def test_helpers_delegate_to_parser(self):
        self.assertEqual(self.s.problem("size:>1M"), "")
        self.assertIn("size:>x", self.s.problem("size:>x"))
        self.assertEqual(self.s.withFilter("a kind:resim", "kind:video"), "a kind:video")
        self.assertTrue(any(x["insert"] == "kind:" for x in self.s.suggest("ki")))
        self.assertEqual(self.s.withoutFilters("a kind:video"), "a")


if __name__ == "__main__":
    unittest.main()
