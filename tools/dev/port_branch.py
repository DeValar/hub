#!/usr/bin/env python3
"""The work of a branch of a history this repository no longer continues (its old line, legacy/main), taken over as a
diff: rebasing it would replay its whole history, merging it git refuses ("unrelated histories").

  python3 tools/dev/port_branch.py <branch> [--legacy legacy/main] [--onto main] [--name <branch>-2]

The diff of <branch> from where it left the old line goes, staged, onto a new branch from --onto: the part of this
repository here, the part under a nested repository's path (.git/info/nested "repo <path>") into that repository, the
part under a link ("link docs .private/docs") into the repository its target is in, at the target's folder — each on a
branch of the new name. Nothing is committed: the messages are public, the person writes them. A branch that shares
history with --onto is refused: rebase it. Codes: 0 — staged, 1 — refused or a diff did not apply, 2 — wrong input."""
import argparse
import os
import subprocess
import sys


def git(cwd, *args, data=None):
    r = subprocess.run(["git", "-C", cwd, *args], input=data, capture_output=True,
                       stdin=None if data is not None else subprocess.DEVNULL)
    return r.returncode, r.stdout, r.stderr.decode("utf-8", "replace").strip()


def out(cwd, *args):
    code, got, err = git(cwd, *args)
    if code:
        raise SystemExit(f"port_branch: git {' '.join(args)}: {err[-300:]}")
    return got.decode("utf-8", "replace").strip()


def nested(top):
    common = os.path.join(top, out(top, "rev-parse", "--git-common-dir"))
    try:
        with open(os.path.join(common, "info", "nested"), encoding="utf-8") as f:
            lines = [x.split() for x in f if x.strip() and not x.lstrip().startswith("#")]
    except OSError:
        return [], []
    repos = [x[1].strip("/") for x in lines if x[0] == "repo" and len(x) == 2]
    links = [(x[1].strip("/"), x[2].strip("/")) for x in lines if x[0] == "link" and len(x) == 3]
    return repos, links


def apply(where, diff, name, start, directory=None, three_way=False):
    """diff staged on a new branch name of the repository at where (from start; its own main when None)."""
    if not diff.strip():
        return 0
    code, _, err = git(where, "checkout", "-q", "-b", name, start or "main")   # not whatever is checked out there
    if code:
        raise SystemExit(f"port_branch: {where}: a branch {name}: {err[-300:]}")
    args = ["apply", "--index", *(["--3way"] if three_way else []), *([f"--directory={directory}"] if directory else [])]
    code, _, err = git(where, *args, data=diff)
    if code:
        raise SystemExit(f"port_branch: {where}: the diff did not apply ({err[-400:]}); the branch {name} is left there")
    return len([x for x in diff.split(b"\n") if x.startswith(b"diff --git ")])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="port_branch.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("branch")
    ap.add_argument("--legacy", default="legacy/main", help="the old line the branch left")
    ap.add_argument("--onto", default="main")
    ap.add_argument("--name", help="the new branch (default: <branch>-2)")
    a = ap.parse_args(argv)
    top = out(os.getcwd(), "rev-parse", "--show-toplevel")
    name = a.name or f"{a.branch}-2"
    if git(top, "merge-base", a.branch, a.onto)[0] == 0:
        print(f"port_branch: {a.branch} shares history with {a.onto}: rebase it instead", file=sys.stderr)
        return 1
    code, base, _ = git(top, "merge-base", a.branch, a.legacy)
    if code:
        print(f"port_branch: {a.branch} shares no history with {a.legacy} either", file=sys.stderr)
        return 1
    base = base.decode().strip()
    if out(top, "status", "--porcelain", "--untracked-files=no"):
        print("port_branch: the working copy has changes — commit or put them aside first", file=sys.stderr)
        return 1
    repos, links = nested(top)
    aside = [f":(exclude){p}" for p in repos + [rel for rel, _ in links]]
    done = []
    core = git(top, "diff", "--binary", base, a.branch, "--", ".", *aside)[1]
    n = apply(top, core, name, a.onto, three_way=True)
    done.append(f"this repository: {n} files on {name}" if n else "this repository: nothing")
    for rel in repos:
        part = git(top, "diff", "--binary", f"--relative={rel}", base, a.branch, "--", rel)[1]
        n = apply(os.path.join(top, *rel.split("/")), part, name, None)
        if n:
            done.append(f"{rel}: {n} files on {name}")
    for rel, target in links:
        inside = next((r for r in repos if target == r or target.startswith(r + "/")), None)
        part = git(top, "diff", "--binary", f"--relative={rel}", base, a.branch, "--", rel)[1]
        if not part.strip():
            continue
        if not inside:
            print(f"port_branch: {rel} links to {target}, which is in no nested repository — its part is not taken",
                  file=sys.stderr)
            return 1
        sub = target[len(inside):].strip("/")
        here = os.path.join(top, *inside.split("/"))
        if git(here, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}")[0] == 0 and \
                out(here, "symbolic-ref", "--short", "HEAD") == name:
            code, _, err = git(here, "apply", "--index", f"--directory={sub}", data=part)
            if code:
                raise SystemExit(f"port_branch: {here}: the diff of {rel} did not apply ({err[-400:]})")
            n = len([x for x in part.split(b"\n") if x.startswith(b"diff --git ")])
        else:
            n = apply(here, part, name, None, directory=sub)
        done.append(f"{rel} -> {target}: {n} files on {name}")
    print("staged, not committed:\n  " + "\n  ".join(done))
    print("Review each and commit it with a public message (English, neutral: tools/leak_gate.py checks it).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
