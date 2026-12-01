"""The registry of cards by number (state "questions", core/questions.py): a card's number in a session's text becomes
its title with a link on the page and in Telegram, so the core keeps, for each card, its session, its title, whether it is
open, answered (with the answer) or closed, and when. It is filled on the same events that open and close a card, a card
gone stale counts as closed, and a closed one is dropped after question_links_days by the events' time, so a replay of
the journal gives the same registry."""
import tests  # noqa: F401 - ignore the machine's settings
import tempfile
import unittest
from unittest import mock

from core import owner, questions, reducer

OWNER = {"channel": "web", "owner": True}
DAY = 24 * 3600
T0 = 10_000
KEPT = 3   # the days a closed card is kept in the tests that do not set their own


def form(text, header=None):
    q = {"question": text, "options": [{"label": "Yes"}, {"label": "No"}]}
    return {"questions": [{**q, **({"header": header} if header else {})}]}


class Fleet(unittest.TestCase):
    """A reducer state with a hub and a session "maps", events fed one by one; question_links_days is ON."""
    ON = 0   # 0 is the default (off)

    def setUp(self):
        self.st, self.seq, self.ts, self.events = reducer.empty(), 0, T0, []
        if self.ON:
            self.settings(question_links_days=self.ON)
        for name, kind in (("hub", "hub"), ("maps", None)):
            self.ev("session.requested", name, cwd=f"/{name}", session_id=f"s-{name}",
                    **({"kind": kind} if kind else {}), **OWNER)
            self.ev("session.started", name)

    def ev(self, type, entity=None, ts=None, **data):
        self.seq += 1
        self.ts = ts or self.ts + 1
        e = {"seq": self.seq, "ts": self.ts, "type": type, "entity": entity, "data": data}
        self.events.append(e)
        self.st, _, why = reducer.reduce(self.st, e)
        return why

    def ask(self, text="Roll out the release?", header="Release", rid=None, ts=None):
        rid = rid or f"r{self.seq}"
        self.ev("turn.started", "maps", ts=ts, marker=None, prompt_head="x")
        self.ev("permission.requested", "maps", request_id=rid, tool="AskUserQuestion", interactive=True,
                input=form(text, header))
        self.ev("turn.result", "maps", text="asked")
        self.ev("turn.stopped", "maps")
        return self.st["sessions"]["maps"]["asks"][-1]["id"], rid

    def reg(self, qid):
        return (self.st.get("questions") or {}).get(qid)

    def settings(self, **data):
        self.ev("owner.settings", None, timezone="UTC", **data)



