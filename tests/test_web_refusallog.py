"""A refusal the page server gives a client leaves one line in the hub's log (modules/web/refusallog.py): code, method,
path without the query, Host, peer; the same refusal at most once per window with a count of repeats, and a cap on all
lines, so a scan does not flood the log."""
import tests  # noqa: F401 — do not see the machine's settings
import io
import ipaddress
import os
import tempfile
import unittest
from unittest import mock
from urllib.parse import urlencode

from core import pagepass
from platforms import current
from tests.test_modapi_http import ModHttp

try:
    from modules.web import refusallog
except ImportError:   # the code before it: the served tests then fail on what they read, not on this import
    refusallog = None

T0 = 1_800_000_000.0   # the fixture's "now"
LAN = str(ipaddress.IPv4Address(0xC0A80107))      # a home network's device (RFC 1918)
TAILNET = str(ipaddress.IPv4Address(0x64400009))  # a tailnet device (RFC 6598)


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now


class Lines(unittest.TestCase):
    def setUp(self):
        self.clock, self.out = Clock(), io.StringIO()
        self.log = refusallog.Log(clock=self.clock, wall=self.clock, out=self.out, window=60, burst=5, keep=8)

    def lines(self):
        return self.out.getvalue().splitlines()

    def test_the_same_refusal_is_one_line_per_window_with_its_repeats(self):
        for _ in range(5):
            self.log.note(403, "GET", "/api/mod/m/items?token=abc", "hub.example.org", LAN)
            self.clock.now += 10
        self.assertEqual(len(self.lines()), 1)
        self.assertIn(f" 403 GET /api/mod/m/items host=hub.example.org peer={LAN}", self.lines()[0])
        self.assertNotIn("token", self.out.getvalue())   # the query is not written
        self.clock.now = T0 + 61
        self.log.note(403, "GET", "/api/mod/m/items", "hub.example.org", LAN)
        self.assertEqual(len(self.lines()), 2)
        self.assertIn("(+4 same since the last line)", self.lines()[1])

    def test_another_code_path_host_or_peer_is_its_own_line(self):
        self.log.note(403, "GET", "/a", "h", "127.0.0.1")
        self.log.note(503, "GET", "/a", "h", "127.0.0.1")
        self.log.note(403, "GET", "/b", "h", "127.0.0.1")
        self.log.note(403, "GET", "/a", "h2", "127.0.0.1")
        self.log.note(403, "GET", "/a", "h", TAILNET, proxy=True)
        self.assertEqual(len(self.lines()), 5)
        self.assertTrue(self.lines()[4].endswith(f"peer={TAILNET} proxy"))

    def test_a_public_peer_is_cut_to_its_network(self):
        self.log.note(403, "GET", "/a", "h", "203.0.113.7")
        self.log.note(403, "GET", "/a", "h", "2001:db8:1:2::5")
        self.log.note(403, "GET", "/a", "h", "::ffff:203.0.113.9")   # the same network as the first: a repeat
        self.assertEqual(len(self.lines()), 2)
        self.assertTrue(self.lines()[0].endswith("peer=203.0.113.x"))
        self.assertTrue(self.lines()[1].endswith("peer=2001:0db8:0001::x"))

    def test_a_scan_of_many_paths_is_capped_and_the_next_line_says_how_many_were_not_shown(self):
        for i in range(12):
            self.log.note(404, "GET", f"/api/mod/x/p{i}", "h", "127.0.0.1")
        self.assertEqual(len(self.lines()), 5)
        self.clock.now = T0 + 61
        self.log.note(401, "GET", "/", "h", "127.0.0.1")
        self.assertEqual(len(self.lines()), 6)
        self.assertIn("(7 other refusals not shown)", self.lines()[5])
        self.assertLessEqual(len(self.log.seen), 8)   # remembered keys are bounded

    def test_client_text_stays_on_one_line_and_short(self):
        self.log.note(403, "GET", "/x", "evil\r\nweb refused: fake" + "a" * 500, "127.0.0.1")
        self.assertEqual(len(self.lines()), 1)
        self.assertLess(len(self.lines()[0]), 300)

    def test_which_answers_are_refusals(self):
        for code, path, want in ((401, "/api/snapshot", True), (403, "/", True), (429, "/signin", True),
                                 (503, "/api/x", True), (404, "/api/x", False), (500, "/api/upload/raw", False),
                                 (404, "/api/mod/m/x", True), (502, "/api/mod/m", True), (405, "/mod/m/view/p", True),
                                 (200, "/api/mod/m/x", False), (304, "/mod/m/view/p", False)):
            self.assertEqual(refusallog.refusal(code, path), want, (code, path))

    def test_a_request_that_did_not_parse_or_a_failure_does_not_break_the_answer(self):
        bare = mock.Mock(spec=["client_address"], client_address=("127.0.0.1", 1))   # no path, command, headers
        self.assertIsNone(refusallog.note(bare, 403))
        stale = mock.Mock(command=None, path="/api/mod/m/x", client_address=("127.0.0.1", 1))   # did not parse
        self.assertIsNone(refusallog.note(stale, 400))
        self.assertIsNone(refusallog.note(bare, "-"))
        broken = mock.Mock(path="/", command="GET", client_address=None)   # not subscriptable: note() fails inside
        with mock.patch("sys.stderr", io.StringIO()) as err:
            self.assertIsNone(refusallog.note(broken, 403))
        self.assertIn("refusal not logged", err.getvalue())


