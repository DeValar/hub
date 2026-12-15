// Settings → Secrets (spec d2345345 §3.3): the hub's own vault. The owner adds, changes, removes and copies secrets;
// agents put them into form fields of their browser and into commands' environment without seeing them
// (`hub secret fill|exec`). The state comes from GET /api/secrets, not from the snapshot, and has no values at all: a
// value reaches the page only as the answer of "Copy" (POST /api/secrets/copy) and is never drawn — agents take
// screenshots of the page. Values travel from this machine, over the tailnet and in the Hub app through hub-connect;
// through Cloudflare Access or another way neither way (`values: false`): the value fields and "Copy" are not there, and
// the line says which way it is (`via`). A session may put a value in itself (`hub secret add`, spec d2441132): the window names it and
// the file, and lists the previous values with "Return" — the boxes move sealed, so that works everywhere.
//
// A secret opens in a window (spec d3178582 §2.1), a native <dialog> as "Away" and the preview: its fields — the login,
// the password and fields of its own, each with its kind (open, hidden, a one-time code) and "Copy" — where agents may
// use it, the note, the previous values. The window saves only what changed, over the version it showed (`rev`): a field
// a session added while it was open is not lost (409, the window takes it in and keeps what was typed). A server of an
// earlier release (no `fields: 1` in its answer) gets the window without fields of their own.
//
// The tab's PIN (core/secretpin.py, spec d3609612): `pin` in the answer. "unset" — the tab works as before and burns red
// with "Set a PIN" on top; "locked" and "broken" — only the PIN's form (the server gives no list and refuses every
// action, 403 code "pin"); "open" — as before, with "Lock", for `pin_left` seconds by the server's clock, stretched by
// every action of the owner (a POST), not by this tab's own refresh. When it runs out, "Lock" is pressed, the server
// answers 403 "pin", or another tab of this browser locked (BroadcastChannel), shut() takes away what was shown: the
// list, the open window, a value held for a second press — and an answer that comes after it is dropped.
import { el, icon } from "./dom.js";
import { band, group, row as spRow, foldRow } from "./setrows.js";
import { clock } from "./clock.js";
import { post } from "./api.js";
import { copyText } from "./markdown.js";
import { confirmDlg } from "./dialogs.js";
import { locale, t } from "./i18n.js";

const AGAIN = 60000;   // the tab is drawn on every snapshot: the state is asked again no more often than this
const HOLD = 20000;    // a value the browser would not copy after the request waits this long for a second press
const KINDS = ["text", "secret", "totp"];
const KEY = /^[a-z][a-z0-9-]{0,23}$/;
const RESERVED = ["password", "username", "login"];
const FIELDS_MAX = 12;
let root = null, info = null, asked = 0, error = "", said = "";
let win = null;   // the open window: {m, isNew, dlg, rows, dirty, …}; the list is not redrawn under it
let query = "";   // the search over the secrets
let held = null;   // {name, field, value, timer}: the value of a refused copy, until the second press or HOLD
let pinTimer = 0;   // the tab's PIN clock: when the server's time is up (or a pause of wrong tries is over), ask again
let gen = 0;        // the lock's generation: an answer to a request of an earlier one is dropped
let pinDraft = { a: "", b: "", c: "" };   // the PIN forms' fields across redraws (new, again, current)
let pinSaid = "", pinChange = false;   // the PIN form's line (a refusal); the "Change" form under the PIN row is open
const chan = typeof BroadcastChannel === "function" ? new BroadcastChannel("hub-secrets") : null;   // this hub's tabs
chan?.addEventListener("message", (e) => { if (e.data === "lock") shut(false); else if (e.data === "open") load(true); });
document.addEventListener("visibilitychange", () => { if (!document.hidden && info?.pin === "open") load(true); });

// the PIN closed this browser (spec d3609612 §2.3): what was shown goes — the list, the window (what was typed in it
// too), the value held for a second press; the state is asked again. tell — say so to the other tabs of this browser
function shut(tell = true) {
  gen += 1;
  forget();
  clearTimeout(pinTimer);
  if (tell) chan?.postMessage("lock");
  if (info && info.pin === "open") info = { ...info, pin: "locked", items: [] };
  if (win) { win.dirty = false; win.dlg.close(); } else draw();
  load(true);
}

// a refusal of the PIN (403 code "pin"): this browser is closed — the tab shuts
function pinGone(r) {
  if (r.status !== 403 || r.data?.code !== "pin") return false;
  shut();
  return true;
}

// the tab's clock: the server's time left, or the pause after wrong tries — then the state is asked again
function clockPin() {
  clearTimeout(pinTimer);
  const s = info?.pin === "open" ? info.pin_left : info?.pin === "locked" ? info.pin_wait : 0;
  if (s > 0) pinTimer = setTimeout(() => load(true), s * 1000 + 500);
}

// why the value fields are not here: Cloudflare is named, any other way that carries no value is "this way"
function noValues() {
  return el("p", "hint warn", t(info.via === "cloudflare" ? "web.secrets.no_values_cloudflare" : "web.secrets.no_values_remote"));
}

function button(label, cls, onClick) {
  const b = el("button", "btn small " + (cls || ""), label);
  b.type = "button";
  b.addEventListener("click", async () => { b.disabled = true; try { await onClick(b); } finally { b.disabled = false; } });
  return b;
}

