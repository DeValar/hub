"""A session that reconnects an MCP server in place does not read its stdin until the request ends (the server's own
timeout, MCP_TIMEOUT, is 180 s). The core used to count that time as failed deliveries: the line typed meanwhile got
"already sent" from the host at every retry, spent MAX_ATTEMPTS and went to GAVE_UP, and the watcher said "not
delivered" - while the session was fine and started the turn by itself once the request ended. And the quiet retries
of the ladder (mcpwatch.LADDER) sent a new reconnect, a new 180 s block, every 30-600 s.

Replay of a real journal (names neutral): session.info with a failed server -> host.done mcp_reconnect sent -> the
turn stops -> a line is typed (host.done type sent) -> timer.fired every 30 s -> 180 s later session.mcp_reconnected
ok:false "timed out after 180000ms" -> turn.started with the line's marker.
Both changes are off until hub.json has `"mcp_reconnect_hold": true` (owner.settings)."""
import tests  # noqa: F401 - keeps the machine's settings out
import os
import tempfile
import unittest

from core import mcpwatch, reducer, spool
from core.machines import CONFIRM_SECONDS, GAVE_UP, MAX_ATTEMPTS
from core.parking import MCP_WAIT
from modules.watch import watch
from tests.test_watch import OWNER, journal

TIMEOUT = 'MCP server "probe" connection timed out after 180000ms'


