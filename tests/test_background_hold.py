"""A turn result while the session's own background still runs is interim (journal 02.12).

An executor started a background wait for a neighbour's files and ended its turn with "layout ready, waiting for the
files". The core took that line for the reply: the task went REPLIED, the mini-hub that raised it was woken with "reply
to the task", its quiet "—" then closed its own task (no executor was left working), and both had to be woken by hand
when the wait finished. Claude Code wakes the session itself when its background ends, and that turn has the result.

Now: while the session's background is open, the first result of its task is interim (in the task's record, no reply,
nobody is woken). The result of the turn after the background ended is the reply. A background that never ends (a
stand, a server left for a reviewer) releases the held result as the reply after BG_HOLD; an explicit done closes the
task as before. A result with no background replies at once, as always."""
import tests  # noqa: F401 — do not see the machine's settings
import unittest

from core import delegations, journal
from tests.test_minihub import OWNER, Delegating, by

WAIT = {"id": "bw1", "kind": "bash", "title": "wait for the five photos"}


class Waiting(Delegating):
    """Helpers: an executor of a mini-hub's task (no tests — subclasses do not inherit them)."""

    def setUp(self):
        super().setUp()
        self.minihub()
        self.did, mid = self.task()                       # docs set notes a task
        self.turn("notes", mid, "handed it to notes-ci", runs=["notes-ci"])
        self.start("notes-ci")
        (self.sub,) = [d for d in self.st["delegations"].values() if d["session"] == "notes-ci"]

    def executor_waits(self, text="layout ready, waiting for the photos"):
        self.ev("turn.started", "notes-ci", marker=self.sub["message"])
        self.ev("session.background", "notes-ci", **WAIT)
        self.ev("turn.result", "notes-ci", text=text)
        res = self.seq
        self.ev("turn.stopped", "notes-ci")
        return res

    def background_ends(self, text="five photos in, upscaled: /x/out"):
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]})
        self.ev("turn.result", "notes-ci", text=text)
        res = self.seq
        self.ev("turn.stopped", "notes-ci")
        return res


