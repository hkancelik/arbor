#!/usr/bin/env python3
"""Arbor: KDE Plasma için dosya yöneticisi."""
import json
import os
import signal
import sys

from PySide6.QtCore import QCoreApplication, QEvent, QTimer, QUrl
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterSingletonInstance, qmlRegisterType
from PySide6.QtQuickControls2 import QQuickStyle

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from backend import design, i18n, model  # noqa: E402,F401  (FolderModel'i QML'e kaydeder)
from backend.apps import Apps  # noqa: E402
from backend.archivelist import ArchiveLister  # noqa: E402
from backend.cloud import Cloud  # noqa: E402
from backend.diskusage import DiskUsage  # noqa: E402
from backend.convertjobs import Converter  # noqa: E402
from backend.duplicates import DuplicateFinder  # noqa: E402
from backend.dbus_service import FileManager1, forward_to_running, register, running_instance  # noqa: E402
from backend.frecency import Frecency  # noqa: E402
from backend.highlight import Highlighter  # noqa: E402
from backend.systemfolders import SystemFolders  # noqa: E402
from backend.ops import FileOps  # noqa: E402
from backend.mediainfo import MediaInfo  # noqa: E402
from backend.pagenav import PageNav, PageProvider  # noqa: E402
from backend.videostrip import StripProvider, VideoStrip  # noqa: E402
from backend.places import Places  # noqa: E402
from backend.searches import Searches  # noqa: E402
from backend.picker import Picker  # noqa: E402
from backend.plasma import Plasma  # noqa: E402
from backend.prefs import Config  # noqa: E402
from backend.resident import Resident  # noqa: E402
from backend.trashkeeper import TrashKeeper  # noqa: E402
from backend.terminal import Terminal  # noqa: E402
from backend.tags import Tags  # noqa: E402
from backend.wallpaper import Wallpaper  # noqa: E402
from backend.providers import (FilePreviewProvider, FolderLayerProvider, FolderPreviewProvider, IconProvider, ThumbProvider,  # noqa: E402
                               ViewProvider)


def _ensure_icon_theme():
    if QIcon.themeName() not in ("", "hicolor"):
        return
    import configparser    # yalnızca Plasma dışında gerekir: her açılışta içe aktarılmasın
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        cfg.read(os.path.expanduser("~/.config/kdeglobals"))
        theme = cfg.get("Icons", "Theme", fallback="breeze")
    except configparser.Error:
        theme = "breeze"
    QIcon.setThemeName(theme)


