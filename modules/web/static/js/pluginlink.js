// Settings -> Plugins: a GitHub link in the search. The hub reads the repo aside (POST /api/tools/link, core/linkadd.py:
// nothing is connected or installed by a look) and says what it is. A plugin of Claude Code or Codex: what it holds,
// what it may run, and "Install" — exactly what was shown (POST /api/tools/add, no session: it lands in "Claude and
// Codex plugins", "Give to a session…" there). A page plugin of the hub keeps its own way: its code is checked first
// (the block plugins.js had before, `legacy`). A server without these points (no `link` in /api/marketplaces) — that
// block as before.
import { el } from "./dom.js";
import { post } from "./api.js";
import { t } from "./i18n.js";

const looks = new Map();   // `${link}|${entry}` -> {pending, data, error}
const pressed = new Set();   // `${link}|${entry}` in flight
const said = new Map();    // link -> the answer to the last press
let redraw = () => {};

function load(link, entry) {
  const k = `${link}|${entry || ""}`;
  if (looks.has(k)) return;
  looks.set(k, { pending: true });
  post("/api/tools/link", { link, ...(entry ? { entry } : {}) }).then((got) => {
    looks.set(k, got.error ? { error: got.error } : { data: got.data });
    redraw();
  });
}

const holds = (r) => [["skills", "web.tools.link_n_skills"], ["commands", "web.tools.link_n_commands"],
  ["agents", "web.tools.link_n_agents"], ["mcp", "web.tools.link_n_mcp"]]
  .filter(([k]) => (r.counts || {})[k]).map(([k, w]) => t(w, { count: r.counts[k] })).join(", ");

function list(items) {
  const ul = el("ul", "plugin-meta plugin-link-list");
  for (const x of items) ul.append(el("li", null, x));
  return ul;
}

function group(g) {
  if (g.kind === "hook" && (g.events || []).length) return t("web.tools.link_hooks", { count: g.count, events: g.events.join(", ") });
  if (g.kind === "script") return t("web.tools.link_programs", { count: g.count, exts: (g.exts || []).join(", ") });
  if (g.kind === "mcp") return t("web.tools.link_servers", { count: g.count, names: (g.names || []).join(", ") });
  return `${g.label || g.kind} (${g.count}): ${(g.names || []).join(", ")}`;
}

async function press(link, data, r, done) {
  const k = `${link}|${r.name}`;
  pressed.add(k);
  redraw();
  const got = await post("/api/tools/add", { link, entry: r.name, at: data.at, code: r.code, rights: r.rights });
  pressed.delete(k);
  if (got.data?.changed) said.set(link, { text: t("web.tools.link_changed"), warn: true });
  else said.set(link, { text: got.error || got.data?.text || "", warn: !!got.error });
  for (const x of [...looks.keys()]) if (x.startsWith(`${link}|`)) looks.delete(x);
  if (!got.error) done();
  redraw();
}

function entry(link, data, r, many) {
  const box = el("div", "plugin-link-entry");
  const head = el("p");
  head.append(el("b", null, r.name), ...((r.risk || []).length ? [" ", el("span", "plugin-full", `⚠ ${t("web.dom.risk_code")}`)] : []));
  box.append(head);
  if (r.description) box.append(el("p", "plugin-what clamp-2", r.description));
  const facts = [holds(r), r.code && !(r.risk || []).length ? t("web.tools.link_text_only") : "",
    r.installed && !r.newer ? t("web.tools.link_installed") : "",
    r.newer ? t("web.tools.link_newer", { old: (r.installed || "").slice(0, 7), new: (r.code || "").slice(0, 7) }) : ""];
  if (facts.some(Boolean)) box.append(el("p", "plugin-meta", facts.filter(Boolean).join(". ")));
  if ((r.groups || []).length) box.append(el("p", "plugin-meta", t("web.tools.link_may_run")), list(r.groups.map(group)));
  // before a first install every right in full: the groups only count them (an update names what is new, in full, below)
  if (!r.installed && (r.runs || []).length) box.append(list(r.runs));
  if (r.where) box.append(el("p", "plugin-meta", t("web.tools.link_where", { where: r.where })));
  if (r.newer && (r.wider || []).length) box.append(el("p", "plugin-warn", `⚠ ${t("web.tools.link_wider")}`), list(r.wider));
  if (r.newer && (r.holders || []).length) box.append(el("p", "plugin-meta", t("web.tools.link_update_too", { names: r.holders.join(", ") })));
  // "⚠ " opens a warning as elsewhere on this page (Clean draws its own mark in place of the first letter)
  if (r.code && !data.catalog?.official) box.append(el("p", "plugin-warn", `⚠ ${t("web.tools.link_third_party")}`));
  return [box, r.code === undefined && many ? "look" : r.installed && !r.newer ? "" : "install"];
}

