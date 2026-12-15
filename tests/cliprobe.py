"""Parse a `hub` command line with the real bin/hub, doing nothing (13.11: the commands in the texts sessions read were held
only to the help's flag list, never to the parser; the forms of values — a list, `--about dN` — went unchecked).

    python3 tests/cliprobe.py < argvs.json   →  [[verdict, what], …] on stdout

The probe loads bin/hub into its own process (a state folder, hub.json and settings folder of its own, from a session),
on a fixture state: a hub, a mini-hub `notes` with its executor `notes-ci` asleep after handing in its task, and the
sessions `docs`, `api-x`. A fact the command would put into the core's mailbox, a program it would start, a request it
would send — each stops the command: that is "ok" (its words were taken). A refusal before that — "refused" and its
text; the help printed — "help". The core's own checks (who may, the state) are not run: those are the reducer's.
"""
import contextlib
import copy
import io
import json
import os
import random
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(REPO, "bin", "hub")


class Took(Exception):
    """The command got as far as doing something: its words were parsed."""


def fleet():
    """The fixture state and the names in it: {"mini": …, "executor": …, "task": dN of the executor's handed-in task}."""
    sys.path.insert(0, REPO)
    from tests.test_minihub import Wake
    w = Wake()
    w.setUp()
    w.minihub()
    did, mid = w.task()
    sub = w.done_and_asleep(did, mid)
    for name in ("maps", "geo"):   # the names the help's examples use
        w.ev("session.requested", name, cwd=f"/{name}", session_id=f"s-{name}", channel="cli", owner=True)
        w.ev("session.started", name)
    return w.st, {"mini": "notes", "executor": "notes-ci", "task": sub["id"], "parent": did, "message": mid}


def load(state, lang="en", outsider=None):
    """bin/hub as a module, on its own folders (the environment is set before it reads it at import); outsider — the
    environment of a plugin's or a module's process (OUTSIDERS)."""
    import importlib.machinery
    import importlib.util
    os.environ.update(HUB_STATE_DIR=state, HUB_CONFIG=os.path.join(state, "hub.json"),
                      HUB_CONFIG_DIR=os.path.join(state, "config"), HUB_CLI_WAIT="0", HUB_LANG=lang, HUB_NO_MODEL="1")
    for k in ("HUB_EXTENSION", "HUB_MODULE", "HUB_SCHEDULE_JOB"):
        os.environ.pop(k, None)
    os.environ.update(outsider or {})
    loader = importlib.machinery.SourceFileLoader("hub_cliprobe", HUB)
    hub = importlib.util.module_from_spec(importlib.util.spec_from_loader("hub_cliprobe", loader))
    loader.exec_module(hub)
    return hub


def stop(*a, **k):
    raise Took()