class Registry(Fleet):
    ON = KEPT

    def test_an_open_card_has_its_session_and_header(self):
        qid, _ = self.ask()
        q = self.reg(qid)
        self.assertEqual((q["session"], q["title"], q["state"]), ("maps", "Release", "open"))
        self.assertGreater(q["asked_ts"], T0)
        self.assertNotIn("closed_ts", q)

    def test_without_a_header_the_title_is_the_start_of_the_question(self):
        qid, _ = self.ask("Merge the branch into main\nand roll it out?", header=None)
        self.assertEqual(self.reg(qid)["title"], "Merge the branch into main")

    def test_a_malformed_question_gives_an_empty_title(self):
        for bad in ({"questions": ["Roll out?"]}, {"questions": {"header": "x"}}, None, {"questions": [{"header": 7}]}):
            self.assertIsInstance(questions.title({"input": bad}), str)
        self.assertEqual(questions.title({"input": {"questions": [{"question": " Long\nmore", "header": " "}]}}), "Long")

    def test_an_answer_with_an_option(self):
        qid, rid = self.ask()
        self.ev("permission.answered", "maps", request_id=rid, behavior="allow",
                answers={"Roll out the release?": "Yes"}, **OWNER)
        q = self.reg(qid)
        self.assertEqual((q["state"], q["answer"], q["closed_ts"]), ("answered", "Yes", self.ts))

    def test_an_answer_in_words(self):
        qid, _ = self.ask()
        self.ev("message.received", None, to="maps", text="yes, after lunch", **OWNER)
        q = self.reg(qid)
        self.assertEqual((q["state"], q["answer"]), ("answered", "yes, after lunch"))

    def test_a_withdrawn_card_is_closed(self):
        qid, _ = self.ask()
        self.ev("question.withdrawn", "maps", id=qid, why="settled", sender="maps", channel="session", owner=False)
        q = self.reg(qid)
        self.assertEqual((q["state"], q["closed_ts"]), ("closed", self.ts))
        self.assertNotIn("answer", q)

    def test_a_dismissed_card_is_closed(self):
        qid, rid = self.ask()
        self.ev("question.dismissed", "maps", request_id=rid, **OWNER)
        self.assertEqual(self.reg(qid)["state"], "closed")

    def test_a_stale_card_is_closed_when_it_went_stale(self):
        qid, _ = self.ask()
        since = self.reg(qid)["asked_ts"]
        self.ev("turn.started", "hub", ts=since + owner.ASK_TTL + 120, marker=None, prompt_head="x")
        q = self.reg(qid)
        self.assertEqual((q["state"], q["closed_ts"]), ("closed", since + owner.ASK_TTL))

    def late(self):
        """A card that went stale and is still in its session; the next events come well after the age limit."""
        qid, rid = self.ask()
        since = self.reg(qid)["asked_ts"]
        self.ev("turn.started", "hub", ts=since + owner.ASK_TTL + 120, marker=None, prompt_head="x")
        self.assertEqual(self.reg(qid)["state"], "closed")
        self.assertTrue(any(a["id"] == qid for a in self.st["sessions"]["maps"]["asks"]))
        return qid, rid

    def test_a_late_answer_with_an_option_makes_the_stale_card_answered(self):
        qid, rid = self.late()
        self.ev("permission.answered", "maps", request_id=rid, behavior="allow", answers={"Roll out the release?": "Yes"}, **OWNER)
        q = self.reg(qid)
        self.assertEqual((q["state"], q["answer"], q["closed_ts"]), ("answered", "Yes", self.ts))
        self.assertEqual(self.st.get("questions_late"), [])

    def test_a_stale_card_that_is_dismissed_later_stays_closed(self):
        qid, rid = self.late()
        self.ev("question.dismissed", "maps", request_id=rid, **OWNER)
        q = self.reg(qid)
        self.assertEqual(q["state"], "closed")
        self.assertNotIn("answer", q)
        self.assertEqual(self.st.get("questions_late"), [])

    def test_a_replay_with_a_late_answer_gives_the_same_registry(self):
        qid, rid = self.late()
        self.ev("permission.answered", "maps", request_id=rid, behavior="allow", answers={"Roll out the release?": "Yes"}, **OWNER)
        st = reducer.empty()
        for e in self.events:
            st, _, _ = reducer.reduce(st, e)
        self.assertEqual(st["questions"], self.st["questions"])
        self.assertEqual(st.get("questions_late"), self.st.get("questions_late"))
        self.assertEqual(st["questions"][qid]["state"], "answered")

    def test_a_card_of_a_stopped_executor_is_closed(self):
        qid, _ = self.ask()
        self.st["sessions"]["maps"]["role"] = "executor"   # only an executor is stopped at once
        self.assertIsNone(self.ev("session.stop_requested", "maps", **OWNER))
        self.assertEqual(self.reg(qid)["state"], "closed")

    def test_a_renamed_session_keeps_its_cards(self):
        a, _ = self.ask("First?", "One")
        self.ev("question.withdrawn", "maps", id=a, why="settled", sender="maps", channel="session", owner=False)
        self.assertIsNone(self.ev("session.renamed", "maps", to="atlas", **OWNER))
        self.assertEqual(self.reg(a)["session"], "atlas")

    def test_a_closed_card_is_dropped_after_the_kept_days(self):
        qid, rid = self.ask()
        self.ev("permission.answered", "maps", request_id=rid, behavior="allow",
                answers={"Roll out the release?": "Yes"}, **OWNER)
        closed = self.ts
        self.ev("turn.started", "hub", ts=closed + KEPT * DAY - 120, marker=None, prompt_head="x")
        self.assertIsNotNone(self.reg(qid))
        self.ev("turn.result", "hub", ts=closed + KEPT * DAY + 120, text="done")
        self.assertIsNone(self.reg(qid))

    def test_an_open_card_is_kept_however_old(self):
        qid, _ = self.ask()
        self.st["sessions"]["maps"]["asks"][-1]["away"] = True   # asked while away: waits for the return, no expiry
        self.ev("turn.started", "hub", ts=self.ts + 10 * DAY, marker=None, prompt_head="x")
        self.assertEqual(self.reg(qid)["state"], "open")

    def test_the_setting_changes_how_long_a_closed_card_is_kept(self):
        self.settings(question_links_days=1)
        self.assertEqual(self.st["owner"]["question_days"], 1)
        qid, rid = self.ask()
        self.ev("question.dismissed", "maps", request_id=rid, **OWNER)
        self.ev("turn.started", "hub", ts=self.ts + DAY + 120, marker=None, prompt_head="x")
        self.assertIsNone(self.reg(qid))

    def test_a_replay_gives_the_same_registry(self):
        a, ra = self.ask("First?", "One")
        b, _ = self.ask("Second?", "Two")
        self.ev("permission.answered", "maps", request_id=ra, behavior="allow", answers={"First?": "No"}, **OWNER)
        self.ev("question.withdrawn", "maps", id=b, sender="maps", channel="session", owner=False)
        c, _ = self.ask("Third?", "Three")
        st = reducer.empty()
        for e in self.events:
            st, _, _ = reducer.reduce(st, e)
        self.assertEqual(st["questions"], self.st["questions"])
        self.assertEqual({k: v["state"] for k, v in st["questions"].items()},
                         {a: "answered", b: "closed", c: "open"})


