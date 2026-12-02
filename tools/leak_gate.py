#!/usr/bin/env python3
"""The gate of a repository whose history is public: every commit is checked as the publication checked a snapshot —
its message, its author and committer, and the files it adds or changes — before it is made (commit-msg) and before it
leaves the machine (pre-push), and the tip of what is pushed as a whole tree (tools/oss_open.py check_tree).

  python3 tools/leak_gate.py commit-msg <message file>       the commit being made: the index and the message
  python3 tools/leak_gate.py pre-push <remote> <url>          git's hook: the refs on stdin; a private remote is free
  python3 tools/leak_gate.py range <rev-list arguments…>      every commit of a range, and the tip as a tree

What a commit must not carry (each line names the commit and the place):
- the open flavor's guard on its files (core/appcode.open_guard): a path the open flavor cuts (OPEN_CUT: the embeds,
  the delivery server …) or the publication leaves out (appcode.UNPUBLISHED: docs/, the Russian-speaking owner's
  evals), a Developer ID signature in a bundle or a Mach-O, a forbidden string (.open-deny) in a file, a path or a
  link's target — the credits of README.md, CONTRIBUTORS.md and tools/contributors-base.json spared;
- the deny patterns (.publish-deny, .publish-deny-case of the main copy and of this copy, tools/publish-deny.txt) with
  the allow lines (tools/publish-allow.txt), on the files, the message and the "Name <address>" of the author and the
  committer (a personal address is one of the shared forms);
- key formats (gitleaks with the repository's .gitleaks.toml), on the files and the message;
- Cyrillic outside the language catalogs (tools/public_language.py), in the files and in the message;
- a card's or a decision's number (m1234567, q1234567, d1234567) in the message: the owner's words stay home;
- an unresolved merge conflict;
- a path inside a repository nested in this one (.git/info/nested: "repo <path>"): that repository is its own.
The private lists live outside git (.gitignore): no .publish-deny or .open-deny in the main copy — refused, a check
against nothing is no check. A remote whose address is in <git common dir>/info/private-remotes (one a line, an
address or owner/name) is not gated (a private backup); every other one is — a contributor's fork too.
Codes: 0 — clean, 1 — what is listed, 2 — wrong input."""
import fnmatch
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from core import appcode  # noqa: E402
from tools import public_language, publish_allow, publish_guard  # noqa: E402

CYRILLIC = public_language.CYRILLIC   # its blocks as the ratchet reads them
NUMBER = re.compile(r"\b[mqd]\d{5,}\b")
CONFLICT = re.compile(rb"(?m)^(<<<<<<< |>>>>>>> )")
EMPTY = "0" * 40
MESSAGE = ".commit-message"   # where the message lies among the commit's files while they are checked


class Bad(Exception):
    pass


