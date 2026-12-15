#!/usr/bin/env python3
"""The stores' screenshots of the phone app: the hub's page of the README's demo stand (an invented fleet, a temporary
state, no live hub — tools/dev/readme_demo.py) and the app's own first screen, shot in headless Chrome at a phone's and
an iPad's size and laid out under a headline of each language.

    python3 mobile/tools/store_shots.py [--out dist/store-shots]      (generated, not kept in git: ~20 MB)

Writes <out>/<store>/<lang>/<n>-<name>.png:
  play      1080 x 1920   (Google Play, phone: 9:16)
  iphone    1320 x 2868   (App Store, iPhone 6.9")
  ipad      2064 x 2752   (App Store, iPad 13")
Needs node, google-chrome (HUB_CHROME) and the mobile app's npm packages (npm run setup in mobile/)."""
import argparse
import html
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MOBILE = os.path.join(ROOT, "mobile")
CDP = os.path.join(ROOT, "tests", "e2e", "cdp.mjs")
FONTS = os.path.join(ROOT, "modules", "web", "static", "fonts")
CHROME = os.environ.get("HUB_CHROME", "google-chrome")

# the frames in the order the stores show them: the raw shot and its theme
FRAMES = [("ask", "light"), ("list", "light"), ("work", "dark"), ("hub", "light"), ("pair", "light")]
LANGS = ("en",)   # --langs: the headlines are mobile.store.shot_<name> of the core's catalogs (English where one lacks it)
SIZES = {"play": (1080, 1920, "phone"), "iphone": (1320, 2868, "phone"), "ipad": (2064, 2752, "ipad")}
# a fallback font of this machine lacks the "⎿" of a tool's result line: drawn as the corner it looks like
FIX = ("document.querySelectorAll('*').forEach(n => { for (const c of n.childNodes) if (c.nodeType === 3 && "
       "c.data.includes('\\u23bf')) c.data = c.data.replaceAll('\\u23bf', '\\u2514'); })")


# the shell's own screen in a frame's language: the languages the phone says it prefers
# (configurable: the script of each shot stays in the tab and the last one added wins, so these shots come last)
WISH = "Object.defineProperty(navigator, 'languages', {{ get: () => ['{0}'], configurable: true }})"


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_url(url, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=2).read()
            return
        except OSError:
            time.sleep(0.3)
    raise SystemExit(f"store_shots: {url} did not answer")


