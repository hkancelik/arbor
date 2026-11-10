# Cam Plan 4: Hareketli Nesneler — Kopyalama Kartı, Disk Kapsülü, Hızlı Bakış — Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Kopyalama/taşıma/dönüştürme kartını kâğıtların iki katmanlı cam klasörler arasında uçtuğu ve ilerlemenin camda sıvı olarak dolduğu karta çevirmek; disk doluluğunu kenar çubuğunda yatay, Disk Kullanımı penceresinde dikey (tür katmanlı, dalgalı) cam kapsülle göstermek; Hızlı Bakış'ı arkayı karartıp bulanıklaştıran, gerçek küçük resimli, şeritli ve oklu cam yaprağa geçirmek.

**Architecture:** İş istatistikleri (dosya sayısı, bayt, hız, kalan süre, aktarılan dosyaların türü, kaynak/hedef klasör) arka uçta hesaplanıp `FileOps.jobInfo` / `Converter.jobInfo` haritasıyla verilir; QML yalnız gösterir. Kart klasörleri `image://folderlayer/`'ın `back` (gövde+içerik) ve `front` (bulanık kopya + kapak camı) katmanlarıyla iki görüntü olarak çizer; kâğıtlar z sırasıyla ikisinin arasından geçer. Sıvı tek bileşendir (`LiquidBar`): hem kartın tüpü hem kenar çubuğunun kapsülü. Dikey kapsül ayrı bileşendir (`DiskCapsule`), katmanları arka uçtaki saf bir işlev hesaplar. Karartma + bulanıklık ayrı bir bileşene (`BlurScrim`) konur; Plan 5'in `GlassDialog`'u da onu kullanacak.

**Tech Stack:** Python 3, PySide6 6.12, Qt Quick (QtQuick.Effects MultiEffect, QtQuick.Shapes), unittest + ekransız QML probları.

**Spec:** `/home/hakan/Projeler/arbor/docs/superpowers/specs/2026-11-07-cam-tasarim-dili-design.md` — bölüm 9 (disk kapsülü, kopyalama kartı), 10 (Hızlı Bakış), 12 (kısıtlar). Yol haritası: `docs/superpowers/plans/2026-11-08-cam-yol-haritasi.md` → "Plan 4". `docs/` git'te izlenmez; mutlak yolla okuyun.

**Referans taslaklar** (`/home/hakan/Projeler/arbor/.superpowers/brainstorm/286285-1794039411/content/`):
- `kopyalama-2.html`: Çalışan kart. Değerler buradan alınır: kart 380 px, şerit 126 px, klasör 80 px, kâğıt yolu, 2.7 s, tüp 14 px, sıvı renkleri.
- `sistem.html`: `capsuleH` (12 px) ve `capsuleV` (96×260, yarıçap 48, dalga 36 px / 2.4 s). Bu dosyadaki kopyalama kartının gezen parlaması **reddedildi**, alınmaz.
- `gorunumler-2.html`: `.ql`, `.sheet`, `.strip`, `.nav` kuralları ve `ql` şablonu.

**Başlangıç:** Plan 1–3 `main`'de. Kullanılacak parçalar: `GlassPanel` (`backdrop`), `PButton`, `IconButton`, `FileIcon` (`plain`, `thumbable`, `isDir`), `image://folderlayer/` (`FolderLayerProvider`), `Theme.dur`, `Theme.usageColor`, `Theme.ring`.

## Global Constraints

- Yeni bağımlılık yok. `icons/arbor-*.png` değişmez. Mavi Dolphin rengi yok.
- Bütün süreler `Theme.dur(ms)` üzerinden geçer. Hareketleri azalt açıkken kâğıtlar uçmaz (gizlenir), sıvı anında dolar, dalga durur, Hızlı Bakış açılışı ≤ 120 ms solmadır.
- Sıvıda **sürekli gezen parlama, yanıp sönme ve sıçrama yok** (spec 9). Sonsuz döngülü tek animasyonlar kâğıt uçuşu ve dikey kapsülün dalgasıdır. İlerlemesi bilinmeyen işte de kayan parça kullanılmaz.
- Sıvı geçişi ≈0.9 s: `Easing.BezierSpline`, `bezierCurve: [0.25, 0.8, 0.3, 1, 1, 1]` (taslaktaki `cubic-bezier(.25,.8,.3,1)`).
- Sıvı renkleri yeni Theme belirteçleriyle verilir: `liquidTop` / `liquidBottom`. Grafit `#f4f4f6` / `#a9a9b0`, Süt `#56565c` / `#18181b`, Renkli `Qt.lighter(accent, 1.35)` / `Qt.darker(accent, 1.45)` (Arbor yeşilinde ≈ `#a8e39a` / `#4f9a42`).
- Davranış değişmez: iş kuyruğu, iptal, çakışma sorusu, bildirim/geri alma, kısa işte kartın hiç görünmemesi (400 ms gecikme), halka grafiğin bütün etkileşimleri, Hızlı Bakış kısayolları (Boşluk/Esc, oklar, PgUp/PgDn/Home/End/G, Enter), PDF sayfa gezinme ve video şeridi aynen çalışır.
- Arayüz metni Türkçe: QML'de `qsTr`, Python'da `tr`/`trn`. Yeni metinden sonra `python3 tools/i18n_update.py` çalıştırılır ve `translations/arbor_en.ts`'e İngilizce karşılıklar yazılır (`tests/test_i18n.py` her metnin çevrilmiş olmasını ister).
- `python3 -m unittest discover -s tests` tamamı geçer.

