// "Chat avatars" of the session list (Settings -> Look): on by default, two sizes by level (not by type), directions are the
// same size as specialists. A row shows a character (clean/faces.js): of its icon, else of whoever raised it, else one by the
// name; an emoji with no character of its own is not drawn (the session wears what it would without an icon); the Hub without an icon and the "Hub"/"Core" bylines show the hub's
// icon; a direction is a compass tile.
// Browserless: the rules of clean.css are read as text, and clean.js runs on stub nodes for rowFaces and the bylines.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const DIR = path.join(import.meta.dirname, "..", "..", "modules", "web", "static", "clean");
const CLEAN = pathToFileURL(path.join(DIR, "clean.js")).href;
const css = fs.readFileSync(path.join(DIR, "clean.css"), "utf8"), js = fs.readFileSync(path.join(DIR, "clean.js"), "utf8");
const block = css.slice(css.indexOf('"Chat avatars"'));
const rules = block.split("\n").filter((l) => /^html\./.test(l));

test("the setting is on by default and behind the theme class", () => {
  assert.ok(css.indexOf('"Chat avatars"') > 0, "the section of the setting is in clean.css");
  assert.ok(rules.length > 10);
  assert.match(js, /key: "avatars", on: true/);
  for (const l of rules) assert.match(l, /^html\.th-clean\./, "a rule outside the theme class: " + l);
});

