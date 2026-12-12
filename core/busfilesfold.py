"""The fold's part of files over the hub bus (spec bus-files): which files a request carries, where each of them is,
and what the session that sent or got them hears. The bytes and the keys are never here (core/busfiles.py); a file's
record names its id, name, sizes, kind and hash.

The sender's files — `bus["files_out"][id]`: asked (the request carries it: its sealed copy lies in serve/), sent (the
letter went: the transport gives it to the receiver's pipe), and then taken, refused, expired, withdrawn or dropped
(nothing went: the request was declined or never sent) — the daemon removes the copy then. The receiver's files —
`bus["files_in"]["<fp>-<id>"]`: pending (the transport asks the relay for it), ready (in attachments/) or failed.
"""
import re

from core import busfiles
from core.coretext import T

ATTACH_KEYS = {"id", "name", "size", "padded", "parts", "type", "sha256", "checked"}
GONE = ("taken", "refused", "expired", "withdrawn", "dropped")   # the sender holds the file no more
CODES = {
    "files_off": T("core.busfiles.files_off", "files_off: files over the bus are off on this hub (Settings → External "
                                              "hubs → Files)"),
    "relay_no_files": T("core.busfiles.relay_no_files", "relay_no_files: the relay of this hub carries no files (an "
                                                        "older relay) — send the text without files, or a link"),
    "old_hub": T("core.busfiles.old_hub", "old_hub: the hub {name} has a core without files — send a link, or ask its "
                                          "owner to update"),
    "not_attached": T("core.busfiles.not_attached", "not_attached: {id} carries no files for the hub {name} — files go "
                                                    "only with the request written for that hub (hub send liaison --to "
                                                    "{name} --attach …)"),
    "files_gone": T("core.busfiles.files_gone", "files_gone: the files of {id} are not here any more — attach them "
                                                "again"),
}
TOLD = {
    "refused": T("core.busfiles.told_refused", "The hub {contact} did not take the file {name} ({out}): {code}."),
    "expired": T("core.busfiles.told_expired", "The hub {contact} did not confirm the file {name} ({out}) in 7 days — the "
                                               "copy is removed."),
    "late": T("core.busfiles.told_late", "The hub {contact} has taken the file {name} ({out}) after all."),
}


def on(bus):
    """Files over the bus: on unless the owner turned them off (Settings → External hubs → Files)."""
    return not bus.get("files_off")


def send_code(bus, contact, effective_v):
    """Why a letter with files cannot go to this contact now (None — it can): off here, the relay without pipes, the
    contact's core without files."""
    if not on(bus):
        return "files_off"
    if ((bus.get("relay") or {}).get("bus_v") or 1) < 3:
        return "relay_no_files"
    if effective_v < 3:
        return "old_hub"
    return None


def attach_refusal(bus, attach):
    """The records a request's files came with (the CLI or the page made them: busfiles.prepare): their form only —
    a record any process may write is not trusted for more; the daemon finds the sealed copy by the id or refuses."""
    if not (isinstance(attach, list) and 0 < len(attach) <= busfiles.FILES_MAX):
        return T("core.busfiles.attach_count", "--attach: 1 to {most} files").format(most=busfiles.FILES_MAX)
    total = 0
    for r in attach:
        if not (isinstance(r, dict) and set(r) == ATTACH_KEYS and isinstance(r["id"], str)
                and re.fullmatch(r"[0-9a-f]{32}", r["id"]) and busfiles.name_ok(r["name"])
                and type(r["size"]) is int and 0 < r["size"] <= busfiles.FILE_MAX
                and r["padded"] == busfiles.padme(r["size"]) and r["parts"] == busfiles.parts_of(r["padded"])
                and r["type"] in busfiles.TYPES and isinstance(r["sha256"], str)
                and re.fullmatch(r"[0-9a-f]{64}", r["sha256"]) and type(r["checked"]) is bool):
            return T("core.busfiles.attach_form", "--attach: a file's record is not of the core's form")
        if r["id"] in (bus.get("files_out") or {}) and not _free(bus, r["id"]):
            return T("core.busfiles.attach_again", "--attach: this file is attached to another request already")
        total += r["size"]
    if total > busfiles.FILE_MAX:
        return T("core.busfiles.attach_total", "too_big: the files of one letter are over 1 GiB together — send them in "
                                               "two letters")
    if len({r["id"] for r in attach}) != len(attach):
        return T("core.busfiles.attach_form", "--attach: a file's record is not of the core's form")
    return None


