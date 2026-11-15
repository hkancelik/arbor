"""Klavye erişilebilirliği (Plan 9.2): iletişim pencerelerinde odak tuzağı, Esc ve Enter.

    python3 -m unittest tests.test_keyboard -v

Kurallar: pencere açıkken Tab / Shift+Tab odağı pencerenin dışına çıkarmaz; Esc vazgeçer (onay işlevi çağrılmaz);
Enter ve Return odaktaki düğmeyi (açılışta birincil eylemi) çalıştırır. Gerçek pencerede, ekransız prob ile.
"""
import unittest

from tests.test_live import run_probe

DIALOGS = ("confirm", "input", "batchRename", "conflict", "settingsDialog")


class DialogKeyboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_probe("dialogs")
        cls.d = cls.out.get("dialogs") or {}

    def test_probe_ran_clean(self):
        self.assertEqual(self.out["errors"], [])
        self.assertEqual(self.out["qmlErrors"], [])
        self.assertEqual(sorted(k for k in self.d if k in DIALOGS), sorted(DIALOGS))

    def test_dialogs_take_focus_when_opened(self):
        for name in DIALOGS:
            self.assertTrue(self.d[name]["opened"], name)
            self.assertTrue(self.d[name]["focusInside"], name)

    def test_tab_and_shift_tab_stay_inside(self):
        for name in DIALOGS:
            self.assertTrue(self.d[name]["inside"], "%s: Tab odağı pencerenin dışına çıkardı" % name)
            # tuzak "odak hiç kıpırdamıyor" demek değildir: en az iki öğe arasında gezilir
            self.assertGreaterEqual(self.d[name]["distinct"], 2, name)

    def test_escape_closes_without_accepting(self):
        for name in DIALOGS:
            self.assertTrue(self.d[name]["closedByEsc"], name)
            self.assertEqual(self.d[name]["acceptedAfterEsc"], 0, name)

    def test_return_and_enter_confirm(self):
        c = self.d["confirm"]
        self.assertEqual(c["return"], {"closed": True, "accepted": 1})
        self.assertEqual(c["enter"], {"closed": True, "accepted": 1})       # sayısal tuş takımındaki Enter de

    def test_safe_confirm_defaults_to_cancel(self):
        # güvenlik uyarılarında odak Vazgeç'tedir: Enter kapatır ama onaylamaz
        self.assertEqual(self.d["confirm"]["safe"], {"closed": True, "accepted": 0})

    def test_input_dialog_enter_accepts_field_text(self):
        i = self.d["input"]
        self.assertTrue(i["fieldFocused"])
        self.assertEqual((i["closedByEnter"], i["accepted"], i["value"]), (True, 1, "ilk"))

    def test_settings_opens_on_a_button(self):
        self.assertTrue(self.d["settingsDialog"]["firstIsButton"], self.d["settingsDialog"]["first"])

    def test_segmented_arrow_keys(self):
        s = self.d["segmented"]
        self.assertTrue(s["focus"])
        self.assertEqual(s["afterRight"], "b")
        self.assertEqual(s["afterEnd"], "c")            # sonda durur, başa sarmaz
        self.assertEqual(s["afterLeft"], "b")
        self.assertEqual(s["picks"], 3)                 # yalnızca gerçek değişimler bildirilir
        self.assertTrue(s["ring"])

    def test_checkbox_shows_focus_ring(self):
        self.assertIs(self.d["checkboxRing"], True)


if __name__ == "__main__":
    unittest.main()
