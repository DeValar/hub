"""tools/push_main.py — the nightly of a repository with its own public history: the main copy's main and its nested
embed's main pushed as they are (no snapshot), after the leak gate, the translations and the whole suite with the embed
and without it; the release metadata (the Claude Code the stable channel names, the contributors) as a commit of its
own; published.json as before plus the embed's commit (tools/release.py holds a release to both). Bare repositories in
a temp folder stand for GitHub; the checks are stood in for — their own tests are test_dev_hooks, test_i18n."""
import tests  # noqa: F401 — hide the machine's settings
import importlib.util
import json
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TODAY = time.strftime("%Y-%m-%d", time.gmtime())
AUTHOR = "Created by Alice Smith ([@alice](https://github.com/alice))"


def load(name):
    spec = importlib.util.spec_from_file_location(f"hub_test_{name}", os.path.join(ROOT, "tools", f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write(root, rel, text):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def git(*args, cwd=None):
    return subprocess.run(["git", "-c", "user.name=maps", "-c", "user.email=101+maps@users.noreply.github.com", *args],
                          cwd=cwd, check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="pushmain-")
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.repo = os.path.join(self.root, "core")
        self.core = os.path.join(self.root, "core.git")
        self.embed_url = os.path.join(self.root, "embed.git")
        self.state = os.path.join(self.root, "state")
        os.makedirs(self.state)
        for bare in (self.core, self.embed_url):
            git("init", "-q", "--bare", "-b", "main", bare)
        git("init", "-q", "-b", "main", self.repo)
        git("config", "user.name", "maps", cwd=self.repo)
        git("config", "user.email", "101+maps@users.noreply.github.com", cwd=self.repo)
        write(self.repo, "README.md", f"# Hub\n\n## Contributors\n\n{AUTHOR}\n")
        write(self.repo, "CHANGES.md", f"# What's new\n\n## {TODAY}\n- one\n")
        write(self.repo, "core/version.py", 'CLAUDE_TESTED = "1.0.0"\n')
        write(self.repo, ".git/info/exclude", "/embed/\n")
        git("add", "-A", cwd=self.repo)
        git("commit", "-q", "-m", "start", cwd=self.repo)
        self.embed = os.path.join(self.repo, "embed", "acme")
        git("init", "-q", "-b", "main", self.embed)
        write(self.embed, "embed.json", '{"embed": 1, "api": "1.0"}\n')
        git("add", "-A", cwd=self.embed)
        git("commit", "-q", "-m", "embed", cwd=self.embed)
        self.mod = load("push_main")
        self.claude = "1.0.0"
        self.calls = []
        self.bad = {"gate": [], "translations": [], "suite": []}

        def pin(tree):
            self.calls.append("pin")
            write(tree, "core/version.py", f'CLAUDE_TESTED = "{self.claude}"\n')

        def suite(tree, embed):
            self.calls.append(("suite", bool(embed)))
            return self.bad["suite"]

        def gate(top, revs):
            self.calls.append(("gate", tuple(revs)))
            return self.bad["gate"]
        for name, fn in (("pin", pin), ("suite", suite), ("gate", gate),
                         ("translations", lambda top: self.bad["translations"]),
                         ("credits", lambda top: self.calls.append("credits"))):
            p = mock.patch.object(self.mod, name, fn)
            p.start()
            self.addCleanup(p.stop)
        env = mock.patch.dict(os.environ, {"HUB_STATE_DIR": self.state})
        env.start()
        self.addCleanup(env.stop)

    def push(self, *flags):
        return self.mod.main([self.core, "--embed", self.embed_url, "--repo", self.repo, *flags])

    def tip(self, bare):
        r = subprocess.run(["git", "--git-dir", bare, "rev-parse", "main"], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None

    def published(self):
        with open(os.path.join(self.state, "published.json"), encoding="utf-8") as f:
            return json.load(f)


class Push(Base):
    def test_the_embed_then_the_core_go_as_they_are_and_both_are_recorded(self):
        self.assertEqual(self.push(), 0)
        head = git("rev-parse", "HEAD", cwd=self.repo)
        self.assertEqual(self.tip(self.core), head)   # the commit itself, not a snapshot of it
        self.assertEqual(git("log", "--format=%s", "-1", cwd=self.repo), "start")
        embed = git("rev-parse", "HEAD", cwd=self.embed)
        self.assertEqual(self.tip(self.embed_url), embed)
        got = self.published()
        self.assertEqual((got["sha"], got["pub"], got["url"], got["open"]), (head, head, self.core, True))
        self.assertEqual((got["embed_url"], got["embed_pub"], got["embed_sha"]), (self.embed_url, embed, embed))
        self.assertIn(("suite", True), self.calls)   # with the embed: as the hub of the main copy and a team build
        self.assertIn(("suite", False), self.calls)   # without: as an open hub

    def test_the_push_hook_does_not_check_the_range_again(self):
        # the gate ran here over the same range: the pre-push hook would only repeat it (every commit archived twice)
        hooks = os.path.join(self.root, "hooks")
        write(hooks, "pre-push", "#!/bin/sh\nexit 1\n")
        os.chmod(os.path.join(hooks, "pre-push"), 0o755)
        git("config", "core.hooksPath", hooks, cwd=self.repo)
        self.assertEqual(self.push(), 0)
        self.assertEqual(self.tip(self.core), git("rev-parse", "HEAD", cwd=self.repo))

    def test_a_commit_made_while_the_suite_runs_does_not_go(self):
        head = git("rev-parse", "HEAD", cwd=self.repo)

        def suite(tree, embed):   # another session commits in the main copy meanwhile
            if embed:
                write(self.repo, "core/late.py", "L = 1\n")
                git("add", "-A", cwd=self.repo)
                git("commit", "-q", "-m", "late", cwd=self.repo)
            return []
        with mock.patch.object(self.mod, "suite", suite):
            self.assertEqual(self.push(), 0)
        self.assertEqual(self.tip(self.core), head)
        self.assertEqual(self.published()["pub"], head)

    def test_new_work_gets_the_release_metadata_as_a_commit_of_its_own(self):
        self.push()
        write(self.repo, "core/x.py", "X = 1\n")
        git("add", "-A", cwd=self.repo)
        git("commit", "-q", "-m", "Core: x", cwd=self.repo)
        self.claude = "1.0.1"
        self.assertEqual(self.push(), 0)
        self.assertEqual(git("log", "--format=%s", "-2", cwd=self.repo).split("\n"),
                         ["Release metadata: Claude Code 1.0.1", "Core: x"])
        self.assertEqual(self.tip(self.core), git("rev-parse", "HEAD", cwd=self.repo))
        self.assertTrue(self.calls.index("pin") < self.calls.index(("suite", True)))   # what goes out is what was tested

    def test_nothing_new_nothing_pushed_and_a_new_pin_alone_is_no_reason(self):
        self.push()
        tips = (self.tip(self.core), self.tip(self.embed_url))
        self.claude = "1.0.2"
        self.calls.clear()
        self.assertEqual(self.push(), 0)
        self.assertEqual((self.tip(self.core), self.tip(self.embed_url)), tips)
        self.assertNotIn("pin", self.calls)   # hubs would restart onto an untested claude for nothing
        self.assertEqual(git("status", "--porcelain", cwd=self.repo), "")

    def test_an_embed_change_alone_goes_alone(self):
        self.push()
        core = self.tip(self.core)
        write(self.embed, "modules/pool/x.py", "X = 1\n")
        git("add", "-A", cwd=self.embed)
        git("commit", "-q", "-m", "pool", cwd=self.embed)
        self.assertEqual(self.push(), 0)
        self.assertEqual(self.tip(self.core), core)
        self.assertEqual(self.tip(self.embed_url), git("rev-parse", "HEAD", cwd=self.embed))
        self.assertEqual(self.published()["embed_sha"], git("rev-parse", "HEAD", cwd=self.embed))

    def test_a_foreign_commit_on_the_public_main_stops_everything(self):
        self.push()
        other = os.path.join(self.root, "other")
        git("clone", "-q", self.core, other)
        write(other, "core/y.py", "Y = 1\n")
        git("add", "-A", cwd=other)
        git("commit", "-q", "-m", "merged on GitHub", cwd=other)
        git("push", "-q", "origin", "main", cwd=other)
        write(self.repo, "core/x.py", "X = 1\n")
        git("add", "-A", cwd=self.repo)
        git("commit", "-q", "-m", "Core: x", cwd=self.repo)
        embed = self.tip(self.embed_url)
        self.assertEqual(self.push(), 6)
        self.assertEqual(self.tip(self.embed_url), embed)   # nothing went, the embed neither

    def test_a_red_check_sends_nothing(self):
        for what in ("gate", "translations", "suite"):
            with self.subTest(what):
                write(self.repo, "core/x.py", f"X = '{what}'\n")
                git("add", "-A", cwd=self.repo)
                git("commit", "-q", "-m", f"Core: {what}", cwd=self.repo)
                self.bad = {"gate": [], "translations": [], "suite": []}
                self.bad[what] = [f"{what}: red"]
                before = self.tip(self.core)
                self.assertEqual(self.push(), 3)
                self.assertEqual(self.tip(self.core), before)
        self.bad = {"gate": [], "translations": [], "suite": []}
        self.assertEqual(self.push("--check"), 0)
        self.assertIsNone(self.tip(self.core))   # a check sends nothing

    def test_the_gate_reads_what_the_public_main_does_not_have(self):
        self.push()
        write(self.repo, "core/x.py", "X = 1\n")
        git("add", "-A", cwd=self.repo)
        git("commit", "-q", "-m", "Core: x", cwd=self.repo)
        public = self.tip(self.core)
        self.calls.clear()
        self.push()
        gates = [c for c in self.calls if c[0] == "gate"]
        self.assertEqual(gates[-1][1][-1], f"^{public}")

    def test_new_changes_lines_need_the_heading_of_the_day(self):
        self.push()
        write(self.repo, "CHANGES.md", "# What's new\n\n## 2001-01-01\n- one\n- two\n")
        git("add", "-A", cwd=self.repo)
        git("commit", "-q", "-m", "CHANGES", cwd=self.repo)
        self.assertEqual(self.push(), 4)

    def test_uncommitted_work_or_another_branch_is_refused(self):
        write(self.repo, "core/version.py", 'CLAUDE_TESTED = "9"\n')
        self.assertEqual(self.push(), 2)
        git("checkout", "-q", "--", "core/version.py", cwd=self.repo)
        git("checkout", "-q", "-b", "side", cwd=self.repo)
        self.assertEqual(self.push(), 2)


class Suite(Base):
    def test_the_two_trees_the_suite_runs_on(self):
        from tools import oss_open
        mod = load("push_main")   # its own suite, not the stand-in
        seen = []

        def run(tree):
            seen.append((os.path.isfile(os.path.join(tree, "embed", "acme", "embed.json")),
                         os.path.isfile(os.path.join(tree, "core", "version.py")),
                         git("status", "--porcelain", cwd=tree)))
            return []
        with mock.patch.object(oss_open, "suite", run):
            self.assertEqual(mod.suite(self.repo, self.embed) + mod.suite(self.repo, None), [])
        # with the embed at its HEAD, nested and ignored as in the main copy; without it — the open tree; both clean
        self.assertEqual(seen, [(True, True, ""), (False, True, "")])


class Release(unittest.TestCase):
    """tools/release.py of a published pair: the embed's own HEAD is part of what is published."""

    def test_an_embed_commit_after_the_push_holds_the_release(self):
        mod = load("release")
        with tempfile.TemporaryDirectory() as tmp:
            embed = os.path.join(tmp, "embed", "acme")
            git("init", "-q", "-b", "main", embed)
            write(embed, "embed.json", "{}\n")
            git("add", "-A", cwd=embed)
            git("commit", "-q", "-m", "e", cwd=embed)
            sha = git("rev-parse", "HEAD", cwd=embed)
            self.assertIsNone(mod.embed_unpublished(tmp, {"embed_sha": sha}))
            self.assertIsNone(mod.embed_unpublished(tmp, {}))   # a record of a pair of snapshots: nothing to hold
            write(embed, "x.py", "X = 1\n")
            git("add", "-A", cwd=embed)
            git("commit", "-q", "-m", "after", cwd=embed)
            self.assertIn("push_main", mod.embed_unpublished(tmp, {"embed_sha": sha}))
            # work on a branch of its own is not what a release publishes: its main is
            git("reset", "-q", "--hard", sha, cwd=embed)
            git("checkout", "-q", "-b", "feature", cwd=embed)
            write(embed, "y.py", "Y = 1\n")
            git("add", "-A", cwd=embed)
            git("commit", "-q", "-m", "feature", cwd=embed)
            self.assertIsNone(mod.embed_unpublished(tmp, {"embed_sha": sha}))


if __name__ == "__main__":
    unittest.main()
