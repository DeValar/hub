// The shell: the app's own screens (the list of hubs, errors, adding a hub) in the WebView that has the Capacitor bridge.
// The hub's page never runs here — it opens in HubView, a window without a bridge. What decides is in hubs.mjs, pair.mjs,
// screen.mjs, gesture.mjs, rows.mjs and texts.mjs (tested with node --test); this file only puts it on the screen.
//
// One screen, "Hubs", in the system's own look (iOS: large title and inset groups; Android: Material 3 lists): no hub
// yet — the groups "Add a hub" and "No hub yet?"; hubs — their group on top. Errors and messages are a card above the
// list. Pairing and removing ask as the system asks: Capacitor's Dialog plugin where the build has it, else a dialog
// drawn in the same look. Removing is a gesture: a swipe to the left (iOS), a long press (Android).
import { hubColors } from "./hubcolor.mjs";
import { addAddress, lastHub, load, remove, save, setLast, startHub, withPath, withPorts } from "./hubs.mjs";
import { cameraRefused, firstTime, forgetOldLinks, pairError, pairedHub, parseOpen, parsePair } from "./pair.mjs";
import { select } from "./gesture.mjs";
import { rowGestures } from "./rows.mjs";
import { frame, outside, platformOf, sections, storeOf, subOf } from "./screen.mjs";
import { icon } from "./icons.mjs";
import { base64Of, chooseCode, pictureOf } from "./qrpick.mjs";
import { dirOf, pickLang, t as tr } from "./texts.mjs";

const Cap = window.Capacitor;
const HubView = Cap?.Plugins?.HubView;
const HubPair = Cap?.Plugins?.HubPair;
const Scanner = Cap?.Plugins?.CapacitorBarcodeScanner;
const App = Cap?.Plugins?.App;
const Dialog = Cap?.Plugins?.Dialog;   // @capacitor/dialog, when a build adds it: the system's own alert
// the app starts on the list's skeleton (the launch screen, then the native layer over this page): it stays while the last hub
// opens by itself (its window has the same plates), this page's own screen takes it away — no hub, a link, a failure. An
// earlier build has no such call: it had no such layer
const shown = () => HubView?.launched?.().catch(() => {});
const PLATFORM = platformOf(Cap, navigator.userAgent);
let mac = false;   // an iPhone app on an Apple Silicon Mac: the shell's pairing takes a picture of the code, not the camera's
document.documentElement.classList.add(PLATFORM);
let catalog = {};
let lang = "en";
const t = (key, vars) => tr(catalog, lang, key, vars);

// what the screen shows besides the list itself
const ui = {
  note: null,      // the card above the list: {text, kind: "error" | "ok", action: {key, icon, href | run, id}}
  screen: "list",  // or "address"
  typed: "",       // the address typed, kept when it is refused
  addrError: "",   // why it was refused, under the field
  down: {},        // the hubs tried just now that did not answer: "Not responding" in their row
  selected: "",    // Android: the hub selected by a long press
  busy: false,     // a pairing on its way: a second tap does not pair twice
};

async function texts() {
  try {
    const all = await (await fetch("i18n.json")).json();
    lang = pickLang(Object.keys(all), navigator.languages);
    catalog = all;
  } catch {
    catalog = {};
  }
  document.documentElement.lang = lang;
  document.documentElement.dir = dirOf(lang);   // Arabic reads right to left: :dir(rtl) and padding-inline follow it
}

function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "onclick") e.addEventListener("click", v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids) if (k !== "" && k != null) e.append(k);
  return e;
}

const chevron = () => icon("chevron", "chev");

// the hub rows' tap, swipe (iOS) and long press (Android), in rows.mjs
const rows = rowGestures({ platform: PLATFORM, open: (hub) => open(hub), askRemove: (hub, li) => askRemove(hub, li),
  choose: (hub) => choose(hub), selecting: () => !!ui.selected });

