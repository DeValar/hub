// The hub's status bands in Clean: the link strip, the setup band above it and the restart band are one family. clean.css and the
// page's code are read as text (the look itself is checked on a stand with the link cut, light and dark, 1440 and 390).
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const STATIC = path.join(import.meta.dirname, "..", "..", "modules", "web", "static");
const css = fs.readFileSync(path.join(STATIC, "clean", "clean.css"), "utf8");
const core = fs.readFileSync(path.join(STATIC, "css", "accounts.css"), "utf8");
const api = fs.readFileSync(path.join(STATIC, "js", "api.js"), "utf8");
const setup = fs.readFileSync(path.join(STATIC, "js", "setup.js"), "utf8");
const rule = (sel) => {
  const at = css.indexOf(sel + " {");
  assert.ok(at >= 0, `${sel} is in clean.css`);
  return css.slice(at, css.indexOf("}", at));
};

test("the waiting band (a restart for an update) has a tone of its own, not the window's gray", () => {
  assert.doesNotMatch(css, /\.setupbar\[data-level="progress"\] \{[^}]*background: var\(--muted\)/, "--muted is the page's own gray: the band merged with it");
  assert.match(rule("html.th-clean .setupbar"), /var\(--c-busy-bg\)/, "every level but a failure takes the busy tint");
});

test("the strip in the session list is for a phone: a wide window shows the banner of the chat only", () => {
  assert.match(css, /@media \(min-width: 761px\) \{ html\.th-clean \.connection-side\.on \{ display: none; \} \}/);
  assert.doesNotMatch(css, /:is\(main > \.banner, \.connection-side\)\[title\]\.on \{ display: flex/, "the flex row of the theme must not switch the strip on");
  assert.match(css, /html\.th-clean main > \.banner\[title\]\.on \{ display: flex;/);
  assert.match(css, /@media \(max-width: 760px\) \{\s*html\.th-clean \.connection-side\[title\]\.on \{ display: flex;/, "on a phone it is a row: the text and the Retry button at the right end");
});

test("under a setup band the connection banner goes on in the band's tone, without a corner or a second line of the same words", () => {
  const sel = "html.th-clean main > .top:has(> .setupbar:not([hidden])) ~ .banner.on[data-conn]";
  const body = rule(sel);
  assert.match(body, /border-radius: 0/);
  assert.match(body, /var\(--c-busy-bg\)/);
  assert.match(css, /\.setupbar\[data-level="fail"\]:not\(\[hidden\]\)\) ~ \.banner\.on\[data-conn\] \{ background: var\(--c-alert-tint\); \}/);
  assert.match(api, /classList\.toggle\("hub-down", !ok\)/, "the page says the link is down");
  assert.match(setup, /band\.why === t\("web\.api\.no_answer"\)\) why\.dataset\.link = ""/, "the band marks its \"the hub did not answer\" line");
  assert.match(core, /\.hub-down \.setupbar-why\[data-link\] \{ display: none; \}/);
});
