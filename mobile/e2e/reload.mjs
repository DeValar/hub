// A step of the device test (android.e2e.mjs): the page reloads itself in a window already shown — an earlier hub's page
// after an update, the sign-in, a plugin. The last picture of the page before it stays and scrolls with nobody to draw
// what comes, so the loading screen is over it from the new document until the new page shows something of its own.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// past the WebView's cache, as after an update: the page's files are asked of the hub (the stand holds them)
async function reload(devtools, match) {
  const targets = await (await fetch(`http://127.0.0.1:${devtools}/json`, { signal: AbortSignal.timeout(5000) })).json();
  const ws = new WebSocket(targets.find((x) => x.type === "page" && x.url.includes(match)).webSocketDebuggerUrl);
  try {
    await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
    ws.send(JSON.stringify({ id: 1, method: "Page.reload", params: { ignoreCache: true } }));
    await sleep(300);
  } finally {
    ws.close();
  }
}

export async function reloadStep({ cdp, until, windowPage, loadingUp, tmp, adb, devtools }) {
  const hold = path.join(tmp, "hold-files");
  try {
    await cdp("localhost", "[...document.querySelectorAll('.hub')].find(b => b.textContent === 'Stand hub').click()");
    const port = await until("the window", async () => (await windowPage()).split(":")[2]?.replace(/\D.*$/, ""));
    const page = () => cdp(`127.0.0.1:${port}`, "[document.documentElement.dataset.snap, window.__was === 1]");
    await until("the list drawn", () => page().then(([s]) => s === "1"), 30000);
    await until("no loading screen", () => !loadingUp());
    await cdp(`127.0.0.1:${port}`, "(window.__was = 1, localStorage.removeItem('hub.first_screen.v2'), 1)");
    fs.writeFileSync(hold, "");
    await reload(devtools, `127.0.0.1:${port}`);
    await until("the new document", () => page().then(([s, was]) => !was && s !== "1"));
    for (let i = 0; i < 3; i++) {   // and it stays: the document has no files yet, nothing of its own to show
      assert.ok(loadingUp(), "the loading screen over the page that is on its way");
      await sleep(500);
    }
    fs.rmSync(hold, { force: true });
    await until("the list drawn again", () => page().then(([s]) => s === "1"), 30000);
    await until("the loading screen gone", () => !loadingUp());
  } finally {
    fs.rmSync(hold, { force: true });
  }
  adb("shell", "input", "keyevent", "KEYCODE_BACK");
  await until("back in the list", () => cdp("localhost", "document.querySelector('h1')?.textContent"));
}