// ---- layers over the list (the address form, the sheet, a dialog, Android's selection): each is a step of the
// history, so Android's back closes the top one (the WebView goes back before it leaves the app)
const layers = [];
let ownBacks = 0;   // history.back() of a layer closed by its own button: its popstate is not the person's back
function layer(close) {
  const entry = { close, gone: false };
  layers.push(entry);
  history.pushState({ layer: layers.length }, "");
  return () => {
    if (entry.gone) return;
    entry.gone = true;
    layers.splice(layers.indexOf(entry), 1);
    ownBacks++;
    history.back();
    close();
  };
}
addEventListener("popstate", () => {
  if (ownBacks > 0) { ownBacks--; return; }
  const entry = layers.pop();
  if (entry && !entry.gone) { entry.gone = true; entry.close(); }
});

// ---- the system's question: true — the person said yes
function ask({ title, text, yes, no, danger = false, yesId = "" }) {
  // the plugin's alert has no destructive button: iOS's red "Remove" is the drawn one (the same look, its yes in red);
  // Material's dialogs keep their text buttons in the accent colour, so Android takes the system's for both
  if (Dialog?.confirm && !(danger && PLATFORM === "ios")) {
    return Dialog.confirm({ title, message: text, okButtonTitle: yes, cancelButtonTitle: no })
      .then((r) => !!r?.value).catch(() => false);
  }
  return new Promise((resolve) => {
    let dismiss = () => {};
    const done = (v) => { dismiss(); resolve(v); };
    const d = el("dialog", { class: "alert", "aria-labelledby": "alert-title", tabindex: "-1" },
      el("div", { class: "alert-body" },
        el("h2", { class: "ask", id: "alert-title" }, title),
        text ? el("p", {}, text) : ""),
      el("div", { class: "alert-buttons" },
        el("button", { type: "button", class: "alert-no", onclick: () => done(false) }, no),
        el("button", { type: "button", class: danger ? "alert-yes danger" : "alert-yes", id: yesId || undefined,
          onclick: () => done(true) }, yes)));
    d.addEventListener("cancel", (e) => { e.preventDefault(); done(false); });
    document.body.append(d);
    dismiss = layer(() => leave(d));
    d.showModal();
    // the dialog itself takes the focus (a screen reader reads its title), no button looks pressed before a choice
    d.focus();
  });
}

// a dialog or a sheet goes out with its own short fade, then leaves the page
function leave(d) {
  d.classList.add("out");
  const gone = () => { if (d.open) d.close(); d.remove(); };
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return gone();
  setTimeout(gone, 160);
}

// ---- "Where is the code?": the pairing's steps, in the hub page's own words of this language
function where() {
  return [t("web.settings.tab.general"), t("web.settings.tab.main"), t("web.connect.title")].join(" → ");
}

function whereSheet() {
  let dismiss = () => {};
  const d = el("dialog", { class: "sheet", "aria-labelledby": "sheet-title", tabindex: "-1" },
    el("div", { class: "grabber", "aria-hidden": "true" }),
    el("h2", { id: "sheet-title" }, t("mobile.shell.where_title")),
    el("ol", { class: "steps" },
      el("li", {}, t("mobile.welcome.step1")),
      el("li", {}, t("mobile.shell.where_open", { where: where() })),
      el("li", {}, t("mobile.shell.where_pair", { pair: t("web.connect.pair") }))),
    // where to get a hub stays reachable with hubs on the list too (the stores' reviewers look for it); without hubs the
    // list itself shows it right under the sheet, so it is not said twice
    load(localStorage).length ? el("a", { class: "sheet-link", href: GET_HUB_URL }, icon("install"),
      el("span", { class: "rowtext" }, el("span", { class: "label" }, t("mobile.shell.no_hub")),
        el("span", { class: "sub" }, t("mobile.shell.no_hub_hint"))), chevron()) : "",
    el("button", { type: "button", class: "sheet-close", onclick: () => dismiss() }, t("mobile.shell.close")));
  d.addEventListener("cancel", (e) => { e.preventDefault(); dismiss(); });
  // a tap outside the sheet closes it; inside — on its padding too, where the target is the dialog as well — not, while it
  // still slides in as well
  d.addEventListener("click", (e) => { if (e.target === d && outside(frame(d), e.clientX, e.clientY)) dismiss(); });
  document.body.append(d);
  dismiss = layer(() => leave(d));
  d.showModal();
  d.focus();   // the sheet, not its link, takes the focus: nothing looks chosen when it comes up
}

