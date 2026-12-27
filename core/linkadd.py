"""A plugin of Claude Code or Codex by a GitHub link, from the page (spec d3825777): the owner pastes the link into the
"Tools" panel (or the search of Settings -> Plugins), the core reads the repo and says what is in it and what it may run;
one press installs it and gives it to that session. The same steps as `hub marketplace add` -> `install` -> `hub tools
grant`, bound to what was shown.

- peek — reading only: a bare clone into a temporary folder under <state>/marketplaces (removed at the end), read by
  core/marketplace._read (every format `add` takes). hub.json, the connected catalogs, the installs and the journal are
  untouched, even when the source is already connected (no update of it). An entry's code is read from the same clone
  (`./path`); an external one only when asked for (`entry`) and only from github.com or https.
- install — on the owner's press: the catalog is connected (marketplaces.add with expect: a catalog at another commit is
  not connected) or updated, then the entry is installed exactly at the code commit shown, and the hash of its whole
  rights list (mpinstall.rights_hash: every line in full, scripts sealed with their contents) must be the one shown —
  otherwise mpinstall.Changed and nothing is written. The grant is the page server's (modules/web/linkweb.py): the
  owner's tools.granted with the fingerprint the core checks (toolsuggest.shown_fp).
- lone — a catalog connected by this path (`via: "link"`) that holds one entry and nothing installed: removed with its
  last plugin (the owner's choice in the spec).

Only `type: skillset` (a plugin of Claude Code or Codex) goes this way: a page plugin of the hub is installed after a
code review in Settings -> Plugins, a module by its command."""
import contextlib
import os
import re
import tempfile
import time

from core import catalog, codestore, engineplugins, i18n, marketplace, marketplaces, mpinstall, toolsuggest

LINK = re.compile(r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/([A-Za-z0-9._-]+?)"
                  r"(?:\.git)?(?:/tree/([^/?#\s]+)(?:/([^?#\s]*))?)?/?(?:[?#]\S*)?", re.I)
PEEK = ".peek-"        # the temporary folders of a look (marketplace.store_root): one per request
STALE = 3600           # a look's folder older than this was left by a broken request: the next look removes it
SHOWN = 40             # names of one kind (skills, commands, servers) in an answer; the count is whole
HUB_PLUGIN = "hub-plugin.json"


class Refused(RuntimeError):
    """The words for the owner: the link cannot be read or installed this way, and why."""


def parse(text):
    """A GitHub link -> {repo: owner/name, ref, path}: `…/tree/<branch>/<folder>` names the branch and a plugin's folder.
    Anything else — Refused."""
    m = LINK.fullmatch(str(text or "").strip())
    if not m or not m[2].strip("."):
        raise Refused(i18n.t("core.linkadd.not_github"))
    path = (m[4] or "").strip("/") or None
    if path and (marketplace._path(path) is None):
        raise Refused(i18n.t("core.linkadd.not_github"))
    return {"repo": f"{m[1]}/{m[2]}", "ref": m[3], "path": path}


def source(repo):
    """The git address of owner/name (tests replace it with a folder)."""
    return f"https://github.com/{repo}.git"


def _external(url):
    """An entry's own source a look may read: GitHub or another https address — never ssh, a local path or a helper."""
    return isinstance(url, str) and url.lower().startswith("https://") and not codestore.is_local(url)


@contextlib.contextmanager
def _scratch(state_dir):
    """A temporary folder of one look, under the catalogs' root (not /tmp: the same disk, the limits count there)."""
    base = marketplace.store_root(state_dir)
    os.makedirs(base, exist_ok=True)
    now = time.time()
    for name in os.listdir(base):
        path = os.path.join(base, name)
        try:
            if name.startswith(PEEK) and now - os.path.getmtime(path) > STALE:
                codestore.remove(path)
        except OSError:
            pass
    tmp = tempfile.mkdtemp(prefix=PEEK, dir=base)
    try:
        yield tmp
    finally:
        codestore.remove(tmp)


def _branch(state_dir, name, rec):
    """The branch a connected catalog is read by: its ref, else the default branch its clone points at."""
    if rec.get("ref"):
        return rec["ref"]
    r = codestore.git(f"--git-dir={marketplace._repo(state_dir, name)}", "symbolic-ref", "--short", "HEAD")
    return r.stdout.strip() if not r.returncode else None