def build(argv):
    if "--warmup" in argv:
        # kurulumda QML derleme önbelleğini ısıtır: ilk gerçek açılış derleme beklemesin (ekran gerekmez)
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(argv)
    app.setApplicationName("Arbor")
    app.setOrganizationName("Arbor")
    app.setApplicationDisplayName("Arbor")
    app.setDesktopFileName("arbor")
    i18n.apply(i18n.saved_language())
    _ensure_icon_theme()
    app.setWindowIcon(QIcon.fromTheme("arbor", QIcon(os.path.join(HERE, "icons", "arbor-256.png"))))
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
    standalone = "--standalone" in flags or "--warmup" in flags or os.environ.get("ARBOR_STANDALONE") or pick_req
    if "--resident" in flags and not standalone and running_instance():
        sys.exit(0)     # oturum açılışında zaten bir Arbor varsa ikincisini başlatma
    if not standalone and "--dbus" not in flags and "--resident" not in flags and forward_to_running([os.path.abspath(os.path.expanduser(t)) for t in targets]):
        sys.exit(0)

    ops, places, apps, tags = FileOps(), Places(), Apps(), Tags()
    ops.itemsChanged.connect(lambda _p: places.changed.emit())
    if not pick_req and "--warmup" not in flags:
        # geri alma geçmişi kapanınca kaybolmasın ($XDG_STATE_HOME/arbor/undo.json); kapanışta son yazım
        ops.enable_undo_persistence()
        app.aboutToQuit.connect(ops.flush_undo)
    qmlRegisterSingletonInstance(Tags, "Arbor", 1, 0, "Tags", tags)
    wallpaper = Wallpaper(ops)
    qmlRegisterSingletonInstance(Wallpaper, "Arbor", 1, 0, "Wallpaper", wallpaper)
    picker = Picker(pick_req)
    qmlRegisterSingletonInstance(Picker, "Arbor", 1, 0, "Picker", picker)
    if pick_req:
        targets = [picker.start_folder()]
    qmlRegisterType(Terminal, "Arbor", 1, 0, "Terminal")
    fm1 = FileManager1()
    if not standalone:
        register(fm1)

    def _token(_mode, _paths, token):
        if token:
            os.environ["XDG_ACTIVATION_TOKEN"] = token
    fm1.requested.connect(_token)
    qmlRegisterSingletonInstance(FileManager1, "Arbor", 1, 0, "Bus", fm1)
    qmlRegisterSingletonInstance(FileOps, "Arbor", 1, 0, "FileOps", ops)
    converter = Converter(ops)
    qmlRegisterSingletonInstance(Converter, "Arbor", 1, 0, "Converter", converter)
    app._highlight = Highlighter()      # önizlemede sözdizimi renklendirme (arka planda)
    qmlRegisterSingletonInstance(Highlighter, "Arbor", 1, 0, "Highlight", app._highlight)
    app.aboutToQuit.connect(app._highlight.shutdown)
    app._media = MediaInfo()      # ses/video bilgisi (ayrıntı paneli, Hızlı Bakış)
    qmlRegisterSingletonInstance(MediaInfo, "Arbor", 1, 0, "MediaInfo", app._media)
    app._pagenav = PageNav()      # PDF sayfa sayısı (Hızlı Bakış, ayrıntı paneli)
    qmlRegisterSingletonInstance(PageNav, "Arbor", 1, 0, "PageNav", app._pagenav)
    app._strip = VideoStrip()     # video zaman çizelgesi karesi şeridi (Hızlı Bakış)
    qmlRegisterSingletonInstance(VideoStrip, "Arbor", 1, 0, "VideoStrip", app._strip)
    app._archives = ArchiveLister()   # arşivin içini açmadan listeleme (ayrıntı paneli, Hızlı Bakış)
    qmlRegisterSingletonInstance(ArchiveLister, "Arbor", 1, 0, "Archives", app._archives)
    app._duplicates = DuplicateFinder(ops)    # kopya dosya bulucu (arka planda tarar, çöpe atar)
    qmlRegisterSingletonInstance(DuplicateFinder, "Arbor", 1, 0, "Duplicates", app._duplicates)
    app._usage = DiskUsage()      # disk kullanımı grafiği (taramalar arka planda)
    qmlRegisterSingletonInstance(DiskUsage, "Arbor", 1, 0, "DiskUsage", app._usage)
    app.aboutToQuit.connect(app._usage.cancel)
    qmlRegisterSingletonInstance(Places, "Arbor", 1, 0, "Places", places)
    app._searches = Searches()     # kayıtlı aramalar ve arama süzgeci yardımcıları
    qmlRegisterSingletonInstance(Searches, "Arbor", 1, 0, "Searches", app._searches)
    # sık gidilen klasörler: girişler birikir, gecikmeli ve kapanışta yazılır
    app._frecency = Frecency()
    places.visited.connect(app._frecency.visit)
    app.aboutToQuit.connect(app._frecency.flush)
    qmlRegisterSingletonInstance(Frecency, "Arbor", 1, 0, "Frecency", app._frecency)
    qmlRegisterSingletonInstance(Apps, "Arbor", 1, 0, "Apps", apps)
    cloud, plasma = Cloud(), Plasma()
    qmlRegisterSingletonInstance(Cloud, "Arbor", 1, 0, "Cloud", cloud)
    app.aboutToQuit.connect(cloud.shutdown)
    qmlRegisterSingletonInstance(Plasma, "Arbor", 1, 0, "Plasma", plasma)
    # dosya seçici (--pick) penceresi hiçbir zaman arka planda kalmaz
    resident = Resident(app, force="--resident" in flags, allowed=not pick_req and "--warmup" not in flags)
    qmlRegisterSingletonInstance(Resident, "Arbor", 1, 0, "Resident", resident)

    design.capture_system(app)  # palet ezilmeden önce sistem vurgusunu sakla
    config = Config()
    design.apply(app, config)
    qmlRegisterSingletonInstance(Config, "Arbor", 1, 0, "Config", config)
    # klasörleri masaüstünde ve sistemde de Arbor gibi gösterme (simge teması + masaüstü önizlemesi)
    sysfolders = SystemFolders(config)
    sysfolders.notice.connect(lambda m: ops.notify.emit(m, False))
    ops.itemsChanged.connect(sysfolders.foldersChanged)
    qmlRegisterSingletonInstance(SystemFolders, "Arbor", 1, 0, "SystemFolders", sysfolders)
    keeper = TrashKeeper(config)
    keeper.notify.connect(lambda m: ops.notify.emit(m, False))
    config.changed.connect(keeper.run)
    QTimer.singleShot(3000, keeper.run)   # açılışı yavaşlatmasın

    engine = QQmlApplicationEngine()
    # dil değişince arayüz metinleri hemen yenilenir; arka uçtan gelen kenar çubuğu adları da yeniden istenir
    config.languageChanged.connect(lambda: (i18n.apply(config.language), engine.retranslate(), places.retranslate()))
    engine.warnings.connect(lambda ws: [print(w.toString(), file=sys.stderr) for w in ws])
    engine.addImageProvider("icon", IconProvider())
    engine.addImageProvider("thumb", ThumbProvider())
    engine.addImageProvider("view", ViewProvider())
    engine.addImageProvider("folderprev", FolderPreviewProvider())
    engine.addImageProvider("folderlayer", FolderLayerProvider())
    engine.addImageProvider("fileprev", FilePreviewProvider())
    engine.addImageProvider("page", PageProvider())
    engine.addImageProvider("strip", StripProvider())

    start, select = "", ""
    if targets:
        start = ops.normalize(targets[0])
        if os.path.isfile(start):
            start, select = os.path.dirname(start), os.path.basename(start)
    engine.setInitialProperties({"startPath": start if os.path.isdir(start) else "",
                                 "startSelect": select,
                                 "waitForRequest": "--dbus" in flags and not targets,
                                 "startHidden": "--resident" in flags and not targets and not pick_req})
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, "qml", "Main.qml")))
    if not engine.rootObjects():
        sys.exit(1)
    app._keep = (ops, converter, places, apps, fm1, engine, tags, picker, wallpaper, cloud, plasma, config, resident, keeper, sysfolders)
    return app, engine


def shutdown(engine):
    """Pencereyi QML nesneleri sağlam olduğu sırada yok eder: yoksa Python kapanırken bağlamalar
    çoktan silinmiş modeli okuyup "Cannot read property of null" uyarıları basar."""
    for o in engine.rootObjects():
        o.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def main():
    app, engine = build(sys.argv)
    if "--warmup" in sys.argv:
        QTimer.singleShot(400, app.quit)
    shot = os.environ.get("ARBOR_SCREENSHOT")
    if shot:
        win = engine.rootObjects()[0]

        def grab():
            win.grabWindow().save(shot)
            app.quit()
        QTimer.singleShot(int(os.environ.get("ARBOR_SCREENSHOT_DELAY", "2500")), grab)

    code = app.exec()
    shutdown(engine)
    sys.exit(code)


if __name__ == "__main__":
    main()
