"""The "who wrote to whom" flow from the journal for hours and days - for replaying the animation on the page (owner
request 2026-10-02: an animation of who wrote to whom from the journal, as animated dots and signals between them).

The live flow is built by views.Reader (from the messages in state). Here is a light reading of the journals, the archive
(journal-archive/) included, without folding: only the facts that show a sender and a recipient. An archive's events do
not change (journal.compact keeps its time) - its signals for the last week (WINDOW) are computed once and remembered,
and the facts read from it go to a file next to it (<archive>.flow.json): a restarted page does not read the archives again.
"""
import copy
import glob
import json
import os
import re
import threading
import time

import platforms
from core import corewrite, forms, journal, langdata, tools
# the label at line start (forms.LINE_HEAD). getattr: a process of v1.4.0 ("Files" during the update's self-check)
# imports this file with its own core.forms in memory, without LINE_HEAD: the same pattern from HEAD
# (tests/test_old_page_server)
LINE_HEAD = getattr(forms, "LINE_HEAD", re.compile(rf"(?m)^{forms.HEAD.pattern}"))

KINDS = ("core.snapshot", "message.received", "delegation.created", "turn.started", "turn.result", "session.requested",
         "schedule.set", "schedule.due", "session.remove_requested", "core.rejected", "session.started",
         "session.exited")

# the message signature the core prints to a session (reducer.MARKER): `[hub:mN]` (the id may have a tail: forms.MSG_TAIL),
# `[hub:mN <ru from> X, ...]` or the future `[hub:mN from X, ...]` (core/forms.py)
HEAD = forms.HEAD
OLD_WORDS = dict(langdata.legacy("flow_words"))   # the signature of earlier core versions
OLD_FROM = langdata.legacy("from")   # their label's preposition (forms.WORDS); not forms': a v1.4.0 process lacks it
HUB_WORDS = ("hub", *langdata.words("words", "hub"))   # the hub as an address, in any language (identity.HUB_WORDS)

def _origins(data):
    """Who wrote what the turn took: (the author of the turn's label, whether the lines glued to it (also) contain the
    owner's word). The author - owner, schedule, core, hub or a session name - by the label signature at the start of the
    turn (prompt_head, 200 characters; the signature counts whole, up to "," or "]"; words - core/forms.WORDS by
    preposition); without the Russian "from" - the owner (his message and task, as views._sender); a module and a
    plugin - core; no label or no signature at the start (a command has the label at the end, an also line is past 200
    characters) - None, "none"."""
    signed = {}
    # the signature counts only on a label at line start: that is how the core puts it (foreign text mid-line or quoted is text)
    for found in LINE_HEAD.finditer(data.get("prompt_head") or ""):
        prep, who = found.group(2), (found.group(3) or "").strip()
        if not prep or not who:
            kind = "owner"
        elif prep == OLD_FROM and who in OLD_WORDS:
            kind = OLD_WORDS[who]
        else:
            kind, name = forms.who_kind(prep, who)
            kind = name if kind == "session" else "core" if kind in ("module", "plugin") else kind
        signed.setdefault(found.group(1), kind)
    return signed.get(data.get("marker") or ""), any(signed.get(m) == "owner" for m in data.get("also") or [])


def _outside(d):
    """The node of a module or a plugin process - the same as in the live "Flow" (views._SENDER): not the owner."""
    if d.get("channel") != "plugin" or not d.get("sender"):
        return None
    from core.views import _SENDER   # views calls flow: nodes come from one table
    who = forms.outside_id(d["sender"])
    return _SENDER["module" if who.startswith("mod:") else "plugin"].format(name=who[4:])


