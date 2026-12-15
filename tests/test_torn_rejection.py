"""A fact and its core.rejected are one record (journal.write), but one record can still reach the disk in parts: the
write loop finishes a short write with another call, and a process killed between them (a fatal signal stops a write
between pages, the OOM killer) leaves the fact whole and its rejection torn or missing. The start repair cut only the torn
line, the fact stayed alone: the command took it for accepted, the restarted hubd and every reader folded it (a refusal
of the inbox — deny — is not checked again by the fold), and the inbox file was dropped as already recorded. After a
whole rejection the same fact is refused everywhere; a torn record must end the same way."""
import tests  # noqa: F401 — ignore this machine's settings
import json
import os
import tempfile
import time
import unittest
from unittest import mock

import platforms
from core import journal, reducer, spool
from core.daemon import Hub


class Killed(BaseException):
    """The process dies inside the write: nothing after it runs (no cut-back, no drop of the inbox file)."""


class Host:
    def alive(self, name):
        return True

    def poll(self):
        return []


def hub(state):
    h = Hub(state, Host(), registry_dir=state)
    h.execute = lambda a: None
    h.modules.found = []
    h.modules.written = {"other": {"capabilities": ["net"]}}   # a module without the queue.pause right
    return h


def pause_from_module(h, req):
    """A module without the right pauses the executor queue: the inbox refuses it (deny), the fold would accept it."""
    item = {"type": "task.queue_paused", "entity": None, "src": "module", "ts": time.time(),
            "data": {"why": "x", "req": req, "channel": "plugin", "owner": False, "sender": "mod:other"}}
    path = os.path.join(h.spool_dir, f"{spool._stamp():020d}-1-aaaaaa.json")
    os.makedirs(h.spool_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(item, f)


def forged_core_event(h, req):
    """A core.* fact from the inbox: written as a spool.refused stub that the fold itself rejects."""
    spool.put(h.spool_dir, "core.started", None, {"pid": 1, "req": req, "channel": "cli", "owner": True}, src="cli")


class TornRejection(unittest.TestCase):
    def run_case(self, put, cut_inside_second, check_state):
        state = tempfile.mkdtemp(prefix="torn-")
        self.addCleanup(platforms.current.rmtree, state)
        h = hub(state)
        h.record("session.requested", "maps", {"cwd": "/home/x/maps", "session_id": "s-m", "channel": "cli",
                                               "owner": True})
        h.save_state()
        put(h, "r1")
        real = journal.os.write

        def short(fd, data):
            first = bytes(data).index(b"\n") + 1
            real(fd, bytes(data)[:first + (12 if cut_inside_second else 0)])
            raise Killed()
        with mock.patch.object(journal.os, "write", short), self.assertRaises(Killed):
            h.ingest()
        path = h.journal.path
        # the command waiting for its fact while hubd is down: not "accepted"
        seq, why = journal.decided(path, "r1", 0.3)
        self.assertFalse(seq is not None and why is None, "the command took a refused fact for accepted")
        # hubd starts again on the same folder and takes the inbox
        h2 = hub(state)
        h2.ingest()
        self.assertEqual(spool.pending(h2.spool_dir), 0)
        events = journal.read(path)
        facts = [e for e in events if (e.get("data") or {}).get("req") == "r1" and e["type"] != "core.rejected"]
        self.assertEqual(len(facts), 1, facts)   # recorded once
        nxt = events[events.index(facts[0]) + 1]
        self.assertEqual((nxt["type"], nxt["data"].get("of")), ("core.rejected", facts[0]["seq"]))
        seq, why = journal.decided(path, "r1", 0.3)
        self.assertEqual(seq, facts[0]["seq"])
        self.assertTrue(why)
        check_state(h2.state)
        check_state(reducer.replay(events))   # a reader folding the journal from scratch

    def test_a_refusal_of_the_inbox_cut_after_the_fact(self):
        self.run_case(pause_from_module, False, lambda st: self.assertNotIn("queue_paused", st))

    def test_a_refusal_of_the_inbox_torn_inside_the_rejection(self):
        self.run_case(pause_from_module, True, lambda st: self.assertNotIn("queue_paused", st))

    def test_a_rejection_of_the_fold_cut_after_the_fact(self):
        self.run_case(forged_core_event, False, lambda st: self.assertIn("maps", st["sessions"]))

    def test_a_rejection_of_the_fold_torn_inside_the_rejection(self):
        self.run_case(forged_core_event, True, lambda st: self.assertIn("maps", st["sessions"]))


class WholeRecords(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="record-")
        self.addCleanup(platforms.current.rmtree, self.dir)
        self.path = os.path.join(self.dir, "journal.jsonl")
        self.j = journal.Journal(self.path)
        self.j.append("a", ts=1)

    def test_a_whole_record_stays_and_an_ordinary_event_carries_no_mark(self):
        fact = self.j.event("b", ts=2)
        self.j.write(fact, self.j.event("core.rejected", data={"of": fact["seq"]}, ts=2))
        self.j.append("c", ts=3)
        journal.Journal(self.path)   # the start repair
        events = journal.read(self.path)
        self.assertEqual([e["type"] for e in events], ["a", "b", "core.rejected", "c"])
        self.assertEqual([e.get(journal.RECORD) for e in events], [None, 2, None, None])
        self.assertEqual([k for e, k in reducer.verdicts(events[:3])], ["accepted", "rejected", None])

    def test_a_reader_does_not_take_the_fact_of_an_unfinished_record_however_long_it_waits(self):
        from core import hold
        fact = self.j.event("b", ts=2)
        line = json.dumps({**fact, journal.RECORD: 2}).encode() + b"\n"
        h, now = hold.Hold(), [0.0]
        h.clock = lambda: now[0]
        for _ in range(3):
            self.assertEqual(h.take(line, 1, 0), ([], 0))
            now[0] += 10
        rej = json.dumps(self.j.event("core.rejected", data={"of": fact["seq"]}, ts=2)).encode() + b"\n"
        events, taken = h.take(line + rej, 1, 0)
        self.assertEqual(([e["type"] for e in events], taken), (["b", "core.rejected"], len(line + rej)))

    def test_the_command_follows_its_fact_taken_again_under_a_new_number(self):
        """The cut fact's number goes to the next event (hubd's start), the fact taken again from the inbox gets another
        one: the command waiting since before the cut reports that fact's rejection, not another's under the old number."""
        for ask in (lambda at: journal.decided(self.path, "r1", 5, start=at),
                    lambda at: journal.decided_all(self.path, ["r1"], 5, start=at)["r1"]):
            for accepted in (False, True):
                with self.subTest(accepted=accepted):
                    self.follow(ask, accepted)

    def follow(self, ask, accepted):
        """The command reads the unfinished record on its first pass; between its passes hubd starts (the cut), another
        fact takes the old number and is rejected, and the fact taken again is rejected or accepted."""
        platforms.current.rmtree(self.dir)
        os.makedirs(self.dir)
        j = journal.Journal(self.path)
        j.append("a", ts=1)
        at = journal.mark(self.path)   # the command's mark, before the inbox
        fact = j.event("b", data={"req": "r1"}, ts=2)
        with open(self.path, "ab") as f:
            f.write(json.dumps({**fact, journal.RECORD: 2}).encode() + b"\n")
        made = {}

        def restart(_):   # the pause between the command's passes
            if made:
                return
            k = made["j"] = journal.Journal(self.path)   # the start: the record is cut, its number is free again
            other = made["other"] = k.event("c", data={"req": "r2"}, ts=3)
            k.write(other, k.event("core.rejected", data={"of": other["seq"], "reason": "not this", "req": "r2"}, ts=3))
            again = made["again"] = k.event("b", data={"req": "r1"}, ts=4)
            if accepted:
                k.write(again)
            else:
                k.write(again, k.event("core.rejected", data={"of": again["seq"], "reason": "no right", "req": "r1"},
                                       ts=4))
        with mock.patch.object(journal.time, "sleep", restart):
            got = ask(at)
        self.assertEqual(made["other"]["seq"], fact["seq"])   # the old number went to another fact
        self.assertEqual(got, (made["again"]["seq"], None if accepted else "no right"))
        self.assertTrue(os.listdir(os.path.join(self.dir, journal.ARCHIVE)))   # the cut fact is kept, as any cut event

    def test_a_journal_read_before_the_cut_folds_the_fact_as_rejected(self):
        fact = self.j.event("b", ts=2)
        self.assertEqual([k for e, k in reducer.verdicts([{**fact, journal.RECORD: 2}])], ["rejected"])


if __name__ == "__main__":
    unittest.main()
