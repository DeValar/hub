#!/usr/bin/env python3
"""The app's own skeleton of the list, from the page's.

The app opens on the list's skeleton from its first frame: the launch screen (iOS), then the window's own drawing over the
shell and over the hub's page until the page has drawn its skeleton (LoadingView, iOS and Android). All of it is the page's
skeleton (index.html #sk-list, the limits' plate; clean/clean.css "Loading skeletons") as the app's window shows it, 390
wide: measured here in a headless Chrome on a hub of its own (an empty journal, nothing of this machine's hub), never drawn
anew.

    python3 mobile/tools/skeleton.py            the measured skeleton against shell/skeleton.json: exit 1 when they differ
    python3 mobile/tools/skeleton.py --write    shell/skeleton.json written again
    python3 mobile/tools/skeleton.py --images   the launch screen's pictures (ios/App/App/Assets.xcassets/LaunchSkeleton*)

shell/skeleton.json: the plates in points from the top of the page's viewport (under the status bar and the window's strip),
`x` from the start edge or `end` from the far one; the list's box (its top, its sides from the edges, its fades); the ground and the plates' colour,
light and dark (RGBA, alpha 0..1); the band of light that sweeps the list (`shine`: its colour, width, sweep and curve). tests/test_web_e2e.py measures the page the same way and checks the file still agrees.
"""
import base64
import json
import os
import shutil
import struct
import sys
import tempfile
import threading
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
MOBILE = os.path.dirname(HERE)
REPO = os.path.dirname(MOBILE)
SPEC = os.path.join(MOBILE, "shell", "skeleton.json")
MEASURE = os.path.join(HERE, "skeleton-measure.js")
ASSETS = os.path.join(MOBILE, "ios", "App", "App", "Assets.xcassets")
WIDTH, HEIGHT = 390, 741   # the app's window on a 6.1" iPhone under its status bar (the page's own reference)
TOLERANCE = 0.5            # px: a measure apart by less is the same plate

# the app's window as the page sees it (first-paint.js, sidebar.js appSwitch): its User-Agent mark and its channel; the hub's
# stream never opens, so the page stands on its skeleton
APP = ("{ const u = navigator.userAgent + ' AgentsHub/1.0 (iOS) AgentsHubSwitch/1';"
       " Object.defineProperty(Navigator.prototype, 'userAgent', { get: () => u }); }"
       " window.webkit = { messageHandlers: { hubSwitch: { postMessage() {} } } };")
HELD = "window.EventSource = class { constructor() {} addEventListener() {} close() {} };"


def rgba(css):
    """'rgb(241, 241, 243)' / 'rgba(0, 0, 0, 0.06)' -> [241, 241, 243, 1]."""
    n = [float(v) for v in css[css.index("(") + 1:css.rindex(")")].replace("/", ",").split(",") if v.strip()]
    return [int(n[0]), int(n[1]), int(n[2]), round(n[3], 3) if len(n) > 3 else 1]


def shine(light, dark):
    """The list's band of light: its colour in both looks, its width (a part of the list's box, `list` start..end, which
    also clips it), its sweep from `from` to `to` band widths in `ms`, linear and endless, start to end. The windows run it on the wall clock's phase (Unix ms % ms), as the
    page does (js/skeleton.js), so the hand-over shows one band. None — the page has no band (then the plates stand still)."""
    a, b = light.get("shine"), dark.get("shine")
    if not a or not b:
        return None
    return {"light": rgba(a["color"]), "dark": rgba(b["color"]), "width": a["width"], "from": a["from"], "to": a["to"],
            "ms": a["ms"], "easing": a["easing"]}


def spec(light, dark):
    """The file's content from the page measured light and dark (the geometry is the same; the colours are each its own)."""
    return {
        "about": "The page's skeleton of the list as the app's window shows it before the hub's first snapshot, "
                 "measured 390 wide by mobile/tools/skeleton.py: the app draws it from its first frame until the page has "
                 "drawn its own. Do not edit: run the tool.",
        "width": light["width"],
        "list": {k: light["list"][k] for k in ("top", "start", "end", "fadeIn", "fadeOut")},
        "ground": {"light": rgba(light["ground"]), "dark": rgba(dark["ground"])},
        "plate": {"light": rgba(light["plate"]), "dark": rgba(dark["plate"])},
        "shine": shine(light, dark),
        "plates": light["plates"],
    }


