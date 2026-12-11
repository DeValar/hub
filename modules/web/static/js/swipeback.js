// "Back" in the phone app, as a phone's own apps do it: the screen follows the finger and the one it came from lies under it.
// A chat, the schedule, the updates and a linked hub's page go back to the list of sessions, a section of Settings to the list of
// sections, the skills of a session to its chat, a plugin's view to where it was opened from; the "‹" button is the same motion
// without a finger, and the app's own back (Android's system gesture, through window.__hubBack below) drives it too.
// Where the screen to go back to is the list, the list lies under the screen; where it is another screen of main's (the chat under
// the skills, the place a plugin's view was opened from), the screen being left is held as a copy of itself and the other is
// drawn under it (the address changes as the pull begins; a pull that stays gives it back, and a view of a plugin is kept alive
// meanwhile: no `hide`, `show` or `open` comes to it, its text and scroll stay).
//
//   - from the leading edge (the left one; the right in a right-to-left page) a finger pulls the screen aside; the list under
//     it shifts a third of the way and is dimmed, both come to rest together. Only transform and opacity move: no layout
//   - let go past the half, or with a quick flick, and the screen goes away on its own; let go earlier and it comes back.
//     The rest of the way takes as long as it has left to go, never more than SETTLE ms, on a decelerating curve
//   - "reduce motion": nothing moves; a swipe from the edge past a short distance simply goes back
//   - going back leaves no entry in the history: when the entry before this one is where it goes, the history steps back,
//     else the address is replaced (a system back from the list then does not return to the chat it came from)
//   - only in the phone app (html.in-app), only on a narrow screen: a browser keeps its own back, and there is one gesture
//     of the system there
//   - a chat opened from the list comes in the same way run backward (comeIn): from the trailing edge over the list, which
//     shifts and dims, ENTER ms on the same curve. It can be stopped on its way: "‹" (or the system's back) sends it back from
//     where it is, a finger at the edge takes it where it is; "reduce motion": the chat simply is there
//
// The app asks the page whether it takes the swipe that has begun at a point (window.__hubBack.usable(x, y)) and leaves it to
// the page where the page has its strip. Where the page has a back but no strip (the header, the field, the other edge of a
// right-to-left page, a plugin's view: what a plugin lays out at its edge keeps every tap, so a view has no strip) the iPhone app
// runs the page's own back (__hubBack.back(), the "‹" motion) and Android's system back drives the pull (started, pulled, ended);
// an app of an earlier version and a page of an earlier hub (no answer): the app's own back works as it did.
const root = document.documentElement;
const narrowQuery = matchMedia("(max-width: 760px)");
const reduced = matchMedia("(prefers-reduced-motion: reduce)");

const SLOP = 8;         // px before the direction is decided
const SETTLE = 280;     // ms for the whole width
const ENTER = 300;      // ms for a chat that comes in over the list (comeIn)
const MIN = 120;        // ms for the shortest rest of the way
const PARALLAX = 0.3;   // the screen under moves this part of its width
const DIM = 0.18;       // how dark the screen under is at the start
const FLICK = 0.4;      // px/ms toward the inside: a flick that goes back from anywhere past a few steps
const HALF = 0.5;       // of the width: let go past it and the screen goes
const EASE = "cubic-bezier(0.32, 0.72, 0, 1)";   // --ease-drawer (css/tokens.css): a decelerating curve that starts gently, so the hand-over from the finger has no jump

let target = () => null;   // set by init: the address of the screen to go back to, or null (there is none from here)
let stripHere = () => true;   // set by init: does a finger's strip stand over this screen (a plugin's view has none)
let hold = () => {};       // set by init: (on, dropped) the page keeps the view being left alive while its copy is pulled
let g = null;              // the finger: { x0, y0, id, rtl, W, samples, mode: "wait"|"drag"|"no" }
let run = null;            // what moves now: { top, below, ghost, dim, to, W, dir, p, app, undo, pending, kept, enter }
let busy = false;          // the screen is settling: a new touch waits
let later = null;          // a "back" asked (ctx.close(), "‹") while the screen was held: made when it is let go, if it stays

