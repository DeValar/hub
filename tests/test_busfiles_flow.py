"""Files over the hub bus between two cores of the stand (spec bus-files §4–§5, §11): a session attaches files to its
words for another hub, the core seals them once and sends a letter of v3 with their keys inside; the receiving core
asks for them, opens the parts the transport brought, puts them into attachments/ and gives the letter to its reader
with their paths; the sender hears the outcome and drops its copies. The transport here is the stand's folder: an
envelope is a file, and a file's sealed bytes go from the sender's serve/ into the receiver's pipe folder as parts —
the relay's pipe is tested by tests/test_relay_pipe.py."""
import tests  # noqa: F401 — keeps the machine's settings out
import base64
import io
import json
import os
import platforms
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tests.test_hubbus import need_lib, need_ssh
from tests import test_hubbus_s1 as base
from tests.test_hubbus_direct import own, session_put
from core import busd, buscli, busfiles, busfilesfold, busstate, liaison

PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 40
TOKEN = "ghp_" + "Ab3dE6gH9jK2mN5pQ8sT1vW4yZ7bC0eF3hJ6"   # the form of a token, not a real one


def relay_of_files(*hubs):
    """The stand's hubs are on a relay that carries files (its /v1/hello said 3)."""
    for h in hubs:
        h.bus["relay"] = {"url": "https://relay.example.test", "key": base64.b64encode(bytes(32)).decode(), "bus_v": 3}


def files_dir():
    d = tempfile.mkdtemp(prefix="files-")
    paths = {}
    for name, data in (("before.png", PNG), ("notes.txt", b"plain words\n" * 50)):
        paths[name] = os.path.join(d, name)
        with open(paths[name], "wb") as f:
            f.write(data)
    return d, paths


def attach(a, paths, text="field, before and after", session="api", to="bee"):
    """`hub send liaison --to bee --attach … "<text>"` from a session of A: (code, printed, refusals)."""
    if session not in a.st["sessions"]:
        a.up(session)
    with a.env():
        busd.write_view(a.h)
    rejected, out = {}, io.StringIO()
    argv = ["request", "--to", to, *[x for p in paths for x in ("--attach", p)], liaison.NAME, text]
    with a.env(), redirect_stdout(out):
        code = buscli.main(argv, session_put(a, session, rejected), lambda: a.st, a.h.state_dir, me=session,
                           outsider=None, rejected=rejected)
    return code, out.getvalue(), rejected


def carry(src, dst):
    """The transport's part on the stand: for each file dst wants (its transport view) that src serves, the sealed
    bytes as parts into dst's pipe folder."""
    with dst.env():
        busd.write_view(dst.h)
    view = busstate.transport_view(dst.st)
    serve = {s["id"]: s for s in busstate.transport_view(src.st)["serve"]}
    n = 0
    for job in view["fetch"]:
        if job["id"] not in serve or job["from"] != src.bus["me"]["fp"]:
            continue
        with open(busfiles.serve_path(src.h.state_dir, job["id"]), "rb") as f:
            sealed = f.read()
        folder = busfiles.pipe_dir(dst.h.state_dir, job["from"], job["id"])
        os.makedirs(folder, exist_ok=True)
        for i in range(busfiles.parts_of(job["padded"])):
            with open(os.path.join(folder, str(i)), "wb") as f:
                f.write(sealed[i * busfiles.SEALED:(i + 1) * busfiles.SEALED])
        n += 1
    return n


def tick(hub):
    with hub.env():
        busd.tick(hub.h)


