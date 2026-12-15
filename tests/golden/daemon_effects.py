"""The effects of hubd on a fixed scenario, for a refactor of core/daemon.py: what it writes to the journal, what it asks
the host to do, its queue of deferred spawns after every tick, the files it leaves in its state folder. A move of code
must leave all of it byte for byte as main's code has it (tests/test_daemon_effects.py with HUB_TEST_DAEMON_EFFECTS=1
runs this file with main's tree and with this one).

    python3 tests/golden/daemon_effects.py > /tmp/effects.json   # the record of this tree's code

The scenario runs the whole tick of a real Hub with a constant clock and a host that only records:
- a spawn while Claude Code is not installed waits (core.claude_missing), and goes once the program is there;
- a spawn in a dark wake waits until the wake is full;
- a spawn while the modules with launch.env are not ready waits for them;
- a session's message, a turn, its result; a message to a session that is not there (rejected);
- facts through the mailbox (spool): from a hook, one forged (a core fact from a hook), one from a module;
- the journal rotated on the fly (a small rotate_bytes).
Paths under the scenario's folder are written as <root>: the folder is a temporary one.
"""
import contextlib
import hashlib
import json
import os
import sys
import tempfile
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VERSION = "print('2.1.300 (Claude Code)')\n"


class Host:
    """The host's calls recorded, not run: spawn answers "spawned", the rest "sent"; poll has nothing."""
    kind, screen_dialogs = "stream", False

    ACTIONS = ("spawn", "type", "respond", "recap", "compact", "mcp_status", "mcp_reconnect", "mcp_set", "mcp_login",
               "mcp_callback", "interrupt", "release", "end_tree", "kill", "halt")

    def __init__(self, claude, calls):
        self.claude, self.calls, self.up = [claude], calls, set()
        self.tool_flags = lambda **kw: []

    def __getattr__(self, do):
        if do not in self.ACTIONS:   # what hubd asks with a default (getattr(host, x, None)) stays at its default
            raise AttributeError(do)

        def call(name, **kw):
            self.calls.append([do, name, kw])
            if do == "spawn":
                self.up.add(name)
            elif do in ("kill", "end_tree"):
                self.up.discard(name)
            return "spawned" if do == "spawn" else "sent"
        return call

    def poll(self):
        return []

    def alive(self, name):   # a spawned session's process lives on
        return name in self.up

    def info(self, name):
        return None


def _plain(value, root):
    """A value as JSON, the scenario's folder as <root> and the hub's own folder (its plugins) as <repo>."""
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, default=repr)
    return json.loads(text.replace(json.dumps(root)[1:-1], "<root>").replace(json.dumps(ROOT)[1:-1], "<repo>"))


def files(state_dir, root):
    """The files of the state folder: name and hash, the scenario's folder in them as <root>."""
    out = []
    for d, _, names in os.walk(state_dir):
        for n in names:
            path = os.path.join(d, n)
            rel = os.path.relpath(path, state_dir).replace(os.sep, "/")
            with open(path, "rb") as f:
                body = f.read()
            if rel == "state.json":   # its byte offset in the journal follows the length of the tree's path
                body = json.dumps({k: v for k, v in json.loads(body).items() if k != "offset"}, sort_keys=True).encode()
            for place, name in ((root, b"<root>"), (ROOT, b"<repo>")):
                body = body.replace(json.dumps(place)[1:-1].encode(), name).replace(place.encode(), name)
            out.append([rel, hashlib.md5(body).hexdigest()[:12]])
    return sorted(out)


def journals(state, root):
    """The lines of the journal and its archives, each file's name first."""
    lines = []
    for d, _, names in sorted(os.walk(state)):
        for name in sorted(n for n in names if n.startswith("journal") and n.endswith(".jsonl")):
            with open(os.path.join(d, name), encoding="utf-8") as f:
                lines += [name] + [_plain(json.loads(x), root) for x in f]
    return lines


def record(root):
    """run() with hubd's prints kept off stdout, the journal's own clock (a rotation's snapshot) the scenario's, and the
    core's version (its plugins carry it: a commit in a git tree, none in a copy of one) left out."""
    from core import catalog, journal
    real, real_version = journal.time, catalog._git_version
    catalog._git_version = lambda *a, **k: None
    with contextlib.redirect_stdout(sys.stderr):
        try:
            return run(root, lambda clock: setattr(journal, "time", types.SimpleNamespace(
                **{n: getattr(time, n) for n in dir(time) if not n.startswith("_") and n != "time"}, time=clock)))
        finally:
            journal.time, catalog._git_version = real, real_version


