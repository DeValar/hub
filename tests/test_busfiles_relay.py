"""Files over the hub bus through a real relay with the hubs' own transports (spec bus-files §5.1, §6, §11 case 1): A's
session attaches a file for B, the letter goes through the relay; B's transport asks the relay for the file, the
relay pairs the two hubs at their long polls, A's transport gives the sealed bytes from its serve/ to the pipe and B's
writes them into its pipe folder part by part; B's core opens them and A hears «taken». Without cryptography ≥ 47 and
ssh-keygen — skipped."""
import tests  # noqa: F401 — keeps the machine's settings out
import os
import time
import unittest
from unittest import mock

from tests.test_hubbus import need_lib, need_ssh
from tests.test_hubbus_l0 import joined, make_link, paste
from tests import test_hubbus_l0_relay as through   # the module: its class here would run its tests again
from tests.test_busfiles_flow import attach
from core import busd, busfiles, busfilesfold, liaison

PERSON = {"id": "c0000a0b2", "name": "Pat Lee"}


@need_lib
@need_ssh
class FilesThroughTheRelay(unittest.TestCase):
    setUp = through.ThroughTheRelay.setUp
    cli = through.ThroughTheRelay.cli
    transport = through.ThroughTheRelay.transport
    settle_once = through.ThroughTheRelay.settle

    def settle(self, done, rounds=40):
        """The hubs' ticks, views and transports — and the pipes their transports opened in threads — until `done`."""
        for _ in range(rounds):
            self.settle_once(rounds=3)
            deadline = time.monotonic() + 60
            while (self.ta.piping or self.tb.piping) and time.monotonic() < deadline:
                time.sleep(0.05)
            for hub in (self.a, self.b):
                hub.now = max(hub.now, int(time.time()))
                with hub.env():
                    busd.tick(hub.h)
            if done():
                return
        self.fail("the files did not come")

    def test_a_file_goes_through_the_relays_pipe(self):
        a, b = self.a, self.b
        free = mock.patch.object(busfiles, "FREE_MIN", 0)
        free.start()
        self.addCleanup(free.stop)
        text, _ = make_link(a)
        self.settle_once()
        paste(b, text)
        self.settle_once()
        self.assertEqual(joined(b)["step"], "linked")
        na, nb = next(iter(a.bus["contacts"])), next(iter(b.bus["contacts"]))
        for hub, name in ((a, na), (b, nb)):
            hub.ask("bus.contact_requested", {"op": "verify", "name": name})
        a.ask("bus.contact_requested", {"op": "link", "name": na, "person": PERSON})   # A's own hub: no liaison
        self.settle_once()
        self.assertEqual(a.bus["relay"]["bus_v"], 3)
        data = os.urandom(3 * busfiles.PART + 777)                               # four parts
        path = os.path.join(a.h.state_dir, "..", "report.bin")
        with open(path, "wb") as f:
            f.write(data)
        code, out, rejected = attach(a, [path], text="the report", to=na)
        self.assertEqual((code, rejected), (0, {}), out)
        (fid,) = list(a.bus["files_out"])

        def came():
            ins = list((b.bus.get("files_in") or {}).values())
            return ins and ins[0]["state"] == "ready" and a.bus["files_out"][fid]["state"] == "taken"
        self.settle(came)
        (r,) = b.bus["files_in"].values()
        with open(r["path"], "rb") as f:
            self.assertEqual(f.read(), data)
        self.assertEqual(os.path.basename(r["path"]), "report.bin")
        (bid,) = [k for k, x in b.bus["inbox"].items() if x.get("files")]
        self.assertTrue([m for m in b.messages_to(liaison.NAME) if bid in m["text"] and "report.bin" in m["text"]])
        self.assertFalse(os.path.exists(busfiles.serve_dir(a.h.state_dir, fid)))   # A's copy went
        self.assertEqual(busfilesfold.rows(b.bus, b.bus["inbox"][bid])[0]["state"], "ready")
        # the relay kept no byte of it, and wants no more of it
        dump = self.relay.dump()
        self.assertNotIn(data[1000:1064], dump)
        self.assertEqual(self.relay.cmd("hubs")[0], 0)


