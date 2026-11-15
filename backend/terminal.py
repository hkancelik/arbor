"""Gömülü gerçek terminal: bir sözde terminalde (pty) kullanıcının kabuğunu çalıştırır, çıktıyı vt.Screen ile
çözer ve QML'de çizer. Klasör görünümüyle iki yönlü eşlenir: görünüm değişince kabuğa `cd` yazılır, kabukta
`cd` yapılınca görünüm değişir (kabuğun /proc/<pid>/cwd'sine bakılarak, kabuktan bağımsız)."""
import codecs
import fcntl
import os
import pty
import shlex
import signal
import struct
import subprocess
import termios
import time

from PySide6.QtCore import QRectF, QSocketNotifier, QTimer, Qt, Property, Signal, Slot, QPointF
from PySide6.QtGui import QClipboard, QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPen
from PySide6.QtQuick import QQuickPaintedItem

from . import vt
from .i18n import tr

PALETTE = ["#1f2430", "#e5636b", "#66c27a", "#e0b24f", "#5b9df0", "#c586e0", "#4fc1c9", "#cfd3dc",
           "#5a6275", "#ff7b84", "#7ee08f", "#f2cb6b", "#7ab4ff", "#dd9cf2", "#6fdbe3", "#ffffff"]
PALETTE_LIGHT = ["#1f2430", "#c2383e", "#2f855a", "#9a6a10", "#2b62c4", "#8e44ad", "#1b8a94", "#59627a",
                 "#6d7487", "#d9444b", "#38996a", "#b7791f", "#3b78e0", "#a15cc4", "#2aa3ae", "#171b26"]
PAD = 8
OUT_LIMIT = 8 << 20      # kabuğa yazılmayı bekleyen veri en çok bu kadar birikir

FKEYS = {Qt.Key_F1: "OP", Qt.Key_F2: "OQ", Qt.Key_F3: "OR", Qt.Key_F4: "OS", Qt.Key_F5: "[15~", Qt.Key_F6: "[17~",
         Qt.Key_F7: "[18~", Qt.Key_F8: "[19~", Qt.Key_F9: "[20~", Qt.Key_F10: "[21~", Qt.Key_F11: "[23~",
         Qt.Key_F12: "[24~"}
TILDE = {Qt.Key_Insert: "2", Qt.Key_Delete: "3", Qt.Key_PageUp: "5", Qt.Key_PageDown: "6"}
ARROWS = {Qt.Key_Up: "A", Qt.Key_Down: "B", Qt.Key_Right: "C", Qt.Key_Left: "D", Qt.Key_Home: "H", Qt.Key_End: "F"}


def _same(a, b):
    try:
        return os.path.realpath(a) == os.path.realpath(b)
    except OSError:
        return a == b


def key_bytes(key, text, mods, app_cursor=False):
    """Qt tuşunu terminalin beklediği bayt dizisine çevirir; karşılığı yoksa None."""
    ctrl, alt, shift = (bool(mods & Qt.ControlModifier), bool(mods & Qt.AltModifier), bool(mods & Qt.ShiftModifier))
    mod = 1 + (1 if shift else 0) + (2 if alt else 0) + (4 if ctrl else 0)
    if key in ARROWS:
        c = ARROWS[key]
        if mod > 1:
            return f"\x1b[1;{mod}{c}".encode()
        return (f"\x1bO{c}" if app_cursor else f"\x1b[{c}").encode()
    if key in TILDE:
        return (f"\x1b[{TILDE[key]};{mod}~" if mod > 1 else f"\x1b[{TILDE[key]}~").encode()
    if key in FKEYS:
        s = FKEYS[key]
        if mod > 1:
            s = f"[1;{mod}{s[1:]}" if s[0] == "O" else s[:-1] + f";{mod}~"
        return ("\x1b" + s).encode()
    if key == Qt.Key_Backtab:
        return b"\x1b[Z"
    if key in (Qt.Key_Return, Qt.Key_Enter):
        return (b"\x1b" if alt else b"") + b"\r"
    if key == Qt.Key_Backspace:
        return (b"\x1b" if alt else b"") + (b"\x08" if ctrl else b"\x7f")
    if key == Qt.Key_Tab:
        return b"\t"
    if key == Qt.Key_Escape:
        return b"\x1b"
    if ctrl and Qt.Key_A <= key <= Qt.Key_Z:
        return (b"\x1b" if alt else b"") + bytes([key - Qt.Key_A + 1])
    if ctrl and key == Qt.Key_Space:
        return b"\x00"
    if ctrl and key == Qt.Key_BracketLeft:
        return b"\x1b"
    if ctrl and key == Qt.Key_Backslash:
        return b"\x1c"
    if ctrl and key == Qt.Key_BracketRight:
        return b"\x1d"
    if text and text >= " " and text != "\x7f":
        return (b"\x1b" if alt else b"") + text.encode()
    return None


