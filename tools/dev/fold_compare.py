"""Fold a stretch of the journal with two versions of the core and compare every decision: the proof that a refactor of
the fold (core/reducer.py and the modules it calls) left the behavior as it was.

    python3 tools/dev/fold_compare.py window <archive folder> <events.jsonl> [--days 7]
    python3 tools/dev/fold_compare.py code <git ref> <folder>
    python3 tools/dev/fold_compare.py fold <code folder> <events.jsonl> <out.json> [--state-every N] [--until SEQ]
    python3 tools/dev/fold_compare.py compare <a.json> <b.json>

window: the archives of the journal (journal-<a>-<seq>.jsonl, oldest first) from the `rotate` snapshot about --days ago to
the last archive, as one seq-contiguous file; the live journal is not taken (its last line may be half written). A gap
in seq is printed and fails it.
code: the tree of a git ref in a folder (git archive), the code a fold runs with.
fold: the snapshot on the first line restores the state, then every event is folded with the code of the folder, with
the verdict hubd wrote (the next line, reducer.verdicts). For each event one fingerprint: the actions and the refusal as
hubd records it — the text, forms.code_of and coretext.marks (a refusal compared by its text alone would hide a lost
code or a lost translation); for an event the journal holds rejected, also the refusal of a fold without the verdict
(the code that rejected it runs only then). The file and line in a core failure's text are left out: a move changes
them. The state's fingerprint is taken every --state-every events and at the end; a snapshot in the middle is folded as
an event, the state is not restored from it (that would hide a difference).
compare: the fingerprints of two folds; the first differing event and state are printed, so that the window between
the last state that matched and the first difference can be folded again with --state-every 1 --until SEQ (the state
and the decision at SEQ are written next to out.json).

The fold runs with a settings folder and a state folder of its own, temporary ones, and none of the caller's HUB_*
(a hub session has the live hub's): it never touches a live hub. A week is some 400 thousand events and half an hour
on a busy machine; run it with `nice -n 19`, two at a time at most.
"""
import argparse
import atexit
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROTATE = '"why":"rotate"'
WHERE = re.compile(r"[\w.-]+\.py:\d+")   # the file and line of a core failure: "(reducer.py:220)"


def _seq_of(line):
    m = re.match(r'\{"seq":(\d+),', line)
    return int(m.group(1)) if m else json.loads(line)["seq"]


def _ts_of(line):
    m = re.search(r'"ts":([\d.]+)', line[:200])
    return float(m.group(1)) if m else json.loads(line)["ts"]


def archives(folder):
    """The archive files, oldest first (by the seq in the name)."""
    found = glob.glob(os.path.join(folder, "journal-*-*.jsonl"))
    return sorted(found, key=lambda p: int(re.search(r"-(\d+)\.jsonl$", p).group(1)))


def rotate_line(path):
    """The `rotate` snapshot of an archive file: (line number, ts), or None."""
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f):
            if ROTATE in line[:300]:
                return i, _ts_of(line)
    return None


def window(folder, out, days=7.0, now=None):
    """Write the events from the `rotate` snapshot about `days` ago to the end of the last archive; returns (first
    seq, last seq, gaps)."""
    at = {"first": None, "last": None, "gaps": []}
    with open(out, "w", encoding="utf-8", newline="\n") as o:
        for path, line_no in _window_files(folder, days, now):
            with open(path, encoding="utf-8") as f:
                for i, line in enumerate(f):
                    if i >= line_no:   # a later file's rotate snapshot is an event of the journal too
                        _carry(line, at, o)
    return at["first"], at["last"], at["gaps"]


def _window_files(folder, days, now):
    """(path, line of its rotate snapshot), oldest first: the archive whose snapshot is the first within `days` of the
    end, and the ones after it."""
    every = archives(folder)
    if not every:
        raise SystemExit(f"no archive in {folder}")
    start = (_ts_of_last(every[-1]) if now is None else now) - days * 86400
    files = []   # newest first, back to the first one older than the window
    for path in reversed(every):
        got = rotate_line(path)
        if got:
            files.append((path, got[0], got[1]))
            if got[1] < start:
                break
    if not files:
        raise SystemExit(f"no archive with a rotate snapshot in {folder}")
    if len(files) > 1 and files[-1][2] < start:
        files.pop()   # the first one older than the window: the window starts at the next one
    return [(path, n) for path, n, _ in reversed(files)]


