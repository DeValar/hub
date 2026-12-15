"""Codex (experimental): a hub session on the Codex CLI — a `codex app-server` host
next to claude, with a fake codex (tests/fakes/fake_codex.py). The model `codex/<model>` on a session moves it to Codex;
the others stay on claude, as they were. Delivery is by fact: a turn with a marker is recognised by the userMessage in
the Codex stream, there are no hooks."""
import tests  # noqa: F401 — do not see the machine's settings (~/.config/hub-core), see tests/__init__.py
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import platforms

from core import journal, spool
from core.daemon import Hub
from hosts.codex import CodexHost, MuxHost
from hosts.streamjson import StreamHost

HERE = os.path.dirname(__file__)
FAKE_CLAUDE = os.path.join(HERE, "fakes", "fake_claude_stream.py")
FAKE_CODEX = os.path.join(HERE, "fakes", "fake_codex.py")
MODEL = "codex/gpt-test"


class CodexHostTest(unittest.TestCase):
    MODEL_SEEN = "gpt-test"   # the model Codex was started with
    def setUp(self):
        self.enterContext(mock.patch.dict(os.environ, {"HUB_CODEX": "1"}))   # Codex next to claude: the hub's setting
        self.state = tempfile.mkdtemp(prefix="hubcx-")
        self.argv = os.path.join(self.state, "argv")
        self.codex_home = os.path.join(self.state, "codex-home")
        self.hub = self.new_hub()
        self.hub.start()

    def tearDown(self):
        self.hub.host.kill_server()
        time.sleep(0.2)
        platforms.current.rmtree(self.state)

    def new_hub(self, extra_env=None):
        env = {"FAKE_TURN_S": "0.2", "FAKE_ARGV_DIR": self.argv, **(extra_env or {})}
        stream = StreamHost(self.state, claude=(sys.executable, FAKE_CLAUDE), env=env)
        codex = CodexHost(self.state, codex=(sys.executable, FAKE_CODEX), env=env)
        return Hub(self.state, MuxHost(stream, codex), registry_dir=os.path.join(self.state, "registry"))

    def cx(self):
        """The Codex host: in a mix, its half; in a hub entirely on Codex, the host itself."""
        return self.hub.host.codex if isinstance(self.hub.host, MuxHost) else self.hub.host

    def cli(self, type, entity=None, **data):
        spool.put(os.path.join(self.state, "spool"), type, entity, data)

    def until(self, pred, timeout=10.0):
        end = time.time() + timeout
        while time.time() < end:
            self.hub.tick()
            if pred():
                return
            time.sleep(0.03)
        self.fail(f"did not wait; {self.hub.state['sessions']} {self.hub.state['messages']}")

    def sess(self, name):
        return self.hub.state["sessions"].get(name, {})

    def events(self, type, entity=None, **match):
        return [e for e in journal.read(self.hub.journal.path) if e["type"] == type
                and e["seq"] > getattr(self, "since", 0)   # after the engine switch note's turn (codex_session)
                and (entity is None or e.get("entity") == entity)
                and all(e["data"].get(k) == v for k, v in match.items())]

    def send(self, to, text, **extra):
        before = set(self.hub.state["messages"])
        self.cli("message.received", to=to, text=text, **extra)
        self.until(lambda: set(self.hub.state["messages"]) - before)
        (mid,) = set(self.hub.state["messages"]) - before
        return mid

    def delivered(self, mid):
        return self.hub.state["messages"][mid]["state"] == "delivered"

    def said(self, name):
        return [e["data"]["text"] for e in self.events("session.said", name)]

    def settled(self, name):
        """Free, and nothing on its way to it."""
        return self.sess(name).get("state") == "idle" and not any(
            m["session"] == name and m["state"] in ("queued", "typing") for m in self.hub.state["messages"].values())

    def codex_session(self, name):
        """A new session the owner moved to a codex/… model: the process is restarted, now as codex app-server."""
        self.cli("session.requested", name, cwd=self.state, session_id=f"sid-{name}")
        self.until(lambda: self.sess(name).get("state") == "idle")
        self.cli("session.model_set", name, model=MODEL, channel="web", owner=True)
        self.until(lambda: self.hub.host.host_of(name) == "codex" and self.sess(name).get("state") == "idle"
                   and self.sess(name).get("model") == MODEL)
        # the core's note about the engine switch (two-engines spec §4.3) is its first turn on Codex: done before the test
        note = self.sess(name).get("engine_note")
        if note:
            self.until(lambda: self.delivered(note) and self.sess(name)["state"] == "idle"
                       and any(e["type"] == "turn.result" and e.get("entity") == name
                               for e in journal.read(self.hub.journal.path)))
            self.since = self.hub.state["seq"]   # the test sees what comes after it

    def test_message_reaches_codex_and_turn_is_seen(self):
        self.codex_session("a")
        mid = self.send("a", "hello", channel="web", owner=True)
        self.until(lambda: self.delivered(mid) and self.sess("a")["state"] == "idle"
                   and self.events("turn.result", "a"))
        started = self.events("turn.started", "a")
        self.assertEqual(started[-1]["data"]["marker"], mid)   # delivery is by the userMessage in the Codex stream
        self.assertTrue(any(t.startswith("ok: ") and "hello" in t for t in self.said("a")), self.said("a"))
        result = self.events("turn.result", "a")[-1]["data"]
        self.assertFalse(result["is_error"])
        self.assertIn("hello", result["text"])
        # the turn's tokens are the sum of its model calls (two in the fake), the conversation length is the last call
        self.assertEqual((result["tokens_in"], result["tokens_out"], result["context"]), (210, 25, 110))
        info = self.sess("a").get("info") or {}
        self.assertEqual(info.get("host"), "codex")
        self.assertEqual(info.get("model"), self.MODEL_SEEN)

    def test_tool_step_is_in_the_feed(self):
        self.codex_session("a")
        with open(os.path.join(self.state, "marker-file.txt"), "w") as f:
            f.write("x")
        mid = self.send("a", "/ls")
        self.until(lambda: self.delivered(mid) and self.events("turn.tool_result", "a"))
        tool = self.events("turn.tool", "a")[-1]["data"]
        self.assertEqual(tool["name"], "Bash")
        self.assertIn("ls", tool["input"]["command"])
        res = self.events("turn.tool_result", "a")[-1]["data"]
        self.assertEqual(res["id"], tool["id"])
        self.assertIn("marker-file.txt", res["text"])
        self.assertFalse(res["error"])

    def test_conversation_continues_after_the_process_restarts(self):
        # the codex process crashed mid-turn — the core starts it again, the conversation is the same (thread/resume)
        self.codex_session("a")
        mid = self.send("a", "first")
        self.until(lambda: self.delivered(mid) and self.sess("a")["state"] == "idle")
        self.send("a", "/crash")
        self.until(lambda: self.events("session.exited", "a"))
        self.until(lambda: self.sess("a").get("state") == "idle" and self.events("session.started", "a", source="resume"))
        # the core's "continue the cut turn" note has its turn first: a message sent during it goes into that turn
        self.until(lambda: self.settled("a"))
        mid = self.send("a", "after the crash")
        self.until(lambda: self.delivered(mid) and any("after the crash" in t for t in self.said("a")))
        self.assertTrue(any("after the crash" in t and "remembers" in t for t in self.said("a")), self.said("a"))
        self.assertEqual(self.sess("a").get("session_id"), "sid-a")   # the core keeps its own session id, the Codex thread is the host's

    def resumes(self):
        with open(self.calls, encoding="utf-8") as f:
            return [c["params"] for c in map(json.loads, f) if c["method"] == "thread/resume"]

    def restart_with_calls(self, **env):
        self.calls = os.path.join(self.state, "calls.jsonl")
        self.hub.host.kill_server()
        self.hub = self.new_hub({"FAKE_CODEX_CALLS": self.calls, **env})
        self.hub.start()

    def test_resume_does_not_ask_for_the_history(self):
        # thread/resume answers the whole conversation as thread.turns unless excludeTurns: true: a session's 5.6 GB
        # rollout became one line of that size in hubd (OOM), while the host reads only the thread id, model and cwd
        self.restart_with_calls(FAKE_RESUME_PAD="200000")
        self.codex_session("a")
        for text in ("first", "second"):
            mid = self.send("a", text)
            self.until(lambda: self.delivered(mid) and self.sess("a")["state"] == "idle")
        self.send("a", "/crash")
        self.until(lambda: self.events("session.exited", "a"))
        self.until(lambda: self.sess("a").get("state") == "idle" and self.events("session.started", "a", source="resume"))
        # the core's "continue the cut turn" note has its turn first: a message sent during it goes into that turn
        self.until(lambda: self.settled("a"))
        (params,) = self.resumes()
        self.assertIs(params.get("excludeTurns"), True)
        mid = self.send("a", "after the crash")   # the conversation is restored from the thread, not from the answer
        self.until(lambda: self.delivered(mid) and any("after the crash" in t for t in self.said("a")))
        self.assertTrue(any("after the crash" in t and "remembers" in t for t in self.said("a")), self.said("a"))

    def test_the_second_resume_after_an_active_writer_refusal_keeps_the_flag(self):
        # the account pool: the previous process still writes the thread — the same thread is asked again in a moment
        self.restart_with_calls(FAKE_RESUME_WRITER_ONCE="1")
        with mock.patch("hosts.codex.WRITER_WAIT", 0.1):
            self.codex_session("a")
            mid = self.send("a", "first")
            self.until(lambda: self.delivered(mid) and self.sess("a")["state"] == "idle")
            self.send("a", "/crash")
            self.until(lambda: self.events("session.exited", "a"))
            self.until(lambda: self.sess("a").get("state") == "idle" and self.events("session.started", "a", source="resume"))
        # the core's "continue the cut turn" note has its turn first: a message sent during it goes into that turn
        self.until(lambda: self.settled("a"))
        first, again = self.resumes()
        self.assertEqual((first.get("excludeTurns"), again.get("excludeTurns")), (True, True))
        self.assertEqual(first["threadId"], again["threadId"])

    def test_the_fake_codex_answers_the_history_unless_excluded(self):
        # the fake is the proof of the two tests above: without excludeTurns the answer carries every turn
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "fake-threads"))
            with open(os.path.join(tmp, "fake-threads", "t1.json"), "w") as f:
                json.dump(["one", "two", "three"], f)
            ask = "".join(json.dumps(m) + "\n" for m in (
                {"id": 0, "method": "initialize", "params": {}},
                {"id": 1, "method": "thread/resume", "params": {"threadId": "t1"}},
                {"id": 2, "method": "thread/resume", "params": {"threadId": "t1", "excludeTurns": True}}))
            out = subprocess.run([sys.executable, FAKE_CODEX], input=ask, capture_output=True, text=True, timeout=30,
                                 env={**os.environ, "CODEX_HOME": tmp, "FAKE_RESUME_PAD": "1000"}).stdout
        by = {m["id"]: m for m in map(json.loads, out.splitlines()) if "id" in m}
        self.assertEqual(len(by[1]["result"]["thread"]["turns"]), 3)
        self.assertGreater(len(json.dumps(by[1])), 3000)
        self.assertNotIn("turns", by[2]["result"]["thread"])

    def test_resume_failure_does_not_start_a_new_conversation(self):
        # a thread/resume failure other than "no such conversation" (network, sign-in) — no new thread with an empty history
        self.codex_session("a")
        mid = self.send("a", "first")
        self.until(lambda: self.delivered(mid) and self.sess("a")["state"] == "idle")
        self.cx().env["FAKE_RESUME_ERROR"] = "stream disconnected"
        spawns = len(self.events("host.done", "a", do="spawn"))
        self.send("a", "/crash")
        self.until(lambda: len(self.events("host.done", "a", do="spawn")) >= spawns + 2)
        with open(os.path.join(self.state, "sessions", "a", "codex-threads.json")) as f:
            threads = json.load(f)
        self.assertEqual(len(set(threads.values())), 1)   # the same thread, no second one
        fresh = [e for e in journal.read(self.hub.journal.path) if e["type"] == "session.started"
                 and e.get("entity") == "a" and e["data"].get("source") == "startup" and e["src"] == "host"]
        self.assertEqual(len(fresh), 1)   # Codex started a thread once — when the session was moved
        del self.cx().env["FAKE_RESUME_ERROR"]
        self.until(lambda: self.events("session.started", "a", source="resume"), timeout=30)

    def test_a_map_that_cannot_be_read_now_loses_no_link(self):
        # the thread map read failed for a moment (a lock, a full disk, a network folder): the restart neither starts a
        # new thread for a session that has one nor writes the map anew from an empty one — every link stays
        self.codex_session("a")
        mid = self.send("a", "first")
        self.until(lambda: self.delivered(mid) and self.sess("a")["state"] == "idle")
        path = os.path.join(self.state, "sessions", "a", "codex-threads.json")
        with open(path, encoding="utf-8") as f:
            threads = json.load(f)
        threads["sid-before"] = "th-before"   # an earlier conversation of the session, from before a /clear
        with open(path, "w", encoding="utf-8") as f:
            json.dump(threads, f)
        real_open, broken = open, [True]

        def flaky(file, *a, **kw):
            if broken[0] and os.path.abspath(str(file)) == os.path.abspath(path):
                raise PermissionError(13, "Permission denied", path)
            return real_open(file, *a, **kw)
        started = lambda: [e for e in journal.read(self.hub.journal.path) if e["type"] == "session.started"  # noqa: E731
                           and e.get("entity") == "a" and e["src"] == "host"]
        before = len(started())
        with mock.patch("builtins.open", flaky), mock.patch("core.daemon.CODEX_MAP_STEP", 0.05, create=True):
            self.send("a", "/crash")
            self.until(lambda: self.events("session.exited", "a"))
            end = time.time() + 1.5   # the resume waits in hubd while the map does not read
            while time.time() < end:
                self.hub.tick()
                time.sleep(0.03)
            self.assertEqual(len(started()), before)
            self.assertNotEqual(self.sess("a").get("state"), "failed")
            broken[0] = False
            self.until(lambda: len(started()) > before, timeout=60)
        self.assertEqual([e["data"].get("source") for e in started()[before:]], ["resume"])   # not a new thread
        with open(path, encoding="utf-8") as f:
            self.assertEqual(json.load(f), threads)

    def test_a_map_that_stays_unreadable_gives_a_new_thread_and_keeps_the_old_links(self):
        self.codex_session("a")
        mid = self.send("a", "first")
        self.until(lambda: self.delivered(mid) and self.sess("a")["state"] == "idle")
        path = os.path.join(self.state, "sessions", "a", "codex-threads.json")
        with open(path, encoding="utf-8") as f:
            threads = {**json.load(f), "sid-before": "th-before"}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(threads, f)
        real_open, broken = open, [True]

        def flaky(file, *a, **kw):
            if broken[0] and os.path.abspath(str(file)) == os.path.abspath(path):
                raise PermissionError(13, "Permission denied", path)
            return real_open(file, *a, **kw)
        with mock.patch("builtins.open", flaky), mock.patch("core.daemon.CODEX_MAP_STEP", 0.05, create=True), \
                mock.patch("core.daemon.CODEX_MAP_WAIT", 0.5, create=True):   # create: the same test on an older core
            self.send("a", "/crash")
            self.until(lambda: self.events("session.started", "a", source="startup"), timeout=30)
            self.until(lambda: self.settled("a"))
            broken[0] = False
        mid = self.send("a", "after")   # the turn's end writes the link the map could not take
        self.until(lambda: self.delivered(mid) and self.settled("a"))
        with open(path, encoding="utf-8") as f:
            now = json.load(f)
        self.assertEqual(now["sid-before"], "th-before")
        self.assertNotEqual(now["sid-a"], threads["sid-a"])   # the new thread of the session, the others kept

    def slow_turns(self, step_s):
        """/slow of the fake in steps of step_s: with 0.2 s ones a slow machine ended the turn before the test's
        interrupt or insert came (winstand, 2026-11-05)."""
        self.hub.host.kill_server()
        self.hub = self.new_hub({"FAKE_TURN_S": str(step_s)})
        self.hub.start()

    def test_message_mid_turn_is_steered_into_the_same_turn(self):
        self.slow_turns(1.5)   # 4.5 s: the insert comes while the turn runs
        self.codex_session("a")
        first = self.send("a", "/slow")
        self.until(lambda: self.sess("a")["state"] == "busy")
        later = self.send("a", "more", now=True, channel="web", owner=True)   # urgent — mid-turn (like an insert into claude's stdin)
        self.until(lambda: self.delivered(first) and self.delivered(later) and self.sess("a")["state"] == "idle"
                   and self.events("turn.result", "a"))
        # one turn: Codex took the insert into the running turn (turn/steer), not as the next turn
        self.assertTrue(any("/slow" in t and "more" in t for t in self.said("a")), self.said("a"))
        self.assertEqual(len(self.events("turn.result", "a")), 1)

    def test_question_becomes_a_card_and_answer_reaches_codex(self):
        self.codex_session("a")
        self.send("a", "/ask")
        self.until(lambda: self.sess("a").get("asks"))
        ask = self.sess("a")["asks"][0]
        self.assertIn("Which color?", json.dumps(ask, ensure_ascii=False))
        self.until(lambda: self.sess("a")["state"] == "idle")   # the question is a card, it does not hold the turn
        self.cli("permission.answered", "a", request_id=ask["request_id"], behavior="allow",
                 answers={"Which color?": "blue"}, channel="web", owner=True)
        self.until(lambda: any("blue" in t for t in self.said("a")))

    def test_async_question_becomes_a_card_and_answer_reaches_codex(self):
        """Pilot 2026-10-19: the Codex model asks with the request_user_input_async tool — this is not a request to the
        client but an agentMessage with a questions field (schema 0.162: AsyncUserInputQuestion {title, options}); the
        turn goes on and ends. The question is a card, the owner's answer is the next message in the same thread."""
        self.codex_session("a")
        self.send("a", "/ask_async")
        self.until(lambda: self.sess("a").get("asks"))
        ask = self.sess("a")["asks"][0]
        q = ask["input"]["questions"][0]
        self.assertEqual((q["question"], [o["label"] for o in q["options"]]), ("Which color?", ["blue", "red"]))
        self.until(lambda: self.sess("a")["state"] == "idle" and self.events("turn.result", "a"))
        self.assertFalse([e for e in self.events("host.error", "a") if e["data"].get("do") == "respond"])
        self.assertFalse([t for t in self.said("a") if "- blue" in t])   # in the feed as a card, not also as a reply
        self.cli("permission.answered", "a", request_id=ask["request_id"], behavior="allow",
                 answers={"Which color?": "blue"}, channel="web", owner=True)
        self.until(lambda: any("blue" in t and "Which color?" in t for t in self.said("a")))
        self.assertFalse(self.sess("a").get("asks"))

    def test_async_question_refused_by_the_core_tells_the_session_why(self):
        """A core refusal with its own text (the owner is away — decide yourself; a mini-hub executor may not ask) goes
        to the session as an insert: Codex does not wait for an answer to an async question, and without it the session
        would wait for an answer that will not come. "Shown as a card" is not forwarded (an extra turn)."""
        self.codex_session("a")
        self.cli("owner.away", None, channel="web", owner=True)
        self.send("a", "/ask_async")
        self.until(lambda: any("The owner is away" in t for t in self.said("a")))
        # main since 2026-10: the card of an away owner stays (marked away) and waits for his return
        self.assertTrue(all(q.get("away") for q in self.sess("a").get("asks") or []))
        self.cli("owner.back", None, channel="web", owner=True)
        before = len(self.events("turn.started", "a"))
        self.send("a", "/ask_async")
        self.until(lambda: self.sess("a").get("asks") and self.sess("a")["state"] == "idle")
        time.sleep(0.5)   # portable: a check that nothing more starts — a pause is what it waits through
        self.hub.tick()
        self.assertEqual(len(self.events("turn.started", "a")), before + 1)   # the question's turn and nothing more

    def test_turn_result_is_every_final_message_of_the_turn(self):
        """Codex writes several messages per turn: the question to the owner is not always in the last one (pilot
        2026-10-19: the result is "waiting for your decision", the question is in the one before). The result is every
        final_answer message of the turn, without commentary."""
        self.codex_session("a")
        self.send("a", "/many")
        self.until(lambda: self.events("turn.result", "a"))   # after the engine switch note's turn (self.since)
        text = self.events("turn.result", "a")[-1]["data"]["text"]
        self.assertIn("Done: a fix in the file.", text)
        self.assertIn("roll out to prod", text)
        self.assertNotIn("Looking at the code.", text)
        self.send("a", "/ask_async")
        self.until(lambda: len(self.events("turn.result", "a")) == 2)
        text = self.events("turn.result", "a")[-1]["data"]["text"]
        self.assertNotIn("Which color?", text)   # the question is a card, not a second "waiting for you" from the result (as with Claude)
        self.assertEqual(text, "Waiting for your decision.")
        self.send("a", "plain turn")   # without phases (old models) — as before: the last message
        self.until(lambda: len(self.events("turn.result", "a")) == 3)
        self.assertIn("plain turn", self.events("turn.result", "a")[-1]["data"]["text"])

    def test_interrupt_ends_the_turn(self):
        self.slow_turns(3)   # the interrupt ends it at the next step, long before its 9 s
        self.codex_session("a")
        self.send("a", "/slow")
        self.until(lambda: self.sess("a")["state"] == "busy")
        self.cli("session.interrupt_requested", "a", channel="web", owner=True)
        self.until(lambda: self.sess("a")["state"] == "idle" and self.events("turn.result", "a", is_error=True))
        self.assertFalse(self.events("turn.result", "a", is_error=False))   # ended by the interrupt, not by itself

    def test_compact_is_not_a_turn(self):
        # /compact on Codex is thread/compact/start, compaction runs as its own turn without input: the core gets session.compacted, not a result
        self.codex_session("a")
        mid = self.send("a", "first")
        self.until(lambda: self.delivered(mid) and self.sess("a")["state"] == "idle")
        results = len(self.events("turn.result", "a"))
        self.cli("session.compact_requested", "a", channel="web", owner=True)
        self.until(lambda: self.events("session.compacted", "a", ok=True))
        self.assertEqual(len(self.events("turn.result", "a")), results)
        mid = self.send("a", "after compaction")
        self.until(lambda: self.delivered(mid) and any("after compaction" in t for t in self.said("a")))

    def test_claude_login_does_not_reach_codex(self):
        # Codex does not get the Claude Code environment (sign-in, gateway, account token); the session gets its name and the hub
        self.cx().env.update({"CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat-x", "ANTHROPIC_BASE_URL": "http://gw",
                                        "ANTHROPIC_CUSTOM_HEADERS": "x-hub: 1", "ANTHROPIC_API_KEY": "sk-ant-x"})
        self.codex_session("a")
        (path,) = glob.glob(os.path.join(self.argv, "codex-a-*.json"))
        with open(path) as f:
            dump = json.load(f)
        env = dump["env"]
        self.assertFalse([k for k in env if k.startswith(("CLAUDE", "ANTHROPIC"))], sorted(env))
        self.assertEqual(env["HUB_SESSION"], "a")
        self.assertEqual(env["HUB_STATE_DIR"], self.state)

    def test_other_sessions_stay_on_claude(self):
        self.codex_session("a")
        self.cli("session.requested", "b", cwd=self.state, session_id="sid-b")
        self.until(lambda: self.sess("b").get("state") == "idle")
        mid = self.send("b", "hello")
        self.until(lambda: self.delivered(mid) and self.said("b"))
        self.assertEqual(self.hub.host.host_of("b"), "stream")
        self.assertEqual(self.said("b")[-1], "ok: hello")   # the fake claude's reply

    def test_back_to_claude_model_moves_session_back(self):
        self.codex_session("a")
        self.cli("session.model_set", "a", model="default", channel="web", owner=True)
        self.until(lambda: self.hub.host.host_of("a") == "stream" and self.sess("a").get("state") == "idle")
        mid = self.send("a", "claude again")
        self.until(lambda: self.delivered(mid) and "ok: claude again" in self.said("a"))


