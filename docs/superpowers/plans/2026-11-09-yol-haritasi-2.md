# Arbor — Yol Haritası 2: Cam Tasarım Dili, Sağlamlık ve Performans (Plan 8–11)

> **Otonom Ajan Yönergesi (Fable 5.2 / Claude / Gece-Gündüz Gözetimsiz Oturum):**
> Bu belge, kullanıcı evde yokken sıfır insan müdahalesiyle, halüsinasyon görmeden ve token bütçesini tüketmeden
> baştan sona uygulanabilir bir **Master Yol Haritası ve Görev Kılavuzudur**.
> Her plan, kesinleşmiş tasarım kararları, değiştirilecek dosya yolları, arayüz sözleşmeleri, köşe durumlar,
> negatif testler ve atomik commit mesajlarıyla donatılmıştır.
> **Kullanıcıya soru sorma; varsayılan kararları izle, testleri çalıştır, adım adım commit atarak ilerle.**

---

## 1. Otonom / Gözetimsiz Çalışma İlkeleri ve Koruma Kuralları

1. **Soru Sorma, Varsayılanı Uygula:** Kullanıcı uzaktadır. Karar gerektiren her konunun kesin cevabı Bölüm 2'de verilmiştir.
2. **Token Verimliliği ve Odaklanma:**
   - 1000+ satırlık dosyaları (`ops.py`, `FolderView.qml`, `model.py`, `Main.qml`) asla körlemesine tek seferde okuma. `grep`, `sed` veya belirli satır aralıklarını kullanarak nokta atışı oku.
   - Her küçük değişiklikte 558 testlik tüm paketi (138 sn) baştan çalıştırma. Geliştirme anında yalnızca ilgili test modülünü çalıştır (ör. `python3 -m unittest tests.test_design -v`). Tüm test süitini yalnızca görev (Task) bitimlerinde veya commit öncesinde çalıştır.
3. **Halüsinasyon Engelleri (Kırmızı Çizgiler):**
   - **QtSvg:** Asla `clip-path` veya `feDropShadow` kullanma; SVG içinde `feGaussianBlur` dışında gelişmiş filtre çalıştırma. Kırpmayı QML tarafında `MultiEffect` maskeleriyle yap.
   - **Simgeler:** `icons/arbor-*.png` dosyalarına kesinlikle dokunma.
   - **Tasarım Dili ve Renkler:** Asla QML içine doğrudan `#rrggbb` renk veya `Theme.dur(...)` harici sayısal animasyon süresi yazma. Mavi Dolphin vurgu rengini kesinlikle kullanma.
   - **İki Dilli Arayüz (i18n):** QML'e yeni bir kullanıcı metni (`qsTr`) ya da Python'a (`tr`/`trn`) eklendiğinde derhal `python3 tools/i18n_update.py` çalıştır ve `translations/arbor_en.ts` içine İngilizce karşılığını yaz; aksi halde `tests/test_i18n.py` patlar.
   - **Ekransız Testler:** Test yazarken ya da çalıştırırken GUI penceresi açmaya çalışma; daima `QT_QPA_PLATFORM=offscreen` kullan.
4. **Git ve Dal Disiplini:**
   - Asla `git push` yapma! Tüm commit'ler yerel depoda kalsın; kullanıcı dönünce kontrol edip push edecektir.
   - Her görev tamamlandığında ve testler yeşil olduğunda belirtilen mesajla atomik bir commit at.

---

## 2. Kullanıcı Kararlarının Kesinleştirilmesi (Deterministik Çözümler)

Kullanıcı evde olmadığından aşağıdaki 4 karar kesin kurallara bağlanmıştır:

1. **33 yerel commit push edilsin mi?**
   - **KARAR: HAYIR.** Uzak sunucuya (`origin/main`) hiçbir şey push edilmeyecek. Geliştirmeler yerelde temiz, izlenebilir commit zinciri olarak ilerleyecek.
2. **`docs/superpowers/` sürümlensin mi?**
   - **KARAR: EVET.** `.gitignore` içindeki `docs/` kuralının altına `!docs/superpowers/` eklenecek. Tasarım şartnamesi (`specs/`) ve uygulama planları (`plans/`) depoda güvenle sürümlenecek; ekran görüntüleri (`docs/*.png`) git dışında kalmaya devam edecek.
3. **`info:` dosyası ve eski iki worktree temizlensin mi?**
   - **KARAR: EVET.** Kökteki 41 KB'lık izlenmeyen ekran görüntüsü artığı `info:` silinecek. `main`'e zaten eksiksiz birleşmiş olan `loving-chatterjee` ve `silly-noyce` worktree'leri temizlenecek.