def _free(bus, fid):
    """A file of the owner's words the core refused before they went (a key-like text he then confirmed): the words
    asked again take the same sealed file."""
    r = bus["files_out"][fid]
    own = (bus.get("out") or {}).get(r.get("msg") or "") or {}
    return r.get("state") == "asked" and own.get("status") == "refused" and own.get("press")


def attached(bus, mid, contact, fp, attach, ts):
    """The request mN carries these files for this contact: each is the request's, nobody else's."""
    out = bus.setdefault("files_out", {})
    for n, r in enumerate(attach, 1):
        out[r["id"]] = {**{k: r[k] for k in ATTACH_KEYS}, "n": n, "msg": mid, "contact": contact, "fp": fp, "ts": ts,
                        "state": "asked"}


def of_request(bus, mid, skip=()):
    """The files of request mN still to send (`skip` — their numbers the owner left out), in their order; None — the
    request carries none."""
    rows = sorted((r for r in (bus.get("files_out") or {}).values() if r.get("msg") == mid), key=lambda r: r["n"])
    if not rows:
        return None
    return [r for r in rows if r["n"] not in skip]


def to_out(rows):
    """The files an outgoing message carries: their records (no keys), in order."""
    return [{k: r[k] for k in ("id", "name", "size", "padded", "parts", "type", "sha256", "checked", "n")} for r in rows]


def sent(bus, o, ts, exp):
    """The letter went (core.bus_out): its files wait for the receiver's pipe until the letter's term."""
    for f in o.get("files") or []:
        r = (bus.get("files_out") or {}).get(f["id"])
        if r is not None and r.get("state") == "asked":
            r.update(state="sent", out=o.get("_oid"), sent=ts, exp=exp)


def _tell(st, ev, r, what, code=None, k="f"):
    """The session that sent the file hears its fate (taken — nothing: a line on the page is enough)."""
    from core import busstate
    bus = busstate._bus(st)
    o = (bus.get("out") or {}).get(r.get("out") or "") or {}
    who = busstate.whose(o)
    if who:
        busstate._say(st, ev, who, TOLD[what].format(contact=r["contact"], name=r["name"], out=r.get("out") or "",
                                                     code=code or ""), k)


def outcome(st, ev, data, actions):
    """A files' outcome a contact's hub sent (core.bus_files_outcome): taken or refused — of our letter `of` to that
    very hub, each id one of that letter's (else nothing changes: a line in the journal); withdrawn — the sender of a
    letter we got holds its files no more (the receiver's side)."""
    from core import busstate
    bus = busstate._bus(st)
    kind, of, fp = data.get("kind"), data.get("of"), data.get("hub")
    if kind == "files_withdrawn":
        return withdrawn(st, ev, data, actions)
    oid = next((k for k, o in bus["out"].items() if o.get("kind") == "message" and o.get("id") == of
                and o.get("fp") == fp), None)
    mine = {f["id"] for f in (bus["out"].get(oid) or {}).get("files") or []}
    ids = data.get("ids") if isinstance(data.get("ids"), list) else []
    if oid is None or not ids or not set(ids) <= mine:
        return T("core.busfiles.not_ours", "a files' outcome for files of a letter this hub did not send that hub")
    gone = []
    for fid in ids:
        r = bus["files_out"].get(fid)
        if r is None:
            continue
        if kind == "files_taken" and r.get("state") == "sent":
            r.update(state="taken", done=ev["ts"])
            gone.append(fid)
        elif kind == "files_taken" and r.get("state") == "expired":   # its confirmation came late: taken after all
            r.update(state="taken", done=ev["ts"])
            _tell(st, ev, r, "late", k=f"f{r['n']}")
        elif kind == "files_refused" and r.get("state") == "sent":
            r.update(state="refused", code=data.get("code"), done=ev["ts"])
            gone.append(fid)
            _tell(st, ev, r, "refused", data.get("code"), k=f"f{r['n']}")
    if gone:
        actions.append({"do": "bus_files_drop", "session": None, "ids": gone})
    return None


