"""Dosya işlemlerinin kendisi: kopyalama, taşıma, çoğaltma, kalıcı silme (iş parçacığındaki _Job'un
yöntemleri) ve çöp, sembolik bağ, toplu adlandırma yardımcıları.

Arayüzden bağımsızdır: sinyal, geri alma kaydı ve bildirim FileOps'ta (ops.py) kalır; buradaki işlevler yalnızca
dosya sistemine dokunur ve sonucu döndürür. `FileJobMixin`, ops_jobs._Job'a karışır; ilerleme sayaçlarını
(`_done`, `_bytes_done`, `_current`…) ve `_tick`/`_measure`'ı ondan bekler."""
import os
import re
import shutil
import stat
import time

from PySide6.QtCore import QFile, QUrl

from . import util
from .i18n import tr, trn
from .util import open_regular, unique_path


class Cancelled(Exception):
    pass


def _same_device(a, b):
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return False


def _is_dir(p):
    return os.path.isdir(p) and not os.path.islink(p)


def _inside(child, parent):
    child, parent = os.path.realpath(child), os.path.realpath(parent)
    return child == parent or child.startswith(parent.rstrip("/") + "/")


class FileJobMixin:
    """_Job'un kopyala / taşı / çoğalt / sil adımları."""

    def _copy_file(self, s, d):
        self._current = s
        if os.path.islink(s):
            os.symlink(os.readlink(s), d)
            self._files_done += 1
            return
        mode = os.lstat(s).st_mode
        if stat.S_ISFIFO(mode):
            # boru açılırsa yazan biri gelene dek beklenir; içeriği değil kendisi yeniden oluşturulur
            os.mkfifo(d, stat.S_IMODE(mode))
            self._files_done += 1
            return
        if not stat.S_ISREG(mode):
            raise OSError(tr("“%1” özel bir dosya (aygıt ya da soket), kopyalanmadı", os.path.basename(s)))
        try:
            with open_regular(s) as fi, open(d, "wb") as fo:
                fdi, fdo = fi.fileno(), fo.fileno()
                use_range = True
                while True:
                    self._tick()
                    n = 0
                    if use_range:
                        try:
                            n = os.copy_file_range(fdi, fdo, 8 << 20)
                        except OSError:
                            use_range = False
                    if not use_range:
                        buf = fi.read(1 << 20)
                        n = len(buf)
                        if n:
                            fo.write(buf)
                    if n == 0:
                        break
                    self._done += n
                    self._bytes_done += n
            shutil.copystat(s, d, follow_symlinks=False)
            self._files_done += 1
        except BaseException:
            try:
                os.remove(d)
            except OSError:
                pass
            raise

    @staticmethod
    def _trash(path):
        if not QFile(path).moveToTrash():
            raise OSError(tr("“%1” değiştirilemedi: çöpe taşınamadı", os.path.basename(path)))

    def _target(self, s, out):
        """Hedef yolu ve birleştirme gerekip gerekmediğini döndürür; atlanacaksa (None, False)."""
        name = os.path.basename(s.rstrip("/"))
        d = os.path.join(self.dest, name)
        if not os.path.lexists(d):
            return d, False
        if os.path.abspath(d) == os.path.abspath(s):
            return unique_path(self.dest, name), False
        act = self.decisions.get(name, "keep")
        if act == "skip":
            out["skipped"] += 1
            return None, False
        if act == "replace":
            out["replaced"] += 1
            if _is_dir(s) and _is_dir(d):
                return d, True
            self._trash(d)
            return d, False
        return unique_path(self.dest, name), False

    def _copy_any(self, s, d, merge=False):
        """merge: d zaten var olan bir klasör; içerik birleştirilir, çakışan dosyalar çöpe gider."""
        self._label = os.path.basename(s)
        if _is_dir(s):
            if not (merge and _is_dir(d)):
                os.makedirs(d)
            self._done += 1
            with os.scandir(s) as it:
                children = list(it)
            for de in children:
                cd = os.path.join(d, de.name)
                child_merge = False
                if merge and os.path.lexists(cd):
                    if _is_dir(de.path) and _is_dir(cd):
                        child_merge = True
                    else:
                        self._trash(cd)
                self._copy_any(de.path, cd, child_merge)
            shutil.copystat(s, d)
        else:
            self._current = s
            self._copy_file(s, d)

    def _merge_move(self, s, d):
        with os.scandir(s) as it:
            children = list(it)
        same = _same_device(s, d)
        for de in children:
            cd = os.path.join(d, de.name)
            if os.path.lexists(cd):
                if _is_dir(de.path) and _is_dir(cd):
                    self._merge_move(de.path, cd)
                    continue
                self._trash(cd)
            if same:
                self._current = de.path
                os.rename(de.path, cd)
                self._done += 1
                self._files_done += 1
            else:
                self._copy_any(de.path, cd)
                if _is_dir(de.path):
                    shutil.rmtree(de.path)
                else:
                    os.remove(de.path)
            self._tick()
        os.rmdir(s)

    def _do_copy(self, out):
        self._bytes_total = self._measure(self.sources)
        self._total = max(1, self._bytes_total)
        for s in self.sources:
            if os.path.isdir(s) and _inside(self.dest, s):
                out["errors"].append(tr("“%1” kendi içine kopyalanamaz.", os.path.basename(s)))
                continue
            try:
                d, merge = self._target(s, out)
                if d is None:
                    continue
                self._copy_any(s, d, merge)
                out["pairs"].append((s, d))
            except Cancelled:
                raise
            except OSError as ex:
                out["errors"].append(f"{os.path.basename(s)}: {ex.strerror or ex}")
        self._tick(True)

    def _do_duplicate(self, out):
        """Aynı klasörde kopya: her öğe kendi klasöründe benzersiz ada ("ad (2).ext") kopyalanır, çakışma sorulmaz.
        Kopyalama _copy_any ile yapılır: bağlantılar izlenmez, FIFO yeniden oluşturulur, aygıt/soket kopyalanmaz."""
        self._bytes_total = self._measure(self.sources)
        self._total = max(1, self._bytes_total)
        for s in self.sources:
            s = s.rstrip("/")
            d = unique_path(os.path.dirname(s), os.path.basename(s))
            created = False
            try:
                try:
                    if _is_dir(s):
                        os.mkdir(d)          # var olan bir klasöre karışmasın: yoksa hata verir
                        created = True
                        self._copy_any(s, d, merge=True)
                    else:
                        self._copy_any(s, d)
                except BaseException:
                    if created:              # yarım kalan kopya (iptal ya da hata) geride kalmasın
                        shutil.rmtree(d, ignore_errors=True)
                    raise
                out["pairs"].append((s, d))
            except Cancelled:
                raise
            except OSError as ex:
                out["errors"].append(f"{os.path.basename(s)}: {ex.strerror or ex}")
        self._tick(True)

    def _move_one(self, s, d, out, merge=False):
        try:
            if merge:
                self._merge_move(s, d)
            elif _same_device(s, os.path.dirname(d)):
                self._current = s
                os.rename(s, d)
                self._done += 1
                self._files_done += 1
            else:
                self._copy_any(s, d)
                if os.path.isdir(s) and not os.path.islink(s):
                    shutil.rmtree(s)
                else:
                    os.remove(s)
            out["pairs"].append((s, d))
        except Cancelled:
            raise
        except OSError as ex:
            out["errors"].append(f"{os.path.basename(s)}: {ex.strerror or ex}")

    def _do_move(self, out):
        cross = [s for s in self.sources if not _same_device(s, self.dest)]
        self._bytes_total = self._measure(cross)
        self._files_total += len(self.sources) - len(cross)
        self._total = self._bytes_total + len(self.sources)
        for s in self.sources:
            if os.path.dirname(s.rstrip("/")) == self.dest.rstrip("/"):
                continue
            if os.path.isdir(s) and _inside(self.dest, s):
                out["errors"].append(tr("“%1” kendi içine taşınamaz.", os.path.basename(s)))
                continue
            self._label = os.path.basename(s)
            try:
                d, merge = self._target(s, out)
            except OSError as ex:
                out["errors"].append(str(ex))
                continue
            if d is not None:
                self._move_one(s, d, out, merge)
            self._tick()
        self._tick(True)

    def _do_movepairs(self, out):
        self._total = len(self.pairs)
        self._files_total = len(self.pairs)
        for cur, orig in self.pairs:
            target = orig if not os.path.lexists(orig) else unique_path(
                os.path.dirname(orig), os.path.basename(orig))
            self._move_one(cur, target, out)
            self._tick()
        self._tick(True)

    def _do_delete(self, out):
        self._total = max(1, len(self.sources))
        self._files_total = len(self.sources)
        for s in self.sources:
            self._label = os.path.basename(s)
            self._current = s
            try:
                if os.path.isdir(s) and not os.path.islink(s):
                    shutil.rmtree(s)
                else:
                    os.remove(s)
                out["pairs"].append((s, None))
            except OSError as ex:
                out["errors"].append(f"{os.path.basename(s)}: {ex.strerror or ex}")
            self._done += 1
            self._files_done += 1
            self._tick()
        self._tick(True)


