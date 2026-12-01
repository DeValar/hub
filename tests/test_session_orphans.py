"""Servers a session's claude started that outlive it (hub.json -> tree.end_orphans, off by default). claude and its MCP
servers share the hub's process group; when claude exits without closing them (SIGKILL after the release wait, an OOM
kill, a crash, a server that ignores the end of its stdin) they are reparented to init and live on with the session's
tree mark (platforms.TREE_ENV), a few hundred megabytes each, one more set on every restart of a long-living session.
With the setting on, the host stops them when the claude of the session is gone: when the process exits (release, stop,
kill), before the session's next claude starts, and when hubd starts. What it stops is told by three things together: the
mark of this hub's session, the hub's process group, and no longer being a descendant of hubd. A background command
(Claude Code's Bash runs it in an OS session of its own) is not in the hub's group and goes on, as before: it ends with
end_tree when the session leaves for good."""
import tests  # noqa: F401 — hide the machine's settings
import os
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest

import platforms
from core.daemon import Hub
from hosts.streamjson import StreamHost
from platforms import posix, windows
from tests.fakes.procs import alive, kill

POSIX = unittest.skipIf(os.name == "nt", "POSIX: on Windows the session tree is held by a job")
TAG = platforms.TREE_ENV

# "claude": starts an MCP server stand-in in the hub's process group (it does not look at its stdin, as a server that
# does not notice the end of it) and a background command in an OS session of its own (Claude Code's Bash); writes both
# pids and lives while stdin is open
CLAUDE = """
import os, subprocess, sys
if "--help" in sys.argv or "auth" in sys.argv:   # StreamHost.fresh_prompt asks --help, the login probe `auth status`
    sys.exit()
sleep = [sys.executable, "-c", "import time; time.sleep(120)"]
mcp = subprocess.Popen(sleep, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
bg = subprocess.Popen(sleep, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL)
open(sys.argv[1] + ".tmp", "w").write(f"{mcp.pid} {bg.pid}")
os.replace(sys.argv[1] + ".tmp", sys.argv[1])
sys.stdin.buffer.read()
"""
SLEEPER = [sys.executable, "-c", "import time; time.sleep(120)"]


def until(pred, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.05)
    return False


def pids_in(path):
    try:
        with open(path) as f:
            return [int(x) for x in f.read().split()]
    except (OSError, ValueError):
        return []


