"""Words by reference (`hub bus send <contact> --text-from mN`) go out only from a message written for that hub: a
session's `hub send liaison --to <contact> "…"`. A message to the liaison without --to may hold notes for the liaison
(who asks, why, "the owner asks to answer", ids of this hub) next to the text: the core refuses it by reference, for any
sender — a session's, the owner's own words, the hub's — with the code basis_without_to; the liaison sends the words that
go out with `--text-from mN --text "…"`: verbatim from mN (text_not_in_basis otherwise), as its author's — whose request
it is and the thread stay those of mN, also in a turn on two sessions' words —, or asks the session for them with --to.
With a message written with --to, or with the owner's answer, both flags are refused. The owner's answer to the liaison's
question about a session's request (his words in its form, his words the core links to that question, the hub passing
them with --card) is his words alone: it still goes by reference; his answer to another question of the liaison is words
without --to like the rest. These are the rules of a core that says so in core.started (bus_verbatim): an earlier core's journal folds
by its own."""
import tests  # noqa: F401 — do not see the machine's settings
import io
import types
import unittest
from contextlib import redirect_stdout

from core import buscli, busstate, clihelp, daemon, forms, i18n, liaison, reducer

CONTACT, FP = "maps-hub", "hb1-abcdefghijklmnopqrstuvwxyz"
OTHER = "geo-hub"
S = {"channel": "session", "owner": False}
L = {**S, "sender": liaison.NAME}
FORM = {"questions": [{"question": "Send to maps-hub: «Are the tiles ready?»?", "header": "Bus", "multiSelect": False,
                       "options": [{"label": "Send", "description": ""}, {"label": "Don't send", "description": ""}]}]}


class Stand:
    MARK = {"bus_verbatim": 1}   # a core of these rules (core/daemon.started_data)

    def setUp(self):
        self.st, self.seq = reducer.empty(), 0
        self.ev("core.started", None, src="core", **self.MARK)
        for n, extra in (("maps", {}), ("api", {}), ("hub", {"kind": "hub"}), (liaison.NAME, {})):
            self.ev("session.requested", n, cwd=f"/{n}", session_id=n, channel="web", owner=True, **extra)
            self.ev("session.started", n)
        self.st["sessions"][liaison.NAME]["liaison"] = True
        self.st["bus"] = busstate.empty()
        self.st["bus"].update(enabled=True, crypto_ready=True, me={"fp": "hb1-me", "label": "Hub"})
        self.st["bus"]["contacts"][CONTACT] = {"fp": FP, "label": "Other hub", "status": "known", "verified": True}
        self.st["bus"]["contacts"][OTHER] = {"fp": FP.replace("a", "b"), "label": "Third hub", "status": "known",
                                             "verified": True}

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

    def send(self, contact=CONTACT, **what):
        """The liaison's `hub bus send maps-hub …` in its turn: (the outgoing record, the refusal)."""
        why = self.ev("bus.send_requested", None, contact=contact, **what, **L)
        return self.st["bus"]["out"].get(f"o{self.seq}"), why

    def assert_refused(self, mid, why, o):
        self.assertIsNone(o)
        self.assertEqual(forms.code_of(why), "basis_without_to", why)
        self.assertIn(f"{mid} was written without --to {CONTACT}", str(why))
        self.assertIn(f"hub bus send {CONTACT} --text-from {mid} --text", str(why))   # the way that keeps whose it is
        self.assertEqual(self.st["bus"]["out"], {})