const $ = (id) => document.getElementById(id);
const sign = () => (getComputedStyle(root).direction === "rtl" ? -1 : 1);
const inApp = () => root.classList.contains("in-app");
const covered = () => !!document.querySelector("dialog[open], .lightbox:not([hidden]), .msg-menu");
const usable = () => inApp() && narrowQuery.matches && !!target() && !covered();

// ---- the history
// An entry the page opened by a new address remembers the address it was opened from (history.state.sbFrom). A back that
// leads to exactly that steps the history back; any other goes by replacing the entry. Either way the system's own back from
// the screen it lands on does not bring the screen just left back, and the window can be closed.
const hashOf = (url) => { try { return new URL(url).hash; } catch { return ""; } };
const marked = () => history.state && typeof history.state === "object" ? history.state : {};
const mark = (from) => history.replaceState({ ...marked(), sbFrom: from }, "");
let replacing = null;   // a replace of ours that is on its way: the entry keeps where its predecessor was opened from
if (marked().sbFrom === undefined) mark(null);
addEventListener("hashchange", (e) => {
  stopFling();
  if (replacing) { mark(replacing.from); replacing = null; return; }
  // Two changes in a row bring two events after both are done: the entry that is current now was opened by the last of them,
  // from the address that one leaves; an event about an address that is no longer current says nothing of this entry.
  // (a traversal brings an entry that is marked already)
  if (marked().sbFrom === undefined && hashOf(e.newURL) === location.hash) mark(hashOf(e.oldURL));
});

// go to `to` and leave no entry of this screen behind
function leave(to) {
  if (location.hash === to) return;
  if (marked().sbFrom === to) { history.back(); return; }
  replacing = { from: marked().sbFrom ?? null };
  location.replace(to);
}

function parts() {
  const app = $("app");
  return { app, main: app?.querySelector(":scope > main"), aside: app?.querySelector(":scope > aside") };
}

// The screen under: the list of sessions or of Settings' sections is the page's side column (aside), and it is there already. Any
// other screen to go back to (a chat from the skills of a session, a plugin's view from where it was opened) is drawn by the page
// in main, where the screen being left is: it is held as a copy of itself (the ghost) that goes with the finger, and the screen to
// go back to is drawn under it at once (the address changes as the pull begins). Let go short, and the address goes back.
const sideScreen = (to) => to === "#/sessions" || to === "#/settings";

// the copy of main as it stands: the same markup, no ids, the scrolled blocks where they were, nothing to press. What a copy
// cannot be (a playing video, a frame, a canvas) is a blank box of the same size: nothing starts again, nothing is drawn twice
const LIVE = "video, iframe, canvas";
function ghostOf(main, app) {
  const ghost = main.cloneNode(true);
  ghost.removeAttribute("id");
  for (const n of ghost.querySelectorAll("[id]")) n.removeAttribute("id");
  ghost.classList.add("sb-ghost");
  ghost.setAttribute("aria-hidden", "true");
  ghost.inert = true;
  const was = [main, ...main.querySelectorAll("*")], now = [ghost, ...ghost.querySelectorAll("*")];   // before the boxes below take their places
  now.forEach((n, i) => {   // the node of the copy and the one of main it came from stand at the same place of the walk
    if (!n.matches(LIVE) || !was[i]?.matches(LIVE)) return;
    const size = was[i].getBoundingClientRect(), box = document.createElement("div");
    box.className = "sb-box";
    box.style.cssText = `width:${size.width}px;height:${size.height}px`;
    n.replaceWith(box);
  });
  app.append(ghost);
  was.forEach((n, i) => { if ((n.scrollTop || n.scrollLeft) && now[i]?.tagName === n.tagName) { now[i].scrollTop = n.scrollTop; now[i].scrollLeft = n.scrollLeft; } });
  return ghost;
}

