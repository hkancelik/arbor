"""Çeviri altyapısı testleri: katalog eksiksizliği, yer tutucular, çoğul biçimler, dil değişimi.

    python3 -m unittest tests.test_i18n -v
"""
import glob
import os
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_cfg = tempfile.TemporaryDirectory(prefix="arbor-i18n-")
os.environ["XDG_CONFIG_HOME"] = _cfg.name

from PySide6.QtCore import QCoreApplication  # noqa: E402

app = QCoreApplication.instance() or QCoreApplication(sys.argv)
app.setOrganizationName("Arbor")

import i18n_update  # noqa: E402
from backend import i18n  # noqa: E402


def _has_lrelease():
    try:
        subprocess.run(["lrelease6", "-help"], capture_output=True)
        return True
    except OSError:
        return False


class CatalogTests(unittest.TestCase):
    def test_every_source_message_is_in_each_catalog_and_translated(self):
        sources = {**i18n_update.qml_messages(), **i18n_update.py_messages()}
        files = glob.glob(os.path.join(ROOT, "translations", "arbor_*.ts"))
        self.assertTrue(files, "translations/ altında .ts yok")
        for path in files:
            have = i18n_update.load_existing(path)
            missing = [k[1] for k in sources if k not in have]
            self.assertEqual(missing[:5], [], f"{os.path.basename(path)}: çevrilmemiş/eksik metin var (tools/i18n_update.py)")

    def test_placeholders_match_between_source_and_translation(self):
        for path in glob.glob(os.path.join(ROOT, "translations", "arbor_*.ts")):
            for msg in ET.parse(path).getroot().iter("message"):
                src = msg.findtext("source")
                for form in msg.iter("numerusform") if msg.get("numerus") == "yes" else [msg.find("translation")]:
                    text = form.text or ""
                    want = sorted(set(re.findall(r"%\d", src)))
                    got = sorted(set(re.findall(r"%\d", text)))
                    self.assertEqual(want, got, f"{os.path.basename(path)}: {src!r} → {text!r}")

    def test_python_calls_use_constant_text(self):
        # i18n_update uyarıyı stderr'e yazar; sabit olmayan tr() çağrısı çeviri aracından kaçar
        import io
        import contextlib
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            i18n_update.py_messages()
        self.assertEqual(err.getvalue(), "")


@unittest.skipUnless(_has_lrelease(), "lrelease6 yok")
class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="arbor-qm-")
        ts = os.path.join(ROOT, "translations", "arbor_en.ts")
        subprocess.run(["lrelease6", "-silent", ts, "-qm", os.path.join(cls._tmp.name, "arbor_en.qm")], check=True)
        cls._old = i18n.DIR
        i18n.DIR = cls._tmp.name

    @classmethod
    def tearDownClass(cls):
        i18n.apply("tr")
        i18n.DIR = cls._old
        cls._tmp.cleanup()

    def test_source_language_is_turkish(self):
        i18n.apply("tr")
        self.assertEqual(i18n.tr("Bugün"), "Bugün")
        self.assertEqual(i18n.tr("“%1” bağlanamadı: %2", "a", "b"), "“a” bağlanamadı: b")

    def test_english_translation_and_plurals(self):
        self.assertEqual(i18n.apply("en"), "en")
        self.assertEqual(i18n.tr("Bugün"), "Today")
        self.assertEqual(i18n.tr("“%1” bağlanamadı: %2", "a", "b"), "“a” could not be connected: b")
        self.assertEqual(i18n.trn("%n öğe", 1), "1 item")
        self.assertEqual(i18n.trn("%n öğe", 5), "5 items")

    def test_unknown_language_falls_back_to_turkish(self):
        self.assertEqual(i18n.apply("xx"), "tr")
        self.assertEqual(i18n.tr("Bugün"), "Bugün")

    def test_untranslated_text_is_returned_as_is(self):
        i18n.apply("en")
        self.assertEqual(i18n.tr("Hiç çevrilmemiş bir cümle %1", 3), "Hiç çevrilmemiş bir cümle 3")

    def test_available_lists_source_and_compiled_languages(self):
        codes = [c for c, _ in i18n.available()]
        self.assertEqual(codes[0], "tr")
        self.assertIn("en", codes)

    def test_decimal_separator_follows_language(self):
        from backend.util import fmt_size
        i18n.apply("en")
        self.assertEqual(fmt_size(1536), "1.5 KB")
        i18n.apply("tr")
        self.assertEqual(fmt_size(1536), "1,5 KB")


if __name__ == "__main__":
    unittest.main()