def dumps(s):
    """The file's text: a key a line, a plate a line."""
    one = lambda v: json.dumps(v, separators=(", ", ": "))  # noqa: E731
    lines = [f' "{k}": {one(v)},' for k, v in s.items() if k != "plates"]
    plates = ",\n".join(f"  {one(p)}" for p in s["plates"])
    return "{\n" + "\n".join(lines) + '\n "plates": [\n' + plates + "\n ]\n}\n"


def differences(want, got):
    """What of `got` (spec()) is not as `want` (the file): [] — the same within TOLERANCE."""
    out = []

    def near(a, b, path):
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                if k == "about":
                    continue
                if k not in a or k not in b:
                    out.append(f"{path}{k}: only in {'the page' if k in b else 'the file'}")
                else:
                    near(a[k], b[k], f"{path}{k}.")
        elif isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                out.append(f"{path[:-1]}: {len(a)} in the file, {len(b)} on the page")
            for i, (x, y) in enumerate(zip(a, b)):
                near(x, y, f"{path}{i}.")
        elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
            if abs(a - b) > (0.01 if isinstance(a, float) and a < 1 and path.startswith(("ground", "plate", "shine")) else TOLERANCE):
                out.append(f"{path[:-1]}: {a} in the file, {b} on the page")
        elif a != b:
            out.append(f"{path[:-1]}: {a!r} in the file, {b!r} on the page")
    near(want, got, "")
    return out


class Hub:
    """The page of a hub of its own, on a free port: an empty journal, empty settings, nothing of this machine's hub."""

    def __enter__(self):
        sys.path.insert(0, REPO)
        self.state = tempfile.mkdtemp(prefix="hub-skeleton-")
        cfg = os.path.join(self.state, "hub.json")
        with open(cfg, "w", encoding="utf-8") as f:
            f.write("{}\n")
        os.makedirs(os.path.join(self.state, "cfg"), exist_ok=True)
        self.env = {k: os.environ.get(k) for k in ("HUB_STATE_DIR", "HUB_CONFIG", "HUB_CONFIG_DIR")}
        os.environ.update(HUB_STATE_DIR=self.state, HUB_CONFIG=cfg, HUB_CONFIG_DIR=os.path.join(self.state, "cfg"))
        from modules.web.server import Web
        self.web = Web(self.state)
        self.srv = self.web.serve(port=0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *a):
        self.srv.shutdown()
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.state, ignore_errors=True)


def page(hub, theme, height=HEIGHT, scale=1):
    """A tab of the app's window on the hub's page in Clean (light|dark), its skeleton standing."""
    from modules.proof import cdp
    p = cdp.Page()
    p.call("Page.addScriptToEvaluateOnNewDocument", {"source": APP + HELD})
    p.viewport(WIDTH, height, scale=scale, mobile=True)
    p.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": theme}]})
    url = f"http://127.0.0.1:{hub.port}"
    p.goto(url + "/#/__blank", wait=0.5)
    p.js("localStorage.clear(); localStorage.setItem('hub.theme', %s); 1" % json.dumps(json.dumps({"id": "core:clean-" + theme})))
    p.goto("about:blank", wait=0.1)
    p.goto(url + "/#/sessions", wait=0.3)
    for _ in range(100):
        if p.js("!!document.getElementById('sk-list') && document.documentElement.classList.contains('app-switch')"):
            break
        p.pump(0.1)
    p.pump(0.6)   # the fonts and the plates' fade-in
    return p


def measure(hub, theme):
    p = page(hub, theme)
    try:
        with open(MEASURE, encoding="utf-8") as f:
            return json.loads(p.js(f.read()))
    finally:
        p.close()


