"""tools/dev/nested.py and the post-checkout hook: the repositories nested in a working repository (a company's embed, a
private one of documents, both ignored by it) get their own working tree in every working copy made of it — on a
branch of the copy's name — and the copy's hand-in fast-forwards their main too. tools/dev/port_branch.py takes the
work of a branch of a history this repository no longer continues over as a diff; tools/dev/reword.py rewrites the
message of a commit not pushed yet. Temporary repositories, invented names."""
import tests  # noqa: F401 — ignore the machine's settings
import os
import subprocess
import sys
import tempfile
import unittest

import platforms
from hosts import worktree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, "tools", "dev", "hooks")
NESTED = os.path.join(ROOT, "tools", "dev", "nested.py")
PORT = os.path.join(ROOT, "tools", "dev", "port_branch.py")
REWORD = os.path.join(ROOT, "tools", "dev", "reword.py")
ENV = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
       "GIT_AUTHOR_NAME": "maps", "GIT_AUTHOR_EMAIL": "101+maps@users.noreply.github.com",
       "GIT_COMMITTER_NAME": "maps", "GIT_COMMITTER_EMAIL": "101+maps@users.noreply.github.com"}


def git(cwd, *args, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", env=ENV)
    if check and r.returncode:
        raise AssertionError(f"git {' '.join(args)}: {r.stdout}{r.stderr}")
    return r


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def init(path, files):
    os.makedirs(path, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    for rel, text in files.items():
        put(os.path.join(path, *rel.split("/")), text)
    git(path, "add", "-A")
    git(path, "commit", "-q", "--no-verify", "-m", "start")


class Nested(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="nested-"))
        self.addCleanup(platforms.current.rmtree, self.tmp)
        self.main = os.path.join(self.tmp, "core")
        init(self.main, {"core/x.py": "X = 1\n"})
        self.embed = os.path.join(self.main, "embed", "acme")
        init(self.embed, {"embed.json": "{}\n"})
        self.private = os.path.join(self.main, ".private")
        init(self.private, {"docs/decisions.md": "# Decisions\n"})
        from tests import winsafe
        winsafe.symlink(self, os.path.join(".private", "docs"), os.path.join(self.main, "docs"))
        info = os.path.join(self.main, ".git", "info")
        put(os.path.join(info, "exclude"), "/embed/\n/.private/\n/docs\n")
        put(os.path.join(info, "nested"), "# the repositories nested here\nrepo embed/acme\nrepo .private\n"
                                          "link docs .private/docs\n")
        git(self.main, "config", "core.hooksPath", HOOKS)

    def copy(self, name="w-1"):
        cwd, info, err = worktree.prepare(self.main, name)
        self.assertIsNone(err)
        return cwd, info

    def test_a_copy_gets_its_own_nested_trees_on_its_branch_and_the_links(self):
        cwd, info = self.copy()
        mine = os.path.join(cwd, "embed", "acme")
        self.assertEqual(git(mine, "symbolic-ref", "--short", "HEAD").stdout.strip(), info["branch"])
        self.assertTrue(os.path.isfile(os.path.join(mine, ".git")))   # a working tree of the main copy's repository
        self.assertEqual(git(os.path.join(cwd, ".private"), "symbolic-ref", "--short", "HEAD").stdout.strip(),
                         info["branch"])
        self.assertEqual(read(os.path.join(cwd, "docs", "decisions.md")), "# Decisions\n")
        self.assertEqual(os.path.realpath(os.path.join(cwd, "docs")),
                         os.path.realpath(os.path.join(cwd, ".private", "docs")))   # the copy's own, not the main's
        self.assertEqual(git(cwd, "status", "--porcelain").stdout, "")
        self.assertIsNone(worktree.unfinished(info))

    def test_a_nested_tree_that_fails_never_fails_the_copy(self):
        # git worktree add answers with the hook's code: a failed hook would make the hub drop the copy as half made
        platforms.current.rmtree(os.path.join(self.embed, ".git"))
        cwd, info = self.copy()
        self.assertTrue(os.path.isdir(cwd))
        git_dir = git(cwd, "rev-parse", "--absolute-git-dir").stdout.strip()
        self.assertIn("embed/acme", read(os.path.join(git_dir, "nested-failed")))
        self.assertTrue(os.path.isdir(os.path.join(cwd, ".private", "docs")))   # the others are laid still

    def test_the_main_copy_and_a_checkout_of_a_file_are_left_alone(self):
        git(self.main, "checkout", "-q", "--", "core/x.py")
        git(self.main, "checkout", "-q", "-b", "side")
        self.assertEqual(git(self.embed, "worktree", "list").stdout.count("\n"), 1)

    def test_the_hand_in_fast_forwards_every_nested_main_with_work(self):
        cwd, info = self.copy()
        mine = os.path.join(cwd, ".private")
        put(os.path.join(mine, "docs", "decisions.md"), "# Decisions\n- one\n")
        git(mine, "commit", "-q", "--no-verify", "-am", "a decision")
        r = subprocess.run([sys.executable, NESTED, "handin", info["branch"]], cwd=cwd, capture_output=True, text=True,
                           env=ENV)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(read(os.path.join(self.private, "docs", "decisions.md")), "# Decisions\n- one\n")
        self.assertIn(".private", r.stdout)
        self.assertNotIn("embed/acme", r.stdout)   # nothing of its own there
        self.assertIsNone(worktree.unfinished(info))
        put(os.path.join(self.private, "docs", "decisions.md"), "# Decisions\n- one\n- main moved\n")
        git(self.private, "commit", "-q", "--no-verify", "-am", "main moved")
        put(os.path.join(mine, "docs", "other.md"), "x\n")
        git(mine, "add", "-A")
        git(mine, "commit", "-q", "--no-verify", "-m", "more")
        r = subprocess.run([sys.executable, NESTED, "handin", info["branch"]], cwd=cwd, capture_output=True, text=True,
                           env=ENV)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("rebase", r.stderr)

    def test_a_copy_brought_back_finds_its_nested_branch(self):
        cwd, info = self.copy()
        mine = os.path.join(cwd, "embed", "acme")
        put(os.path.join(mine, "a.py"), "A = 1\n")
        git(mine, "add", "-A")
        git(mine, "commit", "-q", "--no-verify", "-m", "nested work")
        git(self.embed, "merge", "-q", "--ff-only", info["branch"])
        ok, why, _ = worktree.drop(info, cwds=set())
        self.assertTrue(ok, why)
        got = worktree.bring_back(info)
        self.assertTrue(os.path.isfile(os.path.join(cwd, "embed", "acme", "a.py")), got)
        self.assertEqual(git(os.path.join(cwd, "embed", "acme"), "symbolic-ref", "--short", "HEAD").stdout.strip(),
                         info["branch"])


class Port(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="port-"))
        self.addCleanup(platforms.current.rmtree, self.tmp)
        self.repo = os.path.join(self.tmp, "core")
        init(self.repo, {"core/x.py": "X = 1\n", "embed/acme/a.py": "A = 1\n", "docs/d.md": "d\n"})
        git(self.repo, "branch", "-m", "legacy/main")
        git(self.repo, "checkout", "-q", "-b", "task/y")
        put(os.path.join(self.repo, "core", "x.py"), "X = 2\n")
        put(os.path.join(self.repo, "embed", "acme", "a.py"), "A = 2\n")
        put(os.path.join(self.repo, "docs", "d.md"), "d\ne\n")
        git(self.repo, "commit", "-q", "--no-verify", "-am", "work of the old history")
        # the new history: the open tree of the same day, its nested repositories beside it
        git(self.repo, "checkout", "-q", "--orphan", "main")
        git(self.repo, "rm", "-rq", "--cached", ".")
        for rel in ("embed", "docs"):
            platforms.current.rmtree(os.path.join(self.repo, rel))
        put(os.path.join(self.repo, "core", "x.py"), "X = 1\n")
        git(self.repo, "add", "core")
        git(self.repo, "commit", "-q", "--no-verify", "-m", "Sync")
        self.embed = os.path.join(self.repo, "embed", "acme")
        init(self.embed, {"a.py": "A = 1\n"})
        self.private = os.path.join(self.repo, ".private")
        init(self.private, {"docs/d.md": "d\n"})
        put(os.path.join(self.repo, ".git", "info", "exclude"), "/embed/\n/.private/\n")
        put(os.path.join(self.repo, ".git", "info", "nested"), "repo embed/acme\nrepo .private\nlink docs .private/docs\n")

    def test_the_old_branch_comes_over_as_staged_changes_in_each_repository(self):
        r = subprocess.run([sys.executable, PORT, "task/y", "--legacy", "legacy/main"], cwd=self.repo,
                           capture_output=True, text=True, env=ENV)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(git(self.repo, "symbolic-ref", "--short", "HEAD").stdout.strip(), "task/y-2")
        self.assertEqual(git(self.repo, "diff", "--cached", "--name-only").stdout.split(), ["core/x.py"])
        self.assertEqual(read(os.path.join(self.repo, "core", "x.py")), "X = 2\n")
        self.assertEqual(git(self.embed, "symbolic-ref", "--short", "HEAD").stdout.strip(), "task/y-2")
        self.assertEqual(git(self.embed, "diff", "--cached", "--name-only").stdout.split(), ["a.py"])
        self.assertEqual(git(self.private, "diff", "--cached", "--name-only").stdout.split(), ["docs/d.md"])
        self.assertEqual(read(os.path.join(self.private, "docs", "d.md")), "d\ne\n")
        self.assertIn("commit", r.stdout)   # the messages are the person's: nothing is committed for them

    def test_a_nested_part_starts_from_its_main_not_from_what_is_checked_out(self):
        main = git(self.embed, "rev-parse", "main").stdout.strip()
        git(self.embed, "checkout", "-q", "-b", "feature")
        put(os.path.join(self.embed, "b.py"), "B = 1\n")
        git(self.embed, "add", "-A")
        git(self.embed, "commit", "-qm", "feature")
        r = subprocess.run([sys.executable, PORT, "task/y", "--legacy", "legacy/main"], cwd=self.repo,
                           capture_output=True, text=True, env=ENV)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(git(self.embed, "rev-parse", "HEAD").stdout.strip(), main)
        self.assertFalse(os.path.exists(os.path.join(self.embed, "b.py")))

    def test_a_branch_of_this_history_is_rebased_not_ported(self):
        git(self.repo, "checkout", "-q", "-b", "task/z")
        r = subprocess.run([sys.executable, PORT, "task/z", "--legacy", "legacy/main"], cwd=self.repo,
                           capture_output=True, text=True, env=ENV)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("rebase", r.stderr)


