"""Arama sorgusu süzgeçleri (backend/searchquery.py) testleri.

    python3 -m unittest tests.test_searchquery -v
"""
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from backend import searchquery as sq  # noqa: E402

MB = 1024 ** 2
GB = 1024 ** 3
NOW = datetime(2026, 6, 15, 12, 0, 0).timestamp()
DAY = 86400


def ts(y, m, d, h=12):
    return datetime(y, m, d, h).timestamp()


def match(text, name="a.txt", is_dir=False, size=10, mtime=NOW, tags=()):
    return sq.parse(text, now=NOW).matches(name, is_dir, size, mtime, tags)


class ParseTextTests(unittest.TestCase):
    def test_plain_text_has_no_filters(self):
        q = sq.parse("rapor 2024")
        self.assertEqual(q.terms, ["rapor", "2024"])
        self.assertFalse(q.has_filters)
        self.assertEqual(q.errors, [])
        self.assertFalse(q.empty)

    def test_turkish_i_equivalence_kept(self):
        self.assertTrue(match("IŞIK", name="ışık notları.txt"))
        self.assertTrue(match("ışık", name="IŞIK.txt"))
        self.assertTrue(match("istanbul", name="Iıİi ISTANBUL.txt"))

    def test_all_terms_must_match(self):
        self.assertTrue(match("tatil foto", name="Tatil Foto 3.jpg"))
        self.assertFalse(match("tatil video", name="Tatil Foto 3.jpg"))

    def test_quoted_phrase_is_one_term(self):
        q = sq.parse('"yaz tatili" foto')
        self.assertEqual(q.terms, ["yaz tatili", "foto"])
        self.assertTrue(match('"yaz tatili"', name="Yaz Tatili.txt"))
        self.assertFalse(match('"yaz tatili"', name="tatili yaz.txt"))

    def test_unknown_key_is_plain_text(self):
        q = sq.parse("foo:bar")
        self.assertEqual(q.terms, ["foo:bar"])
        self.assertFalse(q.has_filters)
        self.assertEqual(q.errors, [])

    def test_text_property_keeps_free_text_only(self):
        q = sq.parse("Rapor size:>1M \"iç içe\" kind:belge")
        self.assertEqual(q.text, "Rapor iç içe")

    def test_empty(self):
        self.assertTrue(sq.parse("   ").empty)
        self.assertFalse(sq.parse("size:>1M").empty)


class SizeTests(unittest.TestCase):
    def test_greater_than_megabytes(self):
        self.assertTrue(match("size:>100M", size=200 * MB))
        self.assertFalse(match("size:>100M", size=50 * MB))
        self.assertFalse(match("size:>100M", size=100 * MB))

    def test_units_and_aliases(self):
        self.assertTrue(match("boyut:<1k", size=1000))
        self.assertFalse(match("boyut:<1k", size=1024))
        self.assertTrue(match("size:>1GB", size=2 * GB))
        self.assertTrue(match("size:>=1gb", size=GB))
        self.assertTrue(match("size:<=1KiB", size=1024))

    def test_decimals(self):
        self.assertTrue(match("size:>1.5G", size=2 * GB))
        self.assertFalse(match("size:>1.5G", size=GB))
        self.assertTrue(match("size:>1,5G", size=2 * GB))

    def test_bare_number_is_bytes_exact_when_no_operator(self):
        self.assertTrue(match("size:0", size=0))
        self.assertFalse(match("size:0", size=1))
        self.assertTrue(match("size:=5", size=5))

    def test_range(self):
        self.assertTrue(match("size:1M..10M", size=5 * MB))
        self.assertFalse(match("size:1M..10M", size=11 * MB))
        self.assertFalse(match("size:1M..10M", size=MB - 1))
        self.assertTrue(match("size:1M..10M", size=MB))

    def test_directories_never_match_size(self):
        self.assertFalse(match("size:>1k", is_dir=True, size=-1))
        self.assertFalse(match("size:<1M", is_dir=True, size=-1))

    def test_invalid(self):
        for bad in ("size:>abc", "size:", "size:>", "size:>10Q", "size:5M..1M", "size:>>5"):
            q = sq.parse(bad)
            self.assertEqual(len(q.errors), 1, bad)
            self.assertEqual(q.filters, [], bad)


