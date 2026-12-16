"""The rules of a core that says so in core.started (`bus_led_reply`) for the threads of the hub bus: a session's words
go in a thread another session leads when it names it — that one stays the leader, keeps the contact's answers and is
told who wrote in its thread; and the core does not choose a session's older thread by itself while the contact's
later words came in another: it refuses and names both (unclear_thread). The gates every thread keeps (whose it is,
alive, with room) are core/busstate.py's (`_thread_why`, auto_thread_ok); this module only widens them for a core of
these rules. An earlier core's journal, and one of a core rolled back to, folds by its rules (led_reply is false
there).
"""
from core import forms
from core.coretext import T

THREAD_UNCLEAR = T("core.busstate.thread_unclear",
                   "thread_unclear: {name}'s latest words came in the thread {fresh} ({leader}), not in {old}, the "
                   "latest thread their words came to you in — the core does not guess which one you answer: name it, "
                   "hub send liaison --to {name} --thread {fresh} \"…\" (your words go there) or --thread {old}")
THREAD_LED_BY = T("core.busstate.thread_led_by", "{session} leads it, and its answers keep going to {session}")
THREAD_NOBODY = T("core.busstate.thread_nobody", "nobody leads it yet")
THREAD_JOINED = T("core.busstate.thread_joined",
                  "{session} wrote to {name} in your thread {thread} ({what}); you still lead it — {name}'s answers in "
                  "it come to you.")
THREAD_JOINED_SHOW = T("core.busstate.thread_joined_show", "its words: hub show {id}")


def led_reply(st):
    """The rules of a core that says so in core.started (bus_led_reply): a session's words go in a thread another
    session leads when it names it (that one stays the leader and is told), and the core does not choose an older
    thread by itself while the contact's later words are in another (unclear_thread). An earlier core's journal, and
    one of a core rolled back to, folds by its rules: such a thread refused, the older one taken."""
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


def _arrived(k, x):
    """(arrival time, seq) of an incoming item (bN carries the seq): equal times keep the order."""
    return x.get("ts") or 0, int(k[1:]) if k[1:].isdigit() else 0


def latest_to(bus, contact, session):
    """(handed over, seq, thread, arrived) of the latest words of that hub passed to the session, by the time they were
    handed over, then by arrival; None — none."""
    got = [(x.get("done") or x.get("ts") or 0, _arrived(k, x)[1], x["thread"], _arrived(k, x))
           for k, x in (bus.get("inbox") or {}).items() if x.get("contact") == contact and x.get("thread")
           and session in (x.get("passed_to") or [])]
    return max(got, default=None)


def later_elsewhere(bus, contact, session, now, last):
    """The thread of that hub's words that came after the latest ones passed to the session (`last`, latest_to), in
    another thread the session could name (alive, with room, not the owner's own); None — none."""
    from core import busstate
    later = [(_arrived(k, x), x["thread"]) for k, x in (bus.get("inbox") or {}).items()
             if x.get("contact") == contact and x.get("thread") not in (None, last[2]) and _arrived(k, x) > last[3]
             and busstate._thread_why(bus, x["thread"], contact, session, now) != "closed"]
    return max(later)[1] if later else None


def unclear_thread(st, session, contact, now):
    """Which thread a session's words to that hub answer is unclear (the rules of led_reply): its turn is not on that
    hub's words of one thread it may take, and the latest thread their words came to it in is not the one of their
    later words — those came in another live thread (another session leads it, or nobody yet). -> (that thread, the
    latest one passed to the session), None — the core's choice (busstate.reply_thread) is clear. The owner's week: the
    answer of one session went in its own thread of another matter, days old, while the words it answered had come in
    the thread another session led."""
    from core import busstate
    bus = st.get("bus") or {}
    if not led_reply(st) or not session:
        return None
    turn = busstate._turn_threads(st, session).get(contact) or set()
    if len(turn) == 1 and busstate._free(bus, next(iter(turn)), contact, session, now):
        return None
    last = latest_to(bus, contact, session)
    if not last or not busstate._free(bus, last[2], contact, session, now):
        return None   # a new thread, as before — not an older one
    fresh = later_elsewhere(bus, contact, session, now, last)
    return (fresh, last[2]) if fresh else None


def unclear_refusal(st, session, contact, now):
    """The refusal of a session's words without `--thread` when the thread is unclear (unclear_thread): it names the
    thread of that hub's later words, who leads it, and how to name a thread; None — the core chooses."""
    got = unclear_thread(st, session, contact, now)
    if not got:
        return None
    fresh, old = got
    leader = ((st.get("bus") or {}).get("threads") or {}).get(fresh, {}).get("source")
    who = THREAD_LED_BY.format(session=leader) if leader else THREAD_NOBODY
    return forms.Why(THREAD_UNCLEAR.format(name=contact, fresh=fresh, leader=who, old=old), "thread_unclear")


def words_refusal(st, data, thread, contact, sender, now):
    """The refusal of a session's words to that hub (`hub send liaison --to`, straight or through the liaison) for the
    thread they would go in: a thread it names — busstate.thread_refusal, by the rules of led_reply a thread another
    session leads takes them; no thread named, or one that gives way to the core's choice (busstate.thread_dropped) —
    the one the core keeps for the words must be clear (unclear_refusal): for a session's words written in its turn,
    not a schedule script's on its behalf (no turn to answer from — a new thread, not a refusal). None — they go."""
    from core import busstate, liaison
    bus = st.get("bus") or {}
    if thread is not None:
        why = busstate.thread_refusal(bus, thread, contact, sender, now, led=led_reply(st))
        if why or not busstate.thread_dropped(bus, thread, contact, sender, now):
            return why
    if data.get("channel") == "session" and sender != liaison.NAME and not data.get("schedule_job"):
        return unclear_refusal(st, sender, contact, now)
    return None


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