test("avatar sizes: two per level, 16/12 in the compact list, 32/24 in the detailed one", () => {
  const sizes = (re) => rules.filter((l) => re.test(l)).map((l) => /--av:\s*(\d+)px/.exec(l)?.[1]).filter(Boolean);
  assert.deepEqual(sizes(/^html\.th-clean\.th-clean-av #list (\.forks )?\.srow\[data-clean-k\] \{/), ["16", "12"]);
  assert.deepEqual(sizes(/th-clean-detail\.th-clean-av #list (\.forks )?\.srow\[data-clean-k\] \{/), ["32", "24"]);
});

test("a direction takes the size of the level, not a size of its own", () => {
  assert.ok(!rules.some((l) => /data-clean-k="dir"\][^{]*\{[^}]*--av:/.test(l)));
});

test("the core's avatar node is a transparent click area over the picture for the icon picker (over a direction's compass and its executors' too)", () => {
  assert.match(block, /\.srow\[data-clean-k\] \.nm > \.avatar \{ display: block; z-index: 1; background: none !important; cursor: pointer;\s*font-size: calc\(var\(--av\) \* 0\.7\);/);
  assert.ok(rules.some((l) => /\.srow:is\(\[style\*="--clean-face"\], \[data-clean-face\]\) \.nm > \.avatar \{ font-size: 0; color: transparent;/.test(l)), "over a character the emoji is not seen");
  assert.ok(!rules.some((l) => /data-clean-k="dir"\] \.nm > \.avatar \{ display: none/.test(l)), "a direction's icon is a button too");
  assert.ok(!rules.some((l) => /\[data-clean-tile\] \.nm > \.avatar \{ display: none/.test(l)), "so is the tile of whoever it raised");
  assert.ok(rules.some((l) => /\[data-clean-tile\] \.nm > \.avatar \{ font-size: 0; color: transparent;/.test(l)), "over the compass the emoji is not seen");
  // the frame and the emoji share one box, placed from the line start
  assert.match(block, /\.srow\[data-clean-k\] > \.txt::before, html\.th-clean\.th-clean-av #list \.srow\[data-clean-k\] \.nm > \.avatar \{\s*[^}]*inset-inline-start: var\(--av-left\)/);
  assert.match(block, /\.srow\[data-clean-k\] > \.txt \{[^}]*padding-inline-start: calc\(var\(--av\) \+ var\(--av-gap\) \+ var\(--av-left\)\)/);
});

test("the frame shows the row's character, --clean-face", () => {
  assert.match(block, /\.srow\[data-clean-k\] > \.txt::before \{ background: var\(--clean-face, var\(--c-fill\)\) center \/ cover;/);
});

test("the Hub is a first-level row: the size of a specialist, the same ring, the hub's icon when it has none of its own", () => {
  assert.ok(!rules.some((l) => /data-clean-k="hub"\][^{]*\{[^}]*--av:/.test(l)));
  assert.match(js, /hubRow \? "hub"/);
  // the ring is drawn by the picture rule that every typed row shares (.txt::before)
  assert.match(block, /\.srow\[data-clean-k\] > \.txt::before \{[^}]*box-shadow: inset 0 0 0 1px/);
  // without an icon of its own the Hub shows the hub's icon, not an empty tile; the emoji node under it is not seen
  assert.ok(rules.some((l) => /\.srow\[data-clean-face\] > \.txt::before \{ background-image: url\("\/static\/clean\/a\/hub\.png"\); \}/.test(l)));
  assert.ok(rules.some((l) => /\.srow:is\(\[style\*="--clean-face"\], \[data-clean-face\]\) \.nm > \.avatar \{ font-size: 0; color: transparent; \}/.test(l)));
  assert.match(js, /put\(r, "cleanFace", hubRow && !s\.icon && !u && !glyph \? "1" : ""\)/);   // the hub's icon only when there is no head of its own to draw
});

test("the characters are png files of the theme (an older page server serves png, not jpg), every one of them is there", async () => {
  const { FACES, PICTURES, DIR: WEB, bare } = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  assert.equal(WEB, "/static/clean/a/");
  const all = fs.readdirSync(path.join(DIR, "a")).sort();
  const files = all.filter((f) => PICTURES.includes(WEB + f));
  assert.deepEqual(all, [...files, "hub.png"].sort(), "besides the 24 heads only the Hub's own head, not one of PICTURES");
  assert.equal(files.length, 24);
  assert.ok(files.every((f) => f.endsWith(".png")), "png only");
  assert.deepEqual(PICTURES.map((u) => u.slice(WEB.length)).sort(), files, "the ordered list is every picture, once");
  assert.deepEqual([...Object.values(FACES)].sort(), files, "one emoji to a picture");
  for (const e of Object.keys(FACES)) assert.equal(e, bare(e), "the keys are the bare form: " + e);
  const server = fs.readFileSync(path.join(DIR, "..", "..", "server.py"), "utf8");
  assert.doesNotMatch(/STATIC_TYPES = \{[^}]*\}/.exec(server)[0], /\.jpg/, "the page server needs no new type for them");
});

test("the character of an emoji does not depend on U+FE0F; the page's theme kit has both forms", async () => {
  const { faceOf, kitFaces, bare } = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  for (const e of ["\u{1F6E0}", "\u{1F6E0}\uFE0F", "\u2699", "\u2699\uFE0F", "\u270D\uFE0F", "\u{1F58C}"]) assert.ok(faceOf(e), e);
  assert.equal(faceOf("\u{1F6E0}\uFE0F"), faceOf("\u{1F6E0}"));
  const kit = kitFaces();
  for (const e of ["\u{1F6E0}", "\u{1F6E0}\uFE0F", "\u2699", "\u2699\uFE0F"]) assert.equal(kit[e], faceOf(e), e);
  assert.equal(bare("\u2699\uFE0F"), "\u2699");
  assert.equal(faceOf("\u{1F4E1}"), "", "an emoji with no character of its own (the antenna shared one with the ant)");
  assert.equal(new Set(Object.values(kit)).size, 24);
});

test("characterOf: the icon's character, else the raiser's, else one by the name; an emoji with no character is no icon", async () => {
  const { characterOf, faceByName, faceOf } = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const by = (list) => new Map(list.map((s) => [s.name, s]));
  const list = [{ name: "w", icon: "\u{1F3A8}" }, { name: "w-fix", raised_by: "w" }, { name: "w-fix-2", raised_by: "w-fix" },
    { name: "fox", icon: "\u{1F98A}" }, { name: "fox-fix", raised_by: "fox" }, { name: "plain" }, { name: "plain-fix", raised_by: "plain" },
    { name: "a", raised_by: "b" }, { name: "b", raised_by: "a" }];
  const m = by(list), of = (n) => characterOf(m.get(n), m);
  assert.equal(of("w"), faceOf("\u{1F3A8}"));
  assert.equal(of("w-fix"), faceOf("\u{1F3A8}"), "an executor takes the raiser's character");
  assert.equal(of("w-fix-2"), faceOf("\u{1F3A8}"), "down the chain");
  assert.equal(of("fox"), faceByName("fox"), "an emoji with no character is drawn as no icon: one by the name");
  assert.equal(of("fox-fix"), faceByName("fox"), "the executor of whoever raised it too");
  assert.equal(of("plain"), faceByName("plain"));
  assert.equal(of("plain-fix"), faceByName("plain"), "no icon down the chain: one by the name of the last in it");
  assert.equal(typeof of("a"), "string", "a cycle ends");
});

test("isEmoji: one rule for every place that draws an icon", async () => {
  const { isEmoji } = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  for (const e of ["\u{1F98A}", "\u{1F6E0}\uFE0F", "\u2699", "\u2699\uFE0F", "\u{1F1E9}\u{1F1EA}" /* a flag */, "\u{1F3F4}\u{E0067}\u{E0062}\u{E007F}" /* a tag flag */,
    "1\uFE0F\u20E3" /* a keycap */, "\u{1F468}\u200D\u{1F469}\u200D\u{1F467}" /* a family: ZWJ */, "\u{1F44D}\u{1F3FD}" /* a skin tone */, "\u2764\uFE0F\u200D\u{1F525}",
    "\u00A9" /* bare pictographs with no U+FE0F count too */, "\u2122", "\u263A", "\u2665"])
    assert.equal(isEmoji(e), true, JSON.stringify(e));
  for (const e of ["", null, undefined, 7, "A", "fox", "\u0416" /* a Cyrillic letter */, "\u4E2D" /* a Han letter */, "\u00E9", "\u03A9" /* Omega */, "1", "#", "*", "\u200D", "\uFE0F", "\u20E3",
    "\u{1F98A}x" /* an emoji with a letter is text */, "\u0416\u{1F98A}"])
    assert.equal(isEmoji(e), false, JSON.stringify(e));
});

// a picture request answered as the script says: true — loaded, false — failed
const images = (outcomes) => {
  const asked = [];
  globalThis.Image = class { set src(v) { asked.push(v); const ok = outcomes.shift(); setTimeout(() => (ok ? this.onload() : this.onerror()), 0); } };
  return asked;
};
// made-up time: the timers set while it runs go off in their order at once, nothing is waited for (a slow machine — winstand —
// let the real ones run past the end of a test, and a 100 s ask of a missing picture held node --test to its time limit)
const later = (ms, run) => {
  const real = globalThis.setTimeout;
  const due = [];
  let now = 0;
  globalThis.setTimeout = (fn, wait = 0) => { due.push({ at: now + wait, fn }); return due.length; };
  try {
    run();
    for (;;) {
      due.sort((a, b) => a.at - b.at);
      if (!due.length || due[0].at > ms) break;
      const t = due.shift();
      now = t.at;
      t.fn();
    }
  } finally { globalThis.setTimeout = real; delete globalThis.Image; }
};

test("the characters did not load: no picture is drawn, the emoji and the letters stay", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href + "?missing");
  assert.ok(f.loaded() && f.faceOf("\u{1F3A8}") && f.faceByName("x") && Object.keys(f.kitFaces()).length);
  const asked = images([false, false, false, false]);
  let told = 0;
  later(60, () => f.probe(() => told++, [5, 5], 100000));   // the next ask of a missing picture, at 100 s, is not waited for
  assert.equal(asked.length, 3, "asked again twice before it is believed");
  assert.equal(told, 1);
  assert.equal(f.loaded(), false);
  assert.equal(f.faceOf("\u{1F3A8}"), "");
  assert.equal(f.faceByName("x"), "");
  assert.deepEqual(f.kitFaces(), {});
  assert.equal(f.characterOf({ name: "x" }, new Map()), "");
});

test("one failed request does not take the characters away for the life of the page", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href + "?blip");
  const asked = images([false, true]);
  let told = 0;
  later(60, () => f.probe(() => told++, [5, 5], 100000));
  assert.equal(asked.length, 2);
  assert.equal(told, 0, "the page was never told they were gone");
  assert.equal(f.loaded(), true);
  assert.ok(f.faceOf("\u{1F3A8}"));
});

test("the characters come back when a picture loads after they were missing", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href + "?back");
  const asked = images([false, false, false, false, true]);
  let told = 0;
  later(150, () => f.probe(() => told++, [5, 5], 20));
  assert.equal(asked.length, 5, "it keeps asking while they are missing");
  assert.equal(told, 2, "gone, then back");
  assert.equal(f.loaded(), true);
  assert.ok(f.faceOf("\u{1F3A8}") && Object.keys(f.kitFaces()).length);
});

test("the Hub byline shows its own head, Core the hub's icon, the other authors a character", () => {
  assert.match(css, /\.byline\[data-clean="hub"\]:not\(\[data-clean-hub\]\) \.av \{ background: url\("\/static\/clean\/a\/hub\.png"\) center \/ cover var\(--c-head-bg\); \}/, "the Hub's byline before the page knows its session: its own head");
  assert.match(css, /\.byline\[data-clean-hub="mark"\] \.av \{ background: url\("\/static\/clean\/a\/hub\.png"\)/, "no head and no icon: the hub's icon, as in the list");
  assert.match(css, /\.byline\[data-clean="core"\] \.av \{ background: url\("\/static\/clean\/a\/hub\.png"\)/, "Core keeps the hub's icon");
  assert.match(css, /\.byline \.av\[data-clean-av\] \{ background: var\(--clean-av\) center \/ cover var\(--c-head-bg\); \}/);
  assert.ok(!fs.existsSync(path.join(DIR, "avatar-hub.png")) && !fs.existsSync(path.join(DIR, "avatar-core.png")), "the hub has one icon");
});

test("Core, the Hub and a stopped session wear one logo: a/hub.png, not the tab favicon", () => {
  assert.ok(!/favicon\/tab\.svg/.test(css), "no avatar of the theme is drawn from the favicon: next to the Hub's own head it is a second style of the same logo");
  assert.match(css, /\.row\.sys\.stopped > \.g \{[^}]*url\("\/static\/clean\/a\/hub\.png"\)/, "the stopped row's avatar is the core's: the same logo");
});

test("the heads are cut out: the plate they were drawn on, #eaeaea, is one token under every place that draws one", () => {
  assert.match(css, /html\.th-clean \{ --c-head-bg: #eaeaea; \}/);
  assert.match(css, /\.kit-img\[style\*="\/static\/clean\/a\/"\] \{ background-color: var\(--c-head-bg\); \}/, "the core's own pictures: the feed's bylines, the header, the picker");
  assert.match(css, /\.byline \.av\.emoji\.kit-img\[style\*="\/static\/clean\/a\/"\] \{ background-color: var\(--c-head-bg\); \}/, "a character of a session's icon in a byline is not left on the gray plate of .av.emoji");
  assert.match(css, /\.clean-av\[data-clean-av\] \{[^}]*center \/ cover var\(--c-head-bg\)/, "a reply's face");
  assert.match(css, /#list \.srow\[style\*="--clean-face"\] > \.txt::before \{ background-color: var\(--c-head-bg\); \}/, "a row of the list");
});

test("every head of a/ has the plate of its own color: tint in the light theme, tint_dark in the dark one; the Hub's mark has none", async () => {
  const { PICTURES } = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const heads = fs.readdirSync(path.join(DIR, "a"));
  assert.deepEqual(heads.filter((f) => f !== "hub.png").map((f) => "/static/clean/a/" + f).sort(), [...PICTURES].sort());
  for (const f of heads.filter((x) => x !== "hub.png")) {
    const re = new RegExp(`html\\.th-clean \\[style\\*="/a/${f.replace(".", "\\.")}"\\] \\{ --c-head-bg: light-dark\\(#[0-9a-f]{6}, #[0-9a-f]{6}\\); \\}`);
    assert.match(css, re, "no plate color for " + f);
  }
  // the Hub's mark (a/hub.png) is an opaque square: nothing shows under it, so no color is kept for it (the old head was cut out, on a blue plate)
  assert.doesNotMatch(css, /a\/hub\.png"\]\s*\{\s*--c-head-bg/, "no plate for the Hub's mark");
  assert.doesNotMatch(css, /data-clean="hub"\]:not\(\[data-clean-hub\]\) \.av \{ --c-head-bg/, "no plate for the Hub's mark in the byline");
});

test("the icon picker: characters first, large; the search, the owner's own emoji field and the rest of the page's list stay", () => {
  assert.match(css, /\.gpop\.palette > \.pal-grid \{ grid-template-columns: repeat\(4, minmax\(0, 1fr\)\);[^}]*scrollbar-gutter: stable;/);   // room for a classic scrollbar
  // nothing of the core's picker is hidden: the emoji without a character are in the grid, the own field is under it
  assert.doesNotMatch(css, /\.pal-own\)? \{ display: none/);
  assert.doesNotMatch(css, /\.pal-find\) \{ display: none/);
  assert.doesNotMatch(css, /pal-e:not\(:has\(> \.kit-img\)\) \{ display: none/);
  assert.match(css, /\.gpop\.palette > \.gpop-t \{ display: none; \}/);
  const themes = fs.readFileSync(path.join(DIR, "..", "js", "themes.js"), "utf8");
  assert.match(themes, /kit\.avatars = \{ \.\.\.kitFaces\(\),/);   // kit.avatars of the built-in Clean
});

test("the old 24px hub picture is only for the setting that is off; the row height does not hang on our attributes", () => {
  const old = css.split("\n").filter((l) => /sgroup\.bare/.test(l) && /\.avatar|data-clean-d\]:has\(\.nm > \.avatar\)/.test(l));
  assert.ok(old.length >= 3);
  for (const l of old) assert.match(l, /:not\(\.th-clean-av\)/, l);
  // that picture is the hub's icon too
  assert.match(css, /html\.th-clean:not\(\.th-clean-av\) \.list \.sgroup\.bare \.srow \.nm > \.avatar \{[^}]*background: url\("\/static\/clean\/a\/hub\.png"\)/);
  // the core erases our attributes on every snapshot: the Hub row must keep its 44 without data-clean-k, or the scroll is cut (keepList)
  assert.ok(rules.some((l) => /\.sgroup\.bare \.srow:not\(\[data-clean-d\], \.forks \.srow\) \{ min-height: 44px/.test(l)));
});

test("a direction is a tile with the compass", () => {
  assert.match(block, /\.srow\[data-clean-tile\] \.nm::before \{[^}]*mask: var\(--clean-ic, url\("compass\.svg"\)\) center \/ contain no-repeat;/);
  assert.match(block, /\.srow\[data-clean-tile\] \.nm::before \{[^}]*inset-inline-start:/);
  assert.ok(fs.existsSync(path.join(DIR, "compass.svg")));
  assert.match(js, /put\(r, "cleanTile"/);
});

test("the list observer watches every attribute rowFaces puts (the core erases them on every snapshot)", () => {
  const filter = /attributeFilter: \[([^\]]*)\]/.exec(js.slice(js.indexOf("const keepList")))?.[1] || "";
  for (const a of ["data-clean-k", "data-clean-tile", "style"]) assert.ok(filter.includes(`"${a}"`), a);   // --clean-face is in style
});

// --- rowFaces and the bylines on stub nodes ---

const node = (tag = "div", o = {}) => ({
  tag, dataset: {}, children: [], attrs: {}, textContent: "",
  style: { props: {}, setProperty(k, v) { this.props[k] = v; }, getPropertyValue(k) { return this.props[k] || ""; }, removeProperty(k) { delete this.props[k]; } },
  classList: { contains: () => false, toggle() {}, add() {}, remove() {} },
  querySelector: () => null, querySelectorAll: () => [], closest: () => null, matches: () => false,
  setAttribute() {}, removeAttribute() {}, append() {}, remove() {}, addEventListener() {}, hasAttribute: () => false,
  ...o,
});

// A list row as the core draws it: .txt > .nm with the name as a text node, the emoji node .nm > .avatar when the session has an icon.
const row = (name, { emoji = null, fork = false } = {}) => {
  const txt = node("div");
  const avatar = emoji ? node("button", { textContent: emoji }) : null;
  const nm = node("span", { childNodes: [...(avatar ? [avatar] : []), { nodeType: 3, nodeValue: name }] });
  return node("div", {
    txt, querySelector: (q) => (q === ":scope > .txt" ? txt : q === ".nm" ? nm : q === ".nm > .avatar" ? avatar : null),
    closest: (q) => (q === "li.forks" && fork ? {} : null),
  });
};

const byline = (who) => {
  const b = node("b", { textContent: who });
  return node("div", { querySelector: (q) => (q === ":scope > b" ? b : null) });
};

async function scene({ sessions, rows, bylines = [], avs = [], replies = [], marks = [], heads = [], inApp = false, hubRow = null, avatars = true, directions = ["roadmap"] }) {
  const cls = new Set(inApp ? ["th-clean", "in-app"] : ["th-clean"]);
  const root = node("html", { classList: { contains: (c) => cls.has(c), toggle: (c, on) => (on ? cls.add(c) : cls.delete(c)), add: (c) => cls.add(c), remove: (c) => cls.delete(c) } });
  const doc = {
    documentElement: root, body: node("body"), activeElement: null, readyState: "complete", head: node("head"),
    querySelector: (q) => (q === "#list .sgroup.bare .srow" ? hubRow : null),
    querySelectorAll: (q) => (q === "#list .srow:not(.nav, .queued)" ? rows : q === ".byline:not([data-clean])" ? bylines.filter((b) => !("clean" in b.dataset)) : q === ".byline .av" ? avs : q === ".row > .b > .reply-box[data-clean]" ? replies : q === ".gpop.menu .gi-m" ? marks : q === "main > .head h2 .head-av" ? heads : []),
    getElementById: () => null, createElement: (x) => node(x), addEventListener() {},
  };
  Object.assign(globalThis, {
    document: doc, localStorage: { getItem: () => null, setItem() {} },
    addEventListener() {}, removeEventListener() {}, requestAnimationFrame: (f) => f(), innerWidth: 1440, innerHeight: 900,
    MutationObserver: class { observe() {} disconnect() {} }, ResizeObserver: class { observe() {} disconnect() {} },
    getComputedStyle: () => ({ getPropertyValue: () => "" }), matchMedia: () => ({ matches: false, addEventListener() {} }),
    setInterval: () => 0, CSS: { escape: (x) => x },
  });
  const words = { "web.who.hub": "Hub", "web.who.core": "Core", "web.who.owner": "Owner" };
  const mod = await import(CLEAN + "?s=" + Math.random());
  await mod.default({
    addStyle() {}, addSlot() {}, addOptions() {}, addOrder() {}, option: (k) => k === "avatars" && avatars, el: (x) => node(x),
    t: (k) => words[k] ?? k, snapshot: () => ({ sessions, directions }), redraw() {}, locale: "en",
  });
  return { cls };
}

const SESSIONS = [
  { name: "hub", kind: "hub" },
  { name: "writer", role: "agent", icon: "\u{1F3A8}" },
  { name: "tester", role: "agent" },
  { name: "roadmap", icon: "\u{1F9ED}" },
  { name: "writer-fix", raised_by: "writer-x" },
  { name: "émile" },
];

const face = (r) => r.style.props["--clean-face"];
const pic = (f) => `url("/static/clean/a/${f}")`;

test("rowFaces: the row type and the picture from the snapshot", async () => {
  const { faceByName } = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const hubRow = row("Hub");
  const writer = row("writer", { emoji: "\u{1F3A8}" }), tester = row("tester"), dir = row("roadmap", { emoji: "\u{1F9ED}" });
  const exec = row("fix", { fork: true }), other = row("émile"), fox = row("fox", { emoji: "\u{1F98A}" }), unknown = row("nobody");
  const sessions = [...SESSIONS, { name: "fox", icon: "\u{1F98A}" }];
  await scene({ sessions, rows: [hubRow, writer, tester, dir, exec, other, fox, unknown], hubRow });

  assert.equal(hubRow.dataset.cleanK, "hub", "the first row is the hub, by its own label");
  assert.equal(face(hubRow), pic("hub.png"), "a hub without an icon: its own head, a file of its own");
  assert.equal(hubRow.dataset.cleanFace, undefined);
  assert.equal(writer.dataset.cleanK, "agent");
  assert.equal(face(writer), pic("clay-tomato-glasses.png"), "the character of the session's icon");
  assert.equal(tester.dataset.cleanK, "agent");
  assert.equal(face(tester), `url("${faceByName("tester")}")`, "no icon: a character by the name");
  assert.equal(dir.dataset.cleanK, "dir");
  assert.equal(dir.dataset.cleanTile, "1");
  assert.equal(face(dir), undefined, "a direction is a tile, not a character");
  // a direction the owner gave an emoji of its own wears the Forma icon of that emoji instead of the compass, never a head
  const pick = row("roadmap", { emoji: "\u{1F3A8}" }), keep = row("atlas", { emoji: "\u{1F98A}" });
  await scene({ sessions: [{ name: "hub", kind: "hub" }, { name: "roadmap", backlog: "roadmap", own_icon: "\u{1F3A8}", icon: "\u{1F3A8}" },
    { name: "atlas", backlog: "atlas", own_icon: "\u{1F98A}", icon: "\u{1F98A}" }], rows: [row("Hub"), pick, keep] });
  assert.equal(pick.dataset.cleanTile, "1", "a direction is a tile even with an emoji that is one of the 24 heads");
  assert.equal(pick.style.props["--clean-ic"], 'url("/static/clean/i/palette.svg")', "…with the icon the emoji stands for in place of the compass");
  assert.equal(face(pick), undefined, "…and no head");
  assert.equal(keep.dataset.cleanTile, "1", "an own emoji with no icon: the compass tile, not the emoji");
  assert.equal(keep.style.props["--clean-ic"], undefined, "the compass is the tile's own mask");
  assert.equal(face(keep), undefined, "…and no character on a direction");
  assert.equal(exec.dataset.cleanK, "exec", "an executor under its parent, found by its short name");
  assert.equal(face(exec), `url("${faceByName("writer-fix")}")`, "no icon and its raiser is gone: by its own full name");
  assert.equal(other.dataset.cleanK, "other");
  assert.equal(face(fox), `url("${faceByName("fox")}")`, "an emoji with no character is no icon: one by the name");
  assert.equal(fox.txt.dataset.cleanLetter, undefined);
  assert.equal(unknown.dataset.cleanK, undefined, "a row with no session in the snapshot gets nothing");
  for (const r of [writer, tester, exec, other]) assert.equal(r.dataset.cleanTile, undefined);
});

test("no emoji is drawn as an avatar: a session, a specialist, an executor and the Hub wear a character, whatever the icon is", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const EMOJI = ["\u{1F98A}", "\u{1F1E9}\u{1F1EA}", "\u{1F3F3}\uFE0F\u200D\u{1F308}", "\u{1F44D}\u{1F3FD}", "1\uFE0F\u20E3", "\u{1F4E6}\uFE0F"];
  for (const e of EMOJI) {
    for (const own of [false, true]) {
      const icons = own ? { icon: e, own_icon: e } : { icon: e };
      const sessions = [{ name: "hub", kind: "hub", ...icons }, { name: "w", ...icons }, { name: "w-fix", raised_by: "w", role: "executor", ...icons },
        { name: "sp", role: "agent", ...icons }];
      const hubRow = row("Hub", { emoji: e }), w = row("w", { emoji: e }), fix = row("fix", { fork: true }), sp = row("sp", { emoji: e });
      const [hubAv, wAv, spAv] = [avOf("Hub", { clean: "hub" }), avOf("w", { cls: ["emoji"] }), avOf("sp", { cls: ["emoji"] })];
      await scene({ sessions, rows: [hubRow, w, fix, sp], hubRow, avs: [hubAv, wAv, spAv] });
      const tag = JSON.stringify(e) + (own ? " own" : "");
      assert.equal(face(hubRow), `url("${f.HUB_FACE}")`, "the Hub: its mark " + tag);
      assert.equal(face(w), `url("${f.faceByName("w")}")`, "a session: one by the name " + tag);
      assert.equal(face(fix), `url("${f.faceByName("w")}")`, "an executor: its raiser's " + tag);
      assert.equal(face(sp), `url("${f.faceByName("sp")}")`, "a specialist: one by the name " + tag);
      assert.equal(av(hubAv), f.HUB_FACE, tag);
      assert.equal(av(wAv), f.faceByName("w"), tag);
      assert.equal(av(spAv), f.faceByName("sp"), tag);
      assert.equal(w.txt.dataset.cleanLetter, undefined, "no letter under a character " + tag);
    }
  }
});

test("an icon that is no emoji stays as the core drew it: no character is put over a letter", async () => {
  const w = row("w", { emoji: "\u0416" }), a = avOf("w", { cls: ["emoji"] });
  await scene({ sessions: [{ name: "hub", kind: "hub" }, { name: "w", icon: "\u0416" }], rows: [w], avs: [a] });
  assert.equal(face(w), undefined);
  assert.equal(av(a), undefined);
});

test("the row menu's Icon item shows the character of the session the menu names (data-name), not its emoji; a session with no icon keeps the placeholder", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  // the mark sits in a menu that says whose it is; the menu's title is never read (the Hub's and liaison's are not names)
  const mark = (text, name) => node("span", { textContent: text, closest: (q) => (q === ".gpop" && name ? { dataset: { name }, querySelector: () => node("div", { textContent: "Hub" }) } : null) });
  const fox = mark("\u{1F98A}", "fox"), paint = mark("\u{1F3A8}", "pa"), none = mark("\u263A", "plain"), arrow = mark("\u203A", "fox");
  const nameless = mark("\u{1F98A}", null);
  await scene({ sessions: [{ name: "hub", kind: "hub" }, { name: "fox", own_icon: "\u{1F98A}" }, { name: "pa", own_icon: "\u{1F3A8}" }, { name: "plain" }], rows: [], marks: [fox, paint, none, arrow, nameless] });
  assert.equal(fox.dataset.cleanAv, f.faceByName("fox"), "an emoji with no character: one by the name");
  assert.equal(paint.dataset.cleanAv, f.faceOf("\u{1F3A8}"));
  assert.equal(none.dataset.cleanAv, undefined, "the session has no icon: the placeholder stays");
  assert.equal(arrow.dataset.cleanAv, undefined);
  assert.equal(nameless.dataset.cleanAv, undefined, "a menu that names no session: nothing is guessed");
  assert.match(css, /\.gpop\.menu \.gi-m\[data-clean-av\] \{[^}]*font-size: 0;[^}]*background: var\(--clean-av\)/);
});

test("the core's row menu says whose it is: data-name, the one thing the Icon item's character is found by", () => {
  const groups = fs.readFileSync(path.join(DIR, "..", "js", "groups.js"), "utf8");
  assert.match(groups, /export function rowMenu\([^)]*\) \{\s*const p = popup\("menu", anchor, sessionLabel\(s\)\);\s*p\.dataset\.name = s\.name;/);
  assert.match(js, /\.closest\("\.gpop"\)\?\.dataset\.name/);
});

test("the row menu's Icon item: two sessions with one emoji each get their own character; the Hub's and liaison's menus too", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const mark = (name) => node("span", { textContent: "\u{1F98A}", closest: (q) => (q === ".gpop" ? { dataset: { name }, querySelector: () => node("div", { textContent: "Hub" }) } : null) });
  const a = mark("fox-a"), b = mark("fox-b"), h = mark("hub"), l = mark("liaison");
  await scene({
    sessions: [{ name: "hub", kind: "hub", own_icon: "\u{1F98A}" }, { name: "fox-a", own_icon: "\u{1F98A}" }, { name: "fox-b", own_icon: "\u{1F98A}" }, { name: "liaison", role: "agent", own_icon: "\u{1F98A}" }],
    rows: [], marks: [a, b, h, l],
  });
  assert.equal(a.dataset.cleanAv, f.faceByName("fox-a"));
  assert.equal(b.dataset.cleanAv, f.faceByName("fox-b"));
  assert.notEqual(a.dataset.cleanAv, b.dataset.cleanAv, "the same emoji, two sessions, two characters");
  assert.equal(h.dataset.cleanAv, f.hubCharacter({ name: "hub", kind: "hub", own_icon: "\u{1F98A}" }) || undefined, "the Hub's own menu: the Hub's mark");
  assert.ok(l.dataset.cleanAv, "liaison's menu: its own character");
});

test("rowFaces: an executor without an icon shows the character of whoever raised it", async () => {
  const exec = row("fix", { fork: true });
  await scene({ sessions: [{ name: "writer", role: "agent", icon: "\u{1F3A8}" }, { name: "writer-fix", raised_by: "writer" }], rows: [exec] });
  assert.equal(face(exec), pic("clay-tomato-glasses.png"));
});

test("rowFaces: a hub with a character of its own shows it, not the hub's picture", async () => {
  const hubRow = row("Hub", { emoji: "\u{1F916}" });
  await scene({ sessions: [{ name: "hub", kind: "hub", icon: "\u{1F916}" }], rows: [hubRow], hubRow });
  assert.equal(hubRow.dataset.cleanK, "hub");
  assert.equal(face(hubRow), pic("clay-coral-beanie.png"));
});

// ⏰ 🔔 ⛔ are no emoji in Clean: the theme draws them as Forma icons (kit.avatars), and the list's frame wipes the core node's
// background — the row was an empty gray square. Such an icon is a tile with that icon, the way a direction's compass is
test("rowFaces: an icon the theme draws as a Forma glyph is a tile with that glyph, not an empty frame", async () => {
  const clock = row("pusher", { emoji: "⏰" }), bell = row("bell", { fork: true, emoji: "\u{1F514}" }), hubRow = row("Hub", { emoji: "⛔" });
  const fox = row("fox", { emoji: "\u{1F98A}" });
  await scene({ sessions: [{ name: "hub", kind: "hub", icon: "⛔" }, { name: "pusher", role: "worker", icon: "⏰" },
    { name: "x-bell", raised_by: "x", role: "executor", own_icon: "\u{1F514}" }, { name: "fox", icon: "\u{1F98A}" }],
  rows: [hubRow, clock, bell, fox], hubRow });
  for (const [r, file] of [[clock, "clock.svg"], [bell, "bell.svg"], [hubRow, "noentry.svg"]]) {
    assert.equal(r.dataset.cleanTile, "1", file);
    assert.equal(r.style.props["--clean-ic"], `url("/static/clean/i/${file}")`, file);
    assert.equal(face(r), undefined, file);
    assert.equal(r.dataset.cleanFace, undefined, file);
  }
  assert.equal(fox.dataset.cleanTile, undefined, "an emoji with no glyph is no tile: a character");
  assert.equal(fox.style.props["--clean-ic"], undefined);
  assert.match(css, /\.srow\[data-clean-tile\] \.nm::before \{[^}]*mask: var\(--clean-ic, url\("compass\.svg"\)\)/);
});

test("rowFaces: with the setting off no row is typed", async () => {
  const tester = row("tester");
  const s = await scene({ sessions: SESSIONS, rows: [tester], avatars: false });
  assert.equal(s.cls.has("th-clean-av"), false);
  assert.equal(tester.dataset.cleanK, undefined);
  assert.equal(face(tester), undefined);
});

test("bylines: Hub and Core are marked for the hub's icon, the owner for the capital, others stay plain", async () => {
  const [h, c, o, w] = [byline("Hub"), byline("core"), byline("owner"), byline("writer")];
  await scene({ sessions: SESSIONS, rows: [], bylines: [h, c, o, w] });
  assert.equal(h.dataset.clean, "hub");
  assert.equal(c.dataset.clean, "core");
  assert.equal(o.dataset.clean, "");
  assert.equal(o.dataset.cleanOwner, "");
  assert.equal(w.dataset.clean, "");
  assert.equal(w.dataset.cleanOwner, undefined);
});

test("rowFaces: an emoji with no character is not drawn: the row of a hub, of a specialist and of its executor wear the character they would without it", async () => {
  const { faceByName, HUB_FACE } = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const fox = row("fox", { emoji: "\u{1F98A}" }), foxFix = row("fix", { fork: true }), hubRow = row("Hub", { emoji: "\u{1F4E6}" });
  await scene({ sessions: [{ name: "hub", kind: "hub", icon: "\u{1F4E6}" }, { name: "fox", role: "agent", icon: "\u{1F98A}" },
    { name: "fox-fix", raised_by: "fox" }], rows: [hubRow, fox, foxFix], hubRow });
  assert.equal(face(hubRow), `url("${HUB_FACE}")`, "the Hub: its own mark");
  assert.equal(hubRow.dataset.cleanFace, undefined);
  assert.equal(face(fox), `url("${faceByName("fox")}")`, "a specialist: one by the name");
  assert.equal(face(foxFix), `url("${faceByName("fox")}")`, "its executor: its raiser's");
  for (const r of [hubRow, fox, foxFix]) assert.equal(r.txt.dataset.cleanLetter, undefined, "no letter under a character");
});

test("rowFaces: a row follows the icon and the raiser of the next snapshot", async () => {
  const { faceByName } = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const exec = row("fix", { fork: true });
  const was = [{ name: "w", role: "agent", icon: "\u{1F3A8}" }, { name: "w-fix", raised_by: "w" }];
  await scene({ sessions: was, rows: [exec] });
  assert.equal(face(exec), pic("clay-tomato-glasses.png"));
  await scene({ sessions: [{ name: "w", role: "agent", icon: "\u{1F98A}" }, was[1]], rows: [exec] });
  assert.equal(face(exec), `url("${faceByName("w")}")`, "the raiser took an emoji with no character: it is drawn as with no icon, so is the executor");
});

// A byline as the core draws it: .byline > .av (+ .emoji for a session icon, + .kit-img when the theme has its picture) and b
const avOf = (who, { cls = [], clean = "" } = {}) => {
  const b = node("b", { textContent: who }), line = node("div", { dataset: { clean }, querySelector: (q) => (q === ":scope > b" ? b : null) });
  const set = new Set(cls);
  return node("span", { classList: { contains: (c) => set.has(c), toggle() {}, add() {}, remove() {} }, closest: (q) => (q === ".byline" ? line : null) });
};
const av = (n) => n.dataset.cleanAv;

test("bylines: a letter and an emoji with no character get a character by the name, the theme's picture is left alone", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const { faceByName, faceOf } = f;
  const letter = avOf("tester"), own = avOf("fox", { cls: ["emoji"] }), kit = avOf("writer", { cls: ["emoji", "kit-img"] });
  const hubAv = avOf("Hub", { clean: "hub" }), exec = avOf("writer-exec");
  await scene({ sessions: [...SESSIONS, { name: "fox", icon: "\u{1F98A}" }, { name: "writer-exec", raised_by: "writer" }],
    rows: [], avs: [letter, own, kit, hubAv, exec] });
  assert.equal(av(letter), faceByName("tester"));
  assert.equal(letter.style.props["--clean-av"], `url("${faceByName("tester")}")`);
  assert.equal(av(own), faceByName("fox"), "an emoji with no character: one by the name, not the emoji");
  assert.equal(av(kit), undefined, "the core drew the character itself");
  assert.equal(av(hubAv), f.HUB_FACE, "a hub with no icon: its own head, as in its row");
  assert.equal(hubAv.closest(".byline").dataset.cleanHub, "head");
  assert.equal(av(exec), faceOf("\u{1F3A8}"), "an executor shows its raiser's character, as in the list");
});

test("bylines: the picture follows the author and the icon the node is kept for (the core keeps nodes between snapshots)", async () => {
  const { faceByName } = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const n = avOf("tester");
  await scene({ sessions: SESSIONS, rows: [], avs: [n] });
  assert.equal(av(n), faceByName("tester"));
  // the same node, another author
  n.closest(".byline").querySelector(":scope > b").textContent = "émile";
  await scene({ sessions: SESSIONS, rows: [], avs: [n] });
  assert.equal(av(n), faceByName("émile"));
  assert.equal(n.style.props["--clean-av"], `url("${faceByName("émile")}")`);
  // the same node, the author took an emoji with no character: still a character (by the name), never the emoji
  n.closest(".byline").querySelector(":scope > b").textContent = "fox";
  await scene({ sessions: [{ name: "fox", icon: "\u{1F98A}" }], rows: [], avs: [n] });
  assert.equal(av(n), faceByName("fox"));
});

// --- the heads by role (faces.js, faces.json) ---

const TAGS = JSON.parse(fs.readFileSync(path.join(DIR, "faces.json"), "utf8"));

test("faces.json: the Hub's head and the 24 in the order of PICTURES, each with tags, every one a file of a/", async () => {
  const { PICTURES, DIR: WEB } = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  assert.equal(TAGS[0].file, "hub.png", "the Hub's own head is not one of the 24");
  assert.deepEqual([...TAGS.slice(1).map((r) => `${WEB}${r.file}`)].sort(), [...PICTURES].sort(), "every head once");
  for (const r of TAGS) { assert.ok(r.tags.length && r.tags.every((t) => /^[a-z][a-z0-9-]*$/.test(t)), r.file); assert.ok(fs.existsSync(path.join(DIR, "a", r.file)), r.file); }
  assert.deepEqual(Object.keys(TAGS[1]).sort(), ["file", "tags"], "only what the page reads: no backgrounds");
});

test("a specialist with no icon gets the head of its role: by the name first, else by the title of its profile; the others keep the name's", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const head = (name) => `${f.DIR}${name}.png`;
  const spec = (name, about) => ({ name, role: "agent", about });
  const by = (list) => new Map(list.map((s) => [s.name, s]));
  const of = (s, list = [s]) => f.characterOf(s, by(list));
  assert.equal(f.faceByRole(spec("liaison")), "", "no tags loaded yet: nothing by role");
  assert.equal(of(spec("liaison")), f.faceByName("liaison"), "…the head by the name, as before");
  f.setTags(TAGS);
  try {
    assert.equal(of(spec("liaison", "Liaison: this hub's correspondence")), head("clay-mustard-headset"), "a headset");
    assert.equal(of(spec("analyst", "Analyst and researcher")), head("clay-tomato-glasses"), "glasses");
    assert.equal(of(spec("designer")), head("clay-indigo-beret"), "a beret");
    assert.equal(of(spec("hub-dev")), head("clay-sky-cap"), "a word of the name; of the two heads with the tag the first of PICTURES");
    assert.equal(of(spec("agent-dev")), head("clay-lime-propeller"), "the whole name, with its hyphen, is a tag of its own");
    assert.equal(of(spec("research")), head("clay-tomato-glasses"), "a tag two heads have, at the same place of their lists: the first of PICTURES");
    assert.equal(of(spec("scout")), head("clay-magenta-cat-ears"), "the head that has the tag earlier in its list: scout is its second, the goggles' third");
    assert.equal(of(spec("explorer")), head("clay-sage-goggles"));
    assert.equal(of(spec("icon-gen")), f.faceByName("icon-gen"), "no tag fits: by the name, as before");
    assert.equal(of(spec("hub")), f.faceByName("hub"), "the word of the Hub's own head: it is not one of the 24");
    assert.equal(of(spec("my-developer")), head("clay-sky-cap"), "a word that means a tag (developer → dev)");
    assert.equal(of(spec("svyaz", "Liaison: the hub's mail")), head("clay-mustard-headset"), "the title of a profile");
    assert.equal(of(spec("zed", "Analyst and researcher: revenue, reports")), head("clay-tomato-glasses"), "by the profile when the name says nothing");
    assert.equal(of(spec("zed", "The profile: it mentions an analyst only in the body")), f.faceByName("zed"), "only the title counts");
    assert.equal(of(spec("zed")), f.faceByName("zed"), "no word fits: by the name, as before");
    assert.equal(of({ name: "liaison", role: "agent", icon: "\u{1F3A8}", own_icon: "\u{1F3A8}" }), f.faceOf("\u{1F3A8}"), "the icon the owner chose comes first");
    assert.equal(of({ name: "liaison", role: "agent", icon: "\u{1F98A}", own_icon: "\u{1F98A}" }), head("clay-mustard-headset"), "an emoji with no character is no pick: the role's head");
    assert.equal(of({ name: "liaison", role: "agent", icon: "\u{1F3A8}" }), head("clay-mustard-headset"), "the emoji its profile declares gives way to the role");
    assert.equal(of({ name: "zed", role: "agent", icon: "\u{1F3A8}" }), f.faceOf("\u{1F3A8}"), "…and stands when no role fits");
    assert.equal(of({ name: "liaison", icon: "\u{1F3A8}" }), f.faceOf("\u{1F3A8}"), "a session that is no specialist keeps its icon");
    assert.equal(of({ name: "liaison" }), f.faceByName("liaison"), "an executor or a plain session (no role agent): by the name");
    assert.equal(of({ name: "liaison-fix", raised_by: "liaison" }, [spec("liaison"), { name: "liaison-fix", raised_by: "liaison" }]), head("clay-mustard-headset"), "an executor takes its raiser's");
    assert.equal(f.faceByRole(spec("liaison")), head("clay-mustard-headset"));
    // a file with fewer heads: the name has no head with its word, the profile has
    f.setTags([{ file: "clay-tomato-glasses.png", tags: ["glasses", "research"] }]);
    assert.equal(of(spec("hub-dev", "Developer; research")), head("clay-tomato-glasses"), "no head for dev: the profile's research does");
    f.setTags({ nothing: 1 });
    assert.equal(f.tagged(), false, "a file of an unknown form: no tags, the names rule");
  } finally { f.setTags([]); }
});

test("rowFaces: a specialist's row and its feed byline show the head of the role; a plain session and a direction do not", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  f.setTags(TAGS);
  try {
    const liaison = row("liaison"), plain = row("liaison-x"), dir = row("designer");
    const sessions = [{ name: "liaison", role: "agent" }, { name: "liaison-x" }, { name: "designer" }];
    await scene({ sessions, rows: [liaison, plain, dir], directions: ["designer"] });
    assert.equal(face(liaison), pic("clay-mustard-headset.png"));
    assert.equal(face(plain), `url("${f.faceByName("liaison-x")}")`);
    assert.equal(face(dir), undefined, "a direction is a tile whatever its name says");
  } finally { f.setTags([]); }
});

test("rowFaces: the Hub's own head is not drawn when the pictures are missing: the hub's icon stays", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  assert.equal(f.hubFace(), f.HUB_FACE);
  assert.equal(f.characterOf({ name: "hub-core", kind: "hub" }, new Map()), f.HUB_FACE, "a reply of the hub session in the feed: the same head as its row");
  assert.equal(f.characterOf({ name: "hub-core", kind: "hub", icon: "\u{1F3A8}" }, new Map()), f.faceOf("\u{1F3A8}"), "…unless it has an icon");
  assert.equal(f.HUB_FACE, "/static/clean/a/hub.png");
});

test("the Hub's byline is its row: its own icon's character, an emoji with no character the hub's mark, the hub's icon when there are no pictures", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const line = (a) => a.closest(".byline").dataset.cleanHub;
  // an icon with a character: that character, on the byline and on the row
  const a = avOf("Hub", { clean: "hub" }), r = row("Hub", { emoji: "\u{1F916}" });
  await scene({ sessions: [{ name: "hub", kind: "hub", icon: "\u{1F916}" }], rows: [r], hubRow: r, avs: [a] });
  assert.equal(av(a), f.faceOf("\u{1F916}"));
  assert.equal(face(r), `url("${av(a)}")`, "the same picture in the list");
  assert.equal(line(a), "head");
  // the owner's pick comes first, as in the list
  const b = avOf("Hub", { clean: "hub" }), r2 = row("Hub", { emoji: "\u{1F3A8}" });
  await scene({ sessions: [{ name: "hub", kind: "hub", icon: "\u{1F916}", own_icon: "\u{1F3A8}" }], rows: [r2], hubRow: r2, avs: [b] });
  assert.equal(av(b), f.faceOf("\u{1F3A8}"));
  assert.equal(face(r2), `url("${av(b)}")`);
  // an emoji with no character is not drawn: the Hub's own mark, on the byline and on the row
  const c = avOf("Hub", { clean: "hub" }), r3 = row("Hub", { emoji: "\u{1F4E6}" });
  await scene({ sessions: [{ name: "hub", kind: "hub", icon: "\u{1F4E6}" }], rows: [r3], hubRow: r3, avs: [c] });
  assert.equal(av(c), f.HUB_FACE);
  assert.equal(line(c), "head");
  assert.equal(face(r3), `url("${f.HUB_FACE}")`);
});

test("the Hub's byline when the pictures are missing: the hub's icon, as the row", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const asked = images([false, false, false]);
  later(30000, () => f.probe(() => {}, [5, 5], 100000));
  assert.equal(f.loaded(), false);
  try {
    const a = avOf("Hub", { clean: "hub" }), r = row("Hub");
    await scene({ sessions: [{ name: "hub", kind: "hub" }], rows: [r], hubRow: r, avs: [a] });
    assert.equal(av(a), undefined);
    assert.equal(a.closest(".byline").dataset.cleanHub, "mark");
    assert.equal(r.dataset.cleanFace, "1", "the row draws the hub's icon too");
    assert.ok(asked.length >= 1);
  } finally {
    const ok = images([true]);
    f.probe(() => {}, [5, 5], 100000);
    await new Promise((res) => setTimeout(res, 10));
    assert.ok(f.loaded() && ok.length === 1);
  }
});

test("an executor of a specialist wears its raiser's head: its icon is a copy of the raiser's, not a pick of its own", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  f.setTags(TAGS);
  try {
    const head = (name) => `${f.DIR}${name}.png`;
    const dev = { name: "hub-dev", role: "agent", icon: "\u{1F916}", about: "Hub Developer" };
    const exec = { name: "hub-dev-fix", role: "executor", raised_by: "hub-dev", icon: "\u{1F916}" };
    const by = new Map([dev, exec].map((s) => [s.name, s]));
    assert.equal(f.characterOf(dev, by), head("clay-sky-cap"), "the specialist: the head of its role");
    assert.equal(f.characterOf(exec, by), head("clay-sky-cap"), "its executor: the same, not the head of the 🤖 emoji");
    assert.notEqual(f.faceOf("\u{1F916}"), head("clay-sky-cap"));
    assert.equal(f.characterOf({ ...exec, own_icon: "\u{1F98A}" }, by), head("clay-sky-cap"), "an emoji with no character is no pick: still its raiser's");
    assert.equal(f.characterOf({ ...exec, own_icon: "\u{1F3A8}" }, by), f.faceOf("\u{1F3A8}"), "a copied pick is a pick");
    const orphan = { ...exec, raised_by: "gone" };
    assert.equal(f.characterOf(orphan, by), f.faceOf("\u{1F916}"), "the raiser is not in the snapshot: its own icon stands");
    // in the list and in the feed alike
    const r = row("fix", { fork: true }), a = avOf("hub-dev-fix");
    await scene({ sessions: [dev, exec], rows: [r], avs: [a] });
    assert.equal(face(r), `url("${head("clay-sky-cap")}")`);
    assert.equal(av(a), head("clay-sky-cap"));
  } finally { f.setTags([]); }
});

