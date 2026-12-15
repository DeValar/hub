"""The relay transport's report about itself (modules/bus_relay, `hub doctor`, `hub bus relay status`): its two loops —
sending and the long poll — each keep their own success and error. A sending that works every second does not hide a
poll that fails, nor the other way round; a loop not heard from yet is unknown, not healthy; a report written by a
transport before the split reads as it did."""
import tests  # noqa: F401 — keeps the machine's settings out
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import platforms
from core import busd, buscli, busflow, busrelay, i18n
from modules.bus_relay.run import Transport

URL = "https://relay.example.test"


class Clock:
    def __init__(self):
        self.now = 1_700_000_000

    def __call__(self):
        return self.now


def relay_row(rows):
    """The rows of the relay in `hub doctor`, as (level, text)."""
    return [(r[0], r[2]) for r in rows if URL in r[2]]


class TwoLoops(unittest.TestCase):
    def setUp(self):
        self.state = tempfile.mkdtemp(prefix="relay-status-")
        self.addCleanup(platforms.current.rmtree, self.state)
        self.clock = Clock()
        self.t = Transport(self.state, put=lambda kind, data: None, log=lambda text: None, clock=self.clock)
        self.client = mock.Mock()
        self.client.allow = lambda allow: None
        self.client.poll = lambda wait: {}
        self.t.client = lambda v: self.client
        self.t.chores = lambda v: None
        self.v = {"relay": {"url": URL, "key": "k"}, "out": []}

    def once(self, step, name, error=None):
        """One pass of the loop `name` of run() whose step fails (the relay's refusal, or `error`), stopped after it."""
        def failing(v):
            self.t.stop.set()
            raise error or busrelay.Error("unreachable", "the relay did not answer")
        with mock.patch.object(self.t, "view", return_value=self.v):
            self.t._loop(failing, name, 0)
        self.t.stop.clear()

    def doctor(self):
        st = {"bus": {"enabled": True, "me": {"label": "maps", "fp": "hb1-" + "a" * 26}, "contacts": {},
                      "relay": {"url": URL, "bus_v": 2}}}
        return relay_row(busflow.doctor_rows(self.state, st))

    def test_a_working_sending_does_not_hide_a_failing_poll(self):
        self.once(self.t.take, "take")
        self.clock.now += 5
        self.t.hand(self.v)            # sending works, every second
        self.clock.now += 70
        self.t.hand(self.v)
        rows = self.doctor()
        self.assertEqual([r[0] for r in rows], ["warn"], rows)
        self.assertIn("unreachable", rows[0][1])
        self.assertEqual(rows[0][1], i18n.t("bus.doctor.relay_take_failed", url=URL, when=busflow._when(self.clock.now - 70),
                                            code="unreachable", text="the relay did not answer"))

    def test_a_working_poll_does_not_hide_a_failing_sending(self):
        self.t.hand(self.v)
        self.clock.now += 5
        self.once(self.t.hand, "hand")
        self.clock.now += 70
        self.t.take(self.v, wait=0)    # the poll works
        rows = self.doctor()
        self.assertEqual([r[0] for r in rows], ["warn"], rows)
        self.assertIn(i18n.t("bus.doctor.relay_send_failed", url=URL, when=busflow._when(self.clock.now - 70),
                             code="unreachable", text="the relay did not answer"), rows[0][1])

    def test_a_loop_not_heard_from_is_unknown_then_both_working_is_one_line(self):
        self.t.hand(self.v)
        rows = self.doctor()
        self.assertEqual(rows, [("warn", i18n.t("bus.doctor.relay_take_unknown", url=URL))])
        self.clock.now += 3
        self.t.take(self.v, wait=0)
        self.assertEqual(self.doctor(), [("ok", i18n.t("bus.doctor.relay_ok", url=URL,
                                                       when=busflow._when(self.clock.now - 3)))])

    def test_a_failure_that_went_by_in_its_own_loop_is_gone(self):
        self.once(self.t.take, "take")
        self.clock.now += 5
        self.t.take(self.v, wait=0)
        self.t.hand(self.v)
        self.assertEqual([r[0] for r in self.doctor()], ["ok"])

    def test_a_loop_that_breaks_on_this_machine_fails_too(self):
        self.t.hand(self.v)
        self.t.take(self.v, wait=0)
        self.clock.now += 70
        self.once(self.t.take, "take", OSError(28, "No space left on device"))
        rows = self.doctor()
        self.assertEqual([r[0] for r in rows], ["warn"], rows)
        self.assertIn("No space left on device", rows[0][1])

    def test_a_report_the_disk_does_not_take_does_not_stop_the_loop(self):
        passes = []

        def step(v):
            passes.append(v)
            if len(passes) == 2:
                self.t.stop.set()
            raise OSError(28, "No space left on device")
        with mock.patch.object(self.t, "view", return_value=self.v), \
                mock.patch("modules.bus_relay.run.open", side_effect=OSError(28, "No space left on device"),
                           create=True), \
                mock.patch.object(self.t.stop, "wait", lambda s=None: None):
            self.t._loop(step, "take", 0)
        self.assertEqual(len(passes), 2)   # the second pass came: the failed report did not end the loop

    def test_the_cli_says_which_loop_fails(self):
        self.t.hand(self.v)
        self.once(self.t.take, "take")
        b = {"relay": {"url": URL, "by": "x"}, "me": {"fp": "hb1-" + "a" * 26}}
        cli = buscli.Cli.__new__(buscli.Cli)
        cli.state_dir = self.state
        cli._client = lambda *a: mock.Mock(invites=lambda: [])
        out = io.StringIO()
        with redirect_stdout(out):
            cli.relay_status(b)
        self.assertIn(i18n.t("bus.doctor.relay_take_failed", url=URL, when=busflow._when(self.clock.now),
                             code="unreachable", text="the relay did not answer"), out.getvalue())
        self.assertIn(i18n.t("cli.bus.relay_part", ok="-", sent=0, got=0), out.getvalue())


