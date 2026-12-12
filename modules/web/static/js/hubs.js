// The hub bus on the page (spec hubbus/ux §3.2–3.4, §3.6, §7, §8, §10): Settings → External hubs — two cards that are always
// there: «Invite a hub» (A: the first time one consent to the keys, the library and the outside relay, then the invitation,
// the core's link, and its steps; a made invitation stays in this card with «Copy» and «Make another») and «Accept an
// invitation» (B: a preview, then «Accept»; the relay operator's invitation goes into the same field); the linked hubs with
// their pair code and «Codes match», whose hub it is (a person of the contacts book), «Unlink»; the «Hubs» group of the
// session list once a hub is linked; a contact's page — the owners' chat (no liaison, no card, no model turn: the press is
// the owner's word) and the liaison's threads with that hub in the same feed.
// The core decides everything (core/busflow.py in the page server, modules/web/busweb.py); the page only asks. Nothing
// here depends on a new server: an older one has no /api/bus… and no "bus" in the snapshot's features — then the tab
// says so and the list has no group.
import { el, time, chevron, icon, kb } from "./dom.js";
import { attachList } from "./feed.js";
import { goBack } from "./swipeback.js";   // the phone app: "back" moves the screen away
import { group, row, foldRow } from "./setrows.js";
import { post, banner } from "./api.js";
import { S, render } from "./state.js";
import { confirmDlg } from "./dialogs.js";
import { locale, t } from "./i18n.js";
import { keepOpen } from "./keepopen.js";
import { buildComposer } from "./composer.js";
import { menuAt, closePop } from "./groups.js";
import { spaceHint } from "./voice.js";
import { jumpDown } from "./jumpdown.js";
import { linkUrls } from "./markdown.js";

const PRESS_MAX = 5000;   // a press that never ended (released outside the window) does not hold the page back longer
const SEEN = "hub.busSeen";   // {contact: how many words of the other owner were seen} — the "new" count is the page's
const TOLD = "hub.busHeardTold";   // this browser's own marks were told to the core once (told0)
const HEARD = "hub.busHeard";   // {contact: the time of the hub's latest word (its owner's or its sessions') seen here}
const DAY = 24 * 3600;   // seconds: a word a hub sent on its own is in "Now" this long, as a session's (sidebar.js ownNews)
const V = { view: null, asked: 0, loading: false, job: null, jobAt: 0, texts: new Map(), open: new Set(), adopted: "", consent: false, paste: "",
  preview: null, previewFor: "", goneJob: "", personFor: null, err: "", fails: new Map(), nameDraft: null, inviteName: null,
  people: null, dismissed: "", seenIds: new Set(), n0: null, shown: "", nameEdit: false, made: null, invitePerson: { pick: "", fresh: "" }, joinPerson: { pick: "", fresh: "" }, pickPerson: { pick: "", fresh: "" },
  inviteOpen: false, openSig: null, hubOpen: new Map() };   // «Invite a hub» folded or not; the sig of what last opened it; a hub row: name -> opened
const chats = new Map();      // contact -> {rows, more, most, at, loading, draft, confirm, sending, error}
const CHAT_STEP = 200;        // what «Show earlier» adds to the portion the server is asked for (its first one is as many)
// 503 — the page server reads the hub's journal anew (a restart, a loaded machine): not a refusal, the same request
// goes again in a moment and the tab says «Loading…», never a red line
const AGAIN = 2000;
const busy = (r) => r.status === 503;
// the same for a read with no answer at all (0: the server is being restarted) — never for start(): 0 may mean it arrived
const unread = (r) => busy(r) || (!!r.error && !r.status);
const shown = () => !!root?.isConnected;   // the tab is on screen: only then the page asks again by itself

export const busOn = () => (S.snap?.features || []).includes("bus");
// a link or a relay invitation in a text (core/busflow.KINDS): the prefix is enough to stop a send
export const busLinkIn = (text) => busOn() && /hub-link-1:|hub-relay-invite-1:/.test(String(text || ""));

// «Link this hub» from a session's field: the text goes into the paste field of Settings → Hubs, with its preview
export function pasteIntoHubs(text) {
  V.paste = text;
  V.preview = null;
  location.hash = "#/settings/hubs";   // the section's address: a phone opens it, not the list of sections
  look(text);
}
const canCopy = () => !!(window.isSecureContext && navigator.clipboard?.writeText);

async function act(op, body = {}) { return post("/api/bus/act", { op, ...body }); }

function seen(k = SEEN) { try { return JSON.parse(localStorage.getItem(k) || "{}") || {}; } catch { return {}; } }
function markSeen(name, n, k = SEEN) { const s = seen(k); if (s[name] !== n) { s[name] = n; localStorage.setItem(k, JSON.stringify(s)); } }
export const newIn = (c) => Math.max(0, (c.chat_in || 0) - (seen()[c.name] ?? 0));
// "Now" keeps a hub by the rules of sessions (sidebar.js): one that answered you (core: `answered` — an answer to your own
// words or to a request a session sent in your turn) until you open it, as "Answered you"; one that wrote anything else
// not seen (`heard`: its sessions' words too) for a day, as "Sent on their own". What was seen is the core's (`seen`:
// opened on any device) or this browser's mark, the later one. A server without `answered` counts every word for a day,
// one without `heard` its owner's words alone. marks: seen(HEARD), read once per list
const mark = (c, marks) => Math.max(marks[c.name] ?? 0, typeof c.seen === "number" ? c.seen : 0);
const answeredYou = (c, marks = seen(HEARD)) => typeof c.answered === "number" && c.answered > mark(c, marks);
const ownTill = (c, marks) => typeof c.heard === "number" && c.heard > mark(c, marks) ? c.heard + DAY : 0;
const fresh = (c, marks = seen(HEARD)) => {
  const now = Date.now() / 1000;
  if (typeof c.heard !== "number") return newIn(c) > 0 && (typeof c.last_in !== "number" || c.last_in > now - DAY);
  return answeredYou(c, marks) || ownTill(c, marks) > now;
};
// when the nearest hub's "on its own" day ends (ms from now; Infinity — none): the list redraws then (sidebar.js)
export const hubsDue = () => {
  const marks = seen(HEARD);
  return Math.min(Infinity, ...(S.snap?.bus?.contacts || []).filter((c) => !answeredYou(c, marks))
    .map((c) => ownTill(c, marks) * 1000 - Date.now()).filter((d) => d > 0));
};

const when = (ts) => {
  const d = new Date(ts * 1000);
  return d.toDateString() === new Date().toDateString() ? time(ts)
    : d.toLocaleDateString(locale, { day: "numeric", month: "short" }) + " " + time(ts);
};

// --- the view and the job ------------------------------------------------------------------------------------------

let loadLater = 0;
async function load(force = false) {
  const wait = 2000 - (Date.now() - V.asked);
  if (V.loading || (!force && wait > 0)) {   // asked a moment ago: once more after it — the last change is not lost
    if (!loadLater) loadLater = setTimeout(() => { loadLater = 0; load(); }, Math.max(wait, 300));
    return;
  }
  V.loading = true;
  V.asked = Date.now();
  const r = await act("view", V.consent ? { consent: true } : {});   // the consent names the relay: read it now
  V.loading = false;
  if (unread(r)) {   // the last view stays as it was; asked again in a moment
    if (!loadLater && shown()) loadLater = setTimeout(() => { loadLater = 0; load(); }, AGAIN);
    return;
  }
  if (!r.error) {
    V.view = r.data; V.err = "";
    if (V.n0 === null) V.n0 = r.data.job?.n ?? 0;   // the jobs this page did not start
    // the public relay's address is being read from the install's pages: asked again in a moment
    if (r.data.public_relay_reading && !loadLater && shown()) loadLater = setTimeout(() => { loadLater = 0; load(); }, AGAIN);
    if (r.data.job && (!V.job || r.data.job.n >= V.job.n)) V.job = { ...V.job, ...r.data.job };
    if (V.job && !V.job.done) pollJob();
    // the page was reloaded after the link was made: its text comes with the job (only in that answer)
    else if (V.job?.what === "link" && V.job.done?.code === "ok" && V.job.done.id !== V.adopted) adopt((await post("/api/bus/job", {})).data?.job);
  } else V.err = r.error;
  redraw(!force);   // after the owner's own action — at once; a snapshot's refresh waits for his field
}

// a made invitation joins the list of open ones, folded (its text comes with the job, once): the card it was made in shows it
function adopt(j) {
  noteMade(j);
  if (j?.what !== "link" || j.done?.code !== "ok" || !j.done.id || j.done.id === V.adopted) return;
  V.adopted = j.done.id;   // the job is looked at once, with or without its text (a later view does not ask again)
  if (!j.value) return;
  V.texts.set(j.done.id, j.value);
}

let jobTimer = 0;
function pollJob() {
  if (jobTimer) return;
  jobTimer = setTimeout(async () => {
    jobTimer = 0;
    const r = await post("/api/bus/job", {});
    const j = r.data?.job;
    if (j) {
      V.job = j;
      adopt(j);
    }
    if (j && !j.done) pollJob(); else { load(true); render(); }
    redraw();
  }, 600);
}

// what → the body of its last press while that press is under way: a press again (a double click, a press during
// «Loading…») only replaces what goes, so one invitation is made, with the last label and term
const pressed = new Map();

async function start(body, tries = 0) {
  if (!tries) { const going = pressed.has(body.what); pressed.set(body.what, body); if (going) return; }
  body = pressed.get(body.what);
  const part = body.what === "link" ? "link" : "paste";   // the card of the button that was pressed
  V.fails.delete(part);
  const r = await post("/api/bus/start", body);
  // the server refused before doing anything: the owner's press goes again by itself for up to a minute
  if (busy(r) && tries < 30 && shown()) {
    V.waiting = true;
    redraw();
    return void setTimeout(() => start(body, tries + 1), AGAIN);
  }
  pressed.delete(body.what);
  V.waiting = false;
  if (r.data?.job) { V.job = r.data.job; if (body.what === "link") V.inviteName = null; pollJob(); }
  else if (r.data?.consent) V.consent = true;
  else V.fails.set(part, refusal(r));
  redraw();
}

// --- pieces --------------------------------------------------------------------------------------------------------

