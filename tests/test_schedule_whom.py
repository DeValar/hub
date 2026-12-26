"""Whom `hub schedule add --session` and `hub schedule retarget` name. "hub" and a misspelt name were accepted, and the
job was paused only when it was due ("session hub is gone"): the hub session is called hub-core. The core still folds
such a job as it did (old journals hold them), so it is the command that finds the name out."""
import tests  # noqa: F401 — do not see the machine's settings
import json
import os
import subprocess
import sys
import tempfile
import unittest

import platforms
from core import journal, spool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(ROOT, "bin", "hub")
OWN = {"channel": "cli", "owner": True}


class Whom(unittest.TestCase):
    def setUp(self):
        self.state = tempfile.mkdtemp(prefix="schedule-whom-")
        self.addCleanup(platforms.current.rmtree, self.state)
        self.cfg = os.path.join(self.state, "hub.json")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({}, f)
        self.j = journal.Journal(os.path.join(self.state, "journal.jsonl"))
        for name, extra in (("hub-core", {"kind": "hub"}), ("maps", {"role": "agent", "about": "Maps"}), ("tiles", {})):
            self.start(name, **extra)

    def start(self, name, **extra):
        self.j.append("session.requested", name, {"cwd": self.state, "session_id": f"s-{name}", **OWN, **extra})
        self.j.append("session.started", name, {"session_id": f"s-{name}"})

    def remove(self, name):
        self.j.append("session.ended", name, {"reason": "logout"})   # only one not running leaves the list
        self.j.append("session.remove_requested", name, dict(OWN))
        self.assertEqual(self.st()["sessions"][name]["state"], "removed")

    def st(self):
        return journal.load_state(self.state)

    def hub(self, *args, me=None):
        """The command's outcome and the facts it put in the inbox."""
        env = {k: v for k, v in os.environ.items() if k not in ("HUB_SESSION", "HUB_EXTENSION", "HUB_MODULE")}
        env.update(HUB_STATE_DIR=self.state, HUB_CONFIG=self.cfg, HUB_CLI_WAIT="0", HUB_LANG="en",
                   **({"HUB_SESSION": me} if me else {}))
        r = subprocess.run([sys.executable, HUB, *args], env=env, capture_output=True, text=True, encoding="utf-8",
                           timeout=30, stdin=subprocess.DEVNULL)
        put = []
        for path, ev in spool.take(os.path.join(self.state, "spool")):
            os.unlink(path)
            put.append(ev)
        return r, put

    def add(self, session, *what, me=None):
        return self.hub("schedule", "add", "--session", session, "--every", "1h",
                        *(what or ("--prompt", "look at the tiles")), me=me)

    def goes_to(self, got, name):
        r, put = got
        self.assertEqual((r.returncode, [e["data"]["session"] for e in put]), (0, [name]), r.stdout + r.stderr)
        return put[0]

    def refused(self, got, name):
        r, put = got
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn(f"no session {name}", r.stderr)
        self.assertEqual((r.returncode, put), (1, []))

    def test_hub_is_the_hub_session_whatever_it_is_called(self):
        self.assertTrue(self.goes_to(self.add("hub"), "hub-core")["entity"].startswith("hub-core-"))
        self.goes_to(self.add("hub", me="maps"), "hub-core")
        self.goes_to(self.add("hub", "--id", "mon", "--command", "true"), "hub-core")
        self.goes_to(self.add("hub-core"), "hub-core")
        self.j.append("schedule.set", "look", {"session": "maps", "every": "1h", "prompt": "look", **OWN})
        self.goes_to(self.hub("schedule", "retarget", "look", "hub"), "hub-core")

    def test_the_jobs_set_for_hub_are_found_by_the_same_word(self):
        self.j.append("schedule.set", "new", {"session": "hub-core", "every": "1h", "prompt": "look", **OWN})
        self.j.append("schedule.set", "old", {"session": "hub", "every": "1h", "prompt": "look", **OWN})
        out = self.hub("schedule", "list", "--session", "hub")[0].stdout
        self.assertEqual([line.split()[0] for line in out.splitlines() if not line.startswith(" ")], ["new", "old"])
        jobs = os.path.join(self.state, "jobs.json")
        with open(jobs, "w", encoding="utf-8") as f:
            f.write("[]")
        _, (applied,) = self.hub("schedule", "apply", "--session", "hub", jobs)
        self.assertEqual(applied["data"]["scope"], {"session": "hub-core"})

    def test_a_set_names_the_sessions_of_its_jobs_the_same_way(self):
        jobs = os.path.join(self.state, "jobs.json")
        def applied(what, *scope):
            with open(jobs, "w", encoding="utf-8") as f:
                json.dump(what, f)
            r, put = self.hub("schedule", "apply", *scope, jobs)
            self.assertEqual((r.returncode, len(put)), (0, 1), r.stdout + r.stderr)
            return put[0]["data"]
        job = {"every": "1h", "prompt": "look"}
        got = applied([{"id": "a", "session": "hub", **job}, {"id": "b", "session": "tiles", **job},
                       {"id": "c", "session": "mpas", **job}, {"id": "d", "every": "1h", "command": "true"}])
        self.assertEqual([j.get("session") for j in got["jobs"]], ["hub-core", "tiles", "mpas", None])
        self.assertEqual((got["jobs"][1], got["scope"]), ({"id": "b", "session": "tiles", **job}, {}))
        self.j.append("schedule.applied", None, {**got, **OWN})
        self.assertEqual(self.st()["schedule"]["a"]["session"], "hub-core")
        self.assertEqual(applied({"jobs": None})["jobs"], None)   # the core says what is wrong with it
        self.assertEqual(applied([None, {"id": "e", "session": 7}])["jobs"], [None, {"id": "e", "session": 7}])

    def test_a_name_nobody_has_is_refused_at_once(self):
        self.refused(self.add("mpas"), "mpas")
        got = self.add("maps-old")
        self.refused(got, "maps-old")
        self.assertIn("maybe maps?", got[0].stderr)
        self.refused(self.add("mpas", "--id", "mon", "--command", "true"), "mpas")
        self.j.append("schedule.set", "look", {"session": "maps", "every": "1h", "prompt": "look", **OWN})
        self.refused(self.hub("schedule", "retarget", "look", "mpas"), "mpas")
        self.goes_to(self.hub("schedule", "retarget", "look", "tiles"), "tiles")

    def test_a_removed_session_is_refused_an_executor_too(self):
        self.remove("tiles")
        self.refused(self.add("tiles"), "tiles")
        # a message to a removed executor goes to whoever raised it; a job does not change hands unasked
        self.start("maps-legend", role="executor", raised_by="maps")
        self.goes_to(self.add("maps-legend"), "maps-legend")
        self.remove("maps-legend")
        self.refused(self.add("maps-legend"), "maps-legend")

    def test_a_former_name_is_the_session_it_became(self):
        self.j.append("session.stopped", "tiles", {})
        self.j.append("session.renamed", "tiles", {"to": "atlas", **OWN})
        self.assertIn("atlas", self.st()["sessions"])
        self.goes_to(self.add("tiles"), "atlas")
        self.goes_to(self.add("tiles", me="tiles"), "atlas")   # a command started before the renaming
        self.start("tiles")   # the name is taken again, and that session is removed: its job is not for atlas
        self.remove("tiles")
        self.refused(self.add("tiles"), "tiles")

    def test_an_executor_waiting_in_the_queue_may_have_its_job_first(self):
        self.j.append("task.queue_paused", None, {"why": "later", **OWN})
        self.j.append("task.run_requested", "maps-ci", {"task": "fix the build", "channel": "session", "sender": "maps"})
        st = self.st()
        self.assertEqual((st["runs"]["maps-ci"]["state"], "maps-ci" in st["sessions"]), ("queued", False))
        self.goes_to(self.add("maps-ci", me="maps"), "maps-ci")

    def test_a_session_that_names_itself_is_there(self):
        self.goes_to(self.add("fonts", me="fonts"), "fonts")   # its environment names it, the state may lag behind

    def test_a_job_the_core_accepted_before_still_folds(self):
        self.j.append("schedule.set", "old", {"session": "hub", "every": "1h", "prompt": "look", **OWN})
        self.assertEqual(self.st()["schedule"]["old"]["session"], "hub")


if __name__ == "__main__":
    unittest.main()