def png(width, height, rows):
    """A PNG of RGBA rows (bytes of width*4 each), stdlib only."""
    raw = b"".join(b"\0" + r for r in rows)

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def imageset(name, files, mirrors=False):
    """An image set of the asset catalog: files — {(appearance, scale): png bytes}, appearance "" or "dark". `mirrors`: the
    picture is drawn for a left-to-right language and mirrored in a right-to-left one (Xcode's "Left to Right, Mirrors"),
    as the page mirrors its skeleton."""
    d = os.path.join(ASSETS, name + ".imageset")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    images = []
    for (look, scale), data in sorted(files.items()):
        fn = f"{name}{'-dark' if look else ''}@{scale}x.png"
        with open(os.path.join(d, fn), "wb") as f:
            f.write(data)
        e = {"filename": fn, "idiom": "universal", "scale": f"{scale}x"}
        if mirrors:
            e["language-direction"] = "left-to-right"
        if look:
            e["appearances"] = [{"appearance": "luminosity", "value": "dark"}]
        images.append(e)
    with open(os.path.join(d, "Contents.json"), "w", encoding="utf-8") as f:
        json.dump({"images": images, "info": {"author": "xcode", "version": 1}}, f, indent=2)
        f.write("\n")


def images(hub, s):
    """The launch screen's three pictures, shot from the page's own skeleton on a clear ground: the plates at the start of
    the rows (LaunchSkeleton, held to the leading edge), the ones at their end (LaunchSkeletonEnd, the trailing edge) — so a
    wider or narrower phone keeps them where the page puts them — and the list's fade at the bottom (LaunchSkeletonFade, the
    ground's colour, stretched across)."""
    from modules.proof import cdp
    tall = 1000   # taller than the plates: no fade of the list's end in the picture (LaunchSkeletonFade is that)
    bottom = max(p["y"] + p["h"] for p in s["plates"])
    cut = int(bottom) + 2
    end_w = int(max(p["end"] + p["w"] for p in s["plates"] if "end" in p)) + 2
    # only the plates: the head (the hub's name, the chips, ☰) is the page's own type, which the launch screen has not
    only = ("html, body { background: transparent !important; } html * { visibility: hidden !important; }"
            " %s { visibility: visible !important; }")
    parts = {"LaunchSkeleton": only % "#sk-list :is(.sk-av, .sk-gh, .sk-n, .sk-p)",
             "LaunchSkeletonEnd": only % ":is(#sk-list .sk-t, .sk-tabs > .sk-lim)"}
    for name, css in parts.items():
        files = {}
        for look in ("", "dark"):
            for scale in (2, 3):
                p = page(hub, look or "light", height=tall, scale=scale)
                try:
                    p.call("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}})
                    p.js("(() => { const s = document.createElement('style'); s.textContent = %s; document.head.append(s); return 1; })()" % json.dumps(css))
                    p.pump(0.3)
                    x = 0 if name == "LaunchSkeleton" else WIDTH - end_w
                    w = WIDTH if name == "LaunchSkeleton" else end_w
                    shot = p.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False,
                                                             "clip": {"x": x, "y": 0, "width": w, "height": cut, "scale": 1}})
                    files[(look, scale)] = base64.b64decode(shot["data"])
                finally:
                    p.close()
        imageset(name, files, mirrors=True)   # in Arabic the page's plates are mirrored, and so are the pictures
    # the fade: the list's last fadeOut points go from the plates to the ground (the page's mask), 1 wide, stretched
    files = {}
    for look in ("", "dark"):
        r, g, b, _ = s["ground"]["dark" if look else "light"]
        for scale in (1, 2, 3):
            h = int(s["list"]["fadeOut"] * scale)
            rows = [bytes((r, g, b, round(255 * (i + 0.5) / h))) * scale for i in range(h)]
            files[(look, scale)] = png(scale, h, rows)   # 1 point wide, stretched across by the launch screen
    imageset("LaunchSkeletonFade", files)


def main(argv):
    with Hub() as hub:
        got = spec(measure(hub, "light"), measure(hub, "dark"))
        if "--write" in argv:
            with open(SPEC, "w", encoding="utf-8") as f:
                f.write(dumps(got))
            print(SPEC)
        if "--images" in argv:
            images(hub, got)
            print(ASSETS)
        if "--write" in argv or "--images" in argv:
            return 0
        with open(SPEC, encoding="utf-8") as f:
            bad = differences(json.load(f), got)
        for line in bad:
            print(line)
        return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
