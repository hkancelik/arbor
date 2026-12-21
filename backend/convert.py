"""Sağ tık → Dönüştür: belgeleri, tabloları, sunuları, resimleri, PDF'leri, sesleri ve videoları güvenle dönüştürür.

Dönüştürücüler (LibreOffice, ImageMagick, ffmpeg, poppler, Ghostscript) karmaşık biçim çözücüleridir ve
geçmişte kötü niyetli dosyalarla kod çalıştırmaya varan açıklar çıkmıştır. Hepsi sandbox.py'deki bwrap
yalıtımıyla çalışır: ağ yoktur, ev klasörü ve D-Bus görünmez. Araç girdi dosyasını önceden açılmış bir
tanıtıcı üzerinden salt okunur görür (adı ve yolu araca hiç ulaşmaz, denetimden sonra dosya değiştirilemez);
yazabildiği tek yer boş bir çıktı klasörüdür. Arbor oradan yalnızca beklediği adlı, sıradan dosyaları alır.

Hangi biçimin hangi komutla üretileceği convert_formats.py'dedir; bu dosya yalnızca güvenlik katmanıdır.
"""
import os
import re
import select
import shutil
import signal
import stat
import subprocess
import tempfile
import time

from . import convert_formats as F
from .sandbox import _base_args, available
from .util import CLOUD_ROOT, HOME, KIOFUSE_RE, is_sensitive, natural_key, unique_path
from .i18n import tr, tr_dyn, trn

LABELS = F.LABELS
kind_of = F.kind_of

