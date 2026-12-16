"""A session answers another hub in a thread another session leads, and the core never puts its words in an older
thread of another matter by itself. The case: a contact's fresh words came in a thread one session leads (qa); another
session (ops), that had an older thread with that contact about something else, answers them. Named (`hub send liaison
--to <contact> --thread <id>`, or straight `--thread`), its words go in that thread: qa stays its leader, the contact's
answers in it still come to qa, and qa is told who wrote in its thread and what. Not named, the core no longer takes
ops's older thread while the contact's later words are in another live thread: it refuses, naming that thread, its
leader and how to name a thread. These are the rules of a core that says so in core.started (bus_led_reply): an earlier
core's journal folds by its own — a named thread another session leads refused, the older thread taken."""
import tests  # noqa: F401 — do not see the machine's settings
import types
import unittest

from core import busstate, busthreads, daemon, forms, liaison, reducer
from tests.test_hubbus import need_lib, need_ssh
from tests.test_hubbus_s1 import acquainted
from tests.test_hubbus_threads import answer, ask, delivered, item_of

CONTACT, FP = "maps-hub", "hb1-abcdefghijklmnopqrstuvwxyz"
OTHER = "geo-hub"
OLD, NEW = "t-old-matter", "t-fresh-words"
S = {"channel": "session", "owner": False}
L = {**S, "sender": liaison.NAME}


class Stand:
    MARK = {"bus_verbatim": 1, "bus_led_reply": 1}   # a core of these rules (core/daemon.started_data)

    def setUp(self):
        self.st, self.seq = reducer.empty(), 0
        self.ev("core.started", None, src="core", **self.MARK)
        for n, extra in (("qa", {}), ("ops", {}), ("hub", {"kind": "hub"}), (liaison.NAME, {})):
            self.ev("session.requested", n, cwd=f"/{n}", session_id=n, channel="web", owner=True, **extra)
            self.ev("session.started", n)
        self.st["sessions"][liaison.NAME]["liaison"] = True
        bus = self.st["bus"] = busstate.empty()
        bus.update(enabled=True, crypto_ready=True, me={"fp": "hb1-me", "label": "Hub"})
        bus["contacts"][CONTACT] = {"fp": FP, "label": "Other hub", "status": "known", "verified": True,
                                    "person": {"id": "p1"}}
        bus["contacts"][OTHER] = {"fp": FP.replace("a", "b"), "label": "Third hub", "status": "known",
                                  "verified": True, "person": {"id": "p2"}}
        now = self.now()
        # ops's older thread with the contact about another matter, its words passed to ops
        bus["threads"][OLD] = {"contact": CONTACT, "source": "ops", "ts": now - 60, "n": 2}
        bus["inbox"]["b1"] = {"contact": CONTACT, "thread": OLD, "text": "the old matter", "ts": now - 60,
                              "done": now - 60, "outcome": "passed", "passed_to": ["ops"]}
        # the contact's fresh words came in a thread qa leads, passed to qa
        bus["threads"][NEW] = {"contact": CONTACT, "source": "qa", "ts": now - 10, "n": 2}
        bus["inbox"]["b2"] = {"contact": CONTACT, "thread": NEW, "text": "thanks for the review", "ts": now - 10,
                              "done": now - 10, "outcome": "passed", "passed_to": ["qa"]}

    def now(self):
        return 1000 + self.seq + 1   # the time of the next event

    def ev(self, type_, entity=None, src="session", **data):
        """The event and the core's refusal of it (None — taken)."""
        self.seq += 1
        self.st, _, why = reducer.reduce(self.st, {"seq": self.seq, "ts": 1000 + self.seq, "src": src, "type": type_,
                                                   "entity": entity, "data": data})
        return why

    @property
    def bus(self):
        return self.st["bus"]

    def to_liaison(self, text, sender="ops", **extra):
        """A session's `hub send liaison --to maps-hub [--thread …] "…"`: (its message id, the refusal)."""
        why = self.ev("message.received", None, to=liaison.NAME, text=text, **S, sender=sender, bus_to=CONTACT,
                      bus_to_via="local", **extra)
        return f"m{self.seq}", why

    def send(self, mid):
        """The liaison sends the session's words by reference: the outgoing record."""
        self.assertIsNone(self.ev("bus.send_requested", None, contact=CONTACT, text_from=mid, **L))
        return self.bus["out"][f"o{self.seq}"]

    def direct(self, text, sender="ops", **extra):
        """A session's words straight from the core (the owner's own people): (the outgoing record, the refusal)."""
        why = self.ev("bus.direct_requested", None, contact=CONTACT, text=text, **S, sender=sender, **extra)
        return self.bus["out"].get(f"o{self.seq}"), why

    def sealed(self, o):
        """The daemon sealed and signed it: the core records its thread."""
        oid = next(k for k, x in self.bus["out"].items() if x is o)
        self.assertIsNone(self.ev("core.bus_out", None, src="core", kind="message", out=oid, id=f"env-{oid}",
                                  envelope="e", exp=self.now() + 3600, seq=1))
        return self.bus["out"][oid]

    def notes_to(self, session):
        return [m for m in self.st["messages"].values() if m.get("session") == session and forms.is_core(m)]

    def turn_on(self, session, item):
        """The session's turn is on the contact's words of inbox item `item`."""
        msg = reducer.new_message(self.st, f"m{self.seq}h", session, "words of another hub", self.now(),
                                  channel="hubbus", hubbus={"inbox": item})
        self.assertIsNone(self.ev("turn.started", session, src="hook", marker=msg["id"]))


