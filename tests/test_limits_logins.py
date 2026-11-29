"""Limits without an account pool on more than one Claude login (icons8/hub issue #2): sessions started before the
machine's sign-in was switched keep their token, so readings of two logins interleave. The host names the login a
process was started with (a short hash, keyed by this hub, of the email and organisation `claude auth status` gives, or
of the token in its environment — never the email or the token itself), its first init tells the core, the core keeps
each login's readings apart, and the hub's limits row and the limit economy follow the latest new process's login: the
one new processes start on."""
import tests  # noqa: F401 — do not see the machine's settings (~/.config/hub-core), see tests/__init__.py
import io
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

import platforms
from core import budget, claudeauth, journal, reducer, usage
from core.daemon import Hub
from hosts.streamjson import StreamHost, StreamProcess
from tests.test_limits import FAR, LATER, event, reading
from tests import test_stream_hubd as hubd

ONE, TWO = "a1b2c3d4e5f6", "0f9e8d7c6b5a"   # made-up login hashes
# the issue's readings within one minute, one 5 h window with one reset: login one is low, login two at the threshold
ISSUE = ((ONE, 0.72), (TWO, 0.86), (TWO, 0.85), (TWO, 0.86), (ONE, 0.73), (TWO, 0.87), (ONE, 0.72), (TWO, 0.87))


SALT = "5eed" * 8   # made up


def login_id(email, org=None, salt=SALT):
    return claudeauth.login_id({"loggedIn": True, "email": email, **({"orgName": org} if org else {})}, {}, salt)


class LoginId(unittest.TestCase):
    def test_an_email_gives_a_short_hash_not_the_email(self):
        got = login_id("Maps@Example.org")
        self.assertEqual(got, login_id(" maps@example.org"))
        self.assertEqual(len(got), 12)
        self.assertNotIn("maps", got)
        self.assertNotEqual(got, login_id("tiles@example.org"))

    def test_one_email_in_two_organisations_is_two_logins(self):
        self.assertNotEqual(login_id("maps@example.org", "Alpha"), login_id("maps@example.org", "Beta"))

    def test_another_hubs_salt_gives_another_id(self):
        # an id in a journal shared in a bug report does not confirm a guessed email
        self.assertNotEqual(login_id("maps@example.org"), login_id("maps@example.org", salt="0" * 32))

    def test_a_token_in_the_environment_without_an_email_gives_its_hash(self):
        env = {"CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-made-up"}
        got = claudeauth.login_id({"loggedIn": True, "authMethod": "oauth_token"}, env, SALT)
        self.assertEqual(len(got), 12)
        self.assertNotIn("made-up", got)
        self.assertNotEqual(got, claudeauth.login_id({"loggedIn": True}, {"CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-other"},
                                                     SALT))

    def test_no_answer_no_sign_in_or_no_salt_is_no_login(self):
        self.assertIsNone(claudeauth.login_id(None, {"CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-made-up"}, SALT))
        self.assertIsNone(claudeauth.login_id({"loggedIn": False}, {}, SALT))
        self.assertIsNone(claudeauth.login_id({"loggedIn": True, "authMethod": "claude.ai"}, {}, SALT))
        self.assertIsNone(login_id("maps@example.org", salt=None))

    def test_the_salt_is_made_once_and_kept(self):
        state = tempfile.mkdtemp(prefix="lim-")
        salt = claudeauth.login_salt(state)
        self.assertEqual(len(salt), 32)
        self.assertEqual(claudeauth.login_salt(state), salt)
        if os.name != "nt":
            self.assertEqual(os.stat(os.path.join(state, claudeauth.SALT)).st_mode & 0o777, 0o600)
        cut = tempfile.mkdtemp(prefix="lim-")
        open(os.path.join(cut, claudeauth.SALT), "w").close()   # a cut write: made again, not «no ids» for good
        self.assertEqual(len(claudeauth.login_salt(cut)), 32)
        self.assertEqual(os.listdir(cut), [claudeauth.SALT])

    def test_a_salt_that_cannot_be_read_now_is_not_replaced(self):
        state = tempfile.mkdtemp(prefix="lim-")
        salt = claudeauth.login_salt(state)
        claudeauth._SALTS.clear()   # another hubd process: nothing remembered
        real = open

        def busy(path, *a, **kw):
            if str(path).endswith(claudeauth.SALT):
                raise OSError(24, "Too many open files")
            return real(path, *a, **kw)
        with mock.patch("builtins.open", side_effect=busy), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            self.assertIsNone(claudeauth.login_salt(state))
            self.assertIsNone(claudeauth.login_salt(state))
        self.assertEqual(err.getvalue().count("cannot be read"), 1)   # told once, not at each process
        self.assertEqual(claudeauth.login_salt(state), salt)


