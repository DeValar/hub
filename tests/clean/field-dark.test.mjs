// The message field in dark Clean sits one step lighter than the feed and has no border: the card was the same #1c1c1f as the
// feed, so its edge showed only by the shadow (1.08:1). Light Clean keeps the card color. No browser: read as text.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const DIR = path.join(import.meta.dirname, "..", "..", "modules", "web", "static", "clean");
const css = fs.readFileSync(path.join(DIR, "clean.css"), "utf8");
const palette = fs.readFileSync(path.join(DIR, "palette.css"), "utf8");
const dark = palette.split(":root.th-clean.th-clean-dark")[1].split("}")[0];
const darkBackground = /--background: (#[0-9a-f]{6})/i.exec(dark)?.[1];
const darkCard = /--card: (#[0-9a-f]{6})/i.exec(dark)?.[1];
const field = /--c-field-bg: light-dark\(([^,]+), (#[0-9a-f]{6})\)/i.exec(css);

test("the field fill is a light-dark token: the card in light, #2c2c2e in dark", () => {
  assert.ok(field, "--c-field-bg is a light-dark pair");
  assert.equal(field[1], "var(--card)", "light keeps the card color");
  assert.equal(field[2].toLowerCase(), "#2c2c2e");
  assert.notEqual(field[2].toLowerCase(), darkBackground, "dark: not the feed color");
  assert.notEqual(field[2].toLowerCase(), darkCard, "dark: not the card color");
});

test("the composer takes the token, keeps the shadow and has no border", () => {
  const rule = /^html\.th-clean \.composer \{([^}]*)\}/m.exec(css)?.[1];
  assert.ok(rule, "the .composer rule is found");
  assert.match(rule, /background: var\(--c-field-bg\)/);
  assert.match(rule, /box-shadow: var\(--c-field\)/);
  assert.match(rule, /border: 0/);
});

test("no composer rule takes its fill from the card: the field's states keep the field color", () => {
  const rules = [...css.matchAll(/^[ \t]*(html\.th-clean (?:form)?\.composer[^{]*)\{([^}]*)\}/gm)];
  assert.ok(rules.length > 10, "the composer rules are found");
  const bad = rules.filter(([, , body]) => /background[^;]*var\(--card\)/.test(body)).map(([, sel]) => sel.trim());
  assert.deepEqual(bad, []);
});

test("the shadow token is the one it was", () => {
  assert.match(css, /--c-field: 0 0 2px light-dark\(#18181b12, #00000066\), 0 2px 4px light-dark\(#18181b0a, #0000004d\), 0 8px 20px light-dark\(#18181b1f, #00000080\);/);
});

test("the tokens tab over the field is the field color in dark and the old fill in light", () => {
  const tab = /--c-tab-fill: light-dark\((rgb\([^)]*\)), var\(--c-field-bg\)\)/.exec(css);
  assert.ok(tab, "--c-tab-fill is a light-dark pair whose dark side is --c-field-bg");
  const fill = /--c-fill: light-dark\((rgb\([^)]*\))/.exec(css)?.[1];
  assert.equal(tab[1], fill, "light keeps the tab fill it had");
  const tabRules = [...css.matchAll(/^[ \t]*html\.th-clean \.dock \.status > \.stat-left \{([^}]*)\}/gm)].map((m) => m[1]).filter((b) => /background:/.test(b));
  assert.equal(tabRules.length, 2, "the plain and the blurred background of the tab");
  for (const body of tabRules) {
    assert.match(body, /linear-gradient\(var\(--c-tab-fill\), var\(--c-tab-fill\)\)/);
    assert.doesNotMatch(body, /var\(--c-fill\)/);
  }
});

test("the field has no rim in dark: focus, flash and drag edges go through a token that is transparent there", () => {
  const edge = /--c-field-edge: light-dark\(var\(--c-line-strong\), transparent\)/.exec(css);
  assert.ok(edge, "--c-field-edge is the grey frame in light and transparent in dark");
  const states = [...css.matchAll(/^[ \t]*html\.th-clean form\.composer(?::focus-within|\.flash|\.dragging)\s*\{([^}]*)\}/gm)].map((m) => m[1]);
  assert.equal(states.length, 3, "focus, flash and dragging rules");
  for (const body of states) {
    assert.match(body, /var\(--c-field-edge\)/);
    assert.doesNotMatch(body, /var\(--c-line-strong\)/, "no light frame colour in the state rules");
    assert.doesNotMatch(body, /inset/, "no inset highlight");
  }
});

test("no composer rule outlines or insets the field with a light colour", () => {
  const rules = [...css.matchAll(/^[ \t]*(html\.th-clean (?:form)?\.composer(?:[:.][\w-]+)*)\s*\{([^}]*)\}/gm)];
  const bad = rules.filter(([, , body]) => /outline:\s*(?!none|0\b)/.test(body) || /box-shadow:[^;]*\binset\b/.test(body)).map(([, sel]) => sel);
  assert.deepEqual(bad, []);
});

test("the field in focus and after a file was added is one step lighter in dark: a fill, not only a transparent edge", () => {
  const focus = /--c-field-focus: light-dark\(var\(--c-field-bg\), (#[0-9a-f]{6})\)/i.exec(css);
  assert.ok(focus, "--c-field-focus is the field color in light and a lighter step in dark");
  assert.equal(focus[1].toLowerCase(), "#3a3a3c");
  assert.notEqual(focus[1].toLowerCase(), field[2].toLowerCase(), "dark: the focus fill differs from the idle fill");
  const states = [...css.matchAll(/^[ \t]*html\.th-clean form\.composer(?::focus-within|\.flash)\s*\{([^}]*)\}/gm)].map((m) => m[1]);
  assert.equal(states.length, 2, "focus and flash rules");
  for (const body of states) assert.match(body, /background: var\(--c-field-focus\)/);
});