def cdp(port, steps):
    r = subprocess.run(["node", CDP, str(port), json.dumps(steps)], capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        raise SystemExit(f"store_shots: cdp: {r.stdout[-400:]}{r.stderr[-400:]}")
    return json.loads(r.stdout)


def shell_stand(work):
    """The app's shell as a page: its files, its texts and do-nothing plugins (a scanner, so its button shows)."""
    d = os.path.join(work, "shell")
    shutil.copytree(os.path.join(MOBILE, "shell"), d)
    subprocess.run(["node", "-e", "import('./tools/i18n.mjs').then(m => process.stdout.write(JSON.stringify("
                    "m.collect('../i18n'))))"], cwd=MOBILE, check=True, stdout=open(os.path.join(d, "i18n.json"), "w"))
    with open(os.path.join(d, "stand.js"), "w") as f:
        f.write("window.Capacitor = { Plugins: { CapacitorBarcodeScanner: { scanBarcode: async () => ({}) },"
                " App: { addListener() {}, getLaunchUrl: async () => null } } };\n")
    page = open(os.path.join(d, "index.html")).read()
    with open(os.path.join(d, "index.html"), "w") as f:
        f.write(page.replace('<script type="module"', '<script src="stand.js"></script><script type="module"'))
    return d


def demo_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("readme_demo", os.path.join(ROOT, "tools", "dev", "readme_demo.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def raw_shots(work, chrome_port, demo, shell_url, langs):
    """The page shots: a phone at 3x (390 x 844 pt), an iPad at 2x (1024 x 1366 pt). Every shot's page text is read
    right after it and checked as the README's shots are (readme_demo.forbidden: the forms of publication and this
    machine's names): a match writes nothing."""
    rd = demo_module()
    steps, pairs = [], []
    for kind, (w, h, scale) in {"phone": (390, 844, 3), "ipad": (1024, 1366, 2)}.items():
        clip = [0, 0, w, h]
        for theme in ("light", "dark"):
            def out(name, kind=kind, theme=theme, clip=clip, scale=scale):
                return [{"shot": os.path.join(work, f"{kind}-{name}-{theme}.png"), "clip": clip, "scale": scale},
                        {"eval": rd.SCAN}]
            steps += [{"size": [w, h], "scheme": theme}, {"touch": True}, {"local": {"hub.star": "gone", "hub.review": "gone", "hub.theme": '{"id":"core:clean"}'}},
                      {"go": demo, "look": None}, {"sleep": 2500}, {"eval": FIX}, {"eval": rd.NO_SETUP_BAR}, *out("hub"),
                      {"go": demo + "#/s/api", "look": None}, {"sleep": 2500}, {"eval": FIX}, {"eval": rd.NO_SETUP_BAR}, *out("ask"),
                      {"go": demo + "#/s/web", "look": None}, {"sleep": 2500}, {"eval": FIX}, {"eval": rd.NO_SETUP_BAR}, *out("work"),
                      {"go": demo, "look": None}, {"sleep": 2000}, {"click": "All sessions"}, {"sleep": 1500},
                      {"eval": FIX}, {"eval": rd.NO_SETUP_BAR}, *out("list")]
            for lang in langs:   # the app's own screen, after every page of the hub: its language stays in the tab
                pairs += [{"size": [w, h], "scheme": theme}, {"local": {"hubs.v1": "[]"}},
                          {"go": shell_url, "init": WISH.format(lang)}, {"sleep": 1000}, *out(f"pair-{lang}")]
    got = cdp(chrome_port, steps + pairs)
    names = rd.live_names()
    for r in got:
        if isinstance(r, dict) and isinstance(r.get("eval"), str):
            bad = rd.forbidden(r["eval"], names)
            if bad:
                raise SystemExit("store_shots: a page has personal data, nothing written:\n  " + "\n  ".join(bad))


STATUS = ('<svg width="66" height="12" viewBox="0 0 66 12"><rect x="0" y="7" width="3" height="5" rx="1"/>'
          '<rect x="5" y="5" width="3" height="7" rx="1"/><rect x="10" y="3" width="3" height="9" rx="1"/>'
          '<rect x="15" y="1" width="3" height="11" rx="1"/><rect x="40" y="0.5" width="22" height="11" rx="3" fill="none" '
          'stroke="currentColor" opacity=".45"/><rect x="42" y="2.5" width="18" height="7" rx="1.5"/>'
          '<rect x="63" y="4" width="1.6" height="4" rx=".8" opacity=".45"/></svg>')


def frame_html(w, h, kind, shot, theme, title, lang):
    dark = theme == "dark"
    fonts = "".join(f'@font-face {{ font-family: Onest; src: url("file://{FONTS}/onest-{s}.woff2"); font-weight: 100 900; }}'
                    for s in ("latin", "latin-ext", "cyrillic"))
    u = w / 100   # one hundredth of the width
    if kind == "phone":
        fw = 76 * u                       # the phone's width; the page is 390 pt wide in it
        k = (fw - 2 * 1.4 * u) / 390      # points to pixels inside the frame
        bar = 50 * k
        fh = bar + 844 * k + 2 * 1.4 * u
        device = (f'<div class="dev phone" style="width:{fw}px;height:{fh}px;border-width:{1.4 * u}px;'
                  f'border-radius:{12 * u}px"><div class="bar" style="height:{bar}px;font-size:{15 * k}px">'
                  f'<b style="left:{30 * k}px;top:{17 * k}px">9:41</b>'
                  f'<i style="width:{92 * k}px;height:{27 * k}px;top:{10 * k}px;margin-left:{-46 * k}px"></i>'
                  f'<span style="right:{24 * k}px;top:{18 * k}px;transform:scale({k});transform-origin:right top">{STATUS}</span>'
                  f'</div><img style="top:{bar}px" src="file://{shot}"></div>')
    else:
        fw = 88 * u
        border = 1.6 * u
        fh = (fw - 2 * border) * 1366 / 1024 + 2 * border
        device = (f'<div class="dev ipad" style="width:{fw}px;height:{fh}px;border-width:{border}px;border-radius:{4.2 * u}px">'
                  f'<img style="top:0" src="file://{shot}"></div>')
    head = 6.4 * u if kind == "phone" else 4.6 * u
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><style>{fonts}
html, body {{ margin: 0; width: {w}px; height: {h}px; overflow: hidden; }}
body {{ font-family: Onest, sans-serif; color: #1c1c22; background:
  radial-gradient({70 * u}px {55 * u}px at 0% 0%, #ffd9c2 0%, rgb(255 217 194 / 0) 72%),
  radial-gradient({80 * u}px {60 * u}px at 100% 10%, #dfe4fb 0%, rgb(223 228 251 / 0) 72%),
  radial-gradient({90 * u}px {60 * u}px at 60% 100%, #f3dcec 0%, rgb(243 220 236 / 0) 70%), #f6f2ef; }}
h1 {{ margin: 0; position: absolute; left: {7 * u}px; right: {7 * u}px; top: {9 * u if kind == "phone" else 6 * u}px;
  font-size: {head}px; line-height: 1.12; font-weight: 700; letter-spacing: -.02em; text-align: center; text-wrap: balance; }}
.dev {{ position: absolute; left: 50%; transform: translateX(-50%); top: {32 * u if kind == "phone" else 18 * u}px;
  box-sizing: border-box; border: solid #121216; overflow: hidden; background: {'#121214' if dark else '#fff'};
  box-shadow: 0 0 0 1px rgb(255 255 255 / .6), 0 {4 * u}px {8 * u}px -{2 * u}px rgb(40 30 90 / .45); }}
.dev img {{ position: absolute; left: 0; width: 100%; display: block; }}
.bar {{ position: absolute; left: 0; right: 0; top: 0; background: {'#121214' if dark else '#fff'};
  color: {'#fff' if dark else '#111'}; font-weight: 600; }}
.bar b, .bar i, .bar span {{ position: absolute; }} .bar i {{ left: 50%; border-radius: 99px; background: #000; }}
.bar svg {{ fill: currentColor; display: block; }}
</style></head><body><h1>{html.escape(title)}</h1>{device}</body></html>"""


def compose(work, out, langs):
    made = []
    for store, (w, h, kind) in SIZES.items():
        for lang in langs:
            catalog = {**json.load(open(os.path.join(ROOT, "i18n", "en.json"), encoding="utf-8")),
                       **json.load(open(os.path.join(ROOT, "i18n", f"{lang}.json"), encoding="utf-8"))}
            d = os.path.join(out, store, lang)
            os.makedirs(d, exist_ok=True)
            for n, (name, theme) in enumerate(FRAMES, 1):
                own = f"{name}-{lang}" if name == "pair" else name   # the app's own screen speaks the frame's language
                shot = os.path.join(work, f"{kind}-{own}-{theme}.png")
                page = os.path.join(work, f"frame-{store}-{lang}-{n}.html")
                with open(page, "w") as f:
                    f.write(frame_html(w, h, kind, shot, theme, catalog[f"mobile.store.shot_{name}"], lang))
                target = os.path.join(d, f"{n}-{name}.png")
                png = os.path.join(work, "frame.png")
                subprocess.run([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                                "--force-device-scale-factor=1", "--allow-file-access-from-files",
                                f"--window-size={w},{h}", f"--screenshot={png}", "--virtual-time-budget=2000",
                                f"file://{page}"], check=True, capture_output=True, timeout=120)
                # the App Store refuses alpha: plain RGB
                subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", png, "-pix_fmt", "rgb24", target], check=True)
                made.append(target)
    return made


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "dist", "store-shots"))
    ap.add_argument("--langs", default=",".join(LANGS), help="the listings' languages, comma-separated (en first)")
    a = ap.parse_args()
    langs = [x.strip() for x in a.langs.split(",") if x.strip()]
    work = tempfile.mkdtemp(prefix="hub-store-shots-")
    procs = []
    try:
        demo_port, shell_port, chrome_port = free_port(), free_port(), free_port()
        # as the README's shots (readme_demo.Shooter): no other hub, its settings or this user's home are visible to the
        # stand and the browser — an empty HOME (with the user's fonts: the agents' emoji), no HUB_*, CLAUDE*, XDG_*
        home = os.path.join(work, "home")
        os.makedirs(home)
        if os.path.isdir(os.path.expanduser("~/.fonts")):
            shutil.copytree(os.path.expanduser("~/.fonts"), os.path.join(home, ".fonts"))
        env = demo_module().clean_env(os.environ, home)
        os.makedirs(os.path.join(work, "state"))
        procs.append(subprocess.Popen([sys.executable, "-I", os.path.join(ROOT, "tools", "dev", "readme_demo.py"), "serve",
                                       str(demo_port), os.path.join(work, "state")], env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        shell = shell_stand(work)
        procs.append(subprocess.Popen([sys.executable, "-m", "http.server", str(shell_port), "--bind", "127.0.0.1"],
                                      cwd=shell, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        procs.append(subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                                       "--lang=en", "--accept-lang=en", f"--remote-debugging-port={chrome_port}",
                                       f"--user-data-dir={work}/chrome", "about:blank"], env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        demo = f"http://127.0.0.1:{demo_port}/"
        for url in (demo, f"http://127.0.0.1:{shell_port}/index.html", f"http://127.0.0.1:{chrome_port}/json/version"):
            wait_url(url)
        raw_shots(work, chrome_port, demo, f"http://127.0.0.1:{shell_port}/index.html", langs)
        for p in compose(work, a.out, langs):
            print(os.path.relpath(p, ROOT))
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
