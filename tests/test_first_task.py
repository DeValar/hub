"""The task of `hub session new <name> "<task>"` reaches the session, once, also when the hub grants it a tool right after.

A hub raised a session with a task, then granted it a tool and set its model and effort, one command after another. The
session came up idle and did nothing: the core kept the task of session.requested only for a working session's request to
the hub, the hub's or the owner's own task was dropped silently, though the help promised it. With the task delivered,
the grant a second later released the process the task was already typed into: release closes its stdin, the old
process takes the line and is killed mid-turn (RELEASE_WAIT), the new one resumes a cut conversation — the failure the
folder move had on 24.10. A relaunch now waits while a typed message is unconfirmed; an MCP granted in that window joins
the running process at the start of the turn, so the first turn already has it."""
import tests  # noqa: F401 — keeps the machine's settings out
import os
import subprocess
import sys
import tempfile
import unittest

from core import reducer, spool

HUB_CLI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "hub")

OWNER = {"channel": "cli", "owner": True}
HUB = {"channel": "session", "owner": False, "sender": "hub"}
TOOLS = {"figma": {"kind": "mcp", "risk": [], "server": {}}, "sheets": {"kind": "mcp", "risk": [], "server": {}},
         "notes": {"kind": "plugin", "risk": [], "plugin": {}},
         "teams": {"kind": "mcp", "risk": [], "server": {}, "exclusive": True}}
TASK = "fix the map tiles"


