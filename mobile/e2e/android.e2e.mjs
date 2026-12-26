// The phone app end to end on an Android emulator (spec d3121706 §11): a stand of the hub's page, the hub's end of the
// channel (test/fakehub.py), the test build of the app, and the paths a person takes — pairing by a link, the window
// over the channel, the launch secret, the hub's key changed, a push shown, tapped and taken away, unpairing.
//
//   HUB_E2E_SERIAL=emulator-5560 HUB_E2E_APK=dist/mobile/hub-…-e2e.apk node --test --test-concurrency=1 e2e/
//
// The APK is `tools/package/mobile.py android --e2e`: the release as R8 shrinks it, with a test build's doors, so that
// what R8 removes or renames breaks a test here, not a phone.
//
// Without HUB_E2E_SERIAL the tests skip. The emulator is the caller's (only `adb -s <serial>`: others may run theirs).
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";

import * as pixels from "./ink.mjs";
import * as views from "./views.mjs";
import * as grab from "./grabs.mjs";
import { filesStep } from "./files.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const core = path.join(here, "..", "..");
const SERIAL = process.env.HUB_E2E_SERIAL;
const APK = process.env.HUB_E2E_APK;
const PKG = "com.icons8.hub.mobile";
// the emulator's own private address of this machine's loopback (its NAT's alias), built from numbers: private
// addresses are not written as text in the tests
const EMULATOR_HOST = [10, 0, 2, 2].join(".");
const ROUTE = "abcdefghijklmnopqrstuvwxyz";
const S = "s1.example.test";
const skip = !SERIAL || !APK ? "HUB_E2E_SERIAL and HUB_E2E_APK name the emulator and the test build" : false;
const PERF = !!process.env.HUB_E2E_PERF;
// HUB_E2E_EARLIER_HUB=<a core's tree of before html[data-hub-state]> (e.g. `git archive` of an earlier release): the
// stand's page, Files and hub (fakehub.py, its sign-in form) run from there — an earlier hub's page, whose state the window
// reads from the page's marks, at the same moments. Its fakehub.py takes this run's flags: a tree of 14.12 or later
const EARLIER_HUB = !!process.env.HUB_E2E_EARLIER_HUB;
const HUB_CORE = process.env.HUB_E2E_EARLIER_HUB || core;
if (EARLIER_HUB && !fs.existsSync(path.join(HUB_CORE, "modules", "web", "server.py"))) {
  throw new Error(`HUB_E2E_EARLIER_HUB names a core's tree, not ${HUB_CORE}`);
}
const STATE = "document.documentElement.getAttribute('data-hub-state')";
const ANDROID = process.env.ANDROID_HOME || path.join(os.homedir(), ".cache", "hub-mobile", "android-sdk");
const PYLIB = path.join(os.homedir(), ".hub-core", "pylib");

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const adb = (...a) => execFileSync(path.join(ANDROID, "platform-tools", "adb"), ["-s", SERIAL, ...a], { encoding: "utf8" });
const procs = [];
let tmp, web, files, hubPort, devtools, pin, token, windowPort;

function freePort() {
  return new Promise((res) => {
    const s = net.createServer().listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(p)); });
  });
}

function start(cmd, args, env, log) {
  const p = spawn(cmd, args, { cwd: HUB_CORE, env: { ...process.env, ...env }, stdio: ["ignore", fs.openSync(log, "w"), fs.openSync(log, "a")] });
  procs.push(p);
  return p;
}

async function until(what, fn, ms = 20000) {
  const t0 = Date.now();
  for (;;) {
    try {
      const v = await fn();
      if (v) return v;
    } catch { /* not yet */ }
    if (Date.now() - t0 > ms) throw new Error(`timed out: ${what}`);
    await sleep(250);
  }
}

// the DevTools of the app's WebViews (a test build only): evaluate in the page whose URL contains `match`
async function cdp(match, expression, ms = 15000, userGesture = false) {
  const targets = await (await fetch(`http://127.0.0.1:${devtools}/json`, { signal: AbortSignal.timeout(5000) })).json();
  const t = targets.find((x) => x.type === "page" && x.url.includes(match));
  if (!t) throw new Error(`no page ${match}: ${targets.map((x) => x.url)}`);
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  // a page that navigates or closes mid-call never answers: every wait has its end
  const late = (what) => new Promise((_, j) => setTimeout(() => j(new Error(`cdp ${what}: no answer in ${ms} ms`)), ms));
  try {
    await Promise.race([new Promise((r, j) => { ws.onopen = r; ws.onerror = j; }), late("open")]);
    ws.send(JSON.stringify({ id: 1, method: "Runtime.evaluate", params: { expression, awaitPromise: true, returnByValue: true, userGesture } }));
    var d = await Promise.race([new Promise((r) => { ws.onmessage = (m) => { const x = JSON.parse(m.data); if (x.id === 1) r(x); }; }), late("evaluate")]);
  } finally {
    ws.close();
  }
  if (d.result.exceptionDetails) throw new Error(JSON.stringify(d.result.exceptionDetails).slice(0, 300));
  return d.result.result.value;
}

async function relaunch() {
  adb("shell", "am", "force-stop", PKG);
  adb("shell", "monkey", "-p", PKG, "-c", "android.intent.category.LAUNCHER", "1");
  const pid = await until("the app's process", () => adb("shell", "pidof", PKG).trim());
  try { adb("forward", "--remove", `tcp:${devtools}`); } catch { /* none yet */ }
  adb("forward", `tcp:${devtools}`, `localabstract:webview_devtools_remote_${pid}`);
  await until("the shell", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
}

// the hub's QR (the audit, 08.12): https://<hub-connect host>/pair#… — the stand's host is the build's default
// (pair.hub.test, app/build.gradle), approved for the app as App Links verify a real one; old — the app's own scheme
function pairLink(t = token, old = false) {
  const q = `v=1&s=${S}&r=${ROUTE}&k=${pin}&t=${t}&n=Stand&dial=127.0.0.1:${hubPort}`;
  return old ? `icons8-hub://pair?${q}` : `https://pair.hub.test/pair#${q}`;
}

// a link as the system hands it over: no package named — the system picks the app the link belongs to
function view(link) {
  adb("shell", "am", "start", "-a", "android.intent.action.VIEW", "-c", "android.intent.category.BROWSABLE", "-d", `'${link}'`);
}

const note = () => cdp("localhost", "document.querySelector('.note')?.textContent");
// the question to pair is the system's own alert (@capacitor/dialog): read and answered through UI Automator; a build
// without the plugin draws it in the page (.ask, #pair-yes), read through the page
function uiDump() {
  adb("shell", "uiautomator", "dump", "/sdcard/hub-ui.xml");
  return adb("shell", "cat", "/sdcard/hub-ui.xml");
}
const node = (xml, id) => xml.match(new RegExp(`<node [^>]*?text="([^"]*)" resource-id="[^"]*:id/${id}"[^>]*?bounds="\\[(\\d+),(\\d+)\\]\\[(\\d+),(\\d+)\\]"`));
async function asked() {
  const drawn = await cdp("localhost", "document.querySelector('.ask')?.textContent");
  if (drawn) return drawn;
  return node(uiDump(), "alertTitle")?.[1]?.replace(/&quot;/g, '"').replace(/&amp;/g, "&") || undefined;
}
async function sayYes() {
  if (await cdp("localhost", "!!document.getElementById('pair-yes')")) return cdp("localhost", "document.getElementById('pair-yes').click()");
  const b = node(uiDump(), "button1");   // the alert's positive button
  assert.ok(b, "the system's question has its yes");
  adb("shell", "input", "tap", String((+b[2] + +b[4]) >> 1), String((+b[3] + +b[5]) >> 1));
}

function seal(kind, key, body = "") {
  return execFileSync("python3", [path.join(here, "..", "test", "seal_push.py"), tmp, kind, key, body],
    { env: { ...process.env, PYTHONPATH: PYLIB }, encoding: "utf8" }).trim();
}

function push(h) {
  adb("shell", "am", "broadcast", "-a", "com.icons8.hub.mobile.TEST_PUSH", "-n", `${PKG}/.push.PushTestReceiver`,
    "--es", "kind", "alert", "--es", "h", h);
}

const banners = (key) => adb("shell", "dumpsys", "notification", "--noredact").split("\n")
  .filter((l) => l.includes(`tag=${ROUTE}|${key}`)).length;

before(async () => {
  if (skip) return;
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), "hub-mobile-e2e-"));
  [web, files, hubPort, devtools] = [await freePort(), await freePort(), await freePort(), await freePort()];
  const [directWeb, directFiles] = [await freePort(), await freePort()];
  token = Buffer.from(crypto.getRandomValues(new Uint8Array(16))).toString("base64url");
  for (const d of ["state", "cfg"]) fs.mkdirSync(path.join(tmp, d));
  fs.writeFileSync(path.join(tmp, "cfg", "hub.json"), "{}");
  // a busy hub for the page's measurements (HUB_E2E_PERF=1): 20 sessions, a feed of 500 turns
  if (PERF) execFileSync("python3", [path.join(here, "..", "test", "perf_seed.py"), path.join(tmp, "state")], { cwd: core });
  const hubEnv = { HUB_WEB_PORT: String(web), HUB_FILES_PORT: String(files), HUB_STATE_DIR: path.join(tmp, "state"),
    HUB_CONFIG_DIR: path.join(tmp, "cfg"), HUB_CONFIG: path.join(tmp, "cfg", "hub.json"), HUB_NO_STATS: "1", HUB_SESSION: "" };
  start("python3", ["-m", "modules.web.server"], hubEnv, path.join(tmp, "page.log"));
  start("python3", ["-m", "modules.files.server"], hubEnv, path.join(tmp, "files-server.log"));   // the hub's Files (their sheet)
  start("python3", [path.join(HUB_CORE, "mobile", "test", "fakehub.py"), "--listen", `127.0.0.1:${hubPort}`, "--web", String(web),
    "--files", String(files), "--route", ROUTE, "--s", S, "--dir", tmp, `--pair-token=${token}`, "--name", "Stand hub",   // "=": a token may begin with "-"
    // the hub's direct port at home, kept out of hello (no-direct) but for its own test: the others go by the service
    "--direct", `${EMULATOR_HOST},${directWeb},${directFiles}`],
  {}, path.join(tmp, "fakehub.log"));
  fs.writeFileSync(path.join(tmp, "no-direct"), "");
  pin = await until("the stand's pin", () => JSON.parse(fs.readFileSync(path.join(tmp, "fakehub.log"), "utf8").split("\n")[0]).k);
  await until("the page", async () => (await fetch(`http://127.0.0.1:${web}/`)).ok);
  adb("reverse", `tcp:${hubPort}`, `tcp:${hubPort}`);
  adb("uninstall", PKG);   // a clean app: no hubs, no seen links
  adb("install", APK);
  adb("shell", "pm", "grant", PKG, "android.permission.POST_NOTIFICATIONS");
  adb("shell", "pm", "grant", PKG, "android.permission.RECORD_AUDIO");
  // the stand's link host has no assetlinks.json to verify: approved by hand, as verification would
  adb("shell", "pm", "set-app-links", "--package", PKG, "STATE_APPROVED", "pair.hub.test");
  await relaunch();
});

