# Pusula

KDE Plasma için yazılmış dosya yöneticisi (Python, PySide6, Qt Quick). Plasma'nın renk şemasını, vurgu rengini ve simge temasını kullanır.

## Çalıştırma

```bash
python3 main.py [klasör]
```

Kurulum (`~/.local` içine, root gerekmez):

```bash
./install.sh            # kur
./install.sh --default  # kur ve klasörleri Pusula ile açtır
./install.sh --uninstall
```

## Dolphin'den farkları

- **Sade arayüz.** Üstte klasör adı büyük yazılır, yol kırıntısı küçük kalır. Klasör adına tıklayınca yol yazılabilir hâle gelir (Tab ile tamamlar). `›` işaretine tıklayınca o klasörün alt klasörleri listelenir.
- **Yazınca süzer.** Klasördeyken yazmaya başlamanız yeter, liste anında daralır. Enter'a basarsanız arama tüm alt klasörlere iner.
- **Komut paleti (Ctrl+K).** Sabitlenen ve son gidilen klasörlere, alt klasörlere ve komutlara bulanık aramayla ulaşılır. `/` ya da `~` ile başlarsanız yol tamamlama yapar.
- **Hızlı bakış (Boşluk).** Resim, PDF, video ve metin dosyaları büyük önizlemede açılır, oklarla sonraki dosyaya geçilir.
- **Bölünmüş görünüm (F3).** Yan yana iki bölme açılır; aralarında sürükleyebilir ya da sağ tıkla "Diğer bölmeye kopyala/taşı" kullanabilirsiniz.
- **Ayrıntı paneli (F11).** Seçilen öğenin önizlemesini, ölçülerini ve izinlerini gösterir, metin dosyalarının başını da görüntüler. Klasör seçildiğinde toplam boyutu arka planda hesaplar.
- **Her işlem geri alınabilir.** Çöpe taşıma, taşıma, kopyalama, yeniden adlandırma ve yeni klasör işlemleri Ctrl+Z ile ya da bildirimdeki "Geri al" ile geri alınır.
- **Yerinde adlandırma.** Yeni klasör oluşturulduğu anda adı düzenlenebilir hâlde gelir. F2'ye basıldığında dosya uzantısı seçimin dışında kalır.
- **Kement seçimi**, Ctrl/Shift ile çoklu seçim, sürükle-bırak: aynı diskte taşır, Ctrl basılıyken kopyalar. Bir klasörü kenar çubuğuna bırakmak onu sabitler, bir dosyayı Çöp'e bırakmak çöpe atar.
- **Küçük resimler**, Dolphin'in kullandığı freedesktop önbelleğini (`~/.cache/thumbnails`) paylaşır, yani Dolphin'de zaten oluşmuş küçük resimler anında görünür.
- **Ad çakışması penceresi.** Hedefte aynı adlı öğe varsa iki sürümü boyut ve tarihle yan yana gösterir: Değiştir (eskisi çöpe gider), İkisini de tut, Atla; klasörlerde Birleştir. "Kalana da uygula" ile tek seferde karar verilir.
- **"Klasörde göster" desteği.** `--default` ile kurulduğunda tarayıcı gibi uygulamaların "klasörde göster" istekleri (`org.freedesktop.FileManager1`) Pusula'yı açar. Pusula açıkken yeni bir `pusula yol` çağrısı ikinci pencere açmaz, yolu açık pencerede yeni sekmede gösterir.
- **Uygulama kısayolları.** Masaüstündeki `.desktop` dosyaları uygulamanın kendi adı ve simgesiyle görünür, çift tıklayınca uygulama başlar.
- **Tarayıcıların dosya seçme penceresi.** `--default` ile kurulduğunda tarayıcı, Flatpak ve Electron uygulamalarının "dosya seç / farklı kaydet" pencereleri (xdg-desktop-portal) Pusula ile açılır. Dosya türü süzgeci, kaydederken uzantıyı süzgece göre değiştirme ve üzerine yazma onayı içerir.
- **Arşivler.** Sağ tık → Sıkıştır: ZIP, tar.gz, tar.zst, tar.xz. "Buraya aç" zip, tar.*, rar, 7z ve iso açar. Arşivde tek bir kök klasör varsa doğrudan o klasör çıkar, yoksa arşiv adında bir klasör oluşur. Eski Windows zip'lerindeki Türkçe adlar düzgün çözülür.
- **Dönüştür.** Sağ tık → Dönüştür: Word, Excel, PowerPoint ve OpenDocument belgeleri birbirine ve PDF'e; PDF metne, Word'e ya da sayfa sayfa resme; resimler PNG, JPEG, WebP, AVIF, BMP ve PDF arasında (GIF ve AVIF gibi ImageMagick'in açamadığı biçimler ffmpeg ile); ses ve video MP3, M4A, Ogg, Opus, FLAC, WAV, MP4, MKV, WebM, MOV ve hareketli GIF arasında. Ayrıca PDF küçültme, videoyu 720p'ye küçültme, seçili resimleri ya da PDF'leri ad sırasıyla tek PDF'te birleştirme. "Ayarlarla dönüştür…" boyut, kalite, PDF sayfa aralığı ve hedef klasör (bölünmüş görünümde diğer bölme) seçtirir. Dönüşümler kopyalama/taşıma kuyruğundan ayrı, kendi ilerleme kartında, sırayla, düşük öncelikle ve çekirdeklerin en çok yarısıyla çalışır; Ctrl+Z oluşanları geri alır.
- **Toplu yeniden adlandırma.** Birden çok öğe seçip F2'ye basın. `Tatil {n}` gibi bir kalıp ya da bul-değiştir (isteğe bağlı düzenli ifadeyle) kullanılır; büyük/küçük harf dönüştürülebilir. Canlı önizleme çakışmaları işaretler, Ctrl+Z hepsini geri alır.
- **İçerikte arama.** Arama kutusunda Shift+Enter ile dosya içeriklerinde arar (ripgrep). Sonuçlarda eşleşen satır görünür. Aramalar Türkçe i/ı/İ/I harflerini eşdeğer sayar.
- **Git.** Git deposundaki dosyalarda değişti, yeni, hazırlandı ve çakışma rozetleri görünür; yok sayılan dosyalar soluk gösterilir. Başlıkta dal adı yer alır.
- **Renkli etiketler.** Sağ tık → Etiketler. Etiketler Dolphin'le aynı yerde (`user.xdg.tags`) saklanır. Kenar çubuğundaki bir etikete tıklamak o etiketi taşıyan dosyaları bulur.
- **Ağ konumları.** SFTP, SMB, FTP ve WebDAV adresleri kenar çubuğuna kaydedilir ya da yol çubuğuna yazılır. Bağlantı KIO-FUSE ile kurulur, parola Plasma'nın kendi penceresinde sorulur.
- **Bulut hesapları.** Kenar çubuğundaki "Bulut hesabı ekle" ile Google Drive, OneDrive, Dropbox, pCloud, Box ve Yandex Disk bağlanır. Oturum tarayıcıda açılır, parola Pusula'ya gelmez. Hesaba tıklayınca rclone ile bağlanır; dosyalar açıldıkça indirilir ve önbellekte tutulur. Bağlantı Pusula kapansa da sürer, sağ tıkla kesilir. S3, MEGA, WebDAV gibi diğer servisler için `rclone config` Konsole'da açılır. Hesaplar isteğe bağlı olarak parolayla korunur (sağ tık → Parolayla koru): erişim anahtarları diskte şifreli durur, parola Pusula açılırken değil yalnızca bir bulut hesabına girerken sorulur ve Pusula kapanınca bağlantılar kesilir.
- **Dolphin servis menüleri.** `kio/servicemenus` klasörlerindeki eklentiler (ör. "Disk kullanımını görüntüle", "Konsole'da çalıştır") sağ tık menüsünde görünür. Dolphin'deki kurallar geçerlidir: dosya türü, seçili öğe sayısı, alt menü; kullanıcı klasöründeki menüler çalıştırılabilir olmalıdır.
- **Telefona gönder.** Sağ tık → Telefona gönder, seçili dosyaları KDE Connect ile eşleşmiş aygıta yollar.
- **Duvar kâğıdı yap.** Bir resme sağ tıklayıp tüm masaüstlerine, yalnızca bir monitöre ya da kilit ekranına uygulayabilirsiniz. "Ayrıntılı…" penceresi monitörleri gerçek yerleşimleriyle gösterir ve doldurma biçimini (Doldur, Sığdır, Uzat, Ortala, Döşe) önizletir. Resmin bir kopyası `~/.local/share/wallpapers/pusula` klasörüne alınır. Ctrl+Z eski duvar kâğıdını geri getirir.
- **Sürücüler.** Bağlı olmayan diskler de listelenir, tek tıkla bağlanır. Çıkarılabilir diskler güvenle çıkarılabilir.
- **Komut paneli (F4).** Bulunduğunuz klasörde komut çalıştırır; `cd` yazmak görünümü de değiştirir. vim, htop gibi tam ekran programlar Konsole'da açılır (Shift+F4).
- Sekmeler (Ctrl+T, orta tık), Ctrl+teker ile simge boyutu, sürücülerin doluluk çubuğu.

Tüm kısayolların listesi uygulamanın içinde: **Ctrl+/**

## Güvenlik

- İndirilen, arşivden çıkan ya da bir diskten/buluttan gelen `.desktop` kısayolları kendi adı ve simgesiyle görünmez; çift tıklayınca çalıştıracağı komut gösterilir ve onay istenir. Yalnızca uygulama menüsü klasörlerindeki ve masaüstünde sizin olan, çalıştırılabilir işaretli kısayollar doğrudan başlar.
- Git rozetleri için git, deponun komut çalıştırabilen ayarları (fsmonitor, kancalar, süzgeçler) kapalıyken çağrılır; depo kendi ayarlarında böyle bir şey taşıyorsa rozetler gösterilmez.
- Dosya adları her yerde düz metin olarak gösterilir (HTML olarak yorumlanmaz).
- Dosya seçme penceresinde uygulamanın önerdiği adlar seçilen klasörün dışına çıkamaz; var olan dosyaların üzerine yazmadan önce sorulur.
- ZIP oluştururken sembolik bağlantılar bağlantı olarak saklanır, hedefin içeriği arşive girmez. Açıldığında diskteki boş alanı aşacak arşivler açılmaz.
- Adlandırılmış borular (FIFO), aygıtlar ve soketler hiçbir yerde okunmaya çalışılmaz (küçük resim, önizleme, kısayol okuma, içerik araması); kopyalarken içerikleri değil kendileri yeniden oluşturulur, ZIP'e konmaz. Böyle bir dosya içeren klasör Pusula'yı dondurmaz.
- Dosya adındaki yön değiştirme ve denetim karakterleri görünür işarete çevrilir ("‮fdp.exe" "exe.pdf" gibi görünmez); çok uzun adlar ortadan kısaltılır, gerçek uzantı her zaman görünür.
- Başka bir uygulamadan (ör. bir web sayfasından) gelen pano içeriği dosyaları taşıyacaksa ya da bulut/ağ klasörüne kopyalayacaksa önce sorulur.
- Sizin yazabildiğiniz klasörlerdeki Dolphin servis menüleri yalnızca çalıştırılabilir işaretliyse yüklenir.
- Resimler, PDF'ler ve videolar (küçük resim, hızlı bakış, önizleme, ölçüler) Pusula'nın kendi sürecinde değil, bubblewrap ile yalıtılmış ayrı bir süreçte çözülür: ağı yoktur, ev klasörünüzü, D-Bus'ı ve ekranı göremez, iç içe ad alanı açamaz, bellek ve süre sınırlıdır. Çözücüye dosyanın yalnızca içeriği boruyla verilir. Kötü niyetli bir dosya resim kitaplıklarındaki bir hatayı tetiklese bile bu süreçten çıkamaz. bwrap kurulu değilse küçük resim üretilmez.
- Dönüştürücüler (LibreOffice, ImageMagick, ffmpeg, poppler) da bubblewrap içinde çalışır: ağ, ev klasörü ve D-Bus görünmez; araç girdiyi yalnızca açık bir tanıtıcı üzerinden görür ve tek yazabildiği yer boş bir çıktı klasörüdür. Oradan yalnızca beklenen adlı sıradan dosyalar alınır; boyutu, bellek, süre ve çıktı miktarı sınırlıdır. Başka bir klasördeki dosyayı gösteren bağlantılar ("rapor.docx → ~/.ssh/…") dönüştürülmez; 8K'dan büyük ya da 12 saatten uzun görünen videolar reddedilir.
- Parola korumalı bir bulut hesabı 15 dakika hiçbir sekmede açık değilse bağlantısı kendiliğinden kesilir.
- Bulut parolası rclone'a ortam değişkeniyle değil, yalnızca sizin okuyabildiğiniz ve iş bitince silinen geçici bir boruyla verilir.

## Testler

```bash
python3 -m unittest discover -s tests -v
```

Dönüştür özelliğinin her türü için çalışma testleri ve güvenlik denetiminde bulunan her açık için bir gerileme testi içerir. Gerekli araç kurulu değilse ilgili test atlanır.

## Bilinen sınırlar

- Komut paneli tam bir terminal değildir: renk ve imleç denetimi yoktur, tam ekran programlar Konsole'da açılır.
- KDE'nin kendi uygulamaları (Kate, Okular vb.) "Aç" penceresi için portal yerine KDE'nin kendi iletişim kutusunu kullanır. Pusula bu pencereyi yalnızca portal kullanan uygulamalarda (tarayıcılar, Flatpak, Electron) karşılar.
- Ağ konumları için `kio-fuse` paketi gereklidir (Plasma ile birlikte gelir).
- Bulut hesapları için `rclone` ve `fuse3` paketleri gereklidir. Bir bulut hesabı bağlıyken içindeki dosyalara oturumunuzdaki diğer uygulamalar da erişebilir (parola korumalıysa boşta 15 dakika sonra bağlantı kesilir).
- Küçük resimler, önizlemeler ve dönüştürme için `bubblewrap` gereklidir. Dönüştürme biçimleri kurulu araçlara (LibreOffice, ImageMagick, ffmpeg, poppler, Ghostscript) göre menüde görünür; HEIC için ImageMagick'in libheif desteğiyle kurulmuş olması gerekir.
- Pusula'nın kullandığı programlardaki (Qt, rclone, git, bsdtar, poppler, ffmpeg) açıklar ancak sistem güncellemeleriyle kapanır.