class FirstTask(unittest.TestCase):
    def setUp(self):
        self.st, self.seq, self.acts = reducer.empty(), 0, []
        self.ev("catalog.loaded", None, tools=TOOLS)
        self.ev("session.requested", "hub", cwd="/home/x/hub", session_id="s-hub", kind="hub", **OWNER)
        self.ev("session.started", "hub", session_id="s-hub")

    def ev(self, type, entity=None, **data):
        self.seq += 1
        self.st, acts, why = reducer.reduce(self.st, {"seq": self.seq, "ts": 1000 + self.seq, "type": type,
                                                      "entity": entity, "data": data})
        self.acts += [{**a, "at": type} for a in acts]
        return why

    def new(self, by=HUB, task=TASK, deliver=True, **more):
        return self.ev("session.requested", "maps", cwd="/home/x/maps", session_id="s-maps", task=task,
                       **({"deliver": True} if deliver else {}), **by, **more)

    def mine(self):
        return [m for m in self.st["messages"].values() if m["session"] == "maps"]

    def task(self):
        got = [m for m in self.mine() if m["text"] == TASK]
        self.assertEqual(len(got), 1, [m["text"] for m in self.mine()])
        return got[0]

    def did(self, do):
        return [a for a in self.acts if a.get("session") == "maps" and a.get("do") == do]

    def typed(self, mid):
        return [a for a in self.did("type") if a.get("message") == mid]

    def up(self, source="startup"):
        self.ev("host.done", "maps", do="spawn", result="spawned")
        self.ev("session.started", "maps", session_id="s-maps", source=source)
        self.ev("session.info", "maps", model="sonnet")   # system init: the process reads its input (parking.mcp_init)

    def type_done(self, mid):
        a = self.typed(mid)[-1]
        self.ev("host.done", "maps", do="type", message=mid, attempt=a.get("attempt"), result="sent")

    def turn(self, mid, inside=()):
        self.ev("turn.started", "maps", marker=mid, prompt_head="x")
        for e in inside:
            self.ev(*e[:2], **e[2])
        self.ev("turn.result", "maps", text="done")
        self.ev("turn.stopped", "maps")

    def test_the_hubs_task_is_a_message_typed_after_the_start(self):
        self.assertIsNone(self.new())
        m = self.task()
        self.assertEqual((m["state"], m.get("from_owner")), ("queued", False))
        self.assertEqual(self.typed(m["id"]), [])   # not into a process that is not up
        self.up()
        self.assertEqual(len(self.typed(m["id"])), 1)
        self.type_done(m["id"])
        self.turn(m["id"])
        self.assertEqual(self.st["messages"][m["id"]]["state"], "delivered")
        self.assertEqual(len(self.typed(m["id"])), 1)

    def test_the_owners_task_is_his_words(self):
        self.new(by=OWNER)
        self.assertTrue(self.task().get("from_owner"))

    def test_a_schedule_jobs_task_is_not_his_words(self):
        self.new(by={**OWNER, "schedule_job": "nightly"})
        self.assertFalse(self.task().get("from_owner"))

    def test_the_reported_order_grant_end_release_model_effort(self):
        """The order from the report: the start, the grant a second later, then model and effort."""
        self.new()
        self.up()
        mid = self.task()["id"]
        self.type_done(mid)
        self.assertIsNone(self.ev("tools.granted", "maps", tool="figma", **HUB))
        self.assertIsNone(self.ev("session.model_set", "maps", model="opus", **HUB))
        self.assertIsNone(self.ev("session.effort_set", "maps", level="high", **HUB))
        # the line is in the process's stdin and its turn has not reached the journal: no release under it
        self.assertEqual(self.did("release"), [])
        self.ev("turn.started", "maps", marker=mid, prompt_head="x")
        self.assertEqual(self.st["messages"][mid]["state"], "delivered")
        live = self.did("mcp_set")   # the granted MCP joins the turn that runs the task
        self.assertEqual(len(live), 1)
        self.assertIn("figma", live[0]["tools"])
        self.assertEqual(self.did("release"), [])
        self.ev("turn.result", "maps", text="done")
        self.ev("turn.stopped", "maps")
        # after the turn: relaunched once with the conversation, the tool and the model
        self.assertEqual(len(self.did("release")), 1)
        spawn = self.did("spawn")[-1]
        self.assertTrue(spawn["resume"])
        self.assertIn("figma", spawn["tools"])
        self.assertEqual(spawn.get("model"), "opus")
        self.up(source="resume")
        self.assertEqual(len(self.typed(mid)), 1)   # never typed a second time

    def test_a_grant_before_the_start_brings_it_up_with_the_tool_and_then_types(self):
        """Granted while the process comes up: the relaunch goes before the line is typed, the line goes to the new one."""
        self.new()
        self.ev("tools.granted", "maps", tool="figma", **HUB)
        self.up()
        mid = self.task()["id"]
        self.assertEqual(len(self.did("release")), 1)
        self.assertEqual(self.typed(mid), [])
        self.ev("host.done", "maps", do="release", result="released")
        self.up()
        self.assertEqual(len(self.typed(mid)), 1)
        self.assertIn("figma", self.did("spawn")[-1]["tools"])
        self.type_done(mid)
        self.turn(mid)
        self.assertEqual(self.st["messages"][mid]["state"], "delivered")
        self.assertEqual(len(self.typed(mid)), 1)

    def test_a_grant_mid_turn_joins_it_and_relaunches_after(self):
        self.new()
        self.up()
        mid = self.task()["id"]
        self.type_done(mid)
        self.ev("turn.started", "maps", marker=mid, prompt_head="x")
        self.ev("tools.granted", "maps", tool="figma", **HUB)
        self.assertEqual(len(self.did("mcp_set")), 1)
        self.assertEqual(self.did("release"), [])
        self.ev("turn.result", "maps", text="done")
        self.ev("turn.stopped", "maps")
        self.assertEqual(len(self.did("release")), 1)
        self.assertEqual(len(self.typed(mid)), 1)

    def test_two_grants_while_typed_join_one_turn(self):
        self.new()
        self.up()
        mid = self.task()["id"]
        self.type_done(mid)
        self.ev("tools.granted", "maps", tool="figma", **HUB)
        self.ev("tools.granted", "maps", tool="sheets", **HUB)
        self.assertEqual(self.did("release"), [])
        self.ev("turn.started", "maps", marker=mid, prompt_head="x")
        live = self.did("mcp_set")
        self.assertEqual(len(live), 1)
        self.assertTrue({"figma", "sheets"} <= set(live[0]["tools"]))

    def test_a_plugin_granted_while_typed_waits_for_the_turn(self):
        """A plugin does not join a running process (tools.live): its restart comes after the turn, not under it."""
        self.new()
        self.up()
        mid = self.task()["id"]
        self.type_done(mid)
        self.ev("tools.granted", "maps", tool="notes", **HUB)
        self.assertEqual(self.did("release"), [])
        self.ev("turn.started", "maps", marker=mid, prompt_head="x")
        self.assertEqual(self.did("mcp_set"), [])
        self.ev("turn.result", "maps", text="done")
        self.ev("turn.stopped", "maps")
        self.assertEqual(len(self.did("release")), 1)
        self.assertIn("notes", self.did("spawn")[-1]["tools"])

    def test_model_and_effort_without_a_grant_wait_for_the_turn(self):
        self.new()
        self.up()
        mid = self.task()["id"]
        self.type_done(mid)
        self.ev("session.model_set", "maps", model="opus", **HUB)
        self.ev("session.effort_set", "maps", level="high", **HUB)
        self.assertEqual(self.did("release"), [])
        self.turn(mid)
        self.assertEqual(len(self.did("release")), 1)
        self.assertEqual(self.did("spawn")[-1].get("model"), "opus")
        self.assertEqual(len(self.typed(mid)), 1)

    def test_a_line_never_confirmed_lets_the_relaunch_go_after_the_attempts(self):
        """The hold lasts while the message is being typed: given up (not confirmed), the relaunch is not held forever."""
        self.new()
        self.up()
        mid = self.task()["id"]
        self.type_done(mid)
        self.ev("tools.granted", "maps", tool="notes", **HUB)
        for _ in range(10):
            msg = self.st["messages"][mid]
            if msg["state"] != "typing":
                break
            self.ev("timer.fired", mid, attempt=msg["attempt"])
            if self.did("release"):
                break
            if self.typed(mid) and self.st["messages"][mid]["state"] == "typing":
                self.type_done(mid)
        self.assertEqual(len(self.did("release")), 1)

    def test_a_relaunch_that_cannot_wait_ends_the_process_unread_and_types_the_line_into_the_new_one(self):
        """An explicit reload (a process that does not take its input), a revoked tool, a one-for-all tool handed to
        another session and a gateway move do not wait for the typed line: the process is ended without reading its
        stdin (release now), the line goes back to the queue and into the new process, once."""
        cases = {"reload": ("session.reload_requested", "maps", HUB),
                 "revoke": ("tools.revoked", "maps", {"tool": "figma", **HUB}),
                 "one for all": ("tools.granted", "web", {"tool": "teams", **HUB}),
                 "gateway": ("gateway.changed", None, {"on": True, "ident": "g2", "channel": "core"})}
        for what, (type, entity, data) in cases.items():
            with self.subTest(what):
                self.setUp()
                self.ev("session.requested", "web", cwd="/home/x/web", session_id="s-web", **OWNER)
                if what == "gateway":
                    self.ev("gateway.changed", None, on=True, ident="g1", channel="core")
                self.new(task=None, deliver=False)
                self.up()
                for tool in ("figma", "teams"):   # free, no line: relaunched with them at once
                    self.ev("tools.granted", "maps", tool=tool, **HUB)
                    self.ev("host.done", "maps", do="release", result="released")
                    self.up(source="resume")
                self.ev("message.received", None, to="maps", text=TASK, **HUB)
                mid = self.task()["id"]
                self.type_done(mid)
                before = len(self.did("release"))
                self.assertIsNone(self.ev(type, entity, **data))
                released = self.did("release")[before:]
                self.assertEqual([a.get("now") for a in released], [True])
                self.assertEqual(self.st["messages"][mid]["state"], "queued")
                self.ev("host.done", "maps", do="release", result="released")
                self.up(source="resume")
                self.assertEqual(len(self.typed(mid)), 2)   # the old process never read it; the new one gets it once
                self.type_done(mid)
                self.ev("turn.started", "maps", marker=mid, prompt_head="x")
                self.assertEqual(self.st["messages"][mid]["state"], "delivered")

    def test_a_task_the_core_refuses_refuses_the_request_whole(self):
        """The hub may not type /clear (it ends the session): the request is refused with that reason, no session is
        half-made without its task."""
        why = self.new(task="/clear")
        self.assertIn("/clear", str(why))
        self.assertNotIn("maps", self.st["sessions"])
        self.assertEqual(self.mine(), [])

    def test_the_flow_draws_the_task_live_and_from_the_journal(self):
        import json
        import os
        import tempfile
        from core import flow, views
        r = views.Reader()
        lines = []
        for seq, (type, entity, data) in enumerate([
                ("session.requested", "hub", {"cwd": "/home/x/hub", "session_id": "s-hub", "kind": "hub", **OWNER}),
                ("session.requested", "maps", {"cwd": "/home/x/maps", "session_id": "s-maps", "task": TASK,
                                               "deliver": True, **HUB}),
                ("session.requested", "web", {"cwd": "/home/x/web", "session_id": "s-web", "task": TASK,
                                              "deliver": True, **OWNER}),
                # refused (the hub may not type /clear): neither live nor in the history
                ("session.requested", "docs", {"cwd": "/home/x/docs", "session_id": "s-docs", "task": "/clear",
                                               "deliver": True, **HUB})], 1):
            e = {"seq": seq, "ts": 1000 + seq, "type": type, "entity": entity, "data": data}
            r.feed(e)
            lines.append(json.dumps(e, separators=(",", ":")) + "\n")
        e = {"seq": 5, "ts": 1005, "type": "core.rejected", "entity": "docs", "data": {"of": 4, "type": "session.requested"}}
        r.feed(e)   # the journal's reader learns of a refusal from the line after the event, as hubd writes it
        lines.append(json.dumps(e, separators=(",", ":")) + "\n")
        want = [("hub", "maps", "message"), ("owner", "web", "message")]
        self.assertEqual([(f["from"], f["to"], f["kind"]) for f in r.flow], want)
        d = tempfile.mkdtemp(prefix="first-task-flow-")
        with open(os.path.join(d, "journal.jsonl"), "w") as f:
            f.writelines(lines)
        self.assertEqual([(s["from"], s["to"], s["kind"]) for s in flow.history(d, 0)], want)

    def test_a_sleeping_session_woken_by_session_new_gets_the_task(self):
        self.new(task=None, deliver=False)
        self.up()
        self.ev("session.parked", "maps", channel="core", why="idle")
        self.assertIsNone(self.new())
        m = self.task()
        self.up(source="resume")
        self.assertEqual(len(self.typed(m["id"])), 1)

    def test_an_old_journals_request_without_the_mark_makes_no_message(self):
        """Folded again (a replay, hubd after a crash, the history), an event written before this fix stays as it was."""
        self.new(deliver=False)
        self.up()
        self.assertEqual(self.mine(), [])

    def test_a_working_sessions_request_still_goes_to_the_hub(self):
        self.ev("session.requested", "web", cwd="/home/x/web", session_id="s-web", **OWNER)
        self.ev("session.started", "web", session_id="s-web")
        self.ev("session.requested", "maps", cwd="/home/x/maps", session_id="s-maps", task=TASK, deliver=True,
                channel="session", owner=False, sender="web")
        self.assertNotIn("maps", self.st["sessions"])
        self.assertEqual(self.mine(), [])
        self.assertTrue(any(TASK in m["text"] for m in self.st["messages"].values() if m["session"] == "hub"))

    def test_an_empty_task_makes_no_message(self):
        self.new(task="   ")
        self.up()
        self.assertEqual(self.mine(), [])


class Command(unittest.TestCase):
    def cli(self, *args):
        state = tempfile.mkdtemp(prefix="first-task-")
        env = {**os.environ, "HUB_STATE_DIR": state, "HUB_CLI_WAIT": "0"}
        env.pop("HUB_SESSION", None)
        subprocess.run([sys.executable, HUB_CLI, *args], env=env, capture_output=True, text=True, timeout=60)
        return [ev for _, ev in spool.take(os.path.join(state, "spool"))]

    def test_session_new_with_a_task_marks_it_for_delivery(self):
        (ev,) = self.cli("session", "new", "maps", "--cwd", "/home/x/maps", "fix", "the", "tiles")
        self.assertEqual((ev["data"]["task"], ev["data"].get("deliver")), ("fix the tiles", True))
        (ev,) = self.cli("session", "new", "maps", "--cwd", "/home/x/maps")
        self.assertEqual((ev["data"]["task"], ev["data"].get("deliver")), (None, None))


if __name__ == "__main__":
    unittest.main()