class HostNamesTheLogin(unittest.TestCase):
    def setUp(self):
        self.host = StreamHost(tempfile.mkdtemp(prefix="lim-"))

    def proc(self, name, login):
        self.host.procs[name] = StreamProcess(mock.Mock())
        self.host.procs[name].login = login

    def test_two_processes_on_two_logins_give_facts_that_name_them(self):
        self.proc("maps", ONE)
        self.proc("tiles", TWO)
        for name, five in (("maps", 0.72), ("tiles", 0.86), ("maps", 0.72), ("tiles", 0.86), ("maps", 0.73)):
            self.host.inbox.put((name, event(five, 0.3)))
        facts = self.host.poll()
        # each login has its own last reading: the same numbers again are no news
        self.assertEqual([(f[2]["login"], f[2]["windows"]["five_hour"]["used"]) for f in facts],
                         [(ONE, 0.72), (TWO, 0.86), (ONE, 0.73)])
        self.assertTrue(all("account" not in f[2] for f in facts))

    def test_a_process_with_no_login_gives_the_fact_as_before(self):
        self.proc("maps", None)
        self.host.inbox.put(("maps", event(0.16, 0.52)))
        (fact,) = self.host.poll()
        self.assertNotIn("login", fact[2])

    def test_the_login_is_asked_only_without_a_pool_account(self):
        with mock.patch.object(claudeauth, "status", return_value={"loggedIn": True, "email": "maps@example.org"}) as ask:
            self.assertEqual(self.host.login_of({}, "/home/x/maps"),
                             login_id("maps@example.org", salt=claudeauth.login_salt(self.host.state_dir)))
            self.assertIsNone(self.host.login_of({"HUB_ACCOUNT": "conduit"}, "/home/x/maps"))
        self.assertEqual(ask.call_count, 1)

    def test_the_first_init_of_a_process_names_its_login_once(self):
        self.proc("maps", ONE)
        init = {"type": "system", "subtype": "init", "model": "claude-x", "cwd": "/home/x/maps"}
        for _ in range(2):
            self.host.inbox.put(("maps", dict(init)))
        infos = [f[2] for f in self.host.poll() if f[0] == "session.info"]
        self.assertEqual([i.get("login") for i in infos], [ONE, None])

    def test_the_init_says_when_its_login_was_asked(self):
        self.proc("maps", None)
        self.host.procs["maps"].login_from = ({}, "/home/x/maps")
        self.host.clock = lambda: 1795800000.5
        popen = mock.Mock(stdout=iter(['{"type": "system", "subtype": "init", "model": "claude-x"}\n']))
        with mock.patch.object(StreamHost, "login_of", return_value=ONE):
            self.host.reader("maps", popen)()
        (info,) = [f[2] for f in self.host.poll() if f[0] == "session.info"]
        self.assertEqual((info.get("login"), info.get("login_at")), (ONE, 1795800000.5))

    def test_a_process_released_while_it_asks_ends_its_reader_quietly(self):
        self.proc("maps", None)
        self.host.procs["maps"].login_from = ({}, "/home/x/maps")
        stdout = mock.Mock(closed=False)
        stdout.__iter__ = mock.Mock(side_effect=ValueError("I/O operation on closed file."))
        popen = mock.Mock(stdout=stdout)

        def released(*_):
            stdout.closed = True   # the core let it go while `claude auth status` answered
            return ONE
        with mock.patch.object(StreamHost, "login_of", side_effect=released):
            self.host.reader("maps", popen)()
        self.assertEqual(self.host.inbox.qsize(), 0)

    def test_a_process_released_after_the_question_ends_its_reader_quietly(self):
        # the release closes stdout after the reader saw it open: iterating it raises, the thread ends without a trace
        self.proc("maps", None)
        self.host.procs["maps"].login_from = ({}, "/home/x/maps")

        class Out:
            closed = False

            def __init__(self, error):
                self.error = error

            def __iter__(self):
                yield '{"type": "system", "subtype": "init", "model": "claude-x"}\n'
                self.closed = True
                raise self.error
        for error in (ValueError("I/O operation on closed file."), OSError(9, "Bad file descriptor")):
            self.host.inbox = type(self.host.inbox)()
            with mock.patch.object(StreamHost, "login_of", return_value=ONE):
                self.host.reader("maps", mock.Mock(stdout=Out(error)))()
            self.assertEqual(self.host.inbox.qsize(), 1, error)

    def test_a_failing_question_leaves_the_reader_reading(self):
        self.proc("maps", None)
        self.host.procs["maps"].login_from = ({}, "/home/x/maps")
        popen = mock.Mock(stdout=iter(['{"type": "system", "subtype": "init", "model": "claude-x"}\n']))
        with mock.patch.object(StreamHost, "login_of", side_effect=OSError("made up")):
            self.host.reader("maps", popen)()
        self.assertEqual(self.host.inbox.qsize(), 1)
        self.assertIsNone(self.host.procs["maps"].login)

    def test_auth_status_failing_is_no_login(self):
        with mock.patch.object(claudeauth, "status", return_value=None):
            self.assertIsNone(self.host.login_of({}, "/home/x/maps"))