## Review Focus

1. **Kart görünmeden biten ya da iptal edilen iş:** 400 ms'den kısa işte kart hiç görünmez. İptal edilen iş "Tamamlandı" göstermez, kart hemen kapanır. Test: Görev 3, `test_jobcard_cancel_no_done` ve `test_jobcard_short_job_hidden`.
2. **Kaynak/hedef olmayan işler:** Kalıcı silmede hedef klasör yoktur (kâğıtlar yükselip söner). Geri alma (`movepairs`) birden çok kaynak klasörden gelebilir. Kaynak yolu silinmiş ya da erişilemez olabilir. Bunların hiçbirinde QML hatası çıkmaz, boş görüntü kalmaz. Test: Görev 1, `test_jobinfo_delete_has_no_dest` ve `test_jobinfo_missing_source`; Görev 3, `delete` senaryosu.
3. **Toplamı bilinmeyen ya da sıfır bayt:** Boş dosyalar, yalnız klasörler ve aynı diskte taşıma bayt taşımaz. Bu işlerde hız ve kalan süre boş kalır, bölme hatası olmaz, `NaN` görünmez. Test: Görev 1, `test_rate_zero_bytes` ve `test_jobinfo_same_device_move`.
4. **Hızlı Bakış'ta büyük klasör ve kenarlar:** 600 öğeli klasörde şerit yalnızca görünen delegeleri yaratır. İlk öğede sol ok, son öğede sağ ok devre dışıdır. Hızlı Bakış açıkken klasör değişirse ya da öğe silinirse çökmez. Test: Görev 5, `test_quicklook_strip_large` ve `test_quicklook_edges`.
5. **Disk boyutundan büyük tarama:** "Diğer dosya sistemlerine de gir" açıkken taranan boyut diskin kullanılan alanını aşabilir. Katmanlar ölçeklenir, toplam kullanılan oranı geçmez, "Bu klasörün dışında" katmanı negatif olmaz. Test: Görev 4, `test_capsule_layers_scan_exceeds_used`.

---

### Task 1: İş istatistikleri (`jobstats`) ve `jobInfo`

**Files:**
- Create: `backend/jobstats.py`
- Modify: `backend/ops.py` (`_Job`: sayaçlar ve `progress` sinyali; `FileOps`: `jobInfo`)
- Modify: `backend/convertjobs.py` (`Converter.jobInfo`)
- Test: Create `tests/test_jobstats.py`, `tests/test_jobinfo.py`

**Interfaces:**
- Produces (`backend/jobstats.py`):
  - `class Rate`: Hızı üstel ortalamayla (`alpha = 0.3`) hesaplar.
    - `__init__(self)`
    - `update(self, done: float, total: float, t: float) -> None`: `t` monotonik saniyedir. Aynı `t` ya da azalan `done` yok sayılır.
    - `speed: float`: birim/saniye; ilk iki ölçümden önce 0.
    - `eta: float`: saniye; hız 0 ya da `total <= 0` ise −1.
  - `fmt_eta(seconds: float) -> str`: < 0 → `""`; < 60 → `tr("%1 sn kaldı", ceil)`; < 3600 → `tr("%1 dk kaldı", round(s/60) en az 1)`; değilse `tr("%1 sa %2 dk kaldı", saat, dakika)`.
  - `fmt_speed(bps: float) -> str`: ≤ 0 → `""`; değilse `fmt_size(int(bps)) + tr("/sn")`.
- Produces (`_Job`): `progress = Signal(float, str, object)`. Üçüncü değer şu sözlüktür: `{"files": int, "filesDone": int, "bytes": int, "bytesDone": int, "current": str}`. `current`, işlenen dosyanın tam yoludur.
  - `_measure` örnek yöntemine döner. Bayt toplamını döndürür, `self._files_total`'ı (klasör olmayan öğe sayısı) yazar.
  - `self._bytes_done` yalnız gerçekten kopyalanan baytı sayar. Bugünkü `_done`/`_total` (oran) aynen kalır.
