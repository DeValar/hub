"""What waited in the queue of an executor that was stopped goes to whoever raised it (core/reducer.py, the
session.stop_requested branch). The outcomes of its `hub run` go as one note "for your information": the raiser does not
take a turn on each. A replay of the journal 13-14.12: a Codex executor in turns of ~10 h left 180 outcomes queued; at
its stop each went on to its raiser as a message of its own, and the raiser took a turn on each ("a late notice, nothing
to do"). Letters of people and sessions still go one by one, as before: each has its own asker and route."""
import tests  # noqa: F401 — keep this machine's settings out
import unittest

from core import reducer

T0 = 1_000_000.0
OWNER = {"channel": "cli", "owner": True}


def session(name):
    return {"channel": "session", "owner": False, "sender": name}


class StoppedQueue(unittest.TestCase):
    def setUp(self):
        self.st, self.seq, self.acts = reducer.empty(), 0, []
        for name in ("maps", "lead", "tiles"):
            self.ok("session.requested", name, {"session_id": f"s-{name}", "cwd": "/w", **OWNER})
            self.ok("session.started", name, {"session_id": f"s-{name}"})
        self.st["sessions"]["maps"].update(engine="codex", role="executor", raised_by="lead")

    def ev(self, type, entity=None, data=None):
        self.seq += 1
        self.st, acts, why = reducer.reduce(self.st, {"seq": self.seq, "ts": T0 + self.seq, "src": "test",
                                                      "type": type, "entity": entity, "data": data or {}})
        self.acts += acts
        return why

    def ok(self, type, entity=None, data=None):
        why = self.ev(type, entity, data)
        self.assertIsNone(why, (type, entity, data))
        return self.seq

    def runs(self, n=1):
        """n runs of the executor that end while its conversation is compacted inside one long turn: queued."""
        ids = []
        while len(ids) < n:
            chunk = []
            for _ in range(min(3, n - len(ids))):   # at most a few go at once (hubrun)
                self.ok("run.requested", "maps", {"command": "python3 render.py --pairs 24", "cwd": "/home/x/repo",
                                                  "until_at": T0 + self.seq + 3600, **session("maps")})
                chunk.append(f"run{self.seq}")
                self.ok("core.run_started", chunk[-1], {"how": "unit", "unit": f"hub-run-x-{chunk[-1]}"})
            self.ok("session.compacting", "maps", {"on": True})
            for rid in chunk:
                self.ok("core.run_ended", rid, {"code": 0, "reason": "exit", "tail": "pair 24 rendered\n",
                                                "log": f"/home/x/runs/{rid}/out.log"})
            ids += chunk
        return ids

    def at(self, name, state=None):
        return [m for m in self.st["messages"].values() if m["session"] == name and (state is None or m["state"] == state)]

    def typed(self, mid):
        return [a for a in self.acts if a.get("do") == "type" and a.get("message") == mid]

    def test_the_outcomes_go_to_the_raiser_as_one_note_for_information(self):
        self.ok("turn.started", "maps", {})
        rids = self.runs(3)
        self.assertEqual(len(self.at("maps", "queued")), 3)
        self.ok("turn.started", "lead", {})   # the raiser is busy: what it gets waits for its next input
        self.ok("session.stop_requested", "maps", session("lead"))
        self.assertEqual(self.at("lead", "queued"), [])   # no turn of the raiser on them
        (note,) = self.at("lead", "aside")
        for rid in rids:   # which run, how it ended, where its log is
            self.assertIn(f"hub run {rid} ended: exit 0", note["text"])
            self.assertIn(f"/home/x/runs/{rid}/out.log", note["text"])
        self.assertNotIn("pair 24 rendered", note["text"])   # the last lines stay in the log
        self.assertIn("This was for executor maps", note["text"])
        # nothing is lost silently: the outcomes themselves say where they went
        for m in self.at("maps"):
            self.assertEqual(m["state"], "failed")
            self.assertIn(note["id"], m["reason"])
        # the note rides with the raiser's next message
        self.ok("turn.stopped", "lead", {})
        self.ok("message.received", None, {"to": "lead", "text": "how far is the render?", **OWNER})
        head = f"m{self.seq}"
        (typed,) = self.typed(head)
        self.assertIn(rids[0], typed["text"])
        self.assertIn(note["id"], typed["text"])

    def test_stopped_by_the_owner_too(self):
        self.ok("turn.started", "maps", {})
        self.runs(2)
        self.ok("session.stop_requested", "maps", OWNER)
        self.assertEqual([m for m in self.at("lead", "queued") if "hub run" in str(m["text"])], [])
        self.assertEqual(len(self.at("lead", "aside")), 1)

    def test_a_sleeping_raiser_is_not_woken_by_it(self):
        self.ok("turn.started", "maps", {})
        self.runs(2)
        self.ok("session.parked", "lead", {"channel": "core"})
        state = self.st["sessions"]["lead"]["state"]
        self.ok("session.stop_requested", "maps", OWNER)
        self.assertEqual(self.st["sessions"]["lead"]["state"], state)
        self.assertEqual(len(self.at("lead", "aside")), 1)

    def test_many_outcomes_make_one_short_note(self):
        self.ok("turn.started", "maps", {})
        rids = self.runs(60)
        self.ok("session.stop_requested", "maps", session("lead"))
        (note,) = self.at("lead", "aside")
        self.assertLess(len(note["text"]), reducer.STOPPED_RUNS_CHARS + 600)
        self.assertIn(f"hub run {rids[-1]} ended", note["text"])   # the latest in full
        self.assertNotIn(f"hub run {rids[0]} ended", note["text"])
        self.assertTrue(all(rid in note["text"] for rid in rids))   # the earlier ones by their run: none goes unnamed
        self.assertIn(f"and earlier: {rids[0]}, ", note["text"])
        self.assertEqual(len(self.at("lead")), 1)

    def test_the_list_of_earlier_runs_has_a_ceiling_too(self):
        real = reducer.STOPPED_RUNS_CHARS
        reducer.STOPPED_RUNS_CHARS = 150   # one outcome in full, a few runs by name
        try:
            self.ok("turn.started", "maps", {})
            rids = self.runs(40)
            self.ok("session.stop_requested", "maps", session("lead"))
        finally:
            reducer.STOPPED_RUNS_CHARS = real
        (note,) = self.at("lead", "aside")
        self.assertLess(len(note["text"]), 2 * 150 + 300)
        self.assertIn("and earlier: …, ", note["text"])
        self.assertNotIn(f" {rids[0]},", note["text"])
        self.assertIn(f"hub run {rids[-1]} ended", note["text"])

    def test_a_launch_error_with_a_line_break_keeps_its_log_path(self):
        # review: the note took each outcome up to its first line break, and a launch error can hold one
        self.ok("turn.started", "maps", {})
        self.ok("run.requested", "maps", {"command": "python3 render.py", "cwd": "/home/x/repo",
                                          "until_at": T0 + self.seq + 3600, **session("maps")})
        rid = f"run{self.seq}"
        self.ok("session.compacting", "maps", {"on": True})
        self.ok("core.run_ended", rid, {"code": None, "reason": "not_started", "error": "unit failed\nsee the log",
                                        "log": f"/home/x/runs/{rid}/out.log"})
        self.ok("session.stop_requested", "maps", session("lead"))
        (note,) = self.at("lead", "aside")
        self.assertIn(f"/home/x/runs/{rid}/out.log", note["text"])
        self.assertIn("unit failed see the log", note["text"])   # one line of the list
        self.assertTrue(any(mark[2] == "core.hubrun.ended" for mark in note.get("l10n") or ()))

    def test_an_outcome_an_earlier_core_forwarded_keeps_its_run_in_the_note(self):
        # review: an outcome an earlier core moved on with a head before it; its raiser, an executor too, is stopped
        self.st["sessions"]["lead"].update(role="executor", raised_by="tiles")
        self.ok("turn.started", "maps", {})
        (rid,) = self.runs(1)
        (msg,) = self.at("maps", "queued")
        reducer.coretext.prepend(msg, "(This was for executor maps-0 — it was stopped.)\n")
        msg["session"] = "lead"
        self.ok("session.stop_requested", "lead", session("tiles"))
        (note,) = self.at("tiles", "aside")
        self.assertIn(f"hub run {rid} ended: exit 0", note["text"])
        self.assertIn(f"/home/x/runs/{rid}/out.log", note["text"])

    def test_letters_of_sessions_and_people_go_on_one_by_one_as_before(self):
        self.ok("turn.started", "maps", {})
        self.runs(2)
        self.ok("turn.started", "lead", {})
        self.ok("message.received", None, {"to": "maps", "text": "the pairs 3 and 7 look swapped", **session("tiles")})
        self.ok("message.received", None, {"to": "maps", "text": "and keep the old seed", **OWNER})
        self.ok("session.stop_requested", "maps", session("lead"))
        (note,) = self.at("lead", "aside")
        self.assertIn("hub run", note["text"])
        letters = sorted(self.at("lead", "queued"), key=lambda m: m["created"])
        self.assertEqual(len(letters), 2)
        for m, words in zip(letters, ("swapped", "old seed")):
            self.assertTrue(m["text"].startswith("(This was for executor maps — it was stopped.)\n"))
            self.assertIn(words, m["text"])
        self.assertEqual(letters[0]["origin"], " from tiles")
        self.assertTrue(letters[1].get("from_owner"))

    def test_an_outcome_already_in_the_turn_is_withdrawn_as_before(self):
        # the outcome inserted into the turn and not read yet dies with the process (test_codex_run_outcome)
        self.ok("turn.started", "maps", {})
        self.ok("run.requested", "maps", {"command": "python3 render.py", "cwd": "/home/x/repo",
                                          "until_at": T0 + self.seq + 3600, **session("maps")})
        rid = f"run{self.seq}"
        self.ok("core.run_started", rid, {"how": "unit", "unit": f"hub-run-x-{rid}"})
        self.ok("core.run_ended", rid, {"code": 0, "reason": "exit"})
        self.ok("session.stop_requested", "maps", session("lead"))
        self.assertEqual(self.at("lead"), [])

    def test_no_live_raiser_the_hub_gets_the_note(self):
        self.ok("session.requested", "hub", {"session_id": "s-hub", "cwd": "/w", "kind": "hub", **OWNER})
        self.ok("session.started", "hub", {"session_id": "s-hub"})
        self.ok("turn.started", "maps", {})
        self.runs(2)
        self.st["sessions"]["lead"]["state"] = "removed"
        self.ok("session.stop_requested", "maps", OWNER)
        self.assertEqual(len(self.at("hub", "aside")), 1)
        self.assertEqual([m for m in self.at("hub", "queued") if "hub run" in str(m["text"])], [])


if __name__ == "__main__":
    unittest.main()