// ---- the card above the list
function say(text, { kind = "error", action = null } = {}) {
  ui.note = text ? { text, kind, action } : null;
  // the address screen goes with its step of the history: else Android's first back would only take that step
  if (ui.screen === "address") leaveAddress();
  ui.screen = "list";
  render();
  scrollTo(0, 0);
}

function card(note) {
  const a = note.action;
  let act = "";
  if (a) {
    const label = el("span", { class: "label" }, t(a.key));
    const kids = PLATFORM === "android" ? [label] : [a.icon ? icon(a.icon) : "", label, chevron()];
    act = a.href
      ? el("a", { class: "card-action", id: a.id, href: a.href }, ...kids)
      : el("button", { type: "button", class: "card-action", id: a.id, onclick: a.run }, ...kids);
  }
  return el("section", { class: `card ${note.kind}`, role: note.kind === "error" ? "alert" : "status" },
    el("div", { class: "card-text" }, icon(note.kind === "ok" ? "ok" : "error", "mark"), el("p", { class: "note" }, note.text)),
    act);
}

// ---- the screen "Hubs"
function rowOf(r) {
  const kids = [r.icon ? icon(r.icon) : "", el("span", { class: "rowtext" }, el("span", { class: "label" }, t(r.key)),
    r.sub ? el("span", { class: "sub" }, t(r.sub)) : ""), PLATFORM === "android" ? "" : chevron()];
  if (r.kind === "privacy") return el("li", {}, el("a", { class: "face", href: PRIVACY_URL }, ...kids));
  if (r.kind === "nohub") return el("li", {}, el("a", { class: "face two", href: GET_HUB_URL }, ...kids));
  const run = { scan, address: addressScreen, where: whereSheet }[r.kind];
  return el("li", {}, el("button", { type: "button", class: "face", id: r.kind === "scan" ? "scan" : undefined, onclick: run }, ...kids));
}

function hubRow(r, hub, color) {
  const selected = ui.selected === r.id;
  const sub = r.sub ? el("span", { class: r.sub.down ? "path down" : "path" }, r.sub.down ? icon("error") : "", t(r.sub.key)) : "";
  const face = el("button", { type: "button", class: "face hubrow", "aria-current": r.current ? "true" : undefined,
    "aria-pressed": PLATFORM === "android" && ui.selected ? String(selected) : undefined },
    selected ? el("span", { class: "picked" }, icon("check")) : el("span", { class: "hubicon", style: `--hc: ${color}`, "aria-hidden": "true" }),
    el("span", { class: "hubbox" }, el("span", { class: "hub" }, r.name), sub),
    r.current && !selected ? icon("check", "tick") : PLATFORM === "android" ? "" : chevron());
  if (r.current) face.setAttribute("aria-label", `${r.name}, ${t("mobile.shell.current")}`);
  const li = el("li", { class: selected ? "hubline selected" : "hubline", "data-id": r.id });
  if (PLATFORM === "ios") {
    // the red button behind the row: the swipe shows it; Tab reaches it too, and then the row opens by itself
    const out = el("button", { type: "button", class: "swipe-remove", "aria-label": t("mobile.shell.remove", { name: r.name }),
      onclick: () => askRemove(hub, li) }, t("mobile.shell.remove_yes"));
    out.addEventListener("focus", () => rows.openRow(li));
    out.addEventListener("blur", () => setTimeout(() => { if (!li.contains(document.activeElement)) rows.closeRow(li); }, 0));
    li.append(out);
  }
  rows.wire(li, face, hub);
  li.append(face);
  return li;
}

