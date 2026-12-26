"""Which `claude` a command the hub starts itself finds (core/nestedclaude): a `hub run` and a schedule job of a session —
the one that session runs, with its set; a job with no session behind it — the hub's. What the command names itself
(a path, its own settings) goes as is."""
import tests  # noqa: F401 — keep this machine's settings out
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import platforms
from core import catalog, engines, nestedclaude, ownclaude, realclaude
from hosts import streamjson
from modules.scheduler.clock import Clock
from tests.test_runjobs import Stand, env_without_service

POSIX = os.name != "nt"
EXE = platforms.current.CLAUDE_EXE
SET = ["--plugin-dir", "/p/tiles", "--mcp-config", "/s/maps/mcp.json"]


def norm(p):
    return os.path.normcase(os.path.realpath(p))


class Base(unittest.TestCase):
    """A hub on its own claude 2.1.400; another claude, the person's, is in PATH."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="job-claude-")
        self.addCleanup(platforms.current.rmtree, self.tmp)
        self.state, self.bin = os.path.join(self.tmp, "state"), os.path.join(self.tmp, "bin")
        self.cfg = os.path.join(self.tmp, "config", "hub.json")
        self.persons = self.put(os.path.join(self.bin, EXE), "persons")
        self.hubs = self.put(ownclaude.path(self.state, "2.1.400"), "hubs")
        self.settings()
        path = os.pathsep.join([self.bin, os.environ.get("PATH", "")])
        env = mock.patch.dict(os.environ, {"HUB_STATE_DIR": self.state, "HUB_CONFIG": self.cfg, "PATH": path,
                                           "HUB_TEST_CLAUDE_RELEASE": "2.1.400"})
        env.start()
        self.addCleanup(env.stop)
        for k in ("HUB_CLAUDE", "HUB_REAL_CLAUDE", "HUB_NESTED_FLAGS", "HUB_NESTED_DENY", ownclaude.MARK, *ownclaude.ENV):
            os.environ.pop(k, None)
        put = mock.patch.object(ownclaude, "_PUT", set())
        put.start()
        self.addCleanup(put.stop)

    def put(self, path, says):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", newline="\n") as f:
            f.write(f'#!/bin/sh\necho "{says} $*"\n')
        os.chmod(path, 0o755)
        return path

    def settings(self, **keys):
        os.makedirs(os.path.dirname(self.cfg), exist_ok=True)
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump(keys, f)

    def start(self, name="maps", claude=None, deny=()):
        """The session's process starts, as the host does it -> its environment."""
        host = streamjson.StreamHost(self.state, claude=[claude or self.hubs])
        return host.nested(name, ["--strict-mcp-config", *SET], dict(os.environ), deny)

    def st(self, name="maps", **sess):
        return {"sessions": {name: {"name": name, "state": "busy", **sess}}}

    def run_env(self, st, session="maps"):
        from core import runjobs
        runner = runjobs.Runner(self.state, lambda *a, **k: None, env=dict(os.environ))
        return runner.command_env({"id": "run7", "session": session}, st)

    def clock(self, st):
        clock = Clock(self.state)
        clock.tail.reader.state.update(st)
        return clock

    def found(self, env):
        return shutil.which("claude", path=env["PATH"])

    def same_as_session(self, env, session):
        self.assertEqual(norm(self.found(env)), norm(self.found(session)))
        for k in ("HUB_NESTED_FLAGS", "HUB_REAL_CLAUDE", "HUB_NESTED_DENY"):
            self.assertEqual(env.get(k), session.get(k), k)


