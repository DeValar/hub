"""The iPhone e2e's stand (mobile/e2e/ios_sim.py) on the Mac: what it does to the Mac's simulators, with simctl faked —
the simulator itself runs only on a Mac with Xcode (the Mac bridge)."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import platforms

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mobile", "e2e"))
import ios_sim  # noqa: E402
import macroom  # noqa: E402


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


class TheMacsDisk(unittest.TestCase):
    """Somebody works on that Mac: a run does not start on a full disk and takes away what one cut short left there."""

    def setUp(self):
        self.said, self.killed = [], []
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(platforms.current.rmtree, self.tmp)
        for p in (mock.patch.object(tempfile, "tempdir", self.tmp),
                  mock.patch.object(macroom, "_running", dict)):
            p.start()
            self.addCleanup(p.stop)

    def log(self, *a):
        self.said.append(" ".join(map(str, a)))

    def folder(self, name):
        d = os.path.join(self.tmp, name)
        os.makedirs(os.path.join(d, "dd"))
        return d

    def test_not_started_with_less_free_than_a_run_needs(self):
        for free, starts in ((macroom.LEAST - 1, False), (macroom.LEAST, True)):
            with mock.patch.object(macroom.shutil, "disk_usage", lambda p, n=free: SimpleNamespace(free=n)):
                if starts:
                    macroom.enough(self.log)
                else:
                    self.assertRaisesRegex(RuntimeError, "not started", macroom.enough, self.log)

    def test_what_a_run_cut_short_left_goes_and_nothing_else(self):
        cut, mine, other, kept = (self.folder(n) for n in ("hub-ios-e2e-cut", "hub-ios-e2e-mine", "maps-1", "hub-ios-e2e-kept"))
        macroom.keep(kept)
        macroom.remember(cut, 101, ["/x/python3", "-m", "modules.web.server"])
        macroom.remember(cut, 102, ["/x/python3", "/x/fakehub.py", "--listen", "127.0.0.1:1"])   # its pid is another program's now
        macroom.remember(mine, 103, ["/x/python3", "-m", "modules.files.server"])
        running = {101: "/y/Python -m modules.web.server", 102: "/usr/bin/vim notes", 103: "/y/Python -m modules.files.server",
                   104: f"xcodebuild build-for-testing -derivedDataPath {os.path.join(cut, 'dd')}", os.getpid(): os.path.join(cut, "x")}
        with mock.patch.object(macroom, "_running", lambda: dict(running)), \
                mock.patch.object(macroom.os, "kill", lambda pid, sig: (self.killed.append((pid, sig)), running.pop(pid))):
            gone = macroom.leftovers(self.log, mine=mine)
        self.assertEqual(self.killed, [(101, signal.SIGTERM), (104, signal.SIGTERM)])
        self.assertEqual([os.path.exists(d) for d in (cut, mine, other, kept)], [False, True, True, True])
        self.assertEqual(len(gone), 1)
        self.assertEqual(macroom.leftovers(self.log, mine=mine), [])

    def test_a_server_that_went_by_itself_does_not_stop_the_new_run(self):
        cut = self.folder("hub-ios-e2e-cut")
        macroom.remember(cut, 101, ["/x/python3", "-m", "modules.web.server"])
        seen = [{101: "/y/Python -m modules.web.server"}, {}]

        def kill(pid, sig):
            raise ProcessLookupError(pid)
        with mock.patch.object(macroom, "_running", lambda: seen.pop(0) if seen else {}), mock.patch.object(macroom.os, "kill", kill):
            macroom.leftovers(self.log)
        self.assertFalse(os.path.exists(cut))

    def test_a_folder_still_in_use_stays(self):
        cut = self.folder("hub-ios-e2e-cut")
        macroom.remember(cut, 101, ["/x/python3", "-m", "modules.web.server"])
        clock = iter(range(0, 1000, 5))
        for running in ({101: "/y/Python -m modules.web.server"}, None):   # it does not end when asked; ps did not answer
            with self.subTest(running=running), mock.patch.object(macroom, "_running", lambda r=running: r), \
                    mock.patch.object(macroom.os, "kill", lambda pid, sig: None), \
                    mock.patch.object(macroom.time, "time", lambda: next(clock)), mock.patch.object(macroom.time, "sleep", lambda s: None):
                self.assertEqual(macroom.leftovers(self.log), [])
            self.assertTrue(os.path.exists(cut))
        self.assertEqual(sum("still in use" in s for s in self.said), 2)


if __name__ == "__main__":
    unittest.main()
