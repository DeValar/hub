"""tools/leak_gate.py and the git hooks of tools/dev/hooks: a repository whose history is public is checked on every
commit (commit-msg) and every push (pre-push) as the publication checked a snapshot; a branch of another history is
not rebased (pre-rebase). The repositories are temporary, the lists, names and keys invented."""
import tests  # noqa: F401 — ignore the machine's settings
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import platforms
from tools import leak_gate, oss_open, publish_allow
from core import appcode

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, "tools", "dev", "hooks")
CLEAN = "Settings: the save note stands after the name\n\nThe note moved nothing else.\n"
WHO = {"GIT_AUTHOR_NAME": "maps", "GIT_AUTHOR_EMAIL": "101+maps@users.noreply.github.com",
       "GIT_COMMITTER_NAME": "maps", "GIT_COMMITTER_EMAIL": "101+maps@users.noreply.github.com"}
# a key of the shared forms (tools/publish-deny.txt): a GitHub token's shape, invented
KEY = "ghp_" + "Ab1" * 12
# a Cyrillic word and a personal address, made here: this file itself stays clean for the tree's own checks
WORD = "".join(map(chr, (0x43F, 0x440, 0x438, 0x43C, 0x435, 0x440)))
PERSONAL = "maps.person@" + "gmail" + ".com"


class Repo(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="leakgate-"))
        self.addCleanup(platforms.current.rmtree, self.tmp)
        self.repo = os.path.join(self.tmp, "repo")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(WHO)
        self.git("init", "-q", "-b", "main", self.repo, cwd=self.tmp)
        self.git("config", "user.name", WHO["GIT_AUTHOR_NAME"])   # the gate's own git calls read it too
        self.git("config", "user.email", WHO["GIT_AUTHOR_EMAIL"])
        self.put(".publish-deny", "acme-internal\n")
        self.put(".open-deny", "team.example.test\n")
        self.put(".gitignore", ".publish-deny\n.open-deny\n")
        self.put("core/x.py", "X = 1\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "start")
        self.git("config", "core.hooksPath", HOOKS)
        if not shutil.which("gitleaks"):   # the gate refuses without it: a silent one stands in (the key shapes are the
            if os.name == "nt":            # shared forms' too, tools/publish-deny.txt)
                self.skipTest("gitleaks is not installed")
            fake = os.path.join(self.tmp, "bin")
            os.makedirs(fake)
            with open(os.path.join(fake, "gitleaks"), "w", encoding="utf-8", newline="\n") as f:
                f.write("#!/bin/sh\nexit 0\n")
            os.chmod(os.path.join(fake, "gitleaks"), 0o755)
            path = fake + os.pathsep + os.environ.get("PATH", "")
            self.env["PATH"] = path
            patch = mock.patch.dict(os.environ, {"PATH": path})
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, *args, cwd=None, check=True, env=None, data=None):
        r = subprocess.run(["git", *args], cwd=cwd or self.repo, capture_output=True, text=True, encoding="utf-8",
                           env={**self.env, **(env or {})}, input=data)
        if check and r.returncode:
            raise AssertionError(f"git {' '.join(args)}: {r.stdout}{r.stderr}")
        return r

    def put(self, rel, data, mode=None):
        path = os.path.join(self.repo, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb" if isinstance(data, bytes) else "w", **({} if isinstance(data, bytes) else
                                                                     {"encoding": "utf-8", "newline": "\n"})) as f:
            f.write(data)
        if mode:
            os.chmod(path, mode)

    def commit(self, message=CLEAN, env=None, verify=True):
        """Stage everything and commit through the hooks -> (made, what the hook said)."""
        self.git("add", "-A")
        before = self.git("rev-parse", "HEAD").stdout
        r = self.git("commit", "-q", *([] if verify else ["--no-verify"]), "-F", "-", data=message, check=False,
                     env=env)
        return self.git("rev-parse", "HEAD").stdout != before, r.stderr


