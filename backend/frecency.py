"""Sık gidilen klasörler (zoxide benzeri "frecency") ve komut paletinin sıralaması.

Her klasöre girişte ziyaret sayısı ve son ziyaret zamanı tutulur; puan, sayının zamana göre azalan bir
katsayıyla çarpımıdır. Kayıt $XDG_STATE_HOME/arbor/frecency.json dosyasındadır (~/.local/share/arbor
kurulum klasörü olduğu için oraya yazılmaz). Ziyaretler bellekte birikir ve birkaç saniyede bir yazılır.

Paletin bulanık eşleşmesi de buradadır: havuz palet açılınca bir kez verilir (setPool), her tuşta
yalnızca sorgu gelir (rank). Karşılaştırmalar util.fold ile yapılır: i/ı/İ/I aynı sayılır.
"""
import json
import math
import os
import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from .util import CLOUD_ROOT, fold

MAX_TOTAL = 5000        # toplam ziyaret bunu aşınca hepsi küçültülür, 1'in altına düşenler silinir
MAX_ENTRIES = 1000      # en çok bu kadar klasör tutulur
MAX_RESULTS = 60        # palette gösterilen sonuç sayısı
BOOST = 0.1             # frecency'nin eşleşme puanına etkisi (logaritmik)
# takılı olmayan sürücü ya da bulut bağlantısı yüzünden "yok" görünen klasörler silinmez
KEEP_PREFIXES = ("/run/media/", "/media/", "/mnt/", "/run/user/", CLOUD_ROOT + "/")
_SEP = " -_./"


def default_file():
    state = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(state, "arbor", "frecency.json")


def weight(count, last, now):
    """zoxide'ın katsayıları: son bir saat ×4, son bir gün ×2, son bir hafta ×½, daha eski ×¼."""
    age = now - last
    if age < 3600:
        return count * 4
    if age < 86400:
        return count * 2
    if age < 7 * 86400:
        return count / 2
    return count / 4


# ---- eşleşme (metinler önceden fold edilmiş olmalı) ----
def fuzzy(q, s):
    """Ardışık ve kelime başı eşleşmeleri ödüllendiren alt dizi eşleşmesi; eşleşmezse 0.
    Her harf, öncekinden sonraki ilk geçtiği yerde aranır (str.find: her tuşta hızlı)."""
    if not q:
        return 1
    sc, prev, pos = 0, -2, 0
    for ch in q:
        i = s.find(ch, pos)
        if i < 0:
            return 0
        sc += 1 + (3 if i == 0 or s[i - 1] in _SEP else 0) + (2 if prev == i - 1 else 0)
        prev = i
        pos = i + 1
    return sc - len(s) * 0.02


def _path_match(terms, p):
    """zoxide gibi: kelimeler yolda sırayla geçmeli, sonuncusu son parçada (klasör adında) olmalı."""
    pos, sc = 0, 0
    last_start = p.rfind("/") + 1
    for k, t in enumerate(terms):
        i = p.find(t, max(pos, last_start) if k == len(terms) - 1 else pos)
        if i < 0:
            return 0
        sc += 3 * len(t) - 2 + (3 if i == 0 or p[i - 1] in _SEP else 0)
        pos = i + len(t)
    return sc - len(p) * 0.02


def path_match(terms, path):
    return _path_match([fold(t) for t in terms], fold(path))


def prepare(items, scores):
    """Palet havuzunu bir kez hazırlar: [(tür, başlık, yol, frecency)] (metinler fold edilmiş)."""
    out = []
    for it in items:
        kind, sub = it.get("kind"), str(it.get("sub") or "")
        out.append((kind, fold(str(it.get("title") or "")), fold(sub) if kind == "dir" else "",
                    scores.get(sub, 0) if kind == "dir" else 0))
    return out