function list() {
  const hubs = load(localStorage);
  const current = lastHub(localStorage);
  const colors = hubColors(localStorage, hubs.map((h) => h.id));
  const groups = sections({ hubs, current, down: ui.down, scanner: !!Scanner && !mac, platform: PLATFORM });
  const top = ui.selected && PLATFORM === "android"
    ? el("header", { class: "top picking" },
      el("button", { type: "button", class: "icon-btn", "aria-label": t("mobile.shell.close"), onclick: () => endSelect() }, icon("close")),
      el("h1", { class: "picked-count" }, t("mobile.shell.selected", { n: 1 })),
      el("button", { type: "button", class: "icon-btn", id: "remove-picked",
        "aria-label": t("mobile.shell.remove", { name: hubs.find((h) => h.id === ui.selected)?.name || ui.selected }),
        onclick: () => { const h = hubs.find((x) => x.id === ui.selected); if (h) askRemove(h); } }, icon("trash")))
    : el("header", { class: "top" }, el("h1", {}, t("mobile.shell.title")));
  return [top, ui.note ? card(ui.note) : "", ...groups.map((g) => el("section", { class: `group ${g.id}` },
    g.title ? el("h2", { class: "group-title" }, t(g.title)) : "",
    mac && g.id === "add" ? codeZone() : "",
    el("ul", { class: "rows" }, ...g.rows.map((r) => (r.kind === "hub" ? hubRow(r, hubs.find((h) => h.id === r.id), colors[r.id]) : rowOf(r)))),
    groupFoot(g)))];
}

// under a group: its gray note, its "Where is the code?" link (iOS), or the link at the end of the note
function groupFoot(g) {
  const link = g.footer ? el("button", { type: "button", class: "where-link", onclick: whereSheet }, t(g.footer)) : "";
  if (g.note && g.footer) return el("p", { class: "group-note" }, t(g.note), " ", link);
  if (g.note) return el("p", { class: "group-note" }, t(g.note));
  return link;
}

// ---- a Mac (no camera for the pairing scanner): a zone for a picture of the hub's code — pasted (⌘V, or the button),
// dropped on it, or chosen as a file — at the top of "Add a hub"
function codeZone() {
  const pick = el("input", { type: "file", accept: "image/*", id: "drop-file", hidden: "" });
  pick.addEventListener("change", () => {
    const f = pictureOf(pick.files);
    pick.value = "";
    if (f) fromFile(f); else say(t("mobile.pair.err_image"));
  });
  return el("div", { class: "drop", id: "drop", tabindex: "0", role: "group", "aria-label": t("mobile.pair.drop_title") },
    icon("qr"),
    el("strong", {}, t("mobile.pair.drop_title")),
    el("span", { class: "hint" }, t("mobile.pair.drop_hint")),
    el("div", { class: "drop-buttons" },
      // a click is never quiet: the button pressed with nothing to read says so (the click's event is not `quiet`)
      el("button", { type: "button", class: "drop-button", id: "drop-paste", onclick: () => fromClipboard() }, t("mobile.pair.paste")),
      el("button", { type: "button", class: "drop-button", id: "drop-choose", onclick: () => pick.click() }, t("mobile.pair.choose"))),
    pick);
}

// the codes of a picture go where the scanner's string goes: the same checks, the same words for what is not the hub's
// quiet: the person pasted something that may well be text — nothing to read on the clipboard is then no refusal (a
// picture that was read and holds no code still is)
async function fromPicture(read, quiet = false) {
  let codes = [];
  try {
    codes = (await read())?.codes || [];
  } catch (e) {
    return quiet && e?.code === "no_picture" ? undefined : say(t("mobile.pair.err_image"));
  }
  const code = chooseCode(codes);
  if (code === undefined) return say(t("mobile.pair.err_image"));
  link(code, "picture");
}

function fromFile(file) {
  return fromPicture(() => new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onerror = () => reject(r.error);
    r.onload = () => {
      const image = base64Of(r.result);
      image ? resolve(HubPair.decode({ image })) : reject(new Error("not a picture"));
    };
    r.readAsDataURL(file);
  }));
}

function fromClipboard(quiet = false) {
  return fromPicture(() => HubPair.paste(), quiet);
}