def _connected(state_dir, cfg, url, ref):
    """(name, record) of the catalog connected from this source, or (None, {}); a link to another branch than the one it
    is read by — Refused: an install would quietly take the other version."""
    mps = marketplaces._catalogs(cfg)
    name = next((n for n, m in mps.items() if marketplaces.same(m.get("source"), url)), None)
    if name is None:
        return None, {}
    have = _branch(state_dir, name, mps[name])
    if ref and have and ref != have:
        raise Refused(i18n.t("core.linkadd.other_branch", name=name, have=have, ref=ref))
    return name, mps[name]


def peek(state_dir, cfg_path, text, entry=None, st=None, session=None):
    """What the link holds -> {kind, repo, at, catalog, entries, skipped, others}: kind "plugins" (entries of Claude
    Code or Codex plugins), "hub-plugin" (a page plugin of the hub: Settings -> Plugins), "none" (why). st — the core's
    state for who has what (None — nobody) and the language of hubd's catalog (catalog_lang). Nothing is written."""
    p = parse(text)
    url = source(p["repo"])
    cfg = catalog.read_settings(cfg_path)
    known, rec = _connected(state_dir, cfg, url, p["ref"])
    with _scratch(state_dir) as tmp:
        repo = os.path.join(tmp, codestore.REPO_DIR)
        try:
            commit, _ = codestore.fetch_capped(repo, url, p["ref"] or rec.get("ref"), marketplace.LIMITS["clone"])
        except RuntimeError as e:
            raise Refused(i18n.t("core.linkadd.no_repo", repo=p["repo"], error=str(e)[:300])) from None
        base = {"repo": p["repo"], "ref": p["ref"], "at": commit}
        try:
            cat = marketplace._read(repo, commit, marketplaces.is_official(url))
        except marketplace.Invalid as e:
            hub = marketplace._blob(repo, commit, HUB_PLUGIN) is not None
            return {**base, "kind": "hub-plugin"} if hub else {**base, "kind": "none", "why": str(e)[:400]}
        _free(cfg, known, cat["name"], url)
        look = {"tmp": tmp, "repo": repo, "url": url, "commit": commit, "cfg": cfg, "name": known or cat["name"],
                "lang": i18n.known((st or {}).get("catalog_lang"))}
        rows, entry = _rows(look, cat, p["path"], entry, st, session)
        return {**base, "kind": "plugins" if rows else "none",
                **({} if rows else {"why": i18n.t("core.linkadd.no_plugin")}),
                "catalog": {"name": look["name"], "format": cat.get("format", "hub"), "connected": known is not None,
                            "official": marketplaces.is_official(url), "builtin": bool(rec.get("builtin"))},
                "open": entry if any(r["name"] == entry for r in rows) else None,
                "entries": rows, "others": len(cat["entries"]) - len(rows),
                "skipped": [{"name": s.get("entry"), "why": s.get("why")} for s in cat.get("skipped") or []][:20]}


def _free(cfg, known, name, url):
    """A repo not connected yet whose catalog takes a name another source has, or a built-in one's: `add` would refuse
    it, and its plugins would read as that catalog's installs — refused here, in the same words."""
    if known is not None:
        return
    other = marketplaces._catalogs(cfg).get(name)
    if other:
        raise Refused(i18n.t("core.marketplaces.name_taken", name=name, source=codestore.shown(other.get("source") or "?")))
    bound = marketplaces.builtin_of(name) if name != marketplaces.OFFICIAL_NAME else None
    if bound and not marketplaces.same(bound, url):   # a built-in name from another source (marketplaces._admit)
        raise Refused(i18n.t("core.marketplaces.builtin_name", name=name, source=codestore.shown(bound)))