class Turns:
    """Who a turn's result goes to (owner decision 2026-10-16: "-> You" only for what is addressed to him). The hub talks
    to the owner - its results go to him. For the others - to whoever started the turn: the owner's word (a message, an
    answer to a card, his task) - to him; a session's message or task - to it; the schedule and the core - to their
    nodes. The owner's word taken by the same turn (inserted mid-turn, glued lines) makes the turn his - like "new" in
    the fold (turn_owner); a turn without a label (Claude Code woke itself: the background finished) continues the
    previous one. A turn ends with a result or with the process (start, exit). One rule for the live "Flow"
    (views.Reader) and for history from the journal."""

    def __init__(self):
        self.to, self.busy = {}, set()

    def feed(self, e, hub):
        """A journal event in order; for a turn result with an answer - the addressee (or None: we do not know who started the turn)."""
        kind, name, d = e["type"], e.get("entity"), e.get("data") or {}
        if not name:
            return None
        if kind == "turn.started":
            who, owner = _origins(d)
            if name not in self.busy:
                self.busy.add(name)
                if who or d.get("marker"):   # a turn without a label - the same chain as the previous one
                    self.to[name] = "owner" if owner else who
            elif who == "owner" or owner:
                self.to[name] = "owner"
        elif kind in ("session.started", "session.exited"):
            self.busy.discard(name)
        elif kind == "turn.result":
            self.busy.discard(name)
            if tools.answered(d):
                to = "owner" if name == hub else self.to.get(name)
                return hub if to == "hub" else to
        return None


_TYPE = re.compile(rb'"type":"([^"]{1,80})"')   # the type is at the start of every line: {"seq":...,"ts":...,"src":...,"type":...
HEAD_BYTES = 300   # as core/shown; a line without a type there (a long src) is searched whole
_KIND_BYTES = frozenset(k.encode() for k in KINDS)
# the data fields of an event that signals() reads (besides the texts _slim turns into marks)
_FIELDS = {"session.requested": ("kind", "deliver", "sender", "channel"),
           "message.received": ("sender", "channel", "to"),
           "delegation.created": ("sender", "owner", "session", "channel"),
           "schedule.set": ("session",), "schedule.due": ("exit",), "core.rejected": ("type", "of")}


def _slim(e):
    """The event as signals() reads it: only the fields it takes, texts as the marks it needs (the file next to an
    archive keeps no message text). What the fold reads changed - FORMAT + 1."""
    kind, d = e["type"], e.get("data") or {}
    out = {"seq": e["seq"], "ts": e["ts"], "type": kind, "entity": e.get("entity")}
    if by := corewrite.author(e):
        out["by"] = by
    if kind == "core.snapshot":
        st = d.get("state")
        data = {"state": {"sessions": {n: {"kind": "hub"} for n, x in (st.get("sessions") or {}).items()
                                       if x.get("kind") == "hub"},
                          "schedule": {j: {"session": x["session"]} for j, x in (st.get("schedule") or {}).items()
                                       if x.get("session") and not x.get("command")}}} if st else {}
    elif kind == "turn.result":
        data = {"text": "+"} if tools.answered(d) else {}
    elif kind == "turn.started":   # of the turn's start only the labels at line start (_origins), not the text
        data = {k: d[k] for k in ("marker", "also") if k in d}
        if heads := "\n".join(m[0] for m in LINE_HEAD.finditer(d.get("prompt_head") or "")):
            data["prompt_head"] = heads
    else:
        data = {k: d[k] for k in _FIELDS.get(kind, ()) if k in d}
        if kind == "session.requested" and (task := str(d.get("task") or "").strip()[:1]):
            data["task"] = task
        if kind == "schedule.set" and d.get("command"):
            data["command"] = True
    out["data"] = data
    return out


def events(lines, snapshots=True):
    """The events of journal lines (bytes) that signals() takes, slimmed (_slim); the rest are not parsed."""
    for line in lines:
        kind = _TYPE.search(line, 0, HEAD_BYTES) or _TYPE.search(line)
        if not kind or kind[1] not in _KIND_BYTES or (not snapshots and kind[1] == b"core.snapshot"):
            continue
        try:
            e = _slim(json.loads(line))
        except (ValueError, KeyError, TypeError, AttributeError):   # not an event: no number, time or data
            continue
        yield e


