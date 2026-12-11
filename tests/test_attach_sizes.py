"""The pixel size of the pictures a feed row shows (modules/web/attach.py image_size, sized): the page keeps the box of an
image before the file arrives, so a chat opened at its end is not pushed up by every picture that loads."""
import tests  # noqa: F401 — do not see the machine's settings, see tests/__init__.py
import io
import os
import struct
import tempfile
import unittest
from unittest import mock
import zlib

import platforms

from core import jpegframe
from modules.web import attach


def png(w, h):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IEND", b"")


def jpeg(w, h, orientation=None, order="II", before=0, after=0):
    """A JPEG head; `before` bytes of another segment (a profile, a thumbnail) ahead of the frame header, `after` bytes of picture data."""
    out = b"\xff\xd8"
    for _ in range(0, before, 60000):   # a segment holds at most 64 KB: a long profile is several
        out += b"\xff\xe2" + struct.pack(">H", 60002) + b"\0" * 60000
    if orientation:
        e = lambda fmt, v: struct.pack(("<" if order == "II" else ">") + fmt, v)  # noqa: E731
        tiff = order.encode() + e("H", 42) + e("I", 8) + e("H", 1) + e("H", 0x0112) + e("H", 3) + e("I", 1) + e("H", orientation) + b"\0\0" + e("I", 0)
        body = b"Exif\0\0" + tiff
        out += b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body
    out += b"\xff\xdb" + struct.pack(">H", 4) + b"\0\0"   # a table first: the frame header is not at the start
    return out + b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\0\0\0" + b"\0" * after


def gif(w, h):
    return b"GIF89a" + struct.pack("<HH", w, h) + b"\0\0\0"


def webp(kind, w, h):
    if kind == "VP8X":
        body = b"VP8X" + struct.pack("<I", 10) + b"\0\0\0\0" + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")
    elif kind == "VP8L":
        body = b"VP8L" + struct.pack("<I", 5) + b"\x2f" + struct.pack("<I", (w - 1) | ((h - 1) << 14))
    else:
        body = b"VP8 " + struct.pack("<I", 10) + b"\0\0\0" + b"\x9d\x01\x2a" + struct.pack("<HH", w, h)
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body


def movie(w, h, turned=False, early=True, big=False, tables=0, wide=()):
    """An MP4: an audio track (no picture size, `tables` bytes of sample tables after its header), a picture track; the movie box
    before the data or after it. The boxes named in `wide` (b"moov", b"trak", b"tkhd") have the 16-byte header: size 1, then the size in 64 bits."""
    def box(kind, body):
        if kind in wide:
            return struct.pack(">I", 1) + kind + struct.pack(">Q", len(body) + 16) + body
        return struct.pack(">I", len(body) + 8) + kind + body
    def tkhd(tw, th, version=0, matrix=(0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)):
        if turned and tw:
            matrix = (0, 0x10000, 0, 0xFFFF0000 & 0xFFFFFFFF, 0, 0, 0, 0, 0x40000000)
        head = struct.pack(">B3x", version) + (b"\0" * 32 if version else b"\0" * 20) + b"\0" * 16
        return box(b"tkhd", head + struct.pack(">9I", *matrix) + struct.pack(">II", tw << 16, th << 16))
    moov = box(b"moov", box(b"trak", tkhd(0, 0) + box(b"mdia", b"\0" * tables)) + box(b"trak", tkhd(w, h, version=1 if big else 0)))
    ftyp, data = box(b"ftyp", b"isom\0\0\0\0"), box(b"mdat", b"\0" * 5000)
    return ftyp + (moov + data if early else data + moov)


