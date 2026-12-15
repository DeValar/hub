"""Event handlers by kind, run in the order they are defined (the reducer's dispatch tables, core/reducer.py).

A long if-chain over event kinds, cut into handlers of one family each: a kind runs the handlers that name it or a
prefix of it, one after another, until one returns anything but NEXT. The order is the chain's; finding the handlers of
a kind is one lookup. tests/test_reducer_chain.py checks that a handler names every kind its blocks test, and only
those."""

NEXT = object()   # a handler's "not mine": the next handler of the kind takes the event


class Chain:
    def __init__(self):
        self.handlers, self.by_kind = [], {}

    def on(self, *kinds, prefix=()):
        """The decorator of a handler: the kinds it takes, and the prefixes (a str or a tuple) of kinds it takes."""
        def put(f):
            self.handlers.append((frozenset(kinds), (prefix,) if isinstance(prefix, str) else tuple(prefix), f))
            self.by_kind.clear()
            return f
        return put

    def of(self, kind):
        got = self.by_kind.get(kind)
        if got is None:
            got = tuple(f for kinds, pre, f in self.handlers if kind in kinds or kind.startswith(pre))
            if len(self.by_kind) < 4096:   # kinds are few; a stream of made-up ones does not grow the cache
                self.by_kind[kind] = got
        return got

    def run(self, kind, *args):
        """What the first handler that takes the event returns; NEXT when none does."""
        for f in self.of(kind):
            out = f(*args)
            if out is not NEXT:
                return out
        return NEXT
