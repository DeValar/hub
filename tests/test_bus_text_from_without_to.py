"""Words by reference (`hub bus send <contact> --text-from mN`) go out only from a message written for that hub: a
session's `hub send liaison --to <contact> "…"`. A message to the liaison without --to may hold notes for the liaison
(who asks, why, "the owner asks to answer", ids of this hub) next to the text: the core refuses it by reference, for any
sender — a session's, the owner's own words, the hub's — with the code basis_without_to; the liaison sends the words that
go out with --text, or asks the session for them with --to. The owner's answer to the liaison's question (his words in
its form, his words the core links to that question, the hub passing them with --card) is his words alone: it still goes
by reference."""
import tests  # noqa: F401 — do not see the machine's settings
import unittest

from core import busstate, forms, liaison, reducer

CONTACT, FP = "maps-hub", "hb1-abcdefghijklmnopqrstuvwxyz"
S = {"channel": "session", "owner": False}
L = {**S, "sender": liaison.NAME}
FORM = {"questions": [{"question": "Send to maps-hub: «Are the tiles ready?»?", "header": "Bus", "multiSelect": False,
                       "options": [{"label": "Send", "description": ""}, {"label": "Don't send", "description": ""}]}]}


class TextFromWithoutTo(unittest.TestCase):
    def setUp(self):
        self.st, self.seq = reducer.empty(), 0
        for n, extra in (("maps", {}), ("hub", {"kind": "hub"}), (liaison.NAME, {})):
            self.ev("session.requested", n, cwd=f"/{n}", session_id=n, channel="web", owner=True, **extra)
            self.ev("session.started", n)
        self.st["sessions"][liaison.NAME]["liaison"] = True
        self.st["bus"] = busstate.empty()
        self.st["bus"].update(enabled=True, crypto_ready=True, me={"fp": "hb1-me", "label": "Hub"})
        self.st["bus"]["contacts"][CONTACT] = {"fp": FP, "label": "Other hub", "status": "known", "verified": True}

    def ev(self, type_, entity=None, src="session", **data):
        """The event and the core's refusal of it (None — taken)."""
        self.seq += 1
        self.st, _, why = reducer.reduce(self.st, {"seq": self.seq, "ts": 1000 + self.seq, "src": src, "type": type_,
                                                   "entity": entity, "data": data})
        return why

    def mid(self):
        return f"m{self.seq}"

    def to_liaison(self, text, sender="maps", **extra):
        self.assertIsNone(self.ev("message.received", None, to=liaison.NAME, text=text, **S, sender=sender, **extra))
        return self.mid()

    def owner_says(self, text):
        self.assertIsNone(self.ev("message.received", None, src="web", to=liaison.NAME, text=text, channel="web",
                                  owner=True))
        return self.mid()

    def send(self, **what):
        """The liaison's `hub bus send maps-hub …` in its turn: (the outgoing record, the refusal)."""
        why = self.ev("bus.send_requested", None, contact=CONTACT, **what, **L)
        return self.st["bus"]["out"].get(f"o{self.seq}"), why

    def assert_refused(self, mid, why, o):
        self.assertIsNone(o)
        self.assertEqual(forms.code_of(why), "basis_without_to", why)
        self.assertIn(f"{mid} was written without --to {CONTACT}", str(why))
        self.assertIn("--text", str(why))
        self.assertEqual(self.st["bus"]["out"], {})

    # --- refused ------------------------------------------------------------------------------------------------

    def test_a_sessions_message_without_to_is_not_sent_by_reference(self):
        m = self.to_liaison("The owner asks to answer (his word m12): Text: «Are the tiles ready?»")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        o, why = self.send(text_from=m)
        self.assert_refused(m, why, o)

    def test_the_owners_own_words_without_to_are_not_sent_by_reference(self):
        m = self.owner_says("Tell maps-hub the tiles are late")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        o, why = self.send(text_from=m)
        self.assert_refused(m, why, o)

    def test_the_hubs_message_without_to_is_not_sent_by_reference(self):
        m = self.to_liaison("Pass to maps-hub: the tiles are late", sender="hub")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        o, why = self.send(text_from=m)
        self.assert_refused(m, why, o)

    # --- goes as before -----------------------------------------------------------------------------------------

    def test_a_sessions_message_with_to_goes_by_reference(self):
        m = self.to_liaison("Are the tiles ready?", bus_to=CONTACT, bus_to_via="local")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        o, why = self.send(text_from=m)
        self.assertIsNone(why)
        self.assertEqual((o["basis"], o["source"], o["text"]), (m, "maps", "Are the tiles ready?"))

    def test_its_own_words_on_a_message_without_to_go(self):
        m = self.to_liaison("The owner asks to answer: Text: «Are the tiles ready?»")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        o, why = self.send(text="Are the tiles ready?")
        self.assertIsNone(why)
        self.assertEqual((o["text"], o.get("asker")), ("Are the tiles ready?", "maps"))

    def test_the_owners_answer_to_its_question_goes_by_reference(self):
        m = self.to_liaison("Are the tiles ready?", bus_to=CONTACT, bus_to_via="local")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        self.assertIsNone(self.ev("permission.requested", liaison.NAME, src="hook", request_id="r1",
                                  tool="AskUserQuestion", interactive=True, input=FORM))
        self.ev("turn.ended", liaison.NAME, src="hook")
        mo = self.owner_says("Are the tiles of the north ready?")
        self.assertTrue(self.st["messages"][mo].get("answers_question"))
        self.ev("turn.started", liaison.NAME, src="hook", marker=mo)
        o, why = self.send(text_from=mo)
        self.assertIsNone(why)
        self.assertEqual((o["source"], o["text"], o.get("answers")), ("owner", "Are the tiles of the north ready?", [m]))


if __name__ == "__main__":
    unittest.main()
