// Connection to the page's server: the live core snapshot (SSE) and actions (POST with the X-Hub header).
import { $, icon, kit } from "./dom.js";
import { S, renderLive, renderSoon, keepMsgs } from "./state.js";
import { staleVersion } from "./updates.js";
import { adopt, retryFailed, sync } from "./timeline.js";
import { t, bare } from "./i18n.js";
import { capturing } from "./voice.js";
import { failedOnce, showWait } from "./backoff.js";
import { applyPatch } from "./stream-delta.js";
import { shareTextScale } from "./textscale.js";
import { lead, leads, setLive } from "./tabs.js";
import { forget } from "./unseen.js";
import { on as appCache, live as cacheGone, saveSoon, fromKeeper } from "./appcache.js";
import { keeping, streamUrl, learnLean, followKept } from "./appkept.js";
import { markState } from "./appstate.js";
import { on as appData, kept as keptByApp } from "./appdata.js";
import { inApp, noReload, reloadCovered, reloadLater } from "./quietreload.js";

// the phone app with its own outbox (AgentsHubData/1): a request with a client_id says it in a header too, so the app's
// proxy may keep the words until the hub answers (spec d3626933 §2.4); elsewhere nothing more is sent
const withClientId = (headers, cid) => (appData && cid ? { ...headers, "X-Hub-Client-Id": cid } : headers);

// the version of this page's own files (/static/v/<ver>/js/api.js): the phone app may start a page from its stored
// document, an earlier copy — the snapshot's page_v says when it is behind (reloadIfUpdated)
const PAGE_V = new URL(import.meta.url).pathname.match(/\/static\/v\/([^/]+)\//)?.[1] || "";

// html[data-snap] is on from the page's start, empty, and "1" from its first snapshot (take(), below). A page of an
// earlier hub has no such attribute at all: that is how the phone app's loading screen tells a hub that has not sent
// its state yet from one that never marks it. The app reads html[data-hub-state] (appstate.js) first; this mark stays
// for its earlier builds
document.documentElement.dataset.snap = "";

let bannerTimer, bannerStays = false;
// another banner faded or was closed while there is no connection: the connection status comes back at once, not with
// the next attempt (a pause is up to 60 s)
const bannerGone = () => (S.connOk === false ? setConn(false) : banner(""));
export function banner(text, stay = false) {
  const b = $("banner");
  b.textContent = text;
  b.classList.toggle("on", !!text);
  b.onclick = bannerGone;
  bannerStays = !!text && stay;
  b.onkeydown = null;
  delete b.dataset.offer;
  delete b.dataset.conn;   // the connection status (setConn) counts itself down and is named "Retry"; any other text is not
  b.removeAttribute("tabindex");
  b.removeAttribute("title");
  b.removeAttribute("aria-label");
  b.setAttribute("role", "status");
  clearTimeout(bannerTimer);
  if (text && !stay) bannerTimer = setTimeout(() => { if (b.textContent === text) bannerGone(); }, 10000);
}
// words that stay until calmGone(): false — nobody would see them (main is hidden or something lies over the banner: a phone's
// session list or side panel, a dialog) or the banner holds the page's own ("no connection", "updated")
export function calm(text) {
  if (bannerStays) return false;
  const b = $("banner");
  banner(text, true);
  const r = b.getBoundingClientRect();
  if (b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2))) return true;
  bannerGone();
  return false;
}
export const calmGone = (text) => { if ($("banner").textContent === text) bannerGone(); };

// the line of a page behind the hub (quietreload.js), for as long as it is behind: only over an empty banner or over
// itself — an error said meanwhile is read first, and it gives way to any other words (say, calm, the connection);
// press — what a press on it does
function offer(text, press) {
  const b = $("banner");
  if (capturing()) return;   // the recorder speaks there (the microphone's question)
  if (b.classList.contains("on") && (!b.dataset.offer || b.textContent === text)) return;
  banner(text, true);
  bannerStays = false;
  b.dataset.offer = "1";
  asButton(b, press);
}
function asButton(b, press) {
  b.setAttribute("tabindex", "0");
  b.setAttribute("role", "button");
  b.onclick = press;
  b.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); press(); } };
}

