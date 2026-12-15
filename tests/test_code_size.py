"""The size ratchet of the source (tools/code_size.py): a big function or file may shrink, not grow, and a new one may
not cross the threshold. Dev only (tools/test.py DEV_ONLY): it reads the working copy, and a hub's own edits are no
reason to roll an update back."""
import tests  # noqa: F401 — hide the machine's settings
import os
import sys
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import code_size  # noqa: E402

BRANCHY = textwrap.dedent('''
    def plan(trip, days):
        """What to pack."""
        out = []
        for d in range(days):          # +1
            if d % 2 and trip:         # +1 if, +1 and
                out.append("map")
            elif d == 3:               # +1
                out.append("lamp")
        try:
            out += [x for x in trip if x]   # +1 loop, +1 condition
        except ValueError:             # +1
            pass
        return out if out else None    # +1


    class Route:
        def leg(self, a):
            def inner(b):
                return b or a          # inner's own: +1
            return inner(a)
''')


def tree(funcs=None, files=None):
    return {"functions": dict(funcs or {}), "files": dict(files or {})}


def base(funcs=None, files=None):
    return {"thresholds": {"function_ccn": code_size.FUNC_CCN, "file_lines": code_size.FILE_LINES},
            **tree(funcs, files)}


class Measure(unittest.TestCase):
    def test_complexity_is_mccabes_count_and_a_nested_function_is_apart(self):
        found, lines, count = code_size.python_file("x.py", BRANCHY)
        self.assertEqual(found["x.py::plan"][0], 9)
        self.assertEqual(found["x.py::Route.leg"][0], 1)
        self.assertEqual(found["x.py::Route.leg.inner"][0], 2)
        self.assertEqual(count, 3)

    def test_comments_docstrings_and_heads_are_not_code_lines(self):
        found, lines, _ = code_size.python_file("x.py", BRANCHY)
        self.assertEqual(found["x.py::plan"][1], 12)   # the def line counts, the docstring does not
        commented = BRANCHY.replace("        out = []\n", "        # a note\n\n        out = []\n")
        self.assertEqual(code_size.python_file("x.py", commented)[0]["x.py::plan"], found["x.py::plan"])
        # the file: no def line, no class line, no docstring — plan's 11 lines of body and the two returns of Route
        self.assertEqual(lines, 13)

    def test_js_block_comments_are_not_code_lines(self):
        text = "/* a\n * b\n */\nlet a = 1;\n// c\n\nlet b = 2; /* d */\n"
        self.assertEqual(code_size._code_lines(text, "//"), {4, 7})
        # code after a closed comment counts; a /* after code (a regex, a string, a comment) is code, and so are the
        # lines after it: a count may be too high, never too low
        text = "/* why */ let c = 3;\nx = s.replace(/\\/*$/, '');\nlet a = 1;\nlet glob = 'src/*.js';\nlet d;\n"
        self.assertEqual(code_size._code_lines(text, "//"), {1, 2, 3, 4, 5})
        text = "init(); /*\n a long note\n*/\n// see /* here\nlet e;\n"
        self.assertEqual(code_size._code_lines(text, "//"), {1, 2, 3, 5})


