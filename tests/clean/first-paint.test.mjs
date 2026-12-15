// first-paint.js preloads the two fonts every Clean chat is set in, from the versioned address its own <script> has — and nothing at all
// when that address is not of the shape it knows (a preload at a made-up address is a 404 on every open). No browser: stubs.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

const SOURCE = fs.readFileSync(path.join(import.meta.dirname, "..", "..", "modules", "web", "static", "js", "first-paint.js"), "utf8");

function run(src, theme = "core:clean-light") {
  const links = [];
  const classes = new Set();
  const root = { classList: { add: (c) => classes.add(c), toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)) }, style: { setProperty() {} }, dataset: {} };
  const document = {
    documentElement: root, currentScript: src === undefined ? null : { src },
    createElement: () => ({}), head: { append: (l) => links.push(l) }, querySelector: () => null, querySelectorAll: () => [],
  };
  const storage = { getItem: (k) => (k === "hub.theme" ? JSON.stringify({ id: theme }) : null) };
  vm.runInNewContext(SOURCE, { document, localStorage: storage, matchMedia: () => ({ matches: false }), navigator: { userAgent: "x" } });
  return { links, classes };
}

test("Clean's two fonts are asked for from the head at the script's own versioned address", () => {
  for (const base of ["http://127.0.0.1:8787/static/v/1.2.3/", "http://127.0.0.1:8787/static/"]) {
    const { links } = run(base + "js/first-paint.js");
    assert.deepEqual(links.map((l) => l.href), [base + "clean/f/GeistVariable.woff2", base + "clean/lora-700-latin.woff2"]);
    for (const l of links) assert.deepEqual([l.rel, l.as, l.type, l.crossOrigin], ["preload", "font", "font/woff2", "anonymous"]);
  }
});

test("a script address of another shape preloads nothing; so does a look that is not Clean", () => {
  for (const src of ["http://127.0.0.1:8787/static/js/first-paint.min.js", "http://127.0.0.1:8787/x/first-paint.js?v=1#a", "", undefined]) {
    assert.deepEqual(run(src).links, [], String(src));
  }
  assert.deepEqual(run("http://127.0.0.1:8787/static/js/first-paint.js", "core:classic").links, []);
});