after(() => {
  for (const p of procs) p.kill();
  if (SERIAL && hubPort) { try { adb("reverse", "--remove", `tcp:${hubPort}`); } catch { /* gone */ } }
});

test("pairing by a link asks first, then pairs over the pinned channel", { skip, timeout: 120000 }, async () => {
  // the audit (08.12): a pairing link of the app's own scheme from outside is not taken — any app may claim a scheme
  adb("shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", `'${pairLink(token, true)}'`, PKG);
  assert.match(await until("refused", note), /came from outside the app/);
  assert.equal(await asked(), undefined, "no question to pair from it");
  const t0 = Date.now();
  view(pairLink());   // the hub's https link, the system picks the app
  const ask = await until("the question", asked);
  const t1 = Date.now();
  assert.match(ask, /Stand/);
  assert.equal(fs.existsSync(path.join(tmp, "paired.json")), false, "nothing paired before the yes");
  await sayYes();
  assert.match(await until("paired", async () => /Stand hub/.test(await note() || "") && await note()), /Stand hub/);
  // the machine's part of the code's life (keys.PAIR_FOR): the link to the question, the yes to paired
  console.log(`HUBE2E pairing: link to question ${t1 - t0} ms, yes to paired ${Date.now() - t1} ms`);
  const paired = JSON.parse(fs.readFileSync(path.join(tmp, "paired.json"), "utf8"));
  assert.match(paired.device, /^[a-z2-7]{26}$/);
  assert.match(paired.os, /^Android /);
  // paired — the hub's window at once, no tap on its name in the list (spec §4); back — the list
  await until("the window opened by itself", windowPage);
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("the window closed", async () => !(await windowPage()));
});

// the hub's page in its window, styled — what "the hub opens" means for the pairing tests
async function hubOpens() {
  await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
  const port = await until("the window", async () => (await windowPage()).split(":")[2]?.replace(/\D.*$/, ""));
  const sheets = await until("the page styled", () => cdp(`127.0.0.1:${port}`, "document.styleSheets.length").then((n) => n > 5 && n));
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("the window closed", async () => !(await windowPage()));
  return sheets;
}

// each hub its own colour (spec: the phone gives them out and keeps them): the list's tiles, the dot at the head of the hub's page
// (window.__hubAppColor, a script of the window) and the dots in the menu of hubs the page's switcher opens
test("hubs wear the colours the phone gave them: the list, the page's switcher, the menu of hubs", { skip, timeout: 180000 }, async () => {
  const before = await cdp("localhost", "JSON.stringify([localStorage.getItem('hubs.v1'), localStorage.getItem('hubs.colors.v1')])");
  try {
    // two more hubs on the phone (by address: nothing to open, the window offers them in its menu); the shell draws the list again
    await cdp("localhost", `(() => { const h = JSON.parse(localStorage.getItem('hubs.v1')); h.push(
      { id: "home-lab", name: "Home lab", address: "http://203.0.113.9:8787" }, { id: "docs", name: "Docs hub", address: "http://203.0.113.10:8787" });
      localStorage.setItem('hubs.v1', JSON.stringify(h)); location.reload(); return 1; })()`);
    const tiles = () => cdp("localhost", `JSON.stringify([...document.querySelectorAll('.hubrow')].map((r) => [r.querySelector('.hub').textContent,
      getComputedStyle(r.querySelector('.hubicon')).backgroundColor]))`);
    const list = JSON.parse(await until("three hubs listed", async () => { const t = await tiles(); return JSON.parse(t).length === 3 && t; }));
    assert.equal(new Set(list.map((r) => r[1])).size, 3, `three colours: ${JSON.stringify(list)}`);
    await shots("hubs-list");
    const kept = JSON.parse(await cdp("localhost", "localStorage.getItem('hubs.colors.v1')"));
    assert.ok(["docs", "home-lab", ROUTE].every((id) => id in kept), JSON.stringify(kept));
    const rgb = (hex) => `rgb(${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(", ")})`;
    await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
    const port = await until("the window", async () => (await windowPage()).split(":")[2]?.replace(/\D.*$/, ""));
    const win = `127.0.0.1:${port}`;
    await until("the page's switcher", () => cdp(win, "!!document.getElementById('hub-switch')"));
    assert.equal(await cdp(win, "window.__hubAppColor"), kept[ROUTE], "the window's script has this hub's colour");
    const dot = await until("the dot", () => cdp(win, "(() => { const d = document.querySelector('.hub-switch-dot');" +
      " return d && !d.hidden && d.checkVisibility() ? getComputedStyle(d).backgroundColor : ''; })()"));
    assert.equal(dot, rgb(kept[ROUTE]), "the dot at the head of the page is the colour of the list's tile");
    assert.equal(dot, list.find((r) => r[0] === "Stand hub")[1]);
    await shots("hubs-head");
    await cdp(win, "document.getElementById('hub-switch').click()", 15000, true);   // the page asks the app for its menu of hubs
    const names = await until("the menu", () => { const x = uiDump(); return ["Stand hub", "Home lab", "Docs hub", "Add a hub"].every((n) => x.includes(`text="${n}"`)) && x; });
    assert.ok(names);
    await shots("hubs-menu");
    adb("shell", "input", "keyevent", "KEYCODE_BACK");   // the menu
    await sleep(700);
    // the window: the list (a back may be spent on the menu's dismissal on a slow emulator: asked again until it is gone)
    await until("the window closed", async () => { if (await windowPage()) { adb("shell", "input", "keyevent", "KEYCODE_BACK"); await sleep(1500); } return !(await windowPage()); }, 30000);
  } finally {   // the other tests find the phone as it was: one hub
    const [hubs, colors] = JSON.parse(before);
    await cdp("localhost", `(() => { localStorage.setItem('hubs.v1', ${JSON.stringify(hubs)});
      ${colors === null ? "localStorage.removeItem('hubs.colors.v1')" : `localStorage.setItem('hubs.colors.v1', ${JSON.stringify(colors)})`}; location.reload(); return 1; })()`).catch(() => {});
  }
});

// the audit (08.12): pairing again dropped the working key first — a spent or expired QR, a network gone, and the
// phone that worked had no key left. Now the new key waits beside the old one until the hub's answer is kept
test("pairing again with a spent code keeps the pairing that works", { skip, timeout: 120000 }, async () => {
  view(pairLink());   // its code was used by the first pairing: the hub says no
  await until("the question", asked);
  await sayYes();
  assert.match(await until("refused", async () => /used or expired/.test(await note() || "") && await note()), /used or expired/);
  assert.ok(await hubOpens(), "the hub as it was: its page over the old key");
});

test("paired again with a new code: the new key takes over", { skip, timeout: 120000 }, async () => {
  const before = JSON.parse(fs.readFileSync(path.join(tmp, "paired.json"), "utf8")).device;
  const token2 = Buffer.from(crypto.getRandomValues(new Uint8Array(16))).toString("base64url");
  fs.writeFileSync(path.join(tmp, "pair-again"), token2);   // a new QR on the hub
  view(pairLink(token2));
  await until("the question", asked);
  await sayYes();
  await until("the window opened by itself", windowPage);
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("the window closed", async () => !(await windowPage()));
  const after = JSON.parse(fs.readFileSync(path.join(tmp, "paired.json"), "utf8")).device;
  assert.match(after, /^[a-z2-7]{26}$/);
  assert.notEqual(after, before, "a new device key");
  assert.ok(await hubOpens(), "the hub's page over the new key");
});

// the audit (08.12): without the WebView's profiles every hub's window shares one store of cookies and storage —
// with two hubs paired neither opens and the shell says how to fix it; with one there is nobody to share it with
test("a WebView without profiles: two hubs — none opens and the shell says to update it; one hub — it opens", { skip, timeout: 120000 }, async () => {
  const other = "b".repeat(26);
  const sh = (cmd) => adb("shell", "run-as", PKG, "sh", "-c", `'${cmd}'`);
  sh(`touch files/e2e-no-multi-profile && mkdir -p files/hubs/${other} && echo ${"d".repeat(26)} > files/hubs/${other}/device`);
  try {
    await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
    assert.match(await until("said", async () => /too old/.test(await note() || "") && await note()), /too old/);
    assert.match(await cdp("localhost", "document.getElementById('update-webview')?.href"), /^https:\/\/play\.google\.com\/store\/apps\/details\?id=com\.google\.android\.webview$/);
    assert.equal(await windowPage(), "", "no hub's window");
    sh(`rm -r files/hubs/${other}`);
    assert.ok(await hubOpens(), "one hub: it opens");
  } finally {
    sh(`rm -rf files/e2e-no-multi-profile files/hubs/${other}`);
  }
});