async function fetchInfo() {
  try {
    const r = await fetch("/api/secrets", { headers: { "X-Hub": "1" } });
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
}

async function load(force = false) {
  if (!force && Date.now() - asked < AGAIN) return;
  asked = Date.now();
  const was = info?.pin;
  info = await fetchInfo();
  clockPin();
  if (was === "open" && info && info.pin !== "open") {   // the time ran out, or the PIN changed elsewhere
    gen += 1;
    forget();
    if (win) { win.dirty = false; win.dlg.close(); }   // its close draws
    else draw();
  } else draw();
  window.dispatchEvent(new Event("hub-secrets"));   // the count in the side column of Settings
}

async function act(what, body) {
  const r = await post("/api/secrets/" + what, body);
  error = r.error || "";
  if (pinGone(r)) error = "";
  return r;
}

function forget() {
  if (held) clearTimeout(held.timer);
  held = null;
}

// "Copy": in a secure context the clipboard takes the request's promise in the same press (Safari keeps the gesture);
// otherwise the value is copied right after the answer; a browser that refuses that gets a second press, which copies
// at once from memory. The value is never put into the page. A one-time code is not held: a second press asks for a
// fresh one (the held one may be past its step). done(text, isError) says how it went — the list redraws, the window
// only changes its line (what was typed in it stays).
async function copy(name, field, done, kind) {
  if (held && held.name === name && held.field === field) {
    const value = held.value;
    forget();
    try { await copyText(value); done(t("web.secrets.copied")); } catch { done(t("web.secrets.copy_failed"), true); }
    return;
  }
  forget();
  const g = gen;   // locked meanwhile: the answer is dropped, not copied and not held
  const req = post("/api/secrets/copy", { name, field });
  if (window.isSecureContext && navigator.clipboard?.write && window.ClipboardItem) {
    try {
      await navigator.clipboard.write([new ClipboardItem({ "text/plain": req.then((r) => {
        if (r.error || g !== gen) throw new Error(r.error || "locked");
        return new Blob([r.data.value], { type: "text/plain" });
      }) })]);
      return done(t("web.secrets.copied"));
    } catch { /* below: by the answer, or a second press */ }
  }
  const r = await req;
  if (g !== gen || pinGone(r)) return;
  if (r.error) return done(r.error, true);
  try {
    await copyText(r.data.value);
    done(t("web.secrets.copied"));
  } catch {
    if (kind === "totp") return done(t("web.secrets.copy_failed"), true);
    held = { name, field, value: r.data.value, timer: setTimeout(() => {
      held = null;
      if (win) { say(""); drawHeld(); } else draw();
    }, HOLD) };
    done(t("web.secrets.press_again"), false, true);
  }
}

function ago(ts) {
  const d = new Date(typeof ts === "number" ? ts * 1000 : ts);   // the fold keeps the event's time in seconds
  if (Number.isNaN(d.getTime())) return "";
  return clock(d.getTime() / 1000, locale, { day: "numeric", month: "short" });
}

function lastLine(last) {
  if (!last) return t("web.secrets.never_used");
  const when = ago(last.ts), who = last.who || "";
  if (last.how === "copy") return t("web.secrets.last_copy", { when });
  const where = last.where || "";
  const key = last.outcome === "pending" ? "web.secrets.last_pending" : last.outcome === "failed" ? "web.secrets.last_failed"
    : last.how === "exec" ? "web.secrets.last_exec" : "web.secrets.last_fill";
  return t(key, { when, who, where });
}

// who set a value: "" — the owner on this page, ":terminal" — `hub secret add` without a session, else a session
function whoName(who) {
  if (!who) return t("web.secrets.who_you");
  return who === ":terminal" ? t("web.secrets.who_terminal") : t("web.secrets.who_session", { name: who });
}

// where a value came from: a file and its line as "path (KEY)", "stdin" as it is
function sourceText(by) {
  return by.key ? `${by.source || ""} (${by.key})` : by.source || "";
}

// who put a value in, as a text (the window's line under its title); none once the owner set a value or returned one here
// (a note or a switch the owner edits leaves the value the session's)
function byText(m) {
  if (!m.by || !m.by.who || m.by.restored) return "";
  return t(m.prev && m.prev.length ? "web.secrets.changed_by" : "web.secrets.added_by",
    { who: whoName(m.by.who), source: sourceText(m.by), when: ago(m.by.ts || m.changed) });
}

// catalog text with `commands` in backticks — <code> nodes for them
function withCode(text) {
  return text.split("`").map((part, i) => (i % 2 ? el("code", null, part) : document.createTextNode(part)));
}

// a button with an icon before its label; a phone shows the icon only (the label stays its name)
function iconed(b, name) {
  const label = b.textContent;
  b.replaceChildren(icon(name), el("span", "sec-btn-lb", label));
  b.setAttribute("aria-label", label);
  return b;
}

// a chip beside a name ("commands", "with login")
const chip = (text) => el("span", "sec-chip", text);

// a row is the secret: the name, its note or when it was used last, "Copy"; a press on the row (or on "…") opens its window
function card(m) {
  const c = el("div", "sec-card");
  c.dataset.name = m.name;
  const top = el("div", "sec-top"), left = el("div", "sp-l"), title = el("div", "sec-title");
  title.append(el("span", "sec-name", m.name));
  if (m.commands) title.append(chip(t("web.secrets.commands_badge")));
  if (m.login) title.append(chip(t("web.secrets.with_login")));
  const any = m.value || (m.fields || []).some((f) => f.value);
  left.append(title, el("p", "sp-h sec-line", m.note || (any ? lastLine(m.last) : t("web.secrets.no_value"))));
  const right = el("div", "sec-row sp-r");
  const again = held && held.name === m.name && held.field === "password";
  if (m.value && info.values) {
    // with a login the word says which one it copies; without, the short one
    const label = again ? t("web.secrets.copy_again") : t(m.login ? "web.secrets.copy" : "web.secrets.copy_short");
    // a held value says "press again" under its row (the card's hint), not once more in the tab's line
    right.append(iconed(button(label, again ? "primary" : "", () => copy(m.name, "password", (text, bad, holding) => {
      error = bad ? text : ""; said = bad || holding ? "" : text; draw();
    })), "copy"));
  }
  const dots = el("button", "btn quiet small sec-more-btn");
  dots.type = "button";
  dots.append(icon("more"));
  dots.setAttribute("aria-label", t("web.secrets.edit_title", { name: m.name }));
  dots.title = t("web.secrets.edit");
  dots.setAttribute("aria-haspopup", "dialog");
  dots.addEventListener("click", (e) => { e.stopPropagation(); openWindow(m, false, dots); });
  right.append(dots);
  top.append(left, right);
  c.append(top);
  c.addEventListener("click", (e) => { if (!e.target.closest("button, a")) openWindow(m, false, dots); });
  if (again) c.append(el("p", "hint", t("web.secrets.press_again")));
  return c;
}

// --- the window -------------------------------------------------------------------------------------------------------

const kindWord = (k) => t({ text: "web.secrets.kind_text", secret: "web.secrets.kind_secret", totp: "web.secrets.kind_totp" }[k]);
const kindHint = (k) => t({ text: "web.secrets.kind_text_hint", secret: "web.secrets.kind_secret_hint", totp: "web.secrets.kind_totp_hint" }[k]);
// the login and the password: in a new secret with what they are for ("Login (optional)", "Password or key")
const mainLabel = (key) => win && win.isNew ? t(key === "username" ? "web.secrets.login" : "web.secrets.value")
  : t(key === "username" ? "web.secrets.label_username" : "web.secrets.label_password");

// a key agents write from a label: its Latin letters and digits, otherwise field-2, field-3…
function keyFrom(label, taken) {
  let k = (label || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^[^a-z]+|-+$/g, "").slice(0, 24);
  if (!KEY.test(k) || RESERVED.includes(k) || taken.includes(k)) {
    let n = 2;
    while (taken.includes(`field-${n}`)) n += 1;
    k = `field-${n}`;
  }
  return k;
}

// the rows of the window from a secret: each {key, was (the key it had, "" for a new one), label, kind, hasValue, main,
// typed, removed}; a new secret starts with the login and the password
function rowsOf(m, isNew) {
  if (isNew) return [{ key: "username", was: "username", label: "", kind: "text", hasValue: false, main: true },
    { key: "password", was: "password", label: "", kind: "secret", hasValue: false, main: true }];
  const fields = m.fields || [
    ...(m.value && m.login ? [{ key: "username", label: "", kind: "text", value: true, main: true }] : []),
    ...(m.value ? [{ key: "password", label: "", kind: "secret", value: true, main: true }] : []),
  ];
  const rows = fields.map((f) => ({ key: f.key, was: f.key, label: f.label || "", kind: f.kind, hasValue: !!f.value,
                                    main: !!f.main, wasLabel: f.label || "", wasKind: f.kind }));
  // the login and the password are always there to type into (an old secret without a login, one of fields alone)
  if (!rows.some((r) => r.key === "password")) rows.unshift({ key: "password", was: "password", label: "", kind: "secret", hasValue: false, main: true });
  if (!rows.some((r) => r.key === "username")) rows.unshift({ key: "username", was: "username", label: "", kind: "text", hasValue: false, main: true });
  return rows;
}

function openWindow(m, isNew, opener) {
  if (win) return;
  error = said = "";
  const dlg = el("dialog", "sec-dlg");
  dlg.setAttribute("aria-labelledby", "sec-dlg-title");
  win = { m: m || { name: "", sites: [], commands: false, note: "", login: false, prev: [] }, isNew, dlg, opener,
          rows: rowsOf(m, isNew), dirty: false, line: "", bad: false, open: new Set() };
  document.body.append(dlg);
  dlg.addEventListener("cancel", (e) => { e.preventDefault(); leave(); });   // Esc: as "Cancel"
  dlg.addEventListener("close", () => {
    dlg.remove();
    const back = win && win.opener;
    win = null;
    forget();
    draw();
    // focus back on the secret's row (drawn anew): its "…"
    const name = back && back.closest?.(".sec-card")?.dataset.name;
    const again = name && [...(root?.querySelectorAll(".sec-card") || [])].find((c) => c.dataset.name === name);
    (again?.querySelector(".sec-more-btn") || document.querySelector(".sec-add"))?.focus();
  });
  drawWindow();
  dlg.showModal();
  const first = isNew ? dlg.querySelector(".sec-dlg-name") : dlg.querySelector('.sec-f[data-key="password"] input.sec-f-in:not(:disabled)')
    || dlg.querySelector("input.sec-f-in:not(:disabled)");
  (first || dlg.querySelector(".sec-dlg-close"))?.focus();
}

// close the window; with something typed and not saved — ask first
function leave() {
  if (!win) return;
  if (!win.dirty) return win.dlg.close();
  confirmDlg(t("web.secrets.discard_title"), t("web.secrets.discard_text"), t("web.secrets.discard_ok"), () => win?.dlg.close(), "");
}

function touched() { if (win) win.dirty = true; }

// the window's line under its buttons: an error, "Copied"; nothing else is redrawn — what was typed stays
function say(text, bad) {
  if (!win) return;
  win.line = text || "";
  win.bad = !!bad;
  const p = win.dlg.querySelector(".sec-dlg-line");
  if (p) { p.textContent = win.line; p.className = "sec-dlg-line " + (bad ? "hint warn" : "ac-note ac-muted"); p.hidden = !win.line; }
}

// a held value's second press: the copy buttons of the window say so
function drawHeld() {
  if (!win) return;
  for (const b of win.dlg.querySelectorAll(".sec-f-copy")) {
    const again = held && held.name === win.m.name && held.field === b.dataset.field;
    b.classList.toggle("primary", !!again);
  }
}

function fieldRow(r) {
  const fields = !!info.fields;
  const box = el("div", "sec-f" + (r.removed ? " gone" : ""));
  box.dataset.key = r.key;
  box.hidden = !!r.removed;
  const head = el("div", "sec-f-lb");
  const label = r.label || (r.main ? mainLabel(r.key) : r.key);
  head.append(el("span", "sec-f-name", label));
  if (fields) head.append(el("span", "sec-chip", kindWord(r.kind)));
  if (fields && !win.isNew && win.m.name) head.append(el("code", "sec-f-ref", `${win.m.name}:${r.key}`));
  const input = el("input", "sec-f-in");
  input.autocomplete = r.kind === "text" ? "off" : "new-password";
  input.spellcheck = false;
  input.type = r.kind === "text" ? "text" : "password";
  input.setAttribute("aria-label", label);
  input.placeholder = r.kind === "totp" && !r.hasValue ? t("web.secrets.totp_ph") : r.hasValue ? t("web.secrets.keep") : "";
  input.value = r.typed || "";
  input.disabled = !info.values;
  input.addEventListener("input", () => { r.typed = input.value; touched(); });
  const acts = el("div", "sec-f-acts");
  if (info.values && r.hasValue && !win.isNew && r.was) {   // a renamed field copies by the name the server knows yet
    const again = held && held.name === win.m.name && held.field === r.was;
    const c = iconed(button(t("web.secrets.copy_short"), "sec-f-copy" + (again ? " primary" : ""), () =>
      copy(win.m.name, r.was, (text, bad) => { say(text, bad); drawHeld(); }, r.kind)), "copy");
    // its name says which: "Copy login", "Copy password", "Copy" + the field's label
    c.setAttribute("aria-label", r.key === "username" ? t("web.secrets.copy_login") : r.key === "password" ? t("web.secrets.copy")
      : `${t("web.secrets.copy_short")}: ${label}`);
    c.dataset.field = r.was;
    acts.append(c);
  }
  if (fields) {
    const more = el("button", "btn quiet small sec-f-more");
    more.type = "button";
    more.append(icon("more"));
    more.setAttribute("aria-label", t("web.secrets.field_more", { name: label }));
    more.setAttribute("aria-expanded", String(win.open.has(r)));
    more.addEventListener("click", () => {
      if (win.open.has(r)) win.open.delete(r); else win.open.add(r);
      redrawFields();
      win.dlg.querySelector(`.sec-f[data-key="${CSS.escape(r.key)}"] .sec-f-more`)?.focus();
    });
    acts.append(more);
  }
  box.append(head, acts);
  // a code field with its key set shows no field to type in: the key is replaced from its "…" (a field just made a code
  // field holds no key yet: its field stays)
  if (r.kind === "totp" && r.wasKind === "totp" && r.hasValue && !r.replace) box.append(el("p", "sec-f-totp", t("web.secrets.totp_set")));
  else box.append(input);
  if (win.open.has(r)) box.append(details(r));
  return box;
}

// a field's settings under it ("…"): its label, the name agents write, its kind, "Remove the field"; the login and
// the password — their label only
function details(r) {
  const d = el("div", "sec-f-set");
  const label = el("input");
  label.maxLength = 40;
  label.value = r.label;
  label.placeholder = r.main ? mainLabel(r.key) : "";
  label.addEventListener("input", () => {
    r.label = label.value.trim();
    if (!r.was && !r.keyTouched) {   // a new field: its name follows its label until the owner sets the name
      r.key = keyFrom(r.label, win.rows.filter((x) => x !== r).map((x) => x.key));
      key.value = r.key;
      named(label, r);
    }
    touched();
    const name = label.closest(".sec-f")?.querySelector(".sec-f-name");
    if (name) name.textContent = r.label || (r.main ? mainLabel(r.key) : r.key);
  });
  d.append(field(t("web.secrets.field_label"), label));
  const key = el("input");
  if (!r.main) {
    key.maxLength = 24;
    key.spellcheck = false;
    key.value = r.key;
    key.addEventListener("input", () => { r.key = key.value.trim(); r.keyTouched = true; touched(); named(key, r); });
    d.append(field(t("web.secrets.field_key"), key, r.was ? t("web.secrets.field_key_hint") : ""));
    const kind = el("select");
    for (const k of KINDS) {
      const o = el("option", null, `${kindWord(k)} (${kindHint(k)})`);
      o.value = k;
      kind.append(o);
    }
    kind.value = r.kind;
    kind.addEventListener("change", () => { r.kind = kind.value; touched(); redrawFields(); });
    d.append(field(t("web.secrets.field_kind"), kind));
    const acts = el("div", "sec-row");
    if (r.kind === "totp" && r.wasKind === "totp" && r.hasValue && !r.replace)
      acts.append(button(t("web.secrets.totp_replace"), "", () => { r.replace = true; redrawFields(); }));
    acts.append(button(t("web.secrets.field_remove"), "", () => {
      r.removed = true;
      win.open.delete(r);
      touched();
      if (!r.was) win.rows = win.rows.filter((x) => x !== r);
      redrawFields();
      win.dlg.querySelector(".sec-dlg-addf")?.focus();
    }));
    d.append(acts);
  }
  return d;
}

// a field's row follows its new name: the key it is found by and the `name:key` agents write
function named(inside, r) {
  const row = inside.closest(".sec-f");
  if (!row) return;
  row.dataset.key = r.key;
  const ref = row.querySelector(".sec-f-ref");
  if (ref) ref.textContent = `${win.m.name}:${r.key}`;
}

function field(label, input, hint) {
  const l = el("label", "sec-field");
  l.append(el("span", null, label), input);
  if (hint) l.append(el("small", "ac-muted", hint));
  return l;
}

function redrawFields() {
  const list = win.dlg.querySelector(".sec-fields");
  if (!list) return;
  list.replaceChildren(...win.rows.filter((r) => !r.removed).map(fieldRow));
  const add = win.dlg.querySelector(".sec-dlg-addf");
  if (add) add.hidden = win.rows.filter((r) => !r.main && !r.removed).length >= FIELDS_MAX;
}

// "Add a field": its kind first (a menu of three, each saying what it is for), then its label
function addMenu() {
  const wrap = el("div", "sec-dlg-addw");
  const add = button(t("web.secrets.add_field"), "quiet sec-dlg-addf", () => {
    menu.hidden = !menu.hidden;
    add.setAttribute("aria-expanded", String(!menu.hidden));
    if (!menu.hidden) menu.querySelector("button")?.focus();
  });
  add.prepend(icon("plus"));
  add.setAttribute("aria-haspopup", "menu");
  add.setAttribute("aria-expanded", "false");
  const menu = el("div", "sec-dlg-menu");
  menu.setAttribute("role", "menu");
  menu.hidden = true;
  for (const k of KINDS) {
    const b = el("button", "sec-dlg-kind");
    b.type = "button";
    b.setAttribute("role", "menuitem");
    b.append(el("b", null, kindWord(k)), el("small", null, kindHint(k)));
    b.addEventListener("click", () => {
      menu.hidden = true;
      add.setAttribute("aria-expanded", "false");
      const r = { key: keyFrom("", win.rows.map((x) => x.key)), was: "", label: "", kind: k, hasValue: false, main: false };
      win.rows.push(r);
      win.open.add(r);
      touched();
      redrawFields();
      win.dlg.querySelector(`.sec-f[data-key="${CSS.escape(r.key)}"] .sec-f-set input`)?.focus();   // its label
    });
    menu.append(b);
  }
  menu.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); menu.hidden = true; add.focus(); }
  });
  // a press anywhere else in the window folds the menu
  win.dlg.addEventListener("click", (e) => {
    if (!menu.hidden && !wrap.contains(e.target)) { menu.hidden = true; add.setAttribute("aria-expanded", "false"); }
  });
  wrap.append(add, menu);
  return wrap;
}