const STEP_NAMES = () => ({ ssh: t("web.bus.step.ssh"), lib: t("web.bus.step.lib"), selfcheck: t("web.bus.step.selfcheck"),
  keys: t("web.bus.step.keys"), card: t("web.bus.step.card"), relay: t("web.bus.step.relay"), link: t("web.bus.step.link"),
  "join:run": t("web.bus.step.join_run"), "join:parsed": t("web.bus.step.parsed"), "join:joining": t("web.bus.step.joining"), "join:joined": t("web.bus.step.joined"),
  "join:contact": t("web.bus.step.contact"), "join:intro_sent": t("web.bus.step.intro_sent"),
  "join:linked": t("web.bus.step.linked") });

function steps(job) {
  const ul = el("ul", "bus-steps");
  ul.setAttribute("role", "status");   // a screen reader says the step that is under way
  const names = STEP_NAMES();
  for (const s of job.steps || []) {
    if (s.state === "skip") continue;
    const li = el("li", "bus-step " + s.state);
    li.dataset.step = s.step;
    li.append(el("span", "m", s.state === "ok" ? "✓" : s.state === "fail" ? "✕" : "◐"),
      el("span", null, names[s.step] || s.step));
    // the failed step's reason is the outcome's text as well (shown once, below)
    if (s.text && s.state !== "ok" && !s.step.startsWith("join:") && s.text !== job.done?.text) li.append(el("span", "why", s.text));
    ul.append(li);
  }
  if (!job.done) ul.append(el("li", "bus-step wait", t("web.bus.step.wait")));
  return ul;
}

// The page's words for a refusal by its code (the core's texts are written for a terminal: they stay for the codes this
// table has no line for, and with them the command of a failed install, which is a real remedy). Literal keys: the catalog
// checks find them by text.
const REFUSAL = {
  not_a_link: "web.bus.refuse.not_a_link",
  bad_link: "web.bus.refuse.bad_invite", bad_invite: "web.bus.refuse.bad_invite", bad_signature: "web.bus.refuse.bad_invite",
  used: "web.bus.refuse.used", revoked: "web.bus.refuse.used",
  expired: "web.bus.refuse.expired", stale: "web.bus.refuse.expired",
  network: "web.bus.refuse.network", unavailable: "web.bus.refuse.network",
  relay_other: "web.bus.refuse.relay_other", other_relay: "web.bus.refuse.relay_other",
  own_link: "web.bus.refuse.own_link", own_card: "web.bus.refuse.own_link",
  card: "web.bus.refuse.card",
  old_hub: "web.bus.refuse.old_hub",
};

// a refusal: under the button that caused it, announced at once (role alert); `live` false — a state of the tab, not an answer
function failure(done, live = true) {
  const box = el("div", "bus-fail");
  if (live) box.setAttribute("role", "alert");
  const page = REFUSAL[done.code];
  box.append(el("p", null, page ? t(page) : done.text || done.code));
  if (done.command && !page) {
    box.append(el("p", "hint", t("web.bus.command_hint")));
    box.append(el("code", "bus-cmd", done.command));
  }
  return box;
}
// the server's refusal of a press as `failure` takes it; V.fails keeps it by the card (or the card's part) that shows it
const refusal = (r) => ({ code: r.data?.code, text: r.error, command: r.data?.command });
const under = (part) => V.fails.has(part) ? [failure(V.fails.get(part))] : [];
// a press the server refused: said under its button; the next press of that button starts from a clean place
function refuse(part, r) { V.fails.set(part, refusal(r)); redraw(); }
const waitLine = (text) => { const p = el("p", "bus-wait", text); p.setAttribute("role", "status"); return p; };

function button(label, cls, onClick) {
  const b = el("button", "btn small " + (cls || ""), label);   // the size of the other Settings tabs' buttons; the fill marks the main one
  b.type = "button";
  b.addEventListener("click", async () => { b.disabled = true; try { await onClick(); } finally { b.disabled = false; } });
  return b;
}

// a link the owner copies: a read-only field that selects itself on a tap (http: no clipboard API, spec §3.4)
function linkBox(value) {
  const area = el("textarea", "bus-link");
  area.readOnly = true;
  area.value = value;
  area.rows = 3;
  area.setAttribute("aria-label", t("web.bus.link_label"));
  const all = () => { area.focus(); area.select(); area.setSelectionRange(0, value.length); };
  area.addEventListener("click", all);
  area.addEventListener("focus", all);
  return area;
}

function chip(text, cls) { return el("span", "bus-chip " + (cls || ""), text); }

// --- Settings → Hubs -----------------------------------------------------------------------------------------------

let root = null, pressedAt = 0;
// the release (or the end) of a press: the click has been handled by the next turn, then the refresh that waited is drawn
for (const type of ["pointerup", "pointercancel"])
  document.addEventListener(type, () => { if (pressedAt) setTimeout(() => { pressedAt = 0; if (root?.dataset.stale) redraw(true); }); }, true);
export function hubsSection() {
  root = el("div", "bus-tab settings-groups");
  root.addEventListener("focusout", () => { if (root.dataset.stale) setTimeout(() => redraw(true)); });
  // a press is under way: a refresh that waited for a list (the press took its focus away) must not draw the tab anew
  // before the release — the button the press began on is gone by then and the click reaches nobody
  root.addEventListener("pointerdown", () => { pressedAt = Date.now(); });
  load(true);
  redraw();
  return root;
}
export function refreshHubs() { load(); }

// quiet — a snapshot's refresh: it waits while the owner is in a field; the owner's own actions draw at once
function redraw(quiet = false) {
  if (!root) return;
  // the owner is in a field or a list: later (when he leaves it)
  const a = document.activeElement, typing = root.contains(a) && (a.tagName === "TEXTAREA" || a.tagName === "SELECT"
    || (a.tagName === "INPUT" && !["checkbox", "radio", "button"].includes(a.type)));
  if (quiet && (typing || Date.now() - pressedAt < PRESS_MAX)) return void (root.dataset.stale = "1");
  root.dataset.stale = "";
  // a button the owner reached with the keyboard stays focused through the redraw (the snapshot's refresh draws the tab anew)
  const home = (n) => { const c = n.closest("[data-part], [data-contact]"); return c ? (c.dataset.part || "") + "/" + (c.dataset.contact || "") : ""; };
  const was = a?.tagName === "BUTTON" && root.contains(a) ? { text: a.textContent, home: home(a), key: a.dataset.focusKey } : null;
  // a name field the owner is in keeps its focus and caret through a redraw (his own action elsewhere may cause one)
  const typed = a?.tagName === "INPUT" && a.dataset.keepFocus && root.contains(a) ? { key: a.dataset.keepFocus, from: a.selectionStart, to: a.selectionEnd } : null;
  root.replaceChildren(...tabNodes());
  if (typed) {
    const f = root.querySelector(`input[data-keep-focus="${typed.key}"]`);
    if (f) { f.focus({ preventScroll: true }); try { f.setSelectionRange(typed.from, typed.to); } catch { /* no caret */ } }
  }
  if (was) [...root.querySelectorAll("button")].find((b) => (was.key ? b.dataset.focusKey === was.key : b.textContent === was.text && home(b) === was.home))?.focus({ preventScroll: true });
}

let cardShows = "";   // the invitation the card «Invite a hub» shows as ready in this drawing (linkPanel); the list below does not repeat it
function tabNodes() {
  cardShows = "";
  if (!busOn()) return [el("p", "lead", t("web.bus.lead")), el("p", "hint", t("web.bus.old_server"))];
  const v = V.view;
  if (!v) { const p = el("p", "hint", V.err || t("web.bus.loading")); p.setAttribute("role", "status"); return [p]; }
  const contacts = v.contacts || [];
  const out = [];
  if (!contacts.length) out.push(el("p", "lead", t("web.bus.lead")));
  if (v.enabled && !v.ready) out.push(failure({ text: t("web.bus.broken", { why: v.failed?.reason || v.failed?.code || "" }) }, false));
  // this hub: the switch of the bus, its name, the code the other owner types (the old way of checking)
  out.push(group(t("web.bus.this_hub"), [linkSwitch(v), namePanel(v), v.me?.code && contacts.length ? meCodeRow(v) : null]));
  // the linked hubs come first; «Invite a hub» (make and accept) is behind the button in the group's heading
  const open = inviteIsOpen(v, contacts.length);
  const invite = button(t("web.bus.invite_card"), "", () => { V.inviteOpen = !open; redraw(); });
  invite.dataset.focusKey = "invite:toggle";
  invite.setAttribute("aria-expanded", String(open));
  const wrap = el("div", "bus-invite-wrap");   // folded, not removed: its fields keep their text and the page's checks find them
  wrap.hidden = !open;
  wrap.append(linkPanel(v), pastePanel(v));
  out.push(group(t("web.bus.contacts"), [wrap, ...contacts.map((c) => contactRow(c, v))], { count: contacts.length || null, action: invite }));
  if (V.waiting) { const wait = el("p", "hint", t("web.bus.loading")); wait.setAttribute("role", "status"); out.push(wait); }
  else if (V.err) out.push(el("p", "bus-err", V.err));
  const joins = (v.joins || []).filter((j) => j.state === "active" || j.state === "cancelling");
  if (joins.length) out.push(group(t("web.bus.joins"), joins.map(joinRow)));
  if ((v.links || []).length) out.push(group(t("web.bus.open_links"), [linksList(v)], { count: v.links.length }));
  const body = el("div", "bus-adv");
  if (v.enabled && v.mode) body.append(modeRow(v));   // a server of the previous release has no mode: no switch
  if (v.enabled && v.files) body.append(filesRow(v));   // nor files
  body.append(el("p", "hint", t("web.bus.advanced_text")));
  if (v.me) body.append(el("p", "hint", t("web.bus.me", { label: v.me.label || "", fp: v.me.fp })));
  if (v.relay) body.append(el("p", "hint", t("web.bus.relay_is", { url: v.relay.url })));
  out.push(group(null, [foldRow(t("web.bus.advanced"), body, "hubs:more", t("web.bus.advanced_what"))]));   // the tab is redrawn with every snapshot: foldRow keeps its state
  return out;
}

// «Invite a hub» opens by itself when something arrives in it (a job, a made invitation, a pasted text, a refusal, the consent),
// and in the first drawing when there is no linked hub yet (it is the one thing to do); the owner folds it with the button, and it stays folded
// until the next arrival
function inviteIsOpen(v, linked) {
  const job = V.job && (V.job.what === "link" || V.job.what === "join") && (!V.job.done || V.job.done.code !== "ok") ? V.job.what + V.job.n + (V.job.done?.code || "") : "";
  const sig = [V.consent ? "consent" : "", readyId(v), job, V.paste ? "paste" : "", V.fails.has("link") ? "fail-link" : "", V.fails.has("paste") ? "fail-paste" : "",
    V.waiting ? "wait" : ""].join("|");
  if (sig !== "||||||" && sig !== V.openSig) V.inviteOpen = true;
  if (V.openSig === null && !linked) V.inviteOpen = true;   // the first drawing of a hub with no links: the invitation is the thing to do
  V.openSig = sig;
  return V.inviteOpen;
}

