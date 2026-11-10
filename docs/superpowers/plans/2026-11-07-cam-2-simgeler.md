# Cam Plan 2: Cam Klasör ve Dosya Simgeleri — Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Arbor'daki bütün klasör ve dosya simgelerini spec'teki cam klasör ve kâğıt/fotoğraf/film/albüm/kod/cam kutu nesneleriyle değiştirmek; klasörün içindeki gerçek dosyalar ön camın arkasında bulanık görünsün.

**Architecture:** Simgeler Python'da çizilir: taslaklardaki SVG parçaları `QSvgRenderer` ile, SVG'nin desteklemediği kısımlar (kapak şekliyle sınırlı bulanıklık, gölge, tür etiketi) `QPainter` ile. Klasör çizimi katmanlara ayrılır (arka+içerik, ön kapak), Plan 3'ün canlı davranışları bu katmanları ayrı kullanacak. Mevcut sağlayıcı düzeni korunur: içeriksiz nesne `image://icon/` (anında, önbellekli), gerçek içerikli hâli `image://folderprev/` ve yeni `image://fileprev/` (asenkron, üstüne yumuşakça gelir).

**Tech Stack:** Python 3, PySide6 6.12 (QtGui QPainter/QImage, QtSvg), Qt Quick/QML, unittest.

**Spec:** `/home/hakan/Projeler/arbor/docs/superpowers/specs/2026-11-07-cam-tasarim-dili-design.md` — bölüm 3 (klasör malzemesi tablosu), 4 (cam klasör), 5 (dosya simgeleri), 12 (kısıtlar). `docs/` git'e girmez; worktree'den bu mutlak yolla okuyun.

**Referans taslaklar** (tarayıcıda açılır, değerler buradan taşınır): `/home/hakan/Projeler/arbor/.superpowers/brainstorm/286285-1794039411/content/`
- `klasor-ozel-2.html` → `T` (tema malzemeleri), `tinted()`, `docPaper/photoPaper/papers`, `folder()`; kapak yolu için spec 4.1'deki yolu kullanın (taslaktaki `FRONT` eski köşeli sürüm).
- `dosya.html` → `GLYPHS.trash`, `MED`, `BACKP`, `glassObj()`, `trashA()`, `badge()`, `fileSVG()`.

## Global Constraints

- Yeni bağımlılık yok; yalnızca PySide6/Qt modülleri.
- `icons/arbor-*.png` (uygulama ikonu) değişmez.
- **QtSvg sınırı (doğrulandı):** `clip-path` yok sayılır, `feDropShadow` çalışmaz, `feGaussianBlur` çalışır. Kırpma ve gölge SVG'de değil QPainter'da yapılır (maske görüntüsü + `CompositionMode_DestinationIn`; gölge = şeklin alfa kopyası, bulanık, kaydırılmış).
- Bulanıklık **yalnızca ön kapak şeklinin içinde** (spec 4.3). Kapağın çevresinde ayrı çerçeve çizgisi yok (spec 4.2).
- Klasör çerçevesi 200×184 birim; gövde yolu `M32,22 H168 Q184,22 184,38 V134 C184,152 173,164 155,164 H45 C27,164 16,152 16,134 V38 Q16,22 32,22 Z`; kapak yolu `M29,58 H100 Q109,58 114,65 L123,77 Q128,83 137,83 H172 Q186,83 185.5,97 L184,134 C184,152 173,164 155,164 H45 C27,164 16,152 16,134 L14.5,74 Q14,58 29,58 Z`.
- Kazınmış işaret: merkez (100,122), 64'lük kutu ×2.3, açık oyma beyaz %72, altında 0.7 aşağı siyah %38, çizgi 2.6.
- Kullanıcı rengi (`.directory` → `Icon=folder-<renk>`) temanın rengine göre önceliklidir; `tinted()` türetmesi: gövde=renk, koyu=renk×0.55, açık=renge %35 beyaz.
- Tema/ayar değişince simgeler yeniden çizilir: QML adresleri `@Theme.rev` taşır; Python önbellek anahtarları temayı ve rengi içerir.
- Arayüz metni Türkçe, `qsTr`/`tr_noop`. Tür etiketi metni (PDF, JPG…) çevrilmez.
- Testler: `python3 -m unittest discover -s tests` tamamı geçer; QML problar ekransız (`QT_QPA_PLATFORM=offscreen`).

## Review Focus

