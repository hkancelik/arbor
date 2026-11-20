# Arbor: Masaüstünde ve Sistemde Cam Klasörler

Tarih: 2026-11-20 · Durum: onay bekliyor

## 1. Amaç ve neden

Arbor'un içinde klasörler buzlu cam nesneler; masaüstünde, Plasma'nın "Yeni Klasör Oluştur" penceresinde ve dosya
seçme pencerelerinde ise hâlâ Papirus'un düz klasörleri, üstüne de Plasma'nın yapıştırdığı minik, okunmayan içerik
önizlemesi görünüyor. Hakan'ın sözüyle: "klasör sonuçta bizim alanımız." Klasör nerede görünürse görünsün Arbor'un
dilinde görünmeli.

**Başarı ölçütü:** Masaüstündeki klasörler Arbor'daki cam klasörlerle aynı nesne gibi durur (renk, işaret, büyük
boyda içerik); "Yeni Klasör Oluştur" penceresindeki 20 seçenek cam klasördür; orada seçilen renk ya da işaret
Arbor'da da aynen görünür.

## 2. Hedefler, hedef dışı, başarısızlık

**Hedefler**
- **Arbor simge teması:** yalnızca klasör simgelerini veren, gerisini kullanıcının mevcut temasından (bugün
  Papirus-Dark) devralan bir tema. Masaüstü, Dolphin, dosya pencereleri, "Yeni Klasör Oluştur" kendiliğinden değişir.
- **Masaüstü küçük resimleyicisi:** masaüstündeki klasörleri Arbor'un çizicisiyle, içeriği camın arkasında çizer.
- **Yeni işaretler Arbor'da:** KIO penceresinin 10 işaretinin hepsi Arbor'un da işareti olur; `.directory`'deki
  `Icon=folder-cloud` gibi değerler Arbor'da okunur ve Arbor'dan seçilebilir.
- **Tek anahtar:** Ayarlar → Tasarım'da "Klasörleri masaüstünde ve sistemde de Arbor gibi göster". Varsayılan kapalı.

**Hedef dışı**
- KIO "Yeni Klasör Oluştur" penceresinin düzeni, başlığı, düğmeleri (Plasma'nın; yalnız simgeleri değişir).
- Klasör dışı simgeler (dosyalar, uygulamalar, sistem) — Papirus'ta kalır.
- GNOME/diğer masaüstleri. Yalnız Plasma 6.
- Masaüstünde canlı davranış (üzerine gelince kapak eğilmesi, içeriğin kalkması). Plasma buna izin vermiyor.
- Dolphin'in önizleme listesi (`dolphinrc [PreviewSettings]`): dokunulmaz.

**Başarısızlık sayılacaklar** (teknik olarak çalışsa bile)
- Kullanıcının sistem simge temasının ona sorulmadan değişmesi; anahtar kapatılınca eski temaya dönülememesi.
- Arbor'da renk/işaret ya da tema değiştiği hâlde masaüstünde eski resmin kalması.
- Masaüstünde bir kısmı büyük, bir kısmı minicik çizilmiş klasörler (denemede görüldü, bkz. 5.3).
- Küçük boyda (16–32 px) işaretin seçilemeyecek kadar silik olması.
- Masaüstünün ya da panelin takılması (her klasör çizimi ayrı süreç; bkz. 5.3 süre).

## 3. Yaklaşımlar

| Yaklaşım | Artısı | Eksisi | Karar |
|---|---|---|---|
| **A. Arbor simge teması** (klasörler, `Inherits=` mevcut tema) | Her yerde tutarlı; renkler Dolphin biçimiyle zaten uyumlu | Sabit simge: içerik yok; tema değişince yeniden üretilmeli | **Seçildi** |
| **B. Masaüstü küçük resimleyicisi** (freedesktop `.thumbnailer`, `inode/directory`) | Masaüstünde içerik camın arkasında | Plasma'nın kendi `directorythumbnail`'i kapatılmalı; önbellek tazeleme Arbor'a düşer | **Seçildi** (A'nın üstüne) |
| C. Her masaüstü klasörüne `.directory Icon=/yol/resim.png` | Tema değişmez | Dolphin renk uyumunu bozar, her klasöre dosya yazar, içerik yok | Elendi |
| D. Kendi Plasma masaüstü eklentisi | Canlı davranış mümkün | Ayrı bir proje; bakım yükü | Elendi |

