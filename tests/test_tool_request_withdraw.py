"""A risky tool asked at a task's start (`hub task run --tools`) waits for the owner. A request nobody needs any more
hung on him: the executor that no longer needs the tool, or whoever raised it, withdraws it
(`hub tools request --withdraw`), nobody else decides it for the owner."""
import tests  # noqa: F401 — keep the machine's settings out
import unittest

from core import executors, owner, reducer
from tests.test_executors import OWNER, by

CATALOG = {"mail": {"kind": "mcp", "risk": ["owner-data"]}}
QID = "q:teams-ask:tool:mail"


class ToolRequestWithdraw(unittest.TestCase):
    def setUp(self):
        self.st, self.seq, self.actions = reducer.empty(), 0, []
        self.ev("session.requested", "hub", cwd="/h", session_id="s-hub", kind="hub", **OWNER)
        self.ev("session.requested", "other", cwd="/o", session_id="s-o", role="agent", **OWNER)
        self.ev("session.started", "other")
        self.ev("catalog.loaded", tools=CATALOG)
        self.ev("session.started", "hub")

    def ev(self, type, entity=None, **data):
        self.seq += 1
        self.st, acts, why = reducer.reduce(self.st, {"seq": self.seq, "ts": 1000 + self.seq, "type": type,
                                                      "entity": entity, "data": data})
        self.actions += acts
        return why

    def raise_it(self, task="read the client's letter\nand answer it"):
        self.assertIsNone(self.ev("task.run_requested", "teams-ask", task=task, tools=["mail"], **by("hub")))
        for type, entity, data in executors.events_for(self.st, "teams-ask", self.st["runs"]["teams-ask"], cwd="/sb",
                                                       worktree=None, repo_tools=()):
            self.assertIsNone(self.ev(type, entity, **data), (type, data))
        self.ev("session.started", "teams-ask")
        return self.st["sessions"]["teams-ask"]

    def open(self):
        return [q[0] for q in owner.questions(self.st)]

    def test_the_executor_withdraws_its_own_request(self):
        self.raise_it()
        self.assertIn(QID, self.open())
        msgs = len(self.st["messages"])
        self.assertIsNone(self.ev("tools.denied", "teams-ask", tool="mail", withdrawn=True, reason="not needed",
                                  **by("teams-ask")))
        (req,) = self.st["sessions"]["teams-ask"]["requests"]
        self.assertEqual((req["state"], req["reason"], req.get("withdrawn")), ("denied", "not needed", True))
        self.assertNotIn(QID, self.open())
        # it knows what it did: no "refused" message back to it
        self.assertFalse([m for m in list(self.st["messages"].values())[msgs:] if m["session"] == "teams-ask"])

    def test_whoever_raised_it_withdraws_it_when_it_sleeps(self):
        self.raise_it()
        self.assertIsNone(self.ev("session.stop_requested", "teams-ask", **by("hub")))
        acts = len(self.actions)
        self.assertIsNone(self.ev("tools.denied", "teams-ask", tool="mail", withdrawn=True, **by("hub")))
        self.assertNotIn(QID, self.open())
        self.assertFalse([a for a in self.actions[acts:] if a.get("session") == "teams-ask"])   # does not wake it

    def test_another_session_does_not_withdraw_it(self):
        self.raise_it()
        self.assertEqual(self.ev("tools.denied", "teams-ask", tool="mail", withdrawn=True, **by("other")),
                         "waits for the owner")
        self.assertIn(QID, self.open())

    def test_a_plain_refusal_still_waits_for_the_owner(self):
        self.raise_it()
        self.assertEqual(self.ev("tools.denied", "teams-ask", tool="mail", **by("teams-ask")), "waits for the owner")
        self.assertEqual(self.ev("tools.denied", "teams-ask", tool="mail", **by("hub")), "waits for the owner")
        self.assertIn(QID, self.open())

    def test_nothing_to_withdraw(self):
        self.raise_it()
        self.assertIsNone(self.ev("tools.denied", "teams-ask", tool="mail", withdrawn=True, **by("teams-ask")))
        self.assertEqual(self.ev("tools.denied", "teams-ask", tool="mail", withdrawn=True, **by("teams-ask")),
                         "no open request")


if __name__ == "__main__":
    unittest.main()