4. **Stratejik Sıralama: Hangi plan hangi sırayla yapılacak?**
   - **KESİN SIRA: Plan 8 → Plan 11 → Plan 9 → Plan 10 → Plan 12**
   - *Gerekçe:*
     - **Plan 8 (Önce):** Hızlı, küçük ve tasarım token'larını kilitler. `tests/test_design.py`'ye linter koruma testi ekleyerek sonraki planların renk sızdırmasını baştan önler.
     - **Plan 11 (İkinci - Hayati):** Testsiz 5 backend modülünü (`undohist`, `apps`, `gitinfo`, `decoder`, `wallpaper`) test ağına alır ve 1810 satırlık dev `ops.py`'yi parçalar. Erişilebilirlik (Plan 9) veya GPU optimizasyonlarına (Plan 10) girmeden önce backend'i %100 test güvencesine almak, ajanın halüsinasyonla sistemi kırmasını engelleyen en büyük emniyet kemeridir.
     - **Plan 9 (Üçüncü):** Erişilebilirlik ağacı (`Accessible.*`) ve klavye gezinim odak tuzakları.
     - **Plan 10 (Dördüncü):** `GlassPanel` canlı bulanıklık dondurma (`live: false`), düşük GPU yolu ve 5000 dosya benchmark bütçeleri.
     - **Plan 12 (İsteğe bağlı):** Kullanıcı dönünce ele alınacak ek özellikler.

---

## 3. Taramada Bulunanlar ve Somut Envanter (Kanıt Tabanı)

| Alan | Gerçek Durum ve Dosyalar | Düzeltme Hedefi |
|---|---|---|
| **Theme dışı sabit renk** | `WallpaperDialog.qml` (117, 133, 191, 134, 201), `SettingsDialog.qml` (435, 489-495), `Sidebar.qml` (124), `PSwitch.qml` (39), `RenameField.qml` (25), `StatusBar.qml` (85) | `Theme` belirteçlerine taşı, `folderTagColors` ve `glassPalette` oluştur, izinli liste haricini linter testiyle yasakla. |
| **Theme.dur dışı süre** | `DiskUsageDialog.qml:204` (1300 ms), `DuplicatesDialog.qml:187` (1100 ms), `JobCard.qml:102` (1600 ms), `FolderView.qml:1186` (900 ms) | Hepsini `Theme.dur(...)` içine al; `loops: Animation.Infinite` olanları `Theme.reduceMotion` açıkken tamamen durdur. |
| **Testsiz backend** | `backend/undohist.py` (338 satır), `backend/apps.py` (251 satır), `backend/gitinfo.py` (132 satır), `backend/decoder.py` (94 satır), `backend/wallpaper.py` (197 satır) | 5 modül için sıfırdan izole, ekransız `tests/test_*.py` birim test takımı yaz. |
| **Monolitik dev dosyalar** | `backend/ops.py` (1810 satır), `qml/FolderView.qml` (1406 satır), `backend/model.py` (1152 satır), `qml/Main.qml` (1060 satır) | `ops.py`'yi iş kuyruğu, dosya işlemleri, arşivleme alt modüllerine böl (`FileOps` facade bozulmaz). `FolderView.qml` temsilcilerini (grid/list) dış bileşene çıkar. |
| **Depo ve CI eksikleri** | `.gitignore` içinde `docs/` tümüyle yok sayılıyor; `info:` izlenmeyen dosya; `pyproject.toml` yok; CI yok | `!docs/superpowers/` kuralı, `info:` silinmesi, `pyproject.toml` tanımlanması, GitHub Actions headless test iş akışı. |
| **Canlı bulanıklık maliyeti** | `GlassPanel.qml:109` içinde `live: true` hareketsiz dururken de sürekli GPU render tetikliyor. *Not: Paneller genişlerken oluşan beyaz gölge sızıntısı commit `5305f9b` ile çözüldü (maske katmanları ve shape rengi).* | Görünmezken veya pencere dururken `live: false` yapma, "saydamlık düşük" iken bulanıklığı tamamen kapatıp düz yarı saydam zemine düşme. |

---

# PLAN 8 · Tutarlılık ve "Hareketleri Azalt" (Eksiksiz Uygulama Planı)

**Hedef:** QML'deki tüm kaçak `#rrggbb` sabit renkleri ve `Theme.dur` dışı süreleri temizlemek; `Theme.qml`'e `reduceMotion` özelliğini eklemek; `tests/test_design.py` içine kalıcı bir statik denetim testi (linter) ekleyerek gelecekte renk/süre sızdırılmasını tamamen engellemek.

