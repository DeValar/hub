"""Files over the hub bus (spec bus-files): what the core does with a file's bytes — the relay and the transport only
carry them, the journal and the state never see them nor a file's key.

The sender's side: a file is read once, when the session asks — one pass hashes it, checks a text file for keys (in
windows, as the core checks a text) and seals it part by part into `<state>/bus/serve/<id>/data`; its key lies in a
file of its own (`bus/keys/out-<id>`, 0600) until the letter that carries it is sealed. The receiver's side: the
transport puts the sealed parts that came into `bus/pipes/<fp>-<id>/<n>`; the core opens them one by one, checks the
whole against the letter's hash and puts the file into `attachments/bus-b<seq>-<n>/` with the marks of a downloaded
file. Both sides keep one book of the disk space they promised (`bus/disk.json`, under a lock across processes).

A file is padded (Padmé) inside the encryption, so the relay learns no exact size; parts are of PART bytes, each sealed
by AES-256-GCM with its number and a «last» flag in the nonce (as age's STREAM): a part reordered, cut off or changed
does not open.
"""
import codecs
import hashlib
import json
import os
import platforms
import secrets
import shutil
import stat
import time

FILE_MAX = 2 ** 30         # one file, and all files of one letter together
FILES_MAX = 10             # files in one letter
PART = 2 ** 20             # one part of a file's padded bytes
TAG = 16
SEALED = PART + TAG        # one sealed part on the pipe (the relay cuts a day's pipe between them)
TERM = 7 * 86400           # the sender keeps a file as long as its letter lives on the relay
HOLD = 120                 # a letter with files waits for them this long before it goes without them
THUMB_MAX = 50 * 10 ** 6   # a picture the sender keeps an open copy of, for its own page
OUT_MB, DAY_MB, IN_MB = 10240, 5120, 20480   # what a hub keeps to send; takes from one contact a day; keeps taken
FREE_MIN = 5 * 2 ** 30     # the disk keeps at least this much free after every promise
WINDOW, OVERLAP = 2 ** 20, 64 * 1024   # a text file is checked for keys a window at a time, the windows overlapping
NAME_MAX = 255
IMAGES = {"image/png", "image/jpeg", "image/gif", "image/webp"}
TYPES = tuple(sorted(IMAGES | {"text/plain", "application/pdf", "application/zip", "application/octet-stream"}))
EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp", "application/pdf": ".pdf",
       "application/zip": ".zip"}
# what a click or a shell runs by itself: on Linux, with no mark of a downloaded file, the name gets `.blocked`
RUNNABLE = (".sh", ".command", ".app", ".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jar", ".msi", ".pkg", ".dmg",
            ".lnk", ".desktop", ".scr")


class Refused(Exception):
    """A file the core does not take: code (empty, too_big, not_a_file, secret, files_full, disk), and for `secret` the
    file's name and the line — never the value."""

    def __init__(self, code, name="", line=None):
        super().__init__(code)
        self.code, self.name, self.line = code, name, line


# --- sizes and kinds -------------------------------------------------------------------------------------------------

def padme(n):
    """Padmé: the length a file's bytes are padded to — at most 12% more, and of a few lengths only."""
    if n < 2:
        return n
    e = n.bit_length() - 1
    last = e - e.bit_length()
    mask = (1 << last) - 1
    return (n + mask) & ~mask


