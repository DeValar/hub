"""Resolve a session's --about before accepting its letter and keep the reply on that task."""
import re
import sys

from core import executors, i18n, machines
from core.coretext import T
from core.tools import Rejected

SEND_ABOUT = T("core.reducer.send_about",
               "That number does not match a task you can continue with {name}. Try hub send {name} --about <{ids}> \"<text>\"")

WAKE_BUSY = T("core.reducer.wake_busy",
              "{name} is in a turn or waits at a form now, and that task is closed: it goes back to work only once {name} "
              "is free (hub show {name}). After that: hub session wake {name} --about <{ids}> \"<what>\" — its result "
              "comes to you. A plain hub send {name} is read, but its result may not reach you")
GONE = ("removed", "closed", "failed")
OPEN = ("working", "waiting-owner")


def started(st, version):
    """A rollback can leave newer fields in a snapshot, but updates started_seq on every start."""
    if isinstance(version, int) and version >= 2:
        st["task_about"] = {"version": version, "start": st["started_seq"]}
    else:
        st.pop("task_about", None)


def _enabled(st):
    rule = st.get("task_about") or {}
    return rule.get("version", 0) >= 2 and rule["start"] == st.get("started_seq")


def _mine(task, name, sender):
    """The raiser set the task (including --for mN) or receives its reports."""
    return task and task["session"] == name and sender in (task.get("for_session"), task.get("by"))


def _matches(task, about):
    return bool(about) and about in (task["id"], task.get("message"), task.get("for"))


def _find(st, name, about, sender):
    """One owner message can name several tasks. Prefer the addressee's own for a checked send.
    Keep the first match for forwarding via the parent, wakes and old journals."""
    if not name or not about:
        return None
    first = None
    for d in st["delegations"].values():
        if d["state"] == "done" or not _matches(d, about):
            continue
        if not sender or _mine(d, name, sender) or about == d["id"]:
            return d
        first = first or d
    return first


def _refuse(st, name, sender, about):
    from core import delegations, reducer
    # the tasks a wake is offered for are closed ones, and in a turn the core refuses to reopen one (reducer._received):
    # say when the wake works, or the two refusals send the raiser round in a circle
    free = st["sessions"][name]["state"] in ("idle", "starting", *machines.SLEEP)
    offer = reducer.WAKE_REWORK if free else WAKE_BUSY
    rework = reducer.reworkable(st, name, sender)
    for did in reversed(rework):   # the latest if several closed tasks share one owner's message
        if _matches(st["delegations"][did], about):
            raise Rejected(offer.format(name=name, ids=did))
    mine = sorted((d for d in st["delegations"].values() if d["state"] != "done" and _mine(d, name, sender)),
                  key=delegations.born)
    if mine:
        raise Rejected(SEND_ABOUT.format(name=name, ids="|".join(d["id"] for d in mine[-3:])))
    raise Rejected(offer.format(name=name, ids="|".join(rework[-3:])) if rework
                   else reducer.WAKE_NO_TASK.format(name=name))


def _wakeable(st, name, me):
    """The tasks of session name that a wake by me (a session; None — the owner) can name with --about, as the core takes
    them (_wake_task): (my own, anyone else's), the latest last; the others only for the owner and the hub."""
    from core import delegations, reducer
    mine = set(reducer.reworkable(st, name, me))
    tasks = sorted((d for d in st["delegations"].values() if d["session"] == name), key=delegations.born)
    own = [d for d in tasks if d["id"] in mine or d["state"] in OPEN and _mine(d, name, me)]
    if me and (st["sessions"].get(me) or {}).get("kind") != "hub":
        return own, []
    return own, [d for d in tasks if d not in own and _returns(st, d)]


def _returns(st, d):
    """The owner or the hub can wake for this task of another raiser: an open one, or a closed one while that raiser is
    there. Not one handed in and not closed: the core ties such a turn to the task only for its raiser
    (delegations._followup), the result would reach nobody."""
    from core import reducer
    raiser = st["sessions"].get(d.get("for_session") or "") or {}
    return d["state"] in OPEN or reducer._reopens(d) and raiser.get("state") not in GONE


def wake_ref(state, to, words, me):
    """`hub session wake <to> --about <words>`: (the task, the words after its number, the line that says which task a
    message number named, or None). dN goes as it is, the core checks it. The core's wake knows only dN, so mN is
    looked up here; anything else ends the command: left in the text, it woke the session without the task, and the
    turn's result reached nobody. state: a function, the journal is read only when it is needed."""
    ref = words[0] if words else ""
    if re.fullmatch(r"d\d+", ref):
        return ref, words[1:], None
    st = state()
    name = _woken(st, to)
    own, others = _wakeable(st, name, me)
    named = [d for d in own if _matches(d, ref)] or [d for d in others if _matches(d, ref)]
    if not named:
        raise SystemExit(_no_such(st, name, me, ref[:40], own or others))
    # an open or handed-in one first, as for hub send (_find): a closed one goes back to work only when it is meant
    did = ([d for d in named if d["state"] != "done"] or named)[-1]["id"]
    return did, words[1:], i18n.t("cli.session.wake_about_found", name=name, ref=ref, task=did)


