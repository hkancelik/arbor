"""Komut paneli: bulunulan klasörde kabuk komutu çalıştırır, çıktıyı akıtır. Tam terminal değildir
(vim, htop gibi etkileşimli tam ekran programlar için Konsole açılır)."""
import json
import os
import re
import shutil

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QSettings, QTimer, Property, Signal, Slot

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\r(?!\n)")
FULLSCREEN = {"vim", "vi", "nvim", "nano", "htop", "top", "btop", "less", "more", "man", "ssh", "tmux",
              "screen", "mc", "ranger", "yazi", "emacs", "python", "python3", "ipython", "node", "fish", "zsh", "bash"}
# depo ayarlarındaki fsmonitor, süzgeç, pager gibi anahtarlarla dış program çalıştırabilen araçlar
GITISH = {"git", "tig", "lazygit", "gitui", "gh", "pre-commit"}


class Shell(QObject):
    output = Signal(str)
    busyChanged = Signal()
    cdRequested = Signal(str)
    cleared = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._p = None
        self._s = QSettings("Pusula", "pusula")
        try:
            self._history = json.loads(self._s.value("shellHistory", "[]"))
        except (TypeError, ValueError):
            self._history = []

    busy = Property(bool, lambda s: s._p is not None, notify=busyChanged)
    history = Property("QVariantList", lambda s: list(s._history), notify=busyChanged)

    def _remember(self, cmd):
        if self._history and self._history[-1] == cmd:
            return
        self._history.append(cmd)
        del self._history[:-300]
        self._s.setValue("shellHistory", json.dumps(self._history, ensure_ascii=False))

    @Slot(str, str)
    def run(self, cmd, cwd):
        cmd = cmd.strip()
        if not cmd:
            return
        if self._p is not None:
            # çalışan programa girdi olarak gönder (ör. "e/h" soruları)
            self._p.write((cmd + "\n").encode())
            self.output.emit(cmd + "\n")
            return
        self._remember(cmd)
        home = os.path.expanduser("~")
        short = "~" + cwd[len(home):] if cwd.startswith(home) else cwd
        self.output.emit(f"\n{short} ❯ {cmd}\n")
        first = cmd.split()[0]
        if first == "cd":
            target = cmd[2:].strip() or "~"
            target = os.path.expanduser(target.strip("\"'"))
            path = os.path.normpath(os.path.join(cwd, target))
            if os.path.isdir(path):
                self.cdRequested.emit(path)
            else:
                self.output.emit(f"cd: böyle bir klasör yok: {target}\n")
            return
        if first in ("clear", "cls"):
            self.cleared.emit()
            return
        repls = {"python", "python3", "ipython", "node", "bash", "zsh", "fish"}
        to_konsole = (first in FULLSCREEN and first not in repls) or (first in repls and len(cmd.split()) == 1)
        if first in GITISH or to_konsole:
            from .gitinfo import unsafe_repo
            if unsafe_repo(cwd):
                self.output.emit("Bu klasördeki git deposunun ayarları komut çalıştırabiliyor (core.fsmonitor, süzgeç, "
                                 "pager...). İndirilmiş bir depoda git ya da etkileşimli kabuk saldırganın kodunu "
                                 "çalıştırır; komut çalıştırılmadı. Depoya güveniyorsanız “Terminalde aç”ı kullanın.\n")
                return
        if to_konsole:
            self.output.emit(f"“{first}” tam ekran/etkileşimli bir program; Konsole'da açılıyor.\n")
            term = shutil.which("konsole")
            if term:
                QProcess.startDetached(term, ["--workdir", cwd, "-e", "bash", "-c", cmd + "; exec bash"], cwd)
            return
        p = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("TERM", "dumb")
        env.insert("NO_COLOR", "1")
        env.insert("GIT_PAGER", "cat")
        env.insert("PAGER", "cat")
        p.setProcessEnvironment(env)
        p.setWorkingDirectory(cwd)
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.readyReadStandardOutput.connect(lambda: self._read(p))
        p.finished.connect(lambda code, _st: self._done(p, code))
        p.errorOccurred.connect(lambda _e: self._done(p, -1) if p.state() == QProcess.NotRunning else None)
        self._p = p
        self.busyChanged.emit()
        sh = os.environ.get("SHELL") or "/bin/bash"
        p.start(sh if os.path.basename(sh) in ("bash", "zsh", "fish") else "/bin/bash", ["-c", cmd])

    def _read(self, p):
        data = bytes(p.readAllStandardOutput()).decode("utf-8", errors="replace")
        if data:
            self.output.emit(ANSI.sub("", data))

    def _done(self, p, code):
        if self._p is not p:
            return
        self._read(p)
        if code not in (0,):
            self.output.emit(f"[çıkış kodu {code}]\n")
        self._p = None
        p.deleteLater()
        self.busyChanged.emit()

    @Slot()
    def interrupt(self):
        p = self._p
        if p is None:
            return
        p.terminate()
        QTimer.singleShot(1200, lambda: p.kill() if self._p is p else None)
        self.output.emit("^C\n")