// the hub's words from a plugin (hub.banner, Plugin API 1.30): a single line, at most 300 characters, text only — it
// fades after 10 s, a click closes it; a banner held by the page itself ("no connection", "updated") is not covered;
// returns false also when the banner is not visible (narrow screen, session list)
export function say(text) {
  const line = [...String(text ?? "").replace(/\s+/g, " ").trim()].slice(0, 300).join("");
  // on a narrow screen in the session list (#/sessions) main is hidden and the banner lives in it: there is nothing to
  // show, so do not report it as shown
  if (!line || bannerStays || !$("banner").parentElement?.getClientRects().length) return false;
  banner(line);
  return true;
}

// the same status on a phone in the session list: a press tries right now, without changing the stream's usual retry
function connectNow(b) {
  if (!b) return;
  asButton(b, () => connect());
  b.setAttribute("title", t("web.main.feed_retry"));
}

// a snapshot arrives on every hub event: when the connection is back, clear only our own status, not someone else's error.
// The status is "Connecting to the hub… · in N s" (backoff.js showWait): `wait.nextAt` is when the next attempt starts
function setConn(ok) {
  const was = S.connOk;
  S.connOk = ok;
  document.documentElement.classList.toggle("hub-down", !ok);   // the loading plates stand still while there is no hub to wait for (clean.css)
  markState();
  account();
  const side = $("connection-side");
  if (side) {
    if (ok) side.textContent = ""; else showWait(side, wait.nextAt);
    side.classList.toggle("on", !ok);
    if (!ok) connectNow(side);
    else {
      side.onclick = side.onkeydown = null;
      side.removeAttribute("tabindex"); side.removeAttribute("title"); side.removeAttribute("aria-label");
      side.setAttribute("role", "status");
    }
  }
  const b = $("banner");
  if (!ok) {
    if (!b.dataset.conn) banner(t("web.api.no_conn"), true);   // already ours: only the time changes (showWait)
    showWait(b, wait.nextAt);
    b.dataset.conn = "1";
    connectNow(b);
  }
  else if (b.dataset.conn) banner("");
  // the band that speaks about the link (setup.js) repaints when it goes, comes back, or the next try is set
  if (was !== ok || ok === false) dispatchEvent(new Event("hub-link"));
}

// when the next attempt to reach the hub starts (ms), 0 — one is under way
export const nextTryAt = () => wait.nextAt || 0;

// "Settings" is the first item of the ☰ menu, with an account icon; the status light is on that item and on ☰ itself:
// green — connected; yellow — something worth knowing (a new version, a browser not answering, a plugin with a
// warning); red — no connection. What exactly is shown on the item's second line and in the tooltip
export function account() {
  const b = $("conn");
  if (!b) return;
  const notes = [];
  // the page's server stopped reading the journal (core/tail.py: it retries): the feed stands until it reads again
  if (S.connOk && S.snap?.reader?.ok === false) notes.push(t("web.api.note_reader"));
  if (S.connOk && staleVersion()) notes.push(t("web.api.note_update"));
  const down = (S.snap?.browsers || []).filter((x) => !x.up && !x.idle).length;   // same as browsersDown() in browsers.js
  if (S.connOk && down) notes.push(down === 1 ? t("web.api.note_browser_down") : t("web.api.note_browsers_down", { count: down }));
  const warn = S.connOk ? (S.snap?.plugins || []).filter((p) => p.warning && !p.disabled).length : 0;
  if (warn) notes.push(t("web.api.note_plugins", { count: warn }));
  // setup.js: its card is in "About the hub"; a check that did not finish says so, not "found a problem"
  const check = S.checkFailed === "web.api.note_check_unfinished" ? t("web.api.note_check_unfinished") : t("web.api.note_check");
  if (S.connOk && S.checkFailed) notes.push(check);
  // the hub as last seen on the phone (appcache.js) is not live while the stream's first snapshot is on its way: "connecting"
  const state = S.connOk === undefined ? "wait" : !S.connOk ? "off" : S.fromCache ? "wait" : notes.length ? "warn" : "ok";
  b.dataset.net = b.querySelector(".dot").dataset.s = state;
  const m = $("navmenu")?.querySelector(".dot");
  if (m) m.dataset.s = state;
  const ic = b.querySelector(".icon"), want = kit.icons.account || "";   // the account icon — a theme may have its own
  if ((ic.dataset.kit || "") !== want) { const n = icon("account"); n.dataset.kit = want; ic.replaceWith(n); }
  const said = [state === "off" ? t("web.api.state_off") : state === "wait" ? t("web.api.state_wait") : t("web.api.state_ok"), ...notes].join(", ");
  const text = `${t("web.settings.tab.general")}, ${said}`;
  const lb = b.querySelector(".lb");
  if (lb.textContent !== said) lb.textContent = said;
  b.setAttribute("aria-label", text);
  b.title = text;
  b.setAttribute("aria-current", String(S.selected === ":settings"));
  const about = [t("web.api.note_update"), check].includes(notes[0]);
  b.onclick = () => { location.hash = about ? "#/settings/about" : "#/settings"; };
}