# ---- sembolik bağ ----
def link_name(path):
    """"rapor.pdf" → "rapor (bağlantı).pdf": uzantı korunur ki bağlantı aynı uygulamayla açılsın."""
    name = os.path.basename(path.rstrip("/"))
    if _is_dir(path) or name.startswith(".") and name.count(".") == 1:
        stem, ext = name, ""
    else:
        stem, ext = os.path.splitext(name)
        if stem.endswith(".tar"):
            stem, ext = stem[:-4], ".tar" + ext
    return f"{stem} ({tr('bağlantı')}){ext}"


def make_links(pairs):
    """pairs: [(kaynak, hedef klasör, ad)]. Mutlak hedefli sembolik bağlar kurar: (oluşanlar, hata iletileri)."""
    made, errors = [], []
    for src, dest, name in pairs:
        link = unique_path(dest, name)
        try:
            os.symlink(os.path.abspath(src), link)
            made.append(link)
        except OSError as ex:
            errors.append(f"{os.path.basename(src)}: {ex.strerror or ex}")
    return made, errors


# ---- çöp ----
def apply_chmod(paths, mode, recursive=False):
    """Seçili yolların izin bitlerini (0o777 maskesi) değiştirir; sembolik bağları asla izlemez."""
    mode = int(mode) & 0o777
    changed, errors = [], []
    seen, walked = set(), set()

    def touch(target):
        key = os.path.abspath(target)
        if key in seen:
            return
        seen.add(key)
        if os.path.islink(key):
            return
        try:
            old_mode = stat.S_IMODE(os.lstat(key).st_mode)
            new_mode = (old_mode & 0o7000) | mode
            if new_mode != old_mode:
                os.chmod(key, new_mode)
                changed.append((key, old_mode, new_mode))
        except OSError as ex:
            errors.append(f"{os.path.basename(key.rstrip('/')) or key}: {ex.strerror or ex}")

    def walk_err(ex):
        name = ex.filename or ""
        errors.append(f"{os.path.basename(name.rstrip('/')) or name}: {ex.strerror or ex}")

    for raw in paths:
        p = os.path.abspath(raw)
        if os.path.islink(p):
            continue
        if recursive and os.path.isdir(p):
            if p in walked:
                continue
            walked.add(p)
            try:
                cur_mode = stat.S_IMODE(os.lstat(p).st_mode)
            except OSError as ex:
                errors.append(f"{os.path.basename(p.rstrip('/')) or p}: {ex.strerror or ex}")
                continue
            restricting = (mode & 0o500) < (cur_mode & 0o500)
            if not restricting:
                touch(p)
            for root, dirs, files in os.walk(p, topdown=not restricting, followlinks=False, onerror=walk_err):
                if not restricting:
                    dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root, d))]
                    for d in dirs:
                        touch(os.path.join(root, d))
                for f in files:
                    touch(os.path.join(root, f))
                if restricting:
                    touch(root)
        else:
            touch(p)
    return changed, errors


