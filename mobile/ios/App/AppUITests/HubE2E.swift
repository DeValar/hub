import XCTest

/// The phone app end to end on the iOS simulator (spec §11), the steps a person takes, one test method per step. The
/// orchestrator (mobile/e2e/ios_sim.py) runs them one at a time in this order, with the stand (the hub's page, the hub's
/// end of the channel) on the Mac, and between them does what a test inside the simulator cannot: reads the stand's
/// files, seals and sends pushes, changes the hub's key. Env (TEST_RUNNER_ prefix on the xcodebuild side): HUB_E2E_LINK
/// — the pairing link.
final class HubE2E: XCTestCase {
    let app = XCUIApplication()
    let env = ProcessInfo.processInfo.environment
    var hubName: String { env["HUB_E2E_NAME"] ?? "Stand hub" }
    /// The hub's row in the list: its label starts with the name (the way it is reached follows it, "At home, directly").
    var hubRow: XCUIElement { app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", hubName)).firstMatch }

    override func setUp() {
        continueAfterFailure = false
        // the system's own questions (notifications, the microphone): allowed, as a person would
        addUIInterruptionMonitor(withDescription: "system alert") { alert in
            for b in ["Allow", "OK", "Allow While Using App"] where alert.buttons[b].exists {
                alert.buttons[b].tap()
                return true
            }
            return false
        }
    }

    // a failed step leaves the screen's tree for the orchestrator (HUB_E2E_DIR is the stand's folder on the Mac,
    // which a simulator's process reads and writes)
    override func tearDown() {
        if testRun?.hasSucceeded == false, let dir = env["HUB_E2E_DIR"] {
            let name = String(describing: name).replacingOccurrences(of: "[^A-Za-z0-9]", with: "", options: .regularExpression)
            try? app.debugDescription.write(toFile: "\(dir)/tree-\(name).txt", atomically: true, encoding: .utf8)
        }
    }

    /// The app started: its list (or, with no hub yet, the first screen), or — one hub paired — that hub's window, which opens by itself.
    func launch() {
        app.launch()
        let probe = app.descendants(matching: .any)["hub-url"]
        let t0 = Date()
        while Date().timeIntervalSince(t0) < 60 {   // a cold simulator's first WebView takes its time
            if probe.exists || app.staticTexts["Hubs"].exists || app.staticTexts["Connect your hub"].exists { return }
            Thread.sleep(forTimeInterval: 0.25)
        }
        // what was there instead, in the failure's own line (a run that keeps no screenshot still says it): the app's
        // state (1 not running, 2 suspended, 3 background, 4 foreground), a system alert over it, its first words
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let alerts = springboard.alerts.allElementsBoundByIndex.map { $0.label }
        let words = app.staticTexts.allElementsBoundByIndex.prefix(6).map { $0.label }
        XCTFail("neither the shell's list nor a hub's window — app state \(app.state.rawValue), system alerts \(alerts), texts \(words)")
    }

    func text(_ part: String, _ timeout: TimeInterval = 30) -> Bool {
        app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", part)).firstMatch
            .waitForExistence(timeout: timeout)
    }

    /// The hub's window: already there (the app opened its only hub by itself), or tapped open from the list.
    func openHub() {
        let probe = app.descendants(matching: .any)["hub-url"]
        let b = hubRow
        let t0 = Date()
        while Date().timeIntervalSince(t0) < 20 {
            if probe.exists { return }
            if b.exists && b.isHittable {
                b.tap()   // (no tap anywhere else: one in the middle of the list would press its "Add" and hide the shell's note)
                return
            }
            Thread.sleep(forTimeInterval: 0.25)
        }
        XCTFail("the hub in the list")
    }

    func windowURL(_ timeout: TimeInterval = 30) -> String {
        let probe = app.descendants(matching: .any)["hub-url"]
        let t0 = Date()
        while Date().timeIntervalSince(t0) < timeout {
            if probe.exists, probe.label.hasPrefix("http://127.0.0.1:") { return probe.label }
            Thread.sleep(forTimeInterval: 0.25)
        }
        return probe.exists ? probe.label : ""
    }

    func back() {
        // the left edge swipe: the window closes when the page has nowhere to go back to
        let start = app.coordinate(withNormalizedOffset: CGVector(dx: 0.0, dy: 0.5))
        let end = app.coordinate(withNormalizedOffset: CGVector(dx: 0.6, dy: 0.5))
        for _ in 0..<5 {
            start.press(forDuration: 0.05, thenDragTo: end)
            if text("Hubs", 3) { return }
        }
        XCTFail("back in the list")
    }

    /// A link as the system hands it to the app: an https pairing link comes the way iOS gives a Universal Link (a
    /// debug build's door — the simulator has no hub-connect domain to tie one to), any other as a plain URL.
    func openLink(_ s: String) throws {
        if s.hasPrefix("https://") || s.hasPrefix("http://") {
            var c = URLComponents(string: "icons8-hub://e2e-universal")!
            c.queryItems = [URLQueryItem(name: "u", value: s)]
            c.percentEncodedQuery = c.percentEncodedQuery?.replacingOccurrences(of: "#", with: "%23")
            app.open(try XCTUnwrap(c.url))
        } else {
            app.open(try XCTUnwrap(URL(string: s)))
        }
    }

    func test1PairingAsksFirstThenPairs() throws {
        launch()
        XCTAssertTrue(app.staticTexts["Hubs"].exists || app.staticTexts["Connect your hub"].exists, "no hub yet: the list or the first screen")
        // the audit (08.12): a pairing link of the app's own scheme, handed over by the system, is not taken — any app
        // may claim the scheme; the hub's QR is an https link now, which iOS hands to this app only
        if let old = env["HUB_E2E_OLD_LINK"] {
            try openLink(old)
            XCTAssertTrue(text("came from outside the app", 20), "the app's own scheme from the system: refused, said so")
            XCTAssertFalse(app.buttons["Pair"].exists, "no question to pair from it")
        }
        try openLink(try XCTUnwrap(env["HUB_E2E_LINK"]))
        XCTAssertTrue(text(hubName), "the question names the hub")
        app.buttons["Pair"].tap()
        // paired — the hub's window at once, no tap on its name in the list
        XCTAssertTrue(windowURL(30).hasPrefix("http://127.0.0.1:"), "paired: the hub's window opened by itself")
        // after the first pairing the app asks for notifications (not on its first start): allowed, as a person would
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let allow = springboard.buttons["Allow"]
        // (a cold simulator sometimes never shows it: the app asks a question left unanswered again at its next start)
        if !allow.waitForExistence(timeout: 30) {
            app.terminate()
            app.launch()
        }
        XCTAssertTrue(allow.waitForExistence(timeout: 30), "the notifications question after pairing (or at the next start)")
        allow.tap()
        shot("paired")
    }

    /// The audit (08.12): pairing again used to drop the working key first — a QR spent or expired, a network gone,
    /// and the phone that worked had no key left. Now the new key waits beside the old one until the hub's answer is
    /// in and kept: a refused pairing leaves the hub as it was.
    func test1bRepairingThatFailsKeepsThePairing() throws {
        launch()
        if !app.staticTexts["Hubs"].exists { back() }   // the only hub opened by itself: the list is a step back
        try openLink(try XCTUnwrap(env["HUB_E2E_LINK"]))   // its code is spent: the hub says no
        XCTAssertTrue(text(hubName), "the question names the hub")
        app.buttons["Pair"].tap()
        XCTAssertTrue(text("used or expired", 30), "the hub refused the spent code, and the app says so")
        openHub()
        XCTAssertTrue(windowURL().hasPrefix("http://127.0.0.1:"), "the window on the proxy")
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the hub as it was: its page drawn")
        back()
    }

    /// Paired again with a good code: the new key takes over, and the hub's page comes with it.
    func test1cRepairedAnew() throws {
        launch()
        if !app.staticTexts["Hubs"].exists { back() }
        try openLink(try XCTUnwrap(env["HUB_E2E_LINK2"]))
        XCTAssertTrue(text(hubName), "the question names the hub")
        app.buttons["Pair"].tap()
        XCTAssertTrue(windowURL(30).hasPrefix("http://127.0.0.1:"), "paired again: the hub's window")
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "its page drawn with the new key")
        back()
    }