// the switch of the bus: on while it runs. Off asks first (the cards close, the incoming is not taken); on is the first
// invitation (the consent to the keys and the relay comes with it), so it opens «Invite a hub»
function linkSwitch(v) {
  const sw = el("input", "switch");
  sw.type = "checkbox";
  sw.checked = !!v.enabled;
  sw.setAttribute("role", "switch");
  sw.setAttribute("aria-label", t("web.bus.link_switch"));
  sw.dataset.act = "bus-switch";
  sw.addEventListener("change", () => {
    sw.checked = !!v.enabled;   // it moves only when the core says so (a snapshot redraws it)
    if (v.enabled) {
      confirmDlg(t("web.bus.off_title"), t("web.bus.off_text"), t("web.bus.off"),
        async () => { const r = await act("off"); if (r.error) banner(r.error); load(true); });
    } else {
      V.inviteOpen = true;
      if (v.name) { V.consent = true; load(true); }
      redraw();
    }
  });
  const r = row({ label: t("web.bus.link_switch"), hint: t(v.enabled ? "web.bus.link_switch_hint" : "web.bus.link_switch_off_hint"), actions: [sw] });
  r.dataset.part = "switch";
  return r;
}

// this hub's own check code: what the other owner types when the pair code is not there (the old way)
function meCodeRow(v) {
  const acts = [];
  if (canCopy()) {
    const copy = el("button", "btn small bus-icon");
    copy.type = "button";
    copy.title = t("web.bus.copy_code");
    copy.setAttribute("aria-label", t("web.bus.copy_code"));
    copy.append(icon("copy"));
    copy.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(v.me.code); banner(t("web.bus.code_copied")); } catch { banner(t("web.bus.copy_failed")); }
    });
    acts.push(copy);
  }
  const r = row({ label: t("web.bus.me_code_title"), hint: t("web.bus.me_code_for"), value: el("span", "bus-mono bus-code-me", v.me.code), actions: acts, cls: "bus-mecode" });
  r.dataset.part = "code";
  return r;
}

// this hub's own name for the other hubs: the one required setting. Until it is given, no invitation is made and none is
// accepted; the row says why. Once it is given the name is the value of the row, «Change» opens the field in the same row.
// The text is kept in the field through the page's redraws.
// «Run by linked hubs»: the owner turned the mode on on purpose, so it is a plain chip (not a warning), and its tooltip says
// what the mode does
function modeChip() {
  const c = chip(t("web.bus.mode_chip"), "mute");
  c.title = t("web.bus.mode_remote_on");
  return c;
}
function namePanel(v) {
  if (v.name && !V.nameEdit) {
    const change = button(t("web.bus.name_change"), "", () => { V.nameEdit = true; redraw(); root?.querySelector(".bus-hubname-in")?.focus({ preventScroll: true }); });
    change.dataset.focusKey = "name:change";
    // «Advanced» is folded and holds the switch: while linked hubs run this hub, it is said here
    const r = row({ label: t("web.bus.name_label"), hint: t("web.bus.name_row_hint"), value: el("span", "sp-v bus-name-now", v.name), actions: [...(v.mode === "remote" ? [modeChip()] : []), change], cls: "bus-name-line" });
    r.dataset.part = "name";
    return r;
  }
  const f = el("input", "bus-hubname-in");
  f.type = "text";
  f.maxLength = 100;
  f.placeholder = t("web.bus.name_ph");
  f.value = V.nameDraft ?? v.name ?? "";
  f.setAttribute("aria-label", t("web.bus.name_title"));
  f.dataset.keepFocus = "name";
  const close = () => { V.nameDraft = null; V.nameEdit = false; };
  const save = async () => {
    const text = f.value.trim();
    V.fails.delete("name");
    if (!text) return void refuse("name", { error: t("web.bus.name_empty") });
    if (text === v.name) { close(); return redraw(); }
    const r = await act("name", { text });
    if (r.error) return void refuse("name", r);
    V.inviteName = null;
    close();
    f.blur();   // the page redraws from the snapshot that carries the name: a field in use would make it wait
    banner(t("web.bus.name_saved"));
    load(true);
  };
  f.addEventListener("input", () => { V.nameDraft = f.value; });
  f.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); save(); }
    else if (e.key === "Escape" && v.name) { e.preventDefault(); close(); f.blur(); redraw(); }
  });
  const acts = [...(v.mode === "remote" ? [modeChip()] : []), f, button(t("web.bus.name_save"), v.name ? "" : "primary", save)];
  if (v.name) acts.push(button(t("web.bus.cancel"), "", () => { close(); V.fails.delete("name"); redraw(); }));
  const box = row({ label: t("web.bus.name_title"), hint: v.name ? t("web.bus.name_hint") : t("web.bus.name_unset"), actions: acts, cls: "bus-hubname" + (v.name ? "" : " unset") });
  box.dataset.part = "name";
  box.firstChild.append(...under("name"));   // a refusal stands under the field's line
  return box;
}

// the liaison's mode: someone sits at this page (the liaison decides), or nobody does and the linked hubs run the hub —
// their words go to the hub session as the owner's task, forms are refused with whom to ask (spec d2505378, part D, remote).
// It sits in «Advanced»: most hubs never change it
function modeRow(v) {
  const remote = v.mode === "remote";
  const box = el("div", "bus-mode");
  box.dataset.part = "mode";
  const sw = el("input", "switch");
  sw.type = "checkbox";
  sw.checked = remote;
  sw.dataset.act = "bus-mode";
  sw.setAttribute("role", "switch");
  sw.setAttribute("aria-label", t("web.bus.mode_remote"));
  box.append(row({ label: t("web.bus.mode_remote"), hint: t(remote ? "web.bus.mode_remote_on" : "web.bus.mode_remote_off"), actions: [sw] }), ...under("mode"));
  sw.addEventListener("change", async () => {
    const want = sw.checked;
    sw.disabled = true;
    V.fails.delete("mode");
    const r = await act("mode", { mode: want ? "remote" : "secretary" });
    sw.disabled = false;
    if (r.error) { sw.checked = !want; return void refuse("mode", r); }
    load(true);
  });
  return box;
}

// Files over the bus (spec bus-files): on by default; off — none go out and none are taken, both ways
function filesRow(v) {
  const on = v.files !== "off";
  const box = el("div", "bus-mode");
  box.dataset.part = "files";
  const sw = el("input", "switch");
  sw.type = "checkbox";
  sw.checked = on;
  sw.dataset.act = "bus-files";
  sw.setAttribute("role", "switch");
  sw.setAttribute("aria-label", t("web.bus.files"));
  box.append(row({ label: t("web.bus.files"), hint: t(on ? "web.bus.files_on" : "web.bus.files_off"), actions: [sw] }), ...under("files"));
  sw.addEventListener("change", async () => {
    const want = sw.checked;
    sw.disabled = true;
    V.fails.delete("files");
    const r = await act("files", { on: want });
    sw.disabled = false;
    if (r.error) { sw.checked = !want; return void refuse("files", r); }
    load(true);
  });
  return box;
}

// the name in this invitation alone: the hub's own, changeable here without touching the setting; folded under «Sign with
// another name» (open while a name of its own is typed)
function inviteName(v) {
  const f = el("input", "bus-invite-name");
  f.type = "text";
  f.maxLength = 100;
  f.value = V.inviteName ?? v.name ?? "";
  f.setAttribute("aria-label", t("web.bus.invite_name"));
  f.dataset.keepFocus = "invite";
  f.addEventListener("input", () => { V.inviteName = f.value; });
  const field = el("label", "bus-invite-field");
  field.append(el("span", null, t("web.bus.invite_name")), f, el("span", "hint", t("web.bus.invite_name_hint")));
  const box = el("details", "set-more bus-sign");
  keepOpen(box, "hubs:sign", !!inviteLabel(v));
  // folded, the section no longer holds a name the owner cannot see: the invitation is signed with the hub's own
  box.addEventListener("toggle", () => { if (!box.open && V.inviteName != null) { V.inviteName = null; f.value = v.name ?? ""; } });
  box.append(el("summary", null, t("web.bus.sign_as")), field);
  return box;
}
const inviteLabel = (v) => {
  const x = (V.inviteName ?? "").trim();
  return x && x !== v.name ? x : undefined;
};

// «Whose hub»: a person of the owner's contacts book, a new one, or nobody. The book is the owner's own (`hub contacts`);
// the core is told only the id and the name. `o` is the choice kept across redraws: {pick: "" | a name | NEW, fresh}.
const NEW = "\u0000new";
function loadPeople() {
  if (V.people !== null || V.peopleAsked) return;
  V.peopleAsked = true;
  act("people").then((r) => {
    // not read (no answer, the server busy): not an empty book — «Loading…» stays and the book is asked again
    if (unread(r)) return void setTimeout(() => { V.peopleAsked = false; if (shown()) redraw(true); }, AGAIN);
    V.people = r.data?.people || []; V.peopleAsked = false; redraw(true);
  });
}
function personField(o, { label, hint }) {   // one question, one label by its place: who it is for, who sent it, whose hub
  loadPeople();
  const box = el("label", "bus-person-field");
  const sel = el("select", "bus-person");
  sel.setAttribute("aria-label", label);
  sel.append(new Option(t("web.bus.person_nobody"), ""));
  if (V.people === null) { const o = new Option(t("web.bus.loading"), "\u0000loading"); o.disabled = true; sel.append(o); }
  for (const p of V.people || []) sel.append(new Option(p.name + (p.kinds.length ? ", " + p.kinds.join(", ") : ""), p.name));
  sel.append(new Option(t("web.bus.person_new"), NEW));
  sel.value = [...sel.options].some((x) => x.value === o.pick) ? o.pick : "";
  const fresh = el("input", "bus-person-new");
  fresh.type = "text";
  fresh.maxLength = 100;
  fresh.placeholder = t("web.bus.person_new_ph");
  fresh.value = o.fresh;
  fresh.hidden = o.pick !== NEW;
  fresh.dataset.keepFocus = "person-new";
  fresh.setAttribute("aria-label", t("web.bus.person_new_ph"));
  sel.addEventListener("change", () => { o.pick = sel.value; fresh.hidden = o.pick !== NEW; if (!fresh.hidden) fresh.focus(); });
  fresh.addEventListener("input", () => { o.fresh = fresh.value; });
  box.append(el("span", null, label), sel, fresh, el("span", "hint", hint));
  return box;
}
// what the page sends: nothing, an existing record by its name, or a new person
// «a new person» chosen and no name given, or a link / an invitation / a card (core/busflow.KINDS) pasted in its place: ask, do not guess
const personBad = (o) => o.pick === NEW && (!o.fresh.trim() || /hub-link-1:|hub-relay-invite-1:|hub-bus-card-1:/i.test(o.fresh));
const personSpec = (o) => o.pick === NEW ? (o.fresh.trim() ? { new: o.fresh.trim() } : undefined) : o.pick ? { name: o.pick } : undefined;
// a hub's name with its person beside it, wherever the page shows the hub
const hubName = (c) => c.person ? c.label + ", " + c.person : c.label;

