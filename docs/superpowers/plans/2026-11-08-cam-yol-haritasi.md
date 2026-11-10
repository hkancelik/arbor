# Cam Tasarım Dili — Kalan Planların Yol Haritası

Tarih: 2026-11-08. Plan 1 (temel), Plan 2 (simgeler) ve Plan 3 (davranışlar) bitti; üçü de `main`'de ve kurulu.
Eski "Plan 4" (görünümler, pencereler, sistem nesneleri) kalabalık olduğu için üçe bölündü. Plan 2 ve 3'ten kalan
eksikler de ayrı bir plan oldu. Sıra: **4 → 5 → 6 → 7**.

## Yeni bir sohbette bir planı başlatmak

Yeni sohbette "Plan N'i yap" denince yapılacaklar:

1. Bu dosyadaki **Plan N** bölümünü, spec'i (`docs/superpowers/specs/2026-11-07-cam-tasarim-dili-design.md`) ve bölümün
   gösterdiği taslakları oku. Taslaklar `.superpowers/brainstorm/286285-1794039411/content/` altındadır.
2. Mevcut kodu incele. Önceki planların kurduğu parçaları yeniden yazma, kullan:
   - `qml/Theme.qml` belirteçleri, `qml/GlassPanel.qml`, `PButton`, `Segmented`, `PSwitch`, `PMenu`, `Toast`
   - `backend/glassfolder.py` (`render(..., layer=...)`), `backend/fileicons.py`, `backend/foldercontent.py`
   - `qml/LiveFolder.qml`, `qml/FileIcon.qml`
3. superpowers:writing-plans ile planı `docs/superpowers/plans/2026-11-08-cam-N-<ad>.md` dosyasına yaz.
   Plan 1–3'ün biçimini izle: Global Constraints, Review Focus, görev başına test, adım ve commit.
4. Kullanıcıya planı göster, onay alınca uygula.
   - Uygulama yolu: superpowers:subagent-driven-development (her görevden sonra gözden geçirme). Haftalık hak
     azsa executing-plans ile tek oturumda uygula ve sonda tek bir gözden geçirme yap; bunu kullanıcıya söyle.
5. Push yapma, `main`'e birleştirme ve `./install.sh` çalıştırma yalnızca kullanıcı isterse yapılır.
   `icons/arbor-*.png` dosyalarına dokunulmaz.

### Ortak kısıtlar (Plan 1–3'te öğrenilen)

- **QtSvg:** `clip-path` ve `feDropShadow` desteklemez, `feGaussianBlur` destekler. Kırpma ve gölge QPainter ile
  (maske + `CompositionMode_DestinationIn`) ya da QML'de MultiEffect ile yapılır.
- **Canlı bulanıklık:** `GlassPanel` tekniği (ShaderEffectSource + MultiEffect). Bu yakalamanın kaynağı (backdrop)
  panelin atası olamaz, kardeş katman olmalıdır.
- **Süreler:** hepsi `Theme.dur(ms)` üzerinden geçer, "Hareketleri azalt" açıkken 0 olur. Mavi Dolphin rengi kullanılmaz.
- **Testler:** `python3 -m unittest discover -s tests`. QML problar ekransız çalışır
  (`tests/_theme_qml_probe.py`, `tests/_live_qml_probe.py` kalıbı).
- **Ajanın yapamadığı elle sınamalar** (uygulamalar arası sürükleme, gerçek kopyalama hissi) raporda
  "kullanıcı sınayacak" diye maddelenir.

---

## Plan 4 · Hareketli nesneler

Bu plan gözle en çok fark edilecek kısım, o yüzden ilk sırada.

- **Kopyalama/taşıma kartı:** spec §9, taslak `kopyalama-2.html` (çalışan taslak; Hakan "cillop gibi" dedi).
  - Bugünkü `qml/JobCard.qml` yerine geçer: cam kart, solda kaynak, sağda hedef cam klasör.
  - Klasörler iki katman çizilir: önce gövde ve içerik, sonra opak ön kapak (`glassfolder.render`'ın `body`, `content`
    ve `glass` katmanları). Kâğıtlar bu iki katmanın arasından geçer: kaynağın kapağının arkasından çıkar,
    kartın içinde kalan bir kavisle uçar ve hedefin kapağının arkasında kaybolur.
  - Kâğıt mümkünse aktarılan dosyanın gerçek türüdür (`fileicons`).
  - İlerleme camın içinde dolan sıvıdır: gerçek ilerlemeyle ≈0.9 s ease-out geçişle dolar. Sürekli parlama, yanıp sönme
    ve sıçrama yok. Üstte sabit ince bir ışık, sıvının ön ucunda hafif bir parıltı var.
  - Kartta dosya sayısı, boyut, hız, kalan süre ve iptal bulunur. Bitince "Tamamlandı · N dosya" yazar ve kâğıtlar durur.
  - Dönüştürme kartları da aynı kartı kullanır.
- **Disk kapsülü:** spec §9, taslak `sistem.html`.
  - Kenar çubuğundaki ince doluluk çubuğu yatay cam kapsül olur (≈12 px).
  - Disk Kullanımı penceresinde büyük dikey kapsül var, sıvı `Theme.usageColors` katmanlarına ayrılır ve üstte yavaş
    bir dalga oynar. Halka grafik (`UsageChart.qml`) bütün davranışlarıyla kalır; kapsül onun yanına gelir.