@POSIX
class Orphans(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="orphans-")
        self.script = os.path.join(self.dir, "claude.py")
        with open(self.script, "w") as f:
            f.write(CLAUDE)
        self.count = 0

    def host(self, on=True):
        host = StreamHost(self.dir)
        host.orphans = on
        self.addCleanup(host.shutdown, 2.0, True)
        return host

    def session(self, host, name):
        """Bring a session up -> (the pid of its claude, of its MCP stand-in, of its background command)."""
        self.count += 1
        pid_file = os.path.join(self.dir, f"pids-{self.count}")
        host.claude = [sys.executable, self.script, pid_file]
        host.spawn(name, f"00000000-0000-0000-0000-{self.count:012d}", cwd=self.dir)
        self.assertTrue(until(lambda: len(pids_in(pid_file)) == 2), "the session did not start")
        mcp, bg = pids_in(pid_file)
        self.addCleanup(kill, mcp, time.time())
        self.addCleanup(kill, bg, time.time())
        return host.procs[name].popen.pid, mcp, bg

    def marked(self, tag, own_session=False, group_of=None):
        """A process with a mark that nobody here is the parent of (its parent is a launcher that exited): what a
        previous life of hubd, or a claude that was killed, left."""
        code = ("import subprocess, sys; "
                "p = subprocess.Popen(sys.argv[1:], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, "
                "start_new_session=" + str(own_session) + "); "
                "print(p.pid)")
        out = subprocess.run([sys.executable, "-c", code, *SLEEPER], env={**os.environ, TAG: tag}, capture_output=True,
                             text=True, timeout=30).stdout
        pid = int(out.strip())
        self.addCleanup(kill, pid, time.time())
        return pid

    def test_a_server_left_by_a_killed_claude_goes_before_the_next_claude(self):
        host = self.host()
        claude, mcp, bg = self.session(host, "a")
        os.kill(claude, signal.SIGKILL)
        self.assertTrue(until(lambda: host.procs["a"].popen.poll() is not None))
        self.assertTrue(alive(mcp))   # reparented to init, as in the field
        _, new_mcp, new_bg = self.session(host, "a")
        self.assertTrue(until(lambda: not alive(mcp)), "the server of the killed claude is still running")
        self.assertTrue(alive(bg), "a background command went with it")
        self.assertTrue(alive(new_mcp) and alive(new_bg))

    def test_nothing_changes_without_the_setting(self):
        host = self.host(on=False)
        claude, mcp, bg = self.session(host, "a")
        os.kill(claude, signal.SIGKILL)
        self.assertTrue(until(lambda: host.procs["a"].popen.poll() is not None))
        self.session(host, "a")
        time.sleep(0.5)   # portable: a negative check, there is no event to wait for
        self.assertTrue(alive(mcp) and alive(bg))

    def test_release_stop_and_kill_leave_no_server_behind(self):
        for how in ("release", "stop", "kill"):
            with self.subTest(how):
                host = self.host()
                claude, mcp, bg = self.session(host, how)
                {"release": lambda: host.release(how), "stop": lambda: host.release(how, now=True),
                 "kill": lambda: host.kill(how)}[how]()
                self.assertTrue(until(lambda: not alive(claude)))
                self.assertTrue(until(lambda: not alive(mcp)), f"{how}: the server of the session is still running")
                self.assertTrue(alive(bg), f"{how}: a background command went with it")

    def test_many_restarts_do_not_pile_servers_up(self):
        host = self.host()
        seen = []
        for _ in range(30):
            claude, mcp, bg = self.session(host, "a")
            seen.append(mcp)
            os.kill(claude, signal.SIGKILL)
            self.assertTrue(until(lambda: host.procs["a"].popen.poll() is not None))
        last = self.session(host, "a")[1]
        self.assertTrue(until(lambda: not any(alive(p) for p in seen)))
        self.assertTrue(alive(last))
        table, group = posix._table(), os.getpgrp()
        mine = [p for p, tag in posix._tags().items() if tag == host.tree_tag("a") and table.get(p, (0, 0))[1] == group]
        self.assertLessEqual(len(mine), 2, mine)   # the live claude and its server; the 30 background commands live apart

    def test_it_takes_only_what_the_session_left(self):
        host = self.host()
        _, live_mcp, live_bg = self.session(host, "b")   # another session, alive: its server is hubd's descendant
        _, mcp, _ = self.session(host, "a")
        os.kill(host.procs["a"].popen.pid, signal.SIGKILL)
        self.assertTrue(until(lambda: host.procs["a"].popen.poll() is not None))
        plain = self.marked("")   # in the group, no mark of this hub
        other_hub = self.marked(f"a@{tempfile.mkdtemp(prefix='other-hub-')}")
        other_name = self.marked(host.tree_tag("c"))
        own_session = self.marked(host.tree_tag("a"), own_session=True)   # a background command of the session
        self.assertEqual(host.end_orphans("a"), "ended 1")
        self.assertTrue(until(lambda: not alive(mcp)))
        time.sleep(0.5)   # portable: a negative check, there is no event to wait for
        for p in (live_mcp, live_bg, plain, other_hub, other_name, own_session):
            self.assertTrue(alive(p), p)

    def test_a_live_claude_keeps_its_servers(self):
        host = self.host()
        claude, mcp, bg = self.session(host, "a")
        self.assertEqual(host.end_orphans("a"), "ended 0")
        self.assertEqual(host.end_orphans(), "ended 0")
        time.sleep(0.3)   # portable: a negative check, there is no event to wait for
        self.assertTrue(alive(claude) and alive(mcp) and alive(bg))

    def test_hubd_start_takes_the_leftovers_of_every_session(self):
        host = self.host()
        gone_a, gone_b = self.marked(host.tree_tag("a")), self.marked(host.tree_tag("b"))
        bg = self.marked(host.tree_tag("a"), own_session=True)
        hub = types.SimpleNamespace(host=host, config={})
        Hub.sweep_orphans(hub)
        self.assertTrue(until(lambda: not alive(gone_a) and not alive(gone_b)))
        self.assertTrue(alive(bg))

    def test_the_spared_daemons_of_tree_keep_are_spared(self):
        host = self.host()
        kept = self.marked(host.tree_tag("a"))
        # the name the platform sees (macOS: the framework launcher execs Python.app with its own argv[0])
        host.keep = (os.path.basename(posix._procs([kept])[kept][1]),)
        self.assertEqual(host.end_orphans("a"), "ended 0, kept 1")
        self.assertTrue(alive(kept))

    def test_the_setting_is_on_only_for_true(self):
        for value, want in ((True, True), (False, False), (None, False), ("abc", False), ("true", False), (-1, False),
                            (0, False), (1, False), (10 ** 30, False), ([True], False), ({}, False)):
            with self.subTest(value=value):
                hub = types.SimpleNamespace(host=StreamHost(self.dir), config={"tree": {"end_orphans": value}})
                Hub.tree_keep(hub)
                self.assertIs(hub.host.orphans, want)
        for config in ({}, {"tree": None}, {"tree": "abc"}, {"tree": []}, {"tree": {}}):
            with self.subTest(config=config):
                hub = types.SimpleNamespace(host=StreamHost(self.dir), config=config)
                Hub.tree_keep(hub)
                self.assertIs(hub.host.orphans, False)

    def test_the_platform_call_takes_only_marked_orphans_of_the_hub_group(self):
        tag = f"x@{self.dir}"
        orphan, apart = self.marked(tag), self.marked(tag, own_session=True)
        child = subprocess.Popen(SLEEPER, env={**os.environ, TAG: tag}, stdin=subprocess.DEVNULL)   # ours: not an orphan
        self.addCleanup(lambda: (kill(child.pid), child.wait()))
        n = posix.end_tagged(lambda v: v == tag, orphans=True)
        self.assertEqual(n, 1)
        self.assertTrue(until(lambda: not alive(orphan)))
        self.assertTrue(alive(apart) and child.poll() is None)

    def test_windows_has_nothing_to_sweep(self):
        # the session's job takes the whole tree there (platforms/windows.end_tree)
        self.assertEqual(windows.end_tagged(lambda v: True, orphans=True), 0)


if __name__ == "__main__":
    unittest.main()