// What the person leaves behind when the screen under the copy is drawn in main: the page takes the screen being left out of main
// (a plugin's view is kept by the page and put back as it was, a text typed in it stays), and a node put back loses its scroll and
// its focus. They are noted at the start and given back when the pull stays.
function noteOf(main) {
  const boxes = [main, ...main.querySelectorAll("*")].filter((n) => n.scrollTop || n.scrollLeft);
  return { boxes: boxes.map((n) => [n, n.scrollTop, n.scrollLeft]), focus: main.contains(document.activeElement) ? document.activeElement : null };
}
function giveBack(note) {
  if (!note) return;
  for (const [n, top, left] of note.boxes) if (n.isConnected) { n.scrollTop = top; n.scrollLeft = left; }
  if (note.focus?.isConnected && document.activeElement === document.body) note.focus.focus({ preventScroll: true });
}

// the address changes under the held screens and lands a little later (a history step is not made in the same turn): a pull that
// ends before it must not make the same change again (a second step of the history, and the late event of the first one taken for
// the second's). Resolves when the page has drawn the screen it changed to (the address is that one); a change that never comes
// (the page sent the address elsewhere, no history entry to go to) is given up after a while
const landing = (to) => new Promise((resolve) => {
  let over = false;
  const end = () => {
    if (over) return;
    over = true;
    clearTimeout(cap);
    removeEventListener("hashchange", seen);
    setTimeout(resolve, 0);
  };
  const seen = () => { if (location.hash === to) end(); };
  const cap = setTimeout(end, 3000);
  addEventListener("hashchange", seen);
});

function start(dir = sign()) {
  const { app, main, aside } = parts(), to = target();
  if (!app || !main || !aside || !to) return null;
  const dim = document.createElement("div");
  dim.className = "sb-dim";
  app.append(dim);
  root.classList.add("sb");
  root.classList.toggle("sb-rev", dir < 0);   // the screen goes toward the left: its shadow is on the other side
  const r = { top: main, below: aside, ghost: null, dim, to, W: app.clientWidth || innerWidth, dir };
  if (!sideScreen(to)) {
    r.kept = noteOf(main);
    r.ghost = r.top = ghostOf(main, app);
    r.below = main;
    root.classList.add("sb-m");
    // the page draws the screen to go back to under the ghost at once, by the same way the finished back goes (no entry is left
    // for the screen being left); `undo` puts the address back as it was when the finger lets go short. The view being left is
    // kept alive meanwhile (hold): it is neither hidden nor opened again when the pull stays
    if (location.hash !== to) {
      hold(true);
      r.pending = landing(to);
      if (marked().sbFrom === to) { history.back(); r.undo = () => history.forward(); }
      else {
        const was = location.hash, from = marked().sbFrom ?? null;
        replacing = { from };
        location.replace(to);
        r.undo = () => { replacing = { from }; location.replace(was); };
      }
    }
  }
  return (run = r);
}

// the screens at p (0 — as it was, 1 — gone), set at once
function place(p) {
  const { top, below, dim, W, dir } = run;
  run.p = p;
  top.style.transform = `translate3d(${dir * p * W}px, 0, 0)`;
  below.style.transform = `translate3d(${dir * -PARALLAX * (1 - p) * W}px, 0, 0)`;
  dim.style.opacity = String(DIM * (1 - p));
}

function clear() {
  if (!run) return;
  for (const n of [run.top, run.below]) n.style.transform = "";
  run.dim.remove();
  run.ghost?.remove();
  root.classList.remove("sb", "sb-rev", "sb-m", "sb-in");
  run = null;
  busy = false;
}

