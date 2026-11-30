"""A sign-in to a server of the confirm list asked without the owner's confirmation: the core refuses with a code
(forms.NEEDS_CONFIRM), POST /api/mcp/login answers 409 {error, confirm: true} — a client asks and repeats with
confirmed: true. Any other refusal stays a plain 409 text; a request the core did not decide in time is 202 queued."""
import tests  # noqa: F401 — keeps the machine's settings out
import json
import os
import threading
import time
import unittest

from core import forms, reducer, spool
from tests.test_mcp_login_page import OWNER


class Fold(unittest.TestCase):
    def reject(self, confirm):
        st, seq = reducer.empty(), 0

        def ev(type, entity=None, src="cli", **data):
            nonlocal st, seq
            seq += 1
            st, _, why = reducer.reduce(st, {"seq": seq, "ts": 1000 + seq, "type": type, "entity": entity, "data": data,
                                             "src": src})
            return why
        ev("session.requested", "a", cwd="/w", session_id="s-a", channel="cli", owner=True)
        ev("session.started", "a", session_id="s-a")
        ev("session.mcp", "a", src="host", servers={"pay": "needs-auth", "docs": "needs-auth"})
        ev("owner.settings", None, src="core", timezone="UTC", mcp_confirm=["pay"])
        return ev("mcp.login_requested", None, server=confirm, **OWNER)

    def test_the_refusal_carries_the_code(self):
        why = self.reject("pay")
        self.assertEqual(forms.code_of(why), forms.NEEDS_CONFIRM)

    def test_a_server_outside_the_list_is_not_refused(self):
        self.assertIsNone(self.reject("docs"))

    def test_a_listed_server_that_does_not_wait_is_refused_without_the_code(self):
        # "it does not wait" is checked first: confirm: true is only ever said about a server that waits
        st, why = reducer.empty(), None
        for seq, (type, data) in enumerate((
                ("owner.settings", {"timezone": "UTC", "mcp_confirm": ["pay"]}),
                ("mcp.login_requested", {"server": "pay", **OWNER})), 1):
            st, _, why = reducer.reduce(st, {"seq": seq, "ts": 1000 + seq, "type": type, "entity": None, "data": data,
                                             "src": "core" if type == "owner.settings" else "cli"})
        self.assertTrue(why)
        self.assertNotEqual(forms.code_of(why), forms.NEEDS_CONFIRM)


class Page(unittest.TestCase):
    def setUp(self):
        from tests.test_web import WebTest
        self.t = WebTest("test_send_goes_to_spool_with_web_channel")
        self.t.setUp()
        self.addCleanup(self.t.tearDown)
        self.t.seed()

    def refusing(self, reason, code=None):
        stop, box = threading.Event(), os.path.join(self.t.state, "spool")

        def run():
            while not stop.is_set():
                for path, e in spool.take(box):
                    ev = self.t.j.append(e["type"], e["entity"], e["data"], src=e.get("src", "web"))
                    self.t.j.append("core.rejected", e["entity"], {
                        "of": ev["seq"], "type": e["type"], "reason": reason, **({"code": code} if code else {}),
                        **{k: e["data"][k] for k in ("req",) if e["data"].get(k)}})
                    os.unlink(path)
                time.sleep(0.02)
        th = threading.Thread(target=run, daemon=True)
        th.start()
        self.t.web.decide_wait = 3

        def done():
            stop.set()
            th.join()
        self.t.core_stop = done

    def login(self, **body):
        code, out = self.t.req("POST", "/api/mcp/login", {"server": "pay", **body})
        return code, json.loads(out)

    def test_needs_confirm_is_a_409_with_confirm_true(self):
        self.refusing("a sign-in to pay — only after the owner's confirmation", forms.NEEDS_CONFIRM)
        code, got = self.login()
        self.assertEqual(code, 409)
        self.assertIs(got["confirm"], True)
        self.assertIn("confirmation", got["error"])
        # the reason comes once: the page joins `why` to `error` (mcpwait.js), so a copy there would show it twice
        self.assertEqual(set(got), {"error", "confirm"})

    def test_the_text_decides_nothing_another_refusal_is_plain(self):
        self.refusing("a sign-in to pay — only after the owner's confirmation")   # same words, no code
        code, got = self.login()
        self.assertEqual(code, 409)
        self.assertNotIn("confirm", got if isinstance(got, dict) else {})

    def test_not_decided_in_time_is_202_queued_without_an_attempt(self):
        self.t.web.decide_wait = 0
        code, got = self.login()
        self.assertEqual(code, 202)
        self.assertIs(got["queued"], True)
        self.assertNotIn("attempt", got)


if __name__ == "__main__":
    unittest.main()