class Hold(unittest.TestCase):
    T0 = 1000

    def setUp(self):
        self.st, self.seq, self.acts = reducer.empty(), 0, []

    def ev(self, ts, type, entity=None, **data):
        self.seq += 1
        self.st, acts, why = reducer.reduce(self.st, {"seq": self.seq, "ts": ts, "type": type, "entity": entity,
                                                      "data": data})
        self.acts += acts
        return why

    def start(self, hold=True, servers=("probe",)):
        """A session that ran a turn; the core asks for a reconnect of each failed server in it (T0 + 5)."""
        t = self.T0
        if hold:
            self.ev(t, "owner.settings", None, timezone="UTC", mcp_reconnect_hold=True)
        self.ev(t, "session.requested", "w", cwd="/w", session_id="s-w", **OWNER)
        self.ev(t + 1, "session.started", "w", source="resume")
        self.ev(t + 2, "session.info", "w", mcp=list(servers), mcp_failed=[], mcp_auth=[])
        self.ev(t + 3, "turn.started", "w", marker=None)
        self.ev(t + 5, "session.mcp", "w", servers={s: "failed" for s in servers})
        self.assertEqual([a["server"] for a in self.acts if a.get("do") == "mcp_reconnect"], list(servers))
        for server in servers:
            self.ev(t + 5, "host.done", "w", do="mcp_reconnect", message=None, attempt=None, result="sent", server=server)
        self.ev(t + 6, "turn.stopped", "w")
        self.ev(t + 7, "message.received", None, to="w", text="continue", **OWNER)
        self.mid = f"m{self.seq}"
        self.ev(t + 7, "host.done", "w", do="type", message=self.mid, attempt=1, result="sent")
        self.assertEqual(self.msg()["state"], "typing")

    def msg(self):
        return self.st["messages"][self.mid]

    def marks(self):
        """The servers of the reconnect requests the session may still run, in order."""
        return [s for s, _ in self.st["sessions"]["w"].get("mcp_reconnect_at") or []]

    def clock(self, until, start=None):
        """The daemon's timers (hubd.fire_timers): every second, timer.fired for each deadline that has passed; the
        host answers a repeated type with "already sent" (hosts/streamjson.py)."""
        for now in range(start or self.T0 + 8, until + 1):
            for deadline, mid, attempt in reducer.pending_timers(self.st, now):
                if deadline <= now and mid == self.mid:
                    self.ev(now, "timer.fired", mid, attempt=attempt, n=attempt)
                    if self.msg()["state"] == "typing" and self.msg()["attempt"] > attempt:
                        self.ev(now, "host.done", "w", do="type", message=mid, attempt=self.msg()["attempt"],
                                result="already sent")

    def test_a_line_typed_while_the_reconnect_hangs_is_not_given_up(self):
        self.start()
        end = self.T0 + 5 + 180
        self.assertLess(MAX_ATTEMPTS * CONFIRM_SECONDS, 180)
        self.clock(end - 1)
        self.assertEqual(self.msg()["state"], "typing", "the line was given up while the session reconnected MCP")
        self.assertEqual(self.msg()["attempt"], 1, "an attempt was spent on a session that cannot read its input")
        self.assertEqual([a for a in self.acts if a.get("do") == "type"][1:], [], "typed again into a blocked stdin")
        self.ev(end, "session.mcp_reconnected", "w", server="probe", ok=False, error=TIMEOUT)
        self.ev(end + 1, "turn.started", "w", marker=self.mid)
        self.assertEqual(self.msg()["state"], "delivered")

    def test_the_end_of_the_request_gives_the_usual_attempts_back(self):
        self.start()
        self.clock(self.T0 + 60)
        self.ev(self.T0 + 61, "session.mcp_reconnected", "w", server="probe", ok=True, error=None)
        self.assertEqual(self.marks(), [])
        self.clock(self.T0 + 61 + (MAX_ATTEMPTS + 1) * CONFIRM_SECONDS, start=self.T0 + 62)
        self.assertEqual(self.msg()["state"], "failed")
        self.assertEqual(self.msg()["reason"], GAVE_UP)

    def test_a_request_that_never_answers_holds_no_longer_than_the_mcp_wait(self):
        self.start()
        self.clock(int(self.T0 + 5 + MCP_WAIT + (MAX_ATTEMPTS + 1) * CONFIRM_SECONDS))
        self.assertEqual(self.msg()["state"], "failed")

    def test_a_sleep_of_the_machine_stretches_the_hold(self):
        self.start()
        self.clock(self.T0 + 100)
        self.ev(self.T0 + 100 + 600, "core.slept", None, seconds=600)
        self.clock(int(self.T0 + 5 + MCP_WAIT + 600 - 1), start=self.T0 + 700)
        self.assertEqual((self.msg()["state"], self.msg()["attempt"]), ("typing", 1))

    def test_the_process_exit_ends_the_hold(self):
        self.start()
        self.assertEqual(self.marks(), ["probe"])
        self.ev(self.T0 + 20, "session.exited", "w", code=1)
        self.assertNotIn("mcp_reconnect_at", self.st["sessions"]["w"])

    def test_two_hung_servers_hold_the_line_for_both_requests(self):
        # Claude Code runs control requests one at a time: the second reconnect begins when the first one is answered,
        # and the input stays blocked until then (a live probe: 2 x MCP_TIMEOUT). Each mark bounded from its own send
        # time ended the hold at the first answer: the line was given up while the second request still ran
        self.start(servers=("probe", "other"))
        first, second = self.T0 + 5 + 180, self.T0 + 5 + 2 * 180
        self.clock(first - 1)
        self.ev(first, "session.mcp_reconnected", "w", server="probe", ok=False, error=TIMEOUT)
        self.clock(second - 1, start=first)
        self.assertEqual((self.msg()["state"], self.msg()["attempt"]), ("typing", 1),
                         "the line was given up while the second reconnect still blocked the input")
        self.ev(second, "session.mcp_reconnected", "w", server="other", ok=False, error=TIMEOUT)
        self.ev(second + 1, "turn.started", "w", marker=self.mid)
        self.assertEqual(self.msg()["state"], "delivered")

    def test_the_same_server_twice_is_two_requests(self):
        # a press of "reconnect" (or a sign-in's) while the watchdog's request still runs: the first answer ended the
        # hold while the second request was still to block the input
        self.start()
        self.ev(self.T0 + 60, "host.done", "w", do="mcp_reconnect", message=None, attempt=None, result="sent",
                server="probe")
        first = self.T0 + 5 + 180
        self.clock(first - 1)
        self.ev(first, "session.mcp_reconnected", "w", server="probe", ok=False, error=TIMEOUT)
        self.assertEqual(self.marks(), ["probe"])
        self.clock(first + 179, start=first)
        self.assertEqual((self.msg()["state"], self.msg()["attempt"]), ("typing", 1))

    def test_a_turn_or_its_init_does_not_end_the_request(self):
        # a turn Claude Code starts by itself (a background task's notice) and its init come while the request still
        # runs: only the request's answer or the end of the process ends it
        self.start()
        self.ev(self.T0 + 20, "session.info", "w", mcp=["probe"], mcp_failed=["probe"], mcp_auth=[])
        self.ev(self.T0 + 20, "turn.started", "w", marker=None)
        self.ev(self.T0 + 30, "turn.stopped", "w")
        self.assertEqual(self.marks(), ["probe"])
        self.assertTrue(reducer.reconnecting(self.st, self.st["sessions"]["w"], self.T0 + 31))

    def test_a_turn_on_the_typed_line_ends_the_requests_sent_before_it(self):
        # Claude Code reads its input in order: the line read means the requests before it ended (their answers may be
        # lost); one sent after the line may still run beside the turn
        self.start()
        self.ev(self.T0 + 8, "host.done", "w", do="mcp_reconnect", message=None, attempt=None, result="sent",
                server="other")
        self.ev(self.T0 + 9, "turn.started", "w", marker=self.mid)
        self.assertEqual(self.msg()["state"], "delivered")
        self.assertEqual(self.marks(), ["other"])

    def test_a_request_whose_answer_was_lost_does_not_hold_the_next_one(self):
        # a hubd restart loses the host's open requests: no answer ever comes for the first mark. An hour later a
        # reconnect of another server answers in 2 s: the session reads its input again right away
        self.start()
        later = self.T0 + 3600
        self.ev(later, "host.done", "w", do="mcp_reconnect", message=None, attempt=None, result="sent", server="other")
        self.ev(later + 2, "session.mcp_reconnected", "w", server="other", ok=True, error=None)
        self.assertEqual(self.marks(), [])
        self.assertFalse(reducer.reconnecting(self.st, self.st["sessions"]["w"], later + 3))

    def test_a_codex_session_gets_no_mark(self):
        # Codex reloads a server without blocking its input (hosts/codex_mcp.py): nothing to wait for
        self.st["codex"] = {"host": True, "whole": True}
        self.start()
        self.assertNotIn("mcp_reconnect_at", self.st["sessions"]["w"])

    def test_off_by_default_the_line_is_given_up_as_before(self):
        self.start(hold=False)
        self.assertNotIn("mcp_reconnect_at", self.st["sessions"]["w"])
        self.clock(self.T0 + 7 + (MAX_ATTEMPTS + 1) * CONFIRM_SECONDS)
        self.assertEqual(self.msg()["state"], "failed")
        self.assertEqual(self.msg()["reason"], GAVE_UP)


