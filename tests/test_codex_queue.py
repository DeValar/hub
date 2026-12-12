"""A Codex session in a turn takes its whole queue into that turn (core/reducer._whole_queue): Codex takes what comes
during a turn into it and goes on for hours, so what the watchdog did not find urgent (every core note, most letters)
waited all that time and then went one per turn, oldest first (journal 12.12: a letter 3 h late, 20 turns in a row).
A Claude session keeps the watchdog's rule. A task and what its sender wrote after it wait for the end of the turn."""
import tests  # noqa: F401 — keeps the machine's settings out
import unittest

from core import reducer

OWNER = {"channel": "web", "owner": True}


def letter(sender):
    return {"channel": "session", "owner": False, "sender": sender}


class WholeQueue(unittest.TestCase):
    def setUp(self):
        self.st, self.seq, self.acts = reducer.empty(), 0, []
        self.ev("session.requested", "hub", cwd="/h", session_id="s-h", kind="hub", **OWNER)
        for n in ("a", "lead", "other"):
            self.ev("session.requested", n, cwd="/w", session_id=f"s-{n}", **OWNER)
        for n in ("hub", "a", "lead", "other"):
            self.ev("session.started", n)
        self.st["sessions"]["a"]["engine"] = "codex"
        self.ev("turn.started", "a", marker=None, prompt_head="long work")

    def ev(self, type, entity=None, **data):
        self.seq += 1
        self.st, acts, why = reducer.reduce(self.st, {"seq": self.seq, "ts": 100 + self.seq, "type": type,
                                                      "entity": entity, "data": data})
        self.acts += acts
        return why

    def msg(self, text, by=None, to="a"):
        self.assertIsNone(self.ev("message.received", None, to=to, text=text, **(letter(by) if by else OWNER)))
        return f"m{self.seq}"

    def typed(self, mid):
        return [a for a in self.acts if a.get("do") == "type" and a.get("message") == mid]

    def state(self, mid):
        m = self.st["messages"][mid]
        return m["state"], bool(m.get("injected"))

    def test_a_letter_goes_into_the_running_codex_turn(self):
        mid = self.msg("the disk is 83% full, clean your outputs", by="other")
        self.assertEqual(self.state(mid), ("delivered", True))
        (act,) = self.typed(mid)
        self.assertIn("came in the middle of your turn", act["text"])

    def test_a_claude_session_keeps_the_watchdogs_rule(self):
        self.st["sessions"]["a"]["engine"] = "claude"
        mid = self.msg("the disk is 83% full", by="other")
        self.assertEqual(self.state(mid), ("queued", False))

    def test_what_waited_before_goes_in_at_once_in_order(self):
        # the queue of a turn begun before this core: every message goes in at the next event, oldest first
        self.st["sessions"]["a"]["engine"] = "claude"
        first, second = self.msg("one", by="other"), self.msg("two", by="lead")
        self.st["sessions"]["a"]["engine"] = "codex"
        self.ev("session.gist", "other", text="busy", **letter("other"))   # any next event
        self.assertEqual((self.state(first), self.state(second)), (("delivered", True), ("delivered", True)))
        order = [a["message"] for a in self.acts if a.get("do") == "type"]
        self.assertEqual(order, [first, second])

    def test_a_task_waits_for_the_turn_and_its_senders_later_letters_wait_behind_it(self):
        self.ev("delegation.created", None, session="a", context="task", channel="session", owner=False, sender="lead")
        (task,) = [m["id"] for m in self.st["messages"].values() if m.get("delegation")]
        after = self.msg("about that task: use the new bucket", by="lead")
        other = self.msg("unrelated news", by="other")
        self.assertEqual(self.state(task), ("queued", False))
        self.assertEqual(self.state(after), ("queued", False))   # does not overtake the task it is about
        self.assertEqual(self.state(other), ("delivered", True))

    def test_not_while_the_conversation_is_compacted(self):
        self.ev("session.compacting", "a", on=True)
        mid = self.msg("news", by="other")
        self.assertEqual(self.state(mid), ("queued", False))
        self.ev("session.compacting", "a", on=False)
        self.assertEqual(self.state(mid), ("delivered", True))

    def test_not_while_the_session_asks_the_owner(self):
        self.st["sessions"]["a"]["state"] = "dialog"
        mid = self.msg("news", by="other")
        self.assertEqual(self.state(mid), ("queued", False))

    def test_the_hub_on_codex_keeps_its_queue(self):
        self.st["sessions"]["hub"]["engine"] = "codex"
        self.ev("turn.started", "hub", marker=None, prompt_head="routing")
        mid = self.msg("news", by="other", to="hub")
        self.assertEqual(self.state(mid), ("queued", False))


if __name__ == "__main__":
    unittest.main()