    /// The screen now, into the stand's folder (the orchestrator brings it back with the logs).
    func shot(_ name: String) {
        guard let dir = env["HUB_E2E_DIR"] else { return }
        try? XCUIScreen.main.screenshot().pngRepresentation.write(to: URL(fileURLWithPath: "\(dir)/shot-\(name).png"))
    }

    func test2WindowProbe() {
        launch()
        // one hub paired: the app starts in it, the list is one step back
        XCTAssertTrue(windowURL(30).hasPrefix("http://127.0.0.1:"), "the only hub opened by itself at the start")
        openHub()
        XCTAssertTrue(text("probe done", 60), "the stand's probe page ran in the window")
        back()
    }

    func test3WindowPage() {
        launch()
        openHub()
        XCTAssertTrue(windowURL().hasPrefix("http://127.0.0.1:"), "the window on the proxy")
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        Thread.sleep(forTimeInterval: 5)   // the page and its resources (the stand logs them)
        shot("page")
        back()
    }

    /// A tester on a slow network (11.12): back in the list and into the hub again went "Connecting…", "Loading the hub…"
    /// every time — the window was destroyed with its page. It lives on hidden now: back into it, the page is there at
    /// once, no loading screen (the orchestrator counts the stand's hellos: one, the start's)
    func test3bBackIntoTheHubAgain() throws {
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        let hellos = { ((try? String(contentsOfFile: "\(dir)/requests.log", encoding: .utf8)) ?? "")
            .components(separatedBy: "/api/app/hello").count }
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        back()
        let before = hellos()
        let t0 = Date()
        openHub()
        XCTAssertTrue(hubShown(3), "the page at once, where it was left")
        print("HUBE2E back into the hub: \(Int(Date().timeIntervalSince(t0) * 1000)) ms")
        XCTAssertEqual(hellos(), before, "no hello: the window was there")
        let loading = NSPredicate(format: "label CONTAINS %@ OR label CONTAINS %@", "Loading the hub", "Connecting")
        XCTAssertFalse(app.descendants(matching: .any).matching(loading).firstMatch.exists, "no loading screen")
        shot("back-into-hub")
        back()
    }

    /// A simulated push (simctl) never runs the notification extension — Apple's simulator does that only for a real
    /// APNs push — so the banner keeps its neutral "New in the hub" (the loc-key of §3.7), as on a phone whose extension
    /// ran out of time. A tap on it must still open the hub at the question: the app opens the push itself.
    func test4PushShownInTheHubsWords() throws {
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        XCUIDevice.shared.press(.home)   // the home screen: the banner drops from the top while it is there
        XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        try "".write(toFile: "\(dir)/push-now", atomically: true, encoding: .utf8)   // the orchestrator sends it now
        let banner = springboard.descendants(matching: .any)
            .matching(NSPredicate(format: "label CONTAINS %@", "New in the hub")).firstMatch
        XCTAssertTrue(banner.waitForExistence(timeout: 30), "the neutral banner")
        banner.tap()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the tap brought the app up")
        let t0 = Date()
        var url = ""
        while Date().timeIntervalSince(t0) < 30 {
            url = windowURL(2)
            if url.hasSuffix("#/s/maps/q12") { break }
        }
        XCTAssertTrue(url.hasSuffix("#/s/maps/q12"), "the tap opened the question: \(url)")
    }

    /// A push while the app is open, on its list of hubs: the banner shows all the same (the app's own delegate of
    /// notifications answers iOS, not one a framework put in its place) and a tap on it opens the question.
    func test4bPushWhileTheAppIsOpen() throws {
        launch()
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        try "".write(toFile: "\(dir)/push-now", atomically: true, encoding: .utf8)
        let banner = springboard.descendants(matching: .any)
            .matching(NSPredicate(format: "label CONTAINS %@", "New in the hub")).firstMatch
        XCTAssertTrue(banner.waitForExistence(timeout: 30), "the banner over the open app")
        banner.tap()
        let t0 = Date()
        var url = ""
        while Date().timeIntervalSince(t0) < 30 {
            url = windowURL(2)
            if url.hasSuffix("#/s/maps/q13") { break }
        }
        XCTAssertTrue(url.hasSuffix("#/s/maps/q13"), "the tap opened the question: \(url)")
        back()
    }

    /// A push after the app went to the background with the hub open (its proxy closed its listeners there and opens
    /// them again on the way back): the tap brings the app up at the question, and the page answers on the same
    /// origin — the hub's own content shows, not a page that could not connect.
    func test4cPushAfterTheBackground() throws {
        launch()
        openHub()
        let first = windowURL(30)
        XCTAssertTrue(first.hasPrefix("http://127.0.0.1:"), "the window on the proxy")
        Thread.sleep(forTimeInterval: 5)   // the page and its stream up (the stand logs what it asked)
        XCUIDevice.shared.press(.home)
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
        Thread.sleep(forTimeInterval: 5)
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        try "".write(toFile: "\(dir)/push-now", atomically: true, encoding: .utf8)
        let banner = springboard.descendants(matching: .any)
            .matching(NSPredicate(format: "label CONTAINS %@", "New in the hub")).firstMatch
        XCTAssertTrue(banner.waitForExistence(timeout: 30), "the banner")
        banner.tap()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the tap brought the app up")
        let t0 = Date()
        var url = ""
        while Date().timeIntervalSince(t0) < 30 {
            url = windowURL(2)
            if url.hasSuffix("#/s/maps/q14") { break }
        }
        XCTAssertTrue(url.hasSuffix("#/s/maps/q14"), "the tap opened the question: \(url)")
        let origin = { (u: String) in URL(string: u).map { "\($0.host ?? ""):\($0.port ?? 0)" } ?? u }
        XCTAssertEqual(origin(url), origin(first), "the same origin: the proxy took its ports back")
        Thread.sleep(forTimeInterval: 8)   // the page asks the hub again (its stream): the orchestrator reads the stand's log
        back()
    }

    /// Back from the background after iOS took the proxy's listeners and no suspend() ran on the way out (the app's
    /// HUB_E2E_TAKE_LISTENERS): the window comes up again on its own ports and what the page asks reaches the hub
    /// (the orchestrator counts the stand's log from the "front-now" mark on).
    func test4dListenersTakenInTheBackground() throws {
        app.launchEnvironment["HUB_E2E_TAKE_LISTENERS"] = "1"
        defer { app.launchEnvironment["HUB_E2E_TAKE_LISTENERS"] = nil }
        launch()
        openHub()
        let first = windowURL(30)
        XCTAssertTrue(first.hasPrefix("http://127.0.0.1:"), "the window on the proxy")
        Thread.sleep(forTimeInterval: 5)
        XCUIDevice.shared.press(.home)
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
        Thread.sleep(forTimeInterval: 5)
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        try "".write(toFile: "\(dir)/front-now", atomically: true, encoding: .utf8)
        app.activate()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        let origin = { (u: String) in URL(string: u).map { "\($0.host ?? ""):\($0.port ?? 0)" } ?? u }
        XCTAssertEqual(origin(windowURL(10)), origin(first), "the same origin: the listeners taken again")
        Thread.sleep(forTimeInterval: 10)   // the page's stream tries again (visibilitychange): the stand logs it
        back()
    }