class TextFromWithoutTo(Stand, unittest.TestCase):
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

    def form(self, rid, marker, form=FORM):
        """The liaison's form in its turn on marker; the form is a card, the turn ends: (the card's id)."""
        self.ev("turn.started", liaison.NAME, src="hook", marker=marker)
        self.assertIsNone(self.ev("permission.requested", liaison.NAME, src="hook", request_id=rid,
                                  tool="AskUserQuestion", interactive=True, input=form))
        self.ev("turn.ended", liaison.NAME, src="hook")
        return next(a["id"] for a in self.st["sessions"][liaison.NAME]["asks"] if a["request_id"] == rid)

    def hub_passes(self, text, card=None):
        """The hub passes the owner's words to the liaison: hub send liaison --for mN [--card qN] "…"."""
        self.assertIsNone(self.ev("message.received", None, src="web", to="hub", text=f"Tell the liaison: {text}",
                                  channel="web", owner=True))
        word = self.mid()
        self.ev("turn.started", "hub", src="hook", marker=word)
        return self.to_liaison(text, sender="hub", **{"for": word, **({"card": card} if card else {})})

    def test_the_hub_passing_his_answer_to_its_question_goes_by_reference(self):
        m = self.to_liaison("Are the tiles ready?", bus_to=CONTACT, bus_to_via="local")
        qid = self.form("r1", m)
        mh = self.hub_passes("Are the tiles of the north ready?", card=qid)
        self.assertEqual(self.st["messages"][mh].get("answers_question"), qid)
        self.ev("turn.started", liaison.NAME, src="hook", marker=mh)
        o, why = self.send(text_from=mh)
        self.assertIsNone(why)
        self.assertEqual((o["source"], o["text"], o.get("answers")), ("hub", "Are the tiles of the north ready?", [m]))

    def test_his_answer_to_another_question_of_its_is_words_without_to(self):
        """The liaison asked him something of its own, not about a session's request: his answer, typed or passed by
        the hub with --card, may hold notes for it too — the words that go out, with --text."""
        which = {"questions": [{"question": "Which hub is it for?", "header": "Bus", "multiSelect": False,
                                "options": [{"label": CONTACT, "description": ""}, {"label": "Another", "description": ""}]}]}
        words = "maps-hub; tell them the tiles are late, and don't mention the budget"
        for how in ("typed", "the hub with --card"):
            with self.subTest(how=how):
                qid = self.form(f"r-{how}", self.owner_says("Write to the hub of the tiles"), which)
                mo = self.owner_says(words) if how == "typed" else self.hub_passes(words, card=qid)
                self.assertEqual(self.st["messages"][mo].get("answers_question"), qid)
                self.ev("turn.started", liaison.NAME, src="hook", marker=mo)
                o, why = self.send(text_from=mo)
                self.assert_refused(mo, why, o)
                o, why = self.send(text_from=mo, text="the tiles are late")
                self.assertIsNone(why)
                self.assertEqual((o["basis"], o["source"], o["text"]),
                                 (mo, "owner" if how == "typed" else "hub", "the tiles are late"))
                self.st["bus"]["out"].clear()

    def test_the_hub_passing_his_words_without_card_is_words_without_to(self):
        mh = self.hub_passes("tell maps-hub the tiles are late")
        self.assertIsNone(self.st["messages"][mh].get("answers_question"))
        self.ev("turn.started", liaison.NAME, src="hook", marker=mh)
        o, why = self.send(text_from=mh)
        self.assert_refused(mh, why, o)
        o, why = self.send(text_from=mh, text="the tiles are late")
        self.assertIsNone(why)
        self.assertEqual((o["source"], o["text"]), ("hub", "the tiles are late"))

    # --- the words of it that go out, verbatim: --text-from mN --text "…" ------------------------------------------

    def test_its_words_go_verbatim_as_the_sessions(self):
        m = self.to_liaison("The owner asks to answer (his word m12): Text: «Are the tiles ready?»")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        o, why = self.send(text_from=m, text="Are the tiles ready?")
        self.assertIsNone(why)
        self.assertEqual((o["basis"], o["source"], o["text"], busstate.whose(o)),
                         (m, "maps", "Are the tiles ready?", "maps"))

    def test_in_a_turn_on_two_sessions_words_they_stay_the_sessions(self):
        m1 = self.to_liaison("Tell maps-hub: deploy is at 10:00")
        m2 = self.to_liaison("Are the tiles ready?", sender="api", bus_to=CONTACT, bus_to_via="local")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m1, also=[m2])
        o, why = self.send(text_from=m1, text="deploy is at 10:00")
        self.assertIsNone(why)
        self.assertEqual((o["source"], busstate.whose(o), o["text"]), ("maps", "maps", "deploy is at 10:00"))
        o, why = self.send(text_from=m2)                                    # the other one, by reference as before
        self.assertIsNone(why)
        self.assertEqual((o["source"], o["text"]), ("api", "Are the tiles ready?"))

    def test_the_quotes_around_them_stay_off(self):
        for said, text, out in (("Text: «Are the tiles ready?»", "«Are the tiles ready?»", "Are the tiles ready?"),
                                ("Text: \"Are the tiles ready?\"", " \"Are the tiles ready?\" ", "Are the tiles ready?"),
                                ("Ask «them» now", "«them»", "them"),
                                ("Say: the «north» tiles", "the «north» tiles", "the «north» tiles")):
            with self.subTest(text=text):
                m = self.to_liaison(said)
                self.ev("turn.started", liaison.NAME, src="hook", marker=m)
                o, why = self.send(text_from=m, text=text)
                self.assertIsNone(why)
                self.assertEqual(o["text"], out)

    def test_the_quotes_come_off_only_as_a_pair(self):
        """«A» or «B» and "A" or "B" are two quoted words, not one quote: they go whole, quotes and all. A quote of
        the same kind inside a straight pair cannot be told from its end, so the straight ones then stay too."""
        for said, text, out in (
                ("Tell them: «A» or «B»", "«A» or «B»", "«A» or «B»"),
                ("Tell them: \"A\" or \"B\"", "\"A\" or \"B\"", "\"A\" or \"B\""),
                ("Say: «the «north» tiles»", "«the «north» tiles»", "the «north» tiles"),            # nested, in order
                ("Say: \"the \"north\" tiles\"", "\"the \"north\" tiles\"", "\"the \"north\" tiles\""),
                ("Say: «say \"hi\" now»", "«say \"hi\" now»", "say \"hi\" now"),                    # the other kind
                ("Say: \"the «north» tiles\"", "\"the «north» tiles\"", "the «north» tiles"),
                ("Say: «A»» now", "«A»»", "«A»»"),                                                  # one left over
                ("Say: ««A» now", "««A»", "««A»"),
                ("Say: «A\" now", "«A\"", "«A\""),                                                  # not a pair
                ("Say: “A” now", "“A”", "“A”")):
            with self.subTest(text=text):
                m = self.to_liaison(said)
                self.ev("turn.started", liaison.NAME, src="hook", marker=m)
                o, why = self.send(text_from=m, text=text)
                self.assertIsNone(why)
                self.assertEqual(o["text"], out)
        m = self.to_liaison("Tell them: A» or «B")   # only the inside of a false pair is there: not its words
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        o, why = self.send(text_from=m, text="«A» or «B»")
        self.assertIsNone(o)
        self.assertEqual(forms.code_of(why), "text_not_in_basis", why)

    def test_they_stand_in_it_in_whole_words(self):
        """A piece of a word is not the author's words: no letter, digit or _ right before or after the text where it
        stands (\\w is Unicode: Greek too). A text that begins or ends with punctuation stands where nothing of a
        word touches that punctuation."""
        said = "Don't tell them the budget is cut. The tiles (north) are late, at 10:00. Μην πεις για τον λογαριασμό."
        for text, ok in (("udget", False), ("budget", True), ("the budget", True), ("budge", False),
                         ("is cut.", True), ("(north)", True), ("at 10:00.", True), ("0:00", False), ("10:0", False),
                         ("ογαριασμό", False), ("τον λογαριασμό", True), ("λογαριασμ", False), ("«λογαριασμό»", True),
                         ("e tiles", False), ("cut. The", True), (", at 10:00", False), ("late, at", True)):
            with self.subTest(text=text):
                m = self.to_liaison(said)
                self.ev("turn.started", liaison.NAME, src="hook", marker=m)
                o, why = self.send(text_from=m, text=text)
                if ok:
                    self.assertIsNone(why)
                    self.assertEqual(o["text"], text.strip("«»"))
                else:
                    self.assertIsNone(o)
                    self.assertEqual(forms.code_of(why), "text_not_in_basis", why)
                    self.assertIn("whole words", str(why))

    def test_a_part_to_each_hub_never_twice_to_one(self):
        """A message without --to may hold words for two hubs: a part goes to each; a second part (or the same words
        again) to the same hub is a repeat. A message that goes whole goes once, to any hub."""
        m = self.to_liaison("Tell maps-hub: deploy is at 10:00. Tell geo-hub: the tiles are late.")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        o, why = self.send(text_from=m, text="deploy is at 10:00")
        self.assertIsNone(why)
        o, why = self.send(OTHER, text_from=m, text="the tiles are late")
        self.assertIsNone(why)
        self.assertEqual((o["contact"], o["source"], o["text"]), (OTHER, "maps", "the tiles are late"))
        for contact, text in ((CONTACT, "the tiles are late"), (CONTACT, "deploy is at 10:00"),
                              (OTHER, "deploy is at 10:00")):
            with self.subTest(contact=contact, text=text):
                o, why = self.send(contact, text_from=m, text=text)
                self.assertIsNone(o)
                self.assertEqual(str(why), f"{m} is already sent (or waits for a card)")
        self.assertEqual(len(self.st["bus"]["out"]), 2)
        mt = self.to_liaison("Are the tiles ready?", bus_to=CONTACT, bus_to_via="local")   # whole: once
        self.ev("turn.started", liaison.NAME, src="hook", marker=mt)
        self.assertIsNone(self.send(text_from=mt)[1])
        self.assertEqual(str(self.send(text_from=mt)[1]), f"{mt} is already sent (or waits for a card)")

    def test_the_owners_and_the_hubs_words_without_to_go_verbatim_too(self):
        for m, source in ((self.owner_says("Tell maps-hub: the tiles are late"), "owner"),
                          (self.to_liaison("Pass to maps-hub: the tiles are late", sender="hub"), "hub")):
            with self.subTest(source=source):
                self.ev("turn.started", liaison.NAME, src="hook", marker=m)
                o, why = self.send(text_from=m, text="the tiles are late")
                self.assertIsNone(why)
                self.assertEqual((o["basis"], o["source"], o["text"]), (m, source, "the tiles are late"))

    def test_words_that_are_not_in_it_are_refused(self):
        m = self.to_liaison("Tell maps-hub: deploy is at 10:00")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        for text in ("Deploy is at 11:00", "deploy is at 10:00, and the budget is fine", "deploy  is at 10:00"):
            with self.subTest(text=text):
                o, why = self.send(text_from=m, text=text)
                self.assertIsNone(o)
                self.assertEqual(forms.code_of(why), "text_not_in_basis", why)
                self.assertIn(m, str(why))
        o, why = self.send(text_from=m, text="«»")
        self.assertIsNone(o)
        self.assertEqual(str(why), str(busstate.EMPTY_TEXT))
        self.assertEqual(self.st["bus"]["out"], {})

    def test_with_a_message_written_with_to_both_are_refused(self):
        m = self.to_liaison("Are the tiles ready?", bus_to=CONTACT, bus_to_via="local")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        o, why = self.send(text_from=m, text="Are the tiles ready?")
        self.assertIsNone(o)
        self.assert_whole(m, why)
        self.assertEqual(self.st["bus"]["out"], {})

    def assert_whole(self, mid, why):
        """The refusal says why: this message goes whole (both flags are there: not "one of these is needed")."""
        self.assertEqual(forms.code_of(why), "basis_whole", why)
        self.assertIn(f"hub bus send {CONTACT} --text-from {mid} without --text", str(why))
        self.assertNotIn("one of these is needed", str(why))

    def test_its_words_carry_no_files_from_another_message(self):
        """Files go by --text-from with the words written for that hub (--to), or by --files-from with the liaison's
        own --text: the words of a message without --to take none from another."""
        m = self.to_liaison("Tell maps-hub: deploy is at 10:00")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        o, why = self.send(text_from=m, text="deploy is at 10:00", files_from=m)
        self.assertIsNone(o)
        self.assertIn("--files-from goes with your own --text", str(why))

    def test_with_the_owners_answer_to_its_question_both_are_refused(self):
        m = self.to_liaison("Are the tiles ready?", bus_to=CONTACT, bus_to_via="local")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        self.assertIsNone(self.ev("permission.requested", liaison.NAME, src="hook", request_id="r1",
                                  tool="AskUserQuestion", interactive=True, input=FORM))
        self.ev("turn.ended", liaison.NAME, src="hook")
        mo = self.owner_says("Are the tiles of the north ready?")
        self.ev("turn.started", liaison.NAME, src="hook", marker=mo)
        o, why = self.send(text_from=mo, text="Are the tiles of the north ready?")
        self.assertIsNone(o)
        self.assert_whole(mo, why)