// the invitation just made and still open: it stays in the card it was made in (the list below is for showing it again
// and for withdrawing it). One made after this page was opened (a job newer than the one the first view carried) is shown
// at once, before the view has listed it; once listed and gone (accepted, withdrawn, expired), or after a reload that
// finds it not listed, the card is the form again
const madeHere = () => (V.made?.n ?? 0) > (V.n0 ?? 0);
// the last invitation made is kept in V.made: a job of another kind that comes after it (an invitation accepted before
// this one is sent) does not take the card away
function noteMade(j) {
  if (j?.what === "link" && j.done?.code === "ok" && j.done.id && (!V.made || j.n >= V.made.n)) V.made = { id: j.done.id, n: j.n, exp: j.done.exp };
}
function readyId(v) {
  noteMade(V.job);
  const id = V.made?.id || "";
  if (!id || !V.texts.has(id) || V.dismissed === id) return "";
  if ((v.links || []).some((l) => l.id === id)) { V.seenIds.add(id); return id; }
  return madeHere() && !V.seenIds.has(id) ? id : "";
}

// «Invite a hub»: the fields, then the button. A made invitation takes the place of the form in this card
function linkPanel(v) {
  const box = el("section", "bus-panel bus-invite");
  box.dataset.part = "link";
  const job = V.job && V.job.what === "link" ? V.job : null;
  if (job && !job.done) {
    box.append(el("h4", null, t("web.bus.preparing")), steps(job), el("p", "hint", t("web.bus.preparing_hint")));
    return box;
  }
  const made = readyId(v);
  if (made) { cardShows = made; return invitationReady(box, v, made); }
  box.append(el("h4", null, t("web.bus.invite_card")));
  // the refusal of the press stands under the button (below), not above the fields
  const failed = [];
  if (job?.done && job.done.code !== "ok") {
    failed.push(el("b", null, t("web.bus.link_failed")), steps(job));
    // a hub that is on no relay yet: the one way out, in the page's words (not the core's with a terminal command)
    failed.push(job.done.code === "no_relay" ? el("p", null, t("web.bus.need_invite")) : failure(job.done));
  }
  const taken = V.job?.what === "join" && V.job.done?.code === "ok" && V.job.done.url ? V.job.done : null;
  if (V.consent && !v.enabled) {
    box.dataset.part = "consent";
    box.append(el("h4", null, t("web.bus.consent_title")));
    const ul = el("ul", "bus-consent");
    for (const k of ["web.bus.consent_keys", "web.bus.consent_lib", "web.bus.consent_relay", "web.bus.consent_nothing"])
      ul.append(el("li", null, t(k)));
    if (v.public_relay) ul.append(el("li", null, t("web.bus.public_relay", { url: v.public_relay })));
    const row = el("div", "bus-row");
    row.append(button(t("web.bus.consent_go"), "primary", () => personBad(V.invitePerson) ? banner(t("web.bus.person_new_ph")) : start({ what: "link", consent: true, ttl: ttlChoice, label: inviteLabel(v), person: personSpec(V.invitePerson) })),
      button(t("web.bus.cancel"), "quiet", () => { V.consent = false; redraw(); }));
    box.append(ul, row, ...failed, ...under("link"));
    return box;
  }
  // the first hub of a relay has just taken its invitation: the next step is the button right under this line
  if (taken) box.append(el("div", "bus-banner", t("web.bus.relay_joined", { url: taken.url })));
  if (!(v.contacts || []).length) box.append(el("p", "hint", t("web.bus.link_hint")));
  if (v.name) box.append(personField(V.invitePerson, { label: t("web.bus.person_invite"), hint: t("web.bus.person_hint") }), ttlField(), inviteName(v));
  else box.append(el("p", "hint", t("web.bus.need_name")));
  // no relay yet: «Make an invitation» takes the public one this hub was installed with — said here, with the way to one's own
  if (v.enabled && v.public_relay) box.append(el("p", "hint", t("web.bus.public_relay", { url: v.public_relay })));
  const row = el("div", "bus-row");
  const make = button(t("web.bus.link"), "primary", () => (v.enabled ? personBad(V.invitePerson) ? banner(t("web.bus.person_new_ph")) : start({ what: "link", ttl: ttlChoice, label: inviteLabel(v), person: personSpec(V.invitePerson) })
    : (V.consent = true, redraw(), load(true))));
  if (!v.name) make.disabled = true;   // nothing is made without the hub's name (the card above says so)
  row.append(make);
  box.append(row, ...failed, ...under("link"));
  return box;
}

// the made invitation in its card: what it is, the link, «Copy» in view, how the other owner accepts it, «Make another»
function invitationReady(box, v, id) {
  const text = V.texts.get(id), l = (v.links || []).find((x) => x.id === id);
  const exp = l?.exp ?? V.made?.exp;
  if (V.shown !== id) {   // just made here: the press that made it took the keyboard's place, «Copy» is the next step
    V.shown = id;
    const home = !document.activeElement || document.activeElement === document.body || root?.contains(document.activeElement);
    if (madeHere()) queueMicrotask(() => { if (home) root?.querySelector(`[data-focus-key="copy:${id}"]`)?.focus(); });
  }
  box.append(el("h4", null, t("web.bus.invite_card")), el("div", "bus-banner", t("web.bus.ready")), linkBox(text));
  const row = el("div", "bus-row");
  if (canCopy()) {
    const copy = button(t("web.bus.copy"), "primary", async () => {
      try { await navigator.clipboard.writeText(text); banner(t("web.bus.copied")); } catch { banner(t("web.bus.copy_failed")); }
    });
    copy.dataset.focusKey = "copy:" + id;
    row.append(copy);
  } else row.append(el("span", "hint", t("web.bus.select_hint")));
  if (exp) row.append(el("span", "hint bus-ttl", t("web.bus.link_term", { until: when(exp) })));
  box.append(row, el("p", "hint", t("web.bus.ready_how")));
  if (l && !l.posted && l.invite) box.append(el("p", "hint", t("web.bus.link_unposted")));
  box.append(waitLine(t("web.bus.link_waiting")));
  const again = button(t("web.bus.make_another"), "quiet", () => {
    V.dismissed = id;
    V.invitePerson = { pick: "", fresh: "" };
    redraw();
    root?.querySelector(".bus-invite .bus-person")?.focus({ preventScroll: true });
  });
  again.dataset.focusKey = "again";
  const last = el("div", "bus-row");
  last.append(again);
  box.append(last);
  return box;
}

let ttlChoice = "24h";
// «Valid for»: the term has its own visible label (it had only an aria-label)
function ttlField() {
  const s = el("select", "bus-ttl-pick");
  for (const [k, label] of [["1h", t("web.bus.ttl_1h")], ["24h", t("web.bus.ttl_24h")], ["7d", t("web.bus.ttl_7d")]]) {
    const o = el("option", null, label);
    o.value = k;
    o.selected = k === ttlChoice;
    s.append(o);
  }
  s.addEventListener("change", () => { ttlChoice = s.value; });
  const box = el("label", "bus-ttl-field");
  box.append(el("span", null, t("web.bus.ttl_label")), s);
  return box;
}

let previewTimer = 0;
const jobKey = (job) => job.n + ":" + job.ts;   // one job of the server (its counter starts again with the server)
function pastePanel(v) {
  const box = el("section", "bus-panel bus-accept");
  box.dataset.part = "paste";
  const job = V.job && V.job.what === "join" ? V.job : null;
  if (job && !job.done) {
    box.append(el("h4", null, t("web.bus.joining", { label: job.steps.find((s) => s.step === "join:run")?.text || "" })),
      steps(job), el("p", "hint", t("web.bus.joining_hint")));
    return box;
  }
  // a refusal of the accepted invitation stands under the field it was pasted into (the button that was pressed is gone)
  const failed = [];
  if (job?.done) {
    const d = job.done;
    // «Linked: …» is a toast (busNews) and the contact's card right below: no banner of its own here
    if (d.code === "waiting" || d.code === "queued") box.append(waitLine(d.text));
    else if (d.code !== "ok" && V.goneJob !== jobKey(job)) failed.push(steps(job), failure(d));
  }
  const area = el("textarea", "bus-paste");
  area.dataset.keep = "1";
  area.rows = 2;
  area.placeholder = t("web.bus.paste_ph");
  area.setAttribute("aria-label", t("web.bus.paste_label"));
  area.value = V.paste;
  area.addEventListener("input", () => {
    V.paste = area.value;
    // the text is another one now: the refusal of the one before (a press the server refused, an invitation that failed) is not about it
    V.fails.delete("paste");
    if (job?.done) V.goneJob = jobKey(job);
    clearTimeout(previewTimer);
    previewTimer = setTimeout(() => look(area.value), 250);
  });
  box.append(el("h4", null, t("web.bus.paste_title")), area);
  const p = V.preview && V.previewFor === V.paste ? V.preview : null;
  if (p) box.append(previewNode(p, v));
  else box.append(el("p", "hint", t("web.bus.paste_hint")));
  box.append(...failed, ...under("paste"));
  return box;
}

