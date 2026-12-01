"""The owner answered a session's card in their own words — none of its options: in that same turn the session puts up
no new card. The core refuses the form with a hint: answer in text; a choice still needed — one line at the end, "A or
B?", they answer with a word. Their pick of an option and "Need more context" (that rule asks again by a card) set no
such mark; it lives until the turn's result.

Event shapes are as in the journal of 27–30.11 (texts are neutral): a session asked a card, the owner answered it with
a question or a remark of their own ("why that, I have my own password", "and does it work on the stage?", "more
context" typed by hand), and the session, in the turn on those words, put up the next card on the same matter — a
chain of 2–7 cards (owner decision: answer in text first). A control: a pick of an option and the "Need more context"
button go on with a card as before."""
import tests  # noqa: F401 — keep the machine's settings out
import unittest

from core import owner, reducer

OWNER = {"channel": "web", "owner": True}
KEY = {"questions": [{"question": "Whose key does the button use?", "multiSelect": False,
                      "options": [{"label": "My key"}, {"label": "A service account"}]}]}
WHERE = {"questions": [{"question": "Where to put the key?", "multiSelect": True,
                        "options": [{"label": "Secrets"}, {"label": "The server"}, {"label": "Not now"}]},
                       {"question": "Ask the other team where the setting lives?",
                        "options": [{"label": "Send"}, {"label": "Do not"}]}]}
OTHER = {"questions": [{"question": "Close the old ticket too?", "options": [{"label": "Close"}, {"label": "Keep"}]}]}


