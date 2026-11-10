# Cam Plan 3: Seçim, Canlı Davranışlar ve Hibrit Sürükle-Bırak — Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Seçimi karesiz cam diline geçirmek (kalkma, ışık havuzu, ad hapı), klasörlere canlı davranış vermek (üzerine gelme, bırakma hedefi, yutkunma, klasöre girme/çıkma) ve pencere içinde Arbor'un kendi animasyonlu sürüklemesini, pencere dışına çıkınca sistem sürüklemesine devrederek kurmak.

**Architecture:** Durağan klasörler Plan 2'deki gibi tek görüntü kalır. Yalnızca "canlı" öğe (üzerine gelinen, seçili, bırakma hedefi, girilen) katmanlı `LiveFolder` ile çizilir: gövde ve içerik görüntüleri, içeriğin Plan 1'deki `GlassPanel` tekniğiyle (ShaderEffectSource + MultiEffect) kapak maskesiyle sınırlı canlı bulanıklığı ve kapak cam görüntüsü. Bu sayede içerik kalkarken alt kısmı camın arkasında bulanık kalır. Sürükleme pencere düzeyinde bir deste katmanıyla (`DragDeck`) yapılır, pencere dışına çıkınca `Drag.startDrag()` ile sisteme devredilir.

**Tech Stack:** Python 3, PySide6 6.12, Qt Quick (QtQuick.Effects MultiEffect, Rotation/perspektif), unittest + ekransız QML probları.

**Spec:** `/home/hakan/Projeler/arbor/docs/superpowers/specs/2026-11-07-cam-tasarim-dili-design.md` — bölüm 7 (seçim), 8 (canlı davranışlar ve sürükleme altyapısı), 12 (performans, hareketleri azalt). `docs/` git'te izlenmez; bu mutlak yolla okuyun.

**Referans taslaklar:** `/home/hakan/Projeler/arbor/.superpowers/brainstorm/286285-1794039411/content/davranis-3.html` (çalışan davranışlar, süreler, eğriler, doğru bulanıklık sınırı) ve `pencere-6.html` (karesiz seçim, ışık havuzu, ad hapı; üç tema).

**Başlangıç:** Plan 2 (`backend/glassfolder.py`, `backend/foldercontent.py`, `backend/fileicons.py`, yeni `FileIcon.qml`) üzerine kurulur; Plan 2 `main`'de olmalı.

## Global Constraints

