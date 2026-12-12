// The message field in Clean (both themes) is the card's color at rest and in focus; in focus, in the flash after a file is added and
// in a drag its edge is the neutral --c-line-strong frame, drawn by box-shadow (a dash border in a drag). The tokens tab over the field
// takes the tabs' grey --c-fill. No browser: read as text.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const DIR = path.join(import.meta.dirname, "..", "..", "modules", "web", "static", "clean");
const css = fs.readFileSync(path.join(DIR, "clean.css"), "utf8");

test("the composer is the card with the shadow token and no border", () => {
  const rule = /^html\.th-clean \.composer \{([^}]*)\}/m.exec(css)?.[1];
  assert.ok(rule, "the .composer rule is found");
  assert.match(rule, /background: var\(--card\)/);
  assert.match(rule, /box-shadow: var\(--c-field\)/);
  assert.match(rule, /border: 0/);
});

test("no field tokens of the lighter dark field are left", () => {
  assert.doesNotMatch(css, /--c-field-(?:bg|edge|focus)/);
  assert.doesNotMatch(css, /#2c2c2e|#3a3a3c/i);
});

test("the shadow token is the one it was", () => {
  assert.match(css, /--c-field: 0 0 2px light-dark\(#18181b12, #00000066\), 0 2px 4px light-dark\(#18181b0a, #0000004d\), 0 8px 20px light-dark\(#18181b1f, #00000080\);/);
});

test("the tokens tab over the field is the tabs' grey fill", () => {
  assert.match(css, /--c-tab-fill: var\(--c-fill\);/);
  const tabRules = [...css.matchAll(/^[ \t]*html\.th-clean \.dock \.status > \.stat-left \{([^}]*)\}/gm)].map((m) => m[1]).filter((b) => /background:/.test(b));
  assert.equal(tabRules.length, 2, "the plain and the blurred background of the tab");
  for (const body of tabRules) assert.match(body, /linear-gradient\(var\(--c-tab-fill\), var\(--c-tab-fill\)\)/);
});

test("the field's edge in focus, flash and drag is the line-strong frame", () => {
  const states = [...css.matchAll(/^[ \t]*html\.th-clean form\.composer(?::focus-within|\.flash|\.dragging)\s*\{([^}]*)\}/gm)].map((m) => m[1]);
  assert.equal(states.length, 3, "focus, flash and dragging rules");
  for (const body of states) {
    assert.match(body, /var\(--c-line-strong\)/);
    assert.doesNotMatch(body, /inset/, "no inset highlight");
    assert.doesNotMatch(body, /background: var\(--c-field/, "the fill does not change");
  }
  const rest = /^html\.th-clean \.composer \{([^}]*)\}/m.exec(css)[1];
  assert.doesNotMatch(rest, /--c-line-strong/, "no edge at rest");
});

test("no composer rule takes its fill from a field token: the states keep the card", () => {
  const rules = [...css.matchAll(/^[ \t]*(html\.th-clean (?:form)?\.composer[^{]*)\{([^}]*)\}/gm)];
  assert.ok(rules.length > 10, "the composer rules are found");
  const bad = rules.filter(([, , body]) => /background[^;]*var\(--c-field/.test(body)).map(([, sel]) => sel.trim());
  assert.deepEqual(bad, []);
});