class Held(Waiting):
    def test_a_result_with_background_open_is_interim(self):
        since = self.seq
        res = self.executor_waits()
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual(sub["state"], "working")
        self.assertIsNone(sub.get("replied_seq"))
        self.assertEqual(sub["passed_seq"], res)          # interim: not in "Done", not in Telegram
        self.assertEqual(self.to("notes", since), [])     # the mini-hub is not woken with a "reply"
        # the mini-hub's own task stays in work: its executor still works on it
        self.assertEqual(self.st["delegations"][self.did]["state"], "working")

    def test_the_turn_after_the_background_ends_is_the_reply(self):
        self.executor_waits()
        since = self.seq
        res = self.background_ends()
        sub = self.st["delegations"][self.sub["id"]]
        # the held line goes out before it (Kept)
        self.assertEqual((sub["state"], sub["replied_seq"], sub["reply"]),
                         ("replied", res, "layout ready, waiting for the photos\n\nfive photos in, upscaled: /x/out"))
        self.assertNotIn("bg_held", sub)
        self.assertEqual(len(self.to("notes", since)), 1)   # one "reply to the task" to the mini-hub

    def test_the_lead_does_not_close_its_task_on_a_dash_meanwhile(self):
        # the journal's second step: the lead's turn ends with "—" while its executor waits for its background (the
        # old core woke it with "reply to the task"; with no such message, any turn of the lead)
        since = self.seq
        self.executor_waits()
        woke = self.to("notes", since)
        self.ev("turn.started", "notes", marker=woke[0]["id"] if woke else None)
        self.ev("turn.result", "notes", text="—")
        self.ev("turn.stopped", "notes")
        self.assertEqual(self.st["delegations"][self.did]["state"], "working")

    def test_still_open_after_the_wake_turn_stays_interim(self):
        self.executor_waits()
        self.ev("turn.started", "notes-ci", marker=None)   # a monitor line, the wait goes on
        self.ev("turn.result", "notes-ci", text="two of five so far")
        self.ev("turn.stopped", "notes-ci")
        self.assertEqual(self.st["delegations"][self.sub["id"]]["state"], "working")
        res = self.background_ends()
        self.assertEqual(self.st["delegations"][self.sub["id"]]["replied_seq"], res)

    def test_a_background_that_never_ends_releases_the_held_result(self):
        # a stand left up for a reviewer: the hand-in reaches the assigner after BG_HOLD, not never
        res = self.executor_waits("stand on :8801 is up, done: /x/report.md")
        held = self.st["delegations"][self.sub["id"]]["bg_held"]
        self.assertEqual(held["seq"], res)
        due = [at for at, did, _ in delegations.pending(self.st) if did == self.sub["id"]]
        self.assertIn(held["ts"] + delegations.BG_HOLD, due)
        since = self.seq
        self.ev("timer.fired", self.sub["id"], ts=held["ts"] + delegations.BG_HOLD, src="core", channel="core")
        sub = self.st["delegations"][self.sub["id"]]
        # the reply is the timer's (the owner's page and Telegram show it at that event)
        self.assertEqual((sub["state"], sub["replied_seq"], sub["reply"]),
                         ("replied", self.seq, "stand on :8801 is up, done: /x/report.md"))
        self.assertEqual(len(self.to("notes", since)), 1)

    def test_an_explicit_done_closes_it(self):
        self.executor_waits()
        self.ev("delegation.done", self.sub["id"], channel="session", owner=False, sender="notes")
        self.assertEqual(self.st["delegations"][self.sub["id"]]["state"], "done")
        self.assertNotIn("bg_held", self.st["delegations"][self.sub["id"]])
        self.assertFalse([d for d, at in [(x[1], x[0]) for x in delegations.pending(self.st)] if d == self.sub["id"]])

    def test_a_rework_after_done_does_not_send_the_old_held_line(self):
        # closed while held, then its raiser woke the sleeping executor to rework it: the old "waiting for the photos"
        # must not go out as the rework's reply on the next tick
        self.executor_waits()
        self.ev("delegation.done", self.sub["id"], channel="session", owner=False, sender="notes")
        self.background_ends("photos in")
        self.st["sessions"]["notes-ci"]["state"] = "retired"   # it handed in and fell asleep
        t = 1000 + self.seq + 4 * 3600
        self.ev("message.received", None, to="notes-ci", text="one more: crop them", about=self.sub["id"], ts=t,
                wake=True, **by("notes"))
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual(sub["state"], "working")
        self.assertNotIn("bg_held", sub)
        self.assertFalse([at for at, did, _ in delegations.pending(self.st, t) if did == self.sub["id"] and at <= t])

    def test_the_timer_during_the_wake_turn_leaves_the_reply_to_that_turn(self):
        # the background ends just before BG_HOLD and the wake turn is running when the timer fires: the stale "waiting"
        # line must not become the reply (the lead's "—" would then close its own task, the incident itself)
        self.executor_waits()
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        self.ev("session.background", "notes-ci", tasks=[], ts=t0 + delegations.BG_HOLD - 60)
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]}, ts=t0 + delegations.BG_HOLD - 50)
        since = self.seq
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.assertEqual(self.st["delegations"][self.sub["id"]]["state"], "working")
        self.assertEqual(self.to("notes", since), [])
        self.ev("turn.result", "notes-ci", text="five photos in", ts=t0 + delegations.BG_HOLD + 60)
        res = self.seq
        self.ev("turn.stopped", "notes-ci", ts=t0 + delegations.BG_HOLD + 61)
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["state"], sub["replied_seq"], sub["reply"]), ("replied", res, "layout ready, waiting for the photos\n\nfive photos in"))

    def test_the_wake_turn_finds_its_task_after_another_message(self):
        # it answered a neighbour's plain question while its wait ran: the wake turn is still the task's
        self.executor_waits()
        self.ev("message.received", None, to="notes-ci", text="which folder?", **by("api-x"))
        (m,) = [x for x in self.to("notes-ci") if x["text"] == "which folder?"]
        self.ev("turn.started", "notes-ci", marker=m["id"])
        self.ev("turn.result", "notes-ci", text="/x/out")
        self.ev("turn.stopped", "notes-ci")
        res = self.background_ends()
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["state"], sub["replied_seq"]), ("replied", res))

    def test_a_neighbour_who_waits_still_gets_its_answer_when_the_wait_ends_mid_turn(self):
        # the wait ends while it answers a neighbour who waits for the answer: the turn stays the letter's (the
        # neighbour gets the result, as for any letter), and the task gets it too, as its reply
        self.executor_waits()
        self.ev("message.received", None, to="notes-ci", text="which folder?", **by("api-x"))
        (m,) = [x for x in self.to("notes-ci") if x["text"] == "which folder?"]
        self.ev("session.waiting", "api-x", text="answer from notes-ci", **by("api-x"))
        self.ev("turn.started", "notes-ci", marker=m["id"])
        since = self.seq
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]})
        self.ev("turn.result", "notes-ci", text="the folder is /x/out; the five photos are in it, upscaled")
        res = self.seq
        self.ev("turn.stopped", "notes-ci")
        self.assertEqual([x.get("relay") for x in self.to("api-x", since)], [True])
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["state"], sub["replied_seq"]), ("replied", res))
        self.assertEqual(len(self.to("notes", since)), 1)

    def test_a_question_asked_in_a_turn_on_the_setters_letter_continues_the_task(self):
        # the setter writes about the task; in that turn the wait ends and the executor asks a neighbour for a review
        # (`hub send`): the turn on the neighbour's answer continues the task, its result reaches the setter
        self.executor_waits()
        self.ev("message.received", None, to="notes-ci", text="any news on the photos?", **by("notes"))
        (m,) = [x for x in self.to("notes-ci") if x["text"] == "any news on the photos?"]
        self.ev("turn.started", "notes-ci", marker=m["id"])
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]})
        self.ev("message.received", None, to="api-x", text="review the upscaled photos in /x/out?", **by("notes-ci"))
        self.ev("turn.result", "notes-ci", text="photos in; asked api-x for a review")
        self.ev("turn.stopped", "notes-ci")
        self.ev("message.received", None, to="notes-ci", text="reviewed: two need a crop", **by("api-x"))
        (a,) = [x for x in self.to("notes-ci") if x["text"] == "reviewed: two need a crop"]
        since = self.seq
        self.ev("turn.started", "notes-ci", marker=a["id"])
        self.ev("turn.result", "notes-ci", text="cropped the two: all five ready in /x/out")
        res = self.seq
        self.ev("turn.stopped", "notes-ci")
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["replied_seq"], sub["reply"]), (res, "cropped the two: all five ready in /x/out"))
        self.assertEqual(len(self.to("notes", since)), 1)

    def test_the_hold_running_out_in_a_turn_on_a_letter_is_not_lost(self):
        # the wait ends mid-turn on a neighbour's letter and BG_HOLD runs out during that turn, which then ends with no
        # text: the held line still goes out as the reply (the letter's turn is not the task's, its result may be none)
        self.executor_waits()
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        self.ev("message.received", None, to="notes-ci", text="which folder?", ts=t0 + 1, **by("api-x"))
        (m,) = [x for x in self.to("notes-ci") if x["text"] == "which folder?"]
        self.ev("turn.started", "notes-ci", marker=m["id"], ts=t0 + 2)
        self.ev("session.background", "notes-ci", tasks=[], ts=t0 + delegations.BG_HOLD - 10)
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]}, ts=t0 + delegations.BG_HOLD - 9)
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.ev("turn.result", "notes-ci", text="", ts=t0 + delegations.BG_HOLD + 5)
        self.ev("turn.stopped", "notes-ci", ts=t0 + delegations.BG_HOLD + 6)
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["state"], sub["reply"]), ("replied", "layout ready, waiting for the photos"))

    def test_the_wake_after_the_hold_ran_out_still_reaches_the_assigner(self):
        # the wait ran longer than BG_HOLD: the held line went out as the reply. Then it answered a neighbour, and the
        # wait ended: that turn's result is the task's next reply (before, it reached nobody: last_task was gone)
        self.executor_waits()
        t = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"] + delegations.BG_HOLD
        self.ev("timer.fired", self.sub["id"], ts=t, src="core", channel="core")
        self.assertEqual(self.st["delegations"][self.sub["id"]]["state"], "replied")
        self.ev("message.received", None, to="notes-ci", text="which folder?", ts=t + 1, **by("api-x"))
        (m,) = [x for x in self.to("notes-ci") if x["text"] == "which folder?"]
        self.ev("turn.started", "notes-ci", marker=m["id"], ts=t + 2)
        self.ev("turn.result", "notes-ci", text="/x/out", ts=t + 3)
        self.ev("turn.stopped", "notes-ci", ts=t + 4)
        since = self.seq
        self.ev("session.background", "notes-ci", tasks=[], ts=t + 600)
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]}, ts=t + 601)
        self.ev("turn.result", "notes-ci", text="five photos in, upscaled: /x/out", ts=t + 602)
        res = self.seq
        self.ev("turn.stopped", "notes-ci", ts=t + 603)
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["replied_seq"], sub["reply"]), (res, "five photos in, upscaled: /x/out"))
        self.assertEqual(len(self.to("notes", since)), 1)

    def test_another_background_ending_does_not_take_the_held_task(self):
        # it answered a neighbour and started a background for that: the end of that one is not this task's turn
        self.executor_waits()
        self.ev("message.received", None, to="notes-ci", text="build the docs?", **by("api-x"))
        (m,) = [x for x in self.to("notes-ci") if x["text"] == "build the docs?"]
        self.ev("turn.started", "notes-ci", marker=m["id"])
        self.ev("session.background", "notes-ci", id="docs1", kind="bash", title="build the docs")
        self.ev("turn.result", "notes-ci", text="building")
        self.ev("turn.stopped", "notes-ci")
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["docs1"]})
        self.assertIsNone(self.st["sessions"]["notes-ci"].get("delegation"))
        self.ev("turn.result", "notes-ci", text="docs built: /x/docs")
        self.ev("turn.stopped", "notes-ci")
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual(sub["bg_held"]["reply"], "layout ready, waiting for the photos")
        self.assertEqual(sub["state"], "working")

    def test_a_job_for_another_message_does_not_hold_the_task(self):
        # after the task was set it built the docs for a neighbour in the background: the task's own result, while
        # that job still runs, is the reply at once
        self.ev("message.received", None, to="notes-ci", text="build the docs?", **by("api-x"))
        (m,) = [x for x in self.to("notes-ci") if x["text"] == "build the docs?"]
        self.ev("turn.started", "notes-ci", marker=m["id"])
        self.ev("session.background", "notes-ci", id="docs1", kind="bash", title="build the docs")
        self.ev("turn.result", "notes-ci", text="building")
        self.ev("turn.stopped", "notes-ci")
        self.assertNotIn("task", self.st["sessions"]["notes-ci"]["background"]["docs1"])
        sub, _ = self.executor_done("notes-ci", "done, MR !1")
        sub = self.st["delegations"][sub["id"]]
        self.assertEqual((sub["state"], sub["reply"]), ("replied", "done, MR !1"))

    def test_a_full_list_marks_a_new_job_with_the_turn_task(self):
        # a host that reports only full lists (Codex): a job new in the list during the task's turn is the task's
        self.ev("turn.started", "notes-ci", marker=self.sub["message"])
        self.ev("session.background", "notes-ci", tasks=[{"id": "bw1", "kind": "bash", "title": "wait"}])
        self.assertEqual(self.st["sessions"]["notes-ci"]["background"]["bw1"]["task"], self.sub["id"])
        self.ev("turn.result", "notes-ci", text="waiting for the photos")
        self.ev("turn.stopped", "notes-ci")
        self.ev("session.background", "notes-ci", tasks=[{"id": "bw1", "kind": "bash", "title": "wait"}])
        self.assertEqual(self.st["sessions"]["notes-ci"]["background"]["bw1"]["task"], self.sub["id"])
        self.assertEqual(self.st["delegations"][self.sub["id"]]["bg_held"]["bg"], ["bw1"])

    def test_no_reminder_races_the_wake_turn(self):
        # the wait ran 25 min; when it ends, the reminder counts from its end, not from the turn that held the result:
        # the wake turn comes seconds later
        self.executor_waits()
        end = 1000 + self.seq + 25 * 60
        self.ev("session.background", "notes-ci", tasks=[], ts=end)
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual(delegations.nudge_at(self.st, sub, now=end), end + delegations.NUDGES[0])

    def test_a_hold_never_ends_in_the_ninety_minute_timeout(self):
        # an interim report restarts the task's 90-minute clock: a hold that crosses it is not "worked too long"
        sub = self.st["delegations"][self.sub["id"]]
        late = sub["since"] + delegations.TIMEOUT_SECONDS - 60
        self.ev("turn.started", "notes-ci", marker=self.sub["message"], ts=late - 10)
        self.ev("session.background", "notes-ci", ts=late - 5, **WAIT)
        self.ev("turn.result", "notes-ci", text="layout ready, waiting for the photos", ts=late)
        self.ev("turn.stopped", "notes-ci", ts=late)
        due = min(at for at, did, _ in delegations.pending(self.st, late) if did == self.sub["id"])
        self.assertEqual(due, late + delegations.BG_HOLD)


