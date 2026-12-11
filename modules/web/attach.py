"""Owner attachments on disk: <state>/attachments/<id>/<name>. One naming rule for the page (base64 and raw
stream) and Telegram."""
import os
import shutil
import stat
import uuid

from core import jpegframe

RAW_MAX_MB = 200   # attachment size limit, MB; hub.json web.upload_max_mb
NAME_CHARS, NAME_BYTES = 120, 200   # name length; in UTF-8 bytes — file systems allow up to 255
# Windows device names: a file with such a name (with any extension) cannot be created there
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def root(state_dir):
    return os.path.join(state_dir, "attachments")


def clean_name(name):
    """Attachment name: no folders (nor Windows "\\"), only letters, digits and "._- ", not "." or "..", no trailing
    dot or space, not a Windows device name; a long name is truncated, keeping the extension."""
    name = os.path.basename(str(name or "").replace("\\", "/")).strip()
    name = "".join(c if c.isalnum() or c in "._- " else "_" for c in name).rstrip(". ")
    if len(name) > NAME_CHARS or len(name.encode()) > NAME_BYTES:
        stem, ext = os.path.splitext(name)
        ext = ext if len(ext) <= 20 else ""
        while stem and (len(stem + ext) > NAME_CHARS or len((stem + ext).encode()) > NAME_BYTES):
            stem = stem[:-1]
        name = (stem + ext).rstrip(". ")
    if name.split(".")[0].strip().upper() in RESERVED:
        name = "_" + name
    return name if name.strip(". ") else "file"


def new_path(state_dir, name):
    """Path of a new attachment: attachments/<id>/<clean name>, folder created."""
    d = os.path.join(root(state_dir), uuid.uuid4().hex[:12])
    os.makedirs(d)
    return os.path.join(d, clean_name(name))


def max_bytes(cfg):
    """Attachment size limit in bytes: hub.json web.upload_max_mb, RAW_MAX_MB by default."""
    web = cfg.get("web")
    mb = web.get("upload_max_mb") if isinstance(web, dict) else None
    ok = isinstance(mb, (int, float)) and not isinstance(mb, bool) and 0 < mb < 1 << 20   # not inf from 1e999
    return int((mb if ok else RAW_MAX_MB) * (1 << 20))


def bus_max_bytes(cfg):
    """A file the owner sends another hub (spec bus-files §4.1): up to the bus's own ceiling (1 GiB), not the page's
    attachment limit — unless the owner set web.upload_max_mb lower, then his number."""
    from core import busfiles
    web = cfg.get("web")
    mb = web.get("upload_max_mb") if isinstance(web, dict) else None
    ok = isinstance(mb, (int, float)) and not isinstance(mb, bool) and 0 < mb < 1 << 20
    return min(max_bytes(cfg), busfiles.FILE_MAX) if ok else busfiles.FILE_MAX


def inside(state_dir, path):
    """Real path of a file among the attachments, or None."""
    real = os.path.realpath(path or "")
    ok = real.startswith(os.path.realpath(root(state_dir)) + os.sep) and os.path.isfile(real)
    return real if ok else None


def keep(state_dir, path, limit):
    """A file sent to the owner (hub send-file) is copied into the attachments: the session may delete the original,
    while the feed and Telegram keep the copy. Already an attachment — the same path; over the attachment limit or
    not copied — None (the original stays)."""
    if inside(state_dir, path):
        return path
    dst = None
    try:
        if os.path.getsize(path) > limit:
            return None
        dst = new_path(state_dir, os.path.basename(path))
        shutil.copyfile(path, dst)
    except OSError:
        if dst:
            shutil.rmtree(os.path.dirname(dst), ignore_errors=True)
        return None
    return dst


# --- the size of an image in pixels, for the feed: a row that shows a picture says how big it is, so the page keeps the box
# before the file arrives (an <img> with no size is 0 high until it loads: a chat opened at its end had its tail pushed up
# by every picture that came in) ---
_SIZES, SIZES_MAX, BOXES_MAX = {}, 4096, 1000   # path -> ((mtime_ns, size), (w, h) | None); how many boxes of one level of a movie are walked


def _dimensions(f):
    """(width, height) from the head of an open image file — PNG, GIF, JPEG, WebP — or None."""
    head = f.read(32)
    if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR" and len(head) >= 24:
        return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    if head[:6] in (b"GIF87a", b"GIF89a") and len(head) >= 10:
        return int.from_bytes(head[6:8], "little"), int.from_bytes(head[8:10], "little")
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        kind = head[12:16]
        if kind == b"VP8X" and len(head) >= 30:
            return 1 + int.from_bytes(head[24:27], "little"), 1 + int.from_bytes(head[27:30], "little")
        if kind == b"VP8L" and len(head) >= 25 and head[20] == 0x2F:
            bits = int.from_bytes(head[21:25], "little")
            return 1 + (bits & 0x3FFF), 1 + ((bits >> 14) & 0x3FFF)
        if kind == b"VP8 " and len(head) >= 30 and head[23:26] == b"\x9d\x01\x2a":
            return int.from_bytes(head[26:28], "little") & 0x3FFF, int.from_bytes(head[28:30], "little") & 0x3FFF
        return None
    if head[:2] == b"\xff\xd8":   # JPEG: the head of the file, as for the "Files" thumbnails (core/jpegframe.py)
        got = jpegframe.read(f)
        if got:
            w, h, turned = got
            return (h, w) if turned else (w, h)   # a photo taken sideways is shown turned: the browser applies the EXIF mark
    return None


