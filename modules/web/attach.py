"""Owner attachments on disk: <state>/attachments/<id>/<name>. One naming rule for the page (base64 and raw
stream) and Telegram."""
import os
import shutil
import stat
import uuid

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
_SIZES, SIZES_MAX, HEAD_MAX, MOOV_MAX = {}, 4096, 512 * 1024, 4 << 20   # path -> ((mtime_ns, size), (w, h) | None); how much of a file is read for a JPEG's frame and for a movie's header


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
    if head[:2] == b"\xff\xd8":   # JPEG: segments up to the frame header (SOF0-SOF15 but DHT, JPG, DAC)
        f.seek(2)
        data = f.read(HEAD_MAX)
        i, turned = 0, False
        while i + 4 <= len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker == 0xFF:
                i += 1
            elif marker in (0x01, 0xD8) or 0xD0 <= marker <= 0xD7:
                i += 2
            elif 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                if i + 9 > len(data):
                    return None
                w, h = int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
                return (h, w) if turned else (w, h)   # a photo taken sideways is shown turned: the browser applies the EXIF mark
            else:
                end = i + 2 + int.from_bytes(data[i + 2:i + 4], "big")
                if marker == 0xE1 and data[i + 4:i + 10] == b"Exif\0\0":
                    turned = _turned(data[i + 10:end])
                i = end
    return None


def _turned(tiff):
    """Whether the EXIF block (a TIFF) says the picture is shown turned a quarter (orientation 5-8)."""
    try:
        order = "little" if tiff[:2] == b"II" else "big"
        at = int.from_bytes(tiff[4:8], order)
        for n in range(int.from_bytes(tiff[at:at + 2], order)):
            entry = tiff[at + 2 + 12 * n:at + 14 + 12 * n]
            if int.from_bytes(entry[:2], order) == 0x0112:
                return int.from_bytes(entry[8:10], order) in (5, 6, 7, 8)
    except (ValueError, IndexError):
        pass
    return False


def _movie_size(f):
    """(width, height) of the first picture track of an open MP4/MOV file, as it is shown (a track turned a quarter has them
    swapped), or None. Only the boxes' headers are walked, then the movie box is read — whether it is at the start or the end."""
    f.seek(0, 2)
    end, at = f.tell(), 0
    while at + 8 <= end:
        f.seek(at)
        head = f.read(16)
        if len(head) < 8:
            return None
        size, kind = int.from_bytes(head[:4], "big"), head[4:8]
        if size == 1 and len(head) < 16:
            return None
        if size == 1:
            size = int.from_bytes(head[8:16], "big")
        elif size == 0:
            size = end - at
        if size < 8:
            return None
        if kind == b"moov":
            f.seek(at + 8)
            body = f.read(min(size - 8, MOOV_MAX))
            i = body.find(b"tkhd")
            while 0 <= i < len(body) - 4:   # a "tkhd" in the last bytes has no version after it
                v = body[i + 4]
                m = i + 4 + (52 if v == 1 else 40)   # the matrix: after the version and flags, the times, ids, duration, layer, volume
                if m + 44 <= len(body):
                    fixed = lambda o: int.from_bytes(body[m + o:m + o + 4], "big")   # noqa: E731
                    w, h = fixed(36) >> 16, fixed(40) >> 16
                    if w and h:
                        return (h, w) if fixed(0) == 0 and fixed(4) != 0 else (w, h)
                i = body.find(b"tkhd", i + 4)
            return None
        at += size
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
    real = servable_many(sorted({p for it in items if isinstance(it, dict) for p in _pictures(it) if isinstance(p, str)}))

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
