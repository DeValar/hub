"""The owner's own "superpowers" — into the hub catalog. Hub sessions do not load his Claude Code settings
(setting_sources without user): no hooks, plugins or MCP — by design. The hub sees what the owner has and, on request,
adds it to the catalog; sessions get it as needed (`hub tools grant`), with the risk and the owner's "yes" (owner decision 2026-10-02).

What is visible: plugin sets (~/.claude/plugins/known_marketplaces.json, which plugins are enabled — settings.json),
personal skills (~/.claude/skills/*), user-level MCP (~/.claude.json). MCP config values (keys in args and
headers) are not printed and are carried into hub.json as is.
"""
import json
import os
import re
import time

import platforms
from core import catalog, i18n   # the refusals: `hub tools import` prints them in its process's language

SESSION_RISK = ["owner-data"]   # an MCP a session imports without --risk: the owner's server, his sign-in or keys
MY_SKILLS = "my-skills"  # wrapper set for personal skills: one plugin per skill, the skill itself a link, not a copy


def _home(env):
    return (env or os.environ).get("HOME") or os.path.expanduser("~")


def _claude(env):
    return (env or os.environ).get("CLAUDE_CONFIG_DIR") or os.path.join(_home(env), ".claude")


def _read(path, default):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _cfg_path(state_dir, env):
    return (env or {}).get("HUB_CONFIG") or catalog.config_path(state_dir)


def _write_cfg(state_dir, env, change, private=False):
    """Edit hub.json under the settings lock (catalog.edit_settings): reading does not give {} on error — writing over it
    would erase the projects and the owner's belt. private — the file is for the owner only (0600): it holds the imported MCP's keys."""
    with catalog.edit_settings(_cfg_path(state_dir, env), private=private) as cfg:
        change(cfg)


def _skill_description(path):
    try:
        with open(os.path.join(path, "SKILL.md"), encoding="utf-8", errors="replace") as f:
            head = f.read(4000)
    except OSError:
        return ""
    m = re.search(r"^description:[ \t]*(.*)$", head, re.M)
    if not m:
        return ""
    first = m.group(1).strip()
    if first and first[0] not in "|>":
        return first.strip("\"'")
    lines = []  # YAML block scalar (| or >): the following indented lines
    for line in head[m.end():].splitlines()[1:]:
        if line and not line[0].isspace():
            break
        lines.append(line.strip())
    return " ".join(x for x in lines if x)


def discover(state_dir, env=None):
    """{sets, skills, mcp}: what the owner has in Claude Code and whether it is already in the hub catalog."""
    cfg = _read(_cfg_path(state_dir, env), {})
    claude = _claude(env)
    hub_sets = {s.get("name") for s in cfg.get("sets") or []} | {os.path.realpath(s.get("path", ""))
                                                                  for s in cfg.get("sets") or []}
    enabled = [k for k, v in (_read(os.path.join(claude, "settings.json"), {}).get("enabledPlugins") or {}).items()
               if v]
    sets = []
    for name, m in sorted(_read(os.path.join(claude, "plugins", "known_marketplaces.json"), {}).items()):
        where = m.get("installLocation") or ""
        sets.append({"name": name, "path": where, "enabled": sorted(p.split("@")[0] for p in enabled
                                                                     if p.endswith("@" + name)),
                     "in_hub": name in hub_sets or os.path.realpath(where) in hub_sets})
    in_catalog = set()  # skills already in catalog plugins (the hub's own set, my-skills) — under any plugin
    for t in catalog.build({**catalog.DEFAULTS, **cfg}).values():
        d = os.path.join(t.get("path") or "", "skills")
        in_catalog.update(os.listdir(d) if t.get("kind") == "plugin" and os.path.isdir(d) else [])
    skills, root = [], os.path.join(claude, "skills")
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        if os.path.exists(os.path.join(root, name, "SKILL.md")):
            skills.append({"name": name, "description": _skill_description(os.path.join(root, name)),
                           "in_hub": name in in_catalog})
    hub_mcp = cfg.get("mcp") or {}
    mcp = [{"name": n, "type": s.get("type") or ("stdio" if s.get("command") else "?"), "in_hub": n in hub_mcp}
           for n, s in sorted((_read(os.path.join(_home(env), ".claude.json"), {}).get("mcpServers") or {}).items())]
    # projects — folders where the owner worked with Claude Code (~/.claude.json): the hub adds them to start sessions there
    hub_paths = {os.path.realpath(p.get("path", "")) for p in (cfg.get("projects") or {}).values()}
    projects = [{"name": _project_name(p), "path": p, "in_hub": os.path.realpath(p) in hub_paths}
                for p in sorted((_read(os.path.join(_home(env), ".claude.json"), {}).get("projects") or {}))
                if os.path.exists(os.path.join(p, ".git")) and _a_project(p, state_dir)]
    return {"sets": sets, "skills": skills, "mcp": mcp, "projects": projects}


