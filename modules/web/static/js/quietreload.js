// The phone app's page behind the hub (another version of the page's files or of an extension): it is not reloaded while
// the person sees it. The app's window (WebKit) keeps the last picture of a page that reloads and lets the finger
// scroll it, with nobody to draw what comes under the edge: seconds of a dark empty chat, until the new page is there.
// So the reload waits for the moment nobody looks: the page has been hidden for QUIET_MS (another hub's window or the
// list of hubs is over it, a computer's or an Android phone's app is in the background) and still runs with the hub
// answering; not so, or something would be lost — it is looked at again QUIET_MS later, while the page is hidden. An
// iPhone freezes a page soon after the app leaves the screen: a reload started there would stop halfway and be found
// broken on the return, so a timer that comes LATE_MS after its time starts nothing.
// No such moment may come to an app that is only opened and put away: the banner says the hub was updated, a press on it
// reloads the page under a still plate (cover) that has nothing to scroll.
import { t } from "./i18n.js";

export const inApp = /\bAgentsHub\/[0-9.]+ \((iOS|Android)\)/.test(navigator.userAgent);
const QUIET_MS = 5000;
const LATE_MS = 2000;
const COVER_MS = 20000;   // the plate goes by itself if the page is still here: the reload did not come

let due = null;    // {held, reload} — the page is behind: held() — a reload would lose something, reload() — do it
let timer = 0;
// a file is being picked: on Android the system's chooser covers the app, the page is hidden under it, and its answer
// comes to this document only. Until the page is seen again
let picking = false;
addEventListener("click", (e) => { if (inApp && e.target?.matches?.("input[type=file]")) picking = true; }, true);

async function whenHidden(since) {
  const quiet = () => document.hidden && Date.now() - since < QUIET_MS + LATE_MS && !picking && !due.held();
  if (quiet()) {
    // no answer: the app closed its way to the hub (it went to the background), or no hub — nothing to load from
    const there = await fetch("/api/signin", { cache: "no-store", signal: AbortSignal.timeout(LATE_MS) }).then((r) => r.ok, () => false);
    if (there && quiet()) return due.reload();
  }
  arm();
}
function arm() {
  clearTimeout(timer);
  if (!due || !document.hidden) return;
  const since = Date.now();
  timer = setTimeout(() => whenHidden(since), QUIET_MS);
}
addEventListener("visibilitychange", () => { if (!document.hidden) picking = false; arm(); });

// the last picture of the page before it goes: a plate over all of it, the feed under it not there to be scrolled
function cover() {
  const n = document.createElement("div");
  n.className = "reload-cover";
  n.setAttribute("role", "status");
  n.textContent = t("web.main.loading");
  document.body.append(n);
  document.documentElement.classList.add("reloading");
  setTimeout(() => { n.remove(); document.documentElement.classList.remove("reloading"); }, COVER_MS);
}
const drawn = () => new Promise((ok) => { setTimeout(ok, 300); requestAnimationFrame(() => requestAnimationFrame(ok)); });

// Called on every snapshot while the page is behind. offer(text, press) — api.js's: the line in the banner when nothing
// else is said there; with a draft, files, a recording or a send on its way — the line of a browser's tab, no press
export function reloadLater(offer, held, reload) {
  const first = !due;
  due = { held, reload };
  if (first) arm();
  const say = () => offer(t(held() ? "web.api.updated" : "web.api.updated_app"), held() ? null : press);
  const press = async () => {
    if (held()) return say();
    cover();
    await drawn();
    reload();
  };
  say();
}
