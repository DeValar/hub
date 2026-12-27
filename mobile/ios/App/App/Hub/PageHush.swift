import HubKit
import WebKit

/// The hub's pages while their proxy's ports are closed: they ask for nothing. The app lives on for a while in the
/// background, its pages too: they go quiet first and say so, only then the ports close; back in front the ports listen
/// first, then the pages may ask again (HubViewPlugin.background, back).
final class PageHush {
    private static var rule: WKContentRuleList?
    private static let every = #"[{"trigger":{"url-filter":".*"},"action":{"type":"block"}}]"#

    /// Made once, as the app starts: a page is opened long before the first background.
    static func prepare() {
        WKContentRuleListStore.default()?.compileContentRuleList(forIdentifier: "hub-hush", encodedContentRuleList: every) { r, e in
            rule = r
            if let e { NSLog("HubWindow the hush was not made: %@", e.localizedDescription) }
        }
    }

    /// How long a page may take to say it is quiet, and to show it asks again.
    static let answerIn: TimeInterval = 3
    /// A page that says nothing at all this long after the return (busy it would have spoken by then) is as good as gone.
    static let silentFor: TimeInterval = 10

    private let content: WKUserContentController   // the page's and Files': one for both
    private var gen = 0
    private(set) var on = false
    private var waiting: (() -> Void)?

    init(_ content: WKUserContentController) { self.content = content }

    /// The pages quiet; `then`, once: when each of them said so, did not in answerIn, or the quiet was lifted meanwhile (the
    /// caller sees by itself that the app is back). A page takes the rule and the question over one channel, in this order:
    /// its answer comes after the rule holds.
    func hush(_ pages: [WKWebView], then: @escaping () -> Void) {
        gen += 1
        guard let rule = Self.rule else {
            NSLog("HubWindow no hush: the ports close without it")
            return then()
        }
        on = true
        content.add(rule)
        let mine = gen
        var left = pages.count
        // held until then: the caller's background task ends with it, the window gone or not
        let over = { (said: Bool) in
            guard mine == self.gen, let then = self.waiting else { return }
            self.waiting = nil
            NSLog("HubWindow hushed (%@)", said ? "every page said so" : "a page did not say so in time")
            then()
        }
        waiting = then
        if pages.isEmpty { return over(true) }
        for p in pages {   // a page whose process is gone answers with an error: quiet too
            p.evaluateJavaScript("1") { _, _ in
                left -= 1
                if left == 0 { over(true) }
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.answerIn) { over(false) }
    }

    /// At once, with no answer waited for: the background's time is up, the caller goes on by itself.
    func hushNow() {
        gen += 1
        waiting = nil
        guard let rule = Self.rule else { return }
        on = true
        content.add(rule)
    }

    func lift() {
        gen += 1
        let then = waiting
        waiting = nil
        defer { then?() }
        guard on else { return }
        on = false
        #if DEBUG
        if ProcessInfo.processInfo.environment["HUB_E2E_HUSH_STAYS"] == "1" { return NSLog("HubE2E the hush stays") }
        #endif
        if let rule = Self.rule { content.remove(rule) }
    }

    /// Whether the page asks again: one request the proxy itself answers. `refused` when its requests are still turned down
    /// after answerIn, or it says nothing for silentFor: such a page is dead to the person, the window goes anew. A request
    /// turned down says so at once; one that only waits (the page's others are before it) three looks in a row was let
    /// through. `still` — the page is the one that was asked (none is on its way).
    func check(_ page: WKWebView, still: @escaping () -> Bool, refused: @escaping () -> Void) {
        gen += 1
        let mine = gen, t0 = Date()
        var over = false, waits = 0
        let gone = { (why: String) in
            over = true
            NSLog("HubWindow the page %@: the window goes anew", why)
            refused()
        }
        let ended = { [weak self] () -> Bool in over || self?.gen != mine || !still() }
        func ask() {
            page.callAsyncJavaScript("""
                const asked = fetch(p, { method: 'POST', body: '{}', cache: 'no-store' }).then(() => "asks", () => "refused");
                return await Promise.race([asked, new Promise((r) => setTimeout(r, 500, "waits"))]);
                """, arguments: ["p": ProxyRules.report], in: nil, in: .defaultClient) { r in
                guard !ended() else { return }
                let said = (try? r.get()) as? String
                waits = said == "waits" ? waits + 1 : 0
                if said == "asks" || waits == 3 {
                    over = true
                    return NSLog("HubWindow the page asks again in %d ms", Int(Date().timeIntervalSince(t0) * 1000))
                }
                if waits == 0, Date().timeIntervalSince(t0) > Self.answerIn { return gone("does not ask again") }
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { if !ended() { ask() } }
            }
        }
        ask()
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.silentFor) { if !ended() { gone("says nothing") } }
    }
}