def _slashed(path):
    """A path with "/" between folders, whatever separator it was written with (Windows stores C:\\...)."""
    return str(path).replace("\\", "/").rstrip("/")


def _project_name(path):
    return _slashed(path).rsplit("/", 1)[-1]


def _a_project(path, state_dir):
    """A repository where the owner worked — not an executor's working copy and not the hub folder (by folder boundary:
    state-old is not state)."""
    p, state = (_slashed(os.path.normcase(x)) for x in (path, state_dir))
    return "/.claude/worktrees/" not in p + "/" and p != state and not p.startswith(state + "/")


def import_set(state_dir, name, env=None, risk=(), session=False):
    """A plugin set Claude Code knows (known_marketplaces) into `sets`. risk — the words every plugin of the set carries
    (hub.json sets[].risk, catalog.set_risk; the plugins' own keywords and what their files run stay on top): a new set
    is written with them; one already in the hub takes them as the owner gives them, from a session they are only added
    (as import mcp/skill). No words given — a set already in the hub is left as it is. Before this the words were
    dropped: `import set <name> --risk code,prod` kept the catalog as it was and said "added"."""
    risk = _words(risk)
    found = next((s for s in discover(state_dir, env)["sets"] if s["name"] == name), None)
    if not found:
        raise ValueError(i18n.t("core.mine.no_set", name=name))

    def put(c):
        sets = c.setdefault("sets", [])
        if not found["in_hub"]:
            sets.append({"name": name, "path": found["path"], **({"risk": risk} if risk else {})})
            return
        for rec in _set_records(c, name, found["path"]):   # one name may stand on several records (core/mpinstall)
            rec["risk"] = sorted(set(risk) | set(catalog.set_risk(rec))) if session else risk
    if not found["in_hub"] or risk:
        _write_cfg(state_dir, env, put)


RISKS = ("code", "prod", "money", "external", "owner-data")   # the words the core's gates know (core/tools, reducer)


class BadRisk(ValueError):
    """A risk word the core does not know: refused, nothing written (a typo like `prdo` gave a tool no risk at all)."""
    code = "bad_risk"


def _words(risk):
    """Risk words as given on the command line: strings, no empties, each once, sorted; a word outside RISKS — BadRisk."""
    out = sorted({r.strip() for r in risk or [] if isinstance(r, str) and r.strip()})
    bad = [r for r in out if r not in RISKS]
    if bad:
        raise BadRisk(i18n.t("core.mine.bad_risk", words=", ".join(bad), known=", ".join(RISKS)))
    return out


def _set_records(cfg, name, path=None):
    """The records of a set in hub.json by its name, or by its folder when a path is given (discover: in_hub by either).
    Several: a catalog's plugins installed one by one are a record each under the catalog's name (core/mpinstall)."""
    return [s for s in cfg.get("sets") or [] if isinstance(s, dict) and (
        s.get("name") == name or path and isinstance(s.get("path"), str)
        and os.path.realpath(s["path"]) == os.path.realpath(path))]


def _installed(rec):
    """A set record a catalog installed (`hub marketplace install`, `hub market install`): it goes out the same way,
    which also cleans its stored code."""
    return bool(rec.get("source") or rec.get("market"))


def _own_entry(cfg, tool):
    """What of the hub's own settings a catalog id names: ("mcp", name) — a server of hub.json `mcp`; ("skill", name) —
    a personal skill <name>@my-skills; ("set", [records]) — a plugin set by its name (all of its records), or the one
    record of a plugin a catalog installed by itself (<entry>@<catalog>, `plugin: true`); ("set_plugin", set name) — a
    plugin of a set, which is not an entry of its own (the set carries it); None — nothing the settings hold."""
    if tool in (cfg.get("mcp") or {}):
        return "mcp", tool
    name, at, set_name = tool.partition("@")
    if at and set_name == MY_SKILLS and name:
        return "skill", name
    recs = _set_records(cfg, tool)
    if recs:
        return "set", recs
    one = [s for s in _set_records(cfg, set_name) if s.get("plugin") and s.get("entry") == name] if at else []
    if one:
        return "set", one
    if at and _set_records(cfg, set_name):
        return "set_plugin", set_name
    return None


