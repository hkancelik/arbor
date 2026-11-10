# Arbor: Cam Tasarım Dili

Tarih: 2026-11-07 · Durum: onay bekliyor (gözden geçirildi)

## 1. Amaç ve neden

Arbor bugün Dolphin/Breeze'e benzeyen düz, mavimsi bir arayüze sahip: mavi çizgi klasörler, mavi seçim bantları, kenara yapışık paneller. Hakan bunu istemiyor. Yeni dil, referans görsellerdeki **buzlu cam klasörden** çıkıyor ve üç hissi birlikte taşımalı:

1. **Buzlu cam:** Camın arkasındaki içerik bulanık ama seçilebilir görünür.
2. **Katman derinliği:** Ön ve arka parçalar gerçek bir derinlik oluşturur.
3. **Nesne hissi:** Siyah-beyaz, sade, elle tutulur nesneler.

Klasör, uygulamanın kimliği. Pencere, menüler, paneller, dosya simgeleri ve sistem nesneleri aynı malzemeden (cam + kâğıt) yapılıyor.

**Başarı ölçütü:** Arbor açıldığında ilk bakışta "Dolphin'e benzeyen bir şey" değil, kendine ait bir nesne dünyası görünmeli. Klasörlerin içinde ne olduğu, açmadan camın arkasından anlaşılmalı.

## 2. Hedefler, hedef dışı, başarısızlık

**Hedefler**
- Üç tema: **Grafit**, **Süt**, **Renkli cam**. Kullanıcı elle seçer.
- Klasör, dosya, çöp, disk, iş kartı simgelerinin yeni nesne diline geçmesi.
- Izgara, liste, sütun ve medya görünümlerinin; kenar çubuğu, üst bar, önizleme paneli, menüler, bildirimler, iletişim pencereleri ve Hızlı Bakış'ın yeni dile geçmesi.
- Canlı klasör davranışları: üzerine gelme, sürükle-bırak, klasöre girme ve çıkma.
- Ayarlar'da yeni **Tasarım** bölümü.

**Hedef dışı**
- **Arbor uygulama ikonu değişmiyor.** Hakan açıkça "elleme" dedi. `icons/arbor-*.png` olduğu gibi kalır.
- Dosya yöneticisinin davranışları (işlemler, kısayollar, geri alma, arama…) değişmiyor; yalnızca görünüm ve animasyon değişiyor.
- Plasma renk şemasını izleme kalkıyor: tema artık Plasma'nın açık/koyu ayarından bağımsız.

**Başarısızlık sayılacaklar** (teknik olarak çalışsa bile)
- Ön kapağın gövdeden ayrı bir levha gibi durması. Hakan bunu en çok "oturmamış" diye eleştirdi.
- Camın kapsamadığı yerlerde buğu görünmesi (bkz. 4.3).
- Seçimin köşeli bir kare ya da bant olarak çizilmesi.
- Herhangi bir temada mavi Dolphin seçim rengi görünmesi.
- Bar ya da animasyonlarda yanıp sönme, sıçrama, kesik kesik oynama.
- Büyük klasörlerde (yüzlerce öğe) kaydırmanın takılması.

## 3. Temalar

Tema seçimi: Ayarlar → Tasarım → Tema. Plasma'nın açık/koyu ayarından bağımsızdır.

Aşağıdaki değerler taslaklardan alınmıştır ve başlangıç noktasıdır. Uygulayıcı ince ayar yapabilir, ama genel ilişkiler korunmalı: Grafit renksiz ve koyu, Süt açık zemin üstünde koyu nesne, Renkli cam koyu zemin üstünde renkli nesne.

