"""Klasör bir git deposundaysa dal adı ve doğrudan alt öğelerin durumu."""
import os
import re
import shutil
import subprocess

HAS_GIT = shutil.which("git") is not None
# İndirilmiş ya da arşivden çıkmış bir depo .git/config ve .git/hooks ile komut çalıştırabilir
# (fsmonitor, kancalar, süzgeçler). Arbor git'i bunları devre dışı bırakarak ve dizini kilitlemeden çağırır.
SAFE = ["--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
        "-c", "core.untrackedCache=false", "-c", "protocol.allow=never"]
ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", GIT_PAGER="cat",
           GIT_ASKPASS="/bin/false", SSH_ASKPASS="/bin/false")
ENV.pop("GIT_DIR", None)
ENV.pop("GIT_WORK_TREE", None)
# git status bunlardan birini görürse içerik karşılaştırırken dış program çalıştırabilir
# (kabuk istemleri git status/diff/log çalıştırır; aşağıdakiler o komutlarla dış program çalıştırabilir)
RISKY_KEY = re.compile(r"^(filter\.[^=]*\.(clean|smudge|process)|diff\.[^=]*\.(textconv|command)|diff\.external|"
                       r"core\.(fsmonitor|hookspath|sshcommand|pager|editor|askpass|gitproxy|alternaterefscommand)|"
                       r"pager\.[^=]*|gpg\.(program|[^=.]*\.program)|sequence\.editor|"
                       r"(diff|merge)tool\.[^=]*\.(cmd|path)|merge\.[^=]*\.driver|"
                       r"remote\.[^=]*\.(uploadpack|receivepack|proxy)|submodule\.[^=]*\.update(?==!)|"
                       r"sendemail\.[^=]*|credential\.[^=]*|uploadpack\.[^=]*|receive\.[^=]*)=", re.I)

# git-lfs'in kendi yazdığı standart süzgeç ayarları güvenlidir
LFS_OK = re.compile(r"^filter\.lfs\.(clean=git-lfs clean -- %f|smudge=git-lfs smudge -- %f|process=git-lfs filter-process)$")


def _git(*args, timeout=2, text=True):
    return subprocess.run(["git", *SAFE, *args], capture_output=True, text=text, timeout=timeout,
                          stdin=subprocess.DEVNULL, env=ENV)


def _risky(root):
    """Deponun kendi ayarlarında (include'larla birlikte) komut çalıştırabilecek bir anahtar var mı?"""
    try:
        r = _git("-C", root, "config", "--includes", "--show-scope", "--list")
    except (OSError, subprocess.TimeoutExpired):
        return True
    for ln in r.stdout.splitlines():
        scope, _, kv = ln.partition("\t")
        # sistem ve kullanıcı ayarları sizin; depo (local/worktree) ayarları depoyla birlikte gelir
        if scope in ("local", "worktree") and RISKY_KEY.match(kv) and not LFS_OK.match(kv):
            return True
    return False


RANK = {"ignored": 1, "new": 2, "staged": 3, "modified": 4, "conflict": 5}


def _code(xy):
    if xy == "!!":
        return "ignored"
    if xy == "??":
        return "new"
    if "U" in xy or xy in ("AA", "DD"):
        return "conflict"
    if xy[1] == " ":
        return "staged"
    return "modified"


def git_info(path):
    """{"branch": str, "status": {ad: durum}} ya da depo değilse None."""
    if not HAS_GIT or "/.git/" in path + "/":
        return None
    try:
        r = _git("-C", path, "rev-parse", "--show-toplevel", "--abbrev-ref", "HEAD")
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        lines = r.stdout.split("\n")
        # yeni depo: henüz commit yok, HEAD çözülemez ama kök bulunur
        if not lines or not lines[0] or not os.path.isdir(lines[0]):
            return None
        root = lines[0]
        try:
            branch = _git("-C", path, "symbolic-ref", "--short", "HEAD").stdout.strip() or "?"
        except (OSError, subprocess.TimeoutExpired):
            branch = "?"
    else:
        root, branch = (r.stdout.split("\n") + ["", ""])[:2]
    if branch == "HEAD":
        try:
            branch = _git("-C", path, "rev-parse", "--short", "HEAD").stdout.strip() or "HEAD"
        except (OSError, subprocess.TimeoutExpired):
            pass
    status = {}
    if _risky(root):
        # dal adı gösterilir ama rozetler için git status çalıştırılmaz
        return {"branch": branch, "status": {}, "unsafe": True}
    try:
        s = _git("-C", root, "status", "--porcelain=v1", "-z", "--ignored=matching", "-unormal", timeout=4, text=False)
        raw = s.stdout.decode("utf-8", errors="surrogateescape")
    except (OSError, subprocess.TimeoutExpired):
        raw = ""
    prefix = os.path.relpath(os.path.realpath(path), os.path.realpath(root))
    prefix = "" if prefix == "." else prefix + "/"
    parts = raw.split("\0")
    i = 0
    while i < len(parts):
        ent = parts[i]
        i += 1
        if len(ent) < 4:
            continue
        xy, p = ent[:2], ent[3:]
        if xy[0] in "RC":
            i += 1  # yeniden adlandırmada eski yol ayrı bir alan olarak gelir
        if prefix and not p.startswith(prefix):
            continue
        rest = p[len(prefix):]
        child = rest.split("/")[0]
        if not child:
            continue
        code = _code(xy)
        if code == "ignored" and rest.rstrip("/") != child:
            continue
        if RANK[code] > RANK.get(status.get(child), 0):
            status[child] = code
    return {"branch": branch, "status": status}


def unsafe_repo(path):
    """Klasör, ayarları komut çalıştırabilen bir git deposunun (çıplak depo da olabilir) içinde mi? Böyle bir
    klasörde açılan terminalin istemi (fish, bash __git_ps1...) git'i çağırdığında saldırganın komutu çalışır."""
    if not HAS_GIT:
        return False
    try:
        r = _git("-C", path, "rev-parse", "--git-dir")
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and _risky(path)