_DOC_IN = 200 << 20                   # belge, tablo, sunu, PDF, resim girdisi en çok 200 MB
_MEDIA_IN = 8 << 30                   # ses/video girdisi en çok 8 GB
_THREADS = str(max(1, (os.cpu_count() or 2) // 2))   # masaüstü takılmasın: çekirdeklerin yarısı
MAX_VIDEO_PIXELS = 7680 * 4320        # 8K'dan büyük video ya da kapak resmi çözülmez
MAX_DURATION = 12 * 3600              # 12 saatten uzun görünen ses/video reddedilir
_STREAM_CAP = 16 << 20                # araç stdout/stderr'e bundan fazla yazarsa durdurulur
_STALE = 7 * 3600                     # en uzun dönüşümden (6 sa) eski iş klasörleri yarıda kalmıştır


class ConvertError(OSError):
    pass


class Stopped(Exception):
    pass


# ---- menü ----
def targets_for(paths):
    """Seçili dosyaların hepsine uygulanabilecek hedef biçimler (ortak kesişim), menü sırasıyla."""
    if not paths or not available():
        return []
    common = None
    for p in paths:
        if F.kind_of(p) is None or not os.path.isfile(p) or _link_escapes(p):
            return []
        t = F.targets(p)
        common = t if common is None else [f for f in common if f in t]
    return [{"format": f, "label": tr_dyn(F.LABELS[f])} for f in common or []]


def info(paths):
    """Dönüştür menüsü ve ayarlar penceresi için: hedefler, her hedefin seçenekleri, birleştirme olanağı."""
    tg = targets_for(paths)
    kinds = {F.kind_of(p) for p in paths}
    kind = kinds.pop() if len(kinds) == 1 else ""
    for t in tg:
        t["options"] = F.options_for(kind, t["format"]) if kind else []
    merge = ""
    if available() and all(os.path.isfile(p) and not _link_escapes(p) for p in paths):
        mk = F.merge_kind(paths)
        merge = {"pdf": tr("PDF'leri tek PDF'te birleştir"), "image": tr("Tek PDF'te birleştir")}.get(mk, "")
    return {"targets": tg, "kind": kind, "merge": merge}


# ---- girdi ----
def _link_escapes(path, real=None):
    """Dosya, kendi klasörünün dışındaki bir şeyi gösteren bir bağlantı mı (ya da öyle bir bağlantıdan mı açıldı)?
    "rapor.docx → ~/.ssh/id_ed25519" gibi bir bağlantı arşivden, USB bellekten ya da paylaşılan bir klasörden
    gelebilir; dönüştürmek gizli dosyanın içeriğini bağlantının yanına, saldırganın görebileceği yere yazar."""
    try:
        real = real or os.path.realpath(path)
        here = os.path.realpath(os.path.dirname(os.path.abspath(path)))
    except (OSError, ValueError):
        return True
    return os.path.dirname(real) != here


def _open_input(path, media):
    """Girdiyi bir kez açar ve tanıtıcı üzerinden denetler; araç tam olarak bu dosyayı görür."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError as ex:
        raise ConvertError(tr("“%1” açılamadı: %2", os.path.basename(path), ex.strerror))
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ConvertError(tr("“%1” sıradan bir dosya değil", os.path.basename(path)))
        # açılan dosyanın gerçek yeri tanıtıcıdan okunur: denetimden sonra bağlantı değiştirilse de fark etmez
        if _link_escapes(path, os.readlink(f"/proc/self/fd/{fd}")):
            raise ConvertError(tr("“%1” başka bir klasördeki dosyayı gösteren bir bağlantı, dönüştürülmedi. Asıl dosyayı kendi klasöründe dönüştürün.", os.path.basename(path)))
        if st.st_size > (_MEDIA_IN if media else _DOC_IN):
            raise ConvertError(tr("“%1” dönüştürmek için çok büyük", os.path.basename(path)))
        return fd, st.st_size
    except BaseException:
        os.close(fd)
        raise


def _inner(i, path):
    """Aracın gördüğü ad: yalnızca sıra numarası ve uzantı. .md LibreOffice'e düz metin olarak verilir."""
    ext = F.ext_of(path)
    ext = {"md": "txt", "html": "htm"}.get(ext, ext)
    return f"/in/girdi-{i}.{ext}"


# ---- hedef klasör ----
def _remote(real):
    return real == CLOUD_ROOT or real.startswith(CLOUD_ROOT + "/") or bool(KIOFUSE_RE.match(real + "/"))


def _open_dest(dest, src_dir):
    """Hedef klasörü baştan açar; dönüşüm sürerken klasör yolu başka yere çevrilse de çıktı buraya yazılır.
    Kaynağın kendi klasörü dışında gizli/ayar klasörlerine (~/.config/autostart gibi) yazılmaz."""
    path = dest or src_dir
    try:
        dfd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError as ex:
        raise ConvertError(tr("Hedef klasör açılamadı: %1", ex.strerror))
    try:
        real = os.readlink(f"/proc/self/fd/{dfd}")
        if real != os.path.realpath(src_dir) and is_sensitive(real) and not _remote(real):
            raise ConvertError(tr("Gizli ya da ayar klasörlerine dönüştürülmez; başka bir klasör seçin"))
        if not os.access(f"/proc/self/fd/{dfd}", os.W_OK):
            raise ConvertError(tr("Hedef klasöre yazılamıyor"))
        return dfd
    except BaseException:
        os.close(dfd)
        raise


# ---- iş klasörü ----
def _work_root():
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache")
    root = os.path.join(base, "arbor", "donusum")
    os.makedirs(root, mode=0o700, exist_ok=True)
    # çöken ya da öldürülen bir Arbor'dan kalan iş klasörleri diskte birikmesin
    now = time.time()
    try:
        with os.scandir(root) as it:
            for e in it:
                if e.name.startswith("is-") and e.is_dir(follow_symlinks=False) \
                        and now - e.stat(follow_symlinks=False).st_mtime > _STALE:
                    _force_rmtree(e.path)
    except OSError:
        pass
    return root


def _force_rmtree(path):
    """Araç klasörlerin iznini 000 yapmış olsa da iş klasörünü siler (shutil.rmtree orada sessizce kalır)."""
    stack = [path]
    while stack:
        d = stack.pop()
        try:
            os.chmod(d, 0o700)
            with os.scandir(d) as it:
                for e in it:
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
        except OSError:
            pass
    shutil.rmtree(path, ignore_errors=True)


_FONT_DIRS = ("/usr/share/fonts", "/usr/local/share/fonts")   # yalıtımın içinden görünen yazı tipleri
_FONT_MAP_FACTOR = 4                  # LibreOffice her yazı tipini ölçümde birkaç kez eşler (ölçülen ~3 kat)
_FONT_ALLOWANCE_CAP = 16 << 30


def _font_bytes():
    total = 0
    for root in _FONT_DIRS:
        for d, _dirs, files in os.walk(root):
            for n in files:
                try:
                    total += os.lstat(os.path.join(d, n)).st_size
                except OSError:
                    pass
    return total


def _mem_limit(media):
    """Sanal bellek (RLIMIT_AS) sınırı. Belgelerde LibreOffice, sayfa stili için bir yazıcı kurarken kurulu
    bütün yazı tiplerini belleğe eşler; salt okunur dosya eşlemesi gerçek bellek tüketmez ama bu sınıra sayılır.
    Çok yazı tipli sistemlerde (Noto CJK vb.) sabit 3 GB'ı aşıp docx'i "source file could not be loaded"
    hatasıyla düşürüyordu; bu yüzden yazı tiplerinin boyutu kadar pay eklenir."""
    if media:
        return 4 << 30
    return (3 << 30) + min(_FONT_ALLOWANCE_CAP, _font_bytes() * _FONT_MAP_FACTOR)


def _limits(media):
    mem = _mem_limit(media)     # üst süreçte hesaplanır: fork sonrası çocukta dosya taranmaz

    def apply():
        import resource
        os.nice(10)       # dönüşüm arka plan işidir; masaüstüne ve diğer işlere öncelik verilir
        resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
        cpu = 4 * 3600 if media else 900
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
        fsize = (8 << 30) if media else (1 << 30)
        resource.setrlimit(resource.RLIMIT_FSIZE, (fsize, fsize))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    return apply


def _sandbox(scratch):
    """Ortak bwrap argümanları. /tmp RAM'de ve sınırlı; büyük resimlerin piksel önbelleği ve LibreOffice'in
    geçici dosyaları diskteki, boyutu izlenen /scratch'e gider."""
    args = _base_args()
    i = args.index("--tmpfs")
    args[i:i] = ["--size", str(512 << 20)]
    return args + ["--bind", scratch, "/scratch", "--setenv", "TMPDIR", "/scratch",
                   "--setenv", "MAGICK_TEMPORARY_PATH", "/scratch"]


def _binds(fds, inners):
    out = []
    for fd, inner in zip(fds, inners):
        out += ["--ro-bind-fd", str(fd), inner]
    return out


# ---- ön inceleme ----
def _inspect(sandbox, fd, inner, cmd, what):
    full = sandbox + ["--ro-bind-fd", str(fd), inner, "--chdir", "/tmp"] + cmd
    try:
        r = subprocess.run(full, pass_fds=(fd,), stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                           preexec_fn=_limits(False))
    except subprocess.TimeoutExpired:
        raise ConvertError(tr("Dosya incelenirken zaman aşımı oldu, dönüştürülmedi"))
    if r.returncode != 0:
        raise ConvertError(tr("Dosya okunamadı: geçerli bir %1 değil", what))
    return r.stdout.decode(errors="replace")


def _probe_media(sandbox, fd, inner):
    """Çözünürlük ve süre yalıtılmış ffprobe ile okunur. Birkaç yüz KB'lık 8192×8192 bir video ffmpeg'e
    gigabaytlarca bellek ayırtır; böyleleri baştan reddedilir. Süre ilerleme çubuğu için de kullanılır."""
    text = _inspect(sandbox, fd, inner, ["ffprobe", "-v", "error", "-protocol_whitelist", "file",
                                         "-show_entries", "stream=width,height:format=duration",
                                         "-of", "default=nw=1", inner], tr("ses ya da video dosyası"))
    vals = {}
    for line in text.splitlines()[:64]:
        k, _eq, v = line.partition("=")
        try:
            vals.setdefault(k, []).append(float(v))
        except ValueError:
            pass
    if any(w * h > MAX_VIDEO_PIXELS for w, h in zip(vals.get("width", []), vals.get("height", []))):
        raise ConvertError(tr("Video çözünürlüğü çok yüksek (8K'dan büyük), dönüştürülmedi"))
    durations = vals.get("duration", [])
    if any(d > MAX_DURATION for d in durations):
        raise ConvertError(tr("Dosya 12 saatten uzun görünüyor, dönüştürülmedi"))
    return durations[0] if durations else None


def _probe_pages(sandbox, fd, inner):
    text = _inspect(sandbox, fd, inner, ["pdfinfo", inner], "PDF")
    m = re.search(r"^Pages:\s+(\d+)", text, re.M)
    return int(m[1]) if m else None


# ---- çalıştırma ----
def _dir_bytes(d):
    """İş klasörünün tamamı, alt klasörler dahil. Seyrek dosyalar (truncate) da tam boyutuyla sayılır:
    hedefe kopyalanınca gerçekten o kadar yer kaplarlar."""
    total, stack = 0, [d]
    while stack:
        try:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    total += max(st.st_size, st.st_blocks * 512)
                    if stat.S_ISDIR(st.st_mode):
                        stack.append(e.path)
        except OSError:
            pass
    return total


def _count(outdir, pattern):
    try:
        return sum(1 for n in os.listdir(outdir) if pattern.match(n))
    except OSError:
        return 0


def _run(argv, fds, media, work, outdir, out_limit, should_stop, on_progress, mode, total, pattern=None):
    """Aracı çalıştırır. mode: "ffmpeg" (total = süre sn), "pages" (total = sayfa, expect deseni ile sayılır)
    ya da None (ilerleme bilinmiyor)."""
    timeout = 6 * 3600 if media else 600     # 300 sayfalık bir PDF → PNG yüklü makinede birkaç dakika sürebilir
    p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         pass_fds=tuple(fds), preexec_fn=_limits(media), start_new_session=True)
    start = time.monotonic()
    err_tail = out_buf = b""
    last_check = 0.0
    read_total = 0
    if mode is None or not total:
        on_progress(None)
    try:
        streams = {p.stdout.fileno(): "out", p.stderr.fileno(): "err"}
        while streams or p.poll() is None:
            if should_stop():
                raise Stopped()
            now = time.monotonic()
            if now - start > timeout:
                raise ConvertError(tr("Dönüştürme çok uzun sürdü, durduruldu"))
            if now - last_check > 0.2:
                last_check = now
                if _dir_bytes(work) > out_limit:
                    raise ConvertError(tr("Dönüştürme beklenenden çok büyük bir çıktı üretti, durduruldu"))
                if mode == "pages" and total:
                    on_progress(min(0.99, _count(outdir, pattern) / total))
            if not streams:
                time.sleep(0.1)
                continue
            r, _w, _x = select.select(list(streams), [], [], 0.2)
            for f in r:
                chunk = os.read(f, 65536)
                if not chunk:
                    del streams[f]
                    continue
                read_total += len(chunk)
                if read_total > _STREAM_CAP:
                    # ffmpeg'in ilerleme satırları dakikada birkaç KB'tır; sel, Arbor'un kendisini yorar
                    raise ConvertError(tr("Dönüştürücü anlamsız miktarda çıktı üretti, durduruldu"))
                if streams[f] == "err":
                    err_tail = (err_tail + chunk)[-4096:]
                elif mode == "ffmpeg" and total:
                    out_buf = (out_buf + chunk)[-4096:]
                    m = None
                    for m in re.finditer(rb"out_time_us=(\d+)", out_buf):
                        pass
                    if m:
                        on_progress(min(0.99, int(m[1]) / 1e6 / total))
    except BaseException:
        _kill(p)
        raise
    finally:
        p.stdout.close()
        p.stderr.close()
    if p.returncode != 0:
        lines = [ln for ln in err_tail.decode(errors="replace").splitlines() if ln.strip()]
        why = lines[-1][:200] if lines else tr("araç %1 koduyla çıktı", p.returncode)
        raise ConvertError(tr("Dönüştürülemedi: %1", why))


def _kill(p):
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        pass
    try:
        p.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


# ---- çıktı ----
def _take(outdir, name, limit):
    """Çıktı klasöründen yalnızca beklenen adlı, sıradan, tek bağlantılı dosyayı kabul eder; boyutunu döndürür."""
    try:
        st = os.lstat(os.path.join(outdir, name))
    except OSError:
        return 0
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size == 0 or st.st_size > limit:
        return 0
    return st.st_size


def _move_out(src, size, name, dir_fd):
    """Doğrulanmış çıktıyı hedef klasöre (tanıtıcıyla) kopyalar; hedef yeni oluşturulur, var olan bir şeyin
    üzerine yazılmaz ve denetlenen boyuttan fazlası kopyalanmaz."""
    fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size != size:
            raise ConvertError(tr("Dönüştürücünün çıktısı denetimden sonra değişti, alınmadı"))
        out = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644, dir_fd=dir_fd)
        try:
            left = size
            while left > 0:
                buf = os.read(fd, min(1 << 20, left))
                if not buf:
                    break
                os.write(out, buf)
                left -= len(buf)
        except BaseException:
            os.close(out)
            os.remove(name, dir_fd=dir_fd)
            raise
        os.close(out)
    finally:
        os.close(fd)