class Continued(Waiting):
    """A handed-in task goes on (journal 13.12): the executor's first reply was its plan, the assigner's "yes, do it"
    came as an addition to the task, and the work with its background waits was all in that continuation. Every turn
    there ended with "waiting for the check and the night run, both waits are in the background", and each such line
    went to the assigner as the task's reply and woke it: the hold covered only a task still in work. Now a continuation
    waits for a background it started too; a wait the assigner already knew of at the last reply does not hold."""

    def plan_then_go(self):
        self.executor_done("notes-ci", "the plan: three steps, ok?")
        self.ev("message.received", None, to="notes-ci", text="yes, do it", about=self.sub["id"], **by("notes"))
        (m,) = [x for x in self.to("notes-ci") if x["text"] == "yes, do it"]
        return m

    def continuation_waits(self, marker, text="check started, waiting for it"):
        self.ev("turn.started", "notes-ci", marker=marker)
        self.ev("session.background", "notes-ci", **WAIT)
        self.ev("turn.result", "notes-ci", text=text)
        res = self.seq
        self.ev("turn.stopped", "notes-ci")
        return res

    def test_a_continuation_waiting_for_its_background_is_interim(self):
        m = self.plan_then_go()
        first = self.st["delegations"][self.sub["id"]]["replied_seq"]
        since = self.seq
        res = self.continuation_waits(m["id"])
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["state"], sub["replied_seq"], sub["passed_seq"]), ("replied", first, res))
        self.assertEqual(self.to("notes", since), [])
        end = self.background_ends("check green, MR !2 merged")
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["state"], sub["replied_seq"], sub["reply"]), ("replied", end, "check started, waiting for it\n\ncheck green, MR !2 merged"))
        self.assertNotIn("bg_held", sub)
        self.assertEqual(len(self.to("notes", since)), 1)

    def test_a_continuation_whose_wait_never_ends_releases_its_line(self):
        m = self.plan_then_go()
        self.continuation_waits(m["id"], "stand on :8801 is up for the review")
        held = self.st["delegations"][self.sub["id"]]["bg_held"]
        self.assertIn(held["ts"] + delegations.BG_HOLD,
                      [at for at, did, _ in delegations.pending(self.st) if did == self.sub["id"]])
        since = self.seq
        self.ev("timer.fired", self.sub["id"], ts=held["ts"] + delegations.BG_HOLD, src="core", channel="core")
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["state"], sub["replied_seq"], sub["reply"]),
                         ("replied", self.seq, "stand on :8801 is up for the review"))
        self.assertEqual(len(self.to("notes", since)), 1)

    def test_a_wait_known_at_the_last_reply_does_not_hold_the_next_answer(self):
        # the held line went out after BG_HOLD with its wait still running: the assigner's question about the task is
        # answered at once, not held for that wait again
        self.executor_waits()
        t = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"] + delegations.BG_HOLD
        self.ev("timer.fired", self.sub["id"], ts=t, src="core", channel="core")
        self.ev("message.received", None, to="notes-ci", text="which folder?", about=self.sub["id"], ts=t + 1,
                **by("notes"))
        (m,) = [x for x in self.to("notes-ci") if x["text"] == "which folder?"]
        since = self.seq
        self.ev("turn.started", "notes-ci", marker=m["id"], ts=t + 2)
        self.ev("turn.result", "notes-ci", text="/x/out, the photos are still on their way", ts=t + 3)
        res = self.seq
        self.ev("turn.stopped", "notes-ci", ts=t + 4)
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["replied_seq"], sub.get("bg_held")), (res, None))
        self.assertEqual(len(self.to("notes", since)), 1)


REPORT = "full report: 40 folders checked, 12 to drop, list in /x/report.html"


