#!/usr/bin/env python3
"""A new message for a commit of the current branch that has not left the machine (the leak gate refused a push for its
message): the commits from it to the branch's tip are made again with the same trees, authors, committers and dates,
the one message replaced; the branch moves to the new tip. Copies made from the old commits rebase onto the branch.

  python3 tools/dev/reword.py <commit> --file <the new message>

A commit some remote has (any refs/remotes/*) is refused: a pushed history is not rewritten here.
Codes: 0 — rewritten, 1 — refused, 2 — wrong input."""
import argparse
import os
import subprocess
import sys


def git(cwd, *args, data=None, env=None):
    r = subprocess.run(["git", "-C", cwd, *args], input=data, capture_output=True, text=True, encoding="utf-8",
                       errors="surrogateescape", env=env, stdin=None if data is not None else subprocess.DEVNULL)
    if r.returncode:
        raise SystemExit(f"reword: git {' '.join(args)}: {r.stderr.strip()[-300:]}")
    return r.stdout


def main(argv=None):
    ap = argparse.ArgumentParser(prog="reword.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("commit")
    ap.add_argument("--file", required=True)
    a = ap.parse_args(argv)
    top = git(os.getcwd(), "rev-parse", "--show-toplevel").strip()
    with open(a.file, encoding="utf-8") as f:
        message = f.read().strip() + "\n"
    target = git(top, "rev-parse", "--verify", f"{a.commit}^{{commit}}").strip()
    try:
        branch = git(top, "symbolic-ref", "--short", "HEAD").strip()
    except SystemExit:
        print("reword: HEAD is detached — check out the branch first", file=sys.stderr)
        return 1
    head = git(top, "rev-parse", "HEAD").strip()
    if subprocess.run(["git", "-C", top, "merge-base", "--is-ancestor", target, head]).returncode:
        print(f"reword: {target[:12]} is not in {branch}", file=sys.stderr)
        return 1
    if git(top, "for-each-ref", "--contains", target, "--format=%(refname)", "refs/remotes").strip():
        print(f"reword: {target[:12]} is pushed already (a remote has it) — not rewritten", file=sys.stderr)
        return 1
    rows = git(top, "rev-list", "--reverse", "--topo-order", "--parents", head, "--not", *[
        p for p in git(top, "rev-list", "--parents", "-n", "1", target).split()[1:]]).split("\n")
    made = {}
    for row in [r.split() for r in rows if r.strip()]:
        old, parents = row[0], row[1:]
        fields = git(top, "log", "-1", "--date=raw", "--format=%T%x00%an%x00%ae%x00%ad%x00%cn%x00%ce%x00%cd", old)
        tree, an, ae, ad, cn, ce, cd = fields.rstrip("\n").split("\0")
        text = message if old == target else git(top, "cat-file", "commit", old).split("\n\n", 1)[1]
        env = {**os.environ, "GIT_AUTHOR_NAME": an, "GIT_AUTHOR_EMAIL": ae, "GIT_AUTHOR_DATE": ad,
               "GIT_COMMITTER_NAME": cn, "GIT_COMMITTER_EMAIL": ce, "GIT_COMMITTER_DATE": cd}
        args = ["commit-tree", tree]
        for p in parents:
            args += ["-p", made.get(p, p)]
        made[old] = git(top, *args, "-F", "-", data=text, env=env).strip()
    new = made[head]
    git(top, "update-ref", "-m", f"reword {target[:12]}", f"refs/heads/{branch}", new, head)
    print(f"{branch}: {head[:12]} -> {new[:12]} ({len(made)} commits made again, the message of {target[:12]} replaced)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
