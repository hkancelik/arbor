"""Yalıtılmış resim çözücü: bwrap içinde, ağsız, dosya sistemini görmeden çalışır.

Pusula dosyanın baytlarını standart girdiden gönderir, bu süreç resmi çözüp küçültür ve ham piksel
olarak geri yazar. Kötü niyetli bir resim, resim kitaplıklarındaki bir hatayı tetiklese bile bu süreçten
çıkamaz: okuyabileceği tek dosya kendisine gönderilen, yazabileceği tek yer standart çıktıdır.

İstek:  ">BII" (işlem, en uzun kenar, biçim uzunluğu) + ">Q" (veri uzunluğu) + biçim + veri
Yanıt:  ">B" durum + ">III" (genişlik, yükseklik, satır baytı) + pikseller   (işlem 1: çöz)
        ">B" durum + ">II" (genişlik, yükseklik)                              (işlem 2: boyut)
"""
import os
import resource
import signal
import struct
import sys

# Kitaplıklar yüklenmeden önce sınırlar: en çok 2 GB bellek, dosyaya yazma ve çekirdek dökümü yok
resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))
resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QImageReader  # noqa: E402

QImageReader.setAllocationLimit(256)
app = QGuiApplication(["pusula-decoder", "-platform", "offscreen"])
inp, out = sys.stdin.buffer, sys.stdout.buffer


def _read(n):
    buf = b""
    while len(buf) < n:
        chunk = inp.read(n - len(buf))
        if not chunk:
            sys.exit(0)
        buf += chunk
    return buf


def _reader(data, fmt):
    ba = QByteArray(data)
    dev = QBuffer()
    dev.setData(ba)
    dev.open(QIODevice.ReadOnly)
    r = QImageReader(dev)
    if not r.canRead() and fmt:
        dev.seek(0)
        r = QImageReader(dev, fmt.encode())
    r.setAutoTransform(True)
    return r, dev, ba


def _decode(data, fmt, side):
    r, _dev, _ba = _reader(data, fmt)
    s = r.size()
    if s.isValid() and (s.width() > side or s.height() > side):
        t = s.scaled(side, side, Qt.KeepAspectRatio)
        t.setWidth(max(1, t.width()))
        t.setHeight(max(1, t.height()))
        r.setScaledSize(t)
    img = r.read()
    if img.isNull():
        return None
    if img.width() > side or img.height() > side:
        img = img.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return img.convertToFormat(QImage.Format_ARGB32_Premultiplied)


def main():
    while True:
        op, side, flen = struct.unpack(">BII", _read(9))
        (dlen,) = struct.unpack(">Q", _read(8))
        fmt = _read(flen).decode(errors="ignore") if flen else ""
        data = _read(dlen)
        signal.alarm(10)          # tek bir resim 10 saniyeden uzun sürerse süreç ölür, Pusula yenisini açar
        try:
            if op == 2:
                r, _dev, _ba = _reader(data, fmt)
                s = r.size()
                out.write(struct.pack(">BII", 0, s.width(), s.height()) if s.isValid() else b"\1")
            else:
                img = _decode(data, fmt, max(1, min(side, 4096)))
                if img is None:
                    out.write(b"\1")
                else:
                    bits = bytes(img.constBits())[: img.sizeInBytes()]
                    out.write(struct.pack(">BIII", 0, img.width(), img.height(), img.bytesPerLine()) + bits)
        finally:
            signal.alarm(0)
        out.flush()


if __name__ == "__main__":
    main()
