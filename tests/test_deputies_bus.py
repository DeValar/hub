"""A card to a deputy through their hub on the bus (spec d2679763, A7), on two hubs of the stand: the core sends the
card in a thread of its own (route = qN), with who asks, on what and why them; the answer in that thread comes back to
the session that asked in the deputy's frame — never the owner's word. Two cards to one deputy — two threads, each
answer to its own card. A message that does not go returns the card to the owner; a hub with a liaison's rule about
it is not asked."""
import tests  # noqa: F401 — keeps the machine's settings out
import unittest

from core import busflow
from tests.test_hubbus import need_lib, need_ssh
from tests.test_hubbus_s1 import acquainted

PERSON = {"id": "c0000a0b1", "name": "Pat Lee"}
FORM = {"questions": [{"question": "Which file name: tiles.toml or tiles_config.toml?",
                       "options": [{"label": "tiles.toml (Recommended)", "description": "short"},
                                   {"label": "tiles_config.toml"}]}]}
SESSION = {"channel": "session", "owner": False}
SECRET = "key sk-ant-api03-" + "A1b2C3d4" * 6   # an invented key shape only


@need_lib
@need_ssh
class ThroughTheirHub(unittest.TestCase):
    ALL = False   # the deputy decides everything in their area

    def setUp(self):
        self.a, self.b, self.wire = acquainted()
        self.name_at_b = next(iter(self.b.bus["contacts"]))
        a = self.a
        a.ask("bus.contact_requested", {"op": "link", "name": "bee", "person": PERSON})
        ev = a.ask("contact.deputy_set", {"person": PERSON, "names": ["Pat"], "zone": "map tiles",
                                          "path": {"kind": "bus", "contact": "bee"}, **({"all": True} if self.ALL else {})})
        self.assertIsNone(a.verdict(ev))
        a.ask("owner.away", {"deputies": True})
        a.up("maps")
        self.n = 0

    def card(self, form=FORM):
        self.n += 1
        a = self.a
        a.rec("turn.started", {"marker": None}, entity="maps")
        ev = a.rec("permission.requested", {"request_id": f"r{self.n}", "tool": "AskUserQuestion", "input": form,
                                            "interactive": True}, entity="maps")
        return f"q{ev['seq']}"

    def route(self, qid, note=None):
        ev = self.a.rec("question.routed", {"id": qid, "person": "Pat", **({"note": note} if note else {}),
                                            "sender": "maps", **SESSION}, entity="maps")
        return self.a.verdict(ev)

    def ask_of(self, qid):
        return next((x for x in self.a.st["sessions"]["maps"].get("asks") or [] if x["id"] == qid), None)

    def theirs(self, qid):
        """B's inbox item of the card's message."""
        out = self.a.bus["out"][self.ask_of(qid)["deputy"]["out"]]
        return next(x for x in self.b.bus["inbox"].values() if x.get("thread") == out["thread"])

    def b_answers(self, item, text):
        _, why = self.b.as_liaison("bus.send_requested", {"contact": self.name_at_b, "thread": item["thread"],
                                                          "text": text})
        self.assertIsNone(why)
        for c in self.b.cards():
            self.b.answer(c, "send")
        self.wire.settle()

    def replies(self, qid):
        return [m for m in self.a.messages_to("maps") if m.get("hubbus") and f"Reply on {qid}" in m["text"]]

    def test_the_card_goes_in_its_own_thread_and_the_answer_comes_back_as_the_deputys_word(self):
        qid = self.card()
        self.assertIsNone(self.route(qid, note="the folder has tiles.json"))
        out = self.a.bus["out"][self.ask_of(qid)["deputy"]["out"]]
        self.assertEqual((out["route"], out["source"], out["direct"]), (qid, "maps", True))
        self.wire.settle()
        item = self.theirs(qid)
        for part in ("For Pat Lee to decide, not for their hub: please show it to them", "«map tiles»",
                     "From the session maps", "tiles_config.toml", "the folder has tiles.json"):
            self.assertIn(part, item["text"])
        self.assertEqual(self.a.bus["threads"][out["thread"]]["route"], qid)
        self.b_answers(item, "tiles.toml, like the rest")
        (msg,) = self.replies(qid)
        self.assertIn("«tiles.toml, like the rest»", msg["text"])
        self.assertIn("through their hub bee", msg["text"])
        self.assertIn(f"--thread {out['thread']}", msg["text"])
        for k in ("from_owner", "answers_question", "re", "on_behalf"):
            self.assertFalse(msg.get(k), k)
        self.assertEqual(self.ask_of(qid)["deputy"]["state"], "answered")

    def test_the_delivered_card_keeps_its_text_on_the_contacts_page(self):
        # the core made the words (question.routed holds none): the page showed "(the text is in the journal archive)"
        qid = self.card()
        self.route(qid)
        self.wire.settle()
        oid = self.ask_of(qid)["deputy"]["out"]
        (row,) = [r for r in busflow.chat_rows(self.a.st, "bee") if r["id"] == oid]
        self.assertEqual(row["status"], "delivered")
        self.assertIn("For Pat Lee to decide, not for their hub", row["text"] or "")

    def test_two_cards_two_threads_answers_in_reverse_order(self):
        q1 = self.card()
        q2 = self.card({"questions": [{"question": "Cache the tiles for a day?", "options": [{"label": "Yes"}]}]})
        self.route(q1)
        self.route(q2)
        self.wire.settle()
        i1, i2 = self.theirs(q1), self.theirs(q2)
        self.assertNotEqual(i1["thread"], i2["thread"])
        self.b_answers(i2, "yes, a day")
        self.b_answers(i1, "tiles.toml")
        self.assertIn("«yes, a day»", self.replies(q2)[0]["text"])
        self.assertIn("«tiles.toml»", self.replies(q1)[0]["text"])

    def test_a_late_answer_after_the_owner_answered_is_an_ordinary_one(self):
        qid = self.card()
        self.route(qid)
        self.wire.settle()
        item = self.theirs(qid)
        self.a.rec("permission.answered", {"request_id": "r1", "behavior": "allow", "channel": "web", "owner": True,
                                           "answers": {FORM["questions"][0]["question"]: "tiles.toml"}},
                   entity="maps")
        self.b_answers(item, "tiles_config.toml")
        self.assertEqual(self.replies(qid), [])
        self.assertTrue([m for m in self.a.messages_to("maps") if m.get("hubbus") and "tiles_config.toml" in m["text"]])

    def test_a_message_that_does_not_go_returns_the_card(self):
        qid = self.card()
        self.assertIsNone(self.route(qid, note="here " + SECRET))
        dep = self.ask_of(qid)["deputy"]
        self.assertEqual(self.a.bus["out"][dep["out"]]["code"], "secret")
        self.assertEqual(dep["state"], "returned")
        self.assertTrue([m for m in self.a.messages_to("maps") if f"Card {qid} did not reach Pat Lee" in m["text"]])

    def test_a_hub_with_a_liaison_rule_is_not_asked(self):
        ev = self.a.ask("bus.rule_requested", {"op": "add", "contact": "bee", "text": "ask me before writing to bee"})
        self.assertIsNone(self.a.verdict(ev))
        qid = self.card()
        self.assertIn("the liaison has a rule about the hub bee", self.route(qid) or "")
        self.assertIsNone(self.ask_of(qid).get("deputy"))


