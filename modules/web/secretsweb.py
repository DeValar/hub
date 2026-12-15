"""Settings -> Secrets (spec d2345345 §3.3): the owner puts secrets into the hub's vault (modules/secrets/vault.py),
changes, removes and copies them. The page passes the gates of every page action first (localhost, the tailnet owner,
Cloudflare Access, a paired phone through hub-connect; X-Hub on POST); then the tab's own PIN once the owner set one
(core/secretpin.py, spec d3609612) — the hub's own commands with the page's local token never ask for it.

- A value never comes to the page except as the answer of "copy": not in the list, not in the edit form.
- Values travel only where the encryption ends on this machine: this machine itself, the tailnet (WireGuard end to
  end) and the Hub app on a phone through hub-connect (modules/connect: TLS 1.3 from the phone to the hub's own TLS
  server, the phone pins the hub's key from the QR and shows a device certificate the hub signed; the hub-connect server
  and the direct path at home carry only ciphertext). Through Cloudflare Access or any other way they go neither way:
  TLS ends elsewhere, and secrets are passwords of other services. The list, sites, notes and removal work there; the
  page hides the value field and "Copy" (`values: false`), says which way it came (`via`), and the server refuses them
  all the same.
- The facts name the secret and what changed, never the value; the bodies of these requests are not logged."""
import json

from core import secretpin
from modules.secrets import vault

VALUES_VIA = ("local", "tailnet", "connect")   # an allowlist: a provider added later carries no values until named here


def refused(web, path):
    """The refusal of a value on a way that carries none: Cloudflare is named, any other way is "this way"."""
    key = "web.secrets.no_values_cloudflare" if path == "cloudflare" else "web.secrets.no_values_remote"
    return 403, json.dumps({"error": web.t(key), "key": key}, ensure_ascii=False)


def via(web, handler):
    """How this request came: "local", the remote provider's name (tailnet, cloudflare, connect), or "remote"."""
    from core import remote
    from modules.tailnet import access
    host, peer = handler.headers.get("Host"), handler.client_address[0]
    if access.local(host, peer, headers=handler.headers):
        return "local"
    got = remote.identify(web.state_dir, host, peer, handler.headers)   # the way only: the page's gate let it in
    return (got or {}).get("provider") or "remote"


def last_uses(web):
    """{name: the last hand-out} from the fold (core/reducer.py secrets_last); {} while the journal is being read."""
    got = web.tail.peek(lambda r: dict(r.state.get("secrets_last") or {}), web.READ_WAIT)
    return got if isinstance(got, dict) else {}


def status(web, handler):
    """GET /api/secrets: the vault's state, its secrets without values, and whether values may travel this way."""
    from modules.secrets import engine
    path = via(web, handler)
    state = vault.status(web.state_dir)
    try:
        shown = vault.items(web.state_dir) if state != "broken" else {}
    except vault.Error:
        state, shown = "broken", {}
    last = last_uses(web)
    # fields: 1 — this server knows fields of a secret's own (spec d3178582 §2.6): a page newer than the server it talks
    # to offers them only then, or its fields would be dropped by a server that does not read them
    out = {"state": state, "via": path, "values": path in VALUES_VIA, "on": engine.enabled(web.config()), "fields": 1,
           "items": [{**m, **({"last": last[n]} if n in last else {})} for n, m in sorted(shown.items())]}
    # the tab's PIN (core/secretpin.py, spec d3609612): "unset" — the tab works and burns red asking for one; once set,
    # the list only to a browser opened with it ("open", and the seconds it stays so: the tab's own clock), "locked" and
    # "broken" — no list. This GET is the tab's refresh: it does not stretch the time
    pin = secretpin.state()
    left = secretpin.opened(handler.headers) if pin == "set" else 0
    out["pin"] = {"unset": "unset", "broken": "broken"}.get(pin) or ("open" if left else "locked")
    out["cmd"] = command()   # "Forgot the PIN?" names this hub's own command
    if out["pin"] == "open":
        out["pin_left"] = left
    elif out["pin"] != "unset":
        out["items"] = []
        out["pin_wait"] = secretpin.wait()
    return out


