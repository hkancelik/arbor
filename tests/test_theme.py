"""Tema belirteçleri (qml/Theme.qml) testleri: gerçek Arbor penceresinde ekransız prob ile.

    python3 -m unittest tests.test_theme -v
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE = os.path.join(ROOT, "tests", "_theme_qml_probe.py")
# QML'in kendi hataları: tanımsız ad, tür hatası, bulunamayan bileşen
_QML_ERR = re.compile(r"TypeError|ReferenceError|is not a type")


def run_probe(scenario):
    """Probu geçici HOME ve XDG dizinleriyle alt süreçte çalıştırır; son satırdaki JSON'u döndürür.
    stderr'deki QML hata satırları `qmlErrors` altında gelir."""
    with tempfile.TemporaryDirectory(prefix="arbor-theme-") as home:
        folder = os.path.join(home, "dir")
        os.makedirs(os.path.join(folder, "sub"))
        with open(os.path.join(folder, "a.txt"), "w") as f:
            f.write("x")
        os.makedirs(home + "/data")
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", HOME=home, XDG_CONFIG_HOME=home + "/cfg",
                   XDG_CACHE_HOME=home + "/cache", XDG_DATA_HOME=home + "/data")
        r = subprocess.run([sys.executable, "-I", PROBE, scenario, folder],
                           capture_output=True, text=True, timeout=60, env=env, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    out["qmlErrors"] = [ln for ln in r.stderr.splitlines() if _QML_ERR.search(ln)]
    out["stderr"] = r.stderr
    return out


class ThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_probe("tokens")  # üç test aynı çıktıyı okur: pencere bir kez açılsın

    def test_tokens_per_theme(self):
        out = self.out
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["qmlErrors"], [])
        t = out["themes"]
        self.assertEqual([t[k]["canvas"] for k in ("grafit", "sut", "renk")], ["#0a0a0b", "#f2f2f4", "#0c0e0c"])
        self.assertEqual(t["grafit"]["accent"], "#f2f2f4")
        self.assertEqual(t["sut"]["accent"], "#18181a")
        self.assertEqual(t["renk"]["accent"], "#5fae52")
        self.assertTrue(t["grafit"]["dark"]); self.assertFalse(t["sut"]["dark"])
        self.assertEqual(t["sut"]["primary"], "#18181a"); self.assertEqual(t["sut"]["onPrimary"], "#ffffff")
        self.assertEqual(t["grafit"]["primary"], "#f2f2f4"); self.assertEqual(t["grafit"]["onPrimary"], "#111111")
        self.assertEqual(t["renk"]["primary"], "#5fae52")
        # spec: Renkli cam'da ana düğme vurgu zeminde koyu yazı; onAccent aynı rengi izler
        self.assertEqual(t["renk"]["onPrimary"], "#0b1a08")
        self.assertEqual(t["renk"]["all"]["onAccent"], "#0b1a08")
        self.assertEqual(t["sut"]["all"]["onAccent"], "#ffffff")

    def test_icon_url_carries_revision(self):
        a, b = self.out["iconBefore"], self.out["iconAfter"]
        self.assertTrue(a.startswith("image://icon/go-up|@"))
        self.assertNotEqual(a, b)
        # bağlı Image.source da değişir (önbellek yeni adresle yeniden ister); sürüm paletinkidir
        self.assertNotEqual(self.out["boundBefore"], self.out["boundAfter"])
        self.assertTrue(self.out["boundAfter"].endswith("@%d" % self.out["revAfter"]))
        self.assertEqual(self.out["revAfter"], self.out["designRev"])

    def test_reduce_motion_zeroes_durations(self):
        self.assertEqual(self.out["durNormal"], 180)
        self.assertEqual(self.out["durReduced"], 0)

    def test_fixed_tokens_moved_to_theme(self):
        # bileşenlerin içindeki sabit renkler Theme'den okunur; değerler taşınmadan öncekiyle aynıdır
        t = self.out["themes"]
        self.assertEqual([t[k]["fixed"]["switchKnob"] for k in ("grafit", "sut", "renk")],
                         ["#e9e9ec", "#ffffff", "#e9e9ec"])
        self.assertEqual([t[k]["fixed"]["sliderKnob"] for k in ("grafit", "sut", "renk")],
                         ["#f2f2f2", "#ffffff", "#5fae52"])
        self.assertEqual([t[k]["fixed"]["fieldSolid"] for k in ("grafit", "sut", "renk")],
                         ["#14161a", "#ffffff", "#14161a"])
        for name in ("grafit", "sut", "renk"):
            f = t[name]["fixed"]
            self.assertEqual(f["arborGreen"], "#5fae52")
            self.assertEqual(f["wallpaperMonitorBg"], "#0b0c0f")
            self.assertEqual(f["wallpaperCardBg"], "#181a20")
            self.assertEqual(f["wallpaperSubtext"], "#6b717d")
            self.assertEqual(f["wallpaperClock"], "#ffffff")
            self.assertEqual(f["wallpaperClockShadow"], "#000000")
            self.assertEqual(f["tagColors"], ["#E5534B", "#E8913A", "#D9B53B", "#4FB477", "#3FA7C9", "#5B7FE6",
                                              "#9B6BDA", "#D466A6"])
            self.assertIs(f["reduceMotion"], False)
        self.assertIs(self.out["reduceMotionOn"], True)

    def test_transparency_scales_glass(self):
        s = self.out["transparency"]
        self.assertEqual([s[k]["alphaScale"] for k in ("low", "normal", "high")], [1.6, 1, 0.75])
        self.assertEqual([s[k]["blur"] for k in ("low", "normal", "high")], [0.5, 1, 1.3])
        # "Kapalı" (Plan 10.2): bulanıklık yok, yüzeyler daha da opak; menü yaprağı tam opak
        self.assertEqual((s["off"]["blur"], s["off"]["glassOff"]), (0, True))
        self.assertGreater(s["off"]["alphaScale"], s["low"]["alphaScale"])
        self.assertEqual(s["off"]["menuFillA"], 1)
        self.assertFalse(s["normal"]["glassOff"])
        # Süt'te cam dolgusu beyaz %62: az saydamlıkta en fazla 1'e kırpılır
        self.assertAlmostEqual(s["normal"]["glassFillA"], 0.62, places=2)
        self.assertAlmostEqual(s["low"]["glassFillA"], 0.992, places=2)
        self.assertLess(s["high"]["glassFillA"], s["normal"]["glassFillA"])
        # saydamlık simgeleri değiştirmez: sürüm artıp bütün simgeleri boşuna yeniden istetmesin
        self.assertEqual(s["low"]["rev"], s["high"]["rev"])

    def test_no_blue_in_neutral_themes(self):
        # Grafit ve Süt'te hiçbir renk belirteci mavimsi olmamalı (git renkleri dahil; disk grafiği kategorileri hariç)
        for name in ("grafit", "sut"):
            for key, c in self.out["themes"][name]["all"].items():
                r, g, b = int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
                self.assertFalse(b - max(r, g) > 40, "%s.%s mavi: %s" % (name, key, c))


