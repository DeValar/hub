"""Files over the hub bus, the core's handling of a file's bytes (spec bus-files §4, §5.2, §8.1): the sender's one pass
(hash, the check of a text for keys, the sealed parts), the receiver's parts opened into a file, the marks of a
downloaded file and the one book of the disk's promised space."""
import tests  # noqa: F401 — keeps the machine's settings out
import hashlib
import os
import platforms
import shutil
import tempfile
import unittest
from unittest import mock

from tests.test_hubbus import need_lib
from core import busfiles as bf

TOKEN = "ghp_" + "Ab3dE6gH9jK2mN5pQ8sT1vW4yZ7bC0eF3hJ6"   # the form of a token, not a real one


class Sizes(unittest.TestCase):
    def test_the_example_of_the_spec(self):
        padded = bf.padme(2_500_000)
        self.assertEqual((padded, bf.parts_of(padded), bf.sealed_size(padded)), (2_555_904, 3, 2_555_952))
        self.assertEqual(bf.sealed_from(padded, 2), 458_768)      # a pipe that goes on from part 2

    def test_padme_adds_at_most_an_eighth_and_never_takes(self):
        for n in (1, 2, 7, 100, 4097, 65_537, 10 ** 6, 2 ** 30 - 1, 2 ** 30):
            p = bf.padme(n)
            self.assertGreaterEqual(p, n)
            self.assertLessEqual(p, n + n // 8 + 1, n)
        self.assertEqual(bf.padme(2 ** 30), 2 ** 30)              # the ceiling pads to itself

    def test_the_kind_is_by_the_bytes(self):
        self.assertEqual(bf.sniff(b"\x89PNG\r\n\x1a\n...."), "image/png")
        self.assertEqual(bf.sniff(b"%PDF-1.7\n"), "application/pdf")
        self.assertEqual(bf.sniff(b"RIFF\0\0\0\0WEBPVP8 "), "image/webp")
        self.assertIsNone(bf.sniff(b"#!/bin/sh\n"))

    def test_the_landed_name(self):
        self.assertEqual(bf.landed_name("shot.sh", "image/png", runnable_mark=False), "shot.sh.png")   # PNG named .sh
        self.assertEqual(bf.landed_name("run.sh", None, runnable_mark=True), "run.sh.blocked")
        self.assertEqual(bf.landed_name("run.sh", None, runnable_mark=False), "run.sh")
        self.assertEqual(bf.landed_name("photo.JPEG", "image/jpeg", runnable_mark=True), "photo.JPEG")
        self.assertEqual(bf.landed_name("../../x.pdf", "application/pdf", runnable_mark=True), "x.pdf")


class Text(unittest.TestCase):
    def check(self, data, part=7):
        c = bf.TextCheck()
        for i in range(0, len(data), part):
            c.feed(data[i:i + part], final=i + part >= len(data))
            if c.found:
                break
        return c

    def test_a_key_is_found_with_its_line_and_text_without_one_is_checked(self):
        c = self.check(f"line one\nline two\n\"token\": \"{TOKEN}\"\n".encode())
        self.assertEqual((c.verdict(), c.found), ("secret", 3))
        self.assertEqual(self.check("plain words\nand more\n".encode()).verdict(), "checked")

    def test_a_character_split_between_parts_is_read_whole(self):
        self.assertEqual(self.check(("ψυχή " * 50).encode(), part=3).verdict(), "checked")

    def test_a_zero_or_a_bad_byte_anywhere_makes_it_unchecked(self):
        self.assertEqual(self.check(b"words\n" * 10 + b"\0").verdict(), "unchecked")
        self.assertEqual(self.check(b"words\n" * 10 + b"\xff").verdict(), "unchecked")   # the last byte

    def test_a_key_across_two_windows_is_in_the_overlap(self):
        with mock.patch.object(bf, "WINDOW", 4096), mock.patch.object(bf, "OVERLAP", 512):
            for at in range(4096 - 60, 4096 + 10, 7):
                data = ("a" * at + f" token={TOKEN} " + "b" * 3000).encode()
                self.assertEqual(self.check(data, part=1000).verdict(), "secret", at)

    def test_memory_is_a_window_on_one_long_line(self):
        with mock.patch.object(bf, "WINDOW", 4096), mock.patch.object(bf, "OVERLAP", 512):
            c = bf.TextCheck()
            for _ in range(200):
                c.feed(b"word " * 400)
                self.assertLess(len(c.buf), 4096 + 512 + 2000)
            c.feed(b"", final=True)
            self.assertEqual(c.verdict(), "checked")


def check_landed(t, where, path):
    """The landed file carries the system's own mark (macOS com.apple.quarantine; Windows the Zone.Identifier stream
    of the Internet zone; Linux a runnable name ends with .blocked) and has no right to run."""
    import subprocess
    os_name = platforms.current.APP_OS
    if os_name == "mac":
        r = subprocess.run(["/usr/bin/xattr", "-p", "com.apple.quarantine", path], capture_output=True, text=True)
        t.assertEqual(r.returncode, 0, r.stderr)
        t.assertTrue(r.stdout.startswith("0081;"), r.stdout)
    elif os_name == "windows":
        with open(path + ":Zone.Identifier", encoding="ascii") as f:
            t.assertIn("ZoneId=3", f.read())
    else:
        t.assertTrue(path.endswith("run.sh.blocked"), path)
    if os_name != "windows":
        t.assertEqual(oct(os.stat(path).st_mode & 0o777), "0o600")
        t.assertFalse(os.access(path, os.X_OK))
        with t.assertRaises(PermissionError):   # tried as a program: the system refuses it, nothing ran
            subprocess.run([path], capture_output=True)
    t.assertFalse(os.path.exists(os.path.join(where, "ran")))


class Marks(unittest.TestCase):
    """Probe P-7 on every system, without the bus's library: a received file as the daemon lands it."""

    def test_a_landed_runnable_file_carries_the_systems_mark_and_never_runs(self):
        state = tempfile.mkdtemp(prefix="busmark-")
        self.addCleanup(platforms.current.rmtree, state)
        where = os.path.join(state, "attachments", "bus-b6-1")
        os.makedirs(where)
        path = os.path.join(where, bf.landed_name("run.sh", None))
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)   # as busfiles.open_parts leaves it
        with os.fdopen(fd, "wb") as f:
            f.write(b"#!/bin/sh\necho ran > \"$(dirname \"$0\")/ran\"\n")
        os.chmod(path, 0o600)
        bf.mark_downloaded(path)
        check_landed(self, where, path)