class AThreadAnotherSessionLeads(Stand, unittest.TestCase):
    def test_a_session_answers_in_it_through_the_liaison(self):
        mid, why = self.to_liaison("Thanks, the duplicate goes in the same branch", bus_thread=NEW)
        self.assertIsNone(why)
        req = self.bus["requests"][mid]
        self.assertEqual((req.get("thread"), req.get("named")), (NEW, True))
        o = self.sealed(self.send(mid))
        self.assertEqual((o["thread"], o["source"]), (NEW, "ops"))
        self.assertEqual(self.bus["threads"][NEW]["source"], "qa")   # qa leads it: the contact's answers go to qa
        self.assertNotIn("ops", self.bus["threads"][NEW].get("handed") or {})
        (note,) = [m for m in self.notes_to("qa") if NEW in m["text"]]
        self.assertTrue(note.get("fyi"))                             # rides with qa's next message, wakes nobody
        self.assertIn("ops", note["text"])
        self.assertIn(f"hub show {mid}", note["text"])               # what it wrote: by reference
        self.assertEqual([m for m in self.notes_to("ops") if NEW in m["text"]], [])

    def test_the_seal_keeps_the_named_thread(self):
        mid, _ = self.to_liaison("words", bus_thread=NEW)
        o = self.send(mid)
        self.assertTrue(busthreads.seal_thread_ok(self.st, o, self.now()))
        self.bus["threads"][NEW]["n"] = busstate.THREAD_MAX          # full meanwhile: a new thread at sealing
        self.assertFalse(busthreads.seal_thread_ok(self.st, o, self.now()))

    def test_a_session_answers_in_it_straight(self):
        o, why = self.direct("Thanks, the duplicate goes in the same branch", thread=NEW)
        self.assertIsNone(why)
        self.assertEqual(o["thread"], NEW)
        self.sealed(o)
        self.assertEqual(self.bus["threads"][NEW]["source"], "qa")
        (note,) = [m for m in self.notes_to("qa") if NEW in m["text"]]
        self.assertIn("ops", note["text"])
        self.assertIn("Thanks the duplicate goes in the same", note["text"])   # its words' start: no message to show

    def test_the_leaders_own_words_tell_it_nothing(self):
        mid, why = self.to_liaison("more on the review", sender="qa", bus_thread=NEW)
        self.assertIsNone(why)
        self.sealed(self.send(mid))
        self.assertEqual([m for m in self.notes_to("qa") if NEW in m["text"]], [])

    def qa_asked_for_the_owner(self):
        """The owner asked qa; qa asked the contact in NEW in that turn: the thread keeps his chain. -> his word."""
        word = f"m{self.seq + 1}"
        self.assertIsNone(self.ev("message.received", None, src="web", to="qa", text="Ask maps-hub", channel="web",
                                  owner=True))
        self.assertIsNone(self.ev("turn.started", "qa", src="hook", marker=word))
        mid, why = self.to_liaison("Which tiles do you serve?", sender="qa", bus_thread=NEW)
        self.assertIsNone(why)
        self.sealed(self.send(mid))
        self.ev("turn.result", "qa", src="hook", text="Asked maps-hub")
        self.ev("turn.stopped", "qa", src="hook")
        th = self.bus["threads"][NEW]
        self.assertEqual((th.get("root"), th.get("in_owner_turn")), (word, True))
        return word

    def contacts_answer(self):
        """The contact answers in NEW: the message the core makes for the thread's leader."""
        self.assertIsNone(self.ev("core.bus_received", None, src="core", hub=FP, contact=CONTACT,
                                  id=f"answer-{self.seq}", exp=9e9, cls="liaison", status="ok", kind="message",
                                  agent_from=None, agent_to=None, thread=NEW, in_reply_to=NEW, seq=3,
                                  text="We serve vector tiles"))
        return self.st["messages"][f"m{self.seq}"]

    def test_another_sessions_words_leave_the_leaders_chain(self):
        for path in ("liaison", "straight"):
            with self.subTest(path):
                self.setUp()
                word = self.qa_asked_for_the_owner()
                if path == "liaison":
                    mid, why = self.to_liaison("The duplicate goes in the same branch", bus_thread=NEW)
                    self.assertIsNone(why)
                    self.sealed(self.send(mid))
                else:
                    o, why = self.direct("The duplicate goes in the same branch", thread=NEW)
                    self.assertIsNone(why)
                    self.sealed(o)
                th = self.bus["threads"][NEW]
                self.assertEqual((th["source"], th.get("root"), th.get("in_owner_turn")), ("qa", word, True))
                got = self.contacts_answer()
                self.assertEqual(got["session"], "qa")
                self.assertEqual((got.get("root"), got["hubbus"].get("in_owner_turn")), (word, True))

    def test_a_thread_of_another_contact_is_still_refused(self):
        self.bus["threads"]["t-geo"] = {"contact": OTHER, "source": "qa", "ts": self.now(), "n": 1}
        _, why = self.to_liaison("words", bus_thread="t-geo")
        self.assertIn("thread_closed", why)
        # what sending without --thread does now: the core says so when the thread is unclear, not "another session's"
        self.assertIn("refuses when it is unclear which", why)
        self.assertNotIn("another session's", why)