def rank_prepared(text, prepared):
    terms = fold(text).split()
    if not terms:
        return list(range(min(len(prepared), MAX_RESULTS)))
    q = "".join(terms)
    multi = len(terms) > 1
    scored = []
    for idx, (kind, ft, fp, fr) in enumerate(prepared):
        s = fuzzy(q, ft) * 1.3
        if kind == "dir":
            s = max(s, _path_match(terms, fp) if multi else fuzzy(q, fp) * 0.6)
            if s > 0 and fr > 0:
                s *= 1 + BOOST * math.log1p(fr)
        if s > 0:
            scored.append((-s, idx))
    scored.sort()
    return [idx for _s, idx in scored[:MAX_RESULTS]]


def rank_items(text, items, scores):
    return rank_prepared(text, prepare(items, scores))


class Frecency(QObject):
    _pruned = Signal(object)

    def __init__(self, path=None, prune=True, delay_ms=5000, parent=None):
        super().__init__(parent)
        self._file = path or default_file()
        self._data = self._load()
        self._pool = []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(delay_ms)
        self._timer.timeout.connect(self.flush)
        self._pruned.connect(self._on_pruned)
        if prune and self._data:
            self._start_prune()

    def _load(self):
        try:
            with open(self._file, encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            return {}
        if not isinstance(raw, dict):
            return {}
        out = {}
        for p, v in raw.items():
            if isinstance(p, str) and isinstance(v, list) and len(v) == 2 \
                    and all(isinstance(x, (int, float)) for x in v):
                out[p] = [float(v[0]), int(v[1])]
        return out

    @Slot()
    def flush(self):
        """Bekleyen değişiklikleri hemen yazar (kapanışta da çağrılır)."""
        self._timer.stop()
        try:
            os.makedirs(os.path.dirname(self._file), exist_ok=True)
            tmp = self._file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({p: [round(c, 3), t] for p, (c, t) in self._data.items()}, fh, ensure_ascii=False)
            os.replace(tmp, self._file)
        except OSError:
            pass

    def _schedule(self):
        if not self._timer.isActive():
            self._timer.start()

    @Slot(str)
    def visit(self, path):
        if not path or "://" in path:
            return
        e = self._data.get(path)
        self._data[path] = [(e[0] if e else 0) + 1, int(time.time())]
        self._age(path)
        self._schedule()

    def _age(self, keep):
        total = sum(c for c, _t in self._data.values())
        if total > MAX_TOTAL:
            f = 0.9 * MAX_TOTAL / total
            self._data = {p: [c * f, t] for p, (c, t) in self._data.items() if c * f >= 1 or p == keep}
        if len(self._data) > MAX_ENTRIES:
            now = time.time()
            order = sorted((p for p in self._data if p != keep),
                           key=lambda p: (weight(*self._data[p], now), self._data[p][1]))
            for p in order[:len(self._data) - MAX_ENTRIES]:
                del self._data[p]

    def _start_prune(self):
        paths = [p for p in self._data if not p.startswith(KEEP_PREFIXES)]

        def work():
            self._pruned.emit([p for p in paths if not os.path.isdir(p)])
        threading.Thread(target=work, daemon=True).start()

    def _on_pruned(self, gone):
        if gone:
            for p in gone:
                self._data.pop(p, None)
            self._schedule()

    def count(self, path):
        e = self._data.get(path)
        return e[0] if e else 0

    def total(self):
        return sum(c for c, _t in self._data.values())

    def scores(self):
        now = time.time()
        return {p: weight(c, t, now) for p, (c, t) in self._data.items()}

    @Slot(int, result="QVariantList")
    def top(self, n):
        """En sık gidilen n klasör, puana göre."""
        s = self.scores()
        return sorted(s, key=s.get, reverse=True)[:n]

    @Slot("QVariantList")
    def setPool(self, items):
        """Palet açılınca: [{kind, title, sub}] bir kez hazırlanır."""
        self._pool = prepare(items, self.scores())

    @Slot(str, result="QVariantList")
    def rank(self, text):
        """Her tuşta: havuzdaki eşleşen öğelerin sıraları, iyiden kötüye."""
        return rank_prepared(text, self._pool)