def _rows(look, cat, path, entry, st, session):
    """The plugin entries of the catalog -> (rows, the entry opened): each as the catalog says it and who has it; the
    code of the one asked for (entry, the folder of a `tree/` link, or the only one) read and judged."""
    sets = [e for e in cat["entries"] if e["type"] == "skillset"]
    if path:   # a link to a plugin's folder: that plugin
        entry = next((e["name"] for e in sets if e["source"]["kind"] == "path" and e["source"]["path"] == path), entry)
    rows = []
    for e in sets:
        row = _row(look["cfg"], look["name"], e)
        if e["name"] == entry or len(sets) == 1:
            row.update(_look(look, e))
        row.update(_who(st, row["tool"], session))
        rows.append(row)
    return rows, entry


def _installed(cfg, name, entry):
    sets = cfg.get("sets") if isinstance(cfg.get("sets"), list) else []
    return next((s for s in sets if isinstance(s, dict) and s.get("plugin") is True and s.get("market") == name
                 and s.get("entry") == entry), None)


def _row(cfg, name, e):
    """An entry as the catalog says it, before its code is read."""
    src = e["source"]
    where = f"github.com/{src['github']}" if src["kind"] == "github" else codestore.shown(src.get("url", "")) \
        if src["kind"] == "git" else ""
    have = _installed(cfg, name, e["name"])
    return {"name": e["name"], "type": e["type"], "description": e.get("description") or "", "version": e.get("version"),
            "tool": f"{e['name']}@{name}", "external": src["kind"] != "path", "where": where,
            "installed": (have or {}).get("commit") if have else None}


def _code(look, e):
    """The entry's code into the look's temporary folder -> (commit, folder): the catalog's own folder from the clone
    already here (not the network again); an external source only from https — otherwise Refused."""
    src = marketplace.source_of(look["url"], look["commit"], e)
    store = codestore.Store(look["tmp"], os.path.join(look["tmp"], "code"), strict=True, limits=marketplace.LIMITS)
    if e["source"]["kind"] == "path":
        src = {"url": look["repo"], "sha": look["commit"], **({"subdir": src["subdir"]} if src.get("subdir") else {})}
    elif not _external(src.get("url")):
        raise Refused(i18n.t("core.linkadd.external_source", entry=e["name"], source=codestore.shown(src.get("url", ""))))
    try:
        return marketplace.fetch_code(store, src, name=e["name"])
    except RuntimeError as err:
        raise Refused(f"{e['name']}: {err}") from None


def _look(look, e):
    """The entry's code read -> what it holds, what it may run (whole and by kind), the rights hash and the code commit
    the install is bound to, the fingerprint the grant is checked by; installed already — whether this is newer and what
    it asks beyond the approved."""
    code, root = _code(look, e)
    rights, runs = mpinstall.skillset_rights(root, e["name"])
    got = engineplugins.contents(root)
    have = _installed(look["cfg"], look["name"], e["name"])
    # as the core's catalog has it (catalog._one_plugin): what runs, and the owner's risk words an update keeps
    risk = sorted(({"code"} if runs else set()) | set(catalog.set_risk(have) if have else []))
    out = {"code": code, "rights": mpinstall.rights_hash(rights),
           "runs": [_shown(r, whole=True) for r in runs], "groups": groups(runs),
           # the fingerprint in the language of hubd's catalog (its words of what runs), not the page server's: the
           # page follows the owner's language, hubd keeps the one it started with (core/daemon.load_catalog)
           "risk": risk, "fp": toolsuggest.shown_fp({"risk": risk, "runs": [_shown(r, look.get("lang"))
                                                                             for r in runs][:catalog.RUNS_SHOWN]}),
           "description": got["description"] or e.get("description") or "",
           "counts": {"skills": len(got["skills"]), "commands": len(got["commands"]), "mcp": len(got["mcp"]),
                      "agents": _agents(root)},
           "skills": got["skills"][:SHOWN], "commands": got["commands"][:SHOWN], "mcp": got["mcp"][:SHOWN]}
    if e["source"]["kind"] != "path":
        out["where"] = f"{_row(look['cfg'], look['name'], e)['where']}@{code[:12]}"
    if have:
        from core import plugrights
        approved = have.get("approved") if isinstance(have.get("approved"), list) else None
        out["newer"] = have.get("commit") != code
        out["wider"] = [_shown(w, whole=True) for w in plugrights.wider(rights, approved)] if out["newer"] else []
    return out


def _shown(right, lang=None, whole=False):
    from core import plugrights
    return plugrights.shown(right, lang, whole)