def _woken(st, to):
    from core import identity
    if (st["sessions"].get(to) or {}).get("state") == "removed":   # resolve would give whoever raised it
        raise SystemExit(i18n.t("cli.send.to_removed", name=to))
    return identity.resolve(st, to) or sys.exit(identity.unknown(st, to))


def _no_such(st, name, me, ref, tasks):
    """--about of a wake names no task: what to run instead."""
    from core import coretext, reducer
    if tasks:
        return i18n.t("cli.session.wake_about_which", name=name, ref=ref, ids="|".join(d["id"] for d in tasks[-3:]))
    if me and st["sessions"][name].get("role") == "executor":
        return coretext.human(reducer.WAKE_NO_TASK.format(name=name))
    return i18n.t("cli.session.wake_about_none", name=name, ref=ref)


def _address(st, task, name):
    """An addition sent via the parent follows the task to its live executor."""
    holder = st["sessions"].get(task["session"]) or {}
    if task["session"] != name and holder.get("raised_by") == name \
            and holder.get("state") not in ("removed", "closed", "failed") and not executors.dormant(holder):
        return task["session"]
    return name


def route(st, data, name, origin):
    """Return the final address, origin and message fields. Only a raiser's numbered send gets
    checked_about. A wake has already taken its own path through the wake checks and _wake_task."""
    sender = data.get("sender") if "about" in data and data.get("channel") == "session" \
        and not data.get("wake") and _enabled(st) else None
    about = str(data.get("about") or "").strip()
    task = _find(st, name, about, sender)
    fields = {}
    if task:
        fields["about"] = task["id"]
        name = _address(st, task, name)
        origin += f", an addition to task {task['id']}"
    target = st["sessions"].get(name) or {}
    if sender and target.get("role") == "executor" and target.get("raised_by") == sender:
        if not _mine(task, name, sender):
            _refuse(st, name, sender, about)
        fields["checked_about"] = True
    return name, origin, fields


def answers(st, read, asked):
    """Check each letter before taking the first answer from its sender. A plain answer
    can ride with a letter about another task, even from the same sender."""
    from core import delegations
    for msg in read:
        who = delegations._letter_from(msg)
        if who not in asked:
            continue
        if msg.get("checked_about") and _enabled(st) and asked[who]["task"] != msg["about"]:
            continue
        yield who


def _direct(st, sess):
    waits = sess.get("answer_to")
    if waits and waits[0].get("closed_about") and _enabled(st):
        return waits[0]


def _keep_turn(st, sess, msg):
    """A plain insertion can bring back work set aside in service_held. Keep it
    for the next turn if this one already owes a direct reply."""
    if _direct(st, sess) and not any(msg.get(k) for k in ("delegation", "for_delegation", "task")):
        _attach(sess, None)
        return True
    return bool(sess.get("delegation"))


def followup(st, sess, msg, fresh, default):
    """A named letter can start a turn on a working task, even without a hold or with a
    question still open. An insertion into an ongoing task stays with that turn."""
    if not fresh and _keep_turn(st, sess, msg):
        return
    if not msg.get("checked_about") or not _enabled(st):
        if not sess.get("delegation"):
            default(st, sess, msg)
        return
    d = st["delegations"].get(msg["about"])
    if not _mine(d, sess["name"], msg.get("sender")) or d["created"] > msg["created"]:
        return
    if d["state"] == "done":
        # The send was accepted before the task closed. The default could pick another
        # task. Answer the sender once, even without hub waiting, only on this letter's turn.
        if fresh and msg["sender"] == sess.get("raised_by"):
            _attach(sess, None)
            sess["answer_to"] = [{"to": msg["sender"], "msg": msg["id"], "closed_about": True}]
        return
    if sess.get("delegation") == d["id"] and not sess.get("also_tasks"):
        return   # already on this task, do not pin it to the next unmarked turn
    _attach(sess, d["id"])


def _attach(sess, task):
    # After an empty result, keep any other work for the next turn. Pinning this
    # reply in last_task would take the following unmarked turn away from it too.
    held = sess.pop("service_held", [])
    if isinstance(held, str):
        held = [held]   # older snapshots held one ID
    carried = [*held, sess.pop("delegation", None), *sess.pop("also_tasks", [])]
    pending = [did for did in dict.fromkeys(carried) if did and did != task]
    if pending:
        sess["service_held"] = pending
    sess["last_task"] = None if pending else task
    if task:
        sess["delegation"] = task


def relay_targets(st, sess, data, default):
    """A letter whose task closed gets a direct reply, even for a short report or a hub sender."""
    from core import delegations
    target = _direct(st, sess)
    if not target:
        return default(st, sess, data)
    sender = target["to"]
    up = st["sessions"].get(sender)
    text = (data.get("text") or "").strip()
    if not text or delegations.got_result(sess, sender, text) or sender != sess.get("raised_by"):
        return []
    if not up or up["state"] in ("removed", "closed", "failed") or executors.dormant(up):
        return []   # new_message would redirect a sleeping executor's mail to its own raiser
    return [target]
