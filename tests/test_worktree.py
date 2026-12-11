"""An executor works in its own working copy of a branch (owner decision 2026-10-01: option 1, but it must verify
that the worktree works correctly). The core creates a git worktree on branch task/<name> and checks it; if that
fails there is no executor, and whoever started it gets the reason. When an executor is removed, its copy is cleaned
up without losing work."""
import tests  # noqa: F401 — ignore the machine's settings
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import platforms
from core import executors, reducer
from hosts import worktree
from tests import winsafe
from tests.fakes import can

OWNER = {"channel": "cli", "owner": True}


def git(cwd, *a):
    return subprocess.run(["git", "-C", cwd, *a], check=True, capture_output=True, text=True).stdout


def listed(repo):
    """The copies of `git worktree list` as OS paths: on Windows git prints C:/..., the core's records hold C:\\..."""
    return {os.path.realpath(x[9:]) for x in git(repo, "worktree", "list", "--porcelain").splitlines()
            if x.startswith("worktree ")}


def old_git():
    """git before 2.31 (Ubuntu 20.04, Debian 11): `worktree list --porcelain` names no lock (`locked …` lines)."""
    real = worktree._git

    def fake(cwd, *args, **kw):
        code, out, err = real(cwd, *args, **kw)
        if args[:3] == ("worktree", "list", "--porcelain"):
            out = "\n".join(x for x in out.split("\n") if not x.startswith("locked"))
        return code, out, err
    return mock.patch.object(worktree, "_git", fake)


