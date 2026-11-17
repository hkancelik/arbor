"""Erişilebilirlik (Plan 9.1): ortak denetimlerin ve dosya öğelerinin Accessible rolleri, adları ve durumları.

    python3 -m unittest tests.test_a11y -v

Ekran okuyucu (Orca) bir denetimi rolü ve adıyla okur: adı olmayan simge düğmesi yalnızca "düğme" diye duyulur.
Denetimler gerçek Arbor penceresinde ekransız prob ile oluşturulur (tests/_theme_qml_probe.py, "a11y" senaryosu);
ayrıca qml/ kaynakları statik taranır: adsız simge düğmesi ve anahtar kalmasın.
"""
import glob
import os
import re
import unittest

from tests.test_theme import run_probe

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class AccessibleControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_probe("a11y")
        cls.a = cls.out.get("a11y") or {}

    def test_probe_ran_clean(self):
        self.assertEqual(self.out["errors"], [])
        self.assertEqual(self.out["qmlErrors"], [])
        self.assertTrue(self.a)

    def test_button(self):
        b = self.a["button"]
        self.assertEqual((b["role"], b["name"]), ("button", "Kaydet"))
        n = self.a["buttonNamed"]
        self.assertEqual((n["role"], n["name"], n["description"]), ("button", "Onayla", "Değişiklikleri uygular"))

    def test_icon_button_is_named_by_tooltip(self):
        i = self.a["icon"]
        self.assertEqual((i["role"], i["name"]), ("button", "Üst klasör"))
        self.assertEqual(i["description"], "Alt+Yukarı")            # kısayol açıklamada
        self.assertEqual(self.a["iconNamed"]["name"], "Sekmeyi kapat")

    def test_switch_is_a_checkbox_with_state(self):
        off, on = self.a["switchOff"], self.a["switchOn"]
        self.assertEqual((off["role"], off["name"], off["checkable"], off["checked"]),
                         ("checkbox", "Hareketleri azalt", True, False))
        self.assertEqual((on["role"], on["name"], on["checked"]), ("checkbox", "Parlama", True))

    def test_checkbox(self):
        c = self.a["check"]
        self.assertEqual((c["role"], c["name"], c["checkable"], c["checked"]), ("checkbox", "Gizli dosyalar", True, True))

    def test_text_field(self):
        f = self.a["field"]
        self.assertEqual((f["role"], f["name"]), ("edit", "Klasör adı"))
        self.assertEqual(self.a["fieldNamed"]["name"], "Başlangıç numarası")

    def test_segmented_is_a_tab_list(self):
        s = self.a["segmented"]
        self.assertEqual((s["role"], s["name"]), ("tablist", "Görünüm"))
        segs = self.a["segments"]
        self.assertEqual([(x["name"], x["selected"]) for x in segs], [("Izgara", False), ("Liste", True)])
        self.assertTrue(all(x["selectable"] for x in segs))

    def test_tab_strip(self):
        self.assertEqual(self.a["tabs"]["role"], "tablist")
        tabs = self.a["tabItems"]
        self.assertEqual([(t["name"], t["selected"]) for t in tabs], [("Belgeler", False), ("İndirilenler", True)])
        # sekmelerin kapat düğmeleri ve "Yeni sekme" adsız kalmaz
        self.assertEqual(sorted(self.a["tabButtons"]),
                         ["Sekmeyi kapat: Belgeler", "Sekmeyi kapat: İndirilenler", "Yeni sekme"])

    def test_menu_item(self):
        m = self.a["menuItem"]
        self.assertEqual((m["role"], m["name"], m["description"]), ("menuitem", "Yeniden adlandır", "F2"))

    def test_file_items_in_grid(self):
        g = self.a["grid"]
        self.assertEqual(g["view"]["role"], "list")
        self.assertEqual([i["name"] for i in g["items"]], ["a.txt", "sub"])
        self.assertTrue(all(i["selectable"] for i in g["items"]))
        self.assertEqual(sum(1 for i in g["items"] if i["selected"]), 1)        # seçim durumu izlenir

    def test_file_items_in_list(self):
        ls = self.a["list"]
        self.assertEqual(ls["view"]["role"], "list")
        self.assertEqual([i["name"] for i in ls["items"]], ["a.txt", "sub"])
        self.assertEqual(sum(1 for i in ls["items"] if i["selected"]), 1)


def _blocks(type_name):
    """qml/ altındaki her `<type_name> {` bloğu: (dosya, satır, blok metni)."""
    # "component CapButton: IconButton {" bir tür tanımıdır, kullanım değil: adını kullanıldığı yerde alır
    start = re.compile(r"(?<![A-Za-z0-9_.])(?<!: )%s\s*\{" % re.escape(type_name))
    for path in sorted(glob.glob(os.path.join(ROOT, "qml", "*.qml"))):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for m in start.finditer(text):
            depth, i = 0, m.end() - 1
            while i < len(text):
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                i += 1
            yield os.path.basename(path), text.count("\n", 0, m.start()) + 1, text[m.start():i + 1]


class AccessibleNamesLintTests(unittest.TestCase):
    """Metni olmayan denetimler adını kullanıldığı yerde alır: adsız kalan olmasın."""

    def _unnamed(self, type_name, props):
        return ["qml/%s:%d" % (f, line) for f, line, block in _blocks(type_name)
                if not any(re.search(r"\b%s\s*:" % p, block) for p in props)]

    def test_every_icon_button_has_a_name(self):
        for typ in ("IconButton", "CapButton"):         # CapButton: HeaderBar'daki IconButton türevi
            self.assertEqual(self._unnamed(typ, ("tip", "accessibleName")), [],
                             "%s'a tip ya da accessibleName verin (ekran okuyucu simgeyi okuyamaz)" % typ)

    def test_every_switch_has_a_name(self):
        self.assertEqual(self._unnamed("PSwitch", ("accessibleName",)), [],
                         "PSwitch'in metni yoktur: accessibleName verin")

    def test_every_segmented_has_a_name(self):
        self.assertEqual(self._unnamed("Segmented", ("accessibleName",)), [],
                         "Segmented'a grubun adını accessibleName ile verin")

    def test_lint_finds_blocks(self):
        self.assertGreater(len(list(_blocks("IconButton"))), 10)
        self.assertGreaterEqual(len(list(_blocks("PSwitch"))), 4)


if __name__ == "__main__":
    unittest.main()