async function look(text) {
  if (!text.trim()) { V.preview = null; V.previewFor = ""; return redraw(); }
  const r = await act("preview", { text });
  if (text !== V.paste) return;
  if (unread(r)) setTimeout(() => { if (V.paste === text && shown()) look(text); }, AGAIN);   // the same text, in a moment
  V.preview = unread(r) ? { wait: true } : r.error ? { error: r.error, code: r.data?.code, command: r.data?.command } : r.data;
  V.previewFor = text;
  const had = document.activeElement === root?.querySelector(".bus-paste");
  redraw();   // the preview shows while the field has focus; the field comes back focused
  if (had) root?.querySelector(".bus-paste")?.focus({ preventScroll: true });
}

function previewNode(p, v) {
  const box = el("div", "bus-preview");
  if (p.wait) { box.append(el("p", "hint", t("web.bus.loading"))); return box; }
  if (p.error) { box.append(failure({ code: p.code, text: p.error, command: p.command })); return box; }
  // one field, one button: a hub's invitation and the first hub's one (a relay's) are accepted the same way
  const invite = p.kind === "invite";
  box.append(el("p", "bus-q", invite ? t("web.bus.invite_q", { url: p.relay }) : t("web.bus.link_q", { label: p.label })));
  const dl = el("dl", "bus-kv");
  const kv = (k, val) => dl.append(el("dt", null, k), el("dd", null, val));
  if (invite) {
    kv(t("web.bus.kv_relay"), t("web.bus.kv_relay_text", { url: p.relay }));
    if ((p.needs || []).includes("enable")) kv(t("web.bus.kv_what"), t("web.bus.kv_what_enable_first"));
  } else {
    if (p.relay) kv(t("web.bus.kv_relay"), t("web.bus.kv_relay_text", { url: p.relay }));
    kv(t("web.bus.kv_what"), (p.needs || []).includes("enable") ? t("web.bus.kv_what_enable") : t("web.bus.kv_what_ready"));
    kv(t("web.bus.kv_rights"), t("web.bus.kv_rights_text"));
    kv(t("web.bus.kv_term"), when(p.exp));
  }
  const row = el("div", "bus-row");
  const join = button(t("web.bus.join"), "primary", () => { if (personBad(V.joinPerson)) return void banner(t("web.bus.person_new_ph")); const text = V.paste, person = personSpec(V.joinPerson); V.paste = ""; V.preview = null; V.joinPerson = { pick: "", fresh: "" }; return start({ what: "join", text, person }); });
  if (!v.name) join.disabled = true;   // the pasted text stays while the hub gets its name
  row.append(join, button(t("web.bus.cancel"), "quiet", () => { V.paste = ""; V.preview = null; redraw(); }));
  box.append(dl, ...(invite ? [] : [personField(V.joinPerson, { label: t("web.bus.person_from"), hint: t("web.bus.person_hint") })]), row);
  if (!v.name) box.append(el("p", "hint", t("web.bus.need_name")));
  if (invite) box.append(el("p", "hint", t("web.bus.invite_hint")));
  return box;
}

function joinRow(j) {
  const box = el("div", "bus-panel bus-joinrow");
  const steps = { joining: "web.bus.step.joining", joined: "web.bus.step.joined", contact: "web.bus.step.contact",
    intro_sent: "web.bus.step.wait_a" };
  box.append(el("span", null, t("web.bus.join_with", { label: j.label || "" })),
    el("span", "hint", t(steps[j.step] || "web.bus.step.wait_a")),
    button(t("web.bus.cancel"), "quiet", async () => { const r = await act("cancel", { id: j.id }); if (r.error) banner(r.error); load(true); }));
  return box;
}

// «Revoke» of one invitation: it is the one that was sent, so the owner confirms (the other hub may be holding it)
function revokeButton(l) {
  const b = button(t("web.bus.revoke"), "quiet danger", () => confirmDlg(t("web.bus.revoke_title"), t("web.bus.revoke_text"),
    t("web.bus.revoke"), async () => {
      const r = await act("revoke", { id: l.id });
      if (r.error) banner(r.error);
      else { V.texts.delete(l.id); V.open.delete(l.id); }
      load(true);
    }));
  b.dataset.focusKey = "revoke:" + l.id;   // the keyboard's place among several invitations
  return b;
}

// the open invitations, each in its own place: «Show» opens one in its own line (its text, «Copy», the hints) and
// «Hide» folds it back; nothing moves to another block, the form above is the same. One just made is opened at once
function linksList(v) {
  const box = el("div", "bus-panel");
  box.dataset.part = "links";
  for (const id of [...V.texts.keys()]) if (id !== V.adopted && !(v.links || []).some((l) => l.id === id)) { V.texts.delete(id); V.open.delete(id); }   // used or expired: the text is not kept (the one just made waits for the view that has it)
  for (const l of [...(v.links || [])].reverse()) {   // the newest first: the one just made is right under the form
    const item = el("div", "bus-inv");
    const row = el("div", "bus-row");
    row.dataset.link = l.id;
    const text = V.texts.get(l.id), opened = V.open.has(l.id) && !!text;
    row.append(inviteWho(l));
    const inCard = l.id === cardShows;   // its text is in the card above: «Show» would draw the link and «Copy» twice
    const show = button(opened ? t("web.bus.hide") : t("web.bus.show"), "quiet", async () => {
      if (opened) V.open.delete(l.id);
      else {
        if (!V.texts.has(l.id)) {
          const r = await act("link_text", { id: l.id });
          if (!r.data?.value) return void banner(r.error);
          V.texts.set(l.id, r.data.value);
        }
        V.open.add(l.id);
      }
      redraw();
    });
    show.dataset.focusKey = "show:" + l.id;
    const acts = el("span", "bus-acts");   // the two buttons wrap together on a narrow screen
    if (!inCard) acts.append(show);
    acts.append(revokeButton(l));
    row.append(acts);
    item.append(row);
    if (opened && !inCard) item.append(inviteOpen(l, text));
    box.append(item);
  }
  return box;
}

// whose invitation it is, in the line: the person of the book it was made for is the main word (else the name it carries for
// that invitation alone); the term, that name beside a person, and the id (small, mono) are the line under it. An invitation
// made before these fields, or with neither: «Invitation»
function inviteWho(l) {
  const box = el("span", "bus-inv-who");
  const sub = el("span", "hint");
  box.title = l.id;
  box.append(el("span", "bus-inv-name", l.person || l.label || t("web.bus.link_plain")), sub);
  sub.append(t("web.bus.link_until", { until: when(l.exp) }) + (l.person && l.label ? ", " + t("web.bus.link_as", { label: l.label }) : "") + ", ",
    el("span", "bus-mono", l.id.slice(0, 4) + "…" + l.id.slice(-4)));
  return box;
}

function inviteOpen(l, text) {
  const body = el("div", "bus-inv-open");
  body.append(linkBox(text));
  const row = el("div", "bus-row");
  if (canCopy()) {
    const copy = button(t("web.bus.copy"), "primary", async () => {
      try { await navigator.clipboard.writeText(text); banner(t("web.bus.copied")); } catch { banner(t("web.bus.copy_failed")); }
    });
    copy.dataset.focusKey = "copy:" + l.id;
    row.append(copy);
  } else row.append(el("span", "hint", t("web.bus.select_hint")));
  row.append(el("span", "hint bus-ttl", t("web.bus.link_term", { until: when(l.exp) })));
  body.append(row, el("p", "hint", t("web.bus.link_send_hint")));
  if (!l.posted && l.invite) body.append(el("p", "hint", t("web.bus.link_unposted")));
  body.append(waitLine(t("web.bus.link_waiting")));
  return body;
}

// the pair code and «Matches» (spec §3.6, §5.2): the same line on both pages; no code — the old way, the code is typed.
// Only until the code is compared: after it the code is a small line by the name (codeNote)
// `part` — where the refusal of «Codes match» stands (under the row, in the card of the tab); none — a toast (a hub's own page)
function codeRow(c, after, part) {
  const row = el("div", "bus-row bus-code");
  if (c.code) row.append(el("span", "hint", t("web.bus.code")), el("span", "bus-code-line", c.code));
  // our introduction went, the other hub's answer carries the code: nothing to type or compare before it (an older
  // server does not say «code_wait» — the field stays as it was)
  if (!c.code && c.code_wait) {
    row.append(el("span", "hint", t("web.bus.code_wait")));
    return row;
  }
  let typed = null;
  if (!c.code) {
    typed = el("input", "bus-code-in");
    typed.dataset.keep = "1";
    typed.placeholder = t("web.bus.code_ph");
    typed.setAttribute("aria-label", t("web.bus.code_ph"));
    row.append(typed);
  }
  row.append(button(t("web.bus.matches"), "primary", async () => {
    if (part) V.fails.delete(part);
    const r = await act("verify", { name: c.name, ...(typed ? { code: typed.value } : {}) });
    if (r.error && part) V.fails.set(part, refusal(r));
    else if (r.error) banner(r.error);
    else banner(t("web.bus.verified_now", { label: c.label }));
    load(true); after?.();
  }));
  return row;
}

// one status, said once: «code compared» (or «not compared»); the rule of the hub is its tooltip
function statusChip(c) {
  const chipNode = c.verified ? chip(t("web.bus.verified"), "ok") : chip(t("web.bus.unverified"), "warn");
  chipNode.title = c.verified ? t("web.bus.rule_verified") : t("web.bus.rule_unverified");
  return chipNode;
}

// the owner's own name for a hub, kept only here (the other hub is not told): the name turns into a field in place;
// Enter saves, and so does leaving the field (a tap elsewhere, the phone's keyboard closed with no Enter); Esc leaves it,
// an empty field brings back what the hub calls itself
function renameIn(node, c, after, fmt = (l) => l) {
  if (!node.isConnected) return;   // the field is already open: a second press does not open another one
  const f = el("input", "bus-rename");
  f.type = "text";
  f.maxLength = 100;
  f.value = c.alias || "";
  f.placeholder = c.stated || c.label;
  f.dataset.keep = "1";
  f.setAttribute("aria-label", t("web.bus.rename_label"));
  f.enterKeyHint = "done";
  let busy = false, left = false;
  const save = async (refocus = true) => {
    if (busy || left) return;
    busy = true; f.disabled = true;
    const r = await act("rename", { name: c.name, alias: f.value });
    // a refusal keeps the field with the typed text; the focus goes back only for Enter — after leaving the field it would
    // trap the owner in it (a phone has no Esc)
    if (r.error) { busy = false; f.disabled = false; banner(r.error); if (refocus) f.focus(); return; }
    node.textContent = fmt(f.value.trim() || c.stated || c.label);   // at once: the view below is asked again after this
    f.replaceWith(node);
    for (let i = 0; V.loading && i < 50; i++) await new Promise((r) => setTimeout(r, 100));
    await load(true); after?.();
  };
  f.addEventListener("keydown", (e) => {
    if (e.isComposing) return;
    if (e.key === "Enter") { e.preventDefault(); save(); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); if (!busy) { left = true; f.replaceWith(node); } }
  });
  // leaving the field saves what is typed; an untouched name only closes the field. The window losing the focus is no
  // leaving (the field stays the active element: the owner comes back to it)
  f.addEventListener("blur", () => {
    if (busy || left || document.activeElement === f) return;
    if (f.value.trim() === (c.alias || "")) { left = true; f.replaceWith(node); } else save(false);
  });
  node.replaceWith(f);
  f.focus();
  f.select();
}