// the keys and the pointer, on the whole window (a drop on a page that does not take it would leave the shell for the
// file): ⌘V with a picture on the clipboard, a picture dropped anywhere while the zone is on the screen
function macInput() {
  const zone = () => (document.querySelector("dialog[open]") ? null : document.getElementById("drop"));   // a dialog on top: not now
  const field = (e) => e.target?.closest?.("input:not([type=file]), textarea");   // the address field takes its own text
  const hasFiles = (e) => Array.from(e.dataTransfer?.types || []).includes("Files");
  // ⌘V on the zone, which is no editable field: the web view may well send no paste event then (an iPhone's web view
  // pastes only into what is editable) — when none follows the keys soon, the clipboard is asked natively all the same.
  // The key by its place, not its letter (a layout of other letters gives its own); a paste event coming after the keys were already
  // answered is the same ⌘V and reads nothing a second time
  let keys = null;
  let answered = 0;
  document.addEventListener("keydown", (e) => {
    if (!zone() || field(e) || !e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.code !== "KeyV" && e.key?.toLowerCase() !== "v") return;
    clearTimeout(keys);
    keys = setTimeout(() => { keys = null; answered = Date.now(); fromClipboard(true); }, 150);
  });
  document.addEventListener("paste", (e) => {
    clearTimeout(keys);
    keys = null;
    if (!zone() || field(e)) return;
    if (Date.now() - answered < 2000) {
      answered = 0;
      return e.preventDefault();
    }
    const f = pictureOf(e.clipboardData?.files);
    if (f) {
      e.preventDefault();
      return fromFile(f);
    }
    // no picture the page can see: the system's own clipboard may hold one (a screenshot, a copied image that shows
    // the page only its address), asked natively; nothing to read there is no refusal — the paste stays the page's
    fromClipboard(true);
  });
  // a file or a link dropped anywhere would take the window away to it (no way back): such a drag is taken, only a file
  // is read; in the address field a link or a text is the field's own, a file is refused there too
  const external = (e) => ["Files", "text/uri-list"].some((x) => Array.from(e.dataTransfer?.types || []).includes(x));
  document.addEventListener("dragover", (e) => {
    if (!external(e) || (field(e) && !hasFiles(e))) return;
    e.preventDefault();
    if (hasFiles(e) && !field(e)) zone()?.classList.add("over");
  });
  document.addEventListener("dragleave", (e) => {
    if (!e.relatedTarget) document.getElementById("drop")?.classList.remove("over");
  });
  document.addEventListener("drop", (e) => {
    document.getElementById("drop")?.classList.remove("over");
    if (!external(e) || (field(e) && !hasFiles(e))) return;
    e.preventDefault();
    if (!zone() || field(e) || !hasFiles(e)) return;
    const f = pictureOf(e.dataTransfer?.files);
    if (f) fromFile(f); else say(t("mobile.pair.err_image"));
  });
}

// ---- adding by address: its own screen, "Add" in the bar
let leaveAddress = () => {};
function addressScreen() {
  ui.screen = "address";
  ui.typed = "";
  ui.addrError = "";
  leaveAddress = layer(() => { ui.screen = "list"; render(); });
  render();
  document.getElementById("addr")?.focus();
}

function addressForm() {
  const bad = !!ui.addrError;
  return [
    el("header", { class: "nav" },
      el("button", { type: "button", class: "back", "aria-label": t("mobile.shell.title"), onclick: () => leaveAddress() },
        icon("chevron", "chev back-chev"), el("span", { class: "back-label" }, t("mobile.shell.title"))),
      el("h1", { class: "nav-title" }, t("mobile.shell.address_screen")),
      el("button", { type: "submit", form: "local", class: "nav-add", id: "add-go" }, t("mobile.shell.add"))),
    el("form", { class: bad ? "local bad" : "local", id: "local", novalidate: true },
      el("label", { for: "addr", class: "group-title" }, t("mobile.shell.address_label")),
      el("div", { class: "field" },
        // text with the URL keyboard, not type=url: the WebView's own check would refuse a host without a scheme
        // ("hub.example.test"), which addressOrigin takes as https, and say so in the system's words
        el("input", { id: "addr", type: "text", inputmode: "url", autocomplete: "off", autocapitalize: "none", spellcheck: "false",
          enterkeyhint: "go", placeholder: "https://hub.example.test", "aria-invalid": bad ? "true" : undefined,
          "aria-describedby": bad ? "addr-err addr-hint" : "addr-hint" }),
        bad && PLATFORM === "android" ? icon("error", "field-mark") : ""),
      bad ? el("p", { class: "field-error", id: "addr-err", role: "alert" }, PLATFORM === "ios" ? icon("error") : "", ui.addrError) : "",
      el("p", { class: "hint", id: "addr-hint" }, t("mobile.shell.address_warning"))),
  ];
}

