#!/usr/bin/env python3
"""The phone app end to end on the iOS simulator (spec d3121706 §11), on a Mac with Xcode: the hub's page (the core's
web server) and the hub's end of the channel (mobile/test/fakehub.py) on this machine, a fresh simulator, the debug
build with its UI tests (mobile/ios/App/AppUITests), and the steps a person takes — run one UI test at a time, with
what a test inside the simulator cannot do done here between them: the stand's files read, pushes sealed and sent
(`simctl push` — the notification extension opens them), the hub's key changed, the phone unpaired.

    python3 mobile/e2e/ios_sim.py [--keep]   # from the core's root; prints PASS/FAIL per step, exit 0 when all pass

Nothing of the Mac changes: the simulator is made for the run and deleted after it, the stand lives in a temporary
folder, the Python package that seals pushes the hub's way goes into that folder too."""
import base64
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import macroom  # noqa: E402
MOBILE = os.path.dirname(HERE)
CORE = os.path.dirname(MOBILE)
ROUTE = "abcdefghijklmnopqrstuvwxyz"
S = "s1.example.test"
BUNDLE = "com.icons8.hub.mobile"
DEVICE = ("com.apple.CoreSimulator.SimDeviceType.iPhone-18-Pro", "com.apple.CoreSimulator.SimRuntime.iOS-27-2")
PY = shutil.which("python3.13") or shutil.which("python3.12") or sys.executable


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def what_reached(stolen):
    """What reached a port the window lost (the debug thief logs each connection's first line): the first few."""
    return "".join(f"\n  {line.split('got a connection', 1)[-1]}" for line in stolen[:8])