def _carry(line, at, out):
    """One line into the window, seq after seq: a repeat is left out, a gap noted."""
    seq, last = _seq_of(line), at["last"]
    if last is not None and seq <= last:
        return
    if last is not None and seq != last + 1:
        at["gaps"].append((last, seq))
    at["first"] = seq if at["first"] is None else at["first"]
    at["last"] = seq
    out.write(line if line.endswith("\n") else line + "\n")


def _ts_of_last(path):
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - (1 << 20)))
        tail = f.read().decode("utf-8", "replace").splitlines()
    return _ts_of(next(line for line in reversed(tail) if line.startswith('{"seq"')))


def code(ref, folder, repo=None):
    """The tree of a git ref in a folder."""
    repo = repo or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os.makedirs(folder, exist_ok=True)
    tar = subprocess.run(["git", "-C", repo, "archive", ref], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", folder], input=tar, check=True)


def plain(value, core):
    """A value as JSON, a text of the core with its marks and code (a str with spans is a coretext.Text)."""
    if isinstance(value, dict):
        return {str(k): plain(v, core) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v, core) for v in value]
    if isinstance(value, str):
        marks, code_ = core.marks(value), core.code_of(value)
        return {"text": str(value), "marks": marks, "code": code_} if marks or code_ else str(value)
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return repr(value)


def refusal(why, core):
    """A refusal as hubd records it in core.rejected (Hub.rejection): the text, the code, the marks."""
    if why is None:
        return None
    text, code_, marks = str(why), core.code_of(why), core.marks(why)
    if code_ == core.CORE_FAILURE:
        text = WHERE.sub("…", text)
        # the span's place and length follow the file name's length: the key and the arguments are compared
        marks = json.loads(WHERE.sub("…", json.dumps([m[2:] for m in marks], ensure_ascii=False)))
    return {"reason": text, "code": code_, "l10n": marks}