class Reword(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="reword-"))
        self.addCleanup(platforms.current.rmtree, self.tmp)
        self.repo = os.path.join(self.tmp, "core")
        init(self.repo, {"a.txt": "a\n"})
        self.remote = os.path.join(self.tmp, "public.git")
        git(self.tmp, "init", "-q", "--bare", self.remote)
        git(self.repo, "remote", "add", "public", self.remote)
        git(self.repo, "push", "-q", "public", "main")
        git(self.repo, "fetch", "-q", "public")
        for n in (1, 2, 3):
            put(os.path.join(self.repo, f"f{n}.txt"), f"{n}\n")
            git(self.repo, "add", "-A")
            git(self.repo, "commit", "-q", "--no-verify", "-m", f"change {n}, as in q1234567" if n == 2 else f"change {n}")

    def test_one_message_is_rewritten_the_trees_and_authors_stay(self):
        before = git(self.repo, "log", "--format=%T %an %ae %ad", "-3").stdout
        bad = git(self.repo, "rev-parse", "HEAD~1").stdout.strip()
        msg = os.path.join(self.tmp, "msg")
        put(msg, "change 2\n")
        r = subprocess.run([sys.executable, REWORD, bad, "--file", msg], cwd=self.repo, capture_output=True, text=True,
                           env=ENV)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(git(self.repo, "log", "--format=%s", "-3").stdout.split("\n")[:3],
                         ["change 3", "change 2", "change 1"])
        self.assertEqual(git(self.repo, "log", "--format=%T %an %ae %ad", "-3").stdout, before)
        self.assertEqual(git(self.repo, "status", "--porcelain").stdout, "")

    def test_a_pushed_commit_is_not_rewritten(self):
        pushed = git(self.repo, "rev-parse", "public/main").stdout.strip()
        msg = os.path.join(self.tmp, "msg")
        put(msg, "x\n")
        r = subprocess.run([sys.executable, REWORD, pushed, "--file", msg], cwd=self.repo, capture_output=True,
                           text=True, env=ENV)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("pushed", r.stderr)


if __name__ == "__main__":
    unittest.main()