class OfASession(Base):
    def test_a_run_has_the_claude_of_its_session(self):
        session = self.start(deny=("Edit(/w/**)",))
        env = self.run_env(self.st())
        self.same_as_session(env, session)
        self.assertEqual(norm(env["HUB_REAL_CLAUDE"]), norm(self.hubs))
        self.assertEqual((env["HUB_SESSION"], env["HUB_RUN"]), ("maps", "run7"))

    def test_a_schedule_command_and_a_check_have_it_too(self):
        session = self.start()
        clock = self.clock(self.st())
        env = clock.env({"id": "j", "command": "x", "command_by": {"session": "maps"}})
        self.same_as_session(env, session)
        self.assertEqual(env["HUB_SESSION"], "maps")
        with mock.patch("modules.scheduler.clock.subprocess.Popen") as popen:
            clock.check({"id": "w", "check": "x", "session": "maps"}, 1, 1, self.st())
        self.same_as_session(popen.call_args.kwargs["env"], session)
        self.assertEqual(popen.call_args.kwargs["env"]["HUB_SESSION"], "maps")

    def flags(self, env):
        with open(env["HUB_NESTED_FLAGS"], encoding="utf-8") as f:
            return json.load(f)

    def tools(self, *ids):
        """The hub's settings with the MCP servers ids, each with a key."""
        self.settings(base=[], mcp={i: {"server": {"command": f"/s/{i}", "env": {"KEY": "k-" + i}}} for i in ids})

    def servers(self, env):
        got = self.flags(env)
        self.assertEqual(got[::2], ["--mcp-config"])
        with open(got[1], encoding="utf-8") as f:
            return json.load(f)["mcpServers"]

    def test_a_session_at_work_keeps_its_version_and_one_asleep_takes_the_hubs(self):
        old = self.put(ownclaude.path(self.state, "2.1.390"), "old")
        self.start(claude=old)
        env = self.run_env(self.st())
        self.assertEqual((norm(env["HUB_REAL_CLAUDE"]), self.flags(env)), (norm(old), SET))
        for state in ("asleep", "parked", "retired", "held"):   # its next start takes the hub's
            env = self.run_env(self.st(state=state))
            self.assertEqual(norm(env["HUB_REAL_CLAUDE"]), norm(self.hubs), state)

    def test_a_session_asleep_has_the_set_of_its_record_now(self):
        self.tools("roads", "tiles")
        self.start()   # with /p/tiles, taken from it since
        st = self.st(state="asleep", tools=["roads"])
        self.assertEqual(self.servers(self.run_env(st)), {"roads": {"command": "/s/roads", "env": {"KEY": "k-roads"}}})
        with open(os.path.join(self.state, "sessions", "maps", nestedclaude.FLAGS), encoding="utf-8") as f:
            self.assertEqual(json.load(f), SET)   # the session's own file is its start's

    def test_a_renamed_session_takes_nothing_of_the_names_other_holders(self):
        self.tools("roads", "tiles")
        for name in ("tiles", "maps"):   # the previous name taken by a new session, the new one left by a removed one
            self.start(name)
        st = self.st(state="asleep", was=["tiles"], tools=["roads"])
        self.assertEqual(self.servers(self.run_env(st)), {"roads": {"command": "/s/roads", "env": {"KEY": "k-roads"}}})

    def test_a_session_not_started_since_the_update_has_its_set_and_denials(self):
        self.tools("roads")
        st = self.st(tools=["roads"], cwd="/w/maps")
        with mock.patch.object(nestedclaude.minihub, "on", return_value=True):
            env = self.run_env(st)
        self.assertEqual(list(self.servers(env)), ["roads"])
        self.assertIn("Bash(git commit:*)", json.loads(env["HUB_NESTED_DENY"]))

    def test_a_session_the_core_does_not_know_has_the_wrapper_alone(self):
        env = self.run_env({}, session="gone")
        self.assertEqual(env["HUB_NESTED_FLAGS"], "")
        self.assertEqual(norm(env["HUB_REAL_CLAUDE"]), norm(self.hubs))

    def test_a_deleted_session_has_the_wrapper_alone(self):
        self.tools("roads")
        self.start()   # its files and the tools of its record stay
        st = self.st(state="removed", tools=["roads"])
        for env in (self.run_env(st), self.clock(st).env({"id": "j", "command": "x", "command_by": {"session": "maps"}})):
            self.assertEqual((env["HUB_NESTED_FLAGS"], env["HUB_SESSION"]), ("", "maps"))
            self.assertEqual(norm(env["HUB_REAL_CLAUDE"]), norm(self.hubs))

    def test_a_version_that_is_gone_gives_the_hubs(self):
        old = self.put(ownclaude.path(self.state, "2.1.390"), "old")
        self.start(claude=old)
        os.remove(old)
        self.assertEqual(norm(self.run_env(self.st())["HUB_REAL_CLAUDE"]), norm(self.hubs))

    def test_the_servers_of_the_set_get_the_time_a_session_gives_them(self):
        self.start()
        self.assertEqual(self.run_env(self.st())["MCP_TIMEOUT"], catalog.MCP_TIMEOUT)
        with mock.patch.dict(os.environ, {"MCP_TIMEOUT": "7"}):
            self.assertEqual(self.run_env(self.st())["MCP_TIMEOUT"], "7")

    def test_a_set_that_cannot_be_written_leaves_the_wrapper_and_the_denials(self):
        self.tools("roads")
        with mock.patch.object(nestedclaude.catalog, "write_private", side_effect=OSError(28, "no space")), \
                mock.patch.object(nestedclaude.minihub, "on", return_value=True):
            env = self.run_env(self.st(state="asleep", tools=["roads"], cwd="/w/maps"))
        self.assertNotIn(norm(self.found(env)), (norm(self.hubs), norm(self.persons)))
        self.assertEqual(env["HUB_NESTED_FLAGS"], "")
        self.assertIn("Bash(git commit:*)", json.loads(env["HUB_NESTED_DENY"]))

    def test_a_wrapper_that_cannot_be_written_stops_no_job(self):
        self.start()
        with mock.patch.object(platforms.current, "nested", side_effect=PermissionError("held")):
            env = self.run_env(self.st())
        self.assertEqual(norm(self.found(env)), norm(self.hubs))

    def test_a_command_line_in_hub_claude_leaves_a_job_as_it_was(self):
        self.start()
        with mock.patch.dict(os.environ, {"HUB_CLAUDE": "runner claude-code"}):
            env = self.run_env(self.st())
        self.assertEqual(norm(self.found(env)), norm(self.persons))
        self.assertNotIn("HUB_NESTED_FLAGS", env)

    @unittest.skipUnless(POSIX, "a link to a folder")
    def test_the_wrapper_of_a_layer_is_named_by_the_pointer(self):
        repo = os.path.dirname(os.path.dirname(os.path.dirname(nestedclaude.SHIM)))
        self.start()
        self.assertEqual(self.found(self.run_env(self.st())), nestedclaude.SHIM)
        os.symlink(repo, os.path.join(self.state, "code"))   # the hub runs from a layer: its folder goes with the updates
        self.assertEqual(self.found(self.run_env(self.st())), os.path.join(self.state, "code", "hosts", "nested", "claude"))

    def test_the_persons_own_claude_when_the_hub_runs_it(self):
        self.settings(claude_source="local")
        self.start(claude=self.persons)
        env = {**os.environ, ownclaude.MARK: ",".join(ownclaude.ENV), **ownclaude.ENV}   # put by the hub on its own copy
        env = nestedclaude.job(env, self.state, self.st(), "maps")
        self.assertEqual(norm(env["HUB_REAL_CLAUDE"]), norm(self.persons))
        self.assertEqual([k for k in ownclaude.ENV if k in env], [])   # it updates itself

    def test_a_session_on_codex_stays_as_it_was(self):
        self.start()
        for sess in ({"engine": engines.CODEX}, {"model": engines.CODEX_PREFIX + "gpt-x"}):
            env = self.run_env(self.st(**sess))
            self.assertEqual(norm(self.found(env)), norm(self.persons))   # as in that session's own shell
            self.assertNotIn("HUB_NESTED_FLAGS", env)

    def test_what_is_kept_of_the_start_names_no_sign_in(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "tok-1", "ANTHROPIC_CUSTOM_HEADERS": "x: tok-2"}):
            self.start()
        with open(os.path.join(self.state, "sessions", "maps", nestedclaude.LAUNCHED), encoding="utf-8") as f:
            self.assertEqual(sorted(json.load(f)), ["claude", "deny"])