class ModifiedTests(unittest.TestCase):
    def test_last_7_days(self):
        self.assertTrue(match("modified:<7d", mtime=NOW - 3 * DAY))
        self.assertFalse(match("modified:<7d", mtime=NOW - 8 * DAY))

    def test_older_than(self):
        self.assertTrue(match("modified:>30d", mtime=NOW - 40 * DAY))
        self.assertFalse(match("modified:>30d", mtime=NOW - 10 * DAY))

    def test_units(self):
        self.assertTrue(match("tarih:<2h", mtime=NOW - 3600))
        self.assertFalse(match("tarih:<2h", mtime=NOW - 3 * 3600))
        self.assertTrue(match("tarih:<2w", mtime=NOW - 10 * DAY))
        self.assertTrue(match("modified:<1mo", mtime=NOW - 20 * DAY))
        self.assertFalse(match("modified:<1mo", mtime=NOW - 40 * DAY))
        self.assertTrue(match("modified:<1y", mtime=NOW - 300 * DAY))
        self.assertTrue(match("modified:<30dk", mtime=NOW - 600))
        self.assertTrue(match("modified:<3g", mtime=NOW - DAY))
        self.assertTrue(match("modified:<1sa", mtime=NOW - 60))

    def test_after_date_is_strictly_after_that_day(self):
        self.assertTrue(match("modified:>2026-01-01", mtime=ts(2026, 1, 2, 0)))
        self.assertFalse(match("modified:>2026-01-01", mtime=ts(2026, 1, 1, 23)))
        self.assertTrue(match("modified:>=2026-01-01", mtime=ts(2026, 1, 1, 0)))

    def test_before_date(self):
        self.assertTrue(match("modified:<2026-01-01", mtime=ts(2025, 12, 31, 23)))
        self.assertFalse(match("modified:<2026-01-01", mtime=ts(2026, 1, 1, 0)))
        self.assertTrue(match("modified:<=2026-01-01", mtime=ts(2026, 1, 1, 23)))

    def test_exact_day_and_period(self):
        self.assertTrue(match("modified:2026-03-05", mtime=ts(2026, 3, 5, 18)))
        self.assertFalse(match("modified:2026-03-05", mtime=ts(2026, 3, 6, 1)))
        self.assertTrue(match("modified:2026-03", mtime=ts(2026, 3, 31, 23)))
        self.assertFalse(match("modified:2026-03", mtime=ts(2026, 4, 1, 0)))
        self.assertTrue(match("modified:2025", mtime=ts(2025, 7, 1)))
        self.assertFalse(match("modified:2025", mtime=ts(2026, 1, 1, 0)))

    def test_turkish_date_format(self):
        self.assertTrue(match("tarih:>01.01.2026", mtime=ts(2026, 2, 1)))
        self.assertFalse(match("tarih:>01.01.2026", mtime=ts(2025, 12, 1)))

    def test_range(self):
        self.assertTrue(match("modified:2026-01-01..2026-03-31", mtime=ts(2026, 3, 31, 20)))
        self.assertFalse(match("modified:2026-01-01..2026-03-31", mtime=ts(2026, 4, 1, 1)))
        self.assertFalse(match("modified:2026-01-01..2026-03-31", mtime=ts(2025, 12, 31, 20)))

    def test_keywords(self):
        self.assertTrue(match("tarih:bugün", mtime=ts(2026, 6, 15, 1)))
        self.assertFalse(match("tarih:bugün", mtime=ts(2026, 6, 14, 23)))
        self.assertTrue(match("modified:yesterday", mtime=ts(2026, 6, 14, 5)))
        self.assertTrue(match("modified:dün", mtime=ts(2026, 6, 14, 5)))
        self.assertTrue(match("modified:>today", mtime=ts(2026, 6, 16, 1)))

    def test_directories_match(self):
        self.assertTrue(match("modified:<7d", is_dir=True, size=-1, mtime=NOW - DAY))

    def test_invalid(self):
        for bad in ("modified:<abc", "modified:2026-13-45", "modified:", "modified:<7x", "modified:>2026-02-30",
                    "modified:2026-03-01..2026-01-01"):
            q = sq.parse(bad, now=NOW)
            self.assertEqual(len(q.errors), 1, bad)
            self.assertEqual(q.filters, [], bad)