// Left the page — close the stream: Chrome keeps the page in the back/forward cache together with the open
// /api/stream, and a browser has six connections per host — the sixth hub load waited for the feed (/api/timeline)
// forever. Came back with the "back" button — open the stream again, the server starts with a full snapshot
// wait: {fails — attempts in a row that did not get through, nextAt — when the next one starts, timer — that attempt}
// since — when the attempt under way started
let es = null;
const wait = { fails: 0, nextAt: 0, timer: null, since: 0 };
addEventListener("pagehide", () => { clearTimeout(wait.timer); wait.timer = null; dropNext(); es?.close(); es = null; });
// (a first load fires pageshow too, persisted=false: nothing to resume, and the timer of a tab opened in the background stays)
addEventListener("pageshow", (e) => { if (e.persisted) { resume(); if (!es) connect(); } });

// A tab in the background lets its stream go after HIDDEN_MS (tabs.js: a browser has six connections per host, six tabs
// each with a stream left none for the page's requests): unless it leads the background tabs, records a voice message
// or waits for a send's receipt. A quick look at another tab keeps it; back in front — a new stream, the server starts
// it with a full snapshot. The connection status is not touched: letting go is not an outage. `behind`: the snapshot on
// the page is from before the tab let go, until the new stream brings one — what reads "new" on returning to the tab
// (main.js) waits for it, the old one does not know what came in the meantime
const HIDDEN_MS = 30000;
let idle = false, hiding = null, behind = false;
let seenMsgs = null;   // the snapshot's messages last kept in S.msgs (take)
export const caughtUp = () => !behind;
// The phone app keeps a hub's window alive under another one or in the background (AgentsHubCache/1): the page there is
// the only one of its hub, so it always leads — but a hidden window needs no stream; it lets it go like a background tab
function letGo() {
  hiding = null;
  if (!document.hidden || (leads() && !appCache) || idle) return;
  if (capturing() || awaiting) return hide();   // later, when it is done
  clearTimeout(wait.timer);
  wait.timer = null;
  dropNext();
  es?.close();
  es = null;
  idle = true;
  behind = true;
  forget();
  setLive(false);
}
function resume() {
  clearTimeout(hiding);
  hiding = null;
  if (idle && !document.hidden) connect();
}
const hide = () => { clearTimeout(hiding); hiding = setTimeout(letGo, HIDDEN_MS); };
addEventListener("visibilitychange", () => (document.hidden ? hide() : resume()));
if (document.hidden) hide();   // opened in the background (a middle click): no visibilitychange until it is shown
lead(() => { if (idle) connect(); });   // the leading tab closed: this one keeps the stream for the background now
// the network is back (`fresh`: the pauses start over, an attempt that may hang on the dead route is replaced) or the
// tab is in front again — try right now; the feed on screen that did not load too. focus and visibilitychange come
// together: an attempt that started within 2 s is not started a second time. A background tab that let its stream go
// stays without one (it comes back when the tab is shown): the network back is no reason to take a connection
const kick = (fresh) => {
  if (S.connOk === false && !idle && (fresh || wait.timer || Date.now() - wait.since > 2000)) { if (fresh) wait.fails = 0; connect(); }
  retryFailed(fresh);
};
addEventListener("online", () => kick(true));
addEventListener("focus", () => { resume(); kick(false); });
addEventListener("visibilitychange", () => { if (!document.hidden) kick(false); });