class OfNoSession(Base):
    def test_a_job_of_the_owner_or_a_plugin_has_the_hubs_claude_and_no_wrapper(self):
        clock = self.clock(self.st())
        for job in ({"id": "j", "command": "x", "command_by": {"owner": True}},
                    {"id": "j", "command": "x", "command_by": {"plugin": "ext:desk"}}):
            env = clock.env(job)
            self.assertEqual(norm(self.found(env)), norm(self.hubs))
            self.assertEqual([k for k in nestedclaude.KEYS if k in env], [])
            self.assertNotIn("HUB_SESSION", env)
            self.assertEqual({k: env.get(k) for k in ownclaude.ENV}, ownclaude.ENV)

    def test_a_hub_started_from_a_session_gives_a_job_nothing_of_it(self):
        with mock.patch.dict(os.environ, self.start("tiles", deny=("Edit",))):
            env = self.clock({}).env({"id": "j"})
        self.assertEqual(norm(self.found(env)), norm(self.hubs))
        self.assertEqual([k for k in nestedclaude.KEYS if k in env], [])

    def test_the_persons_own_claude_stays_where_path_has_it(self):
        self.settings(claude_source="local")
        env = self.clock({}).env({"id": "j"})
        self.assertEqual(norm(self.found(env)), norm(self.persons))

    def test_a_hub_with_no_copy_of_its_own_stays_as_it_was(self):
        os.remove(self.hubs)
        env = self.clock({}).env({"id": "j"})
        self.assertEqual(norm(self.found(env)), norm(self.persons))


