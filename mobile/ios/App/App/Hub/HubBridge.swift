import Capacitor
import UIKit

/// The shell's bridge with the app's own plugins: the hub's window (HubView) and pairing (HubPair). They live in the
/// app target, so they are registered here rather than found as packages.
final class HubBridgeController: CAPBridgeViewController {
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

/// A link of the app (icons8-hub://…) handed to the shell the way the system hands it: the App plugin's appUrlOpen.
enum HubLinks {
    static func open(_ url: URL) {
        SceneDelegateProxy.shared.handle(openURL: url)
    }
}
