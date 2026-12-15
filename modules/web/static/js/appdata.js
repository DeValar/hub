// The phone app's own store of this hub's page (spec d3626933 §2.3–2.4): what the page asks the phone to keep — its
// drafts, the chat it had open, where it was reading — written by the app's proxy to the phone's disk, sealed with the
// hub's key and wiped when the hub is unpaired; and the outbox, where the app keeps the owner's words until the hub
// answers them. Only in a window of the app that marks its User-Agent "AgentsHubData/1"; a browser, and an earlier app,
// keep what they always kept (localStorage) and nothing here runs.
//
// The proxy answers /__app/… itself, never the hub. A value is the page's own text: the app does not read it.
// Writes wait DELAY after the last change (typing writes once per pause) and go at once when the page is hidden. A
// request with keepalive outlives the page going away, but the browser lets all of them together carry at most 64 KiB:
// on the way out only the small values go (SMALL in all); a big one (a feed) is written while the page is in front.

export const on = typeof navigator !== "undefined" && /\bAgentsHubData\/1\b/.test(navigator.userAgent);
const KV = "/__app/kv", OUTBOX = "/__app/outbox";
export const DELAY = 400;
export const SMALL = 60 * 1024;
const HEADERS = { "X-Hub": "1" };

const waiting = new Map();   // name -> text, or null: to remove
let timer = 0;

const size = (s) => (s == null ? 0 : new TextEncoder().encode(s).length);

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

// keep `text` under `name` (null — remove it): written after DELAY, or at once when the page is hidden
export function put(name, text, delay = DELAY) {
  if (!on) return;
  waiting.set(name, text ?? null);
  // at once (a sent draft's removal must not wait); a hidden page may be going away: as on the way out
  if (!delay) return void flush(document.visibilityState === "hidden");
  if (!timer) timer = setTimeout(() => flush(false), delay);
}

function send(name, text, keepalive) {
  const url = `${KV}/${encodeURIComponent(name)}`;
  const init = text == null ? { method: "DELETE", headers: HEADERS, keepalive }
    : { method: "PUT", headers: { ...HEADERS, "Content-Type": "text/plain;charset=utf-8" }, body: text, keepalive };
  return fetch(url, init).then((r) => r.ok, () => false);
}

// write what waits. leaving — the page is going away: only what fits the keepalive budget goes (the smallest first);
// a big value stays waiting for the page's next turn in front — it was written before, when it changed, unless it
// changed in the last DELAY
export function flush(leaving = false) {
  clearTimeout(timer);
  timer = 0;
  const all = [...waiting].sort((a, b) => size(a[1]) - size(b[1]));
  let budget = SMALL;
  const done = [];
  for (const [name, text] of all) {
    const n = size(text) + name.length + 64;
    if (leaving && n > budget) continue;
    if (leaving) budget -= n;
    waiting.delete(name);
    done.push(send(name, text, leaving));
  }
  if (!leaving && waiting.size) timer = setTimeout(() => flush(false), DELAY);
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
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") flush(true); });
  addEventListener("pagehide", () => flush(true));
}