class Retry(unittest.TestCase):
    """After a reconnect that timed out the next one is not at the short ladder: each one blocks the session for 180 s."""

    def setUp(self):
        self.st, self.seq, self.acts = reducer.empty(), 0, []
        self.ev(0, "owner.settings", None, timezone="UTC", mcp_reconnect_hold=True)
        self.ev(1, "session.requested", "w", cwd="/w", session_id="s-w", **OWNER)
        self.ev(2, "session.started", "w")
        self.ev(3, "session.info", "w", mcp=["probe"], mcp_failed=[], mcp_auth=[])

    def ev(self, ts, type, entity=None, **data):
        self.seq += 1
        self.st, acts, why = reducer.reduce(self.st, {"seq": self.seq, "ts": ts, "type": type, "entity": entity,
                                                      "data": data})
        self.acts += acts

    def reconnects(self):
        return [a for a in self.acts if a.get("do") == "mcp_reconnect"]

    def round(self, ts, took=180, error=TIMEOUT):
        """The server is failed at the status, the reconnect is sent and runs `took` seconds (180: it times out)."""
        self.ev(ts, "session.mcp", "w", servers={"probe": "failed"})
        self.ev(ts, "host.done", "w", do="mcp_reconnect", message=None, attempt=None, result="sent", server="probe")
        self.ev(ts + took, "session.mcp_reconnected", "w", server="probe", ok=False, error=error)

    def test_slow_is_how_long_the_request_held_the_input_not_its_words(self):
        # a 20 s "Version negotiation probe timed out after 5000ms" is a blip: the next try 30 s later connects
        self.round(1000, took=21, error='MCP error -32001: Version negotiation probe timed out after 5000ms')
        fix = self.st["sessions"]["w"]["mcp_watch"]["fix"]["probe"]
        self.assertIn("next", fix, "a short request took the slow pause because its error says 'timed out'")
        self.assertNotIn("wait", fix)
        self.assertNotIn("told", fix)

    def test_a_request_that_held_the_input_to_the_timeout_is_slow_whatever_it_says(self):
        self.round(1000, error="MCP error -32000: Connection closed")
        fix = self.st["sessions"]["w"]["mcp_watch"]["fix"]["probe"]
        self.assertEqual(fix.get("wait"), mcpwatch.SLOW[0], "a request that blocked the input 180 s took the short ladder")
        self.assertNotIn("next", fix)

    def test_the_slow_pause_goes_with_the_key(self):
        self.round(1000)
        self.round(1000 + 180 + 600)   # the second timeout: 30 min
        end = 1000 + 180 + 600 + 180
        self.assertEqual(self.st["sessions"]["w"]["mcp_watch"]["fix"]["probe"]["wait"], 1800)
        self.ev(end + 1, "owner.settings", None, mcp_reconnect_hold=False)
        before = len(self.reconnects())
        self.ev(end + mcpwatch.RETRY, "session.mcp", "w", servers={"probe": "failed"})
        self.assertEqual(len(self.reconnects()), before + 1, "the slow pause stayed after the key was turned off")

    def test_the_pause_grows_after_each_timeout(self):
        ts, waits = 1000, []
        for _ in range(4):
            before = len(self.reconnects())
            self.round(ts)
            self.assertEqual(len(self.reconnects()), before + 1)
            gap = self.st["sessions"]["w"]["mcp_watch"]["fix"]["probe"]["wait"]
            waits.append(gap)
            self.ev(ts + 180 + gap - 1, "session.mcp", "w", servers={"probe": "failed"})   # still too early
            self.assertEqual(len(self.reconnects()), before + 1, "reconnected again before the pause ran out")
            ts = ts + 180 + gap
        self.assertEqual(waits, [600, 1800, 3600, 3600])   # 10, 30, 60 min, then 60

    def test_the_short_ladder_is_not_used_for_a_timeout(self):
        self.round(1000)
        fix = self.st["sessions"]["w"]["mcp_watch"]["fix"]["probe"]
        self.assertNotIn("next", fix)
        self.assertGreaterEqual(fix["wait"], mcpwatch.RETRY)

    def test_a_connected_server_starts_the_pause_anew(self):
        self.round(1000)
        self.round(1000 + 180 + 600)
        self.ev(5000, "session.mcp", "w", servers={"probe": "connected"})
        self.round(6000)
        self.assertEqual(self.st["sessions"]["w"]["mcp_watch"]["fix"]["probe"]["wait"], 600)

    def test_a_network_blip_keeps_the_ladder(self):
        self.ev(1000, "session.mcp", "w", servers={"probe": "failed"})
        self.ev(1001, "session.mcp_reconnected", "w", server="probe", ok=False, error="read ECONNRESET")
        self.assertIn("next", self.st["sessions"]["w"]["mcp_watch"]["fix"]["probe"])

    def test_off_by_default_a_timeout_takes_the_ladder_as_before(self):
        self.st["owner"].pop("mcp_reconnect_hold")
        self.round(1000)
        fix = self.st["sessions"]["w"]["mcp_watch"]["fix"]["probe"]
        self.assertIn("next", fix)
        self.assertNotIn("wait", fix)


