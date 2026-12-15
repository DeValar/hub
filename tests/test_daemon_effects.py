"""What hubd does on a fixed scenario (tests/golden/daemon_effects.py) is what it did before: the journal byte for byte,
the host's calls, the deferred spawns after every tick, the files of its state folder. A refactor of core/daemon.py
(moving code into modules of its own) must keep all of it; a change meant to change the effects records the sample
anew and says why in its commit. Dev only (tools/test.py DEV_ONLY): the sample is of this tree, recorded on Linux."""
import tests  # noqa: F401 — hide the machine's settings
import json
import os
import sys
import tempfile
import unittest

from tests.golden import daemon_effects

SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "golden", "daemon_effects.json")


def first_difference(got, want):
    """Where the effects part first: the tick's label or the journal's line, and both sides."""
    for (label, delayed, calls), (_, w_delayed, w_calls) in zip(got["ticks"], want["ticks"]):
        if delayed != w_delayed:
            return f"after «{label}» the deferred spawns: {delayed} — before: {w_delayed}"
        if calls != w_calls:
            return f"in «{label}» the host's calls: {calls} — before: {w_calls}"
    for i, (line, w_line) in enumerate(zip(got["journal"], want["journal"])):
        if line != w_line:
            return f"journal line {i}: {json.dumps(line)[:600]}\n— before: {json.dumps(w_line)[:600]}"
    for part in ("ticks", "journal", "files"):
        if got[part] != want[part]:
            return f"{part}: {json.dumps(got[part])[:600]}\n— before: {json.dumps(want[part])[:600]}"
    return None


@unittest.skipUnless(sys.platform.startswith("linux"), "the sample is recorded on Linux: other systems' probes differ")
class DaemonEffects(unittest.TestCase):
    def test_the_effects_are_the_ones_recorded(self):
        with open(SAMPLE, encoding="utf-8") as f:
            want = json.load(f)
        with tempfile.TemporaryDirectory() as d:
            got = daemon_effects.record(os.path.realpath(d))
        self.assertIsNone(first_difference(got, want), "\nrecord the sample anew only for a change meant to change "
                                                       "the effects: python3 tests/golden/daemon_effects.py > "
                                                       "tests/golden/daemon_effects.json")

    def test_a_changed_order_of_the_gates_shows(self):
        """The sample catches what it is for: a spawn gate checked in another order (the dark wake after the wait for
        Claude Code) changes the effects."""
        from core import daemon
        with open(SAMPLE, encoding="utf-8") as f:
            want = json.load(f)
        real = daemon.Hub.wait_dark
        daemon.Hub.wait_dark = lambda self, action: False   # the dark wake no longer defers a spawn
        try:
            with tempfile.TemporaryDirectory() as d:
                got = daemon_effects.record(os.path.realpath(d))
        finally:
            daemon.Hub.wait_dark = real
        self.assertIn("a dark wake", first_difference(got, want) or "")


if __name__ == "__main__":
    unittest.main()