def ended(st, ev, kind, data, actions):
    """The daemon's word on our copies: dropped (the request will never go — nothing goes out) or expired (the letter's
    term passed with no word from the receiver — the session hears «not confirmed»)."""
    from core import busstate
    bus = busstate._bus(st)
    ids = data.get("ids") if isinstance(data.get("ids"), list) else []
    if kind == "core.bus_files_dropped":
        dropped(bus, ids, actions, data.get("why") or "old")
        return None
    gone = []
    for fid in ids:
        r = (bus.get("files_out") or {}).get(fid)
        if r is not None and r.get("state") == "sent":
            r.update(state="expired", done=ev["ts"])
            gone.append(fid)
            _tell(st, ev, r, "expired", k=f"f{r['n']}")
    if gone:
        actions.append({"do": "bus_files_drop", "session": None, "ids": gone})
    return None


def withdrawn(st, ev, data, actions):
    """The sender of a letter we got holds these files no more (it turned files off, or their term passed there): each
    still pending fails `withdrawn` — nothing is asked of the relay any more, the readers of the letter hear it."""
    from core import busstate
    bus = busstate._bus(st)
    ids = data.get("ids") if isinstance(data.get("ids"), list) else []
    item = next((x for x in bus["inbox"].values() if x.get("id") == data.get("of") and x.get("fp") == data.get("hub")),
                None)
    keys = [key_of(data.get("hub"), fid) for fid in ids]
    if item is None or not set(keys) <= set(item.get("files") or []):
        return T("core.busfiles.not_ours_in", "a withdrawal of files that letter did not offer")
    for k in keys:
        r = bus["files_in"].get(k)
        if r is not None and r.get("state") == "pending":
            _failed(st, ev, k, "withdrawn", actions)
    return None


# --- the receiver ----------------------------------------------------------------------------------------------------

LATE_CAME = T("core.busfiles.late_came", "Files to {inbox} of the hub {contact} came (the words came before them):")
LATE_FAILED = T("core.busfiles.late_failed", "Files to {inbox} of the hub {contact} did not come:")
WHY = {"files_off": T("core.busfiles.why_off", "files are off on this hub"),
       "files_full": T("core.busfiles.why_full", "over this hub's limit of disk for files"),
       "bad_files": T("core.busfiles.why_bad", "the file came damaged (its hash or a part did not check)"),
       "expired": T("core.busfiles.why_expired", "the term ended before the transfer did"),
       "withdrawn": T("core.busfiles.why_withdrawn", "the sender's hub withdrew it"),
       "no_key": T("core.busfiles.why_no_key", "the file's key is lost on this hub")}
WAITING = {"moving": T("core.busfiles.moving", "being received: {done}%; it comes by itself"),
           "offline": T("core.busfiles.offline", "the hub {contact} is not online now; it comes when both hubs are "
                                                 "online (until {until})"),
           "day": T("core.busfiles.day", "the relay's daily limit; the transfer goes on tomorrow"),
           "asked": T("core.busfiles.asked", "asked of the relay; it comes by itself")}


def key_of(fp, fid):
    return f"{fp}-{fid}"


def rows(bus, item):
    """The records of an item's files, in the letter's order, with the words for a failed or a waiting one."""
    import time
    out = []
    for r in ((bus.get("files_in") or {}).get(k) for k in item.get("files") or []):
        if not r:
            continue
        w = r.get("why") or {"code": "asked"}
        out.append({**r, "code": WHY.get(r.get("code"), r.get("code")),
                    "why": WAITING[w["code"]].format(done=w.get("done", 0), contact=r["contact"],
                                                     until=time.strftime("%d.%m", time.gmtime(r.get("exp") or 0)))})
    return out


def pending(bus, bid):
    item = (bus.get("inbox") or {}).get(bid) or {}
    return any(r.get("state") == "pending" for r in rows(bus, item))


