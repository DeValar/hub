"""`hub session wake X --about …`: a message number names the executor's task, anything else is refused before it is sent
(it used to stay in the text: the turn went without the task and its result reached nobody). And the refusal of
`hub send X --about dN` for a closed task never offers a wake the core refuses while X is in a turn."""
import tests  # noqa: F401 — keep the machine's settings out
import unittest

from core import executors
from tests import test_minihub
from tests.test_minihub import OWNER, by

LONG = "the build is verified, the report is attached"   # longer than an acknowledgement (delegations.RELAY_MIN)


class Case(test_minihub.Delegating):
    hub_cli = test_minihub.Review2Cli.hub_cli

    def setUp(self):
        super().setUp()
        self.minihub()
        self.ev("core.started", task_about=2)

    def executor(self, raiser="notes", name="maps-ci"):
        """name, raised by raiser, handed in its first task: the task."""
        self.assertIsNone(self.run_task(name, who=raiser))
        self.start(name)
        return self.executor_done(name)[0]

    def owner_word(self, to="notes"):
        self.ev("message.received", to=to, text="check the build", **OWNER)
        return f"m{self.seq}"

    def another(self, word=None, raiser="notes", name="maps-ci", done=False):
        """One more task of the executor (word: the owner's message it is for), handed in; done: closed too."""
        self.assertIsNone(self.ev("delegation.created", session=name, for_session=raiser, context="build",
                                  **({"for": word} if word else {}), **by(raiser)))
        did = f"d{self.seq}"
        self.turn(name, f"m{self.seq}", "first report")
        if done:
            self.close(did, raiser)
        return did

    def close(self, did, raiser="notes"):
        self.assertIsNone(self.ev("delegation.done", did, **by(raiser)))
        self.assertEqual(self.st["delegations"][did]["state"], "done")

    def wake(self, *args, me="notes", to="maps-ci"):
        return self.hub_cli("session", "wake", to, *args, me=me)

    def takes(self, did, *args, me="notes"):
        """The command sends the task did, says so, and the core takes it: the message."""
        r, got = self.wake(*args, me=me)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([(e["data"].get("about"), e["data"].get("wake"), e["data"]["text"]) for e in got],
                         [(did, True, "again")])
        self.assertIn(did, r.stdout)
        self.assertIsNone(self.ev(got[0]["type"], got[0]["entity"], **got[0]["data"]))
        return f"m{self.seq}"

    def refuses(self, *args, me="notes"):
        r, got = self.wake(*args, me=me)
        self.assertNotEqual(r.returncode, 0, args)
        self.assertEqual(got, [], args)
        return r.stderr


class Number(Case):
    def test_a_message_number_takes_the_closed_task_back_and_an_addition_reaches_it(self):
        first = self.executor()
        word = self.owner_word()
        did = self.another(word, done=True)
        self.assertNotEqual(first["id"], did)
        mid = self.takes(did, "--about", word, "again")
        self.assertEqual(self.st["delegations"][did]["state"], "working")
        since = self.seq
        self.ev("turn.started", "maps-ci", marker=mid)
        # mid-turn: the addition is accepted by either number, no refusal sends the raiser round
        self.assertIsNone(self.ev("message.received", to="maps-ci", text="and the docs", about=word, **by("notes")))
        self.ev("turn.started", "maps-ci", marker=f"m{self.seq}")
        self.ev("turn.result", "maps-ci", text=LONG)
        self.ev("turn.stopped", "maps-ci")
        self.assertEqual([m.get("task") for m in self.to("notes", since)], [did])

    def test_the_number_of_the_message_that_carried_the_task(self):
        task = self.executor()
        self.close(task["id"])
        self.takes(task["id"], "--about", task["message"], "again")

    def test_a_sleeping_executor_too(self):
        task = self.executor()
        self.ev("session.stop_requested", "maps-ci", **OWNER)
        self.assertTrue(executors.dormant(self.st["sessions"]["maps-ci"]))
        self.takes(task["id"], "--about", task["message"], "again")

    def test_several_tasks_of_one_message_the_wakers_own_and_the_latest(self):
        self.executor()
        word = self.owner_word()
        self.another(word)
        mine = self.another(word)
        docs = self.another(word, raiser="docs", done=True)
        self.takes(mine, "--about", word, "again")
        self.setUp()
        self.executor(raiser="hub")
        word = self.owner_word("hub")
        hubs = self.another(word, raiser="hub", done=True)
        docs = self.another(word, raiser="docs", done=True)
        self.takes(hubs, "--about", word, "again", me="hub")
        self.assertNotEqual(hubs, docs)

    def test_an_open_task_of_the_message_before_a_later_closed_one(self):
        self.executor()
        word = self.owner_word()
        opened = self.another(word)
        self.another(word, done=True)
        self.takes(opened, "--about", word, "again")

    def test_the_hub_and_the_owner_name_anyones_task(self):
        for me in ("hub", None):
            with self.subTest(me=me):
                self.setUp()
                self.executor()
                word = self.owner_word()
                did = self.another(word, done=True)
                self.takes(did, "--about", word, "again", me=me)
                self.assertEqual(self.st["delegations"][did]["state"], "working")

    def test_without_the_text_as_with_a_task_number(self):
        task = self.executor()
        self.close(task["id"])
        self.ev("session.stop_requested", "maps-ci", **OWNER)
        r, got = self.wake("--about", task["message"], me=None)
        self.assertEqual((r.returncode, [e["type"] for e in got]), (0, ["session.wake_requested"]), r.stderr)
        self.assertIn('--about <dN>', self.refuses("--about", task["message"]))   # its mini-hub: the text is needed


