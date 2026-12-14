"""Delegations: the DELEGATION machine in core/machines.py.

The hub hands out a task with `delegation.created` (session, for=owner's message, context). The core builds the text
itself from a template: the owner's words verbatim, the context, the contract. The executor's turn result for this
task is the answer to the owner's message, and `REPLIED` for the hub; a turn with an error or a crashed session is
`STOPPED`; 90 minutes without a result is `TIMEOUT` (once). "Done" only by an explicit `delegation.done`.
"""
import re

from core import askexpired, busstate, chain, coretext, forms, langdata, liaison, minihub, owner, specmode
from core.coretext import T
from core.guards import checker
from core.machines import DELEGATION, ENDED, decide
from core import tools
from core.tools import Rejected

HANDED_IN = ("replied", "done", "archived")   # task states of one whose executor reported (or the task is closed)
TIMEOUT_SECONDS = 90 * 60
# Ladder for a stuck task (delegations.stuck): the executor is free but there is no result: a reminder after 10 min
# of idleness, a second one 20 min later, and 30 min after that one fact to the hub (TIMEOUT; at 60 min of idleness,
# earlier than the 90-minute one). Counted from the end of the last turn or reminder: a busy session gets nothing.
# Journal replay 2026-09-30..10-07: 1 reminder per 204 tasks, insurance and not a stream
NUDGES = (10 * 60, 20 * 60, 30 * 60)
# Open after a reply (delegations.quiet; owner decision 2026-10-08: nudge open tasks without hub wait): the executor
# gave an interim reply, the task is not closed, and it is free and waiting for nothing: one reminder 30 min after
# the end of the turn, and 60 min later with no change one fact to the hub (once per task). Replay 09-30..10-07:
# 64 tasks with >=10 min of such silence
OPEN_NUDGE, OPEN_FACT = 30 * 60, 60 * 60
# A result within NUDGE_ANSWER after the reminder is taken as its answer. This is a heuristic on time alone: the result
# does not say what it answers, so a result that merely lands in the window counts too (then the countdown is not
# restarted and the fact to the hub comes on schedule - the safe side); 10 min is the usual time of a short check.
# The answer that goes to the hub (answered_reminder) is the result of the turn that read the reminder; by this
# window only for a reminder from an earlier core.
NUDGE_ANSWER = 10 * 60
# A ceiling on that count: OPEN_STALE after the reply (or the reminder) the step is due even if the executor kept
# working on other things, because its every turn moved "free since" forward and the reminder never came (a journal
# case: a task open for 21.8 h, 54 turns of other work, 5 parkings, 0 reminders). A sleeping executor (asleep,
# parked) is not woken: after OPEN_STALE the hub gets the one fact instead
OPEN_STALE = 2 * 60 * 60
# Reminders (step 0) of one session are spaced: tasks of one session that all reached OPEN_STALE in the same second gave
# it a pile of reminders in a row; the next one is due POKE_GAP after the latest reminder on its other tasks
POKE_GAP = 10 * 60
# A turn from a Claude Code monitor event (Monitor: "three more jobs are green, waiting…") is not forwarded at once:
# hold the last one and send it when events have been quiet for this many seconds, or replace it with a normal
# result (owner decision 2026-10-14: squeeze into one; in 16 min an executor forwarded 9 such lines to the
# assigning session and the hub, each waking both)
MONITOR_HOLD = 5 * 60
# A turn result while the session's own background still runs is interim: Claude Code wakes the session when the
# background ends, and that turn has the result (journal 02.12: "layout ready, waiting for the photos" went REPLIED,
# the lead's quiet "—" then closed its own task, both were woken by hand). A background that never ends (a stand left
# up for a reviewer) releases the held result as the reply after this long: the wait from such a result to the end of
# its background was 3 min at the median and 27 min at p90 (387 such results in one hub's journal)
BG_HOLD = 30 * 60
# A wait started anew counts BG_HOLD again (_bg_hold), but the held lines go out no later than this after the first of
# them: the setter is not left without a word for hours while waits follow one another (the week's fold: up to 4 h)
BG_HOLD_MAX = 2 * BG_HOLD
# The task states whose turn result may be held for its background (_bg_hold): in work, and a handed-in task going on
# (an addition after its first reply: the plan went, the work and its waits came in the continuation; journal 13.12)
BG_HOLDING = ("working", "replied", "stopped")
# ... and those that keep what is held without holding more: at the owner's question the task waits for the answer, then
# goes on in work and its next result carries the held lines (the report is not lost behind a permission card)
BG_KEEP = BG_HOLDING + ("waiting-owner",)
# The held results a reply carries at most (_held_lines): the first and the latest; the middle gives way to one "[…]"
# line (each is in the task's record as an interim result): a session that waited fifteen times in a row is one
# message, not fifteen "waiting…" paragraphs
HELD_LINES = 10
HELD_MORE = "[…]"
# Archive (core.archived, spec deleg-archive): a handed-in task of a removed executor after ARCHIVE_AFTER keeps only
# the beginnings of its texts in the record (full context in tasks/<id>.md, full reply in the journal and the
# transcript). 600 is the longest reader of the result (a departed executor's "last result" is last[:600]); 2 days
# is a x3 margin over the latest return of a removed one (hub session revive) over 25 days of journal
ARCHIVE_AFTER = 2 * 86400
CONTEXT_KEEP, REPLY_KEEP = 300, 600
TRIMMED = "the task text in the record is shortened — the full one: hub task show {did}"
NOTHING = "nothing to continue"   # answer to the core's "continue" (cut by a restart or limit) with nothing to continue
# the word earlier cores asked for: sessions of old conversations still answer with it
NOTHING_OLD = langdata.legacy("nothing")


def monitor_turn(head):
    """The turn was started by a monitor event (Claude Code inserted a <task-notification> with "Monitor event"),
    not by the end of a background command."""
    head = (head or "").lstrip()
    return head.startswith("<task-notification>") and "Monitor event" in head
# The second phrase is a live case of 2026-09-30: the session read "the turn result goes to the owner" as "end the
# turn with a report", wrote "now doing slice 1" and stopped. The interim one arrives anyway (continuation of the
# delegation).
# The second to last is "show milestones" (owner 2026-10-06): the session does not open the hub skill rule on an
# ordinary result (eval 0/2 -> 2/2).
# "You propose something visible" is 2026-10-06: a review of a PR that changes a page went to the owner as a question
# without a picture (the card has none).
# The last is "long turns without news" (owner 2026-10-06: "where did you vanish?", "that's awfully long"; eval
# 0/2 -> 2/2).
# The waits after it — 2026-11-30, the audit of how sessions use the core: ~114 h of turns deaf to messages in two weeks
# (`until … sleep` over a session's own background output, CI, a clock), long work through nohup/setsid that died with a
# hub restart or the hand-in (`hub run` 0 calls), an executor polling the neighbour it asked. evals/prompts/waits-rule.json
# The found objects last — 2026-11-30 (owner decision q2879509): executors handed in a search as "45 links are in the
# file" and the lead had nothing to pass on; the rule itself, with the lead's side, is a part of the sessions' addendum (hosts/streamjson
# FOUND). evals/prompts/found-rule.json
ASKS = "business decisions — to the owner as options (AskUserQuestion), wait for the answer"
CONTRACT = ("Do the technical steps yourself; business decisions — to the owner as options (AskUserQuestion), wait for the "
            "answer; report what was done. An interim report is not the end of the turn: keep working in this same turn, "
            "end it when the task is done or what is left hangs only on an answer (the owner's, a session's, a person's). "
            "A question or a wait holds only the part it decides: everything that does not depend on the answer is done "
            "first, in this same turn (or handed to executors); the result says what is done and what waits for whom. "
            "Made something visible (a page, a UI) — show "
            "it: a link and a screenshot or a video through `hub send-file`. Proposing something visible (a PR, a mockup, "
            "a UI option) — before the question form, send a \"this is how it will look\" snapshot (`hub shot` → `hub "
            "send-file`): a card has no picture. Something long (a full test run, Docker, a build — longer than ~5 min) — "
            "first a quick check of the main thing (one test, curl, a snapshot), the full run in the background "
            "(run_in_background), and end the turn with the line \"started X, will write the result\" (~N min only if it is "
            "known: the same run before, a measured pace; no measure — no number): the owner "
            "sees a long turn without news as a disappearance. Your background run tells you itself when it ends — do "
            "not poll its output in a loop. Work that ends by itself and runs over 2 h or must outlive a hub restart — "
            "`hub run --until 6h '<command>'` (the result comes as a message; not for a server — that is "
            "run_in_background), not nohup, setsid, systemd-run or crontab; on Codex (it has no run_in_background) also "
            "work over ~5 min, while a shorter command (a test, `hub critic`) runs right in the shell; a time — `hub "
            "schedule add --at`, not ScheduleWakeup. Asked another session — `hub waiting \"<it>\"` and end the turn: "
            "its answer wakes you. A page answers 403 or a bot protection — do not get "
            "around it with search and caches: at once `hub tools request browser:<name>` and read it in the browser; the "
            "same with any missing tool (a service — its MCP). Do not ask the owner what you can find out yourself. "
            "Found what the task asked to find or compare — the objects with their links and facts go into your result "
            "itself, not only into a file.")
# 2026-10-17: an executor began a turn with an English line between steps and ended it so ("I'm waiting for…"); in
# the first message of the turn the line is closer to the reply than the LANGUAGE rule in the system prompt. Turn
# replay (system prompt and messages from the transcript, Opus), first reply: Russian owner answered in English
# 5/12 -> 0/12 (with LANGUAGE below), English owner answered in Russian 0/12 -> 0/12; without the language name
# English slipped into Russian 4/12 — language unknown: no line
LANG_LINE = ("The language of everything you write is {lang}: the turn's result, \"waiting…\", every line between "
             "steps — also when command output, notifications and skills are in another language.")


def short_text(text, n=300):
    return text if len(text) <= n else text[:n] + "…"


RECORD = ("Task {did}: its record is `hub task show` (the owner, the hub and whoever set it read it); context, decisions "
          "and what you did along the way — append there with `hub task note \"<what>\"`.")


BAD_MODEL = T("core.delegations.bad_model", "model — one of {models} or a full claude-… id")
BAD_MODEL_CODEX = T("core.delegations.bad_model_codex",
                    "model — codex/<id>, a model of the hub's Codex (its list: the page's model menu); only where the "
                    "hub runs Claude sessions too (not entirely on Codex) — also one of {models} or a full claude-… id")
BAD_EFFORT = T("core.delegations.bad_effort", "effort — one of {efforts}")


def pinned(data, codex=False):
    """The executor's model and effort for the task (`--model`, `--effort`; owner decision 2026-10-06: model and effort
    go into the core): what is given is checked; an unknown value is refused at once, not an executor without the
    flag."""
    from core.catalog import EFFORTS, MODELS, effort_formed, known_model
    out = {k: str(data[k]) for k in ("model", "effort") if data.get(k)}
    if "model" in out and not known_model(out["model"], codex):
        raise Rejected((BAD_MODEL_CODEX if codex else BAD_MODEL).format(models=", ".join(MODELS)))
    if "effort" in out and not effort_formed(out["effort"]):   # a level of the model's engine (d3193556)
        raise Rejected(BAD_EFFORT.format(efforts=", ".join(EFFORTS)))
    return out


def lang_word(st):
    """The owner's language as a word, for the task's language line (LANG_LINE); None if unknown."""
    from core import i18n, reducer
    code = reducer.known_lang(st)
    return (forms.LANG_WORDS.get(code) or i18n.name(code)) if code else None


def task_text(*args, **kw):
    return task_parts(*args, **kw)[0]


def task_parts(words, mid, context, for_session=None, by=None, did=None, bus=None, lang=None, spec=None):
    """The task message text and where the context starts in it (characters; None without a context): the head and the
    tail around it are the core's frame, see brief_span."""
    # the task number and the recording rule go into every task, not only an executor's (owner 2026-10-04: we agreed
    # everything should be recorded and appended in the task, do sessions do it? no: the task came without a number
    # and without a word about recording)
    rec = RECORD.format(did=did) if did else ""
    line = " " + LANG_LINE.format(lang=lang) if lang else ""
    if for_session and words is None:
        via = "" if by == for_session else " (through the hub)"   # hub task new: the session sets the task itself
        head, tail = f"Task from session {for_session}{via}.", f"The result of this turn goes to {for_session}."
        # a mini-hub executor (bus): the owner's decisions go through whoever raised it, the form is closed to it
        # (core/minihub.py)
        rule = CONTRACT.replace(ASKS, minihub.BUS_ASKS.format(boss=bus)) if bus else CONTRACT
        # spec mode (core/specmode.py): the brief says it first — the task is the spec, not the work
        mode = specmode.EXECUTOR_LINE.format(did=did, path=spec, boss=for_session) if spec else ""
        return _join(head, mode, Brief(context or ""), rec, tail + " " + rule + line)
    if words is not None:
        head = f"Task from the owner (#{mid}). Their words:\n> " + words.replace("\n", "\n> ")
        tail = "The result of this turn goes to the owner as the reply to their message: write it as a reply to them."
    else:
        head, tail = "Task from the hub.", "The result of this turn goes to the hub."
    return _join(head, Brief(context or ""), rec, tail + " " + CONTRACT + line)


class Brief(str):
    """The context among the pieces of a task text: _join tells where it starts."""


def _join(*pieces):
    """The pieces on lines (empty ones dropped) and the offset of the Brief one (None if it is empty)."""
    out, at = [], None
    for x in pieces:
        if x:
            if isinstance(x, Brief):
                at = sum(len(y) + 1 for y in out)
            out.append(str(x))
    return "\n".join(out), at