// the rest of the way from p to the end (1 — going back, 0 — staying)
function settle(from, end, done, ms = Math.round(MIN + (SETTLE - MIN) * Math.abs(end - from))) {
  const r = run;
  busy = true;
  if (reduced.matches) { place(end); finish(end, done); return; }
  const at = (p) => {
    const { W, dir } = r;
    return [`translate3d(${dir * p * W}px, 0, 0)`, `translate3d(${dir * -PARALLAX * (1 - p) * W}px, 0, 0)`, DIM * (1 - p)];
  };
  const [m0, a0, d0] = at(from), [m1, a1, d1] = at(end);
  const opts = { duration: ms, easing: EASE, fill: "forwards" };
  const anims = [r.top.animate([{ transform: m0 }, { transform: m1 }], opts),
    r.below.animate([{ transform: a0 }, { transform: a1 }], opts),
    r.dim.animate([{ opacity: d0 }, { opacity: d1 }], opts)];
  place(end);   // what stays when the animations are gone (finish() cancels them)
  r.anims = anims;   // a motion stopped on its way (stopEnter) is no longer this one: its end does nothing
  const over = () => { if (run === r && r.anims === anims) finish(end, done); };
  Promise.all(anims.map((a) => a.finished)).then(over, over);
}

// a chat opened from the list, already drawn by the page: it comes in from the trailing edge, the list under it shifts and
// dims — the back run backward. Taps reach the chat on its way (html.sb-in): "‹" sends it back from where it is. Only a screen
// that lies over the list (its back leads there): one drawn over another screen of main's has no copy to come in over
export function comeIn() {
  if (busy || run || reduced.matches || !usable() || !sideScreen(target()) || !start()) return false;
  run.enter = true;
  root.classList.add("sb-in");
  place(1);
  settle(1, 0, null, ENTER);
  return true;
}

// a chat on its way in that a back may take: the screen it brings is still the one shown (the address has not moved on
// meanwhile; one that has is let come to rest, a gesture then belongs to the screen now shown)
const catchable = () => !!run?.enter && run.to === target();

// a chat on its way in, stopped where it is now (the p it has reached): its motion ends, the screens stay there, held
function stopEnter() {
  const r = run;
  const x = new DOMMatrixReadOnly(getComputedStyle(r.top).transform).m41;
  const p = Math.max(0, Math.min(1, x / (r.dir * r.W) || 0));
  r.anims = null;
  for (const n of [r.top, r.below, r.dim]) n.getAnimations().forEach((a) => a.cancel());
  r.enter = false;
  root.classList.remove("sb-in");
  place(p);
  busy = false;
  return p;
}

// the address, changed under the screens as they are; the page draws in the same step, and only then the screens stop being
// held (nothing shows in between: both are in place)
function after(change, done) {
  let over = false;
  const out = () => { if (over) return; over = true; done(); };
  addEventListener("hashchange", () => setTimeout(out, 0), { once: true });
  setTimeout(out, 400);   // the address was already that one: no event
  if (!change()) out();
}

function finish(end, done) {
  const r = run;
  if (!r) return;
  for (const n of [r.top, r.below, r.dim]) n.getAnimations().forEach((a) => a.cancel());
  const over = (went) => () => {
    if (r.pending) hold(false, went);   // the view that was kept goes for good, or stays as it was
    if (!went) giveBack(r.kept);
    clear();
    done?.(went);
    // a back asked while the screens were held (ctx.close(), "‹"): made now if the screen stayed (by the motion when it is this
    // screen's own back, else as the address that was asked); if the screen went, the close is done by that (a view is closed
    // once, and the place it goes back to is the one the pull went to), so it is dropped here on purpose
    const asked = later;
    later = null;
    if (!went && asked && !(asked === target() && goBack(asked))) location.hash = asked;
  };
  const rest = () => {
    if (end < 1) {
      // staying: a screen that was drawn under the ghost goes away with the pull's step of history, and the page draws this one again
      if (r.undo) after(() => (r.undo(), true), over(false)); else over(false)();
      return;
    }
    // gone: the address is the target's already (a ghost screen) or changes now (a side screen: the page draws it in the same step)
    after(() => location.hash !== r.to && (leave(r.to), true), over(true));
  };
  // the address the pull changed may not have landed yet: wait for it, whichever way the pull ended
  if (r.pending) r.pending.then(() => { if (run === r) rest(); }); else rest();
}

// ---- the finger

