import HubKit
import UIKit
import WebKit

/// The window's page coming back: a page that is gone, and a new document of the hub in a window already shown. The
/// window owns one and hands it its navigation's events (HubWindow's delegate methods); the loading at the open, the
/// gestures, the navigation and Files stay in the window.
///
/// A page that is gone: iOS takes a web view's process from an app in the background, and the page's reload then goes
/// to the proxy's listeners — closed on the way into the background (LoopbackProxy.suspend) and opened again only when
/// the app is back in front: the reload is refused, and nothing tried it again — the window stayed on a page that was
/// not there (an empty list that nothing answers) until the app was quit. Now a page that could not be brought back
/// waits in `lost` and `revive()` brings it, when the plugin says the proxy listens again.
final class PageRestore {
    private weak var window: HubWindow?

    init(_ window: HubWindow) { self.window = window }

    /// The proxy's listeners are up: false from the background until the plugin has them again. A hub by address has none to lose.
    private(set) var reachable = true
    private var lost = Set<ObjectIdentifier>()
    /// The hub's page was on its way when the listeners closed: some of its files were refused (unreachable, revive).
    private var caught = false

    /// The hub's page as last seen in this window, with its #route (a plugin's view, a chat).
    var lastPage: URL?

    /// A web view that has nothing to bring back any more (Files' sheet closed).
    func forget(_ w: WKWebView) {
        lost.remove(ObjectIdentifier(w))
        onceMore.remove(ObjectIdentifier(w))
    }

    /// Nothing is brought back into a window whose proxy is gone.
    func forgetAll() {
        lost.removeAll()
        onceMore.removeAll()
        caught = false
        startOver()
    }

    func processEnded(_ webView: WKWebView) {
        guard let window else { return }
        NSLog("HubWindow page process ended (reachable %d)", reachable ? 1 : 0)
        if webView === window.web, window.view.window == nil, window.closedWhy != nil {   // a hidden window: it ends, not brought back unseen
            window.onGone?(window.hub.id)
            return
        }
        lost.insert(ObjectIdentifier(webView))
        if reachable || window.hub.direct { bringBack(webView) }
    }

    /// A page whose load was refused outright (the loopback port was not listening): it will not come by itself.
    func loadFailed(_ webView: WKWebView, _ navigation: WKNavigation!, _ error: Error) {
        guard let window else { return }
        if navigation === ours { ours = nil }
        let e = error as NSError
        // the watched new document will not come by itself, and that is no failure: replaced by another (which has a
        // watch of its own), or turned into a download — the page on the screen stays as it is
        if navigation === againNav, (e.domain == NSURLErrorDomain && e.code == NSURLErrorCancelled)
            || (e.domain == "WebKitErrorDomain" && e.code == 102) {
            againGen += 1
        }
        if e.domain == NSURLErrorDomain, e.code == NSURLErrorCancelled { return }   // a navigation replaced by another
        if e.domain == "WebKitErrorDomain", e.code == 104 {   // turned down by the window's quiet (PageHush)
            return turnedDown(webView, e, window)
        }
        guard e.domain == NSURLErrorDomain, [NSURLErrorCannotConnectToHost, NSURLErrorNetworkConnectionLost,
                                             NSURLErrorTimedOut].contains(e.code) else { return }
        NSLog("HubWindow page not loaded: %d (reachable %d)", e.code, reachable ? 1 : 0)
        guard webView === window.web || webView === window.filesWeb else { return }
        // a page already on screen stays when a later load fails (a tapped link that timed out): only a window with no page
        // of its own, or a refusal while the listeners are closed (the reload of a page whose process ended), is lost
        if webView.url == nil || !reachable { lost.insert(ObjectIdentifier(webView)) }
    }

    /// Still quiet: it waits for the return. Back already: the word of it came late, the load goes once more; turned down
    /// again, the quiet did not go, and the window goes anew.
    private func turnedDown(_ webView: WKWebView, _ e: NSError, _ window: HubWindow) {
        let id = ObjectIdentifier(webView)
        if webView === window.web { againGen += 1 }   // the document watched for (started) will not come
        if window.isQuiet { lost.insert(id); return }
        guard onceMore.insert(id).inserted else {
            window.onMute?(window.hub.id)
            return
        }
        NSLog("HubWindow a load turned down before the return: once more")
        if webView === window.web { return bringBack(webView) }
        if let u = e.userInfo[NSURLErrorFailingURLErrorKey] as? URL { webView.load(URLRequest(url: u)) }
    }
    private var onceMore = Set<ObjectIdentifier>()

