// "Enjoying Hub?": a small stack of two plates at the bottom of the session list, over ☰ and the limits. It appears once the
// hub's chat has given its first finished answer (the person has seen the hub work), not at install. In front: a review on
// Product Hunt; behind it, an empty strip that peeks out over it: a star on GitHub. The pointer over the stack (or the focus
// inside it) opens it: both plates whole, each with its cross. A touch screen has no hover: the first tap on the folded stack
// opens it, a tap elsewhere folds it. Nothing is requested from anywhere: a plate is a plain link that opens in a new tab;
// the page cannot know whether the star or the review was given, so a plate goes away for good after its link or its own
// cross, and the other one stays.
// "Gone" is kept per plate in this browser (localStorage): it is a matter of this screen, not of the hub's state. The former
// card was the star alone and wrote "hub.star" = "gone": that answer is kept as the star plate's, the review still shows.
import { $, el } from "./dom.js";
import { S } from "./state.js";
import { t } from "./i18n.js";

export const STAR_URL = "https://github.com/icons8/hub";
export const REVIEW_URL = "https://www.producthunt.com/products/hub-20/reviews";
export const STAR_KEY = "hub.star";   // "gone" — the star plate is closed for good in this browser
export const REVIEW_KEY = "hub.review";   // "gone" — the review plate is closed for good in this browser

// The stack's three signs are the mockup's own (the component "Clean/Enjoying stack"), the same in every theme: Product Hunt's
// mark (a brand sign: its red circle with the P cut out), the filled star and the cross 12. The star and the cross take the
// colour of their text (currentColor): the star's yellow, the cross's grey.
const svg = (size, d, fill) => `<svg viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" aria-hidden="true" focusable="false">`
  + `<path fill="${fill}" d="${d}"/></svg>`;
const PH_MARK = svg(22, "M11 2.2C6.14021 2.2 2.20001 6.1402 2.20001 11C2.20001 15.8598 6.14021 19.8 11 19.8C15.8598 19.8 19.8 15.8598 19.8 11C19.8 6.1402 15.8598 2.2 11 2.2Z"
  + "M8.06668 6.59427H12.1C13.9223 6.59427 15.4 8.07194 15.4 9.89427C15.4 11.7166 13.9223 13.1943 12.1 13.1943H9.90001V15.4H8.06668V6.6V6.59427Z"
  + "M9.90001 8.4276V11.3609H12.1C12.9089 11.3609 13.5667 10.7031 13.5667 9.89427C13.5667 9.0854 12.9089 8.4276 12.1 8.4276H9.90001Z", "#FF5E50");
const STAR_MARK = svg(18, "M17.2125 7.0875C17.1225 6.8175 16.89 6.615 16.605 6.5775L11.8125 5.88L9.66749 1.5375C9.41249 1.0275 8.57249 1.0275 8.325 1.5375"
  + "L6.17999 5.88L1.39499 6.5775C1.10999 6.615 0.877495 6.81 0.787495 7.0875C0.697495 7.3575 0.772495 7.6575 0.974995 7.8525L4.43999 11.235"
  + "L3.62249 16.005C3.57749 16.29 3.68999 16.5675 3.92249 16.74C4.15499 16.905 4.46249 16.9275 4.70999 16.8L8.99999 14.5425L13.2825 16.7925"
  + "C13.395 16.8525 13.515 16.8825 13.635 16.8825C13.7925 16.8825 13.9425 16.8375 14.0775 16.74C14.31 16.575 14.4225 16.29 14.3775 16.005"
  + "L13.56 11.235L17.025 7.8525C17.2275 7.6575 17.3025 7.3575 17.2125 7.0875Z", "currentColor");