class AnEarlierCoresJournal(Stand, unittest.TestCase):
    """A journal folds by the rules of the core that wrote it: an earlier core (no bus_verbatim in core.started) sent a
    message without --to whole by --text-from and took one of the two flags only; a replay of its journal does the same.
    A core of these rules marks its start, and a core rolled back to an earlier one folds by the earlier rules again."""
    MARK = {}

    def test_an_earlier_core_sent_a_message_without_to_whole(self):
        m = self.to_liaison("Tell maps-hub: deploy is at 10:00")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        o, why = self.send(text_from=m)
        self.assertIsNone(why)
        self.assertEqual((o["basis"], o["source"], o["text"]), (m, "maps", "Tell maps-hub: deploy is at 10:00"))

    def test_an_earlier_core_took_one_of_the_two_flags(self):
        m = self.to_liaison("Tell maps-hub: deploy is at 10:00")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        o, why = self.send(text_from=m, text="deploy is at 10:00")
        self.assertIsNone(o)
        self.assertEqual(str(why), str(busstate.TEXT_ONE_OF))

    def test_the_mark_turns_the_rules_on_and_a_rollback_off(self):
        m = self.to_liaison("Tell maps-hub: deploy is at 10:00")
        self.ev("turn.started", liaison.NAME, src="hook", marker=m)
        self.ev("core.started", None, src="core", bus_verbatim=1)
        o, why = self.send(text_from=m)
        self.assertIsNone(o)
        self.assertEqual(forms.code_of(why), "basis_without_to", why)
        self.ev("core.started", None, src="core")   # rolled back to an earlier core
        o, why = self.send(text_from=m)
        self.assertIsNone(why)
        self.assertEqual(o["text"], "Tell maps-hub: deploy is at 10:00")

    def test_this_core_marks_its_start(self):
        fake = types.SimpleNamespace(app_release=lambda: None, host=None)
        self.assertEqual(daemon.Hub.started_data(fake).get("bus_verbatim"), 1)


