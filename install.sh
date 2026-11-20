#!/usr/bin/env bash
# Arbor'u kullanıcı dizinine kurar (root gerekmez).
#   ./install.sh              kur
#   ./install.sh --default    kur ve klasörler için varsayılan dosya yöneticisi yap
#   ./install.sh --resident   kur ve Arbor'u oturum açılışında arka planda hazır beklet (anında açılış)
#   ./install.sh --uninstall  kaldır (Dolphin'i yeniden varsayılan yapar)
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${XDG_DATA_HOME:-$HOME/.local/share}/arbor"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
BIN="$HOME/.local/bin"
DBUS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/dbus-1/services"
DBUS_FILE="$DBUS_DIR/org.freedesktop.FileManager1.service"
PORTAL_DBUS="$DBUS_DIR/org.freedesktop.impl.portal.desktop.arbor.service"
PORTAL_FILE="${XDG_DATA_HOME:-$HOME/.local/share}/xdg-desktop-portal/portals/arbor.portal"
PORTAL_CONF="${XDG_CONFIG_HOME:-$HOME/.config}/xdg-desktop-portal/kde-portals.conf"
AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/arbor-resident.desktop"

reload_dbus() {
    busctl --user call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus ReloadConfig >/dev/null 2>&1 || true
}

THUMBNAILER="${XDG_DATA_HOME:-$HOME/.local/share}/thumbnailers/arbor-folder.thumbnailer"

if [[ "${1:-}" == "--uninstall" ]]; then
    # masaüstü/sistem klasörleri açıksa önceki simge temasına ve masaüstü önizlemesine dön
    if [[ -f "$DEST/backend/systemfolders.py" ]]; then
        QT_QPA_PLATFORM=offscreen python3 -c 'import sys; sys.path.insert(0, sys.argv[1])