test("a byline over the core's picture: the picture comes back when the author has no character any more", async () => {
  const f = await import(pathToFileURL(path.join(DIR, "faces.js")).href);
  const kit = avOf("writer", { cls: ["emoji", "kit-img"] });
  kit.style.backgroundImage = 'url("/core/kit.png")';
  await scene({ sessions: SESSIONS, rows: [], avs: [kit] });
  assert.equal(kit.style.backgroundImage, `url("${f.faceOf("\u{1F3A8}")}")`, "the row's character is over the core's picture");
  // the author took an icon that is no emoji (a letter): no character
  kit.closest(".byline").querySelector(":scope > b").textContent = "fox";
  await scene({ sessions: [{ name: "fox", icon: "\u0416" }], rows: [], avs: [kit] });
  assert.equal(kit.style.backgroundImage, 'url("/core/kit.png")', "the core's picture, not the old character");
  // and again a character, and the core's picture is still the one that is kept
  kit.closest(".byline").querySelector(":scope > b").textContent = "writer";
  await scene({ sessions: SESSIONS, rows: [], avs: [kit] });
  kit.closest(".byline").querySelector(":scope > b").textContent = "fox";
  await scene({ sessions: [{ name: "fox", icon: "\u0416" }], rows: [], avs: [kit] });
  assert.equal(kit.style.backgroundImage, 'url("/core/kit.png")');
});