// plugins' "new" (hub.addUnread): on every snapshot, when a plugin connects, and on hub.redraw. Each pass starts from
// the core's value (core_unread: the session rows from the snapshot are the same objects until the core sends them
// again), not from the plugin's previous answer; plugins run in the order they connected, the next one sees the
// previous one's answer
let applying = false;   // a plugin calls hub.redraw from its own addUnread — do not recurse
export function applyUnread() {
  if (!S.unread.length || applying) return;
  applying = true;
  try { applyAll(); } finally { applying = false; }
}
function applyAll() {
  for (const s of S.snap?.sessions || []) {
    s.core_unread ??= !!s.unread;
    s.unread = s.core_unread;
  }
  for (const { ext, fn } of S.unread) {
    for (const s of S.snap?.sessions || []) {
      try { const v = fn(s, S.snap); if (typeof v === "boolean") s.unread = v; }
      catch (err) { console.warn(t("web.ext.plugin_label", { name: ext }) + ": " + t("web.ext.unread_failed"), err); }
    }
  }
}

// fresh — the app's keeper is asked to drop what it kept (a kept frame did not apply, appkept.js)
export function connect(fresh = false) {
  clearTimeout(wait.timer);
  wait.timer = null;
  wait.nextAt = 0;   // an attempt is under way: the status says so until it fails
  wait.since = Date.now();
  // back in front, the lead, or a press on "Retry"; a tab still in the background that is not the lead lets it go again
  if (idle) { idle = false; setLive(true); if (document.hidden && !leads()) hide(); }
  if (S.connOk === false) setConn(false);
  dropNext();
  es?.close();
  es = stream(fresh);
}

// The phone app's way to the hub changed (spec d3212826 §6: at home it went direct, or the network changed): the
// stream moves with no break — a new one opens beside the one in use, on whatever way the app's proxy takes now, and
// the old one closes once the new one brought its snapshot; the page shows no "Connecting…" and the feed does not
// blink. The new one not up within NEXT_MS — it closes and the old one stays. No stream in use (it broke, the tab let
// it go) — an ordinary connect, now. Only the app calls it (window.__hubReroute below).
const NEXT_MS = 10000;
const OPEN_MS = 20000;   // a stream that has not opened (no first byte) by then failed: see stream()
let next = null, nextTimer = null;
function dropNext() {
  clearTimeout(nextTimer);
  nextTimer = null;
  next?.close();
  next = null;
}
export function reroute() {
  if (idle) return;   // a background tab without its stream gets one when it is shown, on the new way already
  // the app's keeper of the stream moves its own connection; the page's stream is the phone's — unless it turned out to
  // be the hub's (its first snapshot came with no `kept` before it: a window whose keeper is off sends it to the hub),
  // or it broke (the page waits out its pause): then a connect now, as any. A keeper's stream open but not live (an
  // outage) stays: the keeper is woken by the same change, and following again would read all it kept once more
  if (keeping && es && es.__keeper !== false && es.readyState !== EventSource.CLOSED) return;
  if (!es || es.readyState === EventSource.CLOSED || S.connOk === false) return connect();
  if (next) return;
  next = stream();
  nextTimer = setTimeout(dropNext, NEXT_MS);
}
if (inApp) window.__hubReroute = reroute;

// A page server that has just started sends what its reader has before the journal is read (tens of seconds on a big
// hub): an empty hub, seq 0, no sessions. Taken, it took the open chat off every page that reconnected after a restart
// of the page — the session gone, its feed dropped, then drawn anew from its top once the journal was read (on a phone:
// scrolling into a dark void, then the chat back at its start). A page that has seen the journal keeps showing it: the
// empty snapshot is held as the base of the stream's patches, the first one with the journal is taken (release). A
// journal really started anew is taken after HOLD_EMPTY_MS
const HOLD_EMPTY_MS = 180000;
const unread = (snap) => !snap?.seq && S.snap?.seq > 0;
function hold(me, snap, release) {
  if (!unread(snap)) { clearTimeout(me.__holdTimer); me.__held = null; return false; }
  if (!me.__held) {
    me.__holdTimer = setTimeout(() => { const s = me.__held; me.__held = null; if (me === es && s) release(s); }, HOLD_EMPTY_MS);
  }
  me.__held = snap;
  return true;
}

