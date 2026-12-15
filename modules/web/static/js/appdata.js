// The phone app's own store of this hub's page (spec d3626933 §2.3–2.4): what the page asks the phone to keep — its
// drafts, the chat it had open, where it was reading — written by the app's proxy to the phone's disk, sealed with the
// hub's key and wiped when the hub is unpaired; and the outbox, where the app keeps the owner's words until the hub
// answers them. Only in a window of the app that marks its User-Agent "AgentsHubData/1"; a browser, and an earlier app,
// keep what they always kept (localStorage) and nothing here runs.
//
// The proxy answers /__app/… itself, never the hub. A value is the page's own text: the app does not read it.
// A change waits at most DELAY (changes within it go as one write, the latest value of each name) and goes at once when
// the page is hidden or going away. A request with keepalive outlives the page going away, but the browser lets all of
// them together carry at most 64 KiB: on the way out only the small values go (SMALL in all); a big one (a feed) waits
// for the page's next turn in front. One write of a name at a time, in order; one that the app did not take for a
// reason that passes (no answer) is tried again a few times, later each time, unless a newer value of the name came.

export const on = typeof navigator !== "undefined" && /\bAgentsHubData\/1\b/.test(navigator.userAgent);
const KV = "/__app/kv", OUTBOX = "/__app/outbox";
export const DELAY = 400;
export const AGAIN = 2000;
export const SMALL = 60 * 1024;
const HEADERS = { "X-Hub": "1" };

export const MOST_TRIES = 5, LONGEST = 30000;
const waiting = new Map();   // name -> text, or null: to remove
const busy = new Map();      // name -> its writes on their way
const latest = new Map();    // name -> the number of its latest write sent: only that one may be tried again
const tries = new Map();     // name -> the times its waiting value was not taken
let timer = 0, leaving = false, serial = 0;
let carried = 0;             // keepalive bytes on their way: the browser's budget is for all of them together

const size = (s) => (s == null ? 0 : new TextEncoder().encode(s).length);
const away = () => leaving || document.visibilityState === "hidden";

// the kept values of these names ("feeds.*" — every value under "feeds."): {name: text}; {} when there is no store
export async function load(names) {
  if (!on || !names.length) return {};
  try {
    const r = await fetch(`${KV}?keys=${encodeURIComponent(names.join(","))}`, { headers: HEADERS });
    if (!r.ok) return {};
    const d = await r.json();
    return d && typeof d.values === "object" && d.values ? d.values : {};
  } catch {
    return {};
  }
}

// keep `text` under `name` (null — remove it): written within `delay`, or at once (0 — a sent draft's removal must
// not wait; a page that is hidden or going away writes as on the way out)
export function put(name, text, delay = DELAY) {
  if (!on) return;
  waiting.set(name, text ?? null);
  tries.delete(name);
  if (!delay) return void flush(away());
  later(delay);
}

function later(ms) {
  if (!timer) timer = setTimeout(() => flush(away()), ms);
}

// -> the status of the app's answer, 0 — none
function send(name, text, keepalive) {
  const url = `${KV}/${encodeURIComponent(name)}`;
  const init = text == null ? { method: "DELETE", headers: HEADERS, keepalive }
    : { method: "PUT", headers: { ...HEADERS, "Content-Type": "text/plain;charset=utf-8" }, body: text, keepalive };
  return fetch(url, init).then((r) => r.status, () => 0);
}

// write what waits. out — the page is going away: only what fits the keepalive budget left goes (the smallest first),
// and a name whose earlier write is still on its way goes too (the page may not live to see it end); a big value stays
// waiting for the page's next turn in front. A write the app did not take for a reason that passes (no answer, 5xx but
// its disk — 507) is tried again, later each time and at most MOST_TRIES times, and only if it is the latest write of
// its name and no newer value waits: an older value never comes back over a newer one
export function flush(out = false) {
  clearTimeout(timer);
  timer = 0;
  const all = [...waiting].sort((a, b) => size(a[1]) - size(b[1]));
  const done = [];
  for (const [name, text] of all) {
    if (busy.get(name) && !out) continue;   // after the one on its way (its end flushes again)
    const n = size(text) + name.length + 64;
    if (out && carried + n > SMALL) continue;
    if (out) carried += n;
    waiting.delete(name);
    const mine = ++serial;
    latest.set(name, mine);
    busy.set(name, (busy.get(name) || 0) + 1);
    done.push(send(name, text, out).then((status) => {
      if (out) carried -= n;
      if (busy.get(name) > 1) busy.set(name, busy.get(name) - 1); else busy.delete(name);
      const passing = status === 0 || (status >= 500 && status !== 507);
      const t = (tries.get(name) || 0) + 1;
      if (passing && latest.get(name) === mine && !waiting.has(name) && t < MOST_TRIES) {
        waiting.set(name, text);
        tries.set(name, t);
      }
      if (waiting.size) later(passing ? Math.min(LONGEST, AGAIN * 2 ** (t - 1)) : 0);
      return status >= 200 && status < 300;
    }));
  }
  if (!out && waiting.size) later(DELAY);
  return Promise.all(done);
}

// the owner's words the app keeps until the hub answers (Outbox): [{id, at, target, state, status, body, answer}]
export async function outbox() {
  if (!on) return [];
  try {
    const r = await fetch(OUTBOX, { headers: HEADERS });
    const d = r.ok ? await r.json() : null;
    return Array.isArray(d?.entries) ? d.entries : [];
  } catch {
    return [];
  }
}
// the person's "send again" (a refused, stale or paused entry)
export const again = (id) => fetch(`${OUTBOX}/${encodeURIComponent(id)}/again`, { method: "POST", headers: HEADERS })
  .then((r) => r.ok, () => false);
// the page has the outcome (or the person took the words back)
export const drop = (id) => fetch(`${OUTBOX}/${encodeURIComponent(id)}`, { method: "DELETE", headers: HEADERS })
  .then((r) => r.ok, () => false);
// a send's answer that means "kept on the phone, it goes when it can" (the app's proxy, not the hub)
export const kept = (response) => !!response && response.headers?.get?.("X-Hub-Outbox") === "kept";

if (on) {
  // (these come first: this module is loaded before the ones that write through it, so their last writes on the way
  // out already see the page leaving)
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") flush(true);
    else if (waiting.size) later(0);   // back in front: what the way out held back goes now
  });
  addEventListener("pagehide", () => { leaving = true; flush(true); });
  addEventListener("pageshow", () => { leaving = false; if (waiting.size) later(0); });
}