class Served(ModHttp):
    """The real page server: its refusals reach the log, its other answers and a module's own answers do not."""

    def setUp(self):
        super().setUp()
        self.err = io.StringIO()
        for p in (mock.patch("sys.stderr", self.err),) + ((mock.patch.object(refusallog, "LOG", refusallog.Log(
                clock=Clock(), wall=Clock())),) if refusallog else ()):
            p.start()
            self.addCleanup(p.stop)

    def lines(self):
        return [x for x in self.err.getvalue().splitlines() if x.startswith("web refused:")]

    def test_module_and_page_refusals_are_logged_once_each(self):
        self.module(ready=False)
        here = f"127.0.0.1:{self.port}"
        self.assertEqual(self.api("GET", "/api/mod/fake/echo?k=1")[0], 503)             # not ready
        self.assertEqual(self.api("GET", "/api/mod/fake/echo?k=2")[0], 503)             # the same again
        self.assertEqual(self.req("POST", "/api/mod/fake/echo", b"x")[0], 403)          # no X-Hub
        self.assertEqual(self.req("GET", "/", host="evil.example:80")[0], 403)          # the page, foreign Host
        got = self.lines()
        self.assertEqual(len(got), 3, got)
        self.assertIn(f" 503 GET /api/mod/fake/echo host={here} peer=127.0.0.1", got[0])
        self.assertIn(f" 403 POST /api/mod/fake/echo host={here} peer=127.0.0.1", got[1])
        self.assertIn(" 403 GET / host=evil.example:80 peer=127.0.0.1", got[2])
        self.assertNotIn("k=", "\n".join(got))

    def test_only_the_refusal_among_other_answers_is_logged(self):
        self.module()
        self.assertEqual(self.api("GET", "/api/mod/fake/echo")[0], 200)
        self.assertEqual(self.api("GET", "/api/mod/fake/nothing-here")[0], 404)   # the module's own answer
        self.assertEqual(self.api("GET", "/api/no-such-path")[0], 404)            # the page's 404 is not a refusal
        self.assertEqual(self.req("POST", "/api/mod/fake/echo", b"x")[0], 403)   # a refusal among them: only it
        got = self.lines()
        self.assertEqual(len(got), 1, got)
        self.assertIn(" 403 POST /api/mod/fake/echo ", got[0])

    def test_a_wrong_page_password_is_logged(self):
        cfg = tempfile.mkdtemp(prefix="refusallog-cfg-")
        self.addCleanup(current.rmtree, cfg)
        for p in (mock.patch.dict(os.environ, {"HUB_CONFIG_DIR": cfg}), mock.patch.object(pagepass, "ROUNDS", 1000)):
            p.start()
            self.addCleanup(p.stop)
        pagepass.set_password("correct horse battery")
        st = self.req("POST", "/signin", urlencode({"password": "wrong horse battery"}),
                      {"Content-Type": "application/x-www-form-urlencoded"}, host=f"localhost:{self.port}")[0]
        self.assertEqual(st, 401)
        self.assertEqual(len(self.lines()), 1, self.lines())
        self.assertIn(f" 401 POST /signin host=localhost:{self.port} peer=127.0.0.1", self.lines()[0])


if __name__ == "__main__":
    unittest.main()