class Kept(Waiting):
    """A held line is not lost behind the reply (journal 14.12): an executor held its full report for a background, and
    the turn on that background's end said only "the report above stands, the task is done". The reply went out with
    that line alone: the report reached the assigner never, it was found only in the journal. Now the reply carries
    every held line in order, then the turn's own text; a "waiting…" too much beats a report lost."""

    def test_the_held_report_goes_out_with_the_short_final_line(self):
        self.executor_waits(REPORT)
        since = self.seq
        res = self.background_ends("the report above stands, the task is done")
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["state"], sub["replied_seq"]), ("replied", res))
        self.assertEqual(sub["reply"], REPORT + "\n\n" + "the report above stands, the task is done")
        (m,) = self.to("notes", since)
        self.assertIn(REPORT, m["text"])
        self.assertIn("the report above stands", m["text"])

    def test_every_held_line_goes_out_in_order_once(self):
        # two interim results (the wake turn started a second wait), then the last turn repeats the report: it goes once
        self.executor_waits("layout ready, waiting for the photos")
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]})
        self.ev("session.background", "notes-ci", **dict(WAIT, id="bw2"))
        self.ev("turn.result", "notes-ci", text=REPORT)
        self.ev("turn.stopped", "notes-ci")
        self.assertEqual(self.st["delegations"][self.sub["id"]]["state"], "working")
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw2"]})
        self.ev("turn.result", "notes-ci", text=REPORT)
        self.ev("turn.stopped", "notes-ci")
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["state"], sub["reply"]), ("replied", "layout ready, waiting for the photos\n\n" + REPORT))

    def test_a_dash_after_the_held_report_is_the_report(self):
        self.executor_waits(REPORT)
        self.background_ends("—")
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["state"], sub["reply"]), ("replied", REPORT))

    def test_the_hold_running_out_in_the_wake_turn_that_says_nothing_is_not_lost(self):
        # the timer fires during the wake turn (that turn's result is the reply), and the turn ends with no text: the
        # held report still goes out, BG_HOLD after the timer (before, the timer dropped it for that turn's text)
        self.executor_waits(REPORT)
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        self.ev("session.background", "notes-ci", tasks=[], ts=t0 + delegations.BG_HOLD - 60)
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]}, ts=t0 + delegations.BG_HOLD - 50)
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.ev("turn.result", "notes-ci", text="", ts=t0 + delegations.BG_HOLD + 60)
        self.ev("turn.stopped", "notes-ci", ts=t0 + delegations.BG_HOLD + 61)
        self.assertEqual(self.st["delegations"][self.sub["id"]]["state"], "working")
        since = self.seq
        self.ev("timer.fired", self.sub["id"], ts=t0 + 2 * delegations.BG_HOLD, src="core", channel="core")
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["state"], sub["reply"]), ("replied", REPORT))
        self.assertEqual(len(self.to("notes", since)), 1)

    def test_a_continuation_keeps_its_held_report_too(self):
        self.executor_done("notes-ci", "the plan: three steps, ok?")
        self.ev("message.received", None, to="notes-ci", text="yes, do it", about=self.sub["id"], **by("notes"))
        (m,) = [x for x in self.to("notes-ci") if x["text"] == "yes, do it"]
        self.ev("turn.started", "notes-ci", marker=m["id"])
        self.ev("session.background", "notes-ci", **WAIT)
        self.ev("turn.result", "notes-ci", text=REPORT)
        self.ev("turn.stopped", "notes-ci")
        self.background_ends("the report above stands")
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual(sub["reply"], REPORT + "\n\nthe report above stands")


class Earlier(Delegating):
    """Background left from earlier work (a dev server, a watch) is no wait of this task: nothing wakes the session when
    it ends, so its results reply at once, as before."""

    def test_a_server_from_before_the_task_does_not_hold_its_result(self):
        self.minihub()
        did, mid = self.task()
        self.turn("notes", mid, "handed it to notes-ci", runs=["notes-ci"])
        self.start("notes-ci")
        (sub,) = [d for d in self.st["delegations"].values() if d["session"] == "notes-ci"]
        # started by an earlier task of this session, before this one was set
        self.ev("session.background", "notes-ci", id="srv", kind="bash", title="npm run dev", ts=sub["since"] - 60)
        sub, _ = self.executor_done("notes-ci", "done, MR !12")
        sub = self.st["delegations"][sub["id"]]
        self.assertEqual((sub["state"], sub["reply"]), ("replied", "done, MR !12"))
        self.assertNotIn("bg_held", sub)


class NoBackground(Delegating):
    def test_an_ordinary_result_replies_at_once(self):
        self.minihub()
        did, mid = self.task()
        self.turn("notes", mid, "handed it to notes-ci", runs=["notes-ci"])
        self.start("notes-ci")
        since = self.seq
        sub, _ = self.executor_done("notes-ci", "done, MR !1")
        sub = self.st["delegations"][sub["id"]]
        self.assertEqual((sub["state"], sub["reply"]), ("replied", "done, MR !1"))
        self.assertNotIn("bg_held", sub)
        self.assertEqual(len(self.to("notes", since)), 1)

    def test_background_of_an_earlier_turn_ended_before_the_result(self):
        self.minihub()
        did, mid = self.task()
        self.ev("turn.started", "notes", marker=mid)
        self.ev("session.background", "notes", **WAIT)
        self.ev("session.background", "notes", id="bw1", done=True)   # ended mid-turn
        self.ev("turn.result", "notes", text="photos upscaled")
        self.ev("turn.stopped", "notes")
        self.assertEqual(self.st["delegations"][did]["state"], "replied")


class AgentHeld(unittest.TestCase):
    """An agent's long turn on the owner's task ends with "—" while its render runs in the background (journal 09.12).
    The result was held as interim, but the same turn result also sent the agent the core's "Task closed. Reread…"
    (a big turn, REFLECT_TOOLS) and the CLAUDE.md size check, whose "fold it below the cap" turn swallowed the
    background's end: its line "CLAUDE.md folded" went to the owner as the task's reply. While the agent's task waits
    for its background, neither is asked; the turn on the background's end is the task's, then they come."""

    def setUp(self):
        from core import reducer
        self.reducer, self.st, self.seq, self.actions, self.later = reducer, reducer.empty(), 0, [], 0
        self.ev("session.requested", "hub", cwd="/h", session_id="s-hub", kind="hub", channel="cli", owner=True)
        self.ev("session.requested", "maps", cwd="/m", session_id="s-maps", role="agent", about="Maps",
                channel="cli", owner=True)
        self.ev("session.started", "maps")
        self.ev("message.received", None, to="hub", text="animate the logo", channel="web", owner=True)
        word = f"m{self.seq}"
        self.ev("delegation.created", None, session="maps", context="animate the logo", **{"for": word}, **by("hub"))
        self.did = f"d{self.seq}"

    def ev(self, type, entity=None, **data):
        self.seq += 1
        self.st, acts, why = self.reducer.reduce(self.st, {"seq": self.seq, "ts": 1000 + self.seq + self.later,
                                                           "type": type, "entity": entity, "data": data})
        self.actions += acts
        return why

    def test_a_dash_with_the_render_running_asks_neither_lessons_nor_the_size_check(self):
        self.ev("turn.started", "maps", marker=self.st["delegations"][self.did]["message"])
        for _ in range(self.reducer.REFLECT_TOOLS + 5):
            self.ev("turn.tool", "maps", name="Bash")
        self.ev("session.background", "maps", **WAIT)
        since, acts = self.seq, len(self.actions)
        self.ev("turn.result", "maps", text="—")
        self.ev("turn.stopped", "maps")
        d = self.st["delegations"][self.did]
        self.assertEqual(d["state"], "working")
        self.assertIn("bg_held", d)
        reflect = [m for m in self.st["messages"].values() if m["session"] == "maps"
                   and int(m["id"][1:].split("x")[0]) > since and "Reread this piece of work" in m["text"]]
        self.assertEqual(reflect, [])
        self.assertEqual([a for a in self.actions[acts:] if a.get("do") == "profile_check"], [])
        # the render ends: that turn is the task's reply, and only now the lessons and the size check
        self.ev("session.background", "maps", tasks=[])
        self.ev("turn.started", "maps", marker=None, notice={"ended": ["bw1"]})
        since, acts = self.seq, len(self.actions)
        self.ev("turn.result", "maps", text="logo animated: /x/logo.mp4")
        self.ev("turn.stopped", "maps")
        d = self.st["delegations"][self.did]
        self.assertEqual((d["state"], d["reply"]), ("replied", "logo animated: /x/logo.mp4"))
        self.assertEqual(len([a for a in self.actions[acts:] if a.get("do") == "profile_check"]), 1)
        self.assertTrue([m for m in self.st["messages"].values() if m["session"] == "maps"
                         and int(m["id"][1:].split("x")[0]) > since and "Reread this piece of work" in m["text"]])

    def test_a_hold_ended_with_no_turn_still_gets_the_lessons_ask(self):
        """The render's end brings no turn (or an empty one): BG_HOLD releases the held line as the reply. The lessons
        ask owed by the held big turn comes at the end of the agent's next turn, small as it is, once."""
        self.ev("turn.started", "maps", marker=self.st["delegations"][self.did]["message"])
        for _ in range(self.reducer.REFLECT_TOOLS + 5):
            self.ev("turn.tool", "maps", name="Bash")
        self.ev("session.background", "maps", **WAIT)
        self.ev("turn.result", "maps", text="—")
        self.ev("turn.stopped", "maps")
        self.ev("session.background", "maps", tasks=[])
        self.later = delegations.BG_HOLD + 1
        self.ev("timer.fired", self.did)
        self.assertNotIn("bg_held", self.st["delegations"][self.did])
        reflect = lambda since: [m for m in self.st["messages"].values() if m["session"] == "maps"  # noqa: E731
                                 and int(m["id"][1:].split("x")[0]) > since and "Reread this piece of work" in m["text"]]
        self.assertEqual(reflect(0), [])
        for n in (1, 2):
            self.ev("message.received", None, to="maps", text="and the favicon?", channel="web", owner=True)
            since = self.seq
            self.ev("turn.started", "maps", marker=f"m{since}")
            self.ev("turn.result", "maps", text="it is in /x")
            self.ev("turn.stopped", "maps")
            self.assertEqual(len(reflect(since)), 1 if n == 1 else 0)


