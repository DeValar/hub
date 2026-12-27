// The phone app's page behind the hub (another version of the page's files or of an extension): it is not reloaded while
// the person sees it. The app's window (WebKit) keeps the last picture of a page that reloads and lets the finger
// scroll it, with nobody to draw what comes under the edge: seconds of a dark empty chat, until the new page is there.
// So the reload waits for the moment nobody looks: the page has been hidden for QUIET_MS (another hub's window or the
// list of hubs is over it, a computer's or an Android phone's app is in the background) and still runs with the hub
// answering; something would be lost — it is looked at again while the page is hidden. An
// iPhone freezes a page soon after the app leaves the screen: a reload started there would stop halfway and be found
// broken on the return, so a timer that comes LATE_MS after its time starts nothing.
// No such moment may come to an app that is only opened and put away: the banner says the hub was updated, a press on it
// reloads the page under a still plate (cover) that has nothing to scroll.
import { t } from "./i18n.js";

export const inApp = /\bAgentsHub\/[0-9.]+ \((iOS|Android)\)/.test(navigator.userAgent);
const QUIET_MS = 5000;
const LATE_MS = 2000;
const PAUSE_MOST = 300000;   // the hub does not answer: asked less and less often
const COVER_MS = 20000;   // the plate goes by itself if the page is still here: the reload did not come

let due = null;    // {held, reload} — the page is behind: held() — a reload would lose something, reload() — do it
let timer = 0, pause = QUIET_MS;
// a file is being picked: on Android the system's chooser covers the app, the page is hidden under it, and its answer
// comes to this document only. Until it is chosen, cancelled, or the page is seen again
let picking = false;
for (const ev of ["click", "change", "cancel"]) addEventListener(ev, (e) => { if (e.target?.matches?.("input[type=file]")) picking = ev === "click"; }, true);

async function whenHidden(since) {
  const late = () => !due || !document.hidden || Date.now() - since > pause + LATE_MS;   // seen again, or frozen on the way: nothing until the next look away
  if (late()) return;
  if (!picking && !due.held()) {
    // no answer: the app closed its way to the hub (it went to the background), or no hub — nothing to load from
    const there = await fetch("/api/signin", { cache: "no-store", signal: AbortSignal.timeout(LATE_MS) }).then((r) => r.ok, () => false);
    if (!due || !document.hidden) return;   // seen again meanwhile. A slow answer is no freeze: asked again later
    if (!there || late()) pause = Math.min(pause * 2, PAUSE_MOST);
    else if (!due.held()) return due.reload();
  }
  arm();
}
function arm() {
  clearTimeout(timer);
  if (!due || !document.hidden) return;
  const since = Date.now();
  timer = setTimeout(() => whenHidden(since), pause);
}
addEventListener("visibilitychange", () => {
  pause = QUIET_MS;
  if (!document.hidden) picking = false;
  arm();
});

// the last picture of the page before it goes: a plate over all of it, the feed under it not there to be scrolled
function cover() {
  const n = document.createElement("div");
  n.className = "reload-cover";
  n.setAttribute("role", "status");
  n.textContent = t("web.main.loading");
  document.body.append(n);
  document.documentElement.classList.add("reloading");
  const off = () => { n.remove(); document.documentElement.classList.remove("reloading"); };
  setTimeout(off, COVER_MS);
  return off;
}
const drawn = () => new Promise((ok) => { setTimeout(ok, 300); requestAnimationFrame(() => requestAnimationFrame(ok)); });

export async function reloadCovered(held, reload) {
  if (document.querySelector(".reload-cover")) return;   // on its way already
  const off = cover();
  await drawn();
  // a message left just as the plate went up waits for its answer; the app was put away on the way
  if (held() || document.hidden) off();
  else reload();
}

// Called on every snapshot while the page is behind. offer(text, press) — api.js's: the line in the banner when nothing
// else is said there; with a draft, files, a recording or a send on its way it says what the page waits for
export function reloadLater(offer, held, reload) {
  const first = !due;
  due = { held, reload };
  if (first) arm();
  const say = () => offer(t(held() ? "web.api.updated_held" : "web.api.updated_app"), press);
  const press = () => {
    if (held()) return say();
    reloadCovered(held, reload);
  };
  say();
}
// the hub is back at the version of this page: nothing to reload for
export function noReload() {
  due = null;
  clearTimeout(timer);
}