// the owner (08.12): back on the phone after a while, the page showed an old state as the live one — its stream's
// connection was gone without a word (the hub's pings never reach a page's script). The proxy ends a stream silent
// past its limit (45 s; the e2e's 6 s); the page says it is reconnecting and gets a whole snapshot with a new stream
test("a stream the network dropped without a word: the page says so, reconnects and gets the state now", { skip, timeout: 120000 }, async () => {
  const sh = (cmd) => adb("shell", "run-as", PKG, "sh", "-c", `'${cmd}'`);
  // above the hub's ping (every 15 s): only the silenced stream ends, the live ones keep going
  sh("echo 20 > files/e2e-stream-silence");
  try {
    await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
    const port = await until("the window", async () => (await windowPage()).split(":")[2]?.replace(/\D.*$/, ""));
    await until("the page live", () => cdp(`127.0.0.1:${port}`, "document.querySelector('#conn .dot')?.dataset.s").then((s) => s === "ok" || s === "warn"));
    // what the connection light goes through from here
    await cdp(`127.0.0.1:${port}`, `(() => { const d = document.querySelector('#conn .dot'); window.__dots = [d.dataset.s];
      new MutationObserver(() => window.__dots.push(d.dataset.s)).observe(d, { attributes: true }); return 1; })()`);
    const streams = () => fs.readFileSync(path.join(tmp, "requests.log"), "utf8").split("\n").filter((l) => l.includes("GET /api/stream")).length;
    const before = streams();
    fs.writeFileSync(path.join(tmp, "silent-streams"), String(Date.now()));   // the open stream goes silent, its connection stays
    execFileSync("python3", [path.join(here, "..", "test", "perf_seed.py"), path.join(tmp, "state"), "--add", "fresh-01"], { cwd: core });
    const t0 = Date.now();
    // (the app's keeper of the stream may hold a connection opened before the silence above was set: its own 45 s)
    await until("a new stream", () => streams() > before, 75000);
    const took = Date.now() - t0;
    const dots = await until("live again", () => cdp(`127.0.0.1:${port}`, "window.__dots").then((d) => /ok|warn/.test(d.at(-1)) && d));
    console.log(`HUBE2E stale stream: a new one after ${took} ms, the light ${dots.join(" > ")}`);
    assert.ok(dots.includes("off"), `the page said it was not connected meanwhile: ${dots}`);
    const last = fs.readFileSync(path.join(tmp, "requests.log"), "utf8").split("\n").filter((l) => l.includes("GET /api/stream")).at(-1);
    assert.match(last, /^200 /, "the new stream answered: it starts with a whole snapshot");
  } finally {
    sh("rm -f files/e2e-stream-silence");
    adb("shell", "input", "keyevent", "KEYCODE_BACK");
    await until("the window closed", async () => !(await windowPage()));
  }
});

// the hub's window on the screen: its page's address among the app's WebViews (none — the list alone). A window left
// for the list lives on hidden (its page is still among them): only a visible page counts
async function windowPage() {
  const t = await (await fetch(`http://127.0.0.1:${devtools}/json`, { signal: AbortSignal.timeout(5000) })).json();
  for (const u of t.filter((x) => x.type === "page").map((x) => x.url).filter((u) => u.startsWith("http://127.0.0.1:"))) {
    const port = u.split(":")[2].replace(/\D.*$/, "");
    if (await cdp(`127.0.0.1:${port}`, "document.visibilityState", 3000).catch(() => "") === "visible") return u;
  }
  return "";
}

// HUB_E2E_SHOTS=<folder>: the screen as it is, named by the system's scheme (the design pass's pictures: a run with
// `cmd uimode night yes` set before it gives the dark ones — a window takes its colours when it is made)
async function shots(name) {
  const dir = process.env.HUB_E2E_SHOTS;
  if (!dir) return;
  await sleep(800);
  const night = /yes/.test(adb("shell", "cmd", "uimode", "night")) ? "dark" : "light";
  fs.writeFileSync(path.join(dir, `${name}-${night}.png`), execFileSync(path.join(ANDROID, "platform-tools", "adb"),
    ["-s", SERIAL, "exec-out", "screencap", "-p"], { maxBuffer: 64 << 20 }));
}

// a window's page on the screen, whatever its address — an error page of the WebView too (the shell's is not one)
async function anyWindowPage() {
  const t = await (await fetch(`http://127.0.0.1:${devtools}/json`, { signal: AbortSignal.timeout(5000) })).json();
  for (const u of t.filter((x) => x.type === "page" && !x.url.includes("localhost")).map((x) => x.url)) {
    if (await cdp(u, "document.visibilityState", 3000).catch(() => "") === "visible") return u;
  }
  return "";
}

// the hub's window ends for good (as when its channel fails): its next open is a new window — hello, loading screen
const fresh = () => cdp("localhost", `Capacitor.Plugins.HubView.close({ id: "${ROUTE}", drop: true }).then(() => 1)`);
// a debug build's window as before anything was kept: no kept document, no first screen of the page's own
const sh = (cmd) => adb("shell", "run-as", PKG, "sh", "-c", `'${cmd}'`);
async function nothingKept(run) {
  sh("touch files/e2e-nothing-kept");
  try {
    await fresh();
    await run();
  } finally {
    sh("rm -f files/e2e-nothing-kept");
  }
}

test("started again with one hub paired, the app opens it by itself; back — the list", { skip, timeout: 120000 }, async () => {
  await relaunch();
  await until("the only hub's window", windowPage, 30000);
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("the window closed", async () => !(await windowPage()));
});

test("the hub's window: no bridge, the page whole over mutual TLS, the launch secret guards the loopback", { skip, timeout: 120000 }, async () => {
  await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
  const port = await until("the window", async () => {
    const t = await (await fetch(`http://127.0.0.1:${devtools}/json`)).json();
    return t.map((x) => x.url).find((u) => u.startsWith("http://127.0.0.1:"))?.split(":")[2].replace(/\D.*$/, "");
  });
  const page = await until("the page styled", () => cdp(`127.0.0.1:${port}`, `(async () => ({
    sheets: document.styleSheets.length,
    bad: performance.getEntriesByType("resource").filter(e => e.responseStatus >= 400).map(e => e.name.replace(location.origin, "") + " " + e.responseStatus),
    bridge: [typeof window.Capacitor, typeof window.webkit, typeof window.androidBridge],
    secure: isSecureContext, files: String(window.__hubFilesOrigin) }))()`).then((v) => v.sheets > 5 && v));
  page.stranger = await cdp(`127.0.0.1:${port}`, `fetch(location.origin + "/", { credentials: "omit" }).then(r => r.status)`);
  assert.deepEqual(page.bad, []);
  assert.deepEqual(page.bridge, ["undefined", "undefined", "undefined"]);
  assert.equal(page.secure, true);
  assert.match(page.files, /^http:\/\/127\.0\.0\.1:\d+$/);
  assert.equal(page.stranger, 403, "a request without the launch secret");
  const mic = await cdp(`127.0.0.1:${port}`, `navigator.mediaDevices.getUserMedia({audio: true}).then(s => (s.getTracks().forEach(t => t.stop()), "ok"), e => e.name)`);
  assert.equal(mic, "ok");
  const cam = await cdp(`127.0.0.1:${port}`, `navigator.mediaDevices.getUserMedia({video: true}).then(() => "granted", e => e.name)`);
  assert.equal(cam, "NotAllowedError");
  windowPort = port;
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
});

// the hub opened again comes on the same origin (the port the shell keeps, taken again though the last window's
// connections linger) — so the page's files come from the WebView's cache, not again over the channel — and none of
// the WebView's idle connections still reaches the closed window's proxy
test("opened again: the same origin, the page's files from the cache", { skip, timeout: 120000 }, async () => {
  assert.ok(windowPort, "the window's test ran first");
  await fresh();   // a new window, not the one kept alive
  await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
  const port = await until("the window", async () => {
    const t = await (await fetch(`http://127.0.0.1:${devtools}/json`)).json();
    return t.map((x) => x.url).find((u) => u.startsWith("http://127.0.0.1:"))?.split(":")[2].replace(/\D.*$/, "");
  });
  assert.equal(port, windowPort, "the same port as the first window");
  const page = await until("the page styled", () => cdp(`127.0.0.1:${port}`, `(() => {
    const r = performance.getEntriesByType("resource").filter((e) => e.name.includes("/static/v/"));
    return { sheets: document.styleSheets.length, at: location.protocol, statics: r.length,
      cached: r.filter((e) => e.transferSize === 0 && e.decodedBodySize > 0).length };
  })()`).then((v) => (v.sheets > 5 || !["http:", "about:"].includes(v.at)) && v));   // (about:blank — not loaded yet)
  assert.equal(page.at, "http:", "the page, not an error page");
  // (most, not all: the first window lived under a second, some of its files were still on their way)
  assert.ok(page.statics > 5 && page.cached > page.statics / 2, `from the cache: ${JSON.stringify(page)}`);
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
});

// a tester on a slow network (11.12): back in the list and into the hub again — or to another hub and back — went
// "Connecting…", "Loading the hub…" every time: the window was destroyed with its page. Now it lives on hidden: the same
// page comes back as it was (a mark set on it is still there), with no hello and no load
test("back to the list and into the hub again: the same page, not loaded again", { skip, timeout: 120000 }, async () => {
  await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
  const port = await until("the window", async () => (await windowPage()).split(":")[2]?.replace(/\D.*$/, ""));
  await until("the page live", () => cdp(`127.0.0.1:${port}`, "['ok', 'warn'].includes(document.querySelector('#conn .dot')?.dataset.s)"));
  if (EARLIER_HUB) assert.equal(await cdp(`127.0.0.1:${port}`, STATE), null, "an earlier hub's page has no word of its own");
  else await until("the page's own word: the list is there", () => cdp(`127.0.0.1:${port}`, STATE).then((s) => s === "ok"));
  const born = await cdp(`127.0.0.1:${port}`, "(window.__stay = 7, performance.timeOrigin)");
  await cdp("localhost", "Capacitor.Plugins.HubView.close().then(() => 1)");   // the list, as the back gesture leaves
  await until("the window off the screen", async () => !(await windowPage()));
  const hellos = () => fs.readFileSync(path.join(tmp, "requests.log"), "utf8").split("\n").filter((l) => l.includes("/api/app/hello")).length;
  const before = hellos();
  const t0 = Date.now();
  await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
  await until("the window again", windowPage, 10000, );
  const took = Date.now() - t0;
  const page = await cdp(`127.0.0.1:${port}`, "({ stay: window.__stay, born: performance.timeOrigin, seen: document.visibilityState })");
  console.log(`HUBE2E back into the hub: ${took} ms`);
  assert.deepEqual(page, { stay: 7, born, seen: "visible" }, "the page as it was, not loaded again");
  assert.equal(hellos(), before, "no hello: the window was there");
  assert.ok(!/Loading the hub|Connecting|Getting the hub/.test(screen()), "no loading screen");
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
});

