"""Waiting in tests: for the event, not for a pause. `until(pred)` ends as soon as the condition holds; its timeout is a
fuse against a hang, not the time the test takes. HUB_TEST_SLOW multiplies every fuse that goes through here (a slow
machine or Windows: 2–3; a probe for tests that live on a long pause: 0.1 — such a test goes red, one waiting for an
event stays green). The tests' own `until` copies move here one by one.

    from tests import waiting
    self.assertTrue(waiting.until(lambda: os.path.exists(path), 20), "the file did not appear")
"""
import math
import os
import time

SLOW_ENV = "HUB_TEST_SLOW"


def slow():
    """The multiplier from HUB_TEST_SLOW: a positive finite number, anything else — 1."""
    try:
        k = float(os.environ.get(SLOW_ENV) or 1)
    except ValueError:
        return 1.0
    return k if math.isfinite(k) and k > 0 else 1.0


def seconds(timeout):
    """A fuse for this machine: the timeout times HUB_TEST_SLOW."""
    return timeout * slow()


def steps_helper(timeout=60.0):
    """The subprocess.run arguments of a wait for the page tests' steps helper (tests/e2e/cdp.mjs): the timeout,
    stretched by HUB_TEST_SLOW above 1 and never shrunk (many steps of real work, not one wait), and the environment
    that tells the helper to stop by itself 3 s earlier with the step it was at — the red then names the step."""
    wait = timeout * max(1.0, slow())
    return {"timeout": wait, "env": {**os.environ, "HUB_TEST_CDP_RUN_MS": str(int((wait - 3) * 1000))}}


def until(pred, timeout=20.0, step=0.05, clock=None, sleep=None):
    """Call pred until it gives something true; returns that value, or the last false one once the fuse burns out.
    The clock and sleep are looked up at the call: a test that patches time.sleep still reaches this wait."""
    clock, sleep = clock or time.monotonic, sleep or time.sleep
    end = clock() + seconds(timeout)
    while True:
        got = pred()
        if got or clock() >= end:
            return got
        sleep(step)