def lead_ok(lead, context):
    """`lead` of a task (delegation.created): how many leading characters of its context are the setter's own words, the
    rest is the core's frame (the executor's rules, the direction's note). A whole number inside the context."""
    return isinstance(lead, int) and not isinstance(lead, bool) and isinstance(context, str) and 0 < lead <= len(context)


def brief_of(msg):
    """Where the setter's words lie in the task message text — [start, end) in UTF-16 units, as the page counts string
    positions; None when the core did not mark them (a task of an earlier version) or the text no longer holds them.
    The message keeps the span in characters (`brief`, set when the task is typed: the text moves only at its start,
    coretext.prepend moves the span with it)."""
    span, text = coretext.brief_span(msg), msg.get("text")
    if span is None:
        return None
    a, b = span
    units = lambda n: n + sum(ord(c) > 0xFFFF for c in text[:n])
    return [units(a), units(b)]


def move(st, d, event, ev, ctx, first=False, said=None, held=""):
    """A transition by the DELEGATION table and its actions. ctx: new_message, notify. first: the first real result
    after a silent "—", or the answer to the core's "open" reminder (it goes to the hub as a result, not as a
    continuation). said: the turn's own text, when the reply also carries the lines held before it (_with_held): what
    the session gave the setter itself in this turn (`hub send`, got_result) is weighed against it, not against them;
    "" — no turn's text (a release by the timer). held: the lines still held, what goes if it did."""
    to, todo, why = decide(DELEGATION, d["state"], event, checker(st, d))
    if to is None:
        raise Rejected(why)
    if d["state"] != to:
        d["since"] = ev["ts"]
    d["state"] = to
    if to not in BG_KEEP:
        # closed, archived: the held result is stale, a rework must not send it as its reply. A handed-in task keeps
        # it (a released monitor line goes out on its own, the held lines go with the next reply), one broken off too
        # (the report it held still goes, on the timer or with its next result), and one at the owner's question
        d.pop("bg_held", None)
        d.pop("bg_released", None)
    name = d["session"]
    if to in ENDED:
        forget(st["sessions"].get(name), d["id"])   # a closed task waits for no answer (_asked_neighbour)
    for act in todo:
        if act == "task":
            text, at = task_parts(d["words"], d["for"], d["context"], d.get("for_session"), d.get("by"), d["id"],
                                  minihub.boss(st, st["sessions"].get(name)), lang_word(st), spec=specmode.in_brief(d))
            # the setter's words inside the text (`lead` of the task): the page folds the rest, see brief_of
            brief = {"brief": [at, at + d["lead"]]} if at is not None and d.get("lead") else {}
            ctx["new_message"](st, d["message"], name, text,
                               ev["ts"], **brief,
                               origin=forms.from_session(d["by"], forms.is_hub(st, d["by"])) if d.get("by") else "", delegation=d["id"],
                               attachments=d.get("attachments") or [],
                               **({"frm": forms.origin_from("session", d["by"])} if d.get("by") else {}))
        elif act in ("replied", "followup"):
            text = d["reply"] or ""
            own = text if said is None else said
            up, me = st["sessions"].get(d.get("for_session") or "") or {}, st["sessions"].get(name) or {}
            sent = False   # whether the full result was sent to the recipient in this turn
            peer = closes_itself(st, d, me)
            # it wrote to it itself in this turn (`hub send`): the same result is not needed a second time (analysis
            # 2026-10-07: 22 of 101); the lines held before it still go, alone (held: those its own messages did not
            # carry, gave_held). A release with no turn of its own (said "") is no such case: the session's marks of
            # what it sent are of another turn
            told = bool(own.strip()) and bool(d.get("for_session")) and got_result(me, d["for_session"], own)
            if told and held.strip():
                text, told = held, False
            # «—» (passed it on, a check with nothing new) is not a result: it only woke the assigning session with an
            # empty line; the state still moves, and the first real result after it goes out (owner 02.11). The raiser
            # of a mini-hub executor (minihub.boss: the mini-hub, or an executor that ran a subtask) gets no REPLIED for
            # it (_notify_hub): the "—" is how it learns the executor is done
            if d.get("for_session") and not told \
                    and (text.strip() != "—" or minihub.boss(st, me) == d["for_session"]):
                if up.get("kind") == "hub" and minihub.runner(me) and not d.get("onboarded"):
                    from core.executors import ONBOARD   # hub executor: onboarding of the direction (2026-10-04), once
                    text += ONBOARD.format(name=name)
                    d["onboarded"] = True
                if peer:
                    text += "\n\n" + CLOSE_IT.format(id=d["id"])
                ctx["new_message"](st, f"m{ev['seq']}x1", d["for_session"], text, ev["ts"],
                                   origin=forms.from_session(name, forms.is_hub(st, name)) + f", reply to task {d['id']}", task=d["id"],
                                   frm=forms.origin_from("session", name), cause=forms.RESULT)
                sent = True
            # the task's recipient is the hub itself, and we already gave it the full result ("reply to task dN") in
            # this turn: a separate REPLIED "from the core" would duplicate it (2026-10-14). If the result was
            # suppressed (the session wrote to the hub itself), REPLIED stays: it is a signal on the task. For
            # another recipient REPLIED stays for the hub too. A task between two ordinary sessions: the one that set it
            # closes it itself (closes_itself) — no REPLIED, not even as an aside: those would pile up in every next
            # input of the hub with nothing for it to do; the result stays in the task's record. If the executor gave
            # it the result itself in this turn (`hub send`, got_result), the line on closing it goes alone.
            if peer:
                # a "—" after it gave the setter the result itself (`hub send`) still carries the line on closing it:
                # the hub gets no REPLIED here, so without it nobody would close the task (review of PR #31)
                if not sent and (text.strip() != "—" or told):
                    ctx["new_message"](st, f"m{ev['seq']}x1", d["for_session"], CLOSE_IT.format(id=d["id"]), ev["ts"],
                                       origin=forms.ORIGIN_CORE, task=d["id"], cause=forms.RESULT)
                continue
            if sent and up.get("kind") == "hub":
                continue
            # a continuation goes to whoever waits by itself (to sessions as the result above, to the owner into his
            # thread): the hub does not need it (owner 2026-10-16: to "REPLIED (continuation)" the hub answered "—"
            # 24 times out of 24); the hub gets it only when it is the recipient (here the result is suppressed:
            # the session wrote to it itself in this turn)
            if act == "followup" and not first and (d["for"] or up.get("state") not in (None, "removed", "closed", "failed")) \
                    and up.get("kind") != "hub":
                continue
            short = text if len(text) <= 300 else text[:300] + "…"
            target = (TO_OWNER.format(mid=d["for"]) if d["for"] else
                      SESSION_WORD.format(name=d["for_session"]) if d.get("for_session") else TO_HUB)
            more = act == "followup" and not first
            ctx["notify"](ev, (REPLIED_MORE if more else REPLIED).format(id=d["id"], name=name, target=target, short=short),
                          task=d["id"], cause=forms.RESULT)
        elif act == "stopped":
            cut = cut_words(ev)
            ctx["notify"](ev, STOPPED_HUB.format(id=d["id"], name=name, cut=cut), task=d["id"], cause=forms.RESULT)
            up = st["sessions"].get(d.get("for_session") or "") or {}
            if up and up.get("kind") != "hub":   # whoever waits for the result should know there will be none
                from core import executors
                # the session is gone (_session_failed): a message cannot be delivered to a crashed one (like reducer:
                # _received), and does not wake a stopped one: do not suggest "hub send" to it
                how = (HOW_SEND.format(name=name) if event != "_session_failed" else
                       HOW_WAKE.format(name=name, wakers=executors.wakers(st["sessions"].get(name) or {}, up["name"]))
                       if ev.get("type") == "session.stop_requested"
                       or (st["sessions"].get(name) or {}).get("state") == "retired" else
                       HOW_CRASHED.format(name=name, revivers=executors.revivers(
                           st["sessions"].get(name) or {}, up["name"])))
                # task: its turn on this message continues its task (like the reply to the task above)
                ctx["new_message"](st, f"m{ev['seq']}x1", up["name"],
                                   STOPPED_SESSION.format(id=d["id"], name=name, cut=cut, how=how), ev["ts"],
                                   origin=forms.ORIGIN_CORE, task=d["id"], cause=forms.RESULT)
        elif act == "trim":
            if isinstance(d.get("context"), str) and len(d["context"]) > CONTEXT_KEEP:
                # the "Waiting for the owner's yes" line is the yes_note field: nobody needs its stub (open_task
                # removes it whole)
                d["context"] = without_yes_note(d, d["context"])
            for key, n in (("context", CONTEXT_KEEP), ("reply", REPLY_KEEP)):
                if isinstance(d.get(key), str):
                    d[key] = short_text(d[key], n)
            d.pop("held", None)
            d["trimmed"] = True
        elif act == "spec_ready":
            _spec_ready(st, d, ev, ctx)
        elif act == "spec_interim":
            _spec_ready(st, d, ev, ctx, interim=True)
        elif act == "spec_accepted":
            _spec_accepted(st, d, ev, ctx)
        elif act == "spec_dropped":
            _spec_dropped(st, d, ev, ctx)
        elif act == "sleep_executor":
            ctx["sleep"](name, ev)
        elif act == "timeout":
            d["timed_out"] = True
            ctx["notify"](ev, TIMEOUT_HUB.format(id=d["id"], name=name, minutes=TIMEOUT_SECONDS // 60), task=d["id"],
                          cause=forms.REMIND)


def closes_itself(st, d, me):
    """The task is between two ordinary sessions and the one that set it closes it (a week of one hub's journal: the hub
    woke 576 times on REPLIED from one session to another and ended 569 of those turns with "—"): A set it for itself
    (for_session, not the hub), with no owner's word (`for`), A is alive, and A is not the mini-hub its executor reports
    to over the bus (that one has its own rules, _notify_hub)."""
    up = st["sessions"].get(d.get("for_session") or "") or {}
    return bool(up) and up.get("kind") != "hub" and not d.get("for") and up.get("state") not in (None, *minihub.GONE) \
        and minihub.boss(st, me) != up["name"]


# the core's lines on a task to the hub and to whoever set it (core/coretext.py: the owner reads them in his language)
# shown= — the same line as the owner reads it in the hub's feed (core/coretext.py SHOWN): the tag and the task and
# message numbers are for the session; a line a session acts on (STOPPED_SESSION, with its commands) keeps them. The
# targets have a variant too — the same words in English, so that a language with a contracted preposition (French
# "au", Spanish "al", Portuguese "ao") can carry it in the target and drop it from the phrase
TO_OWNER = T("core.delegations.to_owner", "the owner on {mid}", shown="the owner")
TO_HUB = T("core.delegations.to_hub", "the hub", shown="the hub")
SESSION_WORD = T("core.delegations.session_word", "session {name}", shown="session {name}")
REPLIED = T("core.delegations.replied", "REPLIED {id}: {name} replied to {target}: \"{short}\"",
            shown="{name} replied to {target}: \"{short}\"")
CLOSE_IT = T("core.delegations.close_it",
             "Task {id} is yours to close: the result is final — `hub task done {id}`; interim (waiting, still in "
             "work) — leave it open.")
REPLIED_MORE = T("core.delegations.replied_more",
                 "REPLIED {id} (continuation): {name} replied to {target} again: \"{short}\"",
                 shown="{name} replied to {target} again: \"{short}\"")
STOPPED_HUB = T("core.delegations.stopped_hub", "STOPPED {id}: {name} — {cut}, no reply to the owner",
                shown="{name} — {cut}, no reply to the owner")
STOPPED_SESSION = T("core.delegations.stopped_session",
                    "STOPPED {id}: {name} — {cut}, no result on the task. What it got done — hub show {name}; {how}")
HOW_SEND = T("core.delegations.how_send", "continue — hub send {name} \"…\"")
HOW_WAKE = T("core.delegations.how_wake",
             "it fell asleep (stopped, or handed over): wake it — hub session wake {name} {wakers}")
HOW_CRASHED = T("core.delegations.how_crashed",
                "it crashed: the task anew — hub task run <name> … --work normal|risky (bring it back with its "
                "conversation — hub session revive {name} {revivers})")
TIMEOUT_HUB = T("core.delegations.timeout", "TIMEOUT {id}: {name} has worked on the task longer than {minutes} minutes",
                shown="{name} has worked on the task longer than {minutes} minutes")
CUT_ERROR = T("core.delegations.cut_error", "the turn broke off with an error")
CUT_OWNER = T("core.delegations.cut_owner", "stopped by the owner")
CUT_SESSION = T("core.delegations.cut_session", "stopped by session {name}")
CUT_STOPPED = T("core.delegations.cut_stopped", "stopped")


def cut_words(ev):
    """Why the task broke off, in the words of the STOPPED line: a stop (session.stop_requested) says who stopped it —
    the owner stopped it on purpose, that is not an error (2026-10-27: "the turn broke off with an error" after the
    owner's stop)."""
    if ev.get("type") != "session.stop_requested":
        return CUT_ERROR
    data = ev.get("data") or {}
    if tools.from_owner(data):
        return CUT_OWNER
    return CUT_SESSION.format(name=data["sender"]) if data.get("sender") else CUT_STOPPED


# who wrote a line of the task record: the core's phrases — the record is written in the hub's language (daemon task_note)
BY_OWNER = T("core.delegations.by_owner", "owner")
BY_CORE = T("core.delegations.by_core", "core")
BY_HUB = T("core.delegations.by_hub", "hub")
SET = T("core.delegations.set", "task set: {who} → {name}")
SET_WORDS = T("core.delegations.set_words", "task set: {who} → {name} (the owner's words {src})")
CLOSED = T("core.delegations.closed", "task closed ({who})")
RESULT = T("core.delegations.result", "result: ")
INTERIM = T("core.delegations.interim", "interim result (executors are working): ")
INTERIM_BG = T("core.delegations.interim_bg", "interim result (its background is still running): ")
GONE_SESSION = T("core.delegations.gone",
                 "session {name} is gone (it left) — give the task to a live session or a new executor: hub task run "
                 "<name> … --work normal|risky")
DORMANT = T("core.delegations.dormant",
            "{name} is asleep after handing in its task — wake it with the task: hub session wake {name} \"<what to do>\" "
            "(the owner, the hub or whoever raised it), or give the task to a new executor: hub task run <name> … "
            "--work normal|risky")
SELF_TASK = T("core.delegations.self_task", "you do not set a task for yourself — do it yourself")
BUSY_FOR = T("core.delegations.busy_for",
             "{src} already has task {id} at {session} — the clarification goes there: hub send {session} --about {id}")
# its start is forms.YES_NOTE_HEADS (open_task finds the line by it)
YES_NOTE = T("core.delegations.yes_note",
             "Waiting for the owner's yes: {tools}. Do not ask them yourself; when it is connected, the core will write.")
PASSED = T("core.delegations.passed",
           "Task {id}: {name} handed it to {names} (executors); the answer will come after their result and the check.")


def trail(st, did, who, text):
    """A line in the task's record (tasks/<id>.md), written by the daemon (action task_note); the core keeps the task's
    trail, the model only adds to it (owner decision 2026-10-04: everything that is raised must write to task.note,
    so nothing is lost)."""
    if did:
        # a phrase of the core keeps its marks (the record is written in the hub's language); other text on one line
        line = text if getattr(text, "spans", ()) and len(text) <= 700 else " ".join(str(text).split())[:700]
        st.setdefault("_notes", []).append({"delegation": did, "who": who, "text": line})


def created(st, ev, data, ctx):
    from core import identity
    asked = str(data.get("session") or "").strip()
    gone = st["sessions"].get(asked)
    if gone and gone["state"] == "removed":
        # the address of a departed executor leads to whoever raised it, for messages; a task is not needed there
        # (2026-10-04: it went to the hub itself and became "the owner's answer" to its question)
        raise Rejected(GONE_SESSION.format(name=asked))
    from core import executors
    if executors.dormant(gone):  # handed in its task and asleep: a delegation does not wake it, the owner or hub does
        raise Rejected(DORMANT.format(name=asked))
    name = identity.resolve(st, asked)
    if not name or st["sessions"][name]["state"] in ("closed", "failed"):
        raise Rejected("no such session")
    if name == data.get("sender"):
        raise Rejected(SELF_TASK)
    words, src, files, yes_note = None, data.get("for"), [], None
    if src:
        msg = st["messages"].get(src)
        if not msg:
            raise Rejected("no such owner message")
        why = tools.cited_task(msg)
        if why:
            raise Rejected(why)
        # one owner message is one task (spec section 4): a second path of the same request does not breed parallel
        # work; "working" and "waiting for the owner" count as busy; a replied one does not block setting it again
        # (after "can't do it" and the like)
        busy = next((d for d in st["delegations"].values()
                     if d.get("for") == src and d["state"] in specmode.HELD), None)
        if busy:
            raise Rejected(BUSY_FOR.format(src=src, id=busy["id"], session=busy["session"]))
        words, files = msg["text"], list(msg.get("attachments") or [])
    # its own card, or its lead's that it gets the tool from (core/tools.wait_lead)
    waiting = [r["tool"] for r in st["sessions"][name].get("requests") or [] if tools.owner_waits(st, r)]
    if waiting:  # the question is already with the owner: the session does not ask him itself (2026-09-30)
        note = YES_NOTE.format(tools=", ".join(waiting))
        data = {**data, "context": "\n".join(x for x in (data.get("context"), note) if x)}
        yes_note = note   # its own line as a field (core/forms.py): open_task removes it once the tool is connected
    from core.catalog import codex_state
    codex = codex_state(st)
    pin = pinned(data, codex)   # model and effort if the hub gives the task to an executor (hub task new --model/--effort)
    # the kind of work and the limit-saving pair (hub task new --work normal, core/budget.py) go there too
    if data.get("work") in ("normal", "risky"):
        pin["work"] = data["work"]
    if isinstance(data.get("economy"), dict) and pinned(data["economy"], codex):
        pin["economy"] = pinned(data["economy"], codex)
    # the start of the chain (core/chain.py): the owner's words; for an executor `hub task run`, the turn in which it
    # was asked; otherwise the turn of whoever sets it. An executor's subtask (parent) continues its task: the reply
    # to it is the turn of that task; an executor's `hub task run` task is a subtask of the one it was asked for (the
    # asker's turn may already be over)
    sender = data.get("sender") if data.get("channel") == "session" else None
    asked_root, asked_parent = st["sessions"][name].pop("task_root", None), st["sessions"][name].pop("task_parent", None)
    asked_minihub = st["sessions"][name].pop("task_minihub", None) and asked_parent   # a mini-hub subtask
    root = (chain.root(st, src) if src else None) or asked_root or chain.turn_root(st, sender)
    parent = asked_parent or chain.turn_task(st, sender)
    # set in a turn started by a schedule firing (limit saving, core/budget.py), not by a live word of the owner;
    # with the owner's words (--for <message id>) it is live
    sched = st["sessions"][name].pop("task_sched", None) or chain.turn_scheduled(st, sender)
    did = f"d{ev['seq']}"
    d = st["delegations"][did] = {
        "id": did, "session": name, "for": src, "words": words, "context": data.get("context"),
        **({"lead": data["lead"]} if lead_ok(data.get("lead"), data.get("context")) else {}),   # see brief_span
        **({"yes_note": yes_note} if yes_note else {}),   # the "Waiting for yes" line in context
        "for_session": data.get("for_session"),
        **({"card": str(data["card"])} if data.get("card") else {}),   # the card his words answer
        **({"board": dict(data["board"])} if isinstance(data.get("board"), dict) else {}),   # board card (core/board.py)
        "by": data.get("sender"), "message": f"m{ev['seq']}", "state": DELEGATION["initial"], "created": ev["ts"],
        "since": ev["ts"], "deadline": ev["ts"] + TIMEOUT_SECONDS, "timed_out": False, "reply": None,
        "attachments": files,  # the owner's attachments go to the executor along with his words
        "root": root, **({"parent": parent} if parent else {}),
        **({"minihub": True} if asked_minihub else {}),   # raised by a mini-hub: its task waits for it (minihub.waiting_on)
        **({"via_schedule": True} if sched and not src else {}),
        **pin,
    }
    folder = st["sessions"][name].pop("task_spec", None)   # raised with --spec (core/specmode.py)
    if folder:
        d["spec"] = {"path": specmode.rel_path(did if folder is True else folder), "state": "open"}
    move(st, d, "delegation.created", ev, ctx)
    who = d.get("for_session") or (data.get("sender") if data.get("channel") == "session" else BY_OWNER)
    trail(st, did, BY_CORE, (SET_WORDS if src else SET).format(who=who, name=name, src=src))


def continued(st, name, mid, ev, did):
    """A tool was connected for the executor: delegation did (open_task) continues with the core's message mid. Earlier
    ones are already replaced by the new one (2026-09-30: an old one came back "to work" next to a newer one and
    just hung)."""
    d = st["delegations"].get(did)
    if d and decide(DELEGATION, d["state"], "_continued")[0] is not None:
        d["state"], d["since"], d["message"] = "working", ev["ts"], mid
        d["deadline"], d["timed_out"] = ev["ts"] + TIMEOUT_SECONDS, False
        d.pop("nudges", None), d.pop("nudged_at", None)   # a continuation gets a new ladder
        # a continuation of a handed-in task that held lines for its background keeps them: they go out with its next
        # reply (journal 07.12: three lines on an MR, its CI and the deploy were dropped here by a core message)


def on_turn(st, name, marker, head=None, fresh=True, now=None, also=None, ended=()):
    """The executor began a turn with a task: it is the delegation's turn, and its result will be the reply. A turn
    without a label (Claude Code woke the session itself: a background helper finished) continues the delegation,
    only if the session worked on nothing else since (2026-10-01: the result of a background turn on one session's
    message went to another, by an old delegation)."""
    sess = st["sessions"][name]
    _read_reminder(st, sess, marker)
    msg = st["messages"].get(marker or "") or {}
    plain = marker and not forms.is_core(msg) and not any(msg.get(k) for k in ("for_delegation", "task", "delegation"))
    if (fresh or plain) and not sess.get("delegation") and sess.get("service_held"):
        # the tasks a service turn set aside (below) are the session's again: a new turn, or a plain message inserted
        # mid-turn (one naming a task makes the turn that task's, below). Kept aside until then, a late second result
        # of the service turn does not answer them either; an urgent task inserted mid-turn holds the turn, so they
        # wait for the next one, not dropped. One closed or handed in meanwhile is not taken back
        held = sess.pop("service_held")
        held = [did for did in ([held] if isinstance(held, str) else held)   # a single id: the PR's first version
                if (st["delegations"].get(did) or {}).get("session") == name
                and st["delegations"][did]["state"] in ("working", "waiting-owner", "spec")]
        if held:
            sess["delegation"] = held[0]
            rest = [did for did in held[1:] if did not in sess.get("also_tasks", [])]
            if rest:
                sess.setdefault("also_tasks", []).extend(rest)
    if fresh:   # a new turn: askers of an earlier one that ended without a result are not waiting on this one
        sess["sent_in_turn"] = []   # whom the session wrote to in this turn: the core does not forward their result (on_result)
        sess.pop("sent_chars", None)   # and its longest message to each (got_result)
        sess.pop("answer_to", None)   # (a notice inserted mid-turn is the same turn: it forgets neither)
        sess.pop("asked_turn", None)   # whose answers this turn read (_asked_neighbour): a new turn says nothing of them
        sess.pop("bg_also", None)   # tasks whose background ended mid-turn (on_turn) were that turn's
    if marker or fresh:   # a notification inserted mid-turn does not make it a monitor turn (review 2026-10-14)
        sess["monitor_turn"] = not marker and monitor_turn(head)
    if not marker:
        woke = _woke(st, sess, ended)
        d = st["delegations"].get(sess.get("last_task") or "")
        if not woke and d and d["session"] == name and d["state"] in ("replied", "stopped", "spec"):
            sess["delegation"] = d["id"]
        _also_woke(sess, woke, fresh)
        return
    _expect_answer(st, sess, msg, fresh)
    # the riders of the core's batch (reducer._batch) route as the head, so each asker waits for this turn too. Not any
    # line read along (Claude Code glues stdin lines): a letter read with an answer that makes the turn a task's is
    # answered by the task's result (test_followup_once)
    for mid in msg.get("batch") or ():
        m = st["messages"].get(mid) or {}
        if m.get("session") == name and m.get("state") == "delivered" and mid in (also or ()):
            _expect_answer(st, sess, m, fresh)
    if fresh and (sess.get("delegation") or sess.get("also_tasks")) and _service(msg) \
            and all(_service(st["messages"].get(m) or {}) for m in also or () if isinstance(m, str)):
        # a task carried from an earlier turn (it ended with no text) and a turn started by a core note about another
        # session's hand-in ("an executor handed in, record the lessons"): its reply is about the note, not the task's
        # result (journal 13.11: "Already recorded. —" closed the owner's task and went to the hub as REPLIED). The
        # task waits for the next turn, and so does an urgent one carried with it. Not if the turn took other lines
        # too (also): they may be about the task
        sess["service_held"] = [did for did in (sess.pop("delegation", None), *sess.pop("also_tasks", [])) if did]
        return
    cur = st["delegations"].get(sess.get("delegation") or "")
    if msg.get("injected") and msg.get("delegation") and cur and cur["id"] != msg["delegation"] \
            and cur["session"] == name and cur["state"] in ("working", "waiting-owner", "replied", "stopped", "spec"):
        # an urgent task inserted mid-turn of another (`--now`, owner 2026-10-09): the turn stays that one's, the
        # result goes to both
        also = sess.setdefault("also_tasks", [])
        if msg["delegation"] not in also:
            also.append(msg["delegation"])
        return
    if not forms.is_core(msg):  # a core service message ("finish CLAUDE.md") does not change what the session works on
        sess["last_task"] = None
    did = msg.get("for_delegation")   # the owner's answer to a question on a delegation: the turn of that delegation
    if did and cur and cur["id"] != did and cur["state"] in ("working", "waiting-owner", "spec"):
        # the answer was inserted mid-turn of another delegation: the turn stays its (2026-10-04: the analysis
        # result and the next question went to the owner under the message about a migration, since the answer to
        # its question arrived mid-turn); that delegation no longer "waits for the owner": he answered
        other = st["delegations"].get(did) or {}
        if other.get("session") == name and other.get("state") == "waiting-owner":
            other["state"] = decide(DELEGATION, other["state"], "_owner_answered")[0]
        did = None
    if did and (st["delegations"].get(did) or {}).get("session") == name:
        d = st["delegations"][did]
        if d["state"] == "waiting-owner" and forms.is_core(msg) and _asked(sess, d, now, after=msg.get("created")):
            # the core's "continue" after a cut carries the cut turn's task, but the session asked the owner about it
            # after the "continue" was queued (it went on in another turn): no answer of the owner, the turn is not
            # the task's (journal 12.11: the late "continue" took the task back to work and its "nothing to continue"
            # became the task's result). A card the cut turn itself asked does not count: its continuation is the task's
            did = None
        elif d["state"] == "waiting-owner":
            d["state"] = decide(DELEGATION, d["state"], "_owner_answered")[0]
        if did and d["state"] in ("working", "replied", "stopped", "spec"):
            sess["delegation"] = sess["last_task"] = did
    for d in st["delegations"].values():
        # "waits for you" too: the mark could remain from a question on another matter (2026-10-03: a fork's turn did
        # not attach, the result did not become a reply, the delegation stayed "working" forever); a turn by the
        # delegation's label is its turn
        # and the replied one too: the late result of an interrupted turn closed the continuation after "Connected"
        # before its turn began (journal analysis 2026-10-07: the continuation's result was lost)
        if d["message"] == marker and d["session"] == name and d["state"] in ("working", "waiting-owner", "replied",
                                                                               "stopped", "spec"):
            if d["state"] == "waiting-owner":
                d["state"] = decide(DELEGATION, d["state"], "_owner_answered")[0]
            sess["delegation"] = sess["last_task"] = d["id"]
    sub = st["delegations"].get(msg.get("task") or "")
    up = st["delegations"].get((sub or {}).get("parent") or "")
    if not sess.get("delegation") and up and up["session"] == name and sub.get("for_session") == name \
            and up["state"] in ("working", "replied", "stopped"):
        # the reply to a subtask the session set during its own task continues that task (2026-10-08: the executor's
        # result after a subtask reply reached neither the owner nor the hub). Only this turn (delegation): the
        # parent cannot be pinned in last_task, otherwise the next label-less turn about something else would go to
        # its owner (2026-10-14: the result of an unrelated turn went to that task's owner)
        sess["delegation"] = up["id"]
    _asked_neighbour(st, sess, msg, also, now)
    if not sess.get("delegation"):
        _followup(st, sess, msg)
    # Claude Code glued a queued letter after a background's end notice into one turn (hooks/hub_hook.py): the turn is
    # the letter's, and the task of that background gets its result too, as when the notice comes mid-turn
    if ended:
        _also_woke(sess, _woke(st, sess, ended, held=False), fresh=False)


def _also_woke(sess, woke, fresh):
    """The tasks of a turn on the end of their background (_woke): a fresh label-less turn is the first one's; in a
    turn with a task of its own they are also_tasks; in a turn on other work (a neighbour's letter, the owner's words:
    a notice inserted mid-turn, or glued before the letter) they are bg_also: the turn stays its letter's, so whoever
    wrote and waits still gets its result, and each task gets it too (on_result)."""
    for did in woke:
        if fresh and not sess.get("delegation"):
            sess["delegation"] = did
        elif sess.get("delegation"):
            if did != sess["delegation"] and did not in sess.get("also_tasks", []):
                sess.setdefault("also_tasks", []).append(did)
        elif did not in sess.setdefault("bg_also", []):
            sess["bg_also"].append(did)


def job_task(st, sess):
    """The task the running turn's own steps are for: a background job it starts (the reducer marks the job with it)
    and a question it asks a neighbour (`hub send`, _asked_neighbour). The turn's own task, or, in a turn on a letter
    from the setter of a task whose background ended in it (bg_also), that task: its setter writes about it ("main
    moved, rebase"), and what the turn then starts or asks is the task's next step (the week's journal: a full run
    started again, a review asked of a neighbour; their results reached nobody). In a turn on anyone else's letter they
    are that letter's work (a build the neighbour asked for)."""
    if sess.get("delegation"):
        return sess["delegation"]
    wrote = {w["to"] for w in sess.get("answer_to") or []}
    return next((did for did in sess.get("bg_also") or []
                 if (st["delegations"].get(did) or {}).get("for_session") in wrote), None)


def _woke(st, sess, ended, held=True):
    """The tasks a turn on the end of background work is on (on_turn). A task whose result waits for its background
    (_bg_hold): the turn on the end of a wait it held for (ended: notice.ended of this turn), and, in a label-less turn
    (held), a monitor's event while the session worked on nothing else (last_task). And any task whose own job ended
    (the reducer marks a job with the task of the turn that started it; bg_task keeps that mark after the end), while
    the task is the session's and still takes a result: a hold already released (BG_HOLD), a continuation, a spec.
    Either way even if the session answered another message meanwhile (last_task moved on; before, the job's result
    reached nobody). A turn on the end of a job of other work (a neighbour's letter: no mark) is no task's."""
    name = sess["name"]
    woke = [x["id"] for x in st["delegations"].values()
            if x.get("bg_held") and x["session"] == name and x["state"] in BG_HOLDING
            and ((held and sess.get("last_task") == x["id"]) or set(ended or ()) & set(x["bg_held"].get("bg") or ()))]
    marks = {**(sess.get("bg_task") or {}),
             **{tid: b["task"] for tid, b in (sess.get("background") or {}).items() if b.get("task")}}
    for tid in ended or ():
        d = st["delegations"].get(marks.get(tid) or "")
        if d and d["session"] == name and d["state"] in ("working", "replied", "stopped", "spec") and d["id"] not in woke:
            woke.append(d["id"])
    return woke


def _asked_neighbour(st, sess, msg, also=(), now=None):
    """An executor asked a session (`hub send`) during a turn of its task and ended the turn waiting: the turn that
    reads that session's answer continues the task, so its result reaches whoever set it (before, that turn belonged to
    no task and the final report reached nobody). The answer is the first letter from the asked session the executor
    reads: the turn's own line, a line read with it (`also`), an FYI riding with them, or that session's turn result
    the core relayed. One question, one answer: the entry goes with it, and the session's next letter is its own matter
    again, unless the executor says in that turn that it still waits (`hub waiting`, still_waiting: an "accepted, will
    send" is not the answer). An entry dies unanswered after ASK_WINDOW, or with its task (forget): an urgent task set
    meanwhile does not end it, the first one is still open."""
    asked = sess.get("questions")
    if not asked:
        return
    read = [msg, *(st["messages"].get(m) or {} for m in also or () if isinstance(m, str))]
    ids = {m.get("id") for m in read} - {None}
    read += [m for m in st["messages"].values() if m.get("with") in ids and m["session"] == sess["name"]]
    for who in [w for w in asked if now is not None and now - asked[w]["ts"] > ASK_WINDOW]:
        del asked[who]   # unanswered too long
    for who in dict.fromkeys(_letter_from(m) for m in read):   # in the order read, not a set's: replays agree
        if who not in asked:
            continue
        entry = asked.pop(who)
        d = st["delegations"].get(entry["task"])
        if sess.get("role") == "executor" and d and d["state"] in ("working", "replied", "stopped"):
            answer = {"who": who, **entry}
            if not sess.get("delegation"):
                answer["was"] = sess.get("last_task")   # the letter made the turn the task's (asked_back)
                sess["delegation"] = sess["last_task"] = d["id"]
            sess.setdefault("asked_turn", []).append(answer)
    if not asked:
        sess.pop("questions", None)


ASK_WINDOW = 24 * 3600   # an answer later than this after the question is a letter of its own


def forget(sess, did=None):
    """The executor's open questions of task did (all of them, did None) end: the task closed, the executor left."""
    asked = (sess or {}).get("questions") or {}
    for who in [w for w in asked if did is None or asked[w]["task"] == did]:
        del asked[who]
    if not asked and sess:
        sess.pop("questions", None)


def asked_back(st, sess, data):
    """The turn ends; an answer made it the task's (asked_turn), and a session that wrote to the executor in this turn
    waits on it (`hub waiting`, still fresh): the asked neighbour asking back, or anyone else whose plain letter the
    turn took, its line or one inserted mid-turn. Its letter asks something, so the turn answers it, as on main: the
    turn is not the task's when its text answers someone (_turn_answers, the rule relay_targets keeps: a short result,
    or one already sent by `hub send`, answers nobody, and the task keeps the turn). The questions stay open for the
    neighbours' next letters. Decided at the end of the turn, not at its start: a session says it waits after it
    wrote, maybe after the turn began. An urgent task inserted mid-turn (also_tasks) holds the turn, as on main. A
    failed turn (an error, a hook's refusal: the letters go back to their senders) read no answer: the questions stay
    open, and the task handles the failure as any of its turns."""
    turn = sess.get("asked_turn") or []
    t = next((a for a in turn if "was" in a), None)
    if data.get("is_error") and turn:
        del sess["asked_turn"]
        _ask_again(sess, turn)
        return
    if not t or sess.get("delegation") != t["task"] or sess.get("also_tasks") or not _turn_answers(st, sess, data):
        return
    del sess["asked_turn"], sess["delegation"]
    sess["last_task"] = t["was"]
    _ask_again(sess, turn)   # the turn is not the task's: the answers it read with that letter answered nothing either


def _ask_again(sess, turn):
    """The answers a turn read count for nothing: their questions are open again (one the executor said it still
    waits for in this turn keeps that newer entry: still_waiting)."""
    for a in turn:
        sess.setdefault("questions", {}).setdefault(a["who"], {"task": a["task"], "ts": a["ts"]})

def asks(st, sess, name):
    """Is the executor's `hub send` to `name` a question (delegations._asked_neighbour)? Not when it answers that
    session's own plain letter the turn took (liaison_askers names them for any session): the neighbour asked, the
    executor answered, and the neighbour's next letter is no answer to anything."""
    return not any(w["to"] == name for w in liaison_askers(st, sess))


def still_waiting(sess, ts, text):
    """The executor says it waits for a session it asked (`hub waiting`, naming it) in the turn that read that
    session's letter: the letter was not the answer ("accepted, will send"), the question stays open for the next one.
    Each such session: two acknowledgements read together keep both questions open. Waiting for something else (a CI
    run, the owner) says nothing of the letter: it was the answer."""
    for t in sess.get("asked_turn") or []:
        if re.search(rf"(?<![\w-]){re.escape(t['who'])}(?![\w-])", text, re.IGNORECASE):
            sess.setdefault("questions", {})[t["who"]] = {"task": t["task"], "ts": ts}


def _letter_from(msg):
    """The session a message is from: its own `hub send`, or its turn result the core relayed (a `from` field and no
    sender); None for the core and the owner."""
    f = forms.sender(msg)
    if f:
        return f["name"] if f["kind"] == "session" else None
    return None if forms.is_core(msg) else msg.get("sender")


def _service(msg):
    """A core note about another session's hand-in (an executor's lessons, reducer._lessons_note and _late_note), or the
    one that carries the "FYI" the owner sent now (reducer._fyi_now): about no task of this one. Named by a field, not
    guessed from what the message lacks: a core message about the task does not always carry it (a second "Connected"
    while the task is already in work, roll-up of a week: the executor's report would not have reached whoever set the
    task)."""
    return forms.is_core(msg) and bool(msg.get("lessons_of") or msg.get("late_note") or msg.get("fyi_now"))


def born(d):
    """The order of tasks by when they were made: the event time is rounded to the millisecond, so two tasks of one session
    can tie, and the later one (the greater number) is the newer. A key for max/sorted over delegations."""
    return d["created"], int(d["id"][1:]) if d["id"][1:].isdigit() else 0


def done_for(st, name, sender, archived=False):
    """Tasks of executor name from sender that it handed in (reply or break); its next turn continues them;
    archived also includes those gone to the archive (a removed one was brought back: _followup)."""
    states = ("replied", "stopped", "spec", "archived") if archived else ("replied", "stopped", "spec")
    return [d for d in st["delegations"].values() if d["session"] == name and d.get("for_session") == sender
            and d["state"] in states]


def _followup(st, sess, msg):
    """A repeat turn of an executor on a message from the session that raised it (`hub send`, `hub session wake "…"`)
    continues that session's task: the result goes to it (hang analysis 2026-10-06: 13 of 17 such results were lost).
    Only the executor of this session: for a specialist and a neighbour every letter is not a continuation of an old
    task (analysis of the whole journal 2026-10-07: otherwise 110 extra forwards, 41 of them duplicates; 2026-09-30: a
    turn on someone else's message is not a continuation). `--about <id>` names one.
    A direction (role executor with a backlog) here is still treated as an executor: we do not drop its result to
    the raiser without analysing delivery (2026-10-18, journal roll-up: dropping it changed the forwards of
    directions' results)."""
    sender = msg.get("sender")
    if not sender or forms.is_core(msg) or sess.get("role") != "executor" or sess.get("raised_by") != sender:
        return
    mine = [d for d in done_for(st, sess["name"], sender, archived=True) if d["created"] <= msg["created"]]
    named = [d for d in mine if d["id"] == msg.get("about")]
    # a task in work that holds its result for a wait (_bg_hold) ended its turn as a handed-in one does: a letter of its
    # setter then ("don't wait, restart it") is its next step too, and what that turn starts is the task's (the week's
    # fold: the restarted run's "passed" and the release's report reached nobody, the turn on the letter was no task's)
    held = [d for d in st["delegations"].values() if d["session"] == sess["name"] and d.get("for_session") == sender
            and d.get("bg_held") and d["state"] == "working" and d["created"] <= msg["created"]]
    d = named[0] if named else max(held or mine, key=born, default=None)
    if d:
        sess["delegation"] = sess["last_task"] = d["id"]


def nothing(text):
    """The result "nothing to continue" (in quotes, emphasized, with a period too) answers the core's "continue"."""
    return (text or "").strip().strip("«»\"'*`_ ").rstrip(".!").lower() in (NOTHING, NOTHING_OLD)


RELAY_MIN = 20   # a shorter result is an acknowledgement, not an answer ("—", "ok")
BREAK_WINDOW = 3 * 3600   # a result this long after the owner's task to the session broke is still its answer


def after_break(st, sess, ev, text, took):
    """The turn result answers the owner's own task to this session that broke on an error (stopped) before it (owner
    decision 18.11, q2575460): the turn after the break is often not the task's (the hub asks "where is the plan?", the
    core says "continue"), and the report went to the folded "Sent on their own". Only the first such report (the task
    remembers it, break_answered), while that task is the session's latest and his (a session that set a task gets the
    report itself), within BREAK_WINDOW of the break, on words of whoever gave it the task (the hub) or the core's own
    (not a note about another session's hand-in), and a real line: RELAY_MIN characters, not a "—" pass-on line. A turn
    without a marker after the break was his already (on_turn: last_task). text: as the owner sees it
    (reducer.shown_text); took: the messages the turn took."""
    d = max((x for x in st["delegations"].values() if x["session"] == sess["name"]), key=born, default=None)
    if not d or d["state"] != "stopped" or not d.get("for") or d.get("for_session") or d.get("break_answered"):
        return False
    def theirs(m):   # written after the break by the core (not a note about a hand-in) or by whoever gave the task: the hub
        who = (forms.sender(m) or {}).get("name")
        return (m.get("created") or 0) >= d["since"] and (
            (forms.is_core(m) and not _service(m)) or (who and who == d.get("by"))
            or (st["sessions"].get(who or "") or {}).get("kind") == "hub")
    if not took or not all(theirs(m) for m in took):
        return False
    text = (text or "").strip()
    if ev["ts"] - d["since"] > BREAK_WINDOW or len(text) < RELAY_MIN or text.startswith("—"):
        return False
    d["break_answered"] = ev["seq"]
    return True


def _expect_answer(st, sess, msg, fresh):
    """A session wrote to this one with a plain `hub send` (no task, not `--fyi`, not a core relay of a result): its
    answer is `hub send` back. A session that answers in the turn's text is seen only by the owner's page; the asker
    waits for nothing (the asker waited and re-asked later). The turn result then goes to the asker by the core
    (on_result), as for a task, but only if the asker signalled that it waits (`hub waiting`, see _relay_result)."""
    asker = _asker(st, sess, msg)
    if asker is None:
        return
    waits = sess.setdefault("answer_to", []) if fresh else sess.get("answer_to")
    if waits is not None and not any(w["to"] == asker for w in waits):
        waits.append({"to": asker, "msg": msg["id"]})


def _asker(st, sess, msg):
    """The session whose plain `hub send` this message is (see _expect_answer), else None."""
    f = forms.sender(msg)
    if not f or f["kind"] != "session" or f["name"] == sess["name"] or msg.get("fyi") or msg.get("relay") \
            or msg.get("delegation") or msg.get("task") or msg.get("schedule"):
        return None
    up = st["sessions"].get(f["name"]) or {}
    if not up or up.get("kind") == "hub" or up.get("state") in ("removed", "closed", "failed"):
        return None
    return f["name"]


def got_result(sess, who, text):
    """Did `who` get this turn's result already: the session wrote to it in this turn itself (`hub send`), one message
    not shorter than the result. A short line ("started, ten minutes"), or several of them, is not the result: the
    result still goes (review of PR #429: such a line, then a notice inserted mid-turn, and the raiser never got the
    long report). A message an older core recorded (in sent_in_turn, not in sent_chars: this core writes both together)
    keeps the old rule: any message is it."""
    if who not in (sess.get("sent_in_turn") or []):
        return False
    chars = sess.get("sent_chars") or {}
    return who not in chars or chars[who] >= len((text or "").strip())


def liaison_askers(st, sess):
    """Whom the liaison's turn is to answer when it carries nothing out for them: the sessions behind the plain letters
    the turn took — the one it began with and what it read together with it — and whoever wrote to it mid-turn
    (answer_to), each once."""
    from core import reducer
    waits = [dict(w) for w in sess.get("answer_to") or []]
    for mid in reducer._took(sess):
        asker = _asker(st, sess, st["messages"].get(mid) or {})
        if asker and not any(w["to"] == asker for w in waits):
            waits.append({"to": asker, "msg": mid})
    return waits


def liaison_targets(st, sess, data):
    """Those the liaison's turn answers with its result: the sessions that wrote to it and whose words it did not carry
    out (busstate.unserved), whatever they said they wait for and however short the line — they cannot know the letter
    did not go. Once per turn: a result without a turn of its own (`/clear`, a background job's end) is not another
    answer, the turn's letters are still its head."""
    text = (data.get("text") or "").strip()
    if not text or not liaison.is_liaison(st, sess["name"]) \
            or ("turn_relayed" in sess and sess["turn_relayed"] == (sess.get("turn_seq") or 0)):
        return []
    waits = liaison_askers(st, sess)
    asked = busstate.unserved(st, sess, [w["to"] for w in waits])
    return [w for w in waits if w["to"] in asked
            and (st["sessions"].get(w["to"]) or {}).get("state", "removed") not in ("removed", "closed", "failed")]


def relay_targets(st, sess, data):
    """Whom the core relays this turn's text result to (pure; _relay_result sends it): those who wrote to the session
    in this turn, were not answered by `hub send` and said they wait (`hub waiting`, still fresh: not written to
    since). Not for a task's turn: its result is the reply. A report sent with a plain `hub send` is not a question.
    The liaison's turn also answers those whose words it did not carry out (liaison_targets)."""
    if sess.get("delegation") or sess.get("also_tasks") or data.get("is_error"):
        return []
    return _turn_answers(st, sess, data)


def _turn_answers(st, sess, data):
    """Whom a turn's text answers, were it no task's (relay_targets; asked_back asks it of a task's turn)."""
    text = (data.get("text") or "").strip()
    told = liaison_targets(st, sess, data)
    if len(text) < RELAY_MIN:
        return told
    return told + [w for w in _waiters(st, sess) if w not in told and not got_result(sess, w["to"], data.get("text"))]


def _waiters(st, sess):
    """Those who wrote to the session in this turn with a plain letter and say they wait (`hub waiting`, still fresh:
    not written to since)."""
    return [w for w in sess.get("answer_to") or [] if w["to"] != sess["name"]
            and (wait := (st["sessions"].get(w["to"]) or {}).get("waiting")) and "stale" not in wait]


def _relay_result(st, sess, ev, data, ctx, skip=()):
    """The turn ended: the result goes to those relay_targets names (not to skip: they get it as a task's reply)."""
    waits = [w for w in relay_targets(st, sess, data) if w["to"] not in skip]
    if waits and liaison_targets(st, sess, data):
        sess["turn_relayed"] = sess.get("turn_seq") or 0   # this turn has answered its letters (liaison_targets)
    sess.pop("answer_to", None)
    text = (data.get("text") or "").strip()
    for w in waits:
        ctx["new_message"](st, f"m{ev['seq']}x2", w["to"], text, ev["ts"],
                           origin=forms.from_session(sess["name"], sess.get("kind") == "hub") + f", turn result on your {w['msg']}", relay=True,
                           frm=forms.origin_from("session", sess["name"]))


def on_result(st, ev, data, ctx):
    sess = st["sessions"].get(ev.get("entity"))
    if not sess:
        return
    mine = sess.get("delegation") or sess.get("also_tasks")
    bg = [did for did in sess.pop("bg_also", [])
          if did != sess.get("delegation") and did not in sess.get("also_tasks", [])]
    if not mine:
        # the turn was on other work (a letter, the owner's words) and took the end of a task's background (bg_also):
        # the task gets the result as its reply, and whoever wrote and waits gets it as a relay, unless it is that
        # task's setter and the reply has just reached it (not when the reply stays interim: a mini-hub's executors
        # still work, its background still runs)
        for did in bg:
            _answered(st, sess, did, ev, data, ctx, aside=True)
        _relay_result(st, sess, ev, data, ctx, skip={d["for_session"] for d in map(st["delegations"].get, bg)
                                                     if d and d.get("replied_seq") == ev["seq"]})
        sess.pop("delegation", None), sess.pop("also_tasks", None)
        return
    sess.pop("answer_to", None)   # the result is the reply to the task: it reaches the assigner (and the asker, if the same)
    # the turn result is the reply to the turn's task, to urgent ones inserted mid-turn (`--now`) and to those whose
    # background ended mid-turn
    for did in [sess.pop("delegation", None)] + sess.pop("also_tasks", []):
        _answered(st, sess, did, ev, data, ctx)
    for did in bg:
        _answered(st, sess, did, ev, data, ctx, aside=True)


def _asked(sess, d, now, after=None):
    """The task has an open card to the owner (its turn ended on a question); `after`: one asked later than that."""
    return any(a.get("delegation") == d["id"] and (after is None or a["since"] > after)
               for a in owner.open_asks(sess, now))


def _takes_reply(sess, d, now):
    """Can the task take a turn result as its reply? Not when it is closed (done) or the turn ended on a question
    card: the delegation then waits for the owner, and his answer will attach the turn again."""
    if not d or d["state"] not in ("working", "waiting-owner", "replied", "stopped", "archived", "spec"):
        return False
    return not (d["state"] == "waiting-owner" and _asked(sess, d, now))


def reply_lands(sess, d, data, now):
    """Will the turn result be recorded as the reply to task d, i.e. reach whoever set it (_answered)? The reducer asks
    this before the result is applied, to see whether the assigner can tell the owner in the executor's stead. A result
    held for its background (_bg_hold) reaches nobody yet; past the ceiling it is held no more, and a line the timer
    already sent in this turn the assigner has (both as _bg_hold weighs them)."""
    later = bool(d) and d["state"] in ("replied", "stopped", "archived")
    held = (data.get("text") or "").strip() and not data.get("is_error") and bg_holds(sess, d, now) \
        and not _past_ceiling(d, now) and not _released_in_turn(sess, d, data.get("text"))
    return _takes_reply(sess, d, now) and not (later and nothing(data.get("text"))) and not held


def _past_ceiling(d, now):
    """Held for BG_HOLD_MAX from the first held line: a result is held no more, it goes out with the lines."""
    first = d.get("bg_held")
    return bool(first) and _held_at(first) + BG_HOLD_MAX <= now


def _released_in_turn(sess, d, text):
    """The running turn ends with a line the timer sent mid-turn (bg_released, past the ceiling): the setter has it."""
    gone = d.get("bg_released") or {}
    return gone.get("turn") == (sess.get("turn_seq") or 0) and (text or "").strip() in gone.get("lines", ())


def _bg_own(sess, d, now):
    """The session's background work its turns on this task started (sess["background"]: the reducer marks a job with
    the task of the turn that started it): the wait the turn ended on. A server or a watch left from earlier work, a
    job for another message, or one that has turned into a service (restart.service) is not: every result would wait
    BG_HOLD for it."""
    from core.restart import service
    return [b for b in (sess.get("background") or {}).values() if b.get("task") == d["id"] and not service(b, now)]


def _bg_holding(sess, d, now):
    """The background a result of this session on task d waits for (_bg_hold): its own task in work or handed in and
    going on (BG_HOLDING), not in spec mode (its card waits for the background itself, specmode.awaiting), with
    background work of its own (_bg_own). For a handed-in task only a job started after its last reply went out: a wait
    or a stand the assigner already knew of at that reply does not hold the answer to its next letter (it would wait
    BG_HOLD); the end of such a job still brings its turn to the task (_woke)."""
    if not d or d["state"] not in BG_HOLDING or d["session"] != sess["name"] \
            or (d.get("spec") or {}).get("state") == "open":
        return []
    own = _bg_own(sess, d, now)
    if d["state"] != "working":
        own = [b for b in own if (b.get("since") or 0) > (d.get("answered_at") or 0)]
    return own


def bg_holds(sess, d, now):
    """Is a result of this session on task d interim, held until its background ends (_bg_hold)?"""
    return bool(_bg_holding(sess, d, now))


def _held_lines(held, text=None):
    """The held results of a task (bg_held) in order, then this text: each once, "—" and empty ones left out. The reply
    after a hold carries what was held (journal 14.12: the full report was held, the wake turn said only "the report
    above stands", and the report reached the assigner never). A hold from before "lines" has its one "reply"."""
    held = held or {}
    lines = [x for x in held.get("lines") or [held.get("reply") or ""] if x.strip() and x.strip() != "—"]
    t = (text or "").strip()
    if t and t != "—" and t not in (x.strip() for x in lines):
        lines.append(text)
    if len(lines) > HELD_LINES:
        # the first one (what began the wait, often the report) and the latest ones; "[…]" in place of the middle
        # (each is in the task's record)
        real = [x for x in lines if x != HELD_MORE]
        lines = [real[0], HELD_MORE] + real[1:][-(HELD_LINES - 2):]
    return lines


def _with_held(held, text):
    """The reply after a hold: its held lines, then this text, a blank line apart; nothing held — the text as it is."""
    return "\n\n".join(_held_lines(held, text)) or text or ""


def _held_at(held):
    """When the first of the held lines was held (bg_held; a hold from before held_at has only ts)."""
    return held.get("held_at", held["ts"])


def _bg_due(held):
    """When the held lines (bg_held) go out with no turn to carry them (timeout): BG_HOLD after the latest clock start,
    and no later than BG_HOLD_MAX after the first line, whatever runs."""
    return min(held["ts"] + BG_HOLD, _held_at(held) + BG_HOLD_MAX)


def gave_held(st, sess, to, text):
    """The session wrote to `to` itself (`hub send`): the held lines of its tasks for `to` this message carries are
    given — they go out no more (a report held for a wait, then sent by hand, arrived twice), the rest still go, whatever
    the message's length (a long question in the same turn is not the report: got_result weighs only the turn's text)."""
    t = (text or "").strip()
    if not t or not to:
        return
    for d in st["delegations"].values():
        held = d.get("bg_held")
        if not held or d["session"] != sess.get("name") or d.get("for_session") != to:
            continue
        lines = _held_lines(held)
        left = [x for x in lines if x == HELD_MORE or x.strip() not in t]
        if left != lines:
            left = left if any(x != HELD_MORE for x in left) else []
            held["lines"], held["reply"] = left, "\n\n".join(left) or "—"


def bg_waiting(st, name):
    """A task of this session holds its result until its background ends (_bg_hold): the turn on that end is the
    task's, so meanwhile the reducer neither asks for lessons (owed till after the hold) nor checks the CLAUDE.md size
    at a turn's end — such a turn would take that end and its line would go out as the task's reply (journal 09.12)."""
    return any(d.get("bg_held") and d["session"] == name and d["state"] in BG_HOLDING
               for d in st["delegations"].values())


def _answered(st, sess, did, ev, data, ctx, aside=False):
    """aside: a task whose background ended in a turn on other work (bg_also). Only a text result is its reply: an
    error or an empty result of that turn leaves the task as it was, and the task is not pinned to the session's next
    turns (the next letter's result would go to its setter instead of the one who wrote). Nor for an open spec."""
    d = st["delegations"].get(did) if did else None
    if not _takes_reply(sess, d, ev["ts"]):
        return
    later = d["state"] in ("replied", "stopped", "archived")  # a continuation after a reply: an error is not a new STOPPED
    # for an already handed-in task, "nothing to continue" in answer to the core's "continue" is not a second reply
    # (roll-up 2026-10-16: the continuation came after the handover and went to the assigner)
    text = "" if later and nothing(data.get("text")) else (data.get("text") or "").strip()
    if aside and (data.get("is_error") or not text or (d.get("spec") or {}).get("state") == "open"):
        return   # (an open spec's result is the spec's report: an answer to someone else's letter is not)
    if data.get("is_error") or (later and not text):
        return None if later else move(st, d, "_errored", ev, ctx)
    if not text:
        # an empty result is not a reply (hub, 2026-10-01: after "Connected" the turn ended idle and counted as
        # REPLIED); the delegation stays in work, the session's next turn is again on it
        if sess.get("delegation"):
            sess.setdefault("also_tasks", []).append(d["id"])
        else:
            sess["delegation"] = d["id"]
        return
    if later and sess.get("monitor_turn"):
        # a monitor event: hold the last result until quiet (MONITOR_HOLD); if it wrote to the assigner itself, it
        # already arrived
        if d.get("for_session") and got_result(sess, d["for_session"], data.get("text")):
            d.pop("held", None)
        else:
            d["held"] = {"reply": data.get("text") or "", "seq": ev["seq"], "ts": ev["ts"]}
        return
    # a continuation of a handed-in task waits for its own background too (journal 13.12: "waiting for the check and the
    # night run", four times, each went to the assigner as the task's reply and woke it)
    if d["session"] == sess["name"] and ((not later and _passed_on(st, sess, d, ev, data, ctx))
                                         or _bg_hold(st, sess, d, ev, data, pin=not aside)):
        return
    d.pop("held", None)   # an ordinary result is newer than the held one: it goes out
    # what it held for its background goes out with it, before it (journal 14.12: a held report behind "the report
    # above stands" reached nobody); a "—" after a held report is the report
    bg, said = d.pop("bg_held", None), data.get("text") or ""
    # held: what goes if the setter has the turn's text already (move) — every line still held, the one equal to the
    # turn's text too: one its own messages carried is gone (gave_held), so the setter does not have it
    held = "\n\n".join(_held_lines(bg))
    # the timer sent the held lines mid-turn (past the ceiling): this very turn ending with one of them is no new reply
    # — not to the setter, not on the owner's page; what was held after the release still goes
    echo = _released_in_turn(sess, d, said)
    d.pop("bg_released", None)
    if echo:
        if not held.strip():
            return
        said = ""
    first = _reply_out(st, d, _with_held(bg, said), ev, later)
    move(st, d, "_followup" if later else "_answered", ev, ctx, first=first, said=said, held=held)


def _reply_out(st, d, reply, ev, later):
    """The task's reply is this (a turn's result with the lines held before it, or the held lines released by the
    timer): into the record, with its quiet and reminder marks. True — it goes to the hub as the task's result, not as
    a continuation (move: first). later: the task was handed in already."""
    out = (reply or "").strip()
    # the first turn said only "—" (the task went to replied silently): the real result that comes later is the
    # task's result for the hub, not a continuation, otherwise nobody gets it to close the task. Only for the owner's
    # task: a session that set the task gets the result itself, the hub is not told twice
    first = later and d["state"] == "replied" and d["for"] and not d.get("answered_at") \
        and (d.get("reply") or "").strip() == "—" and out != "—"
    answer = later and out != "—" and answered_reminder(d, ev["ts"])
    # the answer to the core's "open" reminder on the owner's task goes to the hub as the task's result, unless a
    # session waits for it (`--for`): that one gets it itself
    up = st["sessions"].get(d.get("for_session") or "") or {}
    to_hub = bool(answer and d["for"]) and up.get("state") in (None, "removed", "closed", "failed")
    d["reply"], d["replied_seq"] = reply, ev["seq"]
    if out != "—":   # "—" is a quiet check result, not a new reply: it does not reset quiet
        d["answered_at"] = d["quiet_mark"] = ev["ts"]
        d["replies"] = d.get("replies", 0) + 1   # results the owner sees: the quote of his message goes on the first
        if answer:
            d["open_answered"] = True   # no second reminder: only the fact to the hub, if it falls silent (quiet)
        else:   # a new reply: the countdown, reminder included, starts again
            d.pop("open_answered", None), d.pop("open_read", None)
    trail(st, d["id"], d["session"], RESULT + d["reply"])
    return bool(first or to_hub)


def _passed_on(st, sess, d, ev, data, ctx):
    """A mini-hub delegated the task (its executors still work on it or wait in the queue): the turn result is interim,
    into the task's record; the task stays in work, the hub gets no REPLIED. The assigning session gets one line
    "delegated to X" (once per each new one); for the owner's task the result itself is shown to him on the page
    (his "delegated"), nothing to the hub. When the list is empty, the next turn's result goes out as a reply, as
    usual (spec "mini-hub", section 2.2)."""
    busy = minihub.waiting_on(st, d)
    if not busy:
        return False
    name = d["session"]
    d["passed_seq"] = ev["seq"]   # the turn result is interim: not in "Done" and not in Telegram (reducer, telegram)
    trail(st, d["id"], name, INTERIM + (data.get("text") or ""))
    new = [n for n in busy if n not in (d.get("passed") or [])]
    if not new:
        return True
    d["passed"] = sorted(set(d.get("passed") or []) | set(new))
    line = PASSED.format(id=d["id"], name=name, names=", ".join(new))
    up = st["sessions"].get(d.get("for_session") or "") or {}
    if up and up.get("kind") != "hub":
        if up["name"] not in (sess.get("sent_in_turn") or []):   # it wrote to it in this turn itself: it already knows
            ctx["new_message"](st, f"m{ev['seq']}x1", up["name"], line, ev["ts"], origin=forms.ORIGIN_CORE,
                               cause=forms.RESULT)
    elif not d.get("for"):
        ctx["notify"](ev, line, task=d["id"], cause=forms.RESULT)
    return True


def _bg_hold(st, sess, d, ev, data, pin=True):
    """The session's own background work for the task still runs (bg_holds): the turn result is interim, into the task's
    record; nobody is told, the task stays in work (a handed-in one stays replied). The turn Claude Code starts when the
    background ends attaches the task again (on_turn) and its result is the reply (the continuation). The interim
    results are held (bg_held): with no such turn they go out as the reply BG_HOLD after the first one, or after the
    latest one that holds for a wait started anew, at most BG_HOLD_MAX after the first (_bg_due, timeout). An
    interim report is a report: the 90-minute TIMEOUT counts from it, so a hold never ends in "worked longer than 90
    minutes". pin: the task is the one the session works on now (last_task), not when the turn was on other work
    (bg_also): a later turn of that work, on the end of its own job, is not the task's."""
    own = _bg_holding(sess, d, ev["ts"])
    first = d.get("bg_held")
    # held_at: the first held line, never moved. Past BG_HOLD_MAX from it a result is held no more: it goes out with
    # the lines (waits in a row ended in 3 h of silence). A line the timer sent in this turn is not held anew on the
    # turn's next wait: the setter has it (_answered drops it), held it would go out again with the next release
    if not own or _past_ceiling(d, ev["ts"]) or _released_in_turn(sess, d, data.get("text")):
        return False
    # bg: the waits it holds for — the turn on the end of one of them is the task's (on_turn). lines: every held result
    # in order, reply: them joined — what goes out (the reply after the hold, or the release), none of them lost
    # a line it gave the setter itself in this turn (`hub send`, got_result) is held no more: it has it
    sent = bool(d.get("for_session")) and got_result(sess, d["for_session"], data.get("text"))
    lines = _held_lines(first, None if sent else data.get("text"))
    bg = sorted(b["id"] for b in own)
    # ts: BG_HOLD counts from the first held result, and again from a result that holds only for waits started after
    # the earlier ones ended (the run after a fix): none of them was left up (journal 10.12: "waiting for the run",
    # "waiting for run #2", released mid-run by the timer, then the next "waiting…" went at once: three messages, not
    # one). A wait still running from before keeps the clock: a stand left up is released BG_HOLD after its line.
    # BG_HOLD_MAX from held_at the lines go out all the same (_bg_due)
    anew = not first or not set(bg) & set(first.get("bg") or ())
    d["bg_held"] = {"reply": "\n\n".join(lines) or "—", "lines": lines, "seq": ev["seq"],
                    "ts": ev["ts"] if anew else first["ts"], "bg": bg,
                    "held_at": _held_at(first) if first else ev["ts"]}
    d["passed_seq"] = ev["seq"]   # interim: not in "Done" and not in Telegram, like a mini-hub's (reducer)
    d["deadline"] = max(d["deadline"], ev["ts"] + TIMEOUT_SECONDS)
    if pin:
        sess["last_task"] = d["id"]
    trail(st, d["id"], d["session"], INTERIM_BG + (data.get("text") or ""))
    return True


SPEC_READY = T("core.delegations.spec_ready",
               "SPEC {id}: {name} wrote the spec {path} — it waits for the owner's \"Accept\" in Files. Its report: "
               "{text}")
SPEC_INTERIM = T("core.delegations.spec_interim",
                 "SPEC {id}: {name} reported on the spec {path} (already accepted, the work is next): {text}")
SPEC_ACCEPTED = T("core.delegations.spec_accepted", "Spec {id} of {name} is accepted ({who}): it does the work by it now.")
SPEC_DROPPED = T("core.delegations.spec_dropped", "Spec {id} of {name} is dropped ({who}): the task is closed.")
SPEC_GO = ("The spec of {id} is accepted by {who} (copy: `$HUB_STATE_DIR/{copy}`). Spec mode is off: do the work by the "
           "spec. Change the spec now only with a note in it and a line in your result.")
SPEC_FOR = T("core.delegations.spec_for",
             "the spec is accepted or dropped by the owner — pass on their word: --for mN (their message to you)")
SPEC_WHO = T("core.delegations.spec_who",
             "the spec of {id} is accepted or dropped by the owner (Files, the page, Telegram), or by {boss} with their "
             "word (--for mN)")
SPEC_SHA = T("core.delegations.spec_sha", "accept needs the sha256 of the text that was shown and its copy")
TRAIL_ACCEPTED = T("core.delegations.trail_spec_accepted", "spec accepted ({who}): {copy}")
TRAIL_DROPPED = T("core.delegations.trail_spec_dropped", "spec dropped ({who})")


def _spec_ready(st, d, ev, ctx, interim=False):
    """A turn result with the spec open: an interim report to whoever raised the executor (no REPLIED to the hub, the
    task stays open); the first one marks the spec ready — the card "Spec dN is ready" (the page, Telegram). interim —
    the spec was accepted mid-turn: the report goes as is, the work comes with the next turn."""
    text, name, up = d["reply"] or "", d["session"], d.get("for_session")
    if not interim:
        d["spec"].setdefault("ready", ev["seq"])
    me = st["sessions"].get(name) or {}
    if up and up in st["sessions"] and not got_result(me, up, text) and text.strip() != "—":
        ctx["new_message"](st, f"m{ev['seq']}x1", up, (SPEC_INTERIM if interim else SPEC_READY).format(
                               id=d["id"], name=name, path=d["spec"]["path"], text=text),
                           ev["ts"], origin=forms.from_session(name, forms.is_hub(st, name)) + f", spec of task {d['id']}",
                           task=d["id"], frm=forms.origin_from("session", name))


def spec_who(st, d, ev):
    """Who closes the spec: the owner himself (the page, Files, Telegram, his terminal) -> "owner"; whoever raised the
    executor (or the hub) with the owner's word to it (--for mN, his answer to a card) -> its name; anyone else —
    refused (owner decision 2026-11-08: otherwise a mini-hub would accept for him and the mode would lose its point)."""
    from core import guards
    data = ev.get("data") or {}
    if guards.from_owner_strict(st, data) is None:
        return BY_OWNER
    sender = data.get("sender") if data.get("channel") == "session" else None
    me = st["sessions"].get(sender or "") or {}
    if sender and (sender == d.get("for_session") or me.get("kind") == "hub"):
        if not data.get("for"):
            raise Rejected(SPEC_FOR)
        tools.owner_word(st, data, ev["ts"], own=True, cards=True, spec=d["id"], deputy=ev.get("type") or "delegation.spec_accepted")
        return sender
    raise Rejected(SPEC_WHO.format(id=d["id"], boss=d.get("for_session") or TO_HUB))


def spec_close(st, ev, ctx):
    """delegation.spec_accepted / delegation.spec_dropped: who may, then the DELEGATION table."""
    d = st["delegations"].get(ev.get("entity"))
    if not d:
        raise Rejected("no such delegation")
    who = spec_who(st, d, ev)
    data = ev.get("data") or {}
    # what was shown is accepted: its sum and its copy, made before the fact (specmode.accept_copy) — the executor works by
    # spec.accepted.md, so an accept without the copy would point it at a missing or an older file
    if ev["type"] == "delegation.spec_accepted" and specmode.is_open(d) and not (
            isinstance(data.get("sha256"), str) and len(data["sha256"]) == 64
            and specmode.pending_ok(d["spec"]["path"], data.get("pending"))):
        raise Rejected(SPEC_SHA)
    d["_spec_who"] = who
    try:
        move(st, d, ev["type"], ev, ctx)
    finally:
        d.pop("_spec_who", None)


def _spec_accepted(st, d, ev, ctx):
    data, who = ev.get("data") or {}, d.get("_spec_who") or BY_OWNER
    copy = specmode.accepted_path(d["spec"]["path"])
    d["spec"].update(state="accepted", at=ev["ts"], by=str(who), sha256=data["sha256"], copy=copy)
    d["deadline"], d["timed_out"] = ev["ts"] + TIMEOUT_SECONDS, False   # the work by the spec gets a new term and ladder
    d.pop("nudges", None), d.pop("nudged_at", None)
    name = d["session"]
    if name in st["sessions"]:
        ctx["new_message"](st, f"m{ev['seq']}", name, SPEC_GO.format(id=d["id"], who=who, copy=copy), ev["ts"],
                           origin=forms.ORIGIN_CORE, for_delegation=d["id"])
        d["spec"]["go"] = f"m{ev['seq']}"   # until its turn starts, a result is still the spec's (guards.spec_go_pending)
    up = d.get("for_session")
    if up and up in st["sessions"] and up != (ev.get("data") or {}).get("sender"):
        ctx["new_message"](st, f"m{ev['seq']}x1", up, SPEC_ACCEPTED.format(id=d["id"], name=name, who=who), ev["ts"],
                           origin=forms.ORIGIN_CORE, task=d["id"])
    trail(st, d["id"], BY_CORE, TRAIL_ACCEPTED.format(who=who, copy=copy))


def _spec_dropped(st, d, ev, ctx):
    who = d.get("_spec_who") or BY_OWNER
    d["spec"].update(state="dropped", at=ev["ts"], by=str(who))
    up = d.get("for_session")
    if up and up in st["sessions"] and up != (ev.get("data") or {}).get("sender"):
        ctx["new_message"](st, f"m{ev['seq']}x1", up, SPEC_DROPPED.format(id=d["id"], name=d["session"], who=who),
                           ev["ts"], origin=forms.ORIGIN_CORE)
    trail(st, d["id"], BY_CORE, TRAIL_DROPPED.format(who=who))


def on_state(st, name, to, ev, ctx):
    """The executor's state moves the board: it asks the owner, "waits for you"; it crashed, "broken off"."""
    event = {"dialog": "_asks_owner", "busy": "_owner_answered", "failed": "_session_failed"}.get(to)
    if not event:
        return
    sess = st["sessions"].get(name) or {}
    for d in list(st["delegations"].values()):
        if d["session"] == name and decide(DELEGATION, d["state"], event)[0] is not None:
            if event == "_owner_answered" and _asked(sess, d, ev["ts"]):
                continue   # a turn on something else (the core's late "continue"): its card still waits for the owner
            move(st, d, event, ev, ctx)


def stuck(st, d, queued=None, now=None, kids=None):
    """Since when the task has stood without an executor, or None if it does not stand (the owner complained that
    sessions do not say what they are doing, "are you alive?"). It stands when the task is in work, and the executor
    is free and waits for nothing: the turn ended without a result or never took the task. It does not stand when:
    busy (a turn is running, nothing until its end), waiting for the owner (a card, a "yes" for a tool, a question
    deferred while he is away), background work is running, a message is queued (it will arrive by itself;
    undelivered ones are the watcher's concern), asleep or crashed (a reminder would wake a sleeping one bypassing
    the owner's or hub's "stop"; a crashed one is already STOPPED). queued is the names of sessions with undelivered
    messages (pending counts them at once). now - the clock: a card stale by it (owner.ASK_TTL) is not waiting. kids -
    minihub.children of the same state (pending builds it once for all tasks)."""
    sess = free(st, d, queued, now=now, kids=kids) if d["state"] == "working" else None
    # free from the end of its background too (background_done, as retiring counts it): the turn Claude Code starts on
    # that end comes seconds later, a reminder at the same second would race it (a result held for its background)
    return None if sess is None else max(d["since"], sess.get("since") or 0, d.get("nudged_at") or 0, returned(st, d),
                                         sess.get("background_done") or 0)


def deferred(st, d):
    """The task's session has a question deferred during the owner's last absence (owner.deferred: the list lives
    until his next absence)."""
    return any(q.get("session") == d["session"] for q in st["owner"].get("deferred") or [])


def returned(st, d):
    """When the owner came back, if the task's session has a question deferred while he was away, otherwise 0: until
    then it waited for him, so the reminders count from his return, not from the turn's end (otherwise the first one
    comes the minute he opens the return summary)."""
    return (st["owner"].get("back_at") or 0) if deferred(st, d) else 0


def free(st, d, queued=None, states=("idle",), now=None, kids=None):
    """The task's executor is free and waits for nothing: its record, otherwise None (the rules for "does not
    stand" are in stuck). states: the session states that count (quiet also asks about sleeping ones). now - the clock:
    a card stale by it (owner.ASK_TTL) is not waiting once askexpired raised it (askexpired.holds): before that a
    reminder, timed from long before the card went stale, would come first and push the raise back."""
    sess = st["sessions"].get(d["session"])
    if not sess or sess.get("kind") == "hub" or sess["state"] not in states:
        return None
    if sess.get("background") or sess.get("pending") or owner.open_asks(sess, now) or sess.get("limit_cut") \
            or sess.get("net_cut"):   # a cut turn: the core continues it itself
        return None
    from core import hubrun
    if hubrun.live_of(st, sess["name"]):   # its `hub run` goes on outside it: the result wakes it (core/hubrun.py)
        return None
    if now is not None and askexpired.holds(sess, now, st["delegations"]):
        return None
    if any(tools.waits(st, sess, r) for r in sess.get("requests") or []):   # its card, or its lead's (core/tools.wait_lead)
        return None
    # a question deferred while the owner is away holds only until he returns: then it is text in the return summary,
    # nothing answers it in the session, and the record stays until his next absence
    if st["owner"].get("state") == "away" and deferred(st, d):
        return None
    if minihub.waiting_on(st, d, kids):   # a mini-hub waits for its executors: reminders go on their tasks
        return None
    if queued is None:
        queued = {m["session"] for m in st["messages"].values() if m["state"] in ("queued", "typing")}
    return None if d["session"] in queued else sess


def _mark_answer(d, ts):
    """A released monitor result (timeout): the time of the latest result is always kept (answered_at: the board's
    "handed in since", the fresh-reply check after a move); the quiet countdown starts from quiet_mark, which a result
    soon after the reminder leaves where it was."""
    before = d.get("quiet_mark") or d.get("answered_at") or d["since"]
    d["answered_at"] = ts
    d["quiet_mark"] = before if _answers_nudge(d, ts) else ts


def _answers_nudge(d, ts):
    """A result soon after the core's "open" reminder counts as the answer to it by time: for a reminder from an
    earlier core (answered_reminder) and for a released monitor result, which then does not restart the quiet
    countdown (_mark_answer), otherwise every such result brought a new reminder 30 min later."""
    return bool(d.get("open_nudged")) and 0 <= ts - d["open_nudged"] < NUDGE_ANSWER


def answered_reminder(d, ts):
    """This result answers the core's "open" reminder (done, waiting for X, stuck: what the reminder asks for): the
    first one after a turn read the reminder (open_read; a turn cut by a limit and continued is the same answer), and
    a reminder from an earlier core has no id: by time (_answers_nudge). On the owner's task such a result goes to the
    hub as the task's result, not as a continuation (a session that set the task gets it anyway); the task gets no
    second reminder (open_answered), only the fact if it falls silent again. A continuation of an owner's task does
    not reach the hub, so a "done" in answer to the reminder reached nobody; a later `hub wait` on another topic moved
    the countdown past the reminder, and the same reminder came back with no fact (a colleague's hub: two tasks
    answered "done" twice, closed 9 h later; a week of the journal: one task got 7 reminders)."""
    if d["state"] != "replied" or d.get("open_fact") or d.get("open_answered") or not d.get("open_nudged"):
        return False
    return bool(d.get("open_read")) if d.get("open_nudge_mid") else _answers_nudge(d, ts)


def _read_reminder(st, sess, marker):
    """The turn read the core's "open" reminder (its mark, or read together with it): its result is the answer."""
    for mid in (marker, *(sess.get("turn_also") or ())):
        d = st["delegations"].get((st["messages"].get(mid or "") or {}).get("for_delegation") or "")
        if d and d.get("open_nudge_mid") == mid and d["session"] == sess["name"]:
            d["open_read"] = True


def last_nudged(st):
    """{session: the time of the latest reminder on any of its tasks} — for POKE_GAP; counted once per tick (pending)."""
    out = {}
    for d in st["delegations"].values():
        if d.get("open_nudged"):
            out[d["session"]] = max(out.get(d["session"], 0), d["open_nudged"])
    return out


def quiet(st, d, queued=None, now=None, kids=None, nudged_at=None):
    """Open after a reply, and quiet (owner decision 2026-10-08: nudge open tasks without hub wait): the deadline of the
    next step (when, step, idle_since, mark), where step 0 is a reminder to the executor and 1 a fact to the hub, or
    None. Quiet means: the task is `replied`, not closed, the executor is free (free) and waits for nothing: no
    `hub waiting` and no check of its own in the schedule (`hub wait` ones are one-shot; recurring ones count if set
    after the task). mark is the latest thing that resets the countdown: a reply on the task or a set wait.
    Each step is due OPEN_STALE after mark (or the reminder) at the latest, however often the executor's turns on
    other work moved its idle time; a sleeping executor (asleep, parked; not retired) gets no reminder, only the fact
    to the hub OPEN_STALE after mark. A reminder is due no earlier than POKE_GAP after the latest reminder on another
    task of the same session (nudged_at: last_nudged, passed in by pending)."""
    if d["state"] != "replied" or d.get("open_fact"):
        return None
    sess = free(st, d, queued, now=now, kids=kids)
    sleeping = sess is None
    if sleeping:
        sess = free(st, d, queued, states=("asleep", "parked"), now=now, kids=kids)
    if sess is None or tools.waiting_now(sess):
        return None
    from core import schedule
    jobs = [j for j in (st.get("schedule") or {}).values() if schedule.wakes(j, d["session"])]
    if any(j["state"] == "active" and (j.get("kind") == "at" or j.get("created", 0) >= d["created"]) for j in jobs):
        return None
    # the countdown mark (a stale one is possible, hence the fallbacks), a set wait, the one-shot checks of the executor
    mark = max([d.get("quiet_mark") or d.get("answered_at") or d["since"], (sess.get("waiting") or {}).get("ts") or 0]
               + [j.get("created", 0) for j in jobs if j["id"].startswith(f"{d['session']}-wait-")])
    back = returned(st, d)   # moves the deadline, not the step: a reminder already sent before the absence is not repeated
    if sleeping:
        return max(mark, back) + OPEN_STALE, 1, mark, mark
    idle = max(mark, sess.get("since") or 0, back)
    nudged = d.get("open_nudged") or 0
    if nudged <= mark and not d.get("open_answered"):
        due = min(idle + OPEN_NUDGE, max(mark, back) + OPEN_STALE)
        last = (last_nudged(st) if nudged_at is None else nudged_at).get(d["session"], 0)
        if last > nudged:   # a reminder on another task of the session (its own is older than mark)
            due = max(due, last + POKE_GAP)
        return due, 0, idle, mark
    # after the reminder, or after its answer and what came later (a wait): only the fact is left
    top = max(nudged, mark)
    idle = max(top, sess.get("since") or 0, back)
    return min(idle + OPEN_FACT, max(top, back) + OPEN_STALE), 1, idle, mark


OPEN_NUDGE_TEXT = T("core.delegations.open_nudge",
                    "Task {id} is open, and you have been free for {mins} min. Done — say so in a result; waiting for "
                    "something — set `hub wait \"<what, where to look>\"`, the check will wake you itself; stuck — say "
                    "what is in the way; nothing to add — \"—\".")
OPEN_NUDGE_TRAIL = T("core.delegations.open_nudge_trail", "reminder: open, free for {mins} min without a wait")
OPEN_FACT_TRAIL = T("core.delegations.open_fact_trail",
                    "interim reply and {mins} min of silence — the hub decides the task")
NUDGED = T("core.delegations.nudged", "the core reminded it")
NOT_WOKEN = T("core.delegations.not_woken", "asleep, the core did not wake it")
OPEN_FACT_TEXT = T("core.delegations.open_fact",
                   "TIMEOUT {id}: task {id} has been silent for {mins} min after an interim reply ({name}, {how}): check "
                   "— done → close it (hub task done {id}), still relevant → nudge the executor (hub send {name} --about "
                   "{id} '<what is needed>'; asleep — hub session wake {name} --about {id} '<what is needed>'), not "
                   "needed → close it; do not write to the owner, the executor will report")
# the same fact to the session that set the task and closes it (closes_itself): a nudge only, no wake — the core lets
# only the owner, the hub or whoever raised it wake an executor that handed in (reducer._wake_who); a message to one
# that sleeps goes to whoever raised it, and the executor reports to this session, not to the owner
OPEN_FACT_SETTER = T("core.delegations.open_fact_setter",
                     "TIMEOUT {id}: task {id} has been silent for {mins} min after an interim reply ({name}, {how}): "
                     "check — done → close it (hub task done {id}), still relevant → nudge the executor (hub send {name} "
                     "--about {id} '<what is needed>'), not needed → close it")
NUDGES_TRAIL = T("core.delegations.nudges_trail", "reminders without an answer ({n}) — the hub decides the task")
NUDGES_FACT = T("core.delegations.nudges_fact",
                "TIMEOUT {id}: {name} is free, but there is no result — {mins} min in work, {n} reminders without an "
                "answer. Decide: hand it over again or ask the owner")
FROM_OWNER = T("core.delegations.from_owner", "the owner")
FROM_HUB = T("core.delegations.from_hub", "the hub")
NUDGE_TEXT = T("core.delegations.nudge",
               "Task {id} from {who} has waited {mins} min for an answer, and you are free. Answer with a result or a "
               "progress line: what is done and what next; stuck — say what is in the way.")
NUDGE_LAST = T("core.delegations.nudge_last",
               "Task {id} from {who} has waited {mins} min for an answer, and you are free. Answer with a result or a "
               "progress line: what is done and what next; stuck — say what is in the way. This is the last reminder: "
               "after it the hub decides the task.")
NUDGE_TRAIL = T("core.delegations.nudge_trail", "reminder {n}: free without a result")


def poke(st, d, ev, ctx, step, idle, mark):
    """The "open after reply" step: a reminder to the executor (a turn on it continues the task) or one fact to the hub.
    Nothing new for the owner."""
    name = d["session"]
    if step == 0:
        d["open_nudged"], d["open_nudge_mid"] = ev["ts"], f"m{ev['seq']}"
        d.pop("open_read", None)
        mins = round((ev["ts"] - idle) / 60)
        text = OPEN_NUDGE_TEXT.format(id=d["id"], mins=mins)
        ctx["new_message"](st, f"m{ev['seq']}", name, text, ev["ts"], origin=forms.ORIGIN_CORE, for_delegation=d["id"],
                           cause=forms.REMIND)
        trail(st, d["id"], BY_CORE, OPEN_NUDGE_TRAIL.format(mins=mins))
        return
    d["open_fact"] = True
    mins = round((ev["ts"] - mark) / 60)
    trail(st, d["id"], BY_CORE, OPEN_FACT_TRAIL.format(mins=mins))
    # the fact leads the hub to an action: check, then close or nudge; the owner hears from the executor, not the hub
    did = d["id"]
    how = NUDGED if d.get("open_nudged") else NOT_WOKEN   # a sleeping executor gets no reminder
    if closes_itself(st, d, st["sessions"].get(name)):   # the session that set it closes it, not the hub
        ctx["new_message"](st, f"m{ev['seq']}", d["for_session"],
                           OPEN_FACT_SETTER.format(id=did, mins=mins, name=name, how=how), ev["ts"],
                           origin=forms.ORIGIN_CORE, task=did, cause=forms.REMIND)
        return
    ctx["notify"](ev, OPEN_FACT_TEXT.format(id=did, mins=mins, name=name, how=how), task=did, cause=forms.REMIND)


def nudge_at(st, d, queued=None, now=None, kids=None):
    """The deadline of the next ladder step (NUDGES: reminders to the executor, the last step is a fact to the hub)
    or None."""
    n = d.get("nudges") or 0
    if n >= len(NUDGES):
        return None
    since = stuck(st, d, queued, now=now, kids=kids)
    return None if since is None else since + NUDGES[n]


def nudge(st, d, ev, ctx):
    """A ladder step: a reminder to the executor (a turn on it is the task's turn, the result is a reply, as for the
    task itself) or, on the last step, one fact to the hub, which decides (hand over again, ask the owner). Nothing
    new for the owner."""
    n = d["nudges"] = (d.get("nudges") or 0) + 1
    d["nudged_at"] = ev["ts"]
    name, mins = d["session"], round((ev["ts"] - d["since"]) / 60)
    if n >= len(NUDGES):
        trail(st, d["id"], BY_CORE, NUDGES_TRAIL.format(n=n - 1))
        if not d["timed_out"]:
            d["timed_out"] = True   # one fact to the hub: the 90-minute TIMEOUT is not needed after it
            ctx["notify"](ev, NUDGES_FACT.format(id=d["id"], name=name, mins=mins, n=n - 1), task=d["id"],
                          cause=forms.REMIND)
        return
    who = (FROM_OWNER if d["for"] else SESSION_WORD.format(name=d["for_session"]) if d.get("for_session") else FROM_HUB)
    text = (NUDGE_LAST if n == len(NUDGES) - 1 else NUDGE_TEXT).format(id=d["id"], who=who, mins=mins)
    ctx["new_message"](st, f"m{ev['seq']}", name, text, ev["ts"], origin=forms.ORIGIN_CORE, for_delegation=d["id"],
                       cause=forms.REMIND)
    trail(st, d["id"], BY_CORE, NUDGE_TRAIL.format(n=n))


def timeout(st, ev, ctx):
    """A delegation's deadline (timer.fired for a task): a ladder step if it is due, otherwise 90 minutes without a
    result, TIMEOUT to the hub."""
    d = st["delegations"].get(ev.get("entity"))
    if not d:
        return
    bg = d.get("bg_held")
    if bg and d["state"] not in BG_KEEP:
        d.pop("bg_held")   # stale (move drops it on the way out; a record from before BG_KEEP)
    elif bg and d["state"] in BG_HOLDING and _bg_due(bg) <= ev["ts"]:
        sess = st["sessions"].get(d["session"]) or {}
        # (a turn on other work that took the end of its background, bg_also, is not on it: its result may be no text,
        # which leaves the task as it was, so the held line goes out now and that turn's text, if any, follows it)
        on_it = sess.get("state") in ("busy", "dialog") and d["id"] in (sess.get("delegation"), *sess.get("also_tasks", []))
        if on_it and ev["ts"] < _held_at(bg) + BG_HOLD_MAX:
            # a turn on it is running (its background has just ended): that turn's result is the reply and carries the
            # held lines (_answered); a turn that ends with no text leaves them to go out BG_HOLD from now. Past
            # BG_HOLD_MAX they go now, mid-turn: that turn's result follows them as the continuation. A hold of an
            # older core has no held_at (_held_at reads ts): it keeps the ts it had, or the ceiling moves with the clock
            bg.setdefault("held_at", bg["ts"])
            bg["ts"] = ev["ts"]
            return
        d.pop("bg_held")
        # no turn on it (a stand left up, or the wake turn never came), or past the ceiling: the held results are the
        # reply (for a handed-in task, its continuation). It reaches whoever set it now: quiet counts from here, and the
        # reply is this event's (replied_seq) — the owner's page and Telegram show it as his task's reply (core/views.py).
        # Nothing left (only "—", or it gave every line to the setter itself: gave_held): a "—" — the task is handed in
        # all the same, and no "worked longer than 90 minutes" follows it
        lines = [x.strip() for x in _held_lines(bg) if x != HELD_MORE]
        if on_it:   # the turn still running that ends with one of them does not send it again (_answered)
            d["bg_released"] = {"lines": lines, "turn": sess.get("turn_seq") or 0}
        later = d["state"] != "working"
        move(st, d, "_followup" if later else "_answered", ev, ctx,
             first=_reply_out(st, d, bg["reply"] if lines else "—", ev, later), said="" if lines else "—")
        return
    held = d.get("held")
    if held and held["ts"] + MONITOR_HOLD <= ev["ts"]:
        d.pop("held")
        if d["state"] in ("replied", "stopped"):   # if closed, the held one is stale
            d["reply"], d["replied_seq"] = held["reply"], held["seq"]
            if d["reply"].strip() != "—":
                _mark_answer(d, held["ts"])   # a fresh result restarts the quiet countdown, like an ordinary reply
            trail(st, d["id"], d["session"], RESULT + d["reply"])
            move(st, d, "_followup", ev, ctx)
        return
    at = nudge_at(st, d, now=ev["ts"])
    if at is not None and at <= ev["ts"]:
        return nudge(st, d, ev, ctx)
    q = quiet(st, d, now=ev["ts"])
    if q and q[0] <= ev["ts"]:
        return poke(st, d, ev, ctx, *q[1:])
    if d["deadline"] <= ev["ts"] and d["state"] in ("working", "waiting-owner") and minihub.waiting_on(st, d):
        d["deadline"] = ev["ts"] + TIMEOUT_SECONDS   # a mini-hub waits for its executors: restart the deadline
        return
    if d["deadline"] <= ev["ts"] and decide(DELEGATION, d["state"], "_timeout", checker(st, d))[0] is not None:
        move(st, d, "_timeout", ev, ctx)


def done(st, ev, ctx):
    d = st["delegations"].get(ev.get("entity"))
    if not d:
        raise Rejected("no such delegation")
    move(st, d, "delegation.done", ev, ctx)
    who = ev["data"].get("sender") if ev["data"].get("channel") == "session" else BY_OWNER
    trail(st, d["id"], BY_CORE, CLOSED.format(who=who))


def pending(st, now=None):
    """Delegation deadlines for hubd: the nearest of a ladder step and 90 minutes without a result; for replied
    ones, the quiet step. Called on every tick of the core: the queue, the children of tasks and the latest reminder
    of each session are counted once for all tasks, not per task."""
    queued = {m["session"] for m in st["messages"].values() if m["state"] in ("queued", "typing")}
    kids = minihub.children(st)
    nudged_at = last_nudged(st)
    out = []
    for d in st["delegations"].values():
        # a handed-in task's too (_bg_hold); one at the owner's question keeps it for its next result, no timer
        bg = _bg_due(d["bg_held"]) if d.get("bg_held") and d["state"] in BG_HOLDING else None
        held = d["held"]["ts"] + MONITOR_HOLD if d.get("held") else None
        if d["state"] == "stopped":
            if held or bg:
                out.append((min(x for x in (held, bg) if x is not None), d["id"], None))
            continue
        if d["state"] == "replied":
            q = quiet(st, d, queued, now=now, kids=kids, nudged_at=nudged_at)
            at = [x for x in (q[0] if q else None, held, bg) if x is not None]
            if at:
                out.append((min(at), d["id"], None))
            continue
        if d["state"] not in ("working", "waiting-owner"):
            continue
        at = [x for x in (None if d["timed_out"] else d["deadline"], nudge_at(st, d, queued, now=now, kids=kids), bg)
              if x is not None]
        if at:
            out.append((min(at), d["id"], None))
    return out


def without_yes_note(d, context):
    """context without its own "Waiting for the owner's yes" line (the yes_note field; for old records, by the
    line's beginning)."""
    return "\n".join(x for x in (context or "").split("\n")
                     if not (x in d["yes_note"].split("\n") if isinstance(d.get("yes_note"), str)
                             else x.startswith(forms.YES_NOTE_HEADS)))


def open_task(st, name):
    """The session's latest unclosed delegation: (id, task text), to remind it after a restart."""
    def asker_alive(d):  # the asking session still exists, else nobody to answer (2026-10-03: a removed operator's task)
        asker = st["sessions"].get(d.get("for_session") or "")
        return not d.get("for_session") or (asker and asker["state"] not in ("removed", "closed", "failed"))
    mine = [d for d in st["delegations"].values() if d["session"] == name
            and d["state"] not in ENDED and asker_alive(d)]
    d = max(mine, key=born, default=None)
    if not d:
        return None, None
    # the "waiting for the owner's yes" note is stale: the tool was just connected
    context = without_yes_note(d, d["context"])
    if d.get("trimmed"):   # brought back from the archive: the core's record holds the beginning of the task text
        context = "\n".join(x for x in (context, TRIMMED.format(did=d["id"])) if x)
    return d["id"], task_text(d["words"], d["for"], context or None, d.get("for_session"), d.get("by"), d["id"],
                              minihub.boss(st, st["sessions"].get(name)), lang_word(st))


def archivable(st, before):
    """Delegations for the archive (hubd, the prune pass): handed in (reply or break) by executors removed before
    `before`; and done ones of such executors not trimmed yet (they stay done, only their texts are cut)."""
    out = []
    for d in st["delegations"].values():
        sess = st["sessions"].get(d["session"]) or {}
        if (d["state"] in ("replied", "stopped") or d["state"] == "done" and not d.get("trimmed")) \
                and sess.get("since", before) < before \
                and decide(DELEGATION, d["state"], "_archive", checker(st, d))[0] is not None:
            out.append(d["id"])
    return out


def archive(st, ev, data, ctx):
    """core.archived {ids}: delegations recorded by hubd go to the archive. The age is not recomputed (like `before`
    in core.pruned): journal readers get the same; one that no longer fits (back in work, executor alive) is
    skipped silently."""
    ids = data.get("ids")
    if not isinstance(ids, list):
        raise Rejected(T("core.delegations.archived_ids", "core.archived: ids — a list of task numbers"))
    for did in ids:
        d = st["delegations"].get(did) if isinstance(did, str) else None
        if d and decide(DELEGATION, d["state"], "_archive", checker(st, d))[0] is not None:
            move(st, d, "_archive", ev, ctx)