const CLOSE_MARK = svg(12, "M9.99516 1.49317C9.86327 1.49628 9.73796 1.55139 9.64653 1.64649L6.00004 5.29297L2.35356 1.64649"
  + "C2.30696 1.59859 2.25124 1.56052 2.18968 1.53452C2.12813 1.50852 2.06198 1.49512 1.99516 1.49512C1.89569 1.49515 1.79849 1.52483 1.71599 1.58039"
  + "C1.63348 1.63595 1.56942 1.71485 1.53199 1.807C1.49457 1.89916 1.48547 2.00038 1.50587 2.09774C1.52627 2.19509 1.57525 2.28414 1.64653 2.35352"
  + "L5.29301 6L1.64653 9.64649C1.59854 9.69256 1.56023 9.74774 1.53384 9.80881C1.50744 9.86987 1.4935 9.93559 1.49282 10.0021"
  + "C1.49215 10.0686 1.50475 10.1346 1.52989 10.1962C1.55504 10.2578 1.59222 10.3137 1.63926 10.3608C1.6863 10.4078 1.74225 10.445 1.80384 10.4701"
  + "C1.86543 10.4953 1.93141 10.5079 1.99794 10.5072C2.06446 10.5065 2.13017 10.4926 2.19124 10.4662C2.2523 10.4398 2.30749 10.4015 2.35356 10.3535"
  + "L6.00004 6.70703L9.64653 10.3535C9.6926 10.4015 9.74778 10.4398 9.80885 10.4662C9.86991 10.4926 9.93563 10.5065 10.0021 10.5072"
  + "C10.0687 10.5079 10.1347 10.4953 10.1962 10.4702C10.2578 10.445 10.3138 10.4078 10.3608 10.3608C10.4079 10.3137 10.445 10.2578 10.4702 10.1962"
  + "C10.4953 10.1346 10.5079 10.0686 10.5073 10.0021C10.5066 9.93559 10.4926 9.86987 10.4662 9.80881C10.4399 9.74774 10.4015 9.69256 10.3536 9.64649"
  + "L6.70707 6L10.3536 2.35352C10.4262 2.28369 10.476 2.19356 10.4965 2.09493C10.517 1.99631 10.5073 1.89378 10.4686 1.80079"
  + "C10.4298 1.70779 10.3639 1.62867 10.2794 1.57378C10.195 1.51889 10.0959 1.49079 9.99516 1.49317Z", "currentColor");

const mark = (cls, html) => { const s = el("span", cls); s.innerHTML = html; return s; };
// each sign sits in a white circle on the plate's right
const circle = (sign) => { const c = el("span", "star-sign"); c.append(sign); return c; };
const starSign = () => circle(mark("star-ic", STAR_MARK));
const phSign = () => circle(mark("star-ph", PH_MARK));

// the plates, the front one first (the order of the page and of Tab)
const PLATES = [
  { id: "review", key: REVIEW_KEY, url: REVIEW_URL, title: "web.star.review", text: "web.star.review_line", cls: "star-pr", sign: phSign },
  { id: "star", key: STAR_KEY, url: STAR_URL, title: "web.star.go", text: "web.star.star_line", cls: "star-go", sign: starSign },
];

const goneHere = new Set();   // closed in this page's life even where localStorage is not available

const gone = (p) => {
  try { return goneHere.has(p.id) || localStorage.getItem(p.key) === "gone"; } catch { return goneHere.has(p.id); }
};
function setGone(p) {
  goneHere.add(p.id);
  try { localStorage.setItem(p.key, "gone"); } catch { /* no storage — until the page is reloaded */ }
}

// the hub's chat answered the owner at least once (the core's `owner_out`: the seq of its last result for him)
const hubAnswered = () => !!S.snap?.sessions?.some((s) => s.kind === "hub" && s.owner_out > 0);

// a finger (or a pen) pressed on the stack while it was folded: the click that follows opens it, it does not follow the link.
// Told by the press itself (pointerType), as the rest of the page does, not by the (hover: …) media query: a machine with a
// mouse may report no hover (a headless or hybrid one), a tablet with a trackpad reports a touch screen
let fingerOnFolded = false;