class AnswerTest(unittest.TestCase):
    """The turn result and a question without a host: a long answer, a question with empty text."""

    def test_long_answer_keeps_the_last_message_whole(self):
        from types import SimpleNamespace
        from hosts import codex
        proc = SimpleNamespace(texts=[("final_answer", "a" * 5000), ("final_answer", "Question: ship to prod now?")],
                               last_text="Question: ship to prod now?")
        text = codex._answer(proc, limit=4000)
        self.assertLessEqual(len(text), 4000)
        self.assertTrue(text.startswith("aaa") and text.endswith("Question: ship to prod now?"), text[-60:])
        proc.texts = [("final_answer", "x" + "y" * 5000)]   # a single long one — from the start, as before
        self.assertEqual(codex._answer(proc, limit=4000), "x" + "y" * 3999)

    def test_a_long_result_goes_whole_up_to_the_journal_limit(self):
        # as from claude (hosts/streamjson): the journal's limit, not 4000; longer — cut with its length, lessons scanned
        from hosts import codex
        from core import journal
        host = codex.CodexHost.__new__(codex.CodexHost)
        proc = codex.CodexProcess.__new__(codex.CodexProcess)
        proc.texts, proc.last_text, proc.spent, proc.usage = [("final_answer", "x" * 6000)], "", [0, 0], {}
        proc.turn = proc.compacting = proc.thread = None
        proc.started = None
        host.procs, host._flush = {"a": proc}, lambda p: None
        facts = host._line("a", {"method": "turn/completed", "params": {"turn": {"id": "t1", "status": "completed"}}})
        res = next(f[2] for f in facts if f[0] == "turn.result")
        self.assertEqual(len(res["text"]), 6000)
        self.assertNotIn("cut", res)
        proc.texts = [("final_answer", "y" * (journal.TEXT_MAX + 10) + "\n\nLessons\n- one lesson")]
        facts = host._line("a", {"method": "turn/completed", "params": {"turn": {"id": "t2", "status": "completed"}}})
        res = next(f[2] for f in facts if f[0] == "turn.result")
        self.assertEqual((len(res["text"]), res["cut"]), (journal.TEXT_MAX, len(proc.texts[0][1])))
        self.assertIn("lessons", res)

    def test_only_the_cores_card_reply_is_not_forwarded(self):
        from hosts import codex
        from core import reducer
        self.assertTrue(codex._detached(reducer.ASK_DETACHED.format(qid="q709", hours=24)))
        self.assertFalse(codex._detached("The owner is away until 18:00" + reducer.ASK_DEFERRED))
        self.assertFalse(codex._detached(reducer.ASK_DETACHED.format(qid="q709", hours=24) + " And more."))

    def test_the_card_reply_says_a_question_holds_only_its_part(self):
        from core import reducer
        text = reducer.ASK_DETACHED.format(qid="q709", hours=24)
        self.assertIn("first do everything that does not depend on the answer", text)

    def test_question_with_empty_text_is_still_a_card(self):
        from hosts import codex
        host = codex.CodexHost.__new__(codex.CodexHost)
        proc = codex.CodexProcess(None, "sid", False)
        proc.thread = "t"
        host.procs = {"a": proc}
        facts = host._line("a", {"method": "item/completed", "params": {"threadId": "t", "item": {
            "type": "agentMessage", "id": "call_1", "text": "", "questions": [{"title": "Yes?", "options": None}]}}})
        self.assertEqual([f[0] for f in facts], ["permission.requested"])
        self.assertEqual(facts[0][2]["input"]["questions"][0]["question"], "Yes?")
        self.assertEqual(proc.texts, [])
        for bad in (["text"], {"title": "Yes?"}, [{"options": ["a"]}]):   # not by the schema — an ordinary message
            facts = host._line("a", {"method": "item/completed", "params": {"threadId": "t", "item": {
                "type": "agentMessage", "id": "m", "text": "result", "questions": bad}}})
            self.assertEqual([f[0] for f in facts], ["session.said"], bad)


