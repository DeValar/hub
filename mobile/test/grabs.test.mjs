import assert from "node:assert/strict";
import { test } from "node:test";

import { grabs, inWait, script, settled, wait } from "../e2e/grabs.mjs";

test("the device's loop grabs into its folder, numbered, each between two lines of its log", () => {
  const s = script("/data/local/tmp/x", 16, 8);
  assert.match(s, /log -t HubE2E "grab \$n from"; screencap \/data\/local\/tmp\/x\/\$n\.raw; log -t HubE2E "grab \$n to"/);
  assert.match(s, /while \[ \$n -lt 16 \] && \[ \$\(date \+%s\) -lt \$end \]/);
  assert.match(s, /end=\$\(\( \$\(date \+%s\) \+ 8 \)\)/);
});

// a `logcat -v monotonic -s HubWindow:I HubE2E:I` dump as the device prints it
const LOG = [
  "--------- beginning of main",
  "  1233.900  9001  9001 I HubE2E  : grab 0 from",
  "  1234.012  4242  4242 I HubWindow: state (ok) in 120 ms",
  "  1234.217  4242  4242 I HubWindow: a wait starts, its words in 3000 ms",
  "  1234.700  9001  9001 I HubE2E  : grab 0 to",
  "  1235.060  9001  9001 I HubE2E  : grab 1 from",
  "  1235.300  4242  4242 I HubWindow: the window is on the screen",
  "  1235.400  9001  9001 I HubE2E  : grab 1 to",
  "  1235.650  9001  9001 I HubE2E  : grab 2 from",
  "  1236.020  9001  9001 I HubE2E  : grab 2 to",
  "  1236.300  9001  9001 I HubE2E  : grab 3 from",
  "  1236.900  9001  9001 I HubE2E  : grab 3 to",
  "  1237.150  9001  9001 I HubE2E  : grab 4 from",
  "  1237.180  4242  4242 I HubWindow: a wait starts, its words in 3000 ms",
].join("\n");

test("the grabs, the count's start and the window's first frame read from one dump, on its clock", () => {
  assert.deepEqual(grabs(LOG), [{ n: 0, from: 1233.9, to: 1234.7 }, { n: 1, from: 1235.06, to: 1235.4 },
    { n: 2, from: 1235.65, to: 1236.02 }, { n: 3, from: 1236.3, to: 1236.9 }]);   // grab 4 never ended: left out
  assert.deepEqual(wait(LOG), { start: 1234.217, shown: 1235.3 });   // the first of each
  assert.deepEqual(wait("--------- beginning of main\n  1.000  1  1 I HubWindow: kept screen in 9 ms\n"), { start: null, shown: null });
  assert.deepEqual(grabs(""), []);
});

test("a grab counts once the window is on the screen and only if it ended before the words could come", () => {
  const w = { start: 100, shown: 101.2 };
  const list = [
    { n: 0, from: 100.3, to: 100.9 },    // the count runs, the window not drawn yet: the shell's list may be there
    { n: 1, from: 101.2, to: 101.8 },
    { n: 2, from: 102.4, to: 102.94 },   // ends 60 ms before the words: inside, with the margin
    { n: 3, from: 102.5, to: 102.97 },   // within the log's margin of the words: left out
    { n: 4, from: 103.2, to: 103.6 },    // the words may be there
  ];
  const inside = inWait(list, w, 3000);
  assert.deepEqual(inside.map((g) => g.n), [1, 2]);
  // only a grab well after the window's first frame may say the skeleton is missing: its first moment may still show
  // the list, on a slow stand longer
  assert.deepEqual(settled(inside, w).map((g) => g.n), [2]);
  assert.deepEqual(settled([{ n: 1, from: 101.9, to: 102.1 }], w), []);
});

test("a window that comes late in the count leaves fewer grabs, none counted after LATE", () => {
  // the count starts at the attach; the window's first frame 2.5 s later on a loaded stand
  const w = { start: 50, shown: 52.5 };
  const list = [];
  for (let n = 0, t = 49.8; n < 16; n++, t += 0.6) list.push({ n, from: +t.toFixed(2), to: +(t + 0.35).toFixed(2) });
  const inside = inWait(list, w, 3000);
  assert.ok(inside.every((g) => g.from >= 52.5 && g.to <= 52.95));
  assert.equal(settled(inside, w).length, 0);   // nothing there may call the skeleton missing: at worst a skip
});
