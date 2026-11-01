"""Seçici modu: Pusula portal üzerinden "dosya seç / kaydet" penceresi olarak açıldığında kullanılır."""
import json
import os
import sys

from PySide6.QtCore import QCoreApplication, QMimeDatabase, QObject, QSettings, QUrl, Property, Signal, Slot

from .util import HOME, is_sensitive


def _safe_name(n):
    """Uygulamanın önerdiği dosya adından klasör kısmını atar: "../../.bashrc" gibi adlar seçilen klasörün
    dışına yazdırmasın (portal, Pusula'nın döndürdüğü yola uygulamaya yazma izni verir)."""
    n = str(n or "").replace("\0", "").rsplit("/", 1)[-1].strip()
    return "" if n in ("", ".", "..") else n


def _risk(mode, paths, app):
    """Uygulamaya verilecek erişim tehlikeliyse kullanıcıya gösterilecek (başlık, açıklama); değilse None.
    Portal, burada seçilen yollara sandbox'taki uygulamanın erişmesine izin verir: ~/.config/autostart'a bir
    .desktop ya da ~/.bashrc'ye bir satır yazdırmak, sandbox'tan çıkıp bilgisayarı ele geçirmek demektir."""
    who = f"“{app}”" if app else "Bu uygulama"
    if mode in ("save", "savefiles"):
        bad = [p for p in paths if is_sensitive(p) or p.lower().endswith((".desktop", ".service", ".timer"))]
        if bad:
            return ("Bu konuma kaydetmek tehlikeli olabilir",
                    f"{who} şu dosyayı yazmak istiyor:\n{bad[0]}\n\nGizli ayar klasörlerine, ~/bin'e ya da uygulama "
                    "kısayolu olarak kaydedilen dosyalar oturum açılışında, bir sonraki terminalde ya da uygulama "
                    "menüsünden program çalıştırabilir. Uygulamaya güvenmiyorsanız İndirilenler'e kaydedin.")
        return None
    for p in paths:
        real = os.path.realpath(p)
        if mode == "open" and os.path.isdir(p) and (real == "/" or HOME == real or HOME.startswith(real.rstrip("/") + "/")):
            return ("Tüm ev klasörünüze erişim verilecek",
                    f"{who} şu klasörün tamamına erişebilecek:\n{real}\n\nBu, anahtarlarınızı, parolalarınızı ve "
                    "ayar dosyalarınızı da kapsar. Uygulamanın gerçekten ihtiyaç duyduğu alt klasörü seçin.")
        if is_sensitive(p):
            return ("Gizli bir klasörden seçiyorsunuz",
                    f"{who} şunu okuyabilecek:\n{real}\n\nGizli klasörlerde SSH anahtarları, parolalar ve "
                    "tarayıcı verileri durur.")
    return None


class Picker(QObject):
    changed = Signal()
    riskConfirm = Signal("QVariantList", str, str)   # yollar, başlık, açıklama

    def __init__(self, req=None, parent=None):
        super().__init__(parent)
        self._req = req or {}
        self._done = False
        mdb = QMimeDatabase()
        self._filters = []
        for f in self._req.get("filters", []) or []:
            try:
                name, pats = f
            except (TypeError, ValueError):
                continue
            globs = []
            try:
                for kind, pat in pats:
                    if int(kind) == 1:
                        globs += mdb.mimeTypeForName(str(pat)).globPatterns() or []
                    else:
                        globs.append(str(pat))
            except (TypeError, ValueError):
                continue
            self._filters.append({"name": str(name), "globs": globs})
        cur = self._req.get("currentFilter")
        self._filter = 0
        if cur:
            for i, f in enumerate(self._filters):
                if isinstance(cur, (list, tuple)) and cur and f["name"] == cur[0]:
                    self._filter = i
        self._s = QSettings("Pusula", "pusula")

    active = Property(bool, lambda s: bool(s._req), constant=True)
    mode = Property(str, lambda s: s._req.get("mode", ""), constant=True)
    title = Property(str, lambda s: s._req.get("title", ""), constant=True)
    acceptLabel = Property(str, lambda s: (s._req.get("acceptLabel") or "").replace("_", ""), constant=True)
    multiple = Property(bool, lambda s: bool(s._req.get("multiple")), constant=True)
    directory = Property(bool, lambda s: bool(s._req.get("directory")), constant=True)
    currentName = Property(str, lambda s: _safe_name(s._req.get("currentName") or os.path.basename(s._req.get("currentFile") or "")),
                           constant=True)
    files = Property("QVariantList", lambda s: list(dict.fromkeys(n for n in map(_safe_name, s._req.get("files") or []) if n)),
                     constant=True)
    filters = Property("QVariantList", lambda s: s._filters, constant=True)

    def _get_filter(self):
        return self._filter

    def _set_filter(self, i):
        if i != self._filter:
            self._filter = i
            self.changed.emit()

    filterIndex = Property(int, _get_filter, _set_filter, notify=changed)
    globs = Property("QVariantList", lambda s: s._filters[s._filter]["globs"] if s._filters else [], notify=changed)

    def start_folder(self):
        for cand in (self._req.get("currentFolder"), os.path.dirname(self._req.get("currentFile") or ""),
                     self._s.value("pickerLastDir", "")):
            # uygulamanın önerdiği klasör gizli bir ayar klasörüyse oradan başlanmaz (~/.config/autostart'ta
            # "Kaydet"e basmak tek tuşla kalıcı kod çalıştırma olurdu)
            if cand and os.path.isdir(cand) and not is_sensitive(cand):
                return cand
        dl = os.path.join(HOME, "İndirilenler")
        return dl if self.mode == "save" and os.path.isdir(dl) else HOME

    @Slot("QVariantList")
    def accept(self, paths):
        if self._done or not paths:
            return
        paths = [str(p) for p in paths]
        risk = _risk(self.mode, paths, self._req.get("app", ""))
        if risk:
            self._risky = paths
            self.riskConfirm.emit(paths, *risk)
            return
        self._finish(paths)

    @Slot("QVariantList")
    def acceptRisky(self, paths):
        """Kullanıcı tehlike uyarısını görüp onayladı; yalnızca uyarıda gösterilen yollar kabul edilir."""
        if [str(p) for p in paths] == getattr(self, "_risky", None):
            self._finish(self._risky)

    def _finish(self, paths):
        if self._done:
            return
        self._done = True
        self._s.setValue("pickerLastDir", paths[0] if os.path.isdir(paths[0]) and self.mode != "save" else os.path.dirname(paths[0]))
        self._s.sync()
        out = {"uris": [QUrl.fromLocalFile(p).toString() for p in paths],
               "filter": self._filter if self._filters else None}
        sys.stdout.write("PUSULA_PICK " + json.dumps(out) + "\n")
        sys.stdout.flush()
        QCoreApplication.quit()

    @Slot()
    def cancel(self):
        if not self._done:
            self._done = True
            QCoreApplication.quit()
