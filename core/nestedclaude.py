"""Which `claude` a command of the hub finds, in one place: a session's own commands get the wrapper (hosts/nested/claude)
first in PATH with the session's set; a command the hub starts for a session outside its process (`hub run`, a schedule
job's command or pre-check) gets the same claude and the same set, and one with no session behind it — the hub's claude.

- `session()` — at a session's start (hosts/streamjson): the variables of its environment. The set goes into
  `<state>/sessions/<name>/nested-flags.json`, the claude it runs and its denials into LAUNCHED beside it. No sign-in in
  either: a job's comes from core/profiles.job_env.
- `job()` — the environment of a command the hub starts itself. A session at work: the claude it runs and the set it was
  started with. One with no process (asleep, renamed, not started since an update), or a version gone from the disk: what
  its next start would take — the hub's claude, the set by its record now, in `sessions/<name>/job/`. A session on Codex
  has no claude of the hub and no wrapper, its jobs neither. No session (the owner's, the core's or a plugin's schedule
  job): the hub's claude by its folder in PATH, without a wrapper. The person's own claude (hub.json "claude_source":
  "local", HUB_CLAUDE) stays where PATH has it.
A path or settings the command names itself are its own: only the name `claude` is looked up in PATH."""
import json
import os
import shutil
import sys

import platforms
from core import catalog, engines, liaison, minihub, ownclaude, realclaude

SHIM = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hosts", "nested", "claude")
FLAGS = "nested-flags.json"
LAUNCHED = "nested-launch.json"   # {"claude": the path, "deny": [...]} of the session's last start
JOB = "job"   # the folder of a set put together for a job, beside the session's own
AT_WORK = ("idle", "busy", "dialog")   # the session has a process of the hub (held: the owner has it in a terminal)
KEYS = ("HUB_NESTED_FLAGS", "HUB_NESTED_DENY", "HUB_REAL_CLAUDE")


def session(state_dir, name, claude, env, flags, deny=()):
    """The variables a session's process gets: the wrapper first in PATH, its set as a file. claude — what the hub runs
    (the command's first word); flags — the session's own arguments; deny — the denials the nested one keeps too
    (core/minihub.deny)."""
    d = os.path.join(state_dir, "sessions", name)
    os.makedirs(d, exist_ok=True)
    # the hub itself may live in a session (eval runs): the wrapper out of PATH, the real claude past it
    base = realclaude.past_wrappers(env.get("PATH", ""))
    real = shutil.which(claude, path=base) or claude
    real = os.path.abspath(real) if os.sep in real else real
    catalog.write_private(os.path.join(d, FLAGS), own_set(flags))
    catalog.write_private(os.path.join(d, LAUNCHED), {"claude": real, "deny": list(deny)})
    return _wrapped(SHIM, state_dir, base, os.path.join(d, FLAGS), real, deny)


def own_set(flags):
    """The part of a session's arguments its nested claude gets too: its plugins and MCP servers."""
    return [x for i, f in enumerate(flags[:-1]) if f in ("--plugin-dir", "--mcp-config") for x in (f, flags[i + 1])]


def _wrapped(shim, state_dir, path, flags, real, deny):
    folder, extra = platforms.current.nested(shim, state_dir)
    return {**extra, "PATH": folder + os.pathsep + path, "HUB_NESTED_FLAGS": flags, "HUB_REAL_CLAUDE": real,
            **({"HUB_NESTED_DENY": json.dumps(list(deny), ensure_ascii=False)} if deny else {})}


def job(env, state_dir, st, name=None):
    """The environment env of a command the hub starts itself, with the claude of the session `name` (None — nobody's
    session) -> a new one. st is the core state."""
    sess = (st.get("sessions") or {}).get(name) if name else None
    if on_codex(sess):
        return env
    env = {k: v for k, v in env.items() if k not in KEYS}   # a hub started from a session: that session's are not a job's
    env["PATH"] = realclaude.past_wrappers(env.get("PATH", ""))
    command = ownclaude.command(state_dir)
    hubs = shutil.which(command[0], path=env["PATH"]) or command[0]
    if name and len(command) == 1:   # HUB_CLAUDE as a line of several words is not one program for the wrapper to run
        try:
            return _of_session(env, state_dir, st, name, sess, hubs)
        except OSError as e:   # Windows, the wrapper's folder is held: the clock and the other jobs go on (job_shell too)
            print(f"claude of a job of {name}: no wrapper ({e!r})", file=sys.stderr, flush=True)
    if ownclaude.owned(hubs, state_dir):
        env["PATH"] = os.path.dirname(hubs) + os.pathsep + env["PATH"]
    return _switches(env, hubs, state_dir)


