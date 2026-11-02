"""Klasör içeriğini QML'e sunan model: arka planda yükleme, sıralama, süzme, seçim, arama."""
import fnmatch
import os
import stat
import shutil

from PySide6.QtCore import (QAbstractListModel, QFileSystemWatcher, QMimeDatabase, QModelIndex,
                            QThread, QTimer, Property, Qt, Signal, Slot)
from PySide6.QtQml import QmlElement

from .apps import desktop_entry, is_trusted_desktop
from .gitinfo import git_info
from .tags import read_tags
from .util import display_label, fmt_size, fmt_time, fold, fold_regex, natural_key, open_regular, special_icon

QML_IMPORT_NAME = "Tether"
QML_IMPORT_MAJOR_VERSION = 1

ROLE_NAMES = ["name", "label", "path", "isDir", "size", "sizeText", "modifiedText", "mtime", "kind",
              "mime", "icon", "hidden", "link", "selected", "rel", "thumbable", "git", "snippet", "tags"]
ROLES = {Qt.UserRole + 1 + i: n.encode() for i, n in enumerate(ROLE_NAMES)}
ROLE_ID = {n: Qt.UserRole + 1 + i for i, n in enumerate(ROLE_NAMES)}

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


class Entry:
    __slots__ = ("name", "label", "path", "is_dir", "size", "mtime", "mime", "icon", "kind",
                 "hidden", "link", "rel", "thumb", "git", "snippet", "tags")


def build_entry(path, name, mdb, de=None, rel=""):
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
    e.tags = read_tags(path)
    try:
        e.link = de.is_symlink() if de is not None else os.path.islink(path)
    except OSError:
        e.link = False
    e.is_dir = stat.S_ISDIR(st.st_mode)
    e.mtime = st.st_mtime
    e.hidden = name.startswith(".")
    if e.is_dir:
        e.size, e.mime, e.kind, e.thumb = -1, "inode/directory", "Klasör", False
        e.icon = special_icon(path)
    else:
        e.size = st.st_size
        mt = mdb.mimeTypeForFile(path, QMimeDatabase.MatchMode.MatchExtension)
        if mt.isDefault() and e.size < 4 * 1024 * 1024 and stat.S_ISREG(st.st_mode):
            mt = mdb.mimeTypeForFile(path, QMimeDatabase.MatchMode.MatchDefault)
        e.mime = mt.name()
        e.kind = mt.comment() or "Dosya"
        e.icon = f"{mt.iconName()}|{mt.genericIconName()}|text-x-generic"
        e.thumb = is_thumbable(e.mime, e.size) and stat.S_ISREG(st.st_mode)
        if e.mime == "application/x-desktop" and stat.S_ISREG(st.st_mode):
            # güvenilmeyen kısayol kendi adını ve simgesini taşıyamaz: "Fatura.pdf" kılığına girmesin
            d = desktop_entry(path) if is_trusted_desktop(path) else None
            if not d:
                e.icon = "application-x-executable|" + e.icon
                e.kind = "Güvenilmeyen uygulama kısayolu"
            if d:
                if d["icon"]:
                    e.icon = d["icon"] + "|application-x-executable|" + e.icon
                if d["name"]:
                    e.label = display_label(d["name"])
                e.kind = "Uygulama kısayolu"
    return e


class _Loader(QThread):
    loaded = Signal(int, object, str, object)

    def __init__(self, gen, path, parent=None):
        super().__init__(parent)
        self.gen, self.path = gen, path

    def run(self):
        mdb = QMimeDatabase()
        items, err = [], ""
        try:
            with os.scandir(self.path) as it:
                for de in it:
                    e = build_entry(de.path, de.name, mdb, de)
                    if e:
                        items.append(e)
        except PermissionError:
            err = "Bu klasörü açma izniniz yok."
        except FileNotFoundError:
            err = "Bu klasör artık yok."
        except NotADirectoryError:
            err = "Bu bir klasör değil."
        except OSError as ex:
            err = ex.strerror or str(ex)
        gi = git_info(self.path) if not err else None
        if gi:
            st = gi["status"]
            for e in items:
                e.git = st.get(e.name, "")
        self.loaded.emit(self.gen, items, err, gi)