// the same tester: every start of the app waited for the hub before showing anything. Now the app answers the page's
// document and strings from the phone and the page draws the hub as it was last seen — with the hub out of reach too —
// saying it is connecting; the hub back, the live state replaces it
test("started again with the hub out of reach: the hub as last seen, then live once it answers", { skip, timeout: 180000 }, async () => {
  await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
  const port = await until("the window", async () => (await windowPage()).split(":")[2]?.replace(/\D.*$/, ""));
  await until("the page live", () => cdp(`127.0.0.1:${port}`, "['ok', 'warn'].includes(document.querySelector('#conn .dot')?.dataset.s)"));
  const title = await cdp(`127.0.0.1:${port}`, "document.title");
  adb("shell", "input", "keyevent", "KEYCODE_HOME");   // hidden: the page writes down what it shows
  await sleep(6000);                                    // (the WebView's storage reaches the disk a few seconds after)
  adb("reverse", "--remove", `tcp:${hubPort}`);         // the hub out of reach
  try {
    const t0 = Date.now();
    await relaunch();   // the last hub opens by itself
    const p2 = await until("the window", async () => (await windowPage()).split(":")[2]?.replace(/\D.*$/, ""), 30000);
    const kept = await until("the kept hub on the screen", () => cdp(`127.0.0.1:${p2}`,
      `document.documentElement.classList.contains('from-cache') && ({ title: document.title, rows: document.querySelectorAll('[data-session], .srow, .feed [data-key]').length, s: document.querySelector('#conn .dot')?.dataset.s, state: ${STATE} })`), 30000);
    console.log(`HUBE2E first screen with no hub: ${Date.now() - t0} ms`);
    assert.equal(kept.title, title);
    assert.ok(kept.rows > 0, `the list as it was: ${JSON.stringify(kept)}`);
    assert.notEqual(kept.s, "ok", "not said to be live");
    // "cached" from the page's own copy; "kept" from the app's keeper of the stream (spec d3626933 §2.2)
    if (EARLIER_HUB) assert.equal(kept.state, null, "an earlier hub's page has no word of its own");
    else assert.ok(["cached", "kept"].includes(kept.state), `the page's own word: ${kept.state}`);
    await until("the loading screen gone", () => !/Loading the hub|Connecting|Getting the hub/.test(screen()), 15000);
    adb("reverse", `tcp:${hubPort}`, `tcp:${hubPort}`);   // the hub back
    await until("live", () => cdp(`127.0.0.1:${p2}`, "!document.documentElement.classList.contains('from-cache') && ['ok', 'warn'].includes(document.querySelector('#conn .dot')?.dataset.s)"), 90000);
  } finally {
    adb("reverse", `tcp:${hubPort}`, `tcp:${hubPort}`);
  }
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
});

// the app killed in the background (spec d3626933 §1, probes C and D: a cold start at the hub's root — the chat and
// the reading place gone, the draft kept where it was not seen): the app's own store of the page's data brings back
// the chat that was open, the row the reader was at (by its key) and so the draft in its field
const TOP_ROW = `(() => { const f = document.querySelector('main .feed'); if (!f) return null; const top = f.getBoundingClientRect().top;
  for (const n of f.querySelectorAll('[data-key]:not(.md *)')) { const r = n.getBoundingClientRect(); if (r.bottom > top) return [n.dataset.key, Math.round(r.top - top)]; }
  return null; })()`;
const FIELD = "[...document.querySelectorAll('main textarea')].find((x) => x.getClientRects().length)";
// the stand's hub opened (by itself, or from the list) and live: -> its window's port
async function liveWindow() {
  await relaunch();
  if (!(await until("the only hub's window", windowPage, 15000).catch(() => ""))) {
    await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
  }
  const p = await openWindow();
  await until("live", () => cdp(`127.0.0.1:${p}`, "['ok', 'warn'].includes(document.querySelector('#conn .dot')?.dataset.s)"), 60000);
  return p;
}
// the system takes the app's process in the background (as the app itself: adbd need not be root)
async function kill() {
  adb("shell", "input", "keyevent", "KEYCODE_HOME");
  await sleep(1000);
  adb("shell", "run-as", PKG, "kill", "-9", adb("shell", "pidof", PKG).trim());
}
// started again from the launcher, its WebView's devtools forwarded anew
async function startAgain() {
  await sleep(2000);
  adb("shell", "monkey", "-p", PKG, "-c", "android.intent.category.LAUNCHER", "1");
  const pid = await until("the app's process", () => adb("shell", "pidof", PKG).trim(), 30000);
  try { adb("forward", "--remove", `tcp:${devtools}`); } catch { /* none */ }
  adb("forward", `tcp:${devtools}`, `localabstract:webview_devtools_remote_${pid}`);
}
const openWindow = () => until("the window", async () => (await windowPage()).split(":")[2]?.replace(/\D.*$/, ""), 40000);
// back to the list for the tests after (back steps through the page's addresses first)
const backToList = () => until("back in the list", async () => {
  if (await windowPage()) adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await sleep(800);
  return !(await windowPage());
}, 30000);
test("killed in the background: the app comes back to the chat, the reading place and the draft", { skip, timeout: 300000 }, async () => {
  execFileSync("python3", [path.join(here, "..", "test", "perf_seed.py"), path.join(tmp, "state"), "--feed", "pier", "--turns", "40"], { cwd: core });
  const p = await liveWindow();
  await cdp(`127.0.0.1:${p}`, "location.hash = '#/s/pier'; 1");
  await until("the feed", () => cdp(`127.0.0.1:${p}`, "document.querySelectorAll('main .feed [data-key]').length").then((n) => n > 20), 30000);
  await sleep(1500);
  await cdp(`127.0.0.1:${p}`, "(() => { const f = document.querySelector('main .feed'); f.scrollTop = Math.round(f.scrollHeight * 0.4); f.dispatchEvent(new Event('scroll')); return 1; })()");
  await sleep(800);
  // typed as a person types (insertText fires the field's input)
  await cdp(`127.0.0.1:${p}`, `(() => { const t = ${FIELD}; t.focus(); document.execCommand('insertText', false, 'half a phrase about the pier'); return t.value; })()`);
  const place = await cdp(`127.0.0.1:${p}`, TOP_ROW);
  await shots("killed-before");
  await sleep(3000);                                    // the page's writes: the place, the draft, the feeds
  await kill();
  await startAgain();
  const p2 = await openWindow();
  const back = await until("the chat that was open", () => cdp(`127.0.0.1:${p2}`,
    "location.hash === '#/s/pier' && document.querySelectorAll('main .feed [data-key]').length > 20"), 30000).catch(() => false);
  await sleep(1500);
  const now = await cdp(`127.0.0.1:${p2}`, `({ hash: location.hash, top: ${TOP_ROW}, draft: ${FIELD}?.value ?? null })`);
  await shots("killed-back");
  console.log(`HUBE2E killed and back: ${JSON.stringify({ place, now })}`);
  assert.ok(back, `the chat that was open: ${JSON.stringify(now)}`);
  assert.equal(now.top?.[0], place[0], "the row the reader was at");
  assert.ok(Math.abs(now.top[1] - place[1]) <= 4, `at its place: ${place} → ${now.top}`);
  assert.equal(now.draft, "half a phrase about the pier");
  await backToList();
});

// the app killed, and the hub's stream does not come when it starts again (spec d3626933 §2.2): the first screen is the
// hub at the last frame the phone had — from the app's keeper of the stream, "connecting" — and live once the hub answers
test("killed with the hub's stream held: the first screen is the keeper's last frame, then live", { skip, timeout: 300000 }, async () => {
  execFileSync("python3", [path.join(here, "..", "test", "perf_seed.py"), path.join(tmp, "state"), "--feed", "lamp", "--turns", "30"], { cwd: core });
  const p = await liveWindow();
  await cdp(`127.0.0.1:${p}`, "location.hash = '#/s/lamp'; 1");
  await until("the feed", () => cdp(`127.0.0.1:${p}`, "document.querySelectorAll('main .feed [data-key]').length").then((n) => n > 20), 30000);
  await sleep(3000);                                    // the page's writes: the place, the feeds
  await kill();
  fs.writeFileSync(path.join(tmp, "hold-stream"), "");   // the hub's stream does not come for now
  try {
    await startAgain();
    const p2 = await openWindow();
    const kept = await until("the keeper's first screen", () => cdp(`127.0.0.1:${p2}`,
      "document.documentElement.dataset.hubState === 'kept' && document.querySelectorAll('main .feed [data-key]').length > 20"), 30000).catch(() => false);
    const seen = await cdp(`127.0.0.1:${p2}`, "({ state: document.documentElement.dataset.hubState, dot: document.querySelector('#conn .dot')?.dataset.s,"
      + " rows: document.querySelectorAll('main .feed [data-key]').length, copy: localStorage.getItem('hub.first_screen.v2') })");
    await shots("kept-first-screen");
    console.log(`HUBE2E kept first screen: ${JSON.stringify(seen)}`);
    assert.ok(kept, `the hub as last seen, from the keeper: ${JSON.stringify(seen)}`);
    assert.equal(seen.dot, "wait", "connecting, not live");
    assert.equal(seen.copy, null, "the page's own copy is no longer kept in the WebView's store");
    fs.rmSync(path.join(tmp, "hold-stream"), { force: true });
    assert.ok(await until("live", () => cdp(`127.0.0.1:${p2}`, "document.documentElement.dataset.hubState === 'ok'"), 60000).catch(() => false));
  } finally {
    fs.rmSync(path.join(tmp, "hold-stream"), { force: true });
  }
  await backToList();
});

// "Send" with no way to the hub, then the app killed (spec d3626933 §2.6, probes E and F: before, the words came back to
// the field and nothing went by itself): the app keeps them on the phone, the page says they go once the hub answers,
// and the app started again sends them itself — one message, with the client_id they left with
test("sent with no hub and killed: the app sends the words itself once the hub answers", { skip, timeout: 300000 }, async () => {
  execFileSync("python3", [path.join(here, "..", "test", "perf_seed.py"), path.join(tmp, "state"), "--add", "quay"], { cwd: core });
  const p = await liveWindow();
  await cdp(`127.0.0.1:${p}`, "location.hash = '#/s/quay'; 1");
  await until("the field", () => cdp(`127.0.0.1:${p}`, `!!${FIELD}`), 30000);
  const sends = () => fs.readFileSync(path.join(tmp, "requests.log"), "utf8").split("\n").filter((l) => l.includes("POST /api/send "));
  fs.writeFileSync(path.join(tmp, "drop-sends"), "");   // no way to the hub for the words
  try {
    await cdp(`127.0.0.1:${p}`, `(() => { const t = ${FIELD}; t.focus(); document.execCommand('insertText', false, 'words with no hub');
      t.closest('form').requestSubmit(); return 1; })()`);
    const hint = await until("kept on the phone", () => cdp(`127.0.0.1:${p}`,
      "document.querySelector('main .composer .hint')?.textContent || ''").then((s) => /kept on the phone/.test(s) && s), 30000);
    await shots("kept-sent");
    assert.equal(await cdp(`127.0.0.1:${p}`, `${FIELD}.value`), "", `the words are kept, not back in the field: ${hint}`);
    assert.ok(sends().some((l) => l.includes(" dropped")), "the send was cut on its way");
    await kill();
  } finally {
    fs.rmSync(path.join(tmp, "drop-sends"), { force: true });   // the hub is back
  }
  await startAgain();
  // the app sends what it kept by itself (the window opens; the hub answers): a send that the hub took
  const went = await until("the kept words sent", () => sends().filter((l) => /^2\d\d /.test(l)).length > 0, 60000).catch(() => false);
  const spool = path.join(tmp, "state", "spool");
  const ids = new Set((fs.existsSync(spool) ? fs.readdirSync(spool) : []).map((f) => { try { return JSON.parse(fs.readFileSync(path.join(spool, f), "utf8")); } catch { return null; } })
    .filter((e) => e?.data?.text === "words with no hub").map((e) => e.data.client_id));
  console.log(`HUBE2E kept send: ${JSON.stringify({ went, ids: [...ids], sends: sends() })}`);
  assert.ok(went, "the kept words went once the hub answered");
  assert.equal(ids.size, 1, `one message, the one kept: ${[...ids]}`);
  await backToList();
});

