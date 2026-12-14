"""The relay's pipe (spec bus-files §6, slice S1): a file goes from the sender's hub to the receiver's while both are
online — the receiver's want is a row, the relay pairs the sides at the start of a long poll (pulls, ready), and joins
the sender's PUT to the receiver's GET without keeping a byte. Also the bus's version 3 at the relay: a v3 envelope
(a letter with files) goes only to a hub that says 3.

The relay runs in this process on a free port (its module loaded anew: its constants are the test's to set); the
hubs talk to it with the core's own client. Without ssh-keygen everything here is skipped."""
import tests  # noqa: F401 — keeps the machine's settings out
import contextlib
import hashlib
import io
import os
import platforms
import socket
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest import mock

from tests.test_hubbus import need_ssh
from tests.test_hubbus_relay2 import box_head, head_envelope
from tests.test_hubbus_s2 import Ident, server_module
from core import busrelay


class Relay:
    """relay/server.py serve in a thread of this process, its database in a temporary folder."""

    def __init__(self, srv, folder=None):
        self.srv = srv
        self.folder = folder or tempfile.mkdtemp(prefix="relay-pipe-")
        self.db = os.path.join(self.folder, "relay.sqlite3")
        got, ready = [], threading.Event()
        self.thread = threading.Thread(target=srv.serve, args=(self.db, "127.0.0.1", 0),
                                       kwargs={"ready": lambda s: (got.append(s), ready.set())}, daemon=True)
        self.thread.start()
        assert ready.wait(60)
        self.server = got[0]
        self.core = self.server.RequestHandlerClass.relay
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.key = self.core.key

    def invite(self):
        return self.core.operator_invite(self.url)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(30)


class Says(busrelay.Client):
    """A hub's client that says the given version: 3 — its long poll hears pulls and ready; 2 — a hub of the core
    before files. A client of its own, not the core's BUS_V patched: a poll thread of a test outlives it."""
    version = "3"

    def _signed(self, method, target, body):
        headers, nonce, mine = super()._signed(method, target, body)
        return {**headers, "X-Hub-Bus-V": self.version}, nonce, mine


