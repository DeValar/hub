// The "More" menu: dangerous and secondary actions — kept away from the main action. A real menu:
// aria-haspopup, role=menu / menuitem, arrow keys, Home/End, Esc returns focus to the button, a click outside closes it.
// The page redraws the header on every snapshot, so the open menu is remembered here, not in the node.
import { el } from "./dom.js";
import { render, renderPane } from "./state.js";
import { t } from "./i18n.js";

// the menus of the chat pane (the header's, the model and the parallel ones under the input field) redraw only the chat;
// any other menu — a row of the list on the left, the Settings — sits outside it and needs the full redraw; keys — the
// menu pressed and the one open before it (a press on another menu's button is inside a .menu-wrap: no close() ran)
const redraw = (...keys) => {
  const ks = keys.filter(Boolean);
  return ks.length && ks.every((k) => /^(head|model|par):/.test(k)) ? renderPane() : render();
};

let openKey = null;       // which menu is open
let focusIdx = -1;        // the focused item: after a redraw focus returns to it
let justOpened = false;   // the entrance animates once, not on every snapshot redraw
let bound = false;
let subAt = -1;           // the item whose own list (sub) is shown: beside the list, or in its place on a narrow screen
let subOpen = false;      // narrow screen: the own list is shown in the list's place
let subFocus = -1;        // the focused item of the own list: after a redraw focus returns to it
let keyNav = false;       // scrolling to a key's target can send pointerenter under a stationary mouse

// a narrow or touch screen: no room beside the list and no hover — an item's own list takes the list's place (a finger,
// not "hover: none": a browser without a pointer device, headless Chrome, says that too)
const narrow = () => matchMedia("(max-width: 640px), (pointer: coarse)").matches;

// what a part drawn only when its data changed (the critic's block) adds to its signature: which menu is open and where
export const menuState = () => `${openKey}|${subAt}|${subOpen}`;

function close(refocus) {
  const key = openKey;
  openKey = null;
  focusIdx = -1;
  subAt = -1;
  subOpen = false;
  subFocus = -1;
  redraw(key);
  if (refocus) document.querySelector(`.menu-btn[data-key="${CSS.escape(key)}"]`)?.focus();
}

function bind() {
  if (bound) return;
  bound = true;
  document.addEventListener("pointerdown", (e) => { if (openKey && !e.target.closest(".menu-wrap")) close(false); });
  // Esc with the menu open closes the menu and nothing else (otherwise it would also stop the session's turn)
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !openKey) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    close(true);
  }, true);
}

// items: {label, onClick, title?, checked?, disabled?} — an item (checked — a tick: menuitemcheckbox; disabled — visible,
// focusable and has a tooltip with the reason, but a click does nothing); {text} — an explanation without an action;
// {sep: true} — a separator; cls on any of them — the node's class (an item hidden by its style is skipped by the arrow keys).
// An item may also have note — a second, quieter line (a model's description) — and sub: {head, items, foot} — its own
// list (a model's levels): beside the list for the item under the pointer or the focus (→ goes into it, ← back), and on a
// narrow or touch screen in the list's place, opened by a tap on the item, with a way back
function itemNode(it, cls) {
  const b = el("button", "menu-item" + (it.checked !== undefined ? " check" : "") + (it.note || it.sub ? " two" : "") + cls);
  b.type = "button";
  b.tabIndex = -1;
  const main = el("span", "menu-label", it.label);
  if (it.mark) main.append(el("span", "menu-mark", it.mark));
  b.append(main);
  if (it.note) b.append(el("span", "menu-note", it.note));
  if (it.note && !it.title) b.title = it.note;   // a line cut to one row: the whole of it on hover
  if (it.sub) b.setAttribute("aria-haspopup", "menu");
  b.setAttribute("role", it.checked !== undefined ? "menuitemcheckbox" : "menuitem");
  if (it.checked !== undefined) b.setAttribute("aria-checked", String(!!it.checked));
  if (it.title) b.title = it.title;
  if (it.disabled) b.setAttribute("aria-disabled", "true");
  return b;
}

function addEntries(box, list, acts, onPick, onFocus) {
  for (const it of list) {
    const cls = it.cls ? " " + it.cls : "";
    if (it.sep) { const s = el("div", "menu-sep" + cls); s.setAttribute("role", "separator"); box.append(s); continue; }
    if (it.text) { const t = el("div", "menu-text" + cls, it.text); t.setAttribute("role", "presentation"); box.append(t); continue; }
    const b = itemNode(it, cls), at = acts.length;
    b.addEventListener("click", () => { if (!it.disabled) onPick(it, at); });
    b.addEventListener("focus", () => onFocus(at, it));
    acts.push(b);
    box.append(b);
  }
}