// --- a direction and whoever it raised wear the direction's tile ---

// executors of a direction: down the chain of raised_by to the direction; the hub at the end of a chain is not a direction
const TREE = [
  { name: "hub", kind: "hub", icon: "\u{1F916}" },
  { name: "writer", role: "agent", icon: "\u{1F3A8}" },
  { name: "roadmap", icon: "\u{1F9ED}", raised_by: "hub" },
  { name: "roadmap-run", raised_by: "roadmap" },
  { name: "roadmap-run-sub", raised_by: "roadmap-run" },
  { name: "writer-fix", raised_by: "writer" },
  { name: "backlogged", backlog: true },
  { name: "backlogged-run", raised_by: "backlogged" },
  { name: "loner", raised_by: "hub" },
];

test("the list: an executor of a direction wears the direction's tile, not a character; the others keep theirs", async () => {
  const dir = row("roadmap"), run = row("run", { fork: true }), sub = row("sub", { fork: true }), wfix = row("fix", { fork: true });
  const back = row("backlogged"), brun = row("run2", { fork: true }), loner = row("loner");
  const names = new Map([[run, "roadmap-run"], [sub, "roadmap-run-sub"], [wfix, "writer-fix"], [brun, "backlogged-run"]]);
  for (const [r, n] of names) r.querySelector = ((q0) => (q) => (q === ".nm" ? node("span", { childNodes: [{ nodeType: 3, nodeValue: n }] }) : q0(q)))(r.querySelector);
  await scene({ sessions: TREE, rows: [dir, run, sub, wfix, back, brun, loner] });
  assert.equal(dir.dataset.cleanTile, "1");
  assert.equal(run.dataset.cleanK, "exec", "the size is by the level, as before");
  assert.equal(run.dataset.cleanTile, "1", "an executor of a direction: the tile");
  assert.equal(face(run), undefined, "no character, and not the hub's head the raiser chain ends in");
  assert.equal(run.txt.dataset.cleanLetter, undefined, "no letter under the tile");
  assert.equal(sub.dataset.cleanTile, "1", "an executor of an executor: down the chain");
  assert.equal(face(sub), undefined);
  assert.equal(wfix.dataset.cleanTile, undefined, "an executor of a specialist keeps its character");
  assert.equal(face(wfix), pic("clay-tomato-glasses.png"));
  assert.equal(back.dataset.cleanTile, "1", "a session with a backlog is a direction, as the list marks it");
  assert.equal(brun.dataset.cleanTile, "1");
  assert.equal(loner.dataset.cleanTile, undefined, "raised by the hub only: not a direction's");
});

