// The core joins the parts of a line with a comma, not with a middle dot (the owner's rule); Clean reads those commas where it
// restyles a part of the line: the number on a filter tab, the stopwatch of the "working" row, the size of the conversation
// under the field, the "Reply" mark, the short placeholder. clean.js and clean.css are read as text.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const DIR = path.join(import.meta.dirname, "..", "..", "modules", "web", "static", "clean");
const js = fs.readFileSync(path.join(DIR, "clean.js"), "utf8");
const css = fs.readFileSync(path.join(DIR, "clean.css"), "utf8");
const body = (from, upto) => js.slice(js.indexOf(from), js.indexOf(upto, js.indexOf(from)));

test("a filter tab is split on the space before the number: \"All 38\" is the word and the badge", () => {
  const src = body("const splitTabs", "\n  };");
  const lit = /const m = (\/.*\/[a-z]*)\.exec\(b\.textContent/.exec(src);
  assert.ok(lit, "the split is a regular expression on the tab's text");
  const re = new Function(`return ${lit[1]}`)();
  assert.deepEqual(re.exec("All 38").slice(1), ["All", "38"]);
  assert.deepEqual(re.exec("Now 3").slice(1), ["Now", "3"]);
  assert.deepEqual(re.exec("Active chats 12").slice(1), ["Active chats", "12"], "a word of several words stays whole");
  assert.equal(re.exec("All"), null, "no number — nothing to split");
});

test("on a right-to-left page the number comes isolated and the tab is still split: the word, not the marks, stays", () => {
  const src = body("const splitTabs", "\n  };");
  const re = new Function(`return ${/const m = (\/.*\/[a-z]*)\.exec\(b\.textContent/.exec(src)[1]}`)();
  const FSI = String.fromCharCode(0x2068), PDI = String.fromCharCode(0x2069), RLM = String.fromCharCode(0x200f), LRI = String.fromCharCode(0x2066);
  // i18n.js wraps each substituted value of a right-to-left page: first strong isolate, the number, pop
  assert.deepEqual(re.exec(`الكل ${FSI}2${PDI}`).slice(1), ["الكل", "2"]);
  assert.deepEqual(re.exec(`الكل${RLM} ${LRI}38${PDI}`).slice(1), ["الكل", "38"], "direction marks around the gap");
  assert.equal(re.exec(`الكل ${FSI}${PDI}`), null, "an isolate with no number — nothing to split");
});

test("the working row and the line under the field take the comma as the sign of a part, not a dot", () => {
  const src = body("const separators", "\n  };");
  assert.match(src, /startsWith\(", "\)/, "the stopwatch part starts with a comma");
  assert.match(src, /slice\(2\)/);
  assert.match(src, /endsWith\(", "\)/, "the size of the conversation ends with one");
  assert.match(src, /slice\(0, -2\)/);
  assert.match(js, /const sep = \(\) => hub\.el\("span", "clean-sep"\);/, "the mark is drawn by CSS, it has no character");
  assert.match(css, /html\.th-clean \.clean-sep::before \{ content: "·"; \}/, "a middle dot");
  assert.doesNotMatch(css, /\.clean-sep[^{]*\{[^}]*width: 1px/, "no thin line");
  assert.match(css, /--c-destructive-faint: color-mix\(in srgb, var\(--destructive\) 50%, transparent\)/, "the dot of a red line: the red at half strength");
  assert.match(css, /html\.th-clean :is\(\.row\.working, \.status\) \.clean-sep \{ color: var\(--c-t3\); \}/, "the dot of a gray line is --c-t3, paler than the text");
  assert.match(css, /html\.th-clean \.status \{ --dot-color: var\(--c-t3\); --dot-opacity: 1; \}/, "the marks before the parts of the line under the field read these two");
  assert.match(css, /\.status \.stat-ctx\[data-level="high"\] \.clean-sep \{ color: var\(--c-destructive-faint\); \}/);
});

test("the comma before \"Reply\" is the node the theme hides", () => {
  assert.match(js, /dot\.nodeValue === ", "\) dot\.replaceWith\(hub\.el\("span", "clean-dot", ", "\)\)/);
  assert.match(css, /\.reply-box > \.meta > \.clean-dot \{ display: none; \}/);
});

test("the short placeholder drops the core's \"(hold Space to record)\", whatever the language", () => {
  const src = body("const shortHint", "\n  };");
  assert.match(src, /web\.voice\.space_hint/, "the phrase comes from the same catalog key as the core's");
  assert.match(src, /ph\.endsWith\(tail\)/);
  assert.doesNotMatch(src, /split\(/, "no cutting at a separator character");
});

test("no selector of the theme puts a pseudo-element inside :is() or :where(): the browser drops it without an error and the rule never applies", () => {
  const bad = css.split("\n").filter((l) => /:(is|where)\([^)]*::?(before|after)\b/.test(l.replace(/\/\*.*?\*\//g, "")));
  assert.deepEqual(bad, []);
});