// a right click or a long press on a hub's row in the list (groups.js): the same menu as the sessions' rows. «Rename»
// opens the hub's page with the name turned into a field (the list is redrawn on every snapshot — a field there would
// not live); «Link to a contact» — the person of the contacts book on the hub's card in Settings
const openPerson = (name) => {
  const c = (S.snap?.bus?.contacts || []).find((x) => x.name === name);
  V.personFor = name;
  V.pickPerson = { pick: c?.person || "", fresh: "" };
  location.hash = "#/settings/hubs";
};
export function hubMenu(anchor, name) {
  const c = (S.snap?.bus?.contacts || []).find((x) => x.name === name);
  if (!c) return;
  menuAt(anchor, c.label, [
    { label: t("web.bus.rename"), onClick: () => { closePop(); V.renameOn = name; if (location.hash === "#/hub/" + encodeURIComponent(name)) refreshHubView(); else location.hash = "#/hub/" + encodeURIComponent(name); } },
    { label: t("web.bus.person_link"), onClick: () => { closePop(); openPerson(name); } },
  ]);
}

const renameBtn = (c, node, after, fmt) => button(t("web.bus.rename"), "quiet", () => renameIn(node, c, after, fmt));

// a linked hub is a row: the name and the state of its code on the first line, whose hub it is on the second; «Write» and the
// chevron on the right. Opened, it shows a plate with the hub's code and the rarer actions (rename, the contact, unlink). A hub
// whose code is not compared is open: the comparison is the thing it asks for
const hubIsOpen = (c) => V.hubOpen.has(c.name) ? V.hubOpen.get(c.name) : !c.verified || V.personFor === c.name;
// a text-like action inside the plate
function plateLink(label, onClick, cls = "") {
  const b = el("button", "sp-a" + (cls ? " " + cls : ""), label);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
}
function contactRow(c, v) {
  const open = hubIsOpen(c);
  const box = el("div", "bus-contact bus-hub" + (open ? " open" : ""));
  box.dataset.contact = c.name;
  const top = el("div", "sp-row bus-hrow");
  const l = el("div", "sp-l");
  const lb = el("span", "sp-lb");
  const nm = el("span", "bus-name", c.label);
  lb.append(nm, statusChip(c));
  if (v?.enabled && v?.mode === "remote" && c.verified && c.status === "known" && !c.quarantine) lb.append(chip(t("web.bus.owner_chip"), "ok"));
  if (c.status === "muted") lb.append(chip(t("web.bus.muted"), "mute"));
  if (c.quarantine) lb.append(chip(t("web.bus.quarantine"), "warn"));
  l.append(lb, el("span", "sp-h", (c.person ? t("web.bus.person_is", { name: c.person }) : t("web.bus.person_not"))
    + (c.alias && c.stated ? ", " + t("web.bus.stated", { label: c.stated }) : "")));
  const right = el("div", "sp-r");
  const write = button(t("web.bus.write"), "", () => { location.hash = "#/hub/" + encodeURIComponent(c.name); });
  const more = el("button", "bus-chev");
  more.type = "button";
  const cv = el("span", "sp-chev");
  cv.append(icon("chevron"));
  more.append(cv);
  more.setAttribute("aria-expanded", String(open));
  more.setAttribute("aria-label", t("web.bus.hub_more", { label: c.label }));
  more.dataset.focusKey = "more:" + c.name;
  const toggle = () => { V.hubOpen.set(c.name, !hubIsOpen(c)); redraw(); };
  more.addEventListener("click", toggle);
  // the row opens on a click anywhere but a field or a button (the chevron is the keyboard's way)
  top.addEventListener("click", (e) => { if (!e.target.closest("button, a, input, select, textarea") && !getSelection()?.toString()) toggle(); });
  right.append(write, more);
  top.append(l, right);
  box.append(top);
  if (!open) return box;
  const body = el("div", "bus-hbody");
  if (!c.verified) {
    body.append(codeRow(c, null, "code:" + c.name), ...under("code:" + c.name));
    if (!c.code_wait) body.append(el("p", "hint", t(c.code ? "web.bus.code_hint" : "web.bus.code_hint_typed")));
  }
  const plate = el("div", "bus-plate");
  const acts = el("span", "bus-pacts");
  acts.append(plateLink(t("web.bus.rename"), () => renameIn(nm, c)),
    plateLink(t(c.person ? "web.bus.person_change" : "web.bus.person_link"), () => {
      V.personFor = c.name;
      V.pickPerson = { pick: c.person && (V.people || []).some((p) => p.name === c.person) ? c.person : "", fresh: "" };
      V.hubOpen.set(c.name, true);
      redraw();
    }),
    plateLink(t("web.bus.unlink"), () => askUnlink(c), "bus-unlink danger"));
  const code = el("span", "hint bus-plate-code");
  if (c.verified && c.code) code.append(t("web.bus.hub_code") + " ", el("span", "bus-mono", c.code));
  plate.append(code, acts);
  body.append(plate);
  if (V.personFor === c.name) body.append(personEditor(c));
  // the person is the owner's deputy (core/deputies.py): their area in his words; set in the terminal or by the hub
  if (c.deputy) {
    body.append(el("div", "hint bus-deputy", t("web.bus.deputy", { zone: c.deputy.zone })
      + (c.deputy.not ? t("web.bus.deputy_not", { nope: c.deputy.not }) : "")
      + (c.deputy.off ? t("web.bus.deputy_off", { why: c.deputy.off }) : "")));
  }
  box.append(body);
  return box;
}

export function askUnlink(c, after) {
  confirmDlg(t("web.bus.unlink_title", { label: c.label }), t("web.bus.unlink_text"), t("web.bus.unlink"), async () => {
    const r = await act("unlink", { name: c.name });
    if (r.error) banner(r.error); else banner(t("web.bus.unlinked", { label: c.label }));
    load(true); render(); after?.();
  });
}

// whose hub this is (a person of the contacts book): «Link to a contact» in the hub's plate opens the choice under it
function personEditor(c) {
  const box = el("div", "bus-personrow");
  box.dataset.person = c.name;
  box.append(personField(V.pickPerson, { label: t("web.bus.person_title"), hint: t("web.bus.person_hint") }));
  const row = el("div", "bus-row");
  row.append(button(t("web.bus.save"), "primary", async () => {
    if (personBad(V.pickPerson)) return void banner(t("web.bus.person_new_ph"));
    const spec = personSpec(V.pickPerson);
    V.fails.delete("person:" + c.name);
    const r = await act("person", { name: c.name, person: spec === undefined ? null : spec });
    if (r.error) return void refuse("person:" + c.name, r);
    V.personFor = null;
    V.people = null;
    banner(t(spec === undefined ? "web.bus.person_cleared" : "web.bus.person_saved", { label: c.label }));
    load(true);
  }), button(t("web.bus.cancel"), "", () => { V.personFor = null; V.fails.delete("person:" + c.name); redraw(); }));
  box.append(row, ...under("person:" + c.name));
  return box;
}

// --- the session list's «Hubs» group -------------------------------------------------------------------------------

// open and fold come from the list (sidebar.js): the heading folds like the other groups, by the same remembered state;
// kept — the "Now" tab: only the hubs waiting for you or with new messages (eleven always-there rows made it long) and
// those kept(c) holds (the open one, the just viewed: a row must not vanish on click), the rest are in "All"; none — no group
export function hubsGroup(open, fold, kept = null) {
  const marks = seen(HEARD);
  told0(marks);
  const list = (S.snap?.bus?.contacts || []).filter((c) => !kept || c.waiting || fresh(c, marks) || kept(c));
  if (!busOn() || !list.length) return null;
  const box = el("section", "sgroup asec bus-group");
  box.dataset.sec = "hubs";   // not data-g: session rows are not dropped here (groups.js)
  const h = el("button", "sgroup-h");
  h.type = "button";
  h.setAttribute("aria-expanded", String(open));
  h.append(chevron(open), el("span", "gt", t("web.bus.group")), el("span", "gcount", String(list.length)));
  if (!open) {   // folded: a dot if a hub is waiting for the owner or has something new (as on a folded group)
    const wants = list.some((c) => c.waiting), news = list.some((c) => fresh(c, marks));
    if (wants || news) {
      const d = el("span", wants ? "fdot wants" : "fdot");
      d.title = t(wants ? "web.sidebar.group_wants" : "web.sidebar.group_fresh");
      h.append(d);
    }
  }
  h.addEventListener("click", () => fold(!open));
  box.append(h);
  if (!open) return box;
  const ul = el("ul");
  for (const c of list) {
    const li = el("li");
    li.dataset.hub = c.name;
    const a = el("a", "srow bus-srow");
    a.href = "#/hub/" + encodeURIComponent(c.name);
    if (S.selected === ":hub:" + c.name) a.setAttribute("aria-current", "true");
    const n = newIn(c);
    const sub = c.person ? [c.person, c.verified ? t("web.bus.verified") : t("web.bus.unverified")]
      : [c.verified ? t("web.bus.verified") : t("web.bus.unverified")];
    // first, as "Answered you" of the sessions: a narrow list cuts the line's end, not this
    if (answeredYou(c, marks)) sub.unshift(t("web.bus.answered"));
    if (n) sub.push(t("web.bus.n_new", { count: n }));
    if (c.waiting) sub.push(t("web.bus.n_waiting", { count: c.waiting }));
    const txt = el("span", "txt"), g = el("span", "glyph", "↔");
    g.dataset.s = c.verified ? "idle" : "dialog";
    txt.append(el("span", "nm", c.label), el("span", "lb", sub.join(", ")));
    a.append(g, txt);
    if (fresh(c, marks)) a.append(el("span", "dot"));
    li.append(a);
    ul.append(li);
  }
  box.append(ul);
  return box;
}