class TransportWants(unittest.TestCase):
    """The transport does not ask the relay for a file anew while its pipe is under way: a want from the next part is
    a new attempt, and the relay cuts the pipe of the old one (a file of many parts was cut about once a second)."""

    def test_no_want_while_the_files_pipe_is_under_way(self):
        import tempfile
        import platforms
        from modules.bus_relay.run import Transport
        state = tempfile.mkdtemp(prefix="tw-")
        self.addCleanup(platforms.current.rmtree, state)
        t = Transport(state, put=lambda kind, data: None, log=lambda text: None)
        asked = []
        client = mock.Mock()
        client.pipe_want = lambda *a: asked.append(a) or {"online": True, "day_limit": False}
        t.client = lambda v: client
        fp, fid = "hb1-" + "a" * 26, "ab" * 16
        v = {"fetch": [{"from": fp, "id": fid, "padded": 4 * busfiles.PART, "exp": int(time.time()) + 600}]}
        t.wanted(v, time.time())
        self.assertEqual(len(asked), 1)                                          # the first want
        t.piping.add(("fetch_ready", fp, fid))
        folder = busfiles.pipe_dir(state, fp, fid)
        with open(os.path.join(folder, "0"), "wb") as f:                         # a part came: next_part moved on
            f.write(b"x")
        t.wanted(v, time.time())
        self.assertEqual(len(asked), 1)                                          # not while the pipe goes
        t.piping.clear()
        t.wanted(v, time.time())
        self.assertEqual([a[2] for a in asked], [0, 1])                          # after it — from the next part

    def test_a_pull_of_a_file_we_do_not_hold_drops_its_want_at_the_relay(self):
        """A pull for a file the core does not name for that hub (gone while the transport was down, or an id nobody
        offered): the relay hears «gone» at once — the want does not take a pipe's place each minute for days."""
        import tempfile
        import platforms
        from modules.bus_relay.run import Transport
        state = tempfile.mkdtemp(prefix="tw-")
        self.addCleanup(platforms.current.rmtree, state)
        t = Transport(state, put=lambda kind, data: None, log=lambda text: None)
        gone, put = [], []
        client = mock.Mock()
        client.pipe_gone = lambda to, fid: gone.append((to, fid)) or {"gone": 1}
        client.pipe_put = lambda *a: put.append(a)
        t.client = lambda v: client
        to, fid = "hb1-" + "b" * 26, "cd" * 16
        v = {"serve": [{"id": "ef" * 16, "to": to, "padded": busfiles.PART, "exp": int(time.time()) + 600}]}
        t.serve_pull(v, {"to": to, "id": fid, "at": 0, "try": 0})
        t.serve_pull(v, {"to": "hb1-" + "c" * 26, "id": "ef" * 16, "at": 0, "try": 0})   # ours, not for that hub
        self.assertEqual(gone, [(to, fid), ("hb1-" + "c" * 26, "ef" * 16)])
        self.assertEqual(put, [])
        t.serve_pull(v, {"to": 5, "id": None, "at": 0, "try": 0})                # not of the relay's form: nothing
        self.assertEqual(len(gone), 2)
        # the poll's view is older than the letter: the file is in the view of now — given, its want stays
        os.makedirs(busfiles.serve_dir(state, fid), exist_ok=True)
        with open(busfiles.serve_path(state, fid), "wb") as f:
            f.write(b"\0" * busfiles.sealed_size(busfiles.PART))
        now = {"serve": [{"id": fid, "to": to, "padded": busfiles.PART, "exp": int(time.time()) + 600}]}
        with mock.patch.object(t, "view", return_value=now):
            t.serve_pull({"serve": []}, {"to": to, "id": fid, "at": 0, "try": 0})
        self.assertEqual((len(gone), [a[:4] for a in put]), (2, [(to, fid, 0, 0)]))


if __name__ == "__main__":
    unittest.main()