function submitAddress(e) {
  e.preventDefault();
  const typed = document.getElementById("addr").value;
  const r = addAddress(load(localStorage), typed);
  if (r.error) {
    // the reason under the field, the form left open with what was typed
    ui.typed = typed;
    ui.addrError = r.error === "exists" ? t("mobile.shell.err_exists") : t("mobile.shell.address_err");
    render();
    const f = document.getElementById("addr");
    f.value = typed;
    f.focus();
    return;
  }
  save(localStorage, r.hubs);
  ui.note = null;
  leaveAddress();
  open(r.hubs.at(-1));   // added — its window at once, as after a pairing
}

// the stores ask for the policy inside the app too: the same page the listings name (mobile/store/privacy.md)
export const PRIVACY_URL = "https://icons8.github.io/hub/privacy/";
const GET_HUB_URL = "https://github.com/icons8/hub#readme";

function render() {
  const app = document.getElementById("app");
  app.dataset.screen = ui.screen;
  rows.forget();   // the rows are drawn anew: the open one is gone with the old
  app.replaceChildren(...(ui.screen === "address" ? addressForm() : list()));
  if (ui.screen === "address") {
    document.getElementById("local").addEventListener("submit", submitAddress);
    document.getElementById("addr").value = ui.typed;
  } else if (mac && !document.querySelector("dialog[open]")) {
    document.getElementById("drop")?.focus({ preventScroll: true });   // ⌘V lands in the window at once
  }
}

let endSelectLayer = () => {};
function choose(hub) {
  const was = ui.selected;
  ui.selected = select(ui.selected, hub.id);
  if (!was && ui.selected) endSelectLayer = layer(() => { ui.selected = ""; render(); });
  if (was && !ui.selected) return endSelect();
  render();
  document.getElementById("remove-picked")?.focus();
}
function endSelect() {
  endSelectLayer();
  endSelectLayer = () => {};
  ui.selected = "";
  render();
}

// ---- removing asks first: pairing again needs the computer and a new code
async function askRemove(hub, li) {
  const name = hub.name || hub.id;
  const yes = await ask({ title: t("mobile.shell.remove_title", { name }), text: t("mobile.shell.remove_text"),
    yes: t("mobile.shell.remove_yes"), no: t("mobile.pair.no"), danger: true, yesId: "remove-yes" });
  if (!yes) return li ? rows.closeRow(li) : undefined;
  if (ui.selected) { endSelectLayer(); endSelectLayer = () => {}; ui.selected = ""; }
  forget(hub);
}

// a hub is forgotten here: its keys and cookies go too (the hub's own "Unpair" is on its page)
async function forget(hub) {
  await drop(hub);
  if (hub.channel && HubPair) await HubPair.forget({ r: hub.id }).catch(() => {});
  save(localStorage, remove(load(localStorage), hub.id));
  delete ui.down[hub.id];
  rows.forget();
  render();
}

// the hub's window ends and its WebView store goes (cookies, storage with the page's kept first screen, cache): before
// its keys, so that nothing of it is left on the phone
const drop = (hub) => HubView?.drop?.({ id: hub.id, ports: hub.ports || undefined }).catch(() => {});