| Belirteç | Grafit | Süt | Renkli cam (yeşil) |
|---|---|---|---|
| Zemin (canvas) | `#0a0a0b` | `#f2f2f4` | `#0c0e0c` |
| Zemin ışıltısı | üstte beyaz %7.5 radyal | sol üstte beyaz radyal | üstte vurgu %13 radyal |
| Cam levha dolgusu (kenar çubuğu, panel) | beyaz %4 | beyaz %62 | beyaz %4 |
| Cam levha kenarı | beyaz %7.5 | siyah %7 | beyaz %7.5 |
| Üst kenar ışığı (inset) | beyaz %7 | beyaz %95 | beyaz %7 |
| Menü / iletişim yaprağı | `rgba(30,30,34,.72)` | `rgba(250,250,252,.78)` | `rgba(30,38,29,.72)` |
| Metin / ikincil / soluk | `#f3f3f4` / `#c6c6ca` / `#7d7d84` | `#141416` / `#3b3b40` / `#8a8a91` | `#eef3ec` / `#c3ccc0` / `#7c8779` |
| Ana düğme | beyaz zemin, siyah yazı | siyah zemin, beyaz yazı | vurgu zemin (`#6fb862`), koyu yazı |
| Seçim hapı (ad etiketi) | beyaz %16, beyaz yazı | `#1c1c1f`, beyaz yazı | vurgu %45, açık yazı |
| Seçim ışığı (klasör altı) | beyaz %34 | koyu gölge `rgba(20,20,30,.34)` | vurgu %55 |
| Odak halkası | beyaz %14 | siyah %10 | vurgu %28 |
| Tehlike rengi | `#ff7b7b` | `#d23b3b` | `#ff8a7a` |

**Klasör malzemesi:**

| | Grafit | Süt | Renkli cam |
|---|---|---|---|
| Gövde (üst → alt) | `#2a2a2d` → `#121214` | `#3a3a3e` → `#1c1c1f` | `#73b765` → `#3b7232` |
| Cam (üst / %62 / alt) | `rgba(70,70,76,.30)` / `rgba(34,34,38,.48)` / `rgba(18,18,20,.97)` | `rgba(84,84,90,.30)` / `rgba(48,48,52,.46)` / `rgba(28,28,31,.97)` | `rgba(150,215,138,.30)` / `rgba(98,160,86,.48)` / `rgba(59,114,50,.97)` |
| Kâğıt / çubuk / satır | `#f2f2f4` / `#cfcfd4` / `#e1e1e5` | `#ffffff` / `#d2d2d7` / `#e6e6ea` | `#f3f6f1` / `#cbd6c7` / `#e0e7dd` |

**Renkli cam rengi:** Varsayılan Arbor yeşili (`#5FAE52`). Ayarlar'dan Plasma vurgu rengi ya da Arbor'un mevcut on rengi (`backend/foldericons.py` → `COLORS`) seçilebilir. Bu renkten gövde, cam, seçim, odak ve ana düğme renkleri türetilir. Taslaktaki `tinted()` mantığı örnektir: gövde = renk; koyu = renk × 0.55; açık = renge %35 beyaz karışımı.

## 4. Cam klasör

Referans taslaklar: `klasor-ozel-2.html`, `davranis-3.html`. Yollar `.superpowers/brainstorm/…/content/` altındadır.

### 4.1 Geometri (200 × 184 birimlik çerçeve)

- **Gövde (arka):** Sekmesiz düz levha. Üst köşeler 16 birim yarıçaplı; alt köşeler daha yumuşak (cubic). Yol: `M32,22 H168 Q184,22 184,38 V134 C184,152 173,164 155,164 H45 C27,164 16,152 16,134 V38 Q16,22 32,22 Z`. Üstten alta dikey degrade ve ince bir iç kenar çizgisi (beyaz %8) var.
- **Ön kapak:** Gövdeyle **aynı genişlikte ve alt kenarı ortak**; ön kapak gövdenin parçası, ayrı bir levha değil. Sol üst yüksek, sağda bir basamakla iniyor. Yanlar üstte 1–1.5 birim dışa açılıyor. Yol: `M29,58 H100 Q109,58 114,65 L123,77 Q128,83 137,83 H172 Q186,83 185.5,97 L184,134 C184,152 173,164 155,164 H45 C27,164 16,152 16,134 L14.5,74 Q14,58 29,58 Z`. Kapak uzun: klasörün yarısından fazlasını örter (Hakan "uzun olsun" dedi).
- **Gölge:** Altta yumuşak elips (88 × 10).