test("the list: an executor goes back to a character when its raiser stops being a direction", async () => {
  const run = row("run", { fork: true });
  run.querySelector = ((q0) => (q) => (q === ".nm" ? node("span", { childNodes: [{ nodeType: 3, nodeValue: "roadmap-run" }] }) : q0(q)))(run.querySelector);
  await scene({ sessions: TREE, rows: [run] });
  assert.equal(run.dataset.cleanTile, "1");
  await scene({ sessions: TREE, rows: [run], directions: [] });   // the direction has no backlog and is not in the snapshot's list any more
  assert.equal(run.dataset.cleanTile, undefined);
  assert.ok(face(run), "a character again");
});

test("the feed: a direction's byline and its executor's are the tile, never a character or the core's picture; the node goes back when it stops being one", async () => {
  const dirAv = avOf("roadmap", { cls: ["emoji", "kit-img"] });   // the core drew the character of its compass emoji itself
  const runAv = avOf("roadmap-run"), writerAv = avOf("writer", { cls: ["emoji", "kit-img"] }), wfixAv = avOf("writer-fix"), plain = avOf("backlogged");
  await scene({ sessions: TREE, rows: [], avs: [dirAv, runAv, writerAv, wfixAv, plain] });
  for (const n of [dirAv, runAv, plain]) { assert.equal(n.dataset.cleanDir, "1"); assert.equal(av(n), undefined, "no character by the name"); }
  assert.equal(writerAv.dataset.cleanDir, undefined, "a specialist is not a direction");
  assert.equal(wfixAv.dataset.cleanDir, undefined);
  assert.ok(av(wfixAv), "an executor of a specialist: the specialist's character, as before");
  // the same node, another author
  dirAv.closest(".byline").querySelector(":scope > b").textContent = "writer-fix";
  await scene({ sessions: TREE, rows: [], avs: [dirAv] });
  assert.equal(dirAv.dataset.cleanDir, undefined, "the tile is taken off");
  assert.match(dirAv.style.backgroundImage, /\/a\/clay-tomato-glasses\.png/, "over the core's picture: the specialist's character");
});

