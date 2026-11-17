"""Arşivler: sıkıştırma (zip, tar.gz/xz/zst) ve açma (zip, tar.*, bsdtar ile rar/7z/iso), gezme önbelleği.

`ArchiveJobMixin`, ops_jobs._Job'a karışır (ilerleme sayaçları ve `_tick`/`_measure` ondadır). Güvenlik kuralları
burada durur: bağlantılar hedefleriyle değil kendileri olarak saklanır, FIFO/aygıt ZIP'e konmaz, açarken yollar
hedef klasörün dışına çıkamaz, açılmış boyut boş alanı aşıyorsa hiç başlanmaz."""
import contextlib
import hashlib
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time
import zipfile

from .i18n import tr
from .ops_file import _is_dir
from .util import fmt_size, is_regular, unique_path


class ArchiveJobMixin:
    """_Job'un sıkıştır / aç adımları."""

    def _do_compress(self, out):
        fmt, target = self.decisions["format"], self.decisions["target"]
        self._bytes_total = self._measure(self.sources)
        self._total = max(1, self._bytes_total)
        base = os.path.dirname(self.sources[0])
        files = []
        for s in self.sources:
            if _is_dir(s):
                for root, dirs, fs in os.walk(s):
                    dirs.sort()
                    files.append(root)
                    files += [os.path.join(root, f) for f in sorted(fs)]
            else:
                files.append(s)
        tmp = target + ".part"
        try:
            if fmt == "zip":
                with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
                    for f in files:
                        self._label = os.path.basename(f)
                        arc = os.path.relpath(f, base)
                        if not os.path.islink(f) and not _is_dir(f) and not is_regular(f):
                            continue      # FIFO, aygıt, soket: ZIP'e konamaz, açmaya çalışmak bekletir
                        if not _is_dir(f):
                            self._current = f
                        if os.path.islink(f):
                            # bağlantının hedefini değil kendisini sakla: "notlar.txt → ~/.ssh/id_ed25519"
                            # gibi bir bağlantı paylaşılan arşive gizli dosyanın içeriğini sızdırmasın
                            zi = zipfile.ZipInfo(arc, time.localtime(os.lstat(f).st_mtime)[:6])
                            zi.create_system = 3
                            zi.external_attr = (stat.S_IFLNK | 0o777) << 16
                            z.writestr(zi, os.readlink(f))
                            self._files_done += 1
                            continue
                        z.write(f, arc)
                        if _is_dir(f):
                            self._done += 1
                        else:
                            sz = os.lstat(f).st_size
                            self._done += sz
                            self._bytes_done += sz
                            self._files_done += 1
                        self._tick()
            else:
                with _tar_writer(tmp, fmt) as t:
                    for f in files:
                        self._label = os.path.basename(f)
                        if not _is_dir(f):
                            self._current = f
                        t.add(f, os.path.relpath(f, base), recursive=False)
                        if _is_dir(f):
                            self._done += 1
                        else:
                            sz = os.lstat(f).st_size
                            self._done += sz
                            self._bytes_done += sz
                            self._files_done += 1
                        self._tick()
            os.replace(tmp, target)
            out["pairs"].append((self.sources[0], target))
            self._tick(True)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise

    @staticmethod
    def _zip_name(info):
        # UTF-8 bayrağı olmayan eski arşivlerde (Windows) adlar çoğunlukla cp857/cp437'dir
        if info.flag_bits & 0x800:
            return info.filename
        try:
            return info.filename.encode("cp437").decode("cp857")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return info.filename

    def _check_space(self, dest):
        """Sıkıştırma bombası diski doldurmasın: açılmış boyut boş alanı aşıyorsa hiç başlama."""
        free = shutil.disk_usage(dest).free
        if self._total > free * 0.95:
            raise OSError(tr("Arşiv açıldığında %1 yer kaplıyor, diskte %2 boş", fmt_size(self._total), fmt_size(free)))

    def _do_extract(self, out):
        archive = self.sources[0]
        dest = self.dest
        mount = self.decisions.get("mount")     # gezme için önbelleğe aç: kök klasör sarmalama/benzersiz ad yok
        tmp = tempfile.mkdtemp(prefix=".arbor-acilan-", dir=dest)
        try:
            low = archive.lower()
            if zipfile.is_zipfile(archive):
                with zipfile.ZipFile(archive) as z:
                    infos = z.infolist()
                    self._files_total = sum(1 for i in infos if not i.is_dir())
                    self._bytes_total = sum(i.file_size for i in infos)
                    self._total = max(1, self._bytes_total)
                    self._check_space(dest)
                    for i in infos:
                        name = self._zip_name(i)
                        self._label = os.path.basename(name.rstrip("/"))
                        target = os.path.realpath(os.path.join(tmp, name))
                        if not target.startswith(os.path.realpath(tmp) + os.sep):
                            continue
                        if i.is_dir():
                            os.makedirs(target, exist_ok=True)
                            continue
                        self._current = target
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        with z.open(i) as src, open(target, "wb") as dst:
                            while True:
                                self._tick()
                                buf = src.read(1 << 20)
                                if not buf:
                                    break
                                dst.write(buf)
                                self._done += len(buf)
                                self._bytes_done += len(buf)
                        self._files_done += 1
            elif tarfile.is_tarfile(archive):
                with tarfile.open(archive) as t:
                    members = t.getmembers()
                    self._files_total = sum(1 for m in members if not m.isdir())
                    self._bytes_total = sum(m.size for m in members)
                    self._total = max(1, self._bytes_total)
                    self._check_space(dest)
                    for m in members:
                        self._label = os.path.basename(m.name)
                        if not m.isdir():
                            self._current = os.path.join(tmp, m.name)
                        self._tick()
                        t.extract(m, tmp, filter="data")
                        self._done += m.size
                        self._bytes_done += m.size
                        if not m.isdir():
                            self._files_done += 1
            else:
                # rar, 7z, iso ve diğerleri: libarchive (bsdtar) güvenli varsayılanlarla açar
                self._label = os.path.basename(archive)
                self._current = archive
                self._files_total = 1
                self._tick(True)
                tool = shutil.which("bsdtar")
                if not tool:
                    raise OSError(tr("Bu arşiv türünü açmak için bsdtar gerekli"))
                self._bytes_total = _bsdtar_total(tool, archive)
                self._total = max(1, self._bytes_total)
                self._check_space(dest)
                r = subprocess.run([tool, "-xf", archive, "-C", tmp], capture_output=True, text=True)
                if r.returncode != 0:
                    raise OSError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else tr("Arşiv açılamadı"))
                self._done = self._total
                self._bytes_done = self._bytes_total
                self._files_done = 1
            self._tick(True)
            if mount:
                for root, dirs, fs in os.walk(tmp):
                    for f in fs:
                        fp = os.path.join(root, f)
                        if not os.path.islink(fp):
                            os.chmod(fp, os.stat(fp).st_mode & ~0o222)   # önbellekteki kopya düzenlenmesin
                os.rename(tmp, mount)
                out["pairs"].append((archive, mount))
                return
            entries = os.listdir(tmp)
            if len(entries) == 1:
                final = unique_path(dest, entries[0])
                os.rename(os.path.join(tmp, entries[0]), final)
                os.rmdir(tmp)
            else:
                stem = os.path.basename(archive)
                stem = re.sub(r"\.(tar\.(gz|bz2|xz|zst)|t[gx]z|zip|rar|7z|tar|iso)$", "", stem, flags=re.I) or stem
                final = unique_path(dest, stem)
                umask = os.umask(0)
                os.umask(umask)
                os.chmod(tmp, 0o777 & ~umask)
                os.rename(tmp, final)
            out["pairs"].append((archive, final))
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise


