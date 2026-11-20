"""Bulut hesapları: rclone uzak konumlarını listeler, FUSE ile bağlar ve yeni hesap ekler."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QSettings, QTimer, Property, Signal, Slot

from .util import CLOUD_ROOT
from .i18n import tr

# Arbor'un kendi bulut çizgisi (klasörsüz); tema simgeleri yedek
CLOUD_ICON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qml", "icons", "cloud.svg")

# rclone türü → (görünen ad, simge)
KINDS = {
    "drive": ("Google Drive", CLOUD_ICON + "|folder-gdrive|folder-cloud|folder-remote"),
    "onedrive": ("OneDrive", CLOUD_ICON + "|folder-onedrive|folder-cloud|folder-remote"),
    "dropbox": ("Dropbox", CLOUD_ICON + "|folder-dropbox|folder-cloud|folder-remote"),
    "pcloud": ("pCloud", CLOUD_ICON + "|folder-cloud|folder-remote"),
    "box": ("Box", CLOUD_ICON + "|folder-cloud|folder-remote"),
    "yandex": ("Yandex Disk", CLOUD_ICON + "|folder-cloud|folder-remote"),
    "mega": ("MEGA", CLOUD_ICON + "|folder-cloud|folder-remote"),
    "s3": ("S3", CLOUD_ICON + "|folder-cloud|folder-remote"),
    "webdav": ("WebDAV", CLOUD_ICON + "|folder-network|folder-remote"),
    "sftp": ("SFTP", CLOUD_ICON + "|folder-network|folder-remote"),
}
# Tarayıcıda oturum açarak tek adımda kurulabilen türler
OAUTH_KINDS = ["drive", "onedrive", "dropbox", "pcloud", "box", "yandex"]
# "." ya da "-" ile başlayamaz: ".." bağlama klasörünü CLOUD_ROOT'un dışına taşır, "-x" rclone'a seçenek gibi görünür
NAME_RE = re.compile(r"^[\w+@][\w.+@ -]*$")
# Parolayı rclone'a komut satırında değil, bu yardımcının çıktısıyla verir
PASS_HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rclone-pass")


def _mounted_points():
    try:
        with open("/proc/self/mounts", encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return set()
    out = set()
    for ln in lines:
        parts = ln.split()
        if len(parts) > 2 and parts[2].startswith("fuse.rclone"):
            out.add(parts[1].replace("\\040", " "))
    return out


class _SecretPipes:
    """Parolayı rclone'a ortam değişkeniyle değil, yalnızca sizin okuyabildiğiniz geçici bir FIFO ile verir.
    Ortam değişkeni bağlı kaldıkça yaşayan rclone sürecinde /proc/<pid>/environ ile okunabilirdi;
    FIFO ise yalnızca istek sürerken vardır ve iş bitince silinir. Her boru yalnızca rclone'un okuyacağı kadar
    (reads) parola verir, sonra silinir: aynı oturumdaki başka bir süreç boruyu tekrar tekrar açıp parolayı alamaz.
    rclone 1.75'te her komut parolayı bir kez okur; "mount --daemon" iki kez (ana süreç ve arka plan kopyası)."""

    def __init__(self, values, reads=1, ttl=180):
        self.env, self._dir, self._stop = {}, None, threading.Event()
        if not values:
            return
        base = os.environ.get("XDG_RUNTIME_DIR") or None
        self._dir = tempfile.mkdtemp(prefix="arbor-pw-", dir=base)
        for i, (name, secret) in enumerate(values.items()):
            path = os.path.join(self._dir, str(i))
            os.mkfifo(path, 0o600)
            self.env[name] = path
            threading.Thread(target=self._serve, args=(path, secret.encode() + b"\n", reads, time.monotonic() + ttl),
                             daemon=True).start()

    def _serve(self, path, data, reads, deadline):
        while reads > 0 and not self._stop.is_set() and time.monotonic() < deadline:
            try:
                fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
            except OSError:            # henüz okuyan yok
                time.sleep(0.02)
                continue
            try:
                os.set_blocking(fd, True)
                os.write(fd, data)
                reads -= 1
            except OSError:
                pass
            finally:
                os.close(fd)
            time.sleep(0.05)       # okuyan kapatsın, aynı açılışa iki kez yazılmasın
        try:
            os.unlink(path)
        except OSError:
            pass

    def close(self):
        self._stop.set()
        if self._dir:
            shutil.rmtree(self._dir, ignore_errors=True)
            self._dir = None


