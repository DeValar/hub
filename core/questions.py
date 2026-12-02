"""Cards by number (state "questions"): a card's number (qN) in any session's text is shown as the card's title with a
link that opens its session at the card — on the page and in Telegram — while the card is open and for
question_links_days after it was answered or closed; an older or unknown number stays text. Off by default
(question_links_days 0): the core keeps no registry and a number stays text everywhere.

qN -> {session, title, state: open | answered | closed, answer (answered only), asked_ts, closed_ts (not open)}.
The reducer adds a card where it opens one (asked) and, after every event, notices the open cards that left their
session (settle): answered when the event answered it (the form's answers or the owner's words), closed otherwise
(withdrawn, dismissed, the session stopped). A card gone stale (owner.ASK_TTL) closes at the moment it went stale, and
a closed one is dropped after the kept days — both by the events' time, not the clock, so a replay gives the same
registry. "questions_open" lists the open numbers: settle looks only at them; "questions_late" lists the stale-closed
ones that are still in their session, so an answer that comes after the age limit makes the card answered. The sweep also adds the open cards of the
sessions that the registry does not know yet (asked before the setting was turned on, or before this version)."""
from core import owner

MAX_DAYS = 365      # hub.json question_links_days (core/catalog.py): 0 is off, 1..MAX_DAYS the kept days;
                    # owner.settings -> owner.question_days
TITLE_MAX = 80      # the title is a link's text
ANSWER_MAX = 300
SWEEP_EVERY = 60    # seconds of event time between two sweeps


def days_of(value):
    """hub.json question_links_days -> whole days, 0..MAX_DAYS; anything else is 0 (off)."""
    return value if type(value) is int and 0 <= value <= MAX_DAYS else 0


def on(st):
    return bool(st["owner"].get("question_days"))


def configure(st, days):
    """The setting arrived: off drops the registry, on makes the next sweep look at the cards that are open already."""
    if not days:
        st["owner"].pop("question_days", None)
        for key in ("questions", "questions_open", "questions_late", "questions_swept"):
            st.pop(key, None)
        return
    if days != st["owner"].get("question_days"):
        st["questions_swept"] = 0
    st["owner"]["question_days"] = days


def title(ask):
    """The first question's header, else the first line of the question."""
    qs = (ask.get("input") or {}).get("questions")
    first = qs[0] if isinstance(qs, list) and qs and isinstance(qs[0], dict) else {}
    head = str(first.get("header") or "").strip() or str(first.get("question") or "").strip().split("\n")[0].strip()
    return head[:TITLE_MAX]


def asked(st, ev, sess, ask):
    if on(st):
        _add(st, sess["name"], ask, ev["ts"])


def _add(st, name, ask, ts):
    st.setdefault("questions", {})[ask["id"]] = {"session": name, "title": title(ask), "state": "open", "asked_ts": ts}
    st.setdefault("questions_open", []).append(ask["id"])


def settle(st, ev):
    """After an event: the open cards that left their session are answered or closed; then the sweep."""
    if not on(st):
        return
    for qid in list(st.get("questions_open") or []):
        q = st["questions"].get(qid)
        sess = st["sessions"].get(q["session"]) if q else None
        if q is None or sess is None or not any(a.get("id") == qid for a in sess.get("asks") or []):
            _close(st, ev, qid, q, sess)
    for qid in list(st.get("questions_late") or []):
        q = st["questions"].get(qid)
        sess = st["sessions"].get(q["session"]) if q else None
        if q is None or sess is None or not any(a.get("id") == qid for a in sess.get("asks") or []):
            _late(st, ev, qid, q, sess)
    if ev["ts"] - st.get("questions_swept", 0) >= SWEEP_EVERY:
        st["questions_swept"] = ev["ts"]
        sweep(st, ev["ts"])


def _close(st, ev, qid, q, sess):
    st["questions_open"].remove(qid)
    if q is None:
        return
    q["closed_ts"] = ev["ts"]
    answer = _answer(st, ev, qid, sess)
    if answer is None:
        q["state"] = "closed"
    else:
        q["state"], q["answer"] = "answered", answer[:ANSWER_MAX]