def probe(hub, st, argv, me):
    """(verdict, text) of one command line: ok | help | form (refused: the words do not fit the command) | refused (by
    the state or who asks) | crash."""
    hub.ME, hub.ARGV = me, []
    hub.REJECTED.clear()
    hub.REJECT_WHY.clear()
    asked, form = [], []
    real_usage, real_value, real_positive = hub.usage, hub.value_of, hub.positive
    real_misuse = getattr(hub, "misuse", None)   # a tree before it: the refusals are the help
    hub.usage = lambda words=None: asked.append(1) or real_usage(words)
    if real_misuse:
        hub.misuse = lambda words=None: form.append(1) or real_misuse(words)

    def value_of(words, flag):
        if flag in words and words.index(flag) + 1 >= len(words):
            form.append(1)
        return real_value(words, flag)

    def positive(text, flag, kind=float):
        try:
            return real_positive(text, flag, kind)
        except SystemExit:
            form.append(1)
            raise
    real_flags = hub.unknown_flags

    def unknown_flags(cmd, rest):
        try:
            return real_flags(cmd, rest)
        except SystemExit:
            form.append(1)
            raise
    hub.value_of, hub.positive, hub.unknown_flags = value_of, positive, unknown_flags
    from core import clihelp
    real_advice = getattr(clihelp.Help, "advice", None)
    if real_advice:
        clihelp.Help.advice = lambda self, *a, **k: form.append(1) or real_advice(self, *a, **k)
    hub.put = stop
    hub.current = lambda: copy.deepcopy(st)
    out, err = io.StringIO(), io.StringIO()
    from core import spool
    patches = [(subprocess, "run"), (subprocess, "Popen"), (subprocess, "check_output"), (subprocess, "call"),
               (os, "execv"), (os, "execvp"), (os, "execvpe"), (urllib.request, "urlopen"), (spool, "put")]
    saved = [(o, n, getattr(o, n)) for o, n in patches]
    for o, n in patches:
        setattr(o, n, stop)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            hub.main(list(argv))
        verdict = "help" if asked else "ok"
    except Took:
        verdict = "ok"
    except SystemExit as e:
        if e.code in (None, 0):
            verdict = "help" if asked else "ok"
        else:   # "form": the words do not fit the command (the refusals that name the form); "refused": the state, who
            verdict = "form" if form or asked else "refused"   # the help instead of the action: the words did not fit
            if isinstance(e.code, str):
                err.write(e.code)
    except Exception as e:  # noqa: BLE001 — a crash is a verdict too
        verdict = "crash"
        err.write(f"{type(e).__name__}: {e}")
    finally:
        for o, n, v in saved:
            setattr(o, n, v)
        hub.usage, hub.value_of, hub.positive, hub.unknown_flags = real_usage, real_value, real_positive, real_flags
        if real_misuse:
            hub.misuse = real_misuse
        if real_advice:
            clihelp.Help.advice = real_advice
    return verdict, (err.getvalue() + out.getvalue()).strip()[:2000]


CALLERS = {"owner": None, "hub": "hub", "agent": "notes", "executor": "notes-ci"}   # ME in one process
OUTSIDERS = {"plugin": {"HUB_EXTENSION": "x"}, "module": {"HUB_MODULE": "y"}}   # bin/hub reads them at import
DECIDED = {"accepted": (4242, None), "rejected": (4242, "refused by the probe")}


def recorded(hub, st, argv, me, verdict):
    """What one command does, all of it but the side effects: its exit code, stdout, stderr, the facts it puts into the
    core's mailbox (without the request's random id) and the programs, requests and execs it would start (each stops
    it). The core decides each fact as `verdict` says (DECIDED). The clock stands still: a text with ages is the same."""
    from core import forms, journal, spool
    hub.ME, hub.SRC, hub.ARGV = me, "session" if me else "cli", []
    hub.REJECTED.clear()
    hub.REJECT_WHY.clear()
    facts, effects = [], []
    seq, why = DECIDED[verdict]
    tick = [1000.0 + 3600]

    def clock():
        tick[0] += 0.001
        return tick[0]

    def put(_spool, kind, entity=None, data=None, src=None, **kw):
        facts.append([kind, entity, {k: v for k, v in (data or {}).items() if k != "req"}, src])

    def effect(name):
        def stop_(*a, **k):
            first = a[0] if a else None
            if isinstance(first, urllib.request.Request):   # what a request asks, not the object's address
                what = [first.get_method(), first.full_url]
            else:
                what = [str(x) for x in (first if isinstance(first, (list, tuple)) else a)][:12]
            effects.append([name, what])
            raise Took()
        return stop_
    ids = [0]

    def connect(_sock, address):
        effects.append(["connect", [str(x) for x in address] if isinstance(address, tuple) else [str(address)]])
        raise Took()

    def uuid4():   # ids the command makes (a session's, a group's, a job's) — the same on every record
        ids[0] += 1
        return uuid.UUID(int=ids[0])
    random.seed(0)
    patches = {(spool, "put"): put, (journal, "decided"): lambda *a, **k: (seq, why and forms.Why(why, "probe")),
               (journal, "mark"): lambda *a, **k: None, (time, "time"): clock, (uuid, "uuid4"): uuid4,
               # a wait runs on the standing clock, wall or awake: a sleep moves it, so a loop to a deadline ends at
               # once, alike
               (time, "monotonic"): clock, (time, "perf_counter"): clock,
               (time, "sleep"): lambda s: tick.__setitem__(0, tick[0] + max(0.0, s)),
               # a live hub's page on its port is not asked, whichever way a command connects
               (socket, "create_connection"): effect("connect"), (socket.socket, "connect"): connect,
               (socket.socket, "connect_ex"): connect,
               (secrets, "token_hex"): lambda n=16: uuid4().hex[:2 * n],
               (secrets, "token_urlsafe"): lambda n=16: uuid4().hex[:n], (os, "urandom"): lambda n: bytes(n)}
    patches.update({(o, n): effect(n) for o, n in ((subprocess, "run"), (subprocess, "Popen"),
                                                   (subprocess, "check_output"), (subprocess, "call"), (os, "execv"),
                                                   (os, "execvp"), (os, "execvpe"), (urllib.request, "urlopen"))})
    saved = [(o, n, getattr(o, n)) for o, n in patches]
    for (o, n), v in patches.items():
        setattr(o, n, v)
    hub.current = lambda: copy.deepcopy(st)
    speaker_language(me)
    out, err = io.StringIO(), io.StringIO()
    try:
        code = entry(hub, argv, out, err)
    finally:
        for o, n, v in saved:
            setattr(o, n, v)
    return {"exit": code, "out": out.getvalue(), "err": err.getvalue(), "facts": facts, "effects": effects}