class KindTests(unittest.TestCase):
    def test_kinds_by_extension(self):
        self.assertTrue(match("kind:video", name="film.MP4"))
        self.assertTrue(match("tür:resim", name="foto.jpeg"))
        self.assertTrue(match("kind:image", name="foto.png"))
        self.assertTrue(match("kind:ses", name="sarki.flac"))
        self.assertTrue(match("kind:audio", name="sarki.mp3"))
        self.assertTrue(match("kind:belge", name="rapor.pdf"))
        self.assertTrue(match("kind:document", name="rapor.docx"))
        self.assertTrue(match("kind:arşiv", name="yedek.zip"))
        self.assertTrue(match("kind:arsiv", name="yedek.tar.gz"))
        self.assertTrue(match("kind:archive", name="yedek.7z"))
        self.assertTrue(match("kind:kod", name="main.py"))
        self.assertTrue(match("kind:code", name="a.QML"))

    def test_kind_mismatch(self):
        self.assertFalse(match("kind:video", name="rapor.pdf"))
        self.assertFalse(match("kind:resim", name="film.mp4"))
        self.assertFalse(match("kind:video", name="noext"))

    def test_folder(self):
        self.assertTrue(match("kind:klasör", name="Belgeler", is_dir=True, size=-1))
        self.assertTrue(match("tür:klasor", name="x", is_dir=True, size=-1))
        self.assertTrue(match("kind:folder", name="x", is_dir=True, size=-1))
        self.assertTrue(match("kind:dir", name="x", is_dir=True, size=-1))
        self.assertFalse(match("kind:klasör", name="a.txt"))

    def test_folder_is_not_a_file_kind_even_with_extension(self):
        self.assertFalse(match("kind:video", name="x.mp4", is_dir=True, size=-1))

    def test_alternatives(self):
        self.assertTrue(match("kind:video|resim", name="a.png"))
        self.assertTrue(match("kind:video,resim", name="a.mp4"))
        self.assertFalse(match("kind:video|resim", name="a.pdf"))

    def test_invalid(self):
        q = sq.parse("tür:foo")
        self.assertEqual(len(q.errors), 1)
        self.assertEqual(q.filters, [])
        self.assertEqual(len(sq.parse("kind:").errors), 1)
        self.assertEqual(len(sq.parse("kind:video|foo").errors), 1)


class ExtTagTests(unittest.TestCase):
    def test_ext(self):
        self.assertTrue(match("ext:pdf", name="a.PDF"))
        self.assertTrue(match("uzantı:.pdf", name="a.pdf"))
        self.assertTrue(match("uzanti:pdf", name="a.pdf"))
        self.assertFalse(match("ext:pdf", name="a.pdfx"))
        self.assertFalse(match("ext:pdf", name="pdf"))
        self.assertTrue(match("ext:tar.gz", name="x.tar.gz"))
        self.assertTrue(match("ext:pdf,docx", name="x.docx"))
        self.assertTrue(match("ext:pdf|docx", name="x.pdf"))

    def test_ext_excludes_dirs(self):
        self.assertFalse(match("ext:pdf", name="a.pdf", is_dir=True, size=-1))

    def test_ext_invalid(self):
        self.assertEqual(len(sq.parse("ext:").errors), 1)
        self.assertEqual(len(sq.parse("ext:.").errors), 1)

    def test_tag(self):
        self.assertTrue(match("tag:iş", tags=["iş", "acil"]))
        self.assertTrue(match("etiket:İŞ", tags=["iş"]))
        self.assertFalse(match("tag:iş", tags=["ev"]))
        self.assertFalse(match("tag:iş", tags=[]))

    def test_tag_quoted_with_space(self):
        self.assertTrue(match('tag:"iş yeri"', tags=["iş yeri"]))

    def test_tag_callable_is_lazy(self):
        calls = []

        def tags():
            calls.append(1)
            return ["x"]
        q = sq.parse("tag:x ext:pdf")
        self.assertFalse(q.matches("a.txt", False, 1, NOW, tags))
        self.assertEqual(calls, [], "ucuz süzgeç elenince etiket okunmamalı")
        self.assertTrue(q.matches("a.pdf", False, 1, NOW, tags))
        self.assertEqual(calls, [1])

    def test_tag_invalid(self):
        self.assertEqual(len(sq.parse("tag:").errors), 1)


