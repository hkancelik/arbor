# Eksikler listesi

Kod incelemesinde (2026-11-11) bulunan eksikler. Numaralar sabittir: bir maddeyi ele almak için
numarasını söylemek yeter ("12 numaralı eksiği düzelt"). Bir madde bitince durumu `[x]` yapılır ve
düzelten commit yanına yazılır; yeni bulunan eksik listenin sonuna yeni numarayla eklenir.

Satır numaraları kayabileceği için yerler işlev adıyla verilmiştir.

Not: `ops.py` sonradan modüllere ayrıldı. Aşağıda `backend/ops.py` denilen işlevlerin bir kısmı artık
`ops_jobs.py` (iş kuyruğu, `_job_info`), `ops_file.py` (kopyala/taşı/sil, çöp, toplu adlandırma),
`ops_archive.py` (sıkıştırma, arşiv açma) ve `ops_paths.py` (`file_info`, yol yardımcıları) içindedir;
işlev adıyla aranmalıdır.

İncelemenin kapsamı: `ops`, `model`, `undohist`/`undolog`, `sandbox`/`decoder`, `convert`, `cloud`, `apps`,
`gitinfo`, `picker`/`portal`, `terminal`, `places`, `providers`, `plasma`, `photoexif`, `trashkeeper`,
`install.sh`, `launcher.sh`. QML'e yalnızca nokta atışı bakıldı; `vt`, `glassfolder`, `fileicons`, `diskusage`,
`duplicates`, `archivelist`, `searchquery`, `wallpaper` ve benzerleri okunmadı.

## Orta öncelik

### 1. [x] `tar.zst` sıkıştırma Python 3.14 öncesinde çalışmıyor — `8a5d517`
- Yer: `backend/ops_archive.py`, `_do_compress`, `_tar_writer`.
- Yapılan: `tarfile` zstd'yi tanımıyorsa arşiv `zstd` aracına borulanıyor; araç da yoksa anlaşılır hata.
- Açık kalan: gerçek `zstd` aracıyla denenmedi (inceleme ortamında yoktu); `tests/test_ops_fixes.py`
  içindeki `test_real_tar_zst` araç varken çalışır.

### 2. [ ] Başka disklerdeki çöp görünmüyor, sayılmıyor, boşaltılamıyor
- Yer: `backend/ops.py` — `trash`, `emptyTrash`, `trashCount`, `restoreFromTrash`, `isTrash`;
  `backend/util.py` `TRASH_FILES`; `backend/trashkeeper.py`.
- Sorun: `trash()` Qt'nin `QFile.moveToTrash`'ini kullanıyor; Qt başka birimlerde dosyayı
  `<bağlama noktası>/.Trash-<uid>/files` altına atar (çalıştırılarak doğrulanmadı). Çöp görünümü, sayaç,
  boşaltma ve otomatik temizlik ise yalnızca `~/.local/share/Trash`'e bakıyor. USB'den ya da ikinci diskten
  silinen dosya yalnızca Ctrl+Z ile geri gelir.
- Öneri: bağlı birimlerin `.Trash-<uid>` ve `.Trash/<uid>` klasörlerini de listele, say ve boşalt;
  `restoreFromTrash` içinde göreli `Path=` değerini birim köküne göre çöz (`undohist._trash_original`
  bunu zaten yapıyor).

### 3. [ ] Arayüz iş parçacığında bloklayan çağrılar
- a) `backend/ops.py` `FileOps.info`: her resim seçiminde `DECODER.size` ve `photoexif.read` eşzamanlı
  çalışıyor (`qml/PreviewPane.qml`, `qml/QuickLook.qml` ve `_start` içindeki çakışma listesi çağırır).
  `Decoder._call` yalnızca boyut için dosyanın tamamını (256 MB'a kadar) boruya yazıyor ve kilidi küçük
  resim kuyruğuyla ortak; `photoexif._run_read` zaman aşımı 60 sn.
  Öneri: boyut ve EXIF'i arka planda hesaplayıp `infoChanged` ile bildir.
- b) `FileOps._job_info` ve `backend/convertjobs.py` `Converter._job_info`: her ilerleme sinyalinde
  `self.info(klasör)` ile kaynak ve hedef klasörde `os.listdir` yapılıyor, oysa yalnızca simge gerekiyor.
  Öneri: doğrudan `special_icon(klasör)`.
- c) `backend/cloud.py`: `unmount`, `touch`, `unlock`, `refresh`, `_delete_remote` alt süreçleri eşzamanlı;
  `fusermount -u` çağrılarında zaman aşımı yok.