class _Searcher(QThread):
    batch = Signal(int, object)
    done = Signal(int, bool)

    LIMIT = 3000

    def __init__(self, gen, root, query, hidden, kind="name", parent=None):
        super().__init__(parent)
        self.gen, self.root, self.hidden, self.kind = gen, root, hidden, kind
        self.query = query
        self.terms = fold(query).split()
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
                    e = build_entry(p, name, mdb, rel=rel)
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
                   "--max-columns", "300", "-e", fold_regex(self.query), "."]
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
            e = build_entry(p, os.path.basename(p), mdb, rel=os.path.dirname(rel_path))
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
            q = fold(self.query)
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

    def _run_name(self):
        mdb = QMimeDatabase()
        found, buf = 0, []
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
                    e = build_entry(os.path.join(dirpath, name), name, mdb, rel=rel)
                    if e:
                        buf.append(e)
                        found += 1
                        if found >= self.LIMIT:
                            self.batch.emit(self.gen, buf)
                            self.done.emit(self.gen, True)
                            return
            if len(buf) >= 40:
                self.batch.emit(self.gen, buf)
                buf = []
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
        self._loading = False
        self._error = ""
        self._gen = 0
        self._focus_name = ""
        self._threads = set()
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
        return self._value(e, name.decode())

    def _value(self, e, n):
        if n == "name": return e.name
        if n == "label": return e.label
        if n == "path": return e.path
        if n == "isDir": return e.is_dir
        if n == "size": return float(e.size)
        if n == "sizeText": return "" if e.is_dir else fmt_size(e.size)
        if n == "modifiedText": return fmt_time(e.mtime)
        if n == "mtime": return float(e.mtime)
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
        if self._path and self._path in self._watcher.directories():
            self._watcher.removePath(self._path)
        self._path = p
        self._sel.clear()
        self._anchor = -1
        self._filter = ""
        self.filterChanged.emit()
        self.searchChanged.emit()
        self.pathChanged.emit()
        self.selectionChanged.emit()
        self._load(reset=True)
        if p and os.path.isdir(p):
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
        if not self._path:
            return
        self._set_loading(True)
        t = _Loader(self._gen, self._path)
        t.loaded.connect(self._on_loaded)
        self._track(t)
        t.start()

    def _track(self, t):
        self._threads.add(t)
        t.finished.connect(lambda: self._threads.discard(t))

    def _set_loading(self, v):
        if v != self._loading:
            self._loading = v
            self.loadingChanged.emit()

    def _on_loaded(self, gen, items, err, gi=None):
        if gen != self._gen:
            return
        branch = gi["branch"] if gi else ""
        if branch != self._branch:
            self._branch = branch
            self.gitChanged.emit()
        self._set_loading(False)
        if err != self._error:
            self._error = err
            self.errorChanged.emit()
        self._all = items
        self._rebuild(incremental=True)
        if self._focus_name:
            name, self._focus_name = self._focus_name, ""
            row = self.indexOfName(name)
            if row >= 0:
                self.select(row, 0)
                self.rowFocused.emit(row)

    def _visible(self):
        rows = self._all
        if not self._hidden:
            rows = [e for e in rows if not e.hidden]
        if self._dirs_only:
            rows = [e for e in rows if e.is_dir]
        elif self._globs:
            pats = [g.lower() for g in self._globs]
            rows = [e for e in rows if e.is_dir or any(fnmatch.fnmatch(e.name.lower(), g) for g in pats)]
        if self._filter and not self._searching:
            terms = fold(self._filter).split()
            rows = [e for e in rows if all(t in fold(e.label if e.label != e.name else e.name) or t in fold(e.name) for t in terms)]
        return rows

    def _sorted(self, rows):
        k = self._sort
        if k == "size":
            key = lambda e: (e.size, natural_key(e.name))
        elif k == "modified":
            key = lambda e: (e.mtime, natural_key(e.name))
        elif k == "type":
            key = lambda e: (e.kind.casefold(), natural_key(e.name))
        else:
            key = lambda e: natural_key(e.name)
        dirs = sorted((e for e in rows if e.is_dir), key=key, reverse=not self._asc)
        files = sorted((e for e in rows if not e.is_dir), key=key, reverse=not self._asc)
        return dirs + files

    def _rebuild(self, incremental=False):
        new = self._sorted(self._visible())
        if incremental and self._rows and self._apply_diff(new):
            pass
        else:
            self.beginResetModel()
            self._rows = new
            self.endResetModel()
        keep = {e.path for e in self._rows}
        before = len(self._sel)
        self._sel &= keep
        if len(self._sel) != before:
            self.selectionChanged.emit()
        self._update_stats()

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
        for idx, e in enumerate(new):
            if idx < len(self._rows) and self._rows[idx].path == e.path:
                old = self._rows[idx]
                self._rows[idx] = e
                if old.mtime != e.mtime or old.size != e.size or old.git != e.git or old.tags != e.tags:
                    mi = self.index(idx)
                    self.dataChanged.emit(mi, mi)
            else:
                self.beginInsertRows(QModelIndex(), idx, idx)
                self._rows.insert(idx, e)
                self.endInsertRows()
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

    def _search(self, query, kind):
        query = query.strip()
        if not query or not self._path:
            return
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