def trash_paths(paths):
    """Öğeleri çöpe taşır: ([(özgün yol, çöpteki yol)], taşınamayanların adları)."""
    done, errors = [], []
    for p in paths:
        f = QFile(p)
        if f.moveToTrash():
            done.append((p, f.fileName()))
        else:
            errors.append(os.path.basename(p))
    return done, errors


def restore_trashed(trashed, orig):
    trashed = trashed.rstrip("/")
    target = orig if not os.path.lexists(orig) else unique_path(
        os.path.dirname(orig), os.path.basename(orig))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if _same_device(trashed, os.path.dirname(target)):
        os.rename(trashed, target)
    else:
        shutil.move(trashed, target)
    info = os.path.join(os.path.dirname(os.path.dirname(trashed)), "info",
                        os.path.basename(trashed) + ".trashinfo")
    try:
        os.remove(info)
    except OSError:
        pass
    return target


def trashinfo_original(trashed):
    """Çöpteki öğenin .trashinfo kaydındaki özgün yol; kayıtta/düzende yol yoksa None, okunamazsa OSError."""
    trashed = trashed.rstrip("/")
    files = os.path.dirname(trashed)
    base = os.path.dirname(files)
    if os.path.basename(files) != "files":
        return None
    name = os.path.basename(base)
    if name == "Trash":
        topdir = None
    elif name.startswith(".Trash-"):
        topdir = os.path.dirname(base)
    elif os.path.basename(os.path.dirname(base)) == ".Trash":
        topdir = os.path.dirname(os.path.dirname(base))
    else:
        return None
    info = os.path.join(base, "info", os.path.basename(trashed) + ".trashinfo")
    if os.path.islink(info):
        return None
    with open_regular(info, "r", encoding="utf-8", errors="replace") as fh:
        raw = next((QUrl.fromPercentEncoding(l[5:].strip().encode())
                    for l in fh if l.startswith("Path=")), None)
    if not raw:
        return None
    if not os.path.isabs(raw):
        if topdir is None:
            return None
        norm = os.path.normpath(os.path.join(topdir, raw))
        top_norm = os.path.normpath(topdir)
        if norm != top_norm and not norm.startswith(top_norm.rstrip("/") + "/"):
            return None
        return norm
    return os.path.normpath(raw)


