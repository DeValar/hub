"""The phone app's Android release checks (tools/package/mobile.py check): what the app's own manifest asks for passes
them, a permission no one listed does not. The Gradle build itself runs where the Android SDK is (the app's e2e)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "package"))
import mobile  # noqa: E402

MANIFEST = os.path.join(mobile.ANDROID, "app", "src", "main", "AndroidManifest.xml")


class ReleaseCheck(unittest.TestCase):
    def setUp(self):
        fd, self.bundle = tempfile.mkstemp(suffix=".aab")
        os.write(fd, b"x")
        os.close(fd)
        self.addCleanup(os.remove, self.bundle)

    def test_every_permission_the_apps_manifest_asks_for_is_listed(self):
        # a permission added to the app (the local network of the direct way at home) without the list made every
        # release build refuse itself
        with open(MANIFEST, encoding="utf-8") as f:
            mobile.check(self.bundle, f.read())

    def test_a_permission_beyond_the_list_is_refused(self):
        manifest = ('<manifest xmlns:android="http://schemas.android.com/apk/res/android">'
                    '<uses-permission android:name="android.permission.READ_CONTACTS"/><application/></manifest>')
        with self.assertRaises(mobile.Refused) as e:
            mobile.check(self.bundle, manifest)
        self.assertIn("READ_CONTACTS", str(e.exception))


class AndroidBuild(unittest.TestCase):
    """mobile.py android's Gradle step, the tools faked: which build type it makes and which file it hands over."""

    def build(self, *flags):
        work = self.enterContext(tempfile.TemporaryDirectory())
        android, out = os.path.join(work, "android"), os.path.join(work, "out")
        os.makedirs(android)
        tasks = []

        def run(cmd, cwd, env, quiet=False):
            if cmd[0] == "./gradlew":
                tasks.append(cmd[3])
                kind = {"assembleDebug": "debug", "assembleE2e": "e2e"}[cmd[3]]
                apk = os.path.join(android, "app", "build", "outputs", "apk", kind, f"app-{kind}.apk")
                os.makedirs(os.path.dirname(apk), exist_ok=True)
                with open(apk, "w") as f:
                    f.write(kind)
            return ""

        fakes = {"run": run, "tools_env": lambda: {"ANDROID_HOME": "/srv/x/sdk"}, "clean_tree": lambda: True,
                 "version_code": lambda: 7, "versions": lambda env: {}, "out": lambda *a, **k: "0" * 40, "ANDROID": android}
        with mock.patch.multiple(mobile, **fakes):
            code = mobile.main(["android", "--out", out, *flags])
        return code, tasks, sorted(os.listdir(out)) if os.path.isdir(out) else []

    def test_the_e2e_build_is_the_r8_shrunk_build_type_the_device_tests_run_on(self):
        # the e2e build type (initWith release) was there and nothing built it: the device tests ran on the debug APK,
        # without R8, so a class R8 renames (-keepnames) was never checked there
        code, tasks, made = self.build("--e2e")
        self.assertEqual((code, tasks), (0, ["assembleE2e"]))
        apk = next(m for m in made if m.endswith(".apk"))
        self.assertTrue(apk.endswith("-7-e2e.apk"), made)
        self.assertIn(apk + ".json", made)

    def test_without_a_flag_the_test_build_is_the_debug_apk_as_before(self):
        code, tasks, made = self.build()
        self.assertEqual((code, tasks), (0, ["assembleDebug"]))
        self.assertTrue(any(m.endswith("-7-test.apk") for m in made), made)

    def test_the_e2e_build_is_not_a_release(self):
        code, tasks, made = self.build("--e2e", "--release")
        self.assertEqual((code, tasks, made), (1, [], []))


class LaunchColour(unittest.TestCase):
    """The launch screen hands over to the shell in one colour. The shell's page is the one source: its iOS background
    (:root) is iOS's asset, its Android background (:root.android, Material's white surface) is Android's resources,
    light and dark — so a palette change in one place cannot bring the flash back."""

    def read(self, *path):
        with open(os.path.join(mobile.MOBILE, *path), encoding="utf-8") as f:
            return f.read()

    def test_the_shell_android_and_ios_agree_on_the_launch_colour(self):
        import json
        import re
        css = self.read("shell", "index.html")
        light = re.search(r":root \{[^}]*?--bg: (#[0-9a-fA-F]{3,6});", css).group(1)
        dark = re.search(r"prefers-color-scheme: dark\) \{ :root \{ --bg: (#[0-9a-fA-F]{6});", css).group(1)
        android_light = re.search(r":root\.android \{[^}]*?--bg: (#[0-9a-fA-F]{3,6});", css).group(1)
        android_dark = re.search(r"prefers-color-scheme: dark\) \{ :root\.android \{[^}]*?--bg: (#[0-9a-fA-F]{6});", css).group(1)

        def full(h):
            h = h.lstrip("#")
            return ("".join(c * 2 for c in h) if len(h) == 3 else h).upper()

        res = os.path.join("android", "app", "src", "main", "res")
        a_light = re.search(r">#(?:FF)?([0-9A-Fa-f]{6})<", self.read(res, "values", "hub_colors.xml")).group(1).upper()
        a_dark = re.search(r">#(?:FF)?([0-9A-Fa-f]{6})<", self.read(res, "values-night", "hub_colors.xml")).group(1).upper()
        self.assertEqual((full(android_light), full(android_dark)), (a_light, a_dark))
        colors = json.loads(self.read("ios", "App", "App", "Assets.xcassets", "LaunchBackground.colorset", "Contents.json"))["colors"]

        def hexed(entry):
            c = entry["color"]["components"]
            return "".join(f"{round(float(c[k]) * 255):02X}" for k in ("red", "green", "blue"))

        by = {bool(e.get("appearances")): hexed(e) for e in colors}
        self.assertEqual((by[False], by[True]), (full(light), full(dark)))

    def test_the_launch_screen_names_the_asset_and_the_asset_exists(self):
        story = self.read("ios", "App", "App", "Base.lproj", "LaunchScreen.storyboard")
        self.assertIn('<color key="backgroundColor" name="LaunchBackground"/>', story)
        self.assertTrue(os.path.isfile(os.path.join(mobile.MOBILE, "ios", "App", "App", "Assets.xcassets",
                                                    "LaunchBackground.colorset", "Contents.json")))


