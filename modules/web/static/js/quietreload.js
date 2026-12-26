// The phone app's page behind the hub (another version of the page's files or of an extension): it is not reloaded while
// the person sees it. The app's window (WebKit) keeps the last picture of a page that reloads and lets the finger
// scroll it, with nobody to draw what comes under the edge: seconds of a dark empty chat, until the new page is there.
// So the reload waits for the moment nobody looks: the page has been hidden for QUIET_MS (another hub's window or the
// list of hubs is over it, a computer's or an Android phone's app is in the background) and still runs with the hub
// answering. An iPhone freezes a page soon after the app leaves the screen: a reload started there would stop halfway and
// be found broken on the return, so a page that ran on late (its timer came after LATE_MS more) starts nothing.
// No such moment comes to an app that is only opened and put away: the banner says the hub was updated, a press on it
// reloads the page under a still plate (cover) that has nothing to scroll; and the app's next start is on the new files.
import { t } from "./i18n.js";

export const inApp = /\bAgentsHub\/[0-9.]+ \((iOS|Android)\)/.test(navigator.userAgent);
const QUIET_MS = 5000;
const LATE_MS = 2000;
const COVER_MS = 20000;   // the plate goes by itself if the page is still here: the reload did not come

let due = null;    // {held, reload} — the page is behind: held() — what a reload would lose, reload() — do it
let timer = 0;

async function whenHidden(since) {
  const quiet = () => due && document.hidden && Date.now() - since < QUIET_MS + LATE_MS && !due.held();
  if (!quiet()) return;
  try {
    if (!(await fetch("/api/signin", { cache: "no-store", signal: AbortSignal.timeout(LATE_MS) })).ok) return;
  } catch { return; }   // the app closed its way to the hub (it went to the background), or no hub: nothing to load from
  if (quiet()) due.reload();
}
function arm() {
  clearTimeout(timer);
  if (!due || !document.hidden) return;
  const since = Date.now();
  timer = setTimeout(() => whenHidden(since), QUIET_MS);
}
addEventListener("visibilitychange", arm);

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

// Called on every snapshot while the page is behind. banner — api.js's: its words stay until the page is reloaded
export function reloadLater(banner, held, reload) {
  const first = !due;
  due = { held, reload };
  if (first) arm();
  if (held()) return;   // a draft with files, a recording, a send on its way: nothing is offered until it is done
  const b = document.getElementById("banner"), text = t("web.api.updated_app");
  if (b.textContent === text) return;   // as it is: a banner said anew on every snapshot is read out again and again
  banner(text, true);
  b.setAttribute("role", "button");
  b.setAttribute("tabindex", "0");
  const go = async () => {
    if (due.held()) return banner("");
    cover();
    await drawn();
    due.reload();
  };
  b.onclick = go;
  b.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } };
}