class NoCardAfterWords(unittest.TestCase):
    def setUp(self):
        self.st, self.seq, self.actions = reducer.empty(), 0, []
        for n, kind in (("hub", "hub"), ("maps", "work")):
            self.ev("session.requested", n, cwd="/w", session_id=f"s-{n}", kind=kind, **OWNER)
            self.ev("session.started", n)
        self.card("r1", KEY, turn=True)
        self.ev("turn.result", "maps", text="Asked whose key")
        self.q1 = self.asks()[0]

    def ev(self, type, entity=None, **data):
        self.seq += 1
        self.st, acts, why = reducer.reduce(self.st, {"seq": self.seq, "ts": 1000 + self.seq, "type": type,
                                                      "entity": entity, "data": data})
        self.actions += acts
        return why

    def asks(self, name="maps"):
        return [a["id"] for a in self.st["sessions"][name].get("asks") or []]

    def card(self, rid, q, turn=False, name="maps"):
        """The session puts up a card; what the core answered the form (the refusal's text, or "shown as a card")."""
        if turn:
            self.ev("turn.started", name, marker=None, prompt_head="x")
        self.actions = []
        self.ev("permission.requested", name, request_id=rid, tool="AskUserQuestion", interactive=True, input=q)
        (resp,) = [a["response"] for a in self.actions if a.get("do") == "respond" and a.get("request_id") == rid]
        self.assertEqual(resp["behavior"], "deny")   # a card never holds the turn
        return resp["message"]

    def words(self, text, name="maps"):
        """The owner's ordinary message to the session with its card open: the answer to it; the turn on it starts."""
        self.ev("message.received", None, to=name, text=text, **OWNER)
        mid = f"m{self.seq}"
        self.assertEqual(self.st["messages"][mid].get("answers_question"), self.q1)
        self.ev("turn.started", name, marker=mid, prompt_head=text[:40])
        return mid

    def form(self, answers, rid="r1", name="maps"):
        """The owner's answer in the card itself (the page, Telegram); the turn on the core's message with it starts."""
        self.assertIsNone(self.ev("permission.answered", name, request_id=rid, behavior="allow", answers=answers, **OWNER))
        mid = f"m{self.seq}"
        self.ev("turn.started", name, marker=mid, prompt_head="answer")
        return mid

    def refused(self, said):
        self.assertIn(reducer.CARD_AFTER_WORDS.format(qid=self.q1), said)
        self.assertEqual(self.asks(), [], "no new card for the owner")

    def shown(self, said, n=1):
        self.assertIn("is shown to the owner as a card", said)
        self.assertEqual(len(self.asks()), n)

    # --- the owner's own words ------------------------------------------------------------------------------------
    def test_a_question_of_theirs_in_words_gets_text_not_the_next_card(self):
        # from the journal: a card -> "why that, I have my own password" -> the next card in the same turn
        self.words("why that, I have my own password")
        self.refused(self.card("r2", KEY))

    def test_more_context_typed_by_hand_is_their_words(self):
        # from the journal: a card -> "more context" typed -> the next card; the button is the core's standard answer, a
        # typed phrase of theirs is not
        self.words("more context")
        self.refused(self.card("r2", KEY))

    def test_own_words_in_the_card_itself_are_words_too(self):
        self.form({"Whose key does the button use?": "and does my key work on the stage?"})
        self.refused(self.card("r2", KEY))

    def test_a_pick_with_their_comment_is_their_words(self):
        # the page's "pick — comment" (a comment from the session's field with every question picked)
        self.form({"Whose key does the button use?": "My key — but only on the stage first"})
        self.refused(self.card("r2", KEY))

    def test_a_decision_in_words_with_a_card_about_something_else_is_text_too(self):
        # from the journal: "Send it to them through the liaison" in words, then a card on another matter in
        # the same turn: the session asks that one with a line "A or B?"
        self.words("Use my key, delete the service account")
        self.refused(self.card("r2", OTHER))

    def test_the_refusal_says_what_to_do_instead(self):
        self.words("why that?")
        said = self.card("r2", KEY)
        self.assertIn("in text", said)
        self.assertIn("\"A or B?\"", said)

    def test_the_whole_turn_keeps_the_mark_until_its_result(self):
        self.words("why that?")
        self.refused(self.card("r2", KEY))
        self.refused(self.card("r3", OTHER))   # a second try in the same turn
        self.ev("turn.result", "maps", text="Answered in text")
        # the next turn on another session's letter: a card is a card again
        self.ev("message.received", None, to="maps", text="the stage is up", channel="session", sender="hub")
        self.ev("turn.started", "maps", marker=f"m{self.seq}", prompt_head="the stage is up")
        self.shown(self.card("r4", KEY))

    def test_a_built_in_command_result_is_not_the_end_of_the_turn(self):
        self.words("why that?")
        self.ev("turn.result", "maps", text="", turns=0)
        self.refused(self.card("r2", KEY))

    def test_their_next_words_with_no_card_open_let_a_card_through(self):
        self.words("why that?")
        self.ev("turn.result", "maps", text="Because …  My key or a service account?")
        self.ev("message.received", None, to="maps", text="let me think, and what else is left?", **OWNER)
        self.ev("turn.started", "maps", marker=f"m{self.seq}", prompt_head="let me think")
        self.shown(self.card("r2", OTHER))

    def test_a_reply_to_a_line_with_the_card_open_is_their_words_on_it(self):
        # from the journal: a card -> a reply in Telegram to an earlier line ("check, if all is done we can close it") ->
        # the next card; a card -> a reply to the session's result ("where does that number come from?") -> the next
        # card: the core does not take a reply as the answer (the card stays open), the session withdrew
        # its card and put up the next one in the same turn
        self.ev("message.received", None, to="maps", text="where does that account come from?", reply_to="m3", **OWNER)
        mid = f"m{self.seq}"
        self.assertIsNone(self.st["messages"][mid].get("answers_question"))
        self.assertEqual(self.asks(), [self.q1])   # not an answer: the card stays
        self.ev("turn.started", "maps", marker=mid, prompt_head="where")
        self.ev("question.withdrawn", "maps", id=self.q1, why="replaced", channel="session", owner=False, sender="maps")
        self.refused(self.card("r2", KEY))

    def test_a_reply_that_is_an_option_is_a_pick(self):
        self.ev("message.received", None, to="maps", text="A service account", reply_to="m3", **OWNER)
        self.ev("turn.started", "maps", marker=f"m{self.seq}", prompt_head="A service account")
        self.shown(self.card("r2", OTHER), n=2)

    def test_words_relayed_by_the_hub_for_the_card_are_their_words(self):
        # the owner wrote to the hub; the hub passed them on naming the card (`hub send maps --for mN --card qN`)
        self.ev("message.received", None, to="hub", text="whose account is that, by the way?", **OWNER)
        word = f"m{self.seq}"
        self.ev("message.received", None, to="maps", text="whose account is that?", channel="session", sender="hub",
                card=self.q1, **{"for": word})
        mid = f"m{self.seq}"
        self.assertEqual(self.st["messages"][mid].get("answers_question"), self.q1)
        self.ev("turn.started", "maps", marker=mid, prompt_head="whose")
        self.refused(self.card("r2", KEY))

    # --- the control: a pick and "Need more context" go on with a card ---------------------------------------------
    def test_a_pick_lets_a_card_on_another_matter_through(self):
        self.form({"Whose key does the button use?": "My key"})
        self.shown(self.card("r2", OTHER))

    def test_the_label_typed_in_words_is_a_pick(self):
        self.words("My key")
        self.shown(self.card("r2", OTHER))

    def test_several_picked_options_are_a_pick(self):
        self.ev("turn.started", "maps", marker=None, prompt_head="x")
        self.card("r2", WHERE)
        self.ev("turn.result", "maps", text="Asked where")
        self.form({"Where to put the key?": "Secrets, The server", "Ask the other team where the setting lives?": "Send"},
                  rid="r2")
        self.shown(self.card("r3", OTHER), n=2)   # the first card is still open

    def test_need_more_context_asks_again_by_a_card(self):
        self.form({"Whose key does the button use?": owner.MORE_CONTEXT})
        self.shown(self.card("r2", KEY))

    def test_need_more_context_with_files_attached_asks_again_by_a_card(self):
        self.form({"Whose key does the button use?": owner.MORE_CONTEXT + "\n\nAttached files:\n- /tmp/shot.png"})
        self.shown(self.card("r2", KEY))

    def test_a_declined_or_closed_card_is_no_words(self):
        self.assertIsNone(self.ev("permission.answered", "maps", request_id="r1", behavior="deny", **OWNER))
        self.ev("turn.started", "maps", marker=f"m{self.seq}", prompt_head="declined")
        self.shown(self.card("r2", OTHER))

    def test_the_liaisons_send_card_is_the_gate_of_the_bus_and_stays(self):
        from core import liaison
        self.ev("session.requested", liaison.NAME, cwd="/w/l", session_id="s-l", liaison=True, role="agent",
                channel="core")
        self.ev("session.started", liaison.NAME)
        self.card("r7", OTHER, turn=True, name=liaison.NAME)
        self.ev("turn.result", liaison.NAME, text="asked")
        self.q1 = self.asks(liaison.NAME)[0]
        self.form({"Close the old ticket too?": "send it, but without the second line"}, rid="r7", name=liaison.NAME)
        self.assertTrue(self.st["sessions"][liaison.NAME].get("turn_worded"))
        self.assertIn("is shown to the owner as a card", self.card("r8", OTHER, name=liaison.NAME))

    def test_with_two_cards_open_an_option_of_the_older_one_is_a_pick(self):
        # two cards open: the words answer neither, but the exact option of the older one is a pick, not words
        self.card("r5", OTHER, turn=True)
        self.ev("turn.result", "maps", text="asked another")
        self.ev("message.received", None, to="maps", text="My key", **OWNER)
        mid = f"m{self.seq}"
        self.assertIsNone(self.st["messages"][mid].get("worded"))
        self.ev("turn.started", "maps", marker=mid, prompt_head="My key")
        self.shown(self.card("r6", OTHER), n=3)

    def test_words_on_a_card_already_gone_mark_no_other_card(self):
        self.card("r5", OTHER, turn=True)
        self.ev("turn.result", "maps", text="asked another")
        q2 = self.asks()[-1]
        self.ev("question.withdrawn", "maps", id=q2, why="replaced", channel="session", owner=False, sender="maps")
        self.ev("message.received", None, to="maps", text="close it, why ask at all", card=q2, **OWNER)
        self.assertIsNone(self.st["messages"][f"m{self.seq}"].get("worded"))

    def test_words_with_a_file_aimed_at_an_open_card_are_words_on_it(self):
        # the page names the card, but words with files are no answer to it (the card stays): still their words on it
        self.card("r5", OTHER, turn=True)
        self.ev("turn.result", "maps", text="asked another")
        self.ev("message.received", None, to="maps", text="look at this first", card=self.q1,
                attachments=[{"path": "/tmp/shot.png"}], **OWNER)
        mid = f"m{self.seq}"
        self.assertEqual(self.st["messages"][mid].get("worded"), self.q1)
        self.ev("turn.started", "maps", marker=mid, prompt_head="look")
        self.assertIn(reducer.CARD_AFTER_WORDS.format(qid=self.q1), self.card("r6", OTHER))
        self.assertEqual(len(self.asks()), 2, "no new card for the owner")

    def test_another_session_answered_in_words_does_not_mark_this_one(self):
        self.card("r9", OTHER, turn=True, name="hub")
        self.ev("turn.result", "hub", text="asked")
        self.ev("message.received", None, to="hub", text="why close it?", **OWNER)
        self.ev("turn.started", "hub", marker=f"m{self.seq}", prompt_head="why")
        self.ev("message.received", None, to="maps", text="the stage is up", channel="session", sender="hub")
        self.ev("turn.started", "maps", marker=f"m{self.seq}", prompt_head="the stage is up")
        self.shown(self.card("r2", OTHER), n=2)


