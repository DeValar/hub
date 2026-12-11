"""A risky tool asked at a task's start (`hub task run --tools`) waits for the owner. A request nobody needs any more
hung on him: the executor that no longer needs the tool, or whoever raised it, withdraws it
(`hub tools request --withdraw`), nobody else decides it for the owner."""
import tests  # noqa: F401 — keep the machine's settings out
import unittest

from core import executors, i18n, owner, reducer, views
from tests.test_executors import OWNER, by
from tests import test_tool_lead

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

    def raise_it(self, task="read the client's letter\nand answer it", tools=("mail",)):
        self.assertIsNone(self.ev("task.run_requested", "teams-ask", task=task, tools=list(tools), **by("hub")))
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


    def test_the_feed_says_withdrawn_not_denied(self):
        self.raise_it()
        ev = {"seq": self.seq + 1, "ts": 2000, "type": "tools.denied", "entity": "teams-ask",
              "data": {"tool": "mail", "withdrawn": True, "reason": "not needed", **by("hub")}}
        self.assertIsNone(self.ev("tools.denied", "teams-ask", **ev["data"]))
        (_, item), = views._items(self.st, ev)
        self.assertEqual(item["text"], i18n.t("core.views.tools.withdrawn_reason", tool="mail", name="hub",
                                              reason="not needed"))

    def test_a_sleeping_executor_hears_its_raiser_withdrew_it_with_its_next_message(self):
        # parked (not retired: a retired one hears nothing until whoever raised it wakes it, as on the owner's decision)
        self.raise_it()
        self.st["sessions"]["teams-ask"]["state"] = "parked"
        mark = self.seq
        self.assertIsNone(self.ev("tools.denied", "teams-ask", tool="mail", withdrawn=True, reason="plan changed",
                                  **by("hub")))
        (note,) = [m for m in self.st["messages"].values() if m["session"] == "teams-ask"
                   and int(m["id"][1:].split("x")[0]) > mark]
        self.assertTrue(note.get("fyi"))   # rides with its next message, wakes nothing
        self.assertIn("hub withdrew your request for mail: plan changed", note["text"])

    def test_a_live_executor_hears_its_raiser_withdrew_it(self):
        self.raise_it()
        mark = self.seq
        self.assertIsNone(self.ev("tools.denied", "teams-ask", tool="mail", withdrawn=True, **by("hub")))
        (note,) = self.to("teams-ask", mark)
        self.assertIn("hub withdrew your request for mail", note["text"])

    def to(self, who, since):
        return [m for m in self.st["messages"].values() if m["session"] == who and int(m["id"][1:].split("x")[0]) > since]

    def test_the_hub_hears_a_request_it_was_asked_to_decide_is_withdrawn(self):
        for who in ("teams-ask", "other"):   # the executor itself, or the session that raised it
            with self.subTest(who):
                self.setUp()
                if who == "other":
                    self.ev("task.run_requested", "teams-ask", task="read", **by("other"))
                    for type, entity, data in executors.events_for(self.st, "teams-ask", self.st["runs"]["teams-ask"],
                                                                   cwd="/sb", worktree=None, repo_tools=()):
                        self.ev(type, entity, **data)
                    self.ev("session.started", "teams-ask")
                else:
                    self.raise_it(tools=())
                self.assertIsNone(self.ev("tools.requested", "teams-ask", tool="mail", why="the letters",
                                          **by("teams-ask")))
                mark = self.seq
                self.assertIsNone(self.ev("tools.denied", "teams-ask", tool="mail", withdrawn=True, **by(who)))
                (note,) = self.to("hub", mark)
                self.assertIn("The request of teams-ask for mail is withdrawn", note["text"])
                self.assertTrue(note.get("fyi"))   # nothing to do: an aside

    def test_the_hub_that_withdrew_it_is_not_told(self):
        self.raise_it(tools=())
        self.assertIsNone(self.ev("tools.requested", "teams-ask", tool="mail", why="the letters", **by("teams-ask")))
        mark = self.seq
        self.assertIsNone(self.ev("tools.denied", "teams-ask", tool="mail", withdrawn=True, **by("hub")))
        self.assertEqual(self.to("hub", mark), [])