def offered(st, ev, bid, item, data, actions):
    """A letter offers files: a record each, pending — the daemon promises the disk and the transport asks the relay;
    files off on this hub — each fails at once and the sender hears it."""
    from core import busstate
    bus = busstate._bus(st)
    ins = bus.setdefault("files_in", {})
    keys = []
    for n, f in enumerate(data.get("files") or [], 1):
        k = key_of(data.get("hub"), f.get("id"))
        if k in ins:   # a file id the hub offered before: the first offer stands
            continue
        ins[k] = {**{x: f.get(x) for x in ("id", "name", "size", "padded", "parts", "type", "sha256")},
                  "fp": data.get("hub"), "n": n, "inbox": bid, "contact": item["contact"], "exp": data.get("exp"),
                  "ts": ev["ts"], "state": "pending"}
        keys.append(k)
    item["files"] = keys
    if not on(bus):
        for k in keys:
            _failed(st, ev, k, "files_off", actions, quiet=True)
    elif keys:
        actions.append({"do": "bus_files_fetch", "session": None, "inbox": bid})


def _failed(st, ev, k, code, actions, quiet=False):
    from core import busstate
    bus = busstate._bus(st)
    r = bus["files_in"][k]
    r.update(state="failed", code=code, done=ev["ts"])
    # the sender hears every refusal but its own withdrawal (bus_files_outcome skips it); what it left here goes
    actions.append({"do": "bus_files_outcome", "session": None, "inbox": r["inbox"]})
    if not quiet:
        _late(st, ev, r)


def file_fact(st, ev, kind, data, actions):
    """The daemon's word on a file we take: ready (in attachments/, its path and kind), failed (why), or the letter's
    hold released (all its files decided, or two minutes passed) — the letter goes to its reader then."""
    from core import busstate
    bus = busstate._bus(st)
    if kind == "core.bus_files_release":
        item = bus["inbox"].get(data.get("inbox") or "")
        if item is None or not item.get("files_hold"):
            return T("core.busfiles.not_held", "this letter is not held for its files")
        item.pop("files_hold")
        item["released"] = ev["ts"]
        for k, w in (data.get("why") or {}).items():   # what the daemon knew of each file still on its way
            r = (bus.get("files_in") or {}).get(k)
            if r is not None and r.get("state") == "pending" and isinstance(w, dict) and w.get("code") in WAITING:
                r["why"] = {"code": w["code"], **({"done": w["done"]} if type(w.get("done")) is int else {})}
        busstate._route(st, ev, data["inbox"], item)
        return None
    k = data.get("key")
    r = (bus.get("files_in") or {}).get(k or "")
    if r is None or r.get("state") != "pending":
        return T("core.busfiles.not_pending", "no such file waiting")
    if kind == "core.bus_file_failed":
        _failed(st, ev, k, data.get("code") if data.get("code") in WHY else "bad_files", actions)
        return None
    r.update(state="ready", path=data.get("path"), kind=data.get("kind"), done=ev["ts"])
    actions.append({"do": "bus_files_outcome", "session": None, "inbox": r["inbox"]})
    _late(st, ev, r)
    return None


def _late(st, ev, r):
    """A file decided after its letter went to its readers: each of them hears it in the same frame — every session the
    letter was passed to, else the liaison while it still holds it; the owners' chat shows it on the page. A letter
    still held, or not given to anyone yet (a card, muted), tells no one: its readers get the files with it."""
    from core import busstate, coretext, liaison
    bus = busstate._bus(st)
    item = bus["inbox"].get(r["inbox"]) or {}
    if item.get("files_hold") or not (item.get("passed_to") or item.get("message")):
        return
    head = (LATE_CAME if r["state"] == "ready" else LATE_FAILED).format(inbox=r["inbox"], contact=r["contact"])
    shown = next(x for x in rows(bus, item) if x["id"] == r["id"] and x["fp"] == r["fp"])
    for i, to in enumerate(dict.fromkeys(item.get("passed_to") or [])):
        busstate._say(st, ev, to, coretext.join(head, "\n", liaison.files_block([shown])), f"r{r['n']}{i}")
    if not item.get("passed_to") and item.get("outcome") is None:
        busstate._say(st, ev, liaison.NAME, coretext.join(head, "\n", liaison.files_block([shown], liaison=True)),
                      f"r{r['n']}")