class LiveThemeTests(unittest.TestCase):
    def test_icons_follow_live_theme_switch(self):
        # Grafit → Süt çalışırken: değişimden sonraki her simge isteği yeni paleti görmeli (QML bağlamaları
        # Python yuvasından önce çalışırsa is_dark() eski kalıp klasörler eski temanın çizgisiyle çiziliyordu)
        out = run_probe("live_icons")
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["qmlErrors"], [])
        self.assertEqual((out["grafitLine"], out["sutLine"]), ("#c6c6ca", "#3b3b40"))
        after = out["after"]
        self.assertTrue(after)
        self.assertEqual([r["id"] for r in after if r["dark"]], [])
        line_folders = [r for r in after if r["id"].startswith("arbor-folder::%7C")]
        self.assertTrue(line_folders)
        # cam klasör: çizim temaya göre yapılır; değişimden sonraki isteklerde eski tema kalmamalı
        self.assertEqual({r["theme"] for r in line_folders}, {"sut"})
        # piksel: Süt gövdesi (#333337..#38383c) Grafit'ten (en çok #28282b) belirgin açık
        self.assertTrue(all(int(r["color"][1:3], 16) >= 0x30 for r in line_folders), [r["color"] for r in line_folders])

    def test_icons_scenario(self):
        # klasör ve dosya görünümde Arbor'un kendi çizimiyle gelir (Breeze/Dolphin simgesi değil)
        out = run_probe("icons")
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["qmlErrors"], [])
        sources = out["sources"]
        self.assertTrue(any(s.startswith("image://icon/arbor-folder:") for s in sources), sources)
        self.assertTrue(any(s.startswith("image://icon/arbor-file:") for s in sources), sources)
        # sembolik bağ rozeti: URL değil, gerçek dosya yolu (Theme.icon sağlayıcıya düz yol verir)
        self.assertTrue(os.path.isfile(out["linkIcon"]), out["linkIcon"])
        self.assertTrue(out["linkIcon"].endswith("qml/icons/link-arrow.svg"))

    def test_own_line_icon_uses_line_color(self):
        # Arbor'un çizgi simgesi (bağ rozeti) sabit mavi değil, iki temada da temanın çizgi rengi
        out = run_probe("live_icons")
        self.assertEqual(out["errors"], [])
        before = {r["color"] for r in out["before"] if "link-arrow.svg" in r["id"]}
        after = {r["color"] for r in out["after"] if "link-arrow.svg" in r["id"]}
        self.assertEqual(before, {"#c6c6ca"})
        self.assertEqual(after, {"#3b3b40"})

    def test_no_blue_in_own_icons(self):
        # Arbor'un kendi simgeleri ve arka ucu eski mavi çizgiyi (#7fb0ec) taşımamalı
        hits = []
        for d in ("qml/icons", "backend"):
            for base, _dirs, files in os.walk(os.path.join(ROOT, d)):
                for f in files:
                    if f.endswith((".svg", ".py")):
                        with open(os.path.join(base, f), encoding="utf-8", errors="ignore") as fh:
                            if "7fb0ec" in fh.read().lower():
                                hits.append(f)
        self.assertEqual(hits, [])

    def test_reduce_motion_stops_folder_transitions(self):
        out = run_probe("motion")
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["normal"], {"enter": [200, 170], "scroll": 160})
        self.assertEqual(out["reduced"], {"enter": [0, 0], "scroll": 0})