def signals(lines, ctx=None, snapshots=True):
    """Signals from journal lines (bytes): fold() of their events."""
    return fold(events(lines, snapshots), ctx, snapshots)


def fold(evs, ctx=None, snapshots=True):
    """Signals {seq, ts, from, to, kind} from journal events (events()) - in order. ctx - what is known from earlier journals
    (the hub session's name, schedule jobs, open turns, the last event read - an event up to it is a copy rotation
    carried and is skipped; a snapshot is read anyway); it is extended. snapshots=False - without the state snapshots
    (only what goes on to the next journal is needed: its own snapshot gives the hub and the jobs anew). kind "gone"
    (from = to = the session) - the session was removed: from that moment it is not on the "Flow"; a rejected removal
    is not "gone"."""
    ctx = ctx if ctx is not None else {}
    hub, jobs, out = ctx.get("hub", "hub"), ctx.setdefault("jobs", {}), []
    turns = ctx.setdefault("turns", Turns())
    for e in evs:
        if e["type"] == "core.snapshot":
            if not snapshots:
                continue
        elif e["seq"] <= ctx.get("seq", 0):
            continue
        else:
            ctx["seq"] = e["seq"]
        kind, d, who = e["type"], e.get("data") or {}, e.get("entity")
        frm = to = what = None
        if kind == "core.snapshot" and d.get("state"):  # a new journal starts with a snapshot: who the hub is, whose jobs
            st = d["state"]
            hub = next((n for n, x in (st.get("sessions") or {}).items() if x.get("kind") == "hub"), hub)
            jobs.update({j: x["session"] for j, x in (st.get("schedule") or {}).items()
                         if x.get("session") and not x.get("command")})   # a command does not wake a session
        elif kind == "session.requested" and d.get("kind") == "hub":
            hub = who
        elif kind == "session.requested" and d.get("deliver") and str(d.get("task") or "").strip():
            # `hub session new <name> "<task>"` by the owner or the hub: the core makes the task a message to the session
            # (reducer._first_task); a working session's request (to the hub, or reviving its executor) is not drawn
            frm = d.get("sender") if d.get("channel") == "session" else _outside(d) or "owner"
            to, what = (who if d.get("channel") != "session" or frm == hub else None), "message"
        elif kind == "message.received":
            frm = d.get("sender") if d.get("channel") == "session" else _outside(d) or "owner"
            to = d.get("to") or hub
            to = hub if to in HUB_WORDS else to
            what = "message"
        elif kind == "delegation.created":
            frm, to, what = _outside(d) or d.get("sender") or ("owner" if d.get("owner") else hub), d.get("session"), "task"
        elif kind in ("turn.started", "turn.result", "session.started", "session.exited"):
            frm, to, what = who, turns.feed(e, hub), "result"
        elif kind == "schedule.set" and d.get("command"):
            jobs.pop(who, None)   # was a session's job, became a command - it wakes nobody
        elif kind == "schedule.set" and d.get("session"):
            jobs[who] = d["session"]
        elif kind == "schedule.due" and who in jobs and d.get("exit") != 0:   # 0 - the pre-check: nothing new, nobody was woken
            frm, to, what = "schedule", jobs[who], "message"
        elif kind == "session.remove_requested" and who:
            out.append({"seq": e["seq"], "ts": e["ts"], "from": who, "to": who, "kind": "gone"})
        elif kind == "core.rejected" and d.get("type") in ("session.remove_requested", "message.received",
                                                           "session.requested"):
            # what was rejected did not happen: neither "gone" nor an arrow for a repeat the fold did not accept (client_id, dedup_key)
            out = [s for s in out if s["seq"] != d.get("of")]
            ctx.setdefault("rejected", set()).add(d.get("of"))   # for a reader that continues in parts: from earlier chunks too
        if frm and to and frm != to:
            mod = corewrite.author(e)   # a module's core.write line - the page draws the signal dashed
            out.append({"seq": e["seq"], "ts": e["ts"], "from": frm, "to": to, "kind": what, **({"mod": mod} if mod else {})})
    ctx["hub"] = hub
    return out