function plate(p, card) {
  const box = el("div", "star-plate");
  box.dataset.plate = p.id;
  const close = el("button", "star-x");
  close.type = "button";
  close.setAttribute("aria-label", t("web.star.close"));
  close.title = t("web.star.close");
  close.append(mark("star-xi", CLOSE_MARK));
  const shut = () => { setGone(p); starCard(); };
  close.addEventListener("click", shut);
  close.addEventListener("auxclick", (e) => { if (e.button === 1) shut(); });   // a middle click is an answer too
  const go = el("a", p.cls);
  go.href = p.url;
  go.target = "_blank";
  go.rel = "noopener noreferrer";
  const words = el("span", "star-w");
  words.append(el("span", "star-t", t(p.title)), el("span", "star-s", t(p.text)));
  go.append(words, p.sign());
  go.addEventListener("click", (e) => {
    // a touch screen, the stack folded: the tap opens it — the person sees the plates and their crosses before following one
    if (fingerOnFolded && e.detail !== 0) {   // detail 0: Enter on the link, not a press
      fingerOnFolded = false;
      e.preventDefault();
      card.dataset.open = "1";
      return;
    }
    setTimeout(shut);   // the link opens the tab itself; the plate leaves right after
  });
  go.addEventListener("auxclick", (e) => { if (e.button === 1) setTimeout(shut); });   // a middle click opens the tab without a click
  box.append(close, go);
  return box;
}

// where the focus goes when a plate takes it away with it: the same control if it was only drawn again, else the cross of
// the plate that stays, else the session list — not the top of the page
function keepFocus(card) {
  const at = document.activeElement;
  if (!card.contains(at)) return () => {};
  const id = at.closest(".star-plate")?.dataset.plate, cls = [...at.classList].find((c) => /^star-(x|go|pr)$/.test(c));
  return () => {
    const c = $("star-card");
    const there = c?.querySelector(`[data-plate="${id}"] .${cls}`) || c?.querySelector(".star-x");
    if (there) return there.focus({ preventScroll: true });
    const list = $("list");
    if (!list) return;
    list.tabIndex = -1;   // the next Tab goes to the first row
    list.focus({ preventScroll: true });
  };
}

// a tap on the stack opens it (the strip of the plate behind too), a tap anywhere else folds it
function fold(e) {
  const c = $("star-card");
  if (c && !c.contains(e.target)) delete c.dataset.open;
}
function tap(e) {
  fingerOnFolded = false;   // the press was spent here: a later Enter on a link follows it
  if (e.target.closest("a, button")) return;
  e.currentTarget.dataset.open = "1";
}
function press(e) { fingerOnFolded = e.pointerType !== "mouse" && e.currentTarget.dataset.open !== "1"; }
// a mouse over the stack opens it, a mouse away folds it (a finger's enter and leave are its taps, above)
function over(e) { if (e.pointerType === "mouse") e.currentTarget.dataset.open = "1"; }
function away(e) { if (e.pointerType === "mouse") delete e.currentTarget.dataset.open; }

// called on every redraw of the list: puts the stack in or takes it out; the same node stays while it is shown
export function starCard() {
  const foot = $("aside-foot");
  if (!foot) return;
  let card = $("star-card");
  const shown = hubAnswered() ? PLATES.filter((p) => !gone(p)) : [];
  if (!shown.length) {
    const back = card ? keepFocus(card) : null;
    card?.remove();
    back?.();
    return;
  }
  if (!card) {
    card = el("div", "star-card");
    card.id = "star-card";
    card.setAttribute("role", "region");
    card.addEventListener("click", tap);
    card.addEventListener("pointerdown", press);
    card.addEventListener("pointercancel", () => { fingerOnFolded = false; });   // the press became a scroll: no click follows
    card.addEventListener("pointerenter", over);
    card.addEventListener("pointerleave", away);
    document.addEventListener("pointerdown", fold, true);
    foot.before(card);
  }
  card.setAttribute("aria-label", t("web.star.title"));
  const plates = shown.map((p) => p.id).join(" ");
  if (card.dataset.plates === plates) return;   // nothing changed: the focus stays put
  card.dataset.plates = plates;
  const back = keepFocus(card);
  card.replaceChildren(...shown.map((p) => plate(p, card)));
  back();
}