def fingerprint(actions, why, probe, core):
    """One event's decision: its actions and refusal, and the refusal of the fold without the verdict (probe)."""
    got = [plain(actions, core), refusal(why, core), probe]
    return hashlib.md5(json.dumps(got, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def state_print(state):
    return hashlib.md5(json.dumps(state, sort_keys=True, ensure_ascii=False, default=repr).encode()).hexdigest()[:16]


class Core:
    """The code of one version: the reducer and the two readers of a refusal's structure. Without a folder: the core
    already importable (a test)."""
    def __init__(self, folder=None):
        if folder:
            sys.path.insert(0, os.path.abspath(folder))
            for name in [n for n in sys.modules if n == "core" or n.startswith("core.")]:
                del sys.modules[name]
        from core import coretext, forms, journal, reducer
        self.reducer, self.forms = reducer, forms
        self.record_size = getattr(journal, "record_size", lambda e: 1)   # a code before records of several lines
        self.marks, self.code_of, self.CORE_FAILURE = coretext.marks, forms.code_of, forms.CORE_FAILURE
        self.self_check()

    def self_check(self):
        """A refusal that lost its code, or got another code, must not fingerprint as the same one."""
        text = "no such session"
        prints = {fingerprint([], why, None, self) for why in (text, self.forms.Why(text, "x1"),
                                                                self.forms.Why(text, "x2"))}
        if len(prints) != 3:
            raise SystemExit("fold_compare: a refusal's code does not reach its fingerprint")


def events_of(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def with_verdicts(events, size=lambda e: 1):
    """(event, known) as reducer.verdicts gives them, streaming: the next line holds the verdict; the first line of a
    record of several (size: the code's journal.record_size) is a rejected fact even when the rest was cut."""
    prev = None
    for e in events:
        if prev is not None:
            rejected = size(prev) > 1 or e["type"] == "core.rejected" and (e.get("data") or {}).get("of") == prev.get("seq")
            yield prev, "rejected" if rejected else "accepted"
        prev = e
    if prev is not None:
        yield prev, "rejected" if size(prev) > 1 else None


def fold(core, events, state_every=1000, until=None, dump=None):
    """{"n", "events": [[seq, type, fingerprint]], "states": [[seq, fingerprint]], "errors"} of the events."""
    reducer = core.reducer
    events = iter(events)
    state = reducer.restore(next(events))
    out = {"n": 0, "events": [], "states": [], "errors": []}
    for e, known in with_verdicts(events, core.record_size):
        probe = None
        if known == "rejected":   # the code that rejected it runs only without the verdict
            _, acts, why = reducer.reduce(reducer.copy_state(state), json.loads(json.dumps(e)))
            probe = [plain(acts, core), refusal(why, core)]
        try:
            state, actions, why = reducer.reduce(state, e, known)
        except Exception as x:  # noqa: BLE001 — a crash of the fold is a difference, not the end of it
            out["errors"].append([e.get("seq"), e.get("type"), repr(x)[:300]])
            actions, why = [], f"crash: {type(x).__name__}"
        out["n"] += 1
        out["events"].append([e.get("seq"), e.get("type"), fingerprint(actions, why, probe, core)])
        if out["n"] % state_every == 0:
            out["states"].append([e.get("seq"), state_print(state)])
        if until is not None and e.get("seq") == until:
            if dump:
                _dump(dump, e, state, actions, why, core)
            break
    out["states"].append([out["events"][-1][0] if out["events"] else None, state_print(state)])
    return out


def _dump(path, e, state, actions, why, core):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"event": e, "actions": plain(actions, core), "refusal": refusal(why, core), "state": state}, f,
                  ensure_ascii=False, sort_keys=True, indent=1, default=repr)


def compare(a, b):
    """The lines of what differs; empty when both folds decided alike."""
    lines = []
    if a["n"] != b["n"]:
        lines.append(f"events folded: {a['n']} and {b['n']}")
    bad = [(x, y) for x, y in zip(a["events"], b["events"]) if x != y]
    if bad:
        x, y = bad[0]
        lines.append(f"{len(bad)} events decided otherwise; the first: seq {x[0]} {x[1]} ({x[2]} and {y[2]})")
    states = [(x, y) for x, y in zip(a["states"], b["states"]) if x != y]
    if states:
        before = [x for x, y in zip(a["states"], b["states"]) if x == y and x[0] < states[0][0][0]]
        lines.append(f"{len(states)} state prints differ; the first at seq {states[0][0][0]}, the last that matched: "
                     f"{before[-1][0] if before else 'none'}")
    for name, got in (("a", a), ("b", b)):
        if got["errors"]:
            lines.append(f"{name}: {len(got['errors'])} crashes of the fold; the first: {got['errors'][0]}")
    return lines


def _own_folders():
    """A settings folder and a state folder of the fold's own, whatever the environment says (a hub session has the
    live hub's): no live hub is read or written, and two folds read the same settings."""
    for var in [k for k in os.environ if k.startswith("HUB_")]:
        os.environ.pop(var)
    os.environ["HUB_LANG"] = "en"   # one language for both folds, whatever the machine's
    for var in ("HUB_CONFIG_DIR", "HUB_STATE_DIR"):
        os.environ[var] = folder = tempfile.mkdtemp(prefix="fold-compare-")
        atexit.register(shutil.rmtree, folder, True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("window")
    w.add_argument("folder")
    w.add_argument("out")
    w.add_argument("--days", type=float, default=7.0)
    c = sub.add_parser("code")
    c.add_argument("ref")
    c.add_argument("folder")
    f = sub.add_parser("fold")
    f.add_argument("code")
    f.add_argument("events")
    f.add_argument("out")
    f.add_argument("--state-every", type=int, default=1000)
    f.add_argument("--until", type=int)
    m = sub.add_parser("compare")
    m.add_argument("a")
    m.add_argument("b")
    a = p.parse_args(argv)
    os.umask(0o077)   # a window and a dump are a copy of the owner's journal: for the user only, as the journal is
    if a.cmd == "window":
        first, last, gaps = window(a.folder, a.out, a.days)
        print(f"seq {first}..{last}" + "".join(f"\nGAP {x} {y}" for x, y in gaps))
        return 1 if gaps else 0
    if a.cmd == "code":
        code(a.ref, a.folder)
        return 0
    if a.cmd == "fold":
        _own_folders()
        dump = a.out + ".at.json" if a.until is not None else None
        got = fold(Core(a.code), events_of(a.events), a.state_every, a.until, dump)
        with open(a.out, "w", encoding="utf-8") as o:
            json.dump(got, o)
        print(f"folded {got['n']} events, {len(got['errors'])} crashes")
        return 0
    with open(a.a, encoding="utf-8") as fa, open(a.b, encoding="utf-8") as fb:
        lines = compare(json.load(fa), json.load(fb))
    print("\n".join(lines) or "the same decisions and states")
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
