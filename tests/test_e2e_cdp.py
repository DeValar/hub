"""The page tests' CDP helper (tests/e2e/cdp.mjs) against a tab that stopped answering: the call that got no answer is a
named step error within its limit, not a wait as long as the run (a page test once waited 30+ min this way)."""
import base64
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import threading
import unittest

from tests.waiting import seconds

NODE = shutil.which("node")
CDP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "e2e", "cdp.mjs")


def silent_tab(silent=lambda method, params: True, calls=None):
    """A Chrome stand-in: the tab list and the tab's socket open, then an empty answer to each call until the first one
    `silent` names, and none from it on (as it is — to no call); each call's (method, params) goes into `calls`; the
    server."""
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"   # a socket upgrade needs it

        def do_GET(self):
            if self.path == "/json":
                body = json.dumps([{"type": "page", "webSocketDebuggerUrl": f"ws://127.0.0.1:{port}/devtools/page/T"}]).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            key = self.headers.get("Sec-WebSocket-Key", "") + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
            self.send_response(101)
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", base64.b64encode(hashlib.sha1(key.encode()).digest()).decode())
            self.end_headers()
            self.wfile.flush()
            answers = True
            while True:   # the calls come in, until the client goes: a text frame each, masked as a client's are
                head = self.rfile.read(2)
                if len(head) < 2 or head[0] & 0x0F == 8:
                    return
                size = head[1] & 0x7F
                if size > 125:
                    size = int.from_bytes(self.rfile.read(2 if size == 126 else 8), "big")
                mask, body = self.rfile.read(4), self.rfile.read(size)
                call = json.loads(bytes(b ^ mask[i % 4] for i, b in enumerate(body)))
                if calls is not None:
                    calls.append((call["method"], call.get("params")))
                answers = answers and not silent(call["method"], call.get("params"))
                if answers:
                    answer = json.dumps({"id": call["id"], "result": {}}).encode()   # under 126 bytes: a one-byte size
                    self.wfile.write(bytes([0x81, len(answer)]) + answer)
                    self.wfile.flush()

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@unittest.skipUnless(NODE, "no node")
class SilentTab(unittest.TestCase):
    def helper(self, steps, calls=None, silent=None, **env):
        """The helper against a tab that answers no call (`silent`, `calls` — see silent_tab), with `env` over an
        environment without the limits' variables; -> its last result (the error)."""
        srv = silent_tab(calls=calls, **({"silent": silent} if silent else {}))
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        clean = {k: v for k, v in os.environ.items() if k not in ("HUB_TEST_SLOW", "HUB_TEST_CDP_CALL_MS", "HUB_TEST_CDP_RUN_MS")}
        try:
            r = subprocess.run([NODE, CDP, str(srv.server_address[1]), json.dumps(steps)], capture_output=True,
                               text=True, encoding="utf-8", timeout=seconds(30), env={**clean, **env})
        except subprocess.TimeoutExpired:
            self.fail("the helper waited for the silent tab past 30 s")
        if "WebSocket is not defined" in r.stderr:
            self.skipTest("this node has no WebSocket (the page tests need node 22+)")
        self.assertEqual(r.returncode, 1, r.stderr[-500:])
        return json.loads(r.stdout)[-1]

    def test_a_call_with_no_answer_is_a_named_error_within_its_limit(self):
        limit = int(seconds(1) * 1000)
        self.assertEqual(self.helper([{"eval": "1"}], HUB_TEST_CDP_CALL_MS=str(limit)),
                         {"ok": False, "error": f"timed out waiting for Page.setDownloadBehavior ({limit} ms)"})

    def test_a_stop_on_a_limit_takes_the_cpu_throttling_off_the_shared_tab(self):
        # review: the stop left the throttling of {"cpu": 6} on the tab the next steps of the test share
        reset = ("Emulation.setCPUThrottlingRate", {"rate": 1})
        calls, run = [], int(seconds(1.5) * 1000)   # the tab answers; the steps wait for what never comes
        r = self.helper([{"cpu": 6}, {"until": "window.never", "ms": 60000}], calls,
                        lambda method, params: False, HUB_TEST_CDP_RUN_MS=str(run))
        self.assertIn(f"the steps took over {run} ms; stopped at step 2", r["error"])
        self.assertIn(("Emulation.setCPUThrottlingRate", {"rate": 6}), calls)
        self.assertEqual(calls[-1], reset)
        # the tab went silent at the throttling call itself: the reset is sent and gets no answer either, and the helper
        # still ends, with the call's error
        calls, limit = [], int(seconds(1) * 1000)
        r = self.helper([{"cpu": 6}, {"eval": "1"}], calls,
                        lambda method, params: method == "Emulation.setCPUThrottlingRate", HUB_TEST_CDP_CALL_MS=str(limit))
        self.assertEqual(r, {"ok": False, "error": f"timed out waiting for Emulation.setCPUThrottlingRate ({limit} ms)"})
        self.assertEqual(calls[-2:], [("Emulation.setCPUThrottlingRate", {"rate": 6}), reset])
        calls = []   # no throttling set: nothing to take off, no call after the one that got no answer
        self.helper([{"eval": "1"}], calls, HUB_TEST_CDP_CALL_MS=str(limit))
        self.assertEqual([m for m, _ in calls], ["Page.setDownloadBehavior"])

    def test_the_callers_wait_ends_the_steps_with_a_named_error_and_a_slow_machine_stretches_a_calls_limit(self):
        # a step of "ms": 60000 could wait 60 s plus a call's 40 s, past the 60 s the test waits for the helper: the red was
        # the test's own timeout with no step in it; and the call's limit did not grow on a slow machine
        run = int(seconds(1) * 1000)
        for slow, call in (("2.5", 100000), ("0.1", 40000), ("abc", 40000)):   # stretched, never shrunk
            with self.subTest(slow=slow):
                self.assertEqual(self.helper([{"eval": "1"}], HUB_TEST_SLOW=slow, HUB_TEST_CDP_RUN_MS=str(run)), {
                    "ok": False, "error": f"the steps took over {run} ms; stopped at the start, before the first step, "
                                          f"waiting for Page.setDownloadBehavior (a call's limit: {call} ms)"})

    def test_the_wait_for_the_helper_tells_it_to_stop_earlier_and_grows_on_a_slow_machine(self):
        from unittest import mock
        from tests import waiting
        for slow, wait in (("", 60), ("3", 180), ("0.1", 60)):
            with self.subTest(slow=slow), mock.patch.dict(os.environ, {"HUB_TEST_SLOW": slow}):
                kw = waiting.steps_helper()
                self.assertEqual(kw["timeout"], wait)
                self.assertEqual(kw["env"]["HUB_TEST_CDP_RUN_MS"], str((wait - 3) * 1000))


if __name__ == "__main__":
    unittest.main()
