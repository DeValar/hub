// A session paused by a limit: the core cut its turn by an account limit (snapshot limit_cut {ts, resets}) and continues it by
// itself when the window resets. In Clean the row keeps its status dot, and the tooltip, the pill in the chat head and the second
// line of the detailed list (before the preview, which stays) say "Paused" (the tooltip adds why) — not when it resumes: every
// paused session of one account resumes at the same moment, and the time would repeat in every row. No browser: the pure part is
// rows.js; the rules of clean.css, the wiring in clean.js and the strings of the catalogs are read as text.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const ROOT = path.join(import.meta.dirname, "..", "..");
const DIR = path.join(ROOT, "modules", "web", "static", "clean");
const { pausedByLimit, pausedPill, pausedPrev, pauseTitle, PAUSE } = await import(pathToFileURL(path.join(DIR, "rows.js")).href);
const css = fs.readFileSync(path.join(DIR, "clean.css"), "utf8");
const js = fs.readFileSync(path.join(DIR, "clean.js"), "utf8");
const cut = (state = "idle", resets = 1800000000) => ({ name: "infra", state, limit_cut: { ts: 1799990000, resets } });

test("paused: a turn cut by a limit that the core will continue by itself", () => {
  assert.equal(pausedByLimit({ name: "api", state: "idle", limit_cut: null }), false);
  assert.equal(pausedByLimit({ name: "api", state: "idle" }), false);
  assert.equal(pausedByLimit(undefined), false);
  for (const state of ["idle", "parked"]) assert.equal(pausedByLimit(cut(state)), true, state);
});

test("no pause where the core will not continue it by the clock, or the session already works", () => {
  for (const state of ["busy", "starting", "asleep", "closed", "held", "failed", "absent"]) {
    assert.equal(pausedByLimit(cut(state)), false, state);
  }
});

test("a paused session that waits for the owner keeps its own status: the red of the dialog, not a grey Paused", () => {
  assert.equal(pausedByLimit(cut("dialog")), false);
  assert.equal(pausedByLimit({ ...cut("idle"), status: "waiting" }), false);
  assert.equal(pausedByLimit({ ...cut("idle"), waiting: { text: "which branch?", ts: 1799990001 } }), false);
  assert.equal(pausedByLimit({ ...cut("idle"), attention: { ts: 1799990001 } }), false);
  // and should a pause mark meet an alert pill anyway, the alert wins: the grey rule stands after it at the same specificity
  const alert = css.indexOf('html.th-clean main > .head .pill:is([data-s="dialog"], [data-s="failed"])');
  const grey = css.indexOf("html.th-clean main > .head .pill[data-clean-pause] {");
  assert.ok(alert > 0 && grey > alert, "the pause rule comes after the alert rule");
});

test("the pill in the head reads Paused only over the session's own state, not over what the core shows instead", () => {
  assert.equal(pausedPill(cut("idle"), "idle"), true);
  assert.equal(pausedPill(cut("parked"), "parked"), true);
  assert.equal(pausedPill(cut("idle"), "busy"), false);      // its executors work, or its conversation is being compacted
  assert.equal(pausedPill(cut("asleep"), "stopped"), false);
  assert.equal(pausedPill(cut("idle"), undefined), false);   // not the state pill at all
  assert.equal(pausedPill(undefined, "idle"), false);
  // the state pill is the one right after the name: a plugin's pill before the name is not taken for it
  assert.match(js, /document\.querySelector\("main > \.head h2 \+ \.pill"\)/);
  assert.doesNotMatch(js, /querySelector\("main > \.head \.pill"\)/);
});

test("the row tooltip keeps the core's caption under the pause line; only the plain state word goes", () => {
  const tip = "Paused · Hit the usage limit";
  assert.deepEqual(pauseTitle(tip, "idle", "idle"), [tip]);
  assert.deepEqual(pauseTitle(tip, "2 helpers · build 3 min", "idle"), [tip, "2 helpers · build 3 min"]);   // background work
  assert.deepEqual(pauseTitle(tip, "parked", undefined), [tip, "parked"]);                                    // a parked one
  assert.deepEqual(pauseTitle(undefined, "idle", undefined), ["idle"]);                                       // not paused: as it was
  assert.deepEqual(pauseTitle(undefined, undefined, undefined), []);
  assert.match(js, /\.\.\.pauseTitle\(r\.dataset\.cleanPauseTip, lb, r\.dataset\.cleanPausePlain\)/);
});

