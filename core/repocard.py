"""The card "make this folder a git repository" (core cards of the owner: the answer is a fact, the work is the core's).

A specialist or direction in a folder that is not git works by itself: executors there would share one folder and could
overwrite each other's files, and the core gives an executor its own copy only of a repo with a commit (core/minihub.py).
The owner who gives such a session a number of executors (`session.parallel_set`, N >= 1) gets a card instead of a
silent "solo": make the folder a repository now (git init and a first commit of its files), so each executor works in its
own copy. «Yes» — the core does it (hosts/worktree.make_repo, in the background; the result is the fact
session.repo_made, and a failure goes to the owner as a notice with git's own line), and the next folder check turns the
session into a mini-hub as for any git folder. «Not now», closing the card or words — nothing changes: the session stays
alone.

The card is an ask of the hub (the owner reads it there; the session itself when the hub has none) with the mark
hubbus.kind "repo", the way the bus cards are (core/busstate.card_answered): only the owner's buttons answer it, never
words, and the hub does not answer it for an owner who is away. One card per session at a time. It is asked when the
owner's number for the session meets a folder that is not git, in whichever order they come: the number set on a folder
the core has found (session.parallel_set) or the core finding the folder with the number already there (session.folder,
only when the folder newly turned "not git"). The card goes when the number goes (0, "default"), the folder changes, a
repository stands there, or the session is gone. The text is in the owner's language (the fold keeps what it formats,
as the bus cards do), and the card has buttons only.

Never offered: for the liaison and a hub (they are no mini-hubs), for a folder git cannot read (folder_error), for a
repo without commits (a first commit is the owner's), for a folder inside a repository (git sees that repo, there
is nothing to make: the executors get copies of it, as always), and for the hub's own folders (hub_folder, the
daemon's fact: the state folder with its sandbox and workspaces, the hub session's home). The folder is checked once more
when the core makes the repository, with the same refusals, and a nested repository (a gitlink would take its place)
and a size limit (hosts/worktree.REPO_FILES, REPO_BYTES) added. The first commit leaves out SKIP and what the scan finds
(a few words on the card, not the patterns): the folder's own .gitignore cannot take them back — the index is checked
against the same rules before the commit, and a folder whose .gitignore does take one back is refused, with the path
named, not mended. A card is not asked again by itself while its job works or right after it failed (session.repo_job:
the repository without commits that git leaves for a moment is not a new reason); the owner's own doing (he removed
the .git he had) is a new question. A session that moves to another folder is asked about that one.
"""
from core import executors, i18n, minihub, questions