def _short(stem, limit=200):
    """Ad, ek ve " (2)" sığsın diye UTF-8 bayt olarak kısaltılır (dosya adı en çok 255 bayt)."""
    b = stem.encode()
    return stem if len(b) <= limit else b[:limit].decode(errors="ignore").rstrip() + "…"


def _collect(label, stem, fmt, expect, outdir, dfd, out_limit, min_gain=0):
    here = os.readlink(f"/proc/self/fd/{dfd}")
    at = f"/proc/self/fd/{dfd}"        # ad seçimi ve yazma hep açık klasör tanıtıcısı üzerinden
    if isinstance(expect, str):
        size = _take(outdir, expect, out_limit)
        if not size:
            raise ConvertError(tr("“%1” dönüştürülemedi (araç geçerli bir çıktı üretmedi)", label))
        if min_gain and size >= min_gain:
            raise ConvertError(tr("“%1” zaten küçük, daha fazla küçültülemedi", label))
        pages = [(expect, size)]
    else:
        # PDF → sayfa resimleri
        names = sorted((n for n in os.listdir(outdir) if expect.match(n)), key=lambda n: int(re.sub(r"\D", "", n)))
        pages = [(n, _take(outdir, n, out_limit)) for n in names[:F.MAX_PAGES]]
        pages = [(n, sz) for n, sz in pages if sz]
        if not pages:
            raise ConvertError(tr("“%1” dönüştürülemedi (sayfa üretilmedi)", label))
    total = sum(sz for _n, sz in pages)
    st = os.fstatvfs(dfd)
    if total > out_limit or total > st.f_bavail * st.f_frsize * 0.95:
        raise ConvertError(tr("Dönüştürülen dosya için hedef klasörde yeterli yer yok"))
    out = F.out_ext(fmt)
    if len(pages) == 1:
        name = os.path.basename(unique_path(at, F.output_name(stem, fmt) if isinstance(expect, str) else f"{stem}.{out}"))
        _move_out(os.path.join(outdir, pages[0][0]), pages[0][1], name, dfd)
        return os.path.join(here, name)
    folder = os.path.basename(unique_path(at, F.pages_folder(stem, out)))
    os.mkdir(folder, 0o755, dir_fd=dfd)
    try:
        ffd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dfd)
        try:
            width = len(str(len(pages)))
            for i, (n, sz) in enumerate(pages, 1):
                _move_out(os.path.join(outdir, n), sz, f"{stem}-{i:0{width}d}.{out}", ffd)
        finally:
            os.close(ffd)
    except BaseException:
        shutil.rmtree(folder, dir_fd=dfd, ignore_errors=True)
        raise
    return os.path.join(here, folder)