class WithoutAThread(Stand, unittest.TestCase):
    def test_the_core_does_not_take_the_older_thread_while_the_fresh_words_are_in_another(self):
        for why in (self.to_liaison("Thanks for the review")[1], self.direct("Thanks for the review")[1]):
            self.assertEqual(forms.code_of(why), "thread_unclear", why)
            for part in (NEW, "qa", OLD, f"--thread {NEW}", f"--thread {OLD}"):
                self.assertIn(part, str(why))
            self.assertNotIn("without --thread", str(why))
        self.assertEqual(self.bus["requests"], {})
        self.assertEqual(self.bus["out"], {})

    def test_a_schedule_script_sends_straight_in_a_new_thread(self):
        # a script on the session's behalf has no turn to answer from: its words go out, in a new thread — as the
        # liaison's send of a schedule script's words
        o, why = self.direct("The nightly report is ready", schedule_job="j1")
        self.assertIsNone(why)
        self.assertIsNone(o["thread"])
        self.assertEqual(forms.code_of(self.direct("The nightly report is ready")[1]), "thread_unclear")

    def test_a_fresh_thread_nobody_leads_yet_is_named_so(self):
        self.bus["threads"][NEW]["source"] = None
        _, why = self.to_liaison("Thanks for the review")
        self.assertEqual(forms.code_of(why), "thread_unclear", why)
        self.assertIn("nobody leads it yet", str(why))

    def test_a_turn_on_the_contacts_words_decides(self):
        self.turn_on("ops", "b1")
        mid, why = self.to_liaison("on the old matter")
        self.assertIsNone(why)
        self.assertEqual(self.bus["requests"][mid].get("thread"), OLD)
        o, why = self.direct("on the old matter, straight")
        self.assertIsNone(why)
        self.assertEqual(o["thread"], OLD)

    def test_with_no_later_words_elsewhere_the_older_thread_is_taken(self):
        del self.bus["inbox"]["b2"]
        mid, why = self.to_liaison("on the old matter")
        self.assertIsNone(why)
        self.assertEqual(self.bus["requests"][mid].get("thread"), OLD)

    def test_later_words_in_a_closed_thread_change_nothing(self):
        self.bus["threads"][NEW]["n"] = busstate.THREAD_MAX
        mid, why = self.to_liaison("on the old matter")
        self.assertIsNone(why)
        self.assertEqual(self.bus["requests"][mid].get("thread"), OLD)

    def test_the_leader_of_the_fresh_thread_answers_in_it_by_itself(self):
        mid, why = self.to_liaison("more on the review", sender="qa")
        self.assertIsNone(why)
        self.assertEqual(self.bus["requests"][mid].get("thread"), NEW)

    def test_the_liaisons_send_never_falls_back_to_the_older_thread(self):
        # words written without --to: the liaison sends them later by --text-from --text, the core chooses the thread
        self.assertIsNone(self.ev("message.received", None, to=liaison.NAME, text="Tell maps-hub: thanks", **S,
                                  sender="ops"))
        m = f"m{self.seq}"
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        self.assertIsNone(self.ev("bus.send_requested", None, contact=CONTACT, text_from=m, text="thanks", **L))
        o = self.bus["out"][f"o{self.seq}"]
        self.assertNotEqual(o["thread"], OLD)


