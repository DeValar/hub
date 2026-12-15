"""The PIN of the Secrets tab (spec d3609612): a code of digits of its own, apart from the page's password. Without one
the tab works as before and asks for one (it burns red); once set, the page's server gives the tab's list and actions
only to a browser that opened it with the PIN. The hub's own commands (`hub secret fill|add|exec|list`) never ask.

- The file: <config>/secrets-pin (0600, next to page-password): PBKDF2-SHA256 of the PIN with its salt and rounds, as the
  page's password (core/pagepass.py), and `gen` — new at every set and change: the browsers opened under an earlier one
  are out, a PIN set in the terminal too. A file that cannot be read as one is "broken": the tab stays closed until
  `hub secret pin set`.
- The tries: the page password's counter and rule (core/pagepass.lock_after) in <config>/secrets-pin.tries, stricter
  in one thing: the wrong try is counted before the check, and a counter that cannot be written or read refuses the
  try unchecked.
- An opened browser: a row in this process's memory {token: (gen, until)} and the token in its cookie (HttpOnly,
  SameSite=Strict, a browser-session cookie). Not signed: nothing in the files makes one, a restart of the page closes
  every one. It lasts IDLE after the PIN or the owner's last action in the tab (a POST): the tab's own refresh (a GET)
  does not stretch it.

PIN is a lock of the tab and its API, not a wall against whoever holds the whole page (he can write to sessions, which
run as this account, and read files through "Files") nor against this OS account's processes. Neither the PIN nor a
token is ever written to the journal, a log or an event."""
import base64
import hmac
import secrets
import threading
import time

from core import pagepass

FILE = "secrets-pin"
TRIES = "secrets-pin.tries"
MIN_LEN, MAX_LEN = 4, 12
IDLE = 15 * 60          # an opened browser stays open this long after its last action
OPEN_MAX = 64           # opened browsers kept at once: one more pushes out the oldest
STATES = ("unset", "set", "broken")
_open = {}              # token -> (gen, until)
_open_lock = threading.Lock()
_tries_lock = threading.Lock()
_writing = threading.Lock()


def path(folder=None):
    import os
    return os.path.join(pagepass.folder_of(folder), FILE)


