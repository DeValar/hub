"""The verdict of the journal's last line for the processes that read the journal next to hubd (core/tail.Tail, the
Telegram bot, the watchdog). A module of its own: a process started on an older core (the page during an update's
self-check) loads the bot and the watchdog lazily from the newer files on disk, and finds this module there whole."""
import json
import time

from core import journal


def wrote_to(ino):
    """Where this process's last write to journal file ino ended (journal.wrote_to). An older core.journal in memory
    (the page during an update's self-check) does not record its writes: nothing."""
    return journal.wrote_to(ino) if hasattr(journal, "wrote_to") else None


SETTLED = ("core.snapshot", "core.rejected")   # lines hubd writes with no rejection after them: known at once
HOLD_MIN = 0.1   # seconds a held line waits at least: a read a moment later (a page request) may still be inside that write


class Hold:
    """The verdict of the journal's last line without a copy of the state. hubd writes a fact and its core.rejected in
    one record (journal.write), so a reader learns a fact's verdict from its next line (reducer.verdicts); the last line
    read has none yet - the read may have caught that record half-written - and a fold with no verdict goes on a copy of
    the whole state. On a live page the read is almost always one event: that was ~40 MB and 0.17 s of CPU per event on
    a big hub, in each of the page, the schedule clock, the Telegram bot and the watchdog (#791). So the last line is not
    taken: a read at least HOLD_MIN later reads it again, and if it is still the last one and the file ends right at it,
    nothing came with it - it is accepted (folded in place). Its rejection, when there is one, comes on that read. The
    page and the schedule clock (Tail), the Telegram bot and the watchdog read the journal by this one rule."""

    clock = staticmethod(time.monotonic)

    def __init__(self):
        self.at = None   # (file, offset) of the line held back by the previous read
        self.event = None   # ... that line's event
        self.since = None   # ... when it was first held

    def take(self, chunk, ino, offset, settled=None):
        """chunk - file ino read from offset -> (the events of its whole lines, how many bytes of chunk they are). The
        last of the events is settled: accepted, unless its rejection is among them (reducer.verdicts(..., last="accepted")).
        settled - the number of a fact the caller knows the core accepted (it waited for the decision: core/journal.decided)."""
        end = chunk.rfind(b"\n")
        events, starts, pos = [], [], 0
        for line in chunk[:end].split(b"\n") if end >= 0 else ():
            if line.strip():
                try:
                    events.append(json.loads(line))
                    starts.append(pos)
                except ValueError:
                    pass
            pos += len(line) + 1
        held, since, now = self.at, self.since, self.clock()
        self.at = self.event = self.since = None
        # the first line of a record of several (a fact and its rejection, core/journal.RECORD) waits for the rest
        # whatever the time: hubd died inside that write, and its start cuts the line - a reader past it would lose its place
        # (an older core.journal in memory - the page during an update's self-check - writes no such records)
        last = len(events) - 1
        part = next((i for i in range(last, max(-1, last - getattr(journal, "RECORD_MAX", 8)), -1)
                     if journal.unfinished(events[i], last - i)), None) if hasattr(journal, "unfinished") else None
        if part is not None:
            return events[:part], starts[part]
        if not events or events[-1].get("type") in SETTLED or (settled is not None and events[-1].get("seq") == settled):
            return events, end + 1
        at = (ino, offset + starts[-1])
        # a later read finds it last, and nothing (not even a part) after it; or this process wrote that record itself
        if end + 1 == len(chunk) and (at == held and now - since >= HOLD_MIN or wrote_to(ino) == offset + end + 1):
            return events, end + 1
        self.at, self.event, self.since = at, events[-1], since if at == held else now
        return events[:-1], starts[-1]
