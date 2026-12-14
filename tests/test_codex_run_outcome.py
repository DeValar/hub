"""The outcome of a `hub run` goes into the Codex turn that started the run while that turn still goes
(core/reducer._run_into_turn). A Codex turn runs for hours and the session reads its run's log itself: queued, the
outcomes waited for the end of the turn and then took a turn each ("already taken into account"). Only when the
insertion changes nothing of how the turn routes; everything else keeps the queue, as before. The cases at the end are
the routes an earlier, wider attempt (the whole Codex queue into the turn) broke."""
import tests  # noqa: F401 — keep this machine's settings out
import unittest

from core import reducer

T0 = 1_000_000.0
OWNER = {"channel": "cli", "owner": True}
# what turn.started recomputes from what a turn reads (core/reducer.py, the turn.started branch)
ROUTING = ("turn_root", "turn_sched", "turn_owner", "turn_his", "turn_service", "turn_worded", "turn_bus_owner",
           "owner_chain", "turn_seq", "monitor_turn", "also_tasks", "turn_also")


def session(name):
    return {"channel": "session", "owner": False, "sender": name}


class RunOutcomeIntoTurn(unittest.TestCase):
    def setUp(self):
        self.st, self.seq, self.acts = reducer.empty(), 0, []
        for name in ("maps", "lead"):
            self.ok("session.requested", name, {"session_id": f"s-{name}", "cwd": "/w", **OWNER})
            self.ok("session.started", name, {"session_id": f"s-{name}"})
        self.st["sessions"]["maps"]["engine"] = "codex"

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

    def turn(self, name="maps", marker=None):
        self.ok("turn.started", name, {"marker": marker} if marker else {})
        self.assertEqual(self.st["sessions"][name]["state"], "busy")

    def start(self, name="maps"):
        self.ok("run.requested", name, {"command": "python3 evals/run.py", "cwd": "/home/x/repo",
                                        "until_at": T0 + self.seq + 3600, **session(name)})
        rid = f"run{self.seq}"
        self.ok("core.run_started", rid, {"how": "unit", "unit": f"hub-run-x-{rid}"})
        return rid

    def end(self, rid, name="maps"):
        self.ok("core.run_ended", rid, {"code": 0, "reason": "exit", "tail": "ok\n"})
        (msg,) = [m for m in self.st["messages"].values() if m["session"] == name and f"hub run {rid} " in str(m["text"])]
        return msg

    def typed(self, mid):
        return [a for a in self.acts if a.get("do") == "type" and a.get("message") == mid]

    def inserted(self, msg):
        return msg["state"] == "delivered" and bool(msg.get("injected")) and len(self.typed(msg["id"])) == 1

    def queued(self, msg):
        return msg["state"] == "queued" and not msg.get("injected") and self.typed(msg["id"]) == []

    # --- the main path ------------------------------------------------------------------------------------------------

    def test_an_outcome_within_its_codex_turn_goes_into_it(self):
        self.turn()
        msg = self.end(self.start())
        self.assertTrue(self.inserted(msg))
        self.assertIn("came in the middle of your turn", self.typed(msg["id"])[0]["text"])
        self.ok("turn.stopped", "maps", {})
        self.assertEqual([m["id"] for m in self.st["messages"].values() if m["state"] in ("queued", "typing")], [])

    def test_many_outcomes_of_a_long_turn_leave_no_queue(self):
        # the owner's screen 13.12: 26 outcomes queued at one Codex session while its turn went on for hours
        self.turn()
        msgs = [self.end(self.start()) for _ in range(5)]
        self.assertTrue(all(self.inserted(m) for m in msgs))

    def test_codex_reporting_the_insertion_changes_nothing_of_the_turn(self):
        self.st["delegations"]["d7"] = {"id": "d7", "session": "maps", "state": "working", "message": "m0"}
        self.st["sessions"]["maps"]["delegation"] = "d7"
        self.ok("message.received", None, {"to": "maps", "text": "render the 24 pairs", **OWNER})
        head = f"m{self.seq}"
        self.turn(marker=head)
        self.st["sessions"]["maps"]["delegation"] = "d7"
        self.st["delegations"]["d7"]["root"] = head   # the task the owner's message set: its chain is his message
        before = {k: self.st["sessions"]["maps"].get(k) for k in ROUTING}
        msg = self.end(self.start())
        self.assertTrue(self.inserted(msg))
        self.ok("turn.started", "maps", {"marker": msg["id"]})   # Codex reports the input it took mid-turn
        sess = self.st["sessions"]["maps"]
        self.assertEqual({k: sess.get(k) for k in ROUTING}, before)
        self.assertEqual((sess["turn_head"], sess["delegation"]), (head, "d7"))
        self.assertNotIn("inserted_unread", sess)

    def owner_turn(self):
        """An owner's message starts the turn: its chain begins there."""
        self.ok("message.received", None, {"to": "maps", "text": "render the 24 pairs", **OWNER})
        head = f"m{self.seq}"
        self.turn(marker=head)
        return head

    def owner_now(self):
        """The owner's `--now` message inserted into the running turn (not read yet)."""
        self.ok("message.received", None, {"to": "maps", "text": "and the eyes too", "now": True, **OWNER})
        mid = f"m{self.seq}"
        self.assertTrue(self.st["messages"][mid].get("injected"))
        return mid

    def test_an_owner_insertion_read_mid_turn_moved_the_chain(self):
        # critic: the outcome keeps re = the turn's head (m3) while turn_root moved to the inserted owner message (m5);
        # reading the outcome would move it back to m3
        self.owner_turn()
        now = self.owner_now()
        self.ok("turn.started", "maps", {"marker": now})
        self.assertEqual(self.st["sessions"]["maps"]["turn_root"], now)
        msg = self.end(self.start())
        self.assertTrue(self.queued(msg))
        self.assertEqual(self.st["sessions"]["maps"]["turn_root"], now)

    def test_not_behind_an_insertion_codex_has_not_read_yet(self):
        # critic: an unread insertion of another chain is read first and moves the chain; the outcome read next would
        # move it back within the same turn
        head = self.owner_turn()
        rid = self.start()
        now = self.owner_now()
        msg = self.end(rid)
        self.assertTrue(self.queued(msg))
        self.ok("turn.started", "maps", {"marker": now})
        self.assertEqual(self.st["sessions"]["maps"]["turn_root"], now)
        self.assertNotEqual(now, head)

    def test_an_fyi_that_rode_with_a_read_insertion_does_not_hold_the_outcomes(self):
        # the week's replay: a hub's FYI rode with a letter inserted mid-turn; Codex reports the carrier, never the rider,
        # so the rider stayed "unread" for the rest of a turn of hours and kept every outcome of it in the queue (38)
        self.owner_turn()
        reducer.new_message(self.st, "m900", "maps", "the pace is fine, no more disk reports", T0 + self.seq, fyi=True)
        self.ok("message.received", None, {"to": "maps", "text": "accepted 43/250", **session("lead")})
        letter = f"m{self.seq}"
        self.ok("message.inject", letter, {"channel": "cli", "owner": True})   # the watchdog: needed now
        self.assertIn("m900", self.st["sessions"]["maps"]["inserted_unread"])
        self.ok("turn.started", "maps", {"marker": letter})
        self.assertEqual(self.st["sessions"]["maps"]["inserted_unread"], ["m900"])
        self.assertTrue(self.inserted(self.end(self.start())))

    def test_behind_an_unread_outcome_of_its_own_turn(self):
        self.owner_turn()
        first, second = self.start(), self.start()
        a = self.end(first)
        b = self.end(second)
        self.assertTrue(self.inserted(a) and self.inserted(b))

    def test_an_unread_outcome_comes_back_to_the_queue_when_the_process_goes(self):
        # critic: the process crashed before Codex took the insertion — it is not lost, it waits as without it
        self.owner_turn()
        taken, lost = self.end(self.start()), self.end(self.start())
        self.ok("turn.started", "maps", {"marker": taken["id"]})
        self.ok("session.exited", "maps", {"code": 1})
        got = {mid: self.st["messages"][mid] for mid in (taken["id"], lost["id"])}
        self.assertEqual(got[taken["id"]]["state"], "delivered")
        self.assertEqual((got[lost["id"]]["state"], got[lost["id"]].get("injected")), ("queued", None))

    def test_an_outcome_the_ended_turn_did_not_read_comes_back_when_the_process_goes(self):
        # review: the turn ended before Codex took it (inserted_unread is cleared then), the process went after
        self.owner_turn()
        msg = self.end(self.start())
        self.ok("turn.stopped", "maps", {})
        self.ok("session.exited", "maps", {"code": 0})
        got = self.st["messages"][msg["id"]]
        self.assertEqual((got["state"], got.get("injected")), ("queued", None))
        self.assertNotIn("run_unread", self.st["sessions"]["maps"])

    def test_a_new_thread_by_clear_brings_an_unread_outcome_back(self):
        # review round 2: /clear starts a new Codex thread, the old one's input is gone
        self.owner_turn()
        msg = self.end(self.start())
        self.ok("turn.stopped", "maps", {})
        self.ok("session.started", "maps", {"session_id": "s-maps-2", "source": "clear"})
        got = self.st["messages"][msg["id"]]
        self.assertEqual((got["state"], got.get("injected")), ("typing", None))   # free: typed into the new thread

    def test_clear_keeps_the_mark_of_an_unread_stdin_line(self):
        # review round 2: the outcomes' return on /clear must not take away "a line may still be unread" (_batch)
        self.st["sessions"]["maps"]["engine"] = "claude"
        self.turn()
        self.ok("message.received", None, {"to": "maps", "text": "and the eyes too", "now": True, **OWNER})
        mid = f"m{self.seq}"
        self.assertIn(mid, self.st["sessions"]["maps"]["inserted_unread"])
        self.ok("session.started", "maps", {"session_id": "s-maps-2", "source": "clear"})
        self.assertTrue(self.st["sessions"]["maps"].get("stdin_unread"))

    def test_a_new_turn_without_a_stop_lets_the_next_outcome_in(self):
        # review round 2: the two unread lists stay in step when a new turn ends the wait mid-busy
        self.owner_turn()
        self.end(self.start())
        self.ok("message.received", None, {"to": "lead", "text": "x", **OWNER})
        reducer.new_message(self.st, "m801", "maps", "a letter that starts a turn", T0 + self.seq, frm=None)
        self.st["messages"]["m801"]["state"] = "typing"
        self.ok("turn.started", "maps", {"marker": "m801"})   # fresh: not inserted, no Stop between
        self.assertNotIn("run_unread", self.st["sessions"]["maps"])
        self.assertTrue(self.inserted(self.end(self.start())))

    def test_the_wait_for_reading_ends_with_the_next_turn(self):
        # review round 2: a mark Codex never reported would bring a stale notice back days later. Codex reads a steer
        # within its turn, and one refused at the turn's end starts the next turn itself: a new turn on something else
        # means it is gone either way
        self.owner_turn()
        msg = self.end(self.start())
        self.ok("turn.stopped", "maps", {})
        self.ok("message.received", None, {"to": "maps", "text": "next thing", **OWNER})
        self.turn(marker=f"m{self.seq}")
        self.assertNotIn("run_unread", self.st["sessions"]["maps"])
        self.ok("turn.stopped", "maps", {})
        self.ok("session.exited", "maps", {"code": 0})
        self.assertEqual(self.st["messages"][msg["id"]]["state"], "delivered")

    def test_another_sessions_turn_naming_the_mark_does_not_count_as_reading(self):
        # review round 2: the mark of another session's message can show up in a turn's also
        self.owner_turn()
        msg = self.end(self.start())
        self.ok("turn.started", "lead", {"marker": msg["id"]})
        self.assertEqual(self.st["sessions"]["maps"]["run_unread"], [msg["id"]])
        self.ok("session.exited", "maps", {"code": 1})
        self.assertEqual(self.st["messages"][msg["id"]]["state"], "queued")

    def test_a_stopped_executor_withdraws_an_outcome_its_ended_turn_did_not_read(self):
        self.st["sessions"]["maps"].update(role="executor", raised_by="lead")
        self.turn()
        msg = self.end(self.start())
        self.ok("turn.stopped", "maps", {})
        self.ok("session.stop_requested", "maps", session("lead"))
        self.ok("session.exited", "maps", {"code": 0})
        self.assertEqual(self.st["messages"][msg["id"]]["state"], "failed")
        self.assertEqual([m["id"] for m in self.st["messages"].values()
                          if m["session"] == "lead" and "hub run" in str(m["text"])], [])

    def test_a_read_outcome_does_not_come_back(self):
        self.owner_turn()
        msg = self.end(self.start())
        self.ok("turn.started", "maps", {"marker": msg["id"]})
        self.ok("turn.stopped", "maps", {})
        self.ok("session.exited", "maps", {"code": 0})
        self.assertEqual(self.st["messages"][msg["id"]]["state"], "delivered")

    def test_a_schedule_firings_turn_stays_one_after_reading_the_outcome(self):
        # review: reading the outcome moved turn_marker to it; on a hub without mini-hubs (no turn_sched) a recurring
        # job's turn became the owner's live word, and its cards stopped waiting for working hours
        from core import owner
        self.ok("message.received", None, {"to": "lead", "text": "check the renders every night", **OWNER})
        word = f"m{self.seq}"
        reducer.new_message(self.st, "m800", "maps", "the nightly check", T0 + self.seq, root=word, via_schedule=True)
        self.turn(marker="m800")
        self.assertFalse(owner.live_word(self.st, "maps", T0 + self.seq))
        msg = self.end(self.start())
        self.assertTrue(self.inserted(msg))
        self.ok("turn.started", "maps", {"marker": msg["id"]})
        self.assertEqual(self.st["sessions"]["maps"]["turn_marker"], "m800")
        self.assertFalse(owner.live_word(self.st, "maps", T0 + self.seq))

    def test_not_into_a_schedule_firings_turn(self):
        # critic: reading the outcome recomputes turn_sched from it; a job's turn would become the owner's live one
        self.owner_turn()
        self.st["sessions"]["maps"]["turn_sched"] = True
        self.assertTrue(self.queued(self.end(self.start())))

    def test_not_into_a_turn_on_hand_in_notes(self):
        self.owner_turn()
        self.st["sessions"]["maps"]["turn_service"] = True
        self.assertTrue(self.queued(self.end(self.start())))

    # --- what keeps the queue -----------------------------------------------------------------------------------------

    def test_a_claude_session_keeps_the_queue(self):
        self.st["sessions"]["maps"]["engine"] = "claude"
        self.turn()
        self.assertTrue(self.queued(self.end(self.start())))

    def test_a_turn_still_on_claude_after_a_switch_to_codex_keeps_the_queue(self):
        self.st["sessions"]["maps"]["engine_switch"] = {"from": "claude", "to": "codex"}
        self.turn()
        self.assertTrue(self.queued(self.end(self.start())))

    def test_a_turn_still_on_codex_after_a_switch_to_claude_takes_it(self):
        self.st["sessions"]["maps"].update(engine="claude", engine_switch={"from": "codex", "to": "claude"})
        self.turn()
        self.assertTrue(self.inserted(self.end(self.start())))

    def test_an_outcome_of_an_earlier_turn_waits_for_the_end_of_this_one(self):
        # defect 2 of the wider attempt: an outcome about another matter was folded into the turn going now
        self.turn()
        rid = self.start()
        self.ok("turn.stopped", "maps", {})
        self.turn()
        self.assertTrue(self.queued(self.end(rid)))

    def test_an_outcome_after_its_turn_ended_starts_a_turn_as_before(self):
        self.turn()
        rid = self.start()
        self.ok("turn.stopped", "maps", {})
        msg = self.end(rid)
        self.assertFalse(msg.get("injected"))
        self.assertIn(msg["state"], ("queued", "typing"))

    def test_a_run_started_by_a_free_session_keeps_the_queue(self):
        # no turn recorded for the run (an older core's run, or a run started outside a turn)
        rid = self.start()
        self.turn()
        self.assertTrue(self.queued(self.end(rid)))

    def test_while_the_turn_asks_the_owner(self):
        self.turn()
        rid = self.start()
        self.st["sessions"]["maps"]["state"] = "dialog"
        self.assertTrue(self.queued(self.end(rid)))

    def test_not_while_the_conversation_is_compacted(self):
        self.turn()
        rid = self.start()
        self.st["sessions"]["maps"]["compacting"] = T0 + self.seq
        self.assertTrue(self.queued(self.end(rid)))

    def test_an_outcome_held_by_a_compaction_goes_in_when_it_ends(self):
        # the journal 13-14.12: a Codex executor compacted every ~20 min for ~3 min inside turns of ~10 h; an outcome
        # that ended meanwhile stayed queued until the turn's end (a turn each then, or on to the raiser at a stop)
        for end in (("session.compacting", {"on": False}), ("session.compacted", {})):
            self.turn()
            rid = self.start()
            self.ok("session.compacting", "maps", {"on": True})
            msg = self.end(rid)
            self.assertTrue(self.queued(msg), end)
            self.ok(end[0], "maps", end[1])
            msg = self.st["messages"][msg["id"]]
            self.assertTrue(self.inserted(msg), end)
            self.assertIn("came in the middle of your turn", self.typed(msg["id"])[0]["text"])
            self.assertEqual(self.st["sessions"]["maps"]["run_unread"], [msg["id"]])
            self.ok("turn.stopped", "maps", {})

    def two_in_then_a_new_turn_on_the_first(self):
        """Two outcomes held by a compaction go in together; the turn ends before Codex takes them, and its host starts
        the next turn with the first and steers the second into it (hosts/codex.py _flush)."""
        self.turn()
        a, b = self.start(), self.start()
        self.ok("session.compacting", "maps", {"on": True})
        first, second = self.end(a), self.end(b)
        self.ok("session.compacted", "maps", {})
        self.assertEqual(self.st["sessions"]["maps"]["run_unread"], [first["id"], second["id"]])
        self.ok("turn.stopped", "maps", {})
        self.ok("turn.started", "maps", {"marker": first["id"]})
        return first["id"], second["id"]

    def test_a_new_turn_on_one_of_the_unread_outcomes_keeps_the_others_unread(self):
        # critic: the fresh turn on the first cleared the mark of the second, so a stop could not withdraw it nor a
        # crash bring it back
        first, second = self.two_in_then_a_new_turn_on_the_first()
        self.assertEqual(self.st["sessions"]["maps"]["run_unread"], [second])
        self.ok("turn.started", "maps", {"marker": second})   # Codex reports the steer
        self.assertNotIn("run_unread", self.st["sessions"]["maps"])
        self.assertEqual(self.st["sessions"]["maps"]["turn_head"], first)

    def test_a_crash_after_the_new_turn_brings_the_unread_one_back(self):
        first, second = self.two_in_then_a_new_turn_on_the_first()
        self.ok("session.exited", "maps", {"code": 1})
        got = {m: self.st["messages"][m]["state"] for m in (first, second)}
        self.assertEqual(got, {first: "delivered", second: "queued"})

    def test_a_stop_after_the_new_turn_withdraws_the_unread_one(self):
        self.st["sessions"]["maps"].update(role="executor", raised_by="lead")
        first, second = self.two_in_then_a_new_turn_on_the_first()
        self.ok("session.stop_requested", "maps", session("lead"))
        got = {m: self.st["messages"][m]["state"] for m in (first, second)}
        self.assertEqual(got, {first: "delivered", second: "failed"})

    def test_after_a_compaction_only_this_turns_outcomes_go_in(self):
        # one of an earlier turn, or one whose chain the turn left meanwhile, waits for the end of this turn, as before
        self.turn()
        self.st["sessions"]["maps"]["turn_root"] = "m1"
        rid = self.start()
        self.ok("session.compacting", "maps", {"on": True})
        msg = self.end(rid)
        self.st["sessions"]["maps"]["turn_root"] = "m2"
        self.ok("session.compacted", "maps", {})
        self.assertTrue(self.queued(self.st["messages"][msg["id"]]))

    def test_a_compaction_that_ends_in_a_free_session_types_the_outcome_as_before(self):
        self.turn()
        rid = self.start()
        self.ok("session.compacting", "maps", {"on": True})
        msg = self.end(rid)
        self.ok("turn.stopped", "maps", {})
        self.assertEqual(self.typed(msg["id"]), [])
        self.ok("session.compacted", "maps", {})
        msg = self.st["messages"][msg["id"]]
        self.assertEqual(msg["state"], "typing")   # the queue types it (_pump): a turn of its own, not an insertion
        self.assertFalse(msg.get("injected"))

    def test_not_in_a_dark_wake(self):
        self.turn()
        rid = self.start()
        self.st["dark"] = T0 + self.seq
        self.assertTrue(self.queued(self.end(rid)))

    def test_not_while_it_is_held_for_the_hub(self):
        self.turn()
        rid = self.start()
        real = reducer.inject_refused
        reducer.inject_refused = lambda st, msg: reducer.HELD_BY_HUB
        try:
            self.assertTrue(self.queued(self.end(rid)))
        finally:
            reducer.inject_refused = real

    # --- the routes the wider attempt broke ---------------------------------------------------------------------------

    def test_the_turns_chain_moved_since_the_run_started(self):
        # defect 1: a letter of another chain inserted mid-turn had moved turn_root; an outcome of the run's chain does
        # not move it back mid-turn — it waits and starts a turn of its own chain
        self.turn()
        self.st["sessions"]["maps"]["turn_root"] = "m1"
        rid = self.start()
        self.st["sessions"]["maps"]["turn_root"] = "m2"
        self.assertTrue(self.queued(self.end(rid)))
        self.assertEqual(self.st["sessions"]["maps"]["turn_root"], "m2")

    def test_the_turns_task_changed_since_the_run_started(self):
        # defect 2: a result about another task does not go into this turn
        for d in ("d7", "d8"):
            self.st["delegations"][d] = {"id": d, "session": "maps", "state": "working", "message": "m0"}
        self.st["sessions"]["maps"]["delegation"] = "d7"
        self.turn()
        rid = self.start()
        self.st["sessions"]["maps"]["delegation"] = "d8"
        msg = self.end(rid)
        self.assertEqual(msg.get("for_delegation"), "d7")
        self.assertTrue(self.queued(msg))

    def test_the_runs_task_closed_and_the_turn_took_another(self):
        # critic: the outcome of a closed task carries no for_delegation; the run's own task is what is compared
        for d in ("d7", "d8"):
            self.st["delegations"][d] = {"id": d, "session": "maps", "state": "working", "message": "m0"}
        self.st["sessions"]["maps"]["delegation"] = "d7"
        self.turn()
        rid = self.start()
        self.st["delegations"]["d7"]["state"] = "done"
        self.st["sessions"]["maps"]["delegation"] = "d8"
        msg = self.end(rid)
        self.assertNotIn("for_delegation", msg)
        self.assertTrue(self.queued(msg))

    def test_an_executor_stopped_before_reading_it_sends_nothing_to_its_raiser(self):
        # defect 3: the insertions a stopped executor did not read went back to the queue and on to its raiser
        self.st["sessions"]["maps"].update(role="executor", raised_by="lead")
        self.turn()
        msg = self.end(self.start())
        self.assertTrue(self.inserted(msg))
        self.ok("session.stop_requested", "maps", session("lead"))
        self.assertEqual(self.st["messages"][msg["id"]]["state"], "failed")
        self.assertEqual([m["id"] for m in self.st["messages"].values()
                          if m["session"] == "lead" and "hub run" in str(m["text"])], [])

    def test_an_fyi_does_not_ride_with_an_outcome(self):
        # defect 4: an FYI that rode with an insertion was lost when the insertion went back; here none rides
        self.turn()
        rid = self.start()
        reducer.new_message(self.st, "m900", "maps", "task 12 went to review, nothing to do", T0 + self.seq, fyi=True)
        self.assertEqual(self.st["messages"]["m900"]["state"], "aside")
        msg = self.end(rid)
        self.assertTrue(self.inserted(msg))
        fyi = self.st["messages"]["m900"]
        self.assertEqual((fyi["state"], fyi.get("with")), ("aside", None))
        self.assertNotIn("nothing to do", self.typed(msg["id"])[0]["text"])

    def test_not_into_a_hand_in(self):
        # defect 5: the turn that hands over (closing) gets nothing inserted
        for closing in ("handoff", "ready"):
            self.st["sessions"]["maps"]["closing"] = "none"
            self.turn()
            rid = self.start()
            self.st["sessions"]["maps"]["closing"] = closing
            self.assertTrue(self.queued(self.end(rid)), closing)
            self.st["sessions"]["maps"]["closing"] = "none"
            self.ok("turn.stopped", "maps", {})

    def test_not_the_hub(self):
        # defect 7: the hub's turns route by the message they are on (the liaison runs no hub run: refused to it)
        self.ok("session.requested", "hub", {"session_id": "s-hub", "cwd": "/w", "kind": "hub", **OWNER})
        self.ok("session.started", "hub", {"session_id": "s-hub"})
        self.st["sessions"]["hub"]["engine"] = "codex"
        self.turn("hub")
        self.assertTrue(self.queued(self.end(self.start("hub"), "hub")))

    def test_a_late_insertion_codex_starts_a_new_turn_with_keeps_the_runs_chain(self):
        # defect 9: the turn ended as the outcome went in; Codex's host starts a new turn on it — of the run's chain
        self.turn()
        self.st["sessions"]["maps"]["turn_root"] = "m1"
        msg = self.end(self.start())
        self.assertTrue(self.inserted(msg))
        self.ok("turn.stopped", "maps", {})
        self.ok("turn.started", "maps", {"marker": msg["id"]})
        sess = self.st["sessions"]["maps"]
        self.assertEqual((sess["turn_root"], sess["turn_head"]), ("m1", msg["id"]))


if __name__ == "__main__":
    unittest.main()