1. **Yüzlerce klasörlü dizinde kaydırma:** içeriksiz simge GUI iş parçacığında çizilir; aynı (tema, renk, işaret, boy) için bir kez çizilip önbellekten gelmeli. Test: aynı anahtarla 200 çağrı < 0.5 s (Görev 1).
2. **Koyu/açık temada tür etiketinin okunurluğu ve Süt temada koyu nesne:** Süt'te klasör gövdesi koyu (`#3a3a3e→#1c1c1f`), etiket her temada beyaz yazı koyu hap. Test: her tema için gövde üst pikseli tabloya yakın (Görev 1), etiket pikseli koyu (Görev 3).
3. **Okunamayan / izinsiz / dev klasör:** içerik taraması `OSError`'da boş içerikle döner, en fazla 400 girdi tarar; simge yine çizilir. Test: izinsiz klasör ve 1000 dosyalı klasör (Görev 2).
4. **"Klasörün içini göster" kapalı:** hiçbir klasörde içerik çizilmez ve ayar değişince adresler yenilenir (`designRev` artar). Test (Görev 2).
5. **Tanınmayan uzantı / uzantısız dosya / `.desktop`:** bilinmeyenler çizgili kâğıt + uzantı etiketi (uzantı yoksa etiketsiz); güvenilir `.desktop` kendi simgesini korur. Test (Görev 3, 4).

---

### Task 1: Cam klasör çizici (`backend/glassfolder.py`)

**Files:**
- Create: `backend/glassfolder.py`
- Modify: `backend/foldericons.py` (`GLYPHS["trash"]` doldurulur; taslak `dosya.html` → `GLYPHS.trash`)
- Test: `tests/test_glassfolder.py`

**Interfaces:**
- Consumes: `foldericons.GLYPHS`, `foldericons.COLORS`; `design.is_dark()`; `prefs` teması için `design` modülünde o anki tema adı yoksa ekleyin: `design.current_theme() -> str` (`_refresh` içinde saklanır, varsayılan `"grafit"`).
- Produces:
  - `material(theme: str, color: str = "") -> dict` — anahtarlar taslaktaki `T` ile aynı (`b1 b2 paper bar line g1 g2 g3 edge hi sh`); `color` boş değilse `tinted()`.
  - `Content` = `namedtuple("Content", "kind images")`; `kind ∈ {"empty","doc","photo","music"}`, `images: list[QImage]` (boşsa taslaktaki çizim kâğıtları/degradeler).
  - `render(size: int, theme: str, glyph: str = "", color: str = "", content: Content = EMPTY, layer: str = "all") -> QImage` — `layer ∈ {"all","back","front"}`: `back` = gölge+gövde+cep karanlığı+içerik; `front` = maskeli bulanık kopya+cam katmanları+işaret (saydam zemin üzerinde). `all` = back üstüne front. Görüntü `size × size`, çerçeve dikeyde ortalanır (200×184 → kare).
  - `blur(img: QImage, radius: float) -> QImage` ve `masked(img: QImage, mask: QImage) -> QImage` — Görev 3 de kullanır.
  - `cached_render(...)` — `render` ile aynı imza; `content` boşken `functools.lru_cache(maxsize=256)` benzeri önbellek, anahtar `(size, theme, glyph, color, layer, design.revision())`.

- [ ] **Step 1: Write the failing tests** (`tests/test_glassfolder.py`, modül düzeyinde `QGuiApplication` — `test_design.py` kalıbı)

