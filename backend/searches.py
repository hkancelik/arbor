"""Kayıtlı aramalar (akıllı klasörler) ve arama kutusunun süzgeç yardımcıları.

Kayıtlar places.py'deki gibi QSettings'te JSON olarak durur. Bir kayıt: kök klasör + sorgu + arama türü
(ad ya da içerik); tıklayınca kök açılır ve sorgu yeniden çalışır, yani sonuçlar her seferinde güncel gelir.
"""
import json
import os
import uuid

from PySide6.QtCore import QObject, QSettings, Property, Signal, Slot

from . import searchquery
from .util import fold

KINDS = ("name", "content")


class Searches(QObject):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._s = QSettings("Arbor", "arbor")
        self._items = self._load()

    def _load(self):
        try:
            raw = json.loads(self._s.value("savedSearches", "[]"))
        except (TypeError, ValueError):
            return []
        out = []
        for r in raw if isinstance(raw, list) else []:
            if not isinstance(r, dict):
                continue
            vals = [r.get(k) for k in ("id", "name", "root", "query")]
            if not all(isinstance(v, str) and v for v in vals):
                continue
            out.append({"id": vals[0], "name": vals[1], "root": vals[2], "query": vals[3],
                        "kind": r["kind"] if r.get("kind") in KINDS else "name"})
        return out

    def _save(self):
        self._s.setValue("savedSearches", json.dumps(self._items, ensure_ascii=False))
        self.changed.emit()

    def _list(self):
        return [dict(i, missing=not os.path.isdir(i["root"])) for i in self._items]

    items = Property("QVariantList", _list, notify=changed)

    def _find_name(self, name, skip=None):
        f = fold(name)
        return next((i for i in self._items if fold(i["name"]) == f and i["id"] != skip), None)

    @Slot(str, str, str, str, result=bool)
    def save(self, name, root, query, kind):
        """Aramayı kaydeder; aynı adlı kayıt varsa onun yerine geçer."""
        name, query = name.strip(), query.strip()
        if not name or not query or not root:
            return False
        kind = kind if kind in KINDS else "name"
        old = self._find_name(name)
        if old:
            old.update(name=name, root=root, query=query, kind=kind)
        else:
            self._items.append({"id": uuid.uuid4().hex[:12], "name": name, "root": root, "query": query, "kind": kind})
        self._save()
        return True

    @Slot(str, str, result=bool)
    def rename(self, sid, name):
        name = name.strip()
        item = next((i for i in self._items if i["id"] == sid), None)
        if not item or not name or self._find_name(name, skip=sid):
            return False
        item["name"] = name
        self._save()
        return True

    @Slot(str)
    def remove(self, sid):
        n = len(self._items)
        self._items = [i for i in self._items if i["id"] != sid]
        if len(self._items) != n:
            self._save()

    @Slot(str, result=bool)
    def nameTaken(self, name):
        return bool(self._find_name(name.strip()))

    # ---- arama kutusu yardımcıları (ayrıştırıcıya ince bir köprü) ----
    @Slot(str, result=str)
    def problem(self, text):
        return searchquery.problem(text)

    @Slot(str, result="QVariantList")
    def suggest(self, text):
        return searchquery.suggest(text)

    @Slot(str, str, result=str)
    def withFilter(self, text, token):
        return searchquery.with_filter(text, token)

    @Slot(str, result=str)
    def withoutFilters(self, text):
        return searchquery.without_filters(text)