def _zst_native():
    """tarfile "w:zst" kipini Python 3.14'ten beri tanır; öncesinde zstd aracına boru açılır."""
    try:
        import compression.zstd  # noqa: F401
        return True
    except ImportError:
        return False


@contextlib.contextmanager
def _tar_writer(path, fmt):
    """Yazmak için tar arşivi açar. tar.zst, tarfile zstd'yi tanımıyorsa `zstd` aracına borulanır."""
    if fmt != "tar.zst" or _zst_native():
        with tarfile.open(path, {"tar.gz": "w:gz", "tar.xz": "w:xz", "tar.zst": "w:zst"}[fmt]) as t:
            yield t
        return
    tool = shutil.which("zstd")
    if not tool:
        raise OSError(tr("tar.zst oluşturmak için zstd aracı (ya da Python 3.14) gerekli"))
    with open(path, "wb") as out:
        proc = subprocess.Popen([tool, "-q", "-T0", "-c"], stdin=subprocess.PIPE, stdout=out,
                                stderr=subprocess.PIPE)
    ok = False
    try:
        with tarfile.open(fileobj=proc.stdin, mode="w|") as t:
            yield t
        ok = True
    finally:
        try:
            proc.stdin.close()
        except OSError:
            ok = False
        if not ok:
            proc.kill()
        err = proc.stderr.read().decode(errors="replace").strip()
        proc.stderr.close()
        code = proc.wait()
    if code != 0:
        raise OSError(err.splitlines()[-1] if err else tr("Arşiv oluşturulamadı"))


