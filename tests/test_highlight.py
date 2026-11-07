"""Önizlemede sözdizimi renklendirme ve JSON biçimlendirme (backend/highlight.py) testleri.

    python3 -m unittest tests.test_highlight -v
"""
import json
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

app = QCoreApplication.instance() or QCoreApplication(sys.argv)

from backend import highlight  # noqa: E402


def html_to_text(html):
    """Zengin metni Qt'nin göreceği düz metne çevirir (etiketler atılır, varlıklar çözülür)."""
    import html as _h
    import re
    return _h.unescape(re.sub(r"<[^>]*>", "", html))


def colors_of(html):
    """HTML'deki renkli parçalar: {metin: renk}."""
    import re
    return {m.group(2): m.group(1) for m in re.finditer(r'<span style="color:(#[0-9a-fA-F]{6})[^"]*">([^<]*)</span>', html)}


class LanguageTests(unittest.TestCase):
    def test_by_extension(self):
        self.assertEqual(highlight.language_for("/a/b.py"), "python")
        self.assertEqual(highlight.language_for("/a/b.JS"), "c")
        self.assertEqual(highlight.language_for("/a/b.rs"), "c")
        self.assertEqual(highlight.language_for("/a/b.json"), "json")
        self.assertEqual(highlight.language_for("/a/b.md"), "markdown")
        self.assertEqual(highlight.language_for("/a/b.sh"), "shell")
        self.assertEqual(highlight.language_for("/a/b.yaml"), "yaml")
        self.assertEqual(highlight.language_for("/a/b.ini"), "ini")
        self.assertEqual(highlight.language_for("/a/b.html"), "xml")
        self.assertEqual(highlight.language_for("/a/b.log"), "log")

    def test_by_name_and_mime(self):
        self.assertEqual(highlight.language_for("/a/Makefile"), "shell")
        self.assertEqual(highlight.language_for("/a/.bashrc"), "shell")
        self.assertEqual(highlight.language_for("/a/betik", "application/x-shellscript"), "shell")
        self.assertEqual(highlight.language_for("/a/veri", "application/json"), "json")
        self.assertEqual(highlight.language_for("/a/betik", "text/x-python3"), "python")

    def test_plain_text_has_no_language(self):
        self.assertEqual(highlight.language_for("/a/notlar.txt", "text/plain"), "")
        self.assertEqual(highlight.language_for("/a/OKUBENI"), "")


class JsonTests(unittest.TestCase):
    def test_pretty(self):
        self.assertEqual(highlight.pretty_json('{"a":1,"b":[1,2]}'), '{\n  "a": 1,\n  "b": [\n    1,\n    2\n  ]\n}')

    def test_keeps_order_and_unicode(self):
        self.assertEqual(highlight.pretty_json('{"z":"ğ","a":0}'), '{\n  "z": "ğ",\n  "a": 0\n}')

    def test_invalid_returns_none(self):
        self.assertIsNone(highlight.pretty_json('{"a": '))
        self.assertIsNone(highlight.pretty_json(""))