### 4.2 Katmanlar (alttan üste)

1. Zemin gölgesi.
2. Gövde.
3. **Cebin içi karanlığı:** Gövdenin üst 64 biriminde aşağı doğru koyulaşan degrade (%35 siyaha kadar). Kâğıtların "içeri girdiği" hissini verir.
4. **İçerik** (4.4), hafif gölgeli (dy 2, %28).
5. **Ön kapak camı**, ön kapak şekliyle **sınırlı**:
   - Arkasındaki gövde ve içeriğin bulanık kopyası (σ ≈ 5 birim).
   - Dikey cam degradesi (3. bölümdeki tablo). En altta gövde rengine kaynaşır.
   - Kenar kırılması: sol ve sağ %9'luk şeritte koyulaşma.
   - Çapraz parıltı: sol üstten, %16 beyazdan %38'de saydama.
   - Üst kenar ışığı: kapağın kendi yolu üzerinde 3.5 kalınlıkta, üstte parlak, %14'te sönen çizgi.
   - **Ön kapağın etrafında ayrı bir çerçeve çizgisi yok.** Bu çizgi kapağı ayrı bir parça gibi gösteriyordu.
6. **Kazınmış işaret** (özel klasörler, 4.5).

### 4.3 Bulanıklık sınırı (zorunlu)

Bulanıklık **yalnızca ön kapak şeklinin içinde** olmalı. Kapaktaki basamağın üstünde kalan kâğıtlar ve fotoğraflar net görünür. Taslakta bu bir hataydı: bulanıklık kapağı çevreleyen dikdörtgene uygulanıyordu. Hakan bunu yakaladı ve düzeltildi. Uygulamada blur, kapak şeklinden bir maskeyle sınırlanmalı.

### 4.4 İçerik: camın arkasında ne görünür

İçerik, klasördeki gerçek dosyalardan seçilir:

- **Resim ağırlıklı klasör:** En fazla 3 fotoğraf. Beyaz kenarlı baskı gibi, hafif eğik (−4°, 3°, 8°).
- **Ses ağırlıklı klasör:** En fazla 2 kare albüm kapağı.
- **Diğer, dosya içeren klasör:** En fazla 3 belge kâğıdı. Mümkünse gerçek ilk sayfa ya da küçük resim; değilse çizgili kâğıt. Kâğıtlar dibe doğru %16 koyulaşır.
- **Boş klasör:** İçerik yok; yalnızca gövde ve cam.

Bugünkü `FolderPreviewProvider`, "dosyaların en az yarısı resim" kuralıyla yalnızca resim klasörlerinde çalışıyor. Yeni kural bunu genişletiyor. Hangi dosyaların seçileceğini, kaç dosyaya kadar tarama yapılacağını ve önbelleği uygulayıcı belirler; tarama mevcut provider gibi sınırlı ve arka planda kalmalı.

**Ayar:** "Klasörün içini camın arkasında göster" kapatılınca içerik çizilmez. Gerekçe: ekran paylaşımı ve ekran görüntüsünde gizlilik (benim tahminim, Hakan itiraz etmedi).

### 4.5 Özel klasörler ve kullanıcı rengi

- Mevcut işaretler (`foldericons.GLYPHS`: home, desktop, documents, downloads, pictures, music, videos, templates, public, git, code, trash) ön camın ortasına **kazınmış** gibi çizilir:
  - Açık oyma: beyaz %72.
  - Altında 0.7 birim aşağı kaymış koyu çizgi: siyah %38.
  - Merkez (100, 122); 64'lük işaret kutusu 2.3 kat büyütülür.