// the owner (08.12): the loading screen went with the page's files, the hub's state came long after — an empty list
// with no sign of loading. An empty window for a second or two reads as a hang, so the window shows the screen that is
// coming instead: its own skeleton (the page's plates, shell/skeleton.json) from its first frame, then the page's skeleton
// until it has drawn the list; no bar or spinner, the hub's name and its step only on a long wait
test("a slow first state: no screen over the page's skeleton until the list is drawn", { skip, timeout: 180000 }, async (t) => {
  // the stand holds the page's document and its stream until the test lets each go (hold-page, hold-stream)
  fs.writeFileSync(path.join(tmp, "hold-page"), "");
  fs.writeFileSync(path.join(tmp, "hold-stream"), "");
  const dir = "/data/local/tmp/hube2e-grabs";
  try { await nothingKept(async () => {
    // ordered by what happens, not by the device's speed: the loading screen's words come LoadingView.LATE after its
    // count starts. The device grabs its screen into files with a log line before and after each grab; the window logs
    // its count's start and its first frame on the screen (grabs.mjs): one log, one clock. A grab counts by when the
    // screen was taken, not by when 10 MB of it reached the computer; one that shows the loading screen (its skeleton,
    // by its pixels) after the window's first frame and before LATE shows none of its words
    const late = 3000, count = 8;   // about 10 MB each on the device, for a moment: removed once looked at
    adb("shell", "rm", "-rf", dir);
    adb("shell", "mkdir", "-p", dir);
    adb("logcat", "-c");
    await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
    // its own subtest: a skip there skips only "no words" (a skip of the test itself would turn every later failure of
    // it into a skip too — node 22 and 24 report them so); a failure there still fails this test, and the rest goes on
    await t.test("no words over the skeleton in its first seconds", async (st) => {
      adb("shell", grab.script(dir, count, 6));
      const log = adb("logcat", "-d", "-v", "monotonic", "-s", "HubWindow:I", "HubE2E:I");
      assert.deepEqual(grab.failures(log), [], "every grab saved on the device (screencap's exit code)");
      const list = grab.grabs(log), w = grab.wait(log);
      assert.ok(w.start !== null && w.shown !== null, `the window logged its count's start and its first frame: ${JSON.stringify(w)}`);
      const inside = grab.inWait(list, w, late);
      const seen = inside.map((g) => ({ ...g, f: pixels.frame(execFileSync(path.join(ANDROID, "platform-tools", "adb"),
        ["-s", SERIAL, "exec-out", "cat", `${dir}/${g.n}.raw`], { maxBuffer: 64 << 20 })) }));
      adb("shell", "rm", "-rf", dir);   // looked at: nothing of them stays on the device for the rest of the test
      const early = seen.filter((g) => pixels.loading(g.f));
      const ms = (s) => Math.round((s - w.start) * 1000);
      const when = `window on the screen at ${ms(w.shown)}; grabs ${list.map((g) => `${ms(g.from)}–${ms(g.to)}`).join(", ")}`;
      console.log(`HUBE2E grabs (ms from the count's start): ${when}; inside: ${inside.length}, showing the loading screen: ${early.length}`);
      // grabbed well after the window's first frame and before LATE, and none shows the skeleton: it is not there
      assert.ok(early.length > 0 || grab.settled(inside, w).length === 0, `grabs inside the wait show no loading screen (${when})`);
      if (early.length === 0) {
        // the device grabbed nothing of the loading screen inside those seconds (none at all, or only in the window's
        // first moment): nothing to look at, said as a skip of this check — not a pass, not a red for the stand's speed
        st.skip(`no grab of the loading screen inside the wait on this device (${when}): "no words" not looked at`);
        return;
      }
      for (const g of early) assert.ok(!pixels.words(g.f), `no words over the skeleton in its first seconds (grab ${g.n})`);
    });
    // the page held, the wait goes on: its words come, and the same look finds them — it sees words when they are there
    await until("the long wait's words", () => pixels.words(capture()), 30000);
    // and the dump finds the screen while it shows: the "gone" check below can fail (the class keeps its name under R8)
    assert.equal(loadingUp(), true, "the loading screen's view found in the dump while it shows");
    const first = screen();
    assert.match(first, /content-desc="Stand hub, Loading the hub…"/, "one label the whole wait");
    assert.match(first, /hub-skeleton/, "the words over the skeleton, not an empty window");
    fs.rmSync(path.join(tmp, "hold-page"), { force: true });
    const port = await until("the window", async () => {
      const t = await (await fetch(`http://127.0.0.1:${devtools}/json`)).json();
      return t.map((x) => x.url).find((u) => u.startsWith("http://127.0.0.1:"))?.split(":")[2].replace(/\D.*$/, "");
    });
    // the window's loading screen goes once the page has drawn its own skeleton, while the stand still holds the state
    // (hold-stream): its words, if the wait was long enough for them, go with it
    const gone = await until("the window's loading screen gone", () => { const x = screen(); return !/content-desc="Stand hub, Loading the hub…"/.test(x) && x; }, 60000);
    assert.ok(!/text="Try again"/.test(gone), "gone to the page, not stopped");
    const waiting = await cdp(`127.0.0.1:${port}`, "({ sheets: document.styleSheets.length, s: document.querySelector('#conn .dot')?.dataset.s })");
    assert.ok(waiting?.sheets > 5 && waiting.s === "wait", `the page's skeleton shown before its state: ${JSON.stringify(waiting)}`);
    // gone from the window, not left over the page unseen: its view is off the window, and a tap reaches the page (the
    // loading screen takes every tap while it is on it)
    assert.equal(loadingUp(), false, "the loading screen's view left the window");
    await cdp(`127.0.0.1:${port}`, "(window.__taps = 0, addEventListener('pointerdown', () => window.__taps++, true), true)");
    const f = capture();
    adb("shell", "input", "tap", String(f.w >> 1), String(f.h >> 1));
    await until("the tap on the page", async () => await cdp(`127.0.0.1:${port}`, "window.__taps") > 0, 10000);
    fs.rmSync(path.join(tmp, "hold-stream"), { force: true });
    await until("the state came", async () => ["ok", "warn"].includes(await cdp(`127.0.0.1:${port}`, "document.querySelector('#conn .dot')?.dataset.s")), 30000);
  }); } finally {
    fs.rmSync(path.join(tmp, "hold-page"), { force: true });
    fs.rmSync(path.join(tmp, "hold-stream"), { force: true });
    try { adb("shell", "rm", "-rf", dir); } catch { /* the device gone: nothing of ours left on it to take */ }
  }
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
});

// the owner's recording (11.12): the stream had opened, so the page's connection mark said "ok", and the loading screen
// went — the first snapshot (the sessions) came many seconds later. Now there is no screen: the page's skeleton
// stands until its list from the first snapshot (html[data-snap]); the stand opens the stream at once and holds the snapshot
test("a stream opened, its first snapshot late: no screen over the skeleton until the list is drawn", { skip, timeout: 120000 }, async () => {
  fs.writeFileSync(path.join(tmp, "late-snapshot"), "10");
  try { await nothingKept(async () => {
    await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
    const port = await until("the window", async () => {
      const t = await (await fetch(`http://127.0.0.1:${devtools}/json`)).json();
      return t.map((x) => x.url).find((u) => u.startsWith("http://127.0.0.1:"))?.split(":")[2].replace(/\D.*$/, "");
    });
    const waiting = await until("the stream open, no snapshot yet", async () => {
      const p = await cdp(`127.0.0.1:${port}`, "({ s: document.querySelector('#conn .dot')?.dataset.s, snap: document.documentElement.getAttribute('data-snap') })");
      return p?.s === "ok" && p;
    }, 20000);
    assert.equal(waiting.snap, "", `the connection mark is on, the first snapshot is not: ${JSON.stringify(waiting)}`);
    assert.equal(await cdp(`127.0.0.1:${port}`, STATE), EARLIER_HUB ? null : "", "the page's own word: not there yet");
    await sleep(2000);
    assert.ok(!words(screen()), "no screen over the skeleton while the list is not drawn");
    const p = await until("the list drawn", async () => {
      const x = await cdp(`127.0.0.1:${port}`, "({ snap: document.documentElement.dataset.snap, rows: document.querySelectorAll('[data-session], .srow, .feed [data-key]').length })");
      return x?.snap === "1" && x;
    }, 30000);
    assert.equal(p.snap, "1", `the list came after the snapshot: ${JSON.stringify(p)}`);
  }); } finally {
    fs.rmSync(path.join(tmp, "late-snapshot"), { force: true });
  }
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
});