class Run:
    def __init__(self, out, log=print, keep=False, only=None, ui_timeout=300):
        self.out, self.log, self.keep = out, log, keep
        self.only, self.ui_timeout = only, ui_timeout   # a run of the first steps only (the rest stop it)
        self.repeats = 1
        self.variants = [""]   # the page as it is; "cv" — with content-visibility on the feed's rows (perf.js)
        self.tmp = tempfile.mkdtemp(prefix=macroom.NAME)
        self.procs, self.results, self.udid = {}, [], None
        macroom.remember_me(self.tmp)

    def sh(self, cmd, timeout=600, check=False, env=None, cwd=None):
        r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout,
                           env={**os.environ, **(env or {})}, cwd=cwd)
        if check and r.returncode != 0:
            raise RuntimeError(f"{cmd}: {r.returncode}\n{(r.stdout + r.stderr)[-3000:]}")
        return r

    def start(self, name, args, env=None):
        logf = open(os.path.join(self.tmp, f"{name}.log"), "w")
        self.procs[name] = subprocess.Popen(args, cwd=CORE, env={**os.environ, **(env or {})}, stdout=logf,
                                            stderr=subprocess.STDOUT)
        macroom.remember(self.tmp, self.procs[name].pid, args)

    def stop(self, name):
        p = self.procs.pop(name, None)
        if p:
            p.send_signal(signal.SIGTERM)
            p.wait(timeout=10)

    def until(self, what, fn, secs=30):
        t0 = time.time()
        while time.time() - t0 < secs:
            try:
                v = fn()
                if v:
                    return v
            except Exception:  # noqa: BLE001 — not yet
                pass
            time.sleep(0.25)
        raise TimeoutError(what)

    def check(self, name, ok, detail=""):
        self.results.append((name, bool(ok), detail))
        self.log(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))

    # ---- the stand

    def fakehub(self, port=None):
        self.start("fakehub", [PY, os.path.join(MOBILE, "test", "fakehub.py"), "--listen", f"127.0.0.1:{port or self.hub_port}",
                               "--web", str(self.web), "--files", str(self.files), "--route", ROUTE, "--s", S,
                               "--dir", self.tmp, f"--pair-token={self.token}", "--name", "Stand hub"])
        return self.until("the stand's pin", lambda: json.loads(
            open(os.path.join(self.tmp, "fakehub.log")).readline())["k"])

    def stand(self):
        self.web, self.files, self.hub_port = free_port(), free_port(), free_port()
        self.token = base64.urlsafe_b64encode(secrets.token_bytes(16)).decode().rstrip("=")
        self.token2 = base64.urlsafe_b64encode(secrets.token_bytes(16)).decode().rstrip("=")   # pairing again
        for d in ("state", "cfg"):
            os.makedirs(os.path.join(self.tmp, d))
        # a busy hub: 20 sessions, a feed of 500 turns (the page is measured on it, §16-6)
        self.sh([PY, os.path.join(MOBILE, "test", "perf_seed.py"), os.path.join(self.tmp, "state")], cwd=CORE,
                timeout=600, check=True)
        open(os.path.join(self.tmp, "cfg", "hub.json"), "w").write("{}")
        hub_env = {
            "HUB_WEB_PORT": str(self.web), "HUB_FILES_PORT": str(self.files),
            "HUB_STATE_DIR": os.path.join(self.tmp, "state"), "HUB_CONFIG_DIR": os.path.join(self.tmp, "cfg"),
            "HUB_CONFIG": os.path.join(self.tmp, "cfg", "hub.json"), "HUB_NO_STATS": "1", "HUB_SESSION": ""}
        self.start("page", [PY, "-m", "modules.web.server"], hub_env)
        self.start("files", [PY, "-m", "modules.files.server"], hub_env)   # the hub's Files (their sheet over the page)
        self.pin = self.fakehub()
        import urllib.request
        self.until("the page", lambda: urllib.request.urlopen(f"http://127.0.0.1:{self.web}/", timeout=3).status == 200)
        # the hub's way of sealing a push needs the cryptography package: into this run's folder, not the Mac's
        self.pylib = os.path.join(self.tmp, "pylib")
        if self.sh([PY, "-c", "import cryptography.hazmat.primitives.hpke"]).returncode != 0:
            self.sh([PY, "-m", "pip", "install", "--quiet", "--target", self.pylib, "--only-binary", ":all:",
                     "cryptography>=46"], timeout=600, check=True)

    def link(self, token=None, old=False):
        # the hub's QR (08.12): https://<hub-connect host>/pair#…; a reserved host — the simulator ties none, the test
        # hands it in as iOS gives a Universal Link. old — the app's own scheme of before
        q = (f"v=1&s={S}&r={ROUTE}&k={self.pin}&t={token or self.token}&n=Stand%20hub"
             f"&dial=127.0.0.1:{self.hub_port}")
        return f"icons8-hub://pair?{q}" if old else f"https://pair.hub.test/pair#{q}"

    def links(self):
        return {"TEST_RUNNER_HUB_E2E_LINK": self.link(), "TEST_RUNNER_HUB_E2E_OLD_LINK": self.link(old=True),
                "TEST_RUNNER_HUB_E2E_LINK2": self.link(token=self.token2)}

    def seal(self, kind, key, body=""):
        r = self.sh([PY, os.path.join(MOBILE, "test", "seal_push.py"), self.tmp, kind, key, body],
                    env={"PYTHONPATH": self.pylib}, check=True)
        return r.stdout.strip()

    def push(self, h, alert=True):
        aps = {"alert": {"loc-key": "hub.push.new"}, "mutable-content": 1} if alert else {"content-available": 1}
        f = os.path.join(self.tmp, "push.json")
        json.dump({"aps": aps, "kind": "alert" if alert else "clear", "h": h}, open(f, "w"))
        self.sh(["xcrun", "simctl", "push", self.udid, BUNDLE, f], check=True)

    # ---- the simulator and the app

    def build(self):
        self.leftovers()
        macroom.leftovers(self.log, mine=self.tmp)
        macroom.enough(self.log)
        dd = os.path.join(self.tmp, "dd")
        r = self.sh(f"xcodebuild build-for-testing -project App.xcodeproj -scheme AppUITests "
                    f"-destination 'generic/platform=iOS Simulator' -derivedDataPath {dd} "
                    # signed to run locally (ad hoc): an unsigned app gets no Keychain in the simulator (-34018)
                    f"CODE_SIGN_IDENTITY=- CODE_SIGN_STYLE=Manual DEVELOPMENT_TEAM= "
                    f"2>&1 | grep -E 'error|BUILD|\\*\\*' | tail -40", cwd=os.path.join(MOBILE, "ios", "App"), timeout=2400)
        self.log(r.stdout[-3000:])
        runs = [os.path.join(r0, f) for r0, _, fs in os.walk(os.path.join(dd, "Build", "Products")) for f in fs
                if f.endswith(".xctestrun")]
        apps = [os.path.join(r0, d) for r0, ds, _ in os.walk(os.path.join(dd, "Build", "Products")) for d in ds
                if d == "App.app"]
        if not runs or not apps:
            raise RuntimeError("no test build")
        self.xctestrun, self.app = runs[0], apps[0]
        ext = os.path.join(self.app, "PlugIns", "HubPush.appex")
        self.log("extension:", os.path.isdir(ext), self.sh(["plutil", "-p", os.path.join(ext, "Info.plist")]).stdout[-800:],
                 self.sh(["codesign", "-d", "--entitlements", "-", "--xml", ext]).stdout[-400:])

    def leftovers(self):
        """Simulators of earlier runs that never reached their close(): the Mac bridge's time limit kills only the
        runner, so this script, its xcodebuild and its booted simulator go on beside the next run, and two simulators
        with their tests on one Mac leave the app no time to draw its first screen (every UI test red at its start).
        The bridge runs one at a time: a run's simulator still here at a new run's start is nobody's — shut down and
        deleted, said in the log."""
        r = self.sh(["xcrun", "simctl", "list", "-j", "devices"])
        try:
            devices = [d for ds in json.loads(r.stdout).get("devices", {}).values() for d in ds]
        except ValueError:
            return []
        gone = []
        for d in devices:
            if re.fullmatch(r"hub-e2e-\d+", d.get("name", "")) and d.get("udid"):
                self.sh(["xcrun", "simctl", "shutdown", d["udid"]], timeout=180)
                self.sh(["xcrun", "simctl", "delete", d["udid"]], timeout=180)
                gone.append(f"{d['name']} ({d.get('state')})")
        if gone:
            self.log("leftover simulators of earlier runs taken away:", ", ".join(gone))
        return gone

    def simulator(self):
        device = (f"com.apple.CoreSimulator.SimDeviceType.{self.device}", DEVICE[1]) if self.device else DEVICE
        r = self.sh(["xcrun", "simctl", "create", f"hub-e2e-{int(time.time())}", *device], check=True)
        self.udid = r.stdout.strip().splitlines()[-1]
        self.sh(["xcrun", "simctl", "boot", self.udid], check=True)
        self.sh(["xcrun", "simctl", "bootstatus", self.udid, "-b"], timeout=900)
        self.sh(["xcrun", "simctl", "install", self.udid, self.app], check=True)
        self.sh(["xcrun", "simctl", "privacy", self.udid, "grant", "microphone", BUNDLE])

    def ui(self, test):
        if self.only and test not in self.only:
            raise StopIteration(test)
        t0, ran = time.time(), os.path.join(self.tmp, "ran")   # its logs and results: tens of megabytes a step, kept by nobody
        try:
            # one device for all the steps (a parallel run would clone it: the pairing, the pushes elsewhere)
            r = self.sh(["xcodebuild", "test-without-building", "-xctestrun", self.xctestrun, "-destination",
                         f"id={self.udid}", "-parallel-testing-enabled", "NO", f"-only-testing:AppUITests/HubE2E/{test}",
                         "-derivedDataPath", ran],
                        env={**self.links(), "TEST_RUNNER_HUB_E2E_DIR": self.tmp,
                             **getattr(self, "env_extra", {})}, timeout=self.ui_timeout)
        except subprocess.TimeoutExpired:
            self.check(f"ui {test}", False, f"no answer in {self.ui_timeout} s")
            self.leave(test)   # what the app said and showed meanwhile: a step that hangs says nothing else
            raise
        finally:
            shutil.rmtree(ran, ignore_errors=True)
        self.log(f"ui {test}: {round(time.time() - t0)} s, {macroom.say(macroom.free())}")
        ok = r.returncode == 0 and "** TEST EXECUTE SUCCEEDED **" in r.stdout
        failures = [l.strip() for l in (r.stdout + r.stderr).splitlines()
                    if "E2E.swift:" in l or "XCTAssert" in l or "error:" in l][:12]
        self.check(f"ui {test}", ok, " | ".join(failures)[:1500] or (r.stdout + r.stderr)[-1500:])
        for l in r.stdout.splitlines():   # a test's own measures ("HUBE2E …")
            if l.startswith("HUBE2E "):
                self.log(l)
        if not ok:
            self.leave(test)
        else:
            self.sh(["xcrun", "simctl", "io", self.udid, "screenshot", os.path.join(self.out, f"{test}.png")])
        return ok

    def leave(self, test):
        """A failed or hung step's traces: the app's own words (NSLog: HubPair, HubProxy, HubPush, HubVault, HubWindow)
        and the screen."""
        lg = self.sh(["xcrun", "simctl", "spawn", self.udid, "log", "show", "--last", "10m", "--style", "compact",
                      "--predicate", '((process == "App" OR process == "HubPush") AND eventMessage BEGINSWITH "Hub") OR '
                      'process == "HubPush" OR eventMessage CONTAINS[c] "hub.mobile.push" OR '
                      '(eventMessage CONTAINS[c] "com.icons8.hub.mobile" AND eventMessage CONTAINS[c] "extension")'],
                     timeout=120)
        open(os.path.join(self.out, f"{test}.log"), "w").write(lg.stdout[-200000:])
        self.log("\n".join([l for l in lg.stdout.splitlines() if "Hub" in l][-15:]))
        self.sh(["xcrun", "simctl", "io", self.udid, "screenshot", os.path.join(self.out, f"{test}.png")])

    def read(self, name):
        p = os.path.join(self.tmp, name)
        return open(p).read() if os.path.exists(p) else ""

    def rekey(self, keep):
        """A new key for the hub (its certificate made again), or the paired one back."""
        self.stop("fakehub")
        aside = os.path.join(self.tmp, "paired-key")
        if keep:
            for f in ("hub.key", "hub.crt"):
                os.replace(os.path.join(aside, f), os.path.join(self.tmp, f))
        else:
            os.makedirs(aside, exist_ok=True)
            for f in ("hub.key", "hub.crt"):
                os.replace(os.path.join(self.tmp, f), os.path.join(aside, f))
        self.fakehub()

    def loading_screen(self):
        """The window's loading screen, each state on the screen (both themes): fakehub moves behind a relay on the
        hub's port that the test steers by its marks in the stand's folder — none: it holds every connection silent
        (connecting); "release": it passes them slowly (loading); "down": it closes them at once (the hub out of
        reach, "Try again"); "up": it passes them as they are."""
        self.stop("fakehub")
        inner = free_port()
        self.fakehub(inner)
        srv = socket.create_server(("127.0.0.1", self.hub_port))
        done = threading.Event()

        def mode():
            for m in ("up", "down", "release"):
                if os.path.exists(os.path.join(self.tmp, m)):
                    return m
            return "hold"

        def pipe(a, b, slow):
            try:
                while True:
                    d = a.recv(65536)
                    if not d:
                        break
                    if slow and mode() == "release":
                        time.sleep(0.08)
                    b.sendall(d)
            except OSError:
                pass
            finally:
                for s in (a, b):
                    try:
                        s.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass

        def serve(c):
            while mode() == "hold" and not done.is_set():
                time.sleep(0.2)
            if mode() == "down" or done.is_set():
                return c.close()
            u = socket.create_connection(("127.0.0.1", inner))
            threading.Thread(target=pipe, args=(c, u, True), daemon=True).start()
            pipe(u, c, True)

        def accept():
            srv.settimeout(0.5)
            while not done.is_set():
                try:
                    c, _ = srv.accept()
                except OSError:
                    continue
                threading.Thread(target=serve, args=(c,), daemon=True).start()

        threading.Thread(target=accept, daemon=True).start()
        def unmark():
            for m in ("up", "down", "release"):
                if os.path.exists(os.path.join(self.tmp, m)):
                    os.remove(os.path.join(self.tmp, m))

        try:
            for theme in ("light", "dark"):
                unmark()
                self.sh(["xcrun", "simctl", "ui", self.udid, "appearance", theme])
                self.env_extra = {"TEST_RUNNER_HUB_E2E_THEME": theme}
                self.ui("test46LoadingScreen")
                if theme == "light":
                    unmark()
                    self.ui("test46bAStreamOpenSnapshotLate")   # the first snapshot held after the stream opened
                    unmark()
                    self.ui("test46cASilentHub")   # every connection held silent: the way to the list at once
        finally:
            self.env_extra = {}
            self.sh(["xcrun", "simctl", "ui", self.udid, "appearance", "light"])
            done.set()
            srv.close()
            self.stop("fakehub")
            self.fakehub()

    def web_memory(self):
        """MB of the simulator's WebKit content processes (the page's own process) — this run's simulator is the only
        one this user runs."""
        r = self.sh("ps -U $(id -u) -o rss=,command= | grep -E 'CoreSimulator.*com.apple.WebKit.WebContent' | grep -v grep")
        return sum(int(l.split()[0]) for l in r.stdout.splitlines() if l.strip()) // 1024

    def measure(self):
        """The page in WKWebView (perf.js): frames, long tasks, settle times; memory sampled from outside meanwhile."""
        peak, stop = [0], threading.Event()

        def sample():
            while not stop.is_set():
                peak[0] = max(peak[0], self.web_memory())
                stop.wait(1)

        th = threading.Thread(target=sample, daemon=True)
        th.start()
        # the protocol of §16-6: repeats, then the median and the worst; each variant of the page in turn
        for i in range(self.repeats):
            for variant in self.variants:
                open(os.path.join(self.tmp, "perf"), "w").write(variant)
                peak[0] = 0
                if os.path.exists(os.path.join(self.tmp, "perf.json")):
                    os.remove(os.path.join(self.tmp, "perf.json"))
                self.ui("test45Perf")
                perf = json.loads(self.read("perf.json") or "{}")
                perf["webContentPeakMB"] = peak[0]
                json.dump(perf, open(os.path.join(self.out, f"perf-ios-{variant or 'page'}-{i + 1}.json"), "w"), indent=1)
                self.log("PERF " + json.dumps(perf))
                self.check(f"perf {variant or 'page'} {i + 1}: measured", bool(perf.get("steps")), str(perf)[:500])
        stop.set()
        th.join(5)
        os.remove(os.path.join(self.tmp, "perf"))

    # ---- the steps

    def live(self, link, name, session):
        """The live chain: a real hub through the hub-connect server (its pairing link from its page, a fresh code):
        no stand here — the simulator pairs, opens the hub and sees its sessions. A code lives two minutes
        (modules/connect/keys.py PAIR_FOR) and the build and the simulator come before the pairing: make the code right
        before the run, on a Mac whose build is warm — a cold one outlasts the code, and test1 meets "used or expired"."""
        self.links = lambda: {"TEST_RUNNER_HUB_E2E_LINK": link}
        self.env_extra = {"TEST_RUNNER_HUB_E2E_NAME": name, "TEST_RUNNER_HUB_E2E_SESSION": session}
        for name_, step in (("build", self.build), ("simulator", self.simulator)):
            t0 = time.time()
            step()
            self.log(f"{name_}: {round(time.time() - t0)} s")
        t0 = start = time.time()
        self.ui("test1PairingAsksFirstThenPairs")
        self.log(f"live pairing: {round(time.time() - t0)} s")
        self.ui("test8LivePage")
        self.ui("test9LiveOpenedThrice")
        self.ui("test10LiveColdStarts")
        self.timings(start)

    def timings(self, since):
        """The debug build's own timing lines of the opens since then (HubTiming: the hello, the window to the page's
        DOMContentLoaded), into the log and timings.json."""
        lg = self.sh(["xcrun", "simctl", "spawn", self.udid, "log", "show", "--start",
                      time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(since)), "--style", "compact",
                      "--predicate", 'process == "App" AND (eventMessage BEGINSWITH "HubTiming" OR '
                      'eventMessage BEGINSWITH "HubProxy")'], timeout=120)
        rows = [l[l.index("Hub"):] for l in lg.stdout.splitlines() if "HubTiming" in l or "HubProxy" in l]
        for r in rows:
            self.log(r)
        json.dump(rows, open(os.path.join(self.out, "timings.json"), "w"), indent=1)

    def files_download(self):
        """A download from Files' sheet: a file of the hub's own Files root, its share sheet over Files, nothing of it
        left in the app's folders once the sheet is closed."""
        sys.path.insert(0, CORE)
        from core import langdata
        root = langdata.legacy("proof_root")   # Files' root of hub shot's pictures: <state>/<it>, always listed
        folder = os.path.join(self.tmp, "state", "proof")
        os.makedirs(folder, exist_ok=True)
        open(os.path.join(folder, "e2e-download.txt"), "w").write("a file to download\n")
        from urllib.parse import quote
        self.env_extra = {"TEST_RUNNER_HUB_E2E_FILES_DOWNLOAD":
                          f"/raw?root={quote(root)}&path=e2e-download.txt&download=1"}
        try:
            self.ui("test48cFilesDownload")
        finally:
            self.env_extra = {}
        data = self.sh(["xcrun", "simctl", "get_app_container", self.udid, BUNDLE, "data"]).stdout.strip()
        downloads = os.path.join(data, "tmp", "downloads")
        self.check("download from Files: the app's container", bool(data))
        # the folder is made by the download itself: there, a download took place
        self.check("download from Files: the file came", os.path.isdir(downloads), downloads)
        left = [os.path.join(d, n) for d, _, fs in os.walk(downloads) for n in fs]
        self.check("download from Files: no file left after the share sheet", not left, str(left)[:500])

    def vault_py(self, code):
        """Python of the stand's hub (its state, settings and pylib) — the vault as its page process opens it."""
        env = {**os.environ, "HUB_STATE_DIR": os.path.join(self.tmp, "state"), "HUB_CONFIG_DIR": os.path.join(self.tmp, "cfg"),
               "PYTHONPATH": os.pathsep.join(p for p in (os.environ.get("PYTHONPATH"), CORE) if p)}
        return subprocess.run([PY, "-c", code], cwd=CORE, env=env, capture_output=True, text=True, timeout=120)

    def secret_card(self):
        """A secret card in the window (core/secretcard.py): the stand's session asks, the value typed on the phone goes
        into the stand's vault, and the journal and the stand's logs hold no trace of it. A Mac account the vault cannot
        keep a key in (no login Keychain) skips it, said."""
        state = os.path.join(self.tmp, "state")
        if os.path.isdir(self.pylib) and not os.path.exists(os.path.join(state, "pylib")):
            shutil.copytree(self.pylib, os.path.join(state, "pylib"))   # the vault looks for its library there
        ready = self.vault_py("from modules.secrets import vault; import os; d = os.environ['HUB_STATE_DIR']; "
                              "vault.save(d, 'probe-key', password='probe-1234'); vault.remove(d, 'probe-key'); print('ok')")
        if ready.stdout.strip() != "ok":
            self.log("secret card: skipped — the vault keeps no key here:", (ready.stderr or ready.stdout)[-300:])
            return
        sys.path.insert(0, CORE)
        from core import journal
        j = journal.Journal(os.path.join(state, "journal.jsonl"))
        # a name of its own (the seed's sessions are maps-NN): the UI test finds its row by it
        j.append("session.requested", "keyprobe", {"session_id": "s-kp", "cwd": "/w", "channel": "cli", "owner": True})
        j.append("session.started", "keyprobe", {"session_id": "s-kp"})
        j.append("secret.asked", "keyprobe", {"item": "maps-key", "why": "call the maps API", "sites": [], "commands": True,
                                             "channel": "session", "owner": False, "sender": "keyprobe"})
        value = "zq" + "7" * 14 + "probe"
        self.env_extra = {"TEST_RUNNER_HUB_E2E_SECRET": value}
        try:
            self.ui("test50SecretCard")
        finally:
            self.env_extra = {}
        got = self.vault_py("from modules.secrets import vault; import os; "
                            "print(vault.value(os.environ['HUB_STATE_DIR'], 'maps-key', 'password'))")
        self.check("secret card: the typed value in the vault", got.stdout.strip() == value, got.stderr[-300:])
        holders = [os.path.join(d, n) for d, _, fs in os.walk(self.tmp) for n in fs
                   if n.endswith((".log", ".jsonl")) and value in open(os.path.join(d, n), errors="replace").read()]
        self.check("secret card: no log or journal holds the value", not holders, str(holders)[:500])

    def window_probe(self):
        """The hub's window as the page sees it: no bridge (the shell's Capacitor and its "bridge" handler; the window's
        own hubSwitch only opens the menu of hubs), a secure context, Files on the proxy's second port, the launch
        secret, the microphone without the camera, the app's User-Agent mark."""
        probe_mark = os.path.join(self.tmp, "probe")
        open(probe_mark, "w").close()
        self.ui("test2WindowProbe")
        probe = json.loads(self.read("probe.json") or "{}")
        self.log("probe", json.dumps(probe))
        self.check("window: no bridge", probe.get("bridge") == ["undefined", "undefined", "undefined"], str(probe))
        # WebKit does not list a page's handlers, only answers by name: this one there, the bridge's absence says something
        self.check("window: the menu of hubs is asked for by its handler", probe.get("menu") == "object", str(probe))
        self.check("window: a secure context", probe.get("secure") is True, str(probe))
        self.check("window: Files on the proxy's second port",
                   re.fullmatch(r"http://127\.0\.0\.1:\d+", probe.get("files", "")), str(probe))
        self.check("window: 403 without the launch secret", probe.get("stranger") == 403, str(probe))
        self.check("window: the microphone allowed (sound only)", probe.get("mic") in ("ok", "NotFoundError"), str(probe))
        self.check("window: no camera for the page", probe.get("cam") == "NotAllowedError", str(probe))
        self.check("window: the app's User-Agent mark", "AgentsHub/" in probe.get("ua", "") and "(iOS)" in probe.get("ua", ""),
                   str(probe))
        if os.path.exists(probe_mark):
            os.remove(probe_mark)
        self.secret_card()   # the card's value typed in the same window (steps: one line for both)

    def steps(self):
        self.log("tmp", self.tmp)
        for name, step in (("stand", self.stand), ("build", self.build), ("simulator", self.simulator)):
            t0 = time.time()
            step()
            self.log(f"{name}: {round(time.time() - t0)} s")
        mark = lambda n: open(os.path.join(self.tmp, n), "w").close()   # noqa: E731
        unmark = lambda n: os.path.exists(os.path.join(self.tmp, n)) and os.remove(os.path.join(self.tmp, n))  # noqa: E731

        self.ui("test1PairingAsksFirstThenPairs")
        paired = json.loads(self.read("paired.json") or "{}")
        self.check("paired: device id and the phone's OS", re.fullmatch(r"[a-z2-7]{26}", paired.get("device") or "")
                   and str(paired.get("os", "")).startswith("iOS "), json.dumps(paired)[:300])
        # pairing again (the audit, 08.12): a refused code keeps the pairing that works; a good one takes over
        self.ui("test1bRepairingThatFailsKeepsThePairing")
        open(os.path.join(self.tmp, "pair-again"), "w").write(self.token2)
        self.ui("test1cRepairedAnew")
        again = json.loads(self.read("paired.json") or "{}")
        self.check("paired again: a new device key", re.fullmatch(r"[a-z2-7]{26}", again.get("device") or "")
                   and again.get("device") != paired.get("device"), f"{paired.get('device')} -> {again.get('device')}")

        # the page to the screen's edges, both themes shot (the design pass's before and after)
        try:
            for theme in ("light", "dark"):
                self.sh(["xcrun", "simctl", "ui", self.udid, "appearance", theme])
                self.env_extra = {"TEST_RUNNER_HUB_E2E_THEME": theme, "TEST_RUNNER_HUB_E2E_EDGES": self.edges}
                self.ui("test47EdgesShots")
                self.ui("test48FilesSheet")   # Files over the page, both themes shot
        finally:
            self.env_extra = {}
            self.sh(["xcrun", "simctl", "ui", self.udid, "appearance", "light"])
        self.files_download()
        # back from a plugin's view (Usage) at once and after the background loads no document anew; a page iOS ended in
        # the background comes back under the loading screen, on the view it was on (a tester, 13.12)
        self.ui("test49BackFromUsage")
        self.ui("test49bBackFromUsageAfterThePageCameBack")

        self.window_probe()   # and the secret card in the same window (its end)

        open(os.path.join(self.tmp, "requests.log"), "w").close()
        self.ui("test3WindowPage")
        lines = [l for l in self.read("requests.log").splitlines() if l]
        bad = [l for l in lines if not l.split(" ", 1)[0].startswith(("2", "3"))]
        css = [l for l in lines if ".css" in l]
        self.check("page: over mutual TLS, every resource answered", lines and not bad, "; ".join(bad[:10]))
        # its style sheets over the channel — or, the window opened before on the same origin (the app opens its only
        # hub by itself at the start), from the WebView's cache: then the drawn page says it (the UI test found its
        # "All sessions"; the window turns ready only with the page's style sheets)
        drawn = any(n == "ui test3WindowPage" and ok for n, ok, _ in self.results)
        self.check("page: its style sheets came", len(css) >= 5 or drawn, f"{len(css)} css of {len(lines)}, drawn {drawn}")

        # back into the hub (11.12): the window lived on hidden — no hello of its own on the way back in (the test counts them)
        self.ui("test3bBackIntoTheHubAgain")

        self.sh(["xcrun", "simctl", "terminate", self.udid, BUNDLE])
        h = self.seal("question", "q12", "Ship the tile cache to the CDN?")
        # the push when the test is on the home screen and asks for it (its mark "push-now"): the banner drops from the
        # top and is tapped there — one in the notification centre, a lock screen's, opens nothing without unlocking
        # (a replay is the extension's to drop: not reachable with a simulated push, HubKit's tests hold it)
        def on_mark(h):
            mark = os.path.join(self.tmp, "push-now")
            for _ in range(600):
                if os.path.exists(mark):
                    os.remove(mark)
                    self.push(h)
                    return
                time.sleep(0.5)

        def ui_with_push(test, h):
            th = threading.Thread(target=on_mark, args=(h,), daemon=True)
            th.start()
            self.ui(test)
            th.join(1)

        ui_with_push("test4PushShownInTheHubsWords", h)
        # the same with the app open (the case a cold start hides: the app's own delegate of notifications must still
        # be the one iOS asks whether to show a banner, and the one a tap reaches)
        ui_with_push("test4bPushWhileTheAppIsOpen", self.seal("question", "q13", "Rotate the tile keys?"))
        # and after the background: iOS may take a suspended app's listening sockets, the proxy opens them again on
        # the same ports; what the page asks after the tap must still reach the hub
        log_path = os.path.join(self.tmp, "requests.log")
        h14 = self.seal("question", "q14", "Move the tiles bucket?")
        before = []

        def on_mark_counted():
            mark = os.path.join(self.tmp, "push-now")
            for _ in range(600):
                if os.path.exists(mark):
                    before.append(len(self.read("requests.log").splitlines()))
                    os.remove(mark)
                    self.push(h14)
                    return
                time.sleep(0.5)
        open(log_path, "w").close()
        th = threading.Thread(target=on_mark_counted, daemon=True)
        th.start()
        self.ui("test4cPushAfterTheBackground")
        th.join(1)
        after = [l for l in self.read("requests.log").splitlines()[before[0] if before else 0:] if l]
        bad = [l for l in after if not l.split(" ", 1)[0].startswith(("2", "3"))]
        self.check("background: the page reached the hub again after the tap", after and not bad,
                   f"{len(after)} after the push; " + "; ".join(bad[:5]))
        self.ports_in_background()
        self.stale_streams()
        self.web_process_taken()
        self.kept_connections()

        self.loading_screen()

        self.measure()

        open(os.path.join(self.tmp, "mobile_min"), "w").write("99.0.0")
        self.ui("test5NewerAppWanted")
        unmark("mobile_min")

        self.signin()

        self.rekey(keep=False)
        self.ui("test6KeyChanged")
        self.rekey(keep=True)

        mark("revoked")
        self.ui("test7Unpaired")

    def after_front(self, test):
        """One step of a page that is away and back -> what it asked the hub from the test's "front-now" mark on."""
        front = []

        def on_front():
            mark = os.path.join(self.tmp, "front-now")
            for _ in range(600):
                if os.path.exists(mark):
                    front.append(len(self.read("requests.log").splitlines()))
                    os.remove(mark)
                    return
                time.sleep(0.5)
        th = threading.Thread(target=on_front, daemon=True)
        th.start()
        self.ui(test)
        th.join(1)
        return [l for l in self.read("requests.log").splitlines()[front[0]:] if l] if front else []

    def ports_in_background(self):
        # when iOS took the listeners with no suspend() on the way out (a notice missed): back in front, the proxy
        # listens on its ports again by itself
        after = self.after_front("test4dListenersTakenInTheBackground")
        bad = [l for l in after if not l.split(" ", 1)[0].startswith(("2", "3"))]
        self.check("listeners taken: the page reached the hub again", after and not bad,
                   f"{len(after)} after the front; " + "; ".join(bad[:5]))
        # the page's port held by another listener on the way back (the audit, 08.12): the window stops, the hub opens
        # anew on new ports with a new secret, and nothing of the window reaches the port it lost
        t0 = time.time()
        self.ui("test4eAPortTakenMeanwhileOpensTheHubAnew")
        lg = self.sh(["xcrun", "simctl", "spawn", self.udid, "log", "show", "--start",
                      time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t0 - 5)), "--style", "compact",
                      "--predicate", 'process == "App" AND (eventMessage BEGINSWITH "HubE2E" OR eventMessage BEGINSWITH "HubProxy")'],
                     timeout=120).stdout
        stolen = [l for l in lg.splitlines() if "stolen port got a connection" in l]
        self.check("port taken: the window stopped and nothing reached the taken port",
                   "HubProxy lost" in lg and "taken by another listener" in lg and not stolen,
                   f"lost={'HubProxy lost' in lg} taken={'taken by another listener' in lg} to the taken port: {len(stolen)}{what_reached(stolen)}")
        # a page left quiet on the way back is no page: the window goes anew; and many leavings in a row lose nothing
        for test, what in (("test4qAPageLeftQuietOpensAnew", "a page left quiet: the hub opened anew and its page asks"),
                           ("test4rAwayAndBackInAHurry", "away and back in a hurry: the page asks its hub")):
            asked = [l for l in self.after_front(test) if l.startswith("200 ") and "often=1" in l]
            self.check(what, len(asked) > 10, f"{len(asked)} asked in 5 s")

    def signin_steps(self):
        """The sign-in alone (conf "signin"): paired, then a hub whose page has a password — what an earlier step's
        cascade (the system's questions on a cold simulator) cannot hide."""
        for name, step in (("stand", self.stand), ("build", self.build), ("simulator", self.simulator)):
            step()
        self.ui("test1PairingAsksFirstThenPairs")
        paired = json.loads(self.read("paired.json") or "{}")
        self.check("paired", re.fullmatch(r"[a-z2-7]{26}", paired.get("device") or ""), json.dumps(paired)[:300])
        self.signin()

    def signin(self):
        # a hub whose page has a password (11.12): the window shows its own sign-in form (both themes shot, left for
        # the list and opened again), then the right password brings its page and hello is asked again with the cookie
        open(os.path.join(self.tmp, "password"), "w").write("correct horse 1")
        open(os.path.join(self.tmp, "requests.log"), "w").close()
        try:
            for theme in ("dark", "light"):
                self.sh(["xcrun", "simctl", "ui", self.udid, "appearance", theme])
                self.env_extra = {"TEST_RUNNER_HUB_E2E_THEME": theme}
                self.ui("test5aSignInForm")
        finally:
            self.env_extra = {}
            self.sh(["xcrun", "simctl", "ui", self.udid, "appearance", "light"])
        try:
            self.ui("test5bSignIn")
        finally:
            os.remove(os.path.join(self.tmp, "password"))
        lines = [l for l in self.read("requests.log").splitlines() if l]
        at = next((i for i, l in enumerate(lines) if l.startswith("303 POST /signin")), None)
        self.check("sign-in: hello heard 401, then the form let the phone in and hello answered",
                   any(l.startswith("401 GET /api/app/hello") for l in lines) and at is not None
                   and any(l.startswith("200 GET /api/app/hello") for l in lines[at:]), "; ".join(lines[-12:]))

    def stale_streams(self):
        """The owner (08.12): the page showed an old state as the live one after the background — its stream's
        connection gone without a word. The tests silence the open stream (the stand's silent-streams) and leave marks;
        here the page's streams are counted at each: a new one must come in front (the proxy's limit) and right after the
        background (the stream ended on the way out)."""
        counts = {}
        streams = lambda: sum(1 for l in self.read("requests.log").splitlines() if "GET /api/stream" in l)  # noqa: E731

        def at_marks(names):
            for _ in range(1200):
                for n in names:
                    p = os.path.join(self.tmp, n)
                    if n not in counts and os.path.exists(p):
                        counts[n] = streams()
                        os.remove(p)
                if all(n in counts for n in names):
                    return
                time.sleep(0.25)
        for test, names in (("test4fASilentStreamIsEndedInFront", ("stale-front", "stale-front-end")),
                            ("test4gTheStreamIsNewAfterTheBackground", ("stale-back", "stale-back-end"))):
            th = threading.Thread(target=at_marks, args=(names,), daemon=True)
            th.start()
            t0 = time.time()
            self.ui(test)
            th.join(1)
            lg = self.sh(["xcrun", "simctl", "spawn", self.udid, "log", "show", "--start",
                          time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t0 - 5)), "--style", "compact",
                          "--predicate", 'process == "App" AND eventMessage BEGINSWITH "HubProxy"'], timeout=120).stdout
            open(os.path.join(self.out, f"{test}.proxy.log"), "w").write(lg[-100000:])
            a, b = (counts.get(n) for n in names)
            self.check(f"stale stream: a new one {'in front' if 'front' in names[0] else 'after the background'}",
                       a is not None and b is not None and b > a, f"page streams at the marks: {a} -> {b}")

    def web_process_taken(self):
        """A tester (10.12): after a while in the background the app opened on a page where nothing was pressed, only
        quitting it helped. iOS takes a suspended app's web content process; the page's reload then went to listeners the
        app had closed on the way out and was refused, and nothing brought it back. Here the app ends the hub window's
        process itself two seconds after it went to the background (HUB_E2E_KILL_PAGE, a debug build), the test leaves
        the mark when that is done, and the page's document must be asked of the hub again once the app is back."""
        before = []

        def at_mark():
            m = os.path.join(self.tmp, "web-killed")
            for _ in range(1200):
                if os.path.exists(m):
                    before.append(len(self.read("requests.log").splitlines()))
                    return
                time.sleep(0.25)
        th = threading.Thread(target=at_mark, daemon=True)
        th.start()
        t0 = time.time()
        self.ui("test4hThePageProcessTakenInTheBackground")
        th.join(1)
        lg = self.sh(["xcrun", "simctl", "spawn", self.udid, "log", "show", "--start",
                      time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t0 - 5)), "--style", "compact",
                      "--predicate", 'process == "App" AND (eventMessage BEGINSWITH "HubE2E" OR eventMessage BEGINSWITH "HubWindow")'],
                     timeout=120).stdout
        open(os.path.join(self.out, "test4h.window.log"), "w").write(lg[-100000:])
        after = self.read("requests.log").splitlines()[before[0] if before else 0:]
        docs = [l for l in after if re.match(r"^[23]\d\d GET /(\?\S*)? HTTP", l)]
        ended = "HubE2E page process ended by the test" in lg
        if not before:   # the mark was never left: nothing after it can be counted
            self.check("page process ended in the background: the page was asked of the hub again", False,
                       "the page's process was not ended (no mark)")
            return
        self.check("page process ended in the background: the page was asked of the hub again", ended and docs,
                   f"process ended={ended}; {len(docs)} document requests, {len(after)} requests after the mark")

    def kept_connections(self):
        """A tester (11.12): after a long while in the background the list stayed a skeleton for good — the page's reload
        rode connections kept open from before the background, which the network had forgotten without a word. Here the
        stand keeps its connections open between requests (as the hub's own server does) and, once the app is in the
        background, forgets them (`frozen`: a request on one is never answered); iOS's taking of the page's process is the
        app's own (HUB_E2E_KILL_PAGE). Back in front the page must come, and no request may ride a connection of before."""
        mark = lambda n: open(os.path.join(self.tmp, n), "w").close()   # noqa: E731
        for n in ("frozen", "web-killed"):
            if os.path.exists(os.path.join(self.tmp, n)):
                os.remove(os.path.join(self.tmp, n))
        mark("keep-alive")
        at = []   # the stand's log lines when the network forgot (the test's `frozen` mark)

        def at_mark():
            for _ in range(2400):
                if os.path.exists(os.path.join(self.tmp, "frozen")):
                    at.append(len(self.read("requests.log").splitlines()))
                    return
                time.sleep(0.1)
        th = threading.Thread(target=at_mark, daemon=True)
        th.start()
        t0 = time.time()
        try:
            ok = self.ui("test4iConnectionsOfBeforeTheBackgroundGo")
        finally:
            for n in ("keep-alive", "frozen"):
                if os.path.exists(os.path.join(self.tmp, n)):
                    os.remove(os.path.join(self.tmp, n))
        th.join(1)
        lg = self.sh(["xcrun", "simctl", "spawn", self.udid, "log", "show", "--start",
                      time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t0 - 5)), "--style", "compact",
                      "--predicate", 'process == "App" AND (eventMessage BEGINSWITH "HubE2E" OR eventMessage BEGINSWITH '
                                     '"HubWindow" OR eventMessage BEGINSWITH "HubProxy")'], timeout=120).stdout
        open(os.path.join(self.out, "test4i.window.log"), "w").write(lg[-100000:])
        frozen = [l for l in self.read("requests.log").splitlines() if l.endswith(" frozen")]
        self.check("background: no request rode a connection of before it", ok and not frozen,
                   f"page drawn again: {ok}; requests on forgotten connections: {len(frozen)} " + "; ".join(frozen[:5]))
        # live, not only drawn: the page's new stream reached the hub after the network forgot the old connections
        after = self.read("requests.log").splitlines()[at[0] if at else 0:]
        streams = [l for l in after if l.startswith("200 GET /api/stream")]
        self.check("background: the page's stream came again on a connection of now", at and streams,
                   f"mark seen: {bool(at)}; new streams after it: {len(streams)}")
        # the window's own watch: a reload whose state does not come says so with "Try again" (no skeleton for good)
        self.ui("test4jAReloadWithNoStateSaysSo")
        # and a page brought back whose document the hub does not answer (fakehub's hold-page mark)
        self.ui("test4kAPageBroughtBackWithNoDocumentSaysSo")
        # a page that reloaded itself as the person left: its files refused, it is loaded again on the return
        self.ui("test4nAPageCaughtReloadingComesAgain")
        # one of the page's scripts lost on the way: the page is loaded once more
        self.ui("test4pAScriptLostOnTheWay")
        # the shell's own process taken, before its first page and with the list there
        self.ui("test4oTheShellsProcessTaken")
        # killed in the background (spec d3626933 §1): the chat, the place in it and the draft come back
        self.ui("test4lKilledInTheBackgroundComesBack")
        # sent with no hub and killed (spec d3626933 §2.6): the app sends the words itself once the hub answers
        self.ui("test4mSentWithNoHubGoesOnceTheHubAnswers")

    def close(self):
        for n in list(self.procs):
            try:
                self.stop(n)
            except Exception:  # noqa: BLE001
                pass
        if self.udid:
            self.sh(["xcrun", "simctl", "shutdown", self.udid])
            self.sh(["xcrun", "simctl", "delete", self.udid])
        for f in ["fakehub.log", "page.log", "requests.log", "probe.json"] + [
                n for n in os.listdir(self.tmp) if n.startswith(("tree-", "shot-"))]:
            if os.path.exists(os.path.join(self.tmp, f)):
                shutil.copy(os.path.join(self.tmp, f), self.out)
        if self.keep:
            macroom.keep(self.tmp)
        else:
            shutil.rmtree(self.tmp, ignore_errors=True)