def _late(st, ev, qid, q, sess):
    """A card that closed by age left its session now: if this event answered it, the card is answered after all."""
    st["questions_late"].remove(qid)
    if q is None:
        return
    answer = _answer(st, ev, qid, sess)
    if answer is not None:
        q["state"], q["answer"], q["closed_ts"] = "answered", answer[:ANSWER_MAX], ev["ts"]


def _answer(st, ev, qid, sess):
    """What this event answered the card with: the form's chosen options, or the owner's words; None — not answered."""
    data = ev.get("data") or {}
    rec = next((r for r in (sess or {}).get("answered") or [] if r.get("id") == qid and r.get("seq") == ev["seq"]), None)
    if rec is not None:
        answers = data.get("answers") if isinstance(data.get("answers"), dict) else {}
        said = "; ".join(" ".join(str(v).split()) for v in answers.values() if str(v).strip())
        return said if rec["how"] == "answered" and said else None
    msg = next((m for m in st["messages"].values() if m.get("answers_question") == qid), None)
    if msg is not None:
        return " ".join(str(msg.get("answer_body") or data.get("text") or "").split())
    return None


def sweep(st, ts):
    """An open card the registry does not know is added; a card gone stale closes when it went stale; a closed one is
    dropped after the kept days."""
    known = st.setdefault("questions", {})
    for name, sess in st["sessions"].items():
        for ask in sess.get("asks") or []:
            if ask["id"] not in known and not _stale(ask, ts):
                _add(st, name, ask, ask["since"])
    for qid in list(st.get("questions_open") or []):
        q = st["questions"].get(qid)
        sess = st["sessions"].get(q["session"]) if q else None
        ask = next((a for a in (sess or {}).get("asks") or [] if a.get("id") == qid), None)
        if ask is not None and _stale(ask, ts):
            st["questions_open"].remove(qid)
            st.setdefault("questions_late", []).append(qid)   # still in its session: a late answer is noticed
            q["state"], q["closed_ts"] = "closed", owner.ask_since(ask) + owner.ASK_TTL
    keep = st["owner"]["question_days"] * 24 * 3600
    for qid in [k for k, q in st["questions"].items() if q["state"] != "open" and q["closed_ts"] < ts - keep]:
        del st["questions"][qid]
        if qid in st.get("questions_late", ()):
            st["questions_late"].remove(qid)


def _stale(ask, ts):
    return not owner.waits_return(ask) and ts - owner.ask_since(ask) >= owner.ASK_TTL


def closed(st, qid, now):
    """How card qid stands at now, for a session that named it in a result (reducer._stale_tail): (how, by, ts, asker) —
    how is answered | dismissed | withdrawn | expired | closed, by who answered (the owner, a deputy, the hub; None when
    not known), ts when it closed, asker the session whose card it is. None — the card is open, or the core does not
    know the number: a card is never called closed by a guess. The sessions' own records (asks, the last closed in
    answered) hold it whether the registry is on or off, read as `hub show qN` reads them (views.card_state); the
    registry, when on, knows the older ones."""
    stale = None
    for name, sess in st["sessions"].items():
        for ask in sess.get("asks") or ():
            if ask.get("id") == qid:
                if sess.get("state") == "removed":   # the session is gone, its card with it
                    return "closed", None, sess.get("since") or now, name
                if not _stale(ask, now):
                    return None
                stale = owner.ask_since(ask) + owner.ASK_TTL, name
        for rec in sess.get("answered") or ():
            if rec.get("id") == qid:
                if rec.get("how") == "withdrawn" and rec.get("deputy"):   # closed on a deputy's answer
                    return "answered", rec["deputy"], rec.get("ts") or now, name
                return rec.get("how") or "closed", rec.get("by"), rec.get("ts") or now, name
    if stale is not None:   # still among its session's cards: expired, the registry says only "closed"
        return "expired", None, *stale
    q = (st.get("questions") or {}).get(qid)
    if q and q.get("state") in ("answered", "closed"):
        return q["state"], None, q.get("closed_ts") or now, q.get("session")
    return None


def view(st):
    """The registry for the page: qN -> [session, title, state, answer]."""
    return {k: [q["session"], q["title"], q["state"], q.get("answer") or ""] for k, q in (st.get("questions") or {}).items()}
