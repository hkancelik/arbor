"""Klasör içeriğini QML'e sunan model: arka planda yükleme, sıralama, süzme, seçim, arama."""
import atexit
import fnmatch
import os
import stat
import shutil
import time
from datetime import datetime

from PySide6.QtCore import (QAbstractListModel, QFileSystemWatcher, QMimeDatabase, QModelIndex,
                            QThread, QTimer, Property, Qt, Signal, Slot)
from PySide6.QtQml import QmlElement

from . import mediadates
from .apps import desktop_entry, is_trusted_desktop
from .gitinfo import git_info
from . import searchquery
from .tags import read_tags
from . import util
from .util import (AYLAR_UZUN, bus, SPECIAL_DIRS, display_label, fmt_size, fmt_time, fold, fold_regex, natural_key,
                   open_regular, special_icon)
from .i18n import tr, tr_dyn

QML_IMPORT_NAME = "Arbor"
QML_IMPORT_MAJOR_VERSION = 1

ROLE_NAMES = ["name", "label", "path", "isDir", "size", "sizeText", "modifiedText", "mtime", "kind",
              "mime", "icon", "hidden", "link", "selected", "rel", "thumbable", "git", "snippet", "tags", "groupLabel"]
ROLES = {Qt.UserRole + 1 + i: n.encode() for i, n in enumerate(ROLE_NAMES)}
ROLE_ID = {n: Qt.UserRole + 1 + i for i, n in enumerate(ROLE_NAMES)}

PARTIAL_EXT = (".part", ".crdownload", ".opdownload", ".download", ".partial")


def is_partial(name):
    return name.lower().endswith(PARTIAL_EXT)


def time_group(ts):
    """Akıllı görünümdeki zaman başlığı: Bugün, Dün, Bu hafta, Bu ay, ay adı ya da yıl."""
    d = datetime.fromtimestamp(ts)
    now = datetime.now()
    days = (now.date() - d.date()).days
    if days <= 0:
        return tr("Bugün")
    if days == 1:
        return tr("Dün")
    if days < 7:
        return tr("Bu hafta")
    if (d.year, d.month) == (now.year, now.month):
        return "Bu ay"
    if d.year == now.year:
        return tr_dyn(AYLAR_UZUN[d.month - 1])
    return f"{tr_dyn(AYLAR_UZUN[d.month - 1])} {d.year}"