function arrows(box, acts, at, { right, left } = {}) {
  box.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight" && right && right(e)) return;
    if (e.key === "ArrowLeft" && left && left(e)) return;
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (e.key === "Tab") return close(false);   // Tab moves on through the page, the menu closes
    if (!step && e.key !== "Home" && e.key !== "End") return;
    const seen = acts.filter((b) => b.getClientRects().length), now = seen.indexOf(acts[at()]);
    if (!seen.length) return;
    const to = step ? (Math.max(now, step > 0 ? -1 : 0) + step + seen.length) % seen.length : e.key === "Home" ? 0 : seen.length - 1;
    e.preventDefault();
    e.stopPropagation();
    seen[to]?.focus();
  });
}

// The dock can replace the status row on a snapshot. Read the offsets before it detaches the old nodes.
function restoreColumns(key, menu, list, pane, acts, subs) {
  const old = document.querySelector(`.menu-btn[data-key="${CSS.escape(key)}"] + .menu.has-sub`);
  const prev = old?.querySelector(".menu-sub");
  const listTop = old?.querySelector(".menu-list").scrollTop, paneTop = prev?.scrollTop;
  const levelsTop = prev?.querySelector(".menu-levels")?.scrollTop;
  queueMicrotask(() => {
    if (!menu.isConnected) return;   // placeBuilt kept the old row
    // Keep the stretched height at opening. A taller level list scrolls within it (still capped by
    // max-height on resize), instead of moving the bottom-anchored models from under the pointer.
    const height = parseFloat(prev?.style.height) || pane.getBoundingClientRect().height;
    if (height) pane.style.height = `${height}px`;
    if (prev) {
      list.scrollTop = listTop;
      pane.scrollTop = paneTop;
      if (levelsTop) pane.querySelector(".menu-levels").scrollTop = levelsTop;
    }
    (subs[subFocus] || acts[Math.min(focusIdx, acts.length - 1)])?.focus({ preventScroll: !!prev });
  });
}