// "Previous values": folded, each with "Return"
function previous(m) {
  const box = el("details", "sec-prev");
  box.append(el("summary", null, `${t("web.secrets.prev_title")} (${m.prev.length})`));
  for (const p of m.prev) {
    const when = ago(p.changed), who = whoName(p.by && p.by.who);
    const r = el("div", "sec-row");
    r.append(el("span", "ac-muted", p.by && p.by.source ? t("web.secrets.prev_row_from", { when, who, source: sourceText(p.by) })
      : t("web.secrets.prev_row", { when, who })));
    r.append(button(t("web.secrets.restore"), "", () => {
      confirmDlg(t("web.secrets.restore_title", { when }), t("web.secrets.restore_text"), t("web.secrets.restore"), async () => {
        const res = await post("/api/secrets/restore", { name: m.name, id: p.id });   // its error is the window's
        if (pinGone(res)) return;
        if (res.error) return say(res.error, true);
        said = t("web.secrets.restored");
        win.dirty = false;
        win.dlg.close();
        await load(true);
      }, "");   // not a removal: an ordinary button
    }));
    box.append(r);
  }
  return box;
}

function drawWindow() {
  const { dlg, m, isNew } = win;
  // set-page: the window lives in the top layer, outside the Settings page, and takes its look all the same (the
  // switches, the fields' fonts)
  const f = el("form", "set-page sec-dlg-form");
  f.method = "dialog";
  f.autocomplete = "off";
  const head = el("div", "sec-dlg-head");
  const title = el("h2", null, isNew ? t("web.secrets.add") : m.name);
  title.id = "sec-dlg-title";
  const close = el("button", "btn quiet small sec-dlg-close");
  close.type = "button";
  close.append(icon("close"));
  close.setAttribute("aria-label", t("web.secrets.close"));
  close.addEventListener("click", leave);
  head.append(icon("key"), title, close);
  const body = el("div", "sec-dlg-body");
  // who put it in and when it was used: the facts the row held when it unfolded
  const facts = el("dl", "sec-dlg-sub"), fact = (k, v) => { if (v) facts.append(el("dt", null, k), el("dd", null, v)); };
  if (!isNew) {
    fact(t("web.secrets.fact_added"), byText(m));
    fact(t("web.secrets.fact_used"), lastLine(m.last));
    body.append(facts);
  }
  let name = null;
  if (isNew) {
    name = el("input", "sec-dlg-name");
    name.maxLength = 40;
    name.spellcheck = false;
    name.addEventListener("input", touched);
    body.append(field(t("web.secrets.name"), name, t("web.secrets.name_hint")));
  }
  if (!info.values) body.append(noValues());
  body.append(el("div", "sec-fields"));
  if (info.fields && info.values) body.append(addMenu());   // a new field needs its value, which a remote way does not carry
  const where = el("div", "sec-dlg-sec");
  const sites = el("textarea");
  sites.rows = 2;
  sites.spellcheck = false;
  sites.value = (m.sites || []).join("\n");
  sites.setAttribute("aria-label", t("web.secrets.sites_label"));
  sites.placeholder = t("web.secrets.no_sites");   // empty: not for form fields
  sites.addEventListener("input", touched);
  const commands = el("input");
  commands.type = "checkbox";
  commands.checked = !!m.commands;
  commands.addEventListener("change", touched);
  const opt = el("label", "opt"), txt = el("span");
  txt.append(document.createTextNode(t("web.secrets.commands")), el("small", null, t("web.secrets.commands_hint")));
  opt.append(commands, txt);
  where.append(el("h3", null, t("web.secrets.where_head")), sites, el("small", "ac-muted", t("web.secrets.sites_hint")), opt);
  const note = el("input");
  note.maxLength = 200;
  note.value = m.note || "";
  note.addEventListener("input", touched);
  body.append(where, field(t("web.secrets.note"), note));
  if (!isNew && m.prev && m.prev.length) body.append(previous(m));
  const foot = el("div", "sec-dlg-foot");
  if (!isNew) foot.append(button(t("web.secrets.remove"), "danger", () => {
    confirmDlg(t("web.secrets.remove_title", { name: m.name }), t("web.secrets.remove_text"), t("web.secrets.remove"), async () => {
      const r = await post("/api/secrets/remove", { name: m.name });   // its error is the window's, not the list's
      if (pinGone(r)) return;
      if (r.error) return say(r.error, true);
      win.dirty = false;
      win.dlg.close();
      await load(true);
    });
  }));
  foot.append(el("span", "sec-dlg-gap"));
  const cancel = button(t("web.secrets.cancel"), "", leave);
  const save = el("button", "btn small primary", t("web.secrets.save"));
  save.type = "submit";
  foot.append(cancel, save);
  const line = el("p", "sec-dlg-line");
  line.hidden = true;
  f.append(head, body, line, foot);
  dlg.replaceChildren(f);
  redrawFields();
  say(win.line, win.bad);
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    save.disabled = true;
    try {
      await submit({ name, sites, commands, note });
    } finally {
      save.disabled = false;
    }
  });
}

