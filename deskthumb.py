"""Plasma'nın klasör önizlemesi için Arbor küçük resimleyicisi (bkz. backend/deskthumb.py).
Kullanım: python3 deskthumb.py <klasör yolu ya da file:// adresi> <çıktı.png> <boy>"""
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtGui import QGuiApplication  # noqa: E402

if __name__ == "__main__":
    app = QGuiApplication(sys.argv[:1])
    app.setOrganizationName("Arbor")
    from backend.deskthumb import main
    sys.exit(main(sys.argv[1:]))