class HtmlTests(unittest.TestCase):
    def test_python_tokens_colored(self):
        html = highlight.to_html('def f(x):\n    return "hi"  # yorum\n', "python", dark=True)
        c = colors_of(html)
        self.assertIn("def", c)
        self.assertIn("return", c)
        self.assertIn('"hi"', c)
        self.assertIn("# yorum", c)
        self.assertNotEqual(c["def"], c['"hi"'])
        self.assertNotEqual(c['"hi"'], c["# yorum"])

    def test_text_preserved(self):
        src = 'int main() {\n\tif (a < b && c > d) return 0; // "x"\n}\n'
        html = highlight.to_html(src, "c", dark=False)
        self.assertEqual(html_to_text(html), src)

    def test_markup_is_escaped(self):
        """Dosya içeriği zengin metne gömülür: etiket olarak yorumlanmamalı (ör. uzak <img> yüklenmesin)."""
        src = '<img src="http://kotu.example/x.png"> &amp; <b>kalın</b>'
        for lang in ("xml", "markdown", "python", "c"):
            html = highlight.to_html(src, lang, dark=True)
            self.assertNotIn("<img", html)
            self.assertNotIn("<b>", html)
            self.assertEqual(html_to_text(html), src, lang)

    def test_dark_and_light_differ(self):
        a = colors_of(highlight.to_html("def f(): pass", "python", dark=True))
        b = colors_of(highlight.to_html("def f(): pass", "python", dark=False))
        self.assertNotEqual(a["def"], b["def"])

    def test_json_keys_and_values(self):
        html = highlight.to_html('{\n  "ad": "Arbor",\n  "sayi": 3,\n  "acik": true\n}', "json", dark=True)
        c = colors_of(html)
        self.assertNotEqual(c['"ad"'], c['"Arbor"'])
        self.assertIn("3", c)
        self.assertIn("true", c)

    def test_markdown_heading(self):
        c = colors_of(highlight.to_html("# Başlık\nmetin `kod`\n", "markdown", dark=True))
        self.assertIn("# Başlık", c)
        self.assertIn("`kod`", c)

    def test_shell_and_log(self):
        c = colors_of(highlight.to_html('if [ -f "$X" ]; then echo $HOME; fi # not', "shell", dark=True))
        for t in ("if", '"$X"', "$HOME", "# not"):
            self.assertIn(t, c)
        c = colors_of(highlight.to_html("2024-01-01 12:00:00 ERROR çöktü\nINFO tamam\n", "log", dark=True))
        self.assertIn("ERROR", c)
        self.assertNotEqual(c["ERROR"], c["INFO"])

    def test_unknown_language_returns_empty(self):
        self.assertEqual(highlight.to_html("x", "", dark=True), "")

    def test_wrapped_in_pre(self):
        html = highlight.to_html("a = 1", "python", dark=True)
        self.assertTrue(html.startswith("<pre"))
        self.assertTrue(html.endswith("</pre>"))

    def test_large_input_is_fast(self):
        src = ('function f(a, b) { return a + "s" + 42; } // y\n' * 1500)[:60000]
        t = time.monotonic()
        highlight.to_html(src, "c", dark=True)
        self.assertLess(time.monotonic() - t, 0.5)


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="arbor-hl-")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, data):
        p = os.path.join(self.tmp.name, name)
        with open(p, "wb") as fh:
            fh.write(data if isinstance(data, bytes) else data.encode())
        return p

    def test_json_file_pretty_and_colored(self):
        p = self.write("a.json", '{"a":1}')
        html = highlight.render(p, "application/json", 5000, True)
        self.assertEqual(html_to_text(html), '{\n  "a": 1\n}')

    def test_invalid_json_shown_raw(self):
        p = self.write("a.json", '{"a":1,')
        html = highlight.render(p, "application/json", 5000, True)
        self.assertEqual(html_to_text(html), '{"a":1,')

    def test_big_json_still_pretty_but_cut(self):
        data = json.dumps({"k%d" % i: i for i in range(20000)}, separators=(",", ":"))
        self.assertGreater(len(data), 5000)
        p = self.write("b.json", data)
        text = html_to_text(highlight.render(p, "application/json", 5000, True))
        self.assertTrue(text.startswith('{\n  "k0": 0,\n  "k1": 1,'))
        self.assertLessEqual(len(text), 5000)

    def test_limit_respected(self):
        p = self.write("x.py", "x = 1\n" * 10000)
        text = html_to_text(highlight.render(p, "text/x-python", 600, True))
        self.assertLessEqual(len(text), 600)
        self.assertTrue(text.startswith("x = 1\n"))

    def test_plain_and_binary_give_empty(self):
        self.assertEqual(highlight.render(self.write("n.txt", "merhaba"), "text/plain", 5000, True), "")
        self.assertEqual(highlight.render(self.write("b.py", b"a\0b"), "text/x-python", 5000, True), "")
        self.assertEqual(highlight.render(os.path.join(self.tmp.name, "yok.py"), "", 5000, True), "")

    def test_fifo_not_opened(self):
        p = os.path.join(self.tmp.name, "boru.py")
        os.mkfifo(p)
        self.assertEqual(highlight.render(p, "", 5000, True), "")


class HighlighterTests(unittest.TestCase):
    """Arka planda çalışır; hızlı gezinmede eski istekler bayat sonuç döndürmez."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="arbor-hl-")
        self.h = highlight.Highlighter()
        self.got = []
        self.h.ready.connect(lambda tok, html: self.got.append((tok, html)))

    def tearDown(self):
        self.h.shutdown()
        self.tmp.cleanup()

    def wait(self, n=1, timeout=5):
        end = time.monotonic() + timeout
        while len(self.got) < n and time.monotonic() < end:
            app.processEvents()
            time.sleep(0.005)
        # geç gelecek fazlalıklar da görülsün
        for _ in range(20):
            app.processEvents()
            time.sleep(0.005)

    def write(self, name, text):
        p = os.path.join(self.tmp.name, name)
        with open(p, "w") as fh:
            fh.write(text)
        return p

    def test_async_result(self):
        p = self.write("a.py", "def f(): pass\n")
        tok = self.h.request("ql", p, "", 5000, True)
        self.wait()
        self.assertEqual(len(self.got), 1)
        self.assertEqual(self.got[0][0], tok)
        self.assertIn("def", self.got[0][1])

    def test_superseded_requests_dropped(self):
        paths = [self.write("f%d.py" % i, "x%d = %d\n" % (i, i) * 3000) for i in range(8)]
        toks = [self.h.request("ql", p, "", 60000, True) for p in paths]
        self.wait()
        self.assertTrue(self.got)
        self.assertEqual(self.got[-1][0], toks[-1])
        self.assertIn("x7", self.got[-1][1])
        self.assertLess(len(self.got), len(toks))

    def test_channels_independent(self):
        a = self.write("a.py", "a = 1\n")
        b = self.write("b.py", "b = 2\n")
        ta = self.h.request("ql", a, "", 5000, True)
        tb = self.h.request("pane", b, "", 5000, True)
        self.wait(2)
        self.assertEqual({t for t, _ in self.got}, {ta, tb})

    def test_plain_file_reports_empty(self):
        p = self.write("n.txt", "düz")
        tok = self.h.request("ql", p, "text/plain", 5000, True)
        self.wait()
        self.assertEqual(self.got, [(tok, "")])


if __name__ == "__main__":
    unittest.main()