def kind_of(state_dir, tool, env=None):
    """What a catalog id names in the hub's settings: "mcp", "skill", "set", "set_plugin" or None (_own_entry)."""
    try:
        k = _own_entry(catalog.read_settings(_cfg_path(state_dir, env)), tool)
    except (OSError, ValueError):
        return None
    return k[0] if k else None


def _refuse(tool, kind):
    if kind and kind[0] == "set_plugin":
        return ValueError(i18n.t("core.mine.set_plugin", name=tool, set=kind[1]))
    return ValueError(i18n.t("core.mine.not_own", name=tool))


def market_path(state_dir):
    return os.path.join(state_dir, MY_SKILLS, ".claude-plugin", "marketplace.json")


def _edit_market(state_dir):
    """The my-skills manifest, edited under its lock and written whole (catalog.edit_settings): two imports at once do
    not lose each other's skill, a cut write leaves the old file; an exception in the block writes nothing."""
    return catalog.edit_settings(market_path(state_dir))


def set_risk(state_dir, tool, risk, env=None, session=False):
    """`hub tools risk <id> r1,r2`: the risk words of an entry the hub's settings hold — an MCP server (hub.json mcp), a
    personal skill (<skill>@my-skills: its keywords in the set's manifest) or a plugin set by its name (sets[].risk: every
    plugin of the set, on each of its records). The owner writes them as given; a session only adds (as import). ->
    the words written. A plugin of another set has no record of its own: refused with the set's name."""
    risk = _words(risk)
    cfg = catalog.read_settings(_cfg_path(state_dir, env))
    kind = _own_entry(cfg, tool)
    if not kind or kind[0] == "set_plugin":
        raise _refuse(tool, kind)
    out = []
    if kind[0] == "skill":
        with _edit_market(state_dir) as market:
            p = next((p for p in market.get("plugins") or [] if isinstance(p, dict) and p.get("name") == kind[1]), None)
            if p is None:
                raise _refuse(tool, None)
            had = catalog._risk([k for k in p.get("keywords") or [] if isinstance(k, str)])
            out = sorted(set(risk) | set(had)) if session else risk
            p["keywords"] = [k for k in p.get("keywords") or [] if not (isinstance(k, str) and k.startswith("risk:"))] + \
                [f"risk:{r}" for r in out]
        return out

    def put(c):
        nonlocal out
        k = _own_entry(c, tool)
        if not k or k[0] != kind[0]:   # changed under us (the page, another import)
            raise _refuse(tool, k)
        if k[0] == "mcp":
            m = c["mcp"][tool] if isinstance(c["mcp"][tool], dict) else {}
            out = _session_risk(risk, m.get("risk")) if session else risk
            c["mcp"][tool] = {**m, "risk": out}
        else:
            out = sorted(set(risk).union(*(catalog.set_risk(r) for r in k[1]))) if session else risk
            for r in k[1]:
                r["risk"] = out
    _write_cfg(state_dir, env, put, private=kind[0] == "mcp")
    return out


REMOVED = "removed-tools"   # <state>/removed-tools: a copy of each entry `hub tools remove` took out (0600)


def _keep_copy(state_dir, tool, entry):
    """A copy of what `hub tools remove` takes out — an MCP's server with its keys, a set's records, a skill's manifest
    entry — for the owner to put back: a JSON file only he reads, in a folder only he opens. -> its path."""
    folder = os.path.join(state_dir, REMOVED)
    platforms.current.makedirs_private(folder)   # 0700; Windows: its own ACL (a mode closed it to the owner)
    base = os.path.join(folder, time.strftime("%Y%m%d-%H%M%S-") + re.sub(r"[^A-Za-z0-9._-]", "_", tool)[:80])
    path, n = base + ".json", 1
    while os.path.exists(path):
        n += 1
        path = f"{base}-{n}.json"
    catalog.write_private(path, {"id": tool, "removed_at": int(time.time()), "entry": entry})
    return path


