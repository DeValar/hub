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

const SOURCES = {
  ios: probe("ios/App/App/Hub/HubWindow.swift", "static let stateProbe ="),
  android: probe("android/app/src/main/java/com/icons8/hub/mobile/hubview/HubWindow.kt", "const val STATE_PROBE ="),
};

// a page: `dot` — the connection mark's state (null: no #conn at all), `snap` — html[data-snap] (undefined: no attribute)
const ask = (src, { signin = false, dot = "wait", cache = false, snap } = {}) => vm.runInNewContext(src, {
  document: {
    querySelector: (sel) => (sel.includes("/signin") ? (signin ? {} : null) : dot === null ? null : { dataset: { s: dot } }),
    documentElement: {
      classList: { contains: (c) => c === "from-cache" && cache },
      hasAttribute: (a) => a === "data-snap" && snap !== undefined,
      dataset: { snap },
    },
  },
});

test("both windows ask the page the same", () => {
  assert.equal(SOURCES.ios, SOURCES.android);
});

for (const [os, src] of Object.entries(SOURCES)) {
  test(`${os}: the list from the first snapshot is what the screen waits for, not the stream's opening`, () => {
    // this hub's page: the attribute is there from the start, empty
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

  test(`${os}: the sign-in form, the kept screen and a page without #conn are as they were`, () => {
    assert.equal(ask(src, { signin: true, dot: "wait", snap: "" }), "signin");
    assert.equal(ask(src, { dot: "wait", cache: true, snap: "" }), "cached");
    assert.equal(ask(src, { dot: null }), "old");
  });
}