// px/ms toward the inside over the last 100 ms before the finger left; a finger that stopped before it left has none
function speed(was, now) {
  const s = was.samples, last = s[s.length - 1];
  if (now - last.t > 100) return 0;
  const old = s.find((p) => now - p.t <= 100) || s[0];
  if (last.t > old.t) return (last.dx - old.dx) / (last.t - old.t);
  return last.dx > old.dx ? Infinity : 0;   // the moves came in one instant
}

// The edge is a strip of its own (css/base.css .sb-edge): the browser takes no pan from it (touch-action: none), so a finger
// that goes across it is the page's whole way, as pointer events, with no listener on the page that waits to be told no (it
// would hold every scroll of every screen until the script answered). A finger that goes up or down from it is not lost: the
// strip hands the scroll to the feed that lies beside it (scrollerBeside). It stands over the chat from under its header down
// to the field (the header's "‹" keeps its taps), and over a section of Settings the same; anywhere else the page is as it was.
let edge = null, watched = [], sized = null;
function fit() {
  const head = document.querySelector("main > .head"), dock = document.querySelector("main > .dock");
  edge.style.top = `${head ? Math.max(0, head.getBoundingClientRect().bottom) : 0}px`;
  edge.style.bottom = `${dock ? Math.max(0, innerHeight - dock.getBoundingClientRect().top) : 0}px`;
  // the header wraps, the field grows with its text, a quote, the chips: the strip follows their size
  const now = [head, dock].filter(Boolean);
  if (now.length === watched.length && now.every((n, i) => n === watched[i])) return;
  sized ??= new ResizeObserver(() => { if (edge && !edge.hidden) fit(); });
  sized.disconnect();
  watched = now;
  for (const n of now) sized.observe(n);
}
// called after each redraw of the page: the strip stands only where a back is
export function syncSwipeBack() {
  const on = usable(), strip = on && stripHere();
  // a pull by the finger needs its strip, a pull of the app's (a plugin's view has no strip) only a back to go to
  if (!on || (!strip && !run?.app)) abandon();
  if (strip && !edge) edge = build();
  if (!edge) return;
  edge.hidden = !strip;
  if (strip) fit();
}
// the strip went away (a dialog opened, the screen changed) while a pull was on its way, and no end of it can come: the
// screens come back as they were. A pull of the app's (started without an ended) goes on to its end as one to be ignored:
// its pulled() and ended() are taken, the app does not make a back of its own out of it. (`ignoring` is not cleared here:
// a redraw is also what the list does that a back settles onto, and a gesture that began during that settling is ignored
// to its end; one that never ends is cleared by the next started())
function abandon() {
  g = null;
  if (!run || busy) return;
  if (run.app) ignoring = true;
  settle(run.p ?? 0, 0);
}
addEventListener("resize", () => { if (edge && !edge.hidden) fit(); });

// does the page take an edge swipe that began at this point (the app asks; no point: a back from anywhere, as the system's)
function takes(x, y) {
  if (!usable()) return false;
  if (typeof x !== "number" || typeof y !== "number") return true;
  if (!edge || edge.hidden) return false;
  const r = edge.getBoundingClientRect(), slack = 12;   // the app's start point is read after the finger moved a little
  return x >= r.left - slack && x <= r.right + slack && y >= r.top && y <= r.bottom;
}

// what scrolls beside the strip: the first thing under a point just inside it that has more to show up or down
function scrollerBeside() {
  const r = edge.getBoundingClientRect(), x = sign() < 0 ? r.left - 4 : r.right + 4, y = (r.top + r.bottom) / 2;
  for (const n of document.elementsFromPoint(x, y)) {
    for (let e = n; e && e !== root; e = e.parentElement) {
      const o = getComputedStyle(e).overflowY;
      if ((o === "auto" || o === "scroll") && e.scrollHeight > e.clientHeight + 1) return e;
    }
  }
  return null;
}

