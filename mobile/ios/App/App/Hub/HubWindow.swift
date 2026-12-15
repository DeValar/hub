import HubKit
import UIKit
import WebKit

/// The hub's window: a plain WKWebView over the shell with no bridge — no Capacitor, and one message handler only
/// (hubSwitch: the page's main frame on the hub's own origin asks for the menu of hubs at a rectangle; the person picks).
/// The page can do here what it can in a browser tab, less: of the phone it gets only the microphone (sound only, only
/// its own origin) and the system's file menu. Its addresses stay on the hub's two loopback origins; the rest goes to
/// the system browser through LinkPolicy, or nowhere.
final class HubWindow: UIViewController, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate,
                       UIAdaptivePresentationControllerDelegate, UIGestureRecognizerDelegate {
    /// A hub as the shell opens it: an id (the route), a name, the loopback origins of its page and Files.
    struct Hub {
        let id: String
        let name: String
        let web: String
        let files: String?
        let launchSecret: String?
        let to: String?
        /// The hubs of this phone (id, name) for the strip's list in the window; empty: the strip leaves for the list.
        var hubs: [Entry] = []
        /// `color`: the one the shell gave this hub (HubColor), for the dot in the strip and the menu and for the page's switcher.
        struct Entry { let id: String; let name: String; var color: HubColor? = nil }
        /// A hub opened by its own http(s) address, as a browser would (no channel, no proxy): the window follows its
        /// page's sign-in (another origin, Cloudflare Access) instead of handing that to the system browser.
        var direct = false

        /// The first address: the page, or one of its sessions or questions (an icons8-hub://open link, a push).
        var start: String {
            if let to, LinkPolicy.matches(to, #"^s/[A-Za-z0-9._-]{1,80}(/q\d{1,9})?$"#) { return "\(web)/#/\(to)" }
            return web
        }
    }

    static var appVersion: String { Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0" }
    /// The app's mark in the User-Agent (§3-8): the page knows it runs in the app (no Web Notifications offered).
    /// "AgentsHubSwitch/1": this window takes the way to the list of hubs from the page (LinkPolicy.hubsLink), so the page offers
    /// "Hubs" in its ☰ menu and the window may drop its own strip (a phone with one hub).
    /// "AgentsHubCache/1": the window lives on hidden and the hub's store is deleted when it is forgotten, so the page may
    /// keep its first screen (appcache.js).
    static var userAgentMark: String { "AgentsHub/\(appVersion) (iOS) AgentsHubSwitch/1" + (keeps ? " AgentsHubCache/1" : "") }
    /// The windows live on hidden, the page's document is kept, the page may keep its first screen; a debug build's e2e
    /// of the window as it was before (HUB_E2E_NOTHING_KEPT=1: its loading screen, its hello first) — none of it.
    static var keeps: Bool {
        #if DEBUG
        if ProcessInfo.processInfo.environment["HUB_E2E_NOTHING_KEPT"] == "1" { return false }
        #endif
        return true
    }
    static let foldWorld = WKContentWorld.world(name: "hub-fold")
    /// An iPhone app on an Apple Silicon Mac: a window the person resizes, no Dynamic Island, no home bar, no keyboard
    /// over the page. The window stays inside the safe area (the title bar's) and the page keeps none of its own: it
    /// asks for the whole screen (viewport-fit=cover) as it does on a phone, and that must not be given here.
    static let onMac = ProcessInfo.processInfo.isiOSAppOnMac

    let hub: Hub
    let origins: HubOrigins
    var onClosed: ((String, String) -> Void)?
    private(set) var web: WKWebView!
    private var area: FoldView!
    private var trampolines: [(WKWebView, Trampoline)] = []   // a navigation delegate is held weakly: kept here
    private var downloads: [WKDownload: URL] = [:]
    private var fold: Fold.State?
    private var closedWhy: String?
    /// The edge swipe now: the page's answer to "do you take it, from where the finger first touched" (nil until it comes) and
    /// whether the finger is already up.
    private var edgePage: EdgeBack.Page?
    private var edgeUp = false
    private var edgeGesture: UIScreenEdgePanGestureRecognizer?
    /// What the page last said about its back at large (EdgeBack.ask): while it has one, the swipe runs beside the page's own
    /// touches and cancels none of them (the page moves the screen with the finger); else, and until it says so, the
    /// recognizer is the app's own back, as it was. Asked again where it can change: a page's load, an address, a swipe's end.
    private var pageHasBack = false
    private var urlWatch: NSKeyValueObservation?

    init(hub: Hub) {
        self.hub = hub
        hubs = hub.hubs
        origins = HubOrigins(web: hub.web, files: hub.files)
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) { fatalError("not from a storyboard") }

    /// Each hub its own store of cookies, storage and cache, under an id made of its route: one hub's page never
    /// reads another's, and the same hub finds its cache again.
    static func store(_ id: String) -> WKWebsiteDataStore { WKWebsiteDataStore(forIdentifier: storeId(id)) }

    /// The id of the hub's store (deleted when the hub is forgotten, HubViewPlugin.drop).
    static func storeId(_ id: String) -> UUID {
        var h = [UInt8](repeating: 0, count: 16)
        for (i, b) in Array("hub-window|\(id)".utf8).enumerated() { h[i % 16] = h[i % 16] &* 31 &+ b }
        h[6] = (h[6] & 0x0f) | 0x40
        h[8] = (h[8] & 0x3f) | 0x80
        return UUID(uuid: (h[0], h[1], h[2], h[3], h[4], h[5], h[6], h[7], h[8], h[9], h[10], h[11], h[12], h[13], h[14], h[15]))
    }

    override func loadView() {
        area = FoldView()
        area.onChange = { [weak self] s in self?.foldChanged(s) }
        // one colour that follows the system's look when it is drawn, not the look at the moment the window was made:
        // the strip's name and chevron are the system's own dynamic colours, and a ground fixed at the make (dark)
        // under a name drawn in the other look is a black name on a dark strip (a phone's screenshot after the background)
        let background = UIColor { t in
            t.userInterfaceStyle == .dark ? UIColor(red: 0x12 / 255, green: 0x12 / 255, blue: 0x14 / 255, alpha: 1) : .white
        }
        let root = UIView()
        root.backgroundColor = background
        view = root

        let config = WKWebViewConfiguration()
        config.websiteDataStore = Self.store(hub.id)
        config.applicationNameForUserAgent = Self.userAgentMark
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = .all
        config.preferences.javaScriptCanOpenWindowsAutomatically = false
        config.defaultWebpagePreferences.allowsContentJavaScript = true
        web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.isOpaque = false
        web.backgroundColor = background   // no white flash before the page paints
        web.scrollView.backgroundColor = background
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.allowsLinkPreview = false
        #if DEBUG
        web.isInspectable = true
        #endif
        scripts()
        // Files' sheet shares this configuration: its pages reach the handler too, and pageAsked turns them away by origin.
        // Before iOS 17.4 a menu cannot be opened from code: no channel, so the page draws no switcher and the strip stays
        if Self.pageMenus { config.userContentController.add(SwitchChannel(self), contentWorld: .page, name: "hubSwitch") }

        // the page that keeps the safe area itself (viewport-fit=cover — the hub's page in the app does since it asks
        // so) gets the whole screen; an earlier hub's page lives inside the safe area, each side on its own (the
        // Dynamic Island, the home bar, a Duo's side bar). This hub's last answer is used until its page says it again;
        // the keyboard moves the page (WKWebView's own behaviour)
        area.translatesAutoresizingMaskIntoConstraints = false
        web.translatesAutoresizingMaskIntoConstraints = false
        root.addSubview(area)
        area.addSubview(web)
        let g = root.safeAreaLayoutGuide
        // the hub's name on a strip under the status bar: a tap goes to the list of hubs (the other way beside the edge
        // swipe); the page lives below it, so in both modes its top is the strip's bottom. A phone with one hub and a page
        // that has its own "Hubs" in ☰, or a page that heads its list with its own switcher of hubs (meta hub-app-switcher
        // "page"), has no strip (strip(pageHasHubs:pageSwitches:) when the page says so): its height goes to the page
        let bar = switcher(background: background)
        self.bar = bar
        barHeight = bar.heightAnchor.constraint(equalToConstant: Self.switcherHeight)
        root.addSubview(bar)
        NSLayoutConstraint.activate([
            bar.leadingAnchor.constraint(equalTo: root.leadingAnchor), bar.trailingAnchor.constraint(equalTo: root.trailingAnchor),
            bar.topAnchor.constraint(equalTo: g.topAnchor), barHeight,
        ])
        safeEdges = [area.leadingAnchor.constraint(equalTo: g.leadingAnchor), area.trailingAnchor.constraint(equalTo: g.trailingAnchor),
                     area.topAnchor.constraint(equalTo: bar.bottomAnchor), area.bottomAnchor.constraint(equalTo: g.bottomAnchor)]
        fullEdges = [area.leadingAnchor.constraint(equalTo: root.leadingAnchor), area.trailingAnchor.constraint(equalTo: root.trailingAnchor),
                     area.topAnchor.constraint(equalTo: bar.bottomAnchor), area.bottomAnchor.constraint(equalTo: root.bottomAnchor)]
        NSLayoutConstraint.activate([
            web.leadingAnchor.constraint(equalTo: area.leadingAnchor), web.trailingAnchor.constraint(equalTo: area.trailingAnchor),
            web.topAnchor.constraint(equalTo: area.topAnchor), web.bottomAnchor.constraint(equalTo: area.bottomAnchor),
        ])
        edges(!Self.onMac && UserDefaults.standard.bool(forKey: "hub.edges.\(hub.id)"))
        // back to the list: an edge swipe from the left when the page has nowhere to go back to. A page of this hub's version
        // takes the swipe itself where it has a strip for it, the screen following the finger (swipeback.js): it must see every
        // touch of that swipe, so while the page has a back the recognizer cancels none and runs beside the page's own touches
        // (pageHasBack); on the list, a sign-in, a page of an earlier hub it is what it was
        let edge = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(edgeSwipe(_:)))
        edge.edges = .left
        edge.delegate = self
        edgeGesture = edge
        root.addGestureRecognizer(edge)
        urlWatch = web.observe(\.url, options: [.new]) { [weak self] w, _ in
            let u = w.url
            DispatchQueue.main.async {
                guard let self else { return }
                // the hub's page as last seen, its #route too: a page brought back after its process ended opens there
                if let u, LinkPolicy.origin(u.absoluteString) == LinkPolicy.origin(self.hub.web) { self.lastPage = u }
                self.refreshEdge()
            }
        }
        // the window's own screen until the page is there (connecting, loading, why it stopped): over all of it, the status
        // bar's and the home indicator's places too, on the skeleton's ground (shell/skeleton.json: the page's own)
        loading = LoadingView(name: hub.name.isEmpty ? hub.id : hub.name, background: SkeletonView.ground)
        loading.onRetry = { [weak self] in self.map { $0.onRetry?($0.hub.id) } }
        loading.onBack = { [weak self] in self?.close("back") }
        loading.translatesAutoresizingMaskIntoConstraints = false
        root.addSubview(loading)
        NSLayoutConstraint.activate([
            loading.leadingAnchor.constraint(equalTo: root.leadingAnchor), loading.trailingAnchor.constraint(equalTo: root.trailingAnchor),
            loading.topAnchor.constraint(equalTo: root.topAnchor), loading.bottomAnchor.constraint(equalTo: root.bottomAnchor),
        ])
        #if DEBUG
        // a debug build tells the UI tests where the window is (a push's tap lands on its question): one point of
        // the corner, its accessibility label the address
        let probe = UILabel(frame: CGRect(x: 0, y: 0, width: 1, height: 1))
        probe.accessibilityIdentifier = "hub-url"
        probe.isAccessibilityElement = true
        root.addSubview(probe)
        watch = web.observe(\.url, options: [.initial, .new]) { w, _ in
            DispatchQueue.main.async { probe.accessibilityLabel = w.url?.absoluteString ?? "" }
        }
        #endif
    }

    static let switcherHeight: CGFloat = 32   // the strip of a phone with several hubs: a line, the whole width is the touch
    private var bar: UIControl!
    private var barHeight: NSLayoutConstraint!

    /// The loading screen's plates where the page will put them: from the top of the page's frame, as the strip will be once
    /// the page has said whether it keeps it (a page that switches hubs itself takes it away as soon as its document is in —
    /// the plates stand where they will be then, not 32 lower for a moment and then up), to the page's bottom.
    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        guard loading != nil, barHeight != nil else { return }
        let strip = stripSeen == nil ? (Self.pageMenus ? 0 : Self.switcherHeight) : barHeight.constant
        loading.skeleton.top = area.frame.minY - barHeight.constant + strip
        loading.skeleton.bottomInset = max(0, view.bounds.height - area.frame.maxY)
    }

    /// Whether the window keeps its strip: not when the phone has one hub (nothing to switch to) and the page offers "Hubs" in
    /// its own ☰ menu (it says so by the class app-switch, set for a window with the mark in its User-Agent). The page, an
    /// earlier hub's, without that item keeps the strip: the way to the list is never taken away.
    /// Nor, whatever the number of hubs, when the page heads its list with its own switcher that opens the window's menu
    /// (pageSwitches: meta hub-app-switcher "page" and iOS 17.4+, where the page's button has the hubSwitch channel).
    func strip(pageHasHubs: Bool, pageSwitches: Bool) {
        stripSeen = (pageHasHubs, pageSwitches)
        let gone = pageSwitches || (pageHasHubs && hubs.count <= 1)
        bar.isHidden = gone
        barHeight.constant = gone ? 0 : Self.switcherHeight
    }

    /// The strip with the hub's name and a chevron: pressing it opens the list of this phone's hubs and Add a hub.
    private func switcher(background: UIColor) -> UIControl {
        let bar = UIButton(type: .custom)
        bar.translatesAutoresizingMaskIntoConstraints = false
        bar.backgroundColor = background
        let name = hub.name.isEmpty ? hub.id : hub.name
        bar.isAccessibilityElement = true
        bar.accessibilityTraits = .button
        bar.accessibilityLabel = "\(LoadingView.text("switch_hubs")), \(name)"
        if let menu = hubsMenu() {
            bar.menu = menu
            bar.showsMenuAsPrimaryAction = true
        } else {
            bar.addTarget(self, action: #selector(switchHub), for: .touchUpInside)
        }
        let label = UILabel()
        label.text = name
        label.font = .systemFont(ofSize: 15, weight: .semibold)
        label.textColor = .label
        label.lineBreakMode = .byTruncatingTail
        label.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        let chevron = UIImageView(image: UIImage(systemName: "chevron.down"))
        chevron.tintColor = .secondaryLabel
        chevron.setContentHuggingPriority(.required, for: .horizontal)
        var parts: [UIView] = [label, chevron]
        if let dot = Self.dot(ownColor) {
            let mark = UIImageView(image: dot)
            mark.isAccessibilityElement = false
            mark.setContentHuggingPriority(.required, for: .horizontal)
            parts.insert(mark, at: 0)
        }
        let row = UIStackView(arrangedSubviews: parts)
        row.axis = .horizontal
        row.spacing = 6
        row.alignment = .center
        row.isUserInteractionEnabled = false
        row.translatesAutoresizingMaskIntoConstraints = false
        let line = UIView()
        line.backgroundColor = .separator
        line.translatesAutoresizingMaskIntoConstraints = false
        bar.addSubview(row)
        bar.addSubview(line)
        NSLayoutConstraint.activate([
            row.leadingAnchor.constraint(equalTo: bar.leadingAnchor, constant: 16),
            row.trailingAnchor.constraint(lessThanOrEqualTo: bar.trailingAnchor, constant: -16),
            row.centerYAnchor.constraint(equalTo: bar.centerYAnchor),
            line.leadingAnchor.constraint(equalTo: bar.leadingAnchor), line.trailingAnchor.constraint(equalTo: bar.trailingAnchor),
            line.bottomAnchor.constraint(equalTo: bar.bottomAnchor), line.heightAnchor.constraint(equalToConstant: 1 / UIScreen.main.scale),
        ])
        return bar
    }

    @objc private func switchHub() { close("switch") }

    /// The hub's colour as a round dot: the menu's icon and the strip's (nil: none, as before the colours).
    private static func dot(_ color: HubColor?, size: CGFloat = 12) -> UIImage? {
        guard let c = color else { return nil }
        let ui = UIColor(red: CGFloat(c.red) / 255, green: CGFloat(c.green) / 255, blue: CGFloat(c.blue) / 255, alpha: 1)
        return UIGraphicsImageRenderer(size: CGSize(width: size, height: size)).image { _ in
            ui.setFill()
            UIBezierPath(ovalIn: CGRect(x: 0, y: 0, width: size, height: size)).fill()
        }.withRenderingMode(.alwaysOriginal)
    }

    /// This hub's own colour, from the shell's list of hubs.
    private var ownColor: HubColor? { hubs.first { $0.id == hub.id }?.color }

    /// The hubs of this phone, the current one ticked, and "Add a hub": another one closes this window for its own
    /// ("switch:<id>", the shell opens it), "Add a hub" for the scanner ("add"). nil when the shell sent no list (an
    /// earlier one): the press leaves for the list of hubs.
    private func hubsMenu() -> UIMenu? {
        guard !self.hubs.isEmpty else { return nil }
        let hubs = self.hubs.map { h in
            UIAction(title: h.name.isEmpty ? h.id : h.name, image: Self.dot(h.color), state: h.id == hub.id ? .on : .off) { [weak self] _ in
                if h.id != self?.hub.id { self?.close("switch:\(h.id)") }
            }
        }
        let add = UIAction(title: LoadingView.text("add_hub"), image: UIImage(systemName: "plus")) { [weak self] _ in
            self?.close("add")
        }
        return UIMenu(children: [UIMenu(options: .displayInline, children: hubs), add])
    }

    // ---- the page's own switcher: its button sends its rectangle (CSS pixels of the viewport, the web view's points)

    private lazy var menuAnchor: UIButton = {
        let b = UIButton(type: .custom)
        b.isAccessibilityElement = false
        b.showsMenuAsPrimaryAction = true
        view.insertSubview(b, at: 0)   // under the page: only the menu's place, never a tap of the person's
        return b
    }()

    /// A press of the page's button: the menu of hubs at it. Only from the main frame of the hub's own page.
    fileprivate func pageAsked(_ message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, Self.origin(message.frameInfo.securityOrigin) == origins.origins.first,
              loading.stage == .ready else { return }
        guard let menu = hubsMenu() else { return close("switch") }
        var r = CGRect(x: 0, y: 0, width: 44, height: 44)
        if let s = message.body as? String, let o = try? JSONSerialization.jsonObject(with: Data(s.utf8)) as? [String: Any] {
            let n = { (k: String) in CGFloat((o[k] as? NSNumber)?.doubleValue ?? 0) }
            r = CGRect(x: n("x"), y: n("y"), width: max(n("w"), 1), height: max(n("h"), 1))
        }
        let b = menuAnchor
        b.frame = Self.anchor(web.convert(r, to: view), in: view.bounds)
        b.menu = menu
        if #available(iOS 17.4, *) { b.performPrimaryAction() }   // the channel exists only there (pageMenus)
    }

    /// A menu opens from code only since iOS 17.4 (performPrimaryAction): before it the page gets no channel and the
    /// window keeps its strip, whose own menu works there.
    static var pageMenus: Bool {
        if #available(iOS 17.4, *) { return true }
        return false
    }

    /// The anchor of the menu: the page's rectangle inside the window; one that is (partly) outside it is clamped, one
    /// with nothing inside becomes a 44 pt square at the nearest point of the window.
    static func anchor(_ r: CGRect, in bounds: CGRect) -> CGRect {
        let cut = r.intersection(bounds)
        if !cut.isNull, !cut.isEmpty { return cut }
        let side = min(44, bounds.width, bounds.height)
        let x = min(max(r.isNull ? bounds.minX : r.minX, bounds.minX), bounds.maxX - side)
        let y = min(max(r.isNull ? bounds.minY : r.minY, bounds.minY), bounds.maxY - side)
        return CGRect(x: x, y: y, width: side, height: side)
    }

    /// An origin as the window compares it with the hub's (`scheme://host:port`, the default port written out).
    static func origin(_ o: WKSecurityOrigin) -> String {
        "\(o.protocol)://\(o.host):\(o.port == 0 ? (o.protocol == "https" ? 443 : 80) : o.port)"
    }

    #if DEBUG
    private var watch: NSKeyValueObservation?
    private let born = Date()
    #endif
    private(set) var loading: LoadingView!
    var onRetry: ((String) -> Void)?
    /// The page's process ended while the window was hidden: the plugin ends the window (it is not brought back unseen).
    var onGone: ((String) -> Void)?
    /// The phone's hubs for the strip's list: given again each time the shell shows the window — a hub added meanwhile may
    /// bring the strip back (the page's last answer decides it again).
    var hubs: [Hub.Entry] {
        didSet { if let s = stripSeen, isViewLoaded { strip(pageHasHubs: s.hubs, pageSwitches: s.switches) } }
    }
    private var stripSeen: (hubs: Bool, switches: Bool)?

    /// The page is there when its own document finished with its styles in (not a page the proxy answered with an
    /// error, not a blank one): the loading screen goes. A debug build also logs how fast it came (the e2e measures the
    /// channel with it): ms from the window to the page's DOMContentLoaded and load.
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard webView === web else {   // Files' sheet: its page is there, its spinner goes
            if webView === filesWeb { filesSpin?.stopAnimating() }
            return
        }
        if hub.direct, loading.stage == .loading, LinkPolicy.origin(webView.url?.absoluteString) != LinkPolicy.origin(hub.web) {
            loading.ready()   // a hub by address: its sign-in page is another origin; the window shows it
            return
        }
        if forgetForm, LinkPolicy.origin(webView.url?.absoluteString) == LinkPolicy.origin(hub.web) {
            forgetForm = false
            historyFloor = webView.backForwardList.backList.count   // the form and its tries: behind the floor
        }
        if LinkPolicy.origin(webView.url?.absoluteString) == LinkPolicy.origin(hub.web) {
            // the page's own viewport says whether it keeps the safe area itself (viewport-fit=cover): then the window
            // reaches the screen's edges, else it stays inside the safe area (a hub of an earlier version); its own
            // switcher of hubs (meta hub-app-switcher "page") takes the strip away, an earlier hub's page keeps it. Every
            // document of the hub decides them, also one after a sign-in the window already shows; the loading steps run
            // only while it loads
            let js = "JSON.stringify([document.styleSheets.length, "
                + "(document.querySelector('meta[name=viewport]') || {}).content || '', "
                + "document.documentElement.classList.contains('app-switch'), "
                + "(document.querySelector('meta[name=hub-app-switcher]') || {}).content || ''])"
            webView.evaluateJavaScript(js) { [weak self] v, _ in
                guard let self, let s = v as? String, let a = try? JSONSerialization.jsonObject(with: Data(s.utf8)) as? [Any],
                      a.count == 4, (a[0] as? Int ?? 0) > 0 else { return }
                self.edges(!Self.onMac && (a[1] as? String ?? "").contains("viewport-fit=cover"))
                self.strip(pageHasHubs: a[2] as? Bool == true, pageSwitches: Self.pageMenus && (a[3] as? String) == "page")
                guard self.loading.stage == .loading else { return }
                self.loading.waitingState()
                self.waitForState(since: Date())
            }
        }
        #if DEBUG
        let since = Int(Date().timeIntervalSince(born) * 1000)
        let js = "(() => { const n = performance.getEntriesByType('navigation')[0] || {}; return JSON.stringify({dcl: "
            + "Math.round(n.domContentLoadedEventEnd || 0), load: Math.round(n.loadEventEnd || 0), "
            + "resources: performance.getEntriesByType('resource').length}); })()"
        webView.evaluateJavaScript(js) { v, _ in NSLog("HubTiming window %d ms page %@", since, (v as? String) ?? "{}") }
        #endif
    }

    /// How long the hub's first state may take after its page (a big hub's is megabytes through the channel).
    static let stateFor: TimeInterval = 45
    /// The page's own mark of its first state: "ok" — the list is drawn from the hub's first snapshot (html[data-snap]
    /// is "1"; the connection mark goes on earlier, when the stream opens, seconds before the snapshot on a big hub);
    /// a page that has the attribute but not its value yet is still waiting ("wait", or "off" — the stream failed and
    /// the page tries again). A page of an earlier hub has no attribute at all (a page of this one has it empty from
    /// its start): for it the connection mark is all there is — "ok" by it. "old" — no #conn: nothing to wait for.
    /// A page of this hub says it all itself, html[data-hub-state] (mobile/PAGE-CONTRACT.md: on, empty, from its first
    /// paint — "wait"; a word this build does not know is a page that is there, "ok"); the marks above are read only for
    /// a page without it, an earlier hub's.
    static let stateProbe = "(() => { const h = document.documentElement.getAttribute('data-hub-state');"
        + " if (h !== null) return h === '' ? 'wait' : ['off', 'cached', 'signin'].includes(h) ? h : 'ok';"
        + " if (document.querySelector('form[action=\"/signin\"]')) return 'signin';"
        + " const d = document.querySelector('#conn .dot'); if (!d) return 'old';"
        + " if (document.documentElement.classList.contains('from-cache')) return 'cached';"
        + " const s = d.dataset.s || 'wait', r = document.documentElement;"
        + " if (!r.hasAttribute('data-snap')) return s === 'ok' || s === 'warn' ? 'ok' : s;"
        + " return r.dataset.snap === '1' ? 'ok' : s === 'off' ? 'off' : 'wait'; })()"
    /// The page drew the hub as last seen (appcache.js): its state "cached"; an earlier hub's page — html.from-cache.
    static let keptProbe = "(() => { const r = document.documentElement, h = r.getAttribute('data-hub-state');"
        + " return h !== null ? h === 'cached' : r.classList.contains('from-cache'); })()"

    /// The page has drawn its first screen: its scripts run (html[data-snap] is on, empty until the first snapshot) and its
    /// list shows something: the list's skeleton on the screen (#sk-list laid out, its ancestors shown too — not a chat
    /// opened by a link or a push over a hidden list — and fully there: an earlier hub fades it in after 300 ms) or, a
    /// page without one (Classic, a wider window, a chat), the list from the first snapshot (data-snap "1"). Before it the
    /// window's ground covers an empty list with no sign of loading. The "Hub ▾" row of a page that switches hubs itself
    /// comes with the first snapshot over the same skeleton, as in a browser: it is not waited for (shell/skeleton.json is
    /// measured from that page before it). As the Android window's DRAWN_PROBE.
    static let drawnProbe = "(() => { const r = document.documentElement; if (!r.hasAttribute('data-snap')) return false;"
        + " if (r.dataset.snap === '1') return true; const k = document.getElementById('sk-list');"
        + " return !!k && k.getClientRects().length > 0 && getComputedStyle(k).opacity === '1'; })()"

    /// The window's ground stays until the page has drawn its first screen (then the page's skeleton shows), the watch
    /// until the page shows the hub's state, not only its files; in stateFor — why not.
    private func waitForState(since: Date) {
        guard loading.stage == .state else { return }
        web.evaluateJavaScript("[" + Self.stateProbe + ", " + Self.drawnProbe + "]") { [weak self] v, _ in
            guard let self, self.loading.stage == .state else { return }
            let a = v as? [Any] ?? []
            let s = a.first as? String ?? ""
            if a.count > 1, a[1] as? Bool == true, self.loading.covering { self.loading.drawn() }   // once: the ground goes
            // "cached": the hub as last seen, drawn from the page's own store while its stream is on its way (appcache.js)
            // "signin": the hub's own sign-in form (its page's password) — shown, nothing to wait for
            if s == "ok" || s == "old" || s == "cached" || s == "signin" {
                NSLog("HubTiming state %d ms", Int(Date().timeIntervalSince(since) * 1000))
                self.loading.ready()
                self.refreshEdge()
                #if DEBUG
                // e2e (HUB_E2E_FILES_LINK): a link into Files as the page makes them (target=_blank), big and on top —
                // the test presses it whatever a theme does with the page's own small ones
                if ProcessInfo.processInfo.environment["HUB_E2E_FILES_LINK"] == "1" {
                    self.web.evaluateJavaScript("(() => { const a = document.createElement('a');"
                        + " a.href = window.__hubFilesOrigin + '/'; a.target = '_blank'; a.rel = 'noopener';"
                        + " a.textContent = 'Open Files (e2e)'; a.style.cssText = 'position:fixed;left:0;right:0;"
                        + "top:40%;z-index:99999;padding:24px;background:#ff0;color:#000;font:20px sans-serif';"
                        + " a.addEventListener('click', () => setTimeout(() => a.remove(), 0));"
                        + " document.body.append(a); return 1; })()")
                }
                #endif
            } else if Date().timeIntervalSince(since) > Self.stateFor {
                NSLog("HubWindow state not in %d s (%@)", Int(Self.stateFor), s)
                self.loading.failed("state")
            } else {
                // looked at often until the first screen is drawn (the ground is over it), then as before
                let next: TimeInterval = self.loading.covering ? 0.05 : 0.25
                DispatchQueue.main.asyncAfter(deadline: .now() + next) { [weak self] in self?.waitForState(since: since) }
            }
        }
    }

    /// The scripts before the page, both only write: where its Files live (window.__hubFilesOrigin, in the page's own
    /// world, read-only), and the fold (§5.3) in a world of its own the page cannot reach.
    private func scripts() {
        let c = web.configuration.userContentController
        c.removeAllUserScripts()
        if let f = hub.files.flatMap({ LinkPolicy.origin($0) }) {
            let value = f.hasSuffix(":80") ? String(f.dropLast(3)) : f
            c.addUserScript(WKUserScript(
                source: "Object.defineProperty(window,'__hubFilesOrigin',{value:\(Self.quote(value)),writable:false});",
                injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        // the name this phone gave the hub, for the page's own switcher (sidebar.js appSwitch)
        let name = hub.name.isEmpty ? hub.id : hub.name
        c.addUserScript(WKUserScript(
            source: "Object.defineProperty(window,'__hubAppName',{value:\(Self.quote(name)),writable:false});",
            injectionTime: .atDocumentStart, forMainFrameOnly: true))
        // ... and the colour it gave the hub (HubColor: "#rrggbb" only, none from an earlier shell): the dot before the name
        if let color = ownColor {
            c.addUserScript(WKUserScript(
                source: "Object.defineProperty(window,'__hubAppColor',{value:\(Self.quote(color.hex)),writable:false});",
                injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        c.addUserScript(WKUserScript(source: Fold.write(fold, guardTop: true), injectionTime: .atDocumentStart,
                                     forMainFrameOnly: true, in: Self.foldWorld))
    }

    /// The page's one channel to the window: a press of its own switcher (pageAsked). Held weakly: the controller of
    /// the scripts keeps its handler.
    private final class SwitchChannel: NSObject, WKScriptMessageHandler {
        weak var window: HubWindow?
        init(_ w: HubWindow) { window = w }
        func userContentController(_ c: WKUserContentController, didReceive message: WKScriptMessage) {
            window?.pageAsked(message)
        }
    }

    /// One JavaScript string literal of a text, JSON-encoded: a quote, a backslash or a line break in a hub's name cannot
    /// end the literal and break the script.
    static func quote(_ s: String) -> String {
        guard let d = try? JSONSerialization.data(withJSONObject: s, options: [.fragmentsAllowed]),
              let q = String(data: d, encoding: .utf8) else { return "\"\"" }
        return q
    }

    /// The page: loaded (again after "Try again").
    func start() {
        loading.loading()
        guard let secret = hub.launchSecret else {
            load(hub.start)
            return
        }
        // the proxy's launch secret, in this hub's own cookie store, for 127.0.0.1 (both its ports) — before the first
        // request
        var p: [HTTPCookiePropertyKey: Any] = [.domain: "127.0.0.1", .path: "/", .name: ProxyRules.cookie, .value: secret,
                                               HTTPCookiePropertyKey("HttpOnly"): "TRUE"]
        p[.sameSitePolicy] = HTTPCookieStringPolicy.sameSiteStrict
        guard let cookie = HTTPCookie(properties: p) else { return close("failed") }
        web.configuration.websiteDataStore.httpCookieStore.setCookie(cookie) { [weak self] in
            guard let self else { return }
            self.load(self.hub.start)
        }
    }

    private var safeEdges: [NSLayoutConstraint] = []
    private var fullEdges: [NSLayoutConstraint] = []

    /// The window to the screen's edges (the page keeps the safe area itself) or inside the safe area; remembered for
    /// this hub, so that its next window opens the same way before its page says it.
    func edges(_ full: Bool) {
        NSLayoutConstraint.deactivate(full ? safeEdges : fullEdges)
        NSLayoutConstraint.activate(full ? fullEdges : safeEdges)
        // a Mac keeps no word of its own: what the page last asked of a phone window stays for the phone's next one
        if !Self.onMac { UserDefaults.standard.set(full, forKey: "hub.edges.\(hub.id)") }
    }

    /// The page already here, to a session or its question (a push's tap while this hub is open): the page's own hash
    /// change, nothing reloaded.
    func go(_ to: String) {
        guard LinkPolicy.matches(to, #"^s/[A-Za-z0-9._-]{1,80}(/q\d{1,9})?$"#) else { return }
        web.evaluateJavaScript("location.hash = " + Self.quote("#/" + to))
    }

    private func load(_ s: String) {
        guard let u = URL(string: s) else { return }
        web.load(URLRequest(url: u))
    }

    // ---- Files over the page (the owner, 08.12: "how do I get back from Files"): a link of the page took the window
    // to Files' own address, the hub's page gone, no way back in sight. Now Files opens in a sheet of its own — its own
    // web view on the hub's store (its cookies, the proxy's launch secret), the title "Files", a close button and the
    // swipe down; the hub's page stays underneath as it was, its stream and its place kept

    private(set) var filesWeb: WKWebView?
    private weak var filesSpin: UIActivityIndicatorView?

    private func isFiles(_ u: URL?) -> Bool {
        guard let f = hub.files.flatMap({ LinkPolicy.origin($0) }), let s = u?.absoluteString else { return false }
        return LinkPolicy.origin(s) == f
    }

    /// An address of the hub's: Files in their sheet, the page's own in the window (the sheet closed).
    private func openHub(_ u: URL) {
        if isFiles(u) { return openFiles(u) }
        if filesWeb != nil { closeFiles() }
        web.load(URLRequest(url: u))
    }

    func openFiles(_ u: URL) {
        NSLog("HubWindow Files: %@", filesWeb == nil ? "a sheet" : "in the sheet")
        if let w = filesWeb {
            filesSpin?.startAnimating()
            w.load(URLRequest(url: u))
            return
        }
        let w = WKWebView(frame: .zero, configuration: web.configuration)
        w.navigationDelegate = self
        w.uiDelegate = self
        w.allowsLinkPreview = false
        w.allowsBackForwardNavigationGestures = true   // Files' own history by the edge swipe, as in Safari
        w.isOpaque = false
        w.backgroundColor = view.backgroundColor
        w.scrollView.backgroundColor = view.backgroundColor
        #if DEBUG
        w.isInspectable = true
        #endif
        let page = UIViewController()
        page.view = w
        // until Files' page is there (through the channel it takes a moment): a spinner, not a blank sheet
        let spin = UIActivityIndicatorView(style: .medium)
        spin.color = LoadingView.accent
        spin.startAnimating()
        spin.hidesWhenStopped = true
        spin.translatesAutoresizingMaskIntoConstraints = false
        w.addSubview(spin)
        NSLayoutConstraint.activate([spin.centerXAnchor.constraint(equalTo: w.centerXAnchor),
                                     spin.centerYAnchor.constraint(equalTo: w.centerYAnchor)])
        filesSpin = spin
        page.title = LoadingView.text("files_title")
        let close = UIBarButtonItem(systemItem: .close, primaryAction: UIAction { [weak self] _ in self?.closeFiles() })
        close.accessibilityLabel = LoadingView.text("files_back")
        close.accessibilityIdentifier = "files-close"
        page.navigationItem.rightBarButtonItem = close
        let sheet = UINavigationController(rootViewController: page)
        sheet.modalPresentationStyle = .pageSheet
        sheet.sheetPresentationController?.prefersGrabberVisible = true
        sheet.presentationController?.delegate = self   // a swipe down closes it too
        filesWeb = w
        w.load(URLRequest(url: u))
        present(sheet, animated: true)
    }

    /// Files' sheet swiped down.
    func presentationControllerDidDismiss(_ presentationController: UIPresentationController) {
        closeFiles()
    }

    func closeFiles() {
        guard let w = filesWeb else { return }
        filesWeb = nil
        lost.remove(ObjectIdentifier(w))
        w.stopLoading()
        w.navigationDelegate = nil
        w.uiDelegate = nil
        if presentedViewController != nil { dismiss(animated: true) }
    }

    /// The page and Files end here, the window stays until the shell closes it: no script of theirs runs on, no
    /// request of theirs goes to the loopback ports (the proxy lost one of them, HubViewPlugin.lost).
    func halt() {
        closeFiles()
        lost.removeAll()   // nothing is brought back into a window whose proxy is gone
        web?.navigationDelegate = nil   // the blank below goes without the page's navigation policy
        web?.uiDelegate = nil
        web?.stopLoading()
        web?.loadHTMLString("", baseURL: nil)
    }

    @objc private func edgeSwipe(_ g: UIScreenEdgePanGestureRecognizer) {
        switch g.state {
        case .began:
            // ask the page while the finger is still on its way, where the finger first touched: a page that moves the screen
            // itself from there says so (EdgeBack); the header, the field, a right-to-left page's left edge: the page's own back
            // (the "‹" motion) while the page has one, the app's own only where it has none
            edgePage = nil
            edgeUp = false
            guard loading.stage == .ready, let web else { edgePage = .absent; return }
            let at = g.location(in: web), moved = g.translation(in: web)
            web.evaluateJavaScript(EdgeBack.ask(x: Double(at.x - moved.x), y: Double(at.y - moved.y))) { [weak self] answer, _ in
                guard let self else { return }
                let page = EdgeBack.Page(answer)
                self.edgePage = page
                // the answer is fresh: the recognizer's way beside the page's touches follows it, not only the last change of the address
                self.pageHasBack = page != .absent
                self.edgeGesture?.cancelsTouchesInView = !self.pageHasBack
                if self.edgeUp { self.edgeEnd() }   // the finger was up before the answer came
            }
        case .ended:
            edgeUp = true
            if edgePage != nil || loading.stage != .ready { edgeEnd() }
            refreshEdge()
        case .cancelled, .failed:
            edgePage = nil
            refreshEdge()
        default:
            break
        }
    }

    private func edgeEnd() {
        let takes = edgePage
        edgePage = nil
        perform(EdgeBack.act(page: takes, ready: loading.stage == .ready, canGoBack: canGoBack))
    }

    /// A step back in the page's history — none to the hub's sign-in form and its tries once it let the phone in
    var canGoBack: Bool { web.canGoBack && web.backForwardList.backList.count > historyFloor }
    /// the entries before the hub's page that came after its sign-in (WKWebView cannot clear its history)
    private var historyFloor = 0
    private var forgetForm = false

    /// The hub's sign-in form let the phone in (its 303 to the page): once the page is there, back from it leaves for
    /// the list, not to the form or its wrong tries.
    func signedIn() { forgetForm = true }

    private func perform(_ act: EdgeBack.Act) {
        switch act {
        case .nothing: break
        case .close: close("back")
        case .goBack: web.goBack()
        // the page has a back but its strip is not under the finger (the header, the field, a page not yet drawn): the "‹"'s own
        // motion; never the window's close or a step of the history behind the page's back. The page says whether it could (a
        // window of its own may be open over it): if not, the app's own back, as for a page with none
        case .pageBack:
            web.evaluateJavaScript(EdgeBack.pageBack) { [weak self] answer, _ in
                guard let self, self.web != nil else { return }
                self.perform(EdgeBack.afterPageBack(answer, canGoBack: self.canGoBack))
            }
        }
    }

    /// Ask the page whether it has a back from where it stands, and let the recognizer be the page's companion or the app's own.
    private func refreshEdge() {
        guard loading.stage == .ready, let web else { return }
        web.evaluateJavaScript(EdgeBack.ask) { [weak self] answer, _ in
            guard let self else { return }
            self.pageHasBack = (answer as? Bool) == true
            self.edgeGesture?.cancelsTouchesInView = !self.pageHasBack
        }
    }

    // beside the page's own touches and its scrolling, only while the page has a back to move (else the app's back, alone)
    func gestureRecognizer(_ g: UIGestureRecognizer, shouldRecognizeSimultaneouslyWith other: UIGestureRecognizer) -> Bool { pageHasBack }

    /// The person (or the shell) leaves the window: off the screen, and the plugin decides whether it lives on hidden (a
    /// page that is there: shown again as it was, `shownAgain()`) or ends (`destroy()`).
    func close(_ why: String) {
        guard closedWhy == nil else { return }
        closedWhy = why
        closeFiles()
        willMove(toParent: nil)
        view.removeFromSuperview()
        removeFromParent()
        onClosed?(hub.id, why)
    }

    /// Back on the screen (the plugin added it again): it may be left again.
    func shownAgain() { closedWhy = nil }

    /// The window ends: off the screen if it was there, nothing of its page runs on.
    func destroy() {
        if closedWhy == nil {
            closedWhy = "ended"
            closeFiles()
            willMove(toParent: nil)
            view.removeFromSuperview()
            removeFromParent()
        }
        if Self.pageMenus { web?.configuration.userContentController.removeScriptMessageHandler(forName: "hubSwitch", contentWorld: .page) }
        web?.stopLoading()
        web?.navigationDelegate = nil
        web?.uiDelegate = nil
    }

    private func openExternal(_ url: URL) {
        guard LinkPolicy.externalOk(url.absoluteString) else { return }
        UIApplication.shared.open(url)
    }

    // ---- the fold

    private func foldChanged(_ s: Fold.State?) {
        guard s != fold else { return }
        fold = s
        scripts()   // the next page has it before its first paint
        if LinkPolicy.origin(web.url?.absoluteString) == origins.origins.first {
            web.evaluateJavaScript(Fold.write(s, guardTop: false), in: nil, in: Self.foldWorld, completionHandler: nil)
        }
    }

    // ---- navigation

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let url = action.request.url?.absoluteString
        let main = action.targetFrame?.isMainFrame ?? true
        // "Hubs" in the page's ☰ menu: back to the list of hubs, as the edge swipe goes — from the hub's own page only (a
        // frame of it, a sheet of Files or another origin ask nothing of the window)
        if LinkPolicy.isHubsLink(url) {
            if main, webView === web, LinkPolicy.isHub(webView.url?.absoluteString, origins) { close("switch") }
            decisionHandler(.cancel)
            return
        }
        // a hub by address follows other origins in the window only as a browser follows a sign-in (Cloudflare Access): a
        // redirect, or a page that is already not the hub's; a link the person taps on the hub's own page to another
        // origin goes to the system browser (no look-alike page under the hub's name)
        let signIn = hub.direct && main && Self.isWebUrl(url)
            && (action.navigationType != .linkActivated || LinkPolicy.origin(webView.url?.absoluteString) != LinkPolicy.origin(hub.web))
        switch signIn ? "allow" : LinkPolicy.navigation(url, origins, mainFrame: main) {
        case "allow":
            // the page's window to Files: Files in their sheet; Files' sheet to the page: the window, the sheet closed
            if main, !action.shouldPerformDownload, let u = action.request.url,
               webView === web ? isFiles(u) : (webView === filesWeb && !isFiles(u)) {
                decisionHandler(.cancel)
                openHub(u)
                return
            }
            decisionHandler(action.shouldPerformDownload ? .download : .allow)
        case "external":
            if let u = action.request.url { openExternal(u) }
            decisionHandler(.cancel)
        default:
            decisionHandler(.cancel)
        }
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        let disposition = (response.response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Disposition") ?? ""
        if disposition.lowercased().hasPrefix("attachment") || !response.canShowMIMEType {
            decisionHandler(LinkPolicy.isHub(response.response.url?.absoluteString, origins) ? .download : .cancel)
        } else {
            decisionHandler(.allow)
        }
    }

    // ---- a page that is gone. iOS takes a web view's process from an app in the background, and the page's reload then
    // goes to the proxy's listeners — closed on the way into the background (LoopbackProxy.suspend) and opened again only
    // when the app is back in front: the reload is refused, and nothing tried it again — the window stayed on a page that
    // was not there (an empty list that nothing answers) until the app was quit. Now a page that could not be brought
    // back waits in `lost` and `revive()` brings it, when the plugin says the proxy listens again.

    /// The proxy's listeners are up: false from the background until the plugin has them again. A hub by address has none to lose.
    private(set) var reachable = true
    private var lost = Set<ObjectIdentifier>()

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        NSLog("HubWindow page process ended (reachable %d)", reachable ? 1 : 0)
        if webView === web, view.window == nil, closedWhy != nil {   // a hidden window: it ends, not brought back unseen
            onGone?(hub.id)
            return
        }
        lost.insert(ObjectIdentifier(webView))
        if reachable || hub.direct { bringBack(webView) }
    }

    /// A page whose load was refused outright (the loopback port was not listening): it will not come by itself.
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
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
        guard webView === web || webView === filesWeb else { return }
        // a page already on screen stays when a later load fails (a tapped link that timed out): only a window with no page
        // of its own, or a refusal while the listeners are closed (the reload of a page whose process ended), is lost
        if webView.url == nil || !reachable { lost.insert(ObjectIdentifier(webView)) }
    }

    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        lost.remove(ObjectIdentifier(webView))   // a page is there
        // the hub as last seen (appcache.js) is drawn by the page's own script, long before its load — which waits for
        // every picture and icon through the channel: the loading screen goes as soon as the page has drawn it
        if webView === web, loading.stage == .loading, LinkPolicy.origin(webView.url?.absoluteString) == LinkPolicy.origin(hub.web) {
            keptShown(since: Date())
        }
        // the page brought back: its document came, its files are given their own time now
        if webView === web, backWatching, loading.stage == .loading {
            backGen += 1
            backWatch(gen: backGen)
        }
        // the new document came: its state is looked for now (anew: the wait for the document is over)
        if webView === web, loading.stage == .ready, navigation === againNav {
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

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        guard webView === web, loading.stage == .ready, !hub.direct,
              LinkPolicy.origin(webView.url?.absoluteString) == LinkPolicy.origin(hub.web) else { return }
        againNav = navigation
        againGen += 1
        stateAgain(since: Date(), gen: againGen, committed: false)
    }

    /// Looked at every half second (the next look does not wait for this one's answer: a page whose process hangs
    /// answers nothing), counted in looks, not by the clock: a suspended app looks at nothing, and its time in the
    /// background is not the page's. Before the document (`committed` false) only the time runs; after it, the page's
    /// mark — once the document is parsed ("old" before it only means its #conn is not there yet).
    private func stateAgain(since: Date, gen: Int, committed: Bool, looks: Int = 0) {
        guard gen == againGen, loading.stage == .ready, let web else { return }
        if Double(looks) * 0.5 > Self.stateFor {
            NSLog("HubWindow %@ not in %d s in a window already shown", committed ? "state" : "document", Int(Self.stateFor))
            againGen += 1
            return loading.failed("state")
        }
        if committed {
            web.evaluateJavaScript("document.readyState === 'loading' ? 'parsing' : " + Self.stateProbe) { [weak self] v, _ in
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

    /// How long the page's kept screen is looked for before its load (then the load decides).
    static let keptFor: TimeInterval = 15

    private func keptShown(since: Date) {
        guard loading.stage == .loading, Date().timeIntervalSince(since) < Self.keptFor else { return }
        web.evaluateJavaScript(Self.keptProbe) { [weak self] v, _ in
            guard let self, self.loading.stage == .loading else { return }
            if v as? Bool == true {
                NSLog("HubTiming kept screen %d ms", Int(Date().timeIntervalSince(since) * 1000))
                self.loading.ready()
                self.refreshEdge()
            } else {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { [weak self] in self?.keptShown(since: since) }
            }
        }
    }

    /// The hub's page as last seen in this window, with its #route (a plugin's view, a chat).
    private var lastPage: URL?

    private var backGen = 0
    private var backWatching = false

    /// The page brought back loads under the loading screen, where the shown window's watch (stateAgain) does not look:
    /// its document not there in stateFor, or its files not in stateFor after it (as stateAgain gave them) — "Try again",
    /// never a loading screen for good. Counted in looks, as there (a suspended app's time in the background is not the
    /// page's); its document's commit starts the count anew; once its files are in, waitForState's own time runs.
    private func backWatch(gen: Int, looks: Int = 0) {
        guard gen == backGen else { return }
        guard loading.stage == .loading else { backWatching = false; return }
        if Double(looks) * 0.5 > Self.stateFor {
            NSLog("HubWindow page brought back not in %d s", Int(Self.stateFor))
            backGen += 1
            backWatching = false
            return loading.failed("state")
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in self?.backWatch(gen: gen, looks: looks + 1) }
    }

    private func bringBack(_ w: WKWebView) {
        NSLog("HubWindow bringing the page back")
        // the hub's own page, shown when iOS took its process: the window's loading screen over it, as at the open (not
        // a white window for seconds), and the page where it was — a reload alone opened the hub's start, its view lost
        if w === web, let page = lastPage {
            if loading.stage == .ready {
                loading.again()
                backGen += 1
                backWatching = true
                backWatch(gen: backGen)
            }
            w.load(URLRequest(url: page))
        } else if w.url != nil {
            w.reload()
        } else if w === web {   // a web view that lost its process before its first page has nothing to reload
            start()   // as at the open: its cookie, its loading state
        }
    }

    /// The app left the front, its proxy closed its listeners (the plugin tells): a page that dies now waits.
    func unreachable() { if !hub.direct { reachable = false } }

    /// The app is back in front and the proxy listens again: a page that was lost meanwhile (its process ended, its
    /// load refused) is brought back now.
    func revive() {
        reachable = true
        for w in [web, filesWeb].compactMap({ $0 }) where lost.contains(ObjectIdentifier(w)) { bringBack(w) }
    }

    /// A page address a window of a hub by address follows: any http or https one (a browser tab's way).
    static func isWebUrl(_ url: String?) -> Bool { url?.hasPrefix("http://") == true || url?.hasPrefix("https://") == true }

    // window.open: the hub's own address loads here, the rest — the system browser; an empty window ("Sign in to
    // Claude" opens one on the press and sets its address later) is a trampoline: its first address leaves
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        let url = action.request.url?.absoluteString
        #if DEBUG
        NSLog("HubWindow window.open %@ (%@)", LinkPolicy.windowOpen(url, origins), LinkPolicy.origin(url) ?? "-")
        #endif
        switch LinkPolicy.windowOpen(url, origins) {
        case "hub":
            if let u = action.request.url { openHub(u) }
            return nil
        case "external":
            if let u = action.request.url { openExternal(u) }
            return nil
        case "trampoline":
            let t = WKWebView(frame: .zero, configuration: configuration)
            let d = Trampoline { [weak self] u in
                guard let self else { return }
                switch LinkPolicy.windowOpen(u.absoluteString, self.origins) {
                case "hub": self.openHub(u)
                case "external": self.openExternal(u)
                default: break
                }
                self.trampolines.removeAll { $0.0 === t }
            }
            t.navigationDelegate = d
            trampolines.append((t, d))
            return t
        default:
            return nil
        }
    }

    final class Trampoline: NSObject, WKNavigationDelegate {
        let first: (URL) -> Void
        var done = false
        init(_ first: @escaping (URL) -> Void) { self.first = first }
        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            if let u = action.request.url, u.absoluteString != "about:blank", !done {
                done = true
                first(u)
            }
            decisionHandler(.cancel)
        }
    }

    // ---- the microphone: sound only, the hub's page only

    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        let ok = type == .microphone && frame.isMainFrame && Self.origin(origin) == origins.origins.first
        decisionHandler(ok ? .grant : .deny)
    }

    // ---- downloads: to a file of the app, then the system's share sheet ("Save to Files" among its actions)

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                  completionHandler: @escaping (URL?) -> Void) {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("downloads/\(UUID().uuidString)")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let name = suggestedFilename.replacingOccurrences(of: "/", with: "_")
        let to = dir.appendingPathComponent(name.isEmpty ? "download" : name)
        downloads[download] = to
        completionHandler(to)
    }

    func downloadDidFinish(_ download: WKDownload) {
        guard let file = downloads.removeValue(forKey: download) else { return }
        let share = UIActivityViewController(activityItems: [file], applicationActivities: nil)
        share.popoverPresentationController?.sourceView = view
        share.completionWithItemsHandler = { _, _, _, _ in try? FileManager.default.removeItem(at: file.deletingLastPathComponent()) }
        present(share, animated: true)
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        if let f = downloads.removeValue(forKey: download) { try? FileManager.default.removeItem(at: f) }
        // the error's domain and code only: its text names the file and the address (the system log, the audit 08.12)
        let e = error as NSError
        NSLog("HubWindow download failed: %@ %d", e.domain, e.code)
    }
}

/// The view the page lives in: it reads the active division region (a half-open iPhone Duo, §5.3) whenever UIKit says
/// the regions or the size changed, and reports the fold in its own points (the page's CSS pixels).
final class FoldView: UIView {
    var onChange: ((Fold.State?) -> Void)?

    override func updateConstraints() {
        report()
        super.updateConstraints()
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        report()
    }

    private func report() {
        var s: Fold.State? = nil
        if #available(iOS 27.1, *) {
            if let r = reservedRegions(kind: .division).first(where: { $0.isActive }) {
                s = Fold.state(regionX: r.frame.minX, y: r.frame.minY, width: r.frame.width, height: r.frame.height,
                               viewWidth: bounds.width, viewHeight: bounds.height)
            }
        }
        onChange?(s)
    }
}