_BSDTAR_SIZE = re.compile(r"^\S+\s+\d+\s+\d+\s+\d+\s+(\d+)\s")


def _bsdtar_total(tool, archive):
    """Arşivin açılmış boyutu, bsdtar'ın listesinden. --numeric-owner: sahip adında boşluk olsa da sütunlar kaymaz."""
    r = subprocess.run([tool, "-tvf", archive, "--numeric-owner"], capture_output=True, text=True,
                       errors="replace", env=dict(os.environ, LC_ALL="C.UTF-8"), timeout=120)
    if r.returncode != 0:
        raise OSError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else tr("Arşiv okunamadı"))
    total = 0
    for line in r.stdout.splitlines():
        m = _BSDTAR_SIZE.match(line)
        if m:
            total += int(m.group(1))
    return total


ARCHIVE_RE = re.compile(r"\.(zip|tar|tar\.(gz|bz2|xz|zst)|tgz|txz|tbz2?|rar|7z|iso|cpio|xar|cab|jar)$", re.I)


def is_archive(path):
    return bool(ARCHIVE_RE.search(path)) and os.path.isfile(path)


def compress_target(paths, fmt):
    """Oluşacak arşivin (klasörü, benzersiz yolu): tek öğede onun adı, çoklu seçimde klasörün adı."""
    parent = os.path.dirname(paths[0])
    stem = os.path.basename(paths[0].rstrip("/")) if len(paths) == 1 else (os.path.basename(parent) or tr("Arşiv"))
    if len(paths) == 1 and not _is_dir(paths[0]):
        stem = os.path.splitext(stem)[0] or stem
    return parent, unique_path(parent, f"{stem}.{fmt}")


# ---- gezme önbelleği ("arşivi klasör gibi aç") ----
ARCHIVE_CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                             "arbor", "archives")


def archive_cache_target(path, root):
    """Arşivin önbellekteki (yuvası, açılacağı klasör). Anahtar yol + boyut + değişme zamanı: arşiv değişirse
    eski kopya kullanılmaz."""
    st = os.stat(path)
    key = hashlib.sha1(f"{os.path.realpath(path)}\0{st.st_size}\0{st.st_mtime_ns}".encode()).hexdigest()[:20]
    slot = os.path.join(root, key)
    return slot, os.path.join(slot, os.path.basename(path))


def prune_archive_cache(root, max_age=7 * 86400):
    """Bir haftadan eski önbellek kopyalarını siler (salt okunur klasörler önce yazılabilir yapılır)."""
    cutoff = time.time() - max_age
    for n in os.listdir(root):
        d = os.path.join(root, n)
        try:
            if os.path.getmtime(d) < cutoff:
                for r, ds, _fs in os.walk(d):
                    for x in ds:
                        os.chmod(os.path.join(r, x), 0o700)
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass
