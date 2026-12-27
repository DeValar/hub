// What voice control reads to answer a question: only what the page has or can ask its own server for — the snapshot, the
// feed of a session, its search. Nothing is kept or summed up here, and only what the question needs goes further (to
// OpenAI, see main.js). The words are other people's and other sessions': loop.js lets nothing be done because of them.
import { S } from "/static/js/state.js";
import { limitEngines } from "/static/js/engines.js";
import { windowName } from "/static/js/limits.js";
import { ofWaiting, live } from "./intents.js";
import { screenText } from "./look.js";
import { plain } from "./phrases.js";

const ROWS = 12, ROW = 400, LAST = 1200;   // rows of a feed's end, characters of a row and of the last message
let searches = 0;
const ALL = 8000;       // characters of all that is told of a session
const NEAR = 250;       // ms the feed may take to go with the question
const FOUND = 15, HITS = 12, WAIT = 6000;
const KINDS = { in: "to it", out: "it said", sys: "note" };

const cut = (s, n) => { const one = String(s ?? "").replace(/\s+/g, " ").trim(); return one.length > n ? `${one.slice(0, n)}…` : one; };
export function ago(ts, now = Date.now() / 1000) {
  if (!ts) return "";
  const m = Math.max(0, Math.round((now - ts) / 60));
  return m < 1 ? "just now" : m < 120 ? `${m} min ago` : m < 2880 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`;
}
const compact = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v && !(Array.isArray(v) && !v.length)));
async function get(url) {
  const r = await fetch(url, { signal: AbortSignal.timeout(WAIT) });
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}
const stateOf = (s) => ({ waiting: "waits for the person", working: "works on it now", idle: "its turn is over, nothing runs in it now (the work itself may be unfinished)", asleep: "asleep since its last turn (the work itself may be unfinished)" })[s.status] || s.status;
const asked = (p) => (p.input?.questions || []).map((q) => cut([q.question, (q.options || []).map((o) => o.label).join(" / ")].filter(Boolean).join(" — "), ROW));
// what a session waits for from the person: a question, a permission, a tool, a spec — whatever the page shows it by
const awaited = (s) => (s.status !== "waiting" ? [] : [...(s.pending || []).flatMap((p) => { const q = asked(p); return q.length ? q : [cut(["permission", p.tool, p.input?.description || p.input?.command].filter(Boolean).join(": "), ROW)]; }),
  ...(s.requests || []).filter((r) => r.state === "needs-owner").map((r) => cut(`tool ${r.tool}: ${r.why || ""}`, ROW)), ...(s.label ? [cut(s.label, ROW)] : [])]);
const needed = (s) => [...(s.pending || []), ...(s.requests || []).filter((r) => r.state === "needs-owner")].map((x) => x.tool).filter(Boolean).join(", ");
// a session's line as a person reads it: without markup, code, addresses and the numbers of the inside
const TAG = /<\/?(?:feed|b|i|code|pre|a|br|p|div|span|details|summary|system|[a-z]+(?:-[a-z]+)+)(?:\s[^<>]*)?>/gi;
const NUMBER = /\b(?:[mqd]\d{4,}(?:x\d+)?|[0-9a-f]{7,40})\b/g;   // of a message, a card, a task; of a commit
export const clean = (s) => String(s ?? "").replace(TAG, " ").replace(/\{\s*"[^{}]*\}?/g, " ").replace(/`+/g, "").replace(/(?<![\w*])(\*{1,3})(?=\S)([^*]+?)(?<=\S)\1(?![\w*])/g, "$2")
  .replace(/https?:\/\/([^/\s)]+)\S*/g, "$1").replace(NUMBER, (x) => (/^\d+$/.test(x) || /^[a-f]+$/.test(x) ? x : ""))
  .replace(/\(\s*[,;]?\s*\)/g, " ").replace(/\s+([,.;:!?])/g, "$1").replace(/\s+/g, " ").trim();
const gist = (s) => clean(s.gist?.text || s.out_head || "");

function row(i) {
  const who = i.kind === "in" ? i.from?.name || { owner: "the person", core: "the hub itself" }[i.from?.kind] || i.from?.kind || "" : "";
  return `${ago(i.ts)}, ${KINDS[i.kind]}${who ? ` from ${who}` : ""}: ${cut(i.text, ROW)}`;
}
async function session({ id }) {
  const s = live().find((x) => x.name === id);
  if (!s) return "There is no session with this id.";
  let feed = [];
  try { feed = (await get(`/api/timeline?session=${encodeURIComponent(id)}`)).items || []; } catch { feed = null; }
  const said = (feed || []).filter((i) => KINDS[i.kind] && i.text), last = said.findLast((i) => i.kind === "out");
  const rows = said.filter((i) => i !== last).slice(-ROWS).map(row), out = compact({ id, "what it is": cut(s.about, 200), state: stateOf(s), since: ago(s.since),
    "what it needs from the person": awaited(s), "waits for": cut(s.waiting?.text, ROW), "tasks given to it": tasksOf(id).slice(-ROWS).map(task),
    "runs in the background": (s.background || []).map((b) => `${cut(b.title, 120)}, since ${ago(b.since)}`), "its executors at work": s.executors_live || 0,
    "in short": s.gist && `${ago(s.gist.ts)}: ${cut(gist(s), ROW)}`, "for the person who comes back": s.away && `${ago(s.away.ts)}: ${cut(s.away.text, LAST)}`,
    "doing now": s.status === "working" ? cut(s.recap?.text, ROW) : "", "its last message": last && `${ago(last.ts)}: ${cut(last.text, LAST)}`,
    "the end of the feed, the oldest first": feed ? rows : "could not be read" });
  while (rows.length && JSON.stringify(out).length > ALL) rows.shift();   // the oldest go, not the newest: what is longer is cut at its end on the way
  return out;
}

// the same from the snapshot alone, at once and short
function brief(id) {
  const s = live().find((x) => x.name === id);
  return s && compact({ id, state: stateOf(s), since: ago(s.since), "what it needs from the person": awaited(s), "waits for": cut(s.waiting?.text, 250),
    "runs in the background": (s.background || []).slice(0, 4).map((b) => cut(b.title, 100)), "its executors at work": s.executors_live || 0,
    "doing now": s.status === "working" ? cut(s.recap?.text, 250) : "", "in short": s.gist && `${ago(s.gist.ts)}: ${cut(gist(s), 300)}`,
    "for the person who comes back": s.away && `${ago(s.away.ts)}: ${cut(s.away.text, 600)}`, "its last message begins": cut(s.out_head, 300), "what it is": gist(s) ? "" : cut(s.about, 200) });
}
// what goes with the question itself: the short one and the end of the feed, unless that one is slow to come
async function soon({ id }) {
  const feed = await Promise.race([get(`/api/timeline?session=${encodeURIComponent(id)}`).catch(() => null), new Promise((ok) => setTimeout(ok, NEAR))]);
  const said = (feed?.items || []).filter((i) => KINDS[i.kind] && i.text), last = said.findLast((i) => i.kind === "out");
  return compact({ ...brief(id), "its last message begins": last ? "" : cut(live().find((x) => x.name === id)?.out_head, 300), "its last message": last && `${ago(last.ts)}: ${cut(last.text, 800)}`,
    "just before and after it": said.filter((i) => i !== last).slice(-3).map((i) => row(i).slice(0, 220)) });
}
// its line for the plate, in its own words: { kind, text, ts }; null — it has said nothing yet
export function headline(id) {
  const s = live().find((x) => x.name === id), one = (kind, text, ts) => (text ? { id, kind, text: cut(text, 220), ts } : null);
  return s && (one("waits", s.status === "waiting" && ((s.pending || []).flatMap(asked)[0] || s.label || needed(s)), s.since) || (s.status === "working" && one("works", clean(s.recap?.text), s.recap?.ts)) || one(s.status === "working" ? "works" : "rests", gist(s), s.gist?.ts || s.out_head_ts));
}
const byState = (state) => live().filter((s) => s.status === state).sort((a, b) => (b.last_out || 0) - (a.last_out || 0)).map((s) => s.name);
const heard = () => live().filter((s) => (s.gist?.ts || 0) > Date.now() / 1000 - 3600 && clean(s.gist.text).replace(/[^\p{L}]/gu, "").length > 3).sort((a, b) => (b.role === "agent") - (a.role === "agent") || b.gist.ts - a.gist.ts)
  .map((s) => ({ id: s.name, text: cut(clean(s.gist.text), 90).replace(/([^.!?\u2026])$/, "$1.") }));
export const known = { news: heard, working: () => byState("working"), waiting: () => byState("waiting"),
  limits: () => windows().map(([id, n, w]) => ({ id, window: windowName(n), left: 100 - Math.round(w.used * 100) })) };

const tasksOf = (id) => (S.snap?.delegations || []).filter((d) => d.session === id);
const task = (d) => `${d.state}, ${ago(d.since)}: ${cut(d.words || d.context, 200)}`;

// a word of the request is there by its beginning: the endings differ, the same word in another language comes from the model too
// Short words ("CI") only when there are no longer ones: with none left every session would be found
const long = (all) => { const got = all.filter((w) => w.length > 2); return got.length ? got : all; };
const stems = (words) => long(plain(words || "").split(" ").filter(Boolean)).map((w) => w.slice(0, Math.max(4, w.length - 2)));
// a word in a session's name is worth more than one in its texts. A short one counts only as a whole word ("CI" is not in
// "pricing"), and in a writing without spaces — wherever it stands; in Korean a word has two letters and its
// endings are joined to it: found by its beginning, as the long ones are
const found = (w, name, all) => (/[\p{sc=Han}\p{sc=Hiragana}\p{sc=Katakana}]/u.test(w) ? (name.includes(w) ? 3 : all.includes(w) ? 1 : 0)
  : w.length < (/\p{sc=Hangul}/u.test(w) ? 2 : 3) ? (` ${name} `.includes(` ${w} `) ? 3 : all.includes(` ${w} `) ? 1 : 0) : name.includes(w) ? 3 : all.includes(` ${w}`) ? 1 : 0);
// when it last did something: an executor may have said nothing to anybody
const lately = (s) => Math.max(s.gist?.ts || 0, s.out_head_ts || 0, s.away?.ts || 0, ["working", "waiting"].includes(s.status) ? s.since || 0 : 0) || s.since || 0;   // going to sleep is nothing done
function sessions({ words, state, minutes }) {
  const own = stems(words), since = minutes > 0 ? Date.now() / 1000 - minutes * 60 : 0, spoke = (s) => s.gist?.ts || s.out_head_ts || 0;
  const score = (s) => { const name = plain(s.name), all = ` ${plain([s.name, s.about, gist(s), s.away?.text, s.recap?.text].join(" "))} `; return own.reduce((n, w) => n + found(w, name, all), 0); };
  const all = live().filter((s) => (!state || s.status === state || (state === "waiting" && ofWaiting(s))) && (!since || spoke(s) >= since || s.status === "working"))
    .map((s) => [score(s), s]).filter(([n]) => !own.length || n).sort(([a, x], [b, y]) => b - a || lately(y) - lately(x));
  if (!all.length) return "No such sessions.";
  const line = ([, s]) => `${s.name} | ${stateOf(s)}, ${ago(s.since)} | ${cut(s.pending?.length ? asked(s.pending[0])[0] || gist(s) : gist(s) || s.about, 180)}${spoke(s) ? ` | said ${ago(spoke(s))}` : ""}`;
  return [`${all.length} in all${all.length > FOUND ? `, the first ${FOUND}` : ""}:`, ...all.slice(0, FOUND).map(line)].join("\n");
}

function windows() {
  const engines = limitEngines(), all = engines.length ? engines.map((e) => [e.id, e.limits]) : [[S.snap?.limits?.engine || "claude", S.snap?.limits]];
  return all.flatMap(([id, lim]) => Object.entries(lim?.windows || {}).filter(([, w]) => typeof w.used === "number" && !(w.resets && w.resets <= Date.now() / 1000)).map(([n, w]) => [id, n, w]));   // a window that has started anew has no reading yet
}
const HUB = {
  cards: () => live().flatMap((s) => (s.pending || []).map((p) => `${p.qid || p.id} | ${s.name} | ${asked(p)[0] || cut(p.tool, 60)}`)),
  tasks: () => (S.snap?.delegations || []).slice(-30).reverse().map((d) => `${d.session} | ${task(d)}`),
  schedule: ({ id }) => (S.snap?.schedule || []).filter((j) => !["removed", "done"].includes(j.state) && (!id || j.session === id)).slice(0, 40)
    .map((j) => `${j.session} | ${j.when || j.kind} | ${j.state}${j.last_run ? `, last ran ${ago(j.last_run)}` : ""} | ${cut(j.prompt || j.command, 140)}`),
  limits() {
    return windows().map(([id, n, w]) => {
      const used = Math.round(w.used * 100);
      return `${id}, ${windowName(n)}: used ${used}%, left ${100 - used}%${w.resets ? `, starts anew ${new Date(w.resets * 1000).toLocaleString()}` : ""}`;
    });
  },
  now: () => [["Works now", sessions({ state: "working" })], ["Waits for the person", sessions({ state: "waiting" })], ["Said something within the last hour", sessions({ minutes: 60 })]].map(([k, v]) => `${k}: ${v}`),
};
const hub = (args) => HUB[args.what]?.(args).join("\n") || "Nothing.";

async function search({ id, words }) {
  if (!live().some((s) => s.name === id)) return "There is no session with this id.";
  const own = long((words || "").split(/\s+/).filter(Boolean)).slice(0, 3), hits = new Map(), end = performance.now() + WAIT;
  if (!own.length) return "Give the words to look for.";
  // the past comes in portions, the newest first: gone on with until there is enough, all is searched or the time is over
  const one = async (w, tab) => { try { return await portions(w, tab); } catch { return false; } };   // what was found by then stays
  const portions = async (w, tab) => {
    for (let cursor = "", all = false; !all;) {
      const got = await get(`/api/history/search?session=${encodeURIComponent(id)}&q=${encodeURIComponent(w.length > 5 ? w.slice(0, -1) : w)}&before=999999999999&tab=${tab}${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`);
      for (const h of got.hits || []) hits.set(h.key, h);
      if (got.done || hits.size >= HITS) return true;
      if (got.failed || got.unavailable || got.unparsed || got.building || got.cancelled || !got.cursor || performance.now() > end) return false;
      cursor = got.cursor;
    }
  };
  const whole = (await Promise.all(own.slice(0, 2).map((w) => one(w, `dive${++searches}`)))).every(Boolean);
  const found = [...hits.values()].sort((a, b) => b.seq - a.seq).slice(0, HITS).map((h) => `${ago(h.ts)}: ${cut(h.snippet, 300)}`).join("\n");
  return [found || (whole ? "Not found." : "Not found in the newer part."), whole ? "" : "The older part has not been searched: do not say that it is not there."].filter(Boolean).join("\n");
}

export const reads = { soon, session, sessions, hub, search, read: () => screenText() };