- İşaretli klasörlerde de içerik camın arkasında görünmeye devam eder; örneğin Müzik'te albüm kapakları.
- **Kullanıcı rengi** (`.directory` → `Icon=folder-<renk>`): Gövde ve cam o renge boyanır (3. bölümdeki türetme). Bu renk, Renkli cam temasının rengine göre önceliklidir.
- **Çöp:** Çöp işareti kazınmış bir cam klasör (seçenek A). Camın arkasında çöpteki gerçek dosyalar görünür; çöp boşken içerik yoktur. Kova ve kâğıt sepeti denendi, ikisi de beğenilmedi.
- **Arbor işareti** (`GLYPHS["arbor"]`, yapraklı): Bugün nerede kullanılıyorsa aynı kalsın. Cam klasöre kazınması uygulayıcının kararı; ama uygulama ikonu değişmez.

### 4.6 Boyutlar

Izgara 72–96 px, liste 30–34 px, sütun 24–26 px, önizleme paneli 150–190 px. 22 px'te bile okunur olmalı. Çok küçük boylarda (≤ 32 px) içerik ve bulanıklık sadeleştirilebilir; uygulayıcının kararı.

## 5. Dosya simgeleri

Referans: `dosya.html`. Hakan "çok iyi" dedi; bu hali korunacak.

| Tür | Nesne |
|---|---|
| Belge (PDF, ofis) | Kıvrık köşeli kâğıt. Gerçek ilk sayfa küçük resmi varsa o, yoksa başlık çubuğu ve satırlar. |
| Fotoğraf | Beyaz kenarlı baskı, −3° eğik, gölgeli. Gerçek küçük resim kullanılır. |
| Video | Delikli film şeridinin içinde bir kare (gerçek poster karesi) ve ortada oynat işareti. |
| Ses | Kare albüm kapağı (varsa gerçeği), arkasından çıkan plak. |
| Kod | Koyu kâğıt üstünde renkli sözdizimi satırları. |
| Metin | Çizgili açık kâğıt. |
| Arşiv | Koyu cam kutu; içindeki dosyalar bulanık, üstte fermuar şeridi. |

- **Tür etiketi:** Sol altta koyu cam hap (siyah %62–70, beyaz %18 kenar, kalın beyaz yazı). Örnekler: PDF, DOCX, JPG, MP4, FLAC, PY, TXT, ZIP.
- **Kapsam (benim kararım):** Arbor'un kendi nesneleri **tüm dosya türlerinin** yerini alır; sistem/Breeze dosya simgesi hiçbir yerde kalmaz. Bu kapsam ızgara, liste, sütun, önizleme paneli, Hızlı Bakış, arşiv listesi ve komut paletini kapsar. Gerekçe: "Dolphin'e benzememe" hedefi. Tabloda olmayan türler en yakın aileye bağlanır:
  - Tablo ve sunum: kâğıt. Tabloda ızgara çizgileri, sunumda yatay slayt karesi.
  - HTML, JSON, betikler: kod kâğıdı.
  - Yazı tipi: üzerinde "Aa" yazan kâğıt.
  - Çalıştırılabilir dosyalar, AppImage, .deb/.rpm, disk kalıpları (iso, img): arşivle aynı cam kutu, kendi etiketiyle.
  - Sembolik bağ: asıl simge ve köşede küçük bir ok rozeti.
- **İstisnalar:** Uygulama simgesi olan `.desktop` dosyaları bugünkü gibi kendi simgesini gösterir. Diğer bilinmeyenler çizgili kâğıt ve uzantı etiketi olur.

## 6. Pencere

Referans: `pencere-6.html`.

- **Kenar çubuğu:** Pencerenin içinde 10 px boşlukla **yüzen cam levha**, 16 px yarıçap.
  - Bölümler korunur: Yerler, Sabitlenenler, Ağ, Bulut, Sürücüler.
  - Simgeler ince çizgili ve renksiz.
  - Seçili öğe kabarık bir cam hap: üst kenarda ışık ve hafif gölge. Mavi yok.