- **Hızlı Bakış:** spec §10, taslak `gorunumler-2.html`.
  - Arka pencere kararıp bulanıklaşır; önizleme büyük bir cam yaprakta açılır.
  - Üstte simge, ad, bilgiler ve düğmeler (Birlikte aç, Aç, Kapat) var.
  - Altta aynı klasörün küçük şeridi var; seçili olan halkalı ve kalkık. Yanlarda cam ok düğmeleri var.
  - Gerçek küçük resim kullanılır: Plan 2'den kalan "dosya nesnesi gösteriyor" eksiği burada kapanır.
  - PDF sayfa gezinme ve video şerit özellikleri aynen kalır.

## Plan 5 · İletişim pencereleri

- **Çizilmiş olanlar** (spec §10, taslak `gorunumler-2.html`):
  - **Çakışma:** iki sürüm büyük dosya nesneleriyle yan yana, "daha yeni" hapı, "Kalana da uygula" anahtarı.
  - **Toplu adlandırma:** odaklanan alanın çevresinde tema renginde 3 px yumuşak ışık; önizlemede değişen kısım vurgulu.
  - **Dönüştür:** hedef biçimler simgeli cam karolar, seçenekler segmentli düğme grupları.
- **Kalan pencereler** aynı bileşenlerle giydirilir: onay, girdi, ağ, bulut (ve parolası), kopya bulucu, duvar kâğıdı,
  geotag, işlem geçmişi, tuşlar.
- **Ortak kurallar:**
  - Hepsi arkayı karartıp bulanıklaştıran cam yaprak, 22 px yarıçap.
  - Ayrı taslağı olmayanlarda tasarımı uygulayıcı yapar: cam yaprak, kapsül, segment, anahtar, ana düğme; mavi yok.
- **Önerilen yöntem:** önce ortak bir `GlassDialog` bileşeni kurulur (karartma, bulanıklık, yaprak, başlık,
  düğme sırası); sonra pencereler tek tek ona geçirilir. Pencere başına bir görev uygundur, benzer basit pencereler
  (onay, girdi, tuşlar) tek görevde toplanabilir.

## Plan 6 · Görünümler ve kabuk parçaları

- **Liste:**
  - Sütun başlığı yüzen bir cam şerit, sıralanan sütun vurgulu.
  - Satırlarda küçük cam klasör ve dosya nesneleri var.
- **Sütun:**
  - Her sütun ayrı bir cam levha, aralarında 8 px boşluk var, çizgi yok.
  - En sağ sütun önizleme: büyük görsel, ad, bilgi, "Aç" ve "Hızlı Bakış".
- **Medya:**
  - Büyük ay başlıkları ve öğe sayısı.
  - Küçük resimlerin köşeleri 14 px yuvarlak, gölgeleri yumuşak. Plan 2'den kalan köşe eksiği burada kapanır.
  - Video süresi buzlu cam hapta.
- **Spec §6'da "uygulayıcı tasarlar" denen parçalar:** komut paleti, seçim çubuğu (`SelectionBar`), terminal paneli,
  bölünmüş görünüm ayırıcısı, sekmeler (Plan 1'de temel giydirme yapıldı; ince ayar), `PickerBar`, durum satırının
  yakınlaştırma kaydırıcısı (ince, topuzu cam).
- **Kaydırma çubukları:** ince, yarı saydam ve yalnızca kaydırırken belirgin. Plan 1'de yapıldıysa yalnızca denetlenir.

## Plan 7 · Plan 2 ve 3'ten kalan eksikler

- **Klasöre girme ve çıkma yakınlaşması:** Plan 3'te yalnızca ızgarada var. Liste, sütun ve medya görünümlerine
  genişletilir. Adres çubuğu ve yer imleriyle gitmede sade geçiş kalır (spec böyle).
- **Sürükleme her görünümde aynı olmalı:** sütun, medya ve kenar çubuğunda da deste görüntüsü, kaynakta %35 solukluk,
  hedefte kapak açılması ve yutkunma olmalı.
- **Sürükleme görüntüsü yarışı:** sürükleme çok hızlı başlarsa deste yerine eski simge görünüyor. Deste görüntüsü
  sürükleme başlamadan hazır olmalı (önceden `grabToImage` ya da Python'da çizim).
- **Kapak perspektifi:** şu an düz `Rotation` kullanılıyor. Taslaktaki (`davranis-3.html`) gerçek perspektif hissi için
  `Matrix4x4` perspektif projeksiyonu kullanılır; üç temada taslakla yan yana karşılaştırılır.
- **Liste görünümünde sembolik bağ rozeti** eksik.
- **`.ics` ve `.vcf`** kod kâğıdı yerine kâğıt ailesine alınır (`backend/fileicons.py` → `family`); takvim ve kartvizit
  için ayrı nesne gerekmez.
- **Plan 3'ün atlanan gözden geçirmesi:** Plan 3 görev başına gözden geçirme yapılmadan uygulandı. Bu planın ilk
  görevi, Plan 3 commit'lerinin (`6aeced3..dc5b8fb`) tamamını kapsayan tek bir kod gözden geçirmesidir. Bulgular bu
  planın görevlerine eklenir.
- **İsteğe bağlı: gerçek "ikisi birden" sürükleme.** Pencere içinde canlı deste, dışarıda sistem sürüklemesi.
  Ancak kullanıcı Wayland'de `Drag.startDrag()` devrinin çalıştığını elle doğrularsa ve şu anki çözümden memnun
  değilse yapılır; değilse atlanır.
- **Kullanıcının elle sınamasında çıkan sorunlar** varsa bu plana önce eklenir.
