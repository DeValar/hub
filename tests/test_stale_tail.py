"""A card a session named in its last answer and that closed since: the core says so with the input of its next turn.
A session ended three short turns in a row with "Waits for you: qN" of another session's card the owner had answered a
minute before (the rule to check `hub show qN` first is followed in one turn of five); one line from the core says it
instead. Only a card the core knows closed (an open or unknown number is never named), once per answer, not after
/clear; the same for a card on connecting a tool, named by the tool."""
import tests  # noqa: F401 — do not see the machine's settings
import unittest

from core import forms, owner, questions, reducer

OWNER = {"channel": "web", "owner": True}
NOTE = "your previous answer named"
CATALOG = {"tiles@geo": {"kind": "plugin", "risk": ["code"], "plugin_name": "tiles", "description": "tile hooks"},
           "sheets": {"kind": "mcp", "risk": ["owner-data"], "description": "the owner's tables"}}


def by(name):
    return {"channel": "session", "owner": False, "sender": name}


class StaleTail(unittest.TestCase):
    def setUp(self):
        self.st, self.seq, self.ts, self.typed = reducer.empty(), 100, 1000, {}   # a card is q<seq>, two digits and more
        self.ev("catalog.loaded", None, tools=CATALOG)
        for name, kind in (("hub", "hub"), ("maps", None), ("infra", None)):
            self.ev("session.requested", name, cwd=f"/{name}", session_id=f"s-{name}",
                    **({"kind": kind} if kind else {}), **OWNER)
            self.ev("session.started", name)

    def ev(self, type, entity=None, ts=None, **data):
        self.seq += 1
        self.ts = ts or self.ts + 1
        self.st, actions, why = reducer.reduce(self.st, {"seq": self.seq, "ts": self.ts, "type": type, "entity": entity,
                                                         "data": data})
        for a in actions:
            if a.get("do") == "type":
                self.typed[a["message"]] = a["text"]
        return why

    def ask(self, session="infra", question="A new bucket and a key for the tile cache?"):
        rid = f"r{self.seq}"
        self.ev("turn.started", session, marker=None, prompt_head="x")
        self.ev("permission.requested", session, request_id=rid, tool="AskUserQuestion", interactive=True,
                input={"questions": [{"question": question, "header": "Bucket",
                                      "options": [{"label": "Yes"}, {"label": "No"}]}]})
        self.ev("turn.result", session, text="asked")
        self.ev("turn.stopped", session)
        return self.st["sessions"][session]["asks"][-1]["id"], rid, question

    def answer(self, card, session="infra"):
        qid, rid, question = card
        self.assertIsNone(self.ev("permission.answered", session, request_id=rid, behavior="allow",
                                  answers={question: "Yes"}, **OWNER))

    def turn(self, text, session="maps", sender="hub", **data):
        """A message to the session; its turn ends with text. Returns what the session received."""
        self.assertIsNone(self.ev("message.received", None, to=session, text="go on", **by(sender)))
        mid = f"m{self.seq}"
        got = self.typed.get(mid)
        self.ev("turn.started", session, marker=mid)
        self.ev("turn.result", session, text=text, **data)
        self.ev("turn.stopped", session)
        return got

    def test_another_sessions_card_answered_after_the_answer_named_it(self):
        card = self.ask()
        self.turn(f"The bucket is with infra.\n\nWaits for you: {card[0]} — a new bucket and a key.")
        self.answer(card)
        got = self.turn("Done.")
        self.assertIn(NOTE, got)
        self.assertIn(f"{card[0]}, the owner answered it", got)
        self.assertNotIn(NOTE, self.turn("Done again."))   # said once

    def test_an_open_card_gets_no_line(self):
        card = self.ask()
        self.turn(f"Waits for you: {card[0]}.")
        self.assertNotIn(NOTE, self.turn("Still waiting."))
        # it closes later: the next answer that named it hears it
        self.turn(f"Waits for you: {card[0]}.")
        self.answer(card)
        self.assertIn(card[0], self.turn("x").split(NOTE)[-1])

    def test_several_cards_only_the_closed_ones(self):
        answered, withdrawn, still = self.ask(), self.ask(question="Which region?"), self.ask(question="Rename it?")
        self.turn(f"Waits for you: {answered[0]}, {withdrawn[0]}, {still[0]} and q999999 (not a card of this hub).")
        self.answer(answered)
        self.assertIsNone(self.ev("question.withdrawn", "infra", id=withdrawn[0], why="settled", **by("infra")))
        got = self.turn("x")
        self.assertIn(f"cards {NOTE}", got)
        self.assertIn(f"{answered[0]}, the owner answered it; {withdrawn[0]}, withdrawn", got)
        self.assertNotIn(still[0], got)
        self.assertNotIn("q999999", got)

    def test_an_answer_without_cards_gets_no_line(self):
        card = self.ask()
        self.turn(f"Waits for you: {card[0]}.")
        self.turn("Nothing waits for you.")
        self.answer(card)
        self.assertNotIn(NOTE, self.turn("x"))

    def test_the_answer_to_the_card_itself_needs_no_line(self):
        rid = "own"
        self.ev("turn.started", "maps", marker=None, prompt_head="x")
        self.ev("permission.requested", "maps", request_id=rid, tool="AskUserQuestion", interactive=True,
                input={"questions": [{"question": "Merge?", "options": [{"label": "Yes"}, {"label": "No"}]}]})
        self.ev("turn.result", "maps", text="asked")
        self.ev("turn.stopped", "maps")
        qid = self.st["sessions"]["maps"]["asks"][-1]["id"]
        self.ev("turn.started", "maps", marker=None, prompt_head="x")
        self.ev("turn.result", "maps", text=f"Waits for you: {qid}, merge?")
        self.ev("turn.stopped", "maps")
        self.ev("permission.answered", "maps", request_id=rid, behavior="allow", answers={"Merge?": "Yes"}, **OWNER)
        answer = next(m for m in self.st["messages"].values() if m.get("answers_question") == qid)
        self.assertNotIn(NOTE, self.typed[answer["id"]])
        self.assertNotIn("tail_named", self.st["sessions"]["maps"])

    def test_dismissed_and_expired(self):
        dismissed, expired = self.ask(), self.ask(question="Which region?")
        self.turn(f"Waits for you: {dismissed[0]}, {expired[0]}.")
        self.ev("question.dismissed", "infra", request_id=dismissed[1], **OWNER)
        self.ts += owner.ASK_TTL
        got = self.turn("x")
        self.assertIn(f"{dismissed[0]}, the owner closed it unanswered; {expired[0]}, expired unanswered", got)

    def test_after_clear_no_line_after_compaction_the_line(self):
        card = self.ask()
        self.turn(f"Waits for you: {card[0]}.")
        self.answer(card)
        self.ev("session.compacted", "maps", ok=True)
        self.assertIn(NOTE, self.turn("x"))
        self.turn(f"Waits for you: {card[0]}.")
        self.ev("session.started", "maps", source="clear", session_id="s-maps-2")
        self.assertNotIn(NOTE, self.turn("x"))

    def test_a_command_does_not_take_it(self):
        card = self.ask()
        self.turn(f"Waits for you: {card[0]}.")
        self.answer(card)
        self.ev("message.received", None, to="maps", text="/cost", command=True, **OWNER)
        cmd = f"m{self.seq}"
        self.assertNotIn(NOTE, self.typed[cmd])
        self.ev("turn.result", "maps", text="cost: 1", turns=0)   # a built-in command: no answer of the model
        self.assertIn(NOTE, self.turn("x"))

    def test_a_failed_turn_keeps_nothing_twice(self):
        card = self.ask()
        self.turn(f"Waits for you: {card[0]}.")
        self.answer(card)
        self.assertIn(NOTE, self.turn("API error", is_error=True))
        self.assertNotIn(NOTE, self.turn("x"))

    def test_a_codex_session(self):
        self.st["codex"] = {**(self.st.get("codex") or {}), "host": True, "whole": True}
        card = self.ask()
        self.turn(f"Waits for you: {card[0]}.", engine="codex", turns=1)
        self.answer(card)
        self.assertIn(NOTE, self.turn("x", engine="codex", turns=1))

    def test_a_tool_card_named_by_the_tool(self):
        self.ev("tools.requested", "infra", tool="tiles@geo", why="the cache", **by("infra"))
        self.ev("tools.granted", "infra", tool="tiles@geo", **by("hub"))   # risky: the owner decides
        self.turn("Waits for you: a yes to connect `tiles@geo` to infra.")
        self.assertNotIn(NOTE, self.turn("Waits for you: a yes to connect `tiles@geo` to infra."))   # still waits
        self.assertIsNone(self.ev("tools.approved", "infra", tool="tiles@geo", **OWNER))
        got = self.turn("x")
        self.assertIn("the card to connect tiles@geo to infra, connected", got)

    def test_a_tool_never_put_to_the_owner_is_not_named(self):
        self.turn("I use tiles@geo for the cache.")
        self.assertNotIn(NOTE, self.turn("x"))

    def test_a_tool_is_named_as_a_whole_word(self):
        for text, told in (("Exported the spreadsheets.", False), ("The export is on sheets.example.com/x.", False),
                           ("Waits for you: a yes to connect sheets.", True)):
            self.ev("tools.requested", "infra", tool="sheets", why="the report", **by("infra"))
            self.ev("tools.granted", "infra", tool="sheets", **by("hub"))
            self.assertIsNone(self.ev("message.received", None, to="maps", text="go on", **by("hub")))
            self.ev("turn.started", "maps", marker=f"m{self.seq}")
            self.assertIsNone(self.ev("tools.approved", "infra", tool="sheets", **OWNER))   # during the naming turn
            self.ev("turn.result", "maps", text=text)
            self.ev("turn.stopped", "maps")
            self.assertEqual(NOTE in self.turn("x"), told, text)
            self.ev("tools.revoked", "infra", tool="sheets", **OWNER)

    def test_a_card_closed_before_the_naming_turn_is_known_to_it(self):
        """"As you chose in qN" names a decided card: the session saw it decided, no line."""
        card = self.ask()
        self.answer(card)
        self.turn(f"As you chose in {card[0]}, I merged the branch.")
        self.assertNotIn(NOTE, self.turn("x"))

    def test_a_card_closed_during_the_naming_turn(self):
        """The live case: the owner answered while the turn that named the card ran — a second before its result."""
        card = self.ask()
        self.assertIsNone(self.ev("message.received", None, to="maps", text="go on", **by("hub")))
        self.ev("turn.started", "maps", marker=f"m{self.seq}")
        self.answer(card)
        self.ev("turn.result", "maps", text=f"Waits for you: {card[0]} — a new bucket and a key.")
        self.ev("turn.stopped", "maps")
        self.assertIn(f"{card[0]}, the owner answered it", self.turn("x"))

    def test_a_form_in_the_naming_turn_does_not_move_its_start_and_its_own_card_is_not_named(self):
        """A form answered mid-turn moves the session's state time, not the turn's start; the form's own card the
        session hears answered in its turn — no line for it."""
        card, own = self.ask(), self.ask(session="maps", question="Merge?")
        self.assertIsNone(self.ev("message.received", None, to="maps", text="go on", **by("hub")))
        self.ev("turn.started", "maps", marker=f"m{self.seq}")
        self.answer(card)
        self.answer(own, session="maps")   # its answer is a message to it, after this turn
        self.ev("dialog.opened", "maps", waitingFor="permission")
        self.ev("dialog.closed", "maps")
        self.assertGreater(self.st["sessions"]["maps"]["since"], self.st["sessions"]["maps"]["turn_ts"])
        self.ev("turn.result", "maps", text=f"Waits for you: {card[0]}, {own[0]}.")
        self.ev("turn.stopped", "maps")
        answer = next(m for m in self.st["messages"].values() if m.get("answers_question") == own[0])
        got = self.typed[answer["id"]]
        self.assertIn(f"{card[0]}, the owner answered it", got)
        self.assertNotIn(f"{own[0]}, the owner", got)

    def test_its_own_card_closed_by_another_is_not_named(self):
        """The core tells a session of its own card's closing itself (withdrawn by the hub, dismissed, expired)."""
        own = self.ask(session="maps", question="Merge?")
        self.turn(f"Waits for you: {own[0]}.")
        typed = set(self.typed)
        self.assertIsNone(self.ev("question.withdrawn", "maps", id=own[0], why="settled", **by("hub")))
        self.turn("x")
        later = [t for m, t in self.typed.items() if m not in typed]
        self.assertTrue(later)
        self.assertFalse([t for t in later if NOTE in t])

    def test_a_card_the_session_closed_itself(self):
        card = self.ask()
        self.assertIsNone(self.ev("message.received", None, to="hub", text="go on", **by("maps")))
        self.ev("turn.started", "hub", marker=f"m{self.seq}")
        self.assertIsNone(self.ev("question.withdrawn", "infra", id=card[0], why="settled", **by("hub")))
        self.ev("turn.result", "hub", text=f"Withdrew {card[0]}: settled.")
        self.ev("turn.stopped", "hub")
        self.assertNotIn(NOTE, self.turn("x", session="hub", sender="maps"))

    def test_a_service_turn_keeps_the_last_answer(self):
        card = self.ask()
        self.turn(f"Waits for you: {card[0]}.")
        reducer.new_message(self.st, "m900x7", "maps", "Lessons of the executor", self.ts, origin=forms.ORIGIN_CORE,
                            lessons_of="maps-x")
        self.ev("catalog.loaded", None, tools=CATALOG)   # any event: the queue types it
        self.ev("turn.started", "maps", marker="m900x7")
        self.ev("turn.result", "maps", text="Recorded the lessons.")
        self.ev("turn.stopped", "maps")
        self.answer(card)
        self.assertIn(NOTE, self.turn("x"))

    def test_a_silent_result_keeps_the_last_answer(self):
        """A quiet check ("—") or a turn with no text says nothing to the owner: the answer the session repeats is still
        the one before it."""
        card = self.ask()
        self.turn(f"Waits for you: {card[0]}.")
        self.turn("—")
        self.turn("")
        self.answer(card)
        self.assertIn(NOTE, self.turn("x"))

    def test_a_requeued_message_keeps_its_note(self):
        first, second = self.ask(), self.ask(question="Which region?")
        self.turn(f"Waits for you: {first[0]}, {second[0]}.")
        self.answer(first)
        self.assertIsNone(self.ev("message.received", None, to="maps", text="go on", **by("hub")))
        mid = f"m{self.seq}"
        self.assertIn(f"{first[0]}, the owner answered it", self.typed.pop(mid))
        reducer._msg_move(self.st["messages"][mid], "_requeue", self.ts)   # typing failed: back to the queue
        self.assertIsNone(self.ev("question.withdrawn", "infra", id=second[0], why="settled", **by("infra")))
        again = self.typed[mid]
        self.assertIn(f"{first[0]}, the owner answered it", again)
        self.assertNotIn(second[0], again)   # it closed after: the next turn hears it
        self.ev("turn.started", "maps", marker=mid)
        self.ev("turn.result", "maps", text="x", is_error=True)
        self.ev("turn.stopped", "maps")
        self.assertIn(f"{second[0]}, withdrawn", self.turn("y"))

    def test_a_message_moved_to_another_session_goes_without_it(self):
        msg = {"session": "hub", "stale_tail": {"to": "maps", "text": "\n\n(The core: …)"}}
        self.assertEqual(reducer._stale_text(msg), "")
        self.assertEqual(reducer._stale_text({**msg, "session": "maps"}), "\n\n(The core: …)")


