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

    /// The hub's page as last seen in this window, with its #route (a plugin's view, a chat).
    var lastPage: URL?

    /// A web view that has nothing to bring back any more (Files' sheet closed).
    func forget(_ w: WKWebView) { lost.remove(ObjectIdentifier(w)) }

    /// Nothing is brought back into a window whose proxy is gone.
    func forgetAll() { lost.removeAll() }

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
        let e = error as NSError
        // the watched new document will not come by itself, and that is no failure: replaced by another (which has a
        // watch of its own), or turned into a download — the page on the screen stays as it is
        if navigation === againNav, (e.domain == NSURLErrorDomain && e.code == NSURLErrorCancelled)
            || (e.domain == "WebKitErrorDomain" && e.code == 102) {
            againGen += 1
        }
        if e.domain == NSURLErrorDomain, e.code == NSURLErrorCancelled { return }   // a navigation replaced by another
        guard e.domain == NSURLErrorDomain, [NSURLErrorCannotConnectToHost, NSURLErrorNetworkConnectionLost,
                                             NSURLErrorTimedOut].contains(e.code) else { return }
        NSLog("HubWindow page not loaded: %d (reachable %d)", e.code, reachable ? 1 : 0)
        guard webView === window.web || webView === window.filesWeb else { return }
        // a page already on screen stays when a later load fails (a tapped link that timed out): only a window with no page
        // of its own, or a refusal while the listeners are closed (the reload of a page whose process ended), is lost
        if webView.url == nil || !reachable { lost.insert(ObjectIdentifier(webView)) }
    }

    func committed(_ webView: WKWebView, _ navigation: WKNavigation!) {
        lost.remove(ObjectIdentifier(webView))   // a page is there
        guard let window, webView === window.web else { return }
        // the page brought back: its document came, its files are given their own time now
        if backWatching, window.loading.stage == .loading {
            backGen += 1
            backWatch(gen: backGen)
        }
        // the new document came: its state is looked for now (anew: the wait for the document is over)
        if window.loading.stage == .ready, navigation === againNav {
            againGen += 1
            stateAgain(since: Date(), gen: againGen, committed: true)
        }
    }

    // ---- a new document of the hub in a window already shown — the page brought back after iOS took its process, or
    // reloaded by itself (a new version of the hub): no loading screen over it, but it is watched as at the open. Its
    // document not there in stateFor, or its state not there in stateFor after it (its files or its stream stuck): the
    // window says so with "Try again" — never a skeleton for good (a tester, 11.12)

    private var againGen = 0
    private var againNav: WKNavigation?   // held: the document's commit is told by the very same object

    func started(_ webView: WKWebView, _ navigation: WKNavigation!) {
        guard let window, webView === window.web, window.loading.stage == .ready, !window.hub.direct,
              LinkPolicy.origin(webView.url?.absoluteString) == LinkPolicy.origin(window.hub.web) else { return }
        againNav = navigation
        againGen += 1
        stateAgain(since: Date(), gen: againGen, committed: false)
    }

    /// Looked at every half second (the next look does not wait for this one's answer: a page whose process hangs
    /// answers nothing), counted in looks, not by the clock: a suspended app looks at nothing, and its time in the
    /// background is not the page's. Before the document (`committed` false) only the time runs; after it, the page's
    /// mark — once the document is parsed ("old" before it only means its #conn is not there yet).
    private func stateAgain(since: Date, gen: Int, committed: Bool, looks: Int = 0) {
        guard gen == againGen, let window, window.loading.stage == .ready, let web = window.web else { return }
        if Double(looks) * 0.5 > HubWindow.stateFor {
            NSLog("HubWindow %@ not in %d s in a window already shown", committed ? "state" : "document", Int(HubWindow.stateFor))
            againGen += 1
            return window.loading.failed("state")
        }
        if committed {
            web.evaluateJavaScript("document.readyState === 'loading' ? 'parsing' : " + HubWindow.stateProbe) { [weak self] v, _ in
                guard let self, gen == self.againGen else { return }
                let s = v as? String ?? ""
                // "cached": the hub as last seen, saying it is connecting while its own stream tries (as at the open);
                // "signin": the hub's own sign-in form came (a wrong try posts and reloads it) — shown, nothing to wait for
                if s == "ok" || s == "old" || s == "cached" || s == "signin" {
                    NSLog("HubTiming state again %d ms", Int(Date().timeIntervalSince(since) * 1000))
                    self.againGen += 1
                }
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            self?.stateAgain(since: since, gen: gen, committed: committed, looks: looks + 1)
        }
    }

    private var backGen = 0
    private var backWatching = false

    /// The page brought back loads under the loading screen, where the shown window's watch (stateAgain) does not look:
    /// its document not there in stateFor, or its files not in stateFor after it (as stateAgain gave them) — "Try again",
    /// never a loading screen for good. Counted in looks, as there (a suspended app's time in the background is not the
    /// page's); its document's commit starts the count anew; once its files are in, waitForState's own time runs.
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
        if w === window.web, let page = lastPage {
            if window.loading.stage == .ready {
                window.loading.again(expected: UserDefaults.standard.integer(forKey: "hub.pages.\(window.hub.id)"))
                backGen += 1
                backWatching = true
                backWatch(gen: backGen)
            }
            w.load(URLRequest(url: page))
        } else if w.url != nil {
            w.reload()
        } else if w === window.web {   // a web view that lost its process before its first page has nothing to reload
            window.start(expected: UserDefaults.standard.integer(forKey: "hub.pages.\(window.hub.id)"))   // as at the open: its cookie, its loading state
        }
    }

    /// The app left the front, its proxy closed its listeners (the plugin tells): a page that dies now waits.
    func unreachable() { if window?.hub.direct == false { reachable = false } }

    /// The app is back in front and the proxy listens again: a page that was lost meanwhile (its process ended, its
    /// load refused) is brought back now.
    func revive() {
        reachable = true
        guard let window else { return }
        for w in [window.web, window.filesWeb].compactMap({ $0 }) where lost.contains(ObjectIdentifier(w)) { bringBack(w) }
    }
}
