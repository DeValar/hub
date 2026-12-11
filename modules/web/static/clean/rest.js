// The composer at rest in the hub's phone app (html.in-app, a window up to 760 px wide). While nobody writes, the card is
// one row: «+», the field's placeholder and the mic; the tokens tab, the model labels and the plugin places wait. A tap
// into the field grows the same card to its full form — the tab comes out from under its top edge, the model and the
// plugin places come back on the bottom row. The card's look (background, radius, shadow, the 36 px buttons in their
// places) stays the same: it grows, it is not replaced.
//
// "Writing" is: the text field has the focus, a tap inside the dock started a moment ago (the model menu, the camera — the
// field loses the focus to them and the card must not shrink under the finger), or the field holds something — text,
// files, a reply quote, a command's answer, an error line, a screen recording of a plugin under way. The card goes back to
// rest when the field loses the focus to the outside (the keyboard is put away, a tap in the feed) and holds nothing.
// A focus on a button of the form (Android focuses a tapped button: the mic, «+») is not writing: a voice recording
// started at rest stays one row.
//
// Only where the theme's composer is laid out by anchor positioning (the tab, the status row over the card): without it
// (WebKit before iOS 26) the card keeps its one form. A dock with no field (a closed or failed session) never rests.
//
// The class clean-rest on .dock-inner says "at rest"; what it hides is in clean.css (the section «the phone app's composer
// at rest»). Growing is a FLIP of transforms and a clip (the page's rule: no layout property is animated): the card is
// clipped to its old height and opens upward, the text row slides from the bottom row to the top one, the tab rises from
// under the card. Reduced motion: the card changes at once.

const NARROW = "(max-width: 760px)";
const GROW = 220, SHRINK = 160;   // ms: growing is the one moment the eye follows, shrinking goes with the keyboard
const EASE = "cubic-bezier(0.23, 1, 0.32, 1)";   // ease-out (the motion tokens of the theme)
const SHADE = 24;   // px the growing card's clip reaches past its box: the far layer of the shadow (0 8 20)
const HELD = 700;   // ms: a tap inside the dock keeps the card open while the field loses the focus to a button there
const GAP = 8;      // px between the placeholder and the first button on its right at rest
const TEXT = ":scope > .prompt > textarea";

// Whether the field holds something that must stay in view (rest is only for an empty field). Exported for the tests.
export function holds(form) {
  if (!form) return false;
  const ta = form.querySelector("textarea");
  if (ta && ta.value !== "") return true;
  const shown = (e) => !!e && e.getClientRects().length > 0;
  const err = form.querySelector(":scope > .error-text");   // a denied mic, a failed transcription with its retry links
  if (shown(err) && (err.textContent.trim() !== "" || err.childElementCount > 0)) return true;
  return [":scope > .pending", ":scope > .bar.reply-bar", ":scope > .cmd-answer:not([hidden])"].some((q) => shown(form.querySelector(q)))
    || !!form.closest(".dock-inner")?.querySelector(".vf-btn:is(.vf-count, .vf-rec, .vf-work)");
}

