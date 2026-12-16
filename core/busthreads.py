"""The rules of a core that says so in core.started (`bus_led_reply`) for the threads of the hub bus: a session's words
go in a thread another session leads when it names it — that one stays the leader, keeps the contact's answers and is
told who wrote in its thread. The gates every thread keeps (whose it is, alive, with room) are core/busstate.py's
(`_thread_why`, auto_thread_ok); this module only widens them for a core of these rules. An earlier core's journal, and
one of a core rolled back to, folds by its rules (led_reply is false there).
"""
from core.coretext import T

THREAD_JOINED = T("core.busstate.thread_joined",
                  "{session} wrote to {name} in your thread {thread} ({what}); you still lead it — {name}'s answers in "
                  "it come to you.")
THREAD_JOINED_SHOW = T("core.busstate.thread_joined_show", "its words: hub show {id}")


def led_reply(st):
    """The rules of a core that says so in core.started (bus_led_reply): a session's words go in a thread another
    session leads when it names it (that one stays the leader and is told). An earlier core's journal, and one of a
    core rolled back to, folds by its rules: such a thread refused."""
    return bool(st.get("bus_led_reply"))


def named_thread_ok(st, thread, contact, session, now):
    """May a session's words go in a thread it names: the gate of `--thread` (auto_thread_ok), and by the rules of
    led_reply also a thread another session leads — alive, with room, not the owner's own."""
    from core import busstate
    why = busstate._thread_why(st.get("bus") or {}, thread, contact, session, now)
    return why is None or bool(session) and why != "closed" and led_reply(st)


def seal_thread_ok(st, o, now):
    """At sealing, does the thread kept for an outgoing message still take it (else a new thread): the core's own
    choice — while the answer would still come back to the session; a thread the session named (`thread_named`) — while
    it takes its words (named_thread_ok)."""
    from core import busstate
    bus, session = st.get("bus") or {}, busstate.whose(o)
    if busstate.auto_thread_ok(bus, o.get("thread"), o["contact"], session, now):
        return True
    return bool(o.get("thread_named")) and named_thread_ok(st, o.get("thread"), o["contact"], session, now)


def kept(st, keys, contact, session, now):
    """The thread the core kept on these requests of a session (one for all of them), if it still takes the words:
    (thread, True, named) — named: by the rules of led_reply, a thread the session named (`--thread`) that another
    session leads; (None, False, False) — none."""
    from core import busstate, liaison
    reqs = [(st["bus"]["requests"].get(k) or {}) for k in keys]
    threads = {r.get("thread") for r in reqs}
    if len(threads) != 1 or None in threads:
        return None, False, False
    (thread,) = threads
    if busstate.auto_thread_ok(st["bus"], thread, contact, session, now):
        return thread, True, False
    if session not in (None, liaison.NAME, "owner") and all(r.get("named") for r in reqs) \
            and named_thread_ok(st, thread, contact, session, now):
        return thread, True, True
    return None, False, False


def set_chain(st, th, o):
    """The chain of a thread `th` after the words of an outgoing message `o` in it (busstate.THREAD_KEYS): a session's
    request: the answers that follow are to the latest one, and go to the source — its chain, if the request is the
    source's; another session's request, or one not on the owner's word, leaves none. The liaison's own words (a
    clarification in the thread) and a decline notice change nothing; a thread with no source has no chain. By the rules
    of led_reply another session's words in a thread a session leads leave the leader's chain: the contact's answers
    still go to the leader, and answer its request."""
    from core import busstate
    who = busstate.whose(o)
    if who is None or o.get("decline") or who != th["source"] and led_reply(st):
        return
    for k in busstate.THREAD_KEYS:
        th.pop(k, None)
    if who == th["source"]:
        th.update({k: o[k] for k in busstate.THREAD_KEYS if o.get(k)})


def joined(st, ev, th, o, thread):
    """Another session's words went in a thread a session leads (named_thread_ok; by the rules of led_reply, not a
    decline notice, not a card's own thread to a deputy): the leader keeps the thread and its answers, and is told who
    wrote in it and what — by reference to the words when they are a message of this hub, else their start; a note that
    rides with its next message, no turn of its own."""
    from core import busstate, reducer
    leader, writer = th.get("source"), busstate.whose(o)
    if not writer or not led_reply(st) or o.get("decline") or th.get("route") or leader in (None, writer) \
            or leader not in (st.get("sessions") or {}):
        return
    what = THREAD_JOINED_SHOW.format(id=o["basis"]) if o.get("basis") in (st.get("messages") or {}) \
        else f"«{busstate.head_of(o.get('text'))}»"
    reducer.new_message(st, f"m{ev['seq']}", leader, THREAD_JOINED.format(session=writer, name=o["contact"],
                                                                          thread=thread, what=what),
                        ev["ts"], origin=reducer.forms.ORIGIN_CORE, fyi=True)