class Sent(Waiting):
    """The wake turn gives the setter the full result itself (`hub send`) and ends with it: the reply after a hold
    carries the held lines in front, so the result is weighed against the turn's own text, not against the joined
    reply — otherwise the core sent the same report a second time (a week of one hub's journal: 5)."""

    def test_a_report_the_executor_sent_itself_goes_once(self):
        self.executor_waits()
        since = self.seq
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]})
        self.ev("message.received", None, to="notes", text=REPORT, **by("notes-ci"))
        self.ev("turn.result", "notes-ci", text=REPORT)
        self.ev("turn.stopped", "notes-ci")
        got = [m["text"] for m in self.to("notes", since)]
        self.assertEqual(sum(REPORT in t for t in got), 1, got)
        # the line held before it is not in its message: it still goes, alone
        self.assertEqual(sum("layout ready, waiting for the photos" in t for t in got), 1, got)
        self.assertEqual(self.st["delegations"][self.sub["id"]]["state"], "replied")

    def test_a_held_report_the_executor_sent_itself_goes_once(self):
        self.ev("turn.started", "notes-ci", marker=self.sub["message"])
        self.ev("session.background", "notes-ci", **WAIT)
        self.ev("message.received", None, to="notes", text=REPORT, **by("notes-ci"))
        self.ev("turn.result", "notes-ci", text=REPORT)
        self.ev("turn.stopped", "notes-ci")
        self.background_ends("done")
        got = [m["text"] for m in self.to("notes")]
        self.assertEqual(sum(REPORT in t for t in got), 1, got)

    def test_a_short_last_line_it_sent_itself_still_brings_the_held_report(self):
        self.executor_waits(REPORT)
        since = self.seq
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]})
        self.ev("message.received", None, to="notes", text="the report above stands", **by("notes-ci"))
        self.ev("turn.result", "notes-ci", text="the report above stands")
        self.ev("turn.stopped", "notes-ci")
        got = [m["text"] for m in self.to("notes", since)]
        self.assertEqual(sum(REPORT in t for t in got), 1, got)
        self.assertEqual(sum("the report above stands" in t for t in got), 1, got)

    def test_the_held_report_it_sent_whole_itself_before_a_short_line_goes_once(self):
        self.executor_waits(REPORT)
        since = self.seq
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]})
        self.ev("message.received", None, to="notes", text=REPORT + "\n\nthe report above stands", **by("notes-ci"))
        self.ev("turn.result", "notes-ci", text="the report above stands")
        self.ev("turn.stopped", "notes-ci")
        got = [m["text"] for m in self.to("notes", since)]
        self.assertEqual(sum(REPORT in t for t in got), 1, got)

    def wake_sends(self, sent, said):
        """The wake turn: it sends the setter `sent` itself, then its result is `said`."""
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]})
        self.ev("message.received", None, to="notes", text=sent, **by("notes-ci"))
        self.ev("turn.result", "notes-ci", text=said)
        self.ev("turn.stopped", "notes-ci")

    def test_the_held_report_it_sent_again_itself_goes_once(self):
        # it sends the held report again by hand, then a short line: the report is not sent a third time
        self.executor_waits(REPORT)
        since = self.seq
        self.wake_sends(REPORT, "ok")
        got = [m["text"] for m in self.to("notes", since)]
        self.assertEqual(sum(REPORT in t for t in got), 1, got)

    def test_a_long_message_on_another_matter_does_not_swallow_the_held_report(self):
        # a long question to the setter in the wake turn is not the report: the length of it says nothing of the lines
        # held before the turn
        self.executor_waits(REPORT)
        since = self.seq
        self.wake_sends("which of the two folders do you want the copy in, the old or the new one? " * 3, "ok")
        got = [m["text"] for m in self.to("notes", since)]
        self.assertEqual(sum(REPORT in t for t in got), 1, got)

    def test_every_held_line_given_by_hand_leaves_nothing_to_release(self):
        self.executor_waits(REPORT)
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        self.ev("turn.started", "notes-ci", marker=None)
        self.ev("message.received", None, to="notes", text=REPORT, **by("notes-ci"))
        self.ev("turn.result", "notes-ci", text="—")
        self.ev("turn.stopped", "notes-ci")
        since = self.seq
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.assertEqual([m["text"] for m in self.to("notes", since)], [])
        # handed in all the same: no "worked longer than 90 minutes" later
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual(sub["state"], "replied")
        self.ev("timer.fired", self.sub["id"], ts=t0 + 2 * delegations.TIMEOUT_SECONDS, src="core", channel="core")
        self.assertFalse([m for m in self.to("notes", since) + self.to("hub", since) if "TIMEOUT" in m["text"]])

    def test_a_held_dash_released_by_the_timer_hands_the_task_in(self):
        self.executor_waits("—")
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.assertEqual(self.st["delegations"][self.sub["id"]]["state"], "replied")

    def test_a_release_with_no_turn_on_it_does_not_mute_the_next_answer(self):
        # released while idle; then the setter asks anew and gets the same word: it is a new answer, it goes
        self.executor_waits("passed")
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.ev("session.background", "notes-ci", tasks=[])
        since = self.seq
        self.ev("message.received", None, to="notes-ci", text="did the second check pass too?", **by("notes"))
        self.ev("turn.started", "notes-ci", marker=f"m{self.seq}")
        self.ev("turn.result", "notes-ci", text="passed")
        self.ev("turn.stopped", "notes-ci")
        self.assertEqual([m["text"] for m in self.to("notes", since)], ["passed"])

    def test_a_long_message_on_another_matter_does_not_swallow_the_held_report_it_ends_with(self):
        # the wake turn asks the setter something long and ends with the very report it held: the report goes
        self.executor_waits(REPORT)
        since = self.seq
        self.wake_sends("which of the two folders do you want the copy in, the old or the new one? " * 3, REPORT)
        got = [m["text"] for m in self.to("notes", since)]
        self.assertEqual(sum(REPORT in t for t in got), 1, got)

    def test_the_timer_release_is_not_taken_for_a_message_of_another_turn(self):
        # the release has no turn of its own: what the session sent the setter in its latest turn is another matter
        self.executor_waits("layout ready, waiting for the photos")
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        self.ev("message.received", None, to="notes-ci", text="which folder?", **by("api-x"))
        self.ev("turn.started", "notes-ci", marker=f"m{self.seq}")
        self.ev("message.received", None, to="notes", text="a long note on another matter " * 5, **by("notes-ci"))
        self.ev("turn.result", "notes-ci", text="/x/out")
        self.ev("turn.stopped", "notes-ci")
        since = self.seq
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        got = [m["text"] for m in self.to("notes", since)]
        self.assertEqual(sum("layout ready, waiting for the photos" in t for t in got), 1, got)


