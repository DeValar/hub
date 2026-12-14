"""Why the hub itself raised a turn (core/forms.CAUSES): the core's message carries a fixed cause code, and the core puts
it on the turn's start (turn.started cause) when it writes the start the hook or the host brought. The stats report
counts turns by it: the texts of the core's messages change, the codes do not. A turn on someone's words (the owner, a
session) has no cause; one the hook or the host claims is not kept."""
import tests  # noqa: F401 — keep this machine's settings out
import json
import os
import tempfile
import types
import unittest

from core import executors, forms, reducer, spool
from core.daemon import Hub

OWNER = {"channel": "cli", "owner": True}
NET = "API Error: Can't reach the API server — check your internet or DNS (ENOTFOUND)"


def by(name):
    return {"channel": "session", "owner": False, "sender": name}


class Fold(unittest.TestCase):
    def setUp(self):
        self.st, self.seq = reducer.empty(), 0
        self.ev("session.requested", "maps", cwd="/m", session_id="s-m", **OWNER)
        self.ev("session.started", "maps")

    def ev(self, t, e=None, ts=None, **d):
        self.seq += 1
        self.st, _, why = reducer.reduce(self.st, {"seq": self.seq, "ts": ts or 1000 + self.seq, "type": t,
                                                   "entity": e, "data": d})
        return why

    def to(self, name):
        return [m for m in self.st["messages"].values() if m["session"] == name]

    def test_a_turn_cut_by_a_restart_continues_with_restart(self):
        self.ev("message.received", None, to="maps", text="do it", channel="web", owner=True)
        self.ev("turn.started", "maps", marker=f"m{self.seq}")
        self.ev("session.exited", "maps")
        self.ev("session.started", "maps")
        go = self.to("maps")[-1]
        self.assertEqual(go["cause"], "restart")
        self.assertEqual(forms.turn_cause(go), "restart")

    def test_a_turn_cut_by_the_network_continues_with_network(self):
        self.ev("message.received", None, to="maps", text="do it", channel="web", owner=True)
        self.ev("turn.started", "maps", marker=f"m{self.seq}")
        self.ev("turn.result", "maps", text=NET, is_error=True)
        (due, key, n), = [t for t in reducer.pending_timers(self.st) if t[1].startswith(reducer.NET_TIMER)]
        self.ev("timer.fired", key, ts=due, attempt=n)
        self.assertEqual(forms.turn_cause(self.to("maps")[-1]), "network")

    def test_the_end_of_a_hub_run_is_run(self):
        self.assertIsNone(self.ev("run.requested", "maps", command="make check", cwd="/home/x/repo",
                                  until_at=1000 + self.seq + 3600, **by("maps")))
        rid = f"run{self.seq}"
        self.assertIsNone(self.ev("core.run_started", rid, how="unit", unit=f"hub-run-x-{rid}"))
        self.assertIsNone(self.ev("core.run_ended", rid, code=0, reason="exit"))
        self.assertEqual(forms.turn_cause(self.to("maps")[-1]), "run")

    def test_a_tasks_result_carried_to_whoever_set_it_is_result_and_the_task_itself_has_none(self):
        self.ev("session.requested", "frontend", cwd="/fe", session_id="s-fe", role="agent", about="Frontend", **OWNER)
        self.ev("session.started", "frontend")
        self.assertIsNone(self.ev("task.run_requested", "frontend-ci", task="fix CI", **by("frontend")))
        for t, e, d in executors.events_for(self.st, "frontend-ci", self.st["runs"]["frontend-ci"], cwd="/x",
                                            worktree=None):
            self.assertIsNone(self.ev(t, e, **d))
        self.ev("session.started", "frontend-ci")
        (d,) = [d for d in self.st["delegations"].values() if d["session"] == "frontend-ci"]
        self.assertIsNone(forms.turn_cause(self.st["messages"][d["message"]]))   # the session's own task
        self.ev("turn.started", "frontend-ci", marker=d["message"])
        self.ev("turn.result", "frontend-ci", text="CI is green")
        (reply,) = [m for m in self.to("frontend") if m.get("task") == d["id"]]
        self.assertEqual(forms.turn_cause(reply), "result")

    def test_words_of_the_owner_and_of_a_session_have_no_cause(self):
        self.ev("message.received", None, to="maps", text="do it", channel="web", owner=True)
        self.assertIsNone(forms.turn_cause(self.to("maps")[-1]))
        self.ev("session.requested", "other", cwd="/o", session_id="s-o", **OWNER)
        self.ev("session.started", "other")
        self.ev("message.received", None, to="maps", text="look", **by("other"))
        self.assertIsNone(forms.turn_cause(self.to("maps")[-1]))


class Codes(unittest.TestCase):
    def test_a_core_note_without_a_code_is_other_a_job_is_schedule_an_unknown_code_is_not_kept(self):
        self.assertEqual(forms.turn_cause({"origin": forms.ORIGIN_CORE, "from": {"kind": "core"}}), "other")
        self.assertEqual(forms.turn_cause({"origin": forms.ORIGIN_CORE}), "other")   # a message from before the field
        self.assertEqual(forms.turn_cause({"origin": forms.ORIGIN_SCHEDULE, "from": {"kind": "schedule"}}), "schedule")
        self.assertEqual(forms.turn_cause({"origin": forms.ORIGIN_CORE, "cause": "whatever"}), "other")
        self.assertIsNone(forms.turn_cause({"origin": forms.ORIGIN_OWNER, "cause": "nonsense"}))
        self.assertIsNone(forms.turn_cause(None))


