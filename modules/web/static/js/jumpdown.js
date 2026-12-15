// The "To the latest" button under a feed: one node per feed kind (the session feed, a linked hub's feed), kept between
// redraws — snapshots rebuild the feed every second, and a press must not lose the node between mousedown and mouseup.
// On the right is the number of messages the owner has not seen yet. The caller decides when it is shown and where the
// press leads (onJump); this file is the button itself: the content, the counter, the label for screen readers, the place
// right after the feed (the Tab order is as on the screen), and the way out.
import { el, icon } from "./dom.js";
import { t } from "./i18n.js";
import { post } from "./api.js";

const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

// A press on a phone that "did nothing" left no trace anywhere. What happened at the button's place goes to the hub's log
// once the press is over (POST /api/trace, one line there, nothing kept): the touch, pointer and mouse events and what took
// them, what lay on top where the finger came down, and the feed's scroll before the press, after the jump and a moment
// later. Only presses that start on the button or within NEAR px of it; at most SENDS per page
const KINDS = ["touchstart", "touchend", "touchcancel", "pointerdown", "pointerup", "pointercancel", "mousedown", "mouseup", "click"];
const NEAR = 24, WAIT_MS = 1200, HOLD_MS = 6000, SENDS = 20, ROWS = 40;
const buttons = new Set();
let trace = null, sends = 0;
const round = (n) => Math.round(n);
const what = (n) => !n || n.nodeType !== 1 ? String(n?.nodeName || "-")
  : n.tagName.toLowerCase() + [...n.classList].slice(0, 2).map((c) => "." + c).join("") + ([...buttons].some((b) => b.contains(n)) ? "@btn" : "");
const feedOf = (b) => b.parentNode?.querySelector(":scope > .feed");
const scroll = (f) => f ? [round(f.scrollTop), round(f.scrollHeight), round(f.clientHeight)] : null;
const pointOf = (e) => { const p = e.changedTouches?.[0] || e; return [p.clientX, p.clientY]; };
function nearOf(e) {
  for (const b of buttons) {
    // one the owner can see: not leaving, not in a hidden view (a 0×0 box at the corner would take the taps there)
    if (!b.isConnected || b.classList.contains("leaving") || !b.getClientRects().length) continue;
    if (b.contains(e.target)) return b;
    const [x, y] = pointOf(e), r = b.getBoundingClientRect();
    if (x >= r.left - NEAR && x <= r.right + NEAR && y >= r.top - NEAR && y <= r.bottom + NEAR) return b;
  }
  return null;
}
function note(e, late) {
  const b = trace?.b || nearOf(e);
  if (!b) return;
  const [x, y] = pointOf(e);
  if (!trace) {
    if (!/start|down/.test(e.type) || sends >= SENDS) return;
    const r = b.getBoundingClientRect();
    // the feed is kept from now: the button leaves the page once it has led there
    const f = feedOf(b);
    trace = { b, f, at: performance.now(), out: { btn: [r.left, r.top, r.right, r.bottom].map(round), view: [innerWidth, innerHeight],
      cls: b.className, top: what(document.elementFromPoint(x, y)), feed: scroll(f), rows: [] } };
  }
  // the press is over WAIT_MS after its release (or its last event after it); while the finger or the button is down, HOLD_MS:
  // one held long still gets its release, click and jump in the line
  clearTimeout(trace.timer);
  trace.timer = setTimeout(flush, /start|down/.test(e.type) ? HOLD_MS : WAIT_MS);
  // [ms from the start, the event, pointer type or touches, x, y, the target, cancelled by then] — `late` rows are the same
  // event after every handler of the page (the bubble at the window)
  if (trace.out.rows.length < ROWS) trace.out.rows.push([round(performance.now() - trace.at), (late ? "/" : "") + e.type,
    e.pointerType ?? e.touches?.length ?? "", round(x), round(y), what(e.target), e.defaultPrevented ? 1 : 0]);
}
function flush() {
  if (!trace) return;
  const { b, f, out } = trace;
  trace = null;
  sends++;
  out.end = scroll(f);
  out.on = b.isConnected;
  post("/api/trace", { kind: "jump", data: out });
}
function listen() {
  for (const k of KINDS) {
    document.addEventListener(k, (e) => note(e, false), { capture: true, passive: true });
    if (/end|up|click/.test(k)) addEventListener(k, (e) => note(e, true), { passive: true });
  }
}

export function jumpDown(onJump) {
  const node = el("button", "btn jumpnew");
  node.type = "button";
  let shown = -1;
  if (!buttons.size) listen();
  buttons.add(node);
  node.addEventListener("click", (e) => {
    // from the keyboard (with a mouse or a finger we do not move focus: on a phone it would raise the keyboard)
    const keyed = e.detail === 0 && document.activeElement === node;
    const f = feedOf(node), was = scroll(f);
    onJump();
    const tr = trace?.b === node ? trace : null;
    if (tr) {   // the jump itself: the scroll before and right after; flush() adds where it stands a moment later
      tr.out.jump = [round(performance.now() - tr.at), was, scroll(f)];
      requestAnimationFrame(() => requestAnimationFrame(() => { if (trace === tr) tr.out.frame = scroll(f); }));
    }
    if (keyed) document.querySelector(".dock textarea")?.focus({ preventScroll: true });   // the button goes away — and the focus with it
  });
  return {
    node,
    // n — how many are new (n > 0 shows the button); main — the grid that holds the feed
    show(n, main) {
      if (!node.firstChild) {
        node.append(icon("down"), el("span", "l", t("web.main.jump_latest")), el("span", "n"), el("span", "sr"));
        node.lastChild.setAttribute("aria-live", "polite");
      }
      if (n !== shown) {   // the number changed: the circle, the label for screen readers and, once, the announcement "New: N"
        shown = n;
        const [, , cnt, live] = node.children;
        cnt.textContent = n || "";
        cnt.hidden = !n;
        live.textContent = n ? t("web.main.jump_live", { n }) : "";
        node.setAttribute("aria-label", n ? t("web.main.jump_aria", { n }) : t("web.main.jump_latest"));
      }
      node.classList.remove("leaving");
      const feedEl = main.querySelector(":scope > .feed");   // right after the feed, above the input
      if (feedEl && node.previousElementSibling !== feedEl) feedEl.after(node);
      else if (!feedEl && node.parentNode !== main) main.append(node);
    },
    hide() {
      if (!node.parentNode || node.classList.contains("leaving")) return;
      if (reduced()) node.remove();
      else {   // goes away fading; if it came back earlier the class is removed in show()
        node.classList.add("leaving");
        setTimeout(() => { if (node.classList.contains("leaving")) { node.classList.remove("leaving"); node.remove(); } }, 180);
      }
    },
  };
}