@need_lib
@need_ssh
class TheirOwnHubsRequest(ThroughTheirHub):
    """A card asked in a turn on the words of the deputy's own hub is about their own request: the core marks it so
    (the deputy hears it and the owner's summary shows it), whether the session said --own or not."""
    ALL = True

    def turn_on_bee(self, text):
        _, why = self.b.as_liaison("bus.send_requested", {"contact": self.name_at_b, "text": text})
        self.assertIsNone(why)
        for c in self.b.cards():
            self.b.answer(c, "send")
        self.wire.settle()
        bid = next(k for k, x in self.a.bus["inbox"].items() if x["text"] == text)
        _, why = self.a.as_liaison("bus.pass_requested", {"inbox": bid, "session": "maps"})
        self.assertIsNone(why)
        mid = next(m["id"] for m in reversed(self.a.messages_to("maps")) if text in m["text"])
        self.a.rec("turn.started", {"marker": mid}, entity="maps")
        return mid

    def ask_now(self):   # a card in the turn now going (card() starts a turn of its own)
        self.n += 1
        ev = self.a.rec("permission.requested", {"request_id": f"r{self.n}", "tool": "AskUserQuestion",
                                                 "input": FORM, "interactive": True}, entity="maps")
        return f"q{ev['seq']}"

    def test_a_card_on_their_hubs_request_goes_marked_as_their_own(self):
        self.turn_on_bee("Pat decided: name it tiles.toml, please rename")
        qid = self.ask_now()
        self.assertIsNone(self.route(qid))
        self.assertTrue(self.ask_of(qid)["deputy"].get("own"))
        self.wire.settle()
        self.assertIn("It is about your own request", self.theirs(qid)["text"])

    def test_words_of_another_hub_in_the_same_turn_leave_it_unmarked(self):
        self.turn_on_bee("Pat decided: name it tiles.toml, please rename")
        other = self.a.rec("message.received", {"to": "maps", "text": "words of another hub", "channel": "session",
                                                "owner": False, "sender": "notes"})
        msg = self.a.st["messages"][f"m{other['seq']}"]   # as the core passes another hub's words (busstate._pass)
        msg.update(channel="hubbus", hubbus={"inbox": "b1", "contact": "cee", "passed": True})
        self.a.st["sessions"]["maps"]["turn_also"] = [msg["id"]]
        qid = self.ask_now()
        self.assertIsNone(self.route(qid))
        self.assertFalse(self.ask_of(qid)["deputy"].get("own"))

    def test_the_owners_words_in_the_same_turn_leave_it_unmarked(self):
        self.turn_on_bee("Pat decided: name it tiles.toml, please rename")
        his = self.a.rec("message.received", {"to": "maps", "text": "rename it, and the cache too", "channel": "web",
                                              "owner": True})
        self.a.st["sessions"]["maps"]["turn_also"] = [f"m{his['seq']}"]
        qid = self.ask_now()
        self.assertIsNone(self.route(qid))
        self.assertFalse(self.ask_of(qid)["deputy"].get("own"))

    def test_a_turn_over_does_not_lend_its_words_to_a_later_card(self):
        self.turn_on_bee("Pat decided: name it tiles.toml, please rename")
        self.a.rec("turn.result", {"text": "renamed", "subtype": "success", "turns": 1}, entity="maps")
        qid = self.ask_now()
        self.assertNotIn("bus_from", self.ask_of(qid))

    def test_a_turn_on_their_answer_to_a_card_is_not_their_request(self):
        q1 = self.card()
        self.route(q1)
        self.wire.settle()
        self.b_answers(self.theirs(q1), "tiles.toml, like the rest")
        (reply,) = self.replies(q1)
        self.a.rec("turn.started", {"marker": reply["id"]}, entity="maps")
        q2 = self.ask_now()
        self.assertIsNone(self.route(q2))
        self.assertFalse(self.ask_of(q2)["deputy"].get("own"))

    def test_a_deputy_without_the_mark_does_not_get_their_hubs_request(self):
        ev = self.a.ask("contact.deputy_set", {"person": PERSON, "names": ["Pat"], "zone": "map tiles",
                                               "path": {"kind": "bus", "contact": "bee"}})
        self.assertIsNone(self.a.verdict(ev))
        self.turn_on_bee("Pat decided: name it tiles.toml, please rename")
        qid = self.ask_now()
        self.assertIn("their own request", self.route(qid) or "")


if __name__ == "__main__":
    unittest.main()