class Command(unittest.TestCase):
    """bin/hub: the flags in any place — "request mail --withdraw" is not a new request with "--withdraw" as its why."""

    def facts(self, *args):
        from tests.test_clihelp import run_hub
        r, evs = run_hub("tools", "request", *args, env={"HUB_SESSION": "maps"})
        return r, [(e["type"], e["entity"], e["data"]["tool"], e["data"].get("withdrawn"), e["data"].get("reason"))
                   for e in evs]

    def test_the_flags_in_any_place(self):
        for args, want in ((("--withdraw", "mail"), ("tools.denied", "maps", "mail", True, None)),
                           (("mail", "--withdraw", "done", "without", "it"),
                            ("tools.denied", "maps", "mail", True, "done without it")),
                           (("--withdraw", "--of", "maps-a", "mail"), ("tools.denied", "maps-a", "mail", True, None)),
                           (("mail", "--of", "maps-a", "--withdraw"), ("tools.denied", "maps-a", "mail", True, None))):
            self.assertEqual(self.facts(*args)[1], [want], args)

    def test_no_tool_is_a_call_error(self):
        r, evs = self.facts("--withdraw")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(evs, [])


class LeadWithdraw(unittest.TestCase):
    """A mini-hub's executor waits for its lead (core/tools.lead_route): the card is the lead's own."""
    L = test_tool_lead.Lead   # its helpers only: inheriting would run its tests here a second time
    setUp, ev, raise_, cards, to = L.setUp, L.ev, L.raise_, L.cards, L.to

    def lead_notes(self, since):
        return [m["text"] for m in self.to("maps", since)]

    def test_the_lead_hears_its_executor_withdrew_and_may_take_its_own_card_back(self):
        self.raise_("maps-a")
        self.assertIsNone(self.ev("tools.requested", "maps-a", tool="mail", why="orders", **by("maps-a")))
        self.assertIsNone(self.ev("tools.requested", "maps", tool="mail", why="for maps-a", **by("maps")))
        self.assertIsNone(self.ev("tools.granted", "maps", tool="mail", **by("hub")))
        self.assertEqual(self.cards(), [("maps", "mail")])
        mark = self.seq
        self.assertIsNone(self.ev("tools.denied", "maps-a", tool="mail", withdrawn=True, reason="found another way",
                                  **by("maps-a")))
        (note,) = self.to("maps", mark)
        self.assertIn("The request of your executor maps-a for mail is withdrawn: found another way", note["text"])
        self.assertIn("hub tools request --withdraw mail", note["text"])
        self.assertFalse(note.get("fyi"))   # a live lead with a card on the owner: a message of its own
        self.assertEqual(self.cards(), [("maps", "mail")])   # the lead's card is the lead's to take back
        self.assertIsNone(self.ev("tools.denied", "maps", tool="mail", withdrawn=True, **by("maps")))
        self.assertEqual(self.cards(), [])

    def test_a_lead_asked_and_not_asking_yet_gets_an_aside(self):
        self.raise_("maps-a")
        self.assertIsNone(self.ev("tools.requested", "maps-a", tool="mail", why="orders", **by("maps-a")))
        mark = self.seq
        self.assertIsNone(self.ev("tools.denied", "maps-a", tool="mail", withdrawn=True, **by("maps-a")))
        (note,) = self.to("maps", mark)
        self.assertIn("no need to ask for it", note["text"])
        self.assertTrue(note.get("fyi"))

    def test_a_sleeping_lead_is_not_brought_up_for_it(self):
        self.raise_("maps-a", tools=["mail"])
        self.st["sessions"]["maps"]["state"] = "parked"
        mark = self.seq
        self.assertIsNone(self.ev("tools.denied", "maps-a", tool="mail", withdrawn=True, **by("maps-a")))
        (note,) = self.to("maps", mark)
        self.assertTrue(note.get("fyi"))   # rides with its next message
        self.assertFalse([a for a in self.actions if a.get("session") == "maps" and self.st["sessions"]["maps"]
                          ["state"] != "parked"])
        self.assertEqual(self.st["sessions"]["maps"]["state"], "parked")

    def test_another_executor_still_waits_so_the_lead_is_not_told(self):
        for start in (True, False):   # asked at the start (task run --tools) or later (LEAD_ASK)
            with self.subTest(start=start):
                self.setUp()
                for name in ("maps-a", "maps-b"):
                    self.raise_(name, **({"tools": ["mail"]} if start else {}))
                    if not start:
                        self.ev("tools.requested", name, tool="mail", why="orders", **by(name))
                mark = self.seq
                self.assertIsNone(self.ev("tools.denied", "maps-a", tool="mail", withdrawn=True, **by("maps-a")))
                self.assertEqual(self.to("maps", mark), [])   # maps-b still waits: the ask or the card serves it
                self.assertEqual(self.cards(), [("maps", "mail")] if start else [])


if __name__ == "__main__":
    unittest.main()
