"""tools/dev/fold_compare.py: the proof that a refactor of the fold left its decisions as they were. A difference in a
refusal's code or marks, in an action, in the state — each must show; the file and line of a core failure must not."""
import tests  # noqa: F401 — hide the machine's settings
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "dev"))

import fold_compare as fc  # noqa: E402
from core import coretext, forms, reducer  # noqa: E402

OWNER = {"channel": "cli", "owner": True}


def journal():
    """A snapshot, two sessions brought up, a message to a session that is not there (the core rejects it)."""
    rows = [("session.requested", "a", {"cwd": "/w", "session_id": "s-a", **OWNER}), ("session.started", "a", {}),
            ("message.received", None, {"to": "a", "text": "hello", "req": "r1", **OWNER}),
            ("session.started", "ghost", {}),
            ("core.rejected", "ghost", {"of": 5, "type": "session.started", "reason": "no such session"}),
            ("session.requested", "b", {"cwd": "/w", "session_id": "s-b", **OWNER})]
    out = [{"seq": 1, "ts": 1000.0, "src": "core", "type": "core.snapshot", "entity": None,
            "data": {"why": "rotate", "state": reducer.empty()}}]
    for i, (kind, entity, data) in enumerate(rows, 2):
        out.append({"seq": i, "ts": 1000.0 + i, "src": "core", "type": kind, "entity": entity, "data": data})
    return out


class Fingerprint(unittest.TestCase):
    def setUp(self):
        self.core = fc.Core()

    def test_a_refusal_is_compared_by_its_code_and_marks_not_its_text(self):
        text = "no such session"
        prints = {fc.fingerprint([], why, None, self.core)
                  for why in (text, forms.Why(text, "one"), forms.Why(text, "two"),
                              coretext.T("core.test.no_session", text))}
        self.assertEqual(len(prints), 4)

    def test_a_core_failure_is_the_same_wherever_it_happened(self):
        def failure(where):
            return forms.Why(reducer.CORE_FAILURE_TEXT.format(type="x.y", error="KeyError", detail="'a'", where=where),
                             forms.CORE_FAILURE)
        self.assertEqual(fc.fingerprint([], failure("reducer.py:220"), None, self.core),
                         fc.fingerprint([], failure("foldmsg.py:31"), None, self.core))
        self.assertNotEqual(fc.fingerprint([], failure("reducer.py:220"), None, self.core),
                            fc.fingerprint([], failure("reducer.py:220").replace("'a'", "'b'"), None, self.core))

    def test_the_self_check_fails_on_a_code_that_loses_the_refusal_code(self):
        with mock.patch.object(self.core, "code_of", lambda why: None):
            with self.assertRaises(SystemExit):
                self.core.self_check()


class Fold(unittest.TestCase):
    def test_the_same_code_decides_alike_and_a_changed_action_shows(self):
        core = fc.Core()
        a = fc.fold(core, iter(journal()), state_every=2)
        self.assertEqual(a["n"], 6)
        self.assertEqual(a["errors"], [])
        self.assertEqual(fc.compare(a, fc.fold(core, iter(journal()), state_every=2)), [])
        real = reducer.spawn_action
        with mock.patch.object(reducer, "spawn_action", lambda *x, **k: {**real(*x, **k), "extra": 1}):
            b = fc.fold(core, iter(journal()), state_every=2)
        got = fc.compare(a, b)
        self.assertIn("events decided otherwise", got[0])

    def test_a_rejected_event_is_also_folded_without_its_verdict(self):
        core = fc.Core()
        a = fc.fold(core, iter(journal()))
        with mock.patch.object(reducer, "_apply", side_effect=reducer.Rejected(forms.Why("other", "code-b"))):
            # the verdict rejects it either way: only the probe sees the other refusal (and every event's, here)
            b = fc.fold(core, iter(journal()))
        self.assertNotEqual(a["events"][3], b["events"][3])   # seq 5, the rejected one

    def test_a_different_state_shows_with_the_last_print_that_matched(self):
        a = {"n": 1, "events": [[2, "x", "f"]], "states": [[1, "s1"], [2, "s2"]], "errors": []}
        b = {"n": 1, "events": [[2, "x", "f"]], "states": [[1, "s1"], [2, "s3"]], "errors": []}
        self.assertIn("the first at seq 2, the last that matched: 1", fc.compare(a, b)[0])


class Window(unittest.TestCase):
    def test_the_archives_after_the_rotate_snapshots_make_one_contiguous_stretch(self):
        def line(seq, ts, why=None):
            data = {"why": why, "state": {}} if why else {}
            return json.dumps({"seq": seq, "ts": ts, "src": "core", "type": "core.snapshot" if why else "x",
                               "entity": None, "data": data}, separators=(",", ":")) + "\n"
        day = 86400.0
        with tempfile.TemporaryDirectory() as d:
            # an archive ends at the seq in its name; the next one's rotate snapshot is the next seq
            old = [line(1, 0, "rotate-start"), line(9, 1 * day, "rotate"), line(10, 1 * day), line(11, 1 * day)]
            mid = [line(9, 1 * day, "rotate-start"), line(12, 5 * day, "rotate"), line(13, 5 * day), line(14, 6 * day)]
            new = [line(12, 5 * day, "rotate-start"), line(15, 8 * day, "rotate"), line(17, 9 * day)]
            for name, rows in (("journal-1-11.jsonl", old), ("journal-1-14.jsonl", mid), ("journal-1-17.jsonl", new)):
                with open(os.path.join(d, name), "w", encoding="utf-8", newline="\n") as f:
                    f.writelines(rows)
            out = os.path.join(d, "events.jsonl")
            first, last, gaps = fc.window(d, out, days=7)   # the end is 9 days: from the rotate of day 5
            with open(out, encoding="utf-8") as f:
                seqs = [json.loads(x)["seq"] for x in f]
            self.assertEqual((first, last), (12, 17))
            self.assertEqual(seqs, [12, 13, 14, 15, 17])
            self.assertEqual(gaps, [(15, 17)])

    @unittest.skipIf(os.name == "nt", "POSIX modes")
    def test_the_window_is_a_copy_of_the_journal_for_the_user_only(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "journal-1-2.jsonl"), "w", encoding="utf-8", newline="\n") as f:
                f.write('{"seq":1,"ts":1.0,"src":"core","type":"core.snapshot","entity":null,'
                        '"data":{"why":"rotate","state":{}}}\n{"seq":2,"ts":2.0,"type":"x","data":{}}\n')
            out = os.path.join(d, "events.jsonl")
            was = os.umask(0o002)   # a machine's lenient umask
            try:
                self.assertEqual(fc.main(["window", d, out]), 0)
            finally:
                os.umask(was)
            self.assertEqual(os.stat(out).st_mode & 0o077, 0)


if __name__ == "__main__":
    unittest.main()