class Fold:
    """account.limits and spawns (host.done) one after another into one state, the mode as hubd keeps it."""

    def __init__(self):
        self.st, self.seq, self.mode, self.changes = reducer.empty(), 0, "normal", 0

    def put(self, kind, data, entity=None):
        self.seq += 1
        self.st, _, why = reducer.reduce(self.st, {"seq": self.seq, "ts": 1000 + self.seq, "type": kind,
                                                   "entity": entity, "data": data})
        assert why is None, why
        want = budget.decide({**self.st, "budget": {"mode": self.mode}}, None, 0.95, 1000)["mode"]
        if want != self.mode:
            self.mode, self.changes = want, self.changes + 1
        return self

    def spawned(self, login=None, at=None):
        """A new process's first init (hosts/streamjson: session.info with the login it is on, when it was started)."""
        return self.put("session.info", {"model": "claude-x", **({"login": login} if login else {}),
                                         **({"login_at": at} if at else {})}, "maps")

    def read(self, five, login=None, week=0.3, **extra):
        return self.put("account.limits", reading(five=five, week=week, **({"login": login} if login else {}), **extra))


class FoldPerLogin(unittest.TestCase):
    def issue(self, fold):
        for login, five in ISSUE:
            fold.read(five, login)
        return fold

    def test_the_issues_readings_flip_the_mode_without_logins(self):
        fold = Fold()
        for _, five in ISSUE:
            fold.read(five)
        self.assertGreater(fold.changes, 2)   # the defect the logins remove: each reading of the other login flips it

    def test_interleaved_logins_keep_the_mode_of_the_current_one(self):
        fold = self.issue(Fold().spawned(TWO))
        self.assertEqual((fold.mode, fold.changes), ("economy", 1))
        self.assertEqual(fold.st["limits"]["windows"]["five_hour"]["used"], 0.87)
        fold = self.issue(Fold().spawned(ONE))
        self.assertEqual((fold.mode, fold.changes), ("normal", 0))
        self.assertEqual(fold.st["limits"]["windows"]["five_hour"]["used"], 0.73)   # 0.72 after it is a late reading
        self.assertEqual(fold.st["limits"]["login"], ONE)

    def test_switching_the_current_login_moves_the_mode_once(self):
        fold = self.issue(Fold().spawned(TWO))
        fold.spawned(ONE)
        self.assertEqual((fold.mode, fold.changes), ("normal", 2))
        self.assertEqual(fold.st["limits"]["windows"]["five_hour"]["used"], 0.73)   # 0.72 after it is a late reading
        self.issue(fold)
        self.assertEqual((fold.mode, fold.changes), ("normal", 2))
        fold.spawned(TWO)   # back: its own last reading, not the other login's
        self.assertEqual((fold.mode, fold.changes), ("economy", 3))
        self.assertEqual(fold.st["account"]["seen"][""]["windows"]["five_hour"]["used"], 0.87)

    def test_a_process_started_earlier_whose_first_turn_comes_later_keeps_the_current_login(self):
        # started on the old login before the switch, its first turn after a newer process's: not the current one again
        # (each login asked before its init: Fold's events are at 1000 + seq)
        fold = self.issue(Fold().spawned(TWO, at=1000.5))
        fold.spawned(ONE, at=1000.2)
        self.assertEqual(fold.st["account"]["login"], TWO)
        self.assertEqual((fold.mode, fold.changes), ("economy", 1))
        fold.spawned(ONE, at=1010.5)   # a process asked after it: the machine is on that login now
        self.assertEqual((fold.st["account"]["login"], fold.mode), (ONE, "normal"))

    def test_a_time_ahead_of_the_clock_does_not_hold_the_current_login(self):
        # the clock was set back (or the journal came from another machine): a kept time ahead of now orders nothing
        fold = Fold().spawned(TWO, at=50000).spawned(ONE, at=1003)
        self.assertEqual(fold.st["account"]["login"], ONE)
        fold.spawned(TWO, at=1002)   # behind the kept time, which is no longer ahead
        self.assertEqual(fold.st["account"]["login"], ONE)

    def test_a_login_never_read_has_no_row(self):
        fold = self.issue(Fold().spawned(TWO))
        fold.spawned("5a5a5a5a5a5a")
        self.assertEqual(fold.st["limits"], {})
        self.assertEqual(fold.mode, "normal")
        fold.read(0.9, "5a5a5a5a5a5a")
        self.assertEqual(fold.mode, "economy")

    def test_the_first_login_after_an_update_keeps_the_row(self):
        # readings of processes started by the earlier core carry no login: the first named spawn takes them as its own
        fold = Fold().read(0.86).read(0.87)
        fold.spawned(TWO)
        self.assertEqual((fold.mode, fold.changes), ("economy", 1))
        self.assertEqual(fold.st["limits"]["windows"]["five_hour"]["used"], 0.87)
        fold.spawned(ONE).spawned(TWO)   # away before its first named reading, and back: its row is still there
        self.assertEqual(fold.st["limits"]["windows"]["five_hour"]["used"], 0.87)
        self.assertEqual((fold.mode, fold.changes), ("economy", 3))

    def test_each_login_has_its_own_overage_episode(self):
        fold = Fold().spawned(TWO).read(0.9, TWO, overage=True)
        for i in range(3):   # the other login, not in overage, for longer than OVERAGE_OFF: not the end of this one's
            fold.put("account.limits", reading(five=0.5, week=0.3, login=ONE, overage=False))
            fold.seq += reducer.OVERAGE_OFF
        self.assertIn(":" + TWO, fold.st["account"]["overage"])
        self.assertNotIn(":" + ONE, fold.st["account"]["overage"])
        fold.read(0.5, ONE, overage=True)
        self.assertEqual(set(fold.st["account"]["overage"]), {":" + TWO, ":" + ONE})

    def test_an_unnamed_reading_in_overage_is_the_current_logins_episode(self):
        # a process whose login is not known counts as the current login's: its overage is not a second notice
        fold = Fold().spawned(TWO).read(0.9, TWO, overage=True).read(0.9, overage=True)
        self.assertEqual(set(fold.st["account"]["overage"]), {":" + TWO})

    def test_an_unnamed_reading_keeps_the_current_logins_row(self):
        # counted as the current login's, it is that login's row when the machine comes back to it
        fold = Fold().spawned(ONE).read(0.5, ONE).read(0.95).spawned(TWO).spawned(ONE)
        self.assertEqual(fold.st["limits"]["windows"]["five_hour"]["used"], 0.95)

    def test_an_episode_from_before_the_update_is_the_first_logins(self):
        fold = Fold().read(0.9, overage=True)
        at = fold.st["account"]["overage"][""]["at"]
        fold.spawned(TWO).read(0.9, TWO, overage=True)
        self.assertEqual(fold.st["account"]["overage"], {":" + TWO: {"at": at, "until": LATER}})

    def test_a_reading_without_a_login_counts_as_today(self):
        # auth status failed for that process: its reading is the hub's row, as before
        fold = Fold().spawned(ONE).read(0.4, ONE).read(0.9)
        self.assertEqual(fold.st["limits"]["windows"]["five_hour"]["used"], 0.9)

    def test_a_login_that_is_not_a_name_is_an_unnamed_reading(self):
        # account.limits from elsewhere than the host: a login that is no string makes no row of its own
        fold = Fold().spawned(ONE).read(0.5, ONE)
        fold.put("account.limits", reading(five=0.6, week=0.3, login=5))
        self.assertEqual(set(fold.st["account"]["logins"]), {ONE})
        self.assertEqual(fold.st["account"]["logins"][ONE]["windows"]["five_hour"]["used"], 0.6)

    def test_a_spawn_without_a_login_keeps_the_current_one(self):
        # a pool account, the gateway, a failed auth status, the earlier host: nothing known of the machine's login
        fold = self.issue(Fold().spawned(TWO)).spawned()
        self.assertEqual(fold.st["account"]["login"], TWO)
        fold.read(0.5, ONE)
        self.assertEqual(fold.mode, "economy")

    def test_an_old_journal_without_logins_folds_as_before(self):
        plain, spawns = Fold(), Fold()
        for _, five in ISSUE:
            plain.read(five)
            spawns.spawned().read(five)
        self.assertEqual(plain.st["limits"], {**reading(five=0.87, week=0.3), "ts": plain.st["limits"]["ts"]})
        self.assertEqual(plain.st["account"], {"seen": {"": plain.st["account"]["seen"][""]}})
        self.assertEqual(spawns.st["account"], {"seen": {"": {**plain.st["account"]["seen"][""],
                                                                "ts": spawns.st["account"]["seen"][""]["ts"]}}})

    def test_a_pool_account_is_untouched(self):
        fold = Fold().spawned(ONE)
        fold.st["account"]["active"] = "conduit"
        fold.read(0.5, ONE)
        fold.put("account.limits", reading(five=0.6, week=0.3, account="conduit"))
        self.assertEqual(fold.st["limits"]["windows"]["five_hour"]["used"], 0.6)
        self.assertEqual(fold.st["account"]["seen"]["conduit"]["windows"]["five_hour"]["used"], 0.6)

    def test_the_rows_are_bounded(self):
        fold = Fold().spawned(ONE)
        for i in range(40):
            fold.read(0.1, f"{i:012x}")
        self.assertLessEqual(len(fold.st["account"]["logins"]), reducer.LOGINS_KEPT)
        self.assertIn(f"{39:012x}", fold.st["account"]["logins"])


