"""A turn without a marker (Claude Code woke the session itself: a background helper finished) continues what the
session worked on last, not its old delegation (an agent worked on one session's message, and the result of the
background turn went to another one — as a reply to a long-past delegation)."""
import tests  # noqa: F401 — keep the machine's settings out
import unittest

from core import delegations, reducer

OWNER = {"channel": "web", "owner": True}
HUB = {"channel": "session", "owner": False, "sender": "hub"}
# the line the task held for its agent goes out before the reply (_bg_hold: no held line is lost)
HELD = "waiting for the agent\n\n"


class Followup(unittest.TestCase):
    def setUp(self):
        self.st, self.seq = reducer.empty(), 0
        for n, kind in (("hub", "hub"), ("fe", None), ("seo", None), ("sso", None)):
            self.ev("session.requested", n, cwd="/w", session_id=f"s-{n}", kind=kind, **OWNER)
            self.ev("session.started", n)
        self.ev("delegation.created", None, session="fe", for_session="seo", context="T-1", **HUB)
        self.did = f"d{self.seq}"
        self.turn(f"m{self.seq}", "done")
        self.assertEqual(self.st["delegations"][self.did]["state"], "replied")

    def ev(self, type, entity=None, **data):
        self.seq += 1
        self.st, _, why = reducer.reduce(self.st, {"seq": self.seq, "ts": 100 + self.seq, "type": type,
                                                   "entity": entity, "data": data})
        return why

    def turn(self, marker, text):
        self.ev("turn.started", "fe", marker=marker)
        self.ev("turn.result", "fe", text=text)
        self.ev("turn.stopped", "fe")

    def to_seo(self):
        return [m for m in self.st["messages"].values() if m["session"] == "seo"]

    def to_sso(self):
        return [m for m in self.st["messages"].values() if m["session"] == "sso"]

    @staticmethod
    def said(m):
        """The result a message carries, without the core's line on closing the task that a task's reply ends with."""
        return m["text"].removesuffix("\n\n" + delegations.CLOSE_IT.format(id=m.get("task")))

    def test_background_turn_right_after_the_task_continues_it(self):
        self.turn(None, "and also: checked prod")
        self.assertEqual(len(self.to_seo()), 2)

    def test_background_turn_after_other_work_is_not_the_old_task(self):
        self.ev("message.received", None, to="fe", text="sort out the authorization", channel="session", owner=False,
                sender="sso")
        self.turn(f"m{self.seq}", "started six analysts")
        self.turn(None, "the group is sorted out, waiting for the other five")
        self.assertEqual(len(self.to_seo()), 1)          # only the first reply for T-1
        self.assertEqual(self.st["delegations"][self.did].get("reply"), "done")

    def woke(self, tid, text):
        """Claude Code wakes the session itself: its background task tid ended (the hook's head of that turn)."""
        self.ev("turn.started", "fe", marker=None, prompt_head=f"<task-notification>\n<task-id>{tid}</task-id>\n"
                                                                 "<tool-use-id>toolu_1</tool-use-id>")
        self.ev("turn.result", "fe", text=text)
        self.ev("turn.stopped", "fe")

    def letter(self, text, bg=None):
        """A neighbour's letter and fe's turn on it; bg: a background agent that turn starts."""
        self.ev("message.received", None, to="fe", text=text, channel="session", owner=False, sender="sso")
        self.ev("turn.started", "fe", marker=f"m{self.seq}")
        if bg:
            self.ev("session.background", "fe", id=bg, kind="agent", title="look into it")
        self.ev("turn.result", "fe", text="on it" if bg else "fine, thanks")
        self.ev("turn.stopped", "fe")

    def test_background_of_a_task_answers_it_after_other_work(self):
        # a task's turn starts a background agent and ends "waiting for the agent"; a neighbour's letter comes and fe
        # answers it; then the agent ends and Claude Code wakes fe with no label. That turn is the task's: its result
        # reaches whoever set it (before, the letter erased last_task, and the result reached nobody)
        d2 = self.task_waits_for_its_agent()
        self.letter("how is it going?")
        base, sso = len(self.to_seo()), len(self.to_sso())
        self.woke("a1", "verified: T-2 works")
        got = self.to_seo()[base:]
        self.assertEqual([(m["task"], self.said(m)) for m in got], [(d2, HELD + "verified: T-2 works")])
        self.assertEqual(self.st["delegations"][d2]["reply"], HELD + "verified: T-2 works")
        self.assertEqual(len(self.to_sso()), sso)        # not to the neighbour whose letter came between

    def task_waits_for_its_agent(self):
        """Task T-2 for fe from seo: its turn starts background agent a1 and ends waiting for it."""
        self.ev("delegation.created", None, session="fe", for_session="seo", context="T-2", **HUB)
        did = f"d{self.seq}"
        self.ev("turn.started", "fe", marker=f"m{self.seq}")
        self.ev("session.background", "fe", id="a1", kind="agent", title="verify T-2")
        self.ev("turn.result", "fe", text="waiting for the agent")
        self.ev("turn.stopped", "fe")
        return did

    def ends_mid_turn(self, text, result, **how):
        """A letter (how: who wrote it) and fe's turn on it; agent a1 ends in the middle of that turn (Claude Code puts
        its notification into the running turn). A neighbour who wrote asks and waits for the answer."""
        self.ev("message.received", None, to="fe", text=text, **how)
        mid = f"m{self.seq}"
        if how.get("sender"):
            self.ev("session.waiting", how["sender"], text="answer fe", channel="session", sender=how["sender"])
        self.ev("turn.started", "fe", marker=mid)
        self.ev("turn.started", "fe", marker=None, prompt_head="<task-notification>\n<task-id>a1</task-id>\n")
        self.ev("turn.result", "fe", text=result)
        self.ev("turn.stopped", "fe")
        return mid

    def test_background_of_a_task_ending_mid_turn_on_a_letter_answers_both(self):
        # the agent ends while fe answers a neighbour who waits (often a letter about that very agent): the turn is
        # still the letter's, so the neighbour gets the answer as before, and the task gets the result too
        d2 = self.task_waits_for_its_agent()
        base, sso = len(self.to_seo()), len(self.to_sso())
        result = "the stage uses port 8443; verified: T-2 works"
        mid = self.ends_mid_turn("which port does the stage use?", result, channel="session", owner=False, sender="sso")
        self.assertEqual([(m["task"], self.said(m)) for m in self.to_seo()[base:]], [(d2, HELD + result)])
        got = self.to_sso()[sso:]
        self.assertEqual([(m.get("relay"), self.said(m)) for m in got], [(True, result)])
        self.assertIn(mid, got[0]["origin"])

    def test_background_started_after_a_task_notification_in_its_setters_letter_turn_is_the_tasks(self):
        # the setter wrote about the task ("main moved, rebase"); in that turn the task's agent ended and the session
        # started the task's next wait: that wait's end is the task's turn (the week's journal: the final result of a
        # full run started this way reached nobody)
        d2 = self.task_waits_for_its_agent()
        self.ev("message.received", None, to="fe", text="main moved, rebase and run it again", channel="session",
                owner=False, sender="seo")
        self.ev("turn.started", "fe", marker=f"m{self.seq}")
        self.ev("turn.started", "fe", marker=None, prompt_head="<task-notification>\n<task-id>a1</task-id>\n")
        self.ev("session.background", "fe", id="a2", kind="bash", title="the full run again")
        self.ev("turn.result", "fe", text="rebased; the full run goes again")
        self.ev("turn.stopped", "fe")
        self.assertEqual(self.st["delegations"][d2]["state"], "working")   # interim: it waits for a2
        base = len(self.to_seo())
        self.woke("a2", "the full run is green: T-2 is ready")
        self.assertEqual([(m["task"], self.said(m)) for m in self.to_seo()[base:]],
                         [(d2, HELD + "rebased; the full run goes again\n\nthe full run is green: T-2 is ready")])

    def test_background_started_after_a_task_notification_mid_turn_is_the_letters(self):
        # the turn on a letter took the task's agent result and then started a job: the turn is the letter's, so is the
        # job (it may well be for the letter: a build the neighbour asked for); its wake goes to no task, as before.
        # The task got this turn's result as its reply
        d2 = self.task_waits_for_its_agent()
        self.ev("message.received", None, to="fe", text="build the docs?", channel="session", owner=False,
                sender="sso")
        self.ev("turn.started", "fe", marker=f"m{self.seq}")
        self.ev("turn.started", "fe", marker=None, prompt_head="<task-notification>\n<task-id>a1</task-id>\n")
        self.ev("session.background", "fe", id="a2", kind="bash", title="build the docs")
        self.ev("turn.result", "fe", text="verified: T-2 works; building the docs")
        self.ev("turn.stopped", "fe")
        self.assertEqual(self.st["delegations"][d2]["reply"], HELD + "verified: T-2 works; building the docs")
        base = len(self.to_seo())
        self.woke("a2", "the docs are built")
        self.assertEqual(len(self.to_seo()), base)

    def test_background_of_a_task_ending_mid_turn_on_its_assigners_letter_answers_it_once(self):
        # the one who waits is the task's assigner itself: it gets the result once, as the task's reply
        d2 = self.task_waits_for_its_agent()
        base = len(self.to_seo())
        self.ends_mid_turn("how is T-2 going?", "verified: T-2 works, nothing to fix", channel="session", owner=False,
                           sender="seo")
        self.assertEqual([(m["task"], m.get("relay")) for m in self.to_seo()[base:]], [(d2, None)])

    def test_background_of_a_task_ending_mid_turn_on_the_owners_words_answers_both(self):
        # the owner's words: the turn stays his (he reads its result, as before), and the task's assigner gets the
        # result as the task's reply instead of nothing
        d2 = self.task_waits_for_its_agent()
        base = len(self.to_seo())
        self.ends_mid_turn("what are you doing now?", "verified: T-2 works", **OWNER)
        self.assertEqual([(m["task"], self.said(m)) for m in self.to_seo()[base:]], [(d2, HELD + "verified: T-2 works")])
        fe = self.st["sessions"]["fe"]
        self.assertEqual(fe.get("owner_out"), self.seq - 1)   # the result is new output for the owner
        self.assertNotEqual((fe.get("merged") or {}).get("seq"), self.seq - 1)   # not folded into the assigner's

    def test_background_of_a_letter_is_not_the_old_task(self):
        # the background started in a turn on a neighbour's letter is that letter's work: its wake turn goes to no old
        # task, while the task's own background still runs (the rule as before)
        self.task_waits_for_its_agent()
        self.letter("sort out the authorization", bg="b2")
        self.letter("and the logs too", bg="b3")
        base = len(self.to_seo())
        self.woke("b2", "the authorization is sorted out")
        self.woke("b3", "the logs are clean")
        self.assertEqual(len(self.to_seo()), base)

    def test_a_task_background_wake_does_not_pin_the_task_for_later_wakes(self):
        # the task's own wake attaches only its turn: the wake of a letter's background after it goes to no task
        self.task_waits_for_its_agent()
        self.letter("sort out the authorization", bg="b2")
        base = len(self.to_seo())
        self.woke("b2", "the authorization is sorted out")
        self.woke("a1", "verified: T-2 works")
        self.assertEqual(len(self.to_seo()), base + 1)
        self.letter("and the logs too", bg="b3")
        self.woke("b3", "the logs are clean")
        self.assertEqual(len(self.to_seo()), base + 1)

    def task_waits_for_two(self):
        """Task T-2 for fe from seo: its turn starts agents a0 and a1 and ends waiting for them."""
        self.ev("delegation.created", None, session="fe", for_session="seo", context="T-2", **HUB)
        did = f"d{self.seq}"
        self.ev("turn.started", "fe", marker=f"m{self.seq}")
        self.ev("session.background", "fe", id="a0", kind="agent", title="verify T-2 on the stage")
        self.ev("session.background", "fe", id="a1", kind="agent", title="verify T-2 locally")
        self.ev("turn.result", "fe", text="waiting for the agents")
        self.ev("turn.stopped", "fe")
        return did

    def test_a_setter_who_waits_gets_its_answer_while_the_result_stays_interim(self):
        # one of the task's two agents ends mid-turn on its setter's own letter: the task still waits for the other
        # (the result is interim), so the setter gets the answer to its letter as a relay, not nothing
        d2 = self.task_waits_for_two()
        base = len(self.to_seo())
        self.ends_mid_turn("is T-2 verified locally?", "locally yes; the stage check still runs", channel="session",
                           owner=False, sender="seo")
        self.assertEqual([(m.get("relay"), m.get("task")) for m in self.to_seo()[base:]], [(True, None)])
        self.assertEqual(self.st["delegations"][d2]["state"], "working")

    def test_an_empty_turn_on_a_letter_does_not_pin_the_task(self):
        # the agent ends mid-turn on a neighbour's letter and that turn ends with no text (it answered by `hub send`):
        # the next letter's turn is that letter's, its waiting sender gets the answer, the task's setter nothing
        self.task_waits_for_its_agent()
        self.ev("message.received", None, to="fe", text="which port?", channel="session", owner=False, sender="sso")
        self.ev("turn.started", "fe", marker=f"m{self.seq}")
        self.ev("turn.started", "fe", marker=None, prompt_head="<task-notification>\n<task-id>a1</task-id>\n")
        self.ev("turn.result", "fe", text="")
        self.ev("turn.stopped", "fe")
        self.assertIsNone(self.st["sessions"]["fe"].get("delegation"))
        base, sso = len(self.to_seo()), len(self.to_sso())
        self.ev("message.received", None, to="fe", text="and the host?", channel="session", owner=False, sender="sso")
        mid = f"m{self.seq}"
        self.ev("session.waiting", "sso", text="answer fe", channel="session", sender="sso")
        self.ev("turn.started", "fe", marker=mid)
        self.ev("turn.result", "fe", text="the host is stage.example")
        self.ev("turn.stopped", "fe")
        self.assertEqual(len(self.to_seo()), base)
        self.assertEqual([m.get("relay") for m in self.to_sso()[sso:]], [True])

    def test_a_held_task_from_a_letters_turn_does_not_take_that_letters_wake(self):
        # a turn on a neighbour's letter starts b2 for it and takes the end of a1; the task still waits for a0 (held).
        # The wake turn on b2's end is the letter's work, not the task's
        d2 = self.task_waits_for_two()
        self.ev("message.received", None, to="fe", text="sort out the logs", channel="session", owner=False,
                sender="sso")
        self.ev("turn.started", "fe", marker=f"m{self.seq}")
        self.ev("session.background", "fe", id="b2", kind="bash", title="grep the logs")
        self.ev("turn.started", "fe", marker=None, prompt_head="<task-notification>\n<task-id>a1</task-id>\n")
        self.ev("turn.result", "fe", text="looking into the logs; T-2 is verified locally")
        self.ev("turn.stopped", "fe")
        held = "waiting for the agents\n\nlooking into the logs; T-2 is verified locally"
        self.assertEqual(self.st["delegations"][d2]["bg_held"]["reply"], held)
        base = len(self.to_seo())
        self.woke("b2", "the logs are clean")
        self.assertEqual(len(self.to_seo()), base)
        self.assertEqual(self.st["delegations"][d2]["bg_held"]["reply"], held)

    def test_a_notice_glued_before_a_letter_answers_its_task_too(self):
        # Claude Code glued a queued letter after the agent's end notice into one turn (marked, with notice.ended):
        # the turn is the letter's, and the task gets its result too
        d2 = self.task_waits_for_its_agent()
        self.ev("message.received", None, to="fe", text="which port?", channel="session", owner=False, sender="sso")
        mid = f"m{self.seq}"
        self.ev("session.waiting", "sso", text="answer fe", channel="session", sender="sso")
        base, sso = len(self.to_seo()), len(self.to_sso())
        self.ev("turn.started", "fe", marker=mid, notice={"ended": ["a1"]},
                prompt_head=f"<task-notification>\n<task-id>a1</task-id>\n</task-notification>\n[hub:{mid}]")
        self.ev("turn.result", "fe", text="port 8443; verified: T-2 works")
        self.ev("turn.stopped", "fe")
        self.assertEqual([(m["task"], self.said(m)) for m in self.to_seo()[base:]],
                         [(d2, HELD + "port 8443; verified: T-2 works")])
        self.assertEqual([m.get("relay") for m in self.to_sso()[sso:]], [True])

    def test_background_records_go_with_their_background(self):
        # the task of a background lives while it runs or is among the recently ended (bg_gone), no longer
        from core.reducer import BG_GONE
        self.ev("turn.started", "fe", marker=None)
        for i in range(BG_GONE + 5):
            self.ev("session.background", "fe", id=f"a{i}", kind="agent", title="x")
            self.ev("session.background", "fe", id=f"a{i}", done=True)
        self.ev("turn.result", "fe", text="done with all")
        self.ev("turn.stopped", "fe")
        self.assertEqual(list(self.st["sessions"]["fe"]["bg_task"]), [f"a{i}" for i in range(5, BG_GONE + 5)])

    def test_subtask_reply_does_not_stick_the_parent_to_a_later_background_turn(self):
        # on task T-2, fe created a subtask (executor pe, parent=T-2); pe reported — fe's turn on its reply
        # continues T-2 (the result goes to seo). But this must not pin T-2 to fe: the next turn without a marker is about
        # something else (the result of an unrelated session turn went to the owner of another task, because the
        # subtask's reply left last_task = the parent)
        self.ev("session.requested", "pe", cwd="/w", session_id="s-pe", **OWNER)
        self.ev("session.started", "pe")
        self.ev("delegation.created", None, session="fe", for_session="seo", context="T-2", **HUB)
        d2, m2 = f"d{self.seq}", f"m{self.seq}"
        self.ev("turn.started", "fe", marker=m2)                 # fe is busy with T-2 (delegation=d2)
        self.ev("delegation.created", None, session="pe", for_session="fe", context="sub",
                channel="session", owner=False, sender="fe")     # a subtask from fe → parent=d2
        sub, subm = f"d{self.seq}", f"m{self.seq}"
        self.ev("turn.result", "fe", text="set a subtask on T-2")
        self.ev("turn.stopped", "fe")                            # T-2 replied, reply #1 in seo
        self.ev("turn.started", "pe", marker=subm)
        self.ev("turn.result", "pe", text="the subtask is ready")
        reply = f"m{self.seq}x1"                                 # the core forwards the subtask's reply to fe (task = the subtask)
        self.ev("turn.stopped", "pe")
        self.assertEqual(self.st["delegations"][sub]["parent"], d2)
        base = len(self.to_seo())
        self.turn(reply, "continuing on T-2, the subtask reported")   # fe's turn on the subtask's reply → reply #2 in seo
        self.assertEqual(len(self.to_seo()), base + 1)
        self.turn(None, "this is a different matter, the background command finished")  # a turn without a marker — not about T-2
        self.assertEqual(len(self.to_seo()), base + 1)           # no third result went to seo


