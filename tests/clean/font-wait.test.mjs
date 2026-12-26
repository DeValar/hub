// A measurement made while a font loads is made again once the font is in (clean/fontwait.js), and never in a chain of
// microtasks: WebKit can leave document.fonts.ready fulfilled while a font loads (it started in the turn another one ended),
// and "ready, then look again" stopped the whole page of the phone app: the outline of the list stayed for good.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fontWait } from "../../modules/web/static/clean/fontwait.js";

const pause = (ms) => new Promise((ok) => setTimeout(ok, ms));
const webkit = () => ({ status: "loading", ready: Promise.resolve() });   // fulfilled, and a font still loads

test("the page goes on while a font loads, and measures once more when it is in", async () => {
  const fonts = webkit();
  let runs = 0;
  const fit = () => { runs++; if (runs > 1000) fonts.status = "loaded"; wait(); };   // the way topFit asks: at the end of every fit
  const wait = fontWait(() => fit(), fonts);
  fit(); fit();   // two fits while it loads: one wait
  await pause(350);   // timers run: the page is not held
  assert.equal(runs, 2, "nothing is measured again while the font is on its way");
  fonts.status = "loaded";
  await pause(250);
  assert.equal(runs, 3, "once, when it is in");
  await pause(250);
  assert.equal(runs, 3, "and nothing waits any more");
});

test("no font on its way: nothing waits", async () => {
  let runs = 0;
  fontWait(() => runs++, { status: "loaded" })();
  fontWait(() => runs++, undefined)();
  await pause(250);
  assert.equal(runs, 0);
});

test("a font that never comes is looked for by a timer, and the fit is made again after 10 seconds, not at every look", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let runs = 0;
  const wait = fontWait(() => { runs++; wait(); }, webkit());
  wait();
  for (let i = 0; i < 99; i++) t.mock.timers.tick(100);
  assert.equal(runs, 0);
  t.mock.timers.tick(100);
  assert.equal(runs, 1);
  for (let i = 0; i < 100; i++) t.mock.timers.tick(100);
  assert.equal(runs, 2);
});

test("nothing else on the page waits for a font by a promise that may be fulfilled too early", () => {
  const web = path.join(import.meta.dirname, "..", "..", "modules", "web");
  const files = fs.globSync("{static,bundled}/**/*.js", { cwd: web }).filter((f) => !f.includes("vendor"));
  assert.ok(files.length > 100, files.length);
  const by = files.filter((f) => /fonts\??\.ready/.test(fs.readFileSync(path.join(web, f), "utf8").replace(/^\s*\/\/.*$/gm, "")));
  // these two ask it once per page or per field, and what follows waits for a frame
  assert.deepEqual(by.map((f) => f.split(path.sep).join("/")).sort(), ["static/clean/fit.js", "static/js/countsfit.js"]);
});
