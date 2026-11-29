"""The journal's last line without a copy of the state (#791). hubd writes a fact and its core.rejected in one record, so
a reader learns a fact's verdict from the next line; the last line read had none yet, and every reader (the page, the
schedule clock, Telegram, the watchdog) folded it on a full copy of the state - on a live page the read is almost always
one event, so that was tens of MB and a fifth of a second of CPU per event in each of the four processes. Now the last
line waits for one read: its rejection comes with it, or nothing came after it - accepted, folded in place."""
import tests  # noqa: F401 — ignore the machine's settings
import os
import tempfile
import time
import unittest
from unittest import mock

import platforms
from core import journal, reducer
from core.hold import HOLD_MIN, Hold
from core.tail import Tail

OWNER = {"channel": "web", "owner": True}


class Readers:
    """Each reader -> (read the journal once and return the state, the reader's live state object: the one reduce
    would copy)."""

    def page(self, page=True):
        t = Tail(self.path, page=page)
        return lambda: (t.poll(), t.reader.state)[1], lambda: t.reader.state

    def clock(self):
        return self.page(page=False)

    def telegram(self):
        from modules.telegram import bot as tg
        b = tg.Bot(self.dir, tg.Api("1:x", base="http://127.0.0.1:9"))

        def read():
            self.told += list(b.verdicts(b.read_journal()))
            return b.reader.state
        return read, lambda: b.reader.state

    def watch(self):
        from modules.watch import watch
        w = watch.Watcher(self.dir, {}, ask=None, needs=None, urgent=None, recap=lambda text: "")
        return lambda: (w.refresh(time.time()), w.state)[1], lambda: w.state


