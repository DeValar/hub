#!/usr/bin/env python3
"""Repositories nested in a working repository: a company's embed in its own repository, a private one of documents —
each a clone in a folder the outer repository ignores (.git/info/exclude). Listed in <git common dir>/info/nested, one
a line (lines starting with # are comments):

  repo <path>             a nested repository at <path> of the main copy
  link <path> <target>    a link at <path> to <target> (inside a nested repository): docs -> .private/docs

  python3 tools/dev/nested.py lay <previous> <new> <flag>   post-checkout (tools/dev/hooks): in a new working copy of
      the repository (git worktree add), each nested repository gets its own working tree at the same path, on a branch
      of the copy's name (an existing one — a copy brought back — is checked out again), and each link is made to the
      copy's own target. Never fails: git worktree add answers with the hook's code, and a hub drops a copy whose add
      failed as half made; what did not work is in <the copy's git folder>/nested-failed and on stderr.
  python3 tools/dev/nested.py handin <branch>              the hand-in of a copy: the main of every nested repository
      fast-forwarded to its <branch> where that has commits of its own (the outer repository's own main is the hand-in's
      usual step). A nested main that went ahead — refused: rebase there first.
Codes: 0 — done, 1 — a hand-in refused, 2 — wrong input."""
import os
import subprocess
import sys

EMPTY = "0" * 40


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def where(cwd):
    """(this working copy's root, its own git folder, the main copy's root) or None outside a repository."""
    code, top, _ = git(cwd, "rev-parse", "--show-toplevel")
    if code:
        return None
    _, own, _ = git(top, "rev-parse", "--absolute-git-dir")
    _, common, _ = git(top, "rev-parse", "--git-common-dir")
    common = os.path.normpath(os.path.join(top, common))
    return top, own, os.path.dirname(common)


def listed(main):
    """[("repo", path) | ("link", path, target)] of the main copy's list (its git folder's info/nested)."""
    _, common, _ = git(main, "rev-parse", "--git-common-dir")
    try:
        with open(os.path.join(main, common, "info", "nested"), encoding="utf-8") as f:
            lines = [x.split() for x in f if x.strip() and not x.lstrip().startswith("#")]
    except OSError:
        return []
    return [tuple(x) for x in lines if (x[0] == "repo" and len(x) == 2) or (x[0] == "link" and len(x) == 3)]


def lay(cwd, previous):
    """post-checkout: -> the lines of what failed (empty — all laid or nothing to lay)."""
    if previous != EMPTY:   # not a new working copy: a switch of branch or a checkout of files
        return []
    got = where(cwd)
    if not got:
        return []
    top, own, main = got
    if os.path.realpath(top) == os.path.realpath(main):
        return []
    code, branch, _ = git(top, "symbolic-ref", "--quiet", "--short", "HEAD")
    branch = branch if code == 0 else None
    failed = []
    for entry in listed(main):
        if entry[0] == "repo":
            rel = entry[1].strip("/")
            src, dst = os.path.join(main, *rel.split("/")), os.path.join(top, *rel.split("/"))
            if os.path.lexists(dst):
                continue
            if not os.path.exists(os.path.join(src, ".git")):
                failed.append(f"{rel}: no repository at {src}")
                continue
            git(src, "worktree", "prune")   # the record of a copy that was dropped: its folder is gone
            if not branch:
                args = ["--detach", dst]
            elif git(src, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")[0] == 0:
                args = [dst, branch]   # a copy brought back: its nested branch as it was left
            else:
                args = ["-b", branch, dst]
            code, _, err = git(src, "worktree", "add", "-f", "-q", *args)
            if code:
                failed.append(f"{rel}: git worktree add: {err[-300:]}")
        else:
            rel, target = entry[1].strip("/"), entry[2].strip("/")
            link = os.path.join(top, *rel.split("/"))
            if os.path.lexists(link):
                continue
            try:
                os.makedirs(os.path.dirname(link), exist_ok=True)
                os.symlink(os.path.relpath(os.path.join(top, *target.split("/")), os.path.dirname(link)), link)
            except OSError as e:
                failed.append(f"{rel}: the link to {target}: {e}")
    if failed:
        try:
            with open(os.path.join(own, "nested-failed"), "a", encoding="utf-8") as f:
                f.writelines(x + "\n" for x in failed)
        except OSError:
            pass
    return failed


def handin(cwd, branch):
    """-> (the lines of what was done, the lines of what was refused)."""
    got = where(cwd)
    if not got:
        return [], ["not in a repository"]
    _, _, main = got
    done, refused = [], []
    for entry in listed(main):
        if entry[0] != "repo":
            continue
        rel = entry[1].strip("/")
        src = os.path.join(main, *rel.split("/"))
        if git(src, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")[0] != 0:
            continue
        code, ahead, _ = git(src, "rev-list", "--count", f"main..{branch}")
        if code or ahead == "0":
            continue
        code, head, _ = git(src, "symbolic-ref", "--quiet", "--short", "HEAD")
        if code or head != "main":
            refused.append(f"{rel}: its main copy is not on main ({head or 'detached'}) — nothing merged there")
            continue
        code, _, err = git(src, "merge", "--ff-only", "-q", branch)
        if code:
            refused.append(f"{rel}: main went ahead of {branch} — rebase {branch} there first ({err[-200:]})")
        else:
            done.append(f"{rel}: main fast-forwarded to {branch} ({ahead} commit{'s' if ahead != '1' else ''})")
    return done, refused


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["lay"] and len(argv) == 4:
        try:
            for x in lay(os.getcwd(), argv[1]):
                print(f"post-checkout: a nested repository was not laid: {x}", file=sys.stderr)
        except Exception as e:   # noqa: BLE001 — never fail the checkout (see the doc)
            print(f"post-checkout: {type(e).__name__}: {e}", file=sys.stderr)
        return 0
    if argv[:1] == ["handin"] and len(argv) == 2:
        done, refused = handin(os.getcwd(), argv[1])
        for x in done:
            print(x)
        for x in refused:
            print(x, file=sys.stderr)
        return 1 if refused else 0
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
