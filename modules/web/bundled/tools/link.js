// A plugin of Claude Code or Codex by a GitHub link, in the "Add" search of the panel (core/linkadd.py,
// modules/web/linkweb.py). The link in the field is read by itself (on a paste, or a moment after the last key): the hub
// clones it aside and says what each plugin holds and what it may run — nothing is connected or installed by a look.
// One press "Install and connect to <session>" installs exactly what was shown (the catalog commit, the code commit, the
// hash of the whole rights list) and gives it to this session as the owner; something changed meanwhile — the core
// refuses, the block is read again and waits for a new press. A page plugin of the hub goes to Settings -> Plugins (its
// code is checked there), an error says why. A server without these points (`link` in /api/marketplaces) says the hub
// needs a restart.
const GH = /^\s*(?:https?:\/\/)?(?:www\.)?github\.com\/[A-Za-z0-9][A-Za-z0-9-]*\/[A-Za-z0-9._-]+/i;
const SETTLE = 700;   // ms after the last key before a typed link is read (a paste is read at once)

export const isLink = (text) => GH.test(text || "");

// hooks of the panel: again(name) redraws it, clear(s) empties the field, say(s, text) is the panel's note, pending(s,
// tool) marks the tool connecting until the snapshot has it, connect(s, tool) is the panel's own "Connect" of a catalog row
export function createLink(hub, { again, clear, say, pending, connect }) {
  const el = (...a) => hub.el(...a);
  const t = (...a) => hub.t(...a);
  const looks = new Map();    // `${session}|${link}|${entry}` -> {pending, data, error}
  const opened = new Map();   // session -> the entry of a many-plugin repo whose look is open
  const flipped = new Set();  // `${session}|${entry}|${code}` whose whole rights list the owner opened or closed
  const pressed = new Map();  // `${session}|${entry}` -> true while the press is in flight
  const due = new Map();      // session -> {link}: a typed link waits SETTLE before it is read
  let server = null;          // the page server takes the link points (null — not known yet)
  let asking = false;

  // asked the first time a link is in the field, not on every page load (the answer reads every catalog); a failed
  // answer stays "not known" and is asked again, an answer without `link` is an older server
  function ask(name) {
    if (server !== null || asking) return;
    asking = true;
    fetch("/api/marketplaces", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null)
      .then((j) => { asking = false; if (j) { server = j.link === true; again(name); } });
  }

  const key = (s, link, entry) => `${s}|${link.trim()}|${entry || ""}`;

  function load(s, link, entry) {
    const k = key(s.name, link, entry);
    if (looks.get(k)?.pending || looks.get(k)?.data) return;
    looks.set(k, { pending: true });
    hub.post("/api/tools/link", { link: link.trim(), session: s.name, ...(entry ? { entry } : {}) }).then((got) => {
      looks.set(k, got.error ? { error: got.error } : { data: got.data });
      again(s.name);
    });
  }

  // a paste is read at once, a typed link a moment after the last key (not every half-typed name)
  function want(s, link, pasted) {
    if (pasted) { due.delete(s.name); load(s, link); return; }
    const d = due.get(s.name);
    if (d?.link === link) return;
    due.set(s.name, { link });
    setTimeout(() => { if (due.get(s.name)?.link === link) { due.delete(s.name); load(s, link); again(s.name); } }, SETTLE);
  }

  // what the plugin holds, in words: its skills, commands, agents and servers
  function holds(r) {
    const c = r.counts || {};
    return [["skills", "web.tools.link_n_skills"], ["commands", "web.tools.link_n_commands"],
      ["agents", "web.tools.link_n_agents"], ["mcp", "web.tools.link_n_mcp"]]
      .filter(([k]) => c[k]).map(([k, w]) => t(w, { count: c[k] })).join(", ");
  }

  // what runs, by kind: every right of the whole list is in one of these lines
  function group(g) {
    if (g.kind === "hook" && (g.events || []).length) {   // hooks of a skill's front matter: by their files, below
      const tail = [(g.tools || []).length ? t("web.tools.link_hook_tools", { tools: g.tools.join(", ") }) : "",
        (g.commands || []).length ? g.commands.join("; ") : ""].filter(Boolean).join(" — ");
      return t("web.tools.link_hooks", { count: g.count, events: (g.events || []).join(", ") }) + (tail ? ` — ${tail}` : "");
    }
    if (g.kind === "script") return t("web.tools.link_programs", { count: g.count, exts: (g.exts || []).join(", ") });
    if (g.kind === "mcp") return t("web.tools.link_servers", { count: g.count, names: (g.names || []).join(", ") });
    return `${g.label || g.kind} (${g.count}): ${(g.names || []).join(", ")}`;
  }

  function list(items) {
    const ul = el("ul", "tl-gh-list");
    for (const x of items) ul.append(el("li", null, x));
    return ul;
  }

  function button(label, cls, onClick, busy) {
    const b = el("button", cls, label);
    b.type = "button";
    b.disabled = !!busy;
    b.addEventListener("click", onClick);
    return b;
  }

  // the open look of one plugin: what it may run (by kind, then the whole list:
  // open before an install, closed for an update, which names what is new in full), whose code it is, who else
  // gets it, and the press
  function details(s, link, data, r) {
    const d = el("div", "tl-open");
    const k = `${s.name}|${r.name}`;
    if ((r.groups || []).length) {
      d.append(el("p", "tl-gh-head", t("web.tools.link_may_run")), list(r.groups.map(group)));
      if ((r.runs || []).length) {
        const shown = `${k}|${r.code}`;   // another repo's plugin of this name or new code starts afresh
        const all = flipped.has(shown) === !!r.newer;
        if (all) d.append(list(r.runs));
        d.append(button(all ? t("web.tools.link_all_hide") : t("web.tools.link_all", { count: r.runs.length }), "tl-more",
          () => { if (!flipped.delete(shown)) flipped.add(shown); again(s.name); }));
      }
      if (s.engine === "codex" && r.groups.some((g) => g.kind === "hook")) d.append(el("p", "tl-sub", t("web.tools.link_codex")));
    }
    if (r.where) d.append(el("p", "tl-sub", t("web.tools.link_where", { where: r.where })));
    if (r.newer && (r.wider || []).length) d.append(el("p", "tl-gh-head", t("web.tools.link_wider")), list(r.wider));
    if (r.newer && (r.holders || []).length) d.append(el("p", null, t("web.tools.link_update_too", { names: r.holders.join(", ") })));
    if ((r.kids || []).length) d.append(el("p", null, t("web.tools.link_kids", { names: r.kids.join(", ") })));
    if (!data.catalog?.official) d.append(el("p", "tl-gh-warn", t("web.tools.link_third_party")));   // marked by its bar
    d.append(el("p", "tl-sub", t("web.tools.restart_note")));
    const b = el("div", "tl-btns");
    b.append(button(pressLabel(s, r), "btn primary", () => press(s, link, data, r), pressed.get(k)));
    d.append(b);
    return d;
  }

  function pressLabel(s, r) {
    if (pressed.get(`${s.name}|${r.name}`)) return t("web.tools.link_installing");
    if (r.newer) return t((r.wider || []).length ? "web.tools.link_update_rights" : "web.tools.link_update");
    return t("web.tools.link_install_to", { name: s.name });
  }

  async function press(s, link, data, r) {
    const k = `${s.name}|${r.name}`;
    pressed.set(k, true);
    again(s.name);
    const got = await hub.post("/api/tools/add", { link: link.trim(), entry: r.name, at: data.at, code: r.code,
      rights: r.rights, session: s.name, fp: r.fp });
    pressed.delete(k);
    if (got.data?.ok && got.data.granted !== false) {
      say(s, got.data.text || "");
      pending(s, r.tool);
      forget(s);
      clear(s);
      return;
    }
    if (got.data?.changed) {   // the core refused: what was shown is no longer there — read it again, a new press is needed
      say(s, t("web.tools.link_changed"));
      for (const x of [...looks.keys()]) if (x.startsWith(`${s.name}|`)) looks.delete(x);
      if (opened.get(s.name) === r.name) load(s, link, r.name);   // the chosen one of many is read again too
    } else say(s, got.data?.text || got.error || "");
    again(s.name);
  }

  function forget(s) {
    for (const x of [...looks.keys()]) if (x.startsWith(`${s.name}|`)) looks.delete(x);
    opened.delete(s.name);
  }

  // one row of a plugin in the repo: what it is, its state, and its action (a look of many: the press on a row reads it)
  function row(s, link, data, r, single) {
    const box = el("div", "tl-item");
    const line = el("div", "tl-row");
    const n = el("div", "tl-n");
    const b = el("b");
    b.append(el("span", "tl-name", r.name));
    if ((r.risk || []).length) b.append(el("span", "tl-risk", t("web.dom.risk_code")));
    n.append(b);
    if (r.description) n.append(el("span", "tl-about", r.description));
    const meta = [holds(r), r.code && !(r.risk || []).length ? t("web.tools.link_text_only") : "",
      r.granted ? "" : (r.holders || []).length ? t("web.tools.link_installed_on", { names: r.holders.join(", ") }) :
        r.installed ? t("web.tools.link_installed") : "",
      r.newer ? t("web.tools.link_newer", { old: (r.installed || "").slice(0, 7), new: (r.code || "").slice(0, 7) }) : ""]
      .filter(Boolean).join(". ");
    const small = el("small", r.granted ? "tl-ok" : null, r.granted ? t("web.tools.link_granted") : meta);
    if (meta || r.granted) n.append(small);
    line.append(n);
    box.append(line);
    const open = single || opened.get(s.name) === r.name;
    const read = r.code !== undefined;
    if (r.granted && !r.newer) return box;
    if (open && read && ((r.risk || []).length || r.newer)) { box.append(details(s, link, data, r)); return box; }
    if (r.installed && !r.newer) {   // installed already: the panel's own "Connect" (its catalog row and its checks)
      line.append(button(t("web.tools.connect"), "btn", () => connect(s, r.tool)));
      return box;
    }
    if (open && !read && !single) {   // the chosen plugin of many: being read, or its read failed (why, and again)
      const own = looks.get(key(s.name, link, r.name));
      if (!own) load(s, link, r.name);
      const gone = own?.data && !(own.data.entries || []).some((x) => x.name === r.name);   // the repo no longer has it
      if (own?.error || gone) {
        box.append(el("p", "tl-gh-err", own.error || own.data.why || t("web.tools.link_none")),
          button(t("web.tools.link_retry"), "btn", () => { looks.delete(key(s.name, link, r.name)); load(s, link, r.name); again(s.name); }));
      } else box.append(wait());
      return box;
    }
    line.append(button(single ? pressLabel(s, r) : t("web.tools.link_install"), single ? "btn primary" : "btn", () => {
      if (read && !(r.risk || []).length) { press(s, link, data, r); return; }
      opened.set(s.name, r.name);
      load(s, link, r.name);
      again(s.name);
    }, pressed.get(`${s.name}|${r.name}`)));
    return box;
  }

  // the rows of the plugins: from the look of the repo, each one read as its own look once it is asked for
  function rows(s, link, data) {
    const pick = opened.get(s.name) || data.open;
    const one = pick && looks.get(key(s.name, link, pick))?.data;
    return data.entries.map((r) => {
      const read = one && pick === r.name ? (one.entries.find((x) => x.name === r.name) || r) : r;
      return row(s, link, one && pick === r.name ? one : data, read, data.entries.length === 1);
    });
  }

  function wait() {
    const w = el("div", "tl-gh-wait");
    w.append(el("span", "spin-dot"), t("web.tools.link_reading"));
    return w;
  }

  function body(s, link, lk) {
    if (!lk || lk.pending) return [wait()];
    if (lk.error) return [el("p", "tl-gh-err", lk.error), button(t("web.tools.link_retry"), "btn", () => {
      looks.delete(key(s.name, link)); load(s, link); again(s.name);
    })];
    const data = lk.data;
    if (data.kind === "hub-plugin") {
      return [el("p", "tl-sub", t("web.tools.link_hub_plugin")), button(t("web.tools.link_open_plugins"), "btn", () => {
        hub.openSettings("plugins");
        dispatchEvent(new CustomEvent("hub-plugins-find", { detail: link.trim() }));
      })];
    }
    if (data.kind !== "plugins") return [el("p", "tl-gh-err", data.why || t("web.tools.link_none"))];
    const out = rows(s, link, data);
    if (data.others) out.push(el("p", "tl-sub", t("web.tools.link_others", { count: data.others })));
    if ((data.skipped || []).length) {
      out.push(el("p", "tl-sub", t("web.tools.link_skipped", { count: data.skipped.length,
        why: data.skipped.map((x) => `${x.name}: ${x.why}`).join("; ") })));
    }
    return out;
  }

  // the block in place of the catalog list while the field holds a link
  function view(s, link, pasted) {
    const box = el("div", "tl-gh");
    const lk = looks.get(key(s.name, link));
    const repo = link.trim().replace(/^\s*(?:https?:\/\/)?(?:www\.)?/i, "").replace(/[?#].*$/, "");
    const data = lk?.data;
    const src = [repo, data?.at ? t("web.tools.link_commit", { commit: data.at.slice(0, 7) }) : "",
      data?.entries?.length > 1 ? t("web.tools.link_catalog", { count: data.entries.length }) : ""].filter(Boolean).join(", ");
    box.append(el("div", "tl-gh-src", src));
    ask(s.name);
    if (server === false) { box.append(el("p", "tl-gh-err", t("web.tools.link_restart"))); return box; }
    if (!lk) want(s, link, pasted);   // not known yet whether the server takes it: an older one answers in words
    box.append(...body(s, link, lk));
    return box;
  }

  return { view, ready: () => server };
}
