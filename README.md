<div align="center">

<img src="icons/arbor-256.png" alt="Arbor logo" width="128">

# Arbor

**A fast, glass-styled file manager for KDE Plasma.** Built with Python, PySide6, and Qt Quick — featuring layered glass folder previews, sandboxed Quick Look, an embedded PTY terminal, cloud mounts, and iPhone/MTP device support.

**English** · [Türkçe](README.tr.md)

[![CI](https://github.com/hkancelik/arbor/actions/workflows/ci.yml/badge.svg)](https://github.com/hkancelik/arbor/actions/workflows/ci.yml)
![Plasma 6](https://img.shields.io/badge/KDE%20Plasma-6%20·%20Wayland-1d99f3)
![License](https://img.shields.io/badge/license-GPL--3.0-blue)

<img src="docs/screenshots/hero.png" alt="Arbor main window in Graphite glass theme with layered folder previews, git status badges, and details panel" width="760">

</div>

---

## Highlights

- **Glass Design System.** Three themes (*Graphite*, *Milk*, and *Tinted Glass* following Plasma's accent color), translucent panels with frozen shader caching when idle, and a "Transparent / Off" mode for low-power GPUs.
- **Desktop & System Glass Folders.** Optional integration (`Settings → Glass`) that renders Arbor's layered glass folder icons across your Plasma desktop and system dialogs.
- **Type-to-Filter & Content Search.** Start typing in any folder to filter immediately; press `Enter` to search recursively across subfolders, or `Shift+Enter` for full-text search powered by `ripgrep` (with Turkish `i/ı/İ/I` folding).
- **Command Palette (`Ctrl+K`).** Fuzzy-search pinned folders, recent locations, subfolders, and commands — or start with `/` or `~` for path completion.

<p align="center">
  <img src="docs/screenshots/palette.png" alt="Command Palette overlay in Arbor" width="680">
</p>

- **Sandboxed Quick Look (`Space`).** Large frosted-glass preview for images, PDFs (with page navigation and jump-to-page), videos (with a scrubbed frame timeline strip), archives, and syntax-highlighted code/text. Arrow keys step through files.
- **Split View (`F3`) & Tabs (`Ctrl+T`).** Drag files between panes or right-click to copy/move to the other pane. Middle-click folders to open in a new tab.

<p align="center">
  <img src="docs/screenshots/quicklook.png" alt="Sandboxed Quick Look previewing Python code with syntax highlighting" width="680"><br>
  <img src="docs/screenshots/split.png" alt="Split view with two panes side by side" width="680">
</p>

- **Embedded PTY Terminal (`F4`).** A real interactive terminal (`fish`, `zsh`, `bash`, `vim`, `htop`) synced bidirectionally with the active folder (`cd` follows navigation and vice versa). `Shift+F4` opens Konsole.

<p align="center">
  <img src="docs/screenshots/terminal.png" alt="Embedded PTY terminal synced with the current folder" width="680">
</p>

- **Persistent Undo (`Ctrl+Z`).** Trash, move, copy, rename, new folder, and even wallpaper changes can be undone — persisted across restarts in `~/.local/state/arbor/undo.json` (last 100 operations, 30 days) with inode/mtime safety checks.
- **Cloud Accounts & Network Shares.** Connect Google Drive, OneDrive, Dropbox, pCloud, Box, and Yandex Disk via `rclone` (browser OAuth, optional encrypted password protection with 15-minute idle auto-lock) or SFTP/SMB/FTP/WebDAV via `kio-fuse`.
- **Drives, iPhone (AFC) & MTP.** Mount/eject drives with usage bars, rename or format volumes, and browse iPhones (AFC) and Android/MTP devices without stale `kio-fuse` leftovers.
- **Built-in Tools.**
  - **Format Converter:** Sandboxed conversion for documents (LibreOffice), PDFs (`poppler`), images (ImageMagick / `ffmpeg`), audio/video, PDF/video shrinking, and PDF merging.
  - **Duplicate Finder:** 3-stage blake2b scan (size → head/tail 64 KB → full hash), hardlink-aware, with one-click cleanup and `Ctrl+Z` undo.
  - **Batch Rename (`F2`):** Pattern (`Vacation {n}`), regex find/replace, and case transforms with live conflict preview.
  - **Archives & Desktop Portal:** Compress/extract (`zip`, `tar.gz/zst/xz`, `rar`, `7z`, `iso`) and act as the `xdg-desktop-portal` file chooser (`--default`).
  - **Git Badges, Color Tags & Dolphin Service Menus:** Shows modified/untracked/staged/conflict badges, shares `user.xdg.tags` with Dolphin, and loads executable `kio/servicemenus`.

All keyboard shortcuts are listed in-app with **`Ctrl+/`**.

---

## Installation

### Requirements

- **Required:** Python 3.10+, `PySide6 >= 6.5`
- **Recommended:** `bubblewrap` (required for sandboxed thumbnails, previews, and conversions), `ripgrep`, `ffmpeg`, `poppler-utils`, `exiv2`, `qt6-tools` (`lrelease6` for translations)
- **Optional:** `rclone` + `fuse3` (cloud mounts), `kio-fuse` (SFTP/SMB/MTP), `libimobiledevice` / `ifuse` (iPhone AFC), `libreoffice` + `imagemagick` (document/image conversion)

### Install (user-local, no root needed)

```bash
git clone https://github.com/hkancelik/arbor.git
cd arbor
./install.sh            # install to ~/.local
./install.sh --default    # install and set as default file manager & portal
./install.sh --resident   # also pre-warm and keep a resident background process
./install.sh --uninstall  # uninstall and restore Dolphin as default
```

Or run directly from source:

```bash
python3 main.py [folder]
```

---

## Security & Sandboxing

- **Isolated Decoders & Converters:** Image, PDF, and video decoding plus all format conversions run inside `bubblewrap` with no network, no `$HOME`, no D-Bus, no display access, and strict memory/time limits.
- **Safe `.desktop` Launchers:** Downloaded or untrusted `.desktop` files require explicit confirmation showing the exact command before running.
- **Safe Git Inspection:** `git` is invoked with `fsmonitor`, hooks, and filters disabled so untrusted repositories cannot execute code on folder open.
- **Special Files & Symlinks:** FIFOs, devices, and sockets are never read by previewers, search, or archivers; bidirectional control characters in filenames are neutralized.

---

## Development & Testing

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests   # full test suite (950+ tests)
python3 tools/benchmark_perf.py                                    # 5,000-file startup & scroll benchmark
python3 tools/i18n_update.py                                       # update & compile translations
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## License

[GPL-3.0](LICENSE)