@need_lib
class Files(unittest.TestCase):
    def setUp(self):
        self.state = tempfile.mkdtemp(prefix="busfiles-")
        self.addCleanup(platforms.current.rmtree, self.state)
        self.free = mock.patch.object(bf, "FREE_MIN", 0)
        self.free.start()
        self.addCleanup(self.free.stop)

    def file(self, data, name="f.bin"):
        path = os.path.join(self.state, "src-" + name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def carry(self, rec, fp="hb1-" + "a" * 26, cut=None):
        """The transport's part: the sealed bytes from serve/ into the receiver's pipe folder, a part a file; the key as
        the receiving core writes it from the letter."""
        with open(bf.serve_path(self.state, rec["id"]), "rb") as f:
            sealed = f.read()
        self.assertEqual(len(sealed), bf.sealed_size(rec["padded"]))
        folder = bf.pipe_dir(self.state, fp, rec["id"])
        os.makedirs(folder, exist_ok=True)
        for i in range(rec["parts"]):
            blob = sealed[i * bf.SEALED:(i + 1) * bf.SEALED]
            if cut:
                blob = cut(i, blob)
            with open(os.path.join(folder, str(i)), "wb") as f:
                f.write(blob)
        bf.write_secret(bf.in_key_path(self.state, fp, rec["id"]), bf.read_secret(bf.out_key_path(self.state, rec["id"])))
        return fp

    def test_a_file_goes_and_comes_back_whole(self):
        data = os.urandom(2_500_000)
        rec = bf.prepare(self.state, self.file(data))
        self.assertEqual((rec["size"], rec["padded"], rec["parts"], rec["type"], rec["checked"]),
                         (2_500_000, 2_555_904, 3, "application/octet-stream", False))
        self.assertEqual(rec["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(oct(os.stat(bf.out_key_path(self.state, rec["id"])).st_mode & 0o777), "0o600")
        fp = self.carry(rec)
        target = os.path.join(self.state, "attachments", "bus-b1-1", "f.bin")
        self.assertEqual(bf.open_parts(self.state, fp, rec, target, budget=bf.SEALED), ("more", None))   # a part a time
        self.assertEqual(bf.done_of(bf.pipe_dir(self.state, fp, rec["id"])), 1)
        self.assertEqual(bf.open_parts(self.state, fp, rec, target), ("ready", None))
        with open(target, "rb") as f:
            self.assertEqual(f.read(), data)
        self.assertEqual(os.listdir(bf.pipe_dir(self.state, fp, rec["id"])), ["done"])   # the parts went as opened

    def test_a_changed_moved_or_cut_part_does_not_open(self):
        rec = bf.prepare(self.state, self.file(os.urandom(3 * bf.PART)))
        target = os.path.join(self.state, "out", "x")
        for cut in (lambda i, b: b[:5] + bytes([b[5] ^ 1]) + b[6:] if i == 1 else b,   # a changed byte
                    lambda i, b: b[:-1] if i == 2 else b):                             # cut short
            bf.gone(os.path.join(self.state, "bus", "pipes"))
            fp = self.carry(rec, cut=cut)
            self.assertEqual(bf.open_parts(self.state, fp, rec, target), ("bad", "bad_files"))
        bf.gone(os.path.join(self.state, "bus", "pipes"))
        fp = self.carry(rec)
        folder = bf.pipe_dir(self.state, fp, rec["id"])
        os.replace(os.path.join(folder, "0"), os.path.join(folder, "x"))
        os.replace(os.path.join(folder, "1"), os.path.join(folder, "0"))               # part 1 in part 0's place
        self.assertEqual(bf.open_parts(self.state, fp, rec, target), ("bad", "bad_files"))

    def test_the_hash_is_kept_as_parts_open_and_caught_up_after_a_restart(self):
        data = os.urandom(3 * bf.PART + 99)
        rec = bf.prepare(self.state, self.file(data))
        fp = self.carry(rec)
        target = os.path.join(self.state, "attachments", "bus-b2-1", "f.bin")
        self.assertEqual(bf.open_parts(self.state, fp, rec, target, budget=bf.SEALED), ("more", None))
        bf._RUNNING.clear()                                    # a core that restarted mid-file
        self.assertEqual(bf.open_parts(self.state, fp, rec, target, budget=bf.SEALED), ("more", None))
        self.assertEqual(bf.open_parts(self.state, fp, rec, target), ("ready", None))
        with open(target, "rb") as f:
            self.assertEqual(f.read(), data)
        self.assertEqual(bf._RUNNING, {})

    def test_the_opened_bytes_gone_mid_file_start_the_pipe_from_part_zero(self):
        rec = bf.prepare(self.state, self.file(os.urandom(3 * bf.PART)))
        fp = self.carry(rec)
        folder = bf.pipe_dir(self.state, fp, rec["id"])
        target = os.path.join(self.state, "attachments", "bus-b3-1", "f.bin")
        bf.open_parts(self.state, fp, rec, target, budget=bf.SEALED)
        self.assertEqual(bf.done_of(folder), 1)
        os.unlink(target + ".part")                            # a clean-up took the half file
        self.assertEqual(bf.open_parts(self.state, fp, rec, target)[0], "more")
        self.assertEqual(bf.done_of(folder), 0)
        self.assertEqual(bf.next_part(folder, rec["parts"]), 0)   # the transport asks from the first part again

    def test_a_half_file_shorter_than_its_opened_parts_starts_from_part_zero(self):
        rec = bf.prepare(self.state, self.file(os.urandom(3 * bf.PART)))
        fp = self.carry(rec)
        folder = bf.pipe_dir(self.state, fp, rec["id"])
        target = os.path.join(self.state, "attachments", "bus-b4-1", "f.bin")
        bf.open_parts(self.state, fp, rec, target, budget=bf.SEALED)
        with open(target + ".part", "r+b") as f:                   # its data never reached the disk (a power loss)
            f.truncate(100)
        bf._RUNNING.clear()
        self.assertEqual(bf.open_parts(self.state, fp, rec, target)[0], "more")
        self.assertEqual(bf.next_part(folder, rec["parts"]), 0)    # asked from the first part, not stuck

    def test_a_received_file_carries_the_systems_mark_and_never_runs(self):
        """Spec bus-files §5.2, probe P-7: a file another hub sent lies 0600 with the system's own mark of a file from
        the network — macOS com.apple.quarantine, Windows the Zone.Identifier stream of the Internet zone — and on Linux
        a runnable one ends with .blocked; nothing gives it the right to run."""
        script = b"#!/bin/sh\necho ran > \"$(dirname \"$0\")/ran\"\n"
        rec = bf.prepare(self.state, self.file(script, "run.sh"), name="run.sh")
        fp = self.carry(rec)
        where = os.path.join(self.state, "attachments", "bus-b5-1")
        got, kind = bf.open_parts(self.state, fp, rec, os.path.join(where, ".incoming"))
        self.assertEqual(got, "ready")
        path = os.path.join(where, bf.landed_name("run.sh", kind))
        os.replace(os.path.join(where, ".incoming"), path)
        check_landed(self, where, path)

    def test_another_files_key_does_not_open_it(self):
        rec = bf.prepare(self.state, self.file(os.urandom(5000)))
        fp = self.carry(rec)
        bf.write_secret(bf.in_key_path(self.state, fp, rec["id"]), os.urandom(32))
        self.assertEqual(bf.open_parts(self.state, fp, rec, os.path.join(self.state, "x")), ("bad", "bad_files"))

    def test_a_text_with_a_key_is_refused_and_leaves_nothing(self):
        path = self.file(("ordinary words\n" * 5 + f'"token": "{TOKEN}"\n').encode(), "config.json")
        with self.assertRaises(bf.Refused) as e:
            bf.prepare(self.state, path, name="config.json")
        self.assertEqual((e.exception.code, e.exception.name, e.exception.line), ("secret", "config.json", 6))
        self.assertEqual(os.listdir(os.path.join(self.state, "bus", "serve")), [])
        self.assertFalse(os.listdir(os.path.join(self.state, "bus", "keys")) if os.path.isdir(
            os.path.join(self.state, "bus", "keys")) else [])
        self.assertEqual(bf._book(self.state), {})                                 # the promise is kept

    def test_a_text_and_a_picture(self):
        rec = bf.prepare(self.state, self.file(b"just words\n" * 1000, "notes.txt"))
        self.assertEqual((rec["type"], rec["checked"]), ("text/plain", True))
        png = b"\x89PNG\r\n\x1a\n" + os.urandom(3000)
        rec = bf.prepare(self.state, self.file(png, "shot.png"), name="shot.png", thumbs=True)
        self.assertEqual((rec["type"], rec["checked"]), ("image/png", False))
        with open(os.path.join(bf.thumb_dir(self.state, rec["id"]), "shot.png"), "rb") as f:
            self.assertEqual(f.read(), png)                                        # the open copy for the page
        rec = bf.prepare(self.state, self.file(b"words\n", "a.txt"), thumbs=True)
        self.assertFalse(os.path.exists(bf.thumb_dir(self.state, rec["id"])))    # a picture's only

    def test_the_ceiling_and_the_empty_file(self):
        with mock.patch.object(bf, "FILE_MAX", 100):
            self.assertEqual(bf.prepare(self.state, self.file(b"x" * 100))["size"], 100)
            with self.assertRaises(bf.Refused) as e:
                bf.prepare(self.state, self.file(b"x" * 101))
            self.assertEqual(e.exception.code, "too_big")
        with self.assertRaises(bf.Refused) as e:
            bf.prepare(self.state, self.file(b""))
        self.assertEqual(e.exception.code, "empty")

    def test_the_file_changed_after_the_request_changes_nothing_sent(self):
        path = self.file(b"first version\n" * 100)
        rec = bf.prepare(self.state, path)
        with open(path, "wb") as f:
            f.write(b"another one\n" * 100)
        fp = self.carry(rec)
        target = os.path.join(self.state, "y")
        self.assertEqual(bf.open_parts(self.state, fp, rec, target), ("ready", None))
        with open(target, "rb") as f:
            self.assertEqual(f.read(), b"first version\n" * 100)

    def test_one_book_for_both_sides(self):
        disk = shutil.disk_usage(self.state)._replace(free=bf.FREE_MIN + 10 * 2 ** 20)   # ten MiB above the reserve
        with mock.patch.object(bf, "FREE_MIN", 5 * 2 ** 30), \
                mock.patch.object(bf.shutil, "disk_usage", lambda path: disk._replace(free=5 * 2 ** 30 + 10 * 2 ** 20)):
            self.assertIsNone(bf.promise(self.state, "in-1", 6 * 2 ** 20, "in"))
            self.assertEqual(bf.promise(self.state, "out-2", 6 * 2 ** 20, "out"), "disk")   # the same free space
            bf.keep(self.state, "in-1")
            self.assertIsNone(bf.promise(self.state, "out-2", 6 * 2 ** 20, "out"))
        self.assertEqual(bf.promise(self.state, "out-3", 10, "out", most=15, used=lambda: 6), "files_full")
        bf.forget_promises(self.state, keep_keys=set(), older=0)
        self.assertEqual(bf._book(self.state), {})


if __name__ == "__main__":
    unittest.main()
