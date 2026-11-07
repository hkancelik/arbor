"""Medya görünümü için çekim tarihleri: fotoğrafların EXIF tarihi arka planda okunur.

Okuma photoexif.py üzerinden (bubblewrap içinde exiv2) yapılır; EXIF'i olmayan dosya için model değişme
tarihini kullanır. Okuyucu 48'lik gruplarla ilerler ve her grubu ayrı sinyalle bildirir: büyük klasörde
tarihler geldikçe gruplar yerine oturur, arayüz beklemez.
"""
import atexit
import time
from datetime import datetime

from PySide6.QtCore import QThread, Signal

from . import photoexif

CHUNK = 48

# çalışan okuyucular: süreç kapanırken hâlâ çalışan bir QThread yok edilirse Qt süreci öldürür
_live = set()


@atexit.register
def _stop_all():
    # PySide'ın kendi kapanış temizliğinden önce çalışır (atexit sırası tersine)
    for t in list(_live):
        t.cancelled = True
        t.wait(5000)


def read_dates(paths):
    """{yol: epoch} — yalnızca EXIF çekim tarihi okunabilenler bulunur."""
    out = {}
    for p, meta in photoexif.read_many(list(paths)).items():
        raw = meta.get("rawTaken")
        if not raw:
            continue
        try:
            out[p] = datetime.strptime(raw, "%Y:%m:%d %H:%M:%S").timestamp()
        except (ValueError, OverflowError, OSError):
            continue
    return out


class DateReader(QThread):
    """paths: [(yol, mtime)] → got(gen, {yol: (mtime, epoch ya da None)}) gruplar halinde."""
    got = Signal(int, object)

    def __init__(self, gen, items, parent=None):
        super().__init__(parent)
        self.gen, self.items = gen, list(items)
        self.cancelled = False
        _live.add(self)
        self.finished.connect(lambda: _live.discard(self))

    def run(self):
        for i in range(0, len(self.items), CHUNK):
            if self.cancelled:
                return
            chunk = self.items[i:i + CHUNK]
            try:
                found = read_dates([p for p, _m in chunk])
            except Exception:       # bozuk bir dosya listeyi durdurmasın
                found = {}
            self.got.emit(self.gen, {p: (m, found.get(p)) for p, m in chunk})
            time.sleep(0)