### Task 8.1: Sabit Renkleri `Theme` Belirteçlerine Taşıma

- **Dosyalar:**
  - Değiştir: `qml/Theme.qml`
  - Değiştir: `qml/PSwitch.qml`
  - Değiştir: `qml/RenameField.qml`
  - Değiştir: `qml/StatusBar.qml`
  - Değiştir: `qml/Sidebar.qml`
  - Değiştir: `qml/SettingsDialog.qml`
  - Değiştir: `qml/WallpaperDialog.qml`
  - Test: `tests/test_theme.py`
- **Arayüz Sözleşmesi (`qml/Theme.qml`'e eklenecekler):**
  - `readonly property var tagColors: ["#E5534B", "#E8913A", "#D9B53B", "#4FB477", "#3FA7C9", "#5B7FE6", "#9B6BDA", "#D466A6"]`
  - `readonly property color arborGreen: "#5FAE52"`
  - `readonly property color switchKnob: dark ? "#e9e9ec" : "#ffffff"`
  - `readonly property color sliderKnob: themeName === "renk" ? accent : themeName === "sut" ? "#ffffff" : "#f2f2f2"`
  - `readonly property color wallpaperMonitorBg: "#0B0C0F"`
  - `readonly property color wallpaperCardBg: "#181A20"`
  - `readonly property color wallpaperSubtext: "#6B717D"`
  - `readonly property bool reduceMotion: Config.reduceMotion`
- **Adımlar:**
  - [ ] **Step 1:** `qml/Theme.qml` içine yukarıdaki yeni belirteçleri ekle.
  - [ ] **Step 2:** `qml/PSwitch.qml:39` satırındaki `Theme.dark ? "#e9e9ec" : "#ffffff"` ifadesini `Theme.switchKnob` ile değiştir.
  - [ ] **Step 3:** `qml/RenameField.qml:25` satırındaki `Theme.dark ? "#14161A" : "#FFFFFF"` ifadesini `Theme.field` ile uyumlu hale getir.
  - [ ] **Step 4:** `qml/StatusBar.qml:85` satırındaki üçlü koşulu `Theme.sliderKnob` ile değiştir.
  - [ ] **Step 5:** `qml/Sidebar.qml:124` ve `qml/SettingsDialog.qml:489-495` içindeki 8'li renk dizilerini `Theme.tagColors` ile bağla.
  - [ ] **Step 6:** `qml/SettingsDialog.qml:435` içindeki `#5FAE52` sabitini `Theme.arborGreen` yap.
  - [ ] **Step 7:** `qml/WallpaperDialog.qml` içindeki 117, 133, 191 satırlarındaki `#0B0C0F` ve `#181A20` renklerini `Theme.wallpaperMonitorBg` ve `Theme.wallpaperCardBg` ile, 134'teki `#6B717D`'yi `Theme.wallpaperSubtext` ile değiştir.
  - [ ] **Step 8 (Doğrulama):** `python3 -m unittest tests.test_theme -v` çalıştır → PASS.
  - [ ] **Step 9 (Commit):** `git commit -am "Tasarım belirteçleri: sabit renkler Theme altına toplandı"`

---

### Task 8.2: "Hareketleri Azalt" Kaçaklarını Kapatma ve Sonsuz Döngü Koruması

- **Dosyalar:**
  - Değiştir: `qml/DiskUsageDialog.qml` (satır 204 civarı)
  - Değiştir: `qml/DuplicatesDialog.qml` (satır 187 civarı)
  - Değiştir: `qml/JobCard.qml` (satır 102 civarı)
  - Değiştir: `qml/FolderView.qml` (satır 1186 civarı)
  - Test: `tests/test_motion.py`
- **Kural:**
  - Bütün süreler `Theme.dur(...)` süzgecinden geçmelidir.
  - `loops: Animation.Infinite` olan göstergeler (tarama çubukları, sıçrayan toplar), `Theme.reduceMotion` açıkken CPU/GPU döngüsüne girmemelidir (`running: ... && !Theme.reduceMotion`).
- **Adımlar:**
  - [ ] **Step 1:** `qml/DiskUsageDialog.qml`: `SequentialAnimation on x` içindeki `running: DiskUsage.running && !Theme.reduceMotion` yap, `duration: 1300` değerini `duration: Theme.dur(1300)` yap.
  - [ ] **Step 2:** `qml/DuplicatesDialog.qml`: `running: bounce.visible && dlg.opened && !Theme.reduceMotion` yap, `duration: 1100` değerini `duration: Theme.dur(1100)` yap.
  - [ ] **Step 3:** `qml/JobCard.qml`: `PauseAnimation { duration: 1600 }` satırını `PauseAnimation { duration: Theme.dur(1600) }` yap.
  - [ ] **Step 4:** `qml/FolderView.qml`: `loadBar` animasyonundaki `running: loadBar.visible && !Theme.reduceMotion` yap, `duration: 900` değerini `duration: Theme.dur(900)` yap.
  - [ ] **Step 5 (Doğrulama):** `python3 -m unittest tests.test_motion -v` çalıştır → PASS.
  - [ ] **Step 6 (Commit):** `git commit -am "Hareketleri azalt: sonsuz animasyonlar durdurulur ve süreler Theme.dur üzerinden geçer"`

---

### Task 8.3: Statik Tasarım Koruma Denetimi (Linter Testi)

- **Dosyalar:**
  - Değiştir: `tests/test_design.py`
- **Hedef:** `qml/*.qml` dosyalarını tarayan ve `Theme.qml` haricinde doğrudan `#rrggbb` renk veya `Theme.dur(...)` içine alınmamış `duration: <sayı>` tespit ederse dosyayı ve satırı belirterek patlayan otomatik bir test eklemek.
- **İzinli Liste (Allowlist Sözleşmesi):**
  - Dosyalar: `Theme.qml` (belirteç kaynağı).
  - İstisnalar: Sadece belgelenmiş özel durumlar (örneğin SVG data URL'leri veya gradient eşik sabitleri).
- **Adımlar:**
  - [ ] **Step 1:** `tests/test_design.py` içine `test_no_hardcoded_colors_in_qml` ve `test_no_hardcoded_durations_in_qml` test yöntemlerini ekle.
  - [ ] **Step 2 (Doğrulama):** `python3 -m unittest tests.test_design -v` çalıştır → PASS.
  - [ ] **Step 3 (Commit):** `git commit -am "Tasarım koruması: QML sabit renk ve süre sızıntılarını engelleyen linter testi"`

---

# PLAN 11 · Sağlamlık, Modüler Mimari ve Depo Düzeni (Eksiksiz Uygulama Planı)

**Hedef:** Testsiz 5 kritik backend modülünü birim test güvencesine almak; 1810 satırlık dev `backend/ops.py`'yi geriye dönük tam uyumlu alt modüllere ayırmak; `qml/FolderView.qml` temsilcilerini modülerleştirmek; depo çöplerini temizleyip CI ve `.gitignore` yapılandırmasını tamamlamak.

### Task 11.1: Testsiz 5 Backend Modülünün Birim Testleri

- **Dosyalar (Yaratılacak):**
  - Create: `tests/test_undohist.py`
  - Create: `tests/test_apps.py`
  - Create: `tests/test_gitinfo.py`
  - Create: `tests/test_decoder.py`
  - Create: `tests/test_wallpaper.py`
- **Gereksinimler ve Test Kapsamı:**
  - **`tests/test_undohist.py` (En Yüksek Öncelik - Veri Güvenliği):**
    - `_trash_original`: Geçerli ve geçersiz `.trashinfo` yapılarında özgün yol çözümlemesi.
    - `stamp` ve `check`: Değişmiş, silinmiş, inode'u farklı dosyalarda `changed`, `missing`, `nosig` durumları.
    - `UndoHistory` sınıfı: Sıralı geri alma zinciri, araya yabancı işlem girdiğinde durma kuralı, `FLUSH_MS` sonrası dosya yazımı.
  - **`tests/test_apps.py`:**
    - `_app_dirs`: Sahte `XDG_DATA_HOME` ve `XDG_DATA_DIRS` ortamlarında dizin öncelik sırası.
    - `.desktop` ayrıştırma: `Name[tr]`, `Name`, `Exec`, `Icon`, `NoDisplay=true` durumlarının doğru okunması.
    - `Exec` parametre genişletmesi (`%f`, `%F`, `%u`, `%U` temizlenmesi).
  - **`tests/test_gitinfo.py`:**
    - `SAFE` argüman listesi ve `RISKY_KEY` regex denetimi (güvenli olmayan yapılandırmaların filtrelenmesi).
    - Geçici bir git deposunda (`git init`, commit, branch, untracked dosya) dal adının ve durumların (`modified`, `new`, `staged`) doğru taranması.
  - **`tests/test_decoder.py`:**
    - `>BII` ve `>Q` ikili (binary) protokol paketleme ve açma mantığı.
    - Bozuk resim baytlarında veya sınır aşımında (OOM / 256MB limit) sürecin çökmeden hata kodu dönmesi.
  - **`tests/test_wallpaper.py`:**
    - `FILL_MODES` haritalaması.
    - Resmin `~/.local/share/wallpapers/arbor` dizinine SHA256 adıyla kopyalanması.
    - Sahte DBus arabirim çağrısının betik üretimi.
- **Adımlar:**
  - [ ] **Step 1:** Her bir test modülünü sırayla yaz ve izole çalıştır:
    `python3 -m unittest tests.test_undohist tests.test_apps tests.test_gitinfo tests.test_decoder tests.test_wallpaper -v`
  - [ ] **Step 2 (Doğrulama):** 5 yeni test dosyasının tüm testleri başarıyla geçmelidir.
  - [ ] **Step 3 (Commit):** `git commit -m "Test kapsamı: undohist, apps, gitinfo, decoder ve wallpaper modüllerine birim testler"`

---

### Task 11.2: `backend/ops.py` (1810 Satır) Modüler Mimarisi

- **Problem:** `ops.py` devasa boyuttadır. Bir ajan bu dosyada çalışırken bağlam sınırlarını zorlar ve hata riski doğar.
- **Mimari Çözüm (Facade Modeli):**
  - Dışa aktarılan `from backend.ops import FileOps` ve tüm QML bağlantıları **birebir aynı kalacaktır**.
  - Mantık şu modüllere ayrılacaktır:
    1. `backend/ops_jobs.py`: `_Job`, `_JobQueue`, `Rate` ölçümleri, `progress` ve `result` sinyalleri.
    2. `backend/ops_file.py`: Kopyalama, taşıma, çöpe atma, doğrudan silme, sembolik bağ oluşturma işlemleri.
    3. `backend/ops_archive.py`: Zip ve tar.gz sıkıştırma, arşiv çıkarma mantığı.
    4. `backend/ops.py`: `FileOps` facade sınıfı. İşlemleri alt modüllere devreder, QML slotlarını ve `jobInfo` özelliklerini sunar.
- **Adımlar:**
  - [ ] **Step 1:** Alt modülleri (`ops_jobs.py`, `ops_file.py`, `ops_archive.py`) oluştur ve `ops.py` içindeki ilgili sınıfları/işlevleri taşı.
  - [ ] **Step 2:** `ops.py`'yi incelt; alt modülleri içe aktararak `FileOps` API sözleşmesini eksiksiz sağla.
  - [ ] **Step 3 (Doğrulama):** Mevcut tüm dosya işlemi testlerini çalıştır:
    `python3 -m unittest tests.test_model tests.test_jobinfo tests.test_jobstats tests.test_duplicate_link -v` → PASS.
  - [ ] **Step 4 (Commit):** `git commit -am "Refactor: ops.py iş kuyruğu, dosya işlemleri ve arşiv modüllerine ayrıştırıldı"`

---

### Task 11.3: `qml/FolderView.qml` (1406 Satır) Delegatlerinin Ayrıştırılması

- **Dosyalar:**
  - Create: `qml/FolderViewGridDelegate.qml`
  - Create: `qml/FolderViewListDelegate.qml`
  - Değiştir: `qml/FolderView.qml`
  - Değiştir: `qml/qmldir` (gerekirse yeni bileşenleri kaydet)
- **Adımlar:**
  - [ ] **Step 1:** `GridView` içindeki dev `Item { ... }` temsilci bloğunu `FolderViewGridDelegate.qml` dosyasına taşı.
  - [ ] **Step 2:** `ListView` içindeki dev `Item { ... }` temsilci bloğunu `FolderViewListDelegate.qml` dosyasına taşı.
  - [ ] **Step 3:** `FolderView.qml` içinde `delegate: FolderViewGridDelegate { host: fv }` ve `delegate: FolderViewListDelegate { host: fv }` şeklinde bağla.
  - [ ] **Step 4 (Doğrulama):** `python3 -m unittest tests.test_viewmodes tests.test_live -v` çalıştır → PASS.
  - [ ] **Step 5 (Commit):** `git commit -am "Refactor: FolderView ızgara ve liste temsilcileri ayrı QML dosyalarına çıkarıldı"`

---

### Task 11.4: Depo Temizliği, `.gitignore`, `pyproject.toml` ve CI

- **Dosyalar:**
  - Değiştir: `.gitignore`
  - Sil: `info:` (kök dizindeki izlenmeyen dosya)
  - Create: `pyproject.toml`
  - Create: `.github/workflows/ci.yml`
- **Adımlar:**
  - [ ] **Step 1:** `.gitignore` dosyasına şu satırları ekle:
    ```gitignore
    docs/*
    !docs/superpowers/
    ```
    Böylece planlar ve specler depolanır, ekran görüntüleri git dışında kalır.
  - [ ] **Step 2:** `rm info:` komutuyla artık dosyayı sil.
  - [ ] **Step 3:** `pyproject.toml` dosyasını oluştur (proje adı, sürüm `0.2.0`, Python `>=3.10`, bağımlılıklar: `PySide6>=6.5`, `pillow`, `send2trash`).
  - [ ] **Step 4:** `.github/workflows/ci.yml` oluştur: `ubuntu-latest`, Python 3.11, PySide6 bağımlılıkları, headless ortamda `python3 -m unittest discover -s tests`.
  - [ ] **Step 5 (Doğrulama):** `git status` temiz olmalı; `git status --ignored` ile docs/superpowers'ın izlendiğini doğrula.
  - [ ] **Step 6 (Commit):** `git commit -am "Depo düzeni: .gitignore güncellendi, pyproject.toml ve CI iş akışı eklendi"`

---

# PLAN 9 · Erişilebilirlik ve Klavye Gezinimi (Detaylı Uygulama Planı)

**Hedef:** Arbor'ı ekran okuyucular (Orca) ve yalnızca klavye kullanan kullanıcılar için tam erişilebilir hale getirmek; WCAG AA (4.5:1) kontrast standardını garanti altına almak.

### Task 9.1: QML Kontrollerine `Accessible.*` Semantik Ağacı

- **Dosyalar:**
  - Değiştir: `qml/PButton.qml`, `qml/IconButton.qml`, `qml/PSwitch.qml`, `qml/PCheckBox.qml`, `qml/Segmented.qml`, `qml/PTextField.qml`, `qml/PMenuItem.qml`, `qml/TabStrip.qml`
- **Semantik Rol ve Özellik Tablosu:**
  | Bileşen | `Accessible.role` | `Accessible.name` | `Accessible.description` / Ek Durum |
  |---|---|---|---|
  | `PButton` | `Accessible.Button` | `text` veya `tooltipText` | `description: tooltipText` |
  | `IconButton` | `Accessible.Button` | `tooltipText` veya `accessibleName` | Eylemin amacı |
  | `PSwitch` | `Accessible.CheckBox` | `label` veya `accessibleName` | `Accessible.checked: checked` |
  | `PCheckBox` | `Accessible.CheckBox` | `text` | `Accessible.checked: checked` |
  | `Segmented` | `Accessible.PageTabList` | Seçim grubu başlığı | Aktif sekme `Accessible.PageTab` |
  | `PTextField` | `Accessible.EditableText`| `placeholderText` | Metin düzenleme |
  | `PMenuItem` | `Accessible.MenuItem` | `text` | Kısayol tuşu açıklamada |
- **Adımlar:**
  - [ ] **Step 1:** Yukarıdaki bileşenlere ilgili `Accessible.*` özelliklerini ekle.
  - [ ] **Step 2:** Dosya listesi öğelerine (`FileIcon` / delegeler): `Accessible.role: Accessible.ListItem`, `Accessible.name: fileName`, `Accessible.selected: isSelected` ekle.
  - [ ] **Step 3 (Doğrulama):** `python3 -m unittest tests.test_theme -v` → PASS.
  - [ ] **Step 4 (Commit):** `git commit -am "Erişilebilirlik: ortak denetimlere ve liste öğelerine Accessible rolleri eklendi"`

---

### Task 9.2: İletişim Pencerelerinde Odak Tuzağı ve Klavye Gezinimi

- **Dosyalar:**
  - Değiştir: `qml/ConfirmDialog.qml`, `qml/ConflictDialog.qml`, `qml/InputDialog.qml`, `qml/BatchRenameDialog.qml`, `qml/SettingsDialog.qml`
- **Klavye Kuralları:**
  - **Odak Tuzağı (Focus Trap):** İletişim penceresi açıkken Tab / Shift+Tab döngüsü pencere içindeki odaklanabilir öğeler arasında kalmalı; arka plana kaçmamalıdır.
  - **Esc:** Pencereyi güvenle kapatır/iptal eder (`reject()`).
  - **Enter / Return:** Birincil onay eylemini tetikler (`accept()`).
  - **Odak Halkası:** Odaklanan her elemanın çevresinde `Theme.focus` renginde 2 px yumuşak odak halkası görünür.
- **Adımlar:**
  - [ ] **Step 1:** İletişim pencerelerine `Keys.onEscapePressed` ve `Keys.onReturnPressed` bağlamalarını standartlaştır.
  - [ ] **Step 2:** İlk açılışta varsayılan kontrolün (`KeyNavigation.tab` zincirindeki ilk öğe) odak almasını sağla (`Component.onCompleted: firstItem.forceActiveFocus()`).
  - [ ] **Step 3 (Doğrulama):** Ekransız test ile Esc ve Enter durumlarını doğrula.
  - [ ] **Step 4 (Commit):** `git commit -am "Klavye erişilebilirliği: iletişim pencerelerinde odak tuzağı ve Esc/Enter standartlaştırıldı"`

---

### Task 9.3: Yüksek Karşıtlık ve WCAG AA (4.5:1) Otomatik Testi

- **Dosyalar:**
  - Create: `tests/test_contrast.py`
- **Hesaplama Formülü:**
  - Bağıl Parlaklık (Relative Luminance): $L = 0.2126 \cdot R + 0.7152 \cdot G + 0.0722 \cdot B$ (sRGB linearize edilmiş).
  - Kontrast Oranı: $(L_1 + 0.05) / (L_2 + 0.05)$.
  - Normal metin için eşik: $\ge 4.5:1$; büyük metin ve simgeler için eşik: $\ge 3.0:1$.
- **Adımlar:**
  - [ ] **Step 1:** `tests/test_contrast.py` dosyasını oluştur. `grafit`, `sut` ve `renk` temalarında `text` / `canvas`, `dim` / `canvas`, `primary` / `canvas`, `onPrimary` / `primary` oranlarını matematiksel olarak ölç.
  - [ ] **Step 2:** Eşiği geçmeyen durum varsa `Theme.qml` içindeki renkleri hafifçe ayarlayarak WCAG AA standardını sağla.
  - [ ] **Step 3 (Doğrulama):** `python3 -m unittest tests.test_contrast -v` çalıştır → PASS.
  - [ ] **Step 4 (Commit):** `git commit -am "Erişilebilirlik: WCAG AA 4.5:1 renk kontrastı doğrulama testi"`

---

# PLAN 10 · Performans Bütçesi ve Canlı Bulanıklık Optimizasyonu (Detaylı Uygulama Planı)

**Hedef:** Düşük donanımlı sistemlerde GPU ve pil tüketimini düşürmek; hareketsiz cam panellerde doku yakalamayı dondurmak; 5000 dosyalı büyük klasörlerde kaydırma ve açılış bütçesini sürekli denetleyen otomatik benchmark aracı kurmak.

### Task 10.1: `GlassPanel` Canlı Bulanıklık Dondurma (`live: false`)

- **Dosyalar:**
  - Değiştir: `qml/GlassPanel.qml`
- **Mantık:**
  - `ShaderEffectSource.live` şu anda her karede çalışmaktadır (`live: true`).
  - Panel görünür değilse (`!visible || opacity === 0`), pencere pasifse (`!Window.active`) veya arkasındaki içerik hareket etmiyorsa `live: false` yapılmalıdır.
  - Konum veya boyut değiştiğinde (`onXChanged`, `onWidthChanged`, `_sync()`) `grab.scheduleUpdate()` tetiklenerek tek bir kare yakalanıp dondurulmalıdır.
- **Adımlar:**
  - [ ] **Step 1:** `GlassPanel.qml` içindeki `live: true` özelliğini akıllı bir koşula bağla:
    `live: g._blurOn && (g.Window.window ? g.Window.window.active : true) && (g.moving || !g.staticFrozen)`
  - [ ] **Step 2:** `_sync()` çağrıldığında hareketsiz moddaysa `grab.scheduleUpdate()` çağrısı ekle.
  - [ ] **Step 3 (Doğrulama):** `tests/test_theme.py` ve `tests/test_live.py` ile görsel bozulma olmadığını doğrula.
  - [ ] **Step 4 (Commit):** `git commit -am "Performans: hareketsiz cam panellerde ShaderEffectSource dondurulur"`

---

### Task 10.2: Zayıf GPU ve Pil Kipi (Bulanıklık Baypas Yolu)

- **Dosyalar:**
  - Değiştir: `qml/GlassPanel.qml`
  - Değiştir: `qml/Theme.qml`
- **Mantık:**
  - "Saydamlık: Düşük" seçildiğinde veya donanım ivmesi yetersiz olduğunda `ShaderEffectSource` ve `MultiEffect` tamamen devre dışı bırakılır (`_blurOn = false`).
  - Panel arka planı hafif daha opak düz yarı saydam `Theme.glassFill` ve `Theme.glassEdge` ile çizilir. GPU doku kopyalama maliyeti %0'a iner.
- **Adımlar:**
  - [ ] **Step 1:** `GlassPanel.qml` içinde `_blurOn` koşuluna `Theme.blur > 0` şartını ekle.
  - [ ] **Step 2:** `Config.transparency === "off"` veya `"none"` desteğini `Theme.qml`'e ekle.
  - [ ] **Step 3 (Doğrulama):** Saydamlık kapalıyken shader efektlerinin sıfır hata verdiğini ekransız prob ile test et.
  - [ ] **Step 4 (Commit):** `git commit -am "Performans: zayıf GPU için bulanıklık baypas ve düz dolgu yolu"`

---

### Task 10.3: 5000 Dosya Kaydırma ve Açılış Benchmark Aracı

- **Dosyalar:**
  - Create: `tools/benchmark_perf.py`
  - Test: `tests/test_startup.py` bütçelerini güncelle.
- **Ölçüm Kriterleri:**
  - 5000 öğelik yapay klasör oluşturma.
  - Klasöre giriş ve modelin hazır olma süresi ($\le 50\text{ ms}$).
  - QML pencere açılış süresi ($\le 1200\text{ ms}$).
  - Kaydırma sırasında kare süreleri (`QQuickWindow.frameSwapped` delta ortalaması $\ge 55\text{ FPS}$).
- **Adımlar:**
  - [ ] **Step 1:** `tools/benchmark_perf.py` komut satırı ölçüm aracını yaz.
  - [ ] **Step 2:** `test_startup.py` içindeki açılış ve 5000 dosya bütçelerinin Plan 5–7 sonrası aşılmadığını doğrula.
  - [ ] **Step 3 (Commit):** `git commit -m "Performans: 5000 dosya kaydırma ve açılış süresi benchmark betiği"`

---

# PLAN 12 · İsteğe Bağlı İleri Düzey Geliştirmeler

Bu plan, kullanıcının doğrudan onayı ve elle sınaması gerektiğinde devreye alınır:
1. **Wayland Gerçek Hibrit Sürükleme:** Pencere içinde özel cam kâğıt destesi, pencere dışına çıkıldığında sistem `Drag.startDrag()` devri.
2. **Çok Dilli Yerelleştirme Altyapısı:** Almanca (`arbor_de`) ve Fransızca (`arbor_fr`) sözlük taslaklarının açılması.
3. **Kullanıcı Tanımlı Cam Rengi:** Ayarlar'a özel HEX renk seçici bilyesi eklenmesi.

---

## 4. Fable 5.2 İçin Hızlı Başlangıç ve İlerleme Takip Protokolü (Runbook)

Ajan sabah oturuma başladığında şu sırayı harfiyen izlemelidir:

```bash
# 1. Başlangıç Durumunu Kontrol Et
git status
python3 -m unittest tests.test_design -v

# 2. PLAN 8 İle Başla (Görev 8.1, 8.2, 8.3)
# Task 8.1: Sabit renkleri Theme'e taşı -> test_theme -> commit
# Task 8.2: Hareketleri azalt sonsuz döngüleri -> test_motion -> commit
# Task 8.3: Statik linter testi ekle -> test_design -> commit

# 3. PLAN 11 İle Devam Et (Görev 11.1, 11.2, 11.3, 11.4)
# Task 11.1: 5 testsiz modüle test yaz -> test_undohist vb. -> commit
# Task 11.2: ops.py'yi böl -> test_model & test_jobinfo -> commit
# Task 11.3: FolderView temsilcilerini ayır -> test_viewmodes -> commit
# Task 11.4: .gitignore, info sil, pyproject.toml -> commit

# 4. PLAN 9 İle Devam Et (Görev 9.1, 9.2, 9.3)
# Task 9.1: Accessible özellikleri ekle -> commit
# Task 9.2: İletişim pencereleri klavye tuzağı -> commit
# Task 9.3: Contrast testi ekle -> test_contrast -> commit

# 5. PLAN 10 İle Bitir (Görev 10.1, 10.2, 10.3)
# Task 10.1: GlassPanel dondurma -> commit
# Task 10.2: Zayıf GPU düz dolgu -> commit
# Task 10.3: Benchmark aracı -> commit

# 6. Final Doğrulama
python3 -m unittest discover -s tests
git status
```

> **Önemli Not:** Herhangi bir test başarısız olursa, bir sonraki göreve GEÇME. Kök nedeni tespit edip düzelt, testi yeşile çevir ve ancak o zaman commit atarak ilerle. Asla `git push` çalıştırma.