class OwnWords(unittest.TestCase):
    """owner.own_words: is an answer to a card the owner's own words, not a pick of its options."""

    def test_picks_and_the_standard_answer_are_not_words(self):
        ask = {"input": WHERE}
        for answers in ({"Where to put the key?": "Secrets"}, {"Where to put the key?": "Secrets, Not now"},
                        {"Where to put the key?": "The server\n\nAttached files:\n- /tmp/a.png"},
                        {"Where to put the key?": owner.MORE_CONTEXT, "Ask the other team where the setting lives?": "Send"},
                        {}):
            with self.subTest(answers=answers):
                self.assertFalse(owner.own_words(ask, answers))

    def test_anything_else_is_words(self):
        ask = {"input": WHERE}
        for answers in ({"Where to put the key?": "Secrets, and tell me where it is"},
                        {"Where to put the key?": "Secrets", "Ask the other team where the setting lives?": "who are they?"},
                        {"Where to put the key?": "Send"},   # an option of another question
                        {"any": "secrets now"}):
            with self.subTest(answers=answers):
                self.assertTrue(owner.own_words(ask, answers))

    def test_a_label_typed_in_another_case_is_a_pick(self):
        # typed from a phone: "secrets" for "Secrets" is the option, not words of their own
        ask = {"input": WHERE}
        self.assertFalse(owner.own_words(ask, {"any": "secrets"}))
        self.assertFalse(owner.own_words(ask, {"Where to put the key?": "  the  server "}))

    def test_a_question_with_no_options_asks_for_words(self):
        self.assertFalse(owner.own_words({"input": {"questions": [{"question": "q"}]}}, {"q": "publish"}))

    def test_a_label_with_a_comma_is_one_pick(self):
        ask = {"input": {"questions": [{"question": "q", "options": [{"label": "Yes, now"}, {"label": "Later"}]}]}}
        self.assertFalse(owner.own_words(ask, {"q": "Yes, now"}))
        self.assertFalse(owner.own_words(ask, {"q": "Yes, now, Later"}))


if __name__ == "__main__":
    unittest.main()