// what the window sends: only what changed — values typed, labels, kinds, names, fields removed — over the version it
// showed (`rev`)
function changes(form) {
  const { m, isNew, rows } = win;
  const body = { name: isNew ? form.name.value.trim() : m.name, sites: form.sites.value.split(/\s+/).filter(Boolean),
                 commands: form.commands.checked, note: form.note.value.trim(), new: isNew };
  if (!isNew) body.rev = m.rev || "";
  const typed = (key) => rows.find((r) => r.key === key && r.main)?.typed || "";
  if (info.values && typed("password")) body.password = typed("password");
  if (info.values && typed("username").trim()) body.login = typed("username").trim();   // empty: a new one without, an old one as it is
  if (!info.fields) return body;
  const labels = {};
  for (const r of rows.filter((x) => x.main)) if (r.label !== (r.wasLabel || "")) labels[r.key] = r.label;
  const fields = [], remove = [], renamed = {};
  for (const r of rows.filter((x) => !x.main)) {
    if (r.removed) { if (r.was) remove.push(r.was); continue; }
    if (r.was && r.key !== r.was) renamed[r.was] = r.key;
    const one = { key: r.key };
    if (!r.was || r.label !== r.wasLabel) one.label = r.label || r.key;
    if (!r.was || r.kind !== r.wasKind) one.kind = r.kind;
    if (info.values && r.typed) one.value = r.kind === "text" ? r.typed.trim() : r.typed;
    if (Object.keys(one).length > 1) fields.push(one);
  }
  if (fields.length) body.fields = fields;
  if (remove.length) body.remove = remove;
  if (Object.keys(renamed).length) body.renamed = renamed;
  if (Object.keys(labels).length) body.labels = labels;
  return body;
}