class NotDropped(Waiting):
    """Held lines of a handed-in task going on are not dropped on the way (a week of one hub's journal): a core message
    that took the task back to work (continued: a tool came, a wake with --about) and a released monitor line (its own
    hold, MONITOR_HOLD) dropped them, though the setter had never seen them."""

    plan_then_go, continuation_waits = Continued.plan_then_go, Continued.continuation_waits

    def test_a_core_message_on_the_task_keeps_the_held_lines_for_the_next_reply(self):
        m = self.plan_then_go()
        self.continuation_waits(m["id"], "MR !2 open, waiting for its CI")
        since = self.seq
        # a tool refused: the core tells it in words and the task goes on (continued), as a tool connected would
        self.ev("tools.requested", "notes-ci", tool="mail", why="x", **by("notes-ci"))
        self.ev("tools.denied", "notes-ci", tool="mail", reason="not for this task", **by("notes"))
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual(sub["state"], "working")
        self.assertEqual(sub["bg_held"]["lines"], ["MR !2 open, waiting for its CI"])
        self.background_ends("changelog added, CI green, MR !2 merged")
        (m,) = [x for x in self.to("notes", since) if "reply to task" in x.get("origin", "")]
        self.assertIn("MR !2 open, waiting for its CI", m["text"])
        self.assertIn("MR !2 merged", m["text"])

    def test_the_setters_letter_during_a_hold_is_the_tasks_next_step(self):
        # it holds its line for a run; the setter writes "don't wait, restart it"; the run started in that turn ends:
        # its result reaches the setter with what was held (before, the turn on the letter was no task's, the restarted
        # run had no task, and its "passed" reached nobody)
        self.executor_waits("full run started, waiting")
        since = self.seq
        self.ev("message.received", None, to="notes-ci", text="don't wait for it, restart with the fix", **by("notes"))
        self.ev("turn.started", "notes-ci", marker=f"m{self.seq}")
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("session.background", "notes-ci", **dict(WAIT, id="bw2", title="full run again"))
        self.ev("turn.result", "notes-ci", text="restarted with the fix, waiting")
        self.ev("turn.stopped", "notes-ci")
        self.assertEqual([m for m in self.to("notes", since) if "reply to task" in m.get("origin", "")], [])
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw2"]})
        self.ev("turn.result", "notes-ci", text="full run passed, 812 tests")
        self.ev("turn.stopped", "notes-ci")
        (m,) = [x for x in self.to("notes", since) if "reply to task" in x.get("origin", "")]
        self.assertIn("full run started, waiting", m["text"])
        self.assertIn("restarted with the fix, waiting", m["text"])
        self.assertIn("full run passed", m["text"])

    def test_a_released_monitor_line_leaves_the_held_lines_held(self):
        from tests.test_followup import MONITOR
        m = self.plan_then_go()
        self.continuation_waits(m["id"], "check started, waiting for it")
        self.ev("turn.started", "notes-ci", marker=None, prompt_head=MONITOR)
        self.ev("turn.result", "notes-ci", text="pipeline 7: build green")
        self.ev("turn.stopped", "notes-ci")
        held = self.st["delegations"][self.sub["id"]]["held"]
        self.ev("timer.fired", self.sub["id"], ts=held["ts"] + delegations.MONITOR_HOLD, src="core", channel="core")
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual(sub["reply"], "pipeline 7: build green")     # the monitor line went out on its own
        self.assertEqual(sub["bg_held"]["lines"], ["check started, waiting for it"])
        since = self.seq
        self.background_ends("check green, MR !2 merged")
        (m,) = self.to("notes", since)
        self.assertIn("check started, waiting for it", m["text"])