class Ratchet(unittest.TestCase):
    def test_the_tree_keeps_to_the_baseline(self):
        problems = code_size.compare(code_size.measure(), code_size.load())
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_a_grown_function_is_named_with_how_to_split_it(self):
        got = code_size.compare(tree({"a.py::route": [21, 40]}), base({"a.py::route": [20, 40]}))
        self.assertEqual(len(got), 1)
        self.assertIn("a.py: route grew — complexity 20 → 21", got[0])
        self.assertIn("split it", got[0])
        got = code_size.compare(tree({"a.py::route": [20, 41]}), base({"a.py::route": [20, 40]}))
        self.assertIn("code lines 40 → 41", got[0])

    def test_a_new_function_or_file_over_the_threshold_fails(self):
        got = code_size.compare(tree({"a.py::fresh": [16, 10]}, {"b.js": [1001, 0]}), base())
        self.assertEqual(len(got), 2)
        self.assertIn("a new function with complexity 16", got[0])
        self.assertIn("b.js: 1001 code lines", got[1])

    def test_a_grown_file_fails(self):
        got = code_size.compare(tree(files={"b.py": [1201, 9]}), base(files={"b.py": [1200, 9]}))
        self.assertIn("b.py grew — code lines 1200 → 1201", got[0])

    def test_a_move_under_the_same_name_keeps_the_record(self):
        self.assertEqual(code_size.compare(tree({"new.py::Pack.route": [20, 40]}),
                                           base({"a.py::Pack.route": [20, 40]})), [])
        got = code_size.compare(tree({"new.py::route": [22, 40]}), base({"a.py::route": [20, 40]}))
        self.assertIn("grew", got[0])

    def test_a_function_of_another_class_with_the_same_name_is_new(self):
        got = code_size.compare(tree({"b.py::Other.route": [20, 40]}), base({"a.py::Pack.route": [20, 40]}))
        self.assertIn("a new function", got[0])

    def test_room_left_in_the_baseline_fails_until_it_is_lowered(self):
        # a record more than SLACK lines over the fact: the room would fill up again unseen
        slack = code_size.SLACK
        self.assertEqual(code_size.compare(tree({"a.py::route": [20, 40 - slack]}, {"b.py": [1200 - slack, 9]}),
                                           base({"a.py::route": [20, 40]}, {"b.py": [1200, 9]})), [])
        got = code_size.compare(tree({"a.py::route": [20, 39 - slack]}, {"b.py": [1199 - slack, 9]}),
                                base({"a.py::route": [20, 40]}, {"b.py": [1200, 9]}))
        self.assertEqual(len(got), 2, got)
        self.assertIn(f"a.py: route is {slack + 1} code lines under its record", got[0])
        self.assertIn(f"b.py is {slack + 1} code lines under its record", got[1])
        self.assertTrue(all("--update" in line for line in got))
        # a function gone or under the threshold keeps a record nobody needs; a moved one does not
        got = code_size.compare(tree(), base({"a.py::gone": [20, 40]}))
        self.assertIn("a.py: gone is gone or under complexity", got[0])
        self.assertEqual(code_size.compare(tree({"b.py::moved": [20, 40]}), base({"a.py::moved": [20, 40]})), [])
        # a recorded file that is gone
        got = code_size.compare(tree(), base(files={"b.py": [1200, 9]}))
        self.assertIn("b.py is gone", got[0])
        # all of it is what --update lowers: after it the tree keeps to the baseline
        now = tree({"a.py::route": [20, 10]}, {"b.py": [900, 9]})
        now["sizes"] = {"b.py": [900, 9]}
        new, why = code_size.lowered(now, base({"a.py::route": [20, 40], "a.py::gone": [20, 40]},
                                               {"b.py": [1200, 9], "c.py": [1300, 2]}))
        self.assertIsNone(why)
        self.assertEqual(code_size.compare(now, new), [])

    def test_a_cut_file_keeps_its_record_under_the_threshold(self):
        now = tree(files={})
        now["sizes"] = {"b.py": [420, 12]}
        new, why = code_size.lowered(now, base(files={"b.py": [1200, 30]}))
        self.assertIsNone(why)
        self.assertEqual(new["files"], {"b.py": [420, 30]})
        now["sizes"] = {"b.py": [421, 12]}
        got = code_size.compare(now, new)
        self.assertIn("b.py grew — code lines 420 → 421", got[0])

    def test_update_lowers_and_drops_but_never_raises(self):
        new, why = code_size.lowered(tree({"a.py::route": [18, 30], "a.py::grown": [30, 50]},
                                          {"b.py": [1100, 4]}),
                                     base({"a.py::route": [20, 40], "a.py::grown": [25, 50], "a.py::gone": [40, 9]},
                                          {"b.py": [1200, 4], "c.py": [1300, 2]}))
        self.assertIsNone(why)
        self.assertEqual(new["functions"], {"a.py::route": [18, 30], "a.py::grown": [25, 50]})
        self.assertEqual(new["files"], {"b.py": [1100, 4]})

    def test_update_records_no_new_function_without_a_split(self):
        new, why = code_size.lowered(tree({"a.py::fresh": [16, 10]}), base())
        self.assertNotIn("a.py::fresh", new["functions"])
        self.assertIn("--split", why)

    def test_a_split_records_its_parts_within_the_complexity_that_left(self):
        was = base({"a.py::route": [100, 300]}, {"a.py": [1500, 10]})
        parts = tree({"a.py::north": [50, 100], "a.py::south": [45, 100]}, {"a.py": [1506, 13]})
        new, why = code_size.lowered(parts, was, {"a.py::route": 5})   # 95 left, plus 2 parts: 97 >= 95
        self.assertIsNone(why)
        self.assertEqual(sorted(new["functions"]), ["a.py::north", "a.py::south"])
        self.assertEqual(new["files"]["a.py"], [1506, 13])   # 3 functions more: up to 6 lines of glue
        more = tree({"a.py::north": [60, 100], "a.py::south": [45, 100]}, {"a.py": [1500, 13]})
        new, why = code_size.lowered(more, was, {"a.py::route": 5})
        self.assertIn("more than left", why)
        self.assertEqual(new["functions"], {})
        glue = tree({"a.py::north": [50, 100], "a.py::south": [45, 100]}, {"a.py": [1507, 13]})
        new, why = code_size.lowered(glue, was, {"a.py::route": 5})
        self.assertIsNone(why)
        self.assertEqual(new["files"]["a.py"], [1506, 13])
        self.assertTrue(code_size.compare(glue, new))   # the 7th line of glue is a growth

    def test_a_split_of_a_function_that_did_not_shrink_earns_no_glue(self):
        # a cut file with a recorded function left as it was, one plain function more: naming it with --split must not
        # let the file grow (it could be repeated for ever)
        was = base({"a.py::route": [20, 40]}, {"a.py": [420, 12]})
        now = tree({"a.py::route": [20, 40]}, {"a.py": [422, 13]})
        now["all"] = {"a.py::route": 20, "a.py::helper": 1}
        new, why = code_size.lowered(now, was, {"a.py::route": code_size.held("a.py::route", now, was)})
        self.assertIn("not split", why)
        self.assertEqual(new["files"]["a.py"], [420, 13])
        self.assertTrue(code_size.compare(now, new))

    def test_the_cli_split_needs_a_recorded_function(self):
        new, why = code_size.lowered(tree({"a.py::north": [20, 10]}), base(), {"a.py::nowhere": 0})
        self.assertIn("not in the baseline", why)

    def test_a_split_function_that_moved_too_is_credited_with_what_it_holds_now(self):
        was = base({"a.py::route": [100, 300]})
        now = tree({"b.py::route": [90, 280], "b.py::north": [40, 100]})
        new, why = code_size.lowered(now, was, {"a.py::route": 0})   # gone from a.py: 0 where it was
        self.assertIn("more than left", why)   # 100 - 90 left, plus one: not 40

    def test_a_split_function_that_moved_under_the_threshold_is_found_by_its_name(self):
        was = base({"a.py::route": [100, 300]})
        now = tree({"b.py::north": [88, 100]})
        now["all"] = {"b.py::route": 14, "b.py::north": 88}
        self.assertEqual(code_size.held("a.py::route", now, was), 14)
        new, why = code_size.lowered(now, was, {"a.py::route": 14})
        self.assertIn("more than left", why)   # 86 left, plus one: not 88

    def test_the_glue_of_a_split_is_allowed_where_the_function_went(self):
        was = base({"a.py::route": [100, 300]}, {"b.py": [1100, 4]})
        now = tree({"b.py::route": [20, 40], "b.py::north": [50, 100], "b.py::south": [30, 100]}, {"b.py": [1104, 6]})
        new, why = code_size.lowered(now, was, {"a.py::route": 0})
        self.assertIsNone(why)
        self.assertEqual(new["files"]["b.py"], [1104, 6])

    def test_a_file_not_in_git_yet_is_named_so(self):
        now = tree({"core/fresh.py::route": [16, 10]}, {"core/fresh.py": [1001, 1]})
        now["new"] = ["core/fresh.py"]
        got = code_size.compare(now, base())
        self.assertTrue(all("core/fresh.py (not in git yet" in line for line in got), got)

    def test_deleted_functions_do_not_pay_for_a_later_split(self):
        new, _ = code_size.lowered(tree(files={"a.py": [1150, 0]}), base(files={"a.py": [1200, 10]}))
        self.assertEqual(new["files"]["a.py"], [1150, 10])

    def test_a_refused_update_writes_nothing(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "baseline.json")
            was = base({"a.py::route": [100, 300]})
            code_size.save(was, path)
            split = tree({"a.py::route": [20, 40], "a.py::north": [45, 100], "a.py::south": [35, 100]})
            split["all"] = {"a.py::route": 20, "a.py::north": 45, "a.py::south": 35}
            with mock.patch.object(code_size, "BASELINE", path), mock.patch.object(code_size, "measure",
                                                                                   return_value=split), \
                    mock.patch("builtins.print") as said:
                self.assertEqual(code_size.main(["--update"]), 1)
                self.assertEqual(code_size.load(path), was)
                self.assertIn("a.py: north — a new function", str(said.call_args_list))   # what to fix, named
                self.assertEqual(code_size.main(["--update", "--split", "a.py::route"]), 0)
            self.assertEqual(sorted(code_size.load(path)["functions"]), ["a.py::north", "a.py::route", "a.py::south"])


if __name__ == "__main__":
    unittest.main()