async function submit(form) {
  const body = changes(form);
  const bad = (info.fields ? win.rows : []).find((r) => !r.main && !r.removed && (!KEY.test(r.key) || RESERVED.includes(r.key)
    || win.rows.filter((x) => !x.removed && x.key === r.key).length > 1));
  if (bad) {
    win.open.add(bad);
    redrawFields();
    return say(t("web.secrets.bad_key", { name: bad.key || "—" }), true);
  }
  // a field added here goes in with its value; a login is kept with the password — say so before the server does
  const empty = (info.fields ? win.rows : []).find((r) => !r.main && !r.removed && !r.was && !r.typed);
  if (empty) return say(t("web.secrets.field_needs_value", { name: empty.label || empty.key }), true);
  const has = (key) => win.rows.some((r) => r.key === key && r.main && (r.hasValue || r.typed));
  if (body.login && !has("password")) return say(t("web.secrets.login_needs_password"), true);
  const r = await post("/api/secrets/save", body);
  if (pinGone(r)) return;
  if (r.error) {
    if (r.data?.key === "cli.secrets.changed_meanwhile") await takeIn();
    return say(r.error, true);
  }
  for (const x of win.rows) x.typed = "";
  said = t("web.secrets.saved");
  win.dirty = false;
  win.dlg.close();
  await load(true);
}

