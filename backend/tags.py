"""Renkli etiketler. Dolphin/Baloo ile aynı yerde saklanır: user.xdg.tags genişletilmiş özniteliği."""
import json
import os

from PySide6.QtCore import QObject, QSettings, Property, Signal, Slot
from .i18n import tr

ATTR = "user.xdg.tags"
PALETTE = ["#E5534B", "#E8913A", "#D9B53B", "#4FB477", "#3FA7C9", "#5B7FE6", "#9B6BDA", "#D466A6"]


def read_tags(path):
    try:
        raw = os.getxattr(path, ATTR, follow_symlinks=False)
    except OSError:
        return []
    return [t for t in raw.decode("utf-8", errors="ignore").split(",") if t]


def write_tags(path, tags):
    if tags:
        os.setxattr(path, ATTR, ",".join(tags).encode(), follow_symlinks=False)
    else:
        try:
            os.removexattr(path, ATTR, follow_symlinks=False)
        except OSError:
            pass


class Tags(QObject):
    changed = Signal()
    filesChanged = Signal("QVariantList")
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._s = QSettings("Arbor", "arbor")
        try:
            self._colors = json.loads(self._s.value("tagColors", "{}"))
        except (TypeError, ValueError):
            self._colors = {}

    def _save(self):
        self._s.setValue("tagColors", json.dumps(self._colors, ensure_ascii=False))
        self.changed.emit()

    def _ensure(self, name):
        if name not in self._colors:
            used = set(self._colors.values())
            free = [c for c in PALETTE if c not in used]
            self._colors[name] = free[0] if free else PALETTE[len(self._colors) % len(PALETTE)]
            self._save()

    def _list(self):
        return [{"name": n, "color": c} for n, c in self._colors.items()]

    all = Property("QVariantList", _list, notify=changed)

    @Slot(str, result=str)
    def colorOf(self, name):
        if name in self._colors:
            return self._colors[name]
        return PALETTE[sum(map(ord, name)) % len(PALETTE)]

    @Slot(str, str)
    def setColor(self, name, color):
        self._colors[name] = color
        self._save()

    @Slot(str)
    def forget(self, name):
        if self._colors.pop(name, None) is not None:
            self._save()

    @Slot(str, result="QVariantList")
    def tagsOf(self, path):
        return read_tags(path)

    @Slot("QVariantList", str, bool)
    def setTag(self, paths, name, on):
        name = name.strip().replace(",", " ")
        if not name:
            return
        if on:
            self._ensure(name)
        done = []
        for p in paths:
            cur = read_tags(p)
            new = (cur + [name]) if on and name not in cur else [t for t in cur if t != name] if not on else cur
            if new == cur:
                continue
            try:
                write_tags(p, new)
                done.append(p)
            except OSError as ex:
                self.failed.emit(tr("%1: etiket yazılamadı (%2)", os.path.basename(p), ex.strerror or ex))
                break
        if done:
            self.filesChanged.emit(done)

    @Slot("QVariantList", result="QVariantList")
    def commonTags(self, paths):
        """Seçimdeki her öğede bulunan etiketler (menüde işaretli gösterilir)."""
        if not paths:
            return []
        sets = [set(read_tags(p)) for p in paths]
        return sorted(set.intersection(*sets))