// one stream with its handlers: the one in use (`es`) applies what comes; the one opened beside it (`next`) becomes the
// one in use with its first snapshot; any other — an old one already replaced — is silent
function stream(fresh = false) {
  // delta=2: a patch carries the changed items of a big section, not the section (stream-delta.js); a server without
  // it ignores the parameter and sends whole sections. In the app with a keeper of the stream: kept=1 (appkept.js)
  const me = new EventSource(streamUrl(fresh, S.snap));
  // a request that neither answers nor fails (a phone that was locked and came back, a proxy that holds the connection)
  // raised no error, so nothing retried it and the status stayed grey for good (kick() repeats only after a failure).
  // No answer within OPEN_MS — the first byte, `onopen`, not the whole snapshot, so a big first snapshot on a slow link
  // is not cut — counts as a failure. A stream that opened is not watched here
  // The term grows with each failure in a row (20, 40, 60 s): a link or a proxy that holds the headers until the first
  // snapshot is built still gets through on a later attempt instead of being cut at the same point for ever
  const quiet = setTimeout(() => me.onerror(), window.__hubStreamFirstMs || OPEN_MS * Math.min(3, 1 + (wait.fails || 0)));
  const take = () => {
    behind = false;
    // the snapshot's records outlive it: a delivered message the snapshot no longer carries keeps its last record
    if (S.snap.messages !== seenMsgs) { seenMsgs = S.snap.messages; keepMsgs(seenMsgs); }
    // the keeper's stream opens on the phone, with or without the hub: the hub is reached at its first live frame
    if (keeping && S.connOk !== true) { wait.fails = 0; retryFailed(true); }
    cacheGone();   // the first screen kept on the phone (appcache.js) is replaced by the live one
    learnLean(S.snap);   // the hub's word on a thin first snapshot, for the next start (appkept.js)
    setConn(true);
    shareTextScale();   // "Files" learns the text size once the snapshot names its port
    applyUnread();
    adopt(S.snap);  // the stream has no feeds — only the ones the page already knows (timeline.js)
    if (reloadIfUpdated()) return;
    saveSoon();
    // the first one at once (the marks below say it is drawn), the next ones once per frame; neither breaks the text selection (state.js)
    // and so is one that settles which session is open (an empty address when the hub appears, a renamed one): its feed is asked for below
    const same = S.cur ? S.snap.sessions.some((s) => s.name === S.cur.name) : /^:(?!sessions$)/.test(S.selected || "");
    if (same && document.documentElement.dataset.snap) renderSoon(); else renderLive();
    // the list is drawn from a snapshot: the mark the phone app's loading screen waits for (the connection mark goes on
    // when the stream opens, before its first snapshot — megabytes on a big hub); it stays through a reconnect
    if (!document.documentElement.dataset.snap) document.documentElement.dataset.snap = "1";
    markState({ list: true });
    sync(S.cur?.name || S.selected);   // without #/s/... the hub is shown — load its feed (otherwise "Loading the feed..." hung forever)
  };
  me.addEventListener("snapshot", (e) => {
    const snap = JSON.parse(e.data);
    if (me === next && unread(snap)) return dropNext();   // the way beside reached a page server still reading its journal: the stream in use goes on
    if (me === next) {   // the stream opened beside: from its first snapshot it is the one in use
      clearTimeout(nextTimer);
      nextTimer = null;
      next = null;
      es?.close();
      es = me;
      wait.fails = 0;
    }
    if (me !== es) return;
    if (keeping && me.__keeper === undefined) me.__keeper = false;   // no `kept` before it: the hub's own stream
    me.__heldKept = false;
    if (hold(me, snap, release)) return;
    S.snap = snap;
    take();
  });
  // a held snapshot (hold) the journal reached: taken as the frame it came in — the keeper's live one as the keeper's
  // (its feeds seeded with it), any other as a snapshot of the stream
  const release = (snap) => {
    if (me.__heldKept) fromKeeper(snap, 0, true);
    else S.snap = snap;
    me.__heldKept = false;
    take();
  };
  // after that the server sends only the parts of the snapshot that changed (it used to be hundreds of KB a second):
  // a new object, so "the snapshot changed" comparisons see the change; the unchanged parts are the same objects
  me.addEventListener("patch", (e) => {
    const base = me.__held;
    if (me !== es || !(base || S.snap)) return;
    const patched = applyPatch(base || S.snap, JSON.parse(e.data));
    if (!patched) return connect();   // a patch was lost: a new stream starts with a full snapshot
    if (hold(me, patched, release)) return;
    if (base) return release(patched);
    S.snap = patched;
    take();
  });
  // what the app's keeper kept (appkept.js): live — the connection still open, taken as any snapshot; else the hub as
  // last seen, "connecting" until the next live snapshot (no feed asked meanwhile: S.fromCache)
  if (keeping) followKept(me, {
    kept: (snap, live, gen) => {
      if (me !== es) return;
      // the live connection the keeper holds reached a page server still reading its journal: held as any stream's
      if (live && unread(snap)) { fromKeeper(null, gen, live); me.__heldKept = true; hold(me, snap, release); return; }
      fromKeeper(snap, gen, live);
      if (!snap) return;
      if (live) return take();
      setConn(undefined);
      applyUnread();
      adopt(S.snap);
      renderLive();
    },
    fresh: () => { if (me === es) connect(true); },   // a kept frame did not apply: the keeper drops what it kept
  });
  // the keeper's stream opens on the phone: that is no sign of the hub (take() says it at the first live frame)
  me.onopen = () => { clearTimeout(quiet); if (me !== es || keeping) return; wait.fails = 0; setConn(true); retryFailed(true); };
  me.onerror = () => {
    clearTimeout(quiet);
    if (me === next) return dropNext();   // the way beside did not work: the stream in use goes on
    if (me !== es) return;
    // the browser reconnects on its own after a drop (CONNECTING), but a non-200 answer (502/503 while the core's page
    // restarts) closes the stream for good — the page stayed red until a manual reload. So we reconnect ourselves on
    // every failure, with the Fibonacci pause (backoff.js); the server starts a new stream with a full snapshot
    // (connect() and leaving the page cancel a pending retry)
    me.close();
    failedOnce(wait, connect);
    setConn(false);
    if (behind) renderLive();   // back in the tab with no hub: what came before the stream was let go is on the page at least
    // a stream refused for the sign-in looks like any drop to EventSource: ask once what it was (core/pagepass.py)
    fetch("/api/signin").then(async (r) => signinGone(r.status, await r.json().catch(() => ({})))).catch(() => {});
  };
  return me;
}

