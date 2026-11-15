"""test_resident.py'nin ayrı süreçte çalıştırdığı yardımcı: hızlı başlatma akışını gerçek QML penceresiyle dener.

Kullanıcının gerçek ayarlarına dokunmasın diye XDG_CONFIG_HOME/XDG_CACHE_HOME çağıran tarafından geçici klasöre
yönlendirilir. Sonuçları tek satır JSON olarak yazar.
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import main as m  # noqa: E402
from PySide6.QtCore import QCoreApplication  # noqa: E402

target_a, target_b, target_c = sys.argv[1:4]
out = {}


def spin(cond, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if cond():
            return True
        time.sleep(0.002)
    return cond()


app, engine = m.build(["arbor", "--standalone", "--resident"])
win = engine.rootObjects()[0]
fm1 = app._keep[4]
resident = next(o for o in app._keep if type(o).__name__ == "Resident")
spin(lambda: win.property("cv") is not None)
out["starts_hidden"] = not win.isVisible()
out["quit_on_last_closed"] = app.quitOnLastWindowClosed()
out["resident_enabled"] = bool(resident.property("enabled"))


def cur_path():
    cv = win.property("cv")
    return cv.property("path") if cv else None


def tab_count():
    return int(win.property("tabCount"))


# 1) gizliyken istek: pencere görünür, tek sekme, istenen klasörde
fm1.requested.emit("folders", [target_a], "")
out["shown_after_request"] = spin(lambda: win.isVisible())
out["path_after_request"] = spin(lambda: cur_path() == target_a) and cur_path()
out["tabs_after_request"] = tab_count()

# 2) görünürken istek: yeni sekme açılır, eski sekme kalır
fm1.requested.emit("folders", [target_c], "")
out["path_third"] = spin(lambda: cur_path() == target_c) and cur_path()
out["tabs_third"] = tab_count()

# 3) kapat: pencere gizlenir, süreç yaşar
win.close()
QCoreApplication.processEvents()
out["hidden_after_close"] = not win.isVisible()
out["fresh_after_close"] = bool(win.property("freshOnShow"))
# gizli pencerede eski sekmeler bellekte durmasın
out["tabs_after_close"] = tab_count()
out["trim_result"] = resident.trimMemory()

# 4) yeni istek: yine gösterilir ve iki sekmelik eski oturum sıfırlanır
fm1.requested.emit("folders", [target_b], "")
out["shown_again"] = spin(lambda: win.isVisible())
out["path_second"] = spin(lambda: cur_path() == target_b) and cur_path()
out["fresh_cleared"] = not win.property("freshOnShow")
out["tabs_second"] = tab_count()

# 5) kapatma tercihi: kapatınca gerçekten çıkmalı
resident.setEnabled(False)
out["quit_on_last_closed_after_disable"] = app.quitOnLastWindowClosed()
out["enabled_after_disable"] = bool(resident.property("enabled"))
auto = os.path.join(os.environ["XDG_CONFIG_HOME"], "autostart", "arbor-resident.desktop")
out["autostart_after_disable"] = os.path.exists(auto)
resident.setEnabled(True)
out["autostart_after_enable"] = os.path.exists(auto)
out["autostart_text"] = open(auto, encoding="utf-8").read() if os.path.exists(auto) else ""
resident.setEnabled(False)
out["autostart_removed"] = not os.path.exists(auto)

print("RESULT " + json.dumps(out), flush=True)
os._exit(0)
