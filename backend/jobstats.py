"""İş hızı (üstel hareketli ortalama) ve kalan süre hesaplama/biçimlendirme."""
import math

from .i18n import tr
from .util import fmt_size

ALPHA = 0.3


class Rate:
    """Birim/saniye hızı üstel ortalamayla (alpha = 0.3) ve kalan süreyi hesaplar."""

    def __init__(self):
        self._last_t = None
        self._last_done = 0.0
        self._done = 0.0
        self._total = 0.0
        self.speed = 0.0

    def update(self, done: float, total: float, t: float) -> None:
        self._total = float(total)
        if self._last_t is None:
            self._last_t = float(t)
            self._last_done = float(done)
            self._done = float(done)
            return
        if t <= self._last_t or done < self._last_done:
            return
        dt = t - self._last_t
        inst = (done - self._last_done) / dt
        self.speed = inst if self.speed == 0.0 else (ALPHA * inst + (1.0 - ALPHA) * self.speed)
        self._last_t = float(t)
        self._last_done = float(done)
        self._done = float(done)

    @property
    def eta(self) -> float:
        if self.speed <= 0.0 or self._total <= 0.0:
            return -1.0
        return max(0.0, (self._total - self._done) / self.speed)


def fmt_eta(seconds: float) -> str:
    if seconds < 0:
        return ""
    if seconds < 60:
        return tr("%1 sn kaldı", math.ceil(seconds))
    if seconds < 3600:
        return tr("%1 dk kaldı", max(1, round(seconds / 60)))
    m = int(seconds) // 60
    return tr("%1 sa %2 dk kaldı", m // 60, m % 60)


def fmt_speed(bps: float) -> str:
    if bps <= 0:
        return ""
    return fmt_size(int(bps)) + tr("/sn")