def command():
    """`hub` of the main hub, `hub-<name>` of another one: the terminal command that sets the PIN again."""
    from core import instance
    return instance.command_name(instance.name())


def pin_refused(web):
    """A Secrets action of a browser the PIN has not opened (spec d3609612 §2.3)."""
    return 403, json.dumps({"error": web.t("web.secrets.pin_closed"), "code": "pin"}, ensure_ascii=False)


def pin_act(web, handler, body):
    """POST /api/secrets/pin {op: set|open|change|lock}: the tab's PIN. The PIN itself is never logged or answered."""
    from modules.web import signin
    op = body.get("op")
    secure = signin.secure(web, handler)
    st = secretpin.state()
    if op == "lock":
        secretpin.close(handler.headers)
        handler.cookie_once = secretpin.clear_cookie(secure)
        return 200, json.dumps({"ok": True})
    if op == "set":   # the first PIN: whoever the page lets in (the owner's choice, spec d3609612 §6); then it takes the current one
        if st != "unset":
            return 409, json.dumps({"error": web.t("web.secrets.pin_is_set"), "code": "pin"}, ensure_ascii=False)
        return _new(web, handler, body.get("new"), secure)
    if op not in ("open", "change"):
        return 400, json.dumps({"error": web.t("web.srv.no_action")}, ensure_ascii=False)
    if st == "broken":
        return 403, json.dumps({"error": web.t("web.secrets.pin_broken", cmd=command()), "code": "pin"},
                               ensure_ascii=False)
    if st == "unset":
        return 409, json.dumps({"error": web.t("web.secrets.pin_unset"), "code": "pin"}, ensure_ascii=False)
    if op == "change":
        if not secretpin.opened(handler.headers):
            return pin_refused(web)
        why = secretpin.fits(body.get("new"))   # a new one that will not do costs no try of the current one
        if why:
            return 400, json.dumps({"error": web.t(why, min=secretpin.MIN_LEN, max=secretpin.MAX_LEN)}, ensure_ascii=False)
    rec = secretpin.read()   # the record this try checks is the one the browser is opened under
    verdict, wait = secretpin.attempt(body.get("pin"), rec=rec)
    if verdict != "ok":
        if verdict == "uncounted":
            key, params = "web.secrets.pin_uncounted", {}
        elif verdict == "locked" or wait:
            key, params = "web.secrets.pin_locked", {"minutes": max(1, (int(wait) + 59) // 60)}
        else:
            key, params = "web.secrets.pin_wrong", {"count": secretpin.left_tries()}
        return (429 if verdict == "locked" else 403 if verdict == "wrong" else 503), json.dumps(
            {"error": web.t(key, **params), "code": "pin_wrong", "wait": wait}, ensure_ascii=False)
    if op == "change":
        return _new(web, handler, body.get("new"), secure)
    handler.cookie_once = secretpin.set_cookie(secretpin.open_one(rec), secure)
    return 200, json.dumps({"ok": True, "pin_left": secretpin.IDLE})


def _new(web, handler, pin, secure):
    """Write a new PIN (every opened browser is out) and open this one."""
    why = secretpin.fits(pin)
    if why:
        return 400, json.dumps({"error": web.t(why, min=secretpin.MIN_LEN, max=secretpin.MAX_LEN)}, ensure_ascii=False)
    rec = secretpin.set_pin(pin)
    handler.cookie_once = secretpin.set_cookie(secretpin.open_one(rec), secure)
    return 200, json.dumps({"ok": True, "pin_left": secretpin.IDLE})


def _err(web, e):
    """A refusal: the page's text, and the key with its parameters for `hub secret` to say it in its own language."""
    return {"error": web.t(e.key, **e.params), "key": e.key, "params": e.params}


def act(web, handler, body, own=False):
    """POST /api/secrets/<save|add|restore|remove|copy|start-over|install|pin>: (code, body as a JSON string).
    own — the hub's own command (`hub secret add`, `add --field`) with the page's local token: no PIN for it."""
    what = handler.path.rsplit("/", 1)[-1]
    if what == "pin":
        return pin_act(web, handler, body)
    # the PIN once set (spec d3609612 §2.3): one rule for every action, a browser it opened goes on and its time starts again
    if not (own and what in ("add", "field")) and secretpin.state() != "unset" \
            and not secretpin.opened(handler.headers, touch=True):
        return pin_refused(web)
    name = body.get("name")
    path = via(web, handler)
    remote_values = path not in VALUES_VIA
    try:
        if what == "save":
            password, login = body.get("password"), body.get("login")
            fields = body.get("fields")
            valued = isinstance(fields, list) and any(isinstance(f, dict) and "value" in f for f in fields)
            if remote_values and (password is not None or login not in (None, "") or valued):
                return refused(web, path)
            if body.get("new") and isinstance(name, str) and name in vault.items(web.state_dir):
                return 409, json.dumps({"error": web.t("web.secrets.exists", name=name)}, ensure_ascii=False)
            rev = body.get("rev") if isinstance(body.get("rev"), str) else None
            changed = vault.save(web.state_dir, name, password=password, login=login,
                                 sites=body.get("sites"), commands=body.get("commands"), note=body.get("note"),
                                 fields=fields, remove=body.get("remove"), renamed=body.get("renamed"),
                                 labels=body.get("labels"), rev=rev)
            if changed:
                web.put("secret.saved", None, {"item": name, "changed": changed})
            return 200, json.dumps({"ok": True, "changed": changed}, ensure_ascii=False)
        if what == "add":
            if remote_values:   # `hub secret add` comes from this machine; a way in VALUES_VIA may add too, others not
                return refused(web, path)
            return add(web, body)
        if what == "field":   # `hub secret add --field` (spec d3178582 §2.4): the same as add, into a field of its own
            if remote_values:
                return refused(web, path)
            return add(web, body, field=True)
        if what == "restore":   # the boxes move sealed: no value travels, so it works through Cloudflare too
            if not (isinstance(name, str) and isinstance(body.get("id"), str)
                    and vault.restore(web.state_dir, name, body["id"])):
                return 404, json.dumps({"error": web.t("web.secrets.no_version")}, ensure_ascii=False)
            web.put("secret.saved", None, {"item": name, "changed": ["value"], "restored": body["id"]})
            return 200, json.dumps({"ok": True})
        if what == "remove":
            if not (isinstance(name, str) and vault.remove(web.state_dir, name)):
                return 404, json.dumps({"error": web.t("cli.secrets.not_listed")}, ensure_ascii=False)
            web.put("secret.removed", None, {"item": name})
            return 200, json.dumps({"ok": True})
        if what == "copy":
            # any field of the secret; a field it does not have is refused, not answered with the password
            field = body.get("field") if isinstance(body.get("field"), str) else "password"
            if remote_values:
                return refused(web, path)
            if not (isinstance(name, str) and vault.NAME.match(name)):
                return 400, json.dumps({"error": web.t("cli.secrets.not_listed")}, ensure_ascii=False)
            from modules.secrets import engine
            value = vault.value(web.state_dir, name, field, fresh=engine.FRESH)   # a code: not one about to end
            web.put("secret.copied", None, {"item": name, "field": field, "via": path})
            return 200, json.dumps({"ok": True, "value": value}, ensure_ascii=False)
        if what == "start-over":
            if vault.status(web.state_dir) != "lost":   # only a vault whose key is lost goes aside
                return 409, json.dumps({"error": web.t("cli.secrets.not_lost")}, ensure_ascii=False)
            vault.start_over(web.state_dir)
            return 200, json.dumps({"ok": True})
        if what == "install":
            return install(web)
    except vault.Error as e:
        if e.key in ("cli.secrets.add_owner_parts", "cli.secrets.field_owner_parts", "cli.secrets.changed_meanwhile",
                     "cli.secrets.field_exists"):
            return 409, json.dumps(_err(web, e), ensure_ascii=False)
        if e.key in ("cli.secrets.no_field", "cli.secrets.not_listed", "cli.secrets.no_login") and what == "copy":
            return 404, json.dumps(_err(web, e), ensure_ascii=False)
        return (502 if e.key in ("cli.secrets.lost", "cli.secrets.key_store", "cli.secrets.no_lib",
                                 "cli.secrets.vault_broken", "cli.secrets.key_inside") else 400), \
            json.dumps(_err(web, e), ensure_ascii=False)
    except OSError as e:   # the disk (full, rights): the reason's kind, never a value
        return 502, json.dumps({"error": web.t("cli.secrets.disk", error=type(e).__name__)}, ensure_ascii=False)
    return 404, json.dumps({"error": web.t("web.srv.no_action")}, ensure_ascii=False)


def add(web, body, field=False):
    """`hub secret add` (spec d2441132): a session puts a value it read from a file into the vault. A new secret takes
    its sites and "into commands" from the command; an existing one only a new value, login or note — its sites and
    switch stay the owner's. The previous value goes into the history; the fact names the session and the file.
    field — `add --field` (spec d3178582 §2.4): the value goes into a field of the secret's own; a new field takes its
    kind and label from the command, an existing one keeps them (the owner's)."""
    from core import spool
    from modules.secrets import engine
    who, name, source = body.get("session"), body.get("name"), body.get("source")
    password = body.get("value") if field else body.get("password")
    key = body.get("key")   # the .env line or JSON field, apart from the path: a "#" in a path is a path
    if not engine.enabled(web.config()):
        return 403, json.dumps({"error": web.t("cli.secrets.off"), "key": "cli.secrets.off"}, ensure_ascii=False)
    if not (isinstance(who, str) and (who == "" or vault.NAME.match(who)) and isinstance(name, str)
            and isinstance(password, str) and isinstance(source, str) and len(source) <= 4096
            and (key is None or isinstance(key, str) and vault.KEY.match(key))
            and (not field or isinstance(body.get("field"), str))):
        return 400, json.dumps({"error": web.t("web.srv.secret_add_args"), "key": "web.srv.secret_add_args"},
                               ensure_ascii=False)
    was = {}   # the version this one replaced: whose it was and when (for the session's answer), under the vault's lock
    if field:
        one = {"key": body["field"], "value": password, **{k: body[k] for k in ("kind", "label") if k in body}}
        changed = vault.save(web.state_dir, name, fields=[one], sites=body.get("sites"), commands=body.get("commands"),
                             note=body.get("note"), owners_parts=True, replaced=was,
                             by={"who": who or ":terminal", "source": source, **({"key": key} if key else {})})
    else:
        changed = vault.save(web.state_dir, name, password=password, login=body.get("login"), sites=body.get("sites"),
                             commands=body.get("commands"), note=body.get("note"), owners_parts=True, replaced=was,
                             by={"who": who or ":terminal", "source": source, **({"key": key} if key else {})})
    out = {"ok": True, "new": "new" in changed, "changed": [c for c in changed if c != "new"], **({"was": was} if was else {})}
    if changed:
        spool.put(web.spool, "secret.saved", who or None,
                  {"item": name, "changed": changed, "by": "session" if who else "terminal", "source": vault._cut(source, vault.SOURCE_MAX),
                   **({"key": key} if key else {}), "channel": "web", "owner": False}, src="web")
    return 200, json.dumps(out, ensure_ascii=False)


def install(web):
    """"Install": cryptography into `<state>/pylib` with the hub's interpreter (a hub from git; the package carries it)."""
    import platforms
    from core import cryptolib
    cmd = cryptolib.install_command(web.state_dir, minimum=cryptolib.AEAD_MIN)
    try:
        done = platforms.current.run(cmd, 600, capture_output=True, text=True)
    except (OSError, ValueError) as e:
        return 502, json.dumps({"error": web.t("web.secrets.install_failed", error=type(e).__name__)}, ensure_ascii=False)
    if done.returncode != 0:
        tail = ((done.stderr or done.stdout or "").strip().splitlines() or [""])[-1][:200]
        return 502, json.dumps({"error": web.t("web.secrets.install_failed", error=tail)}, ensure_ascii=False)
    return 200, json.dumps({"ok": True, "state": vault.status(web.state_dir)})