// the secret changed while the window was open (a session added a field): the window takes in its new version — new
// fields appear, the rest stays as typed — and the next "Save" goes over it
async function takeIn() {
  const fresh = await fetchInfo();
  const m = fresh && fresh.items.find((x) => x.name === win.m.name);
  if (!m) return;
  info = fresh;
  win.m = m;
  const now = new Map((m.fields || []).map((f) => [f.key, f]));
  // a field removed or renamed elsewhere is gone from the window — unless it holds what was typed here, then it is a
  // new one; the rest take the version just read as what they were, the owner's changes stay on top
  win.rows = win.rows.filter((r) => r.main || !r.was || now.has(r.was) || r.typed);
  for (const r of win.rows) {
    const f = r.was && now.get(r.was);
    if (!f) { if (!r.main && r.was) r.was = ""; continue; }
    if (r.label === r.wasLabel) r.label = f.label || "";
    if (r.kind === r.wasKind) r.kind = f.kind;
    Object.assign(r, { hasValue: !!f.value, wasLabel: f.label || "", wasKind: f.kind });
  }
  for (const f of m.fields || []) {
    if (!win.rows.some((r) => r.was === f.key))
      win.rows.push({ key: f.key, was: f.key, label: f.label || "", kind: f.kind, hasValue: !!f.value, main: !!f.main,
                      wasLabel: f.label || "", wasKind: f.kind });
  }
  redrawFields();
}