def parts_of(padded):
    return -(-padded // PART)


def sealed_size(padded):
    """The bytes of the pipe for a file: its padded bytes and a tag a part."""
    return padded + TAG * parts_of(padded)


def sealed_from(padded, at):
    """The pipe's bytes from part `at` to the end."""
    return sealed_size(padded) - at * SEALED


def sniff(head):
    """The kind of a file by its first bytes (not by its name); text is decided at its end (TextCheck)."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"PK\x03\x04"):
        return "application/zip"
    return None


def name_ok(name):
    return (isinstance(name, str) and 0 < len(name) <= NAME_MAX and name not in (".", "..")
            and not any(c in name for c in "/\\\0") and all(c.isprintable() for c in name))


# --- the key and the parts -------------------------------------------------------------------------------------------

def _aead(key, state_dir=None):
    from core import bus
    bus.crypto(state_dir)   # the hub's library, from its own folder if the interpreter has none
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(key)


def _nonce(i, last):
    return i.to_bytes(11, "big") + (b"\x01" if last else b"\x00")


def seal_part(aead, fid, i, last, plain):
    return aead.encrypt(_nonce(i, last), plain, bytes.fromhex(fid))


def open_part(aead, fid, i, last, blob):
    """The part's padded bytes, or None — it does not open (changed, another place, another file, another key)."""
    from cryptography.exceptions import InvalidTag
    try:
        return aead.decrypt(_nonce(i, last), blob, bytes.fromhex(fid))
    except (InvalidTag, ValueError):
        return None


# --- where things lie ------------------------------------------------------------------------------------------------

def bus_dir(state_dir):
    return os.path.join(state_dir, "bus")


def serve_dir(state_dir, fid):
    return os.path.join(state_dir, "bus", "serve", fid)


def serve_path(state_dir, fid):
    return os.path.join(serve_dir(state_dir, fid), "data")


def out_key_path(state_dir, fid):
    return os.path.join(state_dir, "bus", "keys", f"out-{fid}")


def in_key_path(state_dir, fp, fid):
    return os.path.join(state_dir, "bus", "keys", f"{fp}-{fid}")


def pipe_dir(state_dir, fp, fid):
    return os.path.join(state_dir, "bus", "pipes", f"{fp}-{fid}")


def thumb_dir(state_dir, fid):
    """The open copy of a picture we send, for our own page: an attachment of the owner's (the page shows it as one)."""
    return os.path.join(state_dir, "attachments", f"bus-out-{fid}")


def write_secret(path, raw):
    """A key: a file 0600 in a folder 0700, written whole (a cut leaves no half key)."""
    platforms.current.makedirs_private(os.path.dirname(path))
    tmp = f"{path}.{secrets.token_hex(4)}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read_secret(path):
    try:
        with open(path, "rb") as f:
            raw = f.read(64)
    except OSError:
        return None
    return raw if len(raw) == 32 else None


def gone(path):
    """A file or a folder that is not needed any more: removed, quietly if it is not there."""
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            platforms.current.rmtree(path)
        else:
            os.unlink(path)
    except FileNotFoundError:
        pass
    except OSError:
        pass


def folder_bytes(path):
    n = 0
    for root, _, files in os.walk(path):
        for name in files:
            try:
                n += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return n


# --- the book of promised space ------------------------------------------------------------------------------------

def _book_path(state_dir):
    return os.path.join(bus_dir(state_dir), "disk.json")


def _book(state_dir):
    """The promises: {key: {bytes, kind (out, in, page), ts}} — read under the lock (the caller holds it)."""
    try:
        with open(_book_path(state_dir), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_book(state_dir, book):
    path = _book_path(state_dir)
    tmp = f"{path}.{secrets.token_hex(4)}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(book, f, separators=(",", ":"))
    os.replace(tmp, path)


def _lock(state_dir):
    platforms.current.makedirs_private(bus_dir(state_dir))
    return platforms.current.exclusive(os.path.join(bus_dir(state_dir), "disk.lock"), timeout=60)


def promise(state_dir, key, nbytes, kind, most=None, used=None, free_min=FREE_MIN, now=None):
    """Promise `nbytes` of the disk under `key` — one decision at a time for the sender, the receiver and the page:
    it goes only if the disk keeps `free_min` free after every promise made (a new one included), and — `most` given —
    if `used()` (what this kind already keeps) and this kind's promises stay under it. → None, or why not: `files_full`
    (over the kind's ceiling), `disk` (the disk's reserve)."""
    now = time.time() if now is None else now
    with _lock(state_dir):
        book = _book(state_dir)
        book.pop(key, None)
        if most is not None:
            mine = sum(p.get("bytes", 0) for p in book.values() if p.get("kind") == kind)
            if (used() if used else 0) + mine + nbytes > most:
                return "files_full"
        promised = sum(p.get("bytes", 0) for p in book.values())
        if shutil.disk_usage(bus_dir(state_dir)).free - promised - nbytes < free_min:
            return "disk"
        book[key] = {"bytes": int(nbytes), "kind": kind, "ts": int(now)}
        _write_book(state_dir, book)
    return None


def keep(state_dir, key):
    """The promise is kept (the bytes are on the disk now, or never will be): it goes from the book."""
    with _lock(state_dir):
        book = _book(state_dir)
        if book.pop(key, None) is not None:
            _write_book(state_dir, book)


def forget_promises(state_dir, keep_keys, older=3600, now=None):
    """At the daemon's start: promises of a process that is gone — every receiver's not in `keep_keys`, and others'
    older than `older` seconds."""
    now = time.time() if now is None else now
    with _lock(state_dir):
        book = _book(state_dir)
        left = {k: p for k, p in book.items()
                if (k in keep_keys if p.get("kind") == "in" else now - p.get("ts", 0) < older)}
        if left != book:
            _write_book(state_dir, left)


def out_used(state_dir):
    """What the hub keeps to send: the sealed files and the open copies of pictures."""
    root = os.path.join(state_dir, "attachments")
    try:
        copies = [n for n in os.listdir(root) if n.startswith("bus-out-")]
    except OSError:
        copies = []
    return folder_bytes(os.path.join(bus_dir(state_dir), "serve")) + sum(folder_bytes(os.path.join(root, n))
                                                                         for n in copies)


# --- the check of a text file ----------------------------------------------------------------------------------------

class TextCheck:
    """A file read part by part: is it a text (UTF-8 without a zero byte to its last byte), and does a window of it
    hold a key (`redact.mask` changes it). Memory — a window and its overlap, whatever the file's size; a character
    split between two parts is decoded whole, a key across two windows is inside the overlap."""

    def __init__(self):
        self.dec = codecs.getincrementaldecoder("utf-8")()
        self.buf, self.line, self.text, self.found = "", 1, True, None

    def feed(self, data, final=False):
        if not self.text or self.found:
            return
        if b"\0" in data:
            self.text = False
            return
        try:
            self.buf += self.dec.decode(data, final)
        except UnicodeDecodeError:
            self.text = False
            return
        while self.buf and (len(self.buf) >= WINDOW + OVERLAP or final):
            w = self.buf[:WINDOW + OVERLAP]
            if self._key_in(w):
                return
            if len(self.buf) <= WINDOW + OVERLAP:
                self.buf = ""
                break
            self.line += self.buf[:WINDOW].count("\n")
            self.buf = self.buf[WINDOW:]

    def _key_in(self, w):
        from core import redact
        masked = redact.mask(w)
        if masked == w:
            return False
        first = next((i for i, (a, b) in enumerate(zip(w, masked)) if a != b), min(len(w), len(masked)))
        self.found = self.line + w[:first].count("\n")
        return True

    def verdict(self):
        """'checked' (a text, no key), 'unchecked' (not a text: a picture, a PDF, an archive, binary) or 'secret'."""
        return "secret" if self.found else "checked" if self.text else "unchecked"


# --- the sender: one pass ------------------------------------------------------------------------------------------

def prepare(state_dir, path, name=None, check=True, thumbs=False, now=None):
    """Read the file once: its hash, its kind, the check of a text, and its sealed parts into `serve/<id>/data`; its
    key into `keys/out-<id>`. → the record the request carries ({id, name, size, padded, parts, type, sha256,
    checked}), or Refused. The space is promised before the first byte and the promise is kept at the end; whatever a
    refusal or a failure leaves goes. `thumbs` — an open copy of a picture (≤ THUMB_MAX) for the page, in
    `outfiles/<id>/` (it goes with the sealed copy)."""
    name = name or os.path.basename(path)
    try:
        st = os.stat(path)
    except OSError:
        raise Refused("not_a_file", name) from None
    if not stat.S_ISREG(st.st_mode):
        raise Refused("not_a_file", name)
    size = st.st_size
    if size == 0:
        raise Refused("empty", name)
    if size > FILE_MAX:
        raise Refused("too_big", name)
    fid, key = secrets.token_hex(16), os.urandom(32)
    padded = padme(size)
    n_parts = parts_of(padded)
    thumb = bool(thumbs) and size <= THUMB_MAX
    thumbs = thumb_dir(state_dir, fid)
    need = sealed_size(padded) + (size if thumb else 0)
    why = promise(state_dir, f"out-{fid}", need, "out", most=OUT_MB * 2 ** 20, used=lambda: out_used(state_dir), now=now)
    if why:
        raise Refused("files_full" if why == "files_full" else "disk", name)
    folder = serve_dir(state_dir, fid)
    aead = _aead(key, state_dir)
    digest, check_text, kind = hashlib.sha256(), TextCheck() if check else None, None
    copy = None
    try:
        platforms.current.makedirs_private(folder)
        with open(path, "rb") as src, open(serve_path(state_dir, fid), "wb") as out:
            if thumb:
                platforms.current.makedirs_private(thumbs)
                copy = open(os.path.join(thumbs, _safe(name)), "wb")
            got = 0
            for i in range(n_parts):
                plain = src.read(PART) if got < size else b""
                got += len(plain)
                if i == 0:
                    kind = sniff(plain[:16])
                digest.update(plain)
                if copy is not None:
                    copy.write(plain)
                if check_text is not None:
                    check_text.feed(plain, final=got >= size)
                    if check_text.found:
                        raise Refused("secret", name, check_text.found)
                chunk = plain + bytes(min(PART, padded - i * PART) - len(plain))
                out.write(seal_part(aead, fid, i, i == n_parts - 1, chunk))
            if got != size or src.read(1):   # the file changed under the read: not what was asked
                raise Refused("not_a_file", name)
        if copy is not None:
            copy.close()
            copy = None
            if kind not in IMAGES:   # the page shows only pictures; another kind is a line
                gone(thumbs)
        write_secret(out_key_path(state_dir, fid), key)
    except BaseException:
        if copy is not None:
            copy.close()
        gone(folder)
        if thumb:
            gone(thumbs)
        raise
    finally:
        keep(state_dir, f"out-{fid}")
    verdict = check_text.verdict() if check_text is not None else "unchecked"
    if kind is None:
        kind = "text/plain" if verdict == "checked" else "application/octet-stream"
    return {"id": fid, "name": name, "size": size, "padded": padded, "parts": n_parts, "type": kind,
            "sha256": digest.hexdigest(), "checked": verdict == "checked"}


def _safe(name):
    from modules.web import attach
    return attach.clean_name(name)


def drop_out(state_dir, fid):
    """The sender holds this file no more: its sealed parts and its key."""
    gone(serve_dir(state_dir, fid))
    gone(out_key_path(state_dir, fid))


# --- the receiver: parts into a file ---------------------------------------------------------------------------------

def last_size(padded, i, n_parts):
    return (padded - (n_parts - 1) * PART if i == n_parts - 1 else PART) + TAG


def done_of(folder):
    """How many parts of a file the core has opened (a file of the pipe's folder): the transport asks from there."""
    try:
        with open(os.path.join(folder, "done"), encoding="ascii") as f:
            n = f.read(12).strip()
        return int(n) if n.isdigit() else 0
    except OSError:
        return 0


def _set_done(folder, n):
    tmp = os.path.join(folder, f"done.{secrets.token_hex(4)}.tmp")
    with open(tmp, "w", encoding="ascii") as f:
        f.write(str(n))
    os.replace(tmp, os.path.join(folder, "done"))


def next_part(folder, n_parts):
    """The first part the pipe must bring: after the opened ones and the whole parts already lying there."""
    n = done_of(folder)
    while n < n_parts and os.path.exists(os.path.join(folder, str(n))):
        n += 1
    return n


def open_parts(state_dir, fp, rec, target, budget=64 * 2 ** 20, spent_out=None):
    """Open the parts lying in the pipe's folder, in order, into `target` + '.part' (up to `budget` bytes this time,
    the hash's catch-up included; `spent_out` — a list the bytes read are added to):
    → ('more', None) — wait for the next parts; ('ready', kind) — the whole file is in `target`, its hash checked;
    ('bad', code) — a part does not open or the hash differs (bad_files), the key is gone (no_key)."""
    partial = target + ".part"
    got = _open_parts(state_dir, fp, rec, target, budget, spent_out if spent_out is not None else [])
    if got[0] != "more":
        _RUNNING.pop(partial, None)
    return got


def _open_parts(state_dir, fp, rec, target, budget, spent_out):
    fid, padded, n_parts, size = rec["id"], rec["padded"], rec["parts"], rec["size"]
    folder = pipe_dir(state_dir, fp, fid)
    key = read_secret(in_key_path(state_dir, fp, fid))
    if key is None:
        return "bad", "no_key"
    aead = _aead(key, state_dir)
    os.makedirs(folder, exist_ok=True)
    partial = target + ".part"
    spent = 0
    n = done_of(folder)
    if n >= n_parts and not os.path.exists(partial) and os.path.exists(target):
        os.replace(target, partial)   # opened and checked before a stop: checked once more and given again
    if n and os.path.exists(partial) and os.path.getsize(partial) < min(n * PART, rec["size"]):
        os.unlink(partial)   # shorter than the parts opened into it (a power loss before its data reached the disk)
    if n == 0 or not os.path.exists(partial):
        if n:   # the opened bytes are gone (a clean-up, a crash): the pipe brings the file anew from its first part
            _set_done(folder, 0)
        n = 0
        _RUNNING.pop(partial, None)
        platforms.current.makedirs_private(os.path.dirname(target))
        open(partial, "wb").close()
        os.chmod(partial, 0o600)
    start = min(n * PART, size)
    d, spent = _running(partial, start, budget)   # the hash of what is opened already, this process's or caught up
    if d is None:
        spent_out.append(spent)
        return "more", None
    with open(partial, "r+b") as out:
        out.seek(start)
        out.truncate()
        while n < n_parts and spent < budget:
            p = os.path.join(folder, str(n))
            try:
                with open(p, "rb") as f:
                    blob = f.read(SEALED + 1)
            except OSError:
                break
            if len(blob) != last_size(padded, n, n_parts):
                return "bad", "bad_files"
            plain = open_part(aead, fid, n, n == n_parts - 1, blob)
            if plain is None:
                return "bad", "bad_files"
            data = plain[:max(0, size - n * PART)]
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
            d[0].update(data)
            d[1] += len(data)
            n += 1
            _set_done(folder, n)
            gone(p)
            spent += len(blob)
    spent_out.append(spent)
    if n < n_parts:
        return "more", None
    if d[0].hexdigest() != rec["sha256"] or os.path.getsize(partial) != size:
        return "bad", "bad_files"
    with open(partial, "rb") as f:
        head = f.read(16)
    os.replace(partial, target)
    os.chmod(target, 0o600)
    return "ready", sniff(head)


_RUNNING = {}   # a partial file -> [its hash object, the bytes hashed]: kept as the parts are opened (no re-read at the end)


def _running(partial, upto, budget):
    """The hash of the partial file's first `upto` bytes: the one this process kept, or caught up from the disk a
    budget at a time (a core that restarted mid-file) → ([hash, bytes] or None — not caught up yet, bytes read)."""
    d = _RUNNING.get(partial)
    if d is None or d[1] > upto:
        d = _RUNNING[partial] = [hashlib.sha256(), 0]
    spent = 0
    if d[1] < upto:
        with open(partial, "rb") as f:
            f.seek(d[1])
            while d[1] < upto and spent < budget:
                chunk = f.read(min(PART, upto - d[1]))
                if not chunk:
                    break
                d[0].update(chunk)
                d[1] += len(chunk)
                spent += len(chunk)
    return (d if d[1] >= upto else None), spent


def landed_name(name, kind, runnable_mark=None):
    """The name a received file lies under: clean (no folders, no device names); an extension that contradicts its
    bytes gets the right one; on a system with no mark of a downloaded file a runnable one ends with `.blocked`."""
    name = _safe(name)
    stem, ext = os.path.splitext(name)
    want = EXT.get(kind or "")
    if want and ext.lower() not in ({want, ".jpeg"} if want == ".jpg" else {want}):
        name = name + want
    if runnable_mark is None:
        runnable_mark = platforms.current.APP_OS not in ("mac", "windows")
    if runnable_mark and os.path.splitext(name)[1].lower() in RUNNABLE:
        name += ".blocked"
    return name


def mark_downloaded(path):
    """The system's own mark of a file from the network, where it has one: macOS — com.apple.quarantine (Gatekeeper
    asks before it runs), Windows — the Zone.Identifier stream of the Internet zone."""
    os_name = platforms.current.APP_OS
    try:
        if os_name == "mac":   # Python has no xattr call on macOS: the system's own command
            import subprocess
            subprocess.run(["/usr/bin/xattr", "-w", "com.apple.quarantine",
                            f"0081;{int(time.time()):08x};agents-hub;", path],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        elif os_name == "windows":
            with open(path + ":Zone.Identifier", "w", encoding="ascii") as f:
                f.write("[ZoneTransfer]\r\nZoneId=3\r\n")
    except Exception:  # noqa: BLE001 — a mark that could not be put (a hung xattr, a volume without streams) leaves
        pass           # the file as it is: 0600, never run, the frame says whose it is