def speaker_language(me):
    """The language a command speaks, as in its own process: a session's in English (the model reads it), the owner's
    in HUB_LANG — asked anew for each command (core/i18n.current caches it per process)."""
    from core import i18n
    if me:
        os.environ["HUB_SESSION"] = me
    else:
        os.environ.pop("HUB_SESSION", None)
    i18n._current, i18n._retry_at, i18n._owner, i18n._owner_retry = None, None, None, None


def entry(hub, argv, out, err):
    """bin/hub's own entry (its `if __name__ == "__main__"`): the output without control characters, a refused fact
    turns a success into exit code 1, sys.exit(text) prints the text and a newline to stderr. -> the exit code, or
    "effect" (the command started something), or "crash …"."""
    stdout, stderr = hub.Printable(out), hub.Printable(err)
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            try:
                hub.main(list(argv))
            except SystemExit as e:
                if hub.REJECTED and e.code in (None, 0):
                    return 1
                raise
            return 1 if hub.REJECTED else 0
    except Took:
        return "effect"
    except SystemExit as e:
        if isinstance(e.code, str):
            stderr.write(e.code + "\n")
            return 1
        return e.code or 0
    except Exception as e:  # noqa: BLE001 — a crash is an outcome too
        return f"crash {type(e).__name__}: {e}"[:300]


def corpus(lang):
    """The command lines the record runs: the commands of the texts sessions read and the help's examples, every
    command's --help, and each command bare, with an unknown flag and with a hanging --for."""
    from core import clihelp
    from tests import test_cli_texts
    names = names_cached()
    help_ = clihelp.load()
    lines = []
    for _, span in test_cli_texts.spans():
        argv = test_cli_texts.fill(span, names)
        if argv and argv[0] in help_.tops():
            lines.append(argv)
    for e in help_.entries:
        words = e.key.split()
        lines += [words + ["--help"], words, words + ["--zz"], words + ["--for"]]
    lines += [[], ["--help"], ["help"], ["--version"]]
    # `hub migrate` itself backs the folder up under the wall clock's date: its own tests hold it
    lines = [argv for argv in lines if argv[:1] != ["migrate"] or "--help" in argv]
    seen, out = set(), []
    for argv in lines:
        if json.dumps(argv) not in seen:
            seen.add(json.dumps(argv))
            out.append(argv)
    return out


_NAMES = {}


def names_cached():
    if not _NAMES:
        _NAMES.update(fleet()[1])
    return _NAMES