class Refused(Case):
    def test_a_word_or_nothing_is_not_the_text(self):
        task = self.executor()
        self.close(task["id"])
        for args in (["--about", "again", "please"], ["--about"], ["--about", "x9", "again"], ["--about", "--file", "-"],
                     ["--about", "m99999", "again"]):
            for me in ("notes", "hub", None):
                with self.subTest(args=args, me=me):
                    self.assertIn(f"hub session wake maps-ci --about <{task['id']}>", self.refuses(*args, me=me))

    def test_anothers_task_is_not_taken_and_not_offered(self):
        own = self.executor()
        theirs = self.another(raiser="docs")
        why = self.refuses("--about", self.st["delegations"][theirs]["message"], "again")
        self.assertIn(f"<{own['id']}>", why)
        self.assertNotIn(theirs, why)
        self.assertIn("no task from you", self.refuses("--about", own["message"], "again", me="api-x"))

    def test_the_hub_is_not_offered_a_handed_in_task_of_another_raiser(self):
        # the core would run the wake without the task: the result reaches neither its raiser nor the hub
        task = self.executor()
        for me in ("hub", None):
            self.assertNotIn(task["id"], self.refuses("--about", task["message"], "again", me=me))
        self.close(task["id"])
        self.takes(task["id"], "--about", task["message"], "again", me="hub")

    def test_a_removed_executor_is_named_not_its_raiser(self):
        task = self.executor()
        self.st["sessions"]["maps-ci"]["state"] = "removed"
        from core import taskabout
        with self.assertRaises(SystemExit) as why:
            taskabout.wake_ref(lambda: self.st, "maps-ci", [task["message"], "again"], "notes")
        self.assertIn("maps-ci is removed", str(why.exception))

    def test_a_dropped_spec_is_not_offered(self):
        task = self.executor()
        self.close(task["id"])
        self.st["delegations"][task["id"]]["spec"] = {"state": "dropped"}
        from core import taskabout
        for me in ("notes", "hub", None):
            with self.assertRaises(SystemExit) as why:
                taskabout.wake_ref(lambda: self.st, "maps-ci", [task["message"], "again"], me)
            self.assertNotIn(task["id"], str(why.exception).replace(task["message"], ""))

    def test_no_task_at_all_and_no_such_session(self):
        r, got = self.wake("--about", "m1", "again", me=None, to="docs")
        self.assertEqual((got, r.returncode != 0), ([], True))
        self.assertIn('hub session wake docs "', r.stderr)
        r, got = self.wake("--about", "m1", "again", me=None, to="nobody")
        self.assertEqual((got, r.returncode != 0), ([], True))
        self.assertIn("nobody", r.stderr)

    def test_inside_the_text_it_stays_text(self):
        self.executor()
        r, got = self.wake("see", "--about", "m7", me=None)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([(e["data"]["text"], e["data"].get("about")) for e in got], [("see --about m7", None)])


class Busy(Case):
    """The executor is in a turn that is not its closed task's (a plain letter)."""

    def busy(self, raiser):
        task = self.executor(raiser)
        self.close(task["id"], raiser)
        self.assertIsNone(self.ev("message.received", to="maps-ci", text="one more thing", **by(raiser)))
        self.ev("turn.started", "maps-ci", marker=f"m{self.seq}")
        return task["id"]

    def finish(self):
        self.ev("turn.result", "maps-ci", text=LONG)
        self.ev("turn.stopped", "maps-ci")

    def say(self, raiser, **data):
        return self.ev("message.received", to="maps-ci", text="and the docs", **data, **by(raiser))

    def test_the_refusal_names_the_wake_after_the_turn_and_it_works(self):
        for raiser in ("notes", "hub"):
            for form in (False, True):
                with self.subTest(raiser=raiser, form=form):
                    self.setUp()
                    did = self.busy(raiser)
                    if form:
                        self.st["sessions"]["maps-ci"]["state"] = "dialog"
                    why = self.say(raiser, about=did)
                    self.assertIn("in a turn or waits at a form", why)
                    self.assertIn("After that:", why)
                    self.assertIn(f"hub session wake maps-ci --about <{did}>", why)
                    self.assertIn("not free", self.say(raiser, about=did, wake=True))   # why not now
                    self.st["sessions"]["maps-ci"]["state"] = "busy"
                    self.finish()
                    since = self.seq
                    self.assertIsNone(self.say(raiser, about=did, wake=True))
                    self.turn("maps-ci", f"m{self.seq}", LONG)
                    self.assertEqual([m.get("task") for m in self.to(raiser, since)], [did])

    def test_a_plain_letter_does_not_bring_the_result_back(self):
        # why the refusal does not offer it as the way to rework the task
        for raiser in ("notes", "hub"):
            with self.subTest(raiser=raiser):
                self.setUp()
                self.busy(raiser)
                since = self.seq
                self.assertIsNone(self.say(raiser))
                mid = f"m{self.seq}"
                self.finish()
                self.turn("maps-ci", mid, LONG)
                self.assertEqual(self.to(raiser, since), [])

    def test_a_free_executor_is_offered_the_wake_at_once(self):
        task = self.executor()
        self.close(task["id"])
        why = self.say("notes", about=task["id"])
        self.assertNotIn("After that:", why)
        self.assertIsNone(self.say("notes", about=task["id"], wake=True))


if __name__ == "__main__":
    unittest.main()