class Rechunk:
    """A proxy in front of the relay that passes a request as it came and sends an answer back in chunks, without its
    Content-Length (as a proxy that compresses the answer for the way to it and opens it again does) — or, `length`
    given, with that Content-Length instead of the relay's. `extra` — bytes it adds after the answer's own; `cut` — it
    ends the chunks after that many bytes; `encoding` — a Content-Encoding it says the bytes have; `body_max` — a
    request whose body is longer gets its own 413 page, unsigned, and never reaches the relay (a CDN's upload limit)."""

    def __init__(self, upstream, length=None, extra=b"", cut=None, encoding=None, body_max=None):
        import http.client
        import http.server
        port = int(upstream.rsplit(":", 1)[1])

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def relay_it(self):
                if body_max is not None and int(self.headers.get("Content-Length") or 0) > body_max:
                    left = int(self.headers["Content-Length"])
                    while left:   # read to its end first, as the CDN does: the client hears the 413, not a reset
                        got = self.rfile.read(min(65536, left))
                        if not got:
                            return
                        left -= len(got)
                    page = b"<html><body>413 Payload Too Large</body></html>"
                    self.send_response(413)
                    self.send_header("Content-Type", "text/html")
                    self.send_header("Content-Length", str(len(page)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(page)
                    self.close_connection = True
                    return
                up = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
                try:
                    self.through(up)
                except OSError:   # the client went (it refused the answer): the relay hears the end too
                    pass
                finally:
                    up.close()

            def through(self, up):
                up.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
                for k, v in self.headers.items():
                    up.putheader(k, v)
                up.endheaders()
                left = int(self.headers.get("Content-Length") or 0)
                while left:
                    chunk = self.rfile.read(min(65536, left))
                    if not chunk:
                        break
                    up.send(chunk)
                    left -= len(chunk)
                r = up.getresponse()
                self.send_response(r.status)
                for k, v in r.getheaders():
                    if k.lower() not in ("content-length", "connection", "server", "date"):
                        self.send_header(k, v)
                if length is None:
                    self.send_header("Transfer-Encoding", "chunked")
                else:
                    self.send_header("Content-Length", str(length))
                if encoding:
                    self.send_header("Content-Encoding", encoding)
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                sent = 0
                while cut is None or sent < cut:
                    b = r.read1(65536 if cut is None else min(65536, cut - sent)) or extra
                    if not b:
                        break
                    sent += len(b)
                    self.wfile.write(b if length is not None else b"%x\r\n%s\r\n" % (len(b), b))
                    if b is extra:
                        break
                if length is None:
                    self.wfile.write(b"0\r\n\r\n")

            do_GET = do_PUT = do_POST = relay_it

        import socketserver

        class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True

        self.server = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def v3(h, version="3"):
    c = Says(h.relay.url, h.relay.key, h.fp, h.tkey)
    c.version = version
    return c


def parts(n, part=2 ** 20 + 16):
    """n sealed parts' worth of bytes (random: the relay cannot tell them from a file's)."""
    return os.urandom(n * part)


@need_ssh
class Pipe(unittest.TestCase):
    def setUp(self):
        self.srv = server_module()
        self.relay = Relay(self.srv)
        self.addCleanup(platforms.current.rmtree, self.relay.folder)
        self.addCleanup(self.relay.stop)

    def joined(self, name):
        h = Ident(self.relay, name)
        h.join(self.relay.invite(), name)
        return h

    def pair(self):
        """A sends, B receives: B takes envelopes from A."""
        a, b = self.joined("a"), self.joined("b")
        b.client.allow([a.fp])
        return a, b

    def refused(self, code, fn, *args, **kw):
        with self.assertRaises(busrelay.Error) as e:
            fn(*args, **kw)
        self.assertEqual(e.exception.code, code, e.exception)
        return e.exception

    def polling(self, h, wait=25):
        """h's long poll in a thread (h is online while it waits): → (thread, the answer's holder)."""
        out = []

        def run():
            out.append(v3(h).poll(wait))
        t = threading.Thread(target=run, daemon=True)
        t.start()
        for _ in range(200):   # until the relay counts it
            with self.relay.core.wait_lock:
                if h.fp in self.relay.core.polls_of:
                    break
            time.sleep(0.01)
        return t, out

    def put(self, a, b, fid, data, at=0, attempt=0):
        out = []

        def run():
            try:
                out.append(a.client.pipe_put(b.fp, fid, at, attempt, io.BytesIO(data), len(data)))
            except busrelay.Error as e:
                out.append(e)
        t = threading.Thread(target=run, daemon=True)
        t.start()
        return t, out

    def get_all(self, a, b, fid, at=0, attempt=0):
        length, stream = b.client.pipe_get(a.fp, fid, at, attempt)
        got = []
        try:
            while True:
                chunk = stream.read(65536)
                if not chunk:
                    break
                got.append(chunk)
        finally:
            stream.close()
        return length, b"".join(got)

    def want(self, a, b, fid, at=0, attempt=0):
        return b.client.pipe_want(a.fp, fid, at, attempt, int(time.time()) + 86400)

    def wants(self):
        with contextlib.closing(sqlite3.connect(self.relay.db)) as db:
            return db.execute("SELECT src, dst, id, at, try, met FROM wants ORDER BY made").fetchall()

    # the way of one file
    def test_a_want_pairs_the_sides_at_a_long_poll_and_the_bytes_go_through_whole(self):
        a, b = self.pair()
        fid, data = os.urandom(16).hex(), parts(3)
        said = self.want(a, b, fid)
        self.assertEqual((said["wanted"], said["online"], said["day_limit"]), ("new", False, False))
        tb, got_b = self.polling(b)
        answer = v3(a).poll(0)                           # A's poll starts: the relay pairs, A hears its pull
        self.assertEqual(answer["pulls"], [{"to": b.fp, "id": fid, "at": 0, "try": 0}])
        self.assertEqual(answer["ready"], [])
        tb.join(10)
        self.assertEqual(got_b[0]["ready"], [{"from": a.fp, "id": fid, "at": 0, "try": 0}])   # B is woken
        self.assertEqual(v3(a).poll(0)["pulls"], [])     # said once a meeting
        tp, put = self.put(a, b, fid, data)
        length, body = self.get_all(a, b, fid)
        tp.join(30)
        self.assertEqual((length, hashlib.sha256(body).hexdigest()), (len(data), hashlib.sha256(data).hexdigest()))
        self.assertEqual(put[0], {"sent": len(data)})
        self.assertEqual(self.wants(), [])                # a pipe that came whole drops its want
        self.assertEqual(self.relay.core.pipes, {})
        day = int(time.time()) // 86400
        with contextlib.closing(sqlite3.connect(self.relay.db)) as db:
            self.assertEqual(db.execute("SELECT fp, up, down FROM pipe_days WHERE day = ? ORDER BY fp", (day,)).fetchall(),
                             sorted([(a.fp, len(data), 0), (b.fp, 0, len(data))]))
        # nothing of the file is kept: not in the database, not in its log
        kept = b"".join(open(os.path.join(self.relay.folder, n), "rb").read() for n in os.listdir(self.relay.folder)
                        if n.startswith("relay.sqlite3"))
        self.assertNotIn(data[100:164], kept)

    def test_the_pipe_needs_the_want_of_this_attempt_and_the_receivers_allow(self):
        a, b = self.pair()
        c = self.joined("c")
        fid = os.urandom(16).hex()
        self.refused("not_allowed", c.client.pipe_want, b.fp, fid, 0, 0, int(time.time()) + 600)  # b is not in c's
        self.refused("stale", b.client.pipe_get, a.fp, fid, 0, 0)                                 # no want
        self.want(a, b, fid, at=2, attempt=5)
        self.refused("stale", b.client.pipe_get, a.fp, fid, 0, 5)                                 # another part
        self.refused("stale", b.client.pipe_get, a.fp, fid, 2, 4)                                 # another attempt
        self.refused("stale", a.client.pipe_put, c.fp, fid, 2, 5, b"x", 1)                        # not to this hub
        self.refused("stale", c.client.pipe_put, b.fp, fid, 2, 5, b"x", 1)                        # not its file
        self.refused("bad_request", b.client.pipe_want, b.fp, fid, 0, 0, int(time.time()) + 600)  # its own
        self.refused("bad_request", b.client.pipe_want, a.fp, fid, 0, 0, int(time.time()) + 9 * 86400)
        self.assertEqual(self.want(a, b, fid, at=2, attempt=5)["wanted"], "same")
        self.assertEqual(self.want(a, b, fid, at=3, attempt=6)["wanted"], "again")
        self.assertEqual([w[3:5] for w in self.wants()], [(3, 6)])

    def test_a_half_alone_waits_and_hears_408(self):
        a, b = self.pair()
        fid = os.urandom(16).hex()
        self.want(a, b, fid)
        with mock.patch.object(self.srv, "PIPE_WAIT", 1):
            self.refused("no_writer", b.client.pipe_get, a.fp, fid, 0, 0)
            self.refused("no_reader", a.client.pipe_put, b.fp, fid, 0, 0, b"x" * 100, 100)
        self.assertEqual(len(self.wants()), 1)            # the want stays: the relay pairs them again
        self.assertEqual(self.relay.core.pipes, {})

    def test_a_new_attempt_cuts_the_old_pipe_and_a_late_put_of_it_hears_stale(self):
        a, b = self.pair()
        fid, data = os.urandom(16).hex(), parts(40)      # more than the sockets' buffers hold
        self.want(a, b, fid)
        tp, put = self.put(a, b, fid, data)
        length, stream = b.client.pipe_get(a.fp, fid, 0, 0)
        first = stream.read(2 ** 20 + 16)                 # part 0 came
        self.assertEqual(first, data[:2 ** 20 + 16])
        self.assertEqual(self.want(a, b, fid, at=1, attempt=1)["wanted"], "again")   # the receiver asks from part 1
        rest = b""
        with contextlib.suppress(busrelay.Error):
            while True:
                chunk = stream.read(65536)
                if not chunk:
                    break
                rest += chunk
        stream.close()
        tp.join(30)
        self.assertLess(len(first) + len(rest), len(data))          # the old pipe was cut
        self.assertIsInstance(put[0], busrelay.Error)
        self.refused("stale", a.client.pipe_put, b.fp, fid, 0, 0, b"x", 1)   # the old attempt, late
        tp, put = self.put(a, b, fid, data[2 ** 20 + 16:], at=1, attempt=1)
        length, body = self.get_all(a, b, fid, at=1, attempt=1)
        tp.join(30)
        self.assertEqual(first + body, data)

    def test_the_put_whose_body_came_with_its_headers_goes_exactly_its_length(self):
        """Headers and the start of the body in one write, the connection left open after the body: the relay takes
        the bytes from its buffer, exactly Content-Length of them, and both requests end."""
        a, b = self.pair()
        fid, data = os.urandom(16).hex(), os.urandom(5000)
        self.want(a, b, fid)
        target = f"/v1/pipe/{b.fp}/{fid}?at=0&try=0"
        headers, _, _ = a.client._signed("PUT", target, None)
        host = self.relay.url.split("//")[1]
        raw = (f"PUT {target} HTTP/1.1\r\nHost: {host}\r\nContent-Length: {len(data)}\r\n"
               + "".join(f"{k}: {v}\r\n" for k, v in headers.items()) + "\r\n").encode() + data
        s = socket.create_connection(tuple(host.split(":")[0:1]) + (int(host.split(":")[1]),), timeout=30)
        self.addCleanup(s.close)
        s.sendall(raw)                                    # one write; the connection stays open
        length, body = self.get_all(a, b, fid)
        self.assertEqual(body, data)
        answer = b""
        while b"\r\n\r\n" not in answer or not answer.rstrip().endswith(b"}"):
            chunk = s.recv(4096)
            if not chunk:
                break
            answer += chunk
        self.assertTrue(answer.startswith(b"HTTP/1.1 200"), answer[:200])
        self.assertIn(b"Connection: close", answer)
        self.assertIn(b'"sent":5000', answer)

    def test_a_forged_pipe_line_is_not_taken(self):
        a, b = self.pair()
        fid, data = os.urandom(16).hex(), os.urandom(1000)
        self.want(a, b, fid)
        tp, _ = self.put(a, b, fid, data)
        b.client.relay_pub = os.urandom(32)               # another relay's key: its signature does not check
        self.refused("not_relay", b.client.pipe_get, a.fp, fid, 0, 0)
        tp.join(30)

    def via(self, h, **kw):
        """h's client through a proxy in front of the relay (Rechunk)."""
        proxy = Rechunk(self.relay.url, **kw)
        self.addCleanup(proxy.stop)
        return busrelay.Client(proxy.url, self.relay.key, h.fp, h.tkey)

    def test_a_pipes_answer_a_proxy_sent_in_chunks_comes_whole_by_the_signed_length(self):
        """A proxy in front of the relay may send the answer in chunks without its Content-Length: the length is the
        signed line's, and the bytes come whole (before, every such file failed `bad_answer` and stayed pending)."""
        a, b = self.pair()
        fid, data = os.urandom(16).hex(), parts(2)
        self.want(a, b, fid)
        tp, put = self.put(a, b, fid, data)
        b.client = self.via(b)
        length, body = self.get_all(a, b, fid)
        tp.join(30)
        self.assertFalse(tp.is_alive())
        self.assertEqual((length, len(body)), (len(data), len(data)))
        self.assertEqual(hashlib.sha256(body).hexdigest(), hashlib.sha256(data).hexdigest())
        self.assertEqual(put[0], {"sent": len(data)})

    def test_bytes_a_proxy_adds_past_the_signed_length_are_not_read(self):
        a, b = self.pair()
        fid, data = os.urandom(16).hex(), os.urandom(3000)
        self.want(a, b, fid)
        tp, _ = self.put(a, b, fid, data)
        b.client = self.via(b, extra=b"x" * 500)
        length, body = self.get_all(a, b, fid)
        tp.join(30)
        self.assertFalse(tp.is_alive())
        self.assertEqual((length, body), (len(data), data))

    def test_a_chunked_answer_that_ends_before_the_signed_length_is_a_broken_pipe(self):
        a, b = self.pair()
        fid, data = os.urandom(16).hex(), os.urandom(3000)
        self.want(a, b, fid)
        tp, _ = self.put(a, b, fid, data)
        b.client = self.via(b, cut=1000)
        self.refused("network", self.get_all, a, b, fid)
        tp.join(30)
        self.assertFalse(tp.is_alive())

    def test_a_pipes_answer_of_another_length_or_encoding_is_not_taken(self):
        for kw in ({"length": 2000}, {"encoding": "gzip"}):
            with self.subTest(**kw):
                a, b = self.pair()
                fid, data = os.urandom(16).hex(), os.urandom(3000)
                self.want(a, b, fid)
                tp, _ = self.put(a, b, fid, data)
                b.client = self.via(b, **kw)
                self.refused("bad_answer", b.client.pipe_get, a.fp, fid, 0, 0)
                tp.join(30)
                self.assertFalse(tp.is_alive())

    # the pipes' limits
    def test_a_hub_has_two_pipes_at_once_and_the_rest_wait_their_turn(self):
        a, b = self.pair()
        fids = [os.urandom(16).hex() for _ in range(3)]
        for i, fid in enumerate(fids):
            self.want(a, b, fid)
            with self.relay.core.store.tx() as db:        # made: one after another
                db.execute("UPDATE wants SET made = made + ? WHERE id = ?", (i, fid))
        tb, _ = self.polling(b)
        pulls = v3(a).poll(0)["pulls"]
        tb.join(10)
        self.assertEqual([p["id"] for p in pulls], fids[:2])   # the oldest two
        self.assertEqual(v3(a).poll(0)["pulls"], [])
        for fid in fids[:2]:                               # both come
            tp, _ = self.put(a, b, fid, b"y" * 10)
            self.assertEqual(self.get_all(a, b, fid)[1], b"y" * 10)
            tp.join(30)
        tb, _ = self.polling(b)
        pulls = v3(a).poll(0)["pulls"]
        tb.join(10)
        self.assertEqual([p["id"] for p in pulls], fids[2:])   # the third's turn

    def test_a_slow_reader_is_cut(self):
        a, b = self.pair()
        fid, data = os.urandom(16).hex(), parts(8)
        self.want(a, b, fid)
        with mock.patch.object(self.srv, "PIPE_SLOW", (64 * 2 ** 20, 1)):   # 64 MiB a second, over one second
            tp, put = self.put(a, b, fid, data)
            length, stream = b.client.pipe_get(a.fp, fid, 0, 0)
            got = stream.read(65536)
            time.sleep(1.5)   # portable: the reader stalls past the pipe's one-second window — the case itself
            with contextlib.suppress(busrelay.Error):
                while chunk := stream.read(65536):
                    got += chunk
            stream.close()
            tp.join(30)
        self.assertLess(len(got), len(data))
        self.assertIsInstance(put[0], busrelay.Error)
        # the relay answers why while the sender still sends: the answer may be lost in the reset
        self.assertIn(put[0].code, ("slow", "network"))
        self.assertEqual(len(self.wants()), 1)            # asked again from the first missing part

    def test_the_days_limit_cuts_at_a_parts_boundary_and_holds_until_midnight(self):
        a, b = self.pair()
        self.relay.core.pipe_day = 2 ** 20                # one MiB a day
        fid, data = os.urandom(16).hex(), parts(3)
        self.want(a, b, fid)
        tp, put = self.put(a, b, fid, data)
        length, stream = b.client.pipe_get(a.fp, fid, 0, 0)
        got = b""
        with contextlib.suppress(busrelay.Error):
            while chunk := stream.read(65536):
                got += chunk
        stream.close()
        tp.join(30)
        self.assertEqual(got, data[:2 ** 20 + 16])        # part 0, whole
        self.assertIn(put[0].code, ("day_limit", "network"))
        self.assertTrue(self.want(a, b, fid, at=1, attempt=1)["day_limit"])
        self.refused("day_limit", b.client.pipe_get, a.fp, fid, 1, 1)
        tb, _ = self.polling(b, wait=1)
        self.assertEqual(v3(a).poll(0)["pulls"], [])     # not paired until midnight UTC
        tb.join(10)
        # the count outlives the relay's restart: a relay on the same database knows it
        again = self.srv.Relay(self.relay.db)
        again.pipe_day = 2 ** 20
        self.assertTrue(again._over_day(a.fp, 0))
        self.assertTrue(again._over_day(b.fp, 1))
        self.assertEqual(len(again.store.all("SELECT * FROM wants")), 1)   # the want too

    def test_the_relays_own_day_holds_every_hub(self):
        a, b = self.pair()
        c = self.joined("c")
        c.client.allow([a.fp])
        self.relay.core.pipe_relay_day = 2 * 2 ** 20      # two MiB a day, the whole relay
        fid = os.urandom(16).hex()
        self.want(a, b, fid)
        tp, _ = self.put(a, b, fid, parts(2))
        self.get_all(a, b, fid)
        tp.join(30)
        other = os.urandom(16).hex()
        self.assertTrue(c.client.pipe_want(a.fp, other, 0, 0, int(time.time()) + 600)["day_limit"])
        self.refused("day_limit", c.client.pipe_get, a.fp, other, 0, 0)   # another pair: the relay's day is over

    def test_gone_drops_the_wants_and_cuts_the_pipe(self):
        a, b = self.pair()
        fid, data = os.urandom(16).hex(), parts(4)
        self.want(a, b, fid)
        tp, put = self.put(a, b, fid, data)
        length, stream = b.client.pipe_get(a.fp, fid, 0, 0)
        stream.read(65536)
        self.assertEqual(a.client.pipe_gone(b.fp, fid), {"gone": 1})
        with contextlib.suppress(busrelay.Error):
            while stream.read(65536):
                pass
        stream.close()
        tp.join(30)
        self.assertIn(put[0].code, ("gone", "network"))  # the answer may be lost in the reset, as any cut's
        self.assertEqual(self.wants(), [])

    def test_a_pipe_cut_between_its_halves_checks_ends_both_at_once(self):
        """The cut (the sender's `gone`, a new attempt) comes after the PUT saw none and before the GET looked: the
        GET hears the cut, nothing is pumped — and the PUT hears it too, not after the pipe's whole time."""
        a, b = self.pair()
        fid = os.urandom(16).hex()
        self.want(a, b, fid)
        core = self.relay.core
        with mock.patch.object(self.srv, "PIPE_FOR", 10), mock.patch.object(self.srv, "PIPE_WAIT", 5):
            tp, put = self.put(a, b, fid, parts(2))
            for _ in range(500):   # the PUT waits for its reader
                with core.pipe_lock:
                    if (a.fp, b.fp, fid) in core.pipes:
                        break
                time.sleep(0.01)
            waiting = threading.Event()

            class Done(threading.Event):
                def wait(self, timeout=None):
                    waiting.set()   # the PUT is past its look at the cut
                    return super().wait(timeout)
            with core.pipe_lock:
                core.pipes[(a.fp, b.fp, fid)].done = Done()
            meet = core.pipe_meet

            def late_cut(p):   # the GET's own meeting: the PUT has gone past its look at the cut meanwhile
                met = meet(p)
                waiting.wait(10)
                core._cut(p.key, "gone")
                return met
            with mock.patch.object(core, "pipe_meet", late_cut):
                self.refused("gone", b.client.pipe_get, a.fp, fid, 0, 0)
            tp.join(5)
            self.assertFalse(tp.is_alive())                      # ended now, not at the pipe's term
        # the relay answers while the sender still sends its body: the answer may be lost in the reset, as any cut's
        self.assertIn(put[0].code, ("gone", "network"))
        self.assertEqual(core.pipes, {})

    # the version: v3 only to a hub that reads it
    def test_a_v3_envelope_goes_only_to_a_hub_that_says_3(self):
        a, b = self.pair()
        v3box = head_envelope(a, box_head(a, b, v=3))
        v2box = head_envelope(a, box_head(a, b))
        self.assertEqual(a.client.send(b.fp, v3box)["stored"], "new")
        self.assertEqual(a.client.send(b.fp, v2box)["stored"], "new")
        got = v3(b, "2").poll(0)                         # a hub of the core before files
        self.assertEqual(len(got["items"]), 1)
        self.assertNotIn("pulls", got)
        self.assertEqual(len(v3(b).poll(0)["items"]), 2)
        self.assertEqual(self.relay.core.store.all("SELECT v FROM queue ORDER BY v"), [(2,), (3,)])

    def test_the_operators_list_shows_the_days_pipes(self):
        a, b = self.pair()
        fid = os.urandom(16).hex()
        self.want(a, b, fid)
        tp, _ = self.put(a, b, fid, b"z" * 3 * 2 ** 20)
        self.get_all(a, b, fid)
        tp.join(30)
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"HUB_RELAY_DB": self.relay.db}), contextlib.redirect_stdout(out):
            self.assertEqual(self.srv.main(["hubs"]), 0)
        self.assertIn("pipes today: sent 3 MiB, got 0 MiB", out.getvalue())
        self.assertIn("pipes today: sent 0 MiB, got 3 MiB", out.getvalue())