class ImageSize(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="imgsize-")
        self.addCleanup(platforms.current.rmtree, self.dir)

    @staticmethod
    def anything(paths):
        return {p: p for p in paths}

    def file(self, name, data):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_the_formats_a_chat_shows(self):
        for name, data, want in (("a.png", png(864, 204), (864, 204)), ("a.gif", gif(120, 80), (120, 80)),
                                 ("a.jpg", jpeg(400, 300), (400, 300)), ("x.webp", webp("VP8X", 640, 480), (640, 480)),
                                 ("l.webp", webp("VP8L", 33, 17), (33, 17)), ("v.webp", webp("VP8 ", 50, 60), (50, 60))):
            with self.subTest(name=name):
                self.assertEqual(attach.image_size(self.file(name, data)), want)

    def test_a_photo_taken_sideways_is_shown_turned_so_its_box_is_turned(self):
        for orientation, order, want in ((1, "II", (400, 300)), (3, "MM", (400, 300)), (6, "II", (300, 400)), (8, "MM", (300, 400))):
            with self.subTest(orientation=orientation):
                self.assertEqual(attach.image_size(self.file(f"o{orientation}.jpg", jpeg(400, 300, orientation, order))), want)

    def test_a_movie_has_the_size_of_its_picture_track_whether_its_header_is_first_or_last(self):
        for name, data, want in (("a.mp4", movie(1280, 720), (1280, 720)), ("late.mp4", movie(640, 480, early=False), (640, 480)),
                                 ("v1.mov", movie(1920, 1080, big=True), (1920, 1080)), ("turned.mp4", movie(1080, 1920, turned=True), (1920, 1080))):
            with self.subTest(name=name):
                self.assertEqual(attach.image_size(self.file(name, data)), want)
        self.assertIsNone(attach.image_size(self.file("none.mp4", b"\0\0\0\x10ftypisom\0\0\0\0")))
        row = attach.sized([{"kind": "file", "video": True, "image": False, "path": self.file("r.mp4", movie(320, 200))}], self.anything)[0]
        self.assertEqual((row["w"], row["h"]), (320, 200))

    def test_a_box_with_a_64_bit_size_has_its_children_after_the_longer_header(self):
        # a box of size 1 has the real size in the 8 bytes after its name: its body starts 16 bytes in, not 8
        for wide in ((b"moov",), (b"trak",), (b"tkhd",), (b"moov", b"trak", b"tkhd")):
            for early in (True, False):
                with self.subTest(wide=wide, early=early):
                    path = self.file("w.mp4", movie(1280, 720, early=early, wide=wide))
                    attach._SIZES.clear()
                    self.assertEqual(attach.image_size(path), (1280, 720))

    def test_a_64_bit_box_cut_by_its_parent_has_no_body_and_nothing_after_it_is_read(self):
        # a track holds only 10 bytes of a header that says "64-bit size" (16 bytes long): the six bytes after them belong to the
        # next box, and the size they spell is huge. The header does not fit in the parent: no body, and the rest of the file is not read
        trak = struct.pack(">I", 18) + b"trak" + struct.pack(">I", 1) + b"tkhd" + b"\0\0"
        moov = struct.pack(">I", 8 + len(trak)) + b"moov" + trak
        data = struct.pack(">I", 16) + b"ftypisom\0\0\0\0" + moov + struct.pack(">I", 3 << 20) + b"mdat" + b"\0" * (3 << 20)
        got, read = self.walked(data)
        self.assertIsNone(got)
        self.assertLess(read, 4096, "a box with no body is not read to the end of the file")

    def test_a_box_that_runs_past_its_parent_is_read_no_further_than_the_parent(self):
        # a tkhd that says it is a megabyte long, in a track that ends right after its first bytes
        trak = struct.pack(">I", 8 + 8 + 20) + b"trak" + struct.pack(">I", 1 << 20) + b"tkhd" + b"\0" * 20
        moov = struct.pack(">I", 8 + len(trak)) + b"moov" + trak
        data = struct.pack(">I", 16) + b"ftypisom\0\0\0\0" + moov + struct.pack(">I", 3 << 20) + b"mdat" + b"\0" * (3 << 20)
        got, read = self.walked(data)
        self.assertIsNone(got)
        self.assertLess(read, 4096)

    @staticmethod
    def walked(data):
        """(size, bytes read) of _movie_size over a file-like object. Not an opened file: a negative length is an error to a buffered
        file of one Python and "the rest of the file" to an unbuffered file or another version, and the walk must not depend on that."""
        counted = [0]

        class Counting(io.BytesIO):
            def read(self, n=-1):
                got = super().read(n)
                counted[0] += len(got)
                return got
        return attach._movie_size(Counting(data)), counted[0]

    def measured(self, name, data):
        """(size, bytes read) of a file with no remembered answer: what the feed's answer would read of it."""
        counted, real = [0], open

        class Counting:
            def __init__(self, f):
                self.f = f

            def read(self, n=-1):
                got = self.f.read(n)
                counted[0] += len(got)
                return got

            def __getattr__(self, name):
                return getattr(self.f, name)

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return self.f.__exit__(*exc)
        path = self.file(name, data)
        attach._SIZES.clear()
        with mock.patch.object(attach, "open", lambda p, mode="r", *a, **k: Counting(real(p, mode, *a, **k)), create=True):
            return attach.image_size(path), counted[0]

    def test_only_the_head_of_a_file_is_read_to_measure_it(self):
        # a chat of hundreds of photos is measured in one answer, with no remembered sizes: a JPEG is read as far as the same 64 KB
        # the "Files" thumbnails look at, a movie only down to its picture track's header, however long the tables before it
        want = {"photo.jpg": (jpeg(4000, 3000, 6, "MM", after=2 << 20), (3000, 4000)), "plain.jpg": (jpeg(640, 480, after=1 << 20), (640, 480)),
                "film.mp4": (movie(1920, 1080, tables=3 << 20), (1920, 1080)), "late.mov": (movie(1280, 720, early=False, tables=3 << 20), (1280, 720))}
        for name, (data, size) in want.items():
            with self.subTest(name=name):
                got, read = self.measured(name, data)
                self.assertEqual(got, size)
                self.assertLessEqual(read, 70 * 1024, f"{read} bytes read of {len(data)}")

    def test_an_exif_block_claiming_more_entries_than_it_holds_is_not_walked_to_the_claimed_count(self):
        # the count is 16 bits (up to 65535) and comes from the file: the walk stops where the block's bytes do
        looked = [0]

        class Counting(bytes):
            def __getitem__(self, k):
                looked[0] += 1
                return bytes.__getitem__(self, k)
        tiff = b"II" + struct.pack("<HIH", 42, 8, 65535)   # the header and a count, no entries
        self.assertFalse(jpegframe._turned(Counting(tiff)))
        self.assertLess(looked[0], 100, "the claimed 65535 entries are not looked at one by one")

    def test_many_small_exif_blocks_in_the_head_do_not_slow_the_reading_and_the_size_is_right(self):
        # 3000 blocks of 20 bytes fill the head; each claims 65535 entries and holds none
        block = b"\xff\xe1" + struct.pack(">H", 18) + b"Exif\0\0" + b"II" + struct.pack("<HIH", 42, 8, 65535)
        data = b"\xff\xd8" + block * 3000 + b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, 300, 400, 1) + b"\0\0\0"
        self.assertEqual(jpegframe.frame(data), (400, 300, False))

    def test_a_jpeg_frame_beyond_the_head_that_is_read_has_no_size(self):
        # the same window as the thumbnails': a frame header after more than 64 KB of profile is "no size", not a longer read
        got, read = self.measured("long.jpg", jpeg(640, 480, before=200000))
        self.assertEqual((got, read <= 70 * 1024), (None, True))
        self.assertEqual(self.measured("short.jpg", jpeg(640, 480, before=30000))[0], (640, 480))

    def test_what_is_not_a_known_picture_has_no_size(self):
        for name, data in (("t.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 8), ("n.txt", b"hello"), ("empty.png", b""),
                           ("cut.jpg", b"\xff\xd8\xff\xe0\x00"), ("huge.png", png(70000, 10))):
            with self.subTest(name=name):
                self.assertIsNone(attach.image_size(self.file(name, data)))
        self.assertIsNone(attach.image_size(os.path.join(self.dir, "missing.png")))

    def test_a_file_cut_anywhere_has_no_size_and_never_raises(self):
        # a stranger's bytes: every prefix of every format, a WebP shorter than its header, a movie box ending in "tkhd"
        whole = (("a.png", png(864, 204)), ("a.gif", gif(120, 80)), ("a.jpg", jpeg(400, 300, 6, "II")), ("x.webp", webp("VP8X", 640, 480)),
                 ("l.webp", webp("VP8L", 33, 17)), ("v.webp", webp("VP8 ", 50, 60)), ("a.mp4", movie(1280, 720)),
                 ("late.mp4", movie(640, 480, early=False)), ("big.mov", movie(1920, 1080, big=True)))
        for name, data in whole:
            for n in range(len(data)):
                with self.subTest(name=name, cut=n):
                    got = attach.image_size(self.file("cut-" + name, data[:n]))
                    self.assertIn(got, (None, attach.image_size(self.file("full-" + name, data))))
        tail = b"\0\0\0\x0cmoov" + b"tkhd"
        self.assertIsNone(attach.image_size(self.file("tail.mp4", tail)))
        self.assertIsNone(attach.image_size(self.file("short.webp", b"RIFF\0\0\0\0WEBPVP8L\0\0\0\0")))

    def test_only_a_regular_file_is_opened(self):
        folder = os.path.join(self.dir, "folder.png")
        os.mkdir(folder)
        with mock.patch("builtins.open", side_effect=AssertionError("opened")):
            self.assertIsNone(attach.image_size(folder))

    def test_a_row_is_measured_only_where_the_page_would_serve_the_file(self):
        shot, secret, film = self.file("s.png", png(864, 204)), self.file("secret.png", png(10, 10)), self.file("f.mp4", movie(320, 200))
        rows = [{"kind": "file", "image": True, "path": shot}, {"kind": "file", "image": True, "path": secret},
                {"kind": "in", "attachments": [{"path": secret, "mime": "image/png"}, {"path": film, "mime": "video/mp4"}]}]
        got = attach.sized(rows, lambda paths: {p: p for p in paths if p in (shot, film)})
        self.assertEqual((got[0]["w"], got[0]["h"]), (864, 204))
        self.assertNotIn("w", got[1])
        self.assertEqual([f.get("w") for f in got[2]["attachments"]], [None, 320])   # a message's video is measured too (a screen recording)

    def test_every_picture_of_an_answer_is_asked_about_in_one_call(self):
        # what the page may show is asked of the journal's index once per answer, not once per picture: each ask reads the journal on
        shot = self.file("s.png", png(864, 204))
        rows = [{"kind": "file", "image": True, "path": shot}, {"kind": "file", "image": True, "path": shot},
                {"kind": "in", "attachments": [{"path": self.file(f"m{n}.png", png(5, 5)), "mime": "image/png"} for n in range(3)]},
                {"kind": "out", "text": "hi"}]
        calls = []

        def many(paths):
            calls.append(list(paths))
            return {p: p for p in paths}
        attach.sized(rows, many)
        self.assertEqual(len(calls), 1, calls)
        self.assertEqual(len(calls[0]), 4, "a picture shown twice is asked about once")

    def test_rows_with_no_picture_do_not_ask_the_index_at_all(self):
        # a text chat is answered on every poll: asking about no paths still reads the journal on (a lock and two stats)
        rows = [{"kind": "out", "text": "hi"}, {"kind": "in", "attachments": [{"path": self.file("d.pdf", b"%PDF"), "mime": "application/pdf"}]},
                {"kind": "file", "image": False, "path": "/x/y.zip"}]

        def never(paths):
            raise AssertionError(f"asked about {paths}")
        got = attach.sized(rows, never)
        self.assertEqual(got, rows)

    def test_the_size_follows_the_file_when_it_is_replaced(self):
        path = self.file("a.png", png(10, 20))
        self.assertEqual(attach.image_size(path), (10, 20))
        self.file("a.png", png(30, 40) + b"\0")   # another size of the file: the remembered answer is not kept
        self.assertEqual(attach.image_size(path), (30, 40))

    def test_sized_rows_get_w_and_h_and_the_originals_are_left_alone(self):
        shot, other = self.file("s.png", png(864, 204)), self.file("d.pdf", b"%PDF")
        sent = {"kind": "file", "image": True, "path": shot}
        mine = {"kind": "in", "attachments": [{"path": shot, "mime": "image/png"}, {"path": other, "mime": "application/pdf"},
                                              {"path": os.path.join(self.dir, "gone.png"), "mime": "image/png"}]}
        plain = {"kind": "out", "text": "hi"}
        rows = [sent, mine, plain, {"kind": "file", "image": False, "path": other}]
        got = attach.sized(rows, self.anything)
        self.assertIsNot(got, rows, "the caller's list is left as it was: the sized rows come back in a new one")
        self.assertEqual(len(got), len(rows))
        self.assertEqual((got[0]["w"], got[0]["h"]), (864, 204))
        self.assertEqual([(f.get("w"), f.get("h")) for f in got[1]["attachments"]], [(864, 204), (None, None), (None, None)])
        self.assertIs(got[2], plain)
        self.assertNotIn("w", got[3])
        self.assertNotIn("w", sent, "a row the reader owns is replaced in the list, not edited")
        self.assertNotIn("w", mine["attachments"][0])


if __name__ == "__main__":
    unittest.main()