class WindowsOfTheCurrentLogin(unittest.TestCase):
    def test_another_logins_readings_are_not_its_series(self):
        points = [{**reading(five=five, week=0.3, login=login), "type": "account.limits", "ts": 1000 + i}
                  for i, (login, five) in enumerate(ISSUE)]
        wins, _ = usage.windows(points, [], 1100, {"login": ONE})
        five = next(w for w in wins if w["name"] == "five_hour")
        self.assertEqual(five["used"], 0.72)
        wins, _ = usage.windows(points, [], 1100, {"login": TWO})
        self.assertEqual(next(w for w in wins if w["name"] == "five_hour")["used"], 0.87)
        wins, _ = usage.windows(points, [], 1100, {})   # an old state: every reading, as before
        self.assertEqual(next(w for w in wins if w["name"] == "five_hour")["used"], 0.87)
        self.assertEqual(usage.windows(points, [], 1100, {"login": "5a5a5a5a5a5a"})[0], [])   # not read yet: none

    def test_an_unnamed_reading_is_the_current_logins(self):
        # a process whose login is not known: the fold counts it as the current login's, so does the series
        points = [{**reading(five=0.8, week=0.3, login=ONE), "type": "account.limits", "ts": 1000},
                  {**reading(five=0.95, week=0.3), "type": "account.limits", "ts": 1001}]
        wins, _ = usage.windows(points, [], 1100, {"login": ONE})
        self.assertEqual(next(w for w in wins if w["name"] == "five_hour")["used"], 0.95)

    def test_a_journal_of_unnamed_readings_is_the_series_as_before(self):
        points = [{**reading(five=five, week=0.3), "type": "account.limits", "ts": 1000 + i}
                  for i, (_, five) in enumerate(ISSUE)]
        wins, _ = usage.windows(points, [], 1100, {"login": ONE})
        self.assertEqual(next(w for w in wins if w["name"] == "five_hour")["used"], 0.87)