// --- the tab ----------------------------------------------------------------------------------------------------------

function draw() {
  if (!root) return;
  if (!info) return void root.replaceChildren();
  const typing = root.contains(document.activeElement) && document.activeElement.matches(".sec-find input");
  const pinAt = root.contains(document.activeElement) ? document.activeElement.dataset.pin : "";   // a PIN field in focus
  const sec = el("section", "settings-sec ac secrets");
  // no PIN yet (spec d3609612, the owner's answer): the tab works and burns red, the form is in the band on top
  if (info.pin === "unset") {
    const text = el("div", "sec-pin-text");
    text.append(el("p", "sp-h", t("web.secrets.pin_set_text", { min: PIN_MIN, max: PIN_MAX })), pinForm("set"));
    sec.append(band(t("web.secrets.pin_set_title"), text));
  }
  if (info.pin === "locked" || info.pin === "broken") {
    sec.append(pinLocked());
    sec.append(agentsGroup());
    root.replaceChildren(sec);
    if (pinAt) root.querySelector(`[data-pin="${pinAt}"]`)?.focus();
    return;
  }
  const warn = { no_lib: "web.secrets.no_lib", lost: "web.secrets.lost", key_inside: "web.secrets.key_inside",
                 broken: "web.secrets.broken" }[info.state];
  if (!info.on) sec.append(el("p", "hint warn", t("web.secrets.off")));
  if (warn) {
    const p = el("div", "sec-more");
    p.append(el("p", "hint warn", t(warn)));
    if (info.state === "no_lib") p.append(button(t("web.secrets.install"), "primary", async (b) => {
      b.textContent = t("web.secrets.installing");
      const r = await act("install", {});
      if (!r.error) await load(true); else draw();
    }));
    if (info.state === "lost") p.append(button(t("web.secrets.start_over"), "", () => {
      confirmDlg(t("web.secrets.start_over"), t("web.secrets.start_over_text"), t("web.secrets.start_over"),
        async () => { const r = await act("start-over", {}); if (!r.error) await load(true); else draw(); });
    }));
    sec.append(p);
  }
  if (!info.values) sec.append(noValues());
  if (info.state === "ok" || info.state === "lost") {
    const top = el("div", "sec-tools");
    // the search and "Add a secret" in one line (a phone: the search over the button)
    if (info.items.length) {
      const find = el("label", "sec-find");
      const input = el("input");
      input.type = "search";
      input.value = query;
      input.placeholder = t("web.secrets.find");
      input.setAttribute("aria-label", t("web.secrets.find"));
      input.addEventListener("input", () => { query = input.value; filter(); });
      find.append(icon("search"), input);
      top.append(find);
    }
    if (info.state === "ok") {
      const add = button(t("web.secrets.add"), "primary", (b) => openWindow(null, true, b));
      add.classList.replace("small", "sec-add");   // 36 high, as the search beside it
      add.prepend(icon("plus"));
      add.setAttribute("aria-haspopup", "dialog");
      top.append(add);
    }
    if (info.pin === "open") {   // "Lock": this browser's PIN time ends now, here and in its other tabs
      const lock = iconed(button(t("web.secrets.pin_lock"), "sec-lock", async () => {
        await post("/api/secrets/pin", { op: "lock" });
        shut();
      }), "key");
      lock.classList.replace("small", "sec-add");   // 36 high, as the search and "Add" beside it
      top.append(lock);
    }
    if (top.children.length) sec.append(top);
    if (said) sec.append(el("p", "ac-note ac-muted sec-said", said));
    if (error) sec.append(el("p", "hint warn", error));
    if (info.items.length) {
      const list = el("div", "sec-list");
      list.append(...info.items.map(card), el("p", "sp-h sec-none", t("web.secrets.no_match")));
      sec.append(group(t("web.settings.tab.secrets"), [list], { count: info.items.length }));
    } else sec.append(group(t("web.settings.tab.secrets"), [spRow({ label: t("web.secrets.empty") })], { count: 0 }));
  }
  sec.append(agentsGroup());
  root.replaceChildren(sec);
  filter();
  if (typing) root.querySelector(".sec-find input")?.focus();
  if (pinAt) root.querySelector(`[data-pin="${pinAt}"]`)?.focus();
}

// for agents: the commands they use, the PIN (once the tab is open with it), and how the vault keeps the values (the
// long words are one row away)
function agentsGroup() {
  const intro = el("p", "ac-note sec-intro");
  intro.append(...withCode(t("web.secrets.intro")));
  const cmds = el("span", "sec-cmds");
  for (const c of ["hub secret list", "add", "fill", "exec"]) cmds.append(el("code", null, c));
  const rows = [spRow({ label: t("web.secrets.commands_row"), hint: t("web.secrets.commands_row_hint"), value: cmds })];
  if (info.pin === "open") {
    const change = button(t("web.secrets.pin_change"), "", () => {
      pinChange = !pinChange;
      pinSaid = "";
      pinDraft = { a: "", b: "", c: "" };
      draw();
      if (pinChange) root.querySelector('[data-pin="c"]')?.focus();
    });
    change.setAttribute("aria-expanded", String(pinChange));
    rows.push(spRow({ label: t("web.secrets.pin_row"), hint: t("web.secrets.pin_row_hint"), value: change }));
    if (pinChange) rows.push(pinForm("change"));
  }
  rows.push(foldRow(t("web.secrets.storage_row"), [intro, el("p", "ac-note", t("web.secrets.boundary")),
    el("p", "ac-note", t("web.secrets.pin_boundary"))], "secrets:storage"));
  return group(t("web.secrets.agents_head"), rows, { cls: "sec-agents" });
}

