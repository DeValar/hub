"""Codex (experimental): a session's thread map, sessions/<name>/codex-threads.json — {core session id: Codex thread id},
a plain JSON object (the same format since the first Codex host: an older core reads what this one writes).

One reader for everyone: the host (resume: which thread continues the conversation), `hub take`, the engine switch back to
Claude (core/daemon.codex_only), the orphans of a previous hubd life (hosts/codex_life) and a Codex subagent's steps
(core/subagents). The host is the one writer.

Three outcomes of a read, kept apart:
- no file — the session never ran on Codex: {};
- damaged (not JSON, not an object) — Damaged; nothing in it can be continued, so the host starts a new thread, and its
  write sets the file aside next to it (codex-threads.json.damaged-<ns>) instead of writing over it;
- the file is there and cannot be read now (a lock, a full disk, a network folder) — OSError: hubd holds a resume
  until it reads (core/daemon.wait_codex_map, at most CODEX_MAP_WAIT, then a new thread) rather than start a new thread
  at once, and the host's write keeps the map as it is (the host holds the new link and writes it at the next try).
Those that only look (take, codex_only, the orphans, the steps) take a map they cannot read as no map."""
import glob
import json
import os
import tempfile
import time

import platforms

NAME = "codex-threads.json"
DAMAGED = ".damaged-"


class Damaged(ValueError):
    """The map is there but is not a JSON object."""


def path(state_dir, name):
    return os.path.join(state_dir, "sessions", name, NAME)


def paths(state_dir):
    """Every session's map in the state folder."""
    return glob.glob(os.path.join(glob.escape(state_dir), "sessions", "*", NAME))


def load(file):
    """The map of this file: {} — none; Damaged — not a JSON object; OSError — cannot be read now."""
    try:
        with open(file, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        return {}
    try:
        got = json.loads(raw.decode("utf-8"))
    except ValueError as e:   # also bytes that are not UTF-8 (UnicodeDecodeError)
        raise Damaged(str(e)) from None
    if not isinstance(got, dict):
        raise Damaged(f"not an object: {type(got).__name__}")
    return got


def read_quiet(file):
    """The map for a reader that only looks: one it cannot read now or a damaged one is no map."""
    try:
        return load(file)
    except (OSError, ValueError):
        return {}


def read(state_dir, name):
    return read_quiet(path(state_dir, name))


def thread_of(state_dir, name, session_id):
    """The Codex thread of this core session id, or None (also when the map cannot be read: for those that only look)."""
    got = read(state_dir, name).get(session_id) if session_id else None
    return got if isinstance(got, str) and got else None


def remember(state_dir, name, links):
    """Add links ({core session id: thread id}) to the session's map, keeping the others. A damaged map is set aside first;
    one that cannot be read now raises OSError and stays as it is. Written through a temporary file of its own (no other
    write and no leftover shares its name) and replaced at once; nothing new — nothing written."""
    file = path(state_dir, name)
    try:
        known = load(file)
    except Damaged:
        platforms.current.replace(file, f"{file}{DAMAGED}{time.time_ns()}")   # kept for whoever wants the old links back
        known = {}
    if all(known.get(k) == v for k, v in links.items()):
        return
    folder = os.path.dirname(file)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=NAME + ".", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({**known, **links}, f)
        platforms.current.replace(tmp, file)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