@unittest.skipUnless(POSIX and shutil.which("bash"), "the fake claude is a shell script; Windows: test_nested_claude")
class ByTheRealWrapper(Base):
    """The command itself, through the run's wrapper and bash."""

    def out(self, command, **launch):
        s = Stand(self, env={**env_without_service(), "HUB_STATE_DIR": ""})
        hubs = self.put(ownclaude.path(s.dir, "2.1.400"), "hubs")
        streamjson.StreamHost(s.dir, claude=[launch.get("claude") or hubs]).nested("maps", ["--strict-mcp-config", *SET],
                                                                                   dict(os.environ))
        rid = s.request(command)
        s.until(rid, ("ended",))
        with open(os.path.join(s.folder(rid), "out.log"), encoding="utf-8") as f:
            return f.read()

    def test_claude_in_a_run_is_the_sessions_with_its_set(self):
        self.assertEqual(self.out("claude -p hi").strip(),
                         "hubs --setting-sources project,local --strict-mcp-config " + " ".join(SET) + " -p hi")

    def test_a_subcommand_a_full_path_and_the_calls_own_settings_go_as_written(self):
        self.assertEqual(self.out("claude --version").strip(), "hubs --version")
        self.assertEqual(self.out(f"{self.persons} -p hi").strip(), "persons -p hi")
        own = "-p hi --setting-sources user --strict-mcp-config --mcp-config /w/own.json"
        self.assertEqual(self.out(f"claude {own}").strip(), "hubs " + own)

    def test_a_version_removed_while_the_command_goes_is_replaced_and_said(self):
        self.start()
        env = {**os.environ, **self.start(claude=self.put(ownclaude.path(self.state, "2.1.390"), "old"))}
        os.remove(env["HUB_REAL_CLAUDE"])
        got = subprocess.run(["claude", "-p", "hi"], env=env, capture_output=True, text=True, timeout=60,
                             executable=shutil.which("claude", path=env["PATH"]))
        self.assertTrue(got.stdout.startswith("hubs --setting-sources project,local"), got)
        self.assertIn("2.1.390", got.stderr)
        self.assertIn("runs instead", got.stderr)


@unittest.skipIf(POSIX, "the wrapper as Windows starts it: from Git Bash and from cmd")
class OnWindows(Base):
    """The command itself on Windows: a `hub run` in Git Bash, a schedule job in cmd and in Git Bash."""
    WITH_SET = "REAL --setting-sources project,local --strict-mcp-config " + " ".join(SET) + " -p hi"

    def real(self):
        """A claude that says its arguments: a .cmd, as a shell script does not start here."""
        path = os.path.join(self.tmp, "real", "claude.cmd")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", newline="") as f:
            f.write("@echo REAL %*\r\n")
        return path

    def test_a_run(self):
        if not platforms.current._git_bash():   # as the run finds it (platforms job_shell), not `bash` in PATH
            self.skipTest("no Git Bash")
        s = Stand(self, env=env_without_service())
        streamjson.StreamHost(s.dir, claude=[self.real()]).nested("maps", ["--strict-mcp-config", *SET], dict(os.environ))
        rid = s.request("claude --version; claude -p hi")
        s.until(rid, ("ended",))
        with open(os.path.join(s.folder(rid), "out.log"), encoding="utf-8", errors="replace") as f:
            self.assertEqual([x.strip() for x in f if x.strip()], ["REAL --version", self.WITH_SET])

    def test_a_schedule_command_in_cmd_and_in_git_bash(self):
        self.start(claude=self.real())
        for shell, line in (("cmd", "claude --version & claude -p hi"), ("bash", "claude --version; claude -p hi")):
            with self.subTest(shell):
                if shell == "bash" and not platforms.current._git_bash():
                    self.skipTest("no Git Bash")
                self.schedule(shell, line)

    def schedule(self, shell, line):
        clock = Clock(self.state, config=lambda: {"schedule": {"shell": shell}})
        clock.tail.reader.state.update(self.st())
        job = {"id": f"j-{shell}", "command": line, "command_by": {"session": "maps"}, "run_slot": 1}
        clock.env({"id": job["id"]})   # makes the folder of the logs
        clock.start(job, 1)
        clock.running[job["id"]][0].wait(timeout=60)
        with open(os.path.join(clock.logs, f"{job['id']}.log"), encoding="utf-8", errors="replace") as f:
            self.assertEqual([x.strip() for x in f if x.strip() and not x.startswith("---")],
                             ["REAL --version", self.WITH_SET], shell)


class PastWrappers(unittest.TestCase):
    def test_only_a_wrappers_folder_goes(self):
        d = tempfile.mkdtemp()
        self.addCleanup(platforms.current.rmtree, d)
        path = os.pathsep.join([os.path.dirname(nestedclaude.SHIM), "", d])
        self.assertEqual(realclaude.past_wrappers(path), d)


if __name__ == "__main__":
    unittest.main()
