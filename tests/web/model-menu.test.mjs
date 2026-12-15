// The dock's real placeBuilt, modelControl, menu and request bodies. No browser, network or hub.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// The two themes have different line heights and padding. Node supplies no font
// metrics: use a 14px label and a 12px note with a second line for a long note.
const css = readFileSync(new URL("../../modules/web/static/css/base.css", import.meta.url), "utf8");
const clean = readFileSync(new URL("../../modules/web/static/clean/clean.css", import.meta.url), "utf8");
const rule = (sel, sheet = css) => sheet.split(sel + " {")[1]?.split("}")[0] || "";
const cleanRule = sel => rule("html.th-clean .menu " + sel, clean);
const padding = rule => 2 * Number(rule.match(/padding(?:-block)?: (\d+)px/)[1]);
const column = name => rule(".menu.has-sub > ." + name);
const limit = (name) => {
  const [, px, vh] = column(name).match(/max-height: min\((\d+)px, (\d+)vh\)/);
  return Math.min(+px, innerHeight * vh / 100);
};
const classic = { item: padding(rule(".menu-item")), two: padding(rule(".menu-item.two")),
  label: 14 * rule(".menu-item").match(/\)\/([\d.]+)/)[1], text: padding(rule(".menu-text")), line: 12 * 1.6, inset: 0 };