- Produces (`FileOps.jobInfo`, `Converter.jobInfo`): `Property("QVariantMap", notify=progressChanged)`. İş yokken `{}`. Anahtarlar:
  - Tür: `kind` (`copy|move|delete|movepairs|compress|extract|duplicate|convert|merge`).
  - Kaynak: `srcDir` (ilk kaynağın klasörü), `srcIcon` (`FileOps.info(srcDir).icon` ile aynı ad).
  - Hedef: `dstDir`, `dstIcon`. `delete`'te ikisi de `""`. `movepairs`'ta hedef ilk çiftin hedef klasörüdür. Dönüştürmede hedef `dest` ya da kaynak klasördür.
  - Sayaçlar: `files`, `filesDone`, `bytes`, `bytesDone`.
  - Metinler: `sizeText` (`"1,2 GB / 4,2 GB"`; `bytes == 0` ise `""`), `speedText`, `etaText`.
  - Simgeler: `icons` (aktarılan dosyaların en son görülen en çok 3 farklı simge adı, en yenisi önde; `model.file_icon` biçiminde, uzantı `QMimeDatabase.MatchExtension` ile), `targetIcon` (yalnız Converter: hedef biçimin simge adı, ör. `x.webp` için).
  - Hız `bytes > 0` ise bayttan, değilse dosya sayısından hesaplanır. Dosya sayısından hesaplanırken `speedText` `""` kalır, `etaText` dolu olabilir.

- [ ] **Step 1: Failing tests** (`tests/test_jobstats.py`):
  - `test_rate_speed`: `update(0, 1000, 0)`, `update(500, 1000, 1)`, `update(1000, 1000, 2)` → `speed` 450–550; `eta == 0` (bitti).
  - `test_rate_zero_bytes`: `update(0, 0, 0)`, `update(0, 0, 1)` → `speed == 0`, `eta == -1`.
  - `test_rate_ignores_same_time`: aynı `t`'de iki çağrı istisna atmaz.
  - `test_fmt_eta`: `45 → "45 sn kaldı"`, `125 → "2 dk kaldı"`, `3720 → "1 sa 2 dk kaldı"`, `-1 → ""`.
  - `test_fmt_speed`: `fmt_speed(48 * 1024 * 1024) == fmt_size(48 * 1024 * 1024) + "/sn"`, `fmt_speed(0) == ""`.
- [ ] **Step 2: Failing tests** (`tests/test_jobinfo.py`). Kurulum: `QGuiApplication` (offscreen). `_Job` örnekleri `job.run()` ile ana iş parçacığında çalıştırılır, `progress` sinyali bir listeye toplanır.
  - `test_copy_stats`: 3 dosyalık (1, 2 ve 3 KB) klasör kopyalanır. Son istatistik `files == 3`, `filesDone == 3`, `bytes == bytesDone == 6144`, `current` boş değil.
  - `test_jobinfo_same_device_move`: aynı diskte taşımada `bytes == 0`, `sizeText == ""`, `speedText == ""`.
  - `test_jobinfo_fields`: `FileOps.copy([a.jpg, b.txt], dest)` sonrası, iş sürerken `jobInfo`'da `kind == "copy"`, `srcDir`/`dstDir` doğru, `srcIcon`/`dstIcon` `"arbor-folder"` ile başlıyor ve `icons` her girdisi `"arbor-file:"` ile başlıyor. Test, `_on_progress`'i sahte istatistikle doğrudan çağırır.
  - `test_jobinfo_delete_has_no_dest`: `kind == "delete"` → `dstDir == ""`, `dstIcon == ""`.
  - `test_jobinfo_missing_source`: kaynak klasör silinmişse `srcIcon` yine bir klasör adıdır, istisna yok.
  - `test_jobinfo_empty_when_idle`: iş yokken `jobInfo == {}`.
  - `test_converter_jobinfo`: `Converter`'a sahte iş verilir. `targetIcon` `"arbor-file:image/webp:WEBP"` ile başlar.
- [ ] **Step 3: Run** `python3 -m unittest tests.test_jobstats tests.test_jobinfo -v` → FAIL.
- [ ] **Step 4: Implement.**
  - Sayaçlar `_copy_file`, `_copy_any`, `_move_one`, `_do_delete`, `_do_compress` ve `_do_extract` içinde artırılır. Sözlük `_tick`'te üretilir.
  - `FileOps._on_progress(frac, label, stats)` bir `Rate` örneğini besler. `icons` listesini, `current` değiştiğinde yalnız bir kez `QMimeDatabase` sorgusuyla günceller. `_next`'te `Rate` sıfırlanır.
  - `Converter._ConvertJob.progress` imzası değişmez. Converter istatistiği kendi tarafında kurar: dosya sayısı `len(paths)`, `filesDone = index`, bayt yok.
- [ ] **Step 5: Run** → PASS. Ardından `python3 tools/i18n_update.py`, `arbor_en.ts` çevirileri ve tüm paket.
- [ ] **Step 6: Commit** `git commit -m "İş istatistikleri: dosya sayısı, boyut, hız, kalan süre, kaynak ve hedef klasör"`

---

### Task 2: `LiquidBar` ve kenar çubuğunda disk kapsülü