// "Try again" after a failed look: the answer is forgotten and asked anew
function again(k, retry) {
  const b = el("button", "btn small", t("web.tools.link_retry"));
  b.type = "button";
  b.addEventListener("click", () => { looks.delete(k); retry(); redraw(); });
  return b;
}

// the block for a pasted link (the field's text: a `tree/<branch>/<folder>` tail names a plugin); legacy() — the
// earlier "check and install" block (a page plugin of the hub, an older server); done — the catalog lists are fetched
// again after an install
export function linkView(link, legacy, done, refresh, server) {
  redraw = refresh;
  if (server !== true) return legacy();
  load(link);
  const lk = looks.get(`${link}|`);
  const box = el("div", "plugin-link");
  if (!lk || lk.pending) { box.append(el("p", null, t("web.tools.link_reading"))); return box; }
  if (lk.error) { box.append(el("p", "plugin-warn", `⚠ ${lk.error}`), again(`${link}|`, () => load(link))); return box; }
  const data = lk.data;
  if (data.kind === "hub-plugin") return legacy();
  if (data.kind !== "plugins") { box.append(el("p", "plugin-warn", data.why || "")); return box; }
  const many = data.entries.length > 1;
  for (const row of data.entries) {
    const one = looks.get(`${link}|${row.name}`)?.data;
    const [part, act] = entry(link, one || data, (one?.entries || []).find((x) => x.name === row.name) || row, many);
    const bar = el("div", "plugin-actions");
    const k = `${link}|${row.name}`;
    const own = looks.get(k);   // its look failed, or the repo no longer has it
    const failed = own?.error || (own?.data && !(own.data.entries || []).some((x) => x.name === row.name) &&
      (own.data.why || t("web.tools.link_none")));
    if (failed) {   // its look failed: why, and once more
      part.append(el("p", "plugin-warn", `⚠ ${failed}`));
      bar.append(again(k, () => load(link, row.name)));
    } else if (act === "look") {
      const b = el("button", "btn small", t("web.plugins.link_look"));
      b.type = "button";
      b.disabled = !!own?.pending;
      b.addEventListener("click", () => { load(link, row.name); redraw(); });
      bar.append(b);
    } else if (act === "install") {
      const r = (one?.entries || []).find((x) => x.name === row.name) || row;
      const b = el("button", "btn small primary", pressed.has(k) ? t("web.tools.link_installing") :
        t(r.newer ? ((r.wider || []).length ? "web.tools.link_update_rights" : "web.tools.link_update") : "web.plugins.link_install"));
      b.type = "button";
      b.disabled = pressed.has(k);
      b.addEventListener("click", () => press(link, one || data, r, done));
      bar.append(b);
    }
    part.append(bar);
    box.append(part);
  }
  if (data.others) box.append(el("p", "plugin-meta", t("web.tools.link_others", { count: data.others })));
  const got = said.get(link);
  if (got?.text) box.append(el("p", "plugin-note" + (got.warn ? " warn" : ""), got.text));
  return box;
}
