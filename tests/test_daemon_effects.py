"""What hubd does on a fixed scenario (tests/golden/daemon_effects.py): the journal byte for byte, the host's calls, the
deferred spawns after every tick, the files of its state folder. A refactor of core/daemon.py (moving code into modules
of its own) must leave all of it as main's code has it: HUB_TEST_DAEMON_EFFECTS=1 records the scenario with main's tree
and with this one and compares (a branch that changes hubd on purpose has nothing to prove there). Always: two records
of this tree are the same, and taking a spawn gate out shows. Dev only (tools/test.py DEV_ONLY)."""
import tests  # noqa: F401 — hide the machine's settings
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import platforms
from tests.golden import daemon_effects

ROOT = daemon_effects.ROOT
SCENARIO = os.path.join("tests", "golden", "daemon_effects.py")


def first_difference(got, want):
    """Where the effects part first: the tick's label or the journal's line, and both sides; None — the same."""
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


def recorded(tree):
    """The scenario run by the tree's own code, in a process of its own."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("HUB_")}
    r = subprocess.run([sys.executable, os.path.join(tree, SCENARIO)], cwd=tree, env=env, capture_output=True,
                       text=True, encoding="utf-8", timeout=600)
    if r.returncode:
        raise RuntimeError(r.stderr[-3000:])
    return json.loads(r.stdout)


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


@unittest.skipIf(os.name == "nt", "the scenario's fake Claude Code and the dark wake are the POSIX hubs'")
class DaemonEffects(unittest.TestCase):
    def record(self):
        with tempfile.TemporaryDirectory() as d:
            return daemon_effects.record(os.path.realpath(d))

    def test_the_scenario_records_the_same_twice_and_a_gate_taken_out_shows(self):
        from core import daemon
        first = self.record()
        self.assertIsNone(first_difference(self.record(), first))
        real = daemon.Hub.wait_dark
        daemon.Hub.wait_dark = lambda self, action: False   # the dark wake no longer defers a spawn
        try:
            changed = self.record()
        finally:
            daemon.Hub.wait_dark = real
        self.assertIn("a dark wake", first_difference(changed, first) or "")

    def test_a_spawn_one_tick_late_inside_a_step_shows(self):
        """The queue and the calls are taken after every tick, not once a step: the waiting spawn run a tick later
        (the deferred actions skipped on one pass) ends the step the same way, yet shows."""
        from core import daemon
        first = self.record()
        real, passes = daemon.Hub.run_delayed, [0]

        def late(hub):
            passes[0] += 1
            if passes[0] != 4:   # the first tick after Claude Code is installed
                real(hub)
        daemon.Hub.run_delayed = late
        try:
            changed = self.record()
        finally:
            daemon.Hub.run_delayed = real
        self.assertEqual(changed["ticks"][5][1:], first["ticks"][5][1:])   # the step ends alike
        self.assertIn("claude installed: it goes (1)", first_difference(changed, first) or "")

    @unittest.skipUnless(os.environ.get("HUB_TEST_DAEMON_EFFECTS") == "1", "asked for by a refactor of hubd only")
    def test_the_effects_are_mains(self):
        base = git("merge-base", "main", "HEAD")   # where the branch left main: only its own commits are measured
        if base and base == git("rev-parse", "HEAD"):   # main itself: its commit before
            base = git("rev-parse", "--verify", "-q", "HEAD^1^{commit}")
        if not base:
            self.skipTest("no main in this clone")
        tmp = tempfile.mkdtemp(prefix="hub-effects-")
        self.addCleanup(platforms.current.rmtree, tmp)
        archive = subprocess.run(["git", "archive", base], cwd=ROOT, check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", tmp], input=archive, check=True)
        if os.path.isdir(os.path.join(ROOT, "embed")) and not os.path.isdir(os.path.join(tmp, "embed")):
            shutil.copytree(os.path.join(ROOT, "embed"), os.path.join(tmp, "embed"),
                            ignore=shutil.ignore_patterns("__pycache__", ".git"))   # an embed of its own repository
        shutil.copy(os.path.join(ROOT, SCENARIO), os.path.join(tmp, SCENARIO))   # the same scenario on both
        self.assertIsNone(first_difference(recorded(ROOT), recorded(tmp)), f"hubd does something else than on {base}")


if __name__ == "__main__":
    unittest.main()