class Clock(Waiting):
    """BG_HOLD counts from the first held result, and again from one that holds for a wait started anew (journal 10.12:
    "waiting for the run", the timer in the turn on its end, "waiting for run #2" — released mid-run, and the next
    "waiting…" went at once: three messages, not one). The held lines are the latest HELD_LINES."""

    def test_a_new_wait_counts_the_hold_from_its_result(self):
        self.executor_waits()
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        self.ev("session.background", "notes-ci", tasks=[], ts=t0 + 1200)
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]}, ts=t0 + 1201)
        self.ev("session.background", "notes-ci", **dict(WAIT, id="bw2"), ts=t0 + 1202)
        self.ev("turn.result", "notes-ci", text="photos in, waiting for run #2", ts=t0 + 1203)
        self.ev("turn.stopped", "notes-ci", ts=t0 + 1204)
        held = self.st["delegations"][self.sub["id"]]["bg_held"]
        self.assertEqual(held["ts"], t0 + 1203)
        self.assertIn(t0 + 1203 + delegations.BG_HOLD,
                      [at for at, did, _ in delegations.pending(self.st, t0 + 1205) if did == self.sub["id"]])
        # the timer of the first hold is no release now
        since = self.seq
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.assertEqual(self.to("notes", since), [])

    def test_waits_one_after_another_hold_no_longer_than_the_ceiling(self):
        # every run ends and the next one starts: each line restarts BG_HOLD, but the setter hears BG_HOLD_MAX after
        # the first line at the latest
        self.executor_waits("run #1 started, waiting")
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        for n, at in ((2, 1500), (3, 3000)):
            self.ev("session.background", "notes-ci", tasks=[], ts=t0 + at)
            self.ev("turn.started", "notes-ci", marker=None, notice={"ended": [f"bw{n - 1}"]}, ts=t0 + at + 1)
            self.ev("session.background", "notes-ci", **dict(WAIT, id=f"bw{n}"), ts=t0 + at + 2)
            self.ev("turn.result", "notes-ci", text=f"run #{n} started, waiting", ts=t0 + at + 3)
            self.ev("turn.stopped", "notes-ci", ts=t0 + at + 4)
        due = [at for at, did, _ in delegations.pending(self.st, t0 + 3010) if did == self.sub["id"]]
        self.assertEqual(min(due), t0 + delegations.BG_HOLD_MAX)
        since = self.seq
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD_MAX, src="core", channel="core")
        (m,) = self.to("notes", since)
        self.assertIn("run #1 started", m["text"])
        self.assertIn("run #3 started", m["text"])

    def test_past_the_ceiling_a_result_is_held_no_more(self):
        # the timer fires in the turn on the wait's end (it moves the timer's clock), and that long turn ends with a new
        # wait an hour after the first line: it goes out now, with the lines held before it
        self.executor_waits("run #1 started, waiting")
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        since = self.seq
        self.ev("session.background", "notes-ci", tasks=[], ts=t0 + 1790)
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]}, ts=t0 + 1795)
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.ev("session.background", "notes-ci", **dict(WAIT, id="bw2"), ts=t0 + 3590)
        self.ev("turn.result", "notes-ci", text="run #2 started, waiting", ts=t0 + delegations.BG_HOLD_MAX)
        self.ev("turn.stopped", "notes-ci", ts=t0 + delegations.BG_HOLD_MAX + 1)
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual((sub["state"], sub.get("bg_held")), ("replied", None))
        (m,) = self.to("notes", since)
        self.assertIn("run #1 started", m["text"])
        self.assertIn("run #2 started", m["text"])

    def test_a_long_turn_on_the_wait_end_does_not_move_the_ceiling(self):
        # the turn on the wait's end runs on and on: timers in it move the clock, not past BG_HOLD_MAX from the first
        # line — then the held lines go mid-turn, and that turn's result follows them
        self.executor_waits(REPORT)
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        self.ev("session.background", "notes-ci", tasks=[], ts=t0 + 1790)
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]}, ts=t0 + 1795)
        since = self.seq
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.assertEqual(self.to("notes", since), [])
        due = [at for at, did, _ in delegations.pending(self.st, t0 + 1801) if did == self.sub["id"]]
        self.assertEqual(min(due), t0 + delegations.BG_HOLD_MAX)
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD_MAX, src="core", channel="core")
        (m,) = self.to("notes", since)
        self.assertIn(REPORT, m["text"])
        since = self.seq
        self.ev("turn.result", "notes-ci", text="all merged", ts=t0 + 5000)
        self.ev("turn.stopped", "notes-ci", ts=t0 + 5001)
        (m,) = self.to("notes", since)
        self.assertEqual(m["text"], "all merged")

    def test_a_long_turn_ending_with_the_report_released_mid_turn_sends_it_once(self):
        self.executor_waits(REPORT)
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        since = self.seq
        self.ev("session.background", "notes-ci", tasks=[], ts=t0 + 1790)
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]}, ts=t0 + 1795)
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD_MAX, src="core", channel="core")
        self.ev("turn.result", "notes-ci", text=REPORT, ts=t0 + 5000)
        self.ev("turn.stopped", "notes-ci", ts=t0 + 5001)
        got = [m["text"] for m in self.to("notes", since)]
        self.assertEqual(sum(REPORT in t for t in got), 1, got)

    def test_a_released_line_the_turn_ends_with_on_a_new_wait_is_not_held_again(self):
        # released mid-turn past the ceiling; the turn starts another wait and ends with the same report: held anew, it
        # went out a second time with the next release
        self.executor_waits(REPORT)
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        since = self.seq
        self.ev("session.background", "notes-ci", tasks=[], ts=t0 + 1790)
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]}, ts=t0 + 1795)
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD_MAX, src="core", channel="core")
        self.ev("session.background", "notes-ci", **dict(WAIT, id="bw2"), ts=t0 + 4000)
        self.ev("turn.result", "notes-ci", text=REPORT, ts=t0 + 5000)
        self.ev("turn.stopped", "notes-ci", ts=t0 + 5001)
        self.assertIsNone(self.st["delegations"][self.sub["id"]].get("bg_held"))
        for n in (1, 2):
            self.ev("timer.fired", self.sub["id"], ts=t0 + 5000 + n * delegations.BG_HOLD_MAX, src="core",
                    channel="core")
        got = [m["text"] for m in self.to("notes", since)]
        self.assertEqual(sum(REPORT in t for t in got), 1, got)

    def test_past_the_ceiling_the_result_lands_as_the_reducer_is_told(self):
        # the reducer asks reply_lands whether the setter gets this result (who tells the owner): past BG_HOLD_MAX it
        # does, held lines and all (_bg_hold holds no more)
        self.executor_waits("run #1 started, waiting")
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        self.ev("session.background", "notes-ci", tasks=[], ts=t0 + 1790)
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]}, ts=t0 + 1795)
        self.ev("session.background", "notes-ci", **dict(WAIT, id="bw2"), ts=t0 + 3590)
        sess, d = self.st["sessions"]["notes-ci"], self.st["delegations"][self.sub["id"]]
        data = {"text": "run #2 started, waiting"}
        self.assertFalse(delegations.reply_lands(sess, d, data, t0 + 3595))
        self.assertTrue(delegations.reply_lands(sess, d, data, t0 + delegations.BG_HOLD_MAX))

    def test_a_hold_from_an_older_core_still_has_its_ceiling(self):
        # a hold recorded before held_at has only ts, which the timers in the wake turn move: the ceiling stays
        self.executor_waits(REPORT)
        held = self.st["delegations"][self.sub["id"]]["bg_held"]
        t0 = held.pop("held_at")
        since = self.seq
        self.ev("session.background", "notes-ci", tasks=[], ts=t0 + 1790)
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]}, ts=t0 + 1795)
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD_MAX, src="core", channel="core")
        (m,) = self.to("notes", since)
        self.assertIn(REPORT, m["text"])

    def test_the_owners_question_keeps_the_held_report(self):
        # the wake turn asks the owner (a permission card): the task waits for him, then its result carries the report
        self.executor_waits(REPORT)
        since = self.seq
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]})
        self.ev("permission.requested", "notes-ci", request_id="r1", tool="Bash", input={"command": "ls /x"})
        sub = self.st["delegations"][self.sub["id"]]
        self.assertEqual(sub["state"], "waiting-owner")
        self.assertEqual(sub["bg_held"]["lines"], [REPORT])
        # no release while he is asked: a timer then neither sends the report nor drops it
        t0, asked = sub["bg_held"]["ts"], self.seq   # (the setter is told of the card: "waits for permission")
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.assertEqual((self.to("notes", asked), sub["bg_held"]["lines"]), ([], [REPORT]))
        self.ev("permission.answered", "notes-ci", request_id="r1", behavior="allow", **OWNER)
        self.ev("turn.result", "notes-ci", text="ok")
        self.ev("turn.stopped", "notes-ci")
        (m,) = [x for x in self.to("notes", since) if "reply to task" in x.get("origin", "")]
        self.assertIn(REPORT, m["text"])
        self.assertIn("ok", m["text"])

    def test_a_wait_still_running_keeps_the_clock(self):
        # a stand left up (bw1) and a test run started next to it: the stand's line still goes BG_HOLD after it
        self.executor_waits("stand on :8801 is up")
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        self.ev("turn.started", "notes-ci", marker=None, ts=t0 + 601)
        self.ev("session.background", "notes-ci", **dict(WAIT, id="bw2"), ts=t0 + 602)
        self.ev("turn.result", "notes-ci", text="tests started, waiting", ts=t0 + 603)
        self.ev("turn.stopped", "notes-ci", ts=t0 + 604)
        held = self.st["delegations"][self.sub["id"]]["bg_held"]
        self.assertEqual((held["bg"], held["ts"]), (["bw1", "bw2"], t0))

    def test_the_held_lines_are_the_first_and_the_latest(self):
        held = None
        for i in range(delegations.HELD_LINES + 3):
            held = delegations._held_lines(held and {"lines": held}, REPORT if i == 0 else f"waiting for run #{i}")
        self.assertEqual(len(held), delegations.HELD_LINES)
        self.assertEqual(held[:3], [REPORT, delegations.HELD_MORE, "waiting for run #5"])
        self.assertEqual(held[-1], f"waiting for run #{delegations.HELD_LINES + 2}")

    def test_a_broken_off_task_keeps_its_held_report(self):
        # the wake turn ends in an error: the task broke off, the report it held still reaches the setter on the timer
        self.executor_waits(REPORT)
        t0 = self.st["delegations"][self.sub["id"]]["bg_held"]["ts"]
        self.ev("session.background", "notes-ci", tasks=[])
        self.ev("turn.started", "notes-ci", marker=None, notice={"ended": ["bw1"]})
        self.ev("turn.result", "notes-ci", text="API Error: overloaded", is_error=True)
        self.ev("turn.stopped", "notes-ci")
        self.assertEqual(self.st["delegations"][self.sub["id"]]["state"], "stopped")
        since = self.seq
        self.ev("timer.fired", self.sub["id"], ts=t0 + delegations.BG_HOLD, src="core", channel="core")
        self.assertTrue([m for m in self.to("notes", since) if REPORT in m["text"]])


