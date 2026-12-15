// The look chosen in this browser, set before the first paint: a plain script in <head>, not a module (main.js and themes.js
// run after the page is drawn, and the whole page moved into Clean's layout under the reader: a layout shift of 0.56 on a
// desktop, 0.9 on a phone). Only Clean's classes and the text size; themes.js applies the rest (icons, a plugin's theme)
// as before. The tables mirror themes.js (BUILTIN, MOVED) and textscale.js (STEPS); "Files" does the same in its theme.js
(() => {
  const root = document.documentElement;
  // the page's state for the phone app (appstate.js, mobile/PAGE-CONTRACT.md): on, empty, from the first paint — the app
  // tells this page from an earlier hub's (no attribute) before the modules run
  root.dataset.hubState = "";
  const BUILTIN = { "core:clean": "auto", "core:clean-light": "light", "core:clean-dark": "dark", "core:classic": "" };
  const MOVED = { "kalimullin:clean:clean.json": "core:clean-light", "kalimullin:clean:clean-dark.json": "core:clean-dark" };
  const STEPS = ["1.0667", "1.2", "1.3333"], OLD = { "1": "1.0667", "1.125": "1.2", "1.25": "1.3333" };
  let id = "", scale = "";
  try {
    id = JSON.parse(localStorage.getItem("hub.theme") || "null")?.id || "";
    scale = localStorage.getItem("hub.textScale") || "";
  } catch { /* no storage: the defaults */ }
  id = MOVED[id] || id || "core:clean";   // nothing chosen — Clean
  const mode = Object.hasOwn(BUILTIN, id) ? BUILTIN[id] : undefined;   // undefined — a plugin's theme: themes.js applies it
  if (mode) {
    const dark = mode === "dark" || (mode === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
    root.classList.add("th-clean");
    root.classList.toggle("th-clean-dark", dark);
    // the fonts every Clean chat is set in (Geist for the text, Lora's latin cut for the title) start loading now: asked for by the CSS
    // they begin only when the first text is laid out, the feed's rows are drawn in the fallback face and again in the font when it
    // comes (font-display: swap) — every letter changes shape on screen, some lines re-wrap. Only these two: the cyrillic Lora and the
    // mono are not on every screen, a preloaded font the page does not use is a wasted request. The addresses are those the
    // stylesheets resolve to (the same /static/v/<version>/ as this script), so it is one request each; where this script's address is
    // not of that shape nothing is preloaded
    const at = (document.currentScript?.src || "").match(/^(.*\/)js\/first-paint\.js(?:\?.*)?$/);
    if (at) {
      for (const f of ["clean/f/GeistVariable.woff2", "clean/lora-700-latin.woff2"]) {
        const link = document.createElement("link");
        link.rel = "preload";
        link.as = "font";
        link.type = "font/woff2";
        link.crossOrigin = "anonymous";
        link.href = at[1] + f;
        document.head.append(link);
      }
    }
  }
  // what the early "All | Now" track of a phone (index.html, js/skeleton.js) needs from the choices made in this browser: "Now" chosen
  // (sidebar.js: hub.sidebar) is the pressed one from the first frame, and "Counts in the list" (clean.js sets the same class later)
  // keeps the room of the badges, so the track does not change when the snapshot comes
  if (mode) {
    try {
      if (localStorage.getItem("hub.sidebar") === "active") root.classList.add("sk-now");
      const opts = JSON.parse(localStorage.getItem("hub.opt.core:clean") || "null") || {};
      if (opts.counts === true) root.classList.add("th-clean-counts");
    } catch { /* no storage or a broken record: the defaults */ }
  }
  // the widths of the two columns the person dragged (main.js: leftW, rightW; the same bounds and the same "272 is the default,
  // not a chosen width" rule): with them in CSS from the first frame the list does not narrow under the reader once main.js runs
  try {
    const left = Number(localStorage.getItem("hub.leftW")) || 0, right = Number(localStorage.getItem("hub.rightW")) || 0;
    // a folded list is not shown at its saved width for the first frames and then folded: the width waits for main.js
    if (left && left !== 272 && localStorage.getItem("hub.leftFolded") !== "1") root.style.setProperty("--saved-left-w", `${Math.round(Math.min(520, Math.max(200, left)))}px`);
    if (right) root.style.setProperty("--saved-right-w", `${Math.round(Math.min(760, Math.max(300, right)))}px`);
  } catch { /* no storage: the defaults */ }
  scale = OLD[scale] || scale;
  if (STEPS.includes(scale)) root.style.setProperty("--ui-scale", scale);
  // the hub's phone app (its window marks the User-Agent "AgentsHub/<version> (iOS)" or "(Android)"): the page goes to
  // the screen's edges — viewport-fit=cover, the safe area kept by the page's own padding (html.in-app in the CSS), and
  // the app stretches its window when it sees the page asked for it; a browser and the desktop app keep the page as is
  if (/\bAgentsHub\/[0-9.]+ \((iOS|Android)\)/.test(navigator.userAgent)) {
    root.classList.add("in-app");
    const vp = document.querySelector('meta[name="viewport"]');
    if (vp && !/viewport-fit/.test(vp.content)) vp.content += ", viewport-fit=cover";
    // a window that takes the way to its list of hubs from the page ("AgentsHubSwitch/1" in its User-Agent): ☰ has "Hubs", and
    // the window, seeing this class, drops its own strip when the phone has one hub only. An earlier app has no such mark
    if (/\bAgentsHubSwitch\/1\b/.test(navigator.userAgent)) root.classList.add("app-switch");
  }
  // a plugin's stylesheet (the css field, in <head> above this script) that its code turned off or narrowed in this
  // browser by media — a look the person switched off — keeps that media from the first frame: the code that sets it
  // runs only after the page is drawn. ext.js keeps the record (hub.sheetMedia: href → media) for what the plugin asked
  // through hub.addStyle(file, { on }); a sheet the plugin's code no longer speaks for goes back on once it registered
  try {
    const media = JSON.parse(localStorage.getItem("hub.sheetMedia") || "null") || {};
    for (const link of document.querySelectorAll("link[rel=stylesheet][data-plugin]")) {
      const m = media[link.getAttribute("href")];
      if (typeof m === "string") link.media = m;
    }
  } catch { /* no storage or a broken record: the sheets as the page has them */ }
})();
