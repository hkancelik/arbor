"""ArchiveListing.qml'i ekransız yükler, verilen arşivin listesini bekler, sonucu JSON olarak basar.

    python3 tests/_archive_qml_probe.py ARŞİV [İKİNCİ_ARŞİV]
İkinci arşiv verilirse yol hemen ona çevrilir: ilk arşivin (bayat) sonucu hiç görünmemeli.
"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Theme, Config'i okur: kullanıcının gerçek ayarlarına değil boş, geçici ayarlara baksın
_cfg = tempfile.TemporaryDirectory(prefix="arbor-alist-cfg-")  # çıkışta silinir
os.environ["XDG_CONFIG_HOME"] = _cfg.name

from PySide6.QtCore import QObject, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlComponent, QQmlEngine, qmlRegisterSingletonInstance  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402

QQuickStyle.setStyle("Basic")
app = QGuiApplication(sys.argv)

from backend.archivelist import ArchiveLister  # noqa: E402
from backend.prefs import Config  # noqa: E402
from backend.providers import IconProvider  # noqa: E402

lister = ArchiveLister()
qmlRegisterSingletonInstance(ArchiveLister, "Arbor", 1, 0, "Archives", lister)
config = Config()
qmlRegisterSingletonInstance(Config, "Arbor", 1, 0, "Config", config)
engine = QQmlEngine()
engine.addImageProvider("icon", IconProvider())
errors = []
engine.warnings.connect(lambda ws: errors.extend(w.toString() for w in ws))
comp = QQmlComponent(engine, QUrl.fromLocalFile(os.path.join(ROOT, "qml", "ArchiveListing.qml")))
obj = comp.create()
if obj is None:
    print(json.dumps({"errors": [e.toString() for e in comp.errors()]}))
    sys.exit(1)
obj.setProperty("width", 400)
obj.setProperty("height", 600)
obj.setProperty("path", sys.argv[1])
if len(sys.argv) > 2:
    obj.setProperty("path", sys.argv[2])


def poll():
    r = obj.property("result")
    if r is not None:
        r = r.toVariant() if hasattr(r, "toVariant") else r
        summary = obj.findChild(QObject, "summary")
        print(json.dumps({"rows": [x["name"] for x in r.get("rows", [])], "ok": r.get("ok"),
                          "error": r.get("error"), "summary": summary.property("text") if summary else None, "loading": obj.property("loading"), "warnings": errors}))
        app.quit()


t = QTimer()
t.timeout.connect(poll)
t.start(20)
QTimer.singleShot(8000, lambda: (print(json.dumps({"timeout": True, "warnings": errors})), app.quit()))
app.exec()