class GlassPanelTests(unittest.TestCase):
    # Bulanıklığın yuvarlak dikdörtgene kırpıldığı elle QT_QUICK_BACKEND=rhi ile ekran görüntüsünde doğrulandı:
    # testlerin ekransız arka ucunda MultiEffect hiçbir şey çizmiyor (uyarısız), piksel denetimi burada yapılamaz.
    def assertNoGlassWarnings(self, out):
        self.assertEqual(out["qmlErrors"], [])
        bad = [ln for ln in out["stderr"].splitlines() if re.search(r"GlassPanel|ShaderEffectSource|MultiEffect|recursive", ln)]
        self.assertEqual(bad, [])

    def test_glass_panel_with_backdrop(self):
        out = run_probe("glass")
        self.assertEqual(out["errors"], [])
        self.assertTrue(out["hasBlur"])
        self.assertEqual(out["radius"], 16)
        self.assertNoGlassWarnings(out)
        self.assertTrue(out["grabWired"])

    def test_glass_capture_follows_panel(self):
        # yakalama dikdörtgeni = panelin backdrop'taki yeri, her yandan blurMax (32 × Theme.blur) payla
        out = run_probe("glass")
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["rectBefore"], [8, 28, 264, 164])
        self.assertEqual(out["rectMoved"], [38, 48, 264, 164])
        self.assertEqual(out["rectAfter"], [38, 48, 214, 164])
        self.assertEqual(out["rectAfter"], out["rectExpected"])

    def test_glass_capture_is_live_only_when_needed(self):
        # Plan 10.1: hareketsiz panel her karede GPU'ya yakalama yaptırmaz
        out = run_probe("glass_live")
        self.assertEqual(out["errors"], [])
        self.assertNoGlassWarnings(out)
        r = out["live"]
        self.assertEqual(r["panelSeesActive"], r["winActive"])
        self.assertTrue(r["winActive"], "ekransız pencere etkin değil: canlılık sınanamaz")
        # değişken zemin (içerik kayabilir): görünürken canlı, gizli ya da tam saydamken değil
        self.assertFalse(r["dynIsStatic"])
        self.assertTrue(r["dynVisible"])
        self.assertFalse(r["dynHidden"])
        self.assertFalse(r["dynTransparent"])
        self.assertTrue(r["dynBack"])
        self.assertTrue(r["dynStillLive"])
        # durağan zemin: ilk kareler alınır, sonra donar; bulanıklık (son kareyle) görünmeye devam eder
        self.assertTrue(r["staticFresh"])
        self.assertFalse(r["staticFrozen"])
        self.assertTrue(r["blurStillShown"])
        self.assertTrue(r["grabKeepsSource"])
        # taşınınca tazelenir ve yeniden donar
        self.assertTrue(r["staticAfterMove"])
        self.assertEqual(r["rectAfterMove"], 90 - 32)
        self.assertFalse(r["staticRefrozen"])
        # zemin kendini durağan ilan edebilir (pencere zemini): panel kendiliğinden donar,
        # zemin boyut ya da tema değiştirince tazelenir
        self.assertTrue(r["autoIsStatic"])
        self.assertFalse(r["autoFrozen"])
        self.assertTrue(r["autoAfterBackdropResize"])
        self.assertFalse(r["autoRefrozen"])
        self.assertTrue(r["autoAfterTheme"])
        self.assertTrue(r["staticAfterTheme"])

    def test_transparency_off_bypasses_all_effects(self):
        # Plan 10.2: zayıf GPU yolu. Yakalama, bulanıklık ve gölge efektleri kapanır; hata/uyarı yok
        out = run_probe("glass_off")
        self.assertEqual(out["errors"], [])
        self.assertNoGlassWarnings(out)
        r = out["glassOff"]
        n, off, back = r["normal"], r["off"], r["back"]
        self.assertEqual((n["blurOn"], n["grabHasSource"], n["blurVisible"], n["shadowVisible"], n["scrimBlur"]),
                         (True, True, True, True, True))
        self.assertEqual((off["blurOn"], off["live"], off["grabHasSource"], off["blurVisible"]),
                         (False, False, False, False))
        self.assertEqual((off["shadowVisible"], off["shadowLayer"]), (False, False))
        self.assertEqual((off["scrimBlur"], off["scrimHasSource"], off["scrimDim"]), (False, False, True))
        self.assertGreater(off["fillA"], n["fillA"])            # düz dolgu daha opak
        self.assertEqual(r["sidebar"], {"blurOn": False, "blurVisible": False})
        self.assertEqual(back, n)                               # geri açılınca her şey eski hâline döner

    def test_shell_panels_freeze_on_static_window_background(self):
        r = run_probe("glass_live")["live"]
        self.assertEqual(r["sidebar"], {"isStatic": True, "blurOn": True, "blurVisible": True})
        self.assertTrue(r["sidebarFrozen"])

    def test_glass_panel_inside_backdrop_falls_back(self):
        # backdrop panelin atasıysa yakalama kendini içerir: bulanıklık kapanmalı (GPU'da kapanışta çöküyordu)
        out = run_probe("glass_ancestor")
        self.assertEqual(out["errors"], [])
        self.assertFalse(out["hasBlur"])
        self.assertTrue(out["grabSourceNull"])
        self.assertNoGlassWarnings(out)

    def test_glass_panel_without_backdrop(self):
        out = run_probe("glass_no_backdrop")
        self.assertEqual(out["errors"], [])
        self.assertFalse(out["hasBlur"])
        self.assertTrue(out["grabSourceNull"])
        self.assertNoGlassWarnings(out)

    def test_controls_follow_theme(self):
        out = run_probe("controls")
        self.assertEqual(out["errors"], [])
        for th in ("grafit", "sut", "renk"):
            c = out[th]
            self.assertEqual(c["primaryBg"], c["themePrimary"])
            self.assertEqual(c["checkedFill"], c["themePrimary"])
            self.assertNotEqual(c["primaryBg"], "#3daee9")