def trash_contents():
    """Çöpü boşaltırken silinecek her şey: dosyalar, kayıtları, yarım silinenler ve klasör boyutu önbelleği."""
    targets = []
    seen = set()
    for files_dir in util.all_trash_files_dirs():
        base = os.path.dirname(files_dir.rstrip("/"))
        key = os.path.abspath(base)
        if key in seen:
            continue
        seen.add(key)
        for sub in ("files", "info", "expunged"):
            d = os.path.join(base, sub)
            if os.path.isdir(d):
                try:
                    targets += [os.path.join(d, n) for n in os.listdir(d)]
                except OSError:
                    pass
        dirsizes = os.path.join(base, "directorysizes")
        if os.path.exists(dirsizes):
            targets.append(dirsizes)
    return targets


# ---- toplu yeniden adlandırma ----
def batch_names(paths, o):
    """o: mode ("replace"|"template"), find, replace, regex, case, template, start, pad, keepExt"""
    out = []
    n = int(o.get("start", 1) or 1)
    pad = int(o.get("pad", 0) or 0)
    keep_ext = o.get("keepExt", True)
    rx = None
    if o.get("mode") == "replace" and o.get("find"):
        flags = 0 if o.get("case") else re.IGNORECASE
        try:
            rx = re.compile(o["find"] if o.get("regex") else re.escape(o["find"]), flags)
        except re.error as ex:
            return [{"old": os.path.basename(p), "new": os.path.basename(p), "error": tr("Geçersiz desen: %1", ex)} for p in paths]
    for i, p in enumerate(paths):
        old = os.path.basename(p.rstrip("/"))
        is_dir = os.path.isdir(p)
        stem, ext = (old, "") if is_dir or not keep_ext else os.path.splitext(old)
        if o.get("mode") == "template":
            try:
                mtime = time.strftime("%Y-%m-%d", time.localtime(os.lstat(p).st_mtime))
            except OSError:
                mtime = ""
            num = str(n + i).zfill(pad) if pad else str(n + i)
            new_stem = (o.get("template") or "{ad}").replace("{ad}", stem).replace("{name}", stem).replace("{n}", num).replace("{tarih}", mtime).replace("{date}", mtime)
        elif rx is not None:
            try:
                new_stem = rx.sub(o.get("replace", ""), stem)
            except (re.error, IndexError) as ex:      # "\\1" gibi olmayan bir gruba başvuru
                return [{"old": os.path.basename(q.rstrip("/")), "new": os.path.basename(q.rstrip("/")),
                         "error": tr("Geçersiz desen: %1", ex)} for q in paths]
        else:
            new_stem = stem
        case = o.get("caseMode", "")
        if case == "lower":
            new_stem = new_stem.lower()
        elif case == "upper":
            new_stem = new_stem.upper()
        elif case == "title":
            new_stem = new_stem.title()
        out.append({"old": old, "new": (new_stem + ext).strip(), "error": ""})
    seen = {}
    for p, r in zip(paths, out):
        parent = os.path.dirname(p.rstrip("/"))
        key = (parent, r["new"])
        if not r["new"] or "/" in r["new"]:
            r["error"] = tr("Geçersiz ad")
        elif key in seen:
            r["error"] = tr("Aynı ad iki kez çıkıyor")
            seen[key]["error"] = r["error"]
        else:
            seen[key] = r
            others = {os.path.basename(x.rstrip("/")) for x in paths if os.path.dirname(x.rstrip("/")) == parent}
            if r["new"] != r["old"] and os.path.lexists(os.path.join(parent, r["new"])) and r["new"] not in others:
                r["error"] = tr("Bu adda bir öğe zaten var")
    return out