def _agents(root):
    d = os.path.join(root, "agents")
    try:
        return sum(1 for n in os.listdir(d) if n.endswith(".md") and os.path.isfile(os.path.join(d, n)))
    except OSError:
        return 0


# "<plugin>: <Event> [<matcher>] {json}"; a hook of a skill's front matter names its SKILL.md instead of an event — no
# event word is read from it
HOOK = re.compile(r"[^:]+: (?P<event>[A-Za-z]+)(?= \[| \{|$)(?: \[(?P<matcher>[^\]]*)\])? ?(?P<rest>.*)", re.S)
TOOL = re.compile(r"[A-Z][A-Za-z]+")


def groups(runs):
    """What runs, by kind, for the screen -> [{kind, count, events?, tools?, commands?, names?, exts?}]: every pair is
    counted in exactly one group (the page's summary hides nothing; the full list is `runs`)."""
    from core import plugrights
    by = {}
    for kind, what in runs:
        g = by.setdefault(kind, {"kind": kind, "label": plugrights.LABELS.get(kind, kind), "count": 0})
        g["count"] += 1
        for k, v in (_hook(what) if kind == "hook" else _script(what) if kind == "script" else _named(what)).items():
            g.setdefault(k, []).extend(v)
    for g in by.values():
        for k in ("events", "tools", "commands", "exts", "names"):
            if k in g:
                g[k] = list(dict.fromkeys(g[k]))[:8]
    return sorted(by.values(), key=lambda g: (-g["count"], g["kind"]))


def _hook(what):
    """A hook right -> its event, the tools its matcher names and the command without its shell wrapper; a hook of a
    skill's front matter -> the file that declares it."""
    import json as _json
    m = HOOK.match(what)
    if not m:
        return _named(what)
    try:
        conf = _json.loads(m["rest"]) if m["rest"].startswith("{") else {}
    except ValueError:
        conf = {}
    conf = conf if isinstance(conf, dict) else {}
    args = conf.get("args") if isinstance(conf.get("args"), list) else []
    cmd = " ".join([str(conf.get("command") or "")] + [os.path.basename(str(a)) for a in args[:1]]).strip()
    return {"events": [m["event"]], "tools": [t for t in (m["matcher"] or "").split("|") if TOOL.fullmatch(t)],
            **({"commands": [cmd if len(cmd) <= 120 else cmd[:120] + "…"]} if cmd else {})}


def _script(what):
    return {"exts": [os.path.splitext(what.rsplit(" ", 1)[-1])[1].lstrip(".").lower() or "bin"]}


def _named(what):
    """"<plugin>: <name>: {json}" or "<plugin>: <name> …" -> the name."""
    return {"names": [what.split(":", 1)[-1].strip().split(" ", 1)[0].rstrip(":")[:80]]}


def _who(st, tool, session):
    """Who has the plugin now, whether this session does, and its executors that asked for it (they get it with it)."""
    if not st:
        return {"holders": [], "granted": False, "kids": []}
    sessions = st.get("sessions") or {}   # a closed one keeps its set: an update reaches it too
    holders = sorted(n for n, s in sessions.items() if tool in (s.get("tools") or []) and s.get("state") != "removed")
    return {"holders": [h for h in holders if h != session], "granted": session in holders,
            "kids": _kids(st, sessions.get(session or ""), tool)}


def _kids(st, lead, tool):
    """The lead's executors waiting for this tool: the core gives it to them with the lead (tools.pass_down)."""
    from core import tools as _tools
    from core.minihub import GONE
    if not lead:
        return []
    out = []
    for n, s in sorted((st.get("sessions") or {}).items()):
        if s is lead or s.get("state") in GONE or tool in (s.get("tools") or []):
            continue
        try:
            if _tools.lead_of(st, s) is lead and _tools._open_request(st, s, tool):
                out.append(n)
        except (KeyError, TypeError):
            continue
    return out