    func committed(_ webView: WKWebView, _ navigation: WKNavigation!) {
        lost.remove(ObjectIdentifier(webView))   // a page is there
        onceMore.remove(ObjectIdentifier(webView))
        guard let window, webView === window.web else { return }
        if navigation === ours { ours = nil }
        if emptying {   // the page a load of ours replaces in a moment: it takes no screen away and gets none
            if navigation === againNav { againGen += 1 }
            return
        }
        // its document came after the pages went quiet or the listeners closed: its files will not. The hub's page only: a picture or a video of the
        // hub's has no files to miss, and no state to wait for on the return
        if quiet || !reachable, LinkPolicy.isPage(webView.url?.absoluteString) { caught = true }
        // the page brought back: its document came, its files are given their own time now
        if backWatching, window.loading.stage == .loading {
            backGen += 1
            backWatch(gen: backGen)
            live(gen: backGen)
        }
        // the page reloaded itself: the one that was on the screen is gone, its last picture stays with nobody to draw what
        // a finger scrolls to (a dark empty chat for seconds) — the loading screen over it, as at the open, until the new
        // one has drawn. Not before its document came: until then the page on the screen lives (a tap that turned into a
        // download never takes it away); not over a picture or a video of the hub's, opened in the window
        if window.loading.stage == .ready, navigation === againNav {
            againGen += 1
            guard LinkPolicy.isPage(webView.url?.absoluteString) else { return }
            cover(window)
            live(gen: backGen)
        }
    }

    /// The new document under the screen: gone as soon as the page says its state, not at its load, which waits for every
    /// picture. Before the document is parsed there is nothing to ask; a page with no mark of its state ("old") is left to
    /// its load, which looks at its styles too: a server's bare error page has no mark either.
    private func live(gen: Int) {
        guard gen == backGen, let window, window.loading.stage == .loading, let web = window.web else { return }
        web.evaluateJavaScript("document.readyState === 'loading' ? 'parsing' : " + HubWindow.stateProbe) { [weak self] v, _ in
            guard let self, gen == self.backGen, window.loading.stage == .loading else { return }
            if ["ok", "cached", "signin"].contains(v as? String ?? "") {
                window.pageShown()
            } else {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { [weak self] in self?.live(gen: gen) }
            }
        }
    }

    /// The window's loading screen over a page that is gone, watched until the new one is there (backWatch).
    private func cover(_ window: HubWindow) {
        window.loading.again()
        backGen += 1
        backWatching = true
        backWatch(gen: backGen)
    }

    // ---- a new document of the hub in a window already shown (the page reloads by itself: another version of the hub, a
    // plugin, the sign-in): until it comes the page on the screen stays and only the time is watched — not there in
    // stateFor, the window says so with "Try again" (a tester, 11.12: a skeleton for good). Once it came, the loading
    // screen is over it (committed)

    private var againGen = 0
    private var againNav: WKNavigation?   // held: the document's commit is told by the very same object

    func started(_ webView: WKWebView, _ navigation: WKNavigation!) {
        guard let window, webView === window.web, window.loading.stage == .ready, !window.hub.direct,
              LinkPolicy.origin(webView.url?.absoluteString) == LinkPolicy.origin(window.hub.web) else { return }
        againNav = navigation
        againGen += 1
        documentWatch(gen: againGen)
    }

    /// Counted in looks every half second, not by the clock: a suspended app looks at nothing, and its time in the
    /// background is not the page's.
    private func documentWatch(gen: Int, looks: Int = 0) {
        guard gen == againGen, let window, window.loading.stage == .ready else { return }
        if Double(looks) * 0.5 > HubWindow.stateFor {
            NSLog("HubWindow document not in %d s in a window already shown", Int(HubWindow.stateFor))
            againGen += 1
            return window.loading.failed("state")
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in self?.documentWatch(gen: gen, looks: looks + 1) }
    }

    // ---- a page that came without its scripts: they are modules and run only all together, so one file lost on the way
    // (the app left the front meanwhile, a connection broke) leaves the page's bare outline for good, its load done

    /// Put on at the document's start: a module of the page's own whose file, or a file it imports, did not come. (Not told
    /// by the page's marks: with every script there it may still wait for its strings, and asks for them again by itself.)
    static let deadMark = "addEventListener('error', (e) => { const s = e.target;"
        + " if (s && s.tagName === 'SCRIPT' && s.type === 'module') window.__hubScriptLost = true; }, true);"
    static let deadProbe = "window.__hubScriptLost === true"
    private var deadOnce = false
    private var ours: WKNavigation?   // the load this class started last, until its document came

    /// The page is there: the next lost script has its own second load.
    func afresh() {
        deadOnce = false
        ours = nil
    }

    /// The window loads the page itself, at the open or by "Try again": a load of ours a moment away gives way to it.
    func startOver() {
        anewGen += 1
        emptying = false
        afresh()
    }

    /// Whose end the window was told: nil — of a page that a load of ours is already replacing.
    func finished(_ navigation: WKNavigation!) -> Int? { !emptying && (ours == nil || navigation === ours) ? backGen : nil }

    /// The page whose end was `seen` is still the window's: no newer load began since.
    func current(_ seen: Int?) -> Bool { seen == backGen && ours == nil && !emptying }