// the page reloads itself in a window already shown (an earlier hub's after an update, the sign-in, a plugin): the last
// picture of the page before it stays and scrolls with nobody to draw what comes. The loading screen is over it from the
// new document until the new page shows something of its own
test("the page reloaded itself: the loading screen over it until the new one has drawn", { skip, timeout: 120000 }, async () => {
  try { await nothingKept(async () => {
    await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
    const port = await until("the window", async () => (await windowPage()).split(":")[2]?.replace(/\D.*$/, ""));
    const snap = () => cdp(`127.0.0.1:${port}`, "[document.documentElement.dataset.snap, window.__was === 1]");
    await until("the list drawn", () => snap().then(([s]) => s === "1"), 30000);
    await until("no loading screen", () => !loadingUp());
    fs.writeFileSync(path.join(tmp, "late-snapshot"), "10");
    await cdp(`127.0.0.1:${port}`, "(window.__was = 1, localStorage.removeItem('hub.first_screen.v2'), setTimeout(() => location.reload(), 0), 1)");
    await until("the new document", () => snap().then(([s, was]) => !was && s !== "1"));
    assert.ok(loadingUp(), "the loading screen over the page that is on its way");
    await sleep(2000);   // it goes to the new page's own skeleton, never to an empty page
    assert.ok(loadingUp() || await cdp(`127.0.0.1:${port}`, "document.querySelector('#sk-list')?.offsetHeight > 0"), "the screen or the skeleton");
    await until("the list drawn again", () => snap().then(([s]) => s === "1"), 30000);
    await until("the loading screen gone", () => !loadingUp());
  }); } finally {
    fs.rmSync(path.join(tmp, "late-snapshot"), { force: true });
  }
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
});