// the page's password (core/pagepass.py): 401 {code: "signin"} — this tab's sign-in is gone (the password changed, the
// cookie ran out): the page reloads into the sign-in form
export function signinGone(status, data) {
  if (status !== 401 || data?.code !== "signin") return false;
  location.reload();
  return true;
}

// a substantive refusal by the server (4xx except 408 and 429) — no point repeating it; otherwise (0 — no answer, 5xx,
// 408, 429) it may or may not have arrived: a retry with the same client_id is safe
export const refusal = (status) => status >= 400 && status < 500 && status !== 408 && status !== 429;

// with type, the body is sent as is with this Content-Type (an attachment file); without it, JSON
// keep — the caller follows a request the phone app keeps (cards.js an answer, as composer.js a message): its client_id
// goes in the header too, and the app's "kept" comes back as {kept: true}
export async function post(path, body, type, keep = false) {
  try {
    const headers = { "Content-Type": type ?? "application/json", "X-Hub": "1" };
    const r = await fetch(path, { method: "POST", headers: keep ? withClientId(headers, body?.client_id) : headers,
      body: type === undefined ? bare(JSON.stringify(body)) : body });
    if (keep && r.status === 503 && keptByApp(r)) return { kept: true, status: r.status };
    const data = await r.json().catch(() => ({}));
    signinGone(r.status, data);
    return r.ok ? { data } : { error: data.error || t("web.api.rejected"), status: r.status, data };
  } catch {
    return { error: t("web.api.no_answer"), status: 0 };   // status 0 — no answer (a drop, the server is not responding)
  }
}