- **Üst bar:** Ayırıcı çizgi yok. Klasör adı büyük (22 px, kalın), yolu altında küçük. Düğmeler gruplu **cam kapsüllerde**: gezinme · arama · görünüm kipi · sıralama/bölme/bilgi/menü. Seçili kip kabarık cam olarak görünür.
- **Önizleme paneli:** Sağda ikinci bir yüzen cam levha. Seçili öğe büyük boyda; altında gruplanmış bilgi satırları ve "Aç" (ana düğme) / "Sabitle".
- **Durum satırı:** Altta, çizgisiz. Yakınlaştırma kaydırıcısı ince; topuzu cam.
- **Sağ tık menüsü:** Arkasını bulanıklaştıran cam yaprak, 14 px yarıçap. Klasör renkleri küçük cam bilyeler. Tehlikeli işlem tehlike renginde.
- **Bildirim (toast):** Altta ortada yüzen cam hap; "Geri al" içinde kabarık düğme.
- **Sekmeler, bölünmüş görünüm, komut paleti, seçim çubuğu, terminal paneli:** Taslakta çizilmedi. Aynı dilde uygulayıcı tasarlar: cam levha, kapsül, hap, mavi yok.

## 7. Seçim

Referans: `pencere-6.html`. Hakan "müthiş" dedi.

- **Izgarada kare ya da bant yok.** Seçili klasör ya da dosya:
  - 4 px yukarı kalkar ve %7 büyür.
  - Altına yumuşak bir ışık havuzu düşer (yaklaşık 150 × 50, radyal): Grafit'te beyaz, Süt'te koyu gölge, Renkli cam'da vurgu rengi.
  - Adı tema renginde bir **hapın** içine girer.
- **Liste görünümü:** Seçili satır yuvarlak kenarlı, kabarık bir cam hap. Üzerine gelinen satır çok hafif aydınlanır.
- **Sütun görünümü:** Gidilen yol soluk hap, seçili öğe kabarık hap.
- **Medya görünümü:** Seçilen küçük resim kalkar; etrafında tema renginde 2.5 px halka ve köşesinde onay işareti çıkar.
- **Çoklu seçim:** Her öğe kendi başına kalkar.

## 8. Canlı davranışlar

Referans: `davranis-3.html`; taslak çalışıyor. Hakan "çok güzel" dedi.

- **Üzerine gelme:** İçerik katmanı 13 birim yukarı kalkar, klasör 3 px yükselir. Yaylı bir eğriyle, yaklaşık 380 ms. Kalkan kâğıtların alt kısmı hâlâ camın arkasında bulanık görünür.
- **Sürükleme:**
  - Sürüklenen dosyalar imleçte kâğıt olarak durur.
  - Birden çok dosya en fazla 3 kartlık bir yelpaze deste olur (±11°); köşede sayı rozeti var.
  - Kaynaktaki öğeler %35 soluklaşır.
- **Klasörün üzerine gelme (bırakma hedefi):** Hedef klasörün ön kapağı, alt kenarından sana doğru eğilir (perspektif, yaklaşık −40°). İçerik hafifçe kalkar ve klasör biraz büyür.
- **Bırakma:**
  - Deste, hedef klasörün ağzına doğru küçülerek kayar (yaklaşık 380 ms).
  - Kapak kapanır; klasördeki kâğıtlar bir kez "yutkunur" (aşağı inip geri çıkar, 500 ms).
  - Kaynaktaki öğeler küçülerek kaybolur.
  - Bugünkü taşıma/kopyalama bildirimi ve geri alma aynen çalışır.
- **Klasöre girme (çift tık / Enter):**
  - Ön kapak tamamen iner (yaklaşık −82°).
  - Eski görünüm %112'ye büyüyerek söner; yeni içerik, klasörün ekrandaki yerinden %22 boyundan başlayıp büyüyerek pencereyi doldurur (yaklaşık 480 ms).
- **Geri dönme:** Tersi. İçerik küçülerek klasöre geri girer; kapak inik başlar ve kalkar.
  - Klasör yeni görünümde yoksa (örneğin yukarı klasöre gidiliyorsa), sade bir geçiş yeterli.
