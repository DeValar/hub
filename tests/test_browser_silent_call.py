"""A session's browser call that chrome-devtools-mcp never answers. A hub's report (10.12): close_page closed the
session's page (the tab was gone from the list), and its reply never came; neither Claude Code nor the hub puts a limit
on a tool call, so the session's turn waited for 20 minutes until it was interrupted — and the next call to the same
process answered in 6 ms. A call with no reply for CALL_WAIT now gets an error that says the call may have been made,
on both ways the hub runs chrome-devtools-mcp: the intermediary of a browser brought up on demand (it also replaces the
process before the next call) and the relay of an always-on or remote one. Chrome and MCP are fakes."""
import tests  # noqa: F401 — do not see the machine's settings (~/.config/hub-core), see tests/__init__.py
import json
import os
import queue
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

import platforms
from modules.browser import browsers, run

HERE = os.path.dirname(__file__)
ROOT = os.path.abspath(os.path.join(HERE, ".."))
FAKE_CHROME = os.path.join(HERE, "fakes", "fake_chrome.py")
FAKE_MCP_STDIO = os.path.join(HERE, "fakes", "fake_mcp_stdio.py")
PATIENCE = 20   # s a test waits for a line the session must get: far over the limits set below, for a loaded machine


def tool(i, name, **arguments):
    return {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": arguments}}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Counted(unittest.TestCase):
    """What counts as "never answered": the rule itself, on a clock of the test's own."""

    def setUp(self):
        self.clock = Clock()
        self.calls = run.Unanswered(clock=self.clock, wait=300)

    def test_a_call_silent_for_the_whole_wait_is_given_up_once(self):
        self.calls.sent(tool(7, "close_page", pageId=8))
        self.clock.now += 299
        self.assertEqual(self.calls.late(), [])
        self.clock.now += 1
        self.assertEqual(self.calls.late(), [(7, "close_page", 300)])
        self.assertEqual(self.calls.late(), [])   # the session gets one answer to it, not one a tick

    def test_an_answered_call_is_never_late(self):
        self.calls.sent(tool(7, "take_snapshot"))
        self.assertTrue(self.calls.answered(7))
        self.clock.now += 1000
        self.assertEqual(self.calls.late(), [])

    def test_the_calls_own_timeout_is_added_to_the_wait(self):
        # wait_for and navigate_page take `timeout` in ms: a call that asked to wait 10 minutes is not silent after 5
        self.calls.sent(tool(1, "wait_for", text=["Done"], timeout=600000))
        self.clock.now += 899
        self.assertEqual(self.calls.late(), [])
        self.clock.now += 1
        self.assertEqual(self.calls.late(), [(1, "wait_for", 900)])

    def test_a_timeout_that_is_no_time_adds_nothing(self):
        for i, junk in enumerate(("abc", -1, 0, None, True, [5], float("inf"), float("nan"))):
            with self.subTest(timeout=junk):
                self.calls.sent(tool(i, "wait_for", timeout=junk))
                self.clock.now += 300
                self.assertEqual(self.calls.late(), [(i, "wait_for", 300)])

    def test_a_call_with_no_arguments_or_no_params_counts_as_any_other(self):
        for i, msg in enumerate(({"id": 1, "method": "tools/call"}, {"id": 2, "method": "tools/call", "params": None},
                                 {"id": 3, "method": "tools/call", "params": {"name": "list_pages", "arguments": None}})):
            with self.subTest(msg=msg):
                self.calls.sent(msg)
                self.clock.now += 300
                self.assertEqual([x[0] for x in self.calls.late()], [msg["id"]])

    def test_a_call_queued_behind_a_long_one_waits_from_the_answer_before_it(self):
        # chrome-devtools-mcp runs the calls one at a time: the second one's wait starts when the first is answered
        self.calls.sent(tool(1, "lighthouse_audit"))
        self.calls.sent(tool(2, "take_snapshot"))
        self.clock.now += 250
        self.assertTrue(self.calls.answered(1))
        self.clock.now += 250
        self.assertEqual(self.calls.late(), [])
        self.clock.now += 50
        self.assertEqual(self.calls.late(), [(2, "take_snapshot", 300)])

    def test_a_late_answer_to_a_call_given_up_is_not_shown_a_second_time(self):
        self.calls.sent(tool(7, "close_page", pageId=8))
        self.clock.now += 300
        self.assertEqual(len(self.calls.late()), 1)
        self.assertFalse(self.calls.answered(7))   # the session already has the hub's answer under this id
        self.calls.sent(tool(7, "list_pages"))     # a client that numbers anew: the id is a new call
        self.assertTrue(self.calls.answered(7))

    def test_an_answer_to_nothing_the_session_asked_is_shown_as_it_is(self):
        for id in ("hub-own-tab:1", None, 99, [1]):
            with self.subTest(id=id):
                self.assertTrue(self.calls.answered(id))

    def test_a_call_the_session_withdrew_is_not_silent(self):
        self.calls.sent(tool(7, "wait_for"))
        self.calls.sent(tool(8, "take_snapshot"))
        for junk in ({"method": "notifications/cancelled"}, {"params": {"requestId": [7]}}, {"params": {"requestId": True}},
                     {"params": []}, {"params": {"requestId": 99}}):
            self.calls.withdrawn(junk)   # no call of that id, or no id: nothing happens
        self.calls.withdrawn({"method": "notifications/cancelled", "params": {"requestId": 7}})
        self.clock.now += 1000
        self.assertEqual(self.calls.late(), [(8, "take_snapshot", 300)])   # the other one is still the hub's to answer

    def test_forgetting_the_calls_of_a_replaced_process(self):
        self.calls.sent(tool(1, "take_snapshot"))
        self.calls.forget()
        self.clock.now += 1000
        self.assertEqual(self.calls.late(), [])


class Session:
    """A session's side of `hub-browser mcp`: lines in, lines out, a line that does not come is None, not a hang."""

    def __init__(self, code, env):
        self.p = subprocess.Popen([sys.executable, "-c", code, sys.executable, FAKE_MCP_STDIO, "--browserUrl", env["URL"]],
                                  cwd=ROOT, env={**os.environ, **env}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, encoding="utf-8")
        self.lines = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.p.stdout:
            self.lines.put(json.loads(line))

    def ask(self, msg, wait=PATIENCE):
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()
        return self.heard(wait)

    def heard(self, wait):
        try:
            return self.lines.get(timeout=wait)
        except queue.Empty:
            return None

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=PATIENCE)
        except (OSError, subprocess.TimeoutExpired):
            pass
        finally:
            self.p.kill()
            self.p.wait()
            for f in (self.p.stdout, self.p.stderr):
                f.close()