KIND = "repo"
YES, NO = "yes", "no"
# What the first commit leaves out (written to .git/info/exclude before `git add`, so it stays out of every executor's copy
# and of any push): real secrets, dependencies, litter of the OS. Narrow on purpose: whatever is left out is invisible in
# `git status` for good, so a work file never belongs here (.env.example, a notes folder named venv). A direnv .envrc is left out: it often exports tokens.
# "/" at the end — a directory, "!" — taken back (the git form, the last match wins: hosts/worktree.repo_skipped).
# What a name cannot tell is found by the scan (hosts/worktree.repo_scan): an environment is a folder with a pyvenv.cfg, a
# conda-meta or a bin/activate, a *.pem or *.key is left out unless it is a Keynote file or holds certificates only, and
# an .npmrc only when it holds a token or a password (an _authToken, _auth or _password line: _secret_npmrc). What
# ssh-keygen names a key (KEYS) is left out by the name, with its copies after a dot (id_rsa.bak), whatever the file holds:
# a key may be saved in an encoding the content check cannot read (UTF-16 from a Windows shell). Any other id_* file
# (id_rsa_old, id_rsa-backup, id_rsa2) only when it holds a private key (_secret_id), so a name that only starts like a
# key's (id_rsa_parser.py) stays.
# The names of the credential files below are written in any case (_any_case): the exclude file of a git on a
# case-sensitive disk (Linux) tells case apart, and ID_RSA, .ENV or deploy_RSA left to the index there would be a key in
# the history or a refused folder.
KEYS = ("id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "id_ecdsa_sk", "id_ed25519_sk")   # what ssh-keygen names a private key


def _any_case(pattern):
    """The exclude pattern that matches in any case: each letter as a class, "*_rsa" -> "*_[Rr][Ss][Aa]" ("!", "/", "*"
    and the rest stay as they are; the patterns here hold no classes of their own)."""
    return "".join(f"[{c.lower()}{c.upper()}]" if c.isalpha() else c for c in pattern)


SKIP = (*map(_any_case, (".env*", "!.env.example", "!.env.sample", "!.env.template", "*.p12", "*.pfx", "*_rsa", "*_dsa",
                         "*_ecdsa", "*_ed25519",
                         # a key and its copies with a suffix after a dot (id_rsa.bak), not a file that only starts like one
                         # (id_rsa_parser.py); the public half is taken back
                         *KEYS, *(k + ".*" for k in KEYS), "!id_*.pub", ".netrc", ".pypirc", "credentials.json")),
        ".claude/settings.local.json", "node_modules/", "__pycache__/", ".claude/worktrees/", ".DS_Store")


def number(sess):
    """The owner's own number of executors for the session: a whole number from 1 ("default" and solo are not one)."""
    n = (sess or {}).get("parallel")
    return isinstance(n, int) and not isinstance(n, bool) and n >= 1 and not (sess or {}).get("solo")


def _open(st, sess):
    """The session's card still stands: on a holder that is not gone (a card on a hub that was removed, or taken off its
    list by anything but an answer, is nobody's: the mark repo_ask must not keep the session from being asked again). A
    hub that is closed is between two starts, not gone: its card waits there for him, and a number set meanwhile must
    not carry a second card to the session itself."""
    rid = sess.get("repo_ask")
    return bool(rid) and any(a.get("request_id") == rid for h in st["sessions"].values()
                             if h.get("state") not in ("removed", "failed") for a in h.get("asks") or [])


def wanted(st, sess):
    """The owner gave this session a number of executors (number) and its folder the core found not to be git
    (solo_auto), not the hub's own (hub_folder: the daemon's fact), git answers for it, and no card is open for it."""
    sess = sess or {}
    return bool(sess.get("cwd")) and sess.get("state") not in minihub.GONE and minihub.lead(sess) and number(sess) \
        and minihub.auto_code(sess.get("solo_auto")) == "none" and not sess.get("folder_error") \
        and not sess.get("hub_folder") and not _open(st, sess)


def is_card(ask):
    """The ask is the card of this module."""
    return (ask.get("hubbus") or {}).get("kind") == KIND


def others(st, sess):
    """The other live sessions of the hub that work in this folder or inside it (one way, like the daemon's
    uncommitted(): a session whose folder is above does not use this one). Its own executors and a critic are not
    among them."""
    top, me = sess.get("cwd"), sess["name"]
    return sorted(n for n, s in st["sessions"].items()
                  if n != me and s.get("cwd") and s["state"] not in minihub.GONE and executors._inside_text(s["cwd"], top)
                  and not executors.reader(st, s) and not (s.get("role") == "executor" and s.get("raised_by") == me))


def form(lang, name, cwd, also):
    """The ask's input and the labels by which the answer is told: {"input": …, "labels": {"yes": …, "no": …}}."""
    t = lambda key, **p: i18n.tr(lang, key, **p)  # noqa: E731
    question = t("core.minihub.repo_question", name=name, cwd=cwd)
    if also:
        question += " " + t("core.minihub.repo_others", who=", ".join(also))
    labels = {YES: t("core.minihub.repo_yes"), NO: t("core.minihub.repo_no")}
    options = [{"label": labels[YES], "description": t("core.minihub.repo_yes_why", name=name,
                                                        skipped=t("core.minihub.repo_yes_skipped"))},
               {"label": labels[NO], "description": t("core.minihub.repo_no_why", name=name)}]
    # buttons only: words never answer this card (the page shows no field of its own answer: options_only)
    return {"input": {"questions": [{"question": question, "header": t("core.minihub.repo_header"),
                                     "multiSelect": False, "options_only": True, "options": options}]}, "labels": labels}


def ask(st, ev, sess):
    """Open the card for sess (wanted checked by the caller)."""
    from core import reducer
    withdraw(st, sess["name"])   # a gone card of the session (its hub went, a list was cleared) leaves no ask or mark behind
    hub = st["sessions"].get(reducer._hub(st) or "")
    carrier = hub if hub and hub["state"] != "removed" else sess
    card = form(i18n.state_lang(st) or i18n.SOURCE, sess["name"], sess["cwd"], others(st, sess))
    request_id = f"repo:{sess['name']}:{ev['seq']}"
    carrier.setdefault("asks", []).append({
        "id": f"q{ev['seq']}", "request_id": request_id, "tool": "AskUserQuestion", "input": card["input"],
        "interactive": True, "since": ev["ts"],
        "hubbus": {"kind": KIND, "labels": card["labels"], "session": sess["name"], "of": carrier["name"]}})
    questions.asked(st, ev, carrier, carrier["asks"][-1])
    sess["repo_ask"] = request_id


def withdraw(st, name):
    """The card of session name is not needed any more (it moved, git sees a repo there now): it goes, nothing is asked."""
    sess = (st.get("sessions") or {}).get(name)
    if not sess or not sess.get("repo_ask"):
        return
    for holder in st["sessions"].values():
        for a in list(holder.get("asks") or []):
            if a.get("request_id") == sess["repo_ask"]:
                holder["asks"].remove(a)
                st["owner"]["reminders"].pop(f"q:{holder['name']}:{a['request_id']}", None)
    sess.pop("repo_ask", None)


def answered(st, ev, ask, pick, actions):
    """The owner pressed a button of the card, closed it or wrote words (busstate.card_answered has already taken the card
    off its holder). Only «Yes» does something, and only while it still holds: the session lives, its folder is the one
    asked about and still not git, and the owner's number for it still stands (it went back to 0 or "default": no)."""
    name = ask["hubbus"].get("session")
    sess = st["sessions"].get(name or "")
    if sess is None:
        return
    sess.pop("repo_ask", None)
    if pick != YES or sess["state"] in minihub.GONE or minihub.auto_code(sess.get("solo_auto")) != "none" \
            or sess.get("folder_error") or not sess.get("cwd") or not number(sess) or sess.get("hub_folder"):
        return
    sess["repo_job"] = True   # until the job's end (made): the half-made repository git shows meanwhile is not a new reason
    actions.append({"do": "repo_make", "session": None, "name": name, "cwd": sess["cwd"], "of": ev["seq"]})


def made(st, ev, data):
    """session.repo_made (the core, after the background work): ok — the repository stands (or git saw one already: the
    next folder check says so and the session switches); not ok — git's line or the size refusal in why, told to the
    owner; the session stays alone. Actions for the daemon. The job is over (of: its «Yes»; a start-up sweep has none and
    leaves the mark: its folder check is still to come, reducer session.folder)."""
    sess = st["sessions"].get(ev.get("entity") or "")
    if sess is not None and data.get("of") is not None:
        sess.pop("repo_job", None)
    if sess is None or data.get("ok"):
        return []
    lang, name = i18n.state_lang(st) or i18n.SOURCE, sess["name"]
    why = str(data.get("why") or "")[:300]
    return [{"do": "owner_notice", "session": None, "source": "minihub", "about": name, "id": f"repo:{name}",
             "title": i18n.tr(lang, "core.minihub.repo_failed_title", name=name),
             "text": i18n.tr(lang, "core.minihub.repo_failed_text", name=name, why=why)}]