async function open(hub, to = "") {
  if (!HubView) return say(t("mobile.shell.err_no_window"));
  try {
    // the hubs of this phone go with it: the strip's list in the window offers them (the current one marked)
    const all = load(localStorage), colors = hubColors(localStorage, all.map((h) => h.id));
    const hubs = all.map((h) => ({ id: h.id, name: h.name || h.id, color: colors[h.id] }));
    const r = hub.address
      ? await HubView.open({ id: hub.id, name: hub.name || "", address: hub.address, hubs })
      : hub.channel
      ? await HubView.open({ id: hub.id, name: hub.name || "", channel: hub.channel, ports: hub.ports || undefined,
        to: to || undefined, hubs })
      : await HubView.open({ id: hub.id, name: hub.name || "", web: hub.web, files: hub.files || undefined, hubs });
    if (r?.ports) save(localStorage, withPorts(load(localStorage), hub.id, r.ports));   // the same origins next time: the cache stays
    delete ui.down[hub.id];
    // opened: the next start opens this one, the list marks it as the current one (a hub that failed to open is not)
    try {
      setLast(localStorage, hub.id);
    } catch { /* storage refused: the page is open all the same */ }
  } catch (e) {
    shown();   // the list under the skeleton, with what went wrong (the window's own failures are on its screen)
    const code = e?.code || "";
    if (code === "hub_old") return say(t("mobile.shell.err_hub_old"));
    // Android's WebView without profiles, two hubs or more: one store for all of them — not opened (the audit, 08.12)
    if (code === "webview_old") {
      return say(t("mobile.shell.err_webview_old"), { action: { key: "mobile.shell.update_webview", icon: "update", id: "update-webview",
        href: "https://play.google.com/store/apps/details?id=com.google.android.webview" } });
    }
    // the channel's own failures and an unpairing are said by their events ("failed", "revoked") or the window's
    // loading screen; "closed" — the person left the window before its page came
    if (["key_changed", "offline", "unreachable", "tls", "channel", "revoked", "closed"].includes(code)) return;
    say(t("mobile.shell.err_open", { why: String(e?.message || e) }));
  }
}

async function scan() {
  try {
    const r = await Scanner.scanBarcode({ hint: 0, scanInstructions: " ", scanButton: false, scanText: " ",
      cameraDirection: 1, scanOrientation: 3 });
    if (r?.ScanResult) link(r.ScanResult, "scan");
  } catch (e) {
    // closed without a code: the list as it was; the camera refused: the reason in words and the way to the phone's
    // settings (the system asks only once — after "Don't allow" the person must go there)
    if (!cameraRefused(e)) return render();
    say(t("mobile.pair.err_camera"), HubPair?.openSettings ? { action: { key: "mobile.pair.open_settings", icon: "settings",
      id: "camera-settings", run: () => HubPair.openSettings().catch(() => {}) } } : {});
  }
}

// a link from the scanner ("scan"), the camera app or another app ("os"): pairing asks first, open only navigates
function link(url, from) {
  const open1 = parseOpen(url);
  const hub = open1 && load(localStorage).find((h) => h.id === open1.hub);
  // a hub it opens comes in its window over the launch's skeleton (open() takes it away if that fails); anything else is
  // this page's own screen: the skeleton goes
  if (hub) return open(hub, open1.to);
  shown();
  if (open1) return say(t("mobile.pair.unknown_hub"));
  const p = parsePair(url);
  if (p.error === "version") return say(t("mobile.pair.err_version"), { action: { ...storeOf(PLATFORM), icon: "update", id: "open-store" } });
  if (p.error) return say(t("mobile.pair.err_link"));
  // a pairing link of the app's own scheme handed over by the system: any app may claim the scheme, so its code may
  // have been seen elsewhere — only the https link (Universal Links, App Links) or the app's own scanner pair. A picture
  // (a Mac's pasted or dropped screenshot) may come from anywhere: it is no scanner's live view, so the old scheme does
  // not pair from it either, and there is no scan button to point at
  if (p.legacy && from !== "scan") return say(t(from === "picture" ? "mobile.pair.err_link" : "mobile.pair.err_scheme"));
  confirmPair(p);
}

// "Pair with <name>?" as the system asks: a link never pairs by itself (spec §7-6)
async function confirmPair(p) {
  if (ui.busy) return;
  if (ui.screen === "address") leaveAddress();
  const yes = await ask({ title: t("mobile.pair.ask", { name: p.n }), text: t("mobile.pair.via", { host: p.s }),
    yes: t("mobile.pair.yes"), no: t("mobile.pair.no"), yesId: "pair-yes" });
  if (yes) doPair(p);
}