class CombineTests(unittest.TestCase):
    def test_filter_alone_matches_everything_that_fits(self):
        self.assertTrue(match("size:>1G", name="anything", size=2 * GB))

    def test_text_and_filters(self):
        q = "tatil kind:resim size:>1M modified:<30d"
        self.assertTrue(match(q, name="Tatil 1.jpg", size=3 * MB, mtime=NOW - DAY))
        self.assertFalse(match(q, name="Tatil 1.jpg", size=3 * MB, mtime=NOW - 90 * DAY))
        self.assertFalse(match(q, name="Tatil 1.mp4", size=3 * MB, mtime=NOW - DAY))
        self.assertFalse(match(q, name="Ev 1.jpg", size=3 * MB, mtime=NOW - DAY))

    def test_same_key_twice_is_and(self):
        self.assertTrue(match("size:>1M size:<10M", size=5 * MB))
        self.assertFalse(match("size:>1M size:<10M", size=20 * MB))

    def test_valid_filters_survive_a_broken_one(self):
        q = sq.parse("rapor size:>abc kind:belge")
        self.assertEqual(len(q.errors), 1)
        self.assertEqual(len(q.filters), 1)
        self.assertEqual(q.terms, ["rapor"])

    def test_error_carries_token_and_message(self):
        q = sq.parse("boyut:>abc")
        e = q.errors[0]
        self.assertEqual(e.token, "boyut:>abc")
        self.assertIn("boyut:>abc", e.message)
        self.assertTrue(e.message.strip())

    def test_problem_helper(self):
        self.assertEqual(sq.problem("rapor size:>1M"), "")
        self.assertIn("size:>abc", sq.problem("size:>abc"))


class SuggestTests(unittest.TestCase):
    def test_key_prefix(self):
        s = sq.suggest("rapor ki")
        self.assertTrue(any(x["insert"] == "kind:" for x in s))
        self.assertEqual(s[0]["start"], len("rapor "))

    def test_turkish_key_prefix(self):
        self.assertTrue(any(x["insert"] == "tür:" for x in sq.suggest("tü")))
        self.assertTrue(any(x["insert"] == "boyut:" for x in sq.suggest("bo")))

    def test_values_after_key(self):
        s = sq.suggest("kind:vi")
        self.assertEqual([x["insert"] for x in s], ["kind:video"])
        s = sq.suggest("tür:")
        self.assertTrue(len(s) >= 7)
        self.assertTrue(all(x["insert"].startswith("tür:") for x in s))

    def test_size_and_date_examples(self):
        self.assertTrue(any(x["insert"].startswith("size:>") for x in sq.suggest("size:")))
        self.assertTrue(any(x["insert"].startswith("modified:<") for x in sq.suggest("modified:")))

    def test_no_suggestion_for_plain_or_finished_text(self):
        self.assertEqual(sq.suggest("rapor "), [])
        self.assertEqual(sq.suggest(""), [])
        self.assertEqual(sq.suggest("kind:video "), [])

    def test_with_filter_appends_and_replaces_same_key(self):
        self.assertEqual(sq.with_filter("", "kind:video"), "kind:video")
        self.assertEqual(sq.with_filter("rapor", "kind:video"), "rapor kind:video")
        self.assertEqual(sq.with_filter("rapor kind:resim ext:pdf", "kind:video"), "rapor ext:pdf kind:video")
        self.assertEqual(sq.with_filter("tür:resim", "kind:video"), "kind:video")
        self.assertEqual(sq.with_filter("size:>1M", "size:>1G"), "size:>1G")


