"""Disk kullanımı penceresini gerçek Arbor penceresinde ekransız açar: tarar, klasöre iner, öğeyi çöpe atar,
Ctrl+Z ile geri alır; her adımın görünümünü JSON olarak basar. HOME ve XDG_* çağıran tarafından geçici verilir.

    python3 tests/_usage_qml_probe.py KLASÖR
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
target = sys.argv[1]
sys.argv = ["main.py", "--standalone", target]

import main  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtQml import QQmlExpression  # noqa: E402

app, engine = main.build(sys.argv)
root = engine.rootObjects()[0]
ctx = engine.contextForObject(root)
out = {"errors": []}


def ev(js):
    e = QQmlExpression(ctx, root, js)
    r = e.evaluate()
    if e.hasError():
        out["errors"].append(e.error().toString())
    return r


_FIND = "(function f(it, n) { if (!it) return null; if (it.objectName === n) return it; var c = it.children || [];" \
        " for (var i = 0; i < c.length; i++) { var r = f(c[i], n); if (r) return r } return null })"


def snap(name):
    v = ev("usageDialog.v")
    v = v[0] if isinstance(v, tuple) else v
    v = v.toVariant() if hasattr(v, "toVariant") else v
    cap = ev("(function(){ var c = %s(usageDialog.contentItem, 'diskCapsule');"
             " return c ? {layers: (c.layers || []).length, caption: String(c.caption || '')}"
             " : {layers: 0, caption: ''} })()" % _FIND)
    cap = cap[0] if isinstance(cap, tuple) else cap
    cap = cap.toVariant() if hasattr(cap, "toVariant") else cap
    out[name] = {"path": v.get("path"), "files": v.get("files"), "size": v.get("size"),
                 "items": [i["name"] for i in v.get("items", [])], "arcs": len(v.get("arcs", [])),
                 "capsule": cap}


steps = [
    (300, lambda: ev("usageDialog.start(%r)" % target)),
    (1500, lambda: (snap("scanned"), ev("usageDialog.drillTo(%r)" % os.path.join(target, "big")))),
    (1700, lambda: (snap("drilled"), ev("usageDialog.up()"))),
    (1900, lambda: (snap("up"), ev("usageDialog.trashItem({path: %r, other: false})" % os.path.join(target, "big", "a.bin")))),
    (3000, lambda: (snap("trashed"), ev("FileOps.undo()"))),
    (4200, lambda: (snap("undone"), app.quit())),
]
for ms, fn in steps:
    QTimer.singleShot(ms, fn)
QTimer.singleShot(9000, app.quit)
app.exec()
main.shutdown(engine)
print(json.dumps(out))