Hakan A + B'yi ve işaretlerin Arbor'a da eklenmesini seçti.

## 4. Deneme bulguları (2026-11-19, KIO 6.31, Plasma 6)

- KIO standart küçük resimleyicileri `~/.local/share/thumbnailers/*.thumbnailer` içinden okuyor; `MimeType=inode/directory`
  klasörlerde de çağrılıyor (`KIO::filePreview` ile doğrulandı; masaüstünde altı klasörün hepsi Arbor çizimiyle üretildi).
- **Öncelik:** `kf6/thumbcreator` eklentileri standart küçük resimleyicilerden önce yükleniyor; ikisi de açıksa
  `directorythumbnail` kazanıyor. Masaüstü kabının `previewPlugins` listesinden `directorythumbnail` çıkarılmalı.
- **plasmashell listeyi yalnız açılışta okuyor** (statik liste). `.thumbnailer` dosyası ilk eklendiğinde plasmashell bir
  kez yeniden başlatılmalı.
- KIO `%s` olarak o anki simge boyunu veriyor ve sonucu o boyda önbelleğe yazıyor; küçük istekler önbelleğe küçük
  resim bırakıyor, sonra büyük istekte de o kullanılıyor ("bazıları minik" görüntüsü).
- Süre: klasör başına 0,2–0,35 sn (Python açılışı dahil). KIO standart iş için 5 sn zaman aşımı uyguluyor.
- `.thumbnailer` için KIO önbellek sürümü (`ThumbnailerVersion`) yok; geçerlilik yalnız klasörün mtime'ına bakıyor.

## 5. Tasarım

### 5.1 İşaretler (backend/foldericons.py)

- `GLYPHS`'e 8 yeni işaret: `bookmark` (yıldız), `cloud`, `games` (oyun kolu), `mail` (@), `print`, `archive`
  (fermuar/kutu), `temp` (saat), `important` (ünlem). Mevcut çizgi diliyle (64'lük kutu, 2 px çizgi) çizilir;
  `_bold_mark` ile 40 px altında da okunmalı.
- KIO adları → Arbor işareti eşlemesi (`EMBLEMS`):
  `folder-bookmark→bookmark, folder-cloud→cloud, folder-development→code, folder-games→games, folder-mail→mail,
  folder-music→music, folder-print→print, folder-tar→archive, folder-temp→temp, folder-important→important`.
  Ayrıca XDG adları zaten `LEGACY_NAMES`'te var; aynı tabloyu kullan.
- `folder_glyph(path)`: önce `ArborGlyph=`, yoksa `Icon=` değeri `EMBLEMS`'te ise o işaret.
- **Arbor'dan seçme (benim kararım):** mevcut "Klasör rengi" menüsünün yanına "Klasör işareti" alt menüsü (10 işaret
  + "Yok"). Yazma kuralı, Dolphin/KIO'yla uyum için:
  - renk yok → `Icon=folder-<kio adı>` ve `ArborGlyph=<ad>`
  - renk var → `Icon=folder-<renk>` (KIO tek simge tutar) ve `ArborGlyph=<ad>`; masaüstü küçük resmi ikisini birden
    gösterir, sistem teması yalnız rengi.
  - `set_folder_color` ve yeni `set_folder_glyph` birbirinin anahtarını silmemeli.

### 5.2 Simge teması (yeni: backend/icontheme.py)

