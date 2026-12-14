import assert from "node:assert/strict";
import { test } from "node:test";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

// The loading screen of the hub's window (iOS and Android) asks the page what state it is in. The one probe is written
// in both sources; this test takes it out of each and runs it on a stand-in of the page
const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.join(here, "..");

function probe(file, head) {
  const lines = fs.readFileSync(path.join(root, file), "utf8").split("\n");
  const at = lines.findIndex((l) => l.includes(head));
  assert.ok(at >= 0, `${head} is in ${file}`);
  let text = "";
  for (let i = at; i < lines.length; i++) {
    for (const m of lines[i].matchAll(/"((?:[^"\\]|\\.)*)"/g)) text += m[1].replace(/\\(.)/g, "$1");
    if (lines[i].trimEnd().endsWith('})()"')) return text;
  }
  throw new Error(`the end of the probe in ${file}`);
}

const IOS = "ios/App/App/Hub/HubWindow.swift", ANDROID = "android/app/src/main/java/com/icons8/hub/mobile/hubview/HubWindow.kt";
const SOURCES = {
  ios: probe(IOS, "static let stateProbe ="),
  android: probe(ANDROID, "const val STATE_PROBE ="),
};
const KEPT = {
  ios: probe(IOS, "static let keptProbe ="),
  android: probe(ANDROID, "const val KEPT_PROBE ="),
};

// a page: `dot` — the connection mark's state (null: no #conn at all), `snap` — html[data-snap] (undefined: no attribute),
// `state` — html[data-hub-state], the page's word to the app (undefined: no attribute, a page of an earlier hub)
const ask = (src, { signin = false, dot = "wait", cache = false, snap, state } = {}) => vm.runInNewContext(src, {
  document: {
    querySelector: (sel) => (sel.includes("/signin") ? (signin ? {} : null) : dot === null ? null : { dataset: { s: dot } }),
    documentElement: {
      classList: { contains: (c) => c === "from-cache" && cache },
      hasAttribute: (a) => a === "data-snap" && snap !== undefined,
      getAttribute: (a) => (a === "data-hub-state" && state !== undefined ? state : null),
      dataset: { snap },
    },
  },
});

test("both windows ask the page the same", () => {
  assert.equal(SOURCES.ios, SOURCES.android);
  assert.equal(KEPT.ios, KEPT.android);
});

for (const [os, src] of Object.entries(SOURCES)) {
  test(`${os}: a page of this hub says its state itself, whatever its marks say`, () => {
    assert.equal(ask(src, { state: "" }), "wait", "on, empty: not there yet");
    assert.equal(ask(src, { state: "off" }), "off");
    assert.equal(ask(src, { state: "cached" }), "cached");
    assert.equal(ask(src, { state: "ok" }), "ok");
    assert.equal(ask(src, { state: "signin" }), "signin");
    assert.equal(ask(src, { state: "a-later-word" }), "ok", "a word of a later page: the page is there");
    assert.equal(ask(src, { state: "old" }), "ok");
    // a redesign moved or dropped the marks: the moment stays the page's word
    assert.equal(ask(src, { state: "", dot: null }), "wait", "no #conn on a page that says it is not there yet");
    assert.equal(ask(src, { state: "", dot: "ok", snap: "1" }), "wait", "the marks are not read");
    assert.equal(ask(src, { state: "ok", dot: "wait", snap: "" }), "ok");
    assert.equal(ask(src, { state: "", signin: true }), "wait", "a form on a page that says it is not there yet");
  });

  test(`${os}: an earlier hub's page (no state) — the list from the first snapshot is what the screen waits for, not the stream's opening`, () => {
    // the hub before the state: data-snap is there from the start, empty
    assert.equal(ask(src, { dot: "ok", snap: "" }), "wait", "the stream opened, the snapshot has not come");
    assert.equal(ask(src, { dot: "wait", snap: "" }), "wait");
    assert.equal(ask(src, { dot: "off", snap: "" }), "off");
    assert.equal(ask(src, { dot: "ok", snap: "1" }), "ok");
    assert.equal(ask(src, { dot: "wait", snap: "1" }), "ok", "the list is drawn: the page says so, whatever its status line says");
    assert.equal(ask(src, { dot: "off", snap: "1" }), "ok", "a dropped stream after the list: the list is there");
  });

  test(`${os}: a page of an earlier hub (no attribute) goes by the connection mark, as it did`, () => {
    assert.equal(ask(src, { dot: "ok" }), "ok");
    assert.equal(ask(src, { dot: "warn" }), "ok");
    assert.equal(ask(src, { dot: "wait" }), "wait");
    assert.equal(ask(src, { dot: "off" }), "off");
  });

  test(`${os}: an earlier hub's sign-in form, kept screen and a page without #conn are as they were`, () => {
    assert.equal(ask(src, { signin: true, dot: "wait", snap: "" }), "signin");
    assert.equal(ask(src, { dot: "wait", cache: true, snap: "" }), "cached");
    assert.equal(ask(src, { dot: null }), "old");
  });
}

for (const [os, src] of Object.entries(KEPT)) {
  test(`${os}: the kept screen — the page's state, or html.from-cache on an earlier hub's page`, () => {
    assert.equal(ask(src, { state: "cached" }), true);
    for (const state of ["", "off", "ok", "signin"]) assert.equal(ask(src, { state, cache: true }), false, state);
    assert.equal(ask(src, { cache: true }), true);
    assert.equal(ask(src, {}), false);
  });
}
