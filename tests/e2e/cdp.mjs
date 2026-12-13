// Helper for the page's e2e tests: CDP steps on an already open headless Chrome tab. Steps are a JSON list:
//   {"go": "<url>", "feed": "compact"} — feed view (default "Detailed"; null — as in a fresh browser);
//   "look": null — the theme as in a fresh browser (Clean); without it a browser with no theme chosen gets Classic, the look
//   the tests were written for (hub.theme on the page, files.theme in "Files"; a theme the test put in "local" stays);
//   "brief": {"steps": false} — the "Brief" checkboxes (Settings tab); without it, the defaults
//   {"go": "<url>"}  {"wait": "<text>", "ms": 8000}  {"gone": "<text>"}  {"count": "<text>"}
//   {"status": "<text>"} — data-st of the badge in the row with this text (a tool step)
//   {"click": "<button or link text>"}  {"href": "<link text>"} — the address of the link with this text
//   {"local": {"key": "value"}} — into localStorage before the page loads (before go)
//   {"go": "<url>", "init": "<js>"} — JS code run before the page scripts on every load
//   {"errors": <ms>} — reload the page and collect its JS errors over that time
//   {"eval": "<expression>"} — the value of the expression on the page (JSON)   {"sleep": <ms>} — wait
//   {"until": "<expression>", "ms": 5000} — wait until the expression becomes true (on timeout — its last
//   value, no error: the test checks it); use instead of sleep when waiting for the page to act by itself
//   {"shot": "<file.png>", "width": 1300, "height": 900, "full": true, "theme": "dark"} — screenshot; "clip": [x, y, w, h],
//   "scale": 2 — only that rectangle (page coordinates), enlarged
//   {"size": [w, h], "fold": {"orientation": "vertical"|"horizontal", "offset": px, "maskLength": px}, "dpr": 2} — the window size of a
//   foldable (and its hinge: Chrome then reports two viewport segments), "scheme": "dark" — the system theme too; a "shot"
//   without "width" keeps this window
//   {"wheel": -120, "times": 1, "every": 30} — a real mouse wheel over the feed (negative — up); "over": "held" — where
//   the mouse is currently held (after a drag with keep); "on": "<css>" — over this element (the session list, say)
//   {"key": "ArrowDown"} — a real key press into the focused element (Tab, Enter, Escape, " ", arrows, letters);
//   "mods": ["ctrl"|"meta"|"shift"|"alt"] — with these held, "text": true — a letter as typed   {"typed": "text"} — type text into the focused element
//   {"frames": 1} — addresses of the page's embedded frames (iframe); a frame blocked by CSP — chrome-error://…
//   {"drag": "<css from>", "to": "<css to>", "at": 0.25, "keep": true} — a real mouse drag: press,
//   move, release over fraction at of the target height; keep — do not release (snapshot mid-drag), {"drop": 1} releases;
//   between — a JS expression right after the press, before the move; "clicks": 2 — the press is the second of a double click
//   {"dropfiles": ["<path>", …], "on": "<css>"} — files and folders from disk dropped on an element (as from Finder)
//   {"hover": "<css>"} — move a real mouse over the element (no press) and leave it there
//   {"mclick": "<css>"} — a real left click in the middle of the element: it goes to whatever is on top there (what a person
//   hits); an element covered by another one at its middle is a step error ("hit": what covers it)
//   "clicks": 3 — a double or triple click there (each press with its click count, as a person clicks)
//   {"tap": "<css>"} — the same with a finger tap (touch stays on, as after "press"); "left": N — N px from the element's left edge, not its middle
//   {"move": [x, y], "steps": N, "gap": ms} — a finger held by a swipe with "hold" goes on to a point (no finger down: a step error);
//   {"clock": ms} — the touch events from here carry their own time, that many ms apart (0 — off)
//   {"mdown": "<css>"} — a real left press in the middle of the element, held (the :active state); {"drop": 1} releases it
//   {"rclick": "<css>"} — right click   {"press": "<css>", "ms": 650} — long finger press (touch)
//   {"motion": "reduce"} — the system asks for no animation (prefers-reduced-motion); "no-preference" — as usual
//   {"touch": true} — the page as on a touch screen (pointer: coarse, hover: none); false — the mouse again
//   {"swipe": [x0, y0, x1, y1]} — a finger drag from one point to another (touch stays on); the same point twice — a tap there;
//   "hold": true — the finger stays down at the end (look at the page mid-gesture), {"lift": 1} takes it off, {"cancel": 1} is the system taking it (a call, an edge swipe), {"second": [x, y]} a second finger landing on a held one (the swipe says "fingers": 2); "back": true — the finger goes to the end point and returns to the start before it lifts; "steps": N, "pause": ms
//   — the moves and the wait between them (a slow drag, 6 and 16 by default)
//   {"safe": {"top": 47, "bottom": 34}} — the safe area of a phone with a notch (env(safe-area-inset-*)); {"safe": null} — none
//   {"reduce": true} — "reduce motion" on (the page's prefers-reduced-motion); false — off again; the colour scheme stays as it was set
//   {"cpu": 6} — the page's CPU 6 times slower (as under machine load); 1 — normal, at the end of the steps — by itself
// Prints a JSON list of results; a step error — exit code 1. A CDP call with no answer within CALL_MS (40 s times
// HUB_TEST_SLOW above 1; env HUB_TEST_CDP_CALL_MS — another limit) is an error "timed out waiting for <method>" — exit
// code 1 with the steps done so far: a page that stopped answering does not hold the test, and an "until" waits at most
// its ms plus one call. The caller that waits for the helper only so long says so in HUB_TEST_CDP_RUN_MS (a little under
// its own wait): past it the helper stops the same way with "the steps took over N ms" and the step it was at, so the
// caller's red names the step, not only its own timeout.
const [port, stepsJson] = process.argv.slice(2);
const SLOW = ((k) => (Number.isFinite(k) && k > 1 ? k : 1))(Number(process.env.HUB_TEST_SLOW));   // stretches, never shrinks
const CALL_MS = Number(process.env.HUB_TEST_CDP_CALL_MS) || 40000 * SLOW;
const RUN_MS = Number(process.env.HUB_TEST_CDP_RUN_MS) || 0;
const out = [];
let at = "the start, before the first step", calling = "", cpu = 1, stopping = false;
// The tab is shared between the test steps: a stop on a limit takes the CPU throttling off first, as the usual end does —
// one call past the answers still owed, RESET_MS for its answer, and the exit either way (a silent tab gets no answer)
const RESET_MS = 2000;
const stop = (error) => {
  if (stopping) return;
  stopping = true;
  out.push({ ok: false, error });
  const leave = () => { console.log(JSON.stringify(out)); process.exit(1); };
  if (cpu === 1 || ws.readyState !== 1) return leave();
  const i = ++id;
  wait.set(i, leave);
  setTimeout(leave, RESET_MS);
  ws.send(JSON.stringify({ id: i, method: "Emulation.setCPUThrottlingRate", params: { rate: 1 } }));
};
const timedOut = (what) => setTimeout(() => stop(`timed out waiting for ${what} (${CALL_MS} ms)`), CALL_MS);
if (RUN_MS > 0) setTimeout(() => stop(`the steps took over ${RUN_MS} ms; stopped at ${at}`
  + (calling ? `, waiting for ${calling} (a call's limit: ${CALL_MS} ms)` : "")), RUN_MS).unref();
