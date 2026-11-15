# Arbor

KDE Plasma için yazılmış dosya yöneticisi (Python, PySide6, Qt Quick). Plasma'nın renk şemasını, vurgu rengini ve simge temasını kullanır.

## Çalıştırma

```bash
python3 main.py [klasör]
```

Kurulum (`~/.local` içine, root gerekmez):

```bash
./install.sh            # kur
./install.sh --default  # kur ve klasörleri Arbor ile açtır
./install.sh --uninstall
```

## Dolphin'den farkları

- **Sade arayüz.** Üstte klasör adı büyük yazılır, yol kırıntısı küçük kalır. Klasör adına tıklayınca yol yazılabilir hâle gelir (Tab ile tamamlar). `›` işaretine tıklayınca o klasörün alt klasörleri listelenir.
- **Yazınca süzer.** Klasördeyken yazmaya başlamanız yeter, liste anında daralır. Enter'a basarsanız arama tüm alt klasörlere iner.
- **Komut paleti (Ctrl+K).** Sabitlenen ve son gidilen klasörlere, alt klasörlere ve komutlara bulanık aramayla ulaşılır. `/` ya da `~` ile başlarsanız yol tamamlama yapar.
- **Hızlı bakış (Boşluk).** Resim, PDF, video ve metin dosyaları büyük önizlemede açılır, oklarla sonraki dosyaya geçilir. PDF'lerde PgUp/PgDn ya da fare tekerleğiyle sayfa sayfa gezilir (G ya da göstergeye tıklayıp sayfa numarası yazılarak atlanır; ayrıntı panelinde de sayfa sayısı ve önceki/sonraki düğmesi var); videolarda altta zaman çizelgesi şeridi çıkar, şerit üzerinde gezinince o anın karesi büyük görünür, tıklayınca sabitlenir. Sayfalar ve kareler yalıtılmış `pdftoppm`/`ffmpeg` ile üretilir, kareler `~/.cache/arbor/seritler` altında önbelleklenir; araçlar kurulu değilse eski davranış sürer.
- **Bölünmüş görünüm (F3).** Yan yana iki bölme açılır; aralarında sürükleyebilir ya da sağ tıkla "Diğer bölmeye kopyala/taşı" kullanabilirsiniz.
- **Ayrıntı paneli (F11).** Seçilen öğenin önizlemesini, ölçülerini ve izinlerini gösterir, metin dosyalarının başını da görüntüler. Klasör seçildiğinde toplam boyutu arka planda hesaplar.
- **Her işlem geri alınabilir.** Çöpe taşıma, taşıma, kopyalama, yeniden adlandırma ve yeni klasör işlemleri Ctrl+Z ile ya da bildirimdeki "Geri al" ile geri alınır. Geçmiş (son 100 işlem, 30 gün) Arbor kapansa da `~/.local/state/arbor/undo.json` içinde kalır; ana menü ya da komut paleti → "İşlem geçmişi" son işlemleri listeler, seçilen işleme kadar en yeniden başlayarak sırayla geri alır ve geçmişi temizler. Geri alırken dosya kayıt anından sonra değişmişse (boyut, zaman, inode) ona dokunulmaz; atlananlar nedeniyle bildirilir. Çöpe taşınanlar yalnızca çöp kaydı özgün yolla uyuşuyorsa geri yüklenir. Duvar kâğıdı değişikliği yalnızca açık oturumda geri alınabilir.
- **Yerinde adlandırma.** Yeni klasör oluşturulduğu anda adı düzenlenebilir hâlde gelir. F2'ye basıldığında dosya uzantısı seçimin dışında kalır.
- **Kement seçimi**, Ctrl/Shift ile çoklu seçim, sürükle-bırak: aynı diskte taşır, Ctrl basılıyken kopyalar. Bir klasörü kenar çubuğuna bırakmak onu sabitler, bir dosyayı Çöp'e bırakmak çöpe atar.
- **Küçük resimler**, Dolphin'in kullandığı freedesktop önbelleğini (`~/.cache/thumbnails`) paylaşır, yani Dolphin'de zaten oluşmuş küçük resimler anında görünür.
- **Ad çakışması penceresi.** Hedefte aynı adlı öğe varsa iki sürümü boyut ve tarihle yan yana gösterir: Değiştir (eskisi çöpe gider), İkisini de tut, Atla; klasörlerde Birleştir. "Kalana da uygula" ile tek seferde karar verilir.
- **"Klasörde göster" desteği.** `--default` ile kurulduğunda tarayıcı gibi uygulamaların "klasörde göster" istekleri (`org.freedesktop.FileManager1`) Arbor'u açar. Arbor açıkken yeni bir `arbor yol` çağrısı ikinci pencere açmaz, yolu açık pencerede yeni sekmede gösterir.
- **Uygulama kısayolları.** Masaüstündeki `.desktop` dosyaları uygulamanın kendi adı ve simgesiyle görünür, çift tıklayınca uygulama başlar.
- **Tarayıcıların dosya seçme penceresi.** `--default` ile kurulduğunda tarayıcı, Flatpak ve Electron uygulamalarının "dosya seç / farklı kaydet" pencereleri (xdg-desktop-portal) Arbor ile açılır. Dosya türü süzgeci, kaydederken uzantıyı süzgece göre değiştirme ve üzerine yazma onayı içerir.
- **Arşivler.** Sağ tık → Sıkıştır: ZIP, tar.gz, tar.zst, tar.xz. "Buraya aç" zip, tar.*, rar, 7z ve iso açar. Arşivde tek bir kök klasör varsa doğrudan o klasör çıkar, yoksa arşiv adında bir klasör oluşur. Eski Windows zip'lerindeki Türkçe adlar düzgün çözülür.
- **Dönüştür.** Sağ tık → Dönüştür: Word, Excel, PowerPoint ve OpenDocument belgeleri birbirine ve PDF'e; PDF metne, Word'e ya da sayfa sayfa resme; resimler PNG, JPEG, WebP, AVIF, BMP ve PDF arasında (GIF ve AVIF gibi ImageMagick'in açamadığı biçimler ffmpeg ile); ses ve video MP3, M4A, Ogg, Opus, FLAC, WAV, MP4, MKV, WebM, MOV ve hareketli GIF arasında. Ayrıca PDF küçültme, videoyu 720p'ye küçültme, seçili resimleri ya da PDF'leri ad sırasıyla tek PDF'te birleştirme. "Ayarlarla dönüştür…" boyut, kalite, PDF sayfa aralığı ve hedef klasör (bölünmüş görünümde diğer bölme) seçtirir. Dönüşümler kopyalama/taşıma kuyruğundan ayrı, kendi ilerleme kartında, sırayla, düşük öncelikle ve çekirdeklerin en çok yarısıyla çalışır; Ctrl+Z oluşanları geri alır.
- **Toplu yeniden adlandırma.** Birden çok öğe seçip F2'ye basın. `Tatil {n}` gibi bir kalıp ya da bul-değiştir (isteğe bağlı düzenli ifadeyle) kullanılır; büyük/küçük harf dönüştürülebilir. Canlı önizleme çakışmaları işaretler, Ctrl+Z hepsini geri alır.
- **Kopya dosya bulucu.** Boş bir yere ya da bir klasöre sağ tık → "Kopya dosyaları bul…" (komut paletinde de var). Klasör ve alt klasörleri üç aşamada taranır: boyuta göre, ilk+son 64 KB'a göre, sonra tam içeriğe göre (blake2b); böylece çoğu dosya hiç okunmaz. Arka planda, ilerlemeyle, iptal edilebilir çalışır. Sembolik bağlar izlenmez, boru/aygıt dosyaları açılmaz, sert bağlar (aynı dosya) kopya sayılmaz, boş dosyalar ve seçtiğiniz alt sınırın altındakiler dışarıda kalır; gizli klasörler ve `.git` isteğe bağlı taranır. Sonuçta gruplar en çok yer kaplayandan başlar, toplam boşa giden alan yazılır. Her grupta saklanacak dosyayı seçersiniz (ya da "en yeniyi / en eskiyi / en kısa yolu sakla"); gerisi tek onayla çöpe gider, Ctrl+Z geri alır. Bir gruptaki tüm kopyalar silinemez; tarama sonrası değişen dosyalar atlanır. Her dosya için "Arbor'da göster" ve "Aç" vardır. Bulut ve ağ klasörleri taranmaz.
- **Ayarlar (Ctrl+,).** Açılış klasörü (son kapatılan, ev ya da seçilen klasör), hızlı başlatma, görünüm (kip, simge boyutu, sıralama, gizli dosyalar, ayrıntı paneli), tarih biçimi, kalıcı silme ve çöp boşaltma onayları, çöp temizliği (N günden eski öğeleri sil; çöp 1/5/10 GB'ı geçince uyar ya da en eskiyi sil; varsayılan kapalı, silinenler geri gelmez), terminal yazı boyutu. Güvenlik uyarıları kapatılamaz.
- **İçerikte arama.** Arama kutusunda Shift+Enter ile dosya içeriklerinde arar (ripgrep). Sonuçlarda eşleşen satır görünür. Aramalar Türkçe i/ı/İ/I harflerini eşdeğer sayar.
- **Git.** Git deposundaki dosyalarda değişti, yeni, hazırlandı ve çakışma rozetleri görünür; yok sayılan dosyalar soluk gösterilir. Başlıkta dal adı yer alır.
- **Renkli etiketler.** Sağ tık → Etiketler. Etiketler Dolphin'le aynı yerde (`user.xdg.tags`) saklanır. Kenar çubuğundaki bir etikete tıklamak o etiketi taşıyan dosyaları bulur.
- **Ağ konumları.** SFTP, SMB, FTP ve WebDAV adresleri kenar çubuğuna kaydedilir ya da yol çubuğuna yazılır. Bağlantı KIO-FUSE ile kurulur, parola Plasma'nın kendi penceresinde sorulur.
- **Bulut hesapları.** Kenar çubuğundaki "Bulut hesabı ekle" ile Google Drive, OneDrive, Dropbox, pCloud, Box ve Yandex Disk bağlanır. Oturum tarayıcıda açılır, parola Arbor'a gelmez. Hesaba tıklayınca rclone ile bağlanır; dosyalar açıldıkça indirilir ve önbellekte tutulur. Bağlantı Arbor kapansa da sürer, sağ tıkla kesilir. S3, MEGA, WebDAV gibi diğer servisler için `rclone config` Konsole'da açılır. Hesaplar isteğe bağlı olarak parolayla korunur (sağ tık → Parolayla koru): erişim anahtarları diskte şifreli durur, parola Arbor açılırken değil yalnızca bir bulut hesabına girerken sorulur ve Arbor kapanınca bağlantılar kesilir.
- **Dolphin servis menüleri.** `kio/servicemenus` klasörlerindeki eklentiler (ör. "Disk kullanımını görüntüle", "Konsole'da çalıştır") sağ tık menüsünde görünür. Dolphin'deki kurallar geçerlidir: dosya türü, seçili öğe sayısı, alt menü; kullanıcı klasöründeki menüler çalıştırılabilir olmalıdır.
- **Telefona gönder.** Sağ tık → Telefona gönder, seçili dosyaları KDE Connect ile eşleşmiş aygıta yollar.
- **Duvar kâğıdı yap.** Bir resme sağ tıklayıp tüm masaüstlerine, yalnızca bir monitöre ya da kilit ekranına uygulayabilirsiniz. "Ayrıntılı…" penceresi monitörleri gerçek yerleşimleriyle gösterir ve doldurma biçimini (Doldur, Sığdır, Uzat, Ortala, Döşe) önizletir. Resmin bir kopyası `~/.local/share/wallpapers/arbor` klasörüne alınır. Ctrl+Z eski duvar kâğıdını geri getirir.
- **Sürücüler.** Bağlı olmayan diskler de listelenir, tek tıkla bağlanır. Çıkarılabilir diskler güvenle çıkarılabilir.
- **Gömülü terminal (F4).** Pencerenin altında gerçek, tam çalışan bir terminal: kendi kabuğunuz (fish, zsh, bash…) pty üzerinde çalışır; renkler, vim, htop, less, mc gibi tam ekran programlar, geri kaydırma (fare tekerleği, Shift+PgUp/PgDn), fareyle seçim (seçince panoya geçer, orta tık yapıştırır), Ctrl+Shift+C/V ve Ctrl +/− ile yazı boyutu desteklenir. Klasör görünümüyle iki yönlü eşlenir: Arbor'da klasör değiştirince terminal oraya `cd` yapar (kabuk komut beklerken), terminalde `cd` yazınca Arbor o klasöre geçer. Ayarları komut çalıştırabilen bir git deposuna otomatik girilmez. Konsole'da açmak için Shift+F4.
- Sekmeler (Ctrl+T, orta tık), Ctrl+teker ile simge boyutu, sürücülerin doluluk çubuğu.

Tüm kısayolların listesi uygulamanın içinde: **Ctrl+/**

## Hız

- **Anında açılış (hızlı başlatma).** `./install.sh --resident` ya da ana menüdeki "Hızlı başlatma" Arbor'u oturum açılışında arka planda hazır bekletir; pencereyi kapatmak onu gizler, sonraki `arbor yol` ya da "klasörde göster" isteği gizli pencereyi birkaç on milisaniyede gösterir. Tamamen çıkmak için Ctrl+Q. Bekleyen süreç yaklaşık 135 MB bellek tutar; gizliyken sürücü taraması durur. Kapalıyken pencereyi kapatmak Arbor'u eskisi gibi sonlandırır.
- **Çalışan Arbor'a Python açmadan iletim.** Kurulan `arbor` komutu (`launcher.sh`), çalışan bir Arbor varsa isteği D-Bus ile doğrudan ona yollar (~20 ms); yoksa Arbor'u normal başlatır.
- **Klasör listesi hemen görünür.** Dosya türleri (MIME, simge, tür adı) yalnızca ekrana gelen satırlar için hesaplanır; git durumu ayrı bir adımda gelir ve rozetler sonradan belirir; çok yavaş okunan klasörler (ağ, bulut) okunurken parça parça gösterilir; çok sayıda yeni dosya (arşiv açılırken) tek seferde eklenir.
- **Açılışta beklenen iş kalktı.** rclone sorguları ve sürücü taraması arka plana alındı; kurulumda QML derleme önbelleği (`--warmup`) önceden doldurulur.

- **Cam efektleri yalnızca gerektiğinde çalışır.** Hareketsiz duran cam levhalar (kenar çubuğu, başlık, önizleme) arka planı her karede yeniden yakalamaz; pencere etkin değilken ve levha görünmezken yakalama durur. Zayıf ekran kartlarında Ayarlar → Tasarım → Saydamlık → "Kapalı" bulanıklığı ve gölgeleri tümüyle kapatır.

## Erişilebilirlik

- Düğmeler, anahtarlar, sekmeler, menü öğeleri ve dosya listesi ekran okuyuculara (Orca) rolü, adı ve durumu ile bildirilir; simge düğmeleri ipucu metniyle adlandırılır.
- İletişim pencerelerinde Tab / Shift+Tab pencerenin içinde kalır, Esc vazgeçer, Enter odaktaki düğmeyi (açılışta birincil eylemi) çalıştırır; seçenek grupları sol/sağ okla değişir.
- Metin ve düğme renkleri üç temada WCAG AA karşıtlığını (4.5:1) sağlar; "Hareketleri azalt" sonsuz döngülü göstergeleri de durdurur.

## Geliştirme

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests   # tüm testler, ekransız
python3 -m unittest tests.test_design -v                           # tek modül
python3 tools/i18n_update.py                                       # yeni metinlerden sonra çeviri kataloğu
python3 tools/benchmark_perf.py                                    # 5000 dosyada model / açılış / kaydırma bütçesi
```

QML'de renk ve animasyon süresi doğrudan yazılmaz: renkler `qml/Theme.qml` belirteçlerinden, süreler `Theme.dur(...)` içinden gelir (`tests/test_design.py` bunu denetler). Testler GitHub Actions'ta her gönderimde çalışır (`.github/workflows/ci.yml`).

## Güvenlik

- İndirilen, arşivden çıkan ya da bir diskten/buluttan gelen `.desktop` kısayolları kendi adı ve simgesiyle görünmez; çift tıklayınca çalıştıracağı komut gösterilir ve onay istenir. Yalnızca uygulama menüsü klasörlerindeki ve masaüstünde sizin olan, çalıştırılabilir işaretli kısayollar doğrudan başlar.
- Git rozetleri için git, deponun komut çalıştırabilen ayarları (fsmonitor, kancalar, süzgeçler) kapalıyken çağrılır; depo kendi ayarlarında böyle bir şey taşıyorsa rozetler gösterilmez.
- Dosya adları her yerde düz metin olarak gösterilir (HTML olarak yorumlanmaz).
- Dosya seçme penceresinde uygulamanın önerdiği adlar seçilen klasörün dışına çıkamaz; var olan dosyaların üzerine yazmadan önce sorulur.
- ZIP oluştururken sembolik bağlantılar bağlantı olarak saklanır, hedefin içeriği arşive girmez. Açıldığında diskteki boş alanı aşacak arşivler açılmaz.
- Adlandırılmış borular (FIFO), aygıtlar ve soketler hiçbir yerde okunmaya çalışılmaz (küçük resim, önizleme, kısayol okuma, içerik araması); kopyalarken içerikleri değil kendileri yeniden oluşturulur, ZIP'e konmaz. Böyle bir dosya içeren klasör Arbor'u dondurmaz.
- Dosya adındaki yön değiştirme ve denetim karakterleri görünür işarete çevrilir ("‮fdp.exe" "exe.pdf" gibi görünmez); çok uzun adlar ortadan kısaltılır, gerçek uzantı her zaman görünür.
- Başka bir uygulamadan (ör. bir web sayfasından) gelen pano içeriği dosyaları taşıyacaksa ya da bulut/ağ klasörüne kopyalayacaksa önce sorulur.
- Sizin yazabildiğiniz klasörlerdeki Dolphin servis menüleri yalnızca çalıştırılabilir işaretliyse yüklenir.
- Resimler, PDF'ler ve videolar (küçük resim, hızlı bakış, önizleme, ölçüler) Arbor'un kendi sürecinde değil, bubblewrap ile yalıtılmış ayrı bir süreçte çözülür: ağı yoktur, ev klasörünüzü, D-Bus'ı ve ekranı göremez, iç içe ad alanı açamaz, bellek ve süre sınırlıdır. Çözücüye dosyanın yalnızca içeriği boruyla verilir. Kötü niyetli bir dosya resim kitaplıklarındaki bir hatayı tetiklese bile bu süreçten çıkamaz. bwrap kurulu değilse küçük resim üretilmez.
- Dönüştürücüler (LibreOffice, ImageMagick, ffmpeg, poppler) da bubblewrap içinde çalışır: ağ, ev klasörü ve D-Bus görünmez; araç girdiyi yalnızca açık bir tanıtıcı üzerinden görür ve tek yazabildiği yer boş bir çıktı klasörüdür. Oradan yalnızca beklenen adlı sıradan dosyalar alınır; boyutu, bellek, süre ve çıktı miktarı sınırlıdır. Başka bir klasördeki dosyayı gösteren bağlantılar ("rapor.docx → ~/.ssh/…") dönüştürülmez; 8K'dan büyük ya da 12 saatten uzun görünen videolar reddedilir.
- Parola korumalı bir bulut hesabı 15 dakika hiçbir sekmede açık değilse bağlantısı kendiliğinden kesilir.
- Bulut parolası rclone'a ortam değişkeniyle değil, yalnızca sizin okuyabildiğiniz ve iş bitince silinen geçici bir boruyla verilir.

## Diller

Arayüz Türkçe yazılmıştır (kaynak dil); İngilizce çevirisi hazırdır. Dil, Ayarlar → Dil'den seçilir ("Sistem dili" sistemin dilini izler; desteklenmiyorsa Türkçe kalır) ve pencere yeniden açılmadan değişir.

Yeni dil eklemek için:

```bash
tools/i18n_update.py de        # translations/arbor_de.ts oluşturur, kaynaktaki tüm metinleri içine alır
linguist6 translations/arbor_de.ts   # ya da .ts dosyasını elle düzenleyin
tools/i18n_update.py           # çevirileri .qm'e derler
```

QML'de metinler `qsTr("…")`, Python'da `tr("…%1…", değer)` / `trn("%n öğe", n)` ile yazılır; yeni metin eklenince `tools/i18n_update.py` çalıştırılır (`lupdate6` ve `lrelease6` gerekir: `qt6-tools`). Modül düzeyinde duran metinler `tr_noop("…")` ile işaretlenir, gösterileceği yerde `tr_dyn()` ile çevrilir. `./install.sh` çeviri dosyalarını da kurar.

## Testler

```bash
python3 -m unittest discover -s tests -v
```

Dönüştür özelliğinin her türü için çalışma testleri ve güvenlik denetiminde bulunan her açık için bir gerileme testi içerir. Hız çalışmasının testleri de burada: ertelenen dosya türünün eskisiyle birebir aynı olması, git'in listeyi geciktirmemesi, parça parça gösterim, toplu ekleme, hızlı başlatma akışı (gerçek QML penceresiyle), başlatıcının D-Bus iletimi (özel bir oturum veri yolunda) ve açılışta ana iş parçacığında dış program çalışmaması. Gerekli araç kurulu değilse ilgili test atlanır.

## Bilinen sınırlar

- KDE'nin kendi uygulamaları (Kate, Okular vb.) "Aç" penceresi için portal yerine KDE'nin kendi iletişim kutusunu kullanır. Arbor bu pencereyi yalnızca portal kullanan uygulamalarda (tarayıcılar, Flatpak, Electron) karşılar.
- Ağ konumları için `kio-fuse` paketi gereklidir (Plasma ile birlikte gelir).
- Bulut hesapları için `rclone` ve `fuse3` paketleri gereklidir. Bir bulut hesabı bağlıyken içindeki dosyalara oturumunuzdaki diğer uygulamalar da erişebilir (parola korumalıysa boşta 15 dakika sonra bağlantı kesilir).
- Küçük resimler, önizlemeler ve dönüştürme için `bubblewrap` gereklidir. Dönüştürme biçimleri kurulu araçlara (LibreOffice, ImageMagick, ffmpeg, poppler, Ghostscript) göre menüde görünür; HEIC için ImageMagick'in libheif desteğiyle kurulmuş olması gerekir.
- Arbor'un kullandığı programlardaki (Qt, rclone, git, bsdtar, poppler, ffmpeg) açıklar ancak sistem güncellemeleriyle kapanır.