- Yer: `~/.local/share/icons/Arbor/`. `index.theme`: `Name=Arbor`, `Inherits=<önceki tema>,hicolor`, `Directories=` her
  boy için `places`.
- Boylar: 16, 22, 24, 32, 48, 64, 96, 128, 256 (Type=Fixed); 16–64 için `@2x` (Scale=2) kopyalar.
- Adlar: `folder`, `inode-directory`, `folder-open`, 10 renk `folder-<renk>` (magenta dahil), 10 KIO işareti,
  `user-home`, `user-desktop`, `folder-documents`, `folder-download`, `folder-pictures`, `folder-music`,
  `folder-videos`, `folder-templates`, `folder-publicshare`, `folder-favorites`, `folder-git`, `user-trash`,
  `user-trash-full`.
- Çizim: `glassfolder.render(size, tema, işaret, renk)` içeriksiz; tema ve "Renkli cam" rengi `providers._glass_color`
  kuralıyla. PNG üretimi Arbor sürecinde, arka planda (QThreadPool); ~45 ad × 13 boy ≈ 600 PNG.
- Yeniden üretim: Arbor teması/cam rengi değişince (`design.revision()`), anahtar açıksa. Üretim bitince temanın
  dizin mtime'ını değiştir ve KIconLoader'a değişikliği bildir (bkz. 7: doğrulanacak).
- Etkinleştirme: önceki tema adını (`kdeglobals [Icons] Theme`) `prefs/systemFolders/prevIconTheme`'a kaydet, temayı üret,
  `/usr/lib/plasma-changeicons Arbor`. Kapatma: `plasma-changeicons <önceki tema>`.
- Kullanıcı sonradan Plasma ayarlarından başka tema seçerse (Theme ≠ Arbor) Arbor anahtarı kapalı gösterir ve yeniden
  üretim yapmaz.

### 5.3 Masaüstü küçük resimleyicisi (yeni: backend/deskthumb.py)

- Giriş noktası: `python3 <DEST>/main.py --deskthumb %i %o %s` ya da ayrı ince betik; `QT_QPA_PLATFORM=offscreen`.
  Tema, cam rengi, `showFolderContents` QSettings'ten okunur (Arbor açık olmasa da çalışır).
- Çizim: `special_icon(path)` + 5.1 eşlemesi → işaret/renk; `foldercontent.pick(path)` → içerik (görüntü çözme mevcut
  bwrap yolundan geçer). `showFolderContents` kapalıysa içeriksiz.
- **Boy:** `%s`'yi değil, onu kapsayan önbellek katmanının boyunu çiz (≤128→128, ≤256→256, ≤512→512, aksi 1024).
  KIO ölçekleyip gösterir; önbelleğe minik resim düşmez. 32 px'te işaretin okunurluğu ekran üstünde kontrol edilecek;
  okunmuyorsa `%s ≤ 40` için `_bold_mark`'lı ayrı katman kuralı builder'ın kararı.
- Kayıt defteri: ürettiği her klasörün URI'sini `~/.cache/arbor/deskthumbs` dosyasına ekler (tazeleme için).
- `.thumbnailer` dosyası: `install.sh` kurar (`~/.local/share/thumbnailers/arbor-folder.thumbnailer`,
  `TryExec=python3`, `MimeType=inode/directory;`), `--uninstall` siler.
- Masaüstü ayarı (anahtar açılınca): plasmashell betiğiyle (`org.kde.PlasmaShell.evaluateScript`) her masaüstünün
  `General/previewPlugins` listesi = mevcut liste (yoksa `KIO::PreviewJob::defaultPlugins()` eşdeğeri) − `directorythumbnail`
  + `arbor-folder`. Önceki değer `prefs/systemFolders/prevPreviewPlugins`'e kaydedilir; kapatınca geri yazılır
  (önceden boşsa varsayılan liste geri yazılır).