def waiting_why(status):
    """What the core knows of a file still on its way (the transport's last word in its pipe folder): only what it saw
    — the pipe under way, the sender not online, the relay's day."""
    if status.get("day_limit"):
        return {"code": "day"}
    if status.get("got"):
        return {"code": "moving", "done": int(100 * status["got"] / max(1, status.get("of") or 1))}
    if status.get("online") is False:
        return {"code": "offline"}
    return {"code": "asked"}


def told(bus, data):
    """A files' outcome letter is sealed: these files' fate is on its way to their sender."""
    for k in data.get("files_told") or []:
        r = (bus.get("files_in") or {}).get(k)
        if r is not None:
            r["told"] = True
    for fid in data.get("withdrawn_told") or []:
        r = (bus.get("files_out") or {}).get(fid)
        if r is not None:
            r["told"] = True


def switch(st, ev, on_, actions):
    """The owner turns Files on or off (both ways). Off: requests not sent yet lose their files here, quietly (the
    other hub never knew of them); files already offered are withdrawn — their receivers hear it; files we were taking
    are refused — their senders hear it."""
    from core import busstate
    bus = busstate._bus(st)
    if on_:
        bus.pop("files_off", None)
        return
    bus["files_off"] = True
    out = bus.get("files_out") or {}
    dropped(bus, sorted(fid for fid, r in out.items() if r.get("state") == "asked"), actions, "files_off")
    gone = sorted(fid for fid, r in out.items() if r.get("state") == "sent")
    for fid in gone:
        out[fid].update(state="withdrawn", code="files_off", done=ev["ts"])
    if gone:
        actions.append({"do": "bus_files_withdraw", "session": None, "ids": gone, "code": "files_off"})
    for k, r in sorted((bus.get("files_in") or {}).items()):
        if r.get("state") == "pending":
            _failed(st, ev, k, "files_off", actions)


def due(st, now, basis_age):
    """The timers of our copies: a sent file past its letter's term — expired; a file whose request can no longer go
    (the core's own request refused, or the request a day old with no message on the way) — dropped."""
    bus = st.get("bus") or {}
    out = bus.get("files_out") or {}
    outs = bus.get("out") or {}
    expired = sorted(fid for fid, r in out.items() if r.get("state") == "sent" and (r.get("exp") or 0) <= now)
    going = {f["id"] for o in outs.values() if o.get("status") != "refused" for f in o.get("files") or []}
    drop = []
    for fid, r in sorted(out.items()):
        if r.get("state") != "asked":
            continue
        own = outs.get(r.get("msg") or "")   # a request the core sends itself: its own outgoing record
        # the owner's words refused for a key-like text wait for his yes with the same sealed files (_free): a day
        held = own is not None and own.get("press") and own.get("code") == "secret" \
            and now - (own.get("done") or 0) <= basis_age
        if (own is not None and own.get("status") == "refused" and not held) or (
                own is None and now - (r.get("ts") or 0) > basis_age and fid not in going):
            drop.append(fid)
    facts = []
    if expired:
        facts.append(("core.bus_files_expired", {"ids": expired}))
    if drop:
        facts.append(("core.bus_files_dropped", {"ids": drop, "why": "not_sent"}))
    return facts


def prune(bus, ts, keep):
    """The records of files whose letter the fold no longer keeps (the hourly prune): a decided file we got goes with
    its item of the inbox; a file we hold no more goes with its outgoing record, at least `keep` after its fate."""
    inbox, outs = bus.get("inbox") or {}, bus.get("out") or {}
    ins = bus.get("files_in") or {}
    for k in [k for k, r in ins.items() if r.get("state") != "pending" and r.get("inbox") not in inbox]:
        del ins[k]
    out = bus.get("files_out") or {}
    for fid in [f for f, r in out.items() if r.get("state") in GONE and r.get("out") not in outs
                and (r.get("done") or r.get("ts") or 0) + keep < ts]:
        del out[fid]


def dropped(bus, ids, actions, why):
    """Files that will never go (the request declined or old, the files turned off before sending): the copies go;
    nothing goes out — the receiver never knew of them."""
    gone = []
    for fid in ids:
        r = (bus.get("files_out") or {}).get(fid)
        if r is not None and r.get("state") == "asked":
            r.update(state="dropped", code=why)
            gone.append(fid)
    if gone:
        actions.append({"do": "bus_files_drop", "session": None, "ids": gone})
    return gone