let fuse = timedOut("the tab list");
const tabs = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
clearTimeout(fuse);
const ws = new WebSocket(tabs.find((t) => t.type === "page").webSocketDebuggerUrl);
let id = 0;
const wait = new Map();
const errs = [];
ws.onmessage = (m) => {
  const d = JSON.parse(m.data);
  if (d.id && wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); }
  else if (d.method === "Runtime.exceptionThrown") errs.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
  else if (d.method === "Runtime.consoleAPICalled" && d.params.type === "error") errs.push(d.params.args.map((a) => a.value || a.description).join(" "));
};
fuse = timedOut("the tab's socket");
await new Promise((r) => (ws.onopen = r));
clearTimeout(fuse);
let clock = null;   // {"clock": ms}: the touch events that follow carry their own time, that many ms apart
let fingerDown = false;   // a touch has started and has not ended: what {"move"} needs
const send = (method, params = {}) => new Promise((r) => {
  if (method === "Input.dispatchTouchEvent" && params.type) fingerDown = params.type !== "touchEnd" && params.type !== "touchCancel";
  if (clock && method === "Input.dispatchTouchEvent") params = { ...params, timestamp: (clock.t += clock.dt / 1000) };
  const i = ++id, fuse = timedOut(method);
  calling = method;
  wait.set(i, (d) => { clearTimeout(fuse); calling = ""; r(d); });
  ws.send(JSON.stringify({ id: i, method, params }));
});
// headless Chrome puts a download attachment into ~/Downloads of whoever runs the tests — do not download
await send("Page.setDownloadBehavior", { behavior: "deny" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// an error of CDP itself (the document changed under the call: "back" loaded the page anew) is "no value yet", not a crash
const js = async (expr) => (await send("Runtime.evaluate", { expression: expr, returnByValue: true })).result?.result?.value;
// the system theme is light, as the tests expect: headless Chrome on Windows follows the machine's dark mode ({"shot",
// "theme"} still sets its own). The override ends with each run, so on a dark machine the page is dark here again: wait
// until the switch's transitions end (a button's border-color, 120 ms), or the first step reads a colour half-way
const dark = await js("matchMedia('(prefers-color-scheme: dark)').matches");
// the emulated media as the steps set them: every setEmulatedMedia carries both ("size" with a scheme, "reduce"), so one step never undoes the other
const media = { scheme: "light", reduce: false };
const emulate = () => send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: media.scheme },
  { name: "prefers-reduced-motion", value: media.reduce ? "reduce" : "no-preference" }] });