// the id for retrying a message: crypto.randomUUID exists only on https and localhost, and the page is also opened over plain http
export function newClientId() {
  const b = crypto.getRandomValues(new Uint8Array(16));
  return [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
}

// Input field transport (API 1.28): an owner message is POST /api/send with a client_id (its own or a new one); the
// core does not duplicate a repeat of the same id within a day. Receipt {ok, receipt, client_id, status, data?, error?}:
// receipt is accepted (the core accepted it; a repeat of an already accepted one too: there is one message; data.seq,
// data.id are the number and the message id), refused (the hub or the core refused with a reason, status 4xx — no point
// repeating), queued (API 1.29: in the hub's mailbox, the core did not decide within 3 s — the outcome comes later,
// receiptOf), unknown (no answer, a drop or a server failure — it may or may not have arrived: a retry with the same
// client_id is safe), kept (the phone app holds it and sends it when the hub answers: appsend.js follows it); status is
// the response code, 0 — no response. While it is on its way the tab does not reload itself on a new page version: the
// reload would cut the send off
export async function sendMessage(body) {
  const cid = typeof body?.client_id === "string" && body.client_id ? body.client_id : newClientId();
  awaitingReceipt(1);
  try {
    const r = await fetch("/api/send", { method: "POST", headers: withClientId({ "Content-Type": "application/json", "X-Hub": "1" }, cid),
      body: bare(JSON.stringify({ ...body, client_id: cid })) });
    if (r.status === 503 && keptByApp(r)) return { ok: true, receipt: "kept", client_id: cid, status: r.status };
    const data = await r.json().catch(() => ({}));
    // a hub before 1.29 answered {ok} without receipt — that means "accepted"
    if (r.ok) return { ok: true, receipt: data?.receipt === "queued" ? "queued" : "accepted", client_id: cid, status: r.status, data };
    const refused = refusal(r.status);
    return { ok: false, receipt: refused ? "refused" : "unknown", client_id: cid, status: r.status,
             error: data.error || t(refused ? "web.api.rejected" : "web.api.no_answer") };
  } catch {
    return { ok: false, receipt: "unknown", client_id: cid, status: 0, error: t("web.api.no_answer") };
  } finally {
    awaitingReceipt(-1);
  }
}

// The outcome of a send, later (API 1.29): GET /api/send/receipt — {receipt: accepted (seq, id) | pending (in the
// mailbox) | refused (error, code?, seq) | unknown (the core never received it, it is not in the mailbox)}; if the
// server does not answer — {receipt: null}
export async function receiptOf(session, client_id) {
  try {
    const r = await fetch("/api/send/receipt?" + new URLSearchParams({ session, client_id }), { headers: { "X-Hub": "1" } });
    const data = await r.json().catch(() => ({}));
    return r.ok && data.receipt ? data : { receipt: null, status: r.status };
  } catch {
    return { receipt: null, status: 0 };
  }
}

// sends on their way and fields waiting for a receipt after queued: while there are any, the tab does not reload itself (a late refusal would have nowhere to be shown)
let awaiting = 0;
export function awaitingReceipt(delta) { awaiting = Math.max(0, awaiting + delta); }

// Whoever sent with the answer "queued" asks for the outcome with this: less and less often until the core decides.
// accepted — it is a message; refused (error) — the core said no; lost — the core has not known it for UNKNOWN_SURE and it is
// not in the outbox (so it was not received: a retry with the same client_id gives a single message); stuck — no decision
// in RECEIPT_GIVE_UP (stop asking, do not take the words back: the core delivers them when it frees up, a retry would double)
const RECEIPT_GIVE_UP = 10 * 60000;
const UNKNOWN_SURE = 60000;
export async function awaitDecision(session, client_id) {
  awaitingReceipt(1);
  try {
    const until = Date.now() + RECEIPT_GIVE_UP;
    let lost = 0;   // since when the core has not known it
    for (let pause = 1000; ; pause = Math.min(pause * 2, 10000)) {
      await new Promise((ok) => setTimeout(ok, pause));
      const got = await receiptOf(session, client_id);
      if (got.receipt === "accepted") return { receipt: "accepted", seq: got.seq };
      if (got.receipt === "refused") return { receipt: "refused", error: got.error };
      lost = got.receipt === "unknown" ? lost || Date.now() : 0;
      if (lost && Date.now() - lost >= UNKNOWN_SURE) return { receipt: "lost" };
      if (Date.now() >= until) return { receipt: "stuck" };
    }
  } finally {
    awaitingReceipt(-1);
  }
}

// A hub restart waits while the tab holds something that is not on the server (core/restart.py, page.held): a voice
// message or a plugin's recording (data-hub-hold) must not be cut off by a restart. What we hold is reported to the
// server on change and every 30 s while we hold it; a closed tab releases at once (pagehide), a crashed one is
// forgotten by the server after 150 s (HOLD_TTL)
const TAB = Math.random().toString(36).slice(2, 12);
let heldSent = "", heldAt = 0;
function pageHolds() {
  const out = capturing() ? ["voice"] : [];
  const mark = document.documentElement.getAttribute("data-hub-hold");
  if (mark !== null) out.push(mark || "plugin");
  return out;
}
setInterval(() => {
  const holds = pageHolds(), key = holds.join(",");
  if (key === heldSent && (!key || Date.now() - heldAt < 30000)) return;
  heldSent = key;
  heldAt = Date.now();
  // it did not arrive (the server is restarting) — retry on the next tick, not after 30 s (a release should not wait 150 s)
  post("/api/hold", { tab: TAB, holds }).then((r) => { if (r.error && heldSent === key) heldSent = null; });
}, 2000);
// the tab was closed or reloaded — release at once (keepalive: the request survives leaving the page)
addEventListener("pagehide", () => {
  if (heldSent === "") return;   // null — the last send did not arrive: release too
  heldSent = "";
  fetch("/api/hold", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json", "X-Hub": "1" },
    body: JSON.stringify({ tab: TAB, holds: [] }) }).catch(() => {});
});