- plasmashell yeniden başlatma: anahtar ilk kez açıldığında ve `install.sh` `.thumbnailer`'ı ilk kez kurduğunda,
  `systemctl --user restart plasma-plasmashell.service`. Ayarlar metni bunu önceden söyler ("masaüstü bir an yenilenir").

### 5.4 Tazeleme

- **Arbor'da renk/işaret değişince:** o klasörün tüm katmanlardaki önbellek resmini sil (`md5(URI).png`) ve
  `org.kde.KDirNotify.FilesChanged([url])` D-Bus sinyali yayınla; masaüstü ve Dolphin öğeyi yeniden ister.
- **Tema/cam rengi değişince:** kayıt defterindeki tüm URI'lerin önbellek resmini sil, defteri sıfırla, üst klasörleri
  için `FilesChanged` yayınla; simge temasını yeniden üret (5.2).
- **Uygulamada öğrenilen (2026-11-20):** Plasma masaüstü klasörü `desktop:/` adresiyle listeler; `file://` adresli
  `FilesChanged` sinyalini yok sayar. Masaüstündeki klasörler için sinyal `desktop:/<ad>` adresiyle de gönderilir; bu
  hâliyle mtime değişmeden de yeniden çizim olur. Arbor `.directory`'yi yeni dosyaya yazıp yerine koyar (klasör mtime'ı
  da değişir, Dolphin'in önbelleği de tazelenir).
- **Bilinen sınır:** KIO penceresi ya da Dolphin var olan bir `.directory`'yi yerinde değiştirirse klasörün mtime'ı
  değişmeyebilir ve masaüstü resmi bayat kalabilir. Bu Arbor'un dışında; kabul edildi.

### 5.5 Ayarlar (qml/SettingsDialog.qml, Tasarım bölümü)

- Anahtar: "Klasörleri masaüstünde ve sistemde de Arbor gibi göster". Altında bir satır açıklama: sistem simge temasını
  "Arbor" yapar (klasörler dışında mevcut tema kalır), masaüstü önizlemesini Arbor'a bağlar, masaüstü bir an yenilenir.
- Açma/kapama `Config` üstünden backend'e (yeni `SystemFolders` QObject ya da `FileOps` yuvası); işlem arka planda,
  bitince bildirim (Toast).

## 6. Hakan'ın verdiği kararlar

- Kapsam: masaüstü + sistem geneli (simge teması) + masaüstünde içerikli cam (küçük resimleyici).
- KIO penceresinin 10 işareti Arbor'a da eklenir.

## 7. Builder'a kalanlar / doğrulanacaklar

- Tema yeniden üretilince Plasma'nın KIconLoader önbelleğinin (`~/.cache/icon-cache.kcache`) tazelenmesi: dizin mtime'ı
  yeterli mi, yoksa `plasma-changeicons Arbor`'ı yeniden çağırmak ya da `KIconLoader` D-Bus `iconChanged` sinyali mi
  gerekiyor — dene ve en hafifini seç.
- 8 yeni işaretin çizimi (mevcut `GLYPHS` diliyle); Hakan'a görsel olarak gösterilecek.
- Hangi boylarda `@2x` gerektiği.
- Deneme artıkları: `~/.local/share/thumbnailers/arbor-folder-spike.thumbnailer` silinir; masaüstü `previewPlugins`
  gerçek uygulamanın yazdığı değerle değişir.

## 8. Testler

- `tests/`: `EMBLEMS` eşlemesi ve `folder_glyph`/`set_folder_glyph`'in `.directory` okuma-yazması (renkle birlikte);
  simge teması üreticisinin `index.theme` ve ad listesini doğru yazması (geçici dizinde); küçük resimleyicinin katman
  boyu seçimi; tazelemede doğru önbellek dosyalarının silinmesi.
- Elle: masaüstünde altı klasör (fotoğraf, belge, renkli, boş), "Yeni Klasör Oluştur" penceresi, anahtarı kapatınca
  her şeyin eski hâline dönmesi.