- Yeni bağımlılık yok; yalnızca Qt'nin kendi modülleri. `icons/arbor-*.png` değişmez.
- Bütün süreler `Theme.dur(ms)` üzerinden geçer (`Config.reduceMotion` → 0). Hareketleri azalt açıkken kalkma, kapak, yutkunma ve büyüme ya kapalıdır ya da ≤ 120 ms'lik bir solmaya döner.
- Hiçbir temada seçim için köşeli kare, bant ya da Dolphin mavisi yok. Renkler Plan 1 belirteçlerinden (`Theme.selGlow`/`Theme.pillBg` vb. — `qml/Theme.qml`'deki gerçek adları kullanın); yeni belirteç gerekirse Theme.qml'e üç tema için eklenir (spec 3 tablosu: seçim hapı ve seçim ışığı satırları).
- Değerler (spec 7–8): seçimde 4 px kalkma, %7 büyüme, ışık havuzu ≈150×50 radyal; üzerine gelmede içerik 13 birim (200'lük çerçevede) kalkar, klasör 3 px yükselir, yaylı eğri ≈380 ms; bırakma hedefinde kapak alt kenarından ≈−40° perspektifle eğilir; yutkunma 500 ms; klasöre girmede kapak ≈−82°, eski görünüm %112'ye büyüyüp söner, yeni içerik klasörün yerinden %22 boydan büyür (≈480 ms); deste en çok 3 kart, ±11°, sayı rozeti; kaynak öğeler %35 soluk.
- Davranış değişmez: taşıma/kopyalama/bağ, Ctrl/Shift anlamları, geri alma, bildirimler, kement seçimi, klavye gezinmesi aynen çalışır.
- Performans: aynı anda en çok birkaç `LiveFolder` olur; yüzlerce öğeli klasörde kaydırma akıcı kalır.
- Arayüz metni Türkçe, `qsTr`; yeni metin varsa `translations/` güncellenir.
- `python3 -m unittest discover -s tests` tamamı geçer.

## Review Focus

1. **Sürükleme iptali (Esc ya da pencere dışında bırakmadan dönme):** kaynak öğeler eski opaklığına döner, deste kaybolur, hiçbir işlem yapılmaz. Test: Görev 5 probu.
2. **Seçili/kendi üstüne bırakma:** sürüklenen klasör kendi üstüne ya da seçimin içindeki bir klasöre bırakılamaz; kapak açılmaz. Test: Görev 5.
3. **Dışarıdan gelen bırakma** (tarayıcıdan, masaüstünden): hedef klasörün kapağı açılır, deste yoktur, bırakma bugünkü gibi `FileOps.drop` ile çalışır. Test: Görev 5'te sahte `text/uri-list` bırakması.
4. **Hareketleri azalt:** her animasyonun süresi 0 ya da kısa solma; görünüm takılmaz. Test: Görev 2, 4.
5. **Büyük klasör:** 600 öğeli dizinde `LiveFolder` örneği sayısı ≤ 3 kalır (üzerine gelme + seçim + hedef). Test: Görev 3.

---

### Task 1: Klasör katmanları ve katman sağlayıcısı

**Files:**
- Modify: `backend/glassfolder.py` (`render(..., layer=...)` yeni katmanlar)
- Modify: `backend/providers.py` (yeni `FolderLayerProvider`), `main.py` (kayıt `"folderlayer"`)
- Test: `tests/test_glassfolder.py`, `tests/test_foldercontent.py`

**Interfaces:**
- Produces: `render(size, theme, glyph="", color="", content=EMPTY, layer)` için yeni `layer` değerleri:
  - `"body"` — gölge + gövde + cep karanlığı (içerik yok).
  - `"content"` — yalnızca içerik (kâğıtlar/fotoğraflar/albümler, kendi gölgeleriyle), saydam zemin.
  - `"glass"` — kapağın cam katmanları (degrade, kenar kırılması, parıltı, üst ışık) ve işaret; **bulanık kopya yok**.
  - `"mask"` — kapak şekli opak beyaz, gerisi saydam.
  - Mevcut `"all"`, `"back"`, `"front"` aynen kalır.
- `image://folderlayer/<yol>?<simge adı>&<katman>&<mtime>@<rev>` → ilgili katman; `content` katmanı `foldercontent.pick` ile (ayar kapalıysa boş). Diğer katmanlar içeriksiz ve önbellekli (`cached_render`).

- [ ] **Step 1: Failing tests** — `test_layers_compose_to_all`: `body` + `content` + (bulanık `content`'in `mask` ile kırpılmışı) + `glass` üst üste çizildiğinde `render(layer="all")` ile ortalama piksel farkı < 6 (0–255). `test_mask_layer`: (100, 30+8) saydam, (100, 140+8) opak. `test_glass_has_no_blurred_copy`: belge içerikli `glass` katmanı, içeriksiz `glass` katmanıyla aynı. Sağlayıcı: `test_folderlayer_provider_content`: fotoğraflı klasörde `content` katmanı 1×1 değil; ayar kapalıyken 1×1.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_glassfolder tests.test_foldercontent -v` → FAIL.
- [ ] **Step 3: Implement** — `render`'ın katman dallarını mevcut yardımcılardan (`_body`, `_pocket`, `_ground_shadow`, `_content`, `_glass`, `_etch`/`_bold_mark`, `_mask`) kurun; yeni çizim yok.
- [ ] **Step 4: Run** → PASS; tüm paket.
- [ ] **Step 5: Commit** `git commit -m "Cam klasör katmanları: gövde, içerik, cam, maske ve katman sağlayıcısı"`

---

### Task 2: `LiveFolder.qml` — katmanlı canlı klasör

**Files:**
- Create: `qml/LiveFolder.qml` (qmldir'e ekleyin)
- Modify: `qml/FileIcon.qml` (`live` özelliği)
- Create: `tests/_live_qml_probe.py`; Create: `tests/test_live.py` (`test_theme.run_probe` kalıbı)

**Interfaces:**
- Consumes: Görev 1'in `image://folderlayer/` katmanları; `Theme.dur`, `Theme.rev`.
- Produces: `LiveFolder { size; path; iconName; mtime; property real lift /*0..1, içerik 13 birim kalkar*/; property real coverAngle /*derece, 0 = kapalı; negatif = kapak alt kenarından izleyiciye eğilir*/; function gulp() }`.
  - Katman sırası: gövde → içerik (`y: -lift * 13 * size/200`) → kapak öğesi. Kapak öğesi = içerik+gövdenin canlı bulanık kopyası (`ShaderEffectSource` + `MultiEffect { blurEnabled; maskEnabled; maskSource: mask görüntüsü }`) + `glass` görüntüsü; `transform: Rotation { origin: kapağın alt kenarı (y = 164/200·size, kaydırmayla); axis { x: 1 }; angle: coverAngle }` ve perspektif hissi için `Scale`/ölçekli y (Qt Quick'te gerçek perspektif yoksa: `Matrix4x4` ile perspektif projeksiyonu; taslaktaki görünüme yakın olan seçilir — karar ledger'a).
  - `gulp()`: içerik 500 ms'de aşağı inip geri çıkar (`Theme.dur`).
  - `FileIcon { property bool live: false }`: `live && isDir && size > 32` iken durağan görüntü yerine `Loader` ile `LiveFolder`; geçişte titreme olmasın (iki katman aynı karede değişir).
- [ ] **Step 1: Failing tests** (`tests/test_live.py`): `test_live_folder_layers_ready` — probta bir `LiveFolder` (fotoğraflı klasör) oluşturulur; tüm `Image` alt öğeleri `Ready`, `qmlErrors == []`. `test_lift_moves_content` — `lift = 1` iken içerik öğesinin `y` değeri `-13*size/200`. `test_cover_rotation` — `coverAngle = -40` iken kapak `Rotation.angle == -40`. `test_reduce_motion_gulp_instant` — `prefs/reduceMotion=true` ile `gulp()` animasyonunun `duration` değeri 0. `test_file_icon_live_switch` — `FileIcon.live = true` iken `LiveFolder` örneği var, `false` iken yok.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_live -v` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS; tüm paket. Gerçek oturumda (`python3 main.py ~/Resimler`) bir klasörde `lift`'i elle 1 yapan geçici bir kısayolla kâğıtların alt kısmının camın arkasında bulanık kaldığını ve kapağın dışında buğu olmadığını gözle doğrulayın; ekran görüntüsünü raporda verin, geçici kısayolu commit etmeyin.
- [ ] **Step 5: Commit** `git commit -m "Canlı cam klasör: kalkan içerik, eğilen kapak, kapakla sınırlı canlı bulanıklık"`

---

### Task 3: Karesiz seçim ve üzerine gelme

**Files:**
- Modify: `qml/FolderView.qml` (ızgara `card` dikdörtgeni, liste satırı), `qml/ColumnsView.qml`, `qml/MediaView.qml`
- Modify: `qml/Theme.qml` (gerekirse seçim ışığı/hap belirteçleri)
- Test: `tests/_live_qml_probe.py` (yeni senaryo `selection`), `tests/test_live.py`

**Interfaces:**
- Consumes: Görev 2'nin `FileIcon.live`, `LiveFolder.lift`.
- Produces (davranış): 
  - **Izgara:** `card` dikdörtgeninin dolgusu ve kenarı kalkar. Seçili: simge 4 px kalkar ve 1.07 ölçeklenir (yaylı, `Theme.dur(380)`), altında ≈150×50 radyal ışık havuzu (Grafit beyaz, Süt koyu gölge, Renkli vurgu), ad tema renginde hapta. Üzerine gelme: klasörde `live = true`, `lift` 0→1 ve 3 px yükselme; dosyada yalnız 3 px yükselme. Klavye odağı (`isCurrent`): hapın çevresinde odak halkası belirteci (spec 3, "odak halkası"), kare değil.
  - **Liste:** seçili satır yuvarlak, kabarık cam hap (üst kenar ışığı + hafif gölge); üzerine gelinen satır çok hafif aydınlanır.
  - **Sütun:** gidilen yol soluk hap, seçili öğe kabarık hap.
  - **Medya:** seçili küçük resim kalkar, çevresinde tema renginde 2.5 px halka, köşede onay işareti.
  - `live` yalnızca üzerine gelinen öğe, seçim içindeki **en son seçilen** öğe ve bırakma hedefi için `true` (çoklu seçimde her öğe kalkar ama yalnızca biri canlıdır).
- [ ] **Step 1: Failing tests** (`selection` senaryosu, ızgara kipi, 3 klasör + 2 dosyalı dizin): seçili hücrenin `card.border.width == 0` ve `card.color.a == 0`; seçili simgenin `y` değeri seçili olmayandan 4 küçük ve `scale` 1.07 (animasyon `reduceMotion` ile anında); ad hapı görünür; liste kipinde seçili satır öğesinin `radius >= height/2 - 1`. `test_live_count_large_dir` — 600 alt klasörlü dizinde bir öğe seçilip bir başkasının üzerine gelinince `LiveFolder` sayısı ≤ 2.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** Değerler ve eğriler taslak `pencere-6.html` / `davranis-3.html`'den.
- [ ] **Step 4: Run** → PASS; tüm paket. Gerçek oturumda üç temada ızgara, liste, sütun, medya seçimlerinin ekran görüntülerini alın.
- [ ] **Step 5: Commit** `git commit -m "Karesiz seçim: kalkma, ışık havuzu, ad hapı; üzerine gelince içerik kalkar"`

---

### Task 4: Klasöre girme ve geri dönme geçişleri

**Files:**
- Modify: `qml/FolderView.qml` (`enterAnim` yerine yeni geçiş; `activate`, `go`, `back`, `up`)
- Test: `tests/_live_qml_probe.py` (senaryo `enter`), `tests/test_live.py`

**Interfaces:**
- Consumes: Görev 2'nin `LiveFolder.coverAngle`.
- Produces: `FolderView` içinde `property rect enterFrom` (girilen klasörün `viewport` koordinatlarındaki dikdörtgeni). Girme: tıklanan klasörün `LiveFolder`'ında kapak 0 → −82° (≈180 ms); ardından eski görünümün `grabToImage` anlık görüntüsü 1.0 → 1.12 büyüyüp söner, yeni içerik `enterFrom` merkezinden 0.22 ölçekten 1.0'a büyür (≈480 ms, `Easing.OutCubic`). Geri/yukarı: yeni görünümde önceki klasörün delegesi varsa ters geçiş (içerik o klasörün yerine küçülür, kapak −82°'den 0'a kalkar); yoksa bugünkü sade kayma (`navDir`). Sekme değişimi, adres çubuğu, yer imi ile gitme: sade geçiş.
- [ ] **Step 1: Failing tests** (`enter` senaryosu): bir klasöre `activate` ile girildiğinde geçiş nesnesi (`objectName: "folderZoomAnim"`) çalışmış olur ve bitince `viewport.scale == 1`, `opacity == 1`; `back()` sonrası ters geçiş çalışır; `reduceMotion` açıkken iki geçişin süresi ≤ 120; gezinme sonuçları (`fm.path`) bugünkü gibi.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** Eski görünümün anlık görüntüsü `viewport`'un kardeşi bir `Image` katmanına konur (görünümün kendisi yeni yolu hemen yükler; kaydırma konumları bugünkü gibi korunur).
- [ ] **Step 4: Run** → PASS; tüm paket; gerçek oturumda girme/çıkma kaydı (ekran görüntüleri ya da `wf-recorder` varsa kısa video).
- [ ] **Step 5: Commit** `git commit -m "Klasöre girme ve çıkma: kapak iner, içerik klasörün yerinden büyür"`

---

### Task 5: Hibrit sürükle-bırak (en riskli adım)

**Files:**
- Create: `qml/DragDeck.qml` (pencere düzeyi deste katmanı; `Main.qml`'de `contentRoot`'un üstünde tek örnek)
- Modify: `qml/FolderView.qml` (ızgara `ghost`/`hit`, liste `rowGhost`/`rowHit`, `lc` kartı, hücre `DropArea`'ları), `qml/ColumnsView.qml`, `qml/MediaView.qml`, `qml/Sidebar.qml` (bırakma alanları), `qml/Main.qml`
- Test: `tests/_live_qml_probe.py` (senaryo `drag`), `tests/test_live.py`

**Interfaces:**
- Produces: `DragDeck { function begin(paths, sourceView, x, y); function move(x, y); function end(dropped: bool, target: Item | null); property var paths; property int count; readonly property bool active }`. Deste: en çok 3 kâğıt (`FileIcon` küçük nesneleri), ±11° yelpaze, `count > 1` ise köşede sayı rozeti. Kaynak öğeler `opacity: 0.35`.
- Pencere içi: deste imleci izler; hedef `DropArea` yerine hücreler pencere koordinatlarıyla `childAt`/`contains` sınanır (ya da `Drag.dragType: Drag.Internal` ile mevcut `DropArea`'lar kullanılır — hangisinin seçildiği ledger'a). Hedef klasörde `live = true`, `coverAngle = -40`, `lift` hafif, klasör 1.05. Bırakınca deste hedefin ağzına küçülerek kayar (≈380 ms), kapak kapanır, `gulp()`; taşımada kaynak öğeler küçülerek kaybolur; işlem `FileOps.drop(urls, hedef, eylem)` ile (Ctrl = kopya, Shift = taşı, Ctrl+Shift = bağ — bugünkü kural nerede tanımlıysa o).
- Pencere dışına çıkış: imleç pencere sınırını geçince deste gizlenir ve sürükleme `Drag.dragType: Drag.None` + `ghost.Drag.startDrag(Qt.CopyAction | Qt.MoveAction | Qt.LinkAction)` ile bugünkü mime verisiyle (`text/uri-list`) sisteme devredilir; sürükleme görüntüsü destenin `grabToImage` kopyası.
- Dışarıdan gelen bırakma: mevcut `DropArea`'lar kalır; hedef klasörde kapak açılır, deste yok.

- [ ] **Step 1: Spike (commit edilmez)** — gerçek Plasma Wayland oturumunda, basılı tut-sürükle sırasında `Drag.startDrag()` çağrısının sistem sürüklemesini başlatıp başlatmadığını küçük bir QML dosyasıyla deneyin (Arbor'dan Dolphin'e/masaüstüne bırakma). Sonucu ledger'a yazın.
  - **Çalışıyorsa:** yukarıdaki tasarım.
  - **Çalışmıyorsa (karar önceden verildi):** sürükleme baştan sistem sürüklemesidir (`Drag.Automatic`); sürükleme görüntüsü olarak deste (`grabToImage`) kullanılır; hedef kapağı açılması, ağza kayma ve yutkunma `DropArea` olaylarıyla aynen yapılır (ağza kayma bırakma noktasından başlar). Kullanıcıya rapor ederken bunu açıkça yazın: "pencere içindeki canlı deste yerine sistemin sürükleme görüntüsü".
- [ ] **Step 2: Failing tests** (`drag` senaryosu; probta fare olayları `QTest`/`QQuickWindow` olay gönderimiyle): iki dosya seçip bir klasör hücresine sürüklemede `DragDeck.count == 2`, kaynak öğelerin opaklığı 0.35, hedefin `coverAngle == -40`; bırakınca `FileOps.drop` (probta sahte nesneyle yakalanan) hedef yol ve `MoveAction` ile bir kez çağrılır; Esc ile iptalde çağrı yok ve opaklıklar 1; seçili klasörün üstüne bırakma devre dışı; sahte dış `text/uri-list` bırakmasında `FileOps.drop` çağrılır ve `DragDeck.active == false`.
- [ ] **Step 3: Run** → FAIL.
- [ ] **Step 4: Implement.**
- [ ] **Step 5: Run** → PASS; tüm paket.
- [ ] **Step 6: Elle sınama (zorunlu, spec 8):** gerçek oturumda ve raporda her biri için sonuç yazın:
  1. Izgarada dosyayı klasöre sürükle-bırak (taşıma), Ctrl ile kopyalama, geri alma.
  2. Bölünmüş görünümde bölmeden bölmeye, kenar çubuğuna (sabitleme ve çöp).
  3. Arbor'dan dışarıya: tarayıcıya ya da masaüstüne.
  4. Dışarıdan Arbor'a: Dolphin ya da tarayıcıdan bir klasör hücresine ve boş alana.
  5. Esc ile iptal ve pencere dışına çıkıp geri dönme.
  Ajanın yapamadığı madde (ör. tarayıcıya bırakma) raporda "kullanıcı sınayacak" diye açıkça işaretlenir.
- [ ] **Step 7: Commit** `git commit -m "Hibrit sürükle-bırak: pencere içinde cam deste ve kapak açılması, dışarıda sistem sürüklemesi"`