class OwnersTask(unittest.TestCase):
    """The owner's task: his page and Telegram show the reply as the core sent it — the lines held before it, then the
    turn's own text — and the held lines the timer released (no turn ended) as his task's reply too. That release, and a
    "—" after a held report, is the task's first real result after a silent "—": REPLIED to the hub."""

    from tests.test_answers_where_asked import AnswersWhereAsked as W
    setUp, tearDown, spooled, msg, ingest = W.setUp, W.tearDown, W.spooled, W.msg, W.ingest
    from_telegram, from_web, session, by, core, texts, delegate = (W.from_telegram, W.from_web, W.session, W.by,
                                                                    W.core, W.texts, W.delegate)
    del W

    def at(self, type, entity, data):
        """An event a second after the previous one: a wait started after the last reply holds (journal times of one
        millisecond would tie them)."""
        if not getattr(self, "t", None):
            self.t = max(e["ts"] for e in journal.read(self.j.path))
        self.t += 1
        return self.j.append(type, entity, data, ts=self.t)

    def held_continuation(self, mid, first="plan: two steps", text="MR !31 open, waiting for its CI"):
        self.session("w")
        did, task = self.delegate(mid)
        self.at("turn.started", "w", {"marker": task})
        self.at("turn.result", "w", {"text": first})
        self.at("turn.stopped", "w", {})
        self.at("turn.started", "w", {"marker": None})
        self.at("session.background", "w", dict(WAIT))
        self.at("turn.result", "w", {"text": text})
        self.at("turn.stopped", "w", {})
        d = self.core()["delegations"][did]
        self.assertEqual((d["state"], d["bg_held"]["lines"]), ("replied", [text]))
        return did, d["bg_held"]["ts"]

    def wake_says(self, text):
        """The turn Claude Code starts when the wait ends."""
        self.at("session.background", "w", {"tasks": []})
        self.at("turn.started", "w", {"marker": None, "notice": {"ended": ["bw1"]}})
        self.at("turn.result", "w", {"text": text})
        self.at("turn.stopped", "w", {})

    def release(self, did, ts):
        return self.j.append("timer.fired", did, {}, ts=ts + delegations.BG_HOLD + 1)

    def replied_to_hub(self, did):
        """REPLIED of the task to the hub past the silent "—" of its first turn."""
        return [m["text"] for m in self.core()["messages"].values()
                if m["text"].startswith(f"REPLIED {did}") and not m["text"].endswith('"—"')]

    def page(self):
        from core import views
        r = views.Reader()
        for e in journal.read(self.j.path):
            r.feed(e)
        return [x["text"] for x in r.timelines.get("hub", []) if x["kind"] == "reply"]

    def test_the_timer_release_reaches_his_telegram_and_his_page(self):
        tg = self.from_telegram("fix the feed", 5)
        did, ts = self.held_continuation(tg)
        self.texts()
        self.fake.calls.clear()
        self.release(did, ts)
        self.assertEqual(self.texts(), [("<b>w</b>, on the task “fix the feed”:\nMR !31 open, waiting for its CI", None)])
        self.assertEqual(self.page(), ["plan: two steps", "MR !31 open, waiting for its CI"])

    def test_a_dash_after_the_held_report_brings_the_report_to_him(self):
        tg = self.from_telegram("fix the feed", 5)
        self.held_continuation(tg, text=REPORT)
        self.texts()
        self.fake.calls.clear()
        self.wake_says("—")
        self.assertEqual(self.texts(), [(f"<b>w</b>, on the task “fix the feed”:\n{REPORT}", None)])
        self.assertEqual(self.page()[-1], REPORT)

    def test_a_release_mid_turn_then_the_same_report_is_one_reply_on_his_page(self):
        # the wake turn runs past the ceiling: the timer sends the report mid-turn, the turn then ends with it
        tg = self.from_telegram("fix the feed", 5)
        did, ts = self.held_continuation(tg, text=REPORT)
        self.at("session.background", "w", {"tasks": []})
        self.at("turn.started", "w", {"marker": None, "notice": {"ended": ["bw1"]}})
        self.j.append("timer.fired", did, {}, ts=ts + delegations.BG_HOLD_MAX)
        self.texts()
        self.t = ts + delegations.BG_HOLD_MAX
        self.at("turn.result", "w", {"text": REPORT})
        self.at("turn.stopped", "w", {})
        self.assertEqual(self.page().count(REPORT), 1, self.page())
        self.assertEqual(self.core()["delegations"][did]["replies"], 2)   # the plan, the report

    def test_a_release_mid_turn_then_the_same_report_on_a_new_wait_is_one_message_in_his_telegram(self):
        tg = self.from_telegram("fix the feed", 5)
        did, ts = self.held_continuation(tg, text=REPORT)
        self.at("session.background", "w", {"tasks": []})
        self.at("turn.started", "w", {"marker": None, "notice": {"ended": ["bw1"]}})
        self.texts()
        self.fake.calls.clear()
        self.j.append("timer.fired", did, {}, ts=ts + delegations.BG_HOLD_MAX)
        self.t = ts + delegations.BG_HOLD_MAX
        self.at("session.background", "w", dict(WAIT, id="bw2"))
        self.at("turn.result", "w", {"text": REPORT})
        self.at("turn.stopped", "w", {})
        got = [t for t, _ in self.texts()]
        self.assertEqual(sum(REPORT in t for t in got), 1, got)
        self.assertEqual(self.page().count(REPORT), 1, self.page())

    def test_a_release_with_nothing_left_is_no_dash_on_his_page(self):
        # the continuation holds only a quiet "—" for its wait: the timer hands the task in, with no reply row "—"
        tg = self.from_telegram("fix the feed", 5)
        self.session("w")
        did, task = self.delegate(tg)
        self.at("turn.started", "w", {"marker": task})
        self.at("turn.result", "w", {"text": "plan: two steps"})
        self.at("turn.stopped", "w", {})
        self.at("turn.started", "w", {"marker": None})
        self.at("session.background", "w", dict(WAIT))
        self.at("turn.result", "w", {"text": "—"})
        self.at("turn.stopped", "w", {})
        d = self.core()["delegations"][did]
        self.assertEqual(d["bg_held"]["lines"], [])
        before = self.page()
        self.release(did, d["bg_held"]["ts"])
        self.assertEqual(self.core()["delegations"][did].get("bg_held"), None)
        self.assertEqual(self.page()[len(before):], [])

    def test_an_archived_release_shows_the_beginning_of_its_reply(self):
        # the record of an archived task keeps the beginning of its reply (trim); a release has no turn's text
        from core import views
        d = {"reply": "MR !31 open, waiting…", "trimmed": True}
        self.assertEqual(views.task_reply_text(d, ""), "MR !31 open, waiting…")
        self.assertEqual(views.task_reply_text(d, "MR !31 open, waiting for its CI"), "MR !31 open, waiting for its CI")

    def test_the_first_real_result_after_a_silent_dash_is_replied_on_the_timer(self):
        web = self.from_web("fix the feed")
        did, ts = self.held_continuation(web, first="—")
        self.assertEqual(self.replied_to_hub(did), [])
        self.release(did, ts)
        (line,) = self.replied_to_hub(did)
        self.assertNotIn("(continuation)", line)

    def test_the_first_real_result_after_a_silent_dash_is_replied_on_a_dash_too(self):
        web = self.from_web("fix the feed")
        did, _ = self.held_continuation(web, first="—", text=REPORT)
        self.wake_says("—")
        (line,) = self.replied_to_hub(did)
        self.assertIn("full report", line)


if __name__ == "__main__":
    unittest.main()