class Switch(unittest.TestCase):
    """hub.json `mcp_reconnect_hold`: off by default and then nothing is added to the journal; a later change of the key
    reaches the state without a restart."""

    def hub(self, cfg):
        from core.daemon import Hub
        h = Hub(tempfile.mkdtemp(prefix="hold-"), type("H", (), {"alive": lambda s, n: True})(),
                registry_dir=tempfile.mkdtemp())
        h.read_config = lambda: cfg
        h.load_catalog()
        return h, cfg

    def test_off_by_default(self):
        h, _ = self.hub({})
        self.assertNotIn("mcp_reconnect_hold", h.state["owner"])
        self.assertFalse(mcpwatch.hold_on(h.state))

    def test_the_key_turns_it_on_and_off(self):
        h, cfg = self.hub({"mcp_reconnect_hold": True})
        self.assertTrue(mcpwatch.hold_on(h.state))
        cfg["mcp_reconnect_hold"] = False
        h.load_catalog()
        self.assertFalse(mcpwatch.hold_on(h.state))
        self.assertNotIn("mcp_reconnect_hold", h.state["owner"])

    def test_a_value_that_is_not_true_is_off(self):
        h, _ = self.hub({"mcp_reconnect_hold": "yes"})
        self.assertFalse(mcpwatch.hold_on(h.state))