def valid_name(name):
    """Bağlama klasörü olarak kullanılabilecek bir hesap adı mı? rclone yapılandırmasındaki ya da önbellekteki
    adlar da Arbor'un arayüzünden geçmemiş olabilir."""
    return bool(name) and NAME_RE.match(name) is not None


def _guess_conf_path():
    """rclone'un yapılandırma dosyası, rclone'u çalıştırmadan (rclone'un kendi kuralı): RCLONE_CONFIG,
    sonra ~/.config/rclone/rclone.conf, sonra varsa ~/.rclone.conf. Hiçbiri yoksa rclone'un yeni dosya
    için kullanacağı varsayılan yol döner."""
    env = os.environ.get("RCLONE_CONFIG")
    if env:
        return env
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    default = os.path.join(base, "rclone", "rclone.conf")
    for p in (default, os.path.expanduser("~/.rclone.conf")):
        if os.path.isfile(p):
            return p
    return default


def mount_point(name):
    if not valid_name(name):
        raise ValueError(f"geçersiz hesap adı: {name!r}")
    return os.path.join(CLOUD_ROOT, name)


class Cloud(QObject):
    changed = Signal()
    mounted = Signal(str, str)      # hesap adı, yerel yol
    failed = Signal(str)
    notify = Signal(str)
    addingChanged = Signal()
    added = Signal(str)
    _fetched = Signal(object, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._remotes = []
        self._busy = set()
        self._adding = None
        self._pw = None          # yapılandırma parolası yalnızca bu oturumun belleğinde tutulur
        self._conf = None
        self._pending = ""       # parola girilince bağlanacak hesap
        self._last_used = {}     # hesap adı → son kullanılma (time.monotonic)
        self._s = QSettings("Arbor", "arbor")
        self._fetched.connect(self._on_fetched)
        self._start_up()
        # bağlantı başka yerden kesilirse (fusermount, oturum kapanışı) kenar çubuğu güncel kalsın
        self._timer = QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self._rescan_mounts)
        self._timer.start()

    @staticmethod
    def _rclone():
        return shutil.which("rclone")

    available = Property(bool, lambda s: bool(s._rclone()), notify=changed)

    # ---- rclone çağrıları: parola varsa her çağrıya yardımcıyla verilir, hiçbir çağrı terminalden parola sormaz ----
    def _cmd(self, *args):
        flags = ["--ask-password=false"]
        if self._pw is not None:
            flags += ["--password-command", PASS_HELPER]
        return [self._rclone(), *args, *flags]

    def _secrets(self, new=None, reads=1):
        vals = {}
        if self._pw is not None:
            vals["ARBOR_RCLONE_FIFO"] = self._pw
        if new is not None:
            vals["ARBOR_RCLONE_FIFO_NEW"] = new
        return _SecretPipes(vals, reads)

    def _run(self, *args, new=None, timeout=20):
        pipes = self._secrets(new)
        try:
            return subprocess.run(self._cmd(*args), capture_output=True, text=True, timeout=timeout,
                                  stdin=subprocess.DEVNULL, env=dict(os.environ, **pipes.env))
        except (OSError, subprocess.TimeoutExpired):
            return None
        finally:
            pipes.close()

    def _start(self, p, *args, reads=1):
        pipes = self._secrets(reads=reads)
        env = QProcessEnvironment.systemEnvironment()
        for k, v in pipes.env.items():
            env.insert(k, v)
        p.setProcessEnvironment(env)
        # rclone mount --daemon parolayı iki kez okur (ana süreç ve arka plana geçen kopyası);
        # ana süreç bağlantı hazır olunca çıktığı için boru o ana kadar açık kalır
        p.finished.connect(lambda *_: pipes.close())
        cmd = self._cmd(*args)
        p.start(cmd[0], cmd[1:])
        p.closeWriteChannel()

    def _conf_path(self):
        if self._conf is None:
            self._conf = _guess_conf_path()
        return self._conf

    def _is_encrypted(self):
        try:
            with open(self._conf_path(), "rb") as fh:
                return b"RCLONE_ENCRYPT_V0:" in fh.read(256)
        except OSError:
            return False

    encrypted = Property(bool, lambda s: bool(s._rclone()) and s._is_encrypted(), notify=changed)
    locked = Property(bool, lambda s: s._pw is None and bool(s._rclone()) and s._is_encrypted(), notify=changed)

    def _entry(self, name, kind, mounted):
        label, icon = KINDS.get(kind, (kind, CLOUD_ICON + "|folder-cloud|folder-remote"))
        return {"name": name, "kind": kind, "kindLabel": label, "icon": icon,
                "path": mount_point(name), "mounted": mounted, "busy": name in self._busy}

    def _query_remotes(self):
        """rclone'dan hesap listesi: (liste, başarılı mı). Süreç çalıştırır; ana iş parçacığı dışında da çağrılabilir."""
        remotes = []
        r = self._run("listremotes", "--long", timeout=5)
        for ln in (r.stdout if r else "").splitlines():
            if ":" in ln:
                name, kind = ln.split(":", 1)
                remotes.append((name.strip(), kind.strip()))
        return remotes, bool(r and r.returncode == 0)

    def _cached_remotes(self, mp):
        try:
            remotes = [tuple(x) for x in json.loads(self._s.value("cloudRemotes", "[]"))]
        except (TypeError, ValueError):
            remotes = []
        known = {n for n, _k in remotes}
        return remotes + [(os.path.basename(m), "") for m in sorted(mp)
                          if os.path.dirname(m) == CLOUD_ROOT and os.path.basename(m) not in known]

    def _apply_remotes(self, remotes, mp):
        new = [self._entry(n, k, mount_point(n) in mp) for n, k in remotes if valid_name(n)]
        if new != self._remotes:
            self._remotes = new
            self.changed.emit()

    @Slot()
    def refresh(self):
        remotes = []
        mp = _mounted_points()
        if self._rclone() and not self.locked:
            remotes, ok = self._query_remotes()
            if ok:
                # adlar ve türler gizli değildir; kilitliyken de kenar çubuğunda görünsünler diye saklanır
                self._s.setValue("cloudRemotes", json.dumps(remotes, ensure_ascii=False))
        elif self._rclone():
            remotes = self._cached_remotes(mp)
        self._apply_remotes(remotes, mp)

    def _start_up(self):
        """Açılışta rclone'u beklemeden son bilinen hesapları göster; gerçek liste arka planda gelir."""
        if not self._rclone():
            return
        mp = _mounted_points()
        self._apply_remotes(self._cached_remotes(mp), mp)
        if self.locked:
            return
        threading.Thread(target=lambda: self._fetched.emit(*self._query_remotes()), daemon=True).start()

    def _on_fetched(self, remotes, ok):
        if ok:
            self._s.setValue("cloudRemotes", json.dumps(remotes, ensure_ascii=False))
            self._apply_remotes(remotes, _mounted_points())

    def _rescan_mounts(self):
        if not self._remotes:
            return
        mp = _mounted_points()
        new = [dict(r, mounted=r["path"] in mp, busy=r["name"] in self._busy) for r in self._remotes]
        if new != self._remotes:
            self._remotes = new
            self.changed.emit()

    remotes = Property("QVariantList", lambda s: list(s._remotes), notify=changed)

    @Slot(result="QVariantList")
    def kinds(self):
        return [{"value": k, "label": KINDS[k][0], "icon": KINDS[k][1]} for k in OAUTH_KINDS]

    @Slot(str, result=str)
    def rootOf(self, path):
        """Yol bir bulut bağlantısının içindeyse hesap adını döndürür."""
        if path and path.startswith(CLOUD_ROOT + "/"):
            return path[len(CLOUD_ROOT) + 1:].split("/", 1)[0]
        return ""

    # ---- bağlama ----
    @Slot(str)
    def mount(self, name):
        if not valid_name(name):
            return
        path = mount_point(name)
        if path in _mounted_points():
            self.mounted.emit(name, path)
            return
        if not self._rclone() or name in self._busy:
            return
        if self.locked:
            self._pending = name
            self.passwordNeeded.emit(name)
            return
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as e:
            self.failed.emit(tr("Bağlama klasörü oluşturulamadı: %1", e.strerror))
            return
        self._busy.add(name)
        self._rescan_mounts()
        p = QProcess(self)

        def done(code, _status):
            err = bytes(p.readAllStandardError()).decode(errors="ignore").strip()
            p.deleteLater()
            self._busy.discard(name)
            if code == 0 and path in _mounted_points():
                self._last_used[name] = time.monotonic()
                self._rescan_mounts()
                self.mounted.emit(name, path)
                return
            self._rescan_mounts()
            last = [ln for ln in err.splitlines() if ln.strip()]
            msg = last[-1].split(": ", 1)[-1] if last else tr("rclone bağlantıyı kuramadı")
            if "fusermount" in err and "not found" in err:
                msg = tr("fuse3 paketi gerekli")
            self.failed.emit(tr("“%1” bağlanamadı: %2", name, msg))
        p.finished.connect(done)
        # --daemon: bağlantı hazır olunca rclone kendini arka plana alır, Arbor kapansa da bağlı kalır
        self._start(p, "mount", f"{name}:", path, "--daemon", "--vfs-cache-mode", "full",
                    "--dir-cache-time", "5m", "--volname", name, reads=2)

    @Slot(str)
    def unmount(self, name):
        if not valid_name(name):
            return
        path = mount_point(name)
        tool = shutil.which("fusermount3") or shutil.which("fusermount")
        if not tool:
            self.failed.emit(tr("fusermount bulunamadı"))
            return
        r = subprocess.run([tool, "-u", path], capture_output=True, text=True)
        if r.returncode != 0:
            busy = "busy" in r.stderr.lower()
            self.failed.emit(tr("“%1” bağlantısı kesilemedi", name) + (tr(": klasör kullanımda") if busy else ""))
        else:
            try:
                os.rmdir(path)
            except OSError:
                pass
            self.notify.emit(tr("“%1” bağlantısı kesildi", name))
        self._rescan_mounts()

    # ---- hesap ekleme / kaldırma ----
    adding = Property(bool, lambda s: s._adding is not None, notify=addingChanged)

    @Slot(str, result=str)
    def validateName(self, name):
        name = name.strip()
        if not name:
            return tr("Bir ad yazın")
        if not NAME_RE.match(name):
            return tr("Ad harf, rakam, boşluk ve . _ - + @ içerebilir; nokta ya da tireyle başlayamaz")
        if any(r["name"] == name for r in self._remotes):
            return tr("Bu adla bir hesap zaten var")
        return ""

    @Slot(str, str)
    def add(self, name, kind):
        name = name.strip()
        if not self._rclone() or self.locked or self._adding is not None or self.validateName(name):
            return
        self._adding = {"name": name, "proc": None, "steps": 0}
        self.addingChanged.emit()
        # rclone'un soru-cevap kurulumunu --non-interactive ile adım adım yürütür;
        # oturum adımında rclone tarayıcıyı kendisi açar ve yerel bir adreste yanıtı bekler
        self._step(["config", "create", name, kind, "--non-interactive"])

    def _answer(self, opt):
        n = opt.get("Name", "")
        if n in ("config_is_local", "config_shared_client_id"):
            return "true"
        d = opt.get("Default")
        if isinstance(d, bool):
            return "true" if d else "false"
        if d in (None, "") and opt.get("Examples"):
            return str(opt["Examples"][0].get("Value", ""))
        return "" if d is None else str(d)

    def _step(self, args):
        job = self._adding
        p = QProcess(self)
        job["proc"] = p

        def done(code, _status):
            out = bytes(p.readAllStandardOutput()).decode(errors="ignore")
            err = bytes(p.readAllStandardError()).decode(errors="ignore")
            p.deleteLater()
            if self._adding is not job:      # iptal edildi
                return
            try:
                st = json.loads(out) if out.strip() else {}
            except ValueError:
                st = {}
            error = st.get("Error") or ("" if code == 0 else (err.strip().splitlines() or [tr("rclone hatası")])[-1])
            if error:
                self._finish(False, error)
            elif not st.get("State"):
                self._finish(True)
            elif job["steps"] > 25:
                self._finish(False, tr("kurulum tamamlanamadı"))
            else:
                job["steps"] += 1
                self._step(["config", "update", job["name"], "--continue", "--non-interactive",
                            "--state", st["State"], "--result", self._answer(st.get("Option") or {})])
        p.finished.connect(done)
        self._start(p, *args)

    def _finish(self, ok, error=""):
        name = self._adding["name"]
        self._adding = None
        self.addingChanged.emit()
        if not ok:
            self._delete_remote(name)
        self.refresh()
        if ok:
            self.added.emit(name)
            self.mount(name)
        else:
            self.failed.emit(tr("Hesap eklenemedi: %1", error.split(": ", 1)[-1]))

    def _delete_remote(self, name):
        if self._rclone():
            self._run("config", "delete", name)

    @Slot()
    def cancelAdd(self):
        job, self._adding = self._adding, None
        self.addingChanged.emit()
        if job is not None:
            if job["proc"] is not None:
                job["proc"].kill()
                job["proc"].waitForFinished(2000)
            self._delete_remote(job["name"])
            self.refresh()

    @Slot()
    def configureInTerminal(self):
        rc = self._rclone()
        if not rc:
            return
        if shutil.which("konsole"):
            p = QProcess(self)
            p.finished.connect(lambda *_: (self.refresh(), p.deleteLater()))
            p.start("konsole", ["--hide-menubar", "-e", rc, "config"])  # parola gerekirse rclone terminalde sorar
        else:
            self.failed.emit(tr("Gelişmiş kurulum için Konsole gerekli"))

    @Slot(str)
    def remove(self, name):
        if not self._rclone() or self.locked or not valid_name(name):
            return
        if mount_point(name) in _mounted_points():
            self.unmount(name)
            if mount_point(name) in _mounted_points():
                return
        r = self._run("config", "delete", name)
        if not r or r.returncode != 0:
            self.failed.emit(tr("“%1” kaldırılamadı", name))
        else:
            self.notify.emit(tr("“%1” hesabı kaldırıldı (buluttaki dosyalar silinmedi)", name))
        self.refresh()

    # ---- yapılandırma parolası ----
    passwordFailed = Signal(str)
    passwordNeeded = Signal(str)     # kilitli bir hesaba girilmek istendi

    @Slot()
    def cancelUnlock(self):
        self._pending = ""

    @Slot(str)
    def unlock(self, pw):
        old, self._pw = self._pw, pw
        r = self._run("listremotes", timeout=10)
        if not r or r.returncode != 0:
            self._pw = old
            self.passwordFailed.emit(tr("Parola yanlış"))
            return
        self.changed.emit()
        self.refresh()
        pending, self._pending = self._pending, ""
        if pending:
            self.mount(pending)

    locking = Signal()               # kilitlenmeden hemen önce: sekmeler bulut klasörlerinden çıksın

    @Slot()
    def lock(self):
        """İş bitince: bütün bulut bağlantılarını keser ve parolayı unutur; sonraki girişte parola yeniden sorulur."""
        if self._pw is None or not self._is_encrypted():
            return
        self.locking.emit()
        self._unmount_all()
        self._pw = None
        self._last_used.clear()
        self.changed.emit()
        self.refresh()
        self.notify.emit(tr("Bulut hesapları kilitlendi"))

    @Slot(str)
    def setPassword(self, new):
        if not new or self.locked:
            return
        r = self._run("config", "encryption", "set", "--password-command", PASS_HELPER, new=new)
        if not r or r.returncode != 0 or not self._is_encrypted():
            self.passwordFailed.emit(tr("Parola ayarlanamadı"))
            return
        changed = self._pw is not None
        self._pw = new
        self.changed.emit()
        self.notify.emit(tr("Bulut parolası değiştirildi") if changed else tr("Bulut hesapları artık parolayla korunuyor"))

    @Slot()
    def removePassword(self):
        if self.locked:
            return
        r = self._run("config", "encryption", "remove")
        if not r or r.returncode != 0 or self._is_encrypted():
            self.passwordFailed.emit(tr("Parola koruması kaldırılamadı"))
            return
        self._pw = None
        self.changed.emit()
        self.notify.emit(tr("Parola koruması kaldırıldı"))

    IDLE_UNMOUNT = 15 * 60

    @Slot("QVariantList")
    def touch(self, paths):
        """Açık sekmelerin yolları. Parola korumalıyken 15 dakika hiçbir sekmede açık olmayan hesabın bağlantısı
        kesilir: bağlı kaldıkça içindeki dosyalara oturumdaki her uygulama erişebilir, bu süreyi kısaltır."""
        now = time.monotonic()
        mp = _mounted_points()
        known = {r["name"] for r in self._remotes}
        for name in [os.path.basename(m) for m in mp if os.path.dirname(m) == CLOUD_ROOT and os.path.basename(m) in known]:
            root = mount_point(name)
            if any(p == root or p.startswith(root + "/") for p in paths):
                self._last_used[name] = now
            elif self._is_encrypted() and now - self._last_used.setdefault(name, now) > self.IDLE_UNMOUNT:
                tool = shutil.which("fusermount3") or shutil.which("fusermount")
                if tool and subprocess.run([tool, "-u", root], capture_output=True).returncode == 0:
                    try:
                        os.rmdir(root)
                    except OSError:
                        pass
                    self._last_used.pop(name, None)
                    self.notify.emit(tr("“%1” 15 dakikadır kullanılmadığı için bağlantısı kesildi", name))
        self._rescan_mounts()

    def shutdown(self):
        """Parola korumalıysa Arbor kapanırken bulut bağlantıları kesilir; sonraki girişte parola yeniden sorulur."""
        if not self._rclone() or not self._is_encrypted():
            return
        self._unmount_all()

    def _unmount_all(self):
        """Arbor'un bağladığı bütün bulut hesaplarını keser; kullanımdaysa tembel (-z) keser."""
        tool = shutil.which("fusermount3") or shutil.which("fusermount")
        try:
            known = {mount_point(n) for n, _k in json.loads(self._s.value("cloudRemotes", "[]")) if valid_name(n)}
        except (TypeError, ValueError):
            known = set()
        for m in _mounted_points() & known:
            if tool:
                subprocess.run([tool, "-uz", m], capture_output=True)
                try:
                    os.rmdir(m)
                except OSError:
                    pass