export function moreMenu(key, items, label = t("web.menu.more"), { up = false, focusChecked = false } = {}) {
  bind();
  const wrap = el("div", "menu-wrap");
  const open = openKey === key;
  const btn = el("button", "btn quiet menu-btn", label);
  btn.type = "button";
  btn.dataset.key = key;
  btn.setAttribute("aria-haspopup", "menu");
  btn.setAttribute("aria-expanded", String(open));
  btn.addEventListener("click", () => {
    subAt = -1;   // opened or closed by its button: the own list of the chosen item, not one seen before
    subOpen = false;
    subFocus = -1;
    keyNav = false;
    const before = openKey;
    openKey = open ? null : key;
    justOpened = !open;
    focusIdx = open ? -1 : !focusChecked ? 0   // focusChecked — a pick from a list: focus goes to the chosen one
      : Math.max(0, items.filter((it) => !it.text && !it.sep).findIndex((it) => it.checked));
    redraw(key, before);
  });
  wrap.append(btn);
  if (!open) return wrap;
  const menu = el("div", "menu" + (up ? " up" : "") + (justOpened ? " enter" : ""));   // up — above the button (the row is at the bottom)
  justOpened = false;
  menu.setAttribute("role", "menu");
  menu.setAttribute("aria-label", label);
  const acts = [], subs = [];
  const entries = items.filter((it) => !it.text && !it.sep);
  const withSub = entries.some((it) => it.sub);
  const sideBySide = withSub && !narrow(), pairedUp = sideBySide && up;
  if (withSub && subAt < 0) subAt = Math.max(0, entries.findIndex((it) => it.checked));   // the chosen one's own list first
  const pick = (it) => { close(false); it.onClick(); };
  if (!sideBySide && subOpen && entries[subAt]?.sub) {   // a narrow screen: the item's own list in the list's place
    const own = entries[subAt];
    const back = el("button", "menu-item menu-back", t("web.menu.back"));
    back.type = "button";
    back.tabIndex = -1;
    back.addEventListener("click", () => { subOpen = false; subFocus = -1; focusIdx = subAt; redraw(key); });
    subs.push(back);
    menu.append(back, el("div", "menu-text menu-head", own.sub.head || own.label));
    if (own.note) menu.append(el("div", "menu-text", own.note));
    menu.append(el("div", "menu-sep"));
    addEntries(menu, own.sub.items, subs, pick, (at) => { subFocus = at; });
    if (own.sub.foot) menu.append(el("div", "menu-sep"), el("div", "menu-text", own.sub.foot));
    arrows(menu, subs, () => subFocus, { left: () => (back.click(), true) });
    menu.classList.add("sub-only");
  } else {
    const list = withSub ? el("div", "menu-list") : menu;
    let pane = null;
    const fillPane = () => {
      if (!pane) return;
      const own = entries[subAt];
      subs.length = 0;
      pane.replaceChildren();
      const levels = pairedUp ? el("div", "menu-levels") : pane;
      if (pairedUp) { pane.append(levels); pane.scrollTop = 0; }
      if (!own?.sub) return;
      pane.setAttribute("aria-label", own.sub.head || own.label);   // a reader names the group it moved into
      levels.append(el("div", "menu-text menu-head", own.sub.head || own.label));
      // The session picker separates Default effort from the model's levels. Keep it with the note
      // below the scroller, but in the same keyboard sequence as the levels.
      const items = own.sub.items, split = pairedUp ? items.findIndex(it => it.sep) : -1;
      const focus = at => { subFocus = at; };
      addEntries(levels, split < 0 ? items : items.slice(0, split), subs, pick, focus);
      if (split >= 0) addEntries(pane, items.slice(split), subs, pick, focus);
      if (own.sub.foot) pane.append(el("div", "menu-sep"), el("div", "menu-text", own.sub.foot));
    };
    const onItem = (it, at) => {
      if (it.sub && narrow()) { subAt = at; subOpen = true; subFocus = -1; redraw(key); return; }
      pick(it);
    };
    const showItem = (at, it) => {
      focusIdx = at;
      if (pairedUp) subFocus = -1;
      if (it.sub && subAt !== at) { subAt = at; fillPane(); }
    };
    addEntries(list, items, acts, onItem, showItem);
    if (sideBySide) {   // room beside the list: the own list of the item under the pointer or the focus
      pane = el("div", "menu-sub");
      pane.setAttribute("role", "group");
      fillPane();
      acts.forEach((b, at) => {
        const preview = (e) => {
          if (e.type === "pointermove") keyNav = false;
          if (keyNav || !entries[at]?.sub || subAt === at) return;
          if (pairedUp) {
            showItem(at, entries[at]);   // in an inactive window focus() may move activeElement without a focus event
            b.focus({ preventScroll: true });
          } else { subAt = at; fillPane(); }
        };
        b.addEventListener("pointerenter", preview);
        if (pairedUp) b.addEventListener("pointermove", preview);
      });
      arrows(pane, subs, () => subFocus, { left: () => (acts[subAt]?.focus(), true) });
      menu.append(list, pane);
      menu.classList.add("has-sub");
      if (pairedUp) {
        menu.addEventListener("keydown", () => { keyNav = true; }, true);
        restoreColumns(key, menu, list, pane, acts, subs);
      }
    } else if (withSub) {
      menu.append(list);   // a narrow screen: the own list opens in the list's place (onItem)
    }
    arrows(list, acts, () => focusIdx, { right: () => {
      if (entries[focusIdx]?.sub && !pane) return (onItem(entries[focusIdx], focusIdx), true);
      if (!entries[focusIdx]?.sub || !subs.length) return false;
      (subs.find((b) => b.getAttribute("aria-checked") === "true") || subs[0]).focus();
      return true;
    } });
  }
  wrap.append(menu);
  // the menu is aligned to the button's right edge; if the button wrapped to the start of the line and there is no room
  // on the left, open it to the right of the button (in a narrow window the menu went under the side panel and its items were clipped)
  requestAnimationFrame(() => {
    const pane = wrap.closest("main") || document.body;
    const m = menu.isConnected && menu.getBoundingClientRect(), p = pane.getBoundingClientRect();
    // a right-to-left page aligns it to the button's left edge (inset-inline-end): there the overflow is on the right
    if (m && (getComputedStyle(menu).direction === "rtl" ? m.right > p.right : m.left < p.left)) menu.classList.add("from-left");
    // still past an edge of the screen (a wide menu on a phone: the levels in the list's place) — moved back inside it
    const r = menu.isConnected && menu.getBoundingClientRect(), gap = 8;
    if (r && r.width <= innerWidth - 2 * gap) {
      const dx = r.left < gap ? gap - r.left : r.right > innerWidth - gap ? innerWidth - gap - r.right : 0;
      if (dx) menu.style.translate = `${Math.round(dx)}px 0`;
    }
  });
  // the node is not on the page yet; an item hidden by its style (the head's switches on a wide screen) cannot take the focus: the first one shown does
  // a narrow screen's own list: the focused one again after a redraw, else the chosen level, else the first
  if (menu.classList.contains("sub-only")) queueMicrotask(() => (subs[subFocus] ||
    subs.find((b) => b.getAttribute("aria-checked") === "true") || subs[1] || subs[0])?.focus());
  else if (!pairedUp && focusIdx >= 0) queueMicrotask(() => {
    const want = acts[Math.min(focusIdx, acts.length - 1)];
    (want?.getClientRects().length ? want : acts.find((b) => b.getClientRects().length))?.focus();
  });
  return wrap;
}