class Off(Fleet):
    """Off by default: the core keeps no registry, so the snapshot has none and no number is a link."""

    def test_nothing_is_kept_while_it_is_off(self):
        qid, rid = self.ask()
        self.ev("permission.answered", "maps", request_id=rid, behavior="allow", answers={"Roll out the release?": "Yes"}, **OWNER)
        self.ev("turn.started", "hub", ts=self.ts + 2 * DAY, marker=None, prompt_head="x")
        for key in ("questions", "questions_open", "questions_swept"):
            self.assertNotIn(key, self.st)
        self.assertEqual(questions.view(self.st), {})

    def test_turning_it_off_drops_the_registry(self):
        self.settings(question_links_days=2)
        qid, _ = self.ask()
        self.assertEqual(self.reg(qid)["state"], "open")
        self.settings(question_links_days=0)
        for key in ("questions", "questions_open", "questions_swept"):
            self.assertNotIn(key, self.st)
        self.assertNotIn("question_days", self.st["owner"])
        self.ask("Again?", "Two")   # a card asked while it is off is not kept either
        self.assertNotIn("questions", self.st)

    def test_a_card_open_when_it_is_turned_on_is_kept_from_then_on(self):
        qid, rid = self.ask()
        self.assertIsNone(self.reg(qid))
        self.settings(question_links_days=2)
        q = self.reg(qid)
        self.assertEqual((q["session"], q["title"], q["state"]), ("maps", "Release", "open"))
        self.ev("permission.answered", "maps", request_id=rid, behavior="allow", answers={"Roll out the release?": "Yes"}, **OWNER)
        self.assertEqual((self.reg(qid)["state"], self.reg(qid)["answer"]), ("answered", "Yes"))

    def test_a_snapshot_without_the_registry_gets_its_open_cards_by_the_next_sweep(self):
        """The cards that were open before this version: the state has them in the sessions, not in the registry."""
        self.settings(question_links_days=2)
        old, _ = self.ask("Old?", "Old")
        for key in ("questions", "questions_open", "questions_swept"):
            self.st.pop(key, None)
        self.ev("turn.started", "hub", ts=self.ts + questions.SWEEP_EVERY + 1, marker=None, prompt_head="x")
        q = self.reg(old)
        self.assertEqual((q["session"], q["title"], q["state"]), ("maps", "Old", "open"))
        self.assertEqual(q["asked_ts"], self.st["sessions"]["maps"]["asks"][-1]["since"])
        self.assertEqual(self.st["questions_open"], [old])
        before = dict(self.st["questions"])
        self.ev("turn.started", "hub", ts=self.ts + questions.SWEEP_EVERY + 1, marker=None, prompt_head="x")
        self.assertEqual(self.st["questions"], before)   # once

    def test_a_stale_card_that_is_still_in_its_session_is_not_added_open(self):
        self.settings(question_links_days=2)
        old, _ = self.ask("Old?", "Old")
        since = self.reg(old)["asked_ts"]
        for key in ("questions", "questions_open", "questions_swept"):
            self.st.pop(key, None)
        self.ev("turn.started", "hub", ts=since + owner.ASK_TTL + 120, marker=None, prompt_head="x")
        self.assertIsNone(self.reg(old))