class LastLine(Readers, unittest.TestCase):
    KINDS = ("page", "clock", "telegram", "watch")

    def setUp(self):
        """A journal of its own: each reader of a test gets one (getattr(self, kind) starts it anew)."""
        self.dir = tempfile.mkdtemp(prefix="tail-settle-")
        self.addCleanup(platforms.current.rmtree, self.dir)
        self.path = os.path.join(self.dir, "journal.jsonl")
        self.j = journal.Journal(self.path)
        self.j.append("session.requested", "a", {"cwd": "/w", "session_id": "s-a", **OWNER})
        self.j.append("session.started", "a", {})
        self.told = []
        self.now = [0.0]

        def clock():   # each read is a second after the one before it (Hold.clock)
            self.now[0] += 1
            return self.now[0]
        patch = mock.patch.object(Hold, "clock", staticmethod(clock))
        patch.start()
        self.addCleanup(patch.stop)

    def put(self, *events):
        """Events in one record, as hubd writes them - from another process: this one did not write it (journal.wrote_to)."""
        with open(self.path, "ab") as f:
            f.write("".join(journal._line(e) for e in events).encode())

    def fact(self, text):
        return self.j.event("message.received", None, {"to": "a", "text": text, **OWNER})

    def copies(self, read, state):
        """read() with the full state copies it makes counted (reducer.copy_state of the reader's whole state)."""
        n = [0]
        real = reducer.copy_state

        def counting(o):
            if o is state():
                n[0] += 1
            return real(o)
        with mock.patch.object(reducer, "copy_state", counting):
            got = read()
        return got, n[0]

    def test_a_rejection_on_the_next_read_leaves_the_fact_out(self):
        # hubd's one record read in the middle of its write: the fact whole, its rejection not yet
        for kind in self.KINDS:
            with self.subTest(kind):
                self.setUp()
                read, state = getattr(self, kind)()
                read()
                ev = self.fact(f"refused {kind}")
                self.put(ev)
                read()
                self.put(self.j.event("core.rejected", None, {"of": ev["seq"], "type": ev["type"],
                                                                  "reason": "no"}))
                st = read()
                self.assertNotIn(f"m{ev['seq']}", st["messages"])

    def test_a_last_line_with_nothing_after_it_is_accepted_without_a_copy(self):
        for kind in self.KINDS:
            with self.subTest(kind):
                self.setUp()
                read, state = getattr(self, kind)()
                read()
                ev = self.fact(f"kept {kind}")
                self.put(ev)
                _, first = self.copies(read, state)
                st, second = self.copies(read, state)
                self.assertIn(f"m{ev['seq']}", st["messages"])
                self.assertEqual(first + second, 0)

    def test_one_event_per_read_makes_no_copy_of_the_state(self):
        for kind in self.KINDS:
            with self.subTest(kind):
                self.setUp()
                read, state = getattr(self, kind)()
                read()
                total = 0
                for i in range(10):
                    self.put(self.fact(f"{kind} {i}"))
                    total += self.copies(read, state)[1]
                st, n = self.copies(read, state)
                self.assertEqual(total + n, 0)
                self.assertEqual(sum(m["text"].startswith(kind) for m in st["messages"].values()), 10)

    def test_a_fragment_after_the_last_line_keeps_it_waiting(self):
        # the record's rejection half-written: the fact is not at the end of the file, its verdict is coming
        for kind in self.KINDS:
            with self.subTest(kind):
                self.setUp()
                read, state = getattr(self, kind)()
                read()
                ev = self.fact(f"torn {kind}")
                rej = self.j.event("core.rejected", None, {"of": ev["seq"], "type": ev["type"], "reason": "no"})
                raw = (journal._line(ev) + journal._line(rej)).encode()
                cut = len(journal._line(ev).encode()) + 10
                with open(self.path, "ab") as f:
                    f.write(raw[:cut])
                read()
                st = read()
                self.assertNotIn(f"m{ev['seq']}", st["messages"])
                with open(self.path, "ab") as f:
                    f.write(raw[cut:])
                st = read()
                self.assertNotIn(f"m{ev['seq']}", st["messages"])

    def test_a_read_a_moment_later_still_waits(self):
        # a page request reads right after the page's own read: it may be inside the same write of hubd
        for kind in self.KINDS:
            with self.subTest(kind):
                self.setUp()
                read, state = getattr(self, kind)()
                read()
                ev = self.fact(f"soon {kind}")
                self.put(ev)
                with mock.patch.object(Hold, "clock", staticmethod(lambda: 5.0)):
                    read()
                    st = read()
                    self.assertNotIn(f"m{ev['seq']}", st["messages"])
                with mock.patch.object(Hold, "clock", staticmethod(lambda: 5.0 + 2 * HOLD_MIN)):
                    st = read()
                self.assertIn(f"m{ev['seq']}", st["messages"])

    def test_a_record_this_process_wrote_is_whole_at_once(self):
        # the hub and its readers in one process (tests): its own write has ended, nothing of that record is still coming
        for kind in self.KINDS:
            with self.subTest(kind):
                self.setUp()
                read, state = getattr(self, kind)()
                read()
                ev = self.fact(f"own {kind}")
                self.j.write(ev)
                st, n = self.copies(read, state)
                self.assertIn(f"m{ev['seq']}", st["messages"])
                self.assertEqual(n, 0)

    def test_a_fact_whose_acceptance_the_page_waited_for_is_read_at_once(self):
        # the page's send: it waited for the core's decision (journal.decided), and the receipt names the message
        t = Tail(self.path)
        t.poll()
        ev = self.fact("sent from the page")
        self.put(ev)
        mid = f"m{ev['seq']}"
        has = lambda r: mid in r.state["messages"]  # noqa: E731
        with mock.patch.object(Hold, "clock", staticmethod(lambda: 5.0)):   # a moment after: the receipt is at once
            self.assertFalse(t.peek(has, 1, poll=True))
            self.assertTrue(t.peek(has, 1, poll=True, settled=ev["seq"]))

    def test_a_journal_whose_only_line_is_held_is_not_read_yet(self):
        # a new hub's first line: until it is taken the page has no journal to serve from (BUSY), not an empty state
        self.dir = tempfile.mkdtemp(prefix="tail-settle-")   # a journal of its own: hubd's first line, nothing else
        self.addCleanup(platforms.current.rmtree, self.dir)
        self.path = os.path.join(self.dir, "journal.jsonl")
        self.put(self.j.event("session.requested", "a", {"cwd": "/w", "session_id": "s-a", **OWNER}))
        t = Tail(self.path)
        t.poll()
        self.assertIs(t.peek(lambda r: sorted(r.state["sessions"]), 1), Tail.BUSY)
        t.poll()
        self.assertEqual(t.peek(lambda r: sorted(r.state["sessions"]), 1), ["a"])

    def test_telegram_gets_the_reason_of_a_rejection_read_later(self):
        read, _ = self.telegram()
        read()
        ev = self.fact("refused")
        self.put(ev)
        read()
        self.assertNotIn(ev["seq"], [e["seq"] for e, _ in self.told])
        self.put(self.j.event("core.rejected", None, {"of": ev["seq"], "type": ev["type"], "reason": "no"}))
        read()
        (why,) = [w for e, w in self.told if e["seq"] == ev["seq"]]
        self.assertEqual(why, "no")


    def test_telegram_at_its_first_start_keeps_the_held_line_in_the_past(self):
        # the first start reads from the journal's end: the history does not go to the owner, the line held back neither
        from modules.telegram import bot as tg
        self.put(self.fact("before the bot"))
        b = tg.Bot(self.dir, tg.Api("1:x", base="http://127.0.0.1:9"))
        queued = []
        b.queue = lambda ev, why: queued.append(ev["seq"])
        b.catch_up()
        b.tick()
        b.tick()
        self.assertEqual(queued, [])
        ev = self.fact("after it")
        self.put(ev)
        b.tick()
        b.tick()
        self.assertEqual(queued, [ev["seq"]])

    def test_the_watchdog_at_its_start_keeps_the_held_line_in_the_past(self):
        from modules.watch import watch
        self.put(self.j.event("turn.started", "a", {}))
        self.put(self.j.event("turn.result", "a", {"text": "x" * (watch.NEEDS_MIN + 1)}))
        w = watch.Watcher(self.dir, {}, ask=None, needs=None, urgent=None, recap=lambda text: "")
        with mock.patch.object(watch.Watcher, "decide"), mock.patch.object(watch.Watcher, "just_woke", return_value=False):
            w.step(time.time())
            w.step(time.time())
            self.assertNotIn("a", w.results)    # the past is not judged at startup
            self.put(self.j.event("turn.started", "a", {}))
            self.put(self.j.event("turn.result", "a", {"text": "y" * (watch.NEEDS_MIN + 1)}))
            w.step(time.time())
            w.step(time.time())
        self.assertIn("a", w.results)


if __name__ == "__main__":
    unittest.main()
