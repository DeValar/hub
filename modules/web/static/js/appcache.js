// The phone app's first screen: the hub as it was last seen, drawn at once at the next start, before the hub answers —
// the list of sessions and the last rows of the chats opened last; the live snapshot and the fresh rows replace it as they
// come (the feed asks only for the rows after the kept revision while the page server is the same run).
//
// Only in the app whose window marks its User-Agent "AgentsHubCache/1": that build keeps each hub in its own WebView
// store and deletes it when the hub is unpaired. A browser, and an earlier build of the app, keep nothing on disk.
// Kept in this page's localStorage (the hub's own origin on the phone): at most MAX characters — the snapshot first,
// then the feeds of the FEEDS sessions looked at last, ROWS rows each, as many as fit; written SAVE_MS after a change
// and at once when the page is hidden (the app went to the background, another hub's window came over it).
import { S } from "./state.js";
import { markState } from "./appstate.js";
import { keptFeeds, seedFeeds } from "./timeline.js";

export const KEY = "hub.first_screen.v1";
export const MAX = 1500000;
export const FEEDS = 5;
export const ROWS = 60;
const SAVE_MS = 2000;
const root = document.documentElement;

export const on = /\bAgentsHubCache\/1\b/.test(navigator.userAgent);

// what goes to storage: the snapshot without its feeds, then the feeds that fit
export function pack(snap, feeds, max = MAX) {
  const { timelines, ...rest } = snap;
  const base = { v: 1, at: Date.now(), snap: rest, feeds: [] };
  let text = JSON.stringify(base);
  if (text.length > max) return null;   // a hub bigger than the store: no first screen rather than a cut one
  for (const f of feeds) {
    const next = JSON.stringify({ ...base, feeds: [...base.feeds, f] });
    if (next.length > max) break;
    base.feeds.push(f);
    text = next;
  }
  return text;
}

let timer = 0;
export function save() {
  clearTimeout(timer);
  timer = 0;
  if (!on || !S.snap || S.fromCache) return;   // nothing live yet: what is kept stays as it was
  const text = pack(S.snap, keptFeeds(FEEDS, ROWS));
  try {
    if (text) localStorage.setItem(KEY, text);
    else localStorage.removeItem(KEY);
  } catch { /* the store is full or refused: the next start simply waits for the hub */ }
}
export function saveSoon() {
  if (on && !timer) timer = setTimeout(save, SAVE_MS);
}
if (on) {
  addEventListener("visibilitychange", () => { if (document.hidden) save(); });
  addEventListener("pagehide", save);
}

// At the start, before the stream: the kept hub on the screen (html.from-cache — the app's loading screen goes, the
// connection status still says it is connecting). -> true when something was drawn from it
export function restore() {
  if (!on || S.snap) return false;
  let kept;
  try { kept = JSON.parse(localStorage.getItem(KEY) || "null"); } catch { kept = null; }
  if (!kept || kept.v !== 1 || !kept.snap || typeof kept.snap !== "object" || !Array.isArray(kept.snap.sessions)) return false;
  S.snap = kept.snap;
  S.fromCache = true;
  seedFeeds(Array.isArray(kept.feeds) ? kept.feeds : [], S.snap);
  root.classList.add("from-cache");
  markState();
  return true;
}

// the first live snapshot is on the page: the kept one is gone from the screen
export function live() {
  if (!S.fromCache) return;
  S.fromCache = false;
  root.classList.remove("from-cache");
  markState();
}