def main(app=None, out=None, log=print, run=None, conf=None):
    out = out or os.path.join(CORE, ".e2e-out")
    os.makedirs(out, exist_ok=True)
    conf = conf or {}
    r = Run(out, log, keep="--keep" in sys.argv, only=conf.get("only"), ui_timeout=conf.get("ui_timeout", 300))
    r.repeats = conf.get("perf_repeats", 1)
    r.device = conf.get("device")   # another simulator ("iPhone-13-Pro" — the owner's phone), else DEVICE
    r.edges = conf.get("edges", "1")   # "0" — a page of an earlier hub: its window inside the safe area
    r.variants = conf.get("perf_variants", [""])
    try:
        if conf.get("live_link"):
            r.live(conf["live_link"], conf.get("live_name", "Hub"), conf.get("live_session", "maps-01"))
        elif conf.get("signin"):
            r.signin_steps()
        else:
            r.steps()
    except StopIteration as e:
        log(f"stopped before {e} (only {r.only})")
    except Exception as e:  # noqa: BLE001 — a step that could not run is a failure, said
        import traceback
        r.check("run", False, f"{e!r}\n{traceback.format_exc()[-2000:]}")
    finally:
        r.close()
    failed = [n for n, ok, _ in r.results if not ok]
    log(f"E2E {'ok' if not failed else 'FAILED'}: {len(r.results) - len(failed)}/{len(r.results)}")
    return not failed


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