class Closed(unittest.TestCase):
    """questions.closed reads a card as `hub show qN` does (views.card_state)."""

    def test_a_deputys_answer_is_an_answer(self):
        st = {"sessions": {"maps": {"state": "idle", "asks": [], "answered": [
            {"id": "q500", "how": "withdrawn", "deputy": "lead", "by": "maps", "ts": 5}]}}}
        self.assertEqual(questions.closed(st, "q500", 10), ("answered", "lead", 5, "maps"))

    def test_a_removed_sessions_card_is_closed(self):
        st = {"sessions": {"maps": {"state": "removed", "since": 7, "asks": [{"id": "q501", "since": 1}]}}}
        self.assertEqual(questions.closed(st, "q501", 10), ("closed", None, 7, "maps"))

    def test_an_expired_card_is_expired_with_the_registry_on_too(self):
        st = {"owner": {"question_days": 3}, "questions": {"q503": {"session": "maps", "state": "closed", "closed_ts": 9}},
              "sessions": {"maps": {"state": "idle", "asks": [{"id": "q503", "since": 1}]}}}
        self.assertEqual(questions.closed(st, "q503", 1 + owner.ASK_TTL + 5)[:3], ("expired", None, 1 + owner.ASK_TTL))

    def test_an_unknown_number_is_not_closed(self):
        self.assertIsNone(questions.closed({"sessions": {"maps": {"state": "idle"}}}, "q502", 10))


if __name__ == "__main__":
    unittest.main()
