// The page's state for the phone app's loading screen: html[data-hub-state], part of the page ↔ app contract
// (mobile/PAGE-CONTRACT.md). first-paint.js puts it on, empty, before the first paint, so an app tells this page from an
// earlier hub's (no attribute at all) from the start. Its value comes from the page's own state, not from its markup — a
// redesign of the connection mark or of the list does not move the moment the app lifts its screen:
//   ""        the hub's state is not on the screen yet: connecting, or the first snapshot is on its way
//   "off"     the same, and the stream failed: the page tries again
//   "cached"  the hub as last seen on this phone (appcache.js), while the stream is on its way
//   "ok"      the list is drawn from the hub's first snapshot; it stays through a reconnect
// The hub's sign-in page (signin.py) says "signin", or "ok" when it has nothing to type in. A word an app does not know
// lifts its screen as "ok" does: waiting is only "" and "off".
// The marks an app read before this attribute (#conn .dot[data-s], html[data-snap], html.from-cache) stay on the page as
// they were: phones keep earlier builds of the app.
import { S } from "./state.js";

let listed = false;

// -> called where any of them changes, in the same task: the app's look between two tasks sees them together
export function markState({ list = false } = {}) {
  if (list) listed = true;
  const root = document.documentElement;
  const state = S.fromCache ? "cached" : listed ? "ok" : S.connOk !== undefined && !S.connOk ? "off" : "";
  if (root.dataset.hubState !== state) root.dataset.hubState = state;   // each snapshot calls it: no change, no write
}
markState();