test("the reply line: the replier's face is the tile when it is a direction or its executor", async () => {
  const reply = (name) => {
    const a = node("span", { dataset: {} });
    const rowN = node("div", { querySelector: (q) => (q === ":scope > .g > .clean-av" ? a : null) });
    return { a, box: node("div", { dataset: { clean: name }, closest: (q) => (q === ".row" ? rowN : null) }) };
  };
  const dir = reply("roadmap"), run = reply("roadmap-run"), spec = reply("writer"), fix = reply("writer-fix");
  await scene({ sessions: TREE, rows: [], replies: [dir.box, run.box, spec.box, fix.box] });
  assert.equal(dir.a.dataset.cleanDir, "1");
  assert.equal(run.a.dataset.cleanDir, "1");
  assert.equal(av(run.a), undefined);
  assert.equal(spec.a.dataset.cleanDir, undefined);
  assert.equal(av(spec.a), pic("clay-tomato-glasses.png").slice(5, -2));
  assert.equal(fix.a.dataset.cleanDir, undefined);
  assert.ok(av(fix.a));
});

test("the CSS: the tile in the feed is the list's tile (gray, the compass in the secondary color, 20 in 32), above the picture the core drew", () => {
  assert.match(css, /\.byline \.av, \.row > \.g > \.clean-av\)\[data-clean-dir\] \{ display: grid; place-items: center; font-size: 0; color: transparent;\s*background: var\(--c-fill\) !important; box-shadow: none; \}/);
  assert.match(css, /\)\[data-clean-dir\]::before \{ content: ""; width: 20px; height: 20px; background: var\(--c-t2\);\s*-webkit-mask: var\(--clean-ic, url\("compass\.svg"\)\)/);
  assert.match(js, /putTile\(av, dirTile\(d, who\), d\)/);
});