class SheetsTests(unittest.TestCase):
    def test_sheets_use_glass(self):
        out = run_probe("sheets")
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["qmlErrors"], [])
        self.assertTrue(out["tabStripFound"])
        self.assertFalse(out["tabStripHasBottomLine"])
        self.assertTrue(out["selectionVisible"])
        # R4: her cam yaprağın backdrop'u dolu, atası değil ve bulanıklık gerçekten açık
        for name in ("menu", "toast", "selection"):
            p = out[name]
            self.assertIsNotNone(p, name)
            self.assertTrue(p["glass"], name)
            self.assertTrue(p["backdrop"], name)
            self.assertFalse(p["ancestor"], name)
            self.assertTrue(p["blurOn"], name)
            self.assertTrue(p["blurVisible"], name)
        # kapanan menü yakalamayı bırakır
        self.assertFalse(out["menuClosedBackdrop"])

    def test_folder_color_marble(self):
        out = run_probe("sheets")
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["marbleColor"], "#e5534b")
        # renk tabanda, parlaklık ayrı öğede: aynı öğede gradient rengi ezip bütün bilyeleri aynı yapıyordu
        self.assertFalse(out["marbleBaseGradient"])
        self.assertTrue(out["marbleSheenGradient"])
        self.assertTrue(out["marbleVisible"])
        self.assertTrue(out["marbleImageHidden"])
        self.assertTrue(out["plainMarbleHidden"])
        self.assertTrue(out["plainImageVisible"])