class OldReport(unittest.TestCase):
    """A file of a transport before the split (one "ok" and one "error" for both loops) — the running part writes it
    until `hub restart` brings the new one up."""

    def setUp(self):
        self.state = tempfile.mkdtemp(prefix="relay-status-")
        self.addCleanup(platforms.current.rmtree, self.state)

    def write(self, report):
        path = busd.relay_status_path(self.state)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(report, f)
        return busd.read_relay_status(self.state)

    def test_reads_as_it_did(self):
        part = self.write({"sent": 3, "got": 2, "ok": 1_700_000_100})
        self.assertEqual(busflow.relay_rows(part, URL),
                         [("ok", i18n.t("bus.doctor.relay_ok", url=URL, when=busflow._when(1_700_000_100)))])
        part = self.write({"sent": 3, "got": 2, "ok": 1_700_000_100,
                           "error": {"code": "unreachable", "text": "no", "ts": 1_700_000_200}})
        self.assertEqual(busflow.relay_rows(part, URL),
                         [("warn", i18n.t("bus.doctor.relay_error", url=URL, code="unreachable", text="no"))])
        b = {"relay": {"url": URL, "by": "x"}, "me": {"fp": "hb1-" + "a" * 26}}
        cli = buscli.Cli.__new__(buscli.Cli)
        cli.state_dir = self.state
        cli._client = lambda *a: mock.Mock(invites=lambda: [])
        out = io.StringIO()
        with redirect_stdout(out):
            cli.relay_status(b)
        self.assertIn(i18n.t("cli.bus.relay_part", ok=busflow._when(1_700_000_100), sent=3, got=2), out.getvalue())
        self.assertIn(i18n.t("cli.bus.relay_part_error", code="unreachable", text="no",
                             when=busflow._when(1_700_000_200)), out.getvalue())

    def test_no_report_yet_is_unknown(self):
        self.assertEqual([r[0] for r in busflow.relay_rows(None, URL)], ["warn", "warn"])


if __name__ == "__main__":
    unittest.main()