test("a direction with an emoji of its own: a tile with that emoji's Forma icon, for the direction, its executors and its feed lines, never a head; no such icon — the compass", async () => {
  const sessions = [{ name: "hub", kind: "hub" }, { name: "roadmap", backlog: true, own_icon: "\u{1F3A8}", icon: "\u{1F3A8}" }, { name: "roadmap-run", raised_by: "roadmap" },
    { name: "atlas", backlog: true, own_icon: "\u{1F98A}", icon: "\u{1F98A}" }, { name: "atlas-run", raised_by: "atlas" }];
  const dir = row("roadmap"), run = row("run", { fork: true }), adir = row("atlas"), arun = row("run2", { fork: true });
  for (const [r, n] of [[run, "roadmap-run"], [arun, "atlas-run"]]) r.querySelector = ((q0) => (q) => (q === ".nm" ? node("span", { childNodes: [{ nodeType: 3, nodeValue: n }] }) : q0(q)))(r.querySelector);
  const bAv = avOf("roadmap-run"), aAv = avOf("atlas-run");
  await scene({ sessions, rows: [dir, run, adir, arun], avs: [bAv, aAv] });
  const palette = 'url("/static/clean/i/palette.svg")';
  assert.equal(face(dir), undefined, "a direction is never a head, though its emoji is one of the 24");
  assert.equal(dir.dataset.cleanTile, "1");
  assert.equal(dir.style.props["--clean-ic"], palette);
  assert.equal(run.dataset.cleanTile, "1", "the executor wears the direction's tile");
  assert.equal(run.style.props["--clean-ic"], palette, "…with the direction's icon");
  assert.equal(face(run), undefined);
  assert.equal(adir.dataset.cleanTile, "1", "the direction with an emoji of no icon: the tile, not the emoji");
  assert.equal(adir.style.props["--clean-ic"], undefined, "the compass");
  assert.equal(arun.dataset.cleanTile, "1", "its executor: the tile");
  assert.equal(face(arun), undefined);
  assert.equal(bAv.dataset.cleanDir, "1", "the feed: the same tile");
  assert.equal(av(bAv), undefined, "no head in the feed either");
  assert.equal(bAv.style.props["--clean-ic"], palette);
  assert.equal(aAv.dataset.cleanDir, "1");
  assert.equal(aAv.style.props["--clean-ic"], undefined);
  // the direction with an emoji of its own and no head: its own line is the tile too (as its row), the emoji is not drawn
  const aDirAv = avOf("atlas", { cls: ["emoji"] });
  await scene({ sessions, rows: [], avs: [aDirAv] });
  assert.equal(aDirAv.dataset.cleanDir, "1", "the compass, not the emoji");
});

test("a specialist raised by a direction keeps its own character, in the list and in the feed; so does its executor", async () => {
  const sessions = [{ name: "hub", kind: "hub" }, { name: "roadmap", backlog: true }, { name: "writer", role: "agent", icon: "\u{1F3A8}", raised_by: "roadmap" },
    { name: "writer-fix", raised_by: "writer" }];
  const w = row("writer"), fix = row("fix", { fork: true });
  fix.querySelector = ((q0) => (q) => (q === ".nm" ? node("span", { childNodes: [{ nodeType: 3, nodeValue: "writer-fix" }] }) : q0(q)))(fix.querySelector);
  const wAv = avOf("writer"), fAv = avOf("writer-fix");
  await scene({ sessions, rows: [w, fix], avs: [wAv, fAv] });
  for (const r of [w, fix]) { assert.equal(r.dataset.cleanTile, undefined); assert.ok(face(r), "a character"); }
  for (const n of [wAv, fAv]) { assert.equal(n.dataset.cleanDir, undefined); assert.ok(av(n)); }
});

// --- an emoji the owner picked that is not one of the 24: a head by meaning for a session, a Forma icon on the tile of a direction ---

const faces = () => import(pathToFileURL(path.join(DIR, "faces.js")).href);
const KNOWN_TAGS = new Set(TAGS.flatMap((r) => r.tags));

test("the table of emoji is small, every tag of it is a tag of faces.json, every Forma icon of it is a file of the theme", async () => {
  const f = await faces();
  const table = Object.entries(f.TAGS), tiles = Object.entries(f.TILES);
  assert.ok(table.length >= 30 && table.length <= 40, "a small table: " + table.length);
  for (const [e, tag] of table) {
    assert.equal(e, f.bare(e), "the key is the bare form: " + e);
    assert.ok(KNOWN_TAGS.has(tag), `${e}: no head has the tag "${tag}"`);
    assert.ok(!Object.hasOwn(f.FACES, e), `${e} is one of the 24 already`);
    assert.ok(!Object.hasOwn(f.GLYPHS, e), `${e} is a Forma mark of the page`);
    assert.equal(f.isEmoji(e), true, e);
  }
  f.setTags(TAGS);
  try { for (const [e] of table) assert.notEqual(f.headOf(e), "", `${e} has a head`); } finally { f.setTags([]); }
  assert.ok(tiles.length > 0);
  for (const [e, file] of tiles) {
    assert.equal(e, f.bare(e), "the key is the bare form: " + e);
    assert.ok(!Object.hasOwn(f.GLYPHS, e), `${e} is a mark of the page, it has its own glyph`);
    assert.ok(fs.existsSync(path.join(DIR, file)), `${e}: ${file} is not in the theme`);
    assert.equal(f.tileOf(e), `/static/clean/${file}`);
  }
  assert.equal(f.tileOf("\u{1F9ED}"), "", "the compass is the tile's own, no icon for it");
  assert.equal(f.tileOf("\u{1F98A}"), "");
  assert.equal(f.tileOf("⏰"), "/static/clean/i/clock.svg", "the page's marks keep their glyphs");
});