class Watcher(unittest.TestCase):
    def setUp(self):
        self.state = tempfile.mkdtemp(prefix="watch-")
        journal(self.state, [(1, 100, "owner.settings", None, {"timezone": "UTC", "mcp_reconnect_hold": True}),
                             (2, 100, "session.requested", "w", {"cwd": "/w", "session_id": "s-w", **OWNER}),
                             (3, 101, "session.started", "w", {"source": "resume"}),
                             (4, 102, "session.info", "w", {"mcp": ["probe"], "mcp_failed": []}),
                             (5, 105, "host.done", "w", {"do": "mcp_reconnect", "result": "sent", "server": "probe"}),
                             (6, 107, "message.received", None, {"to": "w", "text": "continue", **OWNER})])
        self.w = watch.Watcher(self.state, {}, ask=lambda text: {"trouble": False}, needs=None, urgent=None,
                               recap=lambda text: "")
        self.step(108)

    def step(self, now):
        self.w.step(now)
        return [ev for path, ev in spool.take(os.path.join(self.state, "spool")) if not os.unlink(path)]

    def alerts(self, now):
        return [e for e in self.step(now) if e["data"].get("kind") == "undelivered"]

    def test_no_alarm_while_the_session_reconnects_mcp(self):
        self.assertEqual(self.alerts(107 + watch.UNDELIVERED + 1), [],
                         "a false 'not delivered': the session reads its line once the reconnect ends")

    def test_no_alarm_between_the_answer_and_the_turn(self):
        # session.mcp_reconnected drops the mark before turn.started comes (0.3 s in a stand): a watcher step in that
        # gap counted the wait from the line's creation again and said "not delivered"
        answer = 105 + 170
        self.assertEqual(self.alerts(answer - 1), [])
        journal(self.state, [(7, answer, "session.mcp_reconnected", "w", {"server": "probe", "ok": True, "error": None})])
        self.assertEqual(self.alerts(answer + 1), [], "a false 'not delivered' right after the reconnect was answered")
        self.assertEqual(len(self.alerts(answer + watch.UNDELIVERED + 1)), 1, "a turn that never starts is still reported")

    def test_two_hung_servers_no_alarm_until_the_second_answer(self):
        journal(self.state, [(7, 105, "host.done", "w", {"do": "mcp_reconnect", "result": "sent", "server": "other"}),
                             (8, 105 + MCP_WAIT, "session.mcp_reconnected", "w",
                              {"server": "probe", "ok": False, "error": TIMEOUT})])
        self.assertEqual(self.alerts(105 + MCP_WAIT + watch.UNDELIVERED + 1), [],
                         "the second reconnect still blocks the input: no 'not delivered'")
        self.assertEqual(self.alerts(105 + 2 * MCP_WAIT - 1), [])

    def test_a_sleep_during_the_request_moves_the_alarm_with_the_hold(self):
        # the hold is the request's MCP_WAIT of the hub's own time: a sleep stretches it, and the watcher counts the
        # line's wait from the stretched end (counting from the wall-clock end alarmed 70 s after the hold ended)
        journal(self.state, [(7, 105 + 100 + 600, "core.slept", None, {"seconds": 600})])
        end = 105 + MCP_WAIT + 600
        self.assertEqual(self.alerts(end + watch.UNDELIVERED - 30), [])
        self.assertEqual(len(self.alerts(end + watch.UNDELIVERED + 1)), 1)

    def test_a_request_that_never_ends_alarms_after_the_mcp_wait(self):
        self.assertEqual(self.alerts(105 + MCP_WAIT + watch.UNDELIVERED - 1), [])
        self.assertEqual(len(self.alerts(105 + MCP_WAIT + watch.UNDELIVERED + 1)), 1)


class Page(unittest.TestCase):
    def test_an_advanced_session_switch_on_the_settings_page_off_by_default(self):
        from modules.web import settings
        self.assertEqual(settings.validate("mcp_reconnect_hold", True), (True, None))
        self.assertIsNotNone(settings.validate("mcp_reconnect_hold", "yes")[1])
        row = {r["key"]: r for r in settings.view({}, {})}["mcp_reconnect_hold"]
        self.assertEqual((row["kind"], row["value"], row["group"], row["advanced"]), ("bool", False, "Sessions", True))
        self.assertTrue(row["label"] and row["hint"])
        cfg = {}
        settings.put(cfg, "mcp_reconnect_hold", True)
        self.assertEqual(cfg, {"mcp_reconnect_hold": True})   # a top-level key: the core reads it (Hub.load_catalog)


if __name__ == "__main__":
    unittest.main()