class Daemon(unittest.TestCase):
    """The core puts the cause on the start it writes, from its own message; the hook's and the host's are not kept."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="cause-")
        self.h = Hub(self.dir, types.SimpleNamespace(poll=lambda: []))
        self.h.execute = lambda a: None
        self.h.record("session.requested", "maps", {"cwd": "/m", "session_id": "s-m", **OWNER})
        self.h.record("session.started", "maps", {})

    def journal(self, kind):
        with open(os.path.join(self.dir, "journal.jsonl"), encoding="utf-8") as f:
            return [e for e in map(json.loads, f) if e["type"] == kind]

    def core_message(self):
        rid = "run{}".format(self.h.record("run.requested", "maps", {
            "command": "make check", "cwd": "/home/x/repo", "until_at": self.h.clock() + 3600, **by("maps")})["seq"])
        self.h.record("core.run_started", rid, {"how": "unit", "unit": f"hub-run-x-{rid}"})
        self.h.record("core.run_ended", rid, {"code": 0, "reason": "exit"})
        return [m for m in self.h.state["messages"].values() if m["session"] == "maps"][-1]["id"]

    def test_a_hooks_start_on_a_core_message_gets_its_cause(self):
        mid = self.core_message()
        ev = self.h.record("turn.started", "maps", {"marker": mid, "prompt_head": f"[hub:{mid} from core]"}, src="hook")
        self.assertEqual(ev["data"]["cause"], "run")
        self.assertEqual(self.journal("turn.started")[-1]["data"]["cause"], "run")

    def test_the_hosts_start_too_and_through_the_inbox(self):
        mid = self.core_message()
        self.assertEqual(self.h.record("turn.started", "maps", {"marker": mid}, src="host")["data"]["cause"], "run")
        self.h.record("turn.result", "maps", {"text": "done"})
        self.h.record("message.received", None, {"to": "maps", "text": "again", **by("maps")})
        # the hook's file in the inbox, as Claude Code's hook puts it, claiming a cause: the core's own decides
        spool.put(os.path.join(self.dir, "spool"), "turn.started", "maps", {"marker": mid, "cause": "limit"}, src="hook")
        self.h.ingest()
        self.assertEqual(self.journal("turn.started")[-1]["data"]["cause"], "run")

    def test_a_start_on_the_owners_words_has_none_and_a_claimed_one_is_dropped(self):
        self.h.record("message.received", None, {"to": "maps", "text": "do it", "channel": "web", "owner": True})
        mid = [m for m in self.h.state["messages"].values() if m["session"] == "maps"][-1]["id"]
        ev = self.h.record("turn.started", "maps", {"marker": mid, "cause": "restart"}, src="hook")
        self.assertNotIn("cause", ev["data"])
        ev = self.h.record("turn.started", "maps", {"marker": None, "cause": "restart"}, src="hook")
        self.assertNotIn("cause", ev["data"])

    def test_a_start_from_any_writer_gets_the_cores_cause_only(self):
        # an inbox file of another src, a module's fact: the cause is the core's, not the writer's
        self.h.record("message.received", None, {"to": "maps", "text": "do it", "channel": "web", "owner": True})
        mid = [m for m in self.h.state["messages"].values() if m["session"] == "maps"][-1]["id"]
        self.assertNotIn("cause", self.h.record("turn.started", "maps", {"marker": mid, "cause": "limit"},
                                                src="spool")["data"])
        self.h.record("turn.result", "maps", {"text": "done"})
        run = self.core_message()
        self.assertEqual(self.h.record("turn.started", "maps", {"marker": run, "cause": "limit"}, src="mod:x")["data"]
                         ["cause"], "run")

    def test_a_message_inserted_into_the_running_turn_is_not_a_turn_of_the_hub(self):
        # the run outcome put into the turn that runs (or a watchdog's insertion): Codex reports a start for it, the
        # fold keeps it the same turn — no cause, or one long turn would count every inserted outcome
        self.h.record("message.received", None, {"to": "maps", "text": "do it", "channel": "web", "owner": True})
        mid = [m for m in self.h.state["messages"].values() if m["session"] == "maps"][-1]["id"]
        self.h.record("turn.started", "maps", {"marker": mid}, src="host")
        run = self.core_message()
        self.h.state["messages"][run]["injected"] = True   # as _run_into_turn marks it (reducer._msg_move _inject)
        self.assertNotIn("cause", self.h.record("turn.started", "maps", {"marker": run}, src="host")["data"])
        self.h.record("turn.result", "maps", {"text": "done"})
        # the same message starting a turn of a free session is the hub's turn
        self.assertEqual(self.h.record("turn.started", "maps", {"marker": run}, src="host")["data"]["cause"], "run")

    def test_the_owners_send_now_note_is_his_turn(self):
        self.assertIsNone(forms.turn_cause({"origin": forms.ORIGIN_CORE, "from": {"kind": "core"}, "fyi_now": True}))


if __name__ == "__main__":
    unittest.main()