class Garbage(Fleet):
    """A value of question_links_days that is no number of days is the default (off), and breaks nothing."""

    def test_a_bad_value_in_owner_settings_is_off_and_the_core_goes_on(self):
        for bad in ("lots", -5, 2.5, True, 10 ** 6, None, [3], {"days": 3}, float("nan")):
            self.setUp()
            self.settings(question_links_days=bad)
            self.assertNotIn("question_days", self.st["owner"], bad)
            qid, _ = self.ask()
            self.ev("turn.started", "hub", ts=self.ts + 2 * DAY, marker=None, prompt_head="x")   # a sweep
            self.assertIsNone(self.reg(qid), bad)
            st = reducer.empty()
            for e in self.events:   # the replay of the journal with the bad value
                st, _, _ = reducer.reduce(st, e)
            self.assertEqual(st["owner"], self.st["owner"])

    def test_a_bad_value_does_not_break_the_sweep_of_a_hub_that_has_it_on(self):
        """The state already keeps cards when the bad value arrives: it goes off and drops them, the sweep still runs."""
        self.ON = KEPT
        self.setUp()
        qid, _ = self.ask()
        self.settings(question_links_days="lots")
        self.ev("turn.started", "hub", ts=self.ts + 2 * DAY, marker=None, prompt_head="x")
        self.assertIsNone(self.reg(qid))

    def test_days_of(self):
        self.assertEqual([questions.days_of(v) for v in (0, 1, 7, 365, 366, -1, 1.0, "3", True, None)],
                         [0, 1, 7, 365, 0, 0, 0, 0, 0, 0])


class Setting(unittest.TestCase):
    """hub.json question_links_days reaches the core as the owner.settings fact, only when changed."""

    def hub(self, cfg, h=None):
        from core import catalog
        from core.daemon import Hub
        h = h or Hub(tempfile.mkdtemp(prefix="qdays-"), type("H", (), {"alive": lambda s, n: True})(),
                     registry_dir=tempfile.mkdtemp())
        base = catalog.load_config(h.state_dir)
        with mock.patch.object(catalog, "load_config", lambda _d: {**base, **cfg}):
            h.load_catalog()
        return h

    def test_the_default_writes_nothing_a_change_does(self):
        self.assertNotIn("question_days", self.hub({}).state["owner"])
        self.assertEqual(self.hub({"question_links_days": 7}).state["owner"]["question_days"], 7)
        self.assertNotIn("question_days", self.hub({"question_links_days": "lots"}).state["owner"])

    def test_off_after_on_is_written_once(self):
        h = self.hub({"question_links_days": 7})
        self.assertEqual(h.state["owner"]["question_days"], 7)
        self.hub({"question_links_days": 0}, h)
        self.assertNotIn("question_days", h.state["owner"])
        with mock.patch.object(h, "record") as record:
            self.hub({"question_links_days": 0}, h)
        for call in record.call_args_list:   # nothing more to write about it
            self.assertNotIn("question_links_days", call.kwargs.get("data") or {})

    def test_the_page_can_change_it(self):
        from modules.web import settings
        self.assertEqual(settings.KEYS["question_links_days"][3], 0)   # off by default
        self.assertEqual(settings.validate("question_links_days", 7), (7, None))
        self.assertEqual(settings.validate("question_links_days", 0), (0, None))
        self.assertIsNotNone(settings.validate("question_links_days", 2.5)[1])
        self.assertIsNotNone(settings.validate("question_links_days", 366)[1])
        self.assertEqual(settings.place("question_links_days", settings.KEYS["question_links_days"][4]), "look")


if __name__ == "__main__":
    unittest.main()