### 4. [x] Terminale büyük yapıştırma sessizce kesiliyor — `8a5d517`
- Yer: `backend/terminal.py`, `Terminal._send`, `_flush`, `_drop_out`.
- Yapılan: pty'ye sığmayan veri kuyrukta bekliyor, yazma bildirimiyle gönderiliyor; 8 MB'ı aşan metin
  bildirimle reddediliyor (`OUT_LIMIT`).

### 5. [x] Toplu yeniden adlandırma yarıda kalınca tutarsız durum — `8a5d517`
- Yer: `backend/ops_file.py` `rename_in_two_phases`, `batch_names`; `backend/ops.py` `FileOps.batchRename`.
- Yapılan: hata olursa hedefe ulaşmış adlar da geri alınıyor (iki aşamalı geri dönüş); önizlemeden sonra
  beliren hedefin üzerine yazılmıyor; geçersiz değiştirme deseni (`\1`) satır hatası olarak bildiriliyor.

### 6. [ ] Büyütülmüş `.desktop` dosyası güven uyarısını atlayabilir
- Yer: `backend/ops.py` `FileOps.openFile`; `backend/apps.py` `desktop_entry` (256 KB sınırı).
- Sorun: 256 KB'ı aşan ya da ayrıştırılamayan kısayolda `desktop_entry` `None` döner, dosya
  `_open_default` ile sistemin açıcısına gider. KIO'nun çalıştırma izni olan kısayolu sormadan başlattığı
  varsayılıyor (doğrulanmadı).
- Öneri: `.desktop` uzantılı ya da `application/x-desktop` türündeki dosya ayrıştırılamıyorsa güvenilmeyen
  say: çalıştırma, metin düzenleyicide açmayı öner ya da reddet.

### 7. [x] Ad araması az sonuçta tarama bitene dek boş kalıyor — `8a5d517`
- Yer: `backend/model.py`, `_Searcher._run_name`.
- Yapılan: `_run_filtered`'daki gibi süre tabanlı (150 ms) gönderim eklendi.

### 8. [ ] `install.sh --default` eksikleri
- a) `portal.py` `dbus-python` ve PyGObject (`gi`) ister; kurulum bunları denetlemiyor. Yoksa
  `FileChooser=arbor;kde` ayarı yüzünden tarayıcıların dosya pencereleri bozulur. Öneri: yoksa portalı
  kurma ve uyar.
- b) `xdg-mime default arbor.desktop inode/directory` satırında `|| true` yok; `set -e` altında betik
  yarıda kesilir.
- c) Kullanıcının mevcut `~/.config/xdg-desktop-portal/kde-portals.conf` dosyası yedeksiz eziliyor,
  `--uninstall` içinde "arbor" geçiyorsa siliniyor.
- d) Yalnızca ilk argüman işleniyor (`--default --resident` birlikte verilemez); `--uninstall` her zaman
  Dolphin'i varsayılan yapıyor.

## Düşük öncelik

### 9. [ ] Çeviri eksikleri
- a) `backend/model.py` `time_group`: `"Bu ay"` `tr()` içinde değil.
- b) `backend/places.py` `_standard_raw`: standart klasör adları (`label`) `tr_dyn`'siz veriliyor;
  `qml/Sidebar.qml` `PlaceRow` adı olduğu gibi gösteriyor.
- c) `backend/picker.py` `start_folder`: İndirilenler klasörü `tr("İndirilenler")` ile aranıyor; XDG
  indirme klasörü (`util.SPECIAL_DIRS` / `QStandardPaths`) kullanılmalı.
- d) `backend/photoexif.py` `search_places`, `reverse_place`: `accept-language` sabit `tr`.

### 10. [x] `RISKY_KEY` içinde hiç eşleşmeyen dallar — `abe0be4`
- Yer: `backend/gitinfo.py`, `RISKY_KEY`.
- Sorun: `sendemail\.`, `credential\.`, `uploadpack\.`, `receive\.` dallarından sonra doğrudan `=`
  beklendiği için `credential.helper=…` gibi anahtarlar eşleşmiyor (denendi).
- Yapılan: süzgeç düzeltildi, `tests/test_gitinfo.py` eklendi (birleştirmeden sonra dört anahtar da eşleşiyor).

### 11. [ ] Yapıştırma onayı panoyu yeniden okuyor
- Yer: `backend/ops.py` `paste`, `pasteConfirmed`; `qml/Main.qml`.
- Sorun: onay penceresinde gösterilen yollar yerine onay anındaki pano kullanılıyor; arada pano değişebilir.
- Öneri: onaylanan yolları ve kes/kopyala bilgisini sakla, `pasteConfirmed` onları kullansın.