- **Sürükleme altyapısı (Hakan'ın kararı: "ikisi birden"):** Pencere içindeki sürüklemelerde Arbor kendi sürüklemesini kullanır; yukarıdaki animasyonlu deste, kapak açılması ve ağza kayma tam olarak uygulanır. İmleç pencereden çıktığında sistemin kendi sürüklemesine (bugünkü `Drag.Automatic` / mime verisi) devredilir. Böylece başka uygulamalara (tarayıcı, e-posta, masaüstü) sürükleme ve başka uygulamalardan Arbor'a bırakma bugünkü gibi çalışır.
  - Bölünmüş görünümde iki bölme arası sürükleme ve kenar çubuğuna bırakma (sabitleme, çöpe atma) pencere içi sayılır.
  - Ctrl ile kopyalama ve diğer değiştirici tuşlar bugünkü anlamlarını korur.
  - Dışarıdan gelen bir bırakma Arbor'da hedef klasörün kapağını yine açar; deste animasyonu bu durumda yoktur.
  - Bu, işin en riskli kısmıdır. Planda ayrı bir adım olmalı ve her iki yön elle sınanmalı.
- **"Hareketleri azalt" açıkken:** Kalkma, kapak açılması, yutkunma ve büyüme geçişleri kapanır ya da kısa bir solmaya döner.

## 9. Sistem nesneleri

**Disk kapsülü** (`sistem.html`; Hakan beğendi)
- **Kenar çubuğunda:** İnce çubuğun yerine yatay bir cam kapsül (yükseklik yaklaşık 12 px). Doluluk oranı kadar sıvı dolu. Sıvı Grafit'te açık gri, Süt'te koyu, Renkli cam'da vurgu renginde. Sıvının üstünde ince bir ışık, kapsülün kenarında ince bir çizgi var.
- **Disk Kullanımı penceresinde:** Büyük dikey kapsül. Sıvı dosya türü katmanlarına ayrılır (`Theme.usageColors`: resim, video, ses, belge, arşiv, diğer); en üstte yavaş bir dalga oynar.
- **Halka grafiği kalıyor (benim kararım):** Kapsül, bugünkü etkileşimli halka grafiğin (`UsageChart.qml`) **yerine değil, yanına** gelir ve türlere göre özet görevi görür. Halka grafik bütün davranışlarıyla kalır (alt klasöre inme, dilimi vurgulama, ortaya tıklayınca yukarı çıkma) ve yalnızca cam dile göre yeniden giydirilir. Gerekçe: Bu belge davranış değiştirmiyor; ayrıca kapsül alanın hangi klasörde olduğunu göstermiyor.

**Kopyalama / taşıma kartı** (`kopyalama-2.html`; Hakan "cillop gibi" dedi)
- Cam kart. Solda kaynak klasör, sağda hedef klasör; ikisi de 4. bölümdeki cam klasör.
- **Kâğıtların uçuşu:**
  - Kâğıtlar kaynak klasörün ön kapağının **arkasından** çıkar.
  - Kavis çizerek uçar; kavis kartın içinde kalır.
  - Hedef klasörün ağzına iner ve **onun ön kapağının arkasında kaybolur**.
  - Kâğıt hiçbir zaman klasörün altından ya da önünden kaymaz. Bunun için klasör iki katman çizilir: arka + içerik, sonra opak ön kapak; kâğıt ikisinin arasından geçer.
  - Kâğıtlardan biri fotoğraf olabilir; mümkünse aktarılan gerçek dosya türü kullanılır.
- **İlerleme çubuğu:**
  - Camın içinde dolan sıvı. **Sürekli gezen parlama efekti yok, yanıp sönme yok, sıçrama yok.**
  - Gerçek ilerlemeyle adım adım ve yumuşak geçişle dolar (yaklaşık 0.9 s ease-out).
  - Üstte sabit ince bir ışık çizgisi, sıvının ön ucunda hafif bir parıltı var.
- **Bitiş:** "Tamamlandı · N dosya" yazar ve kâğıtlar durur. Kart bugünkü gibi kapanır.
- **Bilgiler:** Dosya sayısı, boyut, hız, kalan süre ve iptal düğmesi.
- **Dönüştürme kartları:** Aynı kartı kullanır; kaynak dosya hedef biçime "dönüşerek" uçabilir, ayrıntısı uygulayıcıya kalmış.

## 10. Görünümler, iletişim pencereleri, Hızlı Bakış

Referans: `gorunumler-2.html`; üç temada geçişli. Hakan "çok iyi" dedi.

- **Liste:** Sütun başlığı yüzen cam şerit; sıralanan sütun vurgulu. Satırlarda küçük cam klasör ve dosya simgeleri; seçim 7. bölümdeki gibi.
- **Sütun:** Her sütun ayrı cam levha, aralarında 8 px boşluk, çizgi yok. En sağ sütun önizleme: büyük görsel, ad, bilgi, "Aç" ve "Hızlı Bakış".
- **Medya:** Büyük ay başlıkları ve öğe sayısı. Küçük resimlerin köşeleri 14 px yuvarlak, gölgeleri yumuşak. Video süresi buzlu cam hapta. Seçim 7. bölümdeki gibi.
- **İletişim pencereleri:** Hepsi arkasını kararıp bulanıklaştıran cam yaprak, 22 px yarıçap.
  - Çakışma: iki sürüm büyük dosya simgeleriyle yan yana; "daha yeni" hapı; "Kalana da uygula" bir anahtar.
  - Toplu adlandırma: odaklanan alanın çevresinde tema renginde 3 px yumuşak ışık; önizlemede değişen kısım vurgulu.
  - Dönüştür: hedef biçimler simgeli cam karolar; seçenekler segmentli düğme grupları.
  - **Kalan iletişim pencereleri:** Onay, girdi, ağ, bulut, disk kullanımı, kopya bulucu, duvar kâğıdı, geotag, işlem geçmişi, tuşlar, ayarlar. Bunlar aynı bileşenlerle (yaprak, kapsül, segment, anahtar, ana düğme) yeniden giydirilir. Ayrı taslak yok.
- **Hızlı Bakış:**
  - Arka pencere kararır ve bulanıklaşır; önizleme büyük bir cam yaprakta açılır.
  - Üstte dosya simgesi, ad, bilgiler ve düğmeler (Birlikte aç, Aç, Kapat).
  - Altta aynı klasördeki dosyaların küçük şeridi; seçili olan halkalı ve kalkık.
  - Yanlarda cam ok düğmeleri.
  - PDF sayfa gezinme ve video şerit özellikleri aynen kalır.
- **Ortak bileşenler:** `PButton`, `PTextField`, `PCheckBox`, `Segmented`, `PMenu`, `PToolTip`, `PScrollBar`, `IconButton` gibi bileşenler yeni dile göre yeniden giydirilir.
  - Onay kutuları anahtar ya da cam kutu olabilir; uygulayıcının kararı.
  - Kaydırma çubukları ince, yarı saydam ve yalnızca kaydırırken belirgin.

## 11. Ayarlar → Tasarım

Referans: `ayarlar.html`.

Ayarlar penceresi cam bir yaprağa dönüşür ve solda kategori listesi olur: Genel, Tasarım, Görünüm, Onaylar, Çöp, Terminal. Bugünkü bölümlerin içeriği kategorilere dağıtılır ve aynen korunur.

Yeni **Tasarım** kategorisi:

| Ayar | Seçenekler | Varsayılan |
|---|---|---|
| Tema | Grafit · Süt · Renkli cam (önizlemeli büyük kartlar) | Grafit |
| Cam rengi (yalnızca Renkli cam) | Plasma vurgu rengi · Arbor yeşili · 10 Arbor rengi | Arbor yeşili |
| Klasörün içini camın arkasında göster | açık / kapalı | açık |
| Saydamlık | Az · Normal · Çok ("Az": daha opak cam, daha az bulanıklık; zayıf ekran kartları için) | Normal |
| Pencere arka planı ışıltısı | açık / kapalı | açık |
| Hareketleri azalt | açık / kapalı | kapalı |

Ayarlar mevcut düzende `QSettings("Arbor","arbor")` altında, `prefs/` önekiyle saklanır. Anahtar adları uygulayıcıya kalmış. Varsayılan Grafit benim önerim: koyu, ilk referanslara en yakın tema.

## 12. Kısıtlar

- **Yığın:** Python + PySide6 6.12 + Qt Quick (QML). Yeni bağımlılık eklenmemeli; Qt'nin kendi modülleri (Qt Quick Effects / `MultiEffect`, Qt Quick Shapes) kullanılabilir.
- **Simgeler bugün:** Klasör simgeleri `backend/foldericons.py` içinde SVG olarak üretilip `image://icon/` sağlayıcısıyla, resim klasörü önizlemeleri `image://folderprev/` ile, küçük resimler `image://thumb/` ile (freedesktop önbelleği) geliyor. Yeni klasör de bu yapıya oturmalı ya da bilinçli olarak yerini almalı.
- **Hareket için katmanlar:** 8. bölümdeki davranışlar için klasörün içerik katmanı ve ön kapağı ayrı hareket edebilmeli. Yalnızca tek parça önceden çizilmiş bir resim yetmez.
- **Performans:** Yüzlerce öğeli bir klasörde her öğe için canlı blur pahalı olabilir. Öneri (uygulayıcının kararı): durağan klasörü bir kez çizilmiş ve önbelleğe alınmış bir resim olarak göster; canlı katmanlı sürümü yalnızca üzerine gelinen, sürüklenen, seçilen ya da bırakma hedefi olan öğede kullan. Kaydırma akıcı kalmalı.
- **Tema değişince** her şey yeniden çizilmeli; önbellekler temaya göre anahtarlanmalı.
- **Erişilebilirlik:** Metin kontrastı her temada okunur olmalı. "Hareketleri azalt" tüm animasyonlara uygulanmalı.
- Arayüz metinleri Türkçe ve `qsTr` ile; çeviri dosyaları (`translations/`) güncellenmeli.

## 13. Uygulayıcıya kalanlar

- Klasörün nasıl çizileceği: QML Shape + MultiEffect maskeli blur, Python'da QPainter ile önceden çizim ya da ikisinin karışımı. Önbellek stratejisi.
- Hangi dosyaların klasör içeriği olarak seçileceği ve tarama sınırları.
- Üzerine gelme, sürükleme ve geçiş sürelerinde ince ayar (verilen değerler başlangıç).
- Çizilmemiş bileşenlerin (sekmeler, komut paleti, seçim çubuğu, terminal paneli, kalan iletişim pencereleri, onay kutusu biçimi) bu dile uygun tasarımı.
- Küçük boylarda sadeleştirme.
- Ayar anahtarlarının adları.

## 14. Referans taslaklar

`.superpowers/brainstorm/286285-1794039411/content/` altında (tarayıcıda açılabilir):

| Dosya | İçerik |
|---|---|
| `klasor-ozel-2.html` | Kesinleşen klasör, özel işaretler, kullanıcı rengi, üç tema |
| `davranis-3.html` | Canlı davranışlar ve doğru bulanıklık sınırı (çalışır) |
| `pencere-6.html` | Tam pencere, üç tema, karesiz seçim |
| `ayarlar.html` | Ayarlar → Tasarım |
| `sistem.html` | Disk kapsülü (çöp kovası ve ikon bu dosyada reddedildi) |
| `kopyalama-2.html` | Kopyalama kartı (çalışır) |
| `dosya.html` | Dosya simgeleri ve çöp seçeneği A |
| `gorunumler-2.html` | Liste, sütun, medya görünümleri; çakışma, toplu adlandırma, dönüştür pencereleri; Hızlı Bakış |