def remove(state_dir, tool, env=None):
    """`hub tools remove <id>` (the owner's command): an entry out of the hub's catalog — an MCP server out of hub.json
    `mcp`, a personal skill out of the my-skills set (its wrapper plugin: the link and the manifest, never the skill
    itself in ~/.claude/skills), a plugin set out of `sets` (all of its records; its folder stays). A copy of what went
    out is kept (_keep_copy) -> its path. Sessions that hold the id keep it in their list: a tool not in the catalog is
    skipped at their launch (catalog._set_of). A plugin of another set is refused: the set carries it; so is a set a
    catalog installed (hub marketplace uninstall / hub market remove take it out with its stored code)."""
    cfg = catalog.read_settings(_cfg_path(state_dir, env))
    kind = _own_entry(cfg, tool)
    if not kind or kind[0] == "set_plugin":
        raise _refuse(tool, kind)
    if kind[0] == "skill":
        return _remove_skill(state_dir, kind[1], tool, env)
    kept = None

    def put(c):
        nonlocal kept
        k = _own_entry(c, tool)
        if not k or k[0] != kind[0]:
            raise _refuse(tool, k)
        if k[0] == "mcp":
            kept = _keep_copy(state_dir, tool, c["mcp"][tool])
            del c["mcp"][tool]
            return
        if any(_installed(r) for r in k[1]):
            raise ValueError(i18n.t("core.mine.installed", name=tool))
        kept = _keep_copy(state_dir, tool, k[1])
        c["sets"] = [s for s in c["sets"] if not any(s is r for r in k[1])]
    _write_cfg(state_dir, env, put, private=kind[0] == "mcp")   # a failed write keeps the copy: it may have gone out
    return kept


def _remove_skill(state_dir, name, tool, env=None):
    """The wrapper plugin of a personal skill (import_skill) out of my-skills: its link to the skill (as a link: the
    skill behind it is the owner's) and the manifest entry, under the manifest's lock; a link that would not go (a real
    folder stands there) refuses the whole removal with no copy kept, and a manifest that could not be written puts the
    link back while it still names the wrapper (the copy stays: the write may have gone through). Nothing else is deleted: a file that is not the wrapper's stays and
    the folder with it. -> the path of the kept copy of the manifest entry."""
    root = os.path.join(state_dir, MY_SKILLS)
    plugin = os.path.join(root, "plugins", name)
    link = os.path.join(plugin, "skills", name)
    kept = target = None
    try:
        with _edit_market(state_dir) as market:
            plugins = [p for p in market.get("plugins") or [] if isinstance(p, dict)]
            entry = next((p for p in plugins if p.get("name") == name), None)
            if entry is None:
                raise ValueError(i18n.t("core.mine.not_own", name=tool))
            kept = _keep_copy(state_dir, tool, entry)   # before anything goes: a failed copy leaves all as it was
            if os.path.lexists(link):
                where = os.path.realpath(link)
                try:
                    os.unlink(link)          # a symbolic link
                except OSError:
                    try:
                        os.rmdir(link)       # a junction or a directory link on Windows: rmdir takes the link, not the folder
                    except OSError:          # a real folder with files: not the wrapper's to delete
                        raise ValueError(i18n.t("core.mine.link_stays", name=tool, path=link)) from None
                target = where
            market["plugins"] = [p for p in plugins if p is not entry]
    except ValueError:                       # refused before anything went: no copy of it
        _drop(kept)
        raise
    except BaseException:                    # the write failed: it may have gone out after all, the copy stays
        if target and not os.path.lexists(link) and _still_named(state_dir, name):
            try:
                platforms.current.link_dir(target, link)   # the manifest still names it: its skill comes back
            except OSError:
                pass
        raise
    path = os.path.join(plugin, ".claude-plugin", "plugin.json")
    if os.path.isfile(path):
        os.remove(path)
    for folder in (os.path.join(plugin, "skills"), os.path.join(plugin, ".claude-plugin"), plugin):
        try:
            os.rmdir(folder)
        except OSError:   # not empty (not ours) or already gone: it stays
            pass
    return kept


def _still_named(state_dir, name):
    """The my-skills manifest still lists the wrapper (an unreadable one: as if it did)."""
    try:
        plugins = catalog.read_settings(market_path(state_dir)).get("plugins") or []
    except (OSError, ValueError, AttributeError):
        return True
    return any(isinstance(p, dict) and p.get("name") == name for p in plugins)