// --- the PIN (core/secretpin.py, spec d3609612) -----------------------------------------------------------------------

const PIN_MIN = 4, PIN_MAX = 12;

// a PIN field: digits only (the phone's number pad); "one-time-code", not "off" — browsers ignore "off" on a password
// field and would offer to save the PIN as this address's password (the page's own sign-in); what is typed lives in
// pinDraft across the tab's redraws
function pinInput(key, label) {
  const f = el("input", "inst-input sec-pin-in");
  f.type = "password";
  f.inputMode = "numeric";
  f.autocomplete = "one-time-code";
  f.maxLength = PIN_MAX;
  f.spellcheck = false;
  f.dataset.pin = key;
  f.placeholder = label;
  f.setAttribute("aria-label", label);
  f.value = pinDraft[key];
  f.addEventListener("input", () => {
    const digits = f.value.replace(/\D+/g, "");
    if (digits !== f.value) f.value = digits;
    pinDraft[key] = digits;
  });
  return f;
}

// the PIN's form: "set" — a new one twice (the band of a tab without one), "open" — the one set, "change" — the current
// one and a new one twice; Enter sends
function pinForm(kind) {
  const form = el("form", "sec-pin");
  form.noValidate = true;
  const fields = kind === "open" ? [["a", t("web.secrets.pin_field")]]
    : kind === "set" ? [["a", t("web.secrets.pin_field")], ["b", t("web.secrets.pin_again")]]
      : [["c", t("web.secrets.pin_current")], ["a", t("web.secrets.pin_new")], ["b", t("web.secrets.pin_again")]];
  const inputs = fields.map(([k, label]) => pinInput(k, label));
  const go = el("button", "btn small primary sec-pin-go",
    t({ open: "web.secrets.pin_open", set: "web.secrets.pin_set", change: "web.secrets.pin_change" }[kind]));
  go.type = "submit";
  const paused = kind !== "set" && info.pin_wait > 0;   // a pause after wrong tries: the fields wait for its end
  for (const x of [...inputs, go]) x.disabled = paused;
  const line = el("div", "sec-pin-row");
  line.append(...inputs, go);
  form.append(line);
  const text = paused ? t("web.secrets.pin_locked", { minutes: Math.max(1, Math.ceil(info.pin_wait / 60)) }) : pinSaid;
  if (text) {
    const p = el("p", "hint warn sec-pin-said", text);
    p.setAttribute("role", "alert");
    form.append(p);
  }
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (go.disabled) return;
    if (kind !== "open" && pinDraft.a !== pinDraft.b) {
      pinSaid = t("web.secrets.pin_differ");
      return draw();
    }
    go.disabled = true;
    const body = kind === "open" ? { op: "open", pin: pinDraft.a } : kind === "set" ? { op: "set", new: pinDraft.a }
      : { op: "change", pin: pinDraft.c, new: pinDraft.a };
    const r = await post("/api/secrets/pin", body);
    pinDraft = { a: "", b: "", c: "" };
    if (r.error) {
      pinSaid = r.error;
      if (pinGone(r)) return;
      return load(true);
    }
    pinSaid = "";
    pinChange = false;
    if (kind === "change") said = t("web.secrets.pin_changed");
    chan?.postMessage("open");   // the other tabs of this browser share its cookie: they are open too
    await load(true);
  });
  return form;
}

// the tab with the PIN set and this browser not opened (or the PIN file damaged): the form, and the way back
function pinLocked() {
  const box = el("div", "sec-pin-locked");
  if (info.pin === "broken") {
    box.append(withCommand(el("p", "hint warn"), "web.secrets.pin_broken"));
    return box;
  }
  const head = el("p", "sec-pin-head");
  head.append(icon("key"), el("span", null, t("web.secrets.pin_enter")));
  box.append(head, pinForm("open"), withCommand(el("p", "sp-h"), "web.secrets.pin_forgot"));
  return box;
}

// a catalog line that names the terminal command `<cmd> secret pin set`: the command as code
function withCommand(p, key) {
  const cmd = `${info.cmd || "hub"} secret pin set`, text = t(key, { cmd: info.cmd || "hub" }), at = text.indexOf(cmd);
  if (at < 0) p.textContent = text;
  else p.append(text.slice(0, at), el("code", null, cmd), text.slice(at + cmd.length));
  return p;
}
// the search hides the secrets whose name and note do not hold it
function filter() {
  const q = query.trim().toLocaleLowerCase();
  let shown = 0;
  for (const c of root?.querySelectorAll(".sec-card") || []) {
    const m = info.items.find((x) => x.name === c.dataset.name);
    c.hidden = !!q && !`${m?.name || ""} ${m?.note || ""}`.toLocaleLowerCase().includes(q);
    shown += !c.hidden;
  }
  const none = root?.querySelector(".sec-none");
  if (none) none.hidden = shown > 0;
}

export function secretsWarn() {
  if (!info) { load(); return 0; }   // asked at most once a minute; its answer redraws Settings (hub-secrets)
  // the vault's trouble, and a tab without a PIN (it burns red asking for one) or with a damaged PIN file
  return (["no_lib", "lost", "key_inside", "broken"].includes(info.state) ? 1 : 0) + (["unset", "broken"].includes(info.pin) ? 1 : 0);
}

export function secretsSection() {
  root = el("div", "secrets-wrap");
  load(true);
  return root;
}

// the tab is refreshed on every snapshot: ask again now and then, never while the window is open or a value is held
export function refreshSecrets() {
  if (!win && !held && !(root && root.contains(document.activeElement))) load();
}
