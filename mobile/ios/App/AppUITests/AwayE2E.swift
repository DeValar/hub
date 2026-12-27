import XCTest

/// The app away and back: its proxy's ports and what its page asks meanwhile.
extension HubE2E {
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
        app.launchEnvironment["HUB_E2E_PORTS_CLOSED"] = env["HUB_E2E_DIR"]
        defer { ["HUB_E2E_STEAL_PORTS", "HUB_E2E_ASKS_OFTEN", "HUB_E2E_PORTS_CLOSED"].forEach { app.launchEnvironment[$0] = nil } }
        launch()
        openHub()
        let first = windowURL(30)
        XCTAssertTrue(first.hasPrefix("http://127.0.0.1:"), "the window on the proxy")
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        try awayTillClosed()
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
        app.launchEnvironment["HUB_E2E_PORTS_CLOSED"] = env["HUB_E2E_DIR"]
        defer { ["HUB_E2E_HUSH_STAYS", "HUB_E2E_PORTS_CLOSED"].forEach { app.launchEnvironment[$0] = nil } }
        try awayAndBack([nil], then: 20)
    }

    /// Away and back in a hurry, many times — before the page went quiet, just as it does, after its ports closed: it
    /// asks its hub at the end as it did before.
    func test4rAwayAndBackInAHurry() throws {
        try awayAndBack([0, 0.5, 1, 1.3, 1.5, 1.7, 2, 0, 0, 3], then: 8)
    }

    /// To the home screen until the app has closed its proxy's ports: a slow machine takes its time to tell the app it left.
    private func awayTillClosed() throws {
        let mark = "\(try XCTUnwrap(env["HUB_E2E_DIR"]))/ports-closed"
        try? FileManager.default.removeItem(atPath: mark)
        XCUIDevice.shared.press(.home)
        for _ in 0..<100 where !FileManager.default.fileExists(atPath: mark) { Thread.sleep(forTimeInterval: 0.25) }
        XCTAssertTrue(FileManager.default.fileExists(atPath: mark), "the app closed its ports in the background")
        Thread.sleep(forTimeInterval: 1)
    }

    /// `away` — how long each time; nil — until its ports are closed.
    private func awayAndBack(_ away: [TimeInterval?], then wait: TimeInterval) throws {
        app.launchEnvironment["HUB_E2E_ASKS_OFTEN"] = "1"
        defer { app.launchEnvironment["HUB_E2E_ASKS_OFTEN"] = nil }
        launch()
        openHub()
        XCTAssertTrue(app.buttons["All sessions"].waitForExistence(timeout: 60), "the page drawn")
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        for t in away {
            if let t {
                XCUIDevice.shared.press(.home)
                XCTAssertTrue(springboard.wait(for: .runningForeground, timeout: 10), "the home screen")
                Thread.sleep(forTimeInterval: t)
            } else {
                try awayTillClosed()
            }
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
}