// The hub was updated (a new version of the page or extensions) — reload the tab; typed text is not lost: while
// there is anything in a field, only a banner is shown (pages update automatically).
let loaded = null;
let behindBy = null;   // the version the app's page was told of and stayed (reloadIfUpdated)
// what a reload would lose: text in a textarea, text the owner typed into any other field (a card's field, a plugin's
// input: marked by an input event, so a value set without one does not count) and files attached to a message and not
// sent yet (the text of the message box is kept in localStorage, the files are not); what holds changes that are no text
// (a window with a tick) or says that they were lost marks itself: data-unsaved
const typed = new WeakSet();
addEventListener("input", (e) => { if (e.target) typed.add(e.target); }, { capture: true, passive: true });
function unsaved() {
  if (Object.values(S.pending).some((l) => l?.length) || document.querySelector("[data-unsaved]")) return true;
  for (const f of document.querySelectorAll("textarea, input, [contenteditable]:not([contenteditable=false])")) {
    if (f.tagName === "TEXTAREA") { if (f.value.trim() || f.dataset.held) return true; }
    else if (typed.has(f) && (f.tagName === "INPUT" ? /^(text|search|url|email|tel|password|number|)$/.test(f.type) && f.value.trim() : f.textContent.trim())) return true;
  }
  return false;
}
// In the phone app the page may be an earlier copy of the document (the app's store answers it at once and asks the hub
// beside): its files behind the snapshot's page_v — the same as a new version. Once per version (sessionStorage): a
// document that is still the old one after the reload is not reloaded in a loop
const RELOADED = "hub.reloaded_for";
function behindFiles() {
  const v = S.snap.page_v;
  if (!appCache || !v || !PAGE_V || v === PAGE_V) return false;
  try { return sessionStorage.getItem(RELOADED) !== v; } catch { return false; }
}
function reloadNow() {
  if (behindFiles()) try { sessionStorage.setItem(RELOADED, S.snap.page_v); } catch { return false; }
  location.reload();
  return true;
}
// what a reload would cut off or lose: a recording (voice, data-hub-hold — pageHolds), a send on its way, what is not saved
const holding = () => unsaved() || pageHolds().length > 0 || awaiting > 0;
// In the phone app the page is not reloaded under the reader (quietreload.js), nor at its start: the chat it is about to
// draw would wait for all the new files (13 s instead of 5 on a slow way). One start is not left as it is: the document is
// an earlier copy and some of its files, lost from the app's cache, came from the hub of today (pagecache.py marks them)
// And a plugin switched off or removed must stop, a microphone it holds too: only a reload takes its code off the page.
// The core's own modules (with a base) are not counted: a hub that has just started may name them a moment later
const running = new Set();
function pluginGone() {
  if (!S.snap.extensions) return false;
  const now = new Set(S.snap.extensions.filter((e) => !e.base).map((e) => e.name));
  for (const n of now) running.add(n);
  return [...running].some((n) => !now.has(n));
}
function reloadIfUpdated() {
  const v = S.snap.version, gone = inApp && pluginGone();
  if (!v) return false;
  if ((!loaded || v === loaded) && !behindFiles()) {
    loaded = v;
    if (behindBy) { behindBy = null; noReload(); if ($("banner").dataset.offer) banner(""); }   // rolled back
    return false;
  }
  if (inApp) {
    const start = !loaded && !behindBy;
    if (behindBy !== v) { behindBy = v; dispatchEvent(new Event("hub-updated")); }   // what a reload would have cleared (updates.js)
    reloadLater(offer, holding, reloadNow);
    if ((gone || (start && globalThis.hubMixedFiles && behindFiles())) && !document.hidden && !holding()) reloadCovered(holding, reloadNow);
    return false;
  }
  if (holding()) { banner(t("web.api.updated"), true); return false; }
  return reloadNow();
}