class WithoutFiltersTests(unittest.TestCase):
    def test_removes_only_filters(self):
        self.assertEqual(sq.without_filters('rapor kind:video "iç içe" size:>1M foo:bar'), 'rapor "iç içe" foo:bar')
        self.assertEqual(sq.without_filters("size:>1M"), "")
        self.assertEqual(sq.without_filters("düz metin"), "düz metin")


class WalkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="arbor-sq-")
        self.root = self.tmp.name
        self.addCleanup(self.tmp.cleanup)
        os.makedirs(os.path.join(self.root, "alt", "derin"))
        os.makedirs(os.path.join(self.root, ".gizli"))
        self.make("küçük.txt", 10)
        self.make("büyük.mkv", 5 * MB)
        self.make("alt/orta.pdf", 2 * MB)
        self.make("alt/derin/eski.pdf", 3 * MB, age_days=100)
        self.make(".gizli/x.mkv", 9 * MB)
        self.make(".nokta.txt", 1)

    def make(self, rel, size, age_days=0):
        p = os.path.join(self.root, rel)
        with open(p, "wb") as fh:
            fh.truncate(size)
        t = time.time() - age_days * DAY
        os.utime(p, (t, t))

    def run_q(self, text, hidden=False, **kw):
        q = sq.parse(text)
        return sorted(os.path.relpath(de.path, self.root) for de, _rel in sq.walk(self.root, q, hidden, **kw))

    def test_filter_only(self):
        self.assertEqual(self.run_q("size:>1M"), ["alt/derin/eski.pdf", "alt/orta.pdf", "büyük.mkv"])

    def test_text_and_filter(self):
        self.assertEqual(self.run_q("pdf size:>2500k"), ["alt/derin/eski.pdf"])

    def test_modified(self):
        self.assertEqual(self.run_q("ext:pdf modified:>30d"), ["alt/derin/eski.pdf"])
        self.assertEqual(self.run_q("ext:pdf modified:<30d"), ["alt/orta.pdf"])

    def test_hidden_respected(self):
        self.assertNotIn(".gizli/x.mkv", self.run_q("kind:video"))
        self.assertIn(".gizli/x.mkv", self.run_q("kind:video", hidden=True))

    def test_folders(self):
        self.assertEqual(self.run_q("kind:klasör"), ["alt", "alt/derin"])

    def test_rel_is_parent_dir(self):
        q = sq.parse("ext:pdf")
        got = {os.path.basename(de.path): rel for de, rel in sq.walk(self.root, q, False)}
        self.assertEqual(got, {"orta.pdf": "alt", "eski.pdf": os.path.join("alt", "derin")})

    def test_cancel(self):
        n = []
        for _ in sq.walk(self.root, sq.parse("size:>0"), False, cancelled=lambda: bool(n)):
            n.append(1)
        self.assertEqual(len(n), 1)

    def test_symlink_dir_not_followed(self):
        os.symlink(self.root, os.path.join(self.root, "alt", "dongu"))
        got = self.run_q("ext:pdf")
        self.assertEqual(got, ["alt/derin/eski.pdf", "alt/orta.pdf"])

    def test_tag_filter_uses_tags(self):
        p = os.path.join(self.root, "büyük.mkv")
        try:
            os.setxattr(p, "user.xdg.tags", "iş".encode())
        except OSError:
            self.skipTest("xattr desteklenmiyor")
        self.assertEqual(self.run_q("tag:iş"), ["büyük.mkv"])


if __name__ == "__main__":
    unittest.main()