def git(repo, *args, data=None, check=True):
    r = subprocess.run(["git", "-C", repo, *args], input=data, capture_output=True,
                       stdin=None if data is not None else subprocess.DEVNULL)
    if check and r.returncode:
        raise Bad(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace').strip()[-300:]}")
    return r.stdout


def text(repo, *args, check=True):
    return git(repo, *args, check=check).decode("utf-8", "replace")


def common(repo):
    """The repository's shared git folder and its main copy's root."""
    got = os.path.join(repo, text(repo, "rev-parse", "--git-common-dir").strip())
    got = os.path.abspath(got)
    return got, os.path.dirname(got)


def lines_of(path):
    try:
        with open(path, encoding="utf-8") as f:
            return [x.strip() for x in f if x.strip() and not x.strip().startswith("#")]
    except FileNotFoundError:
        return None


class Lists:
    """The lists of a repository: the forbidden strings, the deny patterns and allow lines, the nested repositories."""

    def __init__(self, repo):
        self.repo = repo
        self.git_dir, self.main = common(repo)
        copies = list(dict.fromkeys((self.main, os.path.abspath(repo))))
        self.forbid, self.deny, self.missing = [], [], []
        for n, top in enumerate(copies):
            got = lines_of(os.path.join(top, appcode.DENY))
            if got is None and n == 0:
                self.missing.append(os.path.join(top, appcode.DENY))
            self.forbid += got or []
            for name, flags, need in ((".publish-deny", re.I, True), (".publish-deny-case", 0, False)):
                path = os.path.join(top, name)
                if os.path.isfile(path):
                    self.deny += publish_allow.patterns(path, flags == re.I)
                elif need and n == 0:
                    self.missing.append(path)
        shared = os.path.join(repo, "tools", "publish-deny.txt")
        self.deny += publish_allow.patterns(shared if os.path.isfile(shared) else
                                            os.path.join(ROOT, "tools", "publish-deny.txt"), False)
        allow = os.path.join(repo, "tools", "publish-allow.txt")
        self.allow = publish_allow.allowed(allow if os.path.isfile(allow) else os.path.join(ROOT, "tools",
                                                                                            "publish-allow.txt"))
        nested = lines_of(os.path.join(self.git_dir, "info", "nested")) or []
        self.nested = [x.split(None, 1)[1].strip("/") for x in nested if x.split(None, 1)[0] == "repo" and " " in x]
        self.private = [x.lower() for x in lines_of(os.path.join(self.git_dir, "info", "private-remotes")) or []]
        conf = os.path.join(repo, ".gitleaks.toml")
        self.gitleaks_conf = conf if os.path.isfile(conf) else None


def message_problems(message):
    """What a commit message must not carry besides what the files' checks find in it."""
    bad = []
    if CYRILLIC.search(message):
        bad.append("Cyrillic in the message (a commit message is public: English, neutral)")
    for m in sorted(set(NUMBER.findall(message))):
        bad.append(f"a card's or a decision's number in the message ({m}): the owner's words stay home")
    return bad


def clean_message(raw):
    """A commit-msg file as git will keep it: no comment lines, nothing from the scissors line on."""
    out = []
    for line in raw.splitlines():
        if line.startswith("# ------------------------ >8 ------------------------"):
            break
        if not line.startswith("#"):
            out.append(line)
    return "\n".join(out).strip() + "\n"


def leaks(folder, conf):
    if not shutil.which("gitleaks"):
        return ["gitleaks is not installed: no check of key formats"]
    r = subprocess.run(["gitleaks", "dir", *(["--config", conf] if conf else []), "--no-banner", "--redact",
                        "--log-level", "warn", "--exit-code", "1", "."], cwd=folder, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    return ["gitleaks: " + (r.stdout + r.stderr).strip()[-600:]] if r.returncode else []


def files_problems(folder, lists, paths):
    """The checks of what a commit adds or changes, laid out in folder (its paths, the message as MESSAGE)."""
    bad = [x for x in appcode.open_guard(folder, lists.forbid, tests=True, spare=publish_allow.credit_file)]
    for rel in paths:
        if any(fnmatch.fnmatchcase(rel, g) or rel == g[:-2] for g in appcode.UNPUBLISHED):
            bad.append(f"{rel}: never published (core/appcode.UNPUBLISHED)")
        if any(rel == n or rel.startswith(n + "/") for n in lists.nested):
            bad.append(f"{rel}: inside a nested repository — it is committed there, not here")
    bad += [f"deny: {x.rstrip()[:200]}" for x in publish_allow.denied(publish_allow.tree(folder), lists.deny, lists.allow)]
    bad += leaks(folder, lists.gitleaks_conf)
    files = [p for p in paths + [MESSAGE] if os.path.isfile(os.path.join(folder, p))
             and not os.path.islink(os.path.join(folder, p))]
    read = [p for p in files if p != MESSAGE and p.split("/")[0] != "docs" and not publish_allow.skipped(p)]
    bad += [f"{p}: {n} lines with Cyrillic outside the language catalogs"
            for p, n in sorted(public_language.count(folder, read).items())]
    for p in files:
        with open(os.path.join(folder, p), "rb") as f:
            if CONFLICT.search(f.read()):
                bad.append(f"{p}: an unresolved merge conflict")
    return bad


# GitHub's own private address of an account: public by design, and its login is the account's, whatever the lists say
NOREPLY = re.compile(r"<\d+\+[A-Za-z0-9-]+@users\.noreply\.github\.com>\Z|<noreply@github\.com>\Z")


def lay(folder, message, who):
    """The message and the author's and committer's "Name <address>" as one file among the commit's files; a signature
    with a GitHub noreply address is not read (the publisher's and a colleague's account), any other is."""
    with open(os.path.join(folder, MESSAGE), "w", encoding="utf-8", newline="\n") as f:
        f.write(message + "".join(f"{w}\n" for w in who if not NOREPLY.search(w.strip())))


def staged(repo, message, lists=None):
    """The commit being made: the index's added and changed files, the message, the author and committer."""
    lists = lists or Lists(repo)
    if lists.missing:
        return [f"no {p}: the gate checks against nothing — put the list there (one a line)" for p in lists.missing]
    paths = [p for p in text(repo, "diff", "--cached", "--name-only", "-z", "--no-renames", "--diff-filter=ACMRT")
             .split("\0") if p]
    who = [text(repo, "var", "GIT_AUTHOR_IDENT").rsplit(">", 1)[0] + ">",
           text(repo, "var", "GIT_COMMITTER_IDENT").rsplit(">", 1)[0] + ">"]
    folder = tempfile.mkdtemp(prefix="hub-gate-")
    try:
        for n in range(0, len(paths), 500):
            git(repo, "checkout-index", f"--prefix={folder}{os.sep}", "--", *paths[n:n + 500])
        lay(folder, message, who)
        return message_problems(message) + files_problems(folder, lists, paths)
    finally:
        appcode.remove_tree(folder)


def unpack(repo, commit, folder, paths=None):
    tar = git(repo, "archive", "--format=tar", commit, *(["--", *paths] if paths else []))
    import io
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        t.extractall(folder, filter="tar")   # links as they are: the guard reads a link as its target's text


def commit_problems(repo, commit, lists):
    """One commit of a range: against its first parent (a merge: what it brings onto the line it lands on)."""
    parents = text(repo, "rev-list", "--parents", "-n", "1", commit).split()[1:]
    paths = [p for p in text(repo, "diff-tree", "-r", "-z", "--no-commit-id", "--name-only", "--no-renames",
                             "--diff-filter=ACMRT", *(parents[:1] or ["--root"]), commit).split("\0") if p]
    message = text(repo, "log", "-1", "--format=%B", commit)
    who = [text(repo, "log", "-1", "--format=%an <%ae>", commit).strip(),
           text(repo, "log", "-1", "--format=%cn <%ce>", commit).strip()]
    folder = tempfile.mkdtemp(prefix="hub-gate-")
    try:
        for n in range(0, len(paths), 500):
            unpack(repo, commit, folder, paths[n:n + 500])
        lay(folder, message, who)
        return [f"{commit[:12]} {x}" for x in message_problems(message) + files_problems(folder, lists, paths)]
    finally:
        appcode.remove_tree(folder)


def tip_problems(repo, commit, lists):
    """The tip as a whole tree, as the publication checked a snapshot: what is public already is read again against
    today's lists (a string added to them since is found where it lies)."""
    folder = tempfile.mkdtemp(prefix="hub-gate-tip-")
    try:
        unpack(repo, commit, folder)
        paths = [p for p in text(repo, "ls-tree", "-r", "-z", "--name-only", commit).split("\0") if p]
        bad = files_problems(folder, lists, paths)
        return [f"{commit[:12]} (the tree) {x}" for x in bad]
    finally:
        appcode.remove_tree(folder)


def range_problems(repo, revs, lists=None):
    """Every commit of the range (rev-list arguments) and its tips as trees."""
    lists = lists or Lists(repo)
    if lists.missing:
        return [f"no {p}: the gate checks against nothing — put the list there (one a line)" for p in lists.missing]
    commits = text(repo, "rev-list", "--reverse", "--topo-order", *revs).split()
    bad = []
    for c in commits:
        bad += commit_problems(repo, c, lists)
    tips = [text(repo, "rev-parse", "-q", "--verify", f"{r}^{{commit}}", check=False).strip()   # a tag's commit; a tag
            for r in revs if not r.startswith(("^", "-"))]                                      # of a tree has none
    for t in dict.fromkeys(tips):
        if t in commits:
            bad += tip_problems(repo, t, lists)
    return bad


def tag_problems(repo, sha, lists):
    """An annotated tag's own message and tagger (a lightweight one is its commit, checked with the range)."""
    if text(repo, "cat-file", "-t", sha).strip() != "tag":
        return []
    raw = text(repo, "cat-file", "tag", sha)
    head, _, message = raw.partition("\n\n")
    message = re.split(r"^-----BEGIN [A-Z ]*SIGNATURE-----$", message, maxsplit=1, flags=re.M)[0]   # not the signature
    who = [line[len("tagger "):].rsplit(">", 1)[0] + ">" for line in head.splitlines() if line.startswith("tagger ")]
    folder = tempfile.mkdtemp(prefix="hub-gate-tag-")
    try:
        lay(folder, message, who)
        return [f"the tag {sha[:12]} {x}" for x in message_problems(message) + files_problems(folder, lists, [])]
    finally:
        appcode.remove_tree(folder)


def remote_has(repo, remote, url):
    """What the remote has and this clone knows: its tips (ls-remote — git names the remote by its address when no
    remote of this clone has it) and what this clone saw of a named remote."""
    r = subprocess.run(["git", "-C", repo, "ls-remote", url or remote], capture_output=True, text=True)
    tips = [x.split()[0] for x in r.stdout.splitlines() if x.split()] if r.returncode == 0 else []
    known = [t for t in dict.fromkeys(tips) if subprocess.run(
        ["git", "-C", repo, "cat-file", "-e", f"{t}^{{commit}}"], capture_output=True).returncode == 0]
    return [f"^{t}" for t in known] + ["--not", f"--remotes={remote}"]


def private(lists, remote, url):
    slug = publish_guard.slug_of(url or "")
    return any(x in (url.strip().lower(), slug, remote.lower()) for x in lists.private if x)


def pre_push(repo, remote, url, refs):
    """git's pre-push: refs are its stdin lines "<local ref> <local sha> <remote ref> <remote sha>"."""
    lists = Lists(repo)
    if private(lists, remote, url):
        return []
    bad, has = [], None
    for line in refs.splitlines():
        parts = line.split()
        if len(parts) != 4 or parts[1] == EMPTY:   # a deletion: nothing goes out
            continue
        local, theirs = parts[1], parts[3]
        # what the remote has: its tip when this clone knows it, else what it has that this clone knows (a new branch,
        # a tag, a tip fetched never) — at worst more is checked, never less
        known = theirs != EMPTY and subprocess.run(["git", "-C", repo, "cat-file", "-e", f"{theirs}^{{commit}}"],
                                                   capture_output=True).returncode == 0
        if not known and has is None:
            has = remote_has(repo, remote, url)
        revs = [local, f"^{theirs}"] if known else [local, *has]
        bad += tag_problems(repo, local, lists) + range_problems(repo, revs, lists)
    return bad


def say(bad, what):
    if bad:
        print(f"leak gate: {what} refused —", file=sys.stderr)
        for x in bad:
            print(f"  {x}", file=sys.stderr)
        print("Fix it: a public message is English and neutral; the owner's words, card numbers, names, addresses and "
              "keys stay home (tools/leak_gate.py).", file=sys.stderr)
    return 1 if bad else 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    repo = os.getcwd()
    try:
        top = text(repo, "rev-parse", "--show-toplevel").strip()
        if argv[:1] == ["commit-msg"] and len(argv) == 2:
            with open(argv[1], encoding="utf-8", errors="replace") as f:
                message = clean_message(f.read())
            return say(staged(top, message), "the commit")
        if argv[:1] == ["pre-push"] and len(argv) == 3:
            return say(pre_push(top, argv[1], argv[2], sys.stdin.read()), f"the push to {argv[1]}")
        if argv[:1] == ["range"] and len(argv) > 1:
            return say(range_problems(top, argv[1:]), "the range")
    except Bad as e:
        print(f"leak gate: {e}", file=sys.stderr)
        return 1
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