class HubdNotesTheLogin(unittest.TestCase):
    """hubd with the stream-json host and a fake claude whose `auth status` names an email: the process's first init
    carries the login's hash and the core takes it as the machine's current login."""
    S = hubd.StreamHubdTest
    until, cli, sess, send, delivered, new_session = S.until, S.cli, S.sess, S.send, S.delivered, S.new_session

    def setUp(self):
        self.state = tempfile.mkdtemp(prefix="hubs-")
        host = StreamHost(self.state, claude=(sys.executable, hubd.FAKE),
                          env={"FAKE_TURN_S": "0.2", "FAKE_AUTH_EMAIL": "maps@example.org"})
        self.hub = Hub(self.state, host, registry_dir=os.path.join(self.state, "registry"))
        self.hub.start()

    def tearDown(self):
        self.hub.host.kill_server()
        time.sleep(0.2)
        platforms.current.rmtree(self.state)

    def test_a_spawn_names_the_machines_login(self):
        self.new_session("maps", talk=False)
        self.until(lambda: (self.hub.state.get("account") or {}).get("login"))
        want = login_id("maps@example.org", salt=claudeauth.login_salt(self.state))
        infos = [e for e in journal.read(self.hub.journal.path) if e["type"] == "session.info"]
        self.assertEqual([e["data"].get("login") for e in infos][:1], [want])
        self.assertEqual(self.hub.state["account"].get("login"), want)
        with open(self.hub.journal.path, encoding="utf-8") as f:
            self.assertNotIn("maps@example.org", f.read())
        self.assertEqual(self.hub.host.procs["maps"].login, want)


if __name__ == "__main__":
    unittest.main()