**Files:**
- Create: `qml/LiquidBar.qml` (qmldir'e ekleyin)
- Modify: `qml/Theme.qml` (`liquidTop`, `liquidBottom`; üç tema)
- Modify: `qml/Sidebar.qml` (`PlaceRow` içindeki 4 px çubuk)
- Test: `tests/_live_qml_probe.py` (senaryo `liquid`), Create `tests/test_motion.py` (`test_live.run_probe` kullanılır)

**Interfaces:**
- Produces: `LiquidBar { property real value /*0..1*/; property bool glow: false; property bool animated: true; property color topColor: Theme.liquidTop; property color bottomColor: Theme.liquidBottom; objectName iç parçalar: "liquidFill", "liquidGlow" }`.
  - `implicitHeight` 12'dir, yarıçap `height/2`.
  - Zemin: koyu temalarda beyaz %5, Süt'te siyah %5.
  - Kenar çizgisi 1 px: koyu temalarda beyaz %14, Süt'te siyah %10.
  - Kapsülün üstünde sabit ince ışık: `x 3`, `y 1.2`, `h 1.4`; koyu temalarda beyaz %12, Süt'te %80.
  - Sıvı (`liquidFill`): genişliği `value * width`, dikey degrade `topColor → bottomColor`, kapsülün yarıçapıyla kırpılır. Sıvının üstünde 2 px'lik ışık var (beyaz %55, Süt'te %28).
  - `glow` açıkken sıvının sağ ucunda 10 px'lik radyal parıltı (`liquidGlow`) olur: beyaz %55, Süt'te %30.
  - `animated` açıkken genişlik `Behavior`'la `Theme.dur(900)` ve Global Constraints'teki eğriyle değişir. Başka animasyon yok.
- Kenar çubuğu: `LiquidBar { height: 12; value: entry.used; animated: false }`. Bugünkü kural korunur: `used > 0.9` ise `topColor`/`bottomColor` `Theme.danger`'dan türetilir (`Qt.lighter(danger, 1.2)` / `danger`). Satır yüksekliği 46'dan 52'ye çıkabilir; metin ve "boş" yazısı hizalı kalmalı.

- [ ] **Step 1: Failing tests** (`tests/test_motion.py`, senaryo `liquid`):
  - `test_liquid_fill_width`: `width 200`, `value 0.32`, `reduceMotion` açık → `liquidFill.width == 64`.
  - `test_liquid_no_loops`: `LiquidBar`'ın veri ağacında `loops === Animation.Infinite` olan animasyon yok.
  - `test_liquid_theme_colors`: Grafit'te `topColor == "#f4f4f6"`, Süt'te `"#56565c"`.
  - `test_sidebar_capsule`: gerçek pencerede bağlı bir sürücü satırında `LiquidBar` var, eski 4 px'lik `Rectangle` yok, `qmlErrors == []`.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_motion -v` → FAIL.
- [ ] **Step 3: Implement.** Kırpma için iç öğe yuvarlak `Rectangle { clip: true }` yetmez (köşeler kare kalır). Sıvıyı `MultiEffect { maskEnabled: true }` ve yuvarlak maske ile kırpın, ya da sıvıyı kendi yarıçaplı `Rectangle`'ı yapıp `width ≥ height` iken çizin. Hangisinin seçildiği ledger'a yazılır.
- [ ] **Step 4: Run** → PASS; tüm paket. Gerçek oturumda Grafit ve Süt'te kenar çubuğunun ekran görüntüsünü alın.
- [ ] **Step 5: Commit** `git commit -m "Sıvı kapsül: kenar çubuğunda disk doluluğu cam kapsülde"`

---

### Task 3: Kopyalama / taşıma / dönüştürme kartı