class TheFrame(unittest.TestCase):
    """The frame of another hub's words a session gets says how to answer (hub send liaison --to) and no more: a line
    about notes for the liaison made sessions send it a second note beside their answer. The core's refusal
    (basis_without_to) and the --to line of `hub send --help` carry it."""

    def test_the_frame_has_no_line_about_notes_for_the_liaison(self):
        item = {"contact": CONTACT, "agent_from": "maps", "text": "Are the tiles ready?", "thread": "t1"}
        for direct in (False, True):
            out = liaison.passed(item, "bus-1", direct=direct)
            self.assertIn(f"hub send liaison --to {CONTACT}", out)
            self.assertNotIn("notes for the liaison", out)
            self.assertNotIn("without --to", out)
        for lang in ("en", "ru"):
            self.assertNotIn("core.liaison.passed_to_only", i18n.catalog(lang))
        self.assertIn("notes for the liaison — a separate message without --to", clihelp.load().render(["send"]))


class Usage(unittest.TestCase):
    """The help names the pair: `hub bus --help` and the usage a wrong `hub bus` prints both carry its line."""
    LINE = i18n.t("cli.bus.usage_text_part")

    def test_the_help_of_hub_bus_names_text_from_with_text(self):
        self.assertIn("--text-from mN --text", self.LINE)
        self.assertIn(self.LINE, clihelp.load().render(["bus"]))

    def test_the_usage_of_a_wrong_hub_bus_names_it_too(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = buscli.main(["no-such-command"], lambda *a, **k: 1, lambda: reducer.empty(), "/nonexistent",
                               rejected={}, note=lambda t, d: None, idle=lambda: None)
        self.assertEqual(code, 2)
        self.assertIn(self.LINE, out.getvalue())


if __name__ == "__main__":
    unittest.main()