let flinging = 0;   // the frame of a scroll that goes on after the finger left
// a finger on the feed (or a wheel) stops it, as it stops a scroll of its own; so does a change of the screen
const stopFling = () => { cancelAnimationFrame(flinging); flinging = 0; };
for (const ev of ["pointerdown", "touchstart", "wheel"]) document.addEventListener(ev, stopFling, { capture: true, passive: true });
function fling(box, v) {   // v px/ms (scrollTop's direction); it slows as a finger's own scroll does
  let last = performance.now();
  const step = (t) => {
    const dt = t - last, was = box.scrollTop;
    last = t;
    box.scrollTop = was + v * dt;
    v *= 0.998 ** dt;
    flinging = Math.abs(v) > 0.05 && box.scrollTop !== was ? requestAnimationFrame(step) : 0;
  };
  flinging = requestAnimationFrame(step);
}

function build() {
  const n = document.createElement("div");
  n.className = "sb-edge";
  n.setAttribute("aria-hidden", "true");
  n.addEventListener("pointerdown", (e) => {
    // a second finger is not ours: the first one's end must still find its gesture
    if (e.pointerType !== "touch" || !e.isPrimary) return;
    cancelDrag();   // a new primary finger means the one before is gone: a pull it left without an end goes back
    g = null;
    // a chat on its way in is taken where it is (p0): the finger goes on from there, as a phone's own screen is caught mid-way
    const caught = catchable(), p0 = caught ? stopEnter() : 0;
    if (busy || (run && !caught)) return;
    n.setPointerCapture(e.pointerId);
    g = { id: e.pointerId, x0: e.clientX, y0: e.clientY, y: e.clientY, rtl: sign() < 0, samples: [{ t: e.timeStamp, dx: 0 }], mode: "wait", p0, caught };
  });
  n.addEventListener("pointermove", (e) => {
    if (!g || g.mode === "no" || e.pointerId !== g.id) return;
    const dx = (g.rtl ? g.x0 - e.clientX : e.clientX - g.x0), dy = e.clientY - g.y0;
    if (g.mode === "wait") {
      if (Math.hypot(dx, dy) < SLOP) return;
      if (dx > 0 && Math.abs(dx) >= Math.abs(dy) * 1.2) {
        g.mode = "drag";
        if (!reduced.matches && !run && !start()) { g.mode = "no"; return; }
      } else if (dx <= 0 && Math.abs(dx) > Math.abs(dy)) {
        g.mode = "no";   // back toward the edge
        release(g);
        return;
      } else {   // up or down: the feed beside scrolls
        g.mode = "scroll";
        release(g);
        g.box = scrollerBeside();
        g.samples = [{ t: e.timeStamp, dx: 0, y: e.clientY }];
      }
    }
    if (g.mode === "scroll") {
      if (g.box) g.box.scrollTop -= e.clientY - g.y;
      g.y = e.clientY;
      g.samples.push({ t: e.timeStamp, y: e.clientY });
      if (g.samples.length > 20) g.samples.shift();
      return;
    }
    g.samples.push({ t: e.timeStamp, dx });
    if (g.samples.length > 20) g.samples.shift();
    g.dx = dx;
    if (run) place(at(g));
  });
  n.addEventListener("pointerup", (e) => {
    const was = g;
    if (!was || e.pointerId !== was.id) return;
    g = null;
    if (was.mode === "scroll") {
      const s = was.samples, last = s[s.length - 1], old = s.find((p) => last.t - p.t <= 100) || s[0];
      if (was.box && !reduced.matches && e.timeStamp - last.t <= 100 && last.t > old.t) fling(was.box, -(last.y - old.y) / (last.t - old.t));
      return;
    }
    if (was.mode !== "drag") { release(was); return; }
    const v = speed(was, e.timeStamp);
    const dx = was.dx || 0;
    if (reduced.matches) {   // nothing moved: a swipe of a few steps goes back
      if (dx >= 48 || v >= FLICK) { const to = target(); if (to) leave(to); }
      return;
    }
    const p = at(was);
    settle(p, (p >= HALF && v > -FLICK / 2) || (v >= FLICK && dx >= 16) ? 1 : 0);
  });
  n.addEventListener("pointercancel", () => cancelDrag());
  n.addEventListener("lostpointercapture", () => cancelDrag());   // the strip went away under the finger: no pointerup comes
  document.documentElement.append(n);
  return n;
}