WINDOW = 7 * 86400   # the replay on the page goes back no further than a week: older ones are not kept in memory
LEAD = 2   # archives read before the window, for what goes on into it (a turn, the copies rotation carried)
# archive path -> (key: its mtime and the mtime of the archive before, the time from which the signals are kept, signals,
# ctx: what is known after it). The archives are read one after another, each from what the one before it left
# (_signals_of): a turn started archives earlier and ended in this one goes to whoever started it; the copies rotation
# carried are read once (the replay showed them several times). An archive earlier than the window keeps no
# signals, only its ctx; an archive more than LEAD before the window is not read at all
_archive = {}
# the current journal: {"key" - path and file, "offset" - how far it is read in whole lines, "at" and "head" - where the
# last read line starts and its first bytes (event number and time), "events" - what was read (events())} - a request
# reads only the tail (a journal of a hundred MB was parsed anew on every "Flow" request: tens of seconds under load) and
# folds the events from what the archives left
_current = {}
# what was read goes to files: an archive's events next to it (an archive does not change), the current journal's into
# cache/ - a restarted page does not read a week of journals again (02.12: 50 s of "loading the log" on the first period
# chosen after a restart, 1.2 GB of archives and a journal of 65 MB); the label pattern is in the key: the labels of a
# turn's start are kept as _origins reads them
SIDE = ".flow.json"
CURRENT = os.path.join("cache", "flow-journal.json")
FORMAT = [1, LINE_HEAD.pattern]
# the current journal's file is written again once this much more of the journal is read (each new event rewrote it
# whole) and at the page's start: a restart parses at most this tail
SAVE_EVERY = 4 << 20
PROBE = 64   # bytes of the last line's start for checking: the snapshot line is tens of MB, we neither hold it whole nor reread it
_current_lock = threading.Lock()
_archive_lock = threading.Lock()


def history(state_dir, since_ts, now=None):
    """Signals since since_ts: archive journals (cached by mtime) and the current one, each read on from what the earlier
    ones left; the hub and the jobs are taken from the snapshot at a journal's start. An archive without a snapshot (not
    from rotation) gives the hub and the jobs from the archives before it."""
    now = time.time() if now is None else now
    keep = min(since_ts, now - WINDOW)
    with _archive_lock:   # the page's threads: one reads what is not read yet, the others wait for it
        out, ctx = _archives(state_dir, since_ts, keep)
    current = _current_signals(os.path.join(state_dir, "journal.jsonl"), ctx)
    return out + [s for s in current if s["ts"] >= since_ts]


def prepare(state_dir, now=None):
    """The page's start, in the background: the files of what "Flow" reads for a week (the archives' events next to them,
    the current journal's in cache/) are written ahead, so the first period chosen does not wait for the journals to be
    parsed (after an update - a week of archives, a minute under load). Nothing stays in memory."""
    now = time.time() if now is None else now
    for tmp in glob.glob(os.path.join(glob.escape(state_dir), journal.ARCHIVE, "*" + SIDE + ".*.tmp")) + \
            glob.glob(os.path.join(glob.escape(state_dir), glob.escape(CURRENT) + ".*.tmp")):
        try:   # a write cut off by a stop of the page: an hour old - not of a neighbouring process
            if os.path.getmtime(tmp) < now - 3600:
                os.remove(tmp)
        except OSError:
            pass
    listed, first = _listed(state_dir, now - WINDOW)
    for p, _ in listed[max(0, first - LEAD):]:
        with _archive_lock:   # a request reading the same archive meanwhile waits for one archive, not for all
            try:
                if not _starts(p + SIDE, _side_key(os.stat(p))):   # a written file is not parsed to be checked
                    _events_of(p)
            except FileNotFoundError:
                continue
    with _current_lock:
        held = bool(_current)
        _current_events(os.path.join(state_dir, "journal.jsonl"), save=True)
        if not held:
            _current.clear()


