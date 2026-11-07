"""test_launcher.py'nin özel D-Bus oturumunda çalıştırdığı sahte Arbor: gelen istekleri JSON satırı olarak yazar."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from PySide6.QtCore import QCoreApplication  # noqa: E402

from backend.dbus_service import FileManager1, register  # noqa: E402

app = QCoreApplication([])
fm1 = FileManager1()
fm1.requested.connect(lambda mode, paths, token: print("REQ " + json.dumps([mode, list(paths), token]), flush=True))
res = register(fm1)
print("READY " + json.dumps(res), flush=True)
app.exec()