test("headOf: the 24 as before, an emoji of the table by its tag, with and without U+FE0F; no tags yet — no head", async () => {
  const f = await faces();
  assert.equal(f.headOf("\u{1F50D}"), "", "the tags are not read yet: the role, the name, as before");
  f.setTags(TAGS);
  try {
    for (const e of Object.keys(f.FACES)) assert.equal(f.headOf(e), f.faceOf(e), e);
    assert.equal(f.headOf("\u{1F50D}"), "/static/clean/a/clay-tomato-glasses.png", "🔍 is research");
    assert.equal(f.headOf("\u{1F4BB}"), "/static/clean/a/clay-sky-cap.png", "💻 is dev");
    assert.equal(f.headOf("✉"), "/static/clean/a/clay-mustard-headset.png", "✉ is inbox");
    assert.equal(f.headOf("✉️"), f.headOf("✉"), "one emoji with and without U+FE0F");
    assert.equal(f.headOf("\u{1F468}‍\u{1F4BB}"), f.headOf("\u{1F4BB}"), "a man at a computer is dev too");
    assert.equal(f.headOf("\u{1F98A}"), "", "no meaning in the table: no head");
    assert.equal(f.faceOf("\u{1F50D}"), "", "faceOf is still the 24 only: the theme kit (the icon picker) keeps one cell per head");
    assert.equal(Object.keys(f.kitFaces()).length, 48);
  } finally { f.setTags([]); }
});

test("characterOf: a session with an emoji of the table wears its head, the owner's pick before the role; no match — as before", async () => {
  const f = await faces();
  const by = (list) => new Map(list.map((s) => [s.name, s]));
  const list = [{ name: "scout", role: "agent", own_icon: "\u{1F50D}" }, { name: "designer", role: "agent", about: "Designer: mockups", own_icon: "\u{1F50D}" },
    { name: "dev-run", role: "executor", raised_by: "scout", own_icon: "\u{1F4BB}" }, { name: "dev-sub", raised_by: "dev-run" },
    { name: "scribe", icon: "✉️" }, { name: "fox", own_icon: "\u{1F98A}" }, { name: "fox-run", raised_by: "fox" }];
  const m = by(list), of = (n) => f.characterOf(m.get(n), m);
  const before = Object.fromEntries(list.map((s) => [s.name, of(s.name)]));
  f.setTags(TAGS);
  try {
    assert.equal(of("scout"), "/static/clean/a/clay-tomato-glasses.png", "a specialist with 🔍: research");
    assert.equal(of("designer"), "/static/clean/a/clay-tomato-glasses.png", "the pick comes before the role (the designer's head is the beret)");
    assert.equal(of("dev-run"), "/static/clean/a/clay-sky-cap.png", "an executor with 💻: dev");
    assert.equal(of("dev-sub"), "/static/clean/a/clay-sky-cap.png", "down the chain");
    assert.equal(of("scribe"), "/static/clean/a/clay-mustard-headset.png", "a declared icon is read by the same rule");
    assert.equal(of("fox"), f.faceByName("fox"), "no match: the name");
    assert.equal(of("fox-run"), f.faceByName("fox"));
  } finally { f.setTags([]); }
  assert.equal(of("scout"), before.scout, "the tags gone: as at the start");
});

test("the list and the feed give one head for an emoji of the table; the heads come when the tags are read", async () => {
  const f = await faces();
  const sessions = [{ name: "hub", kind: "hub" }, { name: "scout", role: "agent", own_icon: "\u{1F50D}", icon: "\u{1F50D}" },
    { name: "scout-run", role: "executor", raised_by: "scout", own_icon: "\u{1F4BB}" }, { name: "scribe", own_icon: "✉️" }];
  const rows = () => [row("Hub"), row("scout", { emoji: "\u{1F50D}" }), row("scout-run", { fork: true }), row("scribe", { emoji: "✉️" })];
  const names = ["hub", "scout", "scout-run", "scribe"];
  const lines = () => names.slice(1).map((n) => avOf(n, { cls: ["emoji"] }));
  const run = async () => {
    const rs = rows(), avs = lines();
    rs[2].querySelector = ((q0) => (q) => (q === ".nm" ? node("span", { childNodes: [{ nodeType: 3, nodeValue: "scout-run" }] }) : q0(q)))(rs[2].querySelector);
    await scene({ sessions, rows: rs, avs });
    return [rs.slice(1).map((r) => (face(r) || "").slice(5, -2)), avs.map(av)];
  };
  const [listBefore, feedBefore] = await run();
  assert.deepEqual(listBefore, feedBefore, "before the tags: the same by the name");
  f.setTags(TAGS);
  try {
    const [listed, fed] = await run();
    assert.deepEqual(listed, ["/static/clean/a/clay-tomato-glasses.png", "/static/clean/a/clay-sky-cap.png", "/static/clean/a/clay-mustard-headset.png"]);
    assert.deepEqual(fed, listed, "the byline is what the row is");
  } finally { f.setTags([]); }
});

test("a direction is never a head: the tile with the Forma icon of its emoji (own or its executors'), the compass when there is none; one rule in the list and in the feed", async () => {
  const f = await faces();
  const sessions = [{ name: "hub", kind: "hub" }, { name: "stats", backlog: true, own_icon: "\u{1F4CA}" }, { name: "stats-run", raised_by: "stats" },
    { name: "lookup", backlog: true, own_icon: "\u{1F50D}" }, { name: "compass", backlog: true, own_icon: "\u{1F9ED}" },
    { name: "fox", backlog: true, own_icon: "\u{1F98A}" }, { name: "dev", backlog: true, own_icon: "\u{1F4BB}" }];
  const names = ["stats", "lookup", "compass", "fox", "dev", "stats-run"];
  const icon = { stats: "i/usage.svg", "stats-run": "i/usage.svg", lookup: "search.svg" };
  const check = async () => {
    const rs = names.map((n) => row(n.replace("stats-run", "run"), n === "stats-run" ? { fork: true } : {})), avs = names.map((n) => avOf(n));
    rs[5].querySelector = ((q0) => (q) => (q === ".nm" ? node("span", { childNodes: [{ nodeType: 3, nodeValue: "stats-run" }] }) : q0(q)))(rs[5].querySelector);
    await scene({ sessions, rows: [row("Hub"), ...rs], avs, directions: ["stats", "lookup", "compass", "fox", "dev"] });
    names.forEach((n, i) => {
      const want = icon[n] ? `url("/static/clean/${icon[n]}")` : undefined;
      assert.equal(rs[i].dataset.cleanTile, "1", n);
      assert.equal(face(rs[i]), undefined, n + ": no head in the list");
      assert.equal(rs[i].style.props["--clean-ic"], want, n + ": the list's icon");
      assert.equal(avs[i].dataset.cleanDir, "1", n);
      assert.equal(av(avs[i]), undefined, n + ": no head in the feed");
      assert.equal(avs[i].style.props["--clean-ic"], want, n + ": the same icon in the feed");
    });
  };
  await check();
  f.setTags(TAGS);   // with the heads read: still tiles ("dev" is 💻 — a head for a session, an unknown icon for a direction)
  try { await check(); } finally { f.setTags([]); }
});

test("a direction's menu mark is not a head; a session's is", async () => {
  const mark = (name) => { const m = node("span", { textContent: "\u{1F4CA}" }); m.closest = (q) => (q === ".gpop" ? { dataset: { name } } : null); return m; };
  const dirM = mark("stats"), sesM = mark("writer");
  await scene({ sessions: [{ name: "hub", kind: "hub" }, { name: "stats", backlog: true, own_icon: "\u{1F4CA}" }, { name: "writer", own_icon: "\u{1F4CA}" }], rows: [], marks: [dirM, sesM], directions: ["stats"] });
  assert.equal(av(dirM), undefined);
  assert.ok(av(sesM));
});

test("the phone app's chat head: a direction is a tile with its emoji's icon, not a head; a session keeps its head", async () => {
  const head = (name) => node("span", { closest: (q) => (q === "h2" ? { title: name } : null) });
  const dirH = head("stats"), sesH = head("writer"), bareH = head("roadmap");
  const sessions = [{ name: "hub", kind: "hub" }, { name: "stats", backlog: true, own_icon: "\u{1F4CA}" }, { name: "roadmap", backlog: true },
    { name: "writer", role: "agent", own_icon: "\u{1F3A8}" }];
  await scene({ sessions, rows: [], heads: [dirH, sesH, bareH], inApp: true, directions: ["stats", "roadmap"] });
  assert.equal(dirH.dataset.cleanDir, "1", "a direction's name capsule: the tile");
  assert.equal(dirH.style.props["--clean-ic"], 'url("/static/clean/i/usage.svg")', "…with the icon its emoji stands for");
  assert.equal(av(dirH), undefined, "…and no head");
  assert.equal(bareH.dataset.cleanDir, "1");
  assert.equal(bareH.style.props["--clean-ic"], undefined, "no emoji: the compass");
  assert.equal(sesH.dataset.cleanDir, undefined);
  assert.ok(av(sesH), "a session: the head of its icon");
});
