import assert from "node:assert/strict";
import { test } from "node:test";

import { frame, ink, loading, words } from "../e2e/ink.mjs";

// a raw screen capture as `adb exec-out screencap` gives it: a header, then RGBA pixels painted by `paint(x, y)`
function capture(w, h, paint, { colourSpace = true, format = 1 } = {}) {
  const head = colourSpace ? 16 : 12;
  const b = Buffer.alloc(head + w * h * 4);
  b.writeUInt32LE(w, 0); b.writeUInt32LE(h, 4); b.writeUInt32LE(format, 8);
  if (colourSpace) b.writeUInt32LE(1, 12);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const [r, g, bl] = paint(x, y);
    const i = head + (y * w + x) * 4;
    b[i] = r; b[i + 1] = g; b[i + 2] = bl; b[i + 3] = 255;
  }
  return b;
}

// the skeleton.json colours: the ground, a plate (6% black over it), the sweep's light (half white over a plate)
const LIGHT = { ground: [241, 241, 243], plate: [227, 227, 229], sweep: [241, 241, 242] };
const DARK = { ground: [18, 18, 20], plate: [37, 37, 39], sweep: [46, 46, 48] };
const W = 120, H = 200;
const plates = (c) => (x, y) => (y % 20 < 10 && x > 10 && x < 110 ? (x % 30 < 8 ? c.sweep : c.plate) : c.ground);
const name = (c, ink) => (x, y) => (y >= 96 && y < 104 && x >= 40 && x < 80 ? ink : plates(c)(x, y));

test("the skeleton's plates and sweep are no words, light and dark", () => {
  for (const c of [LIGHT, DARK]) {
    const f = frame(capture(W, H, plates(c)));
    assert.equal(ink(f), 0);
    assert.equal(words(f), false);
  }
});

test("the hub's name over the plates is words, light and dark", () => {
  assert.equal(words(frame(capture(W, H, name(LIGHT, [0x1c, 0x1c, 0x1e])))), true);
  assert.equal(words(frame(capture(W, H, name(DARK, [0xee, 0xee, 0xf0])))), true);
  assert.ok(ink(frame(capture(W, H, name(LIGHT, [0x30, 0x30, 0x32])))) >= 40, "the letters' core, a little off the ink");
});

test("the system bars' icons at the screen's edges are not words", () => {
  const bars = (x, y) => (y < 20 || y >= 180 ? [0x1c, 0x1c, 0x1e] : LIGHT.ground);
  assert.equal(words(frame(capture(W, H, bars))), false);
});

test("the loading screen is told from the shell's list and from a blank or black frame, light and dark", () => {
  for (const c of [LIGHT, DARK]) {
    assert.equal(loading(frame(capture(W, H, plates(c)))), true);
    assert.equal(loading(frame(capture(W, H, name(c, c === LIGHT ? [0x1c, 0x1c, 0x1e] : [0xee, 0xee, 0xf0])))), true, "with its words");
    assert.equal(loading(frame(capture(W, H, () => c.ground))), false, "its ground alone, no plates");
  }
  // the shell's list on Android: rows on #fff / #1c1c1f, its separators and text
  const list = (bg, ink) => (x, y) => (y % 20 === 0 ? [227, 227, 229] : y % 20 < 6 && x < 60 ? ink : bg);
  assert.equal(loading(frame(capture(W, H, list([255, 255, 255], [0x1c, 0x1c, 0x1e])))), false);
  assert.equal(loading(frame(capture(W, H, list([0x1c, 0x1c, 0x1f], [0xee, 0xee, 0xf0])))), false);
  assert.equal(loading(frame(capture(W, H, () => [0, 0, 0]))), false);
  assert.equal(loading(frame(capture(W, H, () => [255, 255, 255]))), false);
});

test("a capture with the old header (no colour space) reads the same; another format or size is refused", () => {
  assert.equal(words(frame(capture(W, H, name(LIGHT, [0x1c, 0x1c, 0x1e]), { colourSpace: false }))), true);
  assert.throws(() => frame(capture(W, H, plates(LIGHT), { format: 4 })), /format 4/);
  assert.throws(() => frame(capture(W, H, plates(LIGHT)).subarray(0, 500)), /not a raw screen capture/);
});

test("RGBX_8888 (format 2) reads as RGBA_8888; an empty or cut capture says it is not one", () => {
  const f = frame(capture(W, H, name(LIGHT, [0x1c, 0x1c, 0x1e]), { format: 2 }));
  assert.equal(words(f), true);
  assert.equal(loading(frame(capture(W, H, plates(DARK), { format: 2 }))), true);
  for (const b of [Buffer.alloc(0), Buffer.alloc(7)]) assert.throws(() => frame(b), /not a raw screen capture: \d+ bytes, less than its header/);
});