class Prepare(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="wt-"))
        self.addCleanup(platforms.current.rmtree, self.tmp)
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.repo, "apps"))
        git(self.tmp, "init", "-q", self.repo)
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init")

    def test_worktree_is_created_and_checked(self):
        cwd, info, err = worktree.prepare(self.repo, "devops-fix")
        self.assertIsNone(err)
        path = os.path.join(self.repo, ".claude", "worktrees", "devops-fix")
        self.assertEqual((cwd, info["path"], info["branch"]), (path, path, "task/devops-fix"))
        self.assertEqual(git(path, "branch", "--show-current").strip(), "task/devops-fix")
        self.assertTrue(all(ok for _, ok in info["checks"]), info["checks"])

    def test_copies_are_hidden_from_git_status_of_the_project_once(self):
        # the project's own `git status` listed "?? .claude/worktrees/" for as long as an executor's copy existed;
        # the line goes to the shared info/exclude (not the project's .gitignore, which is committed), once
        exclude = os.path.join(self.repo, ".git", "info", "exclude")
        self.assertIsNone(worktree.prepare(self.repo, "maps-1")[2])
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertIsNone(worktree.prepare(self.repo, "maps-2")[2])
        with open(exclude, encoding="utf-8") as f:
            self.assertEqual(f.read().splitlines().count("/.claude/worktrees/"), 1)
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        # the line lands after the owner's own lines, even when the file does not end with a newline
        os.unlink(exclude)
        with open(exclude, "w", encoding="utf-8", newline="\n") as f:
            f.write("*.log")
        self.assertIsNone(worktree.prepare(self.repo, "maps-3")[2])
        with open(exclude, encoding="utf-8") as f:
            self.assertEqual(f.read().splitlines(), ["*.log", "/.claude/worktrees/"])

    def test_a_big_checkout_gets_minutes_and_a_killed_one_leaves_no_half_copy(self):
        # 21.10: a 0.5 GB copy on a cloud-synced disk made `worktree add` run over 30 s and git was killed midway;
        # a locked "initializing" copy and a branch were left behind, and the executor name stayed taken
        real, seen = worktree._git, []

        def slow(cwd, *args, **kw):
            if args[:2] == ("worktree", "add"):
                seen.append(kw.get("timeout"))
                real(cwd, *args, **kw)
                real(cwd, "worktree", "lock", "--reason", "initializing", args[-1])
                raise subprocess.TimeoutExpired(["git", *args], kw.get("timeout"))
            return real(cwd, *args, **kw)
        with mock.patch.object(worktree, "_git", slow):
            cwd, info, err = worktree.prepare(self.repo, "smm-1")
        self.assertGreaterEqual(seen[0], 300)
        self.assertIsNone(cwd)
        self.assertIn("did not finish within", err)
        self.assertFalse(os.path.exists(info["path"]))
        self.assertNotIn("smm-1", git(self.repo, "worktree", "list"))
        self.assertNotIn("task/smm-1", git(self.repo, "branch", "--list"))
        cwd, _, err = worktree.prepare(self.repo, "smm-1")   # the same name again: from scratch
        self.assertIsNone(err)

    def test_a_copy_left_initializing_by_a_killed_git_is_made_again_and_its_branch_kept(self):
        # PR #236 review: the hub was restarted mid-checkout, git was killed and the copy stayed locked
        # "initializing"; the checks used to reject it, so that name could never be started again
        path = os.path.join(self.repo, ".claude", "worktrees", "smm-1")
        git(self.repo, "worktree", "add", "-q", "-b", "task/smm-1", path)
        git(self.repo, "worktree", "lock", "--reason", "initializing", path)
        os.remove(os.path.join(git(path, "rev-parse", "--git-dir").strip(), "index"))   # git writes it last: none yet
        with open(os.path.join(path, "half"), "w") as f:            # half checked out
            f.write("x")
        cwd, info, err = worktree.prepare(self.repo, "smm-1")
        self.assertIsNone(err)
        self.assertEqual(cwd, path)
        self.assertTrue(all(ok for _, ok in info["checks"]), info["checks"])
        self.assertNotIn("locked initializing", git(self.repo, "worktree", "list", "--porcelain"))

    def test_a_copy_locked_initializing_with_an_index_keeps_the_work_in_it(self):
        # git writes the index at the end of the checkout: with one, the copy was checked out (git killed before it
        # unlocked it) or a session fixed a half copy with `git reset` and worked in it. Redoing it erased that work
        path = os.path.join(self.repo, ".claude", "worktrees", "smm-4")
        git(self.repo, "worktree", "add", "-q", "-b", "task/smm-4", path)
        git(self.repo, "worktree", "lock", "--reason", "initializing", path)
        work = os.path.join(path, "notes.txt")
        with open(work, "w") as f:
            f.write("not committed yet")
        worktree.prepare(self.repo, "smm-4")
        self.assertTrue(os.path.isfile(work))
        self.assertNotIn("locked initializing", git(self.repo, "worktree", "list", "--porcelain"))

    def test_a_half_copy_is_made_again_with_a_git_that_does_not_list_locks(self):
        # git before 2.31: the "initializing" lock was looked for in the listing only, the half copy was taken as made
        path = os.path.join(self.repo, ".claude", "worktrees", "smm-5")
        git(self.repo, "worktree", "add", "-q", "-b", "task/smm-5", path)
        git(self.repo, "worktree", "lock", "--reason", "initializing", path)
        os.remove(os.path.join(git(path, "rev-parse", "--git-dir").strip(), "index"))
        half = os.path.join(path, "half")
        with open(half, "w") as f:
            f.write("x")
        with old_git():
            cwd, info, err = worktree.prepare(self.repo, "smm-5")
        self.assertIsNone(err)
        self.assertFalse(os.path.exists(half))                      # made again, not taken in place
        self.assertNotEqual(worktree._lock_reason(self.repo, path), "initializing")

    def test_a_record_left_initializing_without_its_folder_is_cleared_with_a_git_that_does_not_list_locks(self):
        path = os.path.join(self.repo, ".claude", "worktrees", "smm-6")
        git(self.repo, "worktree", "add", "-q", "-b", "task/smm-6", path)
        git(self.repo, "worktree", "lock", "--reason", "initializing", path)
        platforms.current.rmtree(path)                              # the record is found without the copy's link
        with old_git():
            cwd, info, err = worktree.prepare(self.repo, "smm-6")
        self.assertIsNone(err)
        self.assertTrue(all(ok for _, ok in info["checks"]), info["checks"])

    def test_a_record_with_a_relative_gitdir_is_found_without_its_folder(self):
        # worktree.useRelativePaths (git 2.48+): the record's gitdir is relative to the record itself
        path = os.path.join(self.repo, ".claude", "worktrees", "smm-7")
        r = subprocess.run(["git", "-C", self.repo, "-c", "worktree.useRelativePaths=true", "worktree", "add", "-q",
                            "-b", "task/smm-7", path], capture_output=True, text=True)
        if r.returncode != 0:
            self.skipTest(f"git without worktree.useRelativePaths: {r.stderr.strip()}")
        git(self.repo, "worktree", "lock", "--reason", "initializing", path)
        platforms.current.rmtree(path)
        self.assertEqual(worktree._lock_reason(self.repo, path), "initializing")

    def test_a_record_left_initializing_without_its_folder_is_cleared_too(self):
        # git was killed when the entry exists but the folder does not yet: add would refuse with "missing but locked
        # worktree"
        path = os.path.join(self.repo, ".claude", "worktrees", "smm-3")
        git(self.repo, "worktree", "add", "-q", "-b", "task/smm-3", path)
        git(self.repo, "worktree", "lock", "--reason", "initializing", path)
        platforms.current.rmtree(path)
        cwd, info, err = worktree.prepare(self.repo, "smm-3")
        self.assertIsNone(err)
        self.assertTrue(all(ok for _, ok in info["checks"]), info["checks"])

    def test_a_failed_add_does_not_delete_a_branch_with_someone_elses_commits(self):
        # PR #236 review: branch task/<name> was created between the check and `worktree add -b` (and has commits):
        # add refused with "already exists", and cleaning up the half copy does not delete that branch
        real = worktree._git
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "two")

        def racing(cwd, *args, **kw):
            if args[:2] == ("worktree", "add"):
                real(cwd, "branch", "task/smm-2", "HEAD~1")
                return 128, "", "fatal: a branch named 'task/smm-2' already exists"
            return real(cwd, *args, **kw)
        with mock.patch.object(worktree, "_git", racing):
            cwd, _, err = worktree.prepare(self.repo, "smm-2")
        self.assertIsNone(cwd)
        self.assertIn("already exists", err)
        self.assertIn("task/smm-2", git(self.repo, "branch", "--list"))

    def test_agent_in_a_subfolder_keeps_its_subfolder(self):
        apps = os.path.join(self.repo, "apps")
        with open(os.path.join(apps, "main.py"), "w") as f:
            f.write("x = 1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "apps")
        cwd, info, err = worktree.prepare(apps, "a-2")
        self.assertEqual(cwd, os.path.join(self.repo, ".claude", "worktrees", "a-2", "apps"))

    def test_agent_in_an_ignored_subfolder_gets_the_copy_root_and_the_source_path(self):
        ignored = os.path.join(self.repo, "output")
        os.makedirs(ignored)
        with open(os.path.join(self.repo, ".gitignore"), "w") as f:
            f.write("output/\n")
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "ignore")
        cwd, info, err = worktree.prepare(ignored, "a-3")
        path = os.path.join(self.repo, ".claude", "worktrees", "a-3")
        self.assertIsNone(err)
        self.assertEqual(cwd, path)   # the folder is not in git, so not in the copy: the root of the copy, not a failure
        self.assertEqual(info["source_cwd"], ignored)
        self.assertTrue(os.path.isdir(path))

    def test_an_ignored_folder_worktreeinclude_brings_into_the_copy_is_the_executors_folder_as_before(self):
        # the repo's .worktreeinclude chose what of out/ a copy gets: the executor works there, as before the change
        out = os.path.join(self.repo, "out")
        os.makedirs(out)
        for rel, text in ((".gitignore", "out/\n"), (".worktreeinclude", "out/**\n"), ("out/.env", "K=1\n"),
                          ("out/report.md", "week 1\n")):
            with open(os.path.join(self.repo, rel), "w") as f:
                f.write(text)
        git(self.repo, "add", ".gitignore", ".worktreeinclude")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "ignore")
        cwd, info, err = worktree.prepare(out, "a-3i")
        path = os.path.join(self.repo, ".claude", "worktrees", "a-3i")
        self.assertIsNone(err)
        self.assertEqual(cwd, os.path.join(path, "out"))
        self.assertNotIn("source_cwd", info)
        self.assertTrue(os.path.isfile(os.path.join(path, "out", "report.md")))

    def test_a_folder_untracked_here_but_on_the_copys_branch_is_the_executors_folder(self):
        # --branch: the branch has apps/ committed, the main copy has it only as a new folder: the copy's apps/ is git's
        main = git(self.repo, "branch", "--show-current").strip()
        git(self.repo, "switch", "-q", "-c", "feat/apps")
        with open(os.path.join(self.repo, "apps", "main.py"), "w") as f:
            f.write("x = 1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "apps")
        git(self.repo, "switch", "-q", main)
        os.makedirs(os.path.join(self.repo, "apps"), exist_ok=True)
        cwd, info, err = worktree.prepare(os.path.join(self.repo, "apps"), "a-3b", branch="feat/apps")
        self.assertIsNone(err)
        self.assertEqual(cwd, os.path.join(self.repo, ".claude", "worktrees", "a-3b", "apps"))
        self.assertNotIn("source_cwd", info)

    def test_a_folder_in_git_the_copys_start_lacks_is_refused_not_taken_for_one_outside_git(self):
        # the raiser's branch has apps/ committed, the copy starts from the main branch without it: "outside git, do not
        # commit" would be wrong there — the folder's files are the repo's
        git(self.repo, "switch", "-q", "-c", "feature/apps")
        with open(os.path.join(self.repo, "apps", "main.py"), "w") as f:
            f.write("x = 1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "apps")
        cwd, info, err = worktree.prepare(os.path.join(self.repo, "apps"), "a-3t", from_main=True)
        self.assertIsNone(cwd)
        self.assertNotIn("source_cwd", info or {})
        self.assertIn("has no folder apps", err)
        self.assertNotIn("a-3t", git(self.repo, "worktree", "list"))   # the half copy is dropped, as before

    def test_a_copy_made_from_another_copy_lands_beside_the_main_clone(self):
        # --repo pointing at an existing working copy: the new one must not nest inside it (vitest and the pre-commit
        # hook would pick up the inner copy's files)
        _, first, _ = worktree.prepare(self.repo, "first")
        cwd, second, err = worktree.prepare(first["path"], "second")
        self.assertIsNone(err)
        want = os.path.join(os.path.realpath(self.repo), ".claude", "worktrees", "second")
        self.assertEqual(second["path"], want)
        self.assertEqual(cwd, want)
        self.assertEqual(second["repo"], os.path.realpath(self.repo))
        self.assertTrue(all(ok for _, ok, *_ in second["checks"]), second["checks"])

    def test_a_copy_made_from_another_copy_starts_from_that_copys_head_and_merges_into_its_branch(self):
        # only the place moves: the raiser's folder is still where the branch starts and what the base is (the doc of _start)
        _, first, _ = worktree.prepare(self.repo, "first")
        with open(os.path.join(first["path"], "work.txt"), "w") as f:
            f.write("w\n")
        git(first["path"], "add", "-A")
        git(first["path"], "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "work")
        _, second, err = worktree.prepare(first["path"], "second", with_base=True)
        self.assertIsNone(err)
        self.assertTrue(os.path.isfile(os.path.join(second["path"], "work.txt")))
        self.assertEqual(git(second["path"], "rev-parse", "HEAD"), git(first["path"], "rev-parse", "HEAD"))
        self.assertEqual((second["base"], second["base_sha"]), ("task/first", git(first["path"], "rev-parse", "HEAD").strip()))

    def test_a_copy_made_from_a_subfolder_of_another_copy_keeps_the_subfolder_beside_the_main_clone(self):
        with open(os.path.join(self.repo, "apps", "main.py"), "w") as f:
            f.write("x = 1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "apps")
        _, first, _ = worktree.prepare(self.repo, "first")
        cwd, second, err = worktree.prepare(os.path.join(first["path"], "apps"), "second")
        self.assertIsNone(err)
        path = os.path.join(self.repo, ".claude", "worktrees", "second")
        self.assertEqual((cwd, second["path"]), (os.path.join(path, "apps"), path))

    def test_a_copy_of_a_bare_repo_named_dot_git_stays_where_it_was(self):
        # <root>/.git is bare, <root>/main its copy: <root> has no working tree to put the new one beside
        root = os.path.join(self.tmp, "bare")
        os.makedirs(root)
        git(self.tmp, "clone", "-q", "--bare", self.repo, os.path.join(root, ".git"))
        main = os.path.join(root, "main")
        git(root, "worktree", "add", main, git(self.repo, "branch", "--show-current").strip())
        cwd, info, err = worktree.prepare(main, "bb")
        self.assertIsNone(err)
        self.assertEqual(info["path"], os.path.join(main, ".claude", "worktrees", "bb"))

    def test_removed_session_takes_its_worktree_but_never_loses_work(self):
        # 01.10: missing feature at the time: worktree cleanup on removal, done by hand until then
        _, info, _ = worktree.prepare(self.repo, "a-2")
        self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertFalse(os.path.exists(info["path"]))
        self.assertNotIn("task/a-2", git(self.repo, "branch"))
        # edits are not committed: leave the copy alone
        _, info, _ = worktree.prepare(self.repo, "a-3")
        with open(os.path.join(info["path"], "draft.txt"), "w") as f:
            f.write("uncommitted")
        ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn("uncommitted", why)
        self.assertTrue(os.path.exists(os.path.join(info["path"], "draft.txt")))
        # commits on the branch not merged anywhere: remove the copy, keep the branch
        _, info, _ = worktree.prepare(self.repo, "a-4")
        git(info["path"], "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "work")
        ok, why = worktree.remove(info)
        self.assertTrue(ok)
        self.assertIn("the branch task/a-4 kept", why)
        self.assertIn("task/a-4", git(self.repo, "branch"))

    def reachable(self, sha):
        """The commit is held by a ref of the repo (a branch, a remote branch, a tag), not by a copy's HEAD alone."""
        return bool(git(self.repo, "for-each-ref", "--contains", sha).strip())

    def test_a_commit_only_in_the_detached_head_of_a_copy_is_not_lost_on_removal(self):
        # the removal checked the status, not HEAD: a session that detached HEAD and committed lost the commit with the copy
        _, info, _ = worktree.prepare(self.repo, "dt-1")
        git(info["path"], "checkout", "-q", "--detach")
        git(info["path"], "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "only here")
        sha = git(info["path"], "rev-parse", "HEAD").strip()
        self.assertFalse(self.reachable(sha))
        ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn("is in no branch, remote or tag", why)
        self.assertTrue(os.path.isdir(info["path"]))   # the copy stays: HEAD of it is the only holder
        self.assertEqual(git(info["path"], "rev-parse", "HEAD").strip(), sha)
        # the same through the handed-in path (drop) — it keeps the copy as before
        self.assertFalse(worktree.drop(info)[0])
        # the owner (or the session) saves the commit on a branch: the copy goes, the commit stays
        git(info["path"], "branch", "saved", sha)
        ok, _ = worktree.remove(info)
        self.assertTrue(ok)
        self.assertFalse(os.path.exists(info["path"]))
        self.assertTrue(self.reachable(sha))

    def test_a_commit_of_a_detached_copy_that_a_ref_holds_does_not_keep_the_copy(self):
        main = git(self.repo, "branch", "--show-current").strip()
        # already in main (what a merged-and-cleaned copy looks like): nothing to keep, not kept for ever
        _, info, _ = worktree.prepare(self.repo, "dt-2")
        git(info["path"], "checkout", "-q", "--detach")
        git(info["path"], "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "to main")
        merged = git(info["path"], "rev-parse", "HEAD").strip()
        git(self.repo, "merge", "-q", "--ff-only", merged)
        self.assertIn(main, git(self.repo, "branch", "--contains", merged))
        self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertFalse(os.path.exists(info["path"]))
        self.assertTrue(self.reachable(merged))
        # in a branch of its own (not main), in a remote branch: the same
        for n, ref in ((3, "refs/heads/side"), (4, "refs/remotes/origin/side")):
            _, info, _ = worktree.prepare(self.repo, f"dt-{n}")
            git(info["path"], "checkout", "-q", "--detach")
            git(info["path"], "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty",
                "-m", f"held {n}")
            sha = git(info["path"], "rev-parse", "HEAD").strip()
            git(self.repo, "update-ref", ref, sha)
            ok, _ = worktree.remove(info)
            self.assertTrue(ok, ref)
            self.assertFalse(os.path.exists(info["path"]), ref)
            self.assertTrue(self.reachable(sha), ref)
            git(self.repo, "update-ref", "-d", ref)

    def test_a_detached_copy_at_a_commit_of_the_branch_is_removed(self):
        # the usual detach (checkout of the branch's commit, no new work) loses nothing: the branch holds the commit
        _, info, _ = worktree.prepare(self.repo, "dt-5")
        git(info["path"], "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "work")
        sha = git(info["path"], "rev-parse", "HEAD").strip()
        git(info["path"], "checkout", "-q", "--detach")
        ok, why = worktree.remove(info)
        self.assertTrue(ok)
        self.assertIn("kept", why)
        self.assertTrue(self.reachable(sha))
        self.assertFalse(os.path.exists(info["path"]))

    def test_a_slow_or_failed_look_at_the_commits_keeps_the_copy_for_a_later_try(self):
        # the look at HEAD is a git call like the status: a timeout or an error is "ask again", never a removal
        real = worktree._git

        def failing(how):
            def fake(cwd, *args, **kw):
                if args[:2] == ("rev-list", "HEAD"):
                    if how == "timeout":
                        raise subprocess.TimeoutExpired("git", 1)
                    return 128, "", "fatal: broken"
                return real(cwd, *args, **kw)
            return fake

        for how, text in (("timeout", "did not answer"), ("error", "could not check")):
            _, info, _ = worktree.prepare(self.repo, f"dt-6{how[0]}")
            with mock.patch.object(worktree, "_git", failing(how)):
                ok, why = worktree.remove(info)
            self.assertIsNone(ok, how)
            self.assertIn(text, why)
            self.assertTrue(os.path.isdir(info["path"]), how)
            self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))

    def test_a_copy_with_no_commit_yet_is_removed(self):
        # an unborn HEAD (an empty repo's copy) holds nothing to lose
        empty = os.path.join(self.tmp, "empty")
        git(self.tmp, "init", "-q", empty)
        _, info, _ = worktree.prepare(empty, "dt-7")
        if info is None or not os.path.isdir(info["path"]):
            self.skipTest("git makes no copy of an empty repo")
        self.assertIsNone(worktree._only_in_head(info["path"]))

    def test_only_compiled_bytecode_untracked_does_not_hold_the_copy(self):
        # 05.11: a copy with an untracked tools/__pycache__/ (a test run, no .gitignore entry) was never removed
        def untracked(name, files):
            _, info, _ = worktree.prepare(self.repo, name)
            for rel in files:
                full = os.path.join(info["path"], rel)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w") as f:
                    f.write("x")
            return info

        info = untracked("py-1", ["tools/__pycache__/x.cpython-312.pyc", "__pycache__/y.pyc"])
        self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertFalse(os.path.exists(info["path"]))
        for keep in (["tools/__pycache__/x.py"], ["notes.txt"], ["tools/__pycache__/x.pyc", "notes.txt"],
                     ["tools/__pycache__/sub/x.pyc"], ["tools/x.pyc"]):
            info = untracked("py-2", keep)
            ok, why = worktree.remove(info)
            self.assertFalse(ok, keep)
            self.assertIn("uncommitted", why)
            for rel in keep:
                self.assertTrue(os.path.exists(os.path.join(info["path"], rel)), keep)
            platforms.current.rmtree(info["path"])
            git(self.repo, "worktree", "prune")
            git(self.repo, "branch", "-D", "task/py-2")

    def test_a_link_among_the_bytecode_keeps_the_copy(self):
        # review of PR #458: os.walk does not enter a linked folder, so a link next to the .pyc files was counted as nothing
        _, info, _ = worktree.prepare(self.repo, "py-3")
        cache = os.path.join(info["path"], "tools", "__pycache__")
        os.makedirs(cache)
        with open(os.path.join(cache, "x.cpython-312.pyc"), "w") as f:
            f.write("x")
        if not winsafe.try_symlink(self.repo, os.path.join(info["path"], "tools", "outside"), target_is_directory=True):
            self.skipTest(winsafe.NO_LINKS)
        ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn("uncommitted", why)
        self.assertTrue(os.path.exists(os.path.join(cache, "x.cpython-312.pyc")))   # nothing was deleted
        platforms.current.rmtree(info["path"])
        git(self.repo, "worktree", "prune")
        git(self.repo, "branch", "-D", "task/py-3")

    def removed_copy_with_link(self, junction):
        # 2026-11-09: node_modules of a copy was a junction to the main checkout's; `git worktree remove` (2.33, Windows)
        # went through it and emptied the target, the owner's folder outside the copy
        with open(os.path.join(self.repo, ".gitignore"), "w") as f:
            f.write("ln" + chr(10))
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "ignore")
        _, info, _ = worktree.prepare(self.repo, "a-30")
        target = self.outside_folder()
        link = self.link_into(info["path"], target, junction)
        return info, target, link

    def assert_target_whole(self, target):
        self.assertTrue(os.path.isfile(os.path.join(target, "keep.txt")))
        self.assertTrue(os.path.isdir(os.path.join(target, "empty")))

    def test_a_junction_in_a_copy_is_cut_and_its_target_is_not_emptied(self):
        info, target, _ = self.removed_copy_with_link(junction=True)
        self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertFalse(os.path.exists(info["path"]))
        self.assert_target_whole(target)

    def test_a_symlink_in_a_copy_is_left_alone_and_its_target_is_not_emptied(self):
        # git and rmtree do not walk through a symlink: nothing to cut, the copy goes, the target stays
        info, target, _ = self.removed_copy_with_link(junction=False)
        self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertFalse(os.path.exists(info["path"]))
        self.assert_target_whole(target)

    def test_a_symlink_that_git_tracks_does_not_hold_the_copy(self):
        # review of the fix: cutting every link also cut a tracked symlink (mode 120000), and then `git worktree remove`
        # refused (" D ln") and the copy stayed for good
        if not can.symlink():
            self.skipTest(winsafe.NO_LINKS)
        git(self.repo, "config", "core.symlinks", "true")
        blob = subprocess.run(["git", "-C", self.repo, "hash-object", "-w", "--stdin"], input="f.txt",
                              check=True, capture_output=True, text=True).stdout.strip()
        git(self.repo, "update-index", "--add", "--cacheinfo", f"120000,{blob},ln")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "a tracked symlink")
        _, info, _ = worktree.prepare(self.repo, "a-31")
        if not os.path.islink(os.path.join(info["path"], "ln")):
            self.skipTest("git here does not check a symlink out as a link")
        self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertFalse(os.path.exists(info["path"]))

    def test_a_junction_that_cannot_be_cut_stops_the_removal_before_git(self):
        info, target, link = self.removed_copy_with_link(junction=True)
        with mock.patch.object(platforms.current, "cut_junctions", side_effect=OSError("denied")):
            ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn("junction", why)
        self.assertTrue(os.path.lexists(link))
        self.assert_target_whole(target)

    def test_a_mount_point_in_a_copy_is_not_cut(self):
        # a volume mounted into a folder is a junction to the API too: it is not ours to unmount
        info, target, link = self.removed_copy_with_link(junction=True)
        # like ntpath.ismount on Windows: a path with the \\?\ prefix is never a mount point except a drive root
        with mock.patch("os.path.ismount", side_effect=lambda p: not p.startswith("\\\\?\\") and os.path.basename(p) == "ln"):
            ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn("mount point", why)
        self.assertTrue(os.path.lexists(link))
        self.assert_target_whole(target)

    def test_a_half_made_copy_with_a_junction_is_dropped_without_emptying_its_target(self):
        info, target, _ = self.removed_copy_with_link(junction=True)
        self.assertTrue(worktree._drop_half(self.repo, info["path"]))
        self.assertFalse(os.path.exists(info["path"]))
        self.assert_target_whole(target)

    def test_a_worktree_with_paths_over_260_chars_is_removed_too(self):
        deep = os.path.join(self.repo, *["node_modules_package_folder"] * 10)
        os.makedirs(platforms.current.long_path(deep))
        with open(platforms.current.long_path(os.path.join(deep, "index.js")), "w") as f:
            f.write("x\n")
        git(self.repo, "-c", "core.longpaths=true", "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "deep")
        _, info, err = worktree.prepare(self.repo, "a-5")
        self.assertIsNone(err)
        self.assertGreater(len(os.path.join(info["path"], os.path.relpath(deep, self.repo), "index.js")), 260)
        self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertFalse(os.path.exists(info["path"]))
        self.assertNotIn("a-5", git(self.repo, "worktree", "list"))

    def test_a_copy_git_says_it_removed_but_left_is_not_reported_removed(self):
        # git answers 0 and leaves the folder; if the core can't finish it either, the report says so
        _, info, _ = worktree.prepare(self.repo, "a-32")
        real = worktree._git

        def leaves_a_file(cwd, *a, **kw):
            if a[:2] == ("worktree", "remove") and "-f" not in a:   # -f -f: drop the entry of an already removed copy
                code = real(cwd, "worktree", "remove", "-f", "-f", info["path"], **kw)[0]
                os.makedirs(info["path"])
                with open(os.path.join(info["path"], "locked.bin"), "w") as f:
                    f.write("x")
                return code, "", ""
            return real(cwd, *a, **kw)
        with mock.patch.object(worktree, "_git", leaves_a_file), \
                mock.patch.object(platforms.current, "rmtree", return_value=True):
            ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn(f"did not remove {info['path']} completely", why)
        self.assertTrue(os.path.exists(os.path.join(info["path"], "locked.bin")))

    def test_a_copy_git_says_it_removed_but_left_as_an_empty_shell_is_finished(self):
        # git answers 0 and leaves folders without files: the core erases the shell, the copy is reported removed
        _, info, _ = worktree.prepare(self.repo, "a-33")
        real = worktree._git

        def leaves_a_shell(cwd, *a, **kw):
            if a[:2] == ("worktree", "remove") and "-f" not in a:
                code = real(cwd, "worktree", "remove", "-f", "-f", info["path"], **kw)[0]
                os.makedirs(os.path.join(info["path"], "sub"))
                return code, "", ""
            return real(cwd, *a, **kw)
        with mock.patch.object(worktree, "_git", leaves_a_shell):
            ok, why = worktree.remove(info)
        self.assertTrue(ok, why)
        self.assertFalse(os.path.lexists(info["path"]))
        self.assertNotIn("a-33", git(self.repo, "worktree", "list"))

    def test_only_the_remove_call_runs_git_in_english(self):
        # LC_ALL=C only where the core parses a git refusal by its text: git hooks (worktree add) would inherit it too
        envs = []
        real = platforms.current.run
        env = {k: v for k, v in os.environ.items() if k != "LC_ALL"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(platforms.current, "run",
                               side_effect=lambda a, t, **k: envs.append((a, k["env"].get("LC_ALL"))) or real(a, t, **k)):
            _, info, _ = worktree.prepare(self.repo, "a-8")
            worktree.remove(info)
        self.assertEqual({a[a.index("-C") + 2:a.index("-C") + 4] == ["worktree", "remove"] for a, lc in envs
                          if lc == "C"}, {True})
        self.assertTrue(any(a[a.index("-C") + 2:a.index("-C") + 4] == ["worktree", "add"] and lc is None
                            for a, lc in envs))

    def test_a_locked_copy_is_left_to_git(self):
        _, info, _ = worktree.prepare(self.repo, "a-7")
        git(self.repo, "worktree", "unlock", info["path"])   # the hub's own lock gives way to the person's
        git(self.repo, "worktree", "lock", info["path"])
        ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn("locked", why)
        self.assertTrue(os.path.isdir(info["path"]))

    def test_a_copy_is_locked_in_git_so_an_outside_cleanup_leaves_it_and_the_hubs_own_takes_it(self):
        # a handed-in executor sleeps with its process standing in the copy; `git worktree prune` or a project's own
        # tidying of merged copies sees a clean, detached-looking copy and would take it from under the process
        _, info, _ = worktree.prepare(self.repo, "a-8")
        self.assertIn("locked hub session a-8", worktree._registered(self.repo, info["path"]))
        r = subprocess.run(["git", "-C", self.repo, "worktree", "remove", info["path"]], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertTrue(os.path.isdir(info["path"]))
        platforms.current.rmtree(info["path"])                      # the folder taken past git: the record survives prune
        git(self.repo, "worktree", "prune")
        self.assertIn(os.path.realpath(info["path"]), listed(self.repo))
        self.assertEqual(worktree.remove(info)[0], True)            # the hub's own cleanup of the gone session takes it
        self.assertNotIn(os.path.realpath(info["path"]), listed(self.repo))
        _, info, _ = worktree.prepare(self.repo, "a-9")              # a copy in place: the hub's lock goes, then the copy
        self.assertEqual(worktree.remove(info)[0], True)
        self.assertFalse(os.path.exists(info["path"]))

    def test_the_hubs_lock_comes_off_with_a_git_that_does_not_list_locks(self):
        # git before 2.31 (Ubuntu 20.04, Debian 11) prints no `locked` line in `worktree list --porcelain`: the hub's
        # cleanup of a gone session found no lock of its own and git refused to remove the locked copy
        _, info, _ = worktree.prepare(self.repo, "a-13")
        with old_git():
            ok, why = worktree.remove(info)
        self.assertTrue(ok, why)
        self.assertFalse(os.path.exists(info["path"]))

    def test_a_lock_git_does_not_answer_in_time_does_not_fail_the_prepared_copy(self):
        # the lock is a signal to outside tools, best effort: a timeout of its git call must not leave a copy and a
        # branch without a session (it is outside the cleanup of a half copy)
        real = worktree._git

        def slow(cwd, *args, **kw):
            if args[:2] == ("worktree", "lock"):
                raise subprocess.TimeoutExpired("git", 30)
            return real(cwd, *args, **kw)
        with mock.patch.object(worktree, "_git", slow):
            cwd, info, err = worktree.prepare(self.repo, "a-12")
        self.assertIsNone(err)
        self.assertTrue(cwd and os.path.isdir(info["path"]))

    def test_a_kept_copy_of_a_gone_session_carries_no_lock_and_someone_elses_lock_is_left(self):
        _, info, _ = worktree.prepare(self.repo, "a-10")
        with open(os.path.join(info["path"], "draft.txt"), "w") as f:
            f.write("uncommitted")
        ok, why = worktree.remove(info)                             # kept for its work — but no longer "in use" by a session
        self.assertFalse(ok)
        self.assertIn("uncommitted", why)
        self.assertFalse([x for x in worktree._registered(self.repo, info["path"]) if x.startswith("locked")])
        _, info, _ = worktree.prepare(self.repo, "a-11")             # a person's own lock, their reason: not the hub's to take
        git(self.repo, "worktree", "unlock", info["path"])
        git(self.repo, "worktree", "lock", "--reason", "keep: reviewing", info["path"])
        ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn("locked", why)
        self.assertIn("locked keep: reviewing", worktree._registered(self.repo, info["path"]))

    def test_when_git_cannot_remove_the_copy_the_core_does(self):
        _, info, _ = worktree.prepare(self.repo, "a-6")
        real = worktree._git

        def fail_remove(cwd, *a, **kw):
            if a[:2] == ("worktree", "remove") and "-f" not in a:   # -f -f: drop the entry of an already removed copy
                return 1, "", "error: cannot remove: Filename too long"
            return real(cwd, *a, **kw)
        with mock.patch.object(worktree, "_git", fail_remove):
            self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertFalse(os.path.exists(info["path"]))
        self.assertNotIn("a-6", git(self.repo, "worktree", "list"))

    def test_a_big_copy_that_git_cannot_remove_in_time_is_cleaned_by_the_core(self):
        # git worktree remove of a big copy (node_modules, Windows) ran out of time: the process was killed, the
        # copy is half-deleted and has no .git (prunable), so the next cleanup would not recognise it; the core
        # finishes the job itself
        _, info, _ = worktree.prepare(self.repo, "a-9")
        real = worktree._git
        seen = {}

        def dies_midway(cwd, *a, **kw):
            if a[:2] == ("worktree", "remove") and "-f" not in a:   # -f -f: drop the entry of an already removed copy
                seen["timeout"] = kw.get("timeout", 30)
                os.remove(os.path.join(info["path"], ".git"))
                raise subprocess.TimeoutExpired(["git", *a], seen["timeout"])
            return real(cwd, *a, **kw)
        with mock.patch.object(worktree, "_git", dies_midway):
            self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertGreaterEqual(seen["timeout"], 300)
        self.assertFalse(os.path.exists(info["path"]))
        self.assertNotIn("a-9", git(self.repo, "worktree", "list"))
        self.assertNotIn("task/a-9", git(self.repo, "branch"))

    def test_a_failed_remove_that_already_took_the_git_link_is_cleaned_too(self):
        _, info, _ = worktree.prepare(self.repo, "a-10")
        real = worktree._git

        def fails_midway(cwd, *a, **kw):
            if a[:2] == ("worktree", "remove") and "-f" not in a:   # -f -f: drop the entry of an already removed copy
                os.remove(os.path.join(info["path"], ".git"))
                return 1, "", "error: failed to delete: Directory not empty"
            return real(cwd, *a, **kw)
        with mock.patch.object(worktree, "_git", fails_midway):
            self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertFalse(os.path.exists(info["path"]))
        self.assertNotIn("a-10", git(self.repo, "worktree", "list"))

    def test_a_timeout_before_git_touched_anything_still_ends_with_the_copy_removed(self):
        # git was killed before doing anything; the copy was checked clean above, so the core removes it rather than
        # leaving it hanging
        _, info, _ = worktree.prepare(self.repo, "a-11")
        real = worktree._git

        def times_out(cwd, *a, **kw):
            if a[:2] == ("worktree", "remove") and "-f" not in a:   # -f -f: drop the entry of an already removed copy
                raise subprocess.TimeoutExpired(["git", *a], 600)
            return real(cwd, *a, **kw)
        with mock.patch.object(worktree, "_git", times_out):
            ok, why = worktree.remove(info)
        self.assertTrue(ok, why)
        self.assertFalse(os.path.exists(info["path"]))

    def test_a_status_that_does_not_answer_in_time_is_asked_again_later_and_the_copy_goes(self):
        # a cold git status of a fresh copy takes seconds, under load more than 30: the timeout went up as an error,
        # the cleanup recorded "did not work" and the copy stayed on disk for good. Now the status gets the copy's time
        # (COPY_TIMEOUT) and a timeout is "ask again later" (None), as with a locked shell
        _, info, _ = worktree.prepare(self.repo, "a-11s")
        real = worktree._git
        seen = []

        def slow_status(cwd, *a, **kw):
            if a[:1] == ("status",):
                seen.append(kw.get("timeout", 30))
                self.assertTrue(kw.get("group"))   # a timeout must stop git's children, not only git
                if len(seen) == 1:
                    raise subprocess.TimeoutExpired(["git", *a], seen[-1])
            return real(cwd, *a, **kw)
        with mock.patch.object(worktree, "_git", slow_status):
            ok, why = worktree.remove(info)
            self.assertIsNone(ok, why)
            self.assertIn("status", why)
            self.assertTrue(os.path.isdir(info["path"]))   # nothing touched: the next try finds the copy as it was
            self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertEqual(seen, [worktree.COPY_TIMEOUT] * 2)
        self.assertFalse(os.path.exists(info["path"]))
        self.assertNotIn("task/a-11s", git(self.repo, "branch"))

    def test_a_copy_without_its_git_link_is_left_with_the_reason(self):
        # .git is gone (the cleanup was killed mid worktree remove, or the session removed it): the folder does not
        # show whose work it is, so do not erase it; tell the hub where it is
        self.commit_file()
        _, info, _ = worktree.prepare(self.repo, "a-12")
        os.remove(os.path.join(info["path"], ".git"))
        ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn(f"{info['path']} has no .git", why)
        self.assertTrue(os.path.isdir(info["path"]))
        self.assertIn(os.path.realpath(info["path"]), listed(self.repo))
        self.assertIn("task/a-12", git(self.repo, "branch"))

    def test_an_empty_leftover_of_a_removed_copy_is_erased_without_a_report(self):
        # the folder stayed with no .git and no file in it: completely empty, or with empty subfolders only (git took
        # the files); every one of them cost the hub a "copy left" message and a manual delete. Nothing to lose: erase
        # it and its record, the branch goes by the usual rule
        for name, subdirs in (("a-17", ()), ("a-18", ("node_modules/x/y", "dist"))):
            _, info, _ = worktree.prepare(self.repo, name)
            os.remove(os.path.join(info["path"], ".git"))
            for d in subdirs:
                os.makedirs(os.path.join(info["path"], *d.split("/")))
            self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"), name)
            self.assertFalse(os.path.exists(info["path"]), name)
            self.assertNotIn(os.path.realpath(info["path"]), listed(self.repo), name)
            self.assertNotIn(f"task/{name}", git(self.repo, "branch"), name)

    def test_a_leftover_with_a_single_file_is_still_kept(self):
        self.commit_file()
        _, info, _ = worktree.prepare(self.repo, "a-19")
        os.remove(os.path.join(info["path"], ".git"))
        os.remove(os.path.join(info["path"], "a.txt"))
        os.makedirs(os.path.join(info["path"], "sub", "deeper"))
        with open(os.path.join(info["path"], "sub", "deeper", "note.txt"), "w") as f:
            f.write("x")
        ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn("has no .git", why)
        self.assertTrue(os.path.exists(os.path.join(info["path"], "sub", "deeper", "note.txt")))

    def locked_root(self, root):
        """The folder `root` refuses to go (WinError 5: a program stands in it) while everything else is erased as usual."""
        real = platforms.current.rmdir

        def rmdir(path):
            if os.path.realpath(path) == os.path.realpath(root):
                raise PermissionError(13, "Permission denied", path)
            return real(path)
        return mock.patch.object(platforms.current, "rmdir", rmdir)

    def test_an_empty_shell_whose_root_cannot_go_yet_is_pending_not_kept_for_good(self):
        # the owner's colleague, Windows: a program with its cwd in the root of a deleted executor's copy; git took the files
        # and the root answers "Permission denied". The shell holds nothing: not "check the work yourselves", but "later"
        info = self.leftover("a-21")
        with self.locked_root(info["path"]):
            ok, why = worktree.remove(info)
        self.assertIsNone(ok, why)
        self.assertIn("Permission denied", why)
        self.assertNotIn("has no .git", why)
        self.assertTrue(os.path.isdir(info["path"]))
        self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))   # the program is gone
        self.assertFalse(os.path.exists(info["path"]))
        self.assertNotIn(os.path.realpath(info["path"]), listed(self.repo))
        self.assertNotIn("task/a-21", git(self.repo, "branch"))

    def test_a_shell_with_a_file_is_not_pending_even_when_the_root_is_locked(self):
        info = self.leftover("a-22")
        with open(os.path.join(info["path"], "note.txt"), "w") as f:
            f.write("x")
        with self.locked_root(info["path"]):
            ok, why = worktree.remove(info)
        self.assertIs(ok, False)
        self.assertIn("has no .git", why)

    def test_git_that_took_the_files_but_not_the_root_is_pending_with_the_whole_reason(self):
        # the same on the first pass: `git worktree remove` erased the files, then died on the root. The reason was cut to 200
        # characters (the path twice), and nobody ever tried again
        _, info, _ = worktree.prepare(self.repo, "a-23")
        real, path = worktree._git, info["path"]
        said = f"fatal: failed to delete '{path}': Permission denied " + "x" * 300

        def dies_on_the_root(cwd, *a, **kw):
            if a[:2] == ("worktree", "remove") and "-f" not in a:
                for name in os.listdir(path):
                    full = os.path.join(path, name)
                    platforms.current.rmtree(full) if os.path.isdir(full) else os.remove(full)
                return 128, "", said
            return real(cwd, *a, **kw)
        with mock.patch.object(worktree, "_git", dies_on_the_root), self.locked_root(path), \
                mock.patch.object(platforms.current, "rmtree", lambda p: True):
            ok, why = worktree.remove(info)
        self.assertIsNone(ok, why)
        self.assertIn(said, why)
        self.assertIn("Permission denied", why.replace(said, ""))   # and what the folder itself answered
        self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertFalse(os.path.exists(path))
        self.assertNotIn(os.path.realpath(path), listed(self.repo))

    def link_into(self, folder, target, junction=False):
        """A link (or a Windows junction) `folder`/ln to `target`; skips the test where the OS or the user can't make one."""
        link = os.path.join(folder, "ln")
        if junction:
            if os.name != "nt":
                self.skipTest("junctions are Windows only")
            made = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True).returncode == 0
            if not made:
                self.skipTest("can't make a junction here")
            return link
        try:
            os.symlink(target, link, target_is_directory=True)
        except (OSError, NotImplementedError):   # Windows without the right to symlinks (WinError 1314)
            self.skipTest("can't make a symlink here")
        return link

    def leftover(self, name):
        _, info, _ = worktree.prepare(self.repo, name)
        os.remove(os.path.join(info["path"], ".git"))
        return info

    def outside_folder(self):
        """A folder outside the copy with an empty subfolder and a file: what a link in a leftover points at."""
        target = os.path.join(self.tmp, "elsewhere")
        os.makedirs(os.path.join(target, "empty"))
        with open(os.path.join(target, "keep.txt"), "w") as f:
            f.write("x")
        return target

    def link_in_leftover(self, junction):
        info = self.leftover("a-20")
        target = self.outside_folder()
        os.makedirs(os.path.join(info["path"], "dist"))
        link = self.link_into(os.path.join(info["path"], "dist"), target, junction)
        ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn("has no .git", why)
        self.assertTrue(os.path.lexists(link))
        self.assertTrue(os.path.exists(os.path.join(target, "keep.txt")))
        self.assertTrue(os.path.isdir(os.path.join(target, "empty")))   # a walk that follows the link would erase it

    def test_a_symlink_in_an_empty_leftover_is_content_and_its_target_is_not_touched(self):
        self.link_in_leftover(junction=False)

    def test_a_junction_in_an_empty_leftover_is_content_and_its_target_is_not_touched(self):
        self.link_in_leftover(junction=True)

    def leftover_that_is_a_link(self, junction):
        info = self.leftover("a-22")
        target = self.outside_folder()
        platforms.current.rmtree(info["path"])
        holder = os.path.join(self.tmp, "holder")
        os.makedirs(holder)
        link = self.link_into(holder, target, junction)
        ok, why = worktree.remove(dict(info, path=link))
        self.assertFalse(ok)
        self.assertTrue(os.path.lexists(link))
        self.assertTrue(os.path.isdir(os.path.join(target, "empty")))

    def test_a_leftover_that_is_a_symlink_is_not_touched(self):
        self.leftover_that_is_a_link(junction=False)

    def test_a_leftover_that_is_a_junction_is_not_touched(self):
        self.leftover_that_is_a_link(junction=True)

    def test_a_mount_point_in_an_empty_leftover_is_content(self):
        info = self.leftover("a-24")
        mount = os.path.join(info["path"], "mnt")
        os.makedirs(mount)
        # like ntpath.ismount on Windows: a path with the \\?\ prefix is never a mount point except a drive root
        with mock.patch("os.path.ismount", side_effect=lambda p: not p.startswith("\\\\?\\") and os.path.basename(p) == "mnt"):
            ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertTrue(os.path.isdir(mount))

    def test_empty_folders_next_to_a_file_may_go_but_the_file_stays(self):
        # the walk erases what it can before it meets the file: the empty `dist` goes, `src` with the file stays whole
        info = self.leftover("a-26")
        os.makedirs(os.path.join(info["path"], "dist"))
        os.makedirs(os.path.join(info["path"], "src", "empty"))
        keep = os.path.join(info["path"], "src", "keep.txt")
        with open(keep, "w") as f:
            f.write("x")
        ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn("has no .git", why)
        self.assertTrue(os.path.exists(keep))

    def test_an_empty_read_only_folder_is_erased(self):
        # Windows: rmdir refuses (WinError 5) on a folder with the read-only attribute; the old path cleared it and retried
        if os.name != "nt":
            self.skipTest("the read-only attribute blocks rmdir on Windows only")
        info = self.leftover("a-27")
        ro = os.path.join(info["path"], "dist", "ro")
        os.makedirs(ro)
        os.chmod(ro, stat.S_IREAD)
        self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        self.assertFalse(os.path.exists(info["path"]))

    def test_a_file_that_appears_while_erasing_is_not_lost(self):
        # no look-through first and rmtree after: every folder is removed with rmdir, which refuses by itself on a
        # folder that got a file in the meantime
        info = self.leftover("a-25")
        os.makedirs(os.path.join(info["path"], "sub"))
        late = os.path.join(info["path"], "late.txt")
        real = os.rmdir

        def rmdir(p, *a, **kw):
            if not os.path.exists(late):
                with open(late, "w") as f:
                    f.write("x")
            return real(p, *a, **kw)
        with mock.patch("os.rmdir", rmdir):
            ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertTrue(os.path.exists(late))

    def commit_file(self):
        with open(os.path.join(self.repo, "a.txt"), "w") as f:
            f.write("a\n")
        git(self.repo, "add", "a.txt")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "a")

    def test_a_copy_without_its_git_link_keeps_deletions_and_ignored_files(self):
        # only deleted files: that is how both a half-removed copy and the work of a session that removed .git look;
        # do not guess
        self.commit_file()
        with open(os.path.join(self.repo, ".gitignore"), "w") as f:
            f.write(".env\n")
        git(self.repo, "add", ".gitignore")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "ignore")
        _, info, _ = worktree.prepare(self.repo, "a-13")
        os.remove(os.path.join(info["path"], "a.txt"))
        with open(os.path.join(info["path"], ".env"), "w") as f:
            f.write("KEY=x\n")
        os.remove(os.path.join(info["path"], ".git"))
        self.assertFalse(worktree.remove(info)[0])
        self.assertTrue(os.path.exists(os.path.join(info["path"], ".env")))

    def test_a_copy_whose_git_link_was_taken_otherwise_keeps_its_edits(self):
        self.commit_file()
        _, info, _ = worktree.prepare(self.repo, "a-14")
        with open(os.path.join(info["path"], "a.txt"), "w") as f:
            f.write("edit\n")
        os.remove(os.path.join(info["path"], ".git"))
        ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn("has no .git", why)
        with open(os.path.join(info["path"], "a.txt")) as f:
            self.assertEqual(f.read(), "edit\n")

    def test_finishing_one_copy_does_not_drop_the_record_of_another_leftover(self):
        # finishing one copy drops only its own entry: `worktree prune` would drop the entry of a neighbouring
        # abandoned one too
        _, first, _ = worktree.prepare(self.repo, "a-15")
        _, second, _ = worktree.prepare(self.repo, "a-16")
        os.remove(os.path.join(second["path"], ".git"))
        real = worktree._git

        def dies_midway(cwd, *a, **kw):
            if a[:2] == ("worktree", "remove") and "-f" not in a:   # -f -f: drop the entry of an already removed copy
                os.remove(os.path.join(first["path"], ".git"))
                raise subprocess.TimeoutExpired(["git", *a], 600)
            return real(cwd, *a, **kw)
        with mock.patch.object(worktree, "_git", dies_midway):
            self.assertEqual(worktree.remove(first), (True, "the working copy and the branch were removed"))
        copies = listed(self.repo)
        self.assertNotIn(os.path.realpath(first["path"]), copies)
        self.assertIn(os.path.realpath(second["path"]), copies)
        self.assertTrue(os.path.isdir(second["path"]))

    def test_a_copy_whose_folder_was_deleted_by_hand_loses_its_record_and_its_branch_too(self):
        # the folder is gone, git still lists the copy and holds its branch: the same cleanup as for a copy that is there
        _, info, _ = worktree.prepare(self.repo, "gone-1")
        _, keep, _ = worktree.prepare(self.repo, "gone-2")
        platforms.current.rmtree(info["path"])
        self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))
        copies = listed(self.repo)   # on Windows git prints C:/..., the records hold C:\...
        self.assertNotIn(os.path.realpath(info["path"]), copies)
        self.assertNotIn("task/gone-1", git(self.repo, "branch"))
        self.assertIn(os.path.realpath(keep["path"]), copies)   # only this record: the other copy stays
        # commits merged nowhere: the record goes, the branch stays
        _, info, _ = worktree.prepare(self.repo, "gone-3")
        self.commit(info["path"], "work")
        platforms.current.rmtree(info["path"])
        ok, why = worktree.remove(info)
        self.assertTrue(ok)
        self.assertIn("the branch task/gone-3 kept", why)
        self.assertNotIn(os.path.realpath(info["path"]), listed(self.repo))
        self.assertIn("task/gone-3", git(self.repo, "branch"))
        # a repeated call: the record is gone already, nothing to clean and no false "kept"
        self.assertEqual(worktree.remove(info), (True, "the working copy is already gone"))
        # nothing to clean: no repo or no path in the details
        self.assertEqual(worktree.remove({"path": info["path"], "repo": None, "branch": "task/x"})[0], True)

    def test_a_record_git_cannot_drop_is_not_reported_as_already_gone(self):
        _, info, _ = worktree.prepare(self.repo, "gone-4")
        platforms.current.rmtree(info["path"])
        real = worktree._git

        def refuse(cwd, *args, **kw):
            if args[:2] == ("worktree", "remove"):
                return 128, "", "fatal: Unable to create index.lock"
            return real(cwd, *args, **kw)
        with mock.patch.object(worktree, "_git", refuse):
            ok, why = worktree.remove(info)
        self.assertFalse(ok)
        self.assertIn("index.lock", why)
        self.assertIn(os.path.realpath(info["path"]), listed(self.repo))   # the next run tries again
        self.assertEqual(worktree.remove(info), (True, "the working copy and the branch were removed"))

    def test_a_missing_folder_that_a_live_session_of_another_hub_holds_is_left_alone(self):
        _, info, _ = worktree.prepare(self.repo, "gone-5")
        platforms.current.rmtree(info["path"])
        ok, why = worktree.remove(info, owner={"state": self.tmp}, foreign=lambda path: "hub-b")
        self.assertFalse(ok)
        self.assertIn("hub-b", why)
        self.assertIn(os.path.realpath(info["path"]), listed(self.repo))

    def test_a_folder_that_is_not_a_listed_worktree_is_never_taken(self):
        # no .git, and git does not know it: a foreign folder in .claude/worktrees, leave it alone
        stray = os.path.join(self.repo, ".claude", "worktrees", "stray")
        os.makedirs(stray)
        with open(os.path.join(stray, "keep.txt"), "w") as f:
            f.write("x")
        ok, _ = worktree.remove({"path": stray, "repo": self.repo, "branch": "task/stray"})
        self.assertFalse(ok)
        self.assertTrue(os.path.exists(os.path.join(stray, "keep.txt")))

    def commit(self, cwd, msg):
        git(cwd, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", msg)

    def on_other_branch(self):
        """The main copy is on its own branch feature/other (+1 commit) -> the name of the main branch."""
        main = git(self.repo, "branch", "--show-current").strip()
        git(self.repo, "switch", "-q", "-c", "feature/other")
        self.commit(self.repo, "other")
        return main

    def with_origin(self, main):
        """origin is a bare clone of the repo; a second clone pushes one more commit to its main branch -> its sha."""
        origin, other = os.path.join(self.tmp, "origin.git"), os.path.join(self.tmp, "other")
        git(self.tmp, "clone", "-q", "--bare", self.repo, origin)
        git(origin, "symbolic-ref", "HEAD", f"refs/heads/{main}")   # like a real origin: HEAD is the main branch
        git(self.repo, "remote", "add", "origin", origin)
        git(self.tmp, "clone", "-q", "-b", main, origin, other)
        self.commit(other, "pushed")
        git(other, "push", "-q", "origin", main)
        git(self.repo, "fetch", "-q", "origin")
        return git(other, "rev-parse", "HEAD")

    def test_by_default_the_executor_branches_off_the_head_of_the_main_copy(self):
        # the session is deliberately on its own branch (an epic, a long migration): executors branch from it (PR #283, review)
        self.on_other_branch()
        cwd, info, err = worktree.prepare(self.repo, "a-18")
        self.assertIsNone(err)
        self.assertEqual(git(cwd, "rev-parse", "HEAD"), git(self.repo, "rev-parse", "feature/other"))
        self.assertNotIn("from_main", info)

    def test_from_main_starts_from_main_even_when_the_main_copy_is_on_another_branch(self):
        # 25.10: the main copy stood on a foreign branch, the executor branched from it, and "ff into main" bypassed main
        main = self.on_other_branch()
        cwd, info, err = worktree.prepare(self.repo, "a-19", from_main=True)
        self.assertIsNone(err)
        self.assertEqual(git(cwd, "rev-parse", "HEAD"), git(self.repo, "rev-parse", main))
        self.assertTrue(info["from_main"])
        self.assertEqual(git(self.repo, "branch", "--show-current").strip(), "feature/other")   # the main copy is left alone

    def test_from_main_takes_origin_when_the_local_main_is_strictly_behind(self):
        main = self.on_other_branch()
        pushed = self.with_origin(main)
        cwd, _, err = worktree.prepare(self.repo, "a-21", from_main=True)
        self.assertIsNone(err)
        self.assertEqual(git(cwd, "rev-parse", "HEAD"), pushed)
        self.assertNotEqual(git(self.repo, "rev-parse", main), pushed)   # the local main is untouched

    def test_from_main_fetches_origin_first_and_says_when_it_could_not(self):
        # 11-11: origin was read as git saw it at the last fetch, and briefs carried a manual `git fetch`
        main = self.on_other_branch()
        origin, other = os.path.join(self.tmp, "origin.git"), os.path.join(self.tmp, "other")
        git(self.tmp, "clone", "-q", "--bare", self.repo, origin)
        git(origin, "symbolic-ref", "HEAD", f"refs/heads/{main}")
        git(self.repo, "remote", "add", "origin", origin)
        git(self.repo, "fetch", "-q", "origin")
        git(self.repo, "remote", "set-head", "origin", main)
        git(self.tmp, "clone", "-q", "-b", main, origin, other)
        self.commit(other, "pushed after the last fetch")
        git(other, "push", "-q", "origin", main)
        pushed = git(other, "rev-parse", "HEAD")
        cwd, info, err = worktree.prepare(self.repo, "a-24", from_main=True)
        self.assertIsNone(err)
        self.assertEqual(git(cwd, "rev-parse", "HEAD"), pushed)
        self.assertNotIn("fetch", info)   # a note for the answer only; it is not kept in the record
        self.assertEqual([c for c in info["checks"] if not c[1]], [])
        git(self.repo, "remote", "set-url", "origin", os.path.join(self.tmp, "gone.git"))   # no network: as before, with a note
        cwd, info, err = worktree.prepare(self.repo, "a-25", from_main=True)
        self.assertIsNone(err)
        self.assertEqual(git(cwd, "rev-parse", "HEAD"), pushed)
        self.assertEqual([c[0][:22] for c in info["checks"] if not c[1]], ["origin was not fetched"])

    def test_from_main_keeps_unpushed_commits_of_the_local_main(self):
        main = self.on_other_branch()
        self.with_origin(main)
        git(self.repo, "switch", "-q", main)
        self.commit(self.repo, "unpushed")                    # local main and origin diverged: our commits are kept
        local = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "switch", "-q", "feature/other")
        cwd, _, err = worktree.prepare(self.repo, "a-22", from_main=True)
        self.assertIsNone(err)
        self.assertEqual(git(cwd, "rev-parse", "HEAD"), local)
        git(self.repo, "switch", "-q", main)                  # and merely ahead of origin: also ours
        git(self.repo, "reset", "-q", "--hard", f"origin/{main}")
        self.commit(self.repo, "ahead")
        ahead = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "switch", "-q", "feature/other")
        cwd, _, err = worktree.prepare(self.repo, "a-23", from_main=True)
        self.assertIsNone(err)
        self.assertEqual(git(cwd, "rev-parse", "HEAD"), ahead)

    def test_without_a_main_branch_from_main_starts_from_head_as_before(self):
        git(self.repo, "branch", "-m", "trunk")
        self.commit(self.repo, "more")
        cwd, _, err = worktree.prepare(self.repo, "a-20", from_main=True)
        self.assertIsNone(err)
        self.assertEqual(git(cwd, "rev-parse", "HEAD"), git(self.repo, "rev-parse", "HEAD"))

    def unborn_with_origin(self, name, head=True, branch="main"):
        """A repo made by `git init` with no commit whose origin has commits (the origin is fetched by hand, so origin/HEAD
        exists only with head) -> (the repo, the origin's tip)."""
        origin, other = os.path.join(self.tmp, f"{name}-origin.git"), os.path.join(self.tmp, f"{name}-other")
        git(self.tmp, "init", "-q", "--bare", "-b", branch, origin)
        git(self.tmp, "clone", "-q", origin, other)
        git(other, "switch", "-q", "-C", branch)
        self.commit(other, "pushed")
        git(other, "push", "-q", "origin", branch)
        repo = os.path.join(self.tmp, name)
        git(self.tmp, "init", "-q", "-b", "work", repo)
        git(repo, "remote", "add", "origin", origin)
        git(repo, "fetch", "-q", "origin")
        if head:
            git(repo, "remote", "set-head", "origin", branch)
        return repo, git(other, "rev-parse", "HEAD").strip()

    def test_a_repo_with_no_commit_yet_starts_the_copy_from_origins_main(self):
        # icons8/hub#83: `git init` + `remote add` + `fetch`: HEAD is unborn, and a branch made without a start point
        # was an empty orphan one (an older git refused: invalid reference: HEAD)
        repo, tip = self.unborn_with_origin("fresh")
        cwd, info, err = worktree.prepare(repo, "a-83")
        self.assertIsNone(err)
        self.assertEqual(git(cwd, "rev-parse", "HEAD").strip(), tip)

    def test_a_repo_with_no_commit_yet_and_no_origin_head_takes_origin_main_then_master(self):
        # a plain `git remote add` + `git fetch` does not set origin/HEAD
        repo, tip = self.unborn_with_origin("nohead", head=False)
        cwd, _, err = worktree.prepare(repo, "a-84")
        self.assertIsNone(err)
        self.assertEqual(git(cwd, "rev-parse", "HEAD").strip(), tip)
        repo, tip = self.unborn_with_origin("old", head=False, branch="master")
        cwd, _, err = worktree.prepare(repo, "a-85")
        self.assertIsNone(err)
        self.assertEqual(git(cwd, "rev-parse", "HEAD").strip(), tip)

    def test_a_repo_with_no_commit_anywhere_has_no_start_as_before(self):
        repo = os.path.join(self.tmp, "empty")
        git(self.tmp, "init", "-q", repo)
        self.assertIsNone(worktree._start(repo))
        self.assertIsNone(worktree._start(repo, from_main=True))
        git(repo, "remote", "add", "origin", os.path.join(self.tmp, "nowhere.git"))   # a remote that has nothing
        self.assertIsNone(worktree._start(repo))

    def test_restore_of_a_copy_in_a_repo_with_no_commit_yet_starts_from_origins_main_too(self):
        repo, tip = self.unborn_with_origin("again")
        cwd, info, err = worktree.prepare(repo, "a-86")
        self.assertIsNone(err)
        git(repo, "worktree", "remove", "-f", "-f", cwd)
        git(repo, "branch", "-D", info["branch"])
        ok, said = worktree.restore(info)
        self.assertTrue(ok, said)
        self.assertEqual(git(info["path"], "rev-parse", "HEAD").strip(), tip)

    def test_not_a_git_repo_means_same_folder(self):
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(plain)
        self.assertEqual(worktree.prepare(plain, "x-2"), (None, None, None))

    def test_broken_worktree_is_an_error_not_a_shared_copy(self):
        os.makedirs(os.path.join(self.repo, ".claude", "worktrees", "devops-2"))  # a foreign folder is in the way
        with open(os.path.join(self.repo, ".claude", "worktrees", "devops-2", "x"), "w") as f:
            f.write("x")
        cwd, info, err = worktree.prepare(self.repo, "devops-2")
        self.assertIsNone(cwd)
        self.assertTrue(err)