@need_lib
@need_ssh
class Files(unittest.TestCase):
    def setUp(self):
        self.a, self.b, self.wire = base.acquainted()
        relay_of_files(self.a, self.b)
        own(self.a)
        self.folder, self.paths = files_dir()
        self.addCleanup(platforms.current.rmtree, self.folder)
        self.free = mock.patch.object(busfiles, "FREE_MIN", 0)
        self.free.start()
        self.addCleanup(self.free.stop)

    def test_a_screenshot_and_a_text_to_an_own_hub_come_with_the_words(self):
        a, b = self.a, self.b
        code, out, rejected = attach(a, [self.paths["before.png"], self.paths["notes.txt"]])
        self.assertEqual((code, rejected), (0, {}), out)
        (o,) = [x for x in a.bus["out"].values() if x.get("files")]
        self.assertEqual(o["status"], "signed")                                 # the core sent it itself
        self.assertEqual([(f["name"], f["type"], f["checked"]) for f in o["files"]],
                         [("before.png", "image/png", False), ("notes.txt", "text/plain", True)])
        head = json.loads(json.loads(base64.b64decode(o["envelope"]))["head"])
        self.assertEqual((head["v"], head["cls"]), (3, "liaison"))
        ids = [f["id"] for f in o["files"]]
        for fid in ids:   # the keys went into the sealed letter: not on the disk any more, never in the journal
            self.assertFalse(os.path.exists(busfiles.out_key_path(a.h.state_dir, fid)))
            self.assertTrue(os.path.exists(busfiles.serve_path(a.h.state_dir, fid)))
        self.assertEqual([s["id"] for s in busstate.transport_view(a.st)["serve"]], sorted(ids))
        self.wire.settle()
        (bid, item) = next((k, x) for k, x in b.bus["inbox"].items() if x.get("files"))
        self.assertTrue(item.get("files_hold"))                                 # waits for its files
        self.assertFalse([m for m in b.messages_to(liaison.NAME) if bid in m["text"]])
        self.assertEqual(len(busstate.transport_view(b.st)["fetch"]), 2)
        self.assertEqual(carry(a, b), 2)
        tick(b)
        rows = busfilesfold.rows(b.bus, b.bus["inbox"][bid])
        self.assertEqual([r["state"] for r in rows], ["ready", "ready"])
        with open(rows[0]["path"], "rb") as f:
            self.assertEqual(f.read(), PNG)
        self.assertEqual(os.path.basename(os.path.dirname(rows[0]["path"])), f"bus-{bid}-1")
        self.assertEqual(oct(os.stat(rows[0]["path"]).st_mode & 0o777), "0o600")
        self.assertNotIn("files_hold", b.bus["inbox"][bid])                     # released: all of them came
        (m,) = [m for m in b.messages_to(liaison.NAME) if bid in m["text"]]
        self.assertIn("before.png", m["text"])
        self.assertNotIn(rows[0]["path"], m["text"])                            # the liaison gets names, not paths
        # the outcome goes back; the sender's copies go
        self.wire.settle()
        self.assertEqual([a.bus["files_out"][f]["state"] for f in ids], ["taken", "taken"])
        for fid in ids:
            self.assertFalse(os.path.exists(busfiles.serve_dir(a.h.state_dir, fid)))
        # the journals hold no file's bytes and no key
        for hub in (a, b):
            with open(os.path.join(hub.h.state_dir, "journal.jsonl"), "rb") as f:
                journal = f.read()
            self.assertNotIn(base64.b64encode(PNG[:48]), journal)
            self.assertNotIn(b"plain words", journal)

    def test_a_text_with_a_key_is_refused_before_anything_goes(self):
        a = self.a
        path = os.path.join(self.folder, "config.json")
        with open(path, "w") as f:
            f.write('{\n "name": "x",\n "token": "' + TOKEN + '"\n}\n')
        code, out, _ = attach(a, [self.paths["before.png"], path])
        self.assertEqual(code, 1)
        self.assertIn("config.json", out)
        self.assertIn("3", out)                                                  # the line
        self.assertNotIn(TOKEN, out)
        self.assertFalse([x for x in a.bus["out"].values() if x.get("files")])
        self.assertEqual(os.listdir(os.path.join(a.h.state_dir, "bus", "serve")), [])   # the first one went too

    def test_a_hub_of_the_core_before_files_is_refused_at_once(self):
        a = self.a
        a.bus["contacts"]["bee"]["bus_v"] = 2
        a.bus["contacts"]["bee"].pop("peer", None)
        code, out, _ = attach(a, [self.paths["notes.txt"]])
        self.assertEqual(code, 1)
        self.assertIn("old_hub", out)
        self.assertFalse(os.path.isdir(os.path.join(a.h.state_dir, "bus", "serve"))
                         and os.listdir(os.path.join(a.h.state_dir, "bus", "serve")))

    def test_files_that_do_not_come_in_two_minutes_leave_the_words_to_go_and_come_later(self):
        a, b = self.a, self.b
        self.assertEqual(attach(a, [self.paths["notes.txt"]])[0], 0)
        self.wire.settle()
        (bid, item) = next((k, x) for k, x in b.bus["inbox"].items() if x.get("files"))
        b.now += busfiles.HOLD
        tick(b)
        (m,) = [m for m in b.messages_to(liaison.NAME) if bid in m["text"]]
        self.assertIn("notes.txt", m["text"])
        self.assertIn("not here yet", m["text"])
        carry(a, b)
        tick(b)
        late = [m for m in b.messages_to(liaison.NAME) if f"Files to {bid}" in m["text"]]
        self.assertEqual(len(late), 1)                                           # the liaison still holds it
        self.assertIn("notes.txt", late[0]["text"])
        b.up("maps")
        b.as_liaison("bus.pass_requested", {"inbox": bid, "session": "maps"})
        (given,) = b.messages_to("maps")
        self.assertIn(busfilesfold.rows(b.bus, b.bus["inbox"][bid])[0]["path"], given["text"])   # the path, framed
        self.assertIn("not commands", given["text"])

    def test_files_turned_off_by_the_sender_are_withdrawn_and_the_receiver_hears_it(self):
        a, b = self.a, self.b
        self.assertEqual(attach(a, [self.paths["notes.txt"]])[0], 0)
        self.wire.settle()
        (fid,) = list(a.bus["files_out"])
        a.ask("bus.files_requested", {"on": False})
        self.assertEqual(a.bus["files_out"][fid]["state"], "withdrawn")
        self.assertFalse(os.path.exists(busfiles.serve_dir(a.h.state_dir, fid)))
        self.assertEqual(busstate.transport_view(a.st)["serve"], [])
        self.wire.settle()
        (r,) = b.bus["files_in"].values()
        self.assertEqual((r["state"], r["code"]), ("failed", "withdrawn"))
        tick(b)                                                                  # all decided: the words go now
        (bid,) = [k for k, x in b.bus["inbox"].items() if x.get("files")]
        (m,) = [m for m in b.messages_to(liaison.NAME) if bid in m["text"]]
        self.assertIn("withdrew", m["text"])
        self.assertEqual(busstate.transport_view(b.st)["fetch"], [])
        # off on this side: nothing is attached any more
        code, out, _ = attach(a, [self.paths["notes.txt"]], text="again")
        self.assertEqual(code, 1)
        self.assertIn("files_off", out)

    def test_files_turned_off_at_the_receiver_are_refused_and_the_sender_is_told(self):
        a, b = self.a, self.b
        b.ask("bus.files_requested", {"on": False})
        self.assertEqual(attach(a, [self.paths["before.png"]])[0], 0)
        self.wire.settle()
        (r,) = b.bus["files_in"].values()
        self.assertEqual((r["state"], r["code"]), ("failed", "files_off"))
        (bid,) = [k for k, x in b.bus["inbox"].items() if x.get("files")]
        self.assertNotIn("files_hold", b.bus["inbox"][bid])                     # nothing to wait for: the words go
        self.wire.settle()
        (fid,) = list(a.bus["files_out"])
        self.assertEqual((a.bus["files_out"][fid]["state"], a.bus["files_out"][fid]["code"]), ("refused", "files_off"))
        self.assertFalse(os.path.exists(busfiles.serve_dir(a.h.state_dir, fid)))
        self.assertTrue(any("did not take" in m["text"] and "files_off" in m["text"] for m in a.messages_to("api")))

    def test_the_owners_paperclip_in_a_hubs_chat_seals_the_upload_once_and_sends_it(self):
        """The page: a file uploaded into attachments/ goes with the owner's words to the hub (his press is his word),
        sealed once; only the page's own uploads go this way; the hub's feed shows it with its fate."""
        import types
        from modules.web import attach as att
        from modules.web.busweb import BusWeb
        a, b = self.a, self.b
        up = att.new_path(a.h.state_dir, "photo.png")
        with open(up, "wb") as f:
            f.write(PNG)

        class Flow:
            def chat(self, name, text, confirm=False, attach=None):
                ev = a.ask("bus.chat_requested", {"contact": name, "text": text, "to_hub": True,
                                                  **({"attach": attach} if attach else {})})
                why = a.verdict(ev)
                return types.SimpleNamespace(ok=why is None, code=None if why is None else "refused", text=why)
        page = BusWeb(types.SimpleNamespace(state_dir=a.h.state_dir, t=lambda key, **_: key))
        with mock.patch.object(BusWeb, "state", return_value=a.st), mock.patch.object(BusWeb, "flow",
                                                                                     lambda self, *x, **k: Flow()):
            code, got = page.act({"op": "chat", "name": "bee", "text": "", "files": [up]})
            self.assertEqual((code, got), (200, {"ok": True}))
            self.assertTrue(os.path.exists(up))                                   # the upload stays his attachment
            got_in = os.path.join(att.root(a.h.state_dir), "bus-b7-1", "x.png")   # a file another hub sent: not this way
            os.makedirs(os.path.dirname(got_in))
            with open(got_in, "wb") as f:
                f.write(PNG)
            self.assertEqual(page.act({"op": "chat", "name": "bee", "text": "x", "files": [got_in]})[0], 400)
            (o,) = [x for x in a.bus["out"].values() if x.get("files")]
            self.assertTrue(o.get("press"))
            self.assertEqual(o["text"], "photo.png")                              # files alone: their names are the words
            code, got = page.act({"op": "chat", "name": "bee", "text": "x", "files": ["/etc/hostname"]})
            self.assertEqual(code, 400)                                           # only the owner's uploads
            rows, _ = page.history(a.st, "bee")
        (row,) = [r for r in rows if r.get("files")]
        self.assertEqual([(f["name"], f["state"]) for f in row["files"]], [("photo.png", "sent")])
        with open(row["files"][0]["path"], "rb") as f:
            self.assertEqual(f.read(), PNG)                                       # the open copy the page shows
        self.wire.settle()
        self.assertEqual(carry(a, b), 1)

    def test_the_owners_words_refused_for_a_key_keep_their_files_for_his_yes(self):
        """`hub bus chat X --attach F "token=…"`: refused as `secret`; his yes later, past the files' timer, takes the
        same sealed files."""
        a = self.a
        rec = busfiles.prepare(a.h.state_dir, self.paths["notes.txt"], thumbs=True)
        words = f"here: {TOKEN}"
        first = a.ask("bus.chat_requested", {"contact": "bee", "text": words, "to_hub": True, "attach": [rec]})
        self.assertIsNone(a.verdict(first))
        (o,) = [x for x in a.bus["out"].values() if x.get("files")]
        self.assertEqual((o["status"], o["code"]), ("refused", "secret"))
        a.now += 120
        a.h.__dict__.pop("bus_files_at", None)
        tick(a)                                                                  # the files' timer: they stay
        self.assertEqual(a.bus["files_out"][rec["id"]]["state"], "asked")
        again = a.ask("bus.chat_requested", {"contact": "bee", "text": words, "to_hub": True, "attach": [rec],
                                             "confirm": True})
        self.assertIsNone(a.verdict(again))
        self.assertEqual(a.bus["files_out"][rec["id"]]["state"], "sent")

    def test_a_promise_and_a_copy_left_by_a_killed_process_go_at_the_daemons_start(self):
        a = self.a
        self.assertIsNone(busfiles.promise(a.h.state_dir, "out-" + "c" * 32, 10 * 2 ** 20, "out", now=a.now - 7200))
        orphan = busfiles.serve_dir(a.h.state_dir, "d" * 32)
        os.makedirs(orphan)
        os.utime(orphan, (a.now - 7200, a.now - 7200))
        a.h.__dict__.pop("bus_files_started", None)   # the daemon of a new process
        tick(a)
        self.assertEqual(busfiles._book(a.h.state_dir), {})
        self.assertFalse(os.path.exists(orphan))
        # a copy left by a request the core never took, while the daemon runs: the minute's sweep takes it
        thumb = busfiles.thumb_dir(a.h.state_dir, "e" * 32)
        os.makedirs(thumb)
        os.utime(thumb, (a.now - 7200, a.now - 7200))
        a.now += 61
        tick(a)
        self.assertFalse(os.path.exists(thumb))

    def owner_cli(self, hub, argv):
        """The owner's terminal: `hub bus …` as core/buscli runs it."""
        import contextlib
        out = io.StringIO()

        def put(type_, entity, data, say=True):
            return hub.rec(type_, {**data, "channel": "cli", "owner": True}, entity)["seq"]
        with hub.env(), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = buscli.main(argv, put, lambda: hub.h.state, hub.h.state_dir)
        return code, out.getvalue()

    def test_the_folder_stand_carries_a_files_parts(self):
        a, b = self.a, self.b
        folder = tempfile.mkdtemp(prefix="wire-")
        self.addCleanup(platforms.current.rmtree, folder)
        self.assertEqual(attach(a, [self.paths["before.png"]])[0], 0)
        self.assertEqual(self.owner_cli(a, ["wire", folder])[0], 0)       # the letter and the file's parts
        for _ in range(2):                                                # the letter, then the file it offers
            self.assertEqual(self.owner_cli(b, ["wire", folder])[0], 0)
        tick(b)
        (r,) = b.bus["files_in"].values()
        self.assertEqual(r["state"], "ready")
        with open(r["path"], "rb") as f:
            self.assertEqual(f.read(), PNG)

    def test_the_opened_half_of_a_file_that_will_not_come_goes(self):
        a, b = self.a, self.b
        path = os.path.join(self.folder, "big.bin")
        with open(path, "wb") as f:
            f.write(os.urandom(3 * busfiles.PART))
        self.assertEqual(attach(a, [path])[0], 0)
        self.wire.settle()
        carry(a, b)
        (r,) = b.bus["files_in"].values()
        for n in (1, 2):   # only part 0 came
            os.unlink(os.path.join(busfiles.pipe_dir(b.h.state_dir, r["fp"], r["id"]), str(n)))
        tick(b)
        half = os.path.join(b.h.state_dir, "attachments", f"bus-{r['inbox']}-1")
        self.assertTrue(os.path.exists(os.path.join(half, ".incoming.part")))
        b.ask("bus.files_requested", {"on": False})
        self.assertEqual(b.bus["files_in"][busfilesfold.key_of(r["fp"], r["id"])]["state"], "failed")
        self.assertFalse(os.path.exists(half))
        self.assertEqual(busfiles._book(b.h.state_dir), {})

    def test_a_file_whose_last_part_opened_before_a_stop_is_finished_after_it(self):
        """The core stopped after the last part was opened and before its fact: no part lies in the pipe's folder any
        more, the transport asks for none — the file is finished from what is opened, not left to expire."""
        a, b = self.a, self.b
        for stop in ("checked", "opened"):   # a stop after the hash and its rename, or before them
            with self.subTest(stop=stop):
                path = os.path.join(self.folder, f"{stop}.bin")
                data = os.urandom(3 * busfiles.PART + 77)
                with open(path, "wb") as f:
                    f.write(data)
                self.assertEqual(attach(a, [path])[0], 0)
                self.wire.settle()
                carry(a, b)
                (r,) = [x for x in b.bus["files_in"].values() if x["name"] == f"{stop}.bin"]
                incoming = os.path.join(b.h.state_dir, "attachments", f"bus-{r['inbox']}-1", ".incoming")
                folder = busfiles.pipe_dir(b.h.state_dir, r["fp"], r["id"])
                self.assertEqual(busfiles.open_parts(b.h.state_dir, r["fp"], r, incoming)[0], "ready")
                if stop == "opened":
                    os.replace(incoming, incoming + ".part")
                busfiles._RUNNING.clear()                                       # a new process
                self.assertEqual(busfiles.next_part(folder, r["parts"]), r["parts"])   # nothing more is asked
                tick(b)
                got = b.bus["files_in"][busfilesfold.key_of(r["fp"], r["id"])]
                self.assertEqual(got["state"], "ready")
                with open(got["path"], "rb") as f:
                    self.assertEqual(f.read(), data)

    def test_the_files_records_go_with_their_letters(self):
        """The fold's hourly prune: the record of a file we got goes with its item of the inbox, of a file we sent —
        with its outgoing record; the state does not keep every file ever sent."""
        a, b = self.a, self.b
        self.assertEqual(attach(a, [self.paths["before.png"]])[0], 0)
        self.wire.settle()
        carry(a, b)
        tick(b)
        self.wire.settle()
        self.assertEqual([r["state"] for r in a.bus["files_out"].values()], ["taken"])
        self.assertEqual([r["state"] for r in b.bus["files_in"].values()], ["ready"])
        for hub in (a, b):
            hub.now += busfiles.TERM + 15 * 86400
            busstate._inbound(hub.bus, "core.bus_received", {}, hub.now)   # the next envelope's hourly prune
        self.assertEqual((a.bus["files_out"], b.bus["files_in"]), ({}, {}))

    def test_a_muted_hubs_file_to_the_owner_is_kept_and_not_shown_to_him(self):
        """The other owner's chat with a file (a letter written as the chat of the previous release, `for: owner`): the
        file of a known hub goes to the page and Telegram as his words do; of a muted one it is kept, never shown — as
        its words are not."""
        a, b = self.a, self.b
        for muted in (False, True):
            with self.subTest(muted=muted):
                self.assertEqual(attach(a, [self.paths["before.png"]], text=f"look {muted}")[0], 0)
                self.wire.settle()
                (item,) = [x for x in b.bus["inbox"].values() if x["text"] == f"look {muted}"]
                item.update(chat=True, status="muted" if muted else "ok")   # as the fold keeps such a letter
                self.assertEqual(carry(a, b), 1)
                tick(b)
                (r,) = [x for x in b.bus["files_in"].values() if b.bus["inbox"][x["inbox"]]["text"] == f"look {muted}"]
                self.assertEqual(r["state"], "ready")
                with open(os.path.join(b.h.state_dir, "journal.jsonl"), encoding="utf-8") as f:
                    shown = [e for e in map(json.loads, f) if e["type"] == "owner.notify"
                             and ((e["data"] or {}).get("bus") or {}).get("path") == r["path"]]
                self.assertEqual(len(shown), 0 if muted else 1)

    def test_the_owner_confirms_his_own_file_with_a_key_as_his_key_like_words(self):
        a = self.a
        path = os.path.join(self.folder, "creds.txt")
        with open(path, "w") as f:
            f.write(f"token={TOKEN}\n")
        code, out = self.owner_cli(a, ["chat", "bee", "--attach", path, "here it is", "--yes"])
        self.assertEqual(code, 0, out)
        self.assertIn("creds.txt", out)                                    # he was told what it is
        self.assertNotIn(TOKEN, out)
        (o,) = [x for x in a.bus["out"].values() if x.get("files")]
        self.assertEqual(o["status"], "signed")
        code, out, _ = attach(a, [path])                                   # a session's — refused
        self.assertEqual(code, 1)

    def test_the_sender_hears_not_confirmed_when_the_term_passes(self):
        a = self.a
        self.assertEqual(attach(a, [self.paths["notes.txt"]])[0], 0)
        (fid,) = [r["id"] for r in a.bus["files_out"].values()]
        a.now += busfiles.TERM + 60
        a.h.__dict__.pop("bus_files_at", None)
        tick(a)
        self.assertEqual(a.bus["files_out"][fid]["state"], "expired")
        self.assertFalse(os.path.exists(busfiles.serve_dir(a.h.state_dir, fid)))
        self.assertTrue(any("did not confirm" in m["text"] for m in a.messages_to("api")))


if __name__ == "__main__":
    unittest.main()