class AnEarlierCoresJournal(Stand, unittest.TestCase):
    """A journal folds by the rules of the core that wrote it: an earlier core refused a named thread another session
    leads and took the older thread by itself; a core rolled back to an earlier one folds by the earlier rules again."""
    MARK = {"bus_verbatim": 1}

    def test_an_earlier_core_refused_the_thread_another_session_leads(self):
        _, why = self.to_liaison("words", bus_thread=NEW)
        self.assertIn("thread_closed", why)
        o, why = self.direct("words", thread=NEW)
        self.assertIsNone(o)
        self.assertIn("thread_closed", why)
        self.assertIn('hub send qa "…"', why)            # its words go to the leader
        self.assertNotIn("without --thread", why)        # not blindly into the thread the core would choose

    def test_an_earlier_core_took_the_older_thread(self):
        mid, why = self.to_liaison("Thanks for the review")
        self.assertIsNone(why)
        self.assertEqual(self.bus["requests"][mid].get("thread"), OLD)

    def test_an_earlier_core_tells_the_leader_nothing(self):
        # its liaison could name the thread itself (`hub bus send --thread`): the words went, qa heard nothing
        mid, _ = self.to_liaison("words")
        self.assertIsNone(self.ev("bus.send_requested", None, contact=CONTACT, text_from=mid, thread=NEW, **L))
        self.sealed(self.bus["out"][f"o{self.seq}"])
        self.assertEqual([m for m in self.notes_to("qa") if NEW in m["text"]], [])

    def test_the_mark_turns_the_rules_on_and_a_rollback_off(self):
        self.ev("core.started", None, src="core", bus_verbatim=1, bus_led_reply=1)
        self.assertIsNone(self.to_liaison("words", bus_thread=NEW)[1])
        self.ev("core.started", None, src="core", bus_verbatim=1)   # rolled back to an earlier core
        self.assertIn("thread_closed", self.to_liaison("words", bus_thread=NEW)[1])

    def test_this_core_marks_its_start(self):
        fake = types.SimpleNamespace(app_release=lambda: None, host=None)
        self.assertEqual(daemon.Hub.started_data(fake).get("bus_led_reply"), 1)


@need_lib
@need_ssh
class TwoHubs(unittest.TestCase):
    """The case end to end: api asked bee and leads the thread; ops answers bee in it; bee's answer comes to api."""

    def setUp(self):
        self.a, self.b, self.wire = acquainted()
        self.a.rec("core.started", {"bus_led_reply": 1})   # a core of these rules (core/daemon.started_data)
        self.nb = next(iter(self.b.bus["contacts"]))

    def test_another_session_answers_in_the_led_thread_and_the_answer_comes_to_the_leader(self):
        a, b = self.a, self.b
        thread = ask(a, self.wire, "api", "Which port does the gateway take?")["thread"]
        answer(b, self.nb, self.wire, thread, "8080, and thanks for the review")
        a.up("ops")
        mid, why = a.say("ops", "The duplicate goes in the same branch", bus_to="bee", bus_to_via="local",
                         bus_thread=thread)
        self.assertIsNone(why)
        _, why = a.as_liaison("bus.send_requested", {"contact": "bee", "text_from": mid})
        self.assertIsNone(why)
        for card in a.cards():
            a.answer(card, "send")
        self.wire.settle()
        o = next(x for x in a.bus["out"].values() if x.get("basis") == mid)
        self.assertEqual((o["status"], o["thread"]), ("delivered", thread))
        (theirs,) = [x for x in b.bus["inbox"].values() if x["text"] == "The duplicate goes in the same branch"]
        self.assertEqual(theirs["thread"], thread)                    # bee sees it in the same thread
        self.assertTrue(any("ops" in m["text"] and thread in m["text"] for m in a.messages_to("api")
                            if forms.is_core(m)))
        answer(b, self.nb, self.wire, thread, "Got it")
        self.assertEqual(a.bus["inbox"][item_of(a, "Got it")]["passed_to"], ["api"])   # still to the leader
        self.assertTrue(delivered(a, "api", "Got it"))

    def test_without_a_thread_the_older_one_of_another_matter_is_not_taken(self):
        a, b = self.a, self.b
        old = ask(a, self.wire, "ops", "An old matter")["thread"]
        answer(b, self.nb, self.wire, old, "old answer")
        fresh = ask(a, self.wire, "api", "Which port does the gateway take?")["thread"]
        answer(b, self.nb, self.wire, fresh, "8080, and thanks for the review")
        _, why = a.say("ops", "The duplicate goes in the same branch", bus_to="bee", bus_to_via="local")
        self.assertTrue(str(why).startswith("thread_unclear"), why)   # the stand keeps the refusal as text
        self.assertIn(fresh, str(why))
        self.assertIn("api", str(why))


if __name__ == "__main__":
    unittest.main()
