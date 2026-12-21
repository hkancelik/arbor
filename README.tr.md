<div align="center">

<img src="icons/arbor-256.png" alt="Arbor logosu" width="128">

# Arbor

**KDE Plasma için hızlı, cam tasarımlı dosya yöneticisi.** Python, PySide6 ve Qt Quick ile yazılmıştır; katmanlı cam klasör önizlemeleri, yalıtılmış Hızlı Bakış, gömülü PTY terminal, bulut hesapları ve iPhone/MTP aygıt desteği sunar.

[English](README.md) · **Türkçe**

[![CI](https://github.com/hkancelik/arbor/actions/workflows/ci.yml/badge.svg)](https://github.com/hkancelik/arbor/actions/workflows/ci.yml)
![Plasma 6](https://img.shields.io/badge/KDE%20Plasma-6%20·%20Wayland-1d99f3)
![License](https://img.shields.io/badge/license-GPL--3.0-blue)

<img src="docs/screenshots/hero.png" alt="Arbor ana penceresi: Grafit cam teması, katmanlı klasör önizlemeleri, git rozetleri ve ayrıntı paneli" width="760">

</div>

---

## Öne çıkanlar

- **Cam Tasarım Dili.** Üç tema (*Grafit*, *Süt* ve Plasma vurgu rengini izleyen *Renkli cam*), hareketsizken arka plan yakalamayı durduran akıllı önbellek ve zayıf ekran kartları için saydamlık kapatma seçeneği.
- **Masaüstünde ve Sistemde Cam Klasörler.** İsteğe bağlı olarak (`Ayarlar → Cam`) Plasma masaüstünde ve sistem pencerelerinde de Arbor'un katmanlı cam klasör simgelerini gösterir.
- **Yazınca Süzme ve İçerikte Arama.** Klasördeyken yazmaya başlamanız yeter; `Enter` tüm alt klasörlerde arar, `Shift+Enter` ise `ripgrep` ile dosya içeriklerinde arama yapar (Türkçe `i/ı/İ/I` eşdeğerliğiyle).
- **Komut Paleti (`Ctrl+K`).** Sabitlenen ve son gidilen klasörlere, alt klasörlere ve komutlara bulanık aramayla ulaşılır; `/` veya `~` ile yol tamamlama yapar.

<p align="center">
  <img src="docs/screenshots/palette.png" alt="Arbor Komut Paleti" width="680">
</p>

- **Yalıtılmış Hızlı Bakış (`Boşluk`).** Resim, PDF (sayfa gezintisi ve numaraya atlama), video (kare şeridiyle zaman çizelgesi), arşiv ve sözdizimi renklendirmeli metin/kod dosyaları için büyük cam önizleme.
- **Bölünmüş Görünüm (`F3`) ve Sekmeler (`Ctrl+T`).** Bölmeler arasında sürükle-bırak yapabilir veya sağ tıkla diğer bölmeye kopyalayıp taşıyabilirsiniz.

<p align="center">
  <img src="docs/screenshots/quicklook.png" alt="Sözdizimi renklendirmeli Python kodu için Hızlı Bakış" width="680"><br>
  <img src="docs/screenshots/split.png" alt="Yan yana iki bölmeli görünüm" width="680">
</p>

- **Gömülü PTY Terminal (`F4`).** Kendi kabuğunuzla (`fish`, `zsh`, `bash`, `vim`, `htop`) tam çalışan terminal; klasör görünümüyle iki yönlü `cd` eşlemesi yapar. `Shift+F4` Konsole'da açar.

<p align="center">
  <img src="docs/screenshots/terminal.png" alt="Aktif klasörle eşlenen gömülü PTY terminal" width="680">
</p>

- **Kalıcı Geri Alma (`Ctrl+Z`).** Çöpe taşıma, taşıma, kopyalama, adlandırma, yeni klasör ve duvar kâğıdı değişiklikleri geri alınabilir; geçmiş `~/.local/state/arbor/undo.json` içinde saklanır (son 100 işlem, 30 gün).
- **Bulut Hesapları ve Ağ Konumları.** Google Drive, OneDrive, Dropbox, pCloud, Box ve Yandex Disk (`rclone`, tarayıcıda OAuth, isteğe bağlı parolalı koruma ve 15 dk boşta kalınca otomatik kilit) ile SFTP/SMB/FTP/WebDAV (`kio-fuse`) desteği.
- **Sürücüler, iPhone (AFC) ve MTP.** Disk bağlama/çıkarma, birim etiketi değiştirme ve biçimlendirme; iPhone ve MTP aygıtlarına doğrudan erişim.
- **Yerleşik Araçlar.**
  - **Dönüştür:** Belgeler (LibreOffice), PDF (`poppler`), resimler (ImageMagick / `ffmpeg`), ses/video dönüşümleri, PDF/video küçültme ve PDF birleştirme.
  - **Kopya Dosya Bulucu:** Üç aşamalı `blake2b` taraması (boyut → ilk/son 64 KB → tam özet), tek onayla çöpe taşıma ve `Ctrl+Z` ile geri alma.
  - **Toplu Yeniden Adlandırma (`F2`):** Kalıp (`Tatil {n}`), düzenli ifade ile bul-değiştir ve canlı çakışma önizlemesi.
  - **Arşivler ve Dosya Seçici Portalı:** `zip`, `tar.gz/zst/xz`, `rar`, `7z`, `iso` desteği ve `--default` ile tarayıcılar için `xdg-desktop-portal` dosya seçicisi.
  - **Git Rozetleri, Renkli Etiketler ve Dolphin Servis Menüleri.**

Tüm kısayollar uygulamanın içinde: **`Ctrl+/`**

---

## Kurulum

```bash
git clone https://github.com/hkancelik/arbor.git
cd arbor
./install.sh            # ~/.local altına kur
./install.sh --default    # kur ve varsayılan dosya yöneticisi yap
./install.sh --resident   # oturum açılışında arka planda hazır beklet
./install.sh --uninstall  # kaldır ve Dolphin'i geri yükle
```

Doğrudan kaynaktan çalıştırmak için:

```bash
python3 main.py [klasör]
```

---

## Güvenlik

- Resim, PDF ve video çözücüleri ile tüm dönüştürücüler `bubblewrap` içinde ağ, ev klasörü, D-Bus ve ekran erişimi olmadan, bellek ve süre sınırıyla çalışır.
- Güvenilmeyen `.desktop` kısayolları çalıştırılmadan önce komutu gösterip onay ister.
- Git durumu okunurken kancalar, `fsmonitor` ve süzgeçler kapalı tutulur.
- Borular (FIFO), aygıtlar ve soketler hiçbir yerde okunmaya çalışılmaz; dosya adlarındaki yön değiştirme karakterleri görünür kılınır.

---

## Geliştirme ve Testler

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests   # tüm testler (950+ test)
python3 tools/benchmark_perf.py                                    # 5000 dosya performans testi
python3 tools/i18n_update.py                                       # çevirileri güncelle ve derle
```

Katkı kuralları için [CONTRIBUTING.md](CONTRIBUTING.md) dosyasına bakın.

## Lisans

[GPL-3.0](LICENSE)