class CommitMsg(Repo):
    def test_a_clean_commit_goes(self):
        self.put("core/y.py", "Y = 2\n")
        made, said = self.commit()
        self.assertTrue(made, said)

    def test_what_the_message_must_not_carry(self):
        for message, why in ((f"Settings: per the owner «{WORD}»\n", "Cyrillic"),
                             ("Settings: as decided in q1234567\n", "q1234567"),
                             ("Settings: the acme-internal server answers\n", "acme-internal"),
                             ("Settings: moved to team.example.test\n", "forbidden string"),
                             (f"Settings: token {KEY}\n", "deny")):
            with self.subTest(message):
                self.put("core/y.py", f"Y = {len(message)}\n")
                made, said = self.commit(message)
                self.assertFalse(made, message)
                self.assertIn(why, said)

    def test_a_comment_of_the_editor_is_not_the_message(self):
        self.put("core/y.py", "Y = 3\n")
        made, said = self.commit(CLEAN + f"# Bitte geben Sie eine Nachricht ein: q1234567 {WORD}\n")
        self.assertTrue(made, said)

    def test_what_the_files_must_not_carry(self):
        signed = b"\xca\xfe\xba\xbe\x00\x00\x00\x02 launcher " + appcode.SIGNED + b": Example Ltd\n"
        cases = {"core/a.py": ("A = 'acme-internal'\n", "deny"),
                 "core/b.py": ("B = 'https://team.example.test/x'\n", "forbidden string"),
                 "deliver/server.py": ("S = 1\n", "cut from the open flavor"),
                 "embed/acme/embed.json": ("{}\n", "cut from the open flavor"),
                 "docs/notes.md": ("notes\n", "never published"),
                 "deploy/mac/Some.app/Contents/MacOS/Some": (signed, "Developer ID"),
                 "core/c.py": (f"C = '{WORD}'\n", "Cyrillic"),
                 "core/d.py": ("<<<<<<< HEAD\nD = 1\n=======\nD = 2\n>>>>>>> x\n", "merge conflict"),
                 "core/e.py": (f"E = '{KEY}'\n", KEY[:8])}
        for rel, (data, why) in cases.items():
            with self.subTest(rel):
                self.put(rel, data)
                made, said = self.commit()
                self.assertFalse(made, rel)
                self.assertIn(why, said)
                self.git("reset", "-q", "--hard")
                self.git("clean", "-qfdx", "-e", ".publish-deny", "-e", ".open-deny")

    def test_no_gitleaks_no_commit(self):
        # a check of key formats that did not run is no check
        with mock.patch.object(leak_gate.shutil, "which", return_value=None):
            self.put("core/y.py", "Y = 7\n")
            self.git("add", "-A")
            self.assertIn("gitleaks is not installed: no check of key formats", leak_gate.staged(self.repo, CLEAN))

    def test_a_link_to_a_forbidden_place(self):
        from tests import winsafe
        winsafe.symlink(self, "/srv/team.example.test/keys", os.path.join(self.repo, "core", "keys"))
        made, said = self.commit()
        self.assertFalse(made)
        self.assertIn("core/keys", said)

    def test_a_personal_address_of_the_author(self):
        self.put("core/y.py", "Y = 4\n")
        made, said = self.commit(env={"GIT_AUTHOR_EMAIL": PERSONAL})
        self.assertFalse(made)
        self.assertIn(PERSONAL, said)

    def test_a_github_account_signs_with_its_login_anything_else_is_checked(self):
        # GitHub's own private address of an account (<id>+<login>@users.noreply.github.com) is public by design: the
        # publisher's and a colleague's commits sign with it, though their login is a forbidden word elsewhere
        self.put(".publish-deny", "acme-internal\nmaps\n")
        self.put(".open-deny", "team.example.test\nmaps\n")
        self.put("core/y.py", "Y = 8\n")
        made, said = self.commit()
        self.assertTrue(made, said)
        self.put("core/y.py", "Y = 9\n")
        made, said = self.commit(env={"GIT_AUTHOR_EMAIL": "maps@example.test"})   # the login at another address
        self.assertFalse(made)
        self.put("core/y.py", "Y = 10\n")
        made, said = self.commit(env={"GIT_AUTHOR_NAME": "Maps Person", "GIT_AUTHOR_EMAIL": "maps@users.noreply.github.com"})
        self.assertFalse(made)   # no account id: not GitHub's form

    def test_the_credits_pass_and_the_same_login_elsewhere_does_not(self):
        self.put(".publish-deny", "acme-internal\nzoe\n")
        self.put("CONTRIBUTORS.md", "# Contributors\n\n- [@zoe](https://github.com/zoe): 1 pull request\n")
        made, said = self.commit()
        self.assertTrue(made, said)
        self.put("core/y.py", "# ask zoe\n")
        made, said = self.commit()
        self.assertFalse(made)

    def test_a_path_in_a_nested_repository(self):
        with open(os.path.join(self.repo, ".git", "info", "nested"), "w", encoding="utf-8") as f:
            f.write("repo vendor/lib\n")
        self.put("vendor/lib/a.py", "A = 1\n")
        self.git("add", "-f", "vendor/lib/a.py")
        made, said = self.commit()
        self.assertFalse(made)
        self.assertIn("nested repository", said)

    def test_no_private_list_no_commit(self):
        os.unlink(os.path.join(self.repo, ".open-deny"))
        self.put("core/y.py", "Y = 5\n")
        made, said = self.commit()
        self.assertFalse(made)
        self.assertIn(".open-deny", said)