@need_ssh
class Restart(unittest.TestCase):
    def test_a_want_outlives_the_relays_restart_and_pairs_when_the_sender_comes(self):
        srv = server_module()
        relay = Relay(srv)
        self.addCleanup(platforms.current.rmtree, relay.folder)
        a, b = Ident(relay, "a"), Ident(relay, "b")
        a.join(relay.invite(), "a")
        b.join(relay.invite(), "b")
        b.client.allow([a.fp])
        fid = os.urandom(16).hex()
        b.client.pipe_want(a.fp, fid, 0, 0, int(time.time()) + 3600)
        relay.stop()
        relay = Relay(server_module(), folder=relay.folder)
        self.addCleanup(relay.stop)
        for h in (a, b):
            h.relay = relay
            h.client = busrelay.Client(relay.url, relay.key, h.fp, h.tkey)
        out = []

        def poll_b():
            out.append(v3(b).poll(25))
        tb = threading.Thread(target=poll_b, daemon=True)
        tb.start()
        for _ in range(200):
            with relay.core.wait_lock:
                if b.fp in relay.core.polls_of:
                    break
            time.sleep(0.01)
        self.assertEqual([p["id"] for p in v3(a).poll(0)["pulls"]], [fid])   # A comes: it hears the want
        tb.join(10)
        self.assertEqual([r["id"] for r in out[0]["ready"]], [fid])


if __name__ == "__main__":
    unittest.main()
