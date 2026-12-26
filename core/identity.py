"""One session under different addresses: name, sessionId, pid, tmux pane, socket."""
from core import i18n, langdata

KINDS = ("sid", "pid", "pane", "sock")
FIELDS = {"session_id": "sid", "pid": "pid", "pane": "pane", "socket": "sock"}


def remember(state, name, data):
    """Remember the session's addresses from the event data; the session's older addresses of the same kind are forgotten."""
    aliases = state["aliases"]
    for field, kind in FIELDS.items():
        value = data.get(field)
        if value in (None, ""):
            continue
        for key in [k for k, v in aliases.items() if v == name and k.startswith(kind + ":")]:
            del aliases[key]
        aliases[f"{kind}:{value}"] = name


def resolve(state, address):
    """Session name by any address, or None."""
    address = str(address).strip()
    if address in state["sessions"] and state["sessions"][address].get("state") != "removed":
        return address
    if f"was:{address}" in state["aliases"]:  # the former name of a renamed session
        return state["aliases"][f"was:{address}"]
    gone = state["sessions"].get(address)
    up = gone and gone.get("raised_by")
    if up and resolve(state, up):  # a departed executor — to whoever raised it (release 2)
        return resolve(state, up)
    if address in state["sessions"]:
        return address
    if address.startswith("uds:"):
        address = "sock:" + address[4:]
    if address.startswith("name:"):
        name = address[5:]
        return name if name in state["sessions"] else None
    if address.split(":", 1)[0] in KINDS:
        return state["aliases"].get(address)
    for kind in KINDS:
        name = state["aliases"].get(f"{kind}:{address}")
        if name:
            return name
    return None


HUB_WORDS = ("hub", *langdata.words("words", "hub"))   # the hub's name in any language with data


def address(state, to):
    """Address → session name: like resolve, plus "hub" (and its Russian form) — the hub session, whatever it is called:
    this is what the skills teach (`hub send hub`, `hub tools grant hub …`). No such session — None."""
    to = str(to or "").strip()
    name = resolve(state, to) if to else None
    if name is None and to.casefold() in HUB_WORDS:
        name = next((n for n, s in state["sessions"].items() if s.get("kind") == "hub" and s.get("state") != "removed"), None)
    return name


def unknown(state, to):
    """The words of a command that names no session: with the names close to it, if there are any."""
    live = sorted(n for n, s in state["sessions"].items() if s["state"] not in ("removed", "closed", "failed"))
    near = [n for n in live if to.split("-")[0] in n][:5]
    return i18n.t("cli.send.to_unknown_near", name=to, near=", ".join(near)) if near else i18n.t("cli.send.to_unknown", name=to)


def job_session(state, to, me=None):
    """Whom `hub schedule add --session` and `hub schedule retarget` name: "hub" is the hub session, a former name is the
    session it became. No such session or a removed one ends the command with the reason: the core accepts such a job (old
    journals hold them) and pauses it when it is due, and the work is not done. An executor waiting in the queue is no
    session yet, its job may come first; a removed one is not whoever raised it (as it is for a message). A session that
    names itself (me) is there."""
    to = to.strip()
    name = known(state, to)
    if (state["sessions"].get(name) or {}).get("state") not in (None, "removed"):
        return name
    if to == me or to in (state.get("runs") or {}):
        return to
    raise SystemExit(unknown(state, to))


def known(state, to):
    """The session a `--session` of the schedule's commands means; one on record, a removed one too, is itself, and a name
    nobody has stays as written (an old job may bear it)."""
    return to if to in state["sessions"] else address(state, to) or to


def job_set(state, jobs, scope=None):
    """The fact of `hub schedule apply`: the set as it is written, the sessions of its jobs and of its scope read as `list`
    reads them (known). What is not a list of jobs, or not a name, goes on to the core as it is: it says what is wrong."""
    def named(job):
        to = job.get("session") if isinstance(job, dict) else None
        return {**job, "session": known(state, to.strip())} if isinstance(to, str) and to.strip() else job
    return {"jobs": [named(j) for j in jobs] if isinstance(jobs, list) else jobs,
            "scope": {"session": known(state, scope)} if scope else {}}