// the owner (08.12): from Files there was no way back — a link of the page took the window to Files' own address,
// the hub's page gone. Now Files opens over the page in a layer of its own: its arrow or the system's back returns to
// the page as it was (not loaded again: a mark set on it before is still there)
test("Files open over the hub's page, back returns to the page as it was", { skip, timeout: 120000 }, async () => {
  await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
  const port = await until("the window", async () => {
    const t = await (await fetch(`http://127.0.0.1:${devtools}/json`)).json();
    return t.map((x) => x.url).find((u) => u.startsWith("http://127.0.0.1:"))?.split(":")[2].replace(/\D.*$/, "");
  });
  await until("the page with its state", () => cdp(`127.0.0.1:${port}`, "['ok', 'warn'].includes(document.querySelector('#conn .dot')?.dataset.s)"));
  await until("the loading screen gone", () => !/Getting the hub's sessions|Loading the hub|Connecting/.test(screen()), 15000);
  // a link into Files as the page makes them (a path in the feed: target=_blank), pressed
  await cdp(`127.0.0.1:${port}`, `(() => { window.__stay = 1;
    const a = Object.assign(document.createElement("a"), { href: window.__hubFilesOrigin + "/", target: "_blank",
      rel: "noopener", textContent: "files" });
    document.body.append(a); a.click(); return true; })()`, 15000, true);
  // the before/after of the design pass (HUB_E2E_SHOTS: a folder): the screen a moment after the press
  const shot = (name) => process.env.HUB_E2E_SHOTS && fs.writeFileSync(path.join(process.env.HUB_E2E_SHOTS, `${name}.png`),
    execFileSync(path.join(ANDROID, "platform-tools", "adb"), ["-s", SERIAL, "exec-out", "screencap", "-p"]));
  await sleep(3000);
  shot("files-1-pressed");
  const sheet = await until("Files over the page", () => {
    const x = screen();
    return x.includes('content-desc="Back to the hub"') && x.includes('text="Files"') && x;
  }, 20000);
  assert.ok(sheet);
  const filesPage = await until("Files loaded in the layer", async () => {
    const t = await (await fetch(`http://127.0.0.1:${devtools}/json`)).json();
    return t.find((x) => x.type === "page" && x.url.startsWith("http://127.0.0.1:") && !x.url.includes(`:${port}/`));
  });
  assert.ok(filesPage, "Files' own page, beside the hub's");
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("the layer gone", () => !screen().includes('content-desc="Back to the hub"'), 10000);
  shot("files-2-back");
  assert.ok(!/Try again|connection to the hub broke/.test(screen()), "the page itself, no failure over it");
  assert.equal(await cdp(`127.0.0.1:${port}`, "window.__stay"), 1, "the hub's page as it was, not loaded again");
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
});

// "Files" in the app (files.mjs): the section fits the phone, a document opens in the Files sheet, a chat's panel opens
test("Files: the section fits the window, a document opens in the Files sheet, a chat's panel from its menu", { skip, timeout: 180000 }, () =>
  filesStep({ adb, cdp, until, sleep, screen, windowPage, relaunch, shots, devtools, tmp, core: HUB_CORE }));

// a secret card (core/secretcard.py) in the hub's window: the value typed on the phone's keyboard into the card's field
// goes into the stand's vault, and the journal, the page's log and the screen after the save hold no trace of it (no
// "save the password?" of the system's autofill)
test("a secret card in the hub's window: the typed value goes into the vault and nowhere else", { skip, timeout: 180000 }, async () => {
  const value = "zq" + "7".repeat(14) + "probe";
  const py = (code) => execFileSync("python3", ["-c", code], { cwd: HUB_CORE, encoding: "utf8",
    env: { ...process.env, HUB_STATE_DIR: path.join(tmp, "state"), HUB_CONFIG_DIR: path.join(tmp, "cfg"),
      PYTHONPATH: [HUB_CORE, PYLIB].join(path.delimiter) } });
  py(`from core import journal; j = journal.Journal(${JSON.stringify(path.join(tmp, "state", "journal.jsonl"))})
j.append("session.requested", "maps", {"session_id": "s-maps", "cwd": "/w", "channel": "cli", "owner": True})
j.append("session.started", "maps", {"session_id": "s-maps"})
j.append("secret.asked", "maps", {"item": "maps-key", "why": "call the maps API", "sites": [], "commands": True,
  "channel": "session", "owner": False, "sender": "maps"})`);
  await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
  const port = await until("the window", async () => (await windowPage()).split(":")[2]?.replace(/\D.*$/, ""), 30000);
  const at = `127.0.0.1:${port}`;
  await cdp(at, "location.hash = '#/s/maps', 1");
  await until("the card's field", () => cdp(at, "!!document.querySelector('.secret-field .sc-value')"), 30000);
  // a tap on the field, as a person's (a page's focus() gives the WebView no input focus of the system's), then the
  // system's keyboard types
  const node = await until("the field on the screen", () => screen().split("<node").find((n) => /password="true"/.test(n)));
  const b = /bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"/.exec(node).slice(1).map(Number);
  adb("shell", "input", "tap", String((b[0] + b[2]) >> 1), String((b[1] + b[3]) >> 1));
  await sleep(1000);
  adb("shell", "input", "text", value);
  assert.equal(await until("typed", () => cdp(at, "document.querySelector('.secret-field .sc-value').value")), value);
  await cdp(at, "(document.querySelector('.secret-field .sc-save').click(), 1)", 15000, true);
  await until("saved, the line seen", () => cdp(at, "(() => { const d = document.querySelector('.ask-card .sc-done'); return !!d && d.offsetParent !== null; })()"), 20000);
  await sleep(1500);
  await shots("secret-card-saved");
  assert.doesNotMatch(screen(), /[Ss]ave password|[Ss]ave to |Autofill/, "no system offer to keep it");
  assert.equal(py("from modules.secrets import vault; import os; print(vault.value(os.environ['HUB_STATE_DIR'], 'maps-key', 'password'))").trim(), value);
  for (const f of ["state/journal.jsonl", "page.log", "fakehub.log"]) {
    assert.ok(!fs.readFileSync(path.join(tmp, f), "utf8").includes(value), `${f} holds no value`);
  }
  adb("shell", "input", "keyevent", "KEYCODE_BACK");   // the keyboard may take the first back
  await sleep(1000);
  if (await windowPage()) adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
});

// the page measured in the window (spec §16-6, the same perf.js as on iOS): frames, long tasks, settle times; the
// memory of the app and its WebView renderer sampled from outside meanwhile
test("the page measured in Android WebView", { skip: skip || (!PERF && "HUB_E2E_PERF=1 measures the page"), timeout: 400000 }, async () => {
  fs.writeFileSync(path.join(tmp, "perf"), "");
  let peak = 0;
  const mem = () => {
    try {
      // "Total PSS by process" only (the other sections list the same processes again): the app and the WebView's
      // renderer (a sandboxed process of the WebView package; on the test emulator only this app runs one)
      const all = adb("shell", "dumpsys", "meminfo");
      const section = all.slice(all.indexOf("Total PSS by process:"), all.indexOf("Total PSS by OOM"));
      const m = section.split("\n").filter((l) => /icons8\.hub\.mobile|sandboxed_process/.test(l) && /K: /.test(l))
        .map((l) => parseInt(l.replace(/,/g, "").trim(), 10)).filter((n) => n > 0);
      peak = Math.max(peak, Math.round(m.reduce((a, b) => a + b, 0) / 1024));
    } catch { /* between samples */ }
  };
  const timer = setInterval(mem, 2000);
  try {
    await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
    await until("perf.json", () => fs.existsSync(path.join(tmp, "perf.json")), 300000);
  } finally {
    clearInterval(timer);
    fs.rmSync(path.join(tmp, "perf"));
  }
  const perf = JSON.parse(fs.readFileSync(path.join(tmp, "perf.json"), "utf8"));
  perf.appAndRendererPeakMB = peak;
  fs.writeFileSync(process.env.HUB_E2E_PERF_OUT || path.join(tmp, "perf-android.json"), JSON.stringify(perf, null, 1));
  console.log("PERF " + JSON.stringify(perf));
  assert.ok(perf.steps?.longFeed, JSON.stringify(perf).slice(0, 500));
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
});

test("a push is shown in the hub's words, a replay is not, closed takes it away, a tap opens the question", { skip, timeout: 120000 }, async () => {
  // a clean start of the app first: after the many windows, kills and restarts of the tests before, the tap's window
  // sometimes stayed in a navigation that never ended (a long run only: none of those tests alone does it)
  await relaunch();
  adb("shell", "input", "keyevent", "KEYCODE_HOME");
  const h = seal("question", "q12", "Ship the tile cache to the CDN?");
  push(h);
  await until("the banner", () => banners("q12") === 1);
  assert.match(adb("shell", "dumpsys", "notification", "--noredact"), /android\.text=String \(Ship the tile cache to the CDN\?\)/);
  push(seal("closed", "q12"));
  await until("taken away", () => banners("q12") === 0);
  push(h);   // the same push again: already seen
  await sleep(1500);
  assert.equal(banners("q12"), 0);
  push(seal("question", "q13", "Second question"));
  await until("the second banner", () => banners("q13") === 1);
  // the shade opens with an animation: open it once (a second "expand" turns it into the quick settings, which hide
  // the banners), then read the screen until the banner is on it
  adb("shell", "cmd", "statusbar", "expand-notifications");
  await sleep(1500);
  // uiautomator needs the screen idle, and an emulator's screen sometimes never is ("could not get idle state"): then
  // the first card of the shade — a high-importance banner sorts first — at its place on this emulator's 1080×2400
  let at = [540, 775];
  try {
    const m = adb("exec-out", "uiautomator", "dump", "/dev/tty")
      .match(/text="Second question"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"/);
    if (m) at = [(+m[1] + +m[3]) >> 1, (+m[2] + +m[4]) >> 1];
  } catch { /* the place above */ }
  adb("shell", "input", "tap", String(at[0]), String(at[1]));
  await until("the window at the question", async () => {
    const t = await (await fetch(`http://127.0.0.1:${devtools}/json`)).json();
    return t.some((x) => x.url.endsWith("#/s/maps/q13"));
  });
  await until("its banners cleared", () => banners("q13") === 0);
});

test("a hub that wants a newer app still opens, and says so", { skip, timeout: 120000 }, async () => {
  fs.writeFileSync(path.join(tmp, "mobile_min"), "99.0.0");
  try {
    await fresh();   // a new window: its hello says it
    const r = await cdp("localhost", `Capacitor.Plugins.HubView.open({ id: "${ROUTE}", name: "Stand hub",
      channel: JSON.parse(localStorage.getItem("hubs.v1")).find(h => h.id === "${ROUTE}").channel }).then(r => r.updateApp)`);
    assert.equal(r, true);
    adb("shell", "input", "keyevent", "KEYCODE_BACK");
    await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
  } finally {
    fs.rmSync(path.join(tmp, "mobile_min"));
  }
});

// the window's own screen (native, so read from the screen's tree, not the page's)
function screen() {
  adb("shell", "uiautomator", "dump", "/sdcard/hub-ui.xml");
  return adb("shell", "cat", "/sdcard/hub-ui.xml");
}

// the loading screen's words shown as text (its one label for a screen reader, content-desc, names the same the whole wait)
const words = (xml) => /text="[^"]*(Getting the hub's sessions|Loading the hub|Connecting)/.test(xml);

// the screen as pixels (ink.mjs): a raw capture, no wait for an idle screen (the skeleton's sweep never gives one)
const capture = () => pixels.frame(execFileSync(path.join(ANDROID, "platform-tools", "adb"), ["-s", SERIAL, "exec-out", "screencap"],
  { maxBuffer: 64 << 20 }));

// the window's loading screen is on the window: its view shown in the app's activity, its parents too (a view's own flag
// says nothing of a hidden parent); it stays there, invisible, if it never finished going
const loadingUp = () => views.shown(execFileSync(path.join(ANDROID, "platform-tools", "adb"),
  ["-s", SERIAL, "shell", "dumpsys", "activity", "top"], { encoding: "utf8", maxBuffer: 64 << 20 }), PKG, `${PKG}.hubview.LoadingView`);

function tapText(xml, text) {
  const m = new RegExp(`text="${text}"[^>]*bounds="\\[(\\d+),(\\d+)\\]\\[(\\d+),(\\d+)\\]"`).exec(xml);
  assert.ok(m, `"${text}" on the screen`);
  adb("shell", "input", "tap", String((+m[1] + +m[3]) >> 1), String((+m[2] + +m[4]) >> 1));
}

// the hub out of reach: the window opens at once with the hub's name and says why, with "Try again" — no trip back to
// the list; once the hub is there again, "Try again" brings the page and the open call is answered then. (A hub whose
// page the phone keeps shows it as last seen instead: "started again with the hub out of reach" above)
test("the hub out of reach: the window says so, and Try again opens it once it answers", { skip, timeout: 120000 }, () => nothingKept(async () => {
  const away = await freePort();   // nothing behind it on the phone: refused until the reverse below
  await cdp("localhost", `(() => {
    const ch = JSON.parse(localStorage.getItem("hubs.v1")).find(h => h.id === "${ROUTE}").channel;
    window.__opened = Capacitor.Plugins.HubView.open({ id: "${ROUTE}", name: "Stand hub",
      channel: { ...ch, dial: "127.0.0.1:${away}" } }).then(() => "opened", e => e.code);
    return true; })()`);
  const said = await until("the reason with Try again", () => {
    const x = screen();
    return x.includes('text="Try again"') && x.includes("does not answer") && x.includes('text="Stand hub"') && x;
  }, 30000);
  assert.match(said, /text="Back to hubs"/);
  adb("reverse", `tcp:${away}`, `tcp:${hubPort}`);
  try {
    tapText(said, "Try again");
    const port = await until("the window's page", async () => {
      const t = await (await fetch(`http://127.0.0.1:${devtools}/json`)).json();
      const p = t.map((x) => x.url).find((u) => u.startsWith("http://127.0.0.1:"))?.split(":")[2].replace(/\D.*$/, "");
      return p && (await cdp(`127.0.0.1:${p}`, "document.styleSheets.length")) > 5 && p;
    }, 30000);
    assert.ok(port);
    assert.equal(await cdp("localhost", "window.__opened"), "opened");
    await until("the loading screen gone", () => !/Try again|Loading the hub|Connecting|Getting the hub/.test(screen()), 15000);
    adb("shell", "input", "keyevent", "KEYCODE_BACK");
    await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
  } finally {
    adb("reverse", "--remove", `tcp:${away}`);
  }
}));

// the owner (16.12): with two hubs, one that took the connection and never answered held its window — no way to the other
// hub or to adding one until the hello's (30 s) or the state's (45 s) time limit. Now "Back to hubs" comes with the long
// wait's words; the hub whose page the phone keeps says it does not answer by the hello's limit, not the state's
const SHOTS = process.env.HUB_E2E_SHOTS;   // a folder: the screen at the test's moments (shot() below), before and after
async function silentHub(run) {
  const socks = [];
  const silent = net.createServer((s) => socks.push(s)).listen(0, "127.0.0.1");   // takes the connection, says nothing
  await new Promise((r) => silent.once("listening", r));
  const away = silent.address().port;
  adb("reverse", `tcp:${away}`, `tcp:${away}`);
  try {
    await run(away);
  } finally {
    adb("reverse", "--remove", `tcp:${away}`);
    for (const s of socks) s.destroy();
    silent.close();
  }
}
const openSilent = (away, name) => cdp("localhost", `(() => {
  const ch = JSON.parse(localStorage.getItem("hubs.v1")).find(h => h.id === "${ROUTE}").channel;
  window.__opened = Capacitor.Plugins.HubView.open({ id: "${ROUTE}", name: "${name}",
    channel: { ...ch, dial: "127.0.0.1:${away}" } }).then(() => "opened", e => e.code);
  return true; })()`);

for (const kept of [false, true]) {
  test(`a hub that never answers${kept ? ", its page kept" : ""}: Back to hubs at once, another hub opens from the list`, { skip, timeout: 150000 }, async () => {
    const run = () => silentHub(async (away) => {
      const t0 = Date.now();
      await openSilent(away, "Silent hub");
      if (SHOTS) { await sleep(8000); shot(`silent-${kept ? "kept" : "new"}-1-waiting`); }   // before and after: the same moment
      const waiting = await until("Back to hubs over the wait", () => { const x = screen(); return /text="Back to hubs"/.test(x) && x; }, 12000);
      console.log(`HUBE2E Back to hubs in ${Date.now() - t0} ms`);
      assert.ok(!/text="Try again"/.test(waiting), "still waiting: no Try again yet");
      assert.match(waiting, /text="Silent hub"/, "which hub it waits for");
      tapText(waiting, "Back to hubs");
      await until("the list", () => cdp("localhost", "!!document.querySelector('section.group.add') && !!document.querySelector('h1')"));
      await until("no window over the list", async () => !(await anyWindowPage()), 5000);   // (its page hears it a moment later)
      // the other hub from the list: its window and its page
      await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
      await until("the other hub's page", windowPage, 30000);
      adb("shell", "input", "keyevent", "KEYCODE_BACK");
      await until("back in the list", async () => !(await windowPage()));
      // and the silent one, waited for: why, with Try again, by the hello's limit (not the state's)
      await fresh();
      const t1 = Date.now();
      await openSilent(away, "Silent hub");
      const said = await until("does not answer, with Try again", () => {
        const x = screen();
        return /text="Try again"/.test(x) && x.includes("does not answer") && x;
      }, 40000);
      console.log(`HUBE2E does not answer in ${Date.now() - t1} ms`);
      shot(`silent-${kept ? "kept" : "new"}-2-failed`);
      assert.match(said, /text="Back to hubs"/);
      tapText(said, "Back to hubs");
      await until("the list again", () => cdp("localhost", "!!document.querySelector('section.group.add')"));
    });
    await fresh();
    return kept ? run() : nothingKept(run);
  });
}

// the owner (11.12): a hub whose page has a password answered the paired phone's hello 401 and the window said the
// connection broke, with no way in — now the hub's own sign-in form is the window's page: a wrong password is said as
// on the page, the right one brings the hub's page, and hello is asked again with the cookie (the stand's gate is
// fakehub's <dir>/password; tests/test_connect_page.py holds the hub's real answers)
test("a hub with a password: the window shows its sign-in form, signed in — the hub's page", { skip, timeout: 120000 }, () => nothingKept(async () => {
  fs.writeFileSync(path.join(tmp, "password"), "correct horse 1");
  const log = () => fs.readFileSync(path.join(tmp, "requests.log"), "utf8").split("\n");
  const was = log().length - 1;
  try {
    await cdp("localhost", `(() => { window.__opened = Capacitor.Plugins.HubView.open({ id: "${ROUTE}", name: "Stand hub",
      channel: JSON.parse(localStorage.getItem("hubs.v1")).find(h => h.id === "${ROUTE}").channel })
      .then(() => "opened", e => e.code); return 1; })()`);
    const form = `!!document.querySelector('form[action="/signin"] input[type=password]')`;
    const port = await until("the sign-in form in the window", async () => {
      const p = (await windowPage()).split(":")[2]?.replace(/\D.*$/, "");
      return p && await cdp(`127.0.0.1:${p}`, form) && p;
    }, 30000).catch(async (e) => { await shots("signin-failed"); throw e; });
    await shots("signin");
    assert.equal(await until("the open call answered", () => cdp("localhost", "window.__opened")), "opened");
    assert.equal(await cdp(`127.0.0.1:${port}`, STATE), EARLIER_HUB ? null : "signin", "the form's own word");
    // the window's own screen gone: the form is what the person sees, not a broken connection with "Try again"
    const seen = await until("the loading screen gone", () => {
      const x = screen();
      return !/Connecting…|Loading the hub|Getting the hub|Try again/.test(x) && x;
    }, 20000);
    assert.doesNotMatch(seen, /connection to the hub broke/);
    assert.match(log().slice(was).join("\n"), /^401 GET \/api\/app\/hello/m);
    const send = (pw) => cdp(`127.0.0.1:${port}`, `(() => { const f = document.querySelector('form[action="/signin"]');
      f.querySelector('input[type=password]').value = ${JSON.stringify(pw)}; f.requestSubmit(); return 1; })()`);
    await send("not it");
    assert.equal(await until("the form again, with what was wrong",
      () => cdp(`127.0.0.1:${port}`, "document.querySelector('.warn')?.textContent")), "Wrong password");
    await shots("signin-wrong");
    await send("correct horse 1");
    await until("the hub's page", () => cdp(`127.0.0.1:${port}`, "document.styleSheets.length").then((n) => n > 5 && n), 30000);
    // asked again with the cookie: the hub said who it is this time
    const after = await until("hello again", () => {
      const l = log().slice(was);
      const at = l.findIndex((x) => /^303 POST \/signin/.test(x));
      return at >= 0 && l.slice(at).some((x) => /^200 GET \/api\/app\/hello/.test(x)) && l;
    });
    assert.ok(after.some((x) => /^401 POST \/signin/.test(x)), "the wrong try reached the hub");
    // one back from the hub's page: the list — not the form, nor its wrong try's POST (an error page off the hub's origin)
    adb("shell", "input", "keyevent", "KEYCODE_BACK");
    await until("back in the list at once", async () => !(await anyWindowPage()), 10000);
  } finally {
    fs.rmSync(path.join(tmp, "password"), { force: true });
    if (await anyWindowPage()) adb("shell", "input", "keyevent", "KEYCODE_BACK");   // (a back in the list leaves the app)
    await until("back in the list", async () => !(await anyWindowPage()));
  }
}));

// a page the phone keeps starts at once, its hello beside: hello's sign-in loads the hub's "/" again — its form — so the
// hub as last seen does not stay on the screen until its stream fails
test("a hub with a password whose page the phone keeps: its form comes in place of the kept page", { skip, timeout: 120000 }, async () => {
  fs.writeFileSync(path.join(tmp, "password"), "another horse 2");   // a new password: the phone is signed out
  const log = () => fs.readFileSync(path.join(tmp, "requests.log"), "utf8").split("\n");
  try {
    await fresh();
    const was = log().length - 1;
    await cdp("localhost", `(() => { window.__opened = Capacitor.Plugins.HubView.open({ id: "${ROUTE}", name: "Stand hub",
      channel: JSON.parse(localStorage.getItem("hubs.v1")).find(h => h.id === "${ROUTE}").channel })
      .then(() => "opened", e => e.code); return 1; })()`);
    await until("the sign-in form in the window", async () => {
      const p = (await windowPage()).split(":")[2]?.replace(/\D.*$/, "");
      return p && await cdp(`127.0.0.1:${p}`, `!!document.querySelector('form[action="/signin"]')`);
    }, 30000);
    assert.equal(await until("the open call answered", () => cdp("localhost", "window.__opened")), "opened");
    const l = log().slice(was);
    assert.ok(l.some((x) => /^401 GET \/api\/app\/hello/.test(x)), l.join("\n"));
    // the kept page started from the phone (its "/" asked of the hub beside it), then "/" again — the form from the hub
    assert.ok(await until("the kept page asked beside, then the form", () => log().slice(was)
      .filter((x) => /^200 GET \/ /.test(x)).length >= 2), `twice: ${log().slice(was).join("\n")}`);
    await until("the loading screen gone", () => !/Connecting…|Loading the hub|Getting the hub|Try again/.test(screen()), 20000);
  } finally {
    fs.rmSync(path.join(tmp, "password"), { force: true });
    if (await anyWindowPage()) adb("shell", "input", "keyevent", "KEYCODE_BACK");
    await until("back in the list", async () => !(await anyWindowPage()));
  }
});

test("the hub's key changed: the window says so and opens nothing", { skip, timeout: 120000 }, async () => {
  const got = await cdp("localhost", `(async () => {
    const seen = []; await Capacitor.Plugins.HubView.addListener("failed", e => seen.push(e.reason));
    // the hello before the window already meets the other key: the open is refused, the event says why
    const code = await Capacitor.Plugins.HubView.open({ id: "${ROUTE}", name: "x",
      channel: { s: "${S}", k: "${"A".repeat(43)}", dial: "127.0.0.1:${hubPort}" } }).then(() => "opened", e => e.code);
    for (let i = 0; i < 40 && !seen.length; i++) await new Promise(r => setTimeout(r, 250));
    return { code, seen }; })()`);
  assert.deepEqual(got, { code: "key_changed", seen: ["key_changed"] });
});

// the screen as a picture into HUB_E2E_SHOTS (a folder), for a look by eye; nothing without it
function shot(name) {
  const dir = process.env.HUB_E2E_SHOTS;
  if (!dir) return;
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, `${name}.png`),
    execFileSync(path.join(ANDROID, "platform-tools", "adb"), ["-s", SERIAL, "exec-out", "screencap", "-p"]));
}