def record_main(env_name, lang):
    """One process of the record: the callers that share bin/hub's import (CALLERS, or one of OUTSIDERS)."""
    real, n = uuid.uuid4, iter(range(1, 1 << 30))
    uuid.uuid4 = lambda: uuid.UUID(int=next(n))   # the fixture's executor gets the same session id on every record
    try:
        st, _ = fleet()
    finally:
        uuid.uuid4 = real
    state = tempfile.mkdtemp(prefix="cliprobe-")
    os.makedirs(os.path.join(state, "config"))
    with open(os.path.join(state, "hub.json"), "w", encoding="utf-8") as f:
        json.dump({"critic": {"enabled": True}}, f)
    hub = load(state, lang, OUTSIDERS.get(env_name))
    callers = CALLERS if env_name == "in-process" else {env_name: None}
    places = [(json.dumps(p)[1:-1], name) for p, name in ((REPO, "<repo>"), (state, "<state>"),
                                                          (tempfile.gettempdir(), "<tmp>"))]   # the tree first: it may be in tmp
    out = {}
    for argv in corpus(lang):
        for who, me in callers.items():
            for verdict in DECIDED:
                got = json.dumps(recorded(hub, st, argv, me, verdict), ensure_ascii=False, sort_keys=True)
                for path, name in places:   # the run's own folders: another run has others
                    got = got.replace(path, name)
                out[json.dumps([who, lang, verdict, argv], ensure_ascii=False)] = json.loads(got)
    return out


def record(tree=REPO, timeout=1800):
    """{json of [caller, language, verdict, argv]: what the command did} over the whole corpus, each group of callers
    in a process of its own; tree — another copy of the hub (its own tests/cliprobe.py runs its bin/hub)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("HUB_")}
    env["TZ"] = "UTC"
    out = {}
    for group in ("in-process", *OUTSIDERS):
        for lang in ("en", "ru"):
            r = subprocess.run([sys.executable, os.path.join(tree, "tests", "cliprobe.py"), "--record-group", group,
                                lang], capture_output=True, text=True, encoding="utf-8", env=env, cwd=tree,
                               timeout=timeout)
            if r.returncode:
                raise RuntimeError(r.stderr[-3000:])
            out.update(json.loads(r.stdout))
    return out


def differences(a, b):
    """The lines of two records that differ: [(key, before, after)]."""
    return [(key, a.get(key), b.get(key)) for key in sorted(set(a) | set(b)) if a.get(key) != b.get(key)]


def main():
    if sys.argv[1:2] == ["--record-group"]:
        json.dump(record_main(sys.argv[2], sys.argv[3]), sys.stdout, ensure_ascii=False)
        return
    if sys.argv[1:2] == ["--record"]:   # --record <out.json> [<tree>]: the full record of a tree into a file
        rec = record(*(sys.argv[3:4] or [REPO]))
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False, indent=0, sort_keys=True)
        print(f"{len(rec)} lines")
        return
    if sys.argv[1:2] == ["--compare"]:   # --compare <before.json> <after.json>: the lines that differ
        with open(sys.argv[2], encoding="utf-8") as fa, open(sys.argv[3], encoding="utf-8") as fb:
            diff = differences(json.load(fa), json.load(fb))
        for key, before, after in diff:
            print(key, "\n  before:", json.dumps(before, ensure_ascii=False)[:800],
                  "\n  after: ", json.dumps(after, ensure_ascii=False)[:800])
        sys.exit(1 if diff else 0)
    jobs = json.load(sys.stdin)   # [{"argv": [...], "me": "notes"}, …]
    st, _ = fleet()   # first: the tests package sets the environment of its own when imported
    state = tempfile.mkdtemp(prefix="cliprobe-")
    os.makedirs(os.path.join(state, "config"))
    with open(os.path.join(state, "hub.json"), "w") as f:
        json.dump({"critic": {"enabled": True}}, f)
    hub = load(state)
    json.dump([probe(hub, st, j["argv"], j.get("me")) for j in jobs], sys.stdout)


def run(jobs, timeout=600):
    """The verdicts of jobs, from a process of its own (bin/hub sets its process up at import)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("HUB_")}
    r = subprocess.run([sys.executable, os.path.abspath(__file__)], input=json.dumps(jobs), capture_output=True,
                       text=True, encoding="utf-8", env=env, cwd=REPO, timeout=timeout)
    if r.returncode:
        raise RuntimeError(r.stderr[-2000:])
    return json.loads(r.stdout)


def names():
    """The fixture's names, for the texts' placeholders (the same fleet as main builds)."""
    return fleet()[1]


if __name__ == "__main__":
    sys.path.insert(0, REPO)
    main()