```python
def test_body_color_per_theme(self):
    for theme, top in (("grafit", "#2a2a2d"), ("sut", "#3a3a3e"), ("renk", "#73b765")):
        img = glassfolder.render(200, theme)
        c = img.pixelColor(100, 30)  # gövdenin üstü, kapağın üstünde
        self.assertLess(_dist(c, QColor(top)), 40, theme)

def test_user_color_overrides_theme(self):
    img = glassfolder.render(200, "renk", color="#E5534B")
    self.assertGreater(img.pixelColor(100, 30).red(), img.pixelColor(100, 30).green() + 60)

def test_blur_only_inside_cover(self):
    # basamağın üstünde (x=160,y=70) kâğıt net, kapağın içinde (x=60,y=100) bulanık
    doc = glassfolder.Content("doc", [])
    sharp = glassfolder.render(200, "grafit", content=doc, layer="back")
    full = glassfolder.render(200, "grafit", content=doc)
    self.assertEqual(sharp.pixelColor(160, 70), full.pixelColor(160, 70))
    self.assertNotEqual(sharp.pixelColor(60, 100), full.pixelColor(60, 100))

def test_no_haze_outside_folder(self):
    img = glassfolder.render(200, "grafit", content=glassfolder.Content("doc", []))
    for x, y in ((2, 2), (197, 2), (2, 60), (197, 60)):
        self.assertEqual(img.pixelColor(x, y).alpha(), 0, (x, y))

def test_front_layer_is_transparent_above_cover(self):
    front = glassfolder.render(200, "grafit", layer="front")
    self.assertEqual(front.pixelColor(100, 30).alpha(), 0)
    self.assertGreater(front.pixelColor(100, 140).alpha(), 0)

def test_etched_glyph_drawn(self):
    plain = glassfolder.render(200, "grafit")
    home = glassfolder.render(200, "grafit", glyph="home")
    self.assertNotEqual(plain.pixelColor(100, 125), home.pixelColor(100, 125))
    self.assertTrue(foldericons.GLYPHS["trash"])

def test_small_size_renders(self):
    img = glassfolder.render(22, "sut", content=glassfolder.Content("photo", []))
    self.assertFalse(img.isNull()); self.assertEqual(img.width(), 22)

def test_cache_is_fast(self):
    t = time.perf_counter()
    for _ in range(200):
        glassfolder.cached_render(72, "grafit", "documents")
    self.assertLess(time.perf_counter() - t, 0.5)
```

Piksel koordinatları 200 px çizimde 200×184 çerçevenin `y + 8` kaymasıyla hesaplanır (kare içinde dikey ortalama); uygulamanız farklı ortalıyorsa testteki koordinatları aynı kaymayla düzeltin ama noktaların anlamını (gövde üstü, basamak üstü, kapak içi, köşeler) koruyun.

- [ ] **Step 2: Run** `python3 -m unittest tests.test_glassfolder -v` → FAIL (modül yok).