MONITOR = '<task-notification>\n<task-id>b1</task-id>\n<summary>Monitor event: "pipeline 7: test/build"</summary>'


def result(msg):
    """The executor's result in a "reply to task" to a session, without the core's line on closing the task."""
    return msg["text"].split("\n\n")[0]


class MonitorTurns(unittest.TestCase):
    """An executor watches CI with a Claude Code monitor and ends its turn on every event with "waiting…" — the core
    forwarded each one to the delegating session and the hub (9 in 16 minutes, each waking both). The core holds a
    turn caused by a monitor event: the last one goes out when the events die down (MONITOR_HOLD), or an ordinary
    result replaces it."""

    setUp, ev, turn, to_seo = Followup.setUp, Followup.ev, Followup.turn, Followup.to_seo   # helpers, not tests

    def mon(self, text):
        self.ev("turn.started", "fe", marker=None, prompt_head=MONITOR)
        self.ev("turn.result", "fe", text=text)
        self.ev("turn.stopped", "fe")

    def fire(self, at):
        self.seq += 1
        self.st, _, _ = reducer.reduce(self.st, {"seq": self.seq, "ts": at, "type": "timer.fired",
                                                 "entity": self.did, "data": {}})

    def hub_notes(self):
        return [m for m in self.st["messages"].values() if m["session"] == "hub" and "(continuation)" in m["text"]]

    def test_monitor_turns_go_out_once_with_the_latest_after_quiet(self):
        from core import delegations
        for t in ("waiting for the jobs", "three green, waiting for billing", "all tests are green, waiting for the build"):
            self.mon(t)
        self.assertEqual(len(self.to_seo()), 1)                       # only the first reply for the task
        self.assertEqual(self.hub_notes(), [])
        due = [x for x in reducer.pending_timers(self.st) if x[1] == self.did]
        self.assertEqual(due[0][0], 100 + self.seq - 1 + delegations.MONITOR_HOLD)   # from the result of the last turn
        self.fire(due[0][0] - 1)
        self.assertEqual(len(self.to_seo()), 1)                       # too early — nothing
        self.fire(due[0][0])
        seo = self.to_seo()
        self.assertEqual((len(seo), result(seo[-1])), (2, "all tests are green, waiting for the build"))
        self.assertEqual(self.hub_notes(), [])                        # the continuation goes to the session; the hub does not need it
        self.fire(due[0][0] + 600)
        self.assertEqual(len(self.to_seo()), 2)                       # the same does not go out a second time

    def test_an_ordinary_turn_goes_out_at_once_and_replaces_the_held_one(self):
        self.mon("waiting for the jobs")
        self.turn(None, "the build is ready, MR !5")                        # the background command finished — the result goes at once
        seo = self.to_seo()
        self.assertEqual((len(seo), result(seo[-1])), (2, "the build is ready, MR !5"))
        self.fire(100 + self.seq + 3600)
        self.assertEqual(len(self.to_seo()), 2)

    def test_a_monitor_notice_injected_into_an_ordinary_turn_does_not_hold_its_result(self):
        # review: a monitor event injected in the middle of an ordinary turn made the whole turn a "monitor" one — the result was held
        self.ev("turn.started", "fe", marker=None, prompt_head="<task-notification>build done</task-notification>")
        self.ev("turn.started", "fe", marker=None, prompt_head=MONITOR)
        self.ev("turn.result", "fe", text="the build is ready, MR !7")
        self.ev("turn.stopped", "fe")
        self.assertEqual(result(self.to_seo()[-1]), "the build is ready, MR !7")

    def test_a_released_monitor_result_restarts_the_quiet_count(self):
        # review: a held result went out without answered_at — the quiet period was counted from the old reply
        self.mon("all tests are green, waiting for the build")
        at = self.st["delegations"][self.did]["held"]["ts"]
        self.fire(at + 300)
        self.assertEqual(self.st["delegations"][self.did]["answered_at"], at)

    def test_a_released_monitor_result_within_the_reminder_window_keeps_the_countdown(self):
        # the same rule as for an ordinary result: an answer soon after the core's reminder does not restart the quiet count
        d = self.st["delegations"][self.did]
        mark = d["quiet_mark"]
        self.mon("all tests are green, waiting for the build")
        at = self.st["delegations"][self.did]["held"]["ts"]
        self.st["delegations"][self.did]["open_nudged"] = at - 60
        self.fire(at + 300)
        d = self.st["delegations"][self.did]
        self.assertEqual((d["answered_at"], d["quiet_mark"]), (at, mark))


if __name__ == "__main__":
    unittest.main()
