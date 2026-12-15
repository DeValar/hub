"""Codex (experimental): the session's thread map, sessions/<name>/codex-threads.json — {core session id: Codex thread
id}. One reader for the host, hub take, the engine switch, the orphans and the subagent steps; a map that is not there
is a session that never ran on Codex, a damaged one is set aside next to it (not lost), one that cannot be read now
keeps every link: the host's write never starts from an empty map in its place."""
import tests  # noqa: F401 — do not see the machine's settings (~/.config/hub-core), see tests/__init__.py
import glob
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import platforms

from core import codexmodel, codexthreads, daemon, subagents
from hosts import codex_life
from hosts.codex import CodexHost, MuxHost

HERE = os.path.dirname(os.path.abspath(__file__))
FAKE_CODEX = os.path.join(HERE, "fakes", "fake_codex.py")


class ThreadMap(unittest.TestCase):
    def setUp(self):
        self.state = tempfile.mkdtemp(prefix="hubcxt-")
        self.addCleanup(platforms.current.rmtree, self.state)
        self.host = CodexHost(self.state, codex=(sys.executable, FAKE_CODEX))
        self.path = os.path.join(self.state, "sessions", "maps", "codex-threads.json")
        self.real_open = open

    def put(self, text):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def unreadable(self):
        """Reading the map fails for now (a lock, a network folder): what the host writes still lands."""
        def flaky(file, mode="r", *a, **kw):
            if os.path.abspath(str(file)) == os.path.abspath(self.path) and "r" in mode:
                raise PermissionError(13, "Permission denied", self.path)
            return self.real_open(file, mode, *a, **kw)
        return mock.patch("builtins.open", flaky)

    def test_two_threads_and_a_new_session_keep_each_other(self):
        self.host._remember("maps", "sid-1", "th-1")
        self.host._remember("maps", "sid-2", "th-2")
        self.assertEqual(self.read(), {"sid-1": "th-1", "sid-2": "th-2"})
        self.assertEqual((self.host._thread_of("maps", "sid-1"), self.host._thread_of("maps", "sid-2")), ("th-1", "th-2"))
        self.assertIsNone(self.host._thread_of("maps", "sid-3"))     # a new session: no thread, a new one
        self.assertIsNone(self.host._thread_of("docs", "sid-1"))     # no map at all: never on Codex

    def test_a_failed_read_keeps_the_map_and_the_new_link_comes_later(self):
        self.host._remember("maps", "sid-1", "th-1")
        with self.unreadable():
            self.host._remember("maps", "sid-2", "th-2")   # the first read and the one after it both fail
            self.host._remember("maps", "sid-3", "th-3")
            self.assertEqual(self.host._thread_of("maps", "sid-2"), "th-2")   # held by the host meanwhile
        self.assertEqual(self.read(), {"sid-1": "th-1"})   # not written from an empty map
        self.host._remember("maps", "sid-4", "th-4")
        self.assertEqual(self.read(), {"sid-1": "th-1", "sid-2": "th-2", "sid-3": "th-3", "sid-4": "th-4"})

    def test_resume_on_a_map_that_cannot_be_read_now_refuses(self):
        self.host._remember("maps", "sid-1", "th-1")
        mux = MuxHost(object(), self.host)
        with self.unreadable():
            with self.assertRaises(OSError):   # the spawn fails rather than starting a new thread
                self.host._resume_thread("maps", "sid-1")
            self.assertIn("PermissionError", self.host.thread_map_unreadable("maps", "sid-1"))   # hubd holds the resume
            self.assertIn("PermissionError", mux.thread_map_unreadable("maps", "sid-1", engine="codex"))
            self.assertIsNone(mux.thread_map_unreadable("maps", "sid-1", engine="claude"))   # not the Codex half's
            self.assertTrue(codex_life.has_thread(self.host, "maps", "sid-1"))   # a system agent: the same conversation tried
        self.assertIsNone(self.host.thread_map_unreadable("maps", "sid-1"))
        self.assertIsNone(self.host.thread_map_unreadable("docs", "sid-1"))   # no map: nothing to wait for
        self.assertEqual(self.host._resume_thread("maps", "sid-1"), "th-1")
        with self.unreadable():
            self.assertIsNone(self.host._resume_thread("maps", "sid-1", late=True))   # past hubd's wait: a new thread
            self.host._remember("maps", "sid-1", "th-new")
        self.assertEqual(self.read(), {"sid-1": "th-1"})   # the map untouched meanwhile
        self.host.shutdown(wait=0)   # hubd goes: what the map could not take is written
        self.assertEqual(self.read(), {"sid-1": "th-new"})

    def test_a_held_link_is_written_at_the_turns_end(self):
        self.host._remember("maps", "sid-1", "th-1")
        with self.unreadable():
            self.host._remember("maps", "sid-2", "th-2")
        self.host._remember("maps")   # what the turn's end does (turn/completed)
        self.assertEqual(self.read(), {"sid-1": "th-1", "sid-2": "th-2"})
        with mock.patch("tempfile.mkstemp") as temp:
            self.host._remember("maps")   # nothing held: nothing written
        temp.assert_not_called()

    def test_a_damaged_map_is_set_aside_not_lost(self):
        self.put('{"sid-1": "th-1", "sid-2"')
        self.assertIsNone(self.host._resume_thread("maps", "sid-1"))   # nothing to continue: a new thread
        self.assertFalse(codex_life.has_thread(self.host, "maps", "sid-1"))
        self.host._remember("maps", "sid-3", "th-3")
        self.assertEqual(self.read(), {"sid-3": "th-3"})
        (aside,) = glob.glob(self.path + ".damaged-*")
        with open(aside, encoding="utf-8") as f:
            self.assertEqual(f.read(), '{"sid-1": "th-1", "sid-2"')
        self.put("[1, 2]")   # JSON, but not a map
        self.host._remember("maps", "sid-4", "th-4")
        self.assertEqual(self.read(), {"sid-4": "th-4"})
        with open(self.path, "wb") as f:   # bytes that are not UTF-8
            f.write(b'{"sid-4": "th-\xff"}')
        self.assertIsNone(self.host._resume_thread("maps", "sid-4"))
        self.assertIsNone(self.host.thread_map_unreadable("maps", "sid-4"))   # damaged is not "wait"
        self.host._remember("maps", "sid-5", "th-5")
        self.assertEqual(self.read(), {"sid-5": "th-5"})
        self.assertEqual(len(glob.glob(self.path + ".damaged-*")), 3)

    def test_a_write_that_fails_otherwise_keeps_the_held_link(self):
        with self.unreadable():
            self.host._remember("maps", "sid-1", "th-1")
        with mock.patch("core.codexthreads.json.dump", side_effect=TypeError("x")):
            self.host._remember("maps")
        self.assertEqual(self.host._thread_of("maps", "sid-1"), "th-1")
        self.host._remember("maps")
        self.assertEqual(self.read(), {"sid-1": "th-1"})

    def test_a_leftover_temporary_file_does_not_stop_the_write(self):
        self.host._remember("maps", "sid-1", "th-1")
        os.makedirs(self.path + ".tmp")   # what an earlier write left under the old fixed name
        self.host._remember("maps", "sid-2", "th-2")
        self.assertEqual(self.read(), {"sid-1": "th-1", "sid-2": "th-2"})
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.path))), ["codex-threads.json", "codex-threads.json.tmp"])

    def test_the_same_link_again_writes_nothing(self):
        self.host._remember("maps", "sid-1", "th-1")
        with mock.patch("os.replace") as replace, mock.patch("tempfile.mkstemp") as temp:
            self.host._remember("maps", "sid-1", "th-1")   # every resume of the same thread
        replace.assert_not_called()
        temp.assert_not_called()

    def test_every_reader_reads_through_one_place(self):
        self.host._remember("maps", "sid-1", "th-1")
        self.host._remember("maps", "sid-2", "th-2")
        self.assertEqual(codexthreads.read(self.state, "maps"), {"sid-1": "th-1", "sid-2": "th-2"})
        self.assertEqual(codexmodel.take_command(self.state, "maps", "sid-1", codex="codex")[0][-1], "th-1")   # hub take
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": os.path.join(self.state, "no-claude")}):
            self.assertTrue(daemon.codex_only(self.state, "maps", "sid-2"))   # the engine switch back to Claude
        self.assertEqual(codex_life._name_of(self.host, "sid-2"), "maps")   # orphans of a previous hubd life
        # a map damaged or unreadable now: they find nothing and do not fail
        for spoil in (lambda: self.put("{"), self.unreadable):
            with (spoil() or mock.patch.dict(os.environ, {})):
                self.assertIsNone(codexmodel.take_command(self.state, "maps", "sid-1", codex="codex"))
                self.assertFalse(daemon.codex_only(self.state, "maps", "sid-2"))
                self.assertIsNone(codex_life._name_of(self.host, "sid-2"))
                self.assertIsNone(subagents.codex_steps("sid-2", "tool-1", self.state))
                self.assertIsNone(codexthreads.thread_of(self.state, "maps", "sid-1"))

    def test_an_old_map_is_read_and_an_old_core_reads_the_new_one(self):
        # the format is the same plain object: a rollback of the code reads what the new one wrote
        self.put(json.dumps({"sid-1": "th-1"}))
        self.host._remember("maps", "sid-2", "th-2")
        self.assertEqual(self.read(), {"sid-1": "th-1", "sid-2": "th-2"})


if __name__ == "__main__":
    unittest.main()