- [ ] **Step 3: Implement** — taslaktaki `folder()` katman sırası (spec 4.2) korunur:
  1. Gölge: elips, radyal degrade (SVG'de çalışır).
  2. Gövde + iç kenar çizgisi (beyaz %8) + cep karanlığı (üst 64 birim, `in` degradesi).
  3. İçerik: `images` varsa QPainter ile taslaktaki yer/eğimlerde (fotoğraf: beyaz kenarlı baskı −4°/3°/8°, en çok 3; müzik: kare kapak −4°/6°, en çok 2; belge: kâğıt, gerçek resim varsa kâğıdın içine kırparak, dibe %16 koyulaşma), yoksa taslak SVG'si. Gölge: içeriğin alfa kopyası, `blur`, dy 2, %28.
  4. Ön: (gövde+içerik) kopyası `blur(σ≈5 birim × ölçek)` → kapak maskesiyle `masked` → cam degradesi `g`, kenar kırılması `e`, çapraz parıltı `sh`, üst kenar ışığı `h` (3.5 kalınlık). Kenar ışığı darbesi de kapak maskesiyle kırpılır.
  5. İşaret: `etch` (Global Constraints'teki değerler).
  - `blur`: görüntüyü ~1/4'e `SmoothTransformation` ile küçültüp iki kez büyütme/küçültme; σ'ya göre oran. `masked`: maske görüntüsü kapak yolu opak dolgu SVG'sinden.
  - Boy ≤ 32 px: içerik ve bulanıklık atlanır (spec 4.6, uygulayıcı kararı: bu planın kararı budur).
- [ ] **Step 4: Run** → PASS; ardından tüm paket `python3 -m unittest discover -s tests`.
- [ ] **Step 5: Commit** `git add backend/glassfolder.py backend/foldericons.py backend/design.py tests/test_glassfolder.py && git commit -m "Cam klasör çizici: katmanlı gövde, kapakla sınırlı bulanıklık, kazınmış işaret"`

---

### Task 2: Klasör içeriği ve klasör sağlayıcıları

**Files:**
- Modify: `backend/providers.py` (`IconProvider` `arbor-folder:` dalı, `FolderPreviewProvider`, eski `_compose` silinir)
- Modify: `backend/foldericons.py` (`folder_svg(open_front=True)` yalnızca `_compose` için vardı: o dal ve çizgi gövde çizimi kaldırılır; `folder_svg` hâlâ kullanılıyorsa — `grep -rn folder_svg` — çağıranlar `glassfolder`'a geçer)
- Modify: `backend/design.py` (`_refresh` anahtarına `config.showFolderContents` eklenir → değişince `_rev` artar)
- Create: `backend/foldercontent.py`
- Test: `tests/test_foldercontent.py`

**Interfaces:**
- Consumes: Görev 1'in `glassfolder.render`, `cached_render`, `Content`; `providers._cache_lookup/_cache_store/_generate`, `IMAGE_EXT`; `util.TRASH_FILES`, `util.TRASH_ICON`.
- Produces:
  - `foldercontent.pick(path: str, limit: int = 400) -> Content` — tarama `os.scandir`, gizli dosyalar hariç, en çok `limit` girdi. Kural: resim ≥ dosyaların yarısı → `photo` (en çok 3 gerçek küçük resim); ses ≥ yarısı → `music` (en çok 2; gömülü kapak bulunamazsa `images=[]`, taslak degradeleri); başka dosya varsa → `doc` (en çok 3; PDF küçük resmi varsa o, yoksa `[]`); dosya yoksa `empty`. `OSError` → `empty`.
  - `IconProvider`: `arbor-folder:<işaret>:<renk>` → `cached_render(side, design.current_theme(), glyph, color)` (içeriksiz). Çöp: `util.special_icon` çöp için `arbor-folder:trash:|user-trash` döndürür (TRASH_ICON yerine).
  - `FolderPreviewProvider`: adres biçimi aynı kalır (`<yol>?<simge adı>&<mtime>@<rev>`); artık tüm işaretli klasörlerde de çalışır (spec 4.5); `Config.showFolderContents` kapalıysa ya da içerik `empty` ise `_none()`. Ayarı okumak için `QSettings("Arbor","arbor").value("prefs/showFolderContents", True, bool)` — anahtar adını `prefs.py`'den doğrulayın.

- [ ] **Step 1: Write the failing tests** (`tests/test_foldercontent.py`, geçici dizinlerle)

```python
def test_photo_folder(self):      # 3 küçük PNG + 1 txt → kind "photo", len(images) == 3
def test_music_folder(self):      # 2 .flac (boş dosya) → kind "music", images == []
def test_doc_folder(self):        # 2 .txt → kind "doc"
def test_empty_folder(self):      # yalnız alt klasör ve .gizli → kind "empty"
def test_unreadable(self):        # os.chmod(d, 0) → kind "empty", istisna yok (root değilse)
def test_scan_limit(self):        # 1000 .txt → pick 1 s'den kısa, kind "doc"
def test_trash_icon_name(self):   # util.special_icon(util.TRASH_FILES).startswith("arbor-folder:trash:")
def test_preview_respects_setting(self):
    # QSettings prefs/showFolderContents=False → FolderPreviewProvider().requestImage(...) 1×1 döner
def test_preview_for_special_glyph(self):
    # "arbor-folder:music:" simgeli, içinde PNG'ler olan klasör → önizleme 1×1 değil
```

Testler gerçek kullanıcı ayarlarına dokunmasın: `setUpModule`'de `XDG_CONFIG_HOME` geçici dizine ayarlanır (`test_prefs.py`'nin yaptığı gibi; o dosyaya bakın).

- [ ] **Step 2: Run** `python3 -m unittest tests.test_foldercontent -v` → FAIL.
- [ ] **Step 3: Implement** `foldercontent.pick` ve sağlayıcı değişiklikleri. Ses kapakları için yeni bağımlılık yok: önce klasörde `cover.jpg|folder.jpg|front.jpg` (büyük/küçük harf duyarsız) aranır, bulunursa tek kapak; yoksa `images=[]`.
- [ ] **Step 4: Run** → PASS; tüm paket.
- [ ] **Step 5: Commit** `git commit -m "Klasör içeriği camın arkasında: fotoğraf, albüm, belge; çöp cam klasör oldu"`

---

### Task 3: Dosya nesneleri çizici (`backend/fileicons.py`)

**Files:**
- Create: `backend/fileicons.py`
- Test: `tests/test_fileicons.py`

**Interfaces:**
- Consumes: Görev 1'in `blur`, `masked`, `material`.
- Produces:
  - `PREFIX = "arbor-file:"`; adres `arbor-file:<mime>:<UZANTI>` (uzantı büyük harf, boş olabilir).
  - `family(mime: str, ext: str) -> str` — dönüş kümesi: `doc pdf photo video audio code text archive sheet slides font package generic`. Kurallar (spec 5): `image/*`→photo; `video/*`→video; `audio/*`→audio; `application/pdf`→pdf; ofis kelime işlemci→doc; tablo (`spreadsheet`, `ms-excel`, csv)→sheet; sunum→slides; `text/x-*`, `application/json`, `text/html`, `application/x-shellscript`, `application/javascript`, `*-script`→code; `text/plain`, markdown→text; zip/tar/7z/rar/gzip/xz/zstd→archive; `font/*`, `application/x-font-*`→font; `application/x-executable`, `x-sharedlib`, AppImage, `.deb`/`.rpm`, `iso`/`img` disk kalıpları→package; diğerleri→generic. `mime` boşsa `QMimeDatabase().mimeTypeForFile("x." + ext, MatchExtension)` ile bulunur.
  - `render(size: int, fam: str, label: str, theme: str, thumb: QImage | None = None) -> QImage` — taslak `fileSVG()` nesneleri; `thumb` verilirse fotoğrafın baskısına, videonun film karesine, PDF/belgenin kâğıdına, sesin albüm kapağına kırparak yerleştirilir. `sheet` kâğıt + ızgara çizgileri, `slides` kâğıt + yatay slayt karesi, `font` kâğıt + "Aa", `package` arşiv cam kutusu (kendi etiketiyle), `generic` çizgili kâğıt. Gölge QPainter ile (dy 5, σ 5, opaklık koyu temada .5, Süt'te .18). Etiket: QPainter ile sol altta hap — dolgu `rgba(20,20,22,.62)` (Süt `.70`), kenar beyaz %18, kalın beyaz yazı; `label` boşsa çizilmez; 6 karakterden uzunsa kısaltılır. Boy ≤ 24 px'te etiket çizilmez.
  - `cached_render(...)` — `thumb is None` iken önbellekli, anahtar temayı ve `design.revision()` içerir.

- [ ] **Step 1: Write the failing tests**

```python
def test_family_table(self):
    cases = {("image/jpeg", "JPG"): "photo", ("video/mp4", "MP4"): "video", ("audio/flac", "FLAC"): "audio",
             ("application/pdf", "PDF"): "pdf", ("text/x-python", "PY"): "code", ("text/plain", "TXT"): "text",
             ("application/zip", "ZIP"): "archive", ("application/vnd.oasis.opendocument.spreadsheet", "ODS"): "sheet",
             ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "PPTX"): "slides",
             ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "DOCX"): "doc",
             ("font/ttf", "TTF"): "font", ("application/vnd.debian.binary-package", "DEB"): "package",
             ("application/x-iso9660-image", "ISO"): "package", ("application/octet-stream", "XYZ"): "generic",
             ("", "PNG"): "photo"}
    for (m, e), fam in cases.items():
        self.assertEqual(fileicons.family(m, e), fam, (m, e))

def test_every_family_renders_every_theme(self):
    for fam in ("doc pdf photo video audio code text archive sheet slides font package generic").split():
        for theme in ("grafit", "sut", "renk"):
            img = fileicons.render(96, fam, "ABC", theme)
            self.assertFalse(img.isNull()); self.assertGreater(_opaque_ratio(img), 0.15, (fam, theme))

def test_badge_dark_with_white_text(self):
    img = fileicons.render(150, "text", "TXT", "sut")
    # hap dolgusu sol altta koyu (taslakta translate(14 118) / 150 birim yükseklik → ölçeğe göre)
    self.assertLess(_lum(img.pixelColor(*_badge_fill_point(150))), 0.25)

def test_thumb_is_used(self):
    red = QImage(64, 64, QImage.Format_ARGB32); red.fill(QColor("#ff0000"))
    a = fileicons.render(150, "photo", "JPG", "grafit"); b = fileicons.render(150, "photo", "JPG", "grafit", red)
    self.assertNotEqual(a, b)
    self.assertGreater(_count_near(b, QColor("#ff0000")), 500)

def test_no_label_tiny(self):
    self.assertEqual(fileicons.render(22, "text", "", "grafit").width(), 22)
```

`_opaque_ratio`, `_lum`, `_badge_fill_point`, `_count_near` test dosyasında küçük yardımcılardır.

- [ ] **Step 2: Run** `python3 -m unittest tests.test_fileicons -v` → FAIL.
- [ ] **Step 3: Implement** — taslak `dosya.html` → `fileSVG()` nesnelerini taşıyın (SVG parçaları `QSvgRenderer`, `<text>` ve `clip-path` yerine QPainter). Arşiv kutusunun içindeki bulanık kâğıtlar `blur` + kutunun yuvarlak dikdörtgen maskesiyle.
- [ ] **Step 4: Run** → PASS; tüm paket.
- [ ] **Step 5: Commit** `git commit -m "Dosya nesneleri: kâğıt, baskı, film, albüm, kod, cam kutu ve tür etiketi"`

---

### Task 4: Simgeleri uygulamaya bağla

**Files:**
- Modify: `backend/model.py` (`_fill_type`: `e.icon`)
- Modify: `backend/providers.py` (`IconProvider` `arbor-file:` dalı; yeni `FilePreviewProvider`)
- Modify: `main.py:159-164` (`engine.addImageProvider("fileprev", FilePreviewProvider())`)
- Modify: `qml/FileIcon.qml` (çerçeveli küçük resim yerine `fileprev`)
- Modify: `qml/ArchiveListing.qml:98`, `qml/FolderView.qml:536` (sembolik bağ rozeti), `qml/CommandPalette.qml:144`
- Modify: `tests/_theme_qml_probe.py` (yeni senaryo `icons`), `tests/test_theme.py`
- Create: `qml/icons/link-arrow.svg` (küçük ok rozeti; `currentColor` kalıbıyla)

**Interfaces:**
- Consumes: Görev 3'ün `PREFIX`, `family`, `cached_render`, `render`; Görev 2'nin klasör sağlayıcıları; `providers._cache_lookup/_generate` (küçük resim).
- Produces:
  - `model._fill_type`: `e.icon = f"arbor-file:{mime}:{ext.upper()}|{mt.iconName()}|{mt.genericIconName()}|text-x-generic"`; güvenilir `.desktop` dosyasının kendi simgesi varsa (bugünkü dal) adın başına o simge gelir ve `arbor-file:` ondan sonra durur; güvenilmeyen `.desktop` → `arbor-file:<mime>:` + package ailesi (bugünkü `application-x-executable` yerine).
  - `IconProvider`: `arbor-file:` adını `fileicons.cached_render(side, family(mime, ext), ext, design.current_theme())` ile çizer.
  - `image://fileprev/<yol>?<mime>:<UZANTI>&<mtime>@<rev>` → gerçek küçük resimle `fileicons.render`; küçük resim yoksa (`_cache_lookup` + `_generate` başarısız) `_none()`. Ses için gömülü kapak aranmaz; klasördeki `cover.jpg` vb. (Görev 2 yardımcısını paylaşın).
  - `FileIcon.qml`: `thumbable` dosyada üst katman `image://fileprev/...` (çerçeve `Rectangle` kalkar); klasörde `folderprev` aynen (artık `size >= 48` yerine `size > 32`).

- [ ] **Step 1: Write the failing tests**
  - `tests/test_model.py`'ye: `.py` dosyası için `entry.icon.startswith("arbor-file:text/x-python:PY|")`; `.desktop` güvenilmeyen için `"arbor-file:"` içerir ve `"application-x-executable"` ilk ad değildir.
  - `tests/test_theme.py`'ye `test_icons_scenario`: probta bir klasör ve `a.txt` içeren dizin açılır; FileIcon örneklerinin ilk `Image.source` değerleri `image://icon/arbor-folder:` ve `image://icon/arbor-file:` ile başlar; `qmlErrors == []`.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_model tests.test_theme -v` → FAIL.
- [ ] **Step 3: Implement** yukarıdaki bağlantılar. `ArchiveListing`: arşiv girdisinin adından uzantı alınır → `"arbor-file::" + ext.toUpperCase()` (klasörse `"arbor-folder::"`). Sembolik bağ: mevcut rozet yerinde kalır, kaynak `Theme.icon(<link-arrow.svg yolu>)`.
- [ ] **Step 4: Run** → PASS; tüm paket.
- [ ] **Step 5: Gözle doğrulama** — `QT_QPA_PLATFORM=offscreen` ile değil, gerçek oturumda `python3 main.py ~/` çalıştırıp üç temada (Ayarlar → Tasarım) ızgara, liste, sütun, önizleme paneli ve kenar çubuğuna bakın; ekran görüntüsü alıp raporda yollarını verin. Dolphin mavisi ya da Breeze dosya simgesi kalmamalı (`.desktop` hariç).
- [ ] **Step 6: Commit** `git commit -m "Cam klasör ve dosya nesneleri tüm görünümlerde"`