class Called(unittest.TestCase):
    def setUp(self):
        self.state = tempfile.mkdtemp(prefix="silent-")
        self.addCleanup(platforms.current.rmtree, self.state)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        self.chrome = subprocess.Popen([sys.executable, FAKE_CHROME, f"--remote-debugging-port={port}",
                                        f"--user-data-dir={os.path.join(self.state, 'profile')}"])
        self.addCleanup(lambda: (self.chrome.kill(), self.chrome.wait()))
        end = time.time() + PATIENCE
        while not browsers.probe(self.url) and time.time() < end:
            time.sleep(0.05)
        self.log, self.procs = os.path.join(self.state, "mcp.log"), os.path.join(self.state, "procs")

    def session(self, how, late, wait=1):
        code = (f"import sys; from modules.browser import run; run.CALL_WAIT = {wait!r}; "
                + {"proxy": "sys.exit(run.proxy(sys.argv[1:], None, lambda: None))",
                   "relay": "sys.exit(run.relay(sys.argv[1:], None, lambda line: line))"}[how])
        s = Session(code, {"URL": self.url, "FAKE_MCP_LOG": self.log, "FAKE_MCP_PROCS": self.procs,
                           "FAKE_MCP_LATE": late, "HUB_STATE_DIR": self.state})
        self.addCleanup(s.close)
        return s

    def tabs(self):
        return [t["url"] for t in browsers.tabs(self.url) or []]

    def started(self):
        with open(self.procs) as f:
            return len(f.read().split())

    def silent_close(self, how):
        s = self.session(how, "close_page:never")
        opened = s.ask(tool(1, "new_page", url="https://example.com/"))
        self.assertIsNotNone(opened, "the session's page opened")
        number = max(int(x.split(":")[0]) for x in opened["result"]["content"][0]["text"].splitlines()[1:])
        self.assertIn("https://example.com/", self.tabs())
        got = s.ask(tool(2, "close_page", pageId=number))
        self.assertIsNotNone(got, f"close_page was never answered: the session's turn would wait for ever ({how})")
        self.assertEqual(got["id"], 2)
        self.assertTrue(got["result"]["isError"], got)
        text = got["result"]["content"][0]["text"]
        self.assertIn("did not answer close_page within 1 s", text)
        self.assertIn("may have been carried out", text)   # it was: do not repeat it blindly
        self.assertIn("list_pages", text)
        self.assertNotIn("https://example.com/", self.tabs())
        return s

    def test_on_demand_a_call_never_answered_ends_in_an_error_and_the_next_one_runs_on_a_new_process(self):
        s = self.silent_close("proxy")
        after = s.ask(tool(3, "list_pages"))
        self.assertIsNotNone(after, "the call after the silent one is answered")
        self.assertEqual(after["id"], 3)
        self.assertFalse(after["result"].get("isError"), after)
        self.assertEqual(self.started(), 2)   # a process that lost a call is not trusted with the next one
        self.assertIsNone(s.heard(0.5), "nothing more for the session")

    def test_always_on_or_remote_a_call_never_answered_ends_in_an_error_and_the_next_one_is_answered(self):
        s = self.silent_close("relay")
        after = s.ask(tool(3, "list_pages"))
        self.assertIsNotNone(after, "the call after the silent one is answered")
        self.assertEqual((after["id"], after["result"].get("isError")), (3, None))
        self.assertEqual(self.started(), 1)   # nothing between the session and its server is restarted here

    def test_an_answer_that_comes_after_the_error_does_not_reach_the_session(self):
        for how in ("proxy", "relay"):
            with self.subTest(how=how):
                for f in (self.log, self.procs):
                    if os.path.exists(f):
                        os.remove(f)
                s = self.session(how, "take_snapshot:3")
                self.assertIsNotNone(s.ask(tool(1, "new_page", url="https://example.com/")))
                got = s.ask(tool(2, "take_snapshot"))
                self.assertIsNotNone(got, f"take_snapshot was not answered within the limit ({how})")
                self.assertTrue(got["result"]["isError"], got)
                self.assertIsNone(s.heard(4), "the late answer under the same id is dropped")
                s.close()

    def test_a_call_the_session_cancelled_gets_no_error_and_costs_no_process(self):
        # an interrupted turn: Claude Code sends notifications/cancelled, and the server never replies to a cancelled request
        for how in ("proxy", "relay"):
            with self.subTest(how=how):
                for f in (self.log, self.procs):
                    if os.path.exists(f):
                        os.remove(f)
                s = self.session(how, "take_snapshot:never")
                self.assertIsNotNone(s.ask(tool(1, "new_page", url="https://example.com/")))
                s.p.stdin.write(json.dumps(tool(2, "take_snapshot")) + "\n")
                s.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled",
                                            "params": {"requestId": 2, "reason": "interrupted"}}) + "\n")
                s.p.stdin.flush()
                self.assertIsNone(s.heard(3), f"an error for a call the session withdrew ({how})")
                after = s.ask(tool(3, "list_pages"))
                self.assertIsNotNone(after)
                self.assertEqual((after["id"], after["result"].get("isError")), (3, None))
                self.assertEqual(self.started(), 1)   # the process was not replaced for a call nobody waits for
                s.close()

    def test_the_session_cancels_the_new_page_that_stands_for_its_own_tab_the_next_call_does_not_wait_for_it(self):
        s = self.session("proxy", "new_page:never", wait=PATIENCE)
        s.p.stdin.write(json.dumps(tool(1, "new_page", url="https://example.com/")) + "\n")
        s.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}}) + "\n")
        s.p.stdin.flush()
        # the answer within less than the 30 s the proxy waits for a page that is not coming: ask() gives None after its wait
        got = s.ask(tool(2, "list_pages"), wait=run.OWN_TAB_WAIT - 5)
        self.assertIsNotNone(got, "the call after the cancelled new_page was held")
        self.assertEqual((got["id"], got["result"].get("isError")), (2, None), got)

    def test_a_slow_call_within_the_limit_gets_its_own_answer(self):
        for how in ("proxy", "relay"):
            with self.subTest(how=how):
                for f in (self.log, self.procs):
                    if os.path.exists(f):
                        os.remove(f)
                s = self.session(how, "take_snapshot:1", wait=PATIENCE)
                self.assertIsNotNone(s.ask(tool(1, "new_page", url="https://example.com/")))
                got = s.ask(tool(2, "take_snapshot"))
                self.assertEqual((got["id"], got["result"].get("isError")), (2, None), got)
                s.close()


if __name__ == "__main__":
    unittest.main()