def run(root, fix_clock=lambda clock: None):
    """{"ticks": [[label, delayed, calls]], "journal": [lines], "files": [[name, hash]]} of the scenario in root."""
    from core import daemon, spool
    from tests.fakes import exe
    state = os.path.join(root, "state")
    os.makedirs(state)
    claude = os.path.join(root, "bin", "claude")
    t = [1_000_000.0]

    def clock():
        return t[0]
    fix_clock(clock)
    calls, ticks = [], []
    hub = daemon.Hub(state, Host(claude, calls), registry_dir=os.path.join(root, "reg"), clock=clock,
                     rotate_bytes=30_000, mono=clock)   # the awake clock the same: no sleep is seen
    mods = {"ready": True}   # one module with launch.env: not ready while it is unset
    hub.modules.pending = lambda: [] if mods["ready"] else ["env-mod"]
    dark = [False]
    hub.dark_wake = lambda: dark[0]
    owner = {"channel": "cli", "owner": True}

    def tick(label, n=1, step=1.0):
        """n ticks; after each, the queue of deferred spawns in its own order (when each is due, from now) and the
        host's calls of that tick."""
        for i in range(n):
            t[0] += step
            hub.tick()
            ticks.append([f"{label} ({i + 1})", _plain([[round(w - t[0], 3), a] for w, a in hub.delayed], root),
                          _plain(calls, root)])
            calls.clear()

    rec = hub.record
    rec("session.requested", "a", {"cwd": root, "session_id": "s-a", **owner})
    tick("no claude: the spawn waits", 3)
    os.makedirs(os.path.dirname(claude), exist_ok=True)
    exe.script(claude, VERSION)
    tick("claude installed: it goes", 3)
    rec("session.started", "a", {})
    rec("message.received", None, {"to": "a", "text": "hello", "req": "r1", **owner})
    tick("a message: delivered")
    rec("turn.started", "a", {"marker": "m1"})
    rec("session.said", "a", {"text": "looking"})
    rec("turn.result", "a", {"result": "done", "num_turns": 2, "cost_usd": 0.1})
    rec("message.received", None, {"to": "ghost", "text": "x", "channel": "session", "sender": "a", "req": "r2"})
    tick("a turn and a message to no one")
    dark[0] = True
    rec("core.dark", None, {"on": True})
    rec("session.requested", "b", {"cwd": root, "session_id": "s-b", **owner})
    tick("a dark wake: the spawn waits", 3)
    dark[0] = False
    tick("the full wake: it goes", 4, daemon.DARK_POLL)
    mods["ready"] = False
    rec("session.requested", "c", {"cwd": root, "session_id": "s-c", **owner})
    tick("modules not ready: the spawn waits", 2, 0.5)
    mods["ready"] = True
    tick("modules ready: it goes", 2, 0.5)
    spool.put(hub.spool_dir, "session.compacted", "a", {"trigger": "auto"}, src="hook")
    spool.put(hub.spool_dir, "session.said", "a", {"text": "forged"}, src="hook")
    spool.put(hub.spool_dir, "module.fact", "a", {"module": "env-mod", "what": "x"}, src="module")
    # the files get names of their own order (the journal keeps a fact's file name: core/spool.FIELD; put's is the clock's)
    for i, n in enumerate(sorted(n for n in os.listdir(hub.spool_dir) if n.endswith(".json")), 1):
        os.replace(os.path.join(hub.spool_dir, n), os.path.join(hub.spool_dir, f"{i:020d}-1-a.json"))
    tick("the mailbox: a hook's fact, a forged one, a module's")
    for i in range(12):
        rec("session.said", "a", {"text": f"line {i} " + "x" * 2000})
    tick("the journal over rotate_bytes: rotated", 2)
    hub.snapshot("stop")
    return {"ticks": ticks, "journal": journals(state, root), "files": files(state, root)}


if __name__ == "__main__":
    sys.path.insert(0, ROOT)
    import tests  # noqa: F401 — the machine's settings hidden, as in the test
    with tempfile.TemporaryDirectory() as d:
        json.dump(record(os.path.realpath(d)), sys.stdout, ensure_ascii=False, indent=1, sort_keys=True)
        sys.stdout.write("\n")