def _boxes(f, at, end):
    """(kind, start, size, head) of the MP4 boxes of an open file between at and end; head is the length of the box's own header (8
    bytes, 16 when the size is written in 64 bits), so its body starts at start + head. Only the headers are read, the bodies are skipped."""
    for _ in range(BOXES_MAX):
        if at + 8 > end:
            return
        f.seek(at)
        head = f.read(16)
        if len(head) < 8:
            return
        size, kind, own = int.from_bytes(head[:4], "big"), head[4:8], 8
        if size == 1 and len(head) < 16:
            return
        if size == 1:
            size, own = int.from_bytes(head[8:16], "big"), 16
        elif size == 0:
            size = end - at
        size = min(size, end - at)   # a box said to run past its parent (a cut file) ends where the parent does
        if size < own:   # after the cut: a 16-byte header that does not fit in what is left of the parent has no body at all
            return
        yield kind, at, size, own
        at += size


def _shown_size(tkhd):
    """(width, height) from the bytes of a track header box (after its own header), as the track is shown, or None for a track with
    no picture (sound)."""
    m = 52 if tkhd[:1] == b"\x01" else 40   # the matrix: after the version and flags, the times, ids, duration, layer, volume
    if len(tkhd) < m + 44:
        return None
    fixed = lambda o: int.from_bytes(tkhd[m + o:m + o + 4], "big")   # noqa: E731
    w, h = fixed(36) >> 16, fixed(40) >> 16
    if w and h:
        return (h, w) if fixed(0) == 0 and fixed(4) != 0 else (w, h)
    return None


def _movie_size(f):
    """(width, height) of the first picture track of an open MP4/MOV file, as it is shown (a track turned a quarter has them
    swapped), or None. Only the headers of the boxes down to each track's header are read, whether the movie box is at the start
    or the end of the file and however long its sample tables are."""
    f.seek(0, 2)
    end = f.tell()
    for kind, at, size, own in _boxes(f, 0, end):
        if kind != b"moov":
            continue
        for kind, at, size, own in _boxes(f, at + own, at + size):
            if kind != b"trak":
                continue
            for kind, at, size, own in _boxes(f, at + own, at + size):
                if kind == b"tkhd":   # the first box of a track
                    f.seek(at + own)
                    wh = _shown_size(f.read(min(size - own, 112)))
                    if wh:
                        return wh
                    break
        return None
    return None


def image_size(path):
    """(width, height) of the image file at path, or None (not an image, not readable, a format not known here). Remembered by
    the file's stat, so a row asked for on every poll costs one stat."""
    try:
        st = os.stat(path)
        if not stat.S_ISREG(st.st_mode):   # a pipe or a device would block the open, a folder is no picture
            return None
        key = (st.st_mtime_ns, st.st_size)
        got = _SIZES.get(path)
        if got and got[0] == key:
            return got[1]
        with open(path, "rb") as f:
            wh = _movie_size(f) if path.lower().endswith((".mp4", ".mov", ".m4v")) else _dimensions(f)
    except Exception:   # the bytes are a stranger's: a cut or broken file is "no size", never an error of the feed's answer
        return None
    if wh and not (0 < wh[0] <= 65535 and 0 < wh[1] <= 65535):
        wh = None
    if len(_SIZES) >= SIZES_MAX:
        _SIZES.clear()
    _SIZES[path] = (key, wh)
    return wh


def _pictures(it):
    """The paths of the pictures and videos a feed row shows: the file it sends, or the images and videos among a message's attachments."""
    if it.get("kind") == "file" and (it.get("image") or it.get("video")):
        return [it.get("path")]
    if isinstance(it.get("attachments"), list):
        return [f.get("path") for f in it["attachments"] if isinstance(f, dict) and str(f.get("mime") or "").startswith(("image/", "video/"))]
    return []


def sized(items, servable_many):
    """The feed rows (the page's /api/timeline and /api/history answers) as a new list, with `w` and `h` on a sent image or video and on
    every image or video of a message's attachments. Only what /api/file serves is opened: servable_many(paths) answers {path: real
    path | None} for all the paths of the rows at once (the journal is read on once per answer, not once per picture), so a path a
    row names but the page does not show is never read. The rows are copies where they change, the lists the caller passed are left alone."""
    paths = sorted({p for it in items if isinstance(it, dict) for p in _pictures(it) if isinstance(p, str)})
    real = servable_many(paths) if paths else {}   # no picture in the rows: nothing to ask (an ask reads the journal on: a lock and stats)

    def measure(path):
        return image_size(real.get(path)) if isinstance(path, str) and real.get(path) else None
    out = []
    for it in items:
        if isinstance(it, dict) and it.get("kind") == "file" and (it.get("image") or it.get("video")):
            wh = measure(it.get("path"))
            if wh:
                it = {**it, "w": wh[0], "h": wh[1]}
        elif isinstance(it, dict) and isinstance(it.get("attachments"), list) and it["attachments"]:
            files = []
            for f in it["attachments"]:
                wh = measure(f.get("path")) if isinstance(f, dict) and str(f.get("mime") or "").startswith(("image/", "video/")) else None
                files.append({**f, "w": wh[0], "h": wh[1]} if wh else f)
            it = {**it, "attachments": files}
        out.append(it)
    return out
