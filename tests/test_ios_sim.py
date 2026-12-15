"""The iPhone e2e's stand (mobile/e2e/ios_sim.py) on the Mac: what it does to the Mac's simulators, with simctl faked —
the simulator itself runs only on a Mac with Xcode (the Mac bridge)."""
import json
import os
import subprocess
import sys
import unittest

import platforms

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mobile", "e2e"))
import ios_sim  # noqa: E402


class Leftovers(unittest.TestCase):
    """A run the Mac bridge's time limit ended leaves its simulator booted (the limit kills only the runner): the next
    run takes it away before it makes its own, and nothing else of the Mac's."""

    def run_with(self, devices):
        r = ios_sim.Run(out=None, log=lambda *a: self.said.append(" ".join(map(str, a))))
        self.addCleanup(platforms.current.rmtree, r.tmp)
        calls = []

        def sh(cmd, timeout=600, check=False, env=None, cwd=None):
            calls.append(cmd)
            out = json.dumps({"devices": devices}) if cmd[:4] == ["xcrun", "simctl", "list", "-j"] else ""
            return subprocess.CompletedProcess(cmd, 0, out, "")
        r.sh = sh
        return r, calls

    def setUp(self):
        self.said = []

    def test_a_simulator_of_an_earlier_run_is_shut_down_and_deleted_and_nothing_else(self):
        devices = {"com.apple.CoreSimulator.SimRuntime.iOS-27-2": [
            {"name": "hub-e2e-1797290000", "udid": "AAAA", "state": "Booted"},
            {"name": "hub-e2e-1797280000", "udid": "BBBB", "state": "Shutdown"},
            {"name": "iPhone 18 Pro", "udid": "CCCC", "state": "Booted"},
            {"name": "hub-e2e-mine", "udid": "DDDD", "state": "Booted"}]}
        r, calls = self.run_with(devices)
        self.assertEqual(r.leftovers(), ["hub-e2e-1797290000 (Booted)", "hub-e2e-1797280000 (Shutdown)"])
        touched = [c[2:] for c in calls if c[2] in ("shutdown", "delete")]
        self.assertEqual(touched, [["shutdown", "AAAA"], ["delete", "AAAA"], ["shutdown", "BBBB"], ["delete", "BBBB"]])
        self.assertTrue(any("hub-e2e-1797290000" in s for s in self.said), self.said)

    def test_none_left_says_nothing(self):
        r, calls = self.run_with({"x": [{"name": "iPhone 18 Pro", "udid": "CCCC", "state": "Shutdown"}]})
        self.assertEqual(r.leftovers(), [])
        self.assertEqual([c for c in calls if c[2] != "list"], [])
        self.assertEqual(self.said, [])

    def test_simctl_that_answers_no_list_changes_nothing(self):
        r, calls = self.run_with({})
        r.sh = lambda cmd, **k: subprocess.CompletedProcess(cmd, 1, "", "xcrun: error")
        self.assertEqual(r.leftovers(), [])


if __name__ == "__main__":
    unittest.main()