async function doPair(p) {
  if (ui.busy) return;
  ui.busy = true;
  try {
    const answer = await HubPair.pair(p);
    const hub = pairedHub(p, answer);
    save(localStorage, [...remove(load(localStorage), hub.id), hub]);
    say(t("mobile.pair.done", { name: hub.name }), { kind: "ok" });   // under the window: the list, back from it, says so
    open(hub);   // paired — its window at once (spec §4: the last step is the hub's window)
  } catch (e) {
    say(t(pairError(e?.code)));
  } finally {
    ui.busy = false;
  }
}

// why the channel could not bring the page, in words (spec §5.1)
function failure(reason) {
  if (reason === "key_changed") return t("mobile.shell.err_key_changed");
  if (reason === "offline") return t("mobile.shell.err_offline");
  if (reason === "unreachable") return t("mobile.shell.err_unreachable");
  return t("mobile.shell.err_channel");
}

await texts();
// an older build of the app has no such method: a phone
mac = await HubPair?.environment?.().then((r) => r?.mac === true).catch(() => false) || false;
document.documentElement.classList.toggle("on-mac", mac);
if (mac) macInput();
// the phone's language changed while the app lives: the words and their direction follow it
addEventListener("languagechange", async () => {
  await texts();
  render();
});
// the window closed; its strip's list may have asked for another hub ("switch:<id>") or for a new one ("add")
HubView?.addListener("closed", (e) => {
  const why = String(e?.why || "");
  const next = why.startsWith("switch:") && load(localStorage).find((h) => h.id === why.slice(7));
  if (next) return open(next);
  render();
  if (why === "add" && Scanner && !mac) scan();
});
// the window's way to its hub changed (directly at home, through the server): the list says it under the hub's name
HubView?.addListener("path", (e) => {
  const hubs = withPath(load(localStorage), e.id, e);
  save(localStorage, hubs);
  // the line of that hub in the list now, without drawing the list anew (a note, an open row stay)
  const hub = hubs.find((h) => h.id === e.id);
  const box = [...document.querySelectorAll(".hubline")].find((li) => li.dataset.id === e.id)?.querySelector(".hubbox");
  if (!hub || !box) return;
  box.querySelector(".path")?.remove();
  const sub = subOf(hub, ui.down);
  if (sub) box.append(el("span", { class: sub.down ? "path down" : "path" }, sub.down ? icon("error") : "", t(sub.key)));
});
// a window's failure ends that hub's window only (another hub's, shown or kept hidden, stays as it is)
HubView?.addListener("failed", async (e) => {
  await HubView.close({ id: e.id, drop: true });
  // the window's proxy lost a port in the background (iOS), or its page's process was taken: the window stopped; the
  // hub opens anew — a new proxy and a new launch secret (the audit, 08.12)
  const hub = e.reason === "lost" && load(localStorage).find((h) => h.id === e.id);
  if (hub) return open(hub);
  if (e.reason === "unreachable" && e.id) ui.down[e.id] = true;   // which one did not answer: its row says so
  say(failure(e.reason));
});
HubView?.addListener("revoked", async (e) => {
  const hubs = load(localStorage);
  const gone = hubs.find((h) => h.id === e.id);
  if (!gone) return;   // said already (the window's requests may each meet it)
  save(localStorage, remove(hubs, e.id));
  await drop(gone);
  await HubPair?.forget({ r: e.id }).catch(() => {});
  say(t("mobile.shell.revoked", { name: gone.name || e.id }));
});
// a new intent is always acted on (a second tap on the same push opens it again) and remembered, so that only the
// launch intent a cold start replays is skipped
let fresh = false;   // a new intent came while starting: it is the one the person just gave, the launch one is older
App?.addListener("appUrlOpen", (e) => { fresh = true; firstTime(localStorage, e.url).catch(() => {}); link(e.url, "os"); });
await forgetOldLinks(localStorage).catch(() => {});   // before the launch link is looked at: it may be among them
render();
const launched = await App?.getLaunchUrl?.().catch(() => null);
if (launched?.url && await firstTime(localStorage, launched.url).catch(() => true) && !fresh) link(launched.url, "os");
// nothing asked (no link, no push's tap; a launch link replayed again is not asked): the hub opened last (the only one
// paired, when none was) opens by itself, the list is one step back from it
else if (!fresh) {
  const first = startHub(load(localStorage), lastHub(localStorage));
  if (first) open(first);
  else shown();
}
