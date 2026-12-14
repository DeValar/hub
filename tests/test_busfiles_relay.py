"""Files over the hub bus through a real relay with the hubs' own transports (spec bus-files §5.1, §6, §11 case 1): A's
session attaches a file for B, the letter goes through the relay; B's transport asks the relay for the file, the
relay pairs the two hubs at their long polls, A's transport gives the sealed bytes from its serve/ to the pipe and B's
writes them into its pipe folder part by part; B's core opens them and A hears «taken». Without cryptography ≥ 47 and
ssh-keygen — skipped."""
import tests  # noqa: F401 — keeps the machine's settings out
import io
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


class _Fronted(through.Relay):
    """The relay behind a proxy that refuses a request body over BODY_MAX with its own 413 (a CDN's upload limit,
    100 MB on its common plans) and sends answers on in chunks; the invitations carry the proxy's address."""
    BODY_MAX = 3 * busfiles.SEALED + 100

    def start(self):
        from tests.test_relay_pipe import Rechunk
        self.front = Rechunk(f"http://127.0.0.1:{self.port}", body_max=self.BODY_MAX)
        self.url = self.front.url
        super().start()

    def stop(self):
        super().stop()
        self.front.stop()


@need_lib
@need_ssh
class FilesThroughAProxysBodyLimit(unittest.TestCase):
    cli = through.ThroughTheRelay.cli
    transport = through.ThroughTheRelay.transport
    settle_once = through.ThroughTheRelay.settle

    def setUp(self):
        with mock.patch.object(through, "Relay", _Fronted):
            through.ThroughTheRelay.setUp(self)

    def together(self, done, secs=60):
        """Both hubs look at the relay every 0.2 s while the pipes go on in their threads, as live transports do (a
        round of `settle` waits for the pipes to end: a sender would hear its next pull after the receiver's half
        had stopped waiting for it). A minute at most: the relay's rate for a hub holds about 100 s of this."""
        end = time.monotonic() + secs
        while time.monotonic() < end:
            self.settle_once(rounds=1)
            for hub in (self.a, self.b):
                hub.now = max(hub.now, int(time.time()))
                with hub.env():
                    busd.tick(hub.h)
            if done():
                return
            time.sleep(0.2)
        self.fail("the file did not come")

    def test_a_file_longer_than_the_proxy_takes_comes_in_pipes_of_whole_parts(self):
        """The proxy refuses the whole file's body (413, unsigned): the same pipe goes again at once with PIPE_PARTS
        whole parts, and so does every pipe of this relay after it; the receiver keeps each pipe's parts and asks from
        the next one. Before, the proxy refused the whole body at every attempt, and the file never came."""
        from core import busrelay
        from modules.bus_relay import run
        a, b = self.a, self.b
        logs, puts = [], []
        self.ta.log = self.tb.log = logs.append
        real_put = busrelay.Client.pipe_put

        def put(client, to, fid, at, attempt, source, length, *args, **kw):
            puts.append((at, length))
            return real_put(client, to, fid, at, attempt, source, length, *args, **kw)
        for p in (mock.patch.object(busfiles, "FREE_MIN", 0), mock.patch.object(run, "PIPE_PARTS", 2),
                  mock.patch.object(busrelay.Client, "pipe_put", put)):
            p.start()
            self.addCleanup(p.stop)
        text, _ = make_link(a)
        self.settle_once()
        paste(b, text)
        self.settle_once()
        na, nb = next(iter(a.bus["contacts"])), next(iter(b.bus["contacts"]))
        for hub, name in ((a, na), (b, nb)):
            hub.ask("bus.contact_requested", {"op": "verify", "name": name})
        a.ask("bus.contact_requested", {"op": "link", "name": na, "person": PERSON})
        self.settle_once()
        data = os.urandom(5 * busfiles.PART + 999)                               # six parts at least: 2 + 2 + the rest
        path = os.path.join(a.h.state_dir, "..", "big.bin")
        with open(path, "wb") as f:
            f.write(data)
        code, out, rejected = attach(a, [path], text="the big one", to=na)
        self.assertEqual((code, rejected), (0, {}), out)
        (fid,) = list(a.bus["files_out"])

        def came():
            ins = list((b.bus.get("files_in") or {}).values())
            return ins and ins[0]["state"] == "ready" and a.bus["files_out"][fid]["state"] == "taken"
        self.together(came)
        (r,) = b.bus["files_in"].values()
        with open(r["path"], "rb") as f:
            self.assertEqual(f.read(), data)
        padded = a.bus["files_out"][fid]["padded"]
        n = busfiles.parts_of(padded)
        self.assertGreaterEqual(n, 6)
        pipes = [(at, min(2 * busfiles.SEALED, busfiles.sealed_from(padded, at))) for at in range(0, n, 2)]
        self.assertEqual(puts, [(0, busfiles.sealed_from(padded, 0))] + pipes)   # the refused one, then each once
        self.assertEqual(self.ta.put_parts, 2)
        self.assertEqual([x for x in logs if x.startswith("pipe ")],
                         [f"pipe {fid}: the relay's proxy refused {busfiles.sealed_size(padded)} bytes (413): files "
                          "go in pipes of 2 parts from now on"])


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

    def test_an_unsigned_answer_on_a_pipe_is_logged_as_the_proxys_not_the_relays(self):
        """A pipe that ends with an answer the relay did not sign (a CDN's 502 in front of it) says so in the log:
        before, the line was the bare code, and the cause was not found from it."""
        import tempfile
        import threading
        import platforms
        from core import busrelay
        from modules.bus_relay.run import Transport
        state = tempfile.mkdtemp(prefix="tw-")
        self.addCleanup(platforms.current.rmtree, state)
        logs, ended = [], threading.Event()
        t = Transport(state, put=lambda kind, data: None, log=lambda text: (logs.append(text), ended.set()))
        fid = "ab" * 16
        for e in (busrelay.Error("unavailable", "the relay or its proxy answered 502", 502, unsigned=True),
                  busrelay.Error("not_relay", "the answer (524) is not signed by the relay's key", 524, unsigned=True),
                  busrelay.Error("too_big", "the relay or its proxy answered 413", 413, unsigned=True),
                  busrelay.Error("not_relay", "the pipe's answer is not signed by the relay's key", 200, unsigned=True),
                  busrelay.Error("not_relay", "the answer (403) is not signed by the relay's key", 403, unsigned=True),
                  busrelay.Error("broken", "the pipe broke", 502)):
            ended.clear()

            def fn(v, item, e=e):
                raise e
            t.pipe(fn, {}, {"to": "hb1-" + "b" * 26, "id": fid})
            self.assertTrue(ended.wait(10))
        self.assertEqual(logs, [
            f"pipe {fid}: unavailable: 502 unsigned — a proxy in front of the relay answered, not the relay",
            f"pipe {fid}: not_relay: 524 unsigned — a proxy in front of the relay answered, not the relay",   # a CDN's
            f"pipe {fid}: too_big: 413 unsigned — the relay's limit or a proxy in front of it",
            f"pipe {fid}: not_relay",                                    # a 200 of another key: not a proxy's word
            f"pipe {fid}: not_relay: 403 unsigned — not the relay's answer (a proxy in front of it, or another "
            "address)",
            f"pipe {fid}: broken"])                                                 # the relay's own, signed

    def test_a_file_goes_in_pipes_of_whole_parts_only_after_the_proxy_refused_its_length(self):
        """A relay whose way takes the whole body gets every file in one pipe (a receiver of the code before takes only
        that); after the proxy's 413 the pipe goes again at once with PIPE_PARTS, and so do the next ones — but not at
        once when the refusal came late (the receiver's half has stopped waiting at the relay)."""
        import tempfile
        import platforms
        from core import busrelay
        from modules.bus_relay import run
        state = tempfile.mkdtemp(prefix="tw-")
        self.addCleanup(platforms.current.rmtree, state)
        logs = []
        t = run.Transport(state, put=lambda kind, data: None, log=logs.append)
        to = "hb1-" + "b" * 26
        padded = 5 * busfiles.PART
        serve = []
        for fid in ("a1" * 16, "b2" * 16, "c3" * 16):
            os.makedirs(busfiles.serve_dir(state, fid), exist_ok=True)
            with open(busfiles.serve_path(state, fid), "wb") as f:
                f.write(os.urandom(busfiles.sealed_size(padded)))
            serve.append({"id": fid, "to": to, "padded": padded, "exp": int(time.time()) + 600})
        v = {"serve": serve}
        puts, limit = [], [None]

        def pipe_put(to_, fid, at, attempt, source, length):
            body = b"".join(source)
            with open(busfiles.serve_path(state, fid), "rb") as f:
                f.seek(at * busfiles.SEALED)
                self.assertEqual(body, f.read(length))                           # its own bytes, exactly `length`
            puts.append((fid[:2], at, length))
            if limit[0] is not None and length > limit[0]:
                raise busrelay.Error("too_big", "the relay or its proxy answered 413", 413, unsigned=True)
            return {"sent": length}
        client = mock.Mock(pipe_put=pipe_put)
        t.client = lambda v: client
        whole = busfiles.sealed_size(padded)
        with mock.patch.object(run, "PIPE_PARTS", 2):
            t.serve_pull(v, {"to": to, "id": "a1" * 16, "at": 0, "try": 1})     # no limit on the way: one pipe
            self.assertEqual((puts, t.put_parts, logs), ([("a1", 0, whole)], None, []))
            limit[0] = 3 * busfiles.SEALED
            puts.clear()
            t.serve_pull(v, {"to": to, "id": "b2" * 16, "at": 0, "try": 1})     # refused: again at once, in parts
            self.assertEqual(puts, [("b2", 0, whole), ("b2", 0, 2 * busfiles.SEALED)])
            self.assertEqual(t.put_parts, 2)
            t.serve_pull(v, {"to": to, "id": "b2" * 16, "at": 4, "try": 2})     # the last part: what is left of it
            self.assertEqual(puts[-1], ("b2", 4, busfiles.sealed_from(padded, 4)))
            self.assertEqual(logs, [f"pipe {'b2' * 16}: the relay's proxy refused {whole} bytes (413): files go in "
                                    "pipes of 2 parts from now on"])
            t.put_parts = None                                                   # another relay: learnt anew
            puts.clear()
            ticks = [1000.0]

            def clock():                                                         # each look: the refusal's time on
                ticks[0] += run.AGAIN_WITHIN + 1
                return ticks[0]
            t.clock = clock
            t.serve_pull(v, {"to": to, "id": "c3" * 16, "at": 0, "try": 1})      # refused late: no pipe at once
            self.assertEqual((puts, t.put_parts), ([("c3", 0, whole)], 2))

    def test_a_pipe_of_fewer_whole_parts_is_kept_and_one_of_another_length_is_not(self):
        """A pipe may carry fewer whole parts than are left (a sender behind a proxy's body limit): they are kept and
        the next want asks from the part after them; a length that is not whole parts is not this file's."""
        import tempfile
        import platforms
        from modules.bus_relay.run import Transport
        state = tempfile.mkdtemp(prefix="tw-")
        self.addCleanup(platforms.current.rmtree, state)
        t = Transport(state, put=lambda kind, data: None, log=lambda text: None)
        fp, fid = "hb1-" + "a" * 26, "cd" * 16
        v = {"fetch": [{"from": fp, "id": fid, "padded": 4 * busfiles.PART, "exp": int(time.time()) + 600}]}
        folder = busfiles.pipe_dir(state, fp, fid)
        # not whole parts: nothing kept, and the want stays (the relay pairs it again in a minute — asked anew at once,
        # a sender that keeps sending such a pipe would be met again every second); whole parts: kept, asked anew
        for length, kept, stays in ((busfiles.SEALED + 5, [], True), (2 * busfiles.SEALED, ["0", "1"], False)):
            body = io.BytesIO(os.urandom(length))
            stream = mock.Mock(read=body.read)
            client = mock.Mock(pipe_get=lambda *a, length=length, stream=stream: (length, stream))
            t.client = lambda v, client=client: client
            t.wants[(fp, fid)] = w = {"at": 0, "try": 7, "sent": time.time()}
            t.fetch_ready(v, {"from": fp, "id": fid, "at": 0, "try": 7})
            self.assertEqual(sorted(n for n in os.listdir(folder) if n.isdigit()), kept)
            self.assertEqual(t.wants.get((fp, fid)) is w, stays)
            stream.close.assert_called()
        self.assertEqual(busfiles.next_part(folder, 4), 2)


if __name__ == "__main__":
    unittest.main()