def _listed(state_dir, keep):
    """The archives with their mtime, oldest first, and the index of the first one in the window from keep."""
    listed = []
    for p in journal.archives(state_dir):
        try:
            listed.append((p, os.path.getmtime(p)))
        except OSError:   # removed while we were looking
            continue
    return listed, next((i for i, (_, mtime) in enumerate(listed) if mtime >= keep), len(listed))


def _archives(state_dir, since_ts, keep):
    """The archives' signals since since_ts and what the last one left. Reading starts LEAD archives before the
    first one in the window, from an empty ctx: the archives of months (tens of GB) are not read for a week."""
    listed, first = _listed(state_dir, keep)
    out, ctx, seen = [], {}, set()
    for i, (p, mtime) in enumerate(listed):
        if i < first - LEAD:
            continue
        # its time and the time of the archive before it: flat, not the chain of all keys before (hundreds of nested
        # tuples compared on every request)
        key, got = (mtime, listed[i - 1][1] if i else None), _archive.get(p)
        if not got or got[0] != key or got[1] > keep:
            try:
                got = _signals_of(p, ctx, key, keep, full=mtime >= keep)
            except FileNotFoundError:
                continue
        elif got[1] < keep:
            got = (key, keep, [s for s in got[2] if s["ts"] >= keep], got[3])
        _archive[p] = got   # the dict is shared by the page's threads
        seen.add(p)
        ctx = got[3]
        out += [s for s in got[2] if s["ts"] >= since_ts]
    for gone in [k for k in list(_archive) if k not in seen]:   # removed or before the reading starts
        _archive.pop(gone, None)
    return out, ctx


def _signals_of(path, ctx, key, keep, full=True):
    """The cache entry of an archive read on from ctx (what the archives before it left; not changed): its signals from
    keep on and what is known after it. full=False - the archive is earlier than the window: no signals are needed, the
    state snapshots are not read."""
    ctx = copy.deepcopy(ctx)
    got = fold(_events_of(path), ctx, snapshots=full)
    ctx.pop("rejected", None)   # a rejection follows its fact in the same journal
    return key, keep, [s for s in got if s["ts"] >= keep] if full else [], ctx


def _events_of(path):
    """An archive's events (events()): from the file next to it (<archive>.flow.json) if it was written from this same
    archive (size and time: compaction keeps the time, scrub removes the file), otherwise by reading the archive - and
    the file is written for later. The journal that rotation has just made this archive was read as the current one:
    only the rest is read."""
    st = os.stat(path)   # the archive is gone - FileNotFoundError, as when reading it
    if saved := _load(path + SIDE, _side_key(st)):
        return saved["events"]
    with open(path, "rb") as f:
        st = os.fstat(f.fileno())   # what is read is this file: replaced meanwhile (compaction) - the next request reads anew
        got = _read_before(os.path.join(os.path.dirname(os.path.dirname(path)), "journal.jsonl"), f, st)
        got = got + list(events(f))
    _write(path + SIDE, {**_side_key(st), "events": got})
    return got


def _side_key(st):
    """What the file next to an archive is written from: the archive's size and time (and the format)."""
    return {"format": FORMAT, "size": st.st_size, "mtime": st.st_mtime_ns}


def _current_key(st):
    return {"format": FORMAT, "file": [st.st_dev, st.st_ino]}


def _starts(path, key):
    """Whether the file written by _write starts with key (its small fields go before the events): checked without
    parsing the events."""
    want = json.dumps(key, ensure_ascii=False, separators=(",", ":"))[:-1].encode() + b","
    try:
        with open(path, "rb") as f:
            return f.read(len(want)) == want
    except OSError:
        return False