def _of_session(env, state_dir, st, name, sess, hubs):
    d = os.path.join(state_dir, "sessions", name)
    launched = _read(os.path.join(d, LAUNCHED)) if (sess or {}).get("state") in AT_WORK else {}
    real, deny, flags = launched.get("claude"), launched.get("deny") or (), os.path.join(d, FLAGS)
    if not launched:
        flags, deny = _set_now(state_dir, name, sess), _denials(state_dir, st, sess or {})
    if not real or not os.path.isfile(real):
        real = hubs
    env = {"MCP_TIMEOUT": catalog.MCP_TIMEOUT, **env, **_wrapped(_shim(state_dir), state_dir, env["PATH"], flags, real, deny)}
    return _switches(env, real, state_dir)


def _set_now(state_dir, name, sess):
    """The file with the arguments of the set the session's next start would have (hosts/streamjson.session_command); ""
    — the wrapper's isolation alone: a session the core does not know, a deleted one (its record keeps the tools, but
    there is no next start), settings or a disk that fail. The tools come from the settings, as hubd takes them: the
    catalog of the core state has no keys of the servers."""
    if not sess or sess.get("state") == "removed":
        return ""
    try:
        cfg = catalog.config_or_last(state_dir)
        own = own_set(catalog.launch_flags(sess.get("tools") or [], cfg, catalog.build(cfg), sess.get("kind") or "work",
                                           sess.get("cwd"), sess.get("project") or "all", state_dir, os.path.join(name, JOB)))
        path = os.path.join(state_dir, "sessions", name, JOB, FLAGS)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        catalog.write_private(path, own)
        return path
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        print(f"claude of a job of {name}: its set is not put together ({e!r})", file=sys.stderr, flush=True)
        return ""


def _denials(state_dir, st, sess):
    """What the session's own next start would forbid it (core/reducer.spawn_action, hosts/streamjson.session_command)."""
    if sess.get("liaison"):
        return liaison.DENY
    if minihub.on(st, sess):
        profile = sess.get("profile") or (sess.get("session_id") if sess.get("role") == "agent" else None)
        keep = os.path.join(state_dir, "agents", profile, "CLAUDE.md") if profile else None
        return minihub.deny(sess.get("cwd"), keep=(keep, state_dir))
    return ("AskUserQuestion",) if minihub.boss(st, sess) else ()


def _shim(state_dir):
    """The wrapper by the pointer to the hub's code when this code is a layer: a command that goes on over several
    updates keeps a wrapper when the layer it began on is removed."""
    repo = os.path.dirname(os.path.dirname(os.path.dirname(SHIM)))
    code = os.path.join(state_dir, "code")
    same = os.path.realpath(code) == os.path.realpath(repo)
    return os.path.join(code, "hosts", "nested", "claude") if same else SHIM


def on_codex(sess):
    """The session's process is Codex: by its record, one of an older core — by its model (hosts/codex.MuxHost.half)."""
    sess = sess or {}
    return (sess.get("engine") or "") == engines.CODEX or \
        not sess.get("engine") and str(sess.get("model") or "").startswith(engines.CODEX_PREFIX)


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            got = json.load(f)
    except (OSError, ValueError):
        return {}   # not started since the update that brought the file
    return got if isinstance(got, dict) else {}


def _switches(env, real, state_dir):
    """Claude Code's own updates are off for the hub's copy only (core/ownclaude.switches): the person's claude gets
    back what the hub put into its processes, not what the person set."""
    if ownclaude.owned(real, state_dir):
        ownclaude.switches(env)
    else:
        for k in env.pop(ownclaude.MARK, "").split(","):
            if k in ownclaude.ENV:
                env.pop(k, None)
    return env
