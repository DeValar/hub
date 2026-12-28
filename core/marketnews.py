"""The notice about the updates that the hub's own catalog pass (core/marketplaces.update with `marketplaces_auto_update`
on) left to the owner: the plugin, both versions, why it waits and where to go. One notice per pass, each version once:
`told` {entry: _mark} of the catalog's record in hub.json."""
from core import catalog, i18n, marketplace, marketplaces, modsrc, mpinstall, owner


def _code(*texts):
    """The first of a catalog author's texts with something to show, as one line of `code`: neither a link nor a line of
    its own in the notice's markdown."""
    said = (" ".join("".join(c if c.isprintable() else " " for c in str(t or "")).replace("`", "'").split()) for t in texts)
    return f"`{next(filter(None, said), '?')[:80]}`"


def _record(cfg, row, src):
    """The hub.json record of a row of marketplaces.installed; None — removed or updated since the pass read it. A
    module's key is its repo, which may hold several: it is told by its entry or by src, the place of the entry's code."""
    e, what, key, have = row
    return next((x for w, k, x in marketplaces._records(cfg) if (w, k, x.get("commit")) == (what, key, have) and (
        what != "module" or (x["entry"] == e["name"] if "entry" in x else _placed(x.get("git"), x, src)))), None)


def _placed(url, rec, src):
    """The installed record's code is in the same repo (url) and folder as the entry's (src)."""
    return marketplaces.same(url, src["url"]) and modsrc._sub(rec.get("subdir")) == modsrc._sub(src.get("subdir"))


def _on_page(what, rec):
    """Settings → Plugins has a row with "Update" for it: not for a core module, nor for a plugin of the hub with skills
    only — its one record is in `sets`, without the `plugin` of a skill set entry."""
    return what == "plugin" or bool(rec.get("plugin"))


def _module_version(state_dir, e, rec):
    """The version of the entry's installed module: the one of its name in the folder, or the only one there."""
    mods = modsrc.discover({"modules": {"sources": [rec]}}, state_dir)
    mods = [m for m in mods if m["name"] == e["name"]] or mods
    return mods[0]["version"] if len(mods) == 1 and mods[0]["version"] != "?" else None   # "?" — it has none, or is not read


def _line(state_dir, name, row, src, rec, why):
    """An update as the owner reads it -> (the line, whether Settings → Plugins is the way). why — what the pass found by
    the code: "rights" or "older"; "" — it did not read it (marketplaces._unattended). In place of a version that says
    nothing (none, equal to the installed one, lower though the code is not known to be older, or the other way round) —
    the short commit. What may roll the installed one back is named without a way to do it."""
    e, what, _, have = row
    label, module, new = f"{e['name']}@{name}", what == "module", e.get("version")   # both names — of marketplace.NAME
    version = _module_version(state_dir, e, rec) if module else mpinstall._version(rec, [])
    lower = marketplaces.version_order(new, version) == -1
    if _code(new) == _code(version) or lower != (why == "older"):
        new = None
    why = why or ("revoked" if rec.get("revoked") else "lower" if lower else "place" if not module else
                  # from another place now: the command alone would add a second module
                  "module" if _placed(rec["git"], rec, src) else "module_moved")
    command, back, page = f"`hub marketplace install {label}`", why in ("older", "lower"), _on_page(what, rec)
    said = i18n.t(f"core.marketnews.{why}", command=command)
    if not (back or module or page):
        said = i18n.t("core.marketnews.command", why=said, command=command)
    return f"- `{label}`: {_code(version, str(have)[:7])} → {_code(new, src['sha'][:7])} — {said}", page and not back


def _text(fresh):
    return "\n\n".join([i18n.t("core.marketnews.text", items="\n".join(x[4] for x in fresh))] + [
        i18n.t("core.marketnews.where", tab=i18n.t("web.settings.tab.plugins"))] * any(x[5] for x in fresh))


def tell(state_dir, cfg_path, news, notify):
    """news — [(catalog, its source, the commit read, a row of marketplaces.installed, the place of the entry's code,
    why)] -> lines for the log. The owner may have acted while the pass read the next catalogs: what is not in hub.json
    as it was is not named. The notice goes first, `told` after it: a failure in between repeats it, never loses it."""
    try:
        cfg, fresh = catalog.read_settings(cfg_path), []
        for name, source, commit, row, src, why in news:
            m, rec = marketplaces._section(cfg).get(name) or {}, _record(cfg, row, src)
            entry, mark = row[0]["name"], _mark(state_dir, name, commit, row)
            if rec and marketplaces.same(m.get("source"), source) and _told(m).get(entry) != mark:
                fresh.append((name, source, entry, mark, *_line(state_dir, name, row, src, rec, why)))
        while len(_text(fresh)) > owner.NOTICE_TEXT:   # the core stores no more: the rest is for the next notice
            fresh.pop()
        if fresh and notify:
            notify(i18n.t("web.settings.tab.plugins"), _text(fresh))
            for name, source in dict.fromkeys(x[:2] for x in fresh):
                marks = {entry: mark for n, _, entry, mark, *_ in fresh if n == name}
                marketplaces._record(cfg_path, name, source, {"told": {**_told(marketplaces._section(cfg)[name]), **marks}})
    except Exception as err:
        return [i18n.t("core.marketnews.failed", error=err)]
    return []


def _mark(state_dir, name, commit, row):
    """What `told` keeps of an update: the installed commit and the entry's version (without one — its code). Other code
    under a version already named is not named again until the owner updates: the version may never change."""
    e, _, _, have = row
    path, sha = e["source"].get("path"), e["source"].get("sha")
    return f"{have} {e.get('version') or sha or marketplaces._tree(marketplace._repo(state_dir, name), commit, path)}"


def _told(m):
    return m["told"] if isinstance(m.get("told"), dict) else {}   # edited by hand: nothing was told