class AndroidResources(unittest.TestCase):
    def test_no_xml_comment_holds_a_double_hyphen(self):
        # aapt refuses "--" inside a comment (packageDebugResources fails): a CSS variable named in a comment breaks the build
        import re
        bad = []
        for root, _, files in os.walk(os.path.join(mobile.ANDROID, "app", "src")):
            for name in files:
                if not name.endswith(".xml"):
                    continue
                path = os.path.join(root, name)
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                bad += [path for c in re.findall(r"<!--(.*?)-->", text, re.S) if "--" in c]
        self.assertEqual(bad, [])


class LaunchSkeleton(unittest.TestCase):
    """The app opens on the list's skeleton, not an empty window. One source: shell/skeleton.json, measured
    from the page's own skeleton (mobile/tools/skeleton.py; tests/test_web_e2e.py checks it still agrees with the page).
    The launch screen's pictures are shot from the same page and the native windows draw the file."""

    ASSETS = os.path.join(mobile.MOBILE, "ios", "App", "App", "Assets.xcassets")

    def read(self, *path):
        with open(os.path.join(mobile.MOBILE, *path), encoding="utf-8") as f:
            return f.read()

    def spec(self):
        import json
        return json.loads(self.read("shell", "skeleton.json"))

    @staticmethod
    def png_size(path):
        import struct
        with open(path, "rb") as f:
            head = f.read(24)
        assert head[:8] == b"\x89PNG\r\n\x1a\n", path
        return struct.unpack(">II", head[16:24])

    def test_the_file_has_the_plates_and_both_looks(self):
        s = self.spec()
        self.assertEqual(s["width"], 390)
        self.assertGreater(len(s["plates"]), 20)
        for p in s["plates"]:
            self.assertEqual(sorted(p), sorted({"y", "w", "h", "r", "x" if "x" in p else "end"}), p)
            self.assertTrue(all(isinstance(v, (int, float)) and v >= 0 for v in p.values()), p)
        for k in ("ground", "plate"):
            self.assertEqual(sorted(s[k]), ["dark", "light"])
            self.assertTrue(all(len(c) == 4 and 0 <= c[3] <= 1 for c in s[k].values()), s[k])
        self.assertTrue(all(c[3] == 1 for c in s["ground"].values()), "the ground is opaque")

    def test_the_launch_ground_is_the_skeletons_ground(self):
        import json
        colors = json.loads(self.read("ios", "App", "App", "Assets.xcassets", "LaunchBackground.colorset", "Contents.json"))["colors"]
        by = {bool(e.get("appearances")): [round(float(e["color"]["components"][k]) * 255) for k in ("red", "green", "blue")]
              for e in colors}
        g = self.spec()["ground"]
        self.assertEqual((by[False], by[True]), (g["light"][:3], g["dark"][:3]))
        # Android: the system's splash and the window's first frame stand on the same ground (hub_ground)
        import re
        res = os.path.join("android", "app", "src", "main", "res")
        got = [re.search(r'name="hub_ground">#FF([0-9A-F]{6})<', self.read(res, v, "hub_colors.xml")).group(1)
               for v in ("values", "values-night")]
        self.assertEqual(got, ["".join(f"{c:02X}" for c in g[k][:3]) for k in ("light", "dark")])

    def test_the_launch_screen_shows_the_pictures_shot_from_the_page_at_their_size(self):
        import json
        import re
        story = self.read("ios", "App", "App", "Base.lproj", "LaunchScreen.storyboard")
        s = self.spec()
        for name in ("LaunchSkeleton", "LaunchSkeletonEnd", "LaunchSkeletonFade"):
            with self.subTest(name=name):
                self.assertIn(f'image="{name}"', story)
                folder = os.path.join(self.ASSETS, name + ".imageset")
                images = json.load(open(os.path.join(folder, "Contents.json"), encoding="utf-8"))["images"]
                looks = {(bool(i.get("appearances")), i["scale"]) for i in images}
                self.assertTrue({(False, "2x"), (False, "3x"), (True, "2x"), (True, "3x")} <= looks, looks)
                w2, h2 = self.png_size(os.path.join(folder, next(i["filename"] for i in images if i["scale"] == "2x")))
                declared = re.search(rf'<image name="{name}" width="([\d.]+)" height="([\d.]+)"/>', story)
                self.assertIsNotNone(declared, f"the storyboard does not declare {name}'s size")
                self.assertEqual((float(declared.group(1)), float(declared.group(2))), (w2 / 2, h2 / 2))
        # the plates' picture holds every plate (it ends just under the last one), the fade is the list's own
        _, h2 = self.png_size(os.path.join(self.ASSETS, "LaunchSkeleton.imageset", "LaunchSkeleton@2x.png"))
        last = max(p["y"] + p["h"] for p in s["plates"])
        self.assertTrue(last <= h2 / 2 <= last + 4, (last, h2 / 2))
        self.assertIn(f'firstAttribute="height" constant="{s["list"]["fadeOut"]:g}"', story)
        # under the status bar, as the window's page: held to the safe area's top
        for pic in ("sk1-St-art", "sk2-En-d00"):
            self.assertRegex(story, rf'firstItem="{pic}" firstAttribute="top" secondItem="[^"]+" secondAttribute="top"')

    def test_both_windows_draw_the_file(self):
        # the native skeleton reads the shell's file (copied into the app with the shell) by the keys it has
        swift = self.read("ios", "App", "App", "Hub", "SkeletonView.swift")
        kotlin = self.read("android", "app", "src", "main", "java", "com", "icons8", "hub", "mobile", "hubview", "SkeletonView.kt")
        self.assertIn('forResource: "skeleton", withExtension: "json", subdirectory: "public"', swift)   # the shell's folder in the app
        self.assertIn('"public/skeleton.json"', kotlin)
        import json
        self.assertEqual(json.loads(self.read("capacitor.config.json"))["webDir"], "shell")   # what goes there: the shell's folder
        for code in (swift, kotlin):
            for key in ("plates", "ground", "plate", "fadeIn", "fadeOut", "end", "shine", "start", "width", "from", "to", "ms", "easing"):
                self.assertIn(f'"{key}"', code)

    def test_the_band_of_light_is_the_pages_and_runs_on_the_wall_clock_as_the_page_does(self):
        # the window's skeleton sweeps the page's band (measured into the file) on the phase the page's own takes: Unix ms % one
        # sweep (js/skeleton.js alignListBand) — at the hand-over the two are one band, nothing jumps; with reduced motion none
        b = self.spec()["shine"]
        self.assertEqual(b["easing"], "linear", "the windows draw a linear sweep only")
        self.assertTrue(0 < b["width"] < 1 and b["from"] < 0 < 1 < b["to"] and b["ms"] > 0, b)
        self.assertTrue(all(len(c) == 4 and 0 < c[3] <= 1 for c in (b["light"], b["dark"])), b)
        swift = self.read("ios", "App", "App", "Hub", "SkeletonView.swift")
        kotlin = self.read("android", "app", "src", "main", "java", "com", "icons8", "hub", "mobile", "hubview", "SkeletonView.kt")
        self.assertIn("Date().timeIntervalSince1970 * 1000", swift)
        self.assertIn("System.currentTimeMillis()", kotlin)
        self.assertIn("UIAccessibility.isReduceMotionEnabled", swift)
        self.assertIn("ValueAnimator.areAnimatorsEnabled()", kotlin)
        with open(os.path.join(mobile.ROOT, "modules", "web", "static", "js", "skeleton.js"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn("a.startTime = -(performance.timeOrigin % sweep)", page)


class LoadingScreen(unittest.TestCase):
    """The window's own screen over the page while the hub loads (LoadingView, iOS and Android): read from the code, the
    native builds are checked on devices."""

    HUB = os.path.join("android", "app", "src", "main", "java", "com", "icons8", "hub", "mobile", "hubview")

    def read(self, *path):
        with open(os.path.join(mobile.MOBILE, *path), encoding="utf-8") as f:
            return f.read()

    @staticmethod
    def body(code, head):
        # the body of a function: from its head to the next line at its own indent that closes it
        start = code.index(head)
        indent = code[code.rindex("\n", 0, start) + 1:start]
        end = code.index("\n" + indent + "}", start)
        return code[start:end]

    def test_the_screen_fades_out_once_and_the_window_polls_by_that(self):
        # the window looks at the page every 50 ms until it is drawn: a fade started again on every look cancels the one
        # before (Android: its end action never runs, the screen stays over the page catching taps; iOS: the completion of
        # the cut fade hides the screen early)
        kt = self.read(self.HUB, "LoadingView.kt")
        swift = self.read("ios", "App", "App", "Hub", "LoadingView.swift")
        for code, head in ((kt, "private fun away()"), (swift, "private func away()")):
            away = self.body(code, head)
            self.assertIn("covering", away.split("\n")[1], "away() returns at once when it is already going")
            self.assertIn("going = true", away)
        self.assertNotIn("beginFromCurrentState", self.body(swift, "private func away()"))
        self.assertIn("loading.covering) 50L else 250L", self.read(self.HUB, "HubWindow.kt"))
        self.assertIn("self.loading.covering ? 0.05 : 0.25", self.read("ios", "App", "App", "Hub", "HubWindow.swift"))

    def test_a_long_wait_names_the_hub_and_its_step_and_a_screen_reader_hears_one_label(self):
        # a hub that takes the connection and stays silent: not bare plates for ever — after a few seconds the hub's name and
        # "Connecting…" (the hello) or "Loading the hub…" (the page) come in over them; for a screen reader the wait is one
        # element, the hub's name and "Loading the hub…" (the plates say nothing)
        kt = self.read(self.HUB, "LoadingView.kt")
        swift = self.read("ios", "App", "App", "Hub", "LoadingView.swift")
        self.assertIn("const val LATE = 3000L", kt)
        self.assertIn("static let late: TimeInterval = 3", swift)
        self.assertIn("R.string.loading_connecting else R.string.loading_page", kt)
        self.assertIn('stage == .connecting ? "loading_connecting" : "loading_page"', swift)
        self.assertIn('contentDescription = context.getString(R.string.loading_page).let { "$name, $it" }', kt)
        self.assertIn('skeleton.accessibilityLabel = (title.text ?? "") + ", " + Self.text("loading_page")', swift)

    def test_a_hello_that_never_comes_ends_in_try_again(self):
        # a hub that takes the connection and stays silent: the hello has a time limit, then the existing failure screen
        # ("the hub does not answer", "Try again"); a late answer is let go (the window already said so)
        kt = self.read(self.HUB, "HubViewPlugin.kt")
        swift = self.read("ios", "App", "App", "Hub", "HubViewPlugin.swift")
        self.assertIn("const val HELLO_FOR = 30_000L", kt)
        self.assertIn("static let helloFor: TimeInterval = 30", swift)
        self.assertIn('helloFailed(call, e, hubPaths, webBase, "unreachable")', kt)
        self.assertIn('self.helloFailed(call, e, "unreachable")', swift)
        hello_kt = self.body(kt, "private fun hello(call: PluginCall")
        hello_swift = self.body(swift, "private func hello(_ call: CAPPluginCall")
        # every answer of the hello is taken only while it is still the one asked
        self.assertGreaterEqual(hello_kt.count("e.asking.compareAndSet(ask, null)"), 6)
        self.assertGreaterEqual(hello_swift.count("e.asking == ask"), 3)

    def test_the_system_bars_take_the_skeletons_ground_while_it_shows(self):
        # the window is edge to edge: the status bar's and the gesture bar's places show what is under them — the loading
        # screen's ground (the file's, the page's own), not the page's white, while the plates are there
        kt = self.read(self.HUB, "HubWindow.kt")
        self.assertIn("container.setBackgroundColor(loading.ground)", kt)
        self.assertIn("loading.onCover = {\n            container.setBackgroundColor(if (it) loading.ground else background)\n", kt)
        self.assertIn("val ground = skeleton.ground ?:", self.read(self.HUB, "LoadingView.kt"))
        # iOS: the screen spans the whole window (the bars' places too) on the skeleton's ground
        swift = self.read("ios", "App", "App", "Hub", "HubWindow.swift")
        self.assertIn("LoadingView(name: hub.name.isEmpty ? hub.id : hub.name, background: SkeletonView.ground)", swift)
        self.assertIn("loading.topAnchor.constraint(equalTo: root.topAnchor), loading.bottomAnchor.constraint(equalTo: root.bottomAnchor)", swift)

    def test_a_link_or_a_push_that_opens_a_hub_keeps_the_launch_skeleton_until_its_window(self):
        # a cold start from a link or a push's tap: the hub's window comes over the launch's skeleton (Android opens a channel
        # hub's keys and proxy on a thread, so the window comes later); the skeleton goes only when no hub opens, or it failed
        app = self.read("shell", "app.js")
        link = app[app.index("function link(url, from) {"):]
        link = link[:link.index("\n}\n")]
        self.assertLess(link.index("if (hub) return open(hub, open1.to);"), link.index("shown();"))
        listener = next(l for l in app.splitlines() if l.startswith('App?.addListener("appUrlOpen"'))
        self.assertNotIn("shown()", listener)
        launch = next(l for l in app.splitlines() if l.startswith("if (launched?.url"))
        self.assertNotIn("shown()", launch)
        failed = app[app.index("async function open(hub"):]
        self.assertIn("} catch (e) {\n    shown();", failed[:failed.index("\n}\n")])

    def test_the_launch_cover_takes_the_touches(self):
        # while the last hub opens by itself the shell's list is under the launch's plates, unseen: a tap must not reach it
        kt = self.read("android", "app", "src", "main", "java", "com", "icons8", "hub", "mobile", "MainActivity.kt")
        cover = kt[kt.index("private fun cover()"):]
        self.assertIn("c.isClickable = true", cover[:cover.index("\n    }\n")])
        swift = self.read("ios", "App", "App", "Hub", "HubBridge.swift")
        self.assertLess(swift.index("cover.isUserInteractionEnabled = true"), swift.index("view.addSubview(cover)"))

    def test_the_android_skeleton_makes_its_gradients_once_not_every_frame(self):
        # the band is drawn again every frame for the whole wait: its gradient and the list's fade are made once and moved
        kt = self.read(self.HUB, "SkeletonView.kt")
        draw = self.body(kt, "private fun drawSkeleton(canvas: Canvas")
        self.assertEqual(draw.count("LinearGradient("), 2)
        self.assertIn("if (bandWidth != w || bandColor != c) {", draw)
        self.assertIn("if (fadeTop != listTop || fadeBottom != listBottom) {", draw)
        self.assertIn("bandAt.setTranslate(x, 0f)", draw)

    def test_the_native_skeleton_is_mirrored_in_a_right_to_left_language_as_the_page(self):
        # the page lays its plates from the inline start and sweeps its band right to left (sk-shine-rtl): at the hand-over in
        # Arabic the native plates must stand where the page's do
        with open(os.path.join(mobile.ROOT, "modules", "web", "static", "clean", "clean.css"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn("@keyframes sk-shine-rtl { from { transform: translateX(100%); } to { transform: translateX(-250%); } }", page)
        kt = self.read(self.HUB, "SkeletonView.kt")
        self.assertIn("if (resources.configuration.layoutDirection == LAYOUT_DIRECTION_RTL) canvas.scale(-1f, 1f, width / 2f, 0f)",
                      self.body(kt, "override fun onDraw(canvas: Canvas)"))
        swift = self.read("ios", "App", "App", "Hub", "SkeletonView.swift")
        for line in ("let rtl = effectiveUserInterfaceLayoutDirection == .rightToLeft",
                     "x = rtl ? size.width - ltr - p.w : ltr",
                     "lane.frame = CGRect(x: rtl ? s.listEnd : s.listStart",
                     "band.frame = CGRect(x: rtl ? across - w : 0",
                     "a.fromValue = (rtl ? -sh.from : sh.from) * w",
                     "a.toValue = (rtl ? -sh.to : sh.to) * w"):
            self.assertIn(line, swift)

    def test_every_word_of_the_loading_screen_is_shown_by_both_windows(self):
        # the catalog keeps only the loading screen's words the windows say (no dead text in every language)
        import json
        with open(os.path.join(mobile.ROOT, "i18n", "en.json"), encoding="utf-8") as f:
            keys = [k.split(".")[-1] for k in json.load(f) if k.startswith("mobile.native.loading_")]
        kt = self.read(self.HUB, "LoadingView.kt")
        swift = self.read("ios", "App", "App", "Hub", "LoadingView.swift")
        self.assertGreater(len(keys), 5)
        for k in keys:
            self.assertIn(f"R.string.{k}", kt)
            self.assertIn(f'"{k}"', swift)
        for code in (kt, swift):
            for dead in ("fun progress", "func progress", "FIRST_GUESS", "firstTime", "expected"):
                self.assertNotIn(dead, code)

    def test_a_failure_during_the_fade_out_stops_the_fade(self):
        kt = self.body(self.read(self.HUB, "LoadingView.kt"), "fun failed(reason: String)")
        self.assertIn("\n        animate().cancel()", kt)
        swift = self.body(self.read("ios", "App", "App", "Hub", "LoadingView.swift"), "func failed(_ reason: String)")
        self.assertLess(swift.index("going = false"), swift.index("layer.removeAllAnimations()"))

    def test_the_ios_screen_counts_the_hellos_wait_from_the_open(self):
        # the plugin calls connecting() only on "Try again": the screen starts its first wait itself, as the Android one —
        # else a silent hello had no words and no VoiceOver label until the page was on its way
        swift = self.read("ios", "App", "App", "Hub", "LoadingView.swift")
        init = self.body(swift, "init(name: String, background: UIColor)")
        self.assertEqual(init.rstrip().splitlines()[-1].strip(), "connecting()")
        kt = self.read(self.HUB, "LoadingView.kt")
        self.assertEqual(self.body(kt, "init {\n        setBackgroundColor(ground)").rstrip().splitlines()[-1].strip(), "connecting()")

    def test_the_launch_covers_plates_and_the_windows_stand_at_one_top(self):
        # Android: the launch's cover goes when the hub's window is on the screen. Its plates start under the system's bars
        # (contentTop = their top); the window's plates start at the top of its padding (the same bars) — plus the strip's 32
        # while the strip is there. The strip stays only for an earlier hub's page: from the first frame the window has it
        # as this version's page will (the listener: the page switches hubs itself), else the plates stood 32 lower until the
        # page's answer. And the cover goes in the frame the window is drawn padded, not at its adding.
        main = self.read("android", "app", "src", "main", "java", "com", "icons8", "hub", "mobile", "MainActivity.kt")
        kt = self.read(self.HUB, "HubWindow.kt")
        types = "WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout()"
        cover = main[main.index("private fun cover()"):]
        cover = cover[:cover.index("\n    }\n")]
        # the cover's plates are placed in every frame from where it stands in the window against the window's own bars, not
        # from the insets handed down to it: Capacitor's SystemBars switches from padding the window by the bars to handing
        # the bars down when the shell's page reports viewport-fit=cover, and that frame is drawn before it is laid out —
        # contentTop from the new insets drew the plates at the old place plus the status bar (136 px lower) for one frame
        self.assertNotIn("setOnApplyWindowInsetsListener(c)", cover)
        # ... and the switch itself does not come: SystemBars is told the shell's viewport-fit (cover) from the start, the
        # value shell/index.html has
        import json
        config = json.loads(self.read("capacitor.config.json"))
        self.assertEqual(config.get("plugins", {}).get("SystemBars", {}).get("initialViewportFitValueHint"), "cover")
        self.assertIn("viewport-fit=cover", self.read("shell", "index.html"))
        self.assertIn("ViewTreeObserver.OnPreDrawListener { placePlates(c); true }", cover)
        self.assertIn("v.viewTreeObserver.addOnPreDrawListener(eachFrame)", cover)
        self.assertIn("v.viewTreeObserver.removeOnPreDrawListener(eachFrame)", cover)
        place = self.body(main, "private fun placePlates(c: SkeletonView)")
        self.assertIn(f"ViewCompat.getRootWindowInsets(c)\n            ?.getInsets({types})", place)
        self.assertIn("c.getLocationInWindow(at)", place)
        self.assertIn("c.contentTop = SkeletonView.under(bars.top, at[1])", place)
        self.assertIn("c.bottomInset = SkeletonView.under(bars.bottom, c.rootView.height - at[1] - c.height)", place)
        self.assertIn("fun under(bar: Int, edge: Int): Int = (bar - edge).coerceAtLeast(0)", self.read(self.HUB, "SkeletonView.kt"))
        self.assertIn(f"bars = insets.getInsets({types})", kt)
        self.assertIn("container.setPadding(bars.left, bars.top, bars.right, bottom)", kt)
        self.assertIn("loading.skeleton.contentTop = if (strip.visibility == View.GONE) 0 else dp(SWITCHER_DP)", kt)
        init = kt[kt.index("    init {\n        WebView.setWebContentsDebuggingEnabled"):]
        init = init[:init.index("\n    }\n")]
        self.assertIn("stripFor(WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER))", init)
        self.assertLess(init.index("strip = switcher(background)"), init.index("stripFor("))
        show = self.body(kt, "fun show()")
        self.assertNotIn("host.onScreen()", show)
        self.assertIn("onScreenWhenPlaced()", show)
        placed = self.body(kt, "private fun onScreenWhenPlaced()")
        self.assertIn("if (!insetsIn || container.isLayoutRequested) return true", placed)
        self.assertLess(placed.index("                unplaced()"), placed.index("host.onScreen()"))
        # the wait is taken off the observer it was put on (after a detach the view's own observer is another one) and off
        # the container's own now (one put on a floating observer, before the attach, has moved to the window's), also
        # when the window is hidden or ended before that frame: not left on the activity's, holding the window
        self.assertIn("placing = tree to listener", placed)
        unplaced = self.body(kt, "private fun unplaced()")
        self.assertIn("for (t in listOf(tree, container.viewTreeObserver)) if (t.isAlive) t.removeOnPreDrawListener(listener)",
                      unplaced)
        self.assertIn("unplaced()", self.body(kt, "fun hide()"))
        self.assertIn("hide()", self.body(kt, "fun destroy()"))
        # iOS has the same rule: the plates at the strip the page will leave (pageMenus), not 32 lower first
        swift = self.read("ios", "App", "App", "Hub", "HubWindow.swift")
        self.assertIn("let strip = stripSeen == nil ? (Self.pageMenus ? 0 : Self.switcherHeight) : barHeight.constant", swift)

    def test_the_launch_covers_bars_show_the_hubs_ground(self):
        # Android: while the launch's cover shows, the status bar's and the gesture bar's places show the hub's ground (as the
        # hub's window's), not the shell's white or dark grey: the activity's own window takes the cover's ground, and the
        # shell's again when the cover goes
        main = self.read("android", "app", "src", "main", "java", "com", "icons8", "hub", "mobile", "MainActivity.kt")
        paint = self.body(main, "private fun paintBackground()")
        self.assertIn("windowGround.color = cover?.ground ?: background", paint)
        self.assertIn("window.setBackgroundDrawable(windowGround)", paint)
        cover = main[main.index("private fun cover()"):]
        cover = cover[:cover.index("\n    }\n")]
        self.assertLess(cover.index("cover = c"), cover.index("paintBackground()"))
        uncover = self.body(main, "fun uncover(fade: Boolean)")
        self.assertLess(uncover.index("cover = null"), uncover.index("paintBackground()"))
        # Capacitor's SystemBars paints the window's ground with the theme's (#FAFAFA, #303030: the bars' 250 and 48 on a
        # device) by a post to the main thread from the bridge's start, after onCreate's own paint; while it pads the window
        # by the bars, that ground is what they show: the activity paints again after it, on the same queue
        create = self.body(main, "override fun onCreate(savedInstanceState: Bundle?)")
        self.assertIn("bridge?.executeOnMainThread { paintBackground() }", create)
        self.assertLess(create.index("super.onCreate(savedInstanceState)"), create.index("executeOnMainThread"))

    def test_the_launch_covers_ground_follows_its_fade_and_the_night(self):
        # Android: over the shell's own screen the window's ground (the bars' places) goes from the cover's to the shell's
        # with the cover's fade, frame by frame, not at its end; a day/night switch while the cover shows (the activity is
        # kept through it) gives the cover and the window the night's ground or the day's — also during the fade: both
        # colours are taken in each of its frames, the fading cover follows the switch, one evaluator for all
        main = self.read("android", "app", "src", "main", "java", "com", "icons8", "hub", "mobile", "MainActivity.kt")
        uncover = self.body(main, "fun uncover(fade: Boolean)")
        fade = uncover[uncover.index("c.animate()"):]
        self.assertIn("c.ground?.let { windowGround.color = BLEND.evaluate(a.animatedFraction, it, "
                      "getColor(R.color.hub_launch_background)) as Int }", fade)
        self.assertNotIn("ArgbEvaluator()", fade)
        self.assertIn("private val BLEND = ArgbEvaluator()", main)
        self.assertLess(fade.index(".setUpdateListener"), fade.index(".setListener("))
        # however the fade ends, a cancel too, the cover goes and the fading one is let go: an end action does not run on
        # a cancel, an end listener does
        self.assertNotIn(".withEndAction", fade)
        self.assertIn("override fun onAnimationEnd(animation: Animator) = gone()", fade)
        self.assertLess(uncover.index("fading = c"), uncover.index("c.animate()"))
        self.assertIn("fading = null", uncover[:uncover.index("if (!fade)")])
        changed = self.body(main, "override fun onConfigurationChanged(newConfig: Configuration)")
        self.assertLess(changed.index("(cover ?: fading)?.dark = night()"), changed.index("paintBackground()"))
        sk = self.read(self.HUB, "SkeletonView.kt")
        self.assertIn("val ground: Int? get() = spec?.let { if (dark) it.groundDark else it.groundLight }", sk)
        setter = sk[sk.index("    var dark = dark\n"):]
        setter = setter[:setter.index("\n        }\n")]
        self.assertIn("ground?.let { setBackgroundColor(it) }", setter)
        self.assertIn("invalidate()", setter)

    def test_the_ios_launch_screen_is_mirrored_in_a_right_to_left_language_as_the_cover(self):
        # in Arabic the launch cover (SkeletonView, rtl) and the page mirror the plates: the launch screen's pictures are
        # mirrored too (Xcode's "Left to Right, Mirrors") and pinned by leading and trailing, so nothing swaps sides at the
        # hand-over; the tool writes the image sets so
        import json
        story = self.read("ios", "App", "App", "Base.lproj", "LaunchScreen.storyboard")
        self.assertIn('firstItem="sk1-St-art" firstAttribute="leading" secondItem="Bcu-3y-fUS" secondAttribute="leading"', story)
        self.assertIn('firstItem="Bcu-3y-fUS" firstAttribute="trailing" secondItem="sk2-En-d00" secondAttribute="trailing"', story)
        for name in ("LaunchSkeleton", "LaunchSkeletonEnd"):
            images = json.loads(self.read("ios", "App", "App", "Assets.xcassets", name + ".imageset", "Contents.json"))["images"]
            self.assertEqual({i.get("language-direction") for i in images}, {"left-to-right"}, name)
        tool = self.read("tools", "skeleton.py")
        self.assertIn('e["language-direction"] = "left-to-right"', tool)
        self.assertIn("imageset(name, files, mirrors=True)", tool)

    def test_an_answered_hello_is_not_turned_into_a_silent_hub(self):
        # Android: the hello's answers that end the open off the UI thread (the phone's key changed, revoked, the hub too old)
        # clear the ask first: the 30 s limit must not come after them with "The hub does not answer"
        kt = self.read(self.HUB, "HubViewPlugin.kt")
        hello = self.body(kt, "private fun hello(call: PluginCall")
        key = hello[hello.index('if (reason == "key_changed") {'):]
        self.assertLess(key.index("if (!e.asking.compareAndSet(ask, null)) return@thread"), key.index("pendingDone("))
        self.assertIn("if ((hello == Hello.Answer.HubTooOld || hello == Hello.Answer.Revoked) && "
                      "!e.asking.compareAndSet(ask, null)) return@thread", hello)
        self.assertLess(hello.index("!e.asking.compareAndSet(ask, null)) return@thread\n            when (hello)"),
                        hello.index("Hello.Answer.Revoked -> {"))
        # the ask is taken by one side only: the hello's thread and the time limit on the UI thread both compareAndSet it,
        # never a check and a later write (the time limit could fire between them, and both would answer)
        self.assertIn("val asking = AtomicReference<Any?>(null)", kt)
        self.assertNotIn("e.asking = null", kt)
        self.assertIn("if (live[e.id] !== e || !e.asking.compareAndSet(ask, null)) return@postDelayed", hello)

    def test_the_ios_launch_cover_ends_its_list_above_the_home_indicator(self):
        # as the window's skeleton does (its bottom inset): the list's fade at the bottom stays where it is at the hand-over
        swift = self.read("ios", "App", "App", "Hub", "HubBridge.swift")
        layout = self.body(swift, "override func viewDidLayoutSubviews()")
        self.assertIn("cover?.top = view.safeAreaInsets.top", layout)
        self.assertIn("cover?.bottomInset = view.safeAreaInsets.bottom", layout)
        # ... and so does the launch screen before it: its fade ends at the safe area's bottom, its plates are cut there
        story = self.read("ios", "App", "App", "Base.lproj", "LaunchScreen.storyboard")
        self.assertIn('<constraint firstItem="Bcu-3y-fUS" firstAttribute="bottom" secondItem="sk3-Fa-de0" '
                      'secondAttribute="bottom" id="c07-fa-bot"/>', story)
        for pic in ("sk1-St-art", "sk2-En-d00"):
            self.assertIn(f'<constraint firstItem="Bcu-3y-fUS" firstAttribute="bottom" relation="greaterThanOrEqual" '
                          f'secondItem="{pic}" secondAttribute="bottom"', story)
            view = next(v for v in story.split("<imageView ")[1:] if f'id="{pic}"' in v.split(">")[0])
            self.assertIn('clipsSubviews="YES"', view.split(">")[0])

    def test_the_android_loading_screen_takes_touches_without_being_a_button(self):
        # TalkBack: a clickable view with a description is offered as "double-tap to activate"; the screen does nothing on a
        # tap, it only keeps the page under it from getting one
        kt = self.read(self.HUB, "LoadingView.kt")
        self.assertNotIn("isClickable = true", kt)
        self.assertIn("override fun onTouchEvent(event: MotionEvent): Boolean = true", kt)

    def test_the_android_window_keeps_its_strip_over_a_page_that_is_not_the_hubs_own(self):
        # the window starts without the strip where this version's page switches hubs itself; a page that does not (a
        # sign-in on another origin, the proxy's error page with no styles) gets the strip back: the hub's name and the
        # way to the other hubs are never gone
        kt = self.read(self.HUB, "HubWindow.kt")
        finished = self.body(kt, "override fun onPageFinished(view: WebView, url: String)")
        other = finished[finished.index("if (origin(url) != origin(hub.web)) {"):]
        other = other[:other.index("return\n")]
        self.assertIn("stripFor(false", other)
        self.assertLess(other.index("stripFor(false"), other.index("loading.ready()"))
        self.assertIn("stripFor(steps.stripGone ?: false)", finished)
        self.assertNotIn("steps.stripGone?.let { stripFor(it) }", finished)

    def test_the_loading_screens_plates_follow_the_strip_so_the_hand_over_is_flat(self):
        # an earlier hub's page (several hubs, no switcher of its own) brings the strip back: the page moves 32 lower under
        # the loading screen, before it goes — also on the kept screen's way, which goes before the load's answer — and the
        # loading screen's plates go with it, also once seen: plates kept at the top would meet the page 32 lower at the
        # hand-over, on this and on every later loading screen of the window ("Try again", the page brought back)
        kt = self.read(self.HUB, "HubWindow.kt")
        kept = self.body(kt, "private fun keptShown(view: WebView, since: Long)")
        self.assertIn("$STRIP_PROBE", kept)
        self.assertLess(kept.index(".stripGone?.let { stripFor(it) }"), kept.index("loading.ready()"))
        strip = self.body(kt, "private fun stripFor(gone: Boolean, plates: Boolean = true)")
        self.assertIn("\n        if (plates) placePlates()", strip)
        self.assertNotIn("placed", strip)
        place = self.body(kt, "private fun placePlates()")
        self.assertIn("loading.skeleton.contentTop = if (strip.visibility == View.GONE) 0 else dp(SWITCHER_DP)", place)

    def test_the_android_slow_first_state_device_test_goes_by_events_not_the_devices_speed(self):
        # one uiautomator dump takes seconds on a slow stand: the test waits for the loading screen and for its going with
        # no short limit, and the stand holds the state until the test has seen the page's skeleton (hold-stream)
        e2e = self.read("e2e", "android.e2e.mjs")
        t = e2e[e2e.index('test("a slow first state:'):]
        t = t[:t.index("\n});\n")]
        self.assertNotIn("slow-stream", t)
        self.assertIn('fs.writeFileSync(path.join(tmp, "hold-stream"), "")', t)
        self.assertNotRegex(t, r"\}, [0-9]{1,4}\);")
        self.assertLess(t.index('"the window\'s loading screen gone"'), t.index('fs.rmSync(path.join(tmp, "hold-stream")'))
        stand = self.read("test", "fakehub.py")
        self.assertIn('while stream and os.path.exists(os.path.join(d, "hold-stream")):', stand)

    def test_the_android_slow_first_state_check_of_no_words_cannot_pass_empty(self):
        # a slow stand took no uiautomator dump within the first seconds (3–4 s each), so "no words" looked at nothing; then
        # captures over adb (2–3 s each, the ~10 MB after the grab) timed from the tap left none inside LATE. The device
        # grabs into its own files with a log line before and after each; the window logs its count's start (when LATE's
        # timer starts: at the attach for the first wait) and its first frame on the screen; all from one logcat dump, one
        # clock. A grab counts after the first frame and before LATE. No such grab of the loading screen is a skip that
        # says so, never a pass; grabs well after the first frame without the skeleton are a red. The page is held until
        # the same look has found the words that come after LATE (it sees them when they are there)
        e2e = self.read("e2e", "android.e2e.mjs")
        t = e2e[e2e.index('test("a slow first state:'):]
        t = t[:t.index("\n});\n")]
        self.assertIn('import * as pixels from "./ink.mjs";', e2e)
        self.assertIn('import * as grab from "./grabs.mjs";', e2e)
        check = t[:t.index("for (const g of early) assert.ok(!pixels.words(g.f)")]
        self.assertNotIn("screen()", check)
        self.assertNotIn("capture()", check)
        self.assertLess(t.index('adb("logcat", "-c")'), t.index(".click()"))
        self.assertLess(t.index(".click()"), t.index('adb("shell", grab.script(dir, '))
        self.assertIn('adb("logcat", "-d", "-v", "monotonic", "-s", "HubWindow:I", "HubE2E:I")', check)
        self.assertIn("grab.grabs(log), w = grab.wait(log)", check)
        # a failed screencap is said with its code, not read as a short file; the grabs (about 10 MB each) are few and go
        # off the device once looked at, not at the end of the test
        self.assertIn('assert.deepEqual(grab.failures(log), [], ', check)
        self.assertIn("const late = 3000, count = 8;", t)
        pulled = check.index('"exec-out", "cat", ')
        self.assertLess(check.index('adb("shell", "rm", "-rf", dir);', pulled), check.index("const early = ", pulled))
        self.assertIn("c=$?; if [ $c -eq 0 ]", self.read("e2e", "grabs.mjs"))
        self.assertIn("assert.ok(w.start !== null && w.shown !== null, ", check)
        self.assertIn("grab.inWait(list, w, late)", check)
        self.assertIn("const early = seen.filter((g) => pixels.loading(g.f));", check)
        # the skip is of the "no words" subtest only: a skip of the test itself would report every later failure of it as
        # a skip (node 22 and 24), so "gone", the long wait's words and the state would go silent on a slow stand
        sub = t[t.index('await t.test("no words over the skeleton in its first seconds", async (st) => {'):]
        sub = sub[:sub.index("\n    });\n")]
        self.assertIn("st.skip(", sub[sub.index("if (early.length === 0) {"):])
        self.assertIn("for (const g of early) assert.ok(!pixels.words(g.f)", sub)
        self.assertNotIn("t.skip(", t.replace("st.skip(", ""))
        self.assertLess(t.index(".click()"), t.index('await t.test("no words over'))
        self.assertLess(t.index("\n    });\n", t.index('await t.test("no words over')), t.index('until("the long wait\'s words"'))
        self.assertTrue(os.path.exists(os.path.join(mobile.MOBILE, "test", "skip.test.mjs")))
        self.assertIn("assert.ok(early.length > 0 || grab.settled(inside, w).length === 0, ", check)
        self.assertNotIn("/proc/uptime", self.read("e2e", "grabs.mjs"))
        self.assertNotIn("early.push(f)", t)
        self.assertNotIn("!words(x)", t)
        self.assertLess(t.index('fs.writeFileSync(path.join(tmp, "hold-page"), "")'), t.index(".click()"))
        self.assertLess(t.index('until("the long wait\'s words", () => pixels.words(capture())'),
                        t.index('fs.rmSync(path.join(tmp, "hold-page")'))
        self.assertIn('adb("shell", "rm", "-rf", dir)', t[t.index("} finally {"):])
        # the count's start in the log when its timer really starts: at once on a window, else at the attach (a view not
        # on a window posts what it got with the whole delay then); the first frame where the launch cover goes
        kt = self.read(self.HUB, "LoadingView.kt")
        ground = self.body(kt, "private fun ground()")
        self.assertLess(ground.index("postDelayed(late, LATE)"),
                        ground.index("if (isAttachedToWindow) counts() else countOnAttach = true"))
        self.assertIn("if (countOnAttach) counts()", self.body(kt, "override fun onAttachedToWindow()"))
        # both lines name their screen: the test reads the window it opened, not a line of another one
        self.assertIn('Log.i(HubWindow.TAG, "a wait starts (screen $mark), its words in $LATE ms")',
                      self.body(kt, "private fun counts()"))
        self.assertLess(kt.index("val mark: String = "), kt.index("    init {"))
        self.assertIn("countOnAttach = false", self.body(kt, "private fun waited()"))
        hw = self.read(self.HUB, "HubWindow.kt")
        placed = self.body(hw, "private fun onScreenWhenPlaced()")
        self.assertLess(placed.index('Log.i(TAG, "the window is on the screen (screen ${loading.mark})")'),
                        placed.index("host.onScreen()"))
        self.assertIn('const val TAG = "HubWindow"', hw)
        self.assertIn("const late = 3000, ", t)
        self.assertIn("const val LATE = 3000L", kt)
        for name in ("ink", "grabs"):
            self.assertTrue(os.path.exists(os.path.join(mobile.MOBILE, "test", f"{name}.test.mjs")))

    def test_the_android_slow_first_state_checks_the_loading_screen_went_by_what_would_stay(self):
        # "no words" after the loading screen went could not fail (the words are only on that screen): the test checks what
        # a loading screen left on the window would keep — its view in the activity's tree, and the page's taps it takes
        e2e = self.read("e2e", "android.e2e.mjs")
        t = e2e[e2e.index('test("a slow first state:'):]
        t = t[:t.index("\n});\n")]
        self.assertNotIn("!words(gone)", t)
        gone = t[t.index('"the window\'s loading screen gone"'):t.index('fs.rmSync(path.join(tmp, "hold-stream")')]
        self.assertIn('assert.equal(loadingUp(), false, ', gone)
        self.assertIn('adb("shell", "input", "tap", ', gone)
        self.assertIn('until("the tap on the page", ', gone)
        # its view counts only shown with all its parents, in the app's own activity (views.mjs, node-tested): a view's own
        # flag says nothing of a hidden parent
        self.assertNotIn('/hubview\\.LoadingView\\{[0-9a-f]+ V/', e2e)
        self.assertIn('import * as views from "./views.mjs";', e2e)
        up = e2e[e2e.index("const loadingUp = () =>"):]
        self.assertIn("views.shown(", up[:up.index(";\n")])
        self.assertIn('"dumpsys", "activity", "top"', up[:up.index(";\n")])
        self.assertTrue(os.path.exists(os.path.join(mobile.MOBILE, "test", "views.test.mjs")))
        # the e2e build is shrunk by R8 as the release: the class keeps its name, else the dump never names it and the
        # "gone" check passes on nothing; and the same check finds the screen while it shows, before it may say "gone"
        rules = self.read("android", "app", "proguard-rules.pro")
        self.assertIn("\n-keepnames class com.icons8.hub.mobile.hubview.LoadingView\n", rules)
        self.assertIn("initWith release", self.read("android", "app", "build.gradle"))
        self.assertLess(t.index('assert.equal(loadingUp(), true, '), t.index('assert.equal(loadingUp(), false, '))
        self.assertLess(t.index('until("the long wait\'s words"'), t.index('assert.equal(loadingUp(), true, '))
        self.assertLess(t.index('assert.equal(loadingUp(), true, '), t.index('fs.rmSync(path.join(tmp, "hold-page")'))

    def test_a_sign_in_page_after_the_hubs_page_keeps_the_strip_when_the_hubs_are_given_again(self):
        # the hub page's answer (probed) is dropped when another origin's page (a sign-in) is shown: the hubs given again
        # (back to the list and into the hub) must not apply it and take the strip away over the sign-in
        kt = self.read(self.HUB, "HubWindow.kt")
        finished = self.body(kt, "override fun onPageFinished(view: WebView, url: String)")
        other = finished[finished.index("if (origin(url) != origin(hub.web)) {"):]
        other = other[:other.index("return\n")]
        self.assertIn("probed = null", other)
        self.assertLess(other.index("probed = null"), other.index("stripFor(false"))
        setter = kt[kt.index("    var hubs: List<Entry> = hub.hubs\n"):]
        self.assertIn("probed?.let {", setter[:setter.index("\n        }\n")])

    def test_the_plates_do_not_move_in_view_when_a_sign_in_page_brings_the_strip_back(self):
        # the loading screen fades over another origin's sign-in, not over the hub's skeleton: its plates have nothing to
        # meet there, so they stay where they are while they show and go under the strip once they do not: the screen has
        # gone, or a failure shows its words on the bare ground — its cancelled fade never ends in onCover(false), and
        # "Try again" would bring them back 32 dp off (failure, a sign-in, Try again)
        kt = self.read(self.HUB, "HubWindow.kt")
        finished = self.body(kt, "override fun onPageFinished(view: WebView, url: String)")
        other = finished[finished.index("if (origin(url) != origin(hub.web)) {"):]
        other = other[:other.index("return\n")]
        self.assertIn("stripFor(false, plates = !loading.platesUp)", other)
        cover = kt[kt.index("loading.onCover = {"):]
        cover = cover[:cover.index("\n        }\n")]
        self.assertIn("if (!loading.platesUp) placePlates()", cover)
        self.assertNotIn("if (!it) placePlates()", cover)
        # by what is set visible in the window, not isShown: that is false for a window not on the screen too
        self.assertNotIn(".isShown", kt)
        self.assertIn("val platesUp get() = visibility == View.VISIBLE && skeleton.visibility == View.VISIBLE",
                      self.read(self.HUB, "LoadingView.kt"))
        # the failure hides the plates before it says it covers: onCover(true) from failed() finds them not shown
        failed = self.body(self.read(self.HUB, "LoadingView.kt"), "fun failed(reason: String)")
        self.assertLess(failed.index("skeleton.visibility = View.GONE"), failed.index("onCover?.invoke(true)"))


if __name__ == "__main__":
    unittest.main()