// on() — whether Clean is the theme; say(key, english) — a phrase of the page's catalogs. Returns { hook, early, reset }: hook is
// called on every sweep of the page (cheap), early — as soon as the page's DOM changes (a mutation observer, in the microtask
// of the redraw: a dock just put in is at rest before the first frame, not after the next sweep), reset — when the theme is
// switched off.
export function mountRest(on, say = (k, fb) => fb) {
  let engaged = false, downAt = -Infinity, bound = false, last = null;
  const narrow = typeof matchMedia === "function" ? matchMedia(NARROW) : null;
  const still = typeof matchMedia === "function" ? matchMedia("(prefers-reduced-motion: reduce)") : null;
  const anchored = typeof CSS !== "undefined" && !!CSS.supports?.("anchor-name: --a");
  const app = () => anchored && on() && document.documentElement.classList.contains("in-app") && !!narrow?.matches;
  const dock = () => document.querySelector(".dock-inner");
  const field = (d) => d?.querySelector(":scope > form.composer");
  const inDock = (n) => !!n?.closest?.(".dock");
  const isText = (n) => !!n?.matches?.(".dock-inner > form.composer > .prompt > textarea");
  const typing = (d) => { const ta = field(d)?.querySelector(TEXT); return !!ta && ta === document.activeElement; };

  // the FLIP of the card from its old box to the new one; only growing gets the clip (a smaller old box cannot be drawn
  // outside the new one). The clip reaches SHADE past the sides and the bottom: the card's shadow is all that tells it
  // from the page's ground of the same colour. The text row moves by its text field (the row's own box does not move:
  // at rest only its padding makes room for «+»)
  const animate = (d, before) => {
    if (!before || still?.matches) return;
    const form = field(d), ta = form?.querySelector(TEXT);
    if (typeof form?.animate !== "function" || !ta) return;
    const card = form.getBoundingClientRect(), row = ta.getBoundingClientRect();
    const dy = before.card.top - card.top, rx = before.row.left - row.left, ry = before.row.top - row.top;
    const grow = dy > 0.5, ms = grow ? GROW : SHRINK;
    const o = `-${SHADE}px`;
    if (grow) form.animate({ clipPath: [`inset(${dy}px ${o} ${o} ${o} round 20px)`, `inset(${o} ${o} ${o} ${o} round ${20 + SHADE}px)`] }, { duration: ms, easing: EASE });
    if (Math.abs(rx) > 0.5 || Math.abs(ry) > 0.5) ta.animate({ transform: [`translate(${rx}px, ${ry}px)`, "none"] }, { duration: ms, easing: EASE });
    if (!grow) return;
    const tab = d.querySelector(":scope > .status > .stat-left");
    if (tab?.getClientRects().length) tab.animate({ transform: [`translateY(${dy}px)`, "none"], opacity: [0, 0, 1] }, { duration: ms, easing: EASE });
    // the model labels and the plugin buttons appear once the card is open: they fade in late, without moving
    const late = d.querySelectorAll(":scope > .status > :is(.stat-par, .stat-spec, .stat-mod, .stat-eff), :scope > .slot-host.composer");
    for (const e of late) if (e.getClientRects().length) e.animate({ opacity: [0, 0, 1] }, { duration: ms, easing: EASE });
  };

  // at rest the placeholder ends GAP before the nearest button on its right (the mic, and the dictation mic or a plugin's
  // control beside it): the room is measured, not a fixed 44 px; --rest-end is the padding at the field's inline end
  const fitText = (form, rest) => {
    const prompt = form?.querySelector(":scope > .prompt");
    if (!prompt) return;
    let end = "";
    if (rest) {
      const p = prompt.getBoundingClientRect(), rtl = getComputedStyle(form).direction === "rtl";
      const mid = p.left + p.width / 2;
      let edge = rtl ? p.left : p.right;
      for (const b of form.querySelectorAll(":scope > .bar:not(.reply-bar) > :not(.spacer, .hint)")) {
        const r = b.getBoundingClientRect();
        if (!r.width) continue;
        if (rtl ? r.right < mid : r.left > mid) edge = rtl ? Math.max(edge, r.right) : Math.min(edge, r.left);
      }
      end = `${Math.round(rtl ? edge - p.left + GAP : p.right - edge + GAP)}px`;
    }
    if (form.style.getPropertyValue("--rest-end") !== end) {
      if (end) form.style.setProperty("--rest-end", end); else form.style.removeProperty("--rest-end");
    }
  };

  // The row of buttons can change after the pass that measured it (fit.js moves things between rows, a plugin adds or drops a
  // button, a class flips): a change of the dock's classes, of `hidden` or of its nodes asks for one more measure in the next
  // frame — at rest only; an open card keeps no measure. Our own writes (the width on the form's style) are not watched
  let watch = null, frame = 0;
  const remeasure = () => {
    frame = 0;
    const d = last;
    if (d?.isConnected !== false && d?.classList.contains("clean-rest")) fitText(field(d), true);
  };
  const follow = (d) => {
    watch?.disconnect(); watch = null;
    if (!d || typeof MutationObserver !== "function") return;
    watch = new MutationObserver(() => { if (!frame && last?.classList.contains("clean-rest")) frame = requestAnimationFrame(remeasure); });
    watch.observe(d, { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "hidden"] });
  };

  // the red dot on «+» says it in colour only: while it shows, «+» says it in words for a screen reader too
  const label = (d, rest) => {
    const a = field(d)?.querySelector(":scope > .attach");
    if (!a) return;
    const full = rest && !!d.querySelector(".stat-ctx[data-level=\"high\"]");
    const words = say("web.clean.attach_near_limit", "Attach a file. The conversation is near its limit");
    // cleanWords is the last phrase written here: a label that is that phrase (of another language, if the language changed while
    // the dot showed) is ours, not the button's own, and is never kept as the label to go back to
    if (full) {
      const now = a.getAttribute("aria-label");
      if (now === words) return;
      if (now !== a.dataset.cleanWords) a.dataset.cleanLabel = now ?? "";
      a.dataset.cleanWords = words;
      a.setAttribute("aria-label", words);
    } else if (a.dataset.cleanLabel !== undefined) {
      if (a.getAttribute("aria-label") === a.dataset.cleanWords) {
        if (a.dataset.cleanLabel) a.setAttribute("aria-label", a.dataset.cleanLabel); else a.removeAttribute("aria-label");
      }
      delete a.dataset.cleanLabel; delete a.dataset.cleanWords;
    }
  };

  const apply = () => {
    const d = dock();
    if (!d) return;
    const same = d === last;   // a dock the core just put in (another chat) takes its state at once, without a move
    if (!same) { engaged = typing(d); follow(d); }   // the old field went with the old dock, without a focusout
    last = d;
    const form = field(d);
    const rest = app() && !!form && !engaged && !holds(form);
    label(d, rest);
    if (d.classList.contains("clean-rest") === rest) { fitText(form, rest); return; }
    const ta = form?.querySelector(TEXT);
    const before = form && ta ? { card: form.getBoundingClientRect(), row: ta.getBoundingClientRect() } : null;
    d.classList.toggle("clean-rest", rest);
    fitText(form, rest);
    if (same) animate(d, before);
  };

  // a key in the card's own field (the text it holds decides whether the card rests); a key in any other field of the page — the
  // search, a plugin's — is not the card's business
  const typed = (e) => { if (isText(e.target)) apply(); };
  const focusin = (e) => {
    if (!isText(e.target)) return;
    engaged = true;
    apply();
  };
  // the field lost the focus: to a button in the dock (or by the tap that started there) — the card stays open; to the
  // outside — the card rests, unless the field holds something
  // A tap in the dock a moment ago holds the card, but only for that moment: the check is made again when the window is over,
  // or a tap on an empty spot of the card (the field loses the focus to nothing) would keep it open until a tap outside the dock
  let settling = null;
  const settle = () => {
    settling = null;
    if (inDock(document.activeElement)) return;
    const left = HELD - (performance.now() - downAt);
    if (left > 0) { settling = setTimeout(settle, left + 1); return; }
    engaged = false;
    apply();
  };
  const focusout = (e) => {
    if (!isText(e.target)) return;
    clearTimeout(settling);
    settling = setTimeout(settle, 0);
  };
  // a tap outside the dock while the field has no focus any more (the model menu was used, the camera pressed): the card rests
  const pointerdown = (e) => {
    if (inDock(e.target)) { downAt = performance.now(); return; }
    if (!engaged || isText(document.activeElement)) return;
    engaged = false;
    apply();
  };

  const bind = () => {
    if (bound) return;
    bound = true;
    document.addEventListener("focusin", focusin, true);
    document.addEventListener("focusout", focusout, true);
    document.addEventListener("pointerdown", pointerdown, true);
    document.addEventListener("input", typed, true);
    narrow?.addEventListener?.("change", apply);
  };
  const unbind = () => {
    clearTimeout(settling); settling = null;
    if (!bound) return;
    bound = false;
    document.removeEventListener("focusin", focusin, true);
    document.removeEventListener("focusout", focusout, true);
    document.removeEventListener("pointerdown", pointerdown, true);
    document.removeEventListener("input", typed, true);
    narrow?.removeEventListener?.("change", apply);
  };

  // every sweep: the core may have put a new dock in (another chat — it opens at rest unless its field has the focus), or
  // filled or emptied the field itself (a draft, a sent message)
  const hook = () => {
    if (!on()) return;
    bind();
    const d = dock();
    if (d && d === last && !d.classList.contains("clean-rest") && !engaged) engaged = typing(d);
    apply();
  };
  // a dock the core has just put in takes its form in the microtask of that redraw, before the frame is drawn: the frame sweep
  // that calls hook() runs a frame later, and the card was drawn whole (three rows, 44 px more) and folded under the feed the
  // next frame — the bottom of the chat jumped at every opening. Only a dock hook() has not seen: the rest is the sweep's
  const early = () => {
    if (!on()) return;
    const d = dock();
    if (d && d !== last) { bind(); apply(); }
  };
  const reset = () => {
    unbind();
    engaged = false;
    last = null;
    follow(null);
    if (frame) { cancelAnimationFrame(frame); frame = 0; }
    for (const d of document.querySelectorAll(".dock-inner.clean-rest")) {
      d.classList.remove("clean-rest");
      fitText(field(d), false);
      label(d, false);
    }
  };
  return { hook, early, reset };
}