def _load(path, key):
    """The file written by _write from key, if its events are whole events (a broken one is read anew), or None."""
    if not _starts(path, key):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return None
    evs = saved.get("events") if isinstance(saved, dict) else None
    if isinstance(evs, list) and all(isinstance(e, dict) and isinstance(e.get("seq"), int)
                                     and isinstance(e.get("ts"), (int, float)) and isinstance(e.get("type"), str)
                                     and isinstance(e.get("data"), dict) for e in evs):
        return saved
    return None


def _read_before(journal_path, f, st):
    """The events of archive file f (st) read while it was the current journal journal_path (rotation renames the file):
    f is left where they end; nothing read - [], f at its start."""
    with _current_lock:
        c = _current if _current.get("key") == (journal_path, st.st_dev, st.st_ino) else _saved(journal_path, st)
        if c and _same(f, st.st_size, c):
            f.seek(c["offset"])
            return c["events"]
    f.seek(0)
    return []


def _current_signals(path, seed=None):
    """Signals of the current journal - the same as reading it whole from seed (what the archives left): what was read is
    remembered, new whole lines are read on (a half-written one - next time)."""
    with _current_lock:   # the cache is shared by the page's threads
        evs = _current_events(path)
    return fold(evs, copy.deepcopy(seed or {}))


def _same(f, size, c):
    """What c read of a file is still in it: not shorter, the last read line's start is the same."""
    return size >= c["offset"] and (f.seek(c["at"]), f.read(len(c["head"])))[1] == c["head"]


def _current_events(path, save=False):
    """The current journal's events (under _current_lock): what was read (this process, or an earlier one - the file in
    cache/) and the new whole lines. A different file (rotation) or one shorter than what was read - from the start.
    The file in cache/ is written when SAVE_EVERY more is read, save - whenever something is."""
    try:
        f = open(path, "rb")
    except FileNotFoundError:
        _current.clear()
        return []
    with f:
        st = os.fstat(f.fileno())
        c, key = _current, (path, st.st_dev, st.st_ino)
        if c.get("key") != key:
            c.clear()
            c.update(_saved(path, st) or {})
        if c.get("key") != key or not _same(f, st.st_size, c):
            c.clear()   # a different file, or what was read is no longer the same (the file was shortened and appended to)
            c.update(key=key, offset=0, at=0, head=b"", events=[], saved=0)
        f.seek(c["offset"])
        read = [0, c["at"], c["head"]]

        def whole():
            for line in f:
                if not line.endswith(b"\n"):
                    return   # a half-written line
                read[1:] = c["offset"] + read[0], line[:PROBE]
                read[0] += len(line)
                yield line
        new = list(events(whole()))
        if read[0]:
            c["events"] = c["events"] + new   # a new list: a neighbouring request may be folding the previous one
            c["offset"] += read[0]
            c["at"], c["head"] = read[1:]
        if c["offset"] != c["saved"] and (save or c["offset"] - c["saved"] >= SAVE_EVERY):
            _write(os.path.join(os.path.dirname(path), CURRENT),
                   {**_current_key(st), "offset": c["offset"], "at": c["at"], "head": c["head"].decode("latin-1"),
                    "events": c["events"]})
            c["saved"] = c["offset"]
        return c["events"]


def _saved(path, st):
    """What a page process read of journal file st (its cache/ file), or None."""
    saved = _load(os.path.join(os.path.dirname(path), CURRENT), _current_key(st))
    if not saved or not isinstance(saved.get("offset"), int) or not isinstance(saved.get("at"), int) \
            or not isinstance(saved.get("head"), str):
        return None
    try:
        head = saved["head"].encode("latin-1")
    except UnicodeEncodeError:
        return None
    return {"key": (path, st.st_dev, st.st_ino), "offset": saved["offset"], "at": saved["at"], "head": head,
            "events": saved["events"], "saved": saved["offset"]}


def _write(path, data):
    """data to path through a temporary file; a read-only folder - read again next time."""
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        platforms.current.replace(tmp, path)
    except (OSError, ValueError, TypeError):
        try:
            os.remove(tmp)
        except OSError:
            pass
