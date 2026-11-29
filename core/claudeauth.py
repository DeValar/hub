"""Whether Claude Code is signed in — its own `claude auth status` (JSON). The page's «Setup» (modules/setup) and the host
before a new hub's spawn (hosts/streamjson signed_in) ask the same. No model call and no network for the answer (probe on
2.1.309): no sign-in is exit 1 with loggedIn false; a saved login, a key in its settings or the environment, a cloud
provider — loggedIn true."""
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading

KEYS = ("loggedIn", "authMethod", "email", "orgName", "subscriptionType")


def status(claude, env=None, cwd=None, timeout=60):
    """-> {loggedIn, authMethod, email?, …} or None when it gives no JSON (an older Claude Code, a crash, a timeout):
    unknown, not «signed out». cwd — the folder whose project settings count (a session's). The output goes to a file,
    not a pipe: on Windows a timeout kills the program, and a descendant holding a pipe (claude.cmd → node) would keep
    the read waiting with no limit — in hubd's tick."""
    import platforms
    with tempfile.TemporaryFile() as out:
        try:
            p = subprocess.Popen(list(claude) + ["auth", "status"], stdin=subprocess.DEVNULL, stdout=out,
                                 stderr=subprocess.DEVNULL, env=env, cwd=cwd, **platforms.current.apart())
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        try:
            p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                platforms.current.kill_detached(p, hard=True)   # with its descendants (its own group: apart)
            except Exception:  # noqa: BLE001 — «unknown», never a failed spawn
                p.kill()
            p.wait()
            return None
        out.seek(0)
        text = out.read().decode("utf-8", "replace")
    m = re.search(r"\{.*\}", text, re.S)
    try:
        got = json.loads(m.group(0)) if m else None
    except ValueError:
        return None
    if not isinstance(got, dict) or not isinstance(got.get("loggedIn"), bool):
        return None
    return {k: got[k] for k in KEYS if isinstance(got.get(k), (str, bool))}


SALT = "login-salt.json"   # in the state folder: this hub's random value the login ids are hashed with (login_salt)
_SALT_LOCK = threading.Lock()
_SALTS = {}   # path -> the value read or made: it never changes once made
_UNREAD = set()   # paths whose salt could not be read: told once


def login_salt(state_dir):
    """This hub's random value for login_id, made on the first need (0600): an id written to the journal, a bug report
    or an export does not confirm a guessed email. Only the stream host of hubd makes it. None — it cannot be read or
    made: no id, the limits as before."""
    path = os.path.join(state_dir, SALT)
    with _SALT_LOCK:   # the reader threads of a fleet coming up ask at once: one value
        if path in _SALTS:
            return _SALTS[path]
        try:
            with open(path, encoding="utf-8") as f:
                got = json.load(f).get("salt")
            _UNREAD.discard(path)   # read again: a later failure is told again
        except (FileNotFoundError, ValueError, AttributeError):
            got = None   # none yet, or not whole: made anew
        except OSError as e:
            if path not in _UNREAD:   # once: a lasting cause (access, a folder in its place) keeps the limits as before
                _UNREAD.add(path)
                print(f"claudeauth: {path} cannot be read ({e.strerror or e!r}) — login ids are off until it can",
                      file=sys.stderr, flush=True)
            return None   # there but not readable now (no descriptors, access): not replaced, asked again next time
        if not (isinstance(got, str) and got):
            got = secrets.token_hex(16)
            try:
                from core import catalog
                catalog.write_private(path, {"salt": got})   # whole (a temp file and a replace), 0600
            except OSError:
                return None
        _SALTS[path] = got
        return got


def login_id(got, env, salt):
    """The login a process signed in as, for keeping its limits apart from another login's on a hub without an account
    pool (hosts/streamjson.login_of): a short keyed hash of the email and organisation of `status` (got) — one email
    in two organisations is two logins — else of the token in the process's environment; never the email or the
    token itself. None — not known (no answer, signed out, neither of them, no salt): its limits count as one login's,
    as before."""
    if not (got or {}).get("loggedIn") or not salt:
        return None
    email = str(got.get("email") or "").strip().lower()
    token = (env or {}).get("CLAUDE_CODE_OAUTH_TOKEN")
    seed = f"email:{email}\norg:{got.get('orgName') or ''}" if email else f"token:{token}" if token else None
    return hmac.new(salt.encode(), seed.encode(), hashlib.sha256).hexdigest()[:12] if seed else None
