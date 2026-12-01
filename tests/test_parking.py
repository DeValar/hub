"""A session with nothing to do does not hold a process (owner decision 2026-10-07: with many sessions open the startup is
slow; do not start a session's process until someone writes to it): after a hub restart 22 free sessions came up at once
(30-60 s, load up to 100), while four worked during the hour. A free session with nothing to do is parked: the process is
not started or is killed, the conversation stays; the first message (owner, hub, schedule) brings it back with the same
conversation. Free for longer than park_after hours: the same. The model is not called."""
import tests  # noqa: F401 — hide the machine's settings
import tempfile
import unittest

from core import parking, reducer, views
from core.daemon import Hub

OWNER = {"channel": "web", "owner": True}


class Core(unittest.TestCase):
    def setUp(self):
        self.st, self.seq = reducer.empty(), 0
        self.ev("session.requested", "hub", cwd="/h", session_id="s-h", kind="hub", **OWNER)
        self.ev("session.requested", "a", cwd="/w", session_id="s-a", **OWNER)
        for n in ("hub", "a"):
            self.ev("session.started", n)

    def ev(self, type, entity=None, **data):
        self.seq += 1
        self.st, self.acts, why = reducer.reduce(self.st, {"seq": self.seq, "ts": 100 + self.seq, "type": type,
                                                           "entity": entity, "data": data})
        return why

    def test_parked_session_releases_and_a_message_raises_it_with_its_conversation(self):
        self.st["sessions"]["a"]["has_history"] = True   # there already was a conversation
        self.assertIsNone(self.ev("session.parked", "a", channel="core"))
        a = self.st["sessions"]["a"]
        self.assertEqual(a["state"], "parked")
        self.assertIn({"do": "release", "session": "a"}, [{k: x[k] for k in ("do", "session")} for x in self.acts])
        self.ev("message.received", None, to="a", text="hello", **OWNER)
        spawn, = [x for x in self.acts if x["do"] == "spawn"]
        self.assertEqual((spawn["session"], spawn["session_id"], spawn["resume"]), ("a", "s-a", True))
        self.assertNotIn("parked", self.st["sessions"]["a"])
        self.ev("session.started", "a")
        self.assertTrue(any(x["do"] == "type" for x in self.acts))      # the message arrived after startup

    def test_only_a_free_session_is_parked(self):
        self.ev("message.received", None, to="a", text="work", **OWNER)
        self.assertIsNotNone(self.ev("session.parked", "a", channel="core"))     # in a turn: no
        self.assertIsNotNone(self.ev("session.parked", "hub", channel="core"))   # the hub is always alive

    def test_page_shows_a_parked_session_as_free_not_asleep(self):
        self.ev("session.parked", "a", channel="core")
        r = views.Reader()
        r.state = self.st
        a = next(s for s in r.snapshot()["sessions"] if s["name"] == "a")
        self.assertEqual((a["state"], a["label"], a["parked"]), ("idle", "idle", True))

    def test_what_may_be_parked(self):
        now = 10_000
        a = self.st["sessions"]["a"]
        self.assertTrue(parking.parkable(self.st, a))
        self.assertFalse(parking.parkable(self.st, self.st["sessions"]["hub"]))
        a["background"] = {"b1": {"id": "b1", "kind": "bash", "since": now - 60}}
        self.assertFalse(parking.parkable(self.st, a))                           # waits for its background work
        a["background"] = {}
        self.st["messages"]["m9"] = {"id": "m9", "session": "a", "state": "queued"}
        self.assertFalse(parking.parkable(self.st, a))                           # there is something to deliver
        del self.st["messages"]["m9"]
        self.assertTrue(parking.idle_too_long(a, now=a["since"] + 2 * 3600 + 1, hours=2))
        self.assertFalse(parking.idle_too_long(a, now=a["since"] + 3600, hours=2))
        self.assertFalse(parking.idle_too_long(a, now=a["since"] + 10 ** 6, hours=0))   # 0 means do not kill


class FakeHost:
    def __init__(self):
        self.living, self.released = set(), []

    def alive(self, name):
        return name in self.living

    def release(self, name, **_):
        self.released.append(name)
        self.living.discard(name)