// at home (hub spec d3212826 §5): hello names the hub's direct port — the stand's listeners on this machine, which the
// emulator reaches at its own private address (EMULATOR_HOST); with the local network allowed the page's requests and its
// stream come by it, with no SNI and the same pin and certificate; the list says "At home, directly". Taken away
// (the local network not allowed) — the service again, and the list says where to allow it
test("at home the page comes by the hub's direct port, and the list says so", { skip, timeout: 180000 }, async () => {
  const direct = () => fs.readFileSync(path.join(tmp, "requests.log"), "utf8").split("\n").filter((l) => / direct$/.test(l));
  fs.rmSync(path.join(tmp, "no-direct"), { force: true });
  adb("shell", "pm", "grant", PKG, "android.permission.ACCESS_LOCAL_NETWORK");   // on a phone: the system's question
  const sh = (cmd) => adb("shell", "run-as", PKG, "sh", "-c", `'${cmd}'`);
  sh("echo 20 > files/e2e-stream-silence");   // a dead stream's limit, above the hub's 15 s ping
  try {
    const was = direct().length;
    await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
    const port = await until("the window", async () => (await windowPage()).split(":")[2]?.replace(/\D.*$/, ""));
    await until("the page styled", () => cdp(`127.0.0.1:${port}`, "document.styleSheets.length").then((n) => n > 5 && n));
    // the probe beside the first requests asked hello directly; then the page's stream moves home — by
    // window.__hubReroute on a hub that has it, else at its next start: the page is loaded again here for that
    await until("the probe by the direct port", () => direct().slice(was).some((l) => / GET \/api\/app\/hello/.test(l)), 30000);
    if (!(await cdp(`127.0.0.1:${port}`, "typeof window.__hubReroute === 'function'"))) {
      await cdp(`127.0.0.1:${port}`, "location.reload(), 1");
    }
    await until("the stream by the direct port", () => direct().slice(was).some((l) => / GET \/api\/stream/.test(l)), 30000);
    // the stream at home dead without a word (the hub's machine asleep, Wi-Fi gone quiet) ends past its limit as it
    // does through the service, and the page asks a new one — by the direct port again, the way still being home
    const streams = () => direct().filter((l) => / GET \/api\/stream/.test(l));
    const had = streams().length;
    fs.writeFileSync(path.join(tmp, "silent-streams"), String(Date.now()));
    const t0 = Date.now();
    await until("a new stream by the direct port", () => streams().length > had, 45000);
    console.log(`HUBE2E stale direct stream: a new one after ${Date.now() - t0} ms`);
    assert.match(streams().at(-1), /^200 /, "the new stream at home answered");
    // back to the list (a reloaded page has history of its own: back until the window is gone)
    for (let i = 0; i < 3 && (await windowPage()); i++) {
      adb("shell", "input", "keyevent", "KEYCODE_BACK");
      await until("the window closed", async () => !(await windowPage()), 3000).catch(() => {});
    }
    assert.equal(await windowPage(), "", "the window closed");
    assert.equal(await until("the list's line", () => cdp("localhost",
      "[...document.querySelectorAll('.hubbox')].find(b => b.querySelector('.hub').textContent === 'Stand hub')?.querySelector('.path')?.textContent")),
    "At home, directly");
    shot("list-direct");
    // not allowed: nothing direct is tried, the list says where to allow it
    adb("shell", "pm", "revoke", PKG, "android.permission.ACCESS_LOCAL_NETWORK");
    await relaunch();   // a revoked runtime permission ends the process anyway
    const before = direct().length;
    await until("the only hub's window", windowPage, 30000);
    const p2 = (await windowPage()).split(":")[2]?.replace(/\D.*$/, "");
    await until("the page styled", () => cdp(`127.0.0.1:${p2}`, "document.styleSheets.length").then((n) => n > 5 && n));
    assert.equal(direct().length, before, "nothing came by the direct port");
    adb("shell", "input", "keyevent", "KEYCODE_BACK");
    const line = () => cdp("localhost", "document.querySelector('.hubbox .path')?.textContent");
    await until("the list's line says where to allow it", async () => /allow Hub the local network/.test(await line() || ""))
      .catch(async (e) => {
        throw new Error(`${e.message}; the line: ${await line()}; kept: ${await cdp("localhost", "JSON.stringify(JSON.parse(localStorage.getItem('hubs.v1')).map(h => h.path))")}`);
      });
    shot("list-denied");
  } finally {
    sh("rm -f files/e2e-stream-silence");
    fs.writeFileSync(path.join(tmp, "no-direct"), "");
  }
});

test("unpaired on the hub: the phone drops the hub with its keys", { skip, timeout: 120000 }, async () => {
  await fresh();   // its next open asks the hub (a window kept alive would show what it had)
  fs.writeFileSync(path.join(tmp, "revoked"), "");
  // the list may still be redrawn after the last test (its "failed" closes a window): a press on a button about to be
  // replaced is lost — press again every few seconds until the shell says the phone was unpaired
  let pressed = 0;
  await until("unpaired", async () => {
    const t = await cdp("localhost", "document.querySelector('.note')?.textContent");
    if (/unpaired/.test(t || "")) return true;
    if (pressed++ % 12 === 0) {
      await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub')?.click()");
    }
    return false;
  }, 30000);
  assert.equal(await cdp("localhost", "localStorage.getItem('hubs.v1').includes('Stand hub')"), false);
  assert.equal(adb("shell", "run-as", PKG, "ls", "files/hubs").trim(), "");
});
