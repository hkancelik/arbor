"""Git rozetleri ve güvenli git çağrısı (backend/gitinfo.py) testleri.

    python3 -m unittest tests.test_gitinfo -v

Geçici klasörde gerçek bir depo kurulur; kullanıcının ve sistemin git ayarları (imzalama, kancalar…) testi
etkilemesin diye kurulum komutları boş bir küresel ayar dosyasıyla çalışır. git kurulu değilse testler atlanır.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from backend import gitinfo  # noqa: E402

_ENV = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
            GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
            GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid")
for _k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
    _ENV.pop(_k, None)


def git(cwd, *args):
    r = subprocess.run(["git", *args], cwd=cwd, env=_ENV, capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, "git %s: %s" % (" ".join(args), r.stderr)
    return r.stdout.strip()


class SafeArgsTests(unittest.TestCase):
    def test_safe_disables_everything_that_runs_commands(self):
        s = gitinfo.SAFE
        self.assertIn("--no-optional-locks", s)
        # her ayar kendi "-c"sinin hemen ardında
        pairs = {s[i + 1] for i, a in enumerate(s) if a == "-c"}
        self.assertEqual(pairs, {"core.fsmonitor=false", "core.hooksPath=/dev/null",
                                 "core.untrackedCache=false", "protocol.allow=never"})

    def test_git_call_puts_safe_args_before_subcommand(self):
        seen = {}
        real = subprocess.run

        def fake(cmd, **kw):
            seen["cmd"], seen["kw"] = cmd, kw
            return subprocess.CompletedProcess(cmd, 0, "", "")
        gitinfo.subprocess.run = fake
        try:
            gitinfo._git("-C", "/x", "status")
        finally:
            gitinfo.subprocess.run = real
        self.assertEqual(seen["cmd"], ["git", *gitinfo.SAFE, "-C", "/x", "status"])
        self.assertIs(seen["kw"]["stdin"], subprocess.DEVNULL)      # parola/istem bekleyemez
        self.assertEqual(seen["kw"]["timeout"], 2)
        self.assertIs(seen["kw"]["env"], gitinfo.ENV)

    def test_env_never_prompts_and_ignores_inherited_git_dir(self):
        e = gitinfo.ENV
        self.assertEqual(e["GIT_TERMINAL_PROMPT"], "0")
        self.assertEqual(e["GIT_OPTIONAL_LOCKS"], "0")
        self.assertEqual(e["GIT_PAGER"], "cat")
        self.assertEqual(e["GIT_ASKPASS"], "/bin/false")
        self.assertEqual(e["SSH_ASKPASS"], "/bin/false")
        self.assertNotIn("GIT_DIR", e)
        self.assertNotIn("GIT_WORK_TREE", e)


class RiskyKeyTests(unittest.TestCase):
    RISKY = [
        "core.fsmonitor=/tmp/x.sh", "core.hookspath=/tmp/kancalar", "core.sshcommand=sh -c x", "core.pager=sh -c x",
        "core.editor=vim", "core.askpass=/tmp/x", "core.gitproxy=/tmp/x", "core.alternaterefscommand=x",
        "filter.kotu.clean=sh x", "filter.kotu.smudge=sh x", "filter.kotu.process=sh x",
        "diff.resim.textconv=exiftool", "diff.x.command=sh x", "diff.external=/tmp/x",
        "pager.status=sh -c x", "pager.diff=less", "gpg.program=/tmp/x", "gpg.ssh.program=/tmp/x",
        "sequence.editor=x", "difftool.x.cmd=sh x", "mergetool.x.path=/tmp/x", "merge.x.driver=sh x",
        "remote.origin.uploadpack=sh x", "remote.origin.receivepack=sh x", "remote.origin.proxy=x",
        "submodule.alt.update=!sh x", "sendemail.smtpserver=/tmp/x", "credential.helper=!sh x",
        "uploadpack.packobjectshook=x", "receive.denycurrentbranch=x",
        # git anahtar adlarında büyük/küçük harfe bakmaz
        "CORE.FSMONITOR=/tmp/x", "Core.HooksPath=/tmp/x", "Filter.X.Clean=x",
        # LFS'e benzeyen ama başka komut çalıştıran süzgeç de riskli sayılır (LFS_OK ayrıca eler)
        "filter.lfs.clean=sh -c kötü",
    ]
    HARMLESS = [
        "core.bare=false", "core.repositoryformatversion=0", "core.filemode=true", "core.logallrefupdates=true",
        "core.autocrlf=input", "core.ignorecase=true", "user.name=Ad Soyad", "user.email=a@b.c",
        "remote.origin.url=https://example.invalid/x.git", "remote.origin.fetch=+refs/heads/*:refs/remotes/origin/*",
        "branch.main.remote=origin", "branch.main.merge=refs/heads/main", "submodule.alt.update=rebase",
        "submodule.alt.url=https://example.invalid/alt.git", "diff.renames=true", "merge.conflictstyle=diff3",
        "pull.rebase=true", "init.defaultbranch=main", "filter.x.required=true", "color.pager=false",
        "gpg.format=ssh", "commit.gpgsign=true",
        # değerinde riskli anahtar adı geçmesi anahtarı riskli yapmaz
        "user.name=core.fsmonitor=x",
    ]

    def test_risky_keys_match(self):
        for kv in self.RISKY:
            self.assertTrue(gitinfo.RISKY_KEY.match(kv), kv)

    def test_harmless_keys_do_not_match(self):
        for kv in self.HARMLESS:
            self.assertFalse(gitinfo.RISKY_KEY.match(kv), kv)

    def test_lfs_standard_filters_are_allowed_exactly(self):
        ok = ["filter.lfs.clean=git-lfs clean -- %f", "filter.lfs.smudge=git-lfs smudge -- %f",
              "filter.lfs.process=git-lfs filter-process"]
        for kv in ok:
            self.assertTrue(gitinfo.RISKY_KEY.match(kv), kv)
            self.assertTrue(gitinfo.LFS_OK.match(kv), kv)
        for kv in ("filter.lfs.clean=git-lfs clean -- %f; sh x", "filter.lfs.process=git-lfs filter-process --x",
                   "filter.lfs.smudge=sh x", "filter.lfs2.clean=git-lfs clean -- %f"):
            self.assertFalse(gitinfo.LFS_OK.match(kv), kv)


class CodeTests(unittest.TestCase):
    def test_porcelain_codes(self):
        cases = {"!!": "ignored", "??": "new", "UU": "conflict", "AA": "conflict", "DD": "conflict",
                 "AU": "conflict", "UD": "conflict", "DU": "conflict",
                 "M ": "staged", "A ": "staged", "D ": "staged", "R ": "staged",
                 " M": "modified", "MM": "modified", "AM": "modified", " D": "modified"}
        for xy, want in cases.items():
            self.assertEqual(gitinfo._code(xy), want, repr(xy))

    def test_rank_orders_worst_last(self):
        r = gitinfo.RANK
        self.assertLess(r["ignored"], r["new"])
        self.assertLess(r["new"], r["staged"])
        self.assertLess(r["staged"], r["modified"])
        self.assertLess(r["modified"], r["conflict"])


@unittest.skipUnless(gitinfo.HAS_GIT, "git kurulu değil")
class RepoBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arbor-git-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = os.path.realpath(os.path.join(self.tmp, "depo"))
        os.makedirs(self.repo)
        git(self.repo, "init", "-q", "-b", "ana")

    def write(self, rel, data="x\n"):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(data)
        return p

    def commit_all(self, msg="ilk"):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", msg)


class GitInfoTests(RepoBase):
    def test_not_a_repository(self):
        outside = os.path.join(self.tmp, "duz")
        os.makedirs(outside)
        self.assertIsNone(gitinfo.git_info(outside))

    def test_missing_folder_is_none(self):
        self.assertIsNone(gitinfo.git_info(os.path.join(self.tmp, "yok")))

    def test_inside_dot_git_is_none(self):
        self.assertIsNone(gitinfo.git_info(os.path.join(self.repo, ".git")))
        self.assertIsNone(gitinfo.git_info(os.path.join(self.repo, ".git", "refs")))

    def test_fresh_repository_without_commits(self):
        self.write("a.txt")
        info = gitinfo.git_info(self.repo)
        self.assertEqual(info["branch"], "ana")
        self.assertEqual(info["status"], {"a.txt": "new"})

    def test_clean_repository(self):
        self.write("a.txt")
        self.commit_all()
        self.assertEqual(gitinfo.git_info(self.repo), {"branch": "ana", "status": {}})

    def test_modified_new_staged(self):
        self.write("degisen.txt")
        self.write("duran.txt")
        self.commit_all()
        self.write("degisen.txt", "yeni içerik\n")
        self.write("yeni.txt")
        self.write("hazir.txt")
        git(self.repo, "add", "hazir.txt")
        info = gitinfo.git_info(self.repo)
        self.assertEqual(info["status"], {"degisen.txt": "modified", "yeni.txt": "new", "hazir.txt": "staged"})

    def test_staged_then_modified_again_is_modified(self):
        self.write("a.txt")
        self.commit_all()
        self.write("a.txt", "1\n")
        git(self.repo, "add", "a.txt")
        self.write("a.txt", "2\n")
        self.assertEqual(gitinfo.git_info(self.repo)["status"], {"a.txt": "modified"})

    def test_branch_name_follows_checkout(self):
        self.write("a.txt")
        self.commit_all()
        git(self.repo, "checkout", "-q", "-b", "özellik/yeni-dal")
        self.assertEqual(gitinfo.git_info(self.repo)["branch"], "özellik/yeni-dal")

    def test_detached_head_shows_short_hash(self):
        self.write("a.txt")
        self.commit_all()
        git(self.repo, "checkout", "-q", "--detach")
        short = git(self.repo, "rev-parse", "--short", "HEAD")
        self.assertEqual(gitinfo.git_info(self.repo)["branch"], short)

    def test_ignored_file_and_folder(self):
        self.write(".gitignore", "*.log\nderleme/\n")
        self.commit_all()
        self.write("hata.log")
        self.write("derleme/cikti.o")
        st = gitinfo.git_info(self.repo)["status"]
        self.assertEqual(st.get("hata.log"), "ignored")
        self.assertEqual(st.get("derleme"), "ignored")

    def test_ignored_file_deep_inside_does_not_mark_parent(self):
        self.write(".gitignore", "*.log\n")
        self.write("alt/kod.py")
        self.commit_all()
        self.write("alt/hata.log")
        self.assertNotIn("alt", gitinfo.git_info(self.repo)["status"])
        self.assertEqual(gitinfo.git_info(os.path.join(self.repo, "alt"))["status"], {"hata.log": "ignored"})

    def test_folder_shows_worst_state_of_its_children(self):
        self.write("alt/a.txt")
        self.write("alt/b.txt")
        self.commit_all()
        self.write("alt/yeni.txt")
        self.assertEqual(gitinfo.git_info(self.repo)["status"], {"alt": "new"})
        self.write("alt/a.txt", "değişti\n")
        self.assertEqual(gitinfo.git_info(self.repo)["status"], {"alt": "modified"})

    def test_subfolder_lists_only_its_own_children(self):
        self.write("alt/ic/a.txt")
        self.write("kok.txt")
        self.commit_all()
        self.write("alt/ic/a.txt", "değişti\n")
        self.write("alt/yeni.txt")
        self.write("kok.txt", "değişti\n")
        info = gitinfo.git_info(os.path.join(self.repo, "alt"))
        self.assertEqual(info["branch"], "ana")
        self.assertEqual(info["status"], {"ic": "modified", "yeni.txt": "new"})

    def test_sibling_folder_with_same_prefix_is_not_mixed_in(self):
        self.write("alt/a.txt")
        self.write("alt2/b.txt")
        self.commit_all()
        self.write("alt2/b.txt", "değişti\n")
        self.assertEqual(gitinfo.git_info(os.path.join(self.repo, "alt"))["status"], {})

    def test_rename_uses_new_name(self):
        self.write("eski.txt", "uzun ve ayırt edici bir içerik\n" * 5)
        self.commit_all()
        git(self.repo, "mv", "eski.txt", "yeni.txt")
        st = gitinfo.git_info(self.repo)["status"]
        self.assertEqual(st, {"yeni.txt": "staged"})

    def test_turkish_and_spaced_names(self):
        self.write("çalışma dosyası ğüşiöç.txt")
        st = gitinfo.git_info(self.repo)["status"]
        self.assertEqual(st, {"çalışma dosyası ğüşiöç.txt": "new"})

    def test_merge_conflict(self):
        self.write("a.txt", "taban\n")
        self.commit_all()
        git(self.repo, "checkout", "-q", "-b", "diger")
        self.write("a.txt", "diğer\n")
        self.commit_all("diger")
        git(self.repo, "checkout", "-q", "ana")
        self.write("a.txt", "ana\n")
        self.commit_all("ana")
        r = subprocess.run(["git", "merge", "-q", "diger"], cwd=self.repo, env=_ENV, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(gitinfo.git_info(self.repo)["status"], {"a.txt": "conflict"})

    def test_symlinked_path_into_repository(self):
        self.write("alt/a.txt")
        self.commit_all()
        self.write("alt/yeni.txt")
        link = os.path.join(self.tmp, "kisayol")
        os.symlink(os.path.join(self.repo, "alt"), link)
        self.assertEqual(gitinfo.git_info(link)["status"], {"yeni.txt": "new"})

    def test_git_missing_or_hanging_is_none(self):
        real = gitinfo._git

        def boom(*a, **k):
            raise subprocess.TimeoutExpired("git", 2)
        gitinfo._git = boom
        try:
            self.assertIsNone(gitinfo.git_info(self.repo))
            self.assertFalse(gitinfo.unsafe_repo(self.repo))
        finally:
            gitinfo._git = real

    def test_has_git_false_short_circuits(self):
        gitinfo.HAS_GIT = False
        try:
            self.assertIsNone(gitinfo.git_info(self.repo))
            self.assertFalse(gitinfo.unsafe_repo(self.repo))
        finally:
            gitinfo.HAS_GIT = True


class UnsafeRepoTests(RepoBase):
    """İndirilmiş bir depo kendi ayarlarıyla komut çalıştıramaz."""

    def trap(self, name):
        """Çalışırsa işaret dosyası bırakan betik: (betik yolu, işaret yolu)."""
        marker = os.path.join(self.tmp, name + ".calisti")
        script = os.path.join(self.tmp, name + ".sh")
        with open(script, "w") as f:
            f.write("#!/bin/sh\ntouch '%s'\n" % marker)
        os.chmod(script, 0o755)
        return script, marker

    def test_fsmonitor_in_repo_config_never_runs(self):
        self.write("a.txt")
        self.commit_all()
        script, marker = self.trap("fsmonitor")
        git(self.repo, "config", "core.fsmonitor", script)
        self.write("a.txt", "değişti\n")
        info = gitinfo.git_info(self.repo)
        self.assertEqual(info, {"branch": "ana", "status": {}, "unsafe": True})     # dal görünür, rozet yok
        self.assertFalse(os.path.exists(marker))
        self.assertTrue(gitinfo.unsafe_repo(self.repo))

    def test_textconv_filter_never_runs(self):
        self.write(".gitattributes", "*.txt diff=tuzak filter=tuzak\n")
        self.write("a.txt")
        self.commit_all()
        script, marker = self.trap("suzgec")
        git(self.repo, "config", "diff.tuzak.textconv", script)
        git(self.repo, "config", "filter.tuzak.clean", script)
        self.write("a.txt", "değişti\n")
        info = gitinfo.git_info(self.repo)
        self.assertTrue(info.get("unsafe"))
        self.assertEqual(info["status"], {})
        self.assertFalse(os.path.exists(marker))

    def test_hooks_path_in_repo_config_is_flagged(self):
        self.write("a.txt")
        self.commit_all()
        git(self.repo, "config", "core.hooksPath", os.path.join(self.tmp, "kancalar"))
        self.assertTrue(gitinfo.unsafe_repo(self.repo))
        self.assertTrue(gitinfo.git_info(self.repo).get("unsafe"))

    def test_included_config_is_followed(self):
        self.write("a.txt")
        self.commit_all()
        extra = os.path.join(self.tmp, "ek.cfg")
        with open(extra, "w") as f:
            f.write("[core]\n\tpager = sh -c kötü\n")
        git(self.repo, "config", "include.path", extra)
        self.assertTrue(gitinfo.unsafe_repo(self.repo))

    def test_lfs_filters_are_not_flagged(self):
        self.write("a.txt")
        self.commit_all()
        git(self.repo, "config", "filter.lfs.clean", "git-lfs clean -- %f")
        git(self.repo, "config", "filter.lfs.smudge", "git-lfs smudge -- %f")
        git(self.repo, "config", "filter.lfs.process", "git-lfs filter-process")
        git(self.repo, "config", "filter.lfs.required", "true")
        self.assertFalse(gitinfo.unsafe_repo(self.repo))
        self.assertNotIn("unsafe", gitinfo.git_info(self.repo))

    def test_ordinary_repo_is_safe(self):
        self.write("a.txt")
        self.commit_all()
        git(self.repo, "config", "user.name", "Biri")
        git(self.repo, "remote", "add", "origin", "https://example.invalid/x.git")
        self.assertFalse(gitinfo.unsafe_repo(self.repo))
        self.assertFalse(gitinfo.unsafe_repo(os.path.join(self.tmp)))        # depo değil

    def test_bare_repository_with_risky_config(self):
        bare = os.path.join(self.tmp, "ciplak.git")
        git(self.tmp, "init", "-q", "--bare", bare)
        self.assertFalse(gitinfo.unsafe_repo(bare))
        git(bare, "config", "core.fsmonitor", "/tmp/x")
        self.assertTrue(gitinfo.unsafe_repo(bare))

    def test_unreadable_config_listing_counts_as_risky(self):
        # ayarlar okunamıyorsa (zaman aşımı) güvenli sayılmaz
        real = gitinfo._git

        def flaky(*args, **kw):
            if "config" in args:
                raise subprocess.TimeoutExpired("git", 2)
            return real(*args, **kw)
        gitinfo._git = flaky
        try:
            self.assertTrue(gitinfo._risky(self.repo))
        finally:
            gitinfo._git = real


if __name__ == "__main__":
    unittest.main()