const cleanTheme = { item: padding(cleanRule(".menu-item")), two: padding(cleanRule(".menu-item")),
  label: +clean.match(/--c-lh: calc\((\d+)px/)[1], text: padding(cleanRule(".menu-text")),
  line: +clean.match(/--c-lh-s: calc\((\d+)px/)[1], inset: padding(rule("html.th-clean .menu", clean)) / 2 };
let theme = classic, inactive = false;
const noteLine = 12 * rule(".menu-note").match(/line-height: ([\d.]+)/)[1];
const sum = nodes => nodes.reduce((h, b) => h + height(b), 0);
function height(b) {
  if (b.has("menu-sep")) return 9;
  if (b.has("menu-text")) return theme.text + theme.line * (b.textContent.length > 40 ? 2 : 1);
  if (b.has("menu-levels")) return sum(b.children);
  const note = b.querySelector(".menu-note");
  return (b.has("two") ? theme.two : theme.item) + theme.label + (note ? noteLine * (note.textContent.length > 40 ? 2 : 1) : 0);
}

class Element extends EventTarget {
  children = []; dataset = {}; attrs = {}; style = {}; className = ""; offset = 0;
  classList = { add: (c) => this.className += " " + c, contains: (c) => this.has(c), toggle() {},
    *[Symbol.iterator]() { if (theme === cleanTheme) yield "th-clean"; } };
  has(c) { return this.className.split(" ").includes(c); }
  append(...nodes) { this.children.push(...nodes.filter(x => typeof x === "object")); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  setAttribute(k, v) { this.attrs[k] = v; }
  getAttribute(k) { return this.attrs[k]; }
  querySelector(sel) { return this.children.find(b => b.has(sel.slice(1))); }
  // placeBuilt compares the freshly built markup, before any focus, scrolling or inline sizing.
  get outerHTML() { return JSON.stringify([this.className, this.attrs, this.textContent, this.children.map(b => b.outerHTML)]); }
  get isConnected() { return [button(), menu(), list(), pane(), scroller(), ...models(), ...levels()].includes(this); }
  getClientRects() { return this.isConnected ? [{}] : []; }
  get scrollHeight() { return (this.has("menu-levels") ? 0 : 8) + sum(this.children); }
  get scrollTop() { return this.isConnected ? this.offset : 0; }
  set scrollTop(y) {
    const style = this.has("menu-levels") ? rule(".menu-sub > .menu-levels") : column(this.className);
    const scroll = y && style.includes("overflow: hidden auto");
    this.offset = scroll ? Math.max(0, Math.min(y, this.scrollHeight - this.getBoundingClientRect().height)) : 0;
  }
  getBoundingClientRect() {
    if (!this.isConnected) return { top: 0, height: 0 };
    const size = b => Math.min(limit(b.className), parseFloat(b.style.height) || b.scrollHeight);
    const h = Math.max(...menu().children.map(size)); // both columns stretch to the flex line
    const top = innerHeight - 48 - h - theme.inset;
    if (this.has("menu-levels")) {
      // The scrolling part of a vertical flexbox yields space to the siblings below.
      const style = rule(".menu.up .menu-sub");
      const flex = style.includes("display: flex") && style.includes("flex-direction: column")
        && rule(".menu.up .menu-sub > :not(.menu-levels)").includes("flex: none");
      const min = 15 * Number(rule(".menu-sub > .menu-levels").match(/min-height: ([\d.]+)em/)?.[1] || 0);
      const rest = h - 8 - sum(pane().children.filter(b => b !== this));
      return { top: top + 4, height: flex ? Math.max(min, Math.min(height(this), rest)) : height(this) };
    }
    return { top, height: h };
  }
  focus({ preventScroll } = {}) {
    if (document.activeElement === this || !this.isConnected) return;
    document.activeElement = this;
    if (!preventScroll && models().includes(this)) {
      const y = 4 + sum(models().slice(0, models().indexOf(this)));
      const bottom = y + height(this) - list().getBoundingClientRect().height;
      list().scrollTop = Math.max(bottom, Math.min(y, list().scrollTop));
    }
    // An inactive window can move activeElement without dispatching focus.
    if (!inactive) this.dispatchEvent(new Event("focus"));
  }
  click() { this.dispatchEvent(new Event("click")); }
}
const status = new Element(), todos = new Element();
const dock = { querySelector: sel => ({ ".slot-host.composer": { childNodes: [] }, ".status": status, ".todos": todos })[sel] };
const wrap = () => status.querySelector(".stat-mod");
const menu = () => wrap()?.querySelector(".menu"), button = () => wrap()?.querySelector(".menu-btn");
const list = () => menu()?.querySelector(".menu-list"), pane = () => menu()?.querySelector(".menu-sub");
const scroller = () => pane()?.querySelector(".menu-levels") || pane();
const models = () => list()?.children || [];
const levels = () => (pane() || menu())?.children.flatMap(b => b.has("menu-levels") ? b.children : b)
  .filter(b => b.has("menu-item")) || [];
const requests = [];
let coarse = false;
const messages = JSON.parse(readFileSync(new URL("../../i18n/en.json", import.meta.url), "utf8"));
Object.assign(globalThis, {
  innerWidth: 1200, innerHeight: 1000,
  matchMedia: query => ({ matches: innerWidth <= 640 || (coarse && query.includes("pointer: coarse")), addEventListener() {} }),
  BroadcastChannel: undefined, setTimeout() {}, setInterval() {}, requestAnimationFrame() {}, cancelAnimationFrame() {},
  CSS: { escape: s => s }, history: { state: {}, replaceState() {} }, location: { hash: "" },
  window: new EventTarget(), addEventListener() {}, getComputedStyle: () => ({ getPropertyValue: () => "" }),
  MutationObserver: class { observe() {} },
  document: Object.assign(new EventTarget(), {
    head: { appendChild: node => node },
    createElement: () => new Element(), documentElement: new Element(), getElementById() {}, getSelection() {},
    querySelector: sel => sel.endsWith("+ .menu.has-sub") ? (menu()?.has("has-sub") ? menu() : null)
      : sel.startsWith(".menu-btn") ? button() : null,
  }),
  fetch: async (path, opts = {}) => {
    if (opts.method === "POST") requests.push([path, JSON.parse(opts.body)]);
    return { ok: true, json: async () => path === "/i18n.json" ? { lang: "en", fallback: {}, messages } : {} };
  },
});
Object.defineProperty(globalThis, "localStorage", { value: { getItem() { return null; } } });
const { refreshTodosAndStatus } = await import("../../modules/web/static/js/dock.js");
const { S, onRender, renderPane } = await import("../../modules/web/static/js/state.js");
const redraw = () => refreshTodosAndStatus(dock, { name: "test", engine: "codex", model: "codex/b", effort: "low" });
onRender(redraw);
const tick = () => new Promise(resolve => setImmediate(resolve));
async function open(w, h, count = 5) {
  innerWidth = w; innerHeight = h; requests.length = 0;
  const ids = Array.from({ length: count }, (_, i) => "codex/" + String.fromCharCode(97 + i));
  const map = f => Object.fromEntries(ids.map((id, i) => [id, f(i)]));
  const all = ["none", "minimal", "low", "medium", "high", "xhigh", "max"];
  const efforts = map(i => all.slice(0, Math.max(5, 7 - i)));
  S.snap = { commands: { codex: true, models: [...ids, "default"], descriptions: map(() => "Model description"),
    model_efforts: { ...efforts, default: efforts[ids[0]] }, efforts: all,
    effort_notes: map(i => Object.fromEntries(efforts[ids[i]].map(e => [e, e === "max" || e === "high" ?
      "A longer level description that wraps to another line" : "Short description"]))) } };
  redraw(); button().click(); await tick();
}
const hover = i => models()[i].dispatchEvent(new Event("pointerenter"));
const top = () => menu().getBoundingClientRect().top + 4 - list().scrollTop;
const hit = y => {
  let edge = top();
  return models().findIndex(b => y >= edge && y < (edge += height(b)));
};
const focus = () => document.activeElement.querySelector(".menu-label")?.textContent;
async function key(key) {
  const current = document.activeElement;
  const target = key === "Escape" ? window : models().includes(current) ? list() : pane() || menu();
  const event = Object.assign(new Event("keydown", { cancelable: true }), { key });
  if (target !== menu() && target !== window) menu().dispatchEvent(event); // menu capture
  if (target.dispatchEvent(event) && key === "Enter") current.click(); // native button activation
  await tick();
}

function bothThemes(title, run) {
  for (const [name, look] of [["Classic", classic], ["Clean", cleanTheme]]) {
    test(name + ": " + title, async () => {
      theme = look;
      try { await run(); } finally { theme = classic; }
    });
  }
}

bothThemes("the pointer stays on the intended row through Default and back", async () => {
  for (const [w, h] of [[1200, 1000], [650, 540]]) {
    await open(w, h);
    try {
      const start = top();
      for (const i of [1, 0, 1, 0, 1, 2, 3, 4, 5, 4, 3, 2, 1, 0]) {
        const y = start + sum(models().slice(0, i)) + height(models()[i]) / 2;
        hover(hit(y));
        assert.equal(hit(y), i, `at y=${y}, first row moved from ${start} to ${top()}`);
        assert.equal(levels().length, [8, 7, 6, 6, 6, 8][i]); // including Default effort
        assert.equal(top(), start);
      }
      renderPane(); await tick();
      assert.equal(top(), start);
      assert.equal(levels().length, 8);
      assert.equal(models()[1].getAttribute("aria-checked"), "true");
      models()[hit(start + height(models()[0]) / 2)].click(); await tick();
      assert.deepEqual(requests, [["/api/session/model", { session: "test", model: "codex/a" }]]);
      assert.ok(!menu());
    } finally { if (menu()) await key("Escape"); }
  }
});

bothThemes("hovering without a focus event updates the head, levels and pick together", async () => {
  await open(1200, 1000);
  try {
    inactive = true;
    hover(0);
    assert.equal(scroller().querySelector(".menu-head").textContent, "Effort for A");
    assert.equal(levels()[6].querySelector(".menu-label").textContent, "max");
    renderPane(); await tick();
    assert.equal(focus(), "A");
    assert.deepEqual(requests, []);
    inactive = false;
    levels()[6].click(); await tick();
    assert.deepEqual(requests, [["/api/session/model", { session: "test", model: "codex/a", level: "max" }]]);
  } finally { inactive = false; if (menu()) await key("Escape"); }
});

bothThemes("Default effort and the restart note are in view before and after scrolling longer levels", async () => {
  for (const h of [1000, 320]) {
    await open(1200, h);
    try {
      const start = top();
      hover(0);
      const visible = () => {
        const nodes = pane().children, action = levels().at(-1);
        assert.equal(action.querySelector(".menu-label").textContent, "Default effort");
        assert.equal(nodes.at(-1).textContent, messages["web.dock.pair_note"]);
        const used = nodes.reduce((n, b) => n + (b === scroller() ? b.getBoundingClientRect().height : height(b)), 8);
        assert.ok(used <= pane().getBoundingClientRect().height + 0.01, "the note must fit below the levels");
        assert.ok(nodes.includes(action), "Default effort stays outside the scrolling levels");
        assert.equal(pane().scrollTop, 0);
        assert.equal(top(), start);
      };
      visible();
      scroller().scrollTop = 1000;
      assert.ok(scroller().scrollTop > 0);
      visible();
      levels().at(-1).click(); await tick();
      assert.deepEqual(requests, [["/api/session/model", { session: "test", model: "codex/a", level: "default" }]]);
    } finally { if (menu()) await key("Escape"); }
  }
});

bothThemes("Enter acts on the previewed model after a redraw, with no request on hover", async () => {
  await open(1200, 1000);
  try {
    hover(0);
    renderPane(); await tick();
    assert.deepEqual(requests, []);
    await key("Enter");
    assert.deepEqual(requests, [["/api/session/model", { session: "test", model: "codex/a" }]]);
  } finally { if (menu()) await key("Escape"); }
});

bothThemes("a snapshot keeps the preview, both scroll positions and the keyboard level", async () => {
  await open(760, 320, 14);
  try {
    hover(0);
    scroller().scrollTop = 90;
    const original = menu();
    renderPane(); await tick();
    assert.ok(menu() !== original);
    assert.equal(pane().getAttribute("aria-label"), "Effort for A");
    assert.equal(scroller().scrollTop, 90);
    hover(1);
    assert.equal(scroller().scrollTop, 0);
    list().scrollTop = 170;
    hover(5);
    await key("ArrowRight"); await key("End");
    scroller().scrollTop = 120;
    renderPane(); await tick();
    assert.equal(focus(), "Default effort");
    const kept = menu();
    renderPane(); await tick();
    assert.ok(menu() === kept);
    assert.equal(focus(), "Default effort");
    assert.equal(list().scrollTop, 170);
    assert.equal(scroller().scrollTop, 120);
    await key("ArrowLeft");
    assert.equal(focus(), "F");
    await key("Home"); await key("ArrowDown"); await key("ArrowUp");
    renderPane(); await tick();
    hover(2); // replacing or scrolling the rows under a stationary mouse emits pointerenter
    assert.equal(focus(), "A");
    await key("ArrowRight");
    assert.equal(focus(), "none");
    await key("ArrowDown"); await key("Enter");
    assert.deepEqual(requests, [["/api/session/model", { session: "test", model: "codex/a", level: "minimal" }]]);
  } finally { if (menu()) await key("Escape"); }
});

bothThemes("the checked level, real pointer movement after keys, Escape and an outside press", async () => {
  await open(1200, 900);
  try {
    await key("ArrowRight");
    assert.equal(focus(), "low");
    hover(0);
    assert.equal(pane().getAttribute("aria-label"), "Effort for B");
    models()[0].dispatchEvent(new Event("pointermove"));
    assert.equal(pane().getAttribute("aria-label"), "Effort for A");
  } finally { await key("Escape"); }
  assert.ok(!menu() && document.activeElement === button());
  button().click(); await tick();
  document.closest = () => null;
  document.dispatchEvent(new Event("pointerdown"));
  assert.ok(!menu());
  assert.deepEqual(requests, []);
});

test("a narrow screen or coarse pointer has Back and a tap can change just the effort", async () => {
  for (const width of [390, 900]) {
    coarse = width === 900;
    await open(width, 600);
    try {
      assert.ok(!pane());
      models()[0].click(); await tick();
      assert.ok(levels()[0].has("menu-back"));
      levels()[0].click(); await tick();
      assert.equal(focus(), "A");
      models()[1].click(); await tick();
      levels()[4].click(); await tick();
      assert.deepEqual(requests, [["/api/session/effort", { session: "test", level: "medium" }]]);
    } finally { coarse = false; if (menu()) await key("Escape"); }
  }
});

bothThemes("resizing caps the preview, its last level can still be clicked without scrolling the models", async () => {
  await open(1200, 1000);
  const start = top();
  hover(0);
  innerHeight = 320;
  assert.ok(top() > 0);
  scroller().scrollTop = 1000;
  assert.ok(scroller().scrollTop > 0);
  assert.equal(list().scrollTop, 0);
  const before = scroller().scrollTop;
  hover(1);
  assert.equal(scroller().scrollTop, 0);
  hover(0);
  scroller().scrollTop = before;
  innerHeight = 1000;
  assert.equal(top(), start);
  levels()[6].click(); await tick();
  assert.deepEqual(requests, [["/api/session/model", { session: "test", model: "codex/a", level: "max" }]]);
});