    /// The audit (08.12): back from the background with the page's port held by another listener (HUB_E2E_STEAL_PORTS
    /// takes it in the app's own process, as another app would). The window kept its old origin and the launch
    /// secret's cookie, and its page asked that port again. Now the page stops at once and the hub opens anew — a new
    /// port, a new secret; the stolen port gets nothing (the orchestrator reads the log for it).
    func test4eAPortTakenMeanwhileOpensTheHubAnew() throws {
        app.launchEnvironment["HUB_E2E_STEAL_PORTS"] = "1"
        app.launchEnvironment["HUB_E2E_ASKS_OFTEN"] = "1"
        defer { ["HUB_E2E_STEAL_PORTS", "HUB_E2E_ASKS_OFTEN"].forEach { app.launchEnvironment[$0] = nil } }
        launch()
        openHub()
        let first = windowURL(30)
        XCTAssertTrue(first.hasPrefix("http://127.0.0.1:"), "the window on the proxy")
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        XCUIDevice.shared.press(.home)
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
        Thread.sleep(forTimeInterval: 3)
        app.activate()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        let port = { (u: String) in URL(string: u)?.port ?? 0 }
        let t0 = Date()
        var now = ""
        while Date().timeIntervalSince(t0) < 60 {
            now = windowURL(2)
            if now.hasPrefix("http://127.0.0.1:"), port(now) != port(first) { break }
            Thread.sleep(forTimeInterval: 0.5)
        }
        XCTAssertNotEqual(port(now), port(first), "the hub opened anew on another port (\(first) -> \(now))")
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "its page drawn again")
        Thread.sleep(forTimeInterval: 5)   // anything of the old page would have reached the stolen port by now
        back()
    }

    /// The page is quiet while the app is away (PageHush). It did not get its voice back (HUB_E2E_HUSH_STAYS): the hub opens
    /// all the same, in a window made anew — the orchestrator counts what its page asks from the "front-now" mark on.
    func test4qAPageLeftQuietOpensAnew() throws {
        app.launchEnvironment["HUB_E2E_HUSH_STAYS"] = "1"
        defer { app.launchEnvironment["HUB_E2E_HUSH_STAYS"] = nil }
        try awayAndBack([4], then: 20)
    }

    /// Away and back in a hurry, many times — before the page went quiet, just as it does, after its ports closed: it
    /// asks its hub at the end as it did before.
    func test4rAwayAndBackInAHurry() throws {
        try awayAndBack([0, 0.5, 1, 1.3, 1.5, 1.7, 2, 0, 0, 3], then: 8)
    }

    private func awayAndBack(_ away: [TimeInterval], then wait: TimeInterval) throws {
        app.launchEnvironment["HUB_E2E_ASKS_OFTEN"] = "1"
        defer { app.launchEnvironment["HUB_E2E_ASKS_OFTEN"] = nil }
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        for t in away {
            XCUIDevice.shared.press(.home)
            XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
            Thread.sleep(forTimeInterval: t)
            app.activate()
            XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        }
        Thread.sleep(forTimeInterval: wait)
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        try "".write(toFile: "\(dir)/front-now", atomically: true, encoding: .utf8)
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 30), "the page on the screen")
        Thread.sleep(forTimeInterval: 5)
        back()
    }

    /// The owner (08.12): back on the phone after a while, the page showed an old state as the live one — its stream's
    /// connection was gone without a word. In front: a stream silent past its limit (HUB_E2E_STREAM_SILENCE 20 s here,
    /// above the hub's 15 s ping: a live stream is never cut; 45 s in the app) is ended and the page asks a new one. The stand silences the open stream (silent-streams); the
    /// orchestrator counts the page's streams at the marks.
    func test4fASilentStreamIsEndedInFront() throws {
        app.launchEnvironment["HUB_E2E_STREAM_SILENCE"] = "20"
        defer { app.launchEnvironment["HUB_E2E_STREAM_SILENCE"] = nil }
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        Thread.sleep(forTimeInterval: 3)
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        try "\(Date().timeIntervalSince1970)".write(toFile: "\(dir)/silent-streams", atomically: false, encoding: .utf8)
        try "".write(toFile: "\(dir)/stale-front", atomically: true, encoding: .utf8)
        Thread.sleep(forTimeInterval: 32)   // the limit, the page's first pause, a new stream
        try "".write(toFile: "\(dir)/stale-front-end", atomically: true, encoding: .utf8)
        back()
    }

    /// The same after the background, with the app's own limit: the stream ends when the app leaves the front, and the
    /// page asks a new one as soon as it is back — not 45 s later.
    func test4gTheStreamIsNewAfterTheBackground() throws {
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        Thread.sleep(forTimeInterval: 3)
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        try "\(Date().timeIntervalSince1970)".write(toFile: "\(dir)/silent-streams", atomically: false, encoding: .utf8)
        // counted before the home screen: the simulator runs the page in the background too, so its new stream may come
        // before the app is back (a phone asks it on the way back)
        try "".write(toFile: "\(dir)/stale-back", atomically: true, encoding: .utf8)
        Thread.sleep(forTimeInterval: 1)
        XCUIDevice.shared.press(.home)
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
        Thread.sleep(forTimeInterval: 5)
        app.activate()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        Thread.sleep(forTimeInterval: 12)   // well under the 45 s limit: only the stream ended on the way out comes back
        try "".write(toFile: "\(dir)/stale-back-end", atomically: true, encoding: .utf8)
        back()
    }

    /// The page's process taken while the app is in the background (iOS does it to an app it keeps suspended; a tester:
    /// "after a while in the background the app opens on a screen where nothing is pressed, only quitting it helps"). The
    /// app (HUB_E2E_KILL_PAGE) ends the hub window's web content process two seconds after it went to the background —
    /// when the proxy's listeners are closed, so the page's own reload is refused — and the orchestrator counts what the
    /// page asks the hub after it: the page must come again by itself, in front.
    func test4hThePageProcessTakenInTheBackground() throws {
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        app.launchEnvironment["HUB_E2E_KILL_PAGE"] = dir
        defer { app.launchEnvironment["HUB_E2E_KILL_PAGE"] = nil }
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        Thread.sleep(forTimeInterval: 3)
        XCUIDevice.shared.press(.home)
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
        // the app lets its listeners go on the way out, ends the page's process and leaves a mark when it is done
        let t0 = Date()
        while !FileManager.default.fileExists(atPath: "\(dir)/web-killed"), Date().timeIntervalSince(t0) < 30 {
            Thread.sleep(forTimeInterval: 0.25)
        }
        XCTAssertTrue(FileManager.default.fileExists(atPath: "\(dir)/web-killed"), "the page's process ended")
        Thread.sleep(forTimeInterval: 2)
        app.activate()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        Thread.sleep(forTimeInterval: 10)   // the page asks the hub again; the orchestrator counts it in the stand's log
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 30), "the page drawn again")
        back()
    }

    /// A tester (11.12, a hub of 1.16.0): after a long while in the background the app showed the list's skeleton for
    /// good. The hub keeps its connections open between requests (the stand's keep-alive, set by the orchestrator); in
    /// the background the network forgot them without a word (the stand's `frozen` mark: a request on one is never
    /// answered) and iOS took the page's process (HUB_E2E_KILL_PAGE). Back in front, the page's reload must come on
    /// connections of now — none of before the background may carry a request (the orchestrator counts the frozen ones).
    func test4iConnectionsOfBeforeTheBackgroundGo() throws {
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        try? FileManager.default.removeItem(atPath: "\(dir)/web-killed")
        app.launchEnvironment["HUB_E2E_KILL_PAGE"] = dir
        defer { app.launchEnvironment["HUB_E2E_KILL_PAGE"] = nil }
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        Thread.sleep(forTimeInterval: 3)
        XCUIDevice.shared.press(.home)
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
        let t0 = Date()
        while !FileManager.default.fileExists(atPath: "\(dir)/web-killed"), Date().timeIntervalSince(t0) < 30 {
            Thread.sleep(forTimeInterval: 0.25)
        }
        XCTAssertTrue(FileManager.default.fileExists(atPath: "\(dir)/web-killed"), "the page's process ended")
        // the network forgets what is open — only once the app is in the background for sure (its proxy suspended before
        // the page's process ended): the home screen shows before the app hears it left, and a request of the living page
        // in that gap is a foreground one
        try "".write(toFile: "\(dir)/frozen", atomically: true, encoding: .utf8)
        Thread.sleep(forTimeInterval: 2)
        app.activate()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        let back0 = Date()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 30), "the page drawn again, live")
        print("HUBE2E back after the background, the page anew: \(Int(Date().timeIntervalSince(back0) * 1000)) ms")
        shot("back-after-background")
        back()
    }

    /// The same window's reload whose state does not come (the hub's stream held for a minute — anything stuck on the
    /// way): the window says so with "Try again" within its 45 s, not a skeleton for good; pressed once the stream flows,
    /// the page comes. A page that keeps nothing (HUB_E2E_NOTHING_KEPT): the hub as last seen would be a state of its own.
    func test4jAReloadWithNoStateSaysSo() throws {
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        try? FileManager.default.removeItem(atPath: "\(dir)/web-killed")
        app.launchEnvironment["HUB_E2E_KILL_PAGE"] = dir
        app.launchEnvironment["HUB_E2E_NOTHING_KEPT"] = "1"
        defer {
            app.launchEnvironment["HUB_E2E_KILL_PAGE"] = nil
            app.launchEnvironment["HUB_E2E_NOTHING_KEPT"] = nil
            try? FileManager.default.removeItem(atPath: "\(dir)/slow-stream")
        }
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        Thread.sleep(forTimeInterval: 3)
        XCUIDevice.shared.press(.home)
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
        try "60".write(toFile: "\(dir)/slow-stream", atomically: true, encoding: .utf8)
        let t0 = Date()
        while !FileManager.default.fileExists(atPath: "\(dir)/web-killed"), Date().timeIntervalSince(t0) < 30 {
            Thread.sleep(forTimeInterval: 0.25)
        }
        XCTAssertTrue(FileManager.default.fileExists(atPath: "\(dir)/web-killed"), "the page's process ended")
        Thread.sleep(forTimeInterval: 2)
        app.activate()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        let retry = app.buttons["Try again"]
        XCTAssertTrue(retry.waitForExistence(timeout: 70), "no state in 45 s: the window says so")
        XCTAssertTrue(text("did not come in 45 seconds", 2), "why: the sessions did not come")
        shot("reload-no-state")
        try? FileManager.default.removeItem(atPath: "\(dir)/slow-stream")
        retry.tap()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "Try again brought the page")
        back()
    }

    /// The page brought back under the loading screen whose document the hub does not answer (its page server hangs, the
    /// channel open and silent): the window says so with "Try again" in 45 s, not a loading screen for good.
    func test4kAPageBroughtBackWithNoDocumentSaysSo() throws {
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        try? FileManager.default.removeItem(atPath: "\(dir)/web-killed")
        app.launchEnvironment["HUB_E2E_KILL_PAGE"] = dir
        app.launchEnvironment["HUB_E2E_NOTHING_KEPT"] = "1"
        defer {
            app.launchEnvironment["HUB_E2E_KILL_PAGE"] = nil
            app.launchEnvironment["HUB_E2E_NOTHING_KEPT"] = nil
            try? FileManager.default.removeItem(atPath: "\(dir)/hold-page")
        }
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        Thread.sleep(forTimeInterval: 3)
        XCUIDevice.shared.press(.home)
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
        try "".write(toFile: "\(dir)/hold-page", atomically: true, encoding: .utf8)
        let t0 = Date()
        while !FileManager.default.fileExists(atPath: "\(dir)/web-killed"), Date().timeIntervalSince(t0) < 30 {
            Thread.sleep(forTimeInterval: 0.25)
        }
        XCTAssertTrue(FileManager.default.fileExists(atPath: "\(dir)/web-killed"), "the page's process ended")
        Thread.sleep(forTimeInterval: 2)
        app.activate()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        let retry = app.buttons["Try again"]
        XCTAssertTrue(retry.waitForExistence(timeout: 70), "no document in 45 s: the window says so")
        shot("back-no-document")
        try? FileManager.default.removeItem(atPath: "\(dir)/hold-page")
        retry.tap()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "Try again brought the page")
        back()
    }

    /// The page reloads itself just as the person leaves the app (HUB_E2E_RELOAD_LEAVING): its document came, its files are
    /// still on their way (the stand's hold-files) when the proxy's listeners close. Back in front it was a black window
    /// for good; it must be loaded again by itself.
    func test4nAPageCaughtReloadingComesAgain() throws {
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"]), held = "\(dir)/held-files"
        app.launchEnvironment["HUB_E2E_RELOAD_LEAVING"] = "1"
        defer {
            app.launchEnvironment["HUB_E2E_RELOAD_LEAVING"] = nil
            try? FileManager.default.removeItem(atPath: "\(dir)/hold-files")
        }
        launch()
        openHub()
        try? FileManager.default.removeItem(atPath: held)
        // on a slow machine the listeners close before the new document asked for its files: not the case yet, once more
        for _ in 0..<4 where !FileManager.default.fileExists(atPath: held) {
            XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
            Thread.sleep(forTimeInterval: 3)
            try "".write(toFile: "\(dir)/hold-files", atomically: true, encoding: .utf8)
            XCUIDevice.shared.press(.home)
            let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
            XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
            Thread.sleep(forTimeInterval: 5)   // the listeners are closed 1.5 s after the app left
            try? FileManager.default.removeItem(atPath: "\(dir)/hold-files")
            app.activate()
            XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        }
        XCTAssertTrue(FileManager.default.fileExists(atPath: held), "the page's files were on their way as the app left")
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 30), "the page came again by itself")
        shot("caught-reloading")
        back()
    }

    /// One of the page's scripts is lost on the way (the stand's cut-script): the page's modules run only all together, so
    /// its load ended with a bare outline that nothing drew over. It is loaded once more by itself. Nothing is kept of its
    /// files: a kept copy would stand in for the lost one.
    func test4pAScriptLostOnTheWay() throws {
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        app.launchEnvironment["HUB_E2E_RELOAD_LEAVING"] = "bare"
        defer {
            app.launchEnvironment["HUB_E2E_RELOAD_LEAVING"] = nil
            try? FileManager.default.removeItem(atPath: "\(dir)/cut-script")
        }
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        Thread.sleep(forTimeInterval: 3)
        try "".write(toFile: "\(dir)/cut-script", atomically: true, encoding: .utf8)
        XCUIDevice.shared.press(.home)
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
        app.activate()   // back at once: the listeners stay open, only the script is missing
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        for _ in 0..<60 where FileManager.default.fileExists(atPath: "\(dir)/cut-script") { Thread.sleep(forTimeInterval: 0.25) }
        XCTAssertFalse(FileManager.default.fileExists(atPath: "\(dir)/cut-script"), "a script was lost and the page asked again")
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 30), "the page came again by itself")
        back()
    }

    /// iOS takes the process of the shell itself, the list of hubs: before its first page came (the app left right after its
    /// start), then with the list there. Of a page that never came Capacitor's reload() reloads nothing: a black screen
    /// until the app was closed.
    func test4oTheShellsProcessTaken() throws {
        defer { app.launchEnvironment["HUB_E2E_KILL_SHELL"] = nil }
        app.launchEnvironment["HUB_E2E_KILL_SHELL"] = "start"
        launch()   // the list, or the paired hub's window that the shell opens by itself
        app.launchEnvironment["HUB_E2E_KILL_SHELL"] = "leaving"
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        back()
        XCTAssertTrue(hubRow.waitForExistence(timeout: 15), "the list of hubs")
        XCUIDevice.shared.press(.home)
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
        Thread.sleep(forTimeInterval: 5)
        app.activate()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        let probe = app.descendants(matching: .any)["hub-url"]
        let t0 = Date()
        while Date().timeIntervalSince(t0) < 30, !probe.exists, !hubRow.exists { Thread.sleep(forTimeInterval: 0.25) }
        XCTAssertTrue(probe.exists || hubRow.exists, "the list, or the hub it opened, came again by itself")
        shot("shell-taken")
    }

    /// The app killed in the background (spec d3626933 §1: a cold start at the hub's root — the chat and the reading
    /// place gone, the draft kept where it was not seen): the app's own store of the page's data brings back the chat
    /// that was open, the place in it and so the draft in its field.
    func test4lKilledInTheBackgroundComesBack() throws {
        launch()
        openHub()
        let all = app.buttons["All sessions"]
        XCTAssertTrue(all.waitForExistence(timeout: 90), "the hub's page")
        all.tap()
        // the first screen may be what the app's keeper of the stream kept from an earlier run (spec d3626933 §2.2),
        // with no session long yet: its row comes with the hub's live snapshot
        var row: XCUIElement?
        for _ in 0..<60 where row == nil {
            row = app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", " long "))
                .allElementsBoundByIndex.first { $0.isHittable }
            if row == nil { Thread.sleep(forTimeInterval: 0.5) }
        }
        try XCTUnwrap(row, "the session long in the list").tap()
        XCTAssertTrue(waitAddress("#/s/long", 15), "the chat opened")
        Thread.sleep(forTimeInterval: 3)
        for _ in 0..<4 { app.swipeDown(velocity: .fast); Thread.sleep(forTimeInterval: 0.5) }   // read higher up
        Thread.sleep(forTimeInterval: 1.5)
        let before = readTexts()
        let field = app.textFields.matching(NSPredicate(format: "label BEGINSWITH %@", "Message to")).firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 10), "the field")
        field.tap()
        field.typeText("half a phrase about the pier")
        shot("killed-before")
        Thread.sleep(forTimeInterval: 3)   // the page's writes: the place, the draft, the feeds
        XCUIDevice.shared.press(.home)
        Thread.sleep(forTimeInterval: 1)
        app.terminate()
        Thread.sleep(forTimeInterval: 2)
        launch()   // its only hub opens by itself — at its root
        let back = waitAddress("#/s/long", 60)
        Thread.sleep(forTimeInterval: 4)
        let after = readTexts()
        let value = field.exists ? String(describing: field.value ?? "") : ""
        shot("killed-back")
        print("HUBE2E killed and back: url=\(address()) field=\(value) before=\(before.prefix(3)) after=\(after.prefix(3))")
        XCTAssertTrue(back, "the chat that was open")
        XCTAssertTrue(value.contains("half a phrase about the pier"), "the draft in its field")
        XCTAssertGreaterThanOrEqual(Set(before).intersection(after).count, max(1, before.count / 2), "the place it was read at")
        self.back()
    }

    /// "Send" with no way to the hub, then the app killed (spec d3626933 §2.6: before, the words came back to the field and
    /// nothing went by itself): the app keeps them on the phone, the page says they go once the hub answers, and the app
    /// started again sends them itself (the stand's drop-sends mark cuts the sends while it is there).
    func test4mSentWithNoHubGoesOnceTheHubAnswers() throws {
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        let log = "\(dir)/requests.log"
        let sends = { ((try? String(contentsOfFile: log, encoding: .utf8)) ?? "").split(separator: "\n").filter { $0.contains("POST /api/send ") } }
        launch()
        openHub()
        let all = app.buttons["All sessions"]
        XCTAssertTrue(all.waitForExistence(timeout: 90), "the hub's page")
        all.tap()
        // the first screen may be what the app's keeper of the stream kept from an earlier run (spec d3626933 §2.2),
        // with no session long yet: its row comes with the hub's live snapshot
        var row: XCUIElement?
        for _ in 0..<60 where row == nil {
            row = app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", " long "))
                .allElementsBoundByIndex.first { $0.isHittable }
            if row == nil { Thread.sleep(forTimeInterval: 0.5) }
        }
        try XCTUnwrap(row, "the session long in the list").tap()
        XCTAssertTrue(waitAddress("#/s/long", 15), "the chat opened")
        let field = app.textFields.matching(NSPredicate(format: "label BEGINSWITH %@", "Message to")).firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 10), "the field")
        field.tap()
        field.typeText("words with no hub")
        FileManager.default.createFile(atPath: "\(dir)/drop-sends", contents: Data())   // no way to the hub for the words
        defer { try? FileManager.default.removeItem(atPath: "\(dir)/drop-sends") }
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Send")).firstMatch.tap()
        // (the caption under the field is a wide screen's, the bubble is hidden from accessibility: read what they mean)
        let t1 = Date()
        while !sends().contains(where: { $0.contains(" dropped") }), Date().timeIntervalSince(t1) < 30 { Thread.sleep(forTimeInterval: 0.25) }
        XCTAssertTrue(sends().contains { $0.contains(" dropped") }, "the send was cut on its way")
        Thread.sleep(forTimeInterval: 2)
        XCTAssertFalse(String(describing: field.value ?? "").contains("words with no hub"), "the words are kept, not back in the field")
        shot("kept-sent")
        XCUIDevice.shared.press(.home)
        Thread.sleep(forTimeInterval: 1)
        app.terminate()
        try? FileManager.default.removeItem(atPath: "\(dir)/drop-sends")   // the hub is back
        Thread.sleep(forTimeInterval: 2)
        launch()   // its only hub opens by itself: the app sends what it kept
        let t0 = Date()
        while !sends().contains(where: { $0.hasPrefix("2") }), Date().timeIntervalSince(t0) < 60 { Thread.sleep(forTimeInterval: 0.5) }
        print("HUBE2E kept send: \(sends())")
        XCTAssertTrue(sends().contains { $0.hasPrefix("2") }, "the kept words went once the hub answered")
        back()
    }

    func waitAddress(_ suffix: String, _ seconds: TimeInterval) -> Bool {
        let t0 = Date()
        while !address().hasSuffix(suffix), Date().timeIntervalSince(t0) < seconds { Thread.sleep(forTimeInterval: 0.25) }
        return address().hasSuffix(suffix)
    }

    /// The feed's words on the screen now (a long one's paragraphs): where the reader is.
    func readTexts() -> [String] {
        app.staticTexts.allElementsBoundByIndex.prefix(120).filter { $0.label.count > 40 && $0.isHittable }.map(\.label)
    }

    /// Files over the page (the owner, 08.12: from Files there was no way back): the session folder's link opens a sheet
    /// titled "Files" with a close button; closing it shows the same session, the page not loaded again (no loading
    /// screen comes back). Shot for the design pass (HUB_E2E_THEME).
    func test48FilesSheet() throws {
        let theme = env["HUB_E2E_THEME"] ?? "light"
        app.launchEnvironment["HUB_E2E_FILES_LINK"] = "1"
        defer { app.launchEnvironment["HUB_E2E_FILES_LINK"] = nil }
        launch()
        openHub()
        let all = app.buttons["All sessions"]
        XCTAssertTrue(all.waitForExistence(timeout: 90), "the hub's page")
        all.tap()
        // the row's label carries its avatar ("🤖 maps-01"); the session's own feed is not a hit (opened first: the hub's)
        let session = app.buttons.matching(NSPredicate(format: "label ENDSWITH %@", " maps-01")).firstMatch
        // the stand's page may draw its setup banner (Claude Code on the Mac) a moment later, moving the button under
        // the tap: once more if the list did not come
        if !session.waitForExistence(timeout: 10), all.exists { all.tap() }
        XCTAssertTrue(session.waitForExistence(timeout: 30), "the list")
        session.tap()
        // the session's folder over its message box is a link into Files; the app's debug build puts one more on top
        // (HUB_E2E_FILES_LINK, the same kind: target=_blank to Files' origin) that a tap surely reaches
        let folder = app.links.matching(NSPredicate(format: "label == %@", "maps-01")).firstMatch
        XCTAssertTrue(folder.waitForExistence(timeout: 30), "the session's folder, a link into Files")
        let link = app.links["Open Files (e2e)"]
        XCTAssertTrue(link.waitForExistence(timeout: 10), "a link into Files")
        link.tap()
        let bar = app.navigationBars["Files"]
        XCTAssertTrue(bar.waitForExistence(timeout: 20), "Files in a sheet over the page")
        Thread.sleep(forTimeInterval: 2)
        shot("files-\(theme)-2-sheet")
        app.buttons["files-close"].tap()
        let t0 = Date()
        while bar.exists, Date().timeIntervalSince(t0) < 10 { Thread.sleep(forTimeInterval: 0.25) }
        XCTAssertFalse(bar.exists, "the sheet closed")
        XCTAssertTrue(folder.waitForExistence(timeout: 5), "the same session underneath")
        XCTAssertFalse(text("Getting the hub's sessions", 1), "the page as it was, not loaded again")
        shot("files-\(theme)-3-back")
        back()
    }

    /// A download from Files' sheet: the system's share sheet comes over Files (the window is already showing the sheet,
    /// so it is presented from the sheet), and closing it leaves no file of the app behind (ios_sim.py looks).
    func test48cFilesDownload() throws {
        app.launchEnvironment["HUB_E2E_FILES_LINK"] = "1"
        app.launchEnvironment["HUB_E2E_FILES_DOWNLOAD"] = try XCTUnwrap(env["HUB_E2E_FILES_DOWNLOAD"])
        defer {
            app.launchEnvironment["HUB_E2E_FILES_LINK"] = nil
            app.launchEnvironment["HUB_E2E_FILES_DOWNLOAD"] = nil
        }
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 90), "the hub's page")
        let link = app.links["Open Files (e2e)"]
        XCTAssertTrue(link.waitForExistence(timeout: 30), "a link into Files")
        link.tap()
        let bar = app.navigationBars["Files"]
        XCTAssertTrue(bar.waitForExistence(timeout: 20), "Files in a sheet over the page")
        let download = app.links["Download (e2e)"]
        XCTAssertTrue(download.waitForExistence(timeout: 30), "a download link on Files' page")
        download.tap()
        // the system's share sheet: its list's own identifier, nothing of Files' page
        let sheet = app.descendants(matching: .any)["ActivityListView"]
        XCTAssertTrue(sheet.waitForExistence(timeout: 30), "the share sheet over Files")
        shot("files-download-share")
        // the sheet has no Close of its own on every system (a floating card): a tap above it, on Files' empty list
        let close = sheet.buttons.matching(NSPredicate(format: "label == %@ OR label == %@", "Close", "Cancel")).firstMatch
        if close.waitForExistence(timeout: 3) { close.tap() } else {
            app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.36)).tap()
        }
        let t0 = Date()
        while sheet.exists, Date().timeIntervalSince(t0) < 10 { Thread.sleep(forTimeInterval: 0.25) }
        XCTAssertFalse(sheet.exists, "the share sheet closed")
        Thread.sleep(forTimeInterval: 1)   // its completion removes the file
        if bar.exists, app.buttons["files-close"].exists { app.buttons["files-close"].tap() }
        back()
    }

    /// The hub's page to the screen's edges (it asks for viewport-fit=cover in the app and keeps the safe area itself):
    /// the window's web view from the top of the screen to its bottom; its session and its list shot in the theme of
    /// the run (HUB_E2E_THEME) for the before/after of the design pass. HUB_E2E_EDGES=0 — an earlier page: inside
    /// the safe area.
    func test47EdgesShots() throws {
        let theme = env["HUB_E2E_THEME"] ?? "light"
        launch()
        openHub()
        let all = app.buttons["All sessions"]
        XCTAssertTrue(all.waitForExistence(timeout: 90), "the hub's page")
        Thread.sleep(forTimeInterval: 2)
        // the hub's window, not the shell's web view it lies in: the innermost with the page's "All sessions"
        let hubWeb = app.webViews.allElementsBoundByIndex.last { $0.buttons["All sessions"].exists }
        let web = try XCTUnwrap(hubWeb, "the hub's web view").frame, screen = app.frame
        if env["HUB_E2E_EDGES"] != "0" {
            XCTAssertEqual(web.minY, screen.minY, "the page from the screen's top")
            XCTAssertEqual(web.maxY, screen.maxY, "to its bottom")
        } else {
            XCTAssertGreaterThan(web.minY, screen.minY, "an earlier page: under the status bar")
        }
        shot("edges-\(theme)-1-session")
        all.tap()
        Thread.sleep(forTimeInterval: 2)
        shot("edges-\(theme)-2-list")
        back()
    }

    /// No bar or spinner while the hub is on its way, and no empty window: the window is the list's skeleton from its first
    /// frame (the page's plates, shell/skeleton.json) until the page has drawn its own, whose skeleton stands until the
    /// hub's first state; a long wait gets the hub's name and its step over the plates (the shots), read by VoiceOver as the
    /// plates' one label. Only a failure has a screen, with no plates: the
    /// hub out of reach with "Try again" that opens it once it answers again. The steps are shot for the design pass
    /// (HUB_E2E_THEME names the shots).
    func test46LoadingScreen() throws {
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        let theme = env["HUB_E2E_THEME"] ?? "light"
        func mark(_ m: String) throws { try "".write(toFile: "\(dir)/\(m)", atomically: true, encoding: .utf8) }
        func unmark(_ m: String) { try? FileManager.default.removeItem(atPath: "\(dir)/\(m)") }
        let steps = NSPredicate(format: "label CONTAINS %@ OR label CONTAINS %@ OR label CONTAINS %@",
                                "Connecting", "Loading the hub", "Getting the hub's sessions")
        // the words that come over the plates after a few seconds are not read as their own: the plates carry one label
        func noSteps(_ what: String) {
            XCTAssertFalse(app.staticTexts.matching(steps).firstMatch.exists, what)
            XCTAssertFalse(app.progressIndicators.firstMatch.exists, "\(what): no bar, no spinner")
        }
        // the window as before anything was kept: its hello first; left, it ends (opened again: anew)
        app.launchEnvironment["HUB_E2E_NOTHING_KEPT"] = "1"
        launch()
        openHub()
        let plates = app.otherElements["hub-skeleton"]   // the window's own skeleton (a debug build names it)
        XCTAssertTrue(plates.waitForExistence(timeout: 5), "the skeleton at once, not an empty window")
        XCTAssertTrue(plates.label.contains("Loading the hub"), "one label for VoiceOver, the hub and that it loads: \(plates.label)")
        Thread.sleep(forTimeInterval: 2)
        noSteps("the hello on its way")
        XCTAssertTrue(plates.exists, "the skeleton while the hello is on its way")
        shot("loading-\(theme)-1-connecting")
        // the page's stream held a while (a big hub's first state, megabytes through the channel): its files come and
        // its skeleton stands, no screen over it, then the list comes
        try "10".write(toFile: "\(dir)/slow-stream", atomically: true, encoding: .utf8)
        try mark("release")
        Thread.sleep(forTimeInterval: 3)
        noSteps("the page on its way")
        shot("loading-\(theme)-2-loading")
        Thread.sleep(forTimeInterval: 3)
        noSteps("the hub's state on its way")
        shot("loading-\(theme)-3-state")
        unmark("slow-stream")
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 90), "the page")
        XCTAssertFalse(plates.exists, "the window's skeleton gone under the page's")
        back()
        unmark("release")
        try mark("down")
        openHub()
        let retry = app.buttons["Try again"]
        XCTAssertTrue(retry.waitForExistence(timeout: 30), "out of reach: Try again")
        XCTAssertTrue(app.buttons["Back to hubs"].exists)
        XCTAssertFalse(plates.exists, "the failure's words on the bare ground, no plates under them")
        shot("loading-\(theme)-4-failed")
        unmark("down")
        try mark("up")
        retry.tap()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "Try again brought the page")
        XCTAssertFalse(retry.exists, "the screen gone")
        back()
        unmark("up")
    }

    /// The owner (16.12): with two hubs, one that took the connection and never answered held its window — no way to
    /// the other hub or to adding one until the hello's (30 s) or the state's (45 s) time limit. The stand holds every
    /// connection silent (no mark): "Back to hubs" comes with the long wait's words, then the hello's limit says the hub
    /// does not answer, with "Try again" — also for a hub whose page the phone keeps (it waited for the state's limit).
    func test46cASilentHub() throws {
        for kept in [false, true] {
            if kept { app.launchEnvironment.removeValue(forKey: "HUB_E2E_NOTHING_KEPT") }
            else { app.launchEnvironment["HUB_E2E_NOTHING_KEPT"] = "1" }
            launch()
            openHub()
            let away = app.buttons["Back to hubs"]
            XCTAssertTrue(away.waitForExistence(timeout: 8), "Back to hubs over the wait (kept: \(kept))")
            XCTAssertFalse(app.buttons["Try again"].exists, "still waiting: no Try again yet")
            shot("silent-\(kept ? "kept" : "new")-1-waiting")
            away.tap()
            XCTAssertTrue(text("Hubs", 5), "the list at once")
            shot("silent-\(kept ? "kept" : "new")-2-list")
            openHub()
            let retry = app.buttons["Try again"]
            XCTAssertTrue(retry.waitForExistence(timeout: 40), "does not answer, by the hello's limit (kept: \(kept))")
            XCTAssertTrue(text("does not answer", 1))
            shot("silent-\(kept ? "kept" : "new")-3-failed")
            app.buttons["Back to hubs"].tap()
            XCTAssertTrue(text("Hubs", 5), "the list again")
            app.terminate()
        }
    }

    /// The owner's recording (11.12): the hub's stream had opened, so the page's connection mark was on and the loading
    /// screen went — the first snapshot (the sessions) came many seconds later. The stand opens the stream at once and
    /// holds the first snapshot 10 s (`late-snapshot`): the screen stays while the stream is open and the list is not
    /// drawn (html[data-snap]), and goes with the list. Now no screen at all: the page's own skeleton stands while
    /// the snapshot is held, and the list replaces it.
    func test46bAStreamOpenSnapshotLate() throws {
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        func mark(_ m: String) throws { try "".write(toFile: "\(dir)/\(m)", atomically: true, encoding: .utf8) }
        defer {
            try? FileManager.default.removeItem(atPath: "\(dir)/late-snapshot")
            try? FileManager.default.removeItem(atPath: "\(dir)/up")
        }
        app.launchEnvironment["HUB_E2E_NOTHING_KEPT"] = "1"
        launch()
        try "10".write(toFile: "\(dir)/late-snapshot", atomically: true, encoding: .utf8)
        try mark("up")
        openHub()
        // the stream opened before the page's load event (the connection mark is on), the snapshot is held: no screen
        Thread.sleep(forTimeInterval: 4)
        XCTAssertFalse(text("Getting the hub's sessions", 1), "no screen over the page's skeleton")
        XCTAssertFalse(app.progressIndicators.firstMatch.exists, "no spinner")
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the list came after the snapshot")
        back()
    }

    /// The page measured in the window (perf.js, added by the stand): the person only opens the hub and waits.
    func test45Perf() {
        launch()
        openHub()
        XCTAssertTrue(text("perf done", 240), "the page's measurements ran")
    }

    /// The live chain (a real hub through the hub-connect server): its page shows its sessions (HUB_E2E_SESSION).
    func test8LivePage() {
        launch()
        openHub()
        XCTAssertTrue(windowURL(60).hasPrefix("http://127.0.0.1:"), "the window on the proxy")
        // a phone opens the hub's own session first: its list is one tap away
        let all = app.buttons["All sessions"]
        XCTAssertTrue(all.waitForExistence(timeout: 90), "the hub's page")
        let drawn = Date()
        shot("live-page")
        all.tap()
        // the hub's state comes by its stream after the page: how long (a big hub's first snapshot is megabytes)
        let got = text(env["HUB_E2E_SESSION"] ?? "maps-01", 120)
        print("HUBE2E state after \(Int(Date().timeIntervalSince(drawn) * 1000)) ms")
        XCTAssertTrue(got, "the hub's page with its sessions")
        shot("live-list")
        back()
    }

    /// The hub's page on the screen: its own feed ("All sessions") or its list ("Find a session") — a window kept alive
    /// comes back where the person left it.
    func hubShown(_ timeout: TimeInterval) -> Bool {
        let either = NSPredicate(format: "label == %@ OR label == %@", "All sessions", "Find a session")
        return app.buttons.matching(either).firstMatch.waitForExistence(timeout: timeout)
    }

    /// The live hub opened from the list three times (a debug build logs each open's timing, the orchestrator reads it;
    /// the second and third come back as the first was left, with no open of their own).
    func test9LiveOpenedThrice() {
        launch()
        for i in 0..<3 {
            let t0 = Date()
            openHub()
            XCTAssertTrue(hubShown(90), "the hub's page")
            print("HUBE2E open \(i + 1): \(Int(Date().timeIntervalSince(t0) * 1000)) ms to the hub's page")
            Thread.sleep(forTimeInterval: 3)
            back()
        }
    }

    /// The live hub, the app started anew three times (its only hub opens by itself): how long until its page shows
    /// the hub — its list's "All sessions" (the orchestrator's timing lines; the page as last seen counts, the stream on
    /// its way)
    func test10LiveColdStarts() {
        for i in 0..<3 {
            app.terminate()
            Thread.sleep(forTimeInterval: 2)
            let t0 = Date()
            app.launch()
            let shown = hubShown(90)
            print("HUBE2E cold start \(i + 1): \(Int(Date().timeIntervalSince(t0) * 1000)) ms to the hub's page")
            XCTAssertTrue(shown, "the hub's page")
            Thread.sleep(forTimeInterval: 8)   // the hub's state on the page and kept (the next start shows it)
        }
    }

    func test5NewerAppWanted() {
        launch()
        openHub()
        XCTAssertTrue(text("needs a newer app"), "the hub wants a newer app: the window says so")
        XCTAssertTrue(windowURL().hasPrefix("http://127.0.0.1:"), "and still opens")
    }

    /// A hub whose page has a password (11.12): its hello said 401 and the window said the connection broke, with no way
    /// in. Now the hub's own sign-in form is the window's page; left for the list (the person's "not now"), the hub opens
    /// into its form again. Shot for the design pass (HUB_E2E_THEME).
    func test5aSignInForm() {
        launch()
        openHub()
        XCTAssertTrue(app.secureTextFields.firstMatch.waitForExistence(timeout: 60), "the hub's sign-in form in the window")
        XCTAssertFalse(text("connection to the hub broke", 1), "not a broken connection")
        XCTAssertFalse(app.buttons["Try again"].exists, "no loading screen over the form")
        shot("signin-" + (env["HUB_E2E_THEME"] ?? "light"))
        back()
        openHub()
        XCTAssertTrue(app.secureTextFields.firstMatch.waitForExistence(timeout: 60), "the form again")
        back()
    }

    /// The form: a wrong password is said as on the page; the right one brings the hub's page (the orchestrator checks
    /// that hello was asked again, with the cookie).
    func test5bSignIn() {
        launch()
        openHub()
        // typed, then the form's own button (a Return in a password field waits on the system's password bar)
        func send(_ password: String) {
            let field = app.secureTextFields.firstMatch
            XCTAssertTrue(field.waitForExistence(timeout: 60), "the hub's sign-in form in the window")
            field.tap()
            _ = app.keyboards.firstMatch.waitForExistence(timeout: 10)   // (none with a hardware keyboard: typed all the same)
            field.typeText(password)
            app.buttons["Sign in"].firstMatch.tap()
        }
        send("not it")
        XCTAssertTrue(text("Wrong password"), "the wrong try said")
        send("correct horse 1")
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the hub's page after the sign-in")
        // the system's "save this password?" — not the test's business; it comes after the page, if at all
        for b in ["Not Now", "Never for This Website"] where app.buttons[b].waitForExistence(timeout: 5) {
            app.buttons[b].tap()
            break
        }
        // one back from the hub's page: the list, not the form or its wrong try
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.0, dy: 0.5))
            .press(forDuration: 0.05, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: 0.6, dy: 0.5)))
        XCTAssertTrue(text("Hubs", 10), "one back: the list")
    }

    // ---- back from an inner screen (a tester, 13.12: back from "Usage" brought a long white screen — the page loaded
    // anew instead of the screen before it). The stand's log tells a document load from the page's own requests.

    /// The page's document requests the stand answered so far (its requests.log: "200 GET /?… HTTP/1.1").
    func documents() -> Int {
        guard let dir = env["HUB_E2E_DIR"],
              let log = try? String(contentsOfFile: "\(dir)/requests.log", encoding: .utf8) else { return -1 }
        let doc = try! NSRegularExpression(pattern: #"^[23]\d\d GET /(\?\S*)? HTTP"#, options: .anchorsMatchLines)
        return doc.numberOfMatches(in: log, range: NSRange(log.startIndex..., in: log))
    }

    /// The window's address now (the debug build's probe), empty when there is no window.
    func address() -> String {
        let probe = app.descendants(matching: .any)["hub-url"]
        return probe.exists ? probe.label : ""
    }

    /// The list of sessions, then ☰ "Sections" and its "Usage": the window's address on the view.
    func openUsage() {
        let all = app.buttons["All sessions"]
        if all.waitForExistence(timeout: 5) { all.tap() }
        let menu = app.buttons["Sections"]
        XCTAssertTrue(menu.waitForExistence(timeout: 30), "☰ over the list")
        menu.tap()
        let items = app.buttons.matching(NSPredicate(format: "label == %@", "Usage"))
        XCTAssertTrue(items.firstMatch.waitForExistence(timeout: 10), "Usage in the menu")
        (items.allElementsBoundByIndex.first { $0.isHittable } ?? items.firstMatch).tap()
        let t0 = Date()
        while !address().hasSuffix("#/x/usage"), Date().timeIntervalSince(t0) < 10 { Thread.sleep(forTimeInterval: 0.2) }
        XCTAssertTrue(address().hasSuffix("#/x/usage"), "Usage open: \(address())")
        Thread.sleep(forTimeInterval: 1.5)
    }

    /// One back by the edge swipe from an inner screen: the list comes, the window stays, nothing is loaded anew.
    func backFromUsage(_ what: String) {
        let before = documents()
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.0, dy: 0.5))
            .press(forDuration: 0.05, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: 0.7, dy: 0.5)))
        Thread.sleep(forTimeInterval: 0.6)
        shot("back-\(what)")
        let t0 = Date()
        while !address().hasSuffix("#/sessions"), Date().timeIntervalSince(t0) < 8 { Thread.sleep(forTimeInterval: 0.2) }
        Thread.sleep(forTimeInterval: 2)
        let now = address(), loads = documents() - before
        print("HUBE2E back \(what): \(now) documents loaded: \(loads)")
        XCTAssertTrue(now.hasSuffix("#/sessions"), "\(what): back from Usage lands on the list: \(now)")
        XCTAssertEqual(loads, 0, "\(what): back from Usage loads no document anew")
    }

    /// A secret card (core/secretcard.py) in the hub's window: the stand's session "keyprobe" asks for a key, the value is
    /// typed on the phone's keyboard into the card's field and saved by the card's own button; no system "save this
    /// password?" after it. The orchestrator seeds the card and checks the vault, the journal and the logs.
    func test50SecretCard() {
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 90), "the hub's page")
        let row = app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", "keyprobe")).firstMatch
        if !row.waitForExistence(timeout: 5) { app.buttons["All sessions"].firstMatch.tap() }
        XCTAssertTrue(row.waitForExistence(timeout: 30), "the session that asked, in the list")
        row.tap()
        let field = app.secureTextFields.firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 60), "the card's value field")
        field.tap()
        _ = app.keyboards.firstMatch.waitForExistence(timeout: 10)   // (none with a hardware keyboard: typed all the same)
        field.typeText(env["HUB_E2E_SECRET"] ?? "")
        // the keyboard over the card's button: a tap beside the field puts it away first (a tap on the keyboard is a key)
        let save = app.buttons["Save to Secrets"].firstMatch
        app.staticTexts["Value"].firstMatch.tap()
        let t0 = Date()
        while app.keyboards.firstMatch.exists && Date().timeIntervalSince(t0) < 10 { Thread.sleep(forTimeInterval: 0.25) }
        save.tap()
        XCTAssertTrue(text("Saved to Secrets", 30), "the card says it is saved")
        shot("secret-card-saved")
        let offered = ["Save Password", "Not Now", "Never for This Website"].filter { app.buttons[$0].waitForExistence(timeout: 3) }
        XCTAssertEqual(offered, [], "no system offer to keep the value")
        back()
    }

    func test49BackFromUsage() throws {
        continueAfterFailure = true
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 90), "the hub's page")
        openUsage()
        backFromUsage("at-once")
        // after a while in the background (the page and its process kept)
        openUsage()
        XCUIDevice.shared.press(.home)
        Thread.sleep(forTimeInterval: 4)
        app.activate()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        Thread.sleep(forTimeInterval: 4)
        backFromUsage("after-background")
    }

    /// iOS took the page's process in the background (HUB_E2E_KILL_PAGE): the window brought the page back on Usage.
    func test49bBackFromUsageAfterThePageCameBack() throws {
        continueAfterFailure = true
        let dir = try XCTUnwrap(env["HUB_E2E_DIR"])
        app.launchEnvironment["HUB_E2E_KILL_PAGE"] = dir
        defer { app.launchEnvironment["HUB_E2E_KILL_PAGE"] = nil }
        try? FileManager.default.removeItem(atPath: "\(dir)/web-killed")
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 90), "the hub's page")
        openUsage()
        XCUIDevice.shared.press(.home)
        let t0 = Date()
        while !FileManager.default.fileExists(atPath: "\(dir)/web-killed"), Date().timeIntervalSince(t0) < 30 {
            Thread.sleep(forTimeInterval: 0.25)
        }
        XCTAssertTrue(FileManager.default.fileExists(atPath: "\(dir)/web-killed"), "the page's process ended")
        Thread.sleep(forTimeInterval: 2)
        app.activate()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 15), "the app in front again")
        let usage = NSPredicate(format: "label == %@", "Usage")
        XCTAssertTrue(app.descendants(matching: .any).matching(usage).firstMatch.waitForExistence(timeout: 60), "Usage drawn again")
        print("HUBE2E after the page came back: \(address())")
        Thread.sleep(forTimeInterval: 4)
        backFromUsage("after-the-page-came-back")
    }

    func test6KeyChanged() {
        launch()
        openHub()
        XCTAssertTrue(text("key has changed"), "the hub's key changed: said, nothing opened")
    }

    func test7Unpaired() {
        launch()   // its only hub opens by itself — and is told it no longer knows the phone (else: tapped open)
        if !text("unpaired from the hub", 15) { openHub() }
        XCTAssertTrue(text("unpaired from the hub"), "the hub no longer knows the phone")
        XCTAssertFalse(hubRow.exists, "the hub is gone from the list")
    }
}