def ago_text(ts):
    sec = max(0, int(time.time() - ts))
    if sec < 60:
        return tr("az önce")
    if sec < 3600:
        return tr("%1 dk önce", sec // 60)
    if sec < 86400:
        return tr("%1 sa önce", sec // 3600)
    return fmt_time(ts)


HAS_PDFTOPPM = shutil.which("pdftoppm") is not None
HAS_FFMPEGTHUMB = shutil.which("ffmpegthumbnailer") is not None


def is_thumbable(mime, size):
    if mime.startswith("image/"):
        return size < 150 * 1024 * 1024 and mime not in ("image/x-xcf", "image/vnd.djvu")
    if mime.startswith("video/"):
        return HAS_FFMPEGTHUMB
    if mime == "application/pdf":
        return HAS_PDFTOPPM
    return False


_EXT_OK = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+_-")


def file_icon(mt, name, mime=None, label=None):
    """Dosya simgesi adı: Arbor'un dosya nesnesi ("arbor-file:<mime>:<UZANTI>"), ardından sistem adları yedek.
    Uzantı tür etiketi olur (label verilirse o); adresi bozabilecek karakter taşıyorsa (":", "|", "#"…) etiketsiz kalır."""
    from .fileicons import PREFIX
    ext = label if label is not None else os.path.splitext(name)[1][1:].upper()
    if not set(ext) <= _EXT_OK:
        ext = ""
    return f"{PREFIX}{mime or mt.name()}:{ext}|{mt.iconName()}|{mt.genericIconName()}|text-x-generic"


def desktop_file_icon(mt, name):
    """Uygulama kısayolu: çalıştırılabilir bir şey, Arbor'un cam kutusu (paket ailesi); "DESKTOP" hapa sığmaz → "APP"."""
    return file_icon(mt, name, "application/x-executable", "APP")


class Entry:
    __slots__ = ("name", "label", "path", "is_dir", "size", "mtime", "mime", "icon", "kind",
                 "hidden", "link", "rel", "thumb", "git", "snippet", "tags", "pending", "reg")


def _fill_type(e, mdb):
    """Dosya türü: MIME adı, tür metni, simge ve küçük resim bilgisi. Taramanın en pahalı adımı bu
    (dosya başına yüzlerce mikrosaniye), bu yüzden listeleme sırasında ertelenebilir."""
    path = e.path
    mt = mdb.mimeTypeForFile(path, QMimeDatabase.MatchMode.MatchExtension)
    if mt.isDefault() and e.size < 4 * 1024 * 1024 and e.reg:
        mt = mdb.mimeTypeForFile(path, QMimeDatabase.MatchMode.MatchDefault)
    e.mime = mt.name()
    e.kind = mt.comment() or tr("Dosya")
    e.icon = file_icon(mt, e.name)
    e.thumb = is_thumbable(e.mime, e.size) and e.reg
    if e.mime == "application/x-desktop" and e.reg:
        e.icon = desktop_file_icon(mt, e.name)
        # güvenilmeyen kısayol kendi adını ve simgesini taşıyamaz: "Fatura.pdf" kılığına girmesin
        d = desktop_entry(path) if is_trusted_desktop(path) else None
        if not d:
            e.kind = tr("Güvenilmeyen uygulama kısayolu")
        if d:
            if d["icon"]:
                e.icon = d["icon"] + "|" + e.icon
            if d["name"]:
                e.label = display_label(d["name"])
            e.kind = tr("Uygulama kısayolu")
    e.pending = False


_MDB = None


def resolve(e):
    """Ertelenmiş tür bilgisini tamamlar (yalnızca ana iş parçacığında çağrılır)."""
    global _MDB
    if e.pending:
        if _MDB is None:
            _MDB = QMimeDatabase()
        _fill_type(e, _MDB)


def build_entry(path, name, mdb, de=None, rel="", lazy=False):
    """lazy=True: dosyanın türü (mime, kind, icon, thumb) hesaplanmaz, ilk okunduğunda resolve() ile
    tamamlanır. .desktop dosyaları hariç: onların görünen adı türüne bağlıdır."""
    try:
        st = de.stat() if de is not None else os.stat(path)
    except OSError:
        try:
            st = os.lstat(path)
        except OSError:
            return None
    e = Entry()
    e.name, e.label, e.path, e.rel = name, display_label(name), path, rel
    e.git, e.snippet = "", ""
    e.pending, e.reg = False, False
    e.tags = read_tags(path)
    try:
        e.link = de.is_symlink() if de is not None else os.path.islink(path)
    except OSError:
        e.link = False
    e.is_dir = stat.S_ISDIR(st.st_mode)
    e.mtime = st.st_mtime
    e.hidden = name.startswith(".")
    if e.is_dir:
        e.size, e.mime, e.kind, e.thumb = -1, "inode/directory", tr("Klasör"), False
        e.icon = special_icon(path)
    else:
        e.size = st.st_size
        e.reg = stat.S_ISREG(st.st_mode)
        if lazy and not name.endswith(".desktop"):
            e.mime, e.kind, e.icon, e.thumb, e.pending = "", "", "", False, True
        else:
            _fill_type(e, mdb)
    return e


# modellerin başlattığı, hâlâ çalışan iş parçacıkları: kapanışta çalışan bir QThread yok edilirse Qt süreci öldürür
_live_threads = set()


@atexit.register
def _wait_threads():
    # PySide'ın kendi kapanış temizliğinden önce çalışır (atexit sırası tersine)
    for t in list(_live_threads):
        if hasattr(t, "cancelled"):
            t.cancelled = True
        t.wait(5000)


class _Loader(QThread):
    """Klasörü arka planda okur. Sıra: (yavaş okumada) partial, loaded, sonra git durumu (gitReady);
    git çağrıları listenin görünmesini geciktirmesin diye ayrı sinyalle gelir."""
    loaded = Signal(int, object, str)
    partial = Signal(int, object)
    gitReady = Signal(int, object)

    PARTIAL_AFTER = 0.12    # saniye: okuma bundan uzun sürerse o ana kadarki öğeler hemen gösterilir
    PARTIAL_EVERY = 256     # öğe: süreyi bu kadar öğede bir yoklarız

    def __init__(self, gen, path, lazy=True, partial=True, parent=None):
        super().__init__(parent)
        self.gen, self.path, self.lazy, self.allow_partial = gen, path, lazy, partial

    def run(self):
        mdb = QMimeDatabase()
        items, err = [], ""
        t0, sent = time.monotonic(), not self.allow_partial
        if os.path.abspath(self.path) == os.path.abspath(util.TRASH_FILES):
            n = 0
            for d in util.all_trash_files_dirs():
                if not os.path.isdir(d):
                    continue
                try:
                    with os.scandir(d) as it:
                        for de in it:
                            n += 1
                            e = build_entry(de.path, de.name, mdb, de, lazy=self.lazy)
                            if e:
                                items.append(e)
                            if not sent and n % self.PARTIAL_EVERY == 0 and time.monotonic() - t0 > self.PARTIAL_AFTER:
                                sent = True
                                self.partial.emit(self.gen, list(items))
                except OSError:
                    continue
            self.loaded.emit(self.gen, items, err)
            return
        try:
            with os.scandir(self.path) as it:
                for n, de in enumerate(it, 1):
                    e = build_entry(de.path, de.name, mdb, de, lazy=self.lazy)
                    if e:
                        items.append(e)
                    if not sent and n % self.PARTIAL_EVERY == 0 and time.monotonic() - t0 > self.PARTIAL_AFTER:
                        sent = True
                        self.partial.emit(self.gen, list(items))
        except PermissionError:
            err = tr("Bu klasörü açma izniniz yok.")
        except FileNotFoundError:
            err = tr("Bu klasör artık yok.")
        except NotADirectoryError:
            err = tr("Bu bir klasör değil.")
        except OSError as ex:
            err = ex.strerror or str(ex)
        self.loaded.emit(self.gen, items, err)
        if not err:
            self.gitReady.emit(self.gen, git_info(self.path))


class _Searcher(QThread):
    batch = Signal(int, object)
    done = Signal(int, bool)

    LIMIT = 3000

    def __init__(self, gen, root, query, hidden, kind="name", parent=None):
        super().__init__(parent)
        self.gen, self.root, self.hidden, self.kind = gen, root, hidden, kind
        self.query = query
        self.pq = searchquery.parse(query)      # serbest metin + süzgeçler (boyut, tarih, tür…)
        self.terms = self.pq.terms
        self.cancelled = False

    def run(self):
        if self.kind == "content":
            return self._run_content()
        if self.kind == "tag":
            return self._run_tag()
        return self._run_name()

    def _run_tag(self):
        mdb = QMimeDatabase()
        found, buf = 0, []
        for dirpath, dirs, files in os.walk(self.root):
            if self.cancelled:
                return
            dirs[:] = sorted((d for d in dirs if self.hidden or not d.startswith(".")), key=natural_key)
            rel = os.path.relpath(dirpath, self.root)
            rel = "" if rel == "." else rel
            for name in dirs + files:
                p = os.path.join(dirpath, name)
                if self.query in read_tags(p):
                    e = build_entry(p, name, mdb, rel=rel, lazy=True)
                    if e:
                        buf.append(e)
                        found += 1
            if len(buf) >= 20 or (buf and found < 20):
                self.batch.emit(self.gen, buf)
                buf = []
            if found >= self.LIMIT:
                self.done.emit(self.gen, True)
                return
        if buf:
            self.batch.emit(self.gen, buf)
        self.done.emit(self.gen, False)

    def _run_content(self):
        import subprocess
        mdb = QMimeDatabase()
        rg = shutil.which("rg")
        if rg:
            cmd = [rg, "-i", "-n", "-m", "1", "--no-heading", "--color", "never", "--max-filesize", "8M",
                   "--max-columns", "300", "-e", fold_regex(self.pq.text), "."]
            if self.hidden:
                cmd.insert(1, "--hidden")
            try:
                proc = subprocess.Popen(cmd, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            except OSError:
                proc = None
        else:
            proc = None
        found, buf = 0, []

        def push(rel_path, line_no, text):
            nonlocal found, buf
            p = os.path.join(self.root, rel_path)
            e = build_entry(p, os.path.basename(p), mdb, rel=os.path.dirname(rel_path), lazy=True)
            if e and self.pq.has_filters and not self.pq.match_filters(
                    searchquery.ctx_of(e.name, e.is_dir, e.size, e.mtime, e.tags)):
                return
            if e:
                e.snippet = f"{line_no}: {text.strip()[:140]}"
                buf.append(e)
                found += 1
            if len(buf) >= 25:
                self.batch.emit(self.gen, buf)
                buf = []

        if proc:
            for raw in proc.stdout:
                if self.cancelled:
                    proc.kill()
                    return
                line = raw.decode("utf-8", errors="replace").rstrip("\n")
                parts = line.split(":", 2)
                if len(parts) == 3 and parts[1].isdigit():
                    push(parts[0][2:] if parts[0].startswith("./") else parts[0], parts[1], parts[2])
                if found >= self.LIMIT:
                    proc.kill()
                    break
            proc.wait()
        else:
            q = fold(self.pq.text)
            for dirpath, dirs, files in os.walk(self.root):
                if self.cancelled:
                    return
                dirs[:] = [d for d in dirs if self.hidden or not d.startswith(".")]
                for f in files:
                    p = os.path.join(dirpath, f)
                    try:
                        if os.path.getsize(p) > 8 << 20:
                            continue
                        with open_regular(p) as fh:
                            for no, raw in enumerate(fh, 1):
                                if b"\0" in raw:
                                    break
                                t = raw.decode("utf-8", errors="replace")
                                if q in fold(t):
                                    push(os.path.relpath(p, self.root), str(no), t)
                                    break
                    except OSError:
                        continue
        if buf:
            self.batch.emit(self.gen, buf)
        self.done.emit(self.gen, found >= self.LIMIT)

    def _run_filtered(self):
        """Süzgeçli ad araması: os.scandir bilgisiyle yürür, stat yalnızca ad eşleşenler için alınır."""
        mdb = QMimeDatabase()
        found, buf, last = 0, [], time.monotonic()
        for de, rel in searchquery.walk(self.root, self.pq, self.hidden, lambda: self.cancelled):
            e = build_entry(de.path, de.name, mdb, de, rel=rel, lazy=True)
            if not e:
                continue
            buf.append(e)
            found += 1
            if found >= self.LIMIT:
                self.batch.emit(self.gen, buf)
                self.done.emit(self.gen, True)
                return
            now = time.monotonic()
            if len(buf) >= 40 or now - last > 0.15:
                self.batch.emit(self.gen, buf)
                buf, last = [], now
        if self.cancelled:
            return
        if buf:
            self.batch.emit(self.gen, buf)
        self.done.emit(self.gen, False)

    def _run_name(self):
        if self.pq.has_filters:
            return self._run_filtered()
        mdb = QMimeDatabase()
        found, buf, last = 0, [], time.monotonic()
        for dirpath, dirs, files in os.walk(self.root):
            if self.cancelled:
                return
            if not self.hidden:
                dirs[:] = [d for d in dirs if not d.startswith(".")]
            dirs.sort(key=natural_key)
            rel = os.path.relpath(dirpath, self.root)
            rel = "" if rel == "." else rel
            for name in dirs + files:
                if not self.hidden and name.startswith("."):
                    continue
                low = fold(name)
                if all(t in low for t in self.terms):
                    e = build_entry(os.path.join(dirpath, name), name, mdb, rel=rel, lazy=True)
                    if e:
                        buf.append(e)
                        found += 1
                        if found >= self.LIMIT:
                            self.batch.emit(self.gen, buf)
                            self.done.emit(self.gen, True)
                            return
            # az eşleşme varsa da beklemeden göster: büyük bir ağaçta tarama bitene dek liste boş kalmasın
            now = time.monotonic()
            if len(buf) >= 40 or (buf and now - last > 0.15):
                self.batch.emit(self.gen, buf)
                buf, last = [], now
        if buf:
            self.batch.emit(self.gen, buf)
        self.done.emit(self.gen, False)


@QmlElement
class FolderModel(QAbstractListModel):
    pathChanged = Signal()
    loadingChanged = Signal()
    errorChanged = Signal()
    filterChanged = Signal()
    optionsChanged = Signal()
    statsChanged = Signal()
    selectionChanged = Signal()
    searchChanged = Signal()
    rowFocused = Signal(int)
    gitChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path = ""
        self._all = []
        self._rows = []
        self._sel = set()
        self._anchor = -1
        self._filter = ""
        self._hidden = False
        self._sort = "name"
        self._asc = True
        self._folders_first = True
        self._hidden_last = False
        self._smart = False
        self._loading = False
        self._error = ""
        self._gen = 0
        self._focus_name = ""
        self._threads = set()
        self._partial = False
        self._searching = False
        self._search_query = ""
        self._search_busy = False
        self._search_truncated = False
        self._search_kind = "name"
        self._searcher = None
        self._stats = {"count": 0, "dirs": 0, "files": 0, "size": 0}
        self._branch = ""
        self._globs = []
        self._dirs_only = False
        self._media = False             # medya görünümü: yalnızca resim/video, tarih gruplu
        self._media_hidden = 0
        self._taken = {}                # yol → (mtime, EXIF çekim tarihi ya da None)
        self._dates = None
        self._dates_timer = QTimer(self)
        self._dates_timer.setSingleShot(True)
        self._dates_timer.setInterval(250)
        self._dates_timer.timeout.connect(self._apply_dates)
        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(self._on_dir_changed)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(300)
        self._debounce.timeout.connect(self.refresh)

    # ---- Qt model ----
    def roleNames(self):
        return ROLES

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        e = self._rows[index.row()]
        name = ROLES.get(role)
        if name is None:
            return e.name if role == Qt.DisplayRole else None
        if name == b"groupLabel":
            if self._media:
                return self._data_group(index.row())
            if not self._smart:
                return ""
            g = time_group(e.mtime)
            i = index.row()
            return g if i == 0 or time_group(self._rows[i - 1].mtime) != g else ""
        return self._value(e, name.decode())

    def _data_group(self, i):
        """Medya görünümünde satırın başlığı (grubun ilk satırıysa)."""
        g = self._media_group(self._rows[i])
        return g if i == 0 or self._media_group(self._rows[i - 1]) != g else ""

    def _value(self, e, n):
        if n == "name": return e.name
        if n == "label": return e.label
        if n == "path": return e.path
        if n == "isDir": return e.is_dir
        if n == "size": return float(e.size)
        if n == "sizeText": return "" if e.is_dir else fmt_size(e.size)
        if n == "modifiedText": return fmt_time(e.mtime)
        if n == "mtime": return float(e.mtime)
        if e.pending and n in ("kind", "mime", "icon", "thumbable"):
            resolve(e)
        if n == "kind": return e.kind
        if n == "mime": return e.mime
        if n == "icon": return e.icon
        if n == "hidden": return e.hidden
        if n == "link": return e.link
        if n == "selected": return e.path in self._sel
        if n == "rel": return e.rel
        if n == "thumbable": return e.thumb
        if n == "git": return e.git
        if n == "snippet": return e.snippet
        if n == "tags": return e.tags
        return None

    # ---- özellikler ----
    def _get_path(self): return self._path

    def _set_path(self, p):
        p = os.path.abspath(os.path.expanduser(p)) if p else ""
        if p == self._path and not self._searching:
            return
        self._stop_search(emit=False)
        watched = self._watcher.directories()
        if watched:
            self._watcher.removePaths(watched)
        self._path = p
        self._sel.clear()
        self._anchor = -1
        self._filter = ""
        self.filterChanged.emit()
        self.searchChanged.emit()
        self.pathChanged.emit()
        self.selectionChanged.emit()
        self._load(reset=True)
        if p and os.path.abspath(p) == os.path.abspath(util.TRASH_FILES):
            for d in util.all_trash_files_dirs():
                if os.path.isdir(d):
                    self._watcher.addPath(d)
        elif p and os.path.isdir(p):
            self._watcher.addPath(p)

    path = Property(str, _get_path, _set_path, notify=pathChanged)

    def _get_filter(self): return self._filter

    def _set_filter(self, t):
        if t == self._filter:
            return
        self._filter = t
        self.filterChanged.emit()
        if not self._searching:
            self._rebuild()

    filterText = Property(str, _get_filter, _set_filter, notify=filterChanged)

    def _get_hidden(self): return self._hidden

    def _set_hidden(self, v):
        if v != self._hidden:
            self._hidden = v
            self.optionsChanged.emit()
            self._rebuild()

    showHidden = Property(bool, _get_hidden, _set_hidden, notify=optionsChanged)

    def _get_sort(self): return self._sort

    def _set_sort(self, v):
        if v != self._sort:
            self._sort = v
            self.optionsChanged.emit()
            self._rebuild()

    sortKey = Property(str, _get_sort, _set_sort, notify=optionsChanged)

    def _get_asc(self): return self._asc

    def _set_asc(self, v):
        if v != self._asc:
            self._asc = v
            self.optionsChanged.emit()
            self._rebuild()

    sortAscending = Property(bool, _get_asc, _set_asc, notify=optionsChanged)

    def _get_folders_first(self): return self._folders_first

    def _set_folders_first(self, v):
        v = bool(v)
        if v != self._folders_first:
            self._folders_first = v
            self.optionsChanged.emit()
            self._rebuild()

    foldersFirst = Property(bool, _get_folders_first, _set_folders_first, notify=optionsChanged)

    def _get_hidden_last(self): return self._hidden_last

    def _set_hidden_last(self, v):
        v = bool(v)
        if v != self._hidden_last:
            self._hidden_last = v
            self.optionsChanged.emit()
            self._rebuild()

    hiddenLast = Property(bool, _get_hidden_last, _set_hidden_last, notify=optionsChanged)

    # Akıllı görünüm: İndirilenler gibi "en yeni olan lazım" klasörlerinde yeniden eskiye, klasörler
    # dosyalarla karışık sıralanır ve satırlar zaman başlıklarıyla gruplanır.
    def _get_capable(self): return SPECIAL_DIRS.get(self._path, ("",))[0] == "downloads"

    smartCapable = Property(bool, _get_capable, notify=pathChanged)

    def _get_smart(self): return self._smart

    def _set_smart(self, v):
        v = bool(v)
        if v != self._smart:
            self._smart = v
            self.optionsChanged.emit()
            self._rebuild()

    smart = Property(bool, _get_smart, _set_smart, notify=optionsChanged)

    def _get_latest(self):
        if not self._smart:
            return {}
        files = [e for e in self._all if not e.is_dir and not e.hidden and not is_partial(e.name)]
        part = [e for e in self._all if not e.is_dir and is_partial(e.name)]
        out = {"downloading": part[0].name if part else "", "downloadingSize": fmt_size(part[0].size) if part else ""}
        if files:
            e = max(files, key=lambda x: x.mtime)
            resolve(e)
            out.update(name=e.name, label=e.label, path=e.path, sizeText=fmt_size(e.size), ago=ago_text(e.mtime),
                       kind=e.kind, icon=e.icon, thumbable=e.thumb, fresh=time.time() - e.mtime < 600)
        return out

    latest = Property("QVariantMap", _get_latest, notify=statsChanged)

    @Slot(result="QVariantMap")
    def latestNow(self):
        return self._get_latest()

    def _get_globs(self): return self._globs

    def _set_globs(self, v):
        v = list(v or [])
        if v != self._globs:
            self._globs = v
            self.optionsChanged.emit()
            self._rebuild()

    nameFilters = Property("QVariantList", _get_globs, _set_globs, notify=optionsChanged)

    def _get_dirs_only(self): return self._dirs_only

    def _set_dirs_only(self, v):
        if v != self._dirs_only:
            self._dirs_only = v
            self.optionsChanged.emit()
            self._rebuild()

    dirsOnly = Property(bool, _get_dirs_only, _set_dirs_only, notify=optionsChanged)

    # Medya görünümü: yalnızca resim ve video, çekim (EXIF) ya da değişme tarihine göre ay ay gruplu.
    def _get_media(self): return self._media

    def _set_media(self, v):
        v = bool(v)
        if v != self._media:
            self._media = v
            self.optionsChanged.emit()
            self._rebuild()

    mediaMode = Property(bool, _get_media, _set_media, notify=optionsChanged)
    mediaHidden = Property(int, lambda s: s._media_hidden, notify=statsChanged)

    @staticmethod
    def _is_media(e):
        resolve(e)
        return not e.is_dir and (e.mime.startswith("image/") or e.mime.startswith("video/"))

    def _date(self, e):
        t = self._taken.get(e.path)
        return t[1] if t and t[0] == e.mtime and t[1] else e.mtime

    def _media_group(self, e):
        d = datetime.fromtimestamp(self._date(e))
        return f"{tr_dyn(AYLAR_UZUN[d.month - 1])} {d.year}"

    @Slot(int, result="QVariantList")
    def mediaLayout(self, cols):
        """Medya görünümünün satırları: {head, count} başlık ya da {start, n} (cols sütunluk resim satırı)."""
        if not self._media:
            return []
        cols = max(1, int(cols))
        out, i, n = [], 0, len(self._rows)
        while i < n:
            g = self._media_group(self._rows[i])
            j = i
            while j < n and self._media_group(self._rows[j]) == g:
                j += 1
            out.append({"head": g, "count": j - i})
            for s in range(i, j, cols):
                out.append({"start": s, "n": min(cols, j - s)})
            i = j
        return out

    def _ensure_dates(self):
        """EXIF tarihi henüz sorulmamış resimler için arka plan okuyucusunu başlatır."""
        todo = []
        for e in self._all:
            if e.is_dir or e.hidden and not self._hidden:
                continue
            t = self._taken.get(e.path)
            if (t is None or t[0] != e.mtime) and self._is_media(e) and e.mime.startswith("image/"):
                todo.append((e.path, e.mtime))
                self._taken[e.path] = (e.mtime, None)
        if not todo:
            return
        t = mediadates.DateReader(self._gen, todo)
        t.got.connect(self._on_dates)
        self._dates = t
        self._track(t)
        t.start()

    def _on_dates(self, gen, found):
        self._taken.update(found)       # eski bir yüklemeden gelse de geçerli: anahtar (yol, mtime)
        self._dates_timer.start()

    def _apply_dates(self):
        """Gelen tarihlerle sıra/başlık değiştiyse listeyi yeniden kurar (aynıysa kaydırma bozulmasın)."""
        if not self._media:
            return
        new = self._sorted(self._visible())
        if [(e.path, self._media_group(e)) for e in new] != [(e.path, self._media_group(e)) for e in self._rows]:
            self._rebuild()

    def _get_focus(self): return self._focus_name

    def _set_focus(self, v): self._focus_name = v

    focusName = Property(str, _get_focus, _set_focus)

    loading = Property(bool, lambda s: s._loading, notify=loadingChanged)
    gitBranch = Property(str, lambda s: s._branch, notify=gitChanged)
    error = Property(str, lambda s: s._error, notify=errorChanged)
    count = Property(int, lambda s: len(s._rows), notify=statsChanged)
    totalCount = Property(int, lambda s: len(s._all), notify=statsChanged)
    stats = Property("QVariantMap", lambda s: s._stats, notify=statsChanged)
    selectionCount = Property(int, lambda s: len(s._sel), notify=selectionChanged)
    searching = Property(bool, lambda s: s._searching, notify=searchChanged)
    searchBusy = Property(bool, lambda s: s._search_busy, notify=searchChanged)
    searchQuery = Property(str, lambda s: s._search_query, notify=searchChanged)
    searchTruncated = Property(bool, lambda s: s._search_truncated, notify=searchChanged)
    searchKind = Property(str, lambda s: s._search_kind, notify=searchChanged)

    def _sel_info(self):
        size, dirs, files = 0, 0, 0
        for e in self._rows:
            if e.path in self._sel:
                if e.is_dir:
                    dirs += 1
                else:
                    files += 1
                    size += max(0, e.size)
        return {"size": size, "sizeText": fmt_size(size), "dirs": dirs, "files": files}

    selectionInfo = Property("QVariantMap", _sel_info, notify=selectionChanged)

    # ---- yükleme ----
    def _on_dir_changed(self, _p):
        if not self._searching:
            self._debounce.start()

    @Slot()
    def refresh(self):
        if self._searching:
            self._search(self._search_query, self._search_kind)
        else:
            self._load(reset=False)

    def _load(self, reset):
        self._gen += 1
        if reset:
            self.beginResetModel()
            self._all, self._rows = [], []
            self.endResetModel()
            self._update_stats()
            if self._branch:
                self._branch = ""
                self.gitChanged.emit()
        if not self._path:
            return
        self._set_loading(True)
        self._partial = False
        # tür sütunuyla sıralıyken her öğenin türü gerekir: o zaman erteleme işe yaramaz, yükleyici hesaplasın
        t = _Loader(self._gen, self._path, lazy=self._sort != "type", partial=reset)
        t.loaded.connect(self._on_loaded)
        t.partial.connect(self._on_partial)
        t.gitReady.connect(self._on_git)
        self._track(t)
        t.start()

    def _track(self, t):
        self._threads.add(t)
        _live_threads.add(t)
        t.finished.connect(lambda: (self._threads.discard(t), _live_threads.discard(t)))

    def _set_loading(self, v):
        if v != self._loading:
            self._loading = v
            self.loadingChanged.emit()

    def _on_partial(self, gen, items):
        """Yavaş bir klasörün şimdiye kadar okunan kısmı: yükleme sürerken liste boş kalmasın."""
        if gen != self._gen:
            return
        self._all = items
        self._partial = True
        self._rebuild()

    def _on_git(self, gen, gi):
        if gen != self._gen:
            return
        branch = gi["branch"] if gi else ""
        st = gi["status"] if gi else {}
        lo = hi = -1
        changed = {}
        for e in self._all:
            g = st.get(e.name, "")
            if g != e.git:
                e.git = g
                changed[e.path] = True
        if changed:
            for i, e in enumerate(self._rows):
                if e.path in changed:
                    lo = i if lo < 0 else lo
                    hi = i
            if lo >= 0:
                self.dataChanged.emit(self.index(lo), self.index(hi), [ROLE_ID["git"]])
        if branch != self._branch:
            self._branch = branch
            self.gitChanged.emit()

    def _on_loaded(self, gen, items, err):
        if gen != self._gen:
            return
        self._set_loading(False)
        if err != self._error:
            self._error = err
            self.errorChanged.emit()
        # yenilemede rozetler git sonucu gelene dek kalsın: titreme olmasın
        prev = {e.name: e.git for e in self._all if e.git}
        if prev:
            for e in items:
                e.git = prev.get(e.name, "")
        was_partial, self._partial = self._partial, False
        self._all = items
        self._rebuild(incremental=not was_partial)
        if self._focus_name:
            name, self._focus_name = self._focus_name, ""
            names = name.split("\n")           # birden çok ad (çoğaltma gibi): hepsi seçilir, ilki odaklanır
            row = self.indexOfName(names[0])
            if row >= 0:
                self.select(row, 0)
                self.rowFocused.emit(row)
            if len(names) > 1:
                wanted = set(names)
                self._sel = {e.path for e in self._rows if e.name in wanted}
                self._notify_selected()

    def _visible(self):
        rows = self._all
        if not self._hidden:
            rows = [e for e in rows if not e.hidden]
        if self._media:
            media = [e for e in rows if self._is_media(e)]
            self._media_hidden = len(rows) - len(media)
            rows = media
        elif self._media_hidden:
            self._media_hidden = 0
        if self._dirs_only:
            rows = [e for e in rows if e.is_dir]
        elif self._globs:
            pats = [g.lower() for g in self._globs]
            rows = [e for e in rows if e.is_dir or any(fnmatch.fnmatch(e.name.lower(), g) for g in pats)]
        if self._filter and not self._searching:
            pq = searchquery.parse(self._filter)
            terms = pq.terms
            if terms:
                rows = [e for e in rows if all(t in fold(e.label if e.label != e.name else e.name) or t in fold(e.name) for t in terms)]
            if pq.has_filters:      # yazarken de çalışır: bozuk süzgeç yok sayılır, geçerliler uygulanır
                rows = [e for e in rows if pq.match_filters(searchquery.ctx_of(e.name, e.is_dir, e.size, e.mtime, e.tags))]
        return rows

    def _sorted(self, rows):
        if self._media:
            # tarih gruplarının bozulmaması için hep tarihe göre; yalnızca "değiştirilme" artan seçiliyse eskiden yeniye
            newest_first = not (self._sort == "modified" and self._asc)
            return sorted(rows, key=lambda e: (self._date(e), natural_key(e.name)), reverse=newest_first)
        if self._smart and self._get_capable():
            return sorted(rows, key=lambda e: (e.mtime, natural_key(e.name)), reverse=True)
        k = self._sort
        if k == "size":
            key = lambda e: (e.size, natural_key(e.name))
        elif k == "modified":
            key = lambda e: (e.mtime, natural_key(e.name))
        elif k == "type":
            for e in rows:
                resolve(e)
            key = lambda e: (e.kind.casefold(), natural_key(e.name))
        else:
            key = lambda e: natural_key(e.name)
        groups = ([e for e in rows if e.is_dir], [e for e in rows if not e.is_dir]) if self._folders_first else (rows,)
        if self._hidden_last:
            groups = [sub for g in groups for sub in ([e for e in g if not e.hidden], [e for e in g if e.hidden]) if sub]
        out = []
        for g in groups:
            if g:
                out.extend(sorted(g, key=key, reverse=not self._asc))
        return out

    def _rebuild(self, incremental=False):
        new = self._sorted(self._visible())
        if incremental and self._rows and self._apply_diff(new):
            pass
        else:
            self.beginResetModel()
            self._rows = new
            self.endResetModel()
        if self._smart and self._rows:
            self.dataChanged.emit(self.index(0), self.index(len(self._rows) - 1), [ROLE_ID["groupLabel"]])
        keep = {e.path for e in self._rows}
        before = len(self._sel)
        self._sel &= keep
        if len(self._sel) != before:
            self.selectionChanged.emit()
        self._update_stats()
        if self._media:
            self._ensure_dates()

    def _apply_diff(self, new):
        """Satır ekle/çıkar ile güncelle; kaydırma konumu ve seçim korunur."""
        new_keys = {e.path for e in new}
        i = len(self._rows) - 1
        while i >= 0:
            if self._rows[i].path not in new_keys:
                j = i
                while j - 1 >= 0 and self._rows[j - 1].path not in new_keys:
                    j -= 1
                self.beginRemoveRows(QModelIndex(), j, i)
                del self._rows[j:i + 1]
                self.endRemoveRows()
                i = j - 1
            else:
                i -= 1
        old_keys = {e.path for e in self._rows}
        if [e.path for e in self._rows] != [e.path for e in new if e.path in old_keys]:
            return False
        idx = 0
        while idx < len(new):
            e = new[idx]
            if idx < len(self._rows) and self._rows[idx].path == e.path:
                old = self._rows[idx]
                self._rows[idx] = e
                if old.mtime != e.mtime or old.size != e.size or old.git != e.git or old.tags != e.tags:
                    mi = self.index(idx)
                    self.dataChanged.emit(mi, mi)
                idx += 1
            else:
                # sıralı yeni öğeleri tek seferde ekle: tek tek eklemek büyük klasörde (arşiv açılırken) çok yavaş
                end = idx
                while end < len(new) and new[end].path not in old_keys:
                    end += 1
                if end == idx:
                    return False
                self.beginInsertRows(QModelIndex(), idx, end - 1)
                self._rows[idx:idx] = new[idx:end]
                self.endInsertRows()
                idx = end
        return True

    def _update_stats(self):
        dirs = sum(1 for e in self._rows if e.is_dir)
        size = sum(max(0, e.size) for e in self._rows if not e.is_dir)
        self._stats = {"count": len(self._rows), "dirs": dirs, "files": len(self._rows) - dirs,
                       "size": size, "sizeText": fmt_size(size)}
        self.statsChanged.emit()

    # ---- özyinelemeli arama ----
    @Slot(str)
    def searchRecursive(self, query):
        self._search(query, "name")

    @Slot(str)
    def searchContent(self, query):
        self._search(query, "content")

    @Slot(str)
    def searchTag(self, tag):
        self._search(tag, "tag")

    @Slot(str, result=str)
    def queryProblem(self, query):
        """Arama sorgusundaki bozuk süzgecin uyarısı (yoksa boş metin)."""
        return searchquery.problem(query)

    def _search(self, query, kind):
        query = query.strip()
        if not query or not self._path:
            return
        if kind != "tag":
            pq = searchquery.parse(query)
            if pq.errors:
                return          # arayüz uyarıyı queryProblem ile gösterir
            if kind == "content" and not pq.text:
                kind = "name"       # yalnızca süzgeç varsa içerik aranacak bir şey yok
        self._stop_search(emit=False)
        self._gen += 1
        self._searching, self._search_query, self._search_kind = True, query, kind
        self._search_busy, self._search_truncated = True, False
        self._sel.clear()
        self.beginResetModel()
        self._rows = []
        self.endResetModel()
        self._update_stats()
        self.selectionChanged.emit()
        self.searchChanged.emit()
        s = _Searcher(self._gen, self._path, query, self._hidden, kind)
        s.batch.connect(self._on_search_batch)
        s.done.connect(self._on_search_done)
        self._searcher = s
        self._track(s)
        s.start()

    def _on_search_batch(self, gen, items):
        if gen != self._gen:
            return
        start = len(self._rows)
        self.beginInsertRows(QModelIndex(), start, start + len(items) - 1)
        self._rows.extend(items)
        self.endInsertRows()
        self._update_stats()

    def _on_search_done(self, gen, truncated):
        if gen != self._gen:
            return
        self._search_busy, self._search_truncated = False, truncated
        self.searchChanged.emit()

    def _stop_search(self, emit=True):
        if self._searcher:
            self._searcher.cancelled = True
            self._searcher = None
        if self._searching:
            self._searching = False
            self._search_busy = False
            self._search_query = ""
            if emit:
                self.searchChanged.emit()

    @Slot()
    def cancelSearch(self):
        if not self._searching:
            return
        self._stop_search()
        self._filter = ""
        self.filterChanged.emit()
        self._load(reset=True)

    def _times_changed(self):
        if self._rows:
            self.dataChanged.emit(self.index(0), self.index(len(self._rows) - 1), [ROLE_ID["modifiedText"]])

    # ---- seçim ----
    def _notify_selected(self):
        if self._rows:
            self.dataChanged.emit(self.index(0), self.index(len(self._rows) - 1),
                                  [ROLE_ID["selected"]])
        self.selectionChanged.emit()

    @Slot(int, int)
    def select(self, row, mode):
        """mode: 0 tek, 1 ctrl ile değiştir, 2 shift aralık, 3 ctrl+shift aralık ekle."""
        if row < 0 or row >= len(self._rows):
            return
        p = self._rows[row].path
        if mode == 1:
            if p in self._sel:
                self._sel.discard(p)
            else:
                self._sel.add(p)
            self._anchor = row
        elif mode in (2, 3):
            a = self._anchor if 0 <= self._anchor < len(self._rows) else row
            lo, hi = min(a, row), max(a, row)
            if mode == 2:
                self._sel = set()
            self._sel.update(e.path for e in self._rows[lo:hi + 1])
        else:
            self._sel = {p}
            self._anchor = row
        self._notify_selected()

    @Slot("QVariantList", "QVariantList")
    def setSelectionRows(self, rows, base_paths):
        sel = set(base_paths or [])
        for r in rows:
            r = int(r)
            if 0 <= r < len(self._rows):
                sel.add(self._rows[r].path)
        if sel != self._sel:
            self._sel = sel
            self._notify_selected()

    @Slot()
    def selectAll(self):
        self._sel = {e.path for e in self._rows}
        self._notify_selected()

    @Slot()
    def clearSelection(self):
        if self._sel:
            self._sel = set()
            self._notify_selected()

    @Slot(result="QVariantList")
    def selectedPaths(self):
        return [e.path for e in self._rows if e.path in self._sel]

    @Slot(result=int)
    def firstSelectedRow(self):
        for i, e in enumerate(self._rows):
            if e.path in self._sel:
                return i
        return -1

    @Slot(result=int)
    def anchorRow(self):
        """En son seçilen (bağlayıcı) satır; seçili değilse ilk seçili satır, seçim yoksa -1."""
        if 0 <= self._anchor < len(self._rows) and self._rows[self._anchor].path in self._sel:
            return self._anchor
        return self.firstSelectedRow()

    @Slot(int, result=bool)
    def isSelected(self, row):
        return 0 <= row < len(self._rows) and self._rows[row].path in self._sel

    @Slot(str)
    def selectPaths(self, joined):
        paths = set(p for p in joined.split("\n") if p)
        self._sel = {e.path for e in self._rows if e.path in paths}
        self._notify_selected()

    @Slot("QVariantList")
    def refreshPaths(self, paths):
        """Etiket gibi dosya içeriği dışı değişikliklerde yalnızca ilgili satırları yeniler."""
        wanted = set(paths)
        mdb = QMimeDatabase()
        for i, e in enumerate(self._rows):
            if e.path in wanted:
                fresh = build_entry(e.path, e.name, mdb, rel=e.rel)
                if fresh:
                    fresh.git, fresh.snippet = e.git, e.snippet
                    self._rows[i] = fresh
                    for j, a in enumerate(self._all):
                        if a.path == e.path:
                            self._all[j] = fresh
                mi = self.index(i)
                self.dataChanged.emit(mi, mi)

    @Slot(str, result=int)
    def indexOfName(self, name):
        for i, e in enumerate(self._rows):
            if e.name == name:
                return i
        return -1

    @Slot(int, result="QVariantMap")
    def get(self, row):
        if row < 0 or row >= len(self._rows):
            return {}
        e = self._rows[row]
        return {n: self._value(e, n) for n in ROLE_NAMES}