// what changed in the contacts since the last snapshot: «Linked», «Unlinked», a new word of the other owner
let known = null;
export function busNews() {
  const list = S.snap?.bus?.contacts || [];
  const now = new Map(list.map((c) => [c.name, c]));
  if (known) {
    for (const [n, c] of now) {
      const was = known.get(n);
      if (!was) banner(t("web.bus.linked_to", { label: c.label }));
      else if (c.chat_in > was.chat_in && S.selected !== ":hub:" + n) banner(t("web.bus.new_word", { label: c.label }));
    }
    for (const [n, c] of known) if (!now.has(n)) banner(t("web.bus.gone", { label: c.label }));
  }
  known = now;
}

// --- a contact's page: the owners' chat and the liaison's threads ----------------------------------------------------

const views = new Map();   // contact -> its view node (kept across snapshots: the field keeps its text and focus)
const told = new Map();    // contact -> the word the core is being told is seen (hubView runs on every snapshot)
// what this browser read before the core kept it (the release before): told once, so the phone does not bring those hubs
// back; a server without `seen` — not yet (it is told after the update)
function told0(marks) {
  const list = S.snap?.bus?.contacts || [];
  if (!busOn() || localStorage.getItem(TOLD) || !list.some((c) => typeof c.seen === "number")) return;
  localStorage.setItem(TOLD, "1");
  for (const c of list) if ((marks[c.name] ?? 0) > 0) tellSeen(c, marks[c.name]);
}
// the core's mark of what the owner read of a hub (every device sees it), once per word and only from a tab he looks at
// (a hub page left open behind does not read the answer for him); a refusal (the server reads the journal anew) — again
// with the next snapshot. A server without `seen` keeps only this browser's mark
function tellSeen(c, ts) {
  if (typeof c.seen !== "number" || c.seen >= ts || told.get(c.name) === ts || document.visibilityState !== "visible") return;
  told.set(c.name, ts);
  post("/api/seen", { session: ":hub:" + c.name, ts }).then((r) => { if (r.error && told.get(c.name) === ts) told.delete(c.name); });
}

export function hubView(name) {
  const c = (S.snap?.bus?.contacts || []).find((x) => x.name === name);
  let w = views.get(name);
  if (!w) { w = buildView(name); views.set(name, w); }
  w.update(c);
  if (c) markSeen(name, c.chat_in || 0);
  if (typeof c?.heard === "number" && document.visibilityState === "visible") {   // a page left open behind reads nothing
    markSeen(name, c.heard, HEARD);
    tellSeen(c, c.heard);
  }
  return w.parts;   // the head, the feed and the field — rows of main's grid, like a session's
}

function buildView(name) {
  const head = el("div", "head bus-vhead"), feed = el("div", "feed"), inner = el("div", "feed-inner bus-feed");
  feed.append(inner);
  const back = el("button", "btn quiet back", t("web.nav.all_sessions"));
  back.type = "button";
  back.addEventListener("click", () => { if (!goBack("#/sessions")) location.hash = "#/sessions"; });
  const title = el("h2"), chips = el("span", "bus-hchips"), tools = el("span", "bus-htools");
  head.append(back, title, chips, tools);
  // the field is the session field's own component (composer.js): the same look, Enter/Shift+Enter, voice; the bus carries
  // text only, so no files. The words go as «Tell the hub» (the owner's word, no card); a key-like text comes back with
  // the reason and goes on the second Enter with the text as it is
  const dock = el("div", "dock bus-dock"), dockIn = el("div", "dock-inner");
  const st = chats.get(name) || { rows: null, at: 0 };
  chats.set(name, st);
  st.name = name;
  st.feed = feed;
  const label = () => (S.snap?.bus?.contacts || []).find((x) => x.name === name)?.label || name;
  const composer = buildComposer({
    // the paperclip: files for that hub (spec bus-files), up to the bus's ceiling; the hub seals each once
    key: "hub:" + name, files: true, cls: "bus-composer",
    label: t("web.bus.write_to", { label: label() }),
    placeholder: t("web.dock.message_ph") + spaceHint(),
    hint: t("web.bus.to_hub_hint", { label: label() }),
    body: (text, files) => ({ session: ":hub:" + name, text, attachments: (files || []).map((p) => p.meta).filter(Boolean) }),
    send: async (body) => {
      const paths = (body.attachments || []).map((a) => a.path);
      const r = await act("chat", { name, text: body.text, ...(paths.length ? { files: paths } : {}),
        ...(st.again === body.text ? { confirm: true } : {}) });
      st.again = r.data?.confirm ? body.text : null;
      if (r.data?.ok) { history(name, true); return { ok: true, receipt: "accepted" }; }
      if (!r.data) return { error: r.error || t("web.api.no_answer"), receipt: "unknown" };   // the same text goes again with the same id
      const why = String(r.error || t("web.api.rejected")).trim();   // the texts of the page have no closing stop: the next sentence needs one
      return { error: r.data.confirm ? `${/[.!?…]$/.test(why) ? why : why + "."} ${t("web.bus.send_again")}` : why, receipt: "refused" };
    },
  });
  const unchecked = el("p", "hint bus-unchecked", t("web.bus.write_unchecked"));
  dockIn.append(composer.node, unchecked);
  dock.append(dockIn);
  const form = dock;
  let sig = "";
  const update = (c, fetch = true) => {
    if (!c) {
      title.textContent = name;
      chips.replaceChildren(chip(t("web.bus.not_linked"), "mute"));
      tools.replaceChildren();
      form.hidden = true;
      inner.replaceChildren(el("p", "hint", t("web.bus.not_linked_hint")));
      return;
    }
    form.hidden = false;
    title.textContent = "↔ " + hubName(c);
    const open = !!c.verified && c.status === "known";   // words for a hub's liaison wait for the check, and for a muted hub there are none
    composer.node.hidden = !open;
    unchecked.hidden = open;
    unchecked.textContent = t(c.verified ? "web.bus.write_closed" : "web.bus.write_unchecked");
    composer.update({ label: t("web.bus.write_to", { label: c.label }), placeholder: t("web.dock.message_ph") + spaceHint(),
      hint: t("web.bus.to_hub_hint", { label: c.label }) });
    const now = JSON.stringify([c.verified, c.label, c.code, c.code_wait, c.alias, c.stated, c.person]);
    if (now !== sig) {
      sig = now;
      chips.replaceChildren(statusChip(c));
      if (c.alias && c.stated) chips.append(chip(t("web.bus.stated", { label: c.stated }), "mute"));
      const person = button(t(c.person ? "web.bus.person_change" : "web.bus.person_link"), "quiet", () => openPerson(name));
      tools.replaceChildren(renameBtn(c, title, null, (l) => "↔ " + (c.person ? l + ", " + c.person : l)),
        person, button(t("web.bus.unlink"), "quiet danger", () => askUnlink(c)));
      if (!c.verified) {
        head.querySelector(".bus-code")?.remove();
        head.append(codeRow(c));
      } else head.querySelector(".bus-code")?.remove();
    }
    if (V.renameOn === name) {   // «Rename» from the list's menu: the field opens once the page is on the screen
      V.renameOn = null;
      let tries = 0;
      const open = () => { if (title.isConnected) renameIn(title, c, null, (l) => "↔ " + (c.person ? l + ", " + c.person : l)); else if (tries++ < 40) requestAnimationFrame(open); };
      open();
    }
    if (fetch) history(name);   // a new snapshot; a redraw after the history itself asks for nothing
    draw(inner, st, c);
  };
  st.redraw = () => update((S.snap?.bus?.contacts || []).find((x) => x.name === name), false);
  st.sync = follow(feed, st);
  // the button, once it is on the page, stands among the parts: main's placeNodes drops what is not in the list
  return { get parts() { return [head, feed, ...(st.jump.node.parentNode ? [st.jump.node] : []), form]; }, update };
}

// Where the feed stays. At the end — it follows the new words. Scrolled up — it keeps the place, also when the owner goes
// to another page and comes back: the page takes the feed's node off, and a node taken off forgets its scroll, so the
// place is kept here and put back when the node is on the page again (the observer sees it get its size). Not at the end —
// "To the latest" with the number of messages that came after the owner last saw the end (their own words do not count).
function follow(feed, st) {
  st.jump = jumpDown(() => { st.away = false; feed.scrollTop = feed.scrollHeight; sync(); });
  const live = () => feed.isConnected && feed.clientHeight > 0;
  const near = () => feed.scrollHeight - feed.scrollTop - feed.clientHeight < 40;
  const mine = (r) => r.kind === "chat" && r.way === "out";
  let on = false;   // the node has been on the page with a size since the last restore
  function sync() {
    const rows = st.rows || [];
    if (!st.away || !st.seen) st.seen = new Set(rows.map((r) => r.id));   // at the end everything is seen
    const n = st.away && live() ? rows.filter((r) => !st.seen.has(r.id) && !mine(r)).length : 0;
    if (n) st.jump.show(n, feed.parentNode);
    else st.jump.hide();
  }
  feed.addEventListener("scroll", () => {
    if (!on || !live()) return;   // taking the node off the page resets the scroll: that is not the owner's move
    st.top = feed.scrollTop;
    st.away = !near();
    sync();
  });
  new ResizeObserver(() => {
    const now = live();
    if (now && !on) feed.scrollTop = st.away ? st.top : feed.scrollHeight;   // the node is back (or first on the page)
    on = now;
    sync();
  }).observe(feed);
  return sync;
}

async function history(name, force = false) {
  const st = chats.get(name);
  if (!st) return;
  const wait = 1500 - (Date.now() - st.at);
  if (st.loading || (!force && wait > 0)) {   // asked a moment ago: once more after it — a late receipt is not lost
    if (!st.later) st.later = setTimeout(() => { st.later = 0; if (S.selected === ":hub:" + name) history(name); },
      Math.max(wait, 300));
    return;
  }
  st.loading = true;
  st.at = Date.now();
  const r = await act("history", { name, most: st.most || CHAT_STEP });
  st.loading = false;
  const keep = st.keep;
  st.keep = null;
  // an older server ignores `most` and says nothing of «more»: the button is not shown, the feed is as it was
  if (!r.error) {
    const rows = r.data.rows || [];
    if (keep != null && st.seen && st.rows?.length) {   // the older rows «Show earlier» put above are not new: no «To the latest» for them
      const had = new Set(st.rows.map((x) => x.id));
      for (const x of rows) { if (had.has(x.id)) break; st.seen.add(x.id); }
    }
    st.rows = rows; st.more = r.data.more === true; st.error = "";
  } else st.error = r.error;
  if (r.error && keep != null) st.most = Math.max(CHAT_STEP, (st.most || CHAT_STEP) - CHAT_STEP);   // the portion did not come: the same press again
  st.redraw?.();
  if (keep != null && !r.error && st.feed) {   // «Show earlier» put rows above: the place the owner looks at stays where it was
    st.feed.scrollTop = st.feed.scrollHeight - keep;
    const b = st.feed.querySelector(".row.older .btn");
    if (b && (!document.activeElement || document.activeElement === document.body)) b.focus({ preventScroll: true });   // the press redrew the button: the keyboard stays on it
  }
  if (st.earlierNext) { st.earlierNext = false; if (st.more) earlier(st); }
}