def _valid(rec):
    try:
        return (rec.get("v") == 1 and rec.get("kdf") == pagepass.KDF and isinstance(rec.get("iter"), int)
                and 1000 <= rec["iter"] <= 10_000_000 and len(base64.b64decode(rec["salt"], validate=True)) >= 16
                and len(base64.b64decode(rec["hash"], validate=True)) == 32
                and len(bytes.fromhex(rec["gen"])) == 16)
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def read(folder=None):
    """The record; None — no PIN (no file); {} — a file that is not one (or cannot be read)."""
    import json
    try:
        with open(path(folder), "rb") as f:
            rec = json.loads(f.read(4096).decode("utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {}
    return rec if isinstance(rec, dict) and _valid(rec) else {}


def state(folder=None):
    """unset | set | broken."""
    rec = read(folder)
    return "unset" if rec is None else "set" if rec else "broken"


def fits(pin):
    """None — a PIN this hub takes; else the i18n key of why not: 4–12 digits, not one digit over and over (0000) and
    not a run up or down (1234, 4321) — those are tried first."""
    if not isinstance(pin, str) or not pin.isascii() or not pin.isdigit() or not MIN_LEN <= len(pin) <= MAX_LEN:
        return "web.secrets.pin_digits"
    steps = {(int(b) - int(a)) % 10 for a, b in zip(pin, pin[1:])}
    if steps in ({0}, {1}, {9}):
        return "web.secrets.pin_simple"
    return None


def matches(pin, folder=None, rec=None):
    """The PIN is this hub's (constant time; one PBKDF2 at a time in this process, with the page's password)."""
    rec = read(folder) if rec is None else rec
    if not rec or not isinstance(pin, str) or len(pin) > MAX_LEN:
        return False
    with pagepass._check:
        got = pagepass._derive(pin, base64.b64decode(rec["salt"]), rec["iter"])
    return hmac.compare_digest(got, base64.b64decode(rec["hash"]))


def set_pin(pin, folder=None, now=None):
    """Set or change the PIN: a new gen (every opened browser is out) and a clean counter. -> the record."""
    why = fits(pin)
    if why:
        raise ValueError(why)
    salt = secrets.token_bytes(16)
    rec = {"v": 1, "kdf": pagepass.KDF, "iter": pagepass.ROUNDS, "salt": base64.b64encode(salt).decode(),
           "hash": base64.b64encode(pagepass._derive(pin, salt, pagepass.ROUNDS)).decode(),
           "gen": secrets.token_hex(16), "at": int(time.time() if now is None else now)}
    with _writing:
        pagepass._write(path(folder), rec)
        pagepass._clear_tries(folder, TRIES)
    with _open_lock:
        _open.clear()
    return rec


def wait(folder=None, now=None):
    return pagepass.wait(folder, now, TRIES)


def attempt(pin, folder=None, now=None, rec=None):
    """A try of the PIN: -> ("ok" | "wrong" | "locked" | "none" | "uncounted", seconds to wait). The wrong try is
    written first and taken back by a right one: a counter that cannot be written or read refuses ("uncounted").
    rec — the record the caller read: a browser it opens gets that one's gen, so a PIN changed meanwhile (the terminal,
    another browser) leaves it closed rather than opened under the new one."""
    now = time.time() if now is None else now
    rec = read(folder) if rec is None else rec
    if not rec:
        return "none", 0
    with _tries_lock:
        try:
            fails, until = pagepass._tries(folder, TRIES, strict=True)
        except OSError:
            return "uncounted", 0
        if until > now:
            return "locked", max(1, int(until - now + 0.999))
        lock = pagepass.lock_after(fails + 1)
        try:
            pagepass._write(pagepass._tries_path(folder, TRIES), {"fails": fails + 1, "until": now + lock})
        except OSError:
            return "uncounted", 0
        if matches(pin, folder, rec):
            pagepass._clear_tries(folder, TRIES)
            return "ok", 0
    return "wrong", lock


def left_tries(folder=None):
    """Wrong tries left before the first pause (0 once it has come)."""
    try:
        return max(0, pagepass.FREE - pagepass._tries(folder, TRIES)[0])
    except OSError:
        return 0


# --- opened browsers ------------------------------------------------------------------------------------------------

def cookie_name():
    """hub_pin_main, hub_pin_<instance>: two hubs on one host do not share it."""
    name = pagepass.cookie_name()
    return "hub_pin_" + (name[4:] if name.startswith("hub_") else name)


def open_one(rec, now=None):
    """A new opened browser under this record's gen: -> its token."""
    now = time.time() if now is None else now
    token = secrets.token_hex(32)
    with _open_lock:
        for t in [t for t, (_, until) in _open.items() if until <= now]:
            del _open[t]
        while len(_open) >= OPEN_MAX:
            del _open[min(_open, key=lambda t: _open[t][1])]
        _open[token] = (rec["gen"], now + IDLE)
    return token


def _token(header):
    name = cookie_name()
    for part in str(header or "").split(";"):
        k, eq, v = part.strip().partition("=")
        if eq and k.strip() == name:
            v = v.strip().strip('"')
            if len(v) == 64 and all(c in "0123456789abcdef" for c in v):   # another program may set junk under the name
                return v
    return ""


def opened(headers, folder=None, now=None, touch=False):
    """Seconds this browser stays open (0 — closed): its token is in the table under the gen of the PIN in the file and
    not run out. touch — the owner's action: the time starts again."""
    rec = read(folder)
    token = _token(headers.get("Cookie") if headers is not None else "")
    if not rec or not token:
        return 0
    now = time.time() if now is None else now
    with _open_lock:
        got = next((v for t, v in _open.items() if hmac.compare_digest(t, token)), None)
        if not got or got[0] != rec["gen"] or got[1] <= now:
            _open.pop(token, None)
            return 0
        if touch:
            _open[token] = (got[0], now + IDLE)
            return IDLE
        return max(1, int(got[1] - now))


def close(headers):
    """This browser's row is gone (the tab's "Lock", the page's "Sign out")."""
    token = _token(headers.get("Cookie") if headers is not None else "")
    if token:
        with _open_lock:
            _open.pop(token, None)


def set_cookie(token, secure=False):
    return f"{cookie_name()}={token}; Path=/; HttpOnly; SameSite=Strict" + ("; Secure" if secure else "")


def clear_cookie(secure=False):
    return f"{cookie_name()}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict" + ("; Secure" if secure else "")