await emulate();
for (const end = Date.now() + 2000; dark && Date.now() < end && await js("document.getAnimations().some((a) => a instanceof CSSTransition)");) await sleep(50);
const text = async () => (await js("document.querySelector('main') ? document.querySelector('main').innerText : ''")) ?? "";
// a point on the element (fraction f of its height); show — first scroll it into view (if visible — do not move: a drag
// target found before scrolling will not go off the edge)
const spot = (sel, f = 0.5, show = false) => js(`(() => { const n = document.querySelector(${JSON.stringify(sel)}); if (!n) return null;
  ${show ? "n.scrollIntoView({ block: 'nearest' });" : ""} const r = n.getBoundingClientRect(); return [r.left + Math.min(40, r.width / 2), r.top + r.height * ${f}]; })()`);
const fail = (what) => { out.push({ ...what, ok: false }); console.log(JSON.stringify(out)); process.exit(1); };
let lastTouch = null;   // where a held finger stands (a "second" finger lands next to it)
let held = null, window_ = null;   // window_: what a "size" step set
for (const [n, s] of JSON.parse(stepsJson).entries()) {
  at = `step ${n + 1}: ${JSON.stringify(s).slice(0, 160)}`;
  if (s.sleep) {
    await sleep(s.sleep);
    out.push({ sleep: s.sleep });
  } else if (s.tz) {   // {"tz": "Etc/GMT+3"} — the page's time zone, whatever the machine's (a time the test knows)
    await send("Emulation.setTimezoneOverride", { timezoneId: s.tz });
    out.push({ tz: s.tz });
  } else if (s.eval) {
    out.push({ eval: await js(s.eval) });
  } else if (s.until) {
    const end = Date.now() + (s.ms || 5000);
    let v = await js(s.until);
    while (!v && Date.now() < end) { await sleep(100); v = await js(s.until); }
    out.push({ until: v });
  } else if (s.errors) {
    await send("Runtime.enable");
    await send("Page.reload");
    await sleep(s.errors);
    out.push({ errors: errs.slice(0, 5).map((e) => String(e).slice(0, 300)) });
  } else if (s.local) {
    await send("Page.addScriptToEvaluateOnNewDocument", { source: Object.entries(s.local).map(([k, v]) =>
      `try { localStorage.setItem(${JSON.stringify(k)}, ${JSON.stringify(v)}) } catch {}`).join(";") });
    out.push({ local: Object.keys(s.local) });
  } else if (s.reduce !== undefined) {   // {"reduce": true} — "reduce motion" as set in the system; false — as it was
    media.reduce = !!s.reduce;
    await emulate();
    out.push({ reduce: !!s.reduce });
  } else if (s.size) {   // {"size": [951, 669], "fold": {"orientation": "vertical", "offset": 456, "maskLength": 40}}
    window_ = { width: s.size[0], height: s.size[1], deviceScaleFactor: s.dpr || 1, mobile: false, ...(s.fold ? { displayFeature: s.fold } : {}) };
    await send("Emulation.setDeviceMetricsOverride", window_);
    if (s.scheme) { media.scheme = s.scheme; await emulate(); }   // "dark" | "light"
    out.push({ size: s.size });
  } else if (s.shot) {
    if (!s.width && window_) await send("Emulation.setDeviceMetricsOverride", window_);   // the window a "size" step set
    else await send("Emulation.setDeviceMetricsOverride", { width: s.width || 1300, height: s.height || 900, deviceScaleFactor: 1, mobile: (s.width || 1300) < 600 });
    if (s.theme) { media.scheme = s.theme; await emulate(); }
    await sleep(400);
    let clip;
    if (s.full) {
      const h = await js("Math.max(...[...document.querySelectorAll('main .feed, main')].map((n) => n.scrollHeight))");
      await send("Emulation.setDeviceMetricsOverride", { width: s.width || 1300, height: Math.min(h + 120, 6000), deviceScaleFactor: 1, mobile: false });
      await sleep(400);
    }
    const r = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: !!s.full,
      ...(s.clip ? { clip: { x: s.clip[0], y: s.clip[1], width: s.clip[2], height: s.clip[3], scale: s.scale || 1 } } : {}) });
    (await import("node:fs")).writeFileSync(s.shot, Buffer.from(r.result.data, "base64"));
    if (window_) await send("Emulation.setDeviceMetricsOverride", window_);   // a shot of its own size ends only itself, not the "size" window
    out.push({ shot: s.shot });
  } else if (s.go) {
    await send("Page.enable");
    // feed view — "Detailed" unless the step sets its own ("feed": "compact" | "minimal", null — as in a fresh browser)
    const feed = s.feed === undefined ? "localStorage.setItem('hub.feed', 'full')"
      : s.feed === null ? "localStorage.removeItem('hub.feed')" : `localStorage.setItem('hub.feed', ${JSON.stringify(s.feed)})`;
    // the "Brief" checkboxes (Settings tab) — from the step ("brief": {"steps": false}), otherwise the defaults
    const brief = s.brief ? `localStorage.setItem('hub.brief', ${JSON.stringify(JSON.stringify(s.brief))})` : "localStorage.removeItem('hub.brief')";
    const look = s.look === null ? "" : ["hub.theme", "files.theme"].map((k) =>
      `if (!localStorage.getItem('${k}')) localStorage.setItem('${k}', '{"id":"core:classic"}')`).join("; ");
    await send("Page.addScriptToEvaluateOnNewDocument", { source: `try { ${feed}; ${brief}; ${look}; ${s.init || ""} } catch {}` });
    await send("Page.navigate", { url: s.go });
    out.push({ go: s.go });
  } else if (s.key) {
    const codes = { Tab: 9, Enter: 13, Escape: 27, " ": 32, PageUp: 33, PageDown: 34, End: 35, Home: 36, ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40 };
    const letter = /^[a-z]$/i.test(s.key);
    const code = s.key === " " ? "Space" : letter ? "Key" + s.key.toUpperCase() : s.key, vk = codes[s.key] ?? (letter ? s.key.toUpperCase().charCodeAt(0) : undefined);
    // "mods": ["ctrl", "shift", "meta", "alt"] — with the keys held (⌘F, Shift+Enter)
    const modifiers = (s.mods || []).reduce((m, k) => m | { alt: 1, ctrl: 2, meta: 4, shift: 8 }[k], 0);
    // "text": true — a letter as typed (the key event carries its character: it lands where the focus is after keydown)
    const extra = s.mods?.length ? {} : s.key === "Enter" ? { text: "\r" } : s.key === " " ? { text: " " } : s.text ? { text: s.key } : {};
    await send("Input.dispatchKeyEvent", { type: "keyDown", key: s.key, code, windowsVirtualKeyCode: vk, modifiers, ...extra });
    await send("Input.dispatchKeyEvent", { type: "keyUp", key: s.key, code, windowsVirtualKeyCode: vk, modifiers });
    await sleep(80);
    out.push({ key: s.key });
  } else if (s.typed != null) {   // {"typed": "text"} — type into the focused element (as from the keyboard, an input event)
    // ms: from sending the key until the page has handled it — the time a key waits behind the page's long tasks is in it
    const sent = performance.now();
    await send("Input.insertText", { text: s.typed });
    const ms = performance.now() - sent;
    await sleep(50);
    out.push({ typed: s.typed, ms });
  } else if (s.wheel) {   // a real mouse wheel over the feed: {"wheel": -120} — up, {"wheel": -120, "times": 5} — several
    const at = s.over === "held" && held ? held   // the wheel where the mouse is held (mid-drag)
      : s.on ? await js(`(() => { const e = document.querySelector(${JSON.stringify(s.on)}); if (!e) return null; const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()`)   // over this element
      : await js("(() => { const r = document.querySelector('main .feed').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()");
    if (!at) fail({ wheel: s.wheel, on: s.on });
    for (let i = 0; i < (s.times || 1); i++) {
      await send("Input.dispatchMouseEvent", { type: "mouseWheel", x: at[0], y: at[1], deltaX: 0, deltaY: s.wheel });
      await sleep(s.every || 30);
    }
    out.push({ wheel: s.wheel });
  } else if (s.hash) {
    await js(`location.hash = ${JSON.stringify(s.hash)}`);
    out.push({ hash: s.hash });
  } else if (s.wait || s.gone) {
    const t = s.wait || s.gone, end = Date.now() + (s.ms || 8000);
    let ok = false;
    while (Date.now() < end) { const has = (await text()).includes(t); if (s.wait ? has : !has) { ok = true; break; } await sleep(100); }
    out.push({ [s.wait ? "wait" : "gone"]: t, ok });
    if (!ok) { console.log(JSON.stringify(out)); console.error(await text()); process.exit(1); }
  } else if (s.count) {
    out.push({ count: s.count, n: (await text()).split(s.count).length - 1 });
  } else if (s.click) {
    const ok = await js(`(() => { for (const b of document.querySelectorAll('button, a')) if (b.innerText.trim().startsWith(${JSON.stringify(s.click)})) { b.click(); return true; } return false; })()`);
    out.push({ click: s.click, ok });
    if (!ok) { console.log(JSON.stringify(out)); process.exit(1); }
  } else if (s.href) {
    out.push({ href: s.href, url: await js(`(() => { for (const a of document.querySelectorAll('main a')) if (a.innerText.trim() === ${JSON.stringify(s.href)}) return a.href; return null; })()`) });
  } else if (s.manifest) {   // the app manifest as the browser parsed it: address, errors, parsed JSON
    const m = (await send("Page.getAppManifest")).result;
    out.push({ manifest: { url: m.url, errors: m.errors, data: m.data ? JSON.parse(m.data) : null } });
  } else if (s.frames) {   // addresses of the page's embedded frames (iframe); blocked by CSP — chrome-error://…
    const urls = [], walk = (n) => { for (const c of n.childFrames || []) { urls.push(c.frame.url); walk(c); } };
    walk((await send("Page.getFrameTree")).result.frameTree);
    out.push({ frames: urls });
  } else if (s.drag) {
    const a = await spot(s.drag, 0.5, true), b = await spot(s.to, s.at ?? 0.5);
    if (!a || !b) fail({ drag: s.drag, to: s.to });
    const n = s.clicks || 1, mouse = (type, x, y, buttons, c = n) => send("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons, clickCount: c });
    for (let c = 1; c < n; c++) { await mouse("mousePressed", a[0], a[1], 1, c); await mouse("mouseReleased", a[0], a[1], 0, c); }
    await mouse("mousePressed", a[0], a[1], 1);
    if (s.between) await js(s.between);
    for (let i = 1; i <= 10; i++) { await mouse("mouseMoved", a[0] + (b[0] - a[0]) * i / 10, a[1] + (b[1] - a[1]) * i / 10, 1); await sleep(25); }
    if (s.keep) held = b; else await mouse("mouseReleased", b[0], b[1], 0);
    await sleep(80);
    out.push({ drag: s.drag, to: s.to });
  } else if (s.hover) {
    const a = await spot(s.hover, 0.5, true);
    if (!a) fail({ hover: s.hover });
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: a[0], y: a[1], button: "none", buttons: 0 });
    await sleep(80);
    out.push({ hover: s.hover });
  } else if (s.drop) {
    if (held) await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: held[0], y: held[1], button: "left", buttons: 0, clickCount: 1 });
    held = null;
    await sleep(80);
    out.push({ drop: 1 });
  } else if (s.dropfiles) {
    const a = await spot(s.on, 0.5, true);
    if (!a) fail({ dropfiles: s.dropfiles, on: s.on });
    const data = { items: [], files: s.dropfiles, dragOperationsMask: 1 };
    for (const type of ["dragEnter", "dragOver", "drop"]) await send("Input.dispatchDragEvent", { type, x: a[0], y: a[1], data });
    await sleep(80);
    out.push({ dropfiles: s.dropfiles.length });
  } else if (s.move) {   // a held finger goes on from where it stands to [x, y] in `steps` moves `gap` ms apart (a swipe with "hold" put it there)
    if (!fingerDown || !lastTouch) fail({ move: s.move, why: "no finger down" });
    const [x1, y1] = s.move, n = s.steps || 6, { x: x0, y: y0 } = lastTouch;
    for (let k = 1; k <= n; k++) {
      await send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: x0 + (x1 - x0) * k / n, y: y0 + (y1 - y0) * k / n }] });
      await sleep(s.gap ?? 16);
    }
    lastTouch = { x: x1, y: y1 };
    out.push({ move: s.move });
  } else if (s.clock !== undefined) {   // {"clock": 8}: the touch events from here on are 8 ms apart on their own clock, whatever the machine does between them (a flick without the wall clock); 0 — as they come
    clock = s.clock ? { dt: s.clock, t: Date.now() / 1000 } : null;
    out.push({ clock: s.clock });
  } else if (s.mclick || s.tap) {
    const sel = s.mclick || s.tap;
    const a = await js(`(() => { const n = document.querySelector(${JSON.stringify(sel)}); if (!n) return null; n.scrollIntoView({ block: "nearest" });
      const r = n.getBoundingClientRect(), x = r.left + ${s.left ?? "r.width / 2"}, y = r.top + r.height / 2, h = document.elementFromPoint(x, y);
      return [x, y, h ? h.tagName.toLowerCase() + "." + [...h.classList].join(".") : null, h === n || n.contains(h)]; })()`);
    if (!a || !a[3]) fail({ [s.mclick ? "mclick" : "tap"]: sel, hit: a && a[2] });   // not found, or covered by another element
    if (s.tap) {
      await send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 1 });
      await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: a[0], y: a[1] }] });
      await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    } else {
      await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: a[0], y: a[1], button: "none", buttons: 0 });
      for (let n = 1; n <= (s.clicks || 1); n++) {
        await send("Input.dispatchMouseEvent", { type: "mousePressed", x: a[0], y: a[1], button: "left", buttons: 1, clickCount: n });
        await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: a[0], y: a[1], button: "left", buttons: 0, clickCount: n });
      }
    }
    await sleep(120);
    out.push({ [s.mclick ? "mclick" : "tap"]: sel, hit: a[2], on: a[3] });
  } else if (s.mdown) {
    const a = await js(`(() => { const n = document.querySelector(${JSON.stringify(s.mdown)}); if (!n) return null; n.scrollIntoView({ block: "nearest" });
      const r = n.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2, h = document.elementFromPoint(x, y);
      return [x, y, h ? h.tagName.toLowerCase() + "." + [...h.classList].join(".") : null, h === n || n.contains(h)]; })()`);
    if (!a || !a[3]) fail({ mdown: s.mdown, hit: a && a[2] });
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: a[0], y: a[1], button: "none", buttons: 0 });
    await send("Input.dispatchMouseEvent", { type: "mousePressed", x: a[0], y: a[1], button: "left", buttons: 1, clickCount: 1 });
    held = a;
    out.push({ mdown: s.mdown, hit: a[2] });
  } else if (s.rclick) {
    const a = await spot(s.rclick, 0.5, true);
    if (!a) fail({ rclick: s.rclick });
    for (const type of ["mousePressed", "mouseReleased"])
      await send("Input.dispatchMouseEvent", { type, x: a[0], y: a[1], button: "right", buttons: type === "mousePressed" ? 2 : 0, clickCount: 1 });
    await sleep(80);
    out.push({ rclick: s.rclick });
  } else if (s.press) {
    const a = await spot(s.press, 0.5, true);
    if (!a) fail({ press: s.press });
    await send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 1 });
    await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: a[0], y: a[1] }] });
    await sleep(s.ms || 650);
    await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    await sleep(80);
    out.push({ press: s.press });
  } else if (s.swipe) {
    const [x0, y0, x1, y1] = s.swipe, n = s.steps || 6;
    await send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: s.fingers || 1 });
    await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: x0, y: y0 }] });
    for (let k = 1; k <= n; k++) {
      await send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: x0 + (x1 - x0) * k / n, y: y0 + (y1 - y0) * k / n }] });
      await sleep(s.pause ?? 16);
    }
    for (let k = n - 1; s.back && k >= 0; k--) {   // "back": the finger returns to where it started before it lifts
      await send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: x0 + (x1 - x0) * k / n, y: y0 + (y1 - y0) * k / n }] });
      await sleep(s.pause ?? 16);
    }
    if (!s.hold) await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    else lastTouch = { x: x1, y: y1 };
    await sleep(120);
    out.push({ swipe: s.swipe });
  } else if (s.second) {
    await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ ...lastTouch, id: 0 }, { x: s.second[0], y: s.second[1], id: 1 }] });
    await sleep(120);
    out.push({ second: s.second });
  } else if (s.motion) {
    await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: "light" }, { name: "prefers-reduced-motion", value: s.motion }] });
    out.push({ motion: s.motion });
  } else if (s.lift) {
    await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    await sleep(120);
    out.push({ lift: true });
  } else if (s.cancel) {
    await send("Input.dispatchTouchEvent", { type: "touchCancel", touchPoints: [] });
    await sleep(120);
    out.push({ cancel: true });
  } else if (s.safe !== undefined) {
    const k = s.safe || {};
    await send("Emulation.setSafeAreaInsetsOverride", { insets: { top: k.top || 0, bottom: k.bottom || 0, left: k.left || 0, right: k.right || 0 } });
    out.push({ safe: s.safe });
  } else if (s.touch !== undefined) {
    await send("Emulation.setTouchEmulationEnabled", { enabled: !!s.touch, maxTouchPoints: 1 });
    out.push({ touch: !!s.touch });
  } else if (s.cpu) {
    cpu = s.cpu;   // before the call: one that got no answer may still have been applied
    await send("Emulation.setCPUThrottlingRate", { rate: s.cpu });
    out.push({ cpu: s.cpu });
  } else if (s.status) {
    out.push({ status: s.status, st: await js(`(() => { for (const r of document.querySelectorAll('main .row')) if (r.innerText.includes(${JSON.stringify(s.status)})) { const g = r.querySelector('[data-st]'); return g ? g.dataset.st : null; } return null; })()`) });
  }
}
await send("Emulation.setCPUThrottlingRate", { rate: 1 });   // the tab is shared between the test steps — do not leave the throttling on
console.log(JSON.stringify(out));
ws.close();