# ---- dışa açık işlevler ----
def _execute(paths, kind, fmt, opts, dest, should_stop, on_progress, merge):
    if not available():
        raise ConvertError(tr("Dönüştürme için bubblewrap (bwrap) gerekli"))
    media = F.is_media(kind, fmt)
    src_dir = os.path.dirname(os.path.abspath(paths[0]))
    dfd = _open_dest(dest, src_dir)
    fds = []
    try:
        size = 0
        for p in paths:
            fd, sz = _open_input(p, media)
            fds.append(fd)
            size += sz
        if merge and size > _DOC_IN:
            raise ConvertError(tr("Seçilen dosyalar birleştirmek için çok büyük"))
        inners = [_inner(i, p) for i, p in enumerate(paths, 1)]
        if merge:
            cmd, expect, mode = F.merge_plan(kind, inners)
        else:
            cmd, expect, mode = F.plan(kind, F.ext_of(paths[0]), fmt, inners[0], opts, _THREADS)
        work = tempfile.mkdtemp(prefix="is-", dir=_work_root())
        try:
            outdir, scratch = os.path.join(work, "out"), os.path.join(work, "gecici")
            os.mkdir(outdir, 0o700)
            os.mkdir(scratch, 0o700)
            sandbox = _sandbox(scratch)
            total = None
            if media:
                total = _probe_media(sandbox, fds[0], inners[0])
            elif mode == "pages":
                pages = _probe_pages(sandbox, fds[0], inners[0])
                if pages:
                    total = max(1, min(pages, opts["last"]) - opts["first"] + 1)
                    if opts["first"] > pages:
                        raise ConvertError(tr("PDF'te %1 sayfa var; %2. sayfadan başlanamaz", pages, opts['first']))
            free = shutil.disk_usage(work).free
            if free < max(size, 64 << 20):
                raise ConvertError(tr("Diskte dönüşüm için yeterli boş alan yok"))
            out_limit = min((8 << 30) if media else (1 << 30), int(free * 0.9))
            argv = sandbox + _binds(fds, inners) + ["--bind", outdir, "/out", "--chdir", "/tmp"] + cmd
            _run(argv, fds, media, work, outdir, out_limit, should_stop, on_progress, mode, total,
                 expect if mode == "pages" else None)
            if merge:
                first = os.path.basename(paths[0])
                stem = _short(os.path.basename(src_dir) or (first.rsplit(".", 1)[0] or first))
                label = trn("%n dosya", len(paths))
            else:
                label = os.path.basename(paths[0])
                stem = _short(label.rsplit(".", 1)[0] or label)
            min_gain = size if fmt == "pdf-small" else 0
            return _collect(label, stem, "pdf" if merge else fmt, expect, outdir, dfd, out_limit, min_gain)
        finally:
            _force_rmtree(work)
    finally:
        for fd in fds:
            os.close(fd)
        os.close(dfd)


def convert(path, fmt, should_stop, on_progress, opts=None, dest=None):
    """Tek bir dosyayı dönüştürür; oluşan yolu döndürür. should_stop() True olursa araç öldürülür.
    on_progress(oran) ilerlemeyi, on_progress(None) ilerlemenin bilinmediğini bildirir."""
    kind = F.kind_of(path)
    if kind is None or fmt not in F.targets(path):
        raise ConvertError(tr("“%1” %2 biçimine dönüştürülemez", os.path.basename(path), tr_dyn(F.LABELS.get(fmt, 'bu'))))
    return _execute([path], kind, fmt, F.clean_options(opts), dest, should_stop, on_progress, False)


def merge(paths, should_stop, on_progress, dest=None):
    """Resimleri ya da PDF'leri ad sırasıyla tek bir PDF'te birleştirir."""
    paths = sorted(paths, key=lambda p: natural_key(os.path.basename(p)))
    kind = F.merge_kind(paths)
    if kind is None:
        raise ConvertError(tr("Bu dosyalar tek PDF'te birleştirilemez"))
    return _execute(paths, kind, "pdf", F.clean_options(None), dest, should_stop, on_progress, True)