class ShellTests(unittest.TestCase):
    def test_shell_layout(self):
        out = run_probe("shell")
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["sidebar"]["x"], 10); self.assertEqual(out["sidebar"]["radius"], 16)
        self.assertEqual(out["preview"]["radius"], 16)
        self.assertGreaterEqual(out["preview"]["rightGap"], 10)
        self.assertEqual(sorted(out["capsules"]), ["capNav", "capSearch", "capTools", "capView"])
        self.assertTrue(out["glowVisible"])
        self.assertFalse(out["glowVisibleWhenOff"])

    def test_shell_panels_float_and_blur(self):
        # iki levha da pencere kenarından 10 px içeride yüzer; R4: backdrop dolu, ata değil, bulanıklık açık
        out = run_probe("shell")
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["qmlErrors"], [])
        self.assertEqual(out["sidebar"]["y"], 10)
        self.assertEqual(out["sidebar"]["bottomGap"], 10)
        self.assertEqual(out["preview"]["y"], 10)
        self.assertEqual(out["preview"]["rightGap"], 10)
        self.assertEqual(out["preview"]["bottomGap"], 10)
        for name in ("sidebarGlass", "previewGlass"):
            p = out[name]
            self.assertIsNotNone(p, name)
            self.assertTrue(p["glass"], name)
            self.assertTrue(p["backdrop"], name)
            self.assertFalse(p["ancestor"], name)
            self.assertTrue(p["blurOn"], name)
            self.assertTrue(p["blurVisible"], name)


class SettingsTests(unittest.TestCase):
    def test_settings_design_page(self):
        out = run_probe("settings")
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["categories"], ["Genel", "Tasarım", "Görünüm", "Onaylar", "Çöp", "Terminal"])
        self.assertEqual(out["afterClickSut"]["theme"], "sut")
        self.assertEqual(out["afterClickSut"]["canvas"], "#f2f2f4")
        self.assertFalse(out["afterClickSut"]["glassColorVisible"])
        self.assertTrue(out["afterClickRenk"]["glassColorVisible"])

    def test_settings_sheet_and_marbles(self):
        # cam yaprak (R4: arkası pencere içeriği, ata değil); Plasma hapı + Arbor yeşili + on renk; sıfırlama tasarımı da döndürür
        out = run_probe("settings")
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["qmlErrors"], [])
        self.assertEqual(out["pageAfterNav"], 1)
        self.assertTrue(out["sheet"]["glass"])
        self.assertTrue(out["sheet"]["backdrop"])
        self.assertFalse(out["sheet"]["ancestor"])
        self.assertEqual(out["marbles"], 12)
        self.assertEqual(out["accentAfterBlue"], "#5B7FE6")
        self.assertEqual(out["afterReset"]["theme"], "grafit")
        self.assertEqual(out["afterReset"]["glassColor"], "arbor")
        # anahtar tıklanınca tercih değişir; sıfırlamadan sonra bağlama kopmamış olmalı
        self.assertEqual(out["switchClick"], {"checked": True, "reduceMotion": True})
        self.assertFalse(out["afterReset"]["switchChecked"])


if __name__ == "__main__":
    unittest.main()