def install(state_dir, cfg_path, text, entry, at, code, rights, events=None, restart=None):
    """The owner's press: connect (or update) the catalog, install the entry exactly as shown -> (tool, lines). A catalog
    or code at another commit, or other rights — mpinstall.Changed, nothing written (a new catalog stays unconnected)."""
    p = parse(text)
    url = source(p["repo"])
    known, _ = _connected(state_dir, catalog.read_settings(cfg_path), url, p["ref"])
    hooks = {"restart": restart, "events": events}
    at_now = lambda: (marketplaces._catalogs(catalog.read_settings(cfg_path)).get(known) or {}).get("commit")  # noqa: E731
    added = known is None
    if added:
        try:
            marketplaces.add(state_dir, cfg_path, url, ref=p["ref"], expect=at, via="link", **hooks)
        except marketplaces.Moved as e:
            raise mpinstall.Changed(str(e)) from None
    try:   # from here on a failure takes off the catalog this press connected (whatever the error): it writes nothing
        known, _ = _connected(state_dir, catalog.read_settings(cfg_path), url, p["ref"])
        if not added and at_now() != at:
            marketplaces.update(state_dir, cfg_path, known, **hooks)   # the owner's press: as "Update" of the catalog
        if known is None or at_now() != at:
            raise mpinstall.Changed(i18n.t("core.linkadd.changed", label=known or p["repo"]))
        tool = f"{entry}@{known}"
        return tool, mpinstall.install_shown(state_dir, cfg_path, tool, at, code, rights, via="web", **hooks)
    except Exception:
        if added:
            _undo(state_dir, cfg_path, url, hooks)
        raise


def _undo(state_dir, cfg_path, url, hooks):
    """The press failed after it connected the catalog: it goes again, unless something is installed from it now (a
    second press from the same repo may have used it meanwhile) or it is one the hub connects itself (official,
    built-in: their removal is remembered as the owner's)."""
    cfg = catalog.read_settings(cfg_path)
    name = next((n for n, m in marketplaces._catalogs(cfg).items() if marketplaces.same(m.get("source"), url)), None)
    rec = marketplaces._catalogs(cfg).get(name) or {}
    exts = cfg.get("extensions") if isinstance(cfg.get("extensions"), dict) else {}
    sets = cfg.get("sets") if isinstance(cfg.get("sets"), list) else []
    used = any(isinstance(x, dict) and x.get("market") == name for x in [*exts.values(), *sets])
    if name is None or used or rec.get("via") != "link" or rec.get("official") or rec.get("builtin"):
        return
    try:
        marketplaces.remove(state_dir, cfg_path, name, **hooks)
    except (RuntimeError, OSError):
        pass


def take_from_all(st, cfg_path, name, put):
    """Before a plugin of Claude Code or Codex is uninstalled (`hub marketplace uninstall`, Settings "Remove"): every
    session that has it loses it — put("tools.revoked", <session>, {"tool": <id>}) each — otherwise the id stays in
    their sets and comes back with a new install of the same plugin -> lines (none — nobody had it)."""
    try:
        key = mpinstall._find_installed(catalog.read_settings(cfg_path), name)[0]
    except (mpinstall.Error, RuntimeError, KeyError, TypeError):
        return []
    names = sorted(n for n, s in ((st or {}).get("sessions") or {}).items()   # a closed one keeps its set too
                   if key in (s.get("tools") or []) and s.get("state") != "removed")
    for n in names:
        put("tools.revoked", n, {"tool": key})
    return [i18n.t("web.tools.link_taken_from", names=", ".join(names))] if names else []


def lone(state_dir, cfg_path, name, **hooks):
    """After a plugin is removed: its catalog, if this path connected it (`via: "link"`), holds one entry and nothing is
    installed from it any more, is removed too -> lines (none — it stays)."""
    cfg = catalog.read_settings(cfg_path)
    rec = marketplaces._catalogs(cfg).get(name) or {}
    if rec.get("via") != "link" or rec.get("official") or rec.get("builtin"):
        return []
    cat, _ = marketplaces._read(state_dir, name, rec)
    if cat is None or len(cat["entries"]) != 1:
        return []
    exts = cfg.get("extensions") if isinstance(cfg.get("extensions"), dict) else {}
    sets = cfg.get("sets") if isinstance(cfg.get("sets"), list) else []
    if any(isinstance(x, dict) and x.get("market") == name for x in [*exts.values(), *sets]):
        return []
    return marketplaces.remove(state_dir, cfg_path, name, **hooks)