class Terminal(QQuickPaintedItem):
    cwdChanged = Signal(str)          # kabuğun çalışma klasörü değişti (kullanıcı `cd` yaptı)
    runningChanged = Signal()
    titleChanged = Signal()
    notice = Signal(str)
    appearanceChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptedMouseButtons(Qt.LeftButton | Qt.MiddleButton)
        self.setAcceptHoverEvents(False)
        self.setFlag(QQuickPaintedItem.ItemHasContents, True)
        self.setFlag(QQuickPaintedItem.ItemAcceptsInputMethod, True)
        self.setActiveFocusOnTab(True)
        self.setRenderTarget(QQuickPaintedItem.FramebufferObject)
        self._bg, self._fg = QColor("#0E1117"), QColor("#EDEFF5")
        self._accent, self._dark = QColor("#4a90e2"), True
        self._font_px = 13
        self._make_font()
        self.screen = vt.Screen(80, 24, reply=self._send)
        self._dec = codecs.getincrementaldecoder("utf-8")("replace")
        self._proc = None
        self._fd = -1
        self._notifier = None
        self._wnotifier = None        # pty yazılabilir olunca kuyruğun kalanını gönderir
        self._out = bytearray()       # kabuğa henüz yazılamamış veri
        self._cwd = ""
        self._pending = None          # (yol, bitiş zamanı): Arbor'un gönderdiği ama kabuğun henüz uygulamadığı cd
        self._off = 0                 # geri kaydırma: kaç satır yukarıda
        self._sel = None              # ((satır_no, sütun), (satır_no, sütun)) mutlak satır numaralarıyla
        self._dragging = False
        self._anchor = (0, 0)
        self._active = False
        self._poll = QTimer(self)
        self._poll.setInterval(250)
        self._poll.timeout.connect(self._check_cwd)
        self.widthChanged.connect(self._fit)
        self.heightChanged.connect(self._fit)
        self.activeFocusChanged.connect(lambda _f: self.update())

    # ---------- özellikler ----------
    running = Property(bool, lambda s: s._proc is not None, notify=runningChanged)
    title = Property(str, lambda s: s.screen.title, notify=titleChanged)

    def _get_active(self):
        return self._active

    def _set_active(self, v):
        if v == self._active:
            return
        self._active = v
        if v:
            self._poll.start()
        else:
            self._poll.stop()

    active = Property(bool, _get_active, _set_active)

    def _set_dark(self, v):
        self._dark = bool(v)
        self.update()

    dark = Property(bool, lambda s: s._dark, _set_dark, notify=appearanceChanged)

    def _set_bg(self, c):
        self._bg = QColor(c)
        self.update()

    def _set_fg(self, c):
        self._fg = QColor(c)
        self.update()

    def _set_accent(self, c):
        self._accent = QColor(c)
        self.update()

    background = Property(QColor, lambda s: s._bg, _set_bg, notify=appearanceChanged)
    foreground = Property(QColor, lambda s: s._fg, _set_fg, notify=appearanceChanged)
    accent = Property(QColor, lambda s: s._accent, _set_accent, notify=appearanceChanged)

    def _make_font(self):
        f = QFont("monospace")
        f.setStyleHint(QFont.Monospace)
        f.setFixedPitch(True)
        f.setKerning(False)
        f.setPixelSize(self._font_px)
        self._font = f
        fm = QFontMetricsF(f)
        self._cw = max(1.0, fm.horizontalAdvance("M"))
        self._ch = max(1.0, float(fm.height()))
        self._asc = fm.ascent()

    @Slot(int)
    def setFontSize(self, px):
        self._font_px = max(8, min(32, px))
        self._make_font()
        self._fit()

    @Slot(int)
    def zoom(self, d):
        self.setFontSize(self._font_px + d)

    # ---------- süreç ----------
    @Slot(str)
    def start(self, cwd):
        if self._proc is not None:
            return
        from .gitinfo import unsafe_repo
        if not os.path.isdir(cwd) or unsafe_repo(cwd):
            if os.path.isdir(cwd):
                self.notice.emit(tr("Bu klasör, komut çalıştırabilen ayarlara sahip bir git deposu; terminal ev klasöründe açıldı. Depoya güveniyorsanız “cd” ile kendiniz girin."))
            cwd = os.path.expanduser("~")
        env = dict(os.environ, TERM="xterm-256color", COLORTERM="truecolor", TERM_PROGRAM="arbor")
        for k in ("TERMCAP", "COLUMNS", "LINES", "QT_QPA_PLATFORM"):
            env.pop(k, None)
        sh = env.get("SHELL") or "/bin/bash"
        master, slave = pty.openpty()
        try:
            self._set_winsize(slave)
            self._proc = subprocess.Popen(
                [sh, "-i"], stdin=slave, stdout=slave, stderr=slave, cwd=cwd, env=env, close_fds=True,
                start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        except OSError as e:
            os.close(master)
            os.close(slave)
            self.notice.emit(tr("Kabuk başlatılamadı: %1", e))
            return
        os.close(slave)
        self._fd = master
        os.set_blocking(master, False)
        self._notifier = QSocketNotifier(master, QSocketNotifier.Read, self)
        self._notifier.activated.connect(self._readable)
        self._cwd = cwd
        self._pending = None
        self._dec.reset()
        self.runningChanged.emit()

    def _set_winsize(self, fd):
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", self.screen.rows, self.screen.cols, 0, 0))

    def _fit(self):
        cols = max(2, int((self.width() - 2 * PAD) / self._cw))
        rows = max(1, int((self.height() - PAD) / self._ch))
        if (cols, rows) == (self.screen.cols, self.screen.rows):
            return
        self.screen.resize(cols, rows)
        self._off = min(self._off, len(self.screen.history))
        if self._fd >= 0:
            try:
                self._set_winsize(self._fd)
            except OSError:
                pass
        self.update()

    def _readable(self):
        try:
            data = os.read(self._fd, 65536)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            self._ended()
            return
        before = self.screen.pushed
        title = self.screen.title
        self.screen.feed(self._dec.decode(data))
        if self._off:                                   # okurken çıktı gelirse görünüm yerinde kalsın
            self._off = min(self._off + (self.screen.pushed - before), len(self.screen.history))
        if self.screen.title != title:
            self.titleChanged.emit()
        self.update()

    def _ended(self):
        if self._notifier:
            self._notifier.setEnabled(False)
            self._notifier.deleteLater()
            self._notifier = None
        self._drop_out()
        try:
            os.close(self._fd)
        except OSError:
            pass
        self._fd = -1
        if self._proc is not None:
            try:
                self._proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        self._proc = None
        self.screen.feed("\r\n\x1b[2m[" + tr("Kabuk kapandı — yeniden başlatmak için Enter'a basın") + "]\x1b[0m\r\n")
        self.runningChanged.emit()
        self.update()

    @Slot()
    def shutdown(self):
        if self._proc is not None:
            try:
                os.killpg(self._proc.pid, signal.SIGHUP)
                self._proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                os.killpg(self._proc.pid, signal.SIGKILL)
                self._proc.wait()
            except OSError:
                pass
        if self._notifier:
            self._notifier.setEnabled(False)
        self._drop_out()
        if self._fd >= 0:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = -1
        self._proc = None

    def _send(self, data):
        """Kabuğa yazar. pty bloklamaz ve arabelleği birkaç KB'tır: sığmayan kısım kuyrukta bekler ve pty
        yazılabilir oldukça gönderilir (büyük bir yapıştırma sessizce kesilmesin)."""
        if self._fd < 0 or not data:
            return
        if len(self._out) + len(data) > OUT_LIMIT:
            self.notice.emit(tr("Terminale gönderilen metin çok büyük, gönderilmedi"))
            return
        self._out += data
        self._flush()

    def _flush(self, *_):
        while self._out and self._fd >= 0:
            try:
                n = os.write(self._fd, self._out[:65536])
            except BlockingIOError:
                break
            except OSError:
                self._out.clear()
                break
            if n <= 0:
                break
            del self._out[:n]
        if self._wnotifier is None and self._out and self._fd >= 0:
            self._wnotifier = QSocketNotifier(self._fd, QSocketNotifier.Write, self)
            self._wnotifier.activated.connect(self._flush)
        if self._wnotifier is not None:
            self._wnotifier.setEnabled(bool(self._out) and self._fd >= 0)

    def _drop_out(self):
        """pty kapanmadan önce: bekleyen yazma ve yazma bildirimi bırakılır."""
        self._out.clear()
        if self._wnotifier is not None:
            self._wnotifier.setEnabled(False)
            self._wnotifier.deleteLater()
            self._wnotifier = None

    @Slot(str)
    def sendText(self, text):
        self._send(text.encode())

    # ---------- klasör eşleme ----------
    def _idle(self):
        """Kabuk komut beklerken (ön planda başka program yokken) true."""
        if self._proc is None or self.screen.alt:
            return False
        try:
            return os.tcgetpgrp(self._fd) == self._proc.pid
        except OSError:
            return False

    def _check_cwd(self):
        if self._proc is None:
            return
        try:
            cwd = os.readlink(f"/proc/{self._proc.pid}/cwd")
        except OSError:
            return
        if self._pending:
            path, until = self._pending
            if _same(cwd, path):
                self._pending = None
            elif time.monotonic() < until:
                return
            else:                                       # cd başarısız oldu: görünümü geri çekme
                self._pending = None
                self._cwd = cwd
                return
        if cwd != self._cwd:
            self._cwd = cwd
            self.cwdChanged.emit(cwd)

    @Slot(str)
    def syncTo(self, path):
        """Klasör görünümü `path`e geçti: kabuk komut beklerken oraya götür."""
        if self._proc is None or not path:
            return
        if _same(path, self._pending[0] if self._pending else self._cwd):
            return
        if not self._idle():
            return
        from .gitinfo import unsafe_repo
        if unsafe_repo(path):
            self.notice.emit(tr("Bu klasör, komut çalıştırabilen ayarlara sahip bir git deposu; terminal içine girmedi. Depoya güveniyorsanız terminalde “cd” ile kendiniz girin."))
            return
        self._pending = (path, time.monotonic() + 1.5)
        self._send(b"\x15 cd -- " + shlex.quote(path).encode() + b"\r")   # Ctrl+U satırı temizler

    # ---------- çizim ----------
    def _color(self, c, default):
        if c == vt.DEFAULT:
            return default
        if c & vt.TRUE:
            return QColor((c >> 16) & 255, (c >> 8) & 255, c & 255)
        if c < 16:
            return QColor((PALETTE if self._dark else PALETTE_LIGHT)[c])
        if c < 232:
            c -= 16
            lv = (0, 95, 135, 175, 215, 255)
            return QColor(lv[c // 36], lv[(c // 6) % 6], lv[c % 6])
        g = 8 + (c - 232) * 10
        return QColor(g, g, g)

    def paint(self, p):
        s = self.screen
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.fillRect(QRectF(0, 0, self.width(), self.height()), self._bg)
        p.setFont(self._font)
        cw, chh = self._cw, self._ch
        h = len(s.history)
        first = h - self._off                      # ekranın ilk satırının birleşik listedeki sırası
        base = s.pushed - h                        # birleşik listedeki 0. satırın mutlak numarası
        sel = self._norm_sel()
        bold_font = QFont(self._font)
        bold_font.setBold(True)
        for r in range(s.rows):
            idx = first + r
            if idx < 0 or idx >= h + s.rows:
                continue
            row = s.line(idx)
            y = r * chh
            ax = PAD
            sel_cols = None
            if sel:
                a, b = sel
                ab = base + idx
                if a[0] <= ab <= b[0]:
                    sel_cols = (a[1] if ab == a[0] else 0, b[1] if ab == b[0] else s.cols - 1)
            cursor_here = (self._off == 0 and s.cursor_visible and idx == h + s.y)
            for c in range(min(len(row), s.cols)):
                ch, fg, bg, at = row[c]
                if ch == "" and c > 0:
                    continue
                w = 2 if c + 1 < len(row) and row[c + 1][0] == "" else 1
                f = self._color(fg, self._fg)
                b = self._color(bg, None) if bg != vt.DEFAULT else None
                if at & vt.REVERSE:
                    f, b = (b or self._bg), f
                if (at & vt.BOLD) and 0 <= fg < 8:
                    f = self._color(fg + 8, self._fg)
                x = ax + c * cw
                if b is not None:
                    p.fillRect(QRectF(x, y, cw * w + 0.5, chh), b)
                if sel_cols and sel_cols[0] <= c <= sel_cols[1]:
                    sc = QColor(self._accent)
                    sc.setAlpha(110)
                    p.fillRect(QRectF(x, y, cw * w + 0.5, chh), sc)
                if cursor_here and c == s.x:
                    if self.hasActiveFocus():
                        p.fillRect(QRectF(x, y, cw * w, chh), self._accent)
                        f = self._bg
                    else:
                        p.setPen(QPen(self._accent, 1))
                        p.setBrush(Qt.NoBrush)
                        p.drawRect(QRectF(x + 0.5, y + 0.5, cw * w - 1, chh - 1))
                if ch != " " and not (at & vt.HIDDEN):
                    if at & vt.DIM:
                        f = QColor(f)
                        f.setAlphaF(0.6)
                    p.setPen(f)
                    if at & vt.BOLD or at & vt.ITALIC:
                        ft = QFont(bold_font if at & vt.BOLD else self._font)
                        ft.setItalic(bool(at & vt.ITALIC))
                        p.setFont(ft)
                    p.drawText(QPointF(x, y + self._asc), ch)
                    if at & vt.BOLD or at & vt.ITALIC:
                        p.setFont(self._font)
                if at & (vt.UNDERLINE | vt.STRIKE):
                    p.setPen(QPen(f, 1))
                    if at & vt.UNDERLINE:
                        p.drawLine(QPointF(x, y + chh - 2), QPointF(x + cw * w, y + chh - 2))
                    if at & vt.STRIKE:
                        p.drawLine(QPointF(x, y + chh / 2), QPointF(x + cw * w, y + chh / 2))
        if self._off:
            p.setPen(self._accent)
            p.drawText(QPointF(self.width() - 90, self._asc), tr("↑ %1 satır", self._off))

    # ---------- seçim ----------
    def _cell_at(self, pos):
        s = self.screen
        c = max(0, min(s.cols - 1, int((pos.x() - PAD) / self._cw)))
        r = max(0, min(s.rows - 1, int(pos.y() / self._ch)))
        idx = len(s.history) - self._off + r
        return (s.pushed - len(s.history) + idx, c)

    def _norm_sel(self):
        if not self._sel:
            return None
        a, b = self._sel
        return (a, b) if a <= b else (b, a)

    def selectedText(self):
        sel = self._norm_sel()
        if not sel or sel[0] == sel[1]:
            return ""
        s = self.screen
        base = s.pushed - len(s.history)
        (r0, c0), (r1, c1) = sel
        out = []
        for ab in range(r0, r1 + 1):
            i = ab - base
            if i < 0 or i >= len(s.history) + s.rows:
                continue
            out.append(s.text_of(s.line(i), c0 if ab == r0 else 0, (c1 + 1) if ab == r1 else None))
        return "\n".join(out)

    def mousePressEvent(self, e):
        self.forceActiveFocus()
        if e.button() == Qt.MiddleButton:
            self._paste(QClipboard.Selection)
            return
        if self._mouse_report(e, 0, True):
            return
        self._sel = None
        self._anchor = self._cell_at(e.position())
        self._dragging = True
        self.update()

    def mouseMoveEvent(self, e):
        if self._dragging:
            self._sel = (self._anchor, self._cell_at(e.position()))
            self.update()
        else:
            self._mouse_report(e, 32, True)

    def mouseReleaseEvent(self, e):
        if self._dragging:
            self._dragging = False
            t = self.selectedText()
            if t:
                QGuiApplication.clipboard().setText(t, QClipboard.Selection)
            else:
                self._sel = None
            self.update()
        else:
            self._mouse_report(e, 0, False)

    def mouseDoubleClickEvent(self, e):
        s = self.screen
        ab, c = self._cell_at(e.position())
        i = ab - (s.pushed - len(s.history))
        if i < 0 or i >= len(s.history) + s.rows:
            return
        row = s.line(i)
        ok = lambda k: row[k][0] not in ("", " ") and not row[k][0].isspace()
        if not ok(c):
            return
        a = b = c
        while a > 0 and ok(a - 1):
            a -= 1
        while b < s.cols - 1 and ok(b + 1):
            b += 1
        self._sel = ((ab, a), (ab, b))
        QGuiApplication.clipboard().setText(self.selectedText(), QClipboard.Selection)
        self.update()

    def _mouse_report(self, e, motion, press):
        s = self.screen
        if not s.mouse or not s.mouse_sgr or bool(e.modifiers() & Qt.ShiftModifier):
            return False
        if motion and s.mouse < 1002:
            return False
        btn = {Qt.LeftButton: 0, Qt.MiddleButton: 1, Qt.RightButton: 2}.get(e.button(), 0) | motion
        col = max(1, min(s.cols, int((e.position().x() - PAD) / self._cw) + 1))
        row = max(1, min(s.rows, int(e.position().y() / self._ch) + 1))
        self._send(f"\x1b[<{btn};{col};{row}{'M' if press else 'm'}".encode())
        return True

    def wheelEvent(self, e):
        steps = e.angleDelta().y() / 120
        if steps == 0:
            return
        s = self.screen
        if s.alt or s.mouse:
            if s.mouse and s.mouse_sgr:
                col = max(1, min(s.cols, int((e.position().x() - PAD) / self._cw) + 1))
                row = max(1, min(s.rows, int(e.position().y() / self._ch) + 1))
                self._send(f"\x1b[<{64 if steps > 0 else 65};{col};{row}M".encode() * max(1, int(abs(steps)) * 3))
            else:
                k = b"\x1bOA" if steps > 0 else b"\x1bOB"
                self._send(k * max(1, int(abs(steps)) * 3))
            return
        self._off = max(0, min(len(s.history), self._off + int(round(steps * 3))))
        self.update()

    # ---------- klavye ----------
    def _paste(self, mode=QClipboard.Clipboard):
        t = QGuiApplication.clipboard().text(mode)
        if not t:
            return
        t = t.replace("\r\n", "\n").replace("\n", "\r")
        if self.screen.bracketed:
            t = "\x1b[200~" + t.replace("\x1b", "") + "\x1b[201~"
        self._send(t.encode())

    def keyPressEvent(self, e):
        key, mods = e.key(), e.modifiers()
        if self._proc is None and self._fd < 0:
            if key in (Qt.Key_Return, Qt.Key_Enter):
                self.start(self._cwd if os.path.isdir(self._cwd) else os.path.expanduser("~"))
                e.accept()
            return
        ctrl_shift = bool(mods & Qt.ControlModifier) and bool(mods & Qt.ShiftModifier)
        if ctrl_shift and key == Qt.Key_C:
            t = self.selectedText()
            if t:
                QGuiApplication.clipboard().setText(t)
            e.accept()
            return
        if (ctrl_shift and key == Qt.Key_V) or (bool(mods & Qt.ShiftModifier) and key == Qt.Key_Insert):
            self._paste()
            e.accept()
            return
        if bool(mods & Qt.ControlModifier) and key in (Qt.Key_Plus, Qt.Key_Equal):
            self.zoom(1)
            e.accept()
            return
        if bool(mods & Qt.ControlModifier) and key == Qt.Key_Minus:
            self.zoom(-1)
            e.accept()
            return
        if bool(mods & Qt.ControlModifier) and key == Qt.Key_0:
            self.setFontSize(13)
            e.accept()
            return
        if bool(mods & Qt.ShiftModifier) and key in (Qt.Key_PageUp, Qt.Key_PageDown) and not self.screen.alt:
            d = self.screen.rows - 1
            self._off = max(0, min(len(self.screen.history), self._off + (d if key == Qt.Key_PageUp else -d)))
            self.update()
            e.accept()
            return
        data = key_bytes(key, e.text(), mods, self.screen.app_cursor)
        if data is None:
            e.ignore()
            return
        if self._off:
            self._off = 0
            self.update()
        if self._sel:
            self._sel = None
            self.update()
        self._send(data)
        e.accept()

    def inputMethodEvent(self, e):
        if e.commitString():
            self._off = 0
            self._send(e.commitString().encode())
        e.accept()

    def focusInEvent(self, e):
        if self.screen.focus_events:
            self._send(b"\x1b[I")
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        if self.screen.focus_events:
            self._send(b"\x1b[O")
        super().focusOutEvent(e)