class PrePush(Repo):
    def setUp(self):
        super().setUp()
        self.remote = os.path.join(self.tmp, "public.git")
        self.git("init", "-q", "--bare", self.remote, cwd=self.tmp)
        self.git("remote", "add", "public", self.remote)
        self.git("push", "-q", "public", "main")

    def push(self, remote="public"):
        r = self.git("push", "-q", remote, "main", check=False)
        return r.returncode == 0, r.stderr

    def test_a_commit_made_past_the_hook_does_not_leave(self):
        self.put("core/y.py", "Y = 'acme-internal'\n")
        made, _ = self.commit(verify=False)
        self.assertTrue(made)
        ok, said = self.push()
        self.assertFalse(ok)
        self.assertIn("acme-internal", said)

    def test_a_file_added_and_taken_out_within_the_range_still_counts(self):
        # the history is public whole: the tip is clean, the commit before it is not
        self.put("docs/plan.md", "plan\n")
        self.commit(verify=False)
        os.unlink(os.path.join(self.repo, "docs", "plan.md"))
        made, _ = self.commit()
        self.assertTrue(made)
        ok, said = self.push()
        self.assertFalse(ok)
        self.assertIn("docs/plan.md", said)

    def test_a_clean_range_leaves_and_a_private_remote_is_free(self):
        self.put("core/y.py", "Y = 6\n")
        self.commit()
        ok, said = self.push()
        self.assertTrue(ok, said)
        backup = os.path.join(self.tmp, "backup.git")
        self.git("init", "-q", "--bare", backup, cwd=self.tmp)
        self.git("remote", "add", "backup", backup)
        self.put("core/z.py", "Z = 'acme-internal'\n")
        self.commit(verify=False)
        self.assertFalse(self.push("backup")[0])   # not listed: gated as any other
        with open(os.path.join(self.repo, ".git", "info", "private-remotes"), "w", encoding="utf-8") as f:
            f.write(backup + "\n")
        self.assertTrue(self.push("backup")[0])
        self.assertFalse(self.push()[0])

    def test_a_tags_message_and_tagger_are_checked(self):
        self.git("tag", "-a", "v1.0.0", "-m", "v1.0.0\n\nfor acme-internal")
        r = self.git("push", "-q", "public", "refs/tags/v1.0.0", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("acme-internal", r.stderr)
        self.git("tag", "-a", "v1.0.1", "-m", "v1.0.1\n\nThe tiles load faster.")
        r = self.git("push", "-q", "public", "refs/tags/v1.0.1", check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.git("tag", "-a", "v1.0.2", "-m", "v1.0.2", env={"GIT_COMMITTER_EMAIL": PERSONAL})
        r = self.git("push", "-q", "public", "refs/tags/v1.0.2", check=False)
        self.assertNotEqual(r.returncode, 0)

    def test_a_new_branch_pushed_to_an_address_checks_what_the_remote_lacks(self):
        # git names the remote by its address when no remote of this clone has it: not the whole history again
        for n in range(3):
            self.put(f"core/n{n}.py", f"N = {n}\n")
            self.commit(verify=False)
        tip = self.git("rev-parse", "HEAD").stdout.strip()
        seen = []
        real = leak_gate.commit_problems
        with mock.patch.object(leak_gate, "commit_problems", lambda repo, c, lists: seen.append(c) or real(repo, c, lists)):
            bad = leak_gate.pre_push(self.repo, self.remote, self.remote,
                                     f"refs/heads/x {tip} refs/heads/x {leak_gate.EMPTY}\n")
        self.assertEqual(bad, [])
        self.assertEqual(len(seen), 3, seen)

    def test_where_a_push_is_gated(self):
        lists = leak_gate.Lists(self.repo)
        lists.private = ["owner/backup", "https://example.test/private.git"]
        self.assertTrue(leak_gate.private(lists, "backup", "https://github.com/owner/backup.git"))
        self.assertTrue(leak_gate.private(lists, "x", "https://example.test/private.git"))
        for url in ("https://github.com/icons8/hub.git", "git@github.com:someone/hub.git",   # a contributor's fork
                    "https://example.test/unknown.git"):
            self.assertFalse(leak_gate.private(lists, "public", url), url)


class PreRebase(Repo):
    def test_a_branch_of_another_history_is_not_rebased(self):
        self.git("checkout", "-q", "--orphan", "old")
        self.put("core/old.py", "O = 1\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "old history")
        r = self.git("rebase", "main", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("share no history", r.stderr)
        self.git("checkout", "-q", "-b", "new", "main")
        self.git("commit", "-q", "--no-verify", "--allow-empty", "-m", "x")
        self.assertEqual(self.git("rebase", "-q", "main", check=False).returncode, 0)


class SameAsThePublication(Repo):
    """The gate is not narrower than the snapshot's check of today (tools/oss_open.py check_tree with the deny lists):
    the same planted files, both refuse each."""

    def test_each_planted_file_is_refused_by_both(self):
        signed = b"\xca\xfe\xba\xbe\x00\x00\x00\x02 launcher " + appcode.SIGNED + b": Example Ltd\n"
        planted = {"deliver/server.py": "S = 1\n",
                   "deploy/mac/Some.app/Contents/MacOS/Some": signed,
                   "core/team.example.test.py": "T = 1\n",
                   "core/bin.dat": b"\x00\x01 team.example.test \x02",
                   "core/a.py": "A = 'acme-internal'\n",
                   "core/k.py": f"K = '{KEY}'\n"}
        for rel, data in planted.items():
            with self.subTest(rel):
                self.put(rel, data)
                self.git("add", "-A")
                gate = leak_gate.staged(self.repo, CLEAN)
                tree = os.path.join(self.tmp, "snapshot")
                if os.path.isdir(tree):
                    platforms.current.rmtree(tree)
                os.makedirs(tree)
                leak_gate.unpack(self.repo, self.git("write-tree").stdout.strip(), tree)
                then = appcode.open_guard(tree, ["team.example.test"], tests=True, spare=publish_allow.credit_file)
                then += list(publish_allow.denied(publish_allow.tree(tree), leak_gate.Lists(self.repo).deny, []))
                then += oss_open.leaks(tree)
                self.assertTrue(then, f"{rel}: the snapshot's check would pass it")
                self.assertTrue(any(rel in x or "gitleaks" in x for x in gate), f"{rel}: {gate}")
                self.git("reset", "-q", "--hard")
                self.git("clean", "-qfdx", "-e", ".publish-deny", "-e", ".open-deny")


if __name__ == "__main__":
    unittest.main()