class WholeHubOnCodexTest(CodexHostTest):
    """A hub entirely on Codex (hub.json host: codex): no claude at all, every session is Codex with the hub's default
    model; the hub has its own Codex folder (CODEX_HOME in the state folder), the personal ~/.codex takes no part."""

    MODEL_SEEN = "gpt-def"

    def new_hub(self, extra_env=None):
        env = {"FAKE_TURN_S": "0.2", "FAKE_ARGV_DIR": self.argv, **(extra_env or {})}
        host = CodexHost(self.state, codex=(sys.executable, FAKE_CODEX), env=env, all_sessions=True,
                         default_model="gpt-def", default_effort="low")
        return Hub(self.state, host, registry_dir=os.path.join(self.state, "registry"))

    def dumps(self, name):
        out = []
        for path in sorted(glob.glob(os.path.join(self.argv, f"codex-{name}-*.json"))):
            with open(path) as f:
                out.append(json.load(f))
        return out

    def repo(self):
        d = tempfile.mkdtemp(prefix="hubcx-repo-", dir=self.state)
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@x"}
        for args in (("init", "-q"), ("commit", "-q", "--allow-empty", "-m", "x")):
            subprocess.run(["git", "-C", d, *args], check=True, capture_output=True, env=env)
        return d

    def test_a_personal_codex_home_in_the_hubs_environment_does_not_reach_a_session(self):
        # the main risk of the experiment (report 2026-10-19): the owner's personal ~/.codex (his config, AGENTS.md, MCP,
        # connectors, memory, sign-in) in a hub session. Even when the hub itself was started with CODEX_HOME set,
        # the session gets the hub's folder, and nothing is written into the personal one
        personal = tempfile.mkdtemp(prefix="hubcx-personal-")
        from unittest import mock
        with mock.patch.dict(os.environ, {"CODEX_HOME": personal}):
            self.cli("session.requested", "a", cwd=self.state, session_id="sid-a")
            self.until(lambda: self.sess("a").get("state") == "idle")
        (dump,) = self.dumps("a")
        self.assertEqual(dump["env"]["CODEX_HOME"], os.path.join(self.state, "codex-home"))
        self.assertEqual(os.listdir(personal), [])

    def test_codex_compacts_at_the_hub_threshold(self):
        # 2026-11-26: a Codex chat grew to 348k (the page's counter 132% of the hub's 200k): Codex compacts by itself
        # only at 90% of its own window (475k → 450k), and the core's idle compaction waits for 30 quiet minutes. A
        # Claude session compacts near 200k by itself (its window, compact_idle.mid_turn); a Codex one gets the hub's
        # threshold as its own limit — mid-turn too. compact_idle.mid_turn: false turns it off, as for Claude
        from unittest import mock
        cfg = os.path.join(self.state, "hub.json")

        def limits(name, ci):
            with open(cfg, "w", encoding="utf-8") as f:
                json.dump({"compact_idle": ci} if ci is not None else {}, f)
            with mock.patch.dict(os.environ, {"HUB_CONFIG": cfg}):
                self.hub.load_catalog()
            self.cli("session.requested", name, cwd=self.state, session_id=f"sid-{name}")
            self.until(lambda: self.sess(name).get("state") == "idle")
            (dump,) = self.dumps(name)
            argv = dump["argv"]
            return [argv[i + 1] for i, a in enumerate(argv[:-1])
                    if a == "-c" and argv[i + 1].startswith("model_auto_compact_token_limit=")]

        self.assertEqual(limits("a", None), ["model_auto_compact_token_limit=200000"])   # on by default
        self.assertEqual(limits("b", {"min_tokens": 300000}), ["model_auto_compact_token_limit=300000"])
        self.assertEqual(limits("c", {"mid_turn": False}), [])

    @unittest.skipUnless(os.name == "nt", "POSIX: the hub's start puts <state>/bin with its `hub` first (app/start.py)")
    def test_a_second_hub_s_session_finds_its_own_hub_command_first(self):
        # 2026-11-26: a second hub of this computer on Codex. Its session's `hub send` went to the main hub: the user's
        # PATH had the main hub's bin\hub.cmd (it sets that hub's HUB_STATE_DIR), and the Codex host put nothing of its
        # own before it, as streamjson.nested does for claude. The main hub took HUB_SESSION for its own session
        main = tempfile.mkdtemp(prefix="hubcx-main-", dir=self.state)
        for name in ("hub", "hub.cmd"):
            with open(os.path.join(main, name), "w") as f:
                f.write("@rem the main hub\n")
        from unittest import mock
        with mock.patch.dict(os.environ, {"PATH": main + os.pathsep + os.environ.get("PATH", "")}):
            self.cli("session.requested", "a", cwd=self.state, session_id="sid-a")
            self.until(lambda: self.sess("a").get("state") == "idle")
        env = self.dumps("a")[0]["env"]
        found = shutil.which("hub", path=env["PATH"])
        self.assertTrue(found and os.path.dirname(found) != main, found)
        # a folder of this hub's own: 2–4 hubs of one computer do not share it
        self.assertEqual(os.path.commonpath([found, self.state]), self.state)
        self.assertEqual(os.path.dirname(os.path.dirname(env["HUB_NESTED_HUB"])),
                         os.path.dirname(os.path.dirname(os.path.abspath(platforms.__file__))))
        self.assertEqual(env["HUB_STATE_DIR"], self.state)
        # the claude wrapper stays Claude's: Codex has no set of claude's to give it (hosts/codex._env)
        self.assertFalse(os.path.isfile(os.path.join(os.path.dirname(found), "claude.cmd")))

    def test_any_session_is_codex_with_the_hub_model_and_own_codex_home(self):
        self.cli("session.requested", "a", cwd=self.state, session_id="sid-a")
        self.until(lambda: self.sess("a").get("state") == "idle")
        mid = self.send("a", "hello")
        self.until(lambda: self.delivered(mid) and self.said("a"))
        info = self.sess("a")["info"]
        self.assertEqual((info["host"], info["model"]), ("codex", "gpt-def"))
        home = os.path.join(self.state, "codex-home")
        (dump,) = self.dumps("a")
        self.assertEqual(dump["env"]["CODEX_HOME"], home)   # the hub's own Codex folder, not the owner's ~/.codex
        with open(os.path.join(home, "config.toml")) as f:
            conf = f.read()
        self.assertIn('project_doc_fallback_filenames = ["CLAUDE.md"]', conf)   # the folder's CLAUDE.md is Codex's instructions
        self.assertIn("apps = false", conf)   # without the ChatGPT account's connectors

    def test_a_project_codex_config_cannot_turn_the_isolation_off(self):
        # probe 2026-11-05 on codex 0.162.1: a project's .codex/config.toml is a layer above the hub's config.toml, and
        # `[features] hooks = false` there silently dropped the core's bans (the denied command ran), memories and
        # multi_agent came on. The session's command line is above the project: the features are pinned there (the
        # subagents the hub turns on itself — `--enable`, also above the project: hosts/codex_items.py)
        self.cli("session.requested", "a", cwd=self.repo(), session_id="sid-a")
        self.until(lambda: self.sess("a").get("state") == "idle")
        (dump,) = self.dumps("a")
        argv = dump["argv"]
        pins = {argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "-c"}
        self.assertLessEqual({"features.hooks=true", "features.memories=false",
                              "features.apps=false", "features.plugins=false", "features.remote_plugin=false"}, pins)
        enabled = {argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--enable"}
        self.assertLessEqual({"multi_agent", "multi_agent_v2"}, enabled)
        self.assertFalse({p for p in pins if p.startswith("features.multi_agent")})
        self.assertNotIn("--disable", argv)   # a feature the version does not know would not start app-server at all
        with open(os.path.join(self.state, "codex-home", "config.toml")) as f:
            conf = f.read()
        # the account's remote plugins brought their skills into a session; MCP sign-ins — a file, not the keychain
        self.assertIn("plugins = false", conf)
        self.assertIn('mcp_oauth_credentials_store = "file"', conf)

    def test_the_users_own_skills_do_not_reach_a_session(self):
        # Codex reads $HOME/.agents/skills (its USER scope) into every thread — a session of a hub on Claude does not get
        # ~/.claude/skills either; Codex switches skills off only one SKILL.md at a time, links followed
        from unittest import mock
        home = tempfile.mkdtemp(prefix="hubcx-home-")
        store = tempfile.mkdtemp(prefix="hubcx-store-")
        self.addCleanup(platforms.current.rmtree, home)
        self.addCleanup(platforms.current.rmtree, store)
        for d in (os.path.join(home, ".agents", "skills", "mine"), os.path.join(store, "linked")):
            os.makedirs(d)
            with open(os.path.join(d, "SKILL.md"), "w") as f:
                f.write("---\nname: x\ndescription: x\n---\n")
        from tests import winsafe   # an ordinary Windows user has no right to links — then without the linked one
        linked = winsafe.try_symlink(os.path.join(store, "linked"), os.path.join(home, ".agents", "skills", "linked"))
        with mock.patch.dict(os.environ, {"HOME": home}):
            self.cli("session.requested", "a", cwd=self.state, session_id="sid-a")
            self.until(lambda: self.sess("a").get("state") == "idle")
        off = self.cx().procs["a"].start_params["config"]["skills"]["config"]
        want = [os.path.join(home, ".agents", "skills", "mine", "SKILL.md")]
        if linked:
            want.append(os.path.join(home, ".agents", "skills", "linked", "SKILL.md"))
        self.assertEqual(sorted(e["path"] for e in off if "path" in e), sorted(want))
        self.assertTrue(all(e["enabled"] is False for e in off))

    def test_the_users_own_skills_by_the_windows_profile_folder_too(self):
        # on Windows Codex's home is the profile folder and HOME is usually unset
        from hosts import codex_set
        home = tempfile.mkdtemp(prefix="hubcx-prof-")
        self.addCleanup(platforms.current.rmtree, home)
        os.makedirs(os.path.join(home, ".agents", "skills", "mine"))
        with open(os.path.join(home, ".agents", "skills", "mine", "SKILL.md"), "w") as f:
            f.write("---\nname: x\ndescription: x\n---\n")
        want = [os.path.join(home, ".agents", "skills", "mine", "SKILL.md")]
        for env in ({"USERPROFILE": home}, {"HOME": home, "USERPROFILE": home}):
            off = codex_set.thread_config({}, env)["skills"]["config"]
            self.assertEqual([e["path"] for e in off if "path" in e], want)

    def test_codex_skill_installer_is_off_in_a_session(self):
        # skill-installer puts skills into $CODEX_HOME/skills — the hub's Codex folder, shared by every session
        self.cli("session.requested", "a", cwd=self.state, session_id="sid-a")
        self.until(lambda: self.sess("a").get("state") == "idle")
        off = self.cx().procs["a"].start_params["config"]["skills"]["config"]
        self.assertIn({"name": "skill-installer", "enabled": False}, off)

    def test_an_mcp_server_gets_what_claude_gives_it(self):
        # a real claude (probe 2026-11-05) gives a stdio MCP server its whole environment and expands ${NAME} and
        # ${NAME:-default} in --mcp-config; Codex passes only HOME, PATH, USER… and expands nothing — hub-browser lost
        # HUB_STATE_DIR, a project's ${TOKEN} would go as the literal string
        from unittest import mock
        repo = self.repo()
        with open(os.path.join(repo, ".mcp.json"), "w") as f:
            json.dump({"mcpServers": {
                "local": {"command": "${PROBE_BIN}/srv", "args": ["--token", "${PROBE_TOKEN}", "${PROBE_NONE:-dflt}"],
                          "env": {"KEY": "${PROBE_TOKEN}", "KEEP": "${PROBE_NONE}"}},
                "remote": {"type": "http", "url": "https://mcp.example.test/${PROBE_PATH}",
                           "headers": {"Authorization": "Bearer ${PROBE_TOKEN}"}}}}, f)
        with mock.patch.dict(os.environ, {"PROBE_BIN": "/opt/x", "PROBE_TOKEN": "t0", "PROBE_PATH": "v1"}):
            self.cli("session.requested", "a", cwd=repo, session_id="sid-a")
            self.until(lambda: self.sess("a").get("state") == "idle")
        servers = self.cx().procs["a"].start_params["config"]["mcp_servers"]
        local, remote = servers["local"], servers["remote"]
        self.assertEqual((local["command"], local["args"]), ("/opt/x/srv", ["--token", "t0", "dflt"]))
        self.assertEqual(local["env"], {"KEY": "t0", "KEEP": "${PROBE_NONE}"})   # unknown, no default: as written
        self.assertIn("HUB_SESSION", local["env_vars"])   # the session's environment goes to the server
        self.assertIn("PROBE_TOKEN", local["env_vars"])
        self.assertNotIn("KEY", local["env_vars"])        # its own env wins
        self.assertFalse([n for n in local["env_vars"] if n.startswith(("ANTHROPIC", "CLAUDE"))])
        self.assertEqual(remote, {"url": "https://mcp.example.test/v1", "http_headers": {"Authorization": "Bearer t0"}})

    def test_executor_of_a_specialist_is_codex_too(self):
        # a task executor asks for a claude pair (sonnet/high by --work) — on a hub on Codex this is the hub's model
        self.cli("session.requested", "ag", cwd=self.repo(), session_id="sid-ag", role="agent", about="profile")
        self.until(lambda: self.sess("ag").get("state") in ("idle", "parked"))
        self.cli("task.run_requested", "ag-task", task="count something", work="normal", channel="session",
                 owner=False, sender="ag")
        self.until(lambda: self.sess("ag-task").get("state") == "idle"
                   and any(e["entity"] == "ag-task" for e in self.events("turn.result")))
        self.assertEqual(self.sess("ag-task")["info"]["model"], "gpt-def")
        self.assertTrue(any(m["session"] == "ag" and "ag-task" in m.get("origin", "")
                            for m in self.hub.state["messages"].values()))

    def test_hub_setting_picks_codex_host_over_tmux(self):
        from unittest import mock
        from core import daemon
        # no codex: make_host trusts the hook through `codex app-server` (hooks/list) — not the machine's codex in a test
        missing = os.path.join(self.state, "no-codex")
        with mock.patch.object(daemon.catalog, "load_config", return_value={"host": "codex", "codex": {"model": "m1"}}), \
                mock.patch.dict(os.environ, {"HUB_HOST": "tmux", "HUB_CODEX_BIN": missing}):
            host = daemon.make_host(self.state)
            self.assertEqual(host.codex, [missing])   # looked for at every use: under the same setting
        self.assertIsInstance(host, CodexHost)
        self.assertEqual((host.all_sessions, host.default_model), (True, "m1"))

    # from the shared class — only about the claude and Codex mix: there is no claude here
    test_other_sessions_stay_on_claude = test_back_to_claude_model_moves_session_back = None

    def codex_session(self, name):
        self.cli("session.requested", name, cwd=self.state, session_id=f"sid-{name}")
        self.until(lambda: self.sess(name).get("state") == "idle" and (self.sess(name).get("info") or {}).get("host"))



class CodexNote(unittest.TestCase):
    def test_his_own_ask_me_wins_over_decide_yourself(self):
        # pilot 2026-10-19: "end the turn with a question to me… you will not go on without my answer" -> "this is a
        # technical choice, by your rule no question is needed" — Codex reads "decide yourself" literally, over his request
        from hosts import codex
        self.assertIn("directly asks you to ask them — ask", codex.NOTE)



class PersonalCodexHome(unittest.TestCase):
    """Every way the hub starts codex on a hub on Codex — the core's model and the critic, the sign-in, `hub take` —
    goes with the hub's CODEX_HOME, not one from the environment (the owner's personal ~/.codex)."""

    def setUp(self):
        self.state = tempfile.mkdtemp(prefix="hubcx-state-")
        self.addCleanup(platforms.current.rmtree, self.state)
        self.home = os.path.join(self.state, "codex-home")
        self.base = {"CODEX_HOME": "/home/x/.codex", "PATH": os.environ.get("PATH", "")}

    def test_core_model_and_critic(self):
        from core import codexmodel
        self.assertEqual(codexmodel.env(self.state, self.base)["CODEX_HOME"], self.home)

    def test_take(self):
        from core import codexmodel
        os.makedirs(os.path.join(self.state, "sessions", "a"))
        with open(os.path.join(self.state, "sessions", "a", "codex-threads.json"), "w") as f:
            json.dump({"sid-a": "thr-1"}, f)
        cmd, env = codexmodel.take_command(self.state, "a", "sid-a", base=self.base, codex="codex")
        self.assertEqual(env["CODEX_HOME"], self.home)
        self.assertEqual(cmd[-1], "thr-1")

    def test_sign_in(self):
        from unittest import mock
        from core import codexcli
        seen = {}

        def popen(cmd, **kw):
            seen.update(kw["env"])
            raise OSError("no codex in this test")
        with mock.patch.dict(os.environ, {"CODEX_HOME": "/home/x/.codex"}), \
                mock.patch.object(codexcli.subprocess, "Popen", popen):
            with self.assertRaises(OSError):
                codexcli.Rpc(self.state)
        self.assertEqual(seen["CODEX_HOME"], self.home)


    def test_doctor(self):
        # 2026-10-29 stand: `codex --version` of hub doctor ran without CODEX_HOME and wrote codex's helper folder into
        # the personal ~/.codex/tmp/arg0
        from unittest import mock
        from core import modcli
        seen = []

        def run(cmd, **kw):
            seen.append(kw.get("env") or {})
            raise OSError("no codex in this test")
        with mock.patch.object(modcli.subprocess, "run", run), mock.patch("hosts.codex.codex_bin", return_value=sys.executable), \
                mock.patch.dict(os.environ, {"CODEX_HOME": "/home/x/.codex"}), \
                mock.patch("core.codexcli.Rpc", side_effect=OSError("no codex in this test")):
            modcli.codex_checks(self.state)
        self.assertEqual(seen[0].get("CODEX_HOME"), self.home)



class ReviewFixes(unittest.TestCase):
    """Review high of 2026-10-29 on the port to main."""

    def host(self):
        import io
        import types
        from hosts import codex
        host = codex.CodexHost.__new__(codex.CodexHost)
        popen = types.SimpleNamespace(stdin=io.StringIO(), poll=lambda: None, pid=1)
        proc = codex.CodexProcess(popen, "sid", False)
        proc.thread = "t"
        host.procs = {"a": proc}
        return host, proc, popen

    def sent(self, popen, method):
        return [json.loads(x) for x in popen.stdin.getvalue().splitlines() if json.loads(x).get("method") == method]

    def test_an_input_refused_every_time_is_not_retried_forever(self):
        # effort the model does not know, a vanished image: Codex refuses every turn/start — at most RETRIES more tries
        from hosts import codex
        host, proc, popen = self.host()
        proc.backlog.append([{"type": "text", "text": "x"}])
        host._flush(proc)
        for _ in range(10):
            last = self.sent(popen, "turn/start")[-1]
            host._response("a", proc, {"id": last["id"], "error": {"code": -32600, "message": "unsupported effort"}})
        self.assertEqual(len(self.sent(popen, "turn/start")), codex.RETRIES + 1)
        self.assertEqual((proc.backlog, proc.starting, proc.refused), ([], False, {}))

    def test_a_race_with_a_turn_start_still_retries(self):
        host, proc, popen = self.host()
        proc.backlog.append([{"type": "text", "text": "x"}])
        host._flush(proc)
        first = self.sent(popen, "turn/start")[-1]
        host._response("a", proc, {"id": first["id"], "error": {"code": -32600, "message": "turn already active"}})
        again = self.sent(popen, "turn/start")[-1]
        self.assertNotEqual(again["id"], first["id"])
        host._response("a", proc, {"id": again["id"], "result": {"turn": {"id": "u1"}}})
        self.assertEqual((proc.turn, proc.refused), ("u1", {}))

    def test_compact_before_the_thread_is_ready_is_refused(self):
        host, proc, popen = self.host()
        proc.thread = None
        with self.assertRaises(RuntimeError):
            host.compact("a")
        self.assertEqual((proc.compacts, self.sent(popen, "thread/compact/start")), (0, []))

    def test_one_compaction_gives_one_fact(self):
        host, proc, popen = self.host()
        host.compact("a")
        host._line("a", {"method": "item/started", "params": {"threadId": "t", "turnId": "c1",
                                                               "item": {"type": "contextCompaction"}}})
        facts = host._line("a", {"method": "thread/compacted", "params": {"threadId": "t"}})
        facts += host._line("a", {"method": "turn/completed", "params": {"threadId": "t",
                                                                          "turn": {"id": "c1", "status": "completed"}}})
        self.assertEqual([f[0] for f in facts], ["session.compacted"])
        self.assertEqual(proc.compacts, 0)

    def test_a_finished_compaction_forgets_the_last_calls_length(self):
        # the last model call measured the conversation before the compaction: a turn that ends without a model call
        # (refused, interrupted) must not bring the old length back, nor the next compaction count from it
        host, proc, _ = self.host()
        proc.usage = {"last": {"inputTokens": 181838}}
        host.compact("a")
        host._line("a", {"method": "item/started", "params": {"threadId": "t", "turnId": "c1",
                                                               "item": {"type": "contextCompaction"}}})
        facts = host._line("a", {"method": "turn/completed", "params": {"threadId": "t",
                                                                         "turn": {"id": "c1", "status": "completed"}}})
        self.assertEqual(facts[0], ("session.compacted", "a", {"ok": True, "before": 181838, "after": None}))
        facts = host._line("a", {"method": "turn/completed", "params": {"threadId": "t",
                                                                         "turn": {"id": "u1", "status": "failed"}}})
        result = next(data for kind, _, data in facts if kind == "turn.result")
        self.assertNotIn("context", result)

    def test_a_compaction_without_its_turn_forgets_the_last_calls_length(self):
        host, proc, _ = self.host()
        proc.usage = {"last": {"inputTokens": 181838}}
        host.compact("a")
        host._line("a", {"method": "thread/compacted", "params": {"threadId": "t"}})
        facts = host._line("a", {"method": "turn/completed", "params": {"threadId": "t",
                                                                         "turn": {"id": "u1", "status": "interrupted"}}})
        result = next(data for kind, _, data in facts if kind == "turn.result")
        self.assertNotIn("context", result)

    def test_a_failed_compaction_keeps_the_last_calls_length(self):
        host, proc, _ = self.host()
        proc.usage = {"last": {"inputTokens": 181838}}
        host.compact("a")
        host._line("a", {"method": "item/started", "params": {"threadId": "t", "turnId": "c1",
                                                               "item": {"type": "contextCompaction"}}})
        host._line("a", {"method": "turn/completed", "params": {"threadId": "t",
                                                                 "turn": {"id": "c1", "status": "failed"}}})
        facts = host._line("a", {"method": "turn/completed", "params": {"threadId": "t",
                                                                         "turn": {"id": "u1", "status": "failed"}}})
        result = next(data for kind, _, data in facts if kind == "turn.result")
        self.assertEqual(result["context"], 181838)

    def test_config_keeps_the_hook_trust_across_starts(self):
        # every hubd start rewrote config.toml and lost trusted_hash: two app-server runs to trust the hook again
        from hosts import codex
        home = tempfile.mkdtemp(prefix="hubcx-home-")
        self.addCleanup(platforms.current.rmtree, home)
        codex.write_config(home)
        path = os.path.join(home, "config.toml")
        with open(path, "a") as f:
            f.write('\n[hooks.state."/x/hooks.json:pre_tool_use:0:0"]\ntrusted_hash = "h1"\n')
        with open(path) as f:
            before = f.read()
        os.utime(path, ns=(10 ** 18, 10 ** 18))   # its own time: a rewrite in the same tick of a coarse clock is seen too
        codex.write_config(home)
        with open(path) as f:
            self.assertEqual(f.read(), before)
        # portable: the time is set above (os.utime), not taken from the clock
        self.assertEqual(os.stat(path).st_mtime_ns, 10 ** 18)   # unchanged — not rewritten
        with open(path, "w") as f:   # an old file with a foreign setting and project trust: back to the core's, hook trust kept
            f.write('model = "x"\n\n[hooks.state."/x/hooks.json:pre_tool_use:0:0"]\ntrusted_hash = "h1"\n'
                    '\n[projects."/x/repo"]\ntrust_level = "trusted"\n')
        codex.write_config(home)
        with open(path) as f:
            text = f.read()
        self.assertTrue(text.startswith(codex.CONFIG))
        self.assertIn('trusted_hash = "h1"', text)
        self.assertNotIn('model = "x"', text)
        self.assertNotIn("[projects.", text)   # one per executor copy — would pile up; Codex adds it again itself

    def test_an_input_dropped_after_refusals_can_be_typed_again(self):
        # review 2026-10-29: the dropped input's message stayed in proc.sent — the core's retype answered "already sent"
        host, proc, popen = self.host()
        host.mod_input = lambda name, text, message=None: text
        self.assertEqual(host.type("a", "x", message="m1"), "sent")
        for _ in range(10):
            last = self.sent(popen, "turn/start")[-1]
            host._response("a", proc, {"id": last["id"], "error": {"code": -32600, "message": "unsupported effort"}})
        self.assertNotIn("m1", proc.sent)
        self.assertEqual(host.type("a", "x", message="m1"), "sent")

    def test_codex_compaction_inside_a_turn_is_not_the_compaction_turn(self):
        # a manual compact pending while a turn with input runs and Codex compacts inside it: the turn's result stays
        host, proc, popen = self.host()
        host.compact("a")
        host._line("a", {"method": "turn/started", "params": {"threadId": "t", "turn": {"id": "u1"}}})
        host._line("a", {"method": "item/started", "params": {"threadId": "t", "turnId": "u1", "item": {
            "type": "userMessage", "content": [{"type": "text", "text": "x"}]}}})
        host._line("a", {"method": "item/started", "params": {"threadId": "t", "turnId": "u1",
                                                               "item": {"type": "contextCompaction"}}})
        # Codex's own: its end ends the page's mark, though the core's compaction is still pending (review)
        own_end = host._line("a", {"method": "item/completed", "params": {"threadId": "t", "turnId": "u1",
                                                                          "item": {"type": "contextCompaction"}}})
        self.assertIn(("session.compacting", "a", {"on": False}), own_end)
        # nor does it end the core's compaction for the fold (its mark holds typing until that one's own end)
        self.assertNotIn("session.compacted", [f[0] for f in own_end])
        facts = host._line("a", {"method": "turn/completed", "params": {"threadId": "t",
                                                                         "turn": {"id": "u1", "status": "completed"}}})
        self.assertIn("turn.result", [f[0] for f in facts])
        self.assertEqual(proc.compacts, 1)   # the manual compaction is still ahead

    def test_mux_lines_after_the_poll_moment_wait_for_the_next_poll(self):
        import types
        lines = {"stream": (10.0, [(9.0, "turn.tool", "s", {})]), "codex": (12.0, [(8.0, "turn.tool", "c", {}),
                                                                                     (11.0, "turn.result", "c", {})])}
        stream = types.SimpleNamespace(stamped=lambda: lines["stream"])
        cx = types.SimpleNamespace(stamped=lambda: lines["codex"])
        mux = MuxHost(stream, cx)
        until, got = mux.stamped()
        self.assertEqual((until, [f[0] for f in got]), (10.0, [8.0, 9.0]))
        lines.update(stream=(13.0, []), codex=(13.5, []))
        until, got = mux.stamped()
        self.assertEqual((until, [f[0] for f in got]), (13.0, [11.0]))

    def test_a_codex_model_is_no_claude_flag(self):
        # a hub without the Codex host: /model codex/… must not start claude --model codex/… (it would fail every start)
        from core import catalog
        self.assertEqual(catalog.model_flags({}, "codex/gpt-x"), [])
        self.assertEqual(catalog.model_flags({}, "sonnet"), ["--model", "sonnet"])

    def test_codex_models_are_known_only_where_the_hub_has_the_codex_host(self):
        # a Claude hub refuses codex/… as main does (the session, the task's pin, /model); the daemon's codex.host
        # (a hub with "host": "codex" or HUB_CODEX=1) makes them known to the fold
        from core import catalog, reducer
        st, seq = reducer.empty(), [0]

        def ev(t, e=None, **d):
            seq[0] += 1
            nonlocal st
            st, _, why = reducer.reduce(st, {"seq": seq[0], "ts": 100 + seq[0], "type": t, "entity": e, "data": d})
            return why
        ev("session.requested", "maps", cwd="/m", session_id="s-m", channel="cli", owner=True)
        self.assertIsNotNone(ev("session.model_set", "maps", model=MODEL, channel="cli", owner=True))
        self.assertIsNone(ev("session.model_set", "maps", model="sonnet", channel="cli", owner=True))
        self.assertIsNotNone(ev("codex.host", None, on=True, channel="cli", owner=True))   # the core's fact only
        self.assertIsNone(ev("codex.host", None, on=True, channel="core"))
        self.assertIsNone(ev("session.model_set", "maps", model=MODEL, channel="cli", owner=True))
        self.assertEqual(st["sessions"]["maps"]["model"], MODEL)
        self.assertIsNone(ev("codex.host", None, on=False, channel="core"))
        self.assertIsNotNone(ev("session.model_set", "maps", model="codex/other", channel="cli", owner=True))
        self.assertFalse(catalog.known_model(MODEL))
        self.assertFalse(catalog.codex_host({}))
        self.assertTrue(catalog.codex_host({"host": "codex"}))


class CodexInstalledAfterTheStart(unittest.TestCase):
    """2026-11-19, a fresh hub: «Codex» on the band restarted the hub before Codex CLI was in place — the host took the
    bare name "codex" (no ~/.local/bin in hubd's PATH), the hook's trust was never written and every spawn was refused
    («the bans do not hold»), its retries with the same name for ever. The host now looks for codex at every use."""

    def setUp(self):
        from unittest import mock
        self.state = tempfile.mkdtemp(prefix="hubcx-late-")
        self.addCleanup(platforms.current.rmtree, self.state)
        self.bin = os.path.join(self.state, "bin")
        os.makedirs(self.bin)
        self.exe = os.path.join(self.bin, "codex") + (".cmd" if os.name == "nt" else "")   # as exe.script names it
        env = mock.patch.dict(os.environ, {"HUB_CODEX_BIN": self.exe})
        env.start()
        self.addCleanup(env.stop)

    def install(self):
        from tests.fakes import exe
        got = exe.script(os.path.join(self.bin, "codex"),
                         f"import runpy, sys\nsys.argv[0] = {FAKE_CODEX!r}\nrunpy.run_path({FAKE_CODEX!r}, run_name='__main__')\n")
        self.assertEqual(got, self.exe)

    def test_codex_put_in_place_after_the_host_came_up_starts_sessions(self):
        from unittest import mock
        from core import daemon
        from hosts import codex_rules
        with mock.patch.object(daemon.catalog, "load_config", return_value={"host": "codex", "codex": {"model": "gpt-def"}}):
            host = daemon.make_host(self.state)   # as hubd's start: Codex CLI is not there yet
        self.assertFalse(codex_rules.trusted(self.state))
        hub = Hub(self.state, host, registry_dir=os.path.join(self.state, "registry"))
        self.addCleanup(host.kill_server)
        hub.start()
        self.install()   # the band's step codex is done a few seconds later
        self.assertEqual(host.codex, [self.exe])
        spool.put(os.path.join(self.state, "spool"), "session.requested", "maps", {"cwd": self.state, "session_id": "sid-maps"})
        end = time.time() + 15
        while time.time() < end and hub.state["sessions"].get("maps", {}).get("state") != "idle":
            hub.tick()
            time.sleep(0.03)
        errors = [e["data"].get("error") for e in journal.read(hub.journal.path) if e["type"] == "host.error"]
        self.assertEqual((hub.state["sessions"].get("maps", {}).get("state"), errors), ("idle", []))
        self.assertTrue(codex_rules.trusted(self.state))   # found at once, not after RETRY


if __name__ == "__main__":
    unittest.main()