from PySide6.QtGui import QGuiApplication
app = QGuiApplication([])
from backend.systemfolders import restore
restore()' "$DEST" 2>/dev/null || true
    fi
    rm -f "$THUMBNAILER"
    rm -rf "$DEST" "$APPS/arbor.desktop" "$BIN/arbor" "$DBUS_FILE" "$PORTAL_DBUS" "$PORTAL_FILE" "$AUTOSTART" \
        "${XDG_DATA_HOME:-$HOME/.local/share}"/icons/hicolor/*/apps/arbor.png
    if [[ -f "$PORTAL_CONF" ]] && grep -q "arbor" "$PORTAL_CONF"; then rm -f "$PORTAL_CONF"; fi
    reload_dbus
    systemctl --user restart xdg-desktop-portal.service 2>/dev/null || true
    xdg-mime default org.kde.dolphin.desktop inode/directory 2>/dev/null || true
    echo "Arbor kaldırıldı."
    exit 0
fi

python3 -c "import PySide6" 2>/dev/null || { echo "PySide6 gerekli: sudo pacman -S pyside6"; exit 1; }
command -v bwrap >/dev/null || echo "Uyarı: bubblewrap kurulu değil. Güvenlik için küçük resimler ve önizlemeler kapalı kalacak (sudo pacman -S bubblewrap)."
command -v exiv2 >/dev/null || echo "Uyarı: exiv2 kurulu değil; fotoğraf konumu/çekim bilgisi gösterilmez (sudo pacman -S exiv2)."

mkdir -p "$DEST" "$APPS" "$BIN"
rm -rf "$DEST/backend" "$DEST/qml" "$DEST/translations"
rm -rf "$DEST/icons"
cp -r "$SRC/main.py" "$SRC/portal.py" "$SRC/deskthumb.py" "$SRC/backend" "$SRC/qml" "$SRC/icons" "$DEST/"
# çeviriler: .ts kaynaklarından .qm üretilir (lrelease6 qt6-tools ile gelir); yoksa arayüz Türkçe kalır
mkdir -p "$DEST/translations"
if command -v lrelease6 >/dev/null; then
    for ts in "$SRC"/translations/arbor_*.ts; do
        [[ -f "$ts" ]] && lrelease6 -silent "$ts" -qm "$DEST/translations/$(basename "${ts%.ts}").qm"
    done
else
    echo "Uyarı: lrelease6 kurulu değil; arayüz yalnızca Türkçe olacak (sudo pacman -S qt6-tools)."
fi
for size in 512 256 128 64 48 32; do
    ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/${size}x${size}/apps"
    mkdir -p "$ICON_DIR"
    cp "$SRC/icons/arbor-$size.png" "$ICON_DIR/arbor.png"
done
# eski bir simge önbelleği yeni simgeyi gölgelemesin
HICOLOR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor"
if [[ -f "$HICOLOR/icon-theme.cache" ]] && command -v gtk-update-icon-cache >/dev/null; then
    gtk-update-icon-cache -f -t "$HICOLOR" >/dev/null 2>&1 || true
fi
find "$DEST" -name __pycache__ -type d -prune -exec rm -rf {} +

# masaüstü klasör önizlemesi (Ayarlar → Cam'daki anahtar açıkken Plasma kullanır). Dosya yalnız değişince yazılır:
# zamanı değişirse Arbor plasmashell'in onu yeniden okuması için masaüstünü bir kez yeniden başlatır.
mkdir -p "$(dirname "$THUMBNAILER")"
THUMB_ENTRY="$(printf '[Thumbnailer Entry]\nTryExec=python3\nExec=python3 %s/deskthumb.py %%i %%o %%s\nMimeType=inode/directory;\n' "$DEST")"
if [[ ! -f "$THUMBNAILER" || "$(cat "$THUMBNAILER")" != "$THUMB_ENTRY" ]]; then
    printf '%s\n' "$THUMB_ENTRY" > "$THUMBNAILER"
fi

# başlatıcı: çalışan bir Arbor varsa isteği Python'u açmadan ona iletir (launcher.sh)
sed "s|@MAIN@|$DEST/main.py|" "$SRC/launcher.sh" > "$BIN/arbor"
chmod +x "$BIN/arbor"

cat > "$APPS/arbor.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Arbor
GenericName=Dosya Yöneticisi
Comment=Dosya ve klasörlere göz atın
Exec=$BIN/arbor %U
Icon=arbor
Terminal=false
Categories=Qt;KDE;System;FileTools;FileManager;
MimeType=inode/directory;
Keywords=dosya;klasör;file;manager;explorer;
StartupWMClass=arbor
EOF
# masaüstüne kopyalanan ya da taşınan başlatıcı, çalıştırma izni yoksa Plasma'da reddedilir
chmod +x "$APPS/arbor.desktop"

# QML derleme önbelleğini şimdi doldur: ilk gerçek açılış derleme beklemesin
python3 "$DEST/main.py" --warmup >/dev/null 2>&1 || true

update-desktop-database "$APPS" 2>/dev/null || true
kbuildsycoca6 >/dev/null 2>&1 || true

if [[ "${1:-}" == "--default" || -f "$DBUS_FILE" ]]; then
    xdg-mime default arbor.desktop inode/directory 2>/dev/null
    # "Klasörde göster" isteklerini (org.freedesktop.FileManager1) Arbor karşılasın
    mkdir -p "$DBUS_DIR"
    printf '[D-BUS Service]\nName=org.freedesktop.FileManager1\nExec=%s/arbor --dbus\n' "$BIN" > "$DBUS_FILE"
    # adı şu an tutan Dolphin arka plan hizmetini durdur; bir sonraki istek Arbor'u başlatır
    systemctl --user stop plasma-dolphin.service 2>/dev/null || true

    # Tarayıcıların "dosya seç / farklı kaydet" pencereleri (xdg-desktop-portal FileChooser)
    printf '[D-BUS Service]\nName=org.freedesktop.impl.portal.desktop.arbor\nExec=/usr/bin/python3 %s/portal.py\n' "$DEST" > "$PORTAL_DBUS"
    mkdir -p "$(dirname "$PORTAL_FILE")" "$(dirname "$PORTAL_CONF")"
    printf '[portal]\nDBusName=org.freedesktop.impl.portal.desktop.arbor\nInterfaces=org.freedesktop.impl.portal.FileChooser\n' > "$PORTAL_FILE"
    {
        echo "[preferred]"
        grep -v -E '^\[preferred\]|FileChooser' /usr/share/xdg-desktop-portal/kde-portals.conf 2>/dev/null || echo "default=kde"
        echo "org.freedesktop.impl.portal.FileChooser=arbor;kde"
    } > "$PORTAL_CONF"
    reload_dbus
    systemctl --user restart xdg-desktop-portal.service 2>/dev/null || true
    echo "Arbor artık klasörler ve 'klasörde göster' istekleri için varsayılan uygulama."
fi
if [[ "${1:-}" == "--resident" ]]; then
    mkdir -p "$(dirname "$AUTOSTART")"
    printf '[Desktop Entry]\nType=Application\nName=Arbor (arka planda hazır)\nExec=%s/arbor --resident\nIcon=arbor\nTerminal=false\nX-GNOME-Autostart-enabled=true\nNoDisplay=true\n' "$BIN" > "$AUTOSTART"
    # ayarlarda da açık olsun ki pencere kapanınca Arbor çıkmasın
    python3 -c 'from PySide6.QtCore import QSettings; QSettings("Arbor", "arbor").setValue("resident/enabled", True)' 2>/dev/null || true
    echo "Arbor oturum açılışında arka planda hazır beklemeye ayarlandı. Tamamen çıkmak için Ctrl+Q."
fi

# Çalışan (ya da arka planda bekleyen) Arbor eski kodu kullanmaya devam etmesin: kapat, gerekirse yeniden başlat.
# Portal D-Bus ile etkinleştirildiğinden yalnızca kapatılır; bir sonraki istekte yeni kodla açılır.
running=$(pgrep -u "$(id -u)" -f "$DEST/(main|portal)\.py" || true)
if [[ -n "$running" ]]; then
    kill $running 2>/dev/null || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        pgrep -u "$(id -u)" -f "$DEST/(main|portal)\.py" >/dev/null || break
        sleep 0.3
    done
    pkill -KILL -u "$(id -u)" -f "$DEST/(main|portal)\.py" 2>/dev/null || true
    if [[ -f "$AUTOSTART" ]]; then
        setsid -f "$BIN/arbor" --resident >/dev/null 2>&1 < /dev/null || true
    fi
    echo "Çalışan Arbor yeni sürümle yeniden başlatıldı."
fi
echo "Kuruldu: uygulama menüsünde 'Arbor' olarak ya da terminalde 'arbor' komutuyla açabilirsiniz."
