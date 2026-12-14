// The page's own skeleton of the list as the app's window draws it before the hub's first snapshot (index.html #sk-list, the
// limits' plate of the app's head; clean/clean.css "Loading skeletons"), measured: every plate a box in CSS px from the page's
// top-left, the ones at the row's far end measured from the right edge. mobile/tools/skeleton.py turns it into
// shell/skeleton.json, which the native launch screens draw; tests/test_web_e2e.py checks the two still agree. An expression:
// its value is the JSON text.
JSON.stringify((() => {
  const r2 = (v) => Math.round(v * 100) / 100;
  const W = document.documentElement.clientWidth;
  const shown = (e) => !!e && e.getClientRects().length > 0 && getComputedStyle(e).display !== "none";
  // a plate: the element's own box, or its ::before (the bars: a 12 high r4 bar in the slot of the live row's height)
  const box = (e, pseudo) => {
    const b = e.getBoundingClientRect();
    if (!pseudo) { const s = getComputedStyle(e); return { x: b.x, y: b.y, w: b.width, h: b.height, r: parseFloat(s.borderTopLeftRadius) || 0 }; }
    // a positioned ::before resolves its left and right to px: the time's bar (.sk-t) is the one held at the slot's end
    const s = getComputedStyle(e, "::before"), w = parseFloat(s.width), h = parseFloat(s.height), end = e.classList.contains("sk-t");
    const x = end ? b.right - (parseFloat(s.right) || 0) - w : b.x + (parseFloat(s.left) || 0);
    return { x, y: b.y + (b.height - h) / 2, w, h, r: parseFloat(s.borderTopLeftRadius) || 0, end };
  };
  const plates = [];
  const put = (b, end) => {
    const p = { x: r2(b.x), y: r2(b.y), w: r2(b.w), h: r2(b.h), r: r2(b.r) };
    if (end || b.end) { delete p.x; p.end = r2(W - b.x - b.w); }
    plates.push(p);
  };
  const lim = [...document.querySelectorAll(".sk-lim")].find(shown);
  if (lim) put(box(lim), true);
  const list = document.getElementById("sk-list");
  for (const e of list ? list.querySelectorAll(".sk-gh, .sk-av, .sk-n, .sk-p, .sk-t") : []) {
    if (!shown(e)) continue;
    put(box(e, !e.classList.contains("sk-av")));
  }
  const lb = list ? list.getBoundingClientRect() : { y: 0, bottom: 0 };
  const mask = list ? getComputedStyle(list).maskImage || getComputedStyle(list).webkitMaskImage : "";
  const stops = [...String(mask).matchAll(/(\d+(?:\.\d+)?)px/g)].map((m) => Number(m[1]));
  const plate = document.querySelector("#sk-list .sk-av");
  return {
    width: W, height: document.documentElement.clientHeight,
    list: { top: r2(lb.y), bottom: r2(lb.bottom), fadeIn: stops[0] ?? 0, fadeOut: stops[1] ?? 0 },
    ground: getComputedStyle(document.body).backgroundColor, plate: plate ? getComputedStyle(plate).backgroundColor : "",
    dark: document.documentElement.classList.contains("th-clean-dark"), plates,
  };
})())
