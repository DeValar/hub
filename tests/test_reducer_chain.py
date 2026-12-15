"""The reducer's dispatch tables (core/dispatch.Chain): a handler is found by the kinds it is registered for, so its
registration must name every kind its if-blocks test, and only those. A block whose kind the registration misses never
runs; a kind registered with no block is a wasted call. Checked from the handlers' source, without running them."""
import ast
import inspect
import os
import sys
import textwrap
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import dispatch, reducer  # noqa: E402


def _value(node):
    return eval(compile(ast.Expression(node), "<guard>", "eval"), vars(reducer))   # noqa: S307 — the core's own source


def guard(test):
    """(kinds, prefixes) a block's condition can take: the first operand of `and`, every operand of `or`; None when
    the condition does not test the kind."""
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        return guard(test.values[0])
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
        parts = [guard(v) for v in test.values]
        if any(p is None for p in parts):
            return None
        return set().union(*(p[0] for p in parts)), set().union(*(p[1] for p in parts))
    if isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) and test.left.id == "kind" \
            and len(test.ops) == 1:
        if isinstance(test.ops[0], ast.Eq):
            return {_value(test.comparators[0])}, set()
        if isinstance(test.ops[0], ast.In):
            return set(_value(test.comparators[0])), set()
    if isinstance(test, ast.Call) and isinstance(test.func, ast.Attribute) and test.func.attr == "startswith" \
            and isinstance(test.func.value, ast.Name) and test.func.value.id == "kind":
        got = _value(test.args[0])
        return set(), {got} if isinstance(got, str) else set(got)
    return None


def blocks(f):
    """The handler's top-level statements but its docstring and its closing `return NEXT`."""
    node = ast.parse(textwrap.dedent(inspect.getsource(f))).body[0]
    body = node.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]
    if body and isinstance(body[-1], ast.Return) and isinstance(body[-1].value, ast.Name) \
            and body[-1].value.id == "NEXT":
        body = body[:-1]
    return body


class ChainTest(unittest.TestCase):
    def check(self, chain):
        self.assertTrue(chain.handlers)
        for kinds, prefixes, f in chain.handlers:
            named, starts = set(), set()
            for b in blocks(f):
                got = guard(b.test) if isinstance(b, ast.If) else None
                self.assertIsNotNone(got, f"{f.__name__}, line {b.lineno}: every block starts by testing the kind")
                named |= got[0]
                starts |= got[1]
            for k in sorted(named):
                self.assertTrue(k in kinds or k.startswith(prefixes),
                                f"{f.__name__} tests {k!r} but is not registered for it: the block never runs")
            for p in sorted(starts):
                self.assertTrue(p in prefixes, f"{f.__name__} tests the prefix {p!r} but is not registered for it")
            for k in sorted(kinds):
                self.assertTrue(k in named or k.startswith(tuple(starts)),
                                f"{f.__name__} is registered for {k!r} but no block of it tests that kind")
            for p in sorted(prefixes):
                self.assertIn(p, starts, f"{f.__name__} is registered for the prefix {p!r} but no block tests it")

    def test_apply_handlers_name_their_kinds(self):
        self.check(reducer.APPLY)

    def test_session_commands_name_their_kinds(self):
        self.check(reducer.SESSION_COMMANDS)

    def test_handlers_run_in_order_until_one_takes_the_event(self):
        chain, seen = dispatch.Chain(), []

        @chain.on("x.one", "x.two")
        def first(kind):
            seen.append(("first", kind))
            return "taken" if kind == "x.one" else dispatch.NEXT

        @chain.on(prefix="x.")
        def second(kind):
            seen.append(("second", kind))
            return None

        self.assertEqual(chain.run("x.one", "x.one"), "taken")
        self.assertEqual(chain.run("x.two", "x.two"), None)
        self.assertIs(chain.run("y.one", "y.one"), dispatch.NEXT)
        self.assertEqual(seen, [("first", "x.one"), ("first", "x.two"), ("second", "x.two")])


if __name__ == "__main__":
    unittest.main()