### 12. [ ] Çok öğeli arşivden çıkan klasör `0700` izinle kalıyor
- Yer: `backend/ops.py`, `_Job._do_extract` (`tempfile.mkdtemp` → `os.rename(tmp, final)`).
- Öneri: yeniden adlandırmadan önce `0o777 & ~umask` uygula (gezme önbelleği hariç).

### 13. [ ] Toplu adlandırmayı geri alma yarıda kalırsa geçici adlar kalıyor
- Yer: `backend/undohist.py`, `UndoHistory._run`, `t == "batch"` dalı.
- Sorun: hata olursa dosyalar `.arbor-ad-geri-N` adıyla kalır; geçici adda süreç kimliği yok, var olan bir
  dosyanın üzerine yazabilir.
- Öneri: `FileOps.batchRename`'deki iki aşamalı geri dönüşün aynısı.

### 14. [ ] Geçersiz EXIF tarihi yakalanmıyor
- Yer: `backend/photoexif.py` `date_commands` (`strptime`); `backend/ops.py` `_exif_job.work`.
- Sorun: `2020:00:00 00:00:00` gibi bir değer `ValueError` fırlatır; işçi iş parçacığı ölür, `_exifDone`
  hiç gelmez, "Yazılıyor…" sonuçsuz kalır.
- Ek: yedek alınamazsa değişiklik yine de yazılıyor (geri alınamaz); `_replace` sembolik bağı sıradan
  dosyayla değiştiriyor.

### 15. [ ] Kurulum yolu boşluk içerirse rclone parola yardımcısı çalışmayabilir
- Yer: `backend/cloud.py`, `Cloud._cmd` (`--password-command PASS_HELPER`).
- Durum: rclone'un değeri boşluktan böldüğü varsayılıyor, doğrulanmadı.

### 16. [ ] Gömülü alan kodları genişletilmiyor
- Yer: `backend/apps.py`, `build_command`.
- Sorun: yalnızca tek başına duran `%f`/`%u` genişler; `--file=%f` ya da `sh -c "… %f"` olduğu gibi kalır.
  Bazı uygulamalar ve Dolphin servis menüleri (`backend/plasma.py` `runServiceAction`) çalışmaz.

### 17. [ ] `preexec_fn` içinde `import resource`
- Yer: `backend/sandbox.py` `_limits`, `_decoder_limits`; `backend/convert.py` `_limits`.
- Sorun: çok iş parçacıklı süreçte çatallanma ile çalıştırma arasında içe aktarma risklidir.
- Öneri: `resource`'u modül başında içe aktar.

### 18. [ ] README ile kod uyuşmuyor (masaüstü kısayolları)
- README "masaüstünde sizin olan, çalıştırılabilir işaretli kısayollar doğrudan başlar" diyor;
  `backend/apps.py` `_trusted_dirs`/`is_trusted_desktop` yalnızca uygulama klasörlerine, autostart'a ve
  onaylanmış özete güveniyor. README düzeltilmeli (kod daha sıkı ve doğru olan).

## Testler ve proje düzeni

### 19. [ ] Çekirdek dosya işlemleri için test yok
- `backend/ops.py`: `_do_copy`, `_do_move`, `_merge_move`, `_target` (çakışma kararları), `_do_extract`,
  `_do_delete`, `trash`/`restoreFromTrash` için test yok; veri kaybı riski en yüksek kod bu.
- Durum: `undohist`, `apps`, `gitinfo`, `decoder`, `wallpaper` için testler eklendi (`639c1b3`); kopyalama/taşıma/
  arşiv açma için hâlâ ayrı test dosyası yok.

### 20. [ ] Araç yokken testler atlanmak yerine düşüyor
- `bwrap` yokken: `tests/test_foldercontent.py` (4 test), `tests/test_motion.py::test_quicklook_real_thumb`.
- `lupdate6` yokken: `tests/test_i18n.py::test_every_source_message_is_in_each_catalog_and_translated`.

### 21. [x] `tests/test_undolog.py::test_replaced_file_same_size_is_changed` kırılgan — `639c1b3`
- Yapılan: eski dosya silinmek yerine kenara alınıyor; inode yeniden kullanılamıyor.

### 22. [ ] Proje dosyaları eksik
- `pyproject.toml` ve CI (`.github/workflows/ci.yml`) eklendi (`a8d1b77`). Açık kalan: lisans dosyası yok.

### 23. [x] `FileOps` tek sınıfta 1800 satır — `b2878b2`
- Yapılan: `ops.py` cephe olarak kaldı (877 satır); iş `ops_jobs`, `ops_file`, `ops_archive`, `ops_paths` modüllerinde.