test("taking the mark off gives the pill back what it had: a label or a tooltip of someone else is not removed", () => {
  const off = js.slice(js.indexOf("const unPausePill = "), js.indexOf("const unPause = "));
  assert.match(js, /pauseWas\.set\(pill, \[pill\.getAttribute\("aria-label"\), pill\.getAttribute\("title"\)\]\)/);
  assert.match(off, /was\[i\] === null\) pill\.removeAttribute\(a\); else pill\.setAttribute\(a, was\[i\]\)/);
  assert.doesNotMatch(off, /pill\.removeAttribute\("(title|aria-label)"\)/, "no unconditional removal");
});

test("the page says that it is paused, not when it resumes: no time, whether the reset is known or not", () => {
  assert.equal(pausedByLimit(cut("idle", null)), true);
  assert.equal(pausedByLimit(cut("idle", 0)), true);
  assert.deepEqual(Object.keys(PAUSE).sort(), ["paused", "why"]);
  assert.equal(PAUSE.paused, "Paused");
  const marks = js.slice(js.indexOf("const pauseMarks = "), js.indexOf("const unPausePill = "));
  assert.ok(marks.length > 0 && marks.length < 2000, "the pause marks are one short block");
  assert.doesNotMatch(marks, /resets|until|toLocale|Short/, "no resume time on the page");
  assert.doesNotMatch(js, /cleanPauseShort|pause_at|pause_tomorrow|pause_on/, "no resume-time words or keys");
  assert.doesNotMatch(css, /data-clean-pause-short/, "no phone-only time in the head");
});

test("the detailed list puts Paused before the preview: the session's last answer stays readable", () => {
  assert.equal(pausedPrev("Paused", "Tests pass on the branch"), "Paused · Tests pass on the branch");
  assert.equal(pausedPrev("Paused", ""), "Paused");   // no answer yet — the word alone
  assert.equal(pausedPrev("", "Tests pass on the branch"), "Tests pass on the branch");   // not paused — the preview as it was
  assert.equal(pausedPrev(undefined, undefined), "");
});

test("the row keeps its status and its dot; the pill in the chat head reads Paused in the quiet grey of the other states", () => {
  assert.doesNotMatch(css, /\.srow\[data-clean-pause\]/, "no rule redraws a paused row: its dot stays as it is");
  const rule = css.match(/main > \.head \.pill\[data-clean-pause\] \{([^}]*)\}/)?.[1] || "";
  assert.match(rule, /color: var\(--c-t2\)/, "grey text, as sleeping and closed — not the green of idle");
  assert.match(rule, /background: var\(--c-fill\)/);
  assert.match(css, /main > \.head \.pill\[data-clean-pause\]::after \{ content: attr\(data-clean-pause\)/);
  assert.doesNotMatch(css, /\.pill\[data-clean-pause\]::before/, "no pause icon");
});

test("clean.js marks the rows and the head on every redraw and takes the marks off with the theme", () => {
  assert.match(js, /const sweep = \(\) => \{[\s\S]{0,200}pauseMarks\(\); rowTitles\(\)/);
  assert.match(js, /unPause\(\)/);
  assert.match(js, /prev = pausedPrev\(r\.dataset\.cleanPause, d\.prev\)/);   // the second line of the detailed list
  assert.match(js, /pill\.setAttribute\("aria-label", paused\)/);
});

test("the words come from the catalogs: English, Russian and Spanish have them, the resume-time keys are gone", () => {
  const keys = ["web.clean.paused", "web.clean.pause_why"], gone = ["web.clean.pause_at", "web.clean.pause_tomorrow", "web.clean.pause_on"];
  for (const k of keys) assert.match(js, new RegExp(`T\\("${k.replace(/\./g, "\\.")}"`), k);
  for (const lang of ["en", "ru", "es"]) {
    const cat = JSON.parse(fs.readFileSync(path.join(ROOT, "i18n", `${lang}.json`), "utf8"));
    const msgs = cat.messages || cat;
    for (const k of keys) assert.ok(msgs[k], `${lang}: ${k}`);
    for (const k of gone) assert.equal(msgs[k], undefined, `${lang}: ${k}`);
  }
});