    /// Loaded once more, under the same loading screen, or on the return when the app is in the background. -> false: it
    /// was already: the window waits, "Try again" last.
    func loadedDead() -> Bool {
        guard !deadOnce, let window, let web = window.web, let page = lastPage ?? web.url else { return false }
        deadOnce = true
        NSLog("HubWindow the page's scripts did not come: loaded once more (reachable %d)", reachable ? 1 : 0)
        guard reachable || window.hub.direct else {   // its port may be another app's now
            lost.insert(ObjectIdentifier(web))
            return true
        }
        cover(window)
        anew(web, page)
        return true
    }

    /// The hub's page loaded by this class: WebKit's memory of files first of all empty. The files a page was still asking
    /// for as it went stay there as asked for, and the next document gets their failure for its own: without its scripts
    /// again, a load right after it too (seen on the simulator: the very files that were on their way, every time).
    private func anew(_ web: WKWebView, _ page: URL) {
        anewGen += 1
        let gen = anewGen
        emptying = true
        web.stopLoading()   // nothing of the page that goes comes in between
        web.configuration.websiteDataStore.removeData(ofTypes: [WKWebsiteDataTypeMemoryCache], modifiedSince: .distantPast) { [weak self, weak web] in
            guard let self, let web, gen == self.anewGen else { return }   // the window went, or a newer load goes instead
            self.emptying = false
            guard self.reachable || self.window?.hub.direct == true else {   // the app left meanwhile: on the return
                self.lost.insert(ObjectIdentifier(web))
                return
            }
            self.ours = web.load(URLRequest(url: self.lastPage ?? page))   // where it went meanwhile, if it did
        }
    }
    private var anewGen = 0
    private(set) var emptying = false   // a load of ours is a moment away: whatever ends now is of the page it replaces

    private var backGen = 0
    private var backWatching = false

    /// The page brought back, or reloaded by itself, loads under the loading screen: its document not there in stateFor, or
    /// its files not in stateFor after it — "Try again", never a loading screen for good. Counted in looks, as there; its
    /// document's commit starts the count anew; once its files are in, waitForState's own time runs.
    private func backWatch(gen: Int, looks: Int = 0) {
        guard gen == backGen, let window else { return }
        guard window.loading.stage == .loading else { backWatching = false; return }
        if Double(looks) * 0.5 > HubWindow.stateFor {
            NSLog("HubWindow page brought back not in %d s", Int(HubWindow.stateFor))
            backGen += 1
            backWatching = false
            return window.loading.failed("state")
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in self?.backWatch(gen: gen, looks: looks + 1) }
    }

    private func bringBack(_ w: WKWebView) {
        guard let window else { return }
        NSLog("HubWindow bringing the page back")
        // the hub's own page, shown when iOS took its process: the window's loading screen over it, as at the open (not
        // a white window for seconds), and the page where it was — a reload alone opened the hub's start, its view lost
        if w === window.web { window.onBringBack?(window.hub.id) }
        if w === window.web, let page = lastPage {
            // on its way too: its watch and its time start anew, those of the load before it end
            if [.loading, .state, .ready].contains(window.loading.stage) { cover(window) }
            deadOnce = false
            anew(w, page)
        } else if w.url != nil {
            w.reload()
        } else if w === window.web {   // a web view that lost its process before its first page has nothing to reload
            window.start()   // as at the open: its cookie, its loading state
        }
    }

    /// The pages go quiet, the listeners still open: what a page on its way asks for from now on is refused already, the
    /// person back before the listeners closed or not.
    func quieted() {
        guard let window, !window.hub.direct else { return }
        quiet = true
        onceMore.removeAll()
        caught = caught || onItsWay(window)
    }
    private var quiet = false

    private func onItsWay(_ window: HubWindow) -> Bool { [.loading, .state].contains(window.loading.stage) }

    /// The app left the front, its proxy closed its listeners (the plugin tells): a page that dies now waits. One caught on
    /// its way — reloading itself as the person left, or still at its first load — may have lost what it was asking for:
    /// found on the return it was a black window for good. Whether it did is seen on the return (revive).
    func unreachable() {
        guard let window, !window.hub.direct else { return }
        reachable = false
        caught = caught || onItsWay(window)
    }

    /// The app is back in front and the proxy listens again: a page that was lost meanwhile (its process ended, its
    /// load refused, caught on its way) is brought back now. One caught may have drawn the kept hub before the app was
    /// frozen: its styles or scripts may be missing all the same, so it comes anew too.
    func revive() {
        reachable = true
        quiet = false
        guard let window else { return }
        if caught, [.loading, .state, .ready].contains(window.loading.stage), let web = window.web { lost.insert(ObjectIdentifier(web)) }
        caught = false
        for w in [window.web, window.filesWeb].compactMap({ $0 }) where lost.contains(ObjectIdentifier(w)) { bringBack(w) }
    }
}