class RestoreHeavy(unittest.TestCase):
    """hosts/worktree.restore on a big repo: `git worktree add` is killed by its timeout in the middle of the checkout and
    leaves the copy locked "initializing" without an index. Such a copy is not a copy that came back: the first call said
    "did not come back" and the next one took the half copy for one in place."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="wtr-"))
        self.addCleanup(platforms.current.rmtree, self.tmp)
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        git(self.tmp, "init", "-q", self.repo)
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init")
        self.cwd, self.info, err = worktree.prepare(self.repo, "w-1")
        self.assertIsNone(err)
        self.path, self.branch = self.info["path"], self.info["branch"]
        git(self.repo, "worktree", "remove", "-f", "-f", self.path)   # the copy was removed: the branch stays
        self.real = worktree._git

    def half(self):
        """What a git killed in the middle of `worktree add` leaves: the record locked "initializing", no index."""
        self.real(self.repo, "worktree", "lock", "--reason", "initializing", self.path)
        os.remove(os.path.join(git(self.path, "rev-parse", "--git-dir").strip(), "index"))

    def killed(self, timeouts, leave=True):
        """_git that runs `worktree add` for real and then reports the timeout, with the copy left as a killed git leaves it."""
        def fake(cwd, *args, **kw):
            if args[:2] == ("worktree", "add"):
                timeouts.append(kw.get("timeout"))
                if leave:
                    self.real(cwd, *args)
                    self.half()
                raise subprocess.TimeoutExpired(["git", *args], kw.get("timeout"))
            return self.real(cwd, *args, **kw)
        return mock.patch.object(worktree, "_git", fake)

    def test_a_timeout_is_a_long_one_and_the_half_copy_goes_so_the_next_try_is_clean(self):
        timeouts = []
        with self.killed(timeouts):
            ok, why = worktree.restore(self.info)
        self.assertEqual(timeouts, [worktree.COPY_TIMEOUT])   # minutes, not the 30 s of a plain git call
        self.assertFalse(ok)
        self.assertIn("did not finish", why)
        self.assertFalse(os.path.exists(self.path))
        self.assertIsNone(worktree._registered(self.repo, self.path))
        self.assertEqual(git(self.repo, "rev-parse", "--verify", self.branch), git(self.repo, "rev-parse", "HEAD"))
        ok, why = worktree.restore(self.info)   # the next wake
        self.assertTrue(ok, why)
        self.assertEqual(git(self.path, "status", "--porcelain"), "")

    def test_a_half_copy_left_by_an_earlier_kill_is_redone_not_taken_for_in_place(self):
        self.real(self.repo, "worktree", "add", self.path, self.branch)   # what that kill leaves: record + folder
        self.half()
        ok, why = worktree.restore(self.info)
        self.assertTrue(ok, why)
        self.assertNotEqual(why, worktree.IN_PLACE)
        self.assertNotIn("initializing", "\n".join(worktree._registered(self.repo, self.path)))
        self.assertEqual(git(self.path, "status", "--porcelain"), "")

    def test_a_half_copy_is_redone_with_a_git_that_does_not_list_locks(self):
        self.real(self.repo, "worktree", "add", self.path, self.branch)
        self.half()
        with old_git():
            ok, why = worktree.restore(self.info)
        self.assertTrue(ok, why)
        self.assertNotEqual(why, worktree.IN_PLACE)
        self.assertNotEqual(worktree._lock_reason(self.repo, self.path), "initializing")

    def test_a_finished_copy_is_still_in_place(self):
        self.assertTrue(worktree.restore(self.info)[0])
        ok, why = worktree.restore(self.info)
        self.assertTrue(ok)
        self.assertEqual(why, worktree.IN_PLACE)

    def test_a_timeout_with_no_copy_made_is_a_refusal_as_before(self):
        with self.killed([], leave=False):
            ok, why = worktree.restore(self.info)
        self.assertFalse(ok)
        self.assertFalse(os.path.exists(self.path))

    def test_a_copy_locked_initializing_with_an_index_and_work_in_it_is_kept(self):
        # an index means the checkout reached its end (git writes it last): git was killed before it unlocked the copy,
        # or an executor that an earlier core started in a half copy fixed it with `git reset` and worked there.
        # Removing it as a half copy erased that work
        self.real(self.repo, "worktree", "add", self.path, self.branch)
        self.real(self.repo, "worktree", "lock", "--reason", "initializing", self.path)
        work = os.path.join(self.path, "notes.txt")
        with open(work, "w") as f:
            f.write("not committed yet")
        self.assertEqual(worktree.restore(self.info), (True, worktree.IN_PLACE))
        self.assertTrue(os.path.isfile(work))
        self.assertNotIn("locked initializing", worktree._registered(self.repo, self.path))   # git's own end state

    def test_a_timeout_stops_the_checkout_too_not_only_git(self):
        # the checkout of `worktree add` is its child `git reset --hard`: a kill of git alone left that child writing into
        # the folder while it was being removed (a repo of 60 000 files: the copy "could not be removed", and the next
        # wake took what the child had written for a copy in place). A slow smudge filter is the slow disk here
        marks, pids, smudge = (os.path.join(self.tmp, x) for x in ("marks", "pids", "smudge.py"))
        with open(smudge, "w") as f:   # each file: its pid at the start, a mark when it is written
            f.write("import os, sys, time\nopen(sys.argv[2], 'a').write(f'{os.getpid()}\\n')\ntime.sleep(0.5)\n"
                    "open(sys.argv[1], 'a').write('x')\nsys.stdout.write(sys.stdin.read())\n")
        for n in range(8):
            with open(os.path.join(self.repo, f"f{n}.txt"), "w") as f:
                f.write(str(n))
        with open(os.path.join(self.repo, ".gitattributes"), "w") as f:
            f.write("*.txt filter=slow\n")
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "files")
        git(self.repo, "branch", "-f", self.branch, "HEAD")
        slash = lambda p: '"' + p.replace(os.sep, "/") + '"'   # noqa: E731 — the filter runs in git's sh
        git(self.repo, "config", "filter.slow.smudge", " ".join(map(slash, (sys.executable, smudge, marks, pids))))
        size = lambda p: os.path.getsize(p) if os.path.exists(p) else 0   # noqa: E731
        with mock.patch.object(worktree, "COPY_TIMEOUT", 1):
            ok, why = worktree.restore(self.info)
        self.assertFalse(ok)
        written, deadline = size(marks), time.monotonic() + 30
        # a zombie is gone too: a killed filter's parent is killed with it, and not every PID 1 (a container) reaps
        running = getattr(platforms.current, "_running", platforms.current.alive)
        while os.path.exists(pids):   # until every filter that started is gone: killed with git, or done
            with open(pids) as f:
                if not any(running(int(x)) for x in f.read().split()):
                    break
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        self.assertEqual(size(marks), written)   # no file was written after git was stopped
        self.assertFalse(os.path.exists(self.path), why)
        self.assertIsNone(worktree._registered(self.repo, self.path))


class Core(unittest.TestCase):
    def setUp(self):
        self.st, self.seq = reducer.empty(), 0
        self.ev("session.requested", "hub", cwd="/h", session_id="s-hub", kind="hub", **OWNER)
        self.ev("session.requested", "devops", cwd="/k8s", session_id="s-dev", role="agent", about="DevOps", **OWNER)
        for n in ("hub", "devops"):
            self.ev("session.started", n)
        self.ev("turn.started", "devops", marker=None, prompt_head="x")
        self.ev("message.received", None, to="devops", text="task", channel="session", owner=False, sender="hub")

    def ev(self, type, entity=None, **data):
        self.seq += 1
        self.st, _, why = reducer.reduce(self.st, {"seq": self.seq, "ts": 100 + self.seq, "type": type,
                                                   "entity": entity, "data": data})
        return why

    def test_removed_executor_asks_hubd_to_clean_its_worktree(self):
        wt = {"path": "/k8s/.claude/worktrees/devops-fix", "branch": "task/devops-fix", "repo": "/k8s", "checks": []}
        self.ev("session.requested", "devops-fix", session_id="s-f", executor=True, raised_by="devops", cwd=wt["path"],
                worktree=wt, **OWNER)
        self.st["sessions"]["devops-fix"]["state"] = "asleep"
        self.ev("session.remove_requested", "devops-fix", channel="cli", owner=True)
        self.assertEqual([s["name"] for s in executors.worktrees_to_clean(self.st)], ["devops-fix"])
        self.assertIsNone(self.ev("session.worktree_removed", "devops-fix", ok=True, why="removed"))
        self.assertEqual(executors.worktrees_to_clean(self.st), [])


if __name__ == "__main__":
    unittest.main()