def rename_in_two_phases(moves):
    """moves: [(eski yol, yeni yol)]. Önce geçici adlara, sonra hedeflere taşır; böylece adlar yer değiştirebilir.
    Ya hep ya hiç: hata olursa hedefe ulaşmış olanlar da eski adına döner ve hata iletisi döner; başarıda boş
    dizgi. Önizlemeden sonra araya giren bir dosyanın üzerine yazılmaz."""
    temps, placed = [], []
    try:
        for i, (src, dst) in enumerate(moves):
            tmp = os.path.join(os.path.dirname(src), f".arbor-ad-{os.getpid()}-{i}")
            if os.path.lexists(tmp):
                raise FileExistsError(17, os.strerror(17), tmp)
            os.rename(src, tmp)
            temps.append((tmp, src, dst))
        for tmp, _src, dst in temps:
            if os.path.lexists(dst):
                raise FileExistsError(17, os.strerror(17), dst)
            os.rename(tmp, dst)
            placed.append((tmp, dst))
    except OSError as ex:
        # adlar yer değiştirmiş olabileceği için geri dönüş de iki aşamalıdır (önce geçici ada, sonra özgün ada)
        stuck = 0
        for tmp, dst in reversed(placed):
            try:
                os.rename(dst, tmp)
            except OSError:
                stuck += 1
        for tmp, src, _dst in temps:
            try:
                if os.path.lexists(tmp) and not os.path.lexists(src):
                    os.rename(tmp, src)
                elif os.path.lexists(tmp):
                    stuck += 1
            except OSError:
                stuck += 1
        msg = ex.strerror or str(ex)
        return msg + (trn(" (%n öğe eski adına döndürülemedi)", stuck) if stuck else "")
    return ""
