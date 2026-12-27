import Capacitor
import UIKit
import WebKit

/// The shell's bridge with the app's own plugins: the hub's window (HubView) and pairing (HubPair). They live in the
/// app target, so they are registered here rather than found as packages.
final class HubBridgeController: CAPBridgeViewController {
    override func webView(with frame: CGRect, configuration: WKWebViewConfiguration) -> WKWebView {
        let w = ShellWebView(frame: frame, configuration: configuration)
        w.start = { [weak self] in self?.loadWebView() }
        #if DEBUG
        w.endForTest()
        #endif
        return w
    }

    override func capacitorDidLoad() {
        bridge?.registerPluginInstance(HubViewPlugin())
        bridge?.registerPluginInstance(PairPlugin())
        // the launch screen's colour (Assets: the shell's iOS background, #f1f1f3 and #121214 at night) is the shell's own background: the same under the web
        // view until the shell paints, so the hand-over from the splash has no jump
        if let background = UIColor(named: "LaunchBackground") {
            view.backgroundColor = background
            webView?.backgroundColor = background
            webView?.scrollView.backgroundColor = background
        }
        // the launch screen's skeleton goes on over the shell while it starts and decides (the last hub opens by itself: its
        // window comes with the same plates, uncover()); the shell's own screen — no hub, a pairing link — takes it away
        // (HubView.launched), and a shell that never says so has it fade after a while: never a skeleton for ever
        let cover = SkeletonView(frame: view.bounds)
        cover.ground = UIColor(named: "LaunchBackground") ?? SkeletonView.ground
        cover.backgroundColor = cover.ground
        cover.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        // it takes the touches: the shell's list under it is not seen, a tap on the plates must not open a hub or the scanner
        cover.isUserInteractionEnabled = true
        view.addSubview(cover)
        self.cover = cover
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.coverLimit) { [weak self] in self?.uncover(fade: true) }
    }

    /// The hub's window on the screen says the status bar's icons (over its page's colour); none — the shell's own.
    override var childForStatusBarStyle: UIViewController? { children.last { $0 is HubWindow } }

    static let coverLimit: TimeInterval = 8
    private var cover: SkeletonView?

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        cover?.top = view.safeAreaInsets.top   // as the launch screen's pictures and the hub's page: under the status bar
        cover?.bottomInset = view.safeAreaInsets.bottom   // and above the home indicator, where the window's list ends: its fade stays
    }

    /// The launch's skeleton goes: at once under a hub's window that has the same plates, by a short fade (ease out; at once
    /// with Reduce Motion) when the shell shows its own screen.
    func uncover(fade: Bool) {
        guard let c = cover else { return }
        cover = nil
        guard fade, !UIAccessibility.isReduceMotionEnabled else { return c.removeFromSuperview() }
        UIView.animate(withDuration: LoadingView.fade, delay: 0, options: [.curveEaseOut], animations: { c.alpha = 0 },
                       completion: { _ in c.removeFromSuperview() })
    }
}

/// The web view of the shell (the list of hubs). iOS takes its process from an app in the background as any other, and
/// Capacitor answers with reload(): of a page that had not come yet (the app left right after its start, a slow phone)
/// there is nothing to reload, WebKit does nothing at all, and the app stayed a black screen until it was closed.
/// Such a page is loaded from its start.
final class ShellWebView: WKWebView {
    var start: (() -> Void)?

    override func reload() -> WKNavigation? {
        guard backForwardList.currentItem == nil, let start else { return super.reload() }
        NSLog("HubShell its process ended before its first page: loaded anew")
        start()
        return nil
    }

    #if DEBUG
    /// e2e (HUB_E2E_KILL_SHELL): "start" — the process ends before the first page came; "leaving" — two seconds after the
    /// app left the front. By WebKit's own test door, once
    func endForTest() {
        let end = NSSelectorFromString("_killWebContentProcess"), id = NSSelectorFromString("_webProcessIdentifier")
        guard let how = ProcessInfo.processInfo.environment["HUB_E2E_KILL_SHELL"], responds(to: end), responds(to: id) else { return }
        if how == "leaving" {
            var once: NSObjectProtocol?
            once = NotificationCenter.default.addObserver(forName: UIApplication.didEnterBackgroundNotification, object: nil, queue: .main) { [weak self] _ in
                once.map(NotificationCenter.default.removeObserver)
                DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
                    _ = self?.perform(end)
                    NSLog("HubE2E shell process ended by the test, its page there: %d", self?.backForwardList.currentItem == nil ? 0 : 1)
                }
            }
            return
        }
        Timer.scheduledTimer(withTimeInterval: 0.002, repeats: true) { [weak self] t in
            guard let self, self.backForwardList.currentItem == nil else {
                NSLog("HubE2E shell page came before its process could be ended")
                return t.invalidate()
            }
            guard (self.value(forKey: "_webProcessIdentifier") as? Int ?? 0) > 0 else { return }
            t.invalidate()
            _ = self.perform(end)
            NSLog("HubE2E shell process ended by the test, its page there: 0")
        }
    }
    #endif
}

/// A link of the app (icons8-hub://…) handed to the shell the way the system hands it: the App plugin's appUrlOpen.
enum HubLinks {
    static func open(_ url: URL) {
        SceneDelegateProxy.shared.handle(openURL: url)
    }
}