def _drop(path):
    if path:
        try:
            os.remove(path)
        except OSError:
            pass


def import_mcp(state_dir, name, about, risk, env=None, session=False):
    """A user-level MCP of the owner into the catalog's `mcp`. session — a hub session imports it, not the owner in a
    terminal: the entry already in hub.json keeps its risk and its other fields (only, exclusive, as, with) — a session
    only adds a risk — and with no risk at all it gets SESSION_RISK (18.11: `import mcp <name>` from the hub wrote a
    server with the owner's data over as riskless, and any session could then grant it to itself). The owner's import
    writes the entry as he gives it."""
    risk = _words(risk)
    server = (_read(os.path.join(_home(env), ".claude.json"), {}).get("mcpServers") or {}).get(name)
    if not server:
        raise ValueError(i18n.t("core.mine.no_mcp", name=name))

    def put(c):
        mcp = c.setdefault("mcp", {})
        old = (mcp.get(name) if isinstance(mcp.get(name), dict) else {}) if session else {}
        mcp[name] = {**old, "server": server, "description": about,
                     "risk": _session_risk(risk, old.get("risk")) if session else sorted(risk)}
    # the server's env and headers come from ~/.claude.json (0600) — so hub.json with them is for the owner only
    _write_cfg(state_dir, env, put, private=True)


def _session_risk(given, had):
    """What a session's import writes: the given risk and the one the entry had (a list or one word), at least
    SESSION_RISK."""
    had = [had] if isinstance(had, str) else had if isinstance(had, list) else []
    out = {r for r in [*(given or []), *had] if isinstance(r, str) and r}
    return sorted(out or SESSION_RISK)


def import_skill(state_dir, name, risk, env=None, session=False):
    """A personal skill — as a plugin of the my-skills set (state_dir/my-skills): one plugin per skill, the skill a link.
    session — from a hub session: a risk the skill already had stays (what its scripts run is risky by itself,
    catalog._runs)."""
    if not isinstance(name, str) or name in ("", ".", "..") or "/" in name or "\\" in name:
        # a folder in ~/.claude/skills, not a path: the name goes here into a path and into the set list
        raise ValueError(i18n.t("core.mine.no_skill", name=str(name)[:80]))
    risk = _words(risk)
    src = os.path.join(_claude(env), "skills", name)
    if not os.path.exists(os.path.join(src, "SKILL.md")):
        raise ValueError(i18n.t("core.mine.no_skill", name=name))
    root = os.path.join(state_dir, MY_SKILLS)
    plugin = os.path.join(root, "plugins", name)
    os.makedirs(os.path.join(plugin, ".claude-plugin"), exist_ok=True)
    os.makedirs(os.path.join(plugin, "skills"), exist_ok=True)
    link = os.path.join(plugin, "skills", name)
    if not os.path.lexists(link):   # islink does not see a junction (Windows without the symlink right)
        platforms.current.link_dir(src, link)
    about = _skill_description(src)
    with open(os.path.join(plugin, ".claude-plugin", "plugin.json"), "w", encoding="utf-8") as f:
        json.dump({"name": name, "description": about}, f, ensure_ascii=False)
    # not _read: on an unreadable file it would give an empty list, and writing over it would erase the earlier skills
    # (review); read and written under the manifest's lock: two imports at once lost one of the skills
    with _edit_market(state_dir) as market:
        if not market:
            market.update({"name": MY_SKILLS, "owner": {"name": "owner"}, "plugins": []})
        market.setdefault("plugins", [])
        if session:
            had = next((p.get("keywords") for p in market["plugins"] if p.get("name") == name), None)
            risk = {r for r in (*risk, *catalog._risk([k for k in had if isinstance(k, str)] if isinstance(had, list)
                                                      else [])) if r}
        market["plugins"] = [p for p in market["plugins"] if p["name"] != name] + [
            {"name": name, "source": f"./plugins/{name}", "description": about,
             "keywords": [f"risk:{r}" for r in sorted(risk)]}]

    def add(c):
        if not any(s.get("name") == MY_SKILLS for s in c.get("sets") or []):
            c.setdefault("sets", []).append({"name": MY_SKILLS, "path": root})
    _write_cfg(state_dir, env, add)