class Daemon(unittest.TestCase):
    def hub(self, state, host, clock):
        h = Hub(state, host, registry_dir=state, clock=clock)
        h.execute = lambda a: host.release(a["session"]) if a["do"] == "release" else None   # the host needs nothing else
        return h

    def test_after_a_restart_free_sessions_are_parked_not_raised(self):
        state, host, now = tempfile.mkdtemp(), FakeHost(), [1000.0]
        h = self.hub(state, host, lambda: now[0])
        for name, data in (("a", {}), ("b", {})):
            h.record("session.requested", name, {"cwd": "/w", "session_id": "s-" + name, **OWNER})
            h.record("session.started", name, {})
        h.record("message.received", None, {"to": "b", "text": "a task", **OWNER})   # b has a queue
        h.reconcile()      # no processes: the hub was restarted
        self.assertEqual(h.state["sessions"]["a"]["state"], "parked")
        self.assertEqual(h.state["sessions"]["a"]["state"], "parked")
        self.assertEqual(h.state["sessions"]["b"]["state"], "starting")        # with a job: it comes up

    def test_a_session_free_for_hours_is_parked(self):
        state, host, now = tempfile.mkdtemp(), FakeHost(), [1000.0]
        h = self.hub(state, host, lambda: now[0])
        h.config["park_after_hours"] = 2
        h.record("session.requested", "a", {"cwd": "/w", "session_id": "s-a", **OWNER})
        h.record("session.started", "a", {})
        host.living.add("a")
        h.park_idle()
        self.assertEqual(h.state["sessions"]["a"]["state"], "idle")
        now[0] += 2 * 3600 + 5
        h.park_idle()
        self.assertEqual(h.state["sessions"]["a"]["state"], "parked")
        self.assertEqual(host.released, ["a"])

    def test_a_hand_written_park_after_hours_does_not_break_the_tick(self):
        """hub.json is edited by hand: "2" is the number 2, junk (a word, null, a bool, nan) is the default, a plain
        number (0, negative, a fraction) means what it did before."""
        for raw, parked in (("2", True), (" 2 ", True), ("0.5", True), (2, True), (0.5, True), ("abc", True), (None, True),
                            (True, True), (False, True), ("nan", True), (float("nan"), True), ([2], True), ({}, True),
                            ("", True), (0, False), ("0", False), (-1, False), ("-1", False), ("inf", True)):
            with self.subTest(raw=raw):
                state, host, now = tempfile.mkdtemp(), FakeHost(), [1000.0]
                h = self.hub(state, host, lambda: now[0])
                h.config["park_after_hours"] = raw
                h.record("session.requested", "a", {"cwd": "/w", "session_id": "s-a", **OWNER})
                h.record("session.started", "a", {})
                host.living.add("a")
                now[0] += 2 * 3600 + 5
                h.park_idle()
                self.assertEqual(h.state["sessions"]["a"]["state"], "parked" if parked else "idle")

    def test_park_hours_reads_a_setting_in_one_place(self):
        d = parking.PARK_AFTER_HOURS
        for raw, want in ((None, d), ("2", 2), ("1.5", 1.5), (3, 3), (0, 0), (-1, -1), ("abc", d), (True, d), (False, d),
                          (float("nan"), d), (float("inf"), d), ("inf", d), ("", d), ("²", d), ([1], d), ({"a": 1}, d)):
            with self.subTest(raw=raw):
                self.assertEqual(parking.park_hours(raw), want)
        a = {"state": "idle", "since": 1}
        for raw in ("2", "abc", None, True, [2]):                  # direct callers are safe too
            with self.subTest(direct=raw):
                self.assertTrue(parking.idle_too_long(a, 2 * 3600 + 5, hours=raw))

    def test_a_session_whose_background_just_ended_is_not_parked_before_its_result(self):
        """Journal replay: free for longer than park_after_hours while its background agent ran, the list emptied
        (session.background tasks []) and the same tick parked it; Claude Code began the turn of the task-notification
        a moment later, and the release killed it 20 s into that turn. The free period counts from the end of the
        background work, as for an executor's handover (executors.retiring)."""
        state, host, now = tempfile.mkdtemp(), FakeHost(), [1000.0]
        h = self.hub(state, host, lambda: now[0])
        h.config["park_after_hours"] = 0.25
        h.record("session.requested", "a", {"cwd": "/w", "session_id": "s-a", **OWNER})
        h.record("session.started", "a", {})
        host.living.add("a")
        h.record("session.background", "a", {"tasks": [{"id": "t1", "kind": "agent", "title": "check"}]})
        now[0] += 0.25 * 3600 + 60   # the agent ran past the park term
        h.park_idle()
        self.assertEqual(h.state["sessions"]["a"]["state"], "idle")            # waits for its background work
        h.record("session.background", "a", {"tasks": []})                     # the agent finished
        h.park_idle()                                                          # the same tick
        self.assertEqual((h.state["sessions"]["a"]["state"], host.released), ("idle", []))
        now[0] += 0.3
        h.record("turn.started", "a", {"prompt_head": "<task-notification>"})  # the session takes the result
        self.assertEqual(h.state["sessions"]["a"]["state"], "busy")
        h.record("turn.stopped", "a", {})
        now[0] += 0.25 * 3600 + 5
        h.park_idle()                                                          # free again past the term: parked
        self.assertEqual((h.state["sessions"]["a"]["state"], host.released), ("parked", ["a"]))


if __name__ == "__main__":
    unittest.main()
