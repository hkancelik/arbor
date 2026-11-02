#!/usr/bin/env python3
"""Tether: KDE Plasma için dosya yöneticisi."""
import configparser
import json
import os
import signal
import sys

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterSingletonInstance
from PySide6.QtQuickControls2 import QQuickStyle

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from backend import model  # noqa: E402,F401  (FolderModel'i QML'e kaydeder)
from backend.apps import Apps  # noqa: E402
from backend.cloud import Cloud  # noqa: E402
from backend.convertjobs import Converter  # noqa: E402
from backend.dbus_service import FileManager1, forward_to_running, register  # noqa: E402
from backend.ops import FileOps  # noqa: E402
from backend.places import Places  # noqa: E402
from backend.picker import Picker  # noqa: E402
from backend.plasma import Plasma  # noqa: E402
from backend.shell import Shell  # noqa: E402
from backend.tags import Tags  # noqa: E402
from backend.wallpaper import Wallpaper  # noqa: E402
from backend.providers import FolderPreviewProvider, IconProvider, ThumbProvider, ViewProvider  # noqa: E402


def _ensure_icon_theme():
    if QIcon.themeName() not in ("", "hicolor"):
        return
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        cfg.read(os.path.expanduser("~/.config/kdeglobals"))
        theme = cfg.get("Icons", "Theme", fallback="breeze")
    except configparser.Error:
        theme = "breeze"
    QIcon.setThemeName(theme)


def build(argv):
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(argv)
    app.setApplicationName("Tether")
    app.setOrganizationName("Tether")
    app.setApplicationDisplayName("Tether")
    app.setDesktopFileName("tether")
    _ensure_icon_theme()
    app.setWindowIcon(QIcon.fromTheme("tether", QIcon(os.path.join(HERE, "icons", "tether.svg"))))
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    pick_req = {}
    if "--pick" in argv:
        i = argv.index("--pick")
        try:
            pick_req = json.loads(argv[i + 1])
        except (IndexError, ValueError):
            pick_req = {"mode": "open"}
        argv = argv[:i] + argv[i + 2:]
    flags = {a for a in argv[1:] if a.startswith("--")}
    targets = [a for a in argv[1:] if not a.startswith("-")]
    standalone = "--standalone" in flags or os.environ.get("TETHER_STANDALONE") or pick_req
    if not standalone and "--dbus" not in flags and forward_to_running([os.path.abspath(os.path.expanduser(t)) for t in targets]):
        sys.exit(0)

    ops, places, apps, tags = FileOps(), Places(), Apps(), Tags()
    ops.itemsChanged.connect(lambda _p: places.changed.emit())
    qmlRegisterSingletonInstance(Tags, "Tether", 1, 0, "Tags", tags)
    wallpaper = Wallpaper(ops)
    qmlRegisterSingletonInstance(Wallpaper, "Tether", 1, 0, "Wallpaper", wallpaper)
    picker = Picker(pick_req)
    qmlRegisterSingletonInstance(Picker, "Tether", 1, 0, "Picker", picker)
    if pick_req:
        targets = [picker.start_folder()]
    shell = Shell()
    qmlRegisterSingletonInstance(Shell, "Tether", 1, 0, "Shell", shell)
    fm1 = FileManager1()
    if not standalone:
        register(fm1)

    def _token(_mode, _paths, token):
        if token:
            os.environ["XDG_ACTIVATION_TOKEN"] = token
    fm1.requested.connect(_token)
    qmlRegisterSingletonInstance(FileManager1, "Tether", 1, 0, "Bus", fm1)
    qmlRegisterSingletonInstance(FileOps, "Tether", 1, 0, "FileOps", ops)
    converter = Converter(ops)
    qmlRegisterSingletonInstance(Converter, "Tether", 1, 0, "Converter", converter)
    qmlRegisterSingletonInstance(Places, "Tether", 1, 0, "Places", places)
    qmlRegisterSingletonInstance(Apps, "Tether", 1, 0, "Apps", apps)
    cloud, plasma = Cloud(), Plasma()
    qmlRegisterSingletonInstance(Cloud, "Tether", 1, 0, "Cloud", cloud)
    app.aboutToQuit.connect(cloud.shutdown)
    qmlRegisterSingletonInstance(Plasma, "Tether", 1, 0, "Plasma", plasma)

    engine = QQmlApplicationEngine()
    engine.warnings.connect(lambda ws: [print(w.toString(), file=sys.stderr) for w in ws])
    engine.addImageProvider("icon", IconProvider())
    engine.addImageProvider("thumb", ThumbProvider())
    engine.addImageProvider("view", ViewProvider())
    engine.addImageProvider("folderprev", FolderPreviewProvider())

    start, select = "", ""
    if targets:
        start = ops.normalize(targets[0])
        if os.path.isfile(start):
            start, select = os.path.dirname(start), os.path.basename(start)
    engine.setInitialProperties({"startPath": start if os.path.isdir(start) else "",
                                 "startSelect": select,
                                 "waitForRequest": "--dbus" in flags and not targets})
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, "qml", "Main.qml")))
    if not engine.rootObjects():
        sys.exit(1)
    app._keep = (ops, converter, places, apps, fm1, engine, tags, shell, picker, wallpaper, cloud, plasma)
    return app, engine


def main():
    app, engine = build(sys.argv)
    shot = os.environ.get("TETHER_SCREENSHOT")
    if shot:
        win = engine.rootObjects()[0]

        def grab():
            win.grabWindow().save(shot)
            app.quit()
        QTimer.singleShot(int(os.environ.get("TETHER_SCREENSHOT_DELAY", "2500")), grab)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