// «Show earlier»: the next portion; pressed while a refresh is on its way — right after it, if the page is still open
function earlier(st) {
  if (!st.feed?.isConnected) return;   // the owner has left the hub's page meanwhile
  if (st.loading) { if (st.keep == null) st.earlierNext = true; return; }   // a second press while its own portion comes does nothing
  st.most = (st.most || CHAT_STEP) + CHAT_STEP;
  st.keep = st.feed.scrollHeight - st.feed.scrollTop;
  history(st.name, true);
}

const STATUS = () => ({ queued: ["⏳", t("web.bus.st_queued")], sent: ["↗", t("web.bus.st_sent")],
  delivered: ["✓", t("web.bus.st_delivered")], expired: ["✕", t("web.bus.st_expired")],
  refused: ["✕", t("web.bus.st_refused")], held: ["⏸", t("web.bus.st_held")] });

const OUTCOME = () => ({ passed: t("web.bus.oc_passed"), declined: t("web.bus.oc_declined"), muted: t("web.bus.oc_muted"),
  unverified: t("web.bus.oc_unverified"), held: t("web.bus.oc_held") });

// what the liaison did with a message of the other hub: [word, tone]
function inFate(r, outcomes) {
  if (r.status === "held") return [t("web.bus.st_held"), "warn"];
  if (r.status === "unverified") return [outcomes.unverified, "warn"];
  if (r.status === "muted" || r.outcome === "muted") return [outcomes.muted, "mute"];
  if (r.outcome === "passed") return [outcomes.passed + " " + (r.passed_to || []).join(", "), "ok"];
  if (r.outcome === "answered") return [t("web.bus.oc_answered"), "ok"];
  if (r.outcome === "declined") return [outcomes.declined, "bad"];
  if (r.outcome === "read") return [t("web.bus.oc_read"), "mute"];   // hub bus done: read, nothing to do
  return [t("web.bus.oc_pending"), "mute"];
}

// the addresses in the words of a hub whose code was not compared stay text: they open nothing until the owner has checked who wrote
const words = (c, node) => c.verified ? linkUrls(node) : node;

// the files of a letter (spec bus-files §5.4): the ones here — a picture shown, another file a line to open; the ones
// not here — a line with their fate. A file opens from the page's own address as any attachment (/api/file: shown or
// downloaded, never a page)
const FILE_OUT = () => ({ asked: t("web.bus.file_out_asked"), sent: t("web.bus.file_out_sent"), taken: t("web.bus.file_out_taken"),
  refused: t("web.bus.file_out_refused"), expired: t("web.bus.file_out_expired"), withdrawn: t("web.bus.file_out_withdrawn"),
  dropped: t("web.bus.file_out_dropped") });
const FILE_WHY = () => ({ files_full: t("web.bus.file_why_full"), files_off: t("web.bus.file_why_off"),
  bad_files: t("web.bus.file_why_bad"), expired: t("web.bus.file_why_expired"), withdrawn: t("web.bus.file_why_withdrawn"),
  no_key: t("web.bus.file_why_no_key") });
function fileWord(way, f) {
  if (way === "in") return f.state === "failed" ? t("web.bus.file_failed", { code: FILE_WHY()[f.code] || f.code || "" }) : t("web.bus.file_coming");
  const words = FILE_OUT();
  return words[f.state] || words.dropped;
}
function filesNode(r) {
  const box = el("div", "bus-files");
  const here = (r.files || []).filter((f) => f.path && (r.way !== "in" || f.state === "ready"));
  if (here.length) box.append(attachList(here.map((f) => ({ path: f.path, name: f.name, size: f.size, mime: f.type }))));
  for (const f of r.files || []) {
    if (r.way === "in" && f.state === "ready") continue;   // shown above
    const line = el("div", "bus-file" + (f.state === "failed" || f.state === "refused" ? " bad" : ""));
    line.append(icon("attach"), el("span", "nm", `${f.name}, ${kb(f.size || 0)}`), el("span", "hint", fileWord(r.way, f)));
    box.append(line);
  }
  return box;
}

function msgNode(r, c, statuses, outcomes) {
  const m = el("div", "bus-m " + r.way);
  m.dataset.id = r.id;
  const agent = r.agent ? r.agent + ", " + hubName(c) : hubName(c);
  const by = el("div", "bus-by");
  by.append(el("span", "bus-who", r.way === "in" ? t("web.bus.m_in", { from: agent, to: (r.passed_to || []).length ? r.passed_to.join(", ") : t("web.bus.liaison_name") })
      : t("web.bus.m_out", { from: r.source || t("web.bus.liaison_name"), to: agent })),
    el("span", "bus-when", when(r.ts)));
  m.append(by, words(c, el("div", "bus-t", r.text ?? t("web.bus.archived"))));   // its addresses open in a new tab
  if (r.files?.length) m.append(filesNode(r));
  const foot = el("div", "bus-foot");
  if (r.way === "in") {
    const [word, tone] = inFate(r, outcomes);
    foot.append(chip(word, tone));
    if (r.why) foot.append(el("span", "hint", r.why));
    if (r.note) foot.append(el("span", "hint", t("web.bus.note", { note: r.note })));
    if (r.status === "unverified") foot.append(el("span", "hint", t("web.bus.held_unverified")));
  } else {
    const [mark, word] = statuses[r.status] || ["", r.status || ""];
    const tone = r.status === "delivered" ? "ok" : r.status === "expired" || r.status === "refused" ? "bad" : r.status === "held" ? "warn" : "mute";
    foot.append(chip([mark, word].filter(Boolean).join(" "), tone));
    if (r.auto) foot.append(el("span", "hint", t("web.bus.thread_auto", { head: r.head || r.thread })));   // the core chose the thread
  }
  m.append(foot);
  return m;
}

// the liaison's messages with this hub by thread: one block per thread, the latest message in it, the rest on a press
function blocks(rows) {
  const by = new Map(), out = [];
  for (const r of rows) {
    if (r.kind === "chat" || !r.thread) { out.push({ rows: [r], ts: r.ts, chat: r.kind === "chat" }); continue; }
    let g = by.get(r.thread);
    if (!g) { g = { thread: r.thread, rows: [], ts: 0 }; by.set(r.thread, g); out.push(g); }
    g.rows.push(r);
    g.ts = Math.max(g.ts, r.ts);
  }
  return out.sort((a, b) => a.ts - b.ts);
}

function draw(inner, st, c) {
  const open = st.open || (st.open = new Set());
  const sig = JSON.stringify(st.rows) + st.error + [...open].join() + (st.more ? "+" : "");
  if (inner.dataset.sig === sig) return;
  inner.dataset.sig = sig;
  const f = inner.parentNode;
  const out = [];
  if (st.rows === null) out.push(el("p", "hint", t("web.bus.loading")));
  else if (!st.rows.length) {
    const e = el("div", "bus-empty");
    e.append(el("h3", "", t("web.bus.empty_title")), el("p", "hint", t("web.bus.empty_how", { label: c.label })));
    out.push(e);
  }
  if (st.more && st.rows?.length) {   // the server has older rows than these: the next portion on a press
    const top = el("div", "row older muted"), b = el("button", "btn quiet small", t("web.main.show_earlier"));
    b.type = "button";
    b.addEventListener("click", () => earlier(st));
    top.append(b);
    out.push(top);
  }
  let day = "";
  const statuses = STATUS(), outcomes = OUTCOME();
  for (const g of blocks(st.rows || [])) {
    const d = new Date(g.ts * 1000).toLocaleDateString(locale, { weekday: "long", day: "numeric", month: "long" });
    if (d !== day) { day = d; out.push(el("div", "day", d)); }
    const r = g.rows[0];
    if (g.chat) {
      const row = el("div", "bus-bub " + (r.way === "out" ? "me" : "you"));
      row.dataset.id = r.id;
      if (r.way === "in") row.append(el("div", "fr", t(r.reply ? "web.bus.reply_from" : "web.bus.from_other", { label: hubName(c) })));
      row.append(words(c, el("div", "bub" + (r.text == null ? " gone" : ""), r.text ?? t("web.bus.archived"))));
      if (r.files?.length) row.append(filesNode(r));
      const [mark, word] = r.way === "out" ? statuses[r.status] || ["", r.status || ""] : ["", ""];
      const meta = el("div", "st " + (r.status || ""), [mark, word, when(r.ts)].filter(Boolean).join(" "));
      if (r.way === "out") meta.dataset.status = r.status || "";
      row.append(meta);
      out.push(row);
      continue;
    }
    const box = el("div", "bus-ex" + (g.rows.length > 1 ? " multi" : ""));
    if (g.thread) box.dataset.thread = g.thread;
    const shown = open.has(g.thread) ? g.rows : g.rows.slice(-1);
    if (g.rows.length > 1) {
      const head = el("button", "bus-ex-head");
      head.type = "button";
      head.setAttribute("aria-expanded", String(open.has(g.thread)));
      head.append(el("span", "bus-ex-n", t("web.bus.thread_n", { n: g.rows.length })),
        el("span", "bus-ex-toggle", open.has(g.thread) ? t("web.bus.thread_fold") : t("web.bus.thread_unfold", { n: g.rows.length - 1 })));
      head.addEventListener("click", () => { open.has(g.thread) ? open.delete(g.thread) : open.add(g.thread); draw(inner, st, c); });
      box.append(head);
    }
    for (const m of shown) box.append(msgNode(m, c, statuses, outcomes));
    out.push(box);
  }
  if (st.error) out.push(el("p", "bus-err", st.error));
  inner.replaceChildren(...out);
  if (!st.away && f) f.scrollTop = f.scrollHeight;
  st.sync?.();
}

export function refreshHubView() {
  for (const [, st] of chats) st.redraw?.();
}