**Files:**
- Modify: `qml/JobCard.qml` (baştan yazılır; dış arayüz `source` aynı kalır, `backdrop` eklenir)
- Modify: `qml/Main.qml` (iki `JobCard`'a `backdrop: contentRoot`)
- Modify: `backend/providers.py` (`FolderLayerProvider`: `back` ve `front` katmanları içerikli)
- Test: `tests/test_foldercontent.py` (sağlayıcı), `tests/_live_qml_probe.py` (senaryolar `jobcard`, `jobcard_delete`, `jobcard_convert`), `tests/test_motion.py`

**Interfaces:**
- Consumes:
  - Görev 1: `source.jobInfo` (anahtarlar yukarıda), `source.busy`, `source.progress`, `source.indeterminate` (Converter; FileOps'ta yok → `false`), `source.jobTitle`, `source.cancel()`.
  - Görev 2: `LiquidBar { glow: true; height: 14 }`.
- Sağlayıcı: `image://folderlayer/<yol>?<simge>&back&…` ve `&front&…` artık `foldercontent.pick(yol)` içeriğiyle çizilir. Ayar kapalıysa ya da içerik yoksa içeriksiz `cached_render` kullanılır. `body`, `glass` ve `mask` bugünkü gibi kalır.
- Produces (`JobCard`):
  - **Kart:** `GlassPanel { radius: 18; backdrop }`, genişliği 380, iç boşluğu 16.
  - **Kapat düğmesi:** sağ üstte 24 px yuvarlak `IconButton` (`window-close`, ipucu `qsTr("İptal")`). Basınca `source.cancel()` çağrılır.
  - **Şerit** (`objectName: "jobLane"`, yükseklik 126). Klasörler 80 px, `top 34`. Kaynak `x 10`, hedef `x = lane.width - 90`. Her klasör iki `Image`'dır:
    - `jobSrcBack` / `jobDstBack`: `z 1`, `back` katmanı.
    - `jobSrcFront` / `jobDstFront`: `z 3`, `front` katmanı.
    - Altlarında klasör adları (`FileOps.baseName`) var: 11.5 px, `Theme.dim`, `top 110`, 100 px genişlikte ortalı.
  - **Kâğıtlar:** `Repeater { model: 3 }`, `objectName: "jobPaper<i>"`, `z 2`. Her kâğıt 26 px'lik bir `Image` ile `Theme.icon(icons[i % icons.length] || "arbor-file:text/plain:")` gösterir.
    - Başlangıç `(40, 58)`. Yol yüzdeleri ve dönüşler taslaktan: `0% (0,0,−4°)`, `16% (0,−44,−8°)`, `52% (130,−62,4°)`, `82% (258,−42,10°)`, `100% (258,4,6°)`. Yatay değerler `(lane.width − 90 − 10) / 248` oranıyla ölçeklenir.
    - Süre 2.7 s, gecikmeler 0 / 0.9 / 1.8 s. Her parça `Easing.BezierSpline [0.4, 0, 0.3, 1, 1, 1]`, sonsuz döngü.
    - Kâğıtlar ancak `card.shown && !done && !reduceMotion` iken çalışır ve görünür.
  - **Dönüştürme:** `jobInfo.targetIcon` varsa her kâğıdın üstünde ikinci bir `Image` (`jobPaperTarget<i>`) bulunur. Yolun %40–60 aralığında opaklığı 0'dan 1'e geçer, alttaki kâğıt söner. Kâğıt böylece uçarken hedef biçime dönüşür.
  - **Silme** (`dstDir === ""`): hedef klasör çizilmez. Kâğıtlar `16%` noktasından sonra yükselerek söner (`opacity → 0` %52'de).
  - **Üst bilgi satırı:** solda kalın 12 px, `"%1 · %2 / %3 dosya"` (fiil `jobTitle`'ın `:` öncesi, `filesDone`, `files`). Sağda `etaText`, `Theme.dim`.
  - **Tüp:** `LiquidBar { height: 14; glow: true; value: indeterminate ? 0 : progress }`.
  - **Alt satır:** solda `sizeText`, sağda `speedText`; ikisi de `Theme.dim`. Boşsa satır yer kaplamaz.
  - **Bitiş:** `busy` `true → false` geçişinde kart görünürse ve iptal düğmesine basılmadıysa `done = true` olur.
    - Başlık `qsTr("Tamamlandı · %n dosya", "", lastFiles)`, sıvı 1.0, kâğıtlar durur ve gizlenir.
    - 1600 ms sonra kart Theme.dur(180) ile söner, `shown = false` olur.
    - İptalde `done` olmaz, kart hemen kapanır.
  - `lastFiles`, iş sürerken `jobInfo.files`'tan güncellenir.
  - Kısa iş kuralı (`Timer 400`) aynen kalır.

- [ ] **Step 1: Failing tests.**
  - `tests/test_foldercontent.py → test_folderlayer_back_front_have_content`: fotoğraflı klasörde `back` katmanı, aynı klasörün içeriksiz `cached_render(..., layer="back")` görüntüsünden farklıdır (ortalama fark > 3). Ayar kapalıyken iki görüntü aynıdır.
  - `tests/test_motion.py` (senaryo `jobcard`). Sahte kaynak `Qt.createQmlObject` ile bir `QtObject` olarak kurulur: `busy`, `progress`, `jobTitle`, `jobInfo` ve sayaçlı `cancel()`.
    - `test_jobcard_layers_order`: `jobSrcBack.z < jobPaper0.z < jobSrcFront.z`, `jobDstBack.z < jobPaper0.z < jobDstFront.z`; tüm `Image`'lar `Ready`.
    - `test_jobcard_liquid_follows_progress`: `reduceMotion` açık, `progress 0.4` → tüpün `liquidFill.width == round(0.4 * tube.width)`.
    - `test_jobcard_texts`: başlıkta `"3 / 10 dosya"`, sağda `etaText`, altta `sizeText` ve `speedText` var.
    - `test_jobcard_done`: `busy = false` → başlık `"Tamamlandı · 10 dosya"`, `jobPaper0.visible == false`; 1900 ms sonra `card.visible == false`.
    - `test_jobcard_cancel_no_done`: kapat düğmesine basılınca sahte `cancel` sayacı 1 olur. Ardından `busy = false` → başlıkta "Tamamlandı" yok, kart kapalı.
    - `test_jobcard_short_job_hidden`: `busy` 200 ms `true` kalıp `false` olur → kart hiç görünmez, "Tamamlandı" yok.
    - `test_jobcard_indeterminate_static`: `indeterminate = true` → `liquidFill.width == 0`, veri ağacında kâğıt uçuşu dışında `Animation.Infinite` yok.
    - `test_jobcard_reduce_motion`: `reduceMotion` açık → kâğıtlar görünmez.
  - Senaryo `jobcard_delete`: `dstDir: ""` → `jobDstBack`/`jobDstFront` görünmez, `qmlErrors == []`.
  - Senaryo `jobcard_convert`: `targetIcon` verilince `jobPaperTarget0` var.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_foldercontent tests.test_motion -v` → FAIL.
- [ ] **Step 3: Implement.** Kâğıt yolu ölçeklenmiş tek bir `SequentialAnimation`'dır: dört `ParallelAnimation` (x, y, rotation) ve başta `PauseAnimation { duration: gecikme }`. Döngüde gecikme yalnız ilk turda olmalı; bunun için ilk tur ayrı başlatılır. `Main.qml`'deki konumlar ve iki kartın üst üste dizilişi aynen kalır.
- [ ] **Step 4: Run** → PASS; tüm paket. Gerçek oturumda (`python3 main.py`) büyük bir klasörü başka diske kopyalayın, üç temada kartın ekran görüntüsünü alın. Kâğıtların klasörlerin önünden ya da altından geçmediğini gözle doğrulayın. Bir dönüştürme işinin görüntüsünü de alın.
- [ ] **Step 5: Commit** `git commit -m "Kopyalama kartı: cam klasörler arasında uçan kâğıtlar, camda dolan sıvı, tamamlandı durumu"`

---

### Task 4: Disk Kullanımı'nda dikey kapsül

**Files:**
- Modify: `backend/diskusage.py` (saf `capsule_layers`, `DiskUsage.space` yuvası)
- Create: `qml/DiskCapsule.qml` (qmldir'e ekleyin)
- Modify: `qml/DiskUsageDialog.qml` (sol sütun: kapsül + halka grafik yan yana; açıklamaya "Bu klasörün dışında")
- Modify: `qml/Theme.qml` (`usageLabel("outside")`, `usageColor("outside")` = `Theme.tint(Theme.text, 0.16)`)
- Test: `tests/test_diskusage.py`, `tests/_usage_qml_probe.py` (anlık görüntüye kapsül alanları)

**Interfaces:**
- Produces:
  - `capsule_layers(cats: dict, view_size: float, total: float, used: float) -> list[dict]`:
    - Alttan üste `[{"cat": str, "frac": float}]` döndürür. Sıra `image, video, audio, doc, archive, other`, ardından `outside`; `frac == 0` olanlar atlanır.
    - `frac`, diskin toplamına oranıdır.
    - `view_size <= used` ise tür katmanları `cats[c] / total`, `outside = (used − view_size) / total`.
    - `view_size > used` ise tür katmanları `used / view_size` ile ölçeklenir, `outside` yoktur.
    - Toplam her durumda `used / total`'dır (1e-9 içinde). `total <= 0` → `[]`.
  - `DiskUsage.space(path: str) -> QVariantMap`: `{"ok": bool, "total": float, "used": float}` (`shutil.disk_usage`). Hata olursa `ok: false`.
  - `DiskCapsule { property var layers; property string caption; objectName: "diskCapsule" }`. Doğal boyutu 136×290, kapsül 96×260, yarıçapı 48.
    - Zemin: koyu temalarda beyaz %4, Süt'te siyah %4.
    - Katmanlar (`objectName: "capsuleLayer"`): `Theme.usageColor(cat)` renginde dikdörtgenlerdir.
    - En üst katmanın üstünde aynı renkte dalga (`objectName: "capsuleWave"`) var: `QtQuick.Shapes`, 36 px dalga boyu ve 7 px genlikli `PathQuad` dizisi. Dalga 2.4 s'de 36 px kayar, sonsuz döngü; `Theme.dur(2400) === 0` iken durur.
    - Kapsülün üstünde kenarlarda koyulaşan, solda parlayan yatay degrade var (taslaktaki `sh`).
    - Kenar 1 px: beyaz %18, Süt'te siyah %12.
    - Sol üstte dikey ışık şeridi: 10 px genişlik, `x+22`, `y+14`, yükseklik `H−60`; beyaz %10, Süt'te %45.
    - Hepsi kapsül şekliyle maskelenir (`MultiEffect` maske).
    - Altta `caption` yazar, 12 px.
  - Pencerede `caption = qsTr("%1 · %2 dolu").arg(FileOps.formatSize(total)).arg("%" + Math.round(used / total * 100))`, `layers = DiskUsage.capsuleLayers(...)`. QML'den çağrılabilmesi için `@Slot("QVariantMap", float, float, float, result="QVariantList") capsuleLayers` sarmalayıcısı eklenir. `space` pencere açılınca ve `rootPath` değişince bir kez okunur. Katmanlar `v` her güncellendiğinde yeniden hesaplanır.
  - Halka grafik, açıklama satırı ve sağdaki liste bütün davranışlarıyla kalır.

- [ ] **Step 1: Failing tests** (`tests/test_diskusage.py`):
  - `test_capsule_layers_basic`: `cats {image: 10, video: 20, other: 0…}`, `view 30`, `total 100`, `used 60` → `[{image .1}, {video .2}, {outside .3}]`.
  - `test_capsule_layers_scan_exceeds_used`: `view 120`, `used 60`, `total 100` → toplam 0.6, `outside` yok, oranlar korunur.
  - `test_capsule_layers_zero_total`: `[]`.
  - `test_space_slot`: geçici dizinde `ok` true, `0 < used <= total`.
  - Prob (`_usage_qml_probe.py`), `snap` içine `capsule: {layers: sayı, caption}` ekler. `tests/test_diskusage.py`'deki prob testi tarandıktan sonra `layers ≥ 1` ve `caption` içinde `"dolu"` geçtiğini, `arcs > 0` olduğunu (halka grafik duruyor) ve hata olmadığını sınar.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_diskusage -v` → FAIL.
- [ ] **Step 3: Implement.** Sol sütunda `RowLayout { DiskCapsule; UsageChart }` kullanılır. Pencere dar olduğunda (sol sütun < 460) kapsül 0.75 ölçeğe iner. Açıklama satırına `outside` girdisi eklenir (`v.cats`'te yok; boyutu `space.used − v.size`, negatifse gizli).
- [ ] **Step 4: Run** → PASS; tüm paket; `python3 tools/i18n_update.py`. Gerçek oturumda Grafit ve Süt'te pencerenin ekran görüntüsünü alın, dalganın yavaş ve kesintisiz kaydığını gözle doğrulayın.
- [ ] **Step 5: Commit** `git commit -m "Disk Kullanımı: tür katmanlı, dalgalı dikey cam kapsül halka grafiğin yanında"`

---

### Task 5: `BlurScrim` ve Hızlı Bakış cam yaprağı

**Files:**
- Create: `qml/BlurScrim.qml` (qmldir'e ekleyin)
- Modify: `qml/QuickLook.qml`
- Modify: `qml/Main.qml` (`QuickLook { backdrop: contentRoot; onOpenWith: … }`, aynı `openWithMenu`)
- Test: `tests/_live_qml_probe.py` (senaryolar `quicklook`, `quicklook_large`), `tests/test_motion.py`

**Interfaces:**
- Produces: `BlurScrim { property Item backdrop; property real dim: 0.55; objectName: "blurScrim" }`.
  - Pencereyi doldurur. `ShaderEffectSource { sourceItem: backdrop; live: true }` üzerine `MultiEffect { blurEnabled: true; blurMax: 64; blur: Theme.blur > 0 ? 1 : 0; brightness: -0.25 }` uygulanır (taslak `blur(18px) brightness(.55)`).
  - Üstünde `Theme.canvas` renginde, `dim` opaklığında `Rectangle` var.
  - `backdrop === null` ise yalnız karartma çizilir. `backdrop`, `BlurScrim`'in atası olmamalı (GlassPanel kuralı).
  - Plan 5'in `GlassDialog`'u bunu kullanacak.
- Produces (`QuickLook`): `property Item backdrop`, `signal openWith(var paths, Item anchor)`.
  - Popup bütün katmanı kaplar (`width/height: parent`), `background: null`, `Overlay.modal: Item {}`.
  - İçerik sırası: `BlurScrim` (boş yere tıklanınca kapanır) → yaprak → oklar.
  - **Yaprak** (`objectName: "qlSheet"`): `GlassPanel { radius: 24; fill: Theme.menuFill; backdrop: ql.backdrop }`. Boyutu pencerenin %78 × %86'sı, ortalı. Açılış: yaprakta opaklık + 0.96→1 ölçek, bugünkü süreler.
  - **Üst satır** (12/14 boşluk):
    - Simge: `FileIcon { objectName: "qlIcon"; size: 30; iconName/path/isDir/thumbable/mtime: entry }`.
    - Ad ve bilgi: ad 14 px kalın, bilgi 11.5 px `Theme.dim` (bugünkü birleştirme).
    - Sayaç `"N / M"` `Theme.faint`.
    - Düğmeler: `PButton "Birlikte aç"` (`objectName: "qlOpenWith"`, `ql.openWith([entry.path], this)`), `PButton "Aç" primary`, `IconButton window-close`.
    - Ayırıcı çizgiler kalkar.
  - **Önizleme alanı:** yanlarda 14 px boşluk.
    - Resim/PDF/küçük resim: boyutu `paintedWidth × paintedHeight` olan ortalı bir kaba konur. Kap 16 px yuvarlak köşelidir (`MultiEffect` maskesi) ve yumuşak gölgelidir (`shadowEnabled`, `shadowVerticalOffset: 10`, `shadowBlur: 0.6`, `shadowColor: Theme.glassDrop`).
    - Metin, arşiv, video karesi, PDF göstergesi ve tekerlek davranışı aynen kalır.
    - Önizleme yoksa ortadaki 160 px'lik `Image` yerine `FileIcon { size: 160 }` gelir. Böylece klasörde camın arkasındaki içerik, dosyada gerçek küçük resimli nesne görünür; Plan 2'nin eksiği kapanır.
  - **Şerit** (`objectName: "qlStrip"`): yatay `ListView { model: ql.fm; currentIndex: ql.row }`. Delege 46×34, 8 px yuvarlak.
    - İçerik: `thumbable` ise `FileIcon { plain: true }` küçük resmi, değilse 30 px nesne.
    - Seçili olmayan opaklığı 0.6. Seçili olan: opaklık 1, 2 px `Theme.ring` halkası, `y −2`.
    - Tıklayınca `showRow(index)` çağrılır. `highlightRangeMode: ListView.ApplyRange`, seçili ortaya gelir. Video şeridi görünürken bu şerit onun altında kalır.
  - **Oklar** (`qlPrev`, `qlNext`): 36 px yuvarlak cam düğmelerdir (`GlassPanel` + simge; `go-previous` / `go-next`). Pencerenin %4 içinde, dikeyde ortalıdır. İlk/son öğede `enabled: false`, opaklık 0.35.
  - `fm` değişirse ya da `row >= fm.count` olursa Hızlı Bakış kapanır.

- [ ] **Step 1: Failing tests** (`tests/test_motion.py`; senaryo `quicklook`, `photo_dir` üç fotoğraflı klasör, ilk fotoğraf seçili, `quick.toggle()`):
  - `test_quicklook_scrim_blur`: `blurScrim` var, `backdrop` dolu, içindeki `MultiEffect.blurEnabled == true`.
  - `test_quicklook_real_thumb`: 1500 ms sonra `qlIcon.hasThumb == true`. Ortadaki yedek alan görünmüyor (resim önizlemesi var).
  - `test_quicklook_strip`: `qlStrip.count == 3`, `currentIndex == 0`. Seçili delegenin halkası görünür, `y` değeri diğerinden 2 küçük.
  - `test_quicklook_nav`: `qlNext` tıklanınca `quick.row == 1`. İlk öğede `qlPrev.enabled == false`.
  - `test_quicklook_edges`: son öğede `qlNext.enabled == false`. `showRow(99)` etkisizdir.
  - `test_quicklook_open_with`: `qlOpenWith` tıklanınca `openWith` sinyali `[photo_dir + "/p0.png"]` ile bir kez gelir (probta `Connections` ile yakalanır).
  - `test_quicklook_keys_unchanged`: Sağ ok → `row 1`; Esc → kapalı; açıkken Boşluk → kapalı.
  - `test_quicklook_reduce_motion`: açılış geçişinin süresi ≤ 120.
  - Senaryo `quicklook_large`, `test_quicklook_strip_large`: 600 dosyalı klasörde (`livecount` kurulumuna benzer, `.txt`) şerit delege sayısı < 60, `qmlErrors == []`.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_motion -v` → FAIL.
- [ ] **Step 3: Implement.** Bugünkü `Keys.onPressed` ve PDF/video parçaları taşınır, yeniden yazılmaz. `openWithMenu`, Hızlı Bakış açıkken onun üstünde açılmalıdır. Açılmazsa `openWithMenu.parent = Overlay.overlay` ve `z` ayarlanır; kararı ledger'a yazın.
- [ ] **Step 4: Run** → PASS; tüm paket. Gerçek oturumda üç temada bir fotoğraf, bir PDF (sayfa gezinme), bir video (şerit) ve bir klasör için Hızlı Bakış ekran görüntüsü alın. "Birlikte aç" menüsünün yaprağın üstünde açıldığını doğrulayın.
- [ ] **Step 5: Commit** `git commit -m "Hızlı Bakış: bulanık arka plan, cam yaprak, gerçek küçük resim, şerit ve cam oklar"`

---

## Elle sınama (rapora yazılacak)

Ajan yapabildiklerini yapar. Yapamadığı maddeyi "kullanıcı sınayacak" diye işaretler:

1. Başka diske büyük kopyalama: Kâğıtlar kapakların arkasından çıkıp kayboluyor mu? Sıvı yumuşak ve sıçramadan doluyor mu? Hız ve kalan süre makul mü? İptal sonrası "Tamamlandı" çıkmıyor mu?
2. Aynı diskte taşıma, kalıcı silme ve sıkıştırma kartları.
3. Dönüştürme kartında kâğıdın biçim değiştirmesi.
4. Kenar çubuğunda kapsüller, %90 üstünde uyarı rengi.
5. Disk Kullanımı: kapsül, halka grafikle birlikte; alt klasöre inince katmanlar güncelleniyor.
6. Hızlı Bakış: üç temada; büyük klasörde şerit kaydırma akıcı.