function cancelDrag() {
  const was = g;
  g = null;
  if (was?.mode === "drag" && run) settle(at(was), 0);
  else release(was);
}

// where a finger has the screen: the way it moved, from where it took it (a chat caught on its way in starts at p0)
const at = (was) => Math.max(0, Math.min(1, (was.p0 || 0) + (was.dx || 0) / run.W));
// a finger that caught a chat on its way in and does not pull it (a tap, a scroll, back toward the edge): the chat comes the
// rest of the way in
function release(was) {
  if (!was?.caught || !run || busy || was.done) return;
  was.done = true;
  settle(was.p0, 0);
}

// ---- the button and the app's own back

// "‹" of a chat or of a section: the same motion without a finger; false — nothing to move here (the caller goes by itself).
// Pressed again while the screen is on its way (or a finger pulls it), it does not start a second motion: true. What was asked
// is not lost: if the screens come to rest where they were, it is made then (a plugin's own close, "‹" pressed during a pull)
export function goBack(to) {
  if (catchable() && to === run.to) { settle(stopEnter(), 1); return true; }   // a chat on its way in goes back from where it is
  // a back elsewhere (a plugin's close, a screen the address moved to) during the coming in: it stops where it is and the back
  // is made at once, not after the chat has come to rest (it would come in and then jump away)
  if (run?.enter) { stopEnter(); clear(); }
  if (busy || run) { if (to) later = to; return true; }
  if (!usable() || !to || to !== target()) return false;
  if (reduced.matches || !start()) { leave(to); return true; }
  place(0);
  settle(0, 1);
  return true;
}

// the app's back (a system gesture the page does not see): started(side) → pulled(p) → ended(true|false); ended(true) goes
// back as the button does. `side` is the edge the system's gesture came from: 1 the left, -1 the right (it is the direction
// the screen goes, whatever the page's own). Each answers whether the page took it (false: the app does what it did before).
// A gesture that begins while the screen is still on its way from the one before is taken and ignored to its end: the app
// must not take it for a back of its own and leave
let ignoring = false;
const fromApp = (p) => { const b = run?.base || 0; return b + (1 - b) * Math.max(0, Math.min(1, Number(p) || 0)); };
window.__hubBack = {
  usable: takes,
  started(side) {
    ignoring = false;   // a gesture that ended without an ended() leaves nothing behind
    // a chat on its way in is taken where it is: the gesture's 0…1 runs over the rest of the way from there
    if (catchable()) { run.base = stopEnter(); run.app = true; return true; }
    if (busy || run) { ignoring = true; return true; }
    if (!usable() || reduced.matches) return false;
    if (!start(side < 0 ? -1 : side > 0 ? 1 : sign())) return false;
    run.app = true;
    place(0);
    return true;
  },
  pulled(p) {
    if (ignoring) return true;
    if (!run || busy) return false;
    place(fromApp(p));
    return true;
  },
  ended(go, p) {
    if (ignoring) { ignoring = false; return true; }
    if (!run || busy) return false;
    settle(fromApp(p), go ? 1 : 0);
    return true;
  },
  // a back with nothing before it (the keyboard's, the button): the button's motion
  back() {
    if (catchable()) return goBack(run.to);
    if (busy || run) return true;
    const to = target();
    return !!to && goBack(to);
  },
};

// whereTo() — the address of the screen to go back to (or null); options: strip() — does the finger's strip stand over this screen,
// holdView(on, dropped) — the page keeps the view being left alive (on) and lets it go for good (off, dropped) or as it was (off)
export function initSwipeBack(whereTo, { strip, holdView } = {}) {
  target = whereTo;
  if (strip) stripHere = strip;
  if (holdView) hold = holdView;
}
