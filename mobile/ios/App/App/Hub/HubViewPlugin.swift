import Capacitor
import HubKit
import Network
import UIKit
import WebKit

/// The shell's handle on the hubs' windows: open(hub), close() and drop(hub); back come only events — "closed",
/// "failed" (the channel could not bring the page: its reason) and "revoked" (the hub no longer knows this phone). The
/// bridge lives only in the shell's own WebView: the hub's windows have none. The same contract as the Android plugin.
///
/// A window whose page is there lives on hidden when the person leaves it (Live): opened again — from the list, the
/// strip's menu, a push — it is shown as it was, with no hello and no loading. At most `live` windows live; the one shown
/// longest ago goes first, all hidden ones go when iOS warns of memory or takes their page's process.
///
/// A paired hub comes as {id: route, name, channel: {s, k}, ports: {web, files}}. A debug build also takes
/// channel.dial ("127.0.0.1:<port>", a local stand) and a plain loopback hub {id, name, web, files} without a channel.
@objc(HubViewPlugin)
public class HubViewPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "HubViewPlugin"
    public let jsName = "HubView"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "open", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "close", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "drop", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "launched", returnType: CAPPluginReturnPromise),
    ]

    /// The shell has started and shows its own screen (no hub opens by itself, a link asks first, a hub failed to open):
    /// the launch's skeleton over it goes.
    @objc func launched(_ call: CAPPluginCall) {
        DispatchQueue.main.async { [weak self] in
            (self?.bridge?.viewController as? HubBridgeController)?.uncover(fade: true)
            call.resolve()
        }
    }

    /// One hub's window and what serves it; `sig` — what it was opened with (another channel or address: opened anew).
    /// Its proxy's events come here (`LoopbackProxy.Events`), for this window only. All on the main thread.
    final class Live: LoopbackProxy.Events {
        let window: HubWindow
        var proxy: LoopbackProxy?
        let client: HubClient?
        let sig: String
        var pending: CAPPluginCall?
        var retry: (() -> Void)?
        /// the hello under way (a token of its ask), nil — none: answered, failed or out of its time
        var asking: UUID?
        /// the hello's limit beside a kept page: what it says at helloFor, if anything (main thread)
        var limit = HelloLimit()
        /// the window's refusal ("revoked", a changed key) is said once: the hello, the kept files' ask and the page's own
        /// requests may all meet it
        var told = false
        /// its proxy's ports are closed: they listen again only under a new launch secret (back)
        var shut = false
        weak var plugin: HubViewPlugin?
        var id: String { window.hub.id }
        var ready: Bool { window.loading.stage == .ready }
        /// its page is on its way: the first load, or a new one under the loading screen
        var coming: Bool { [.loading, .state].contains(window.loading.stage) }

        init(window: HubWindow, proxy: LoopbackProxy?, client: HubClient?, sig: String, plugin: HubViewPlugin) {
            self.window = window
            self.proxy = proxy
            self.client = client
            self.sig = sig
            self.plugin = plugin
        }

        // the page's own document could not come: a changed key is the list's to say (the window ends); the rest — no
        // network, no hub, a broken channel — the window's loading screen says, with "Try again"
        func failed(_ reason: String) {
            DispatchQueue.main.async { [weak self] in
                guard let self, let p = self.plugin, p.isLive(self) else { return }
                if reason == "key_changed" { return p.tell(self, "failed", reason) }
                self.window.loading.failed(reason)
            }
        }

        func revoked() {
            DispatchQueue.main.async { [weak self] in
                guard let self, let p = self.plugin else { return }
                p.tell(self, "revoked")
            }
        }

        func answered() {}

        func lost(_ proxy: LoopbackProxy) { plugin?.lost(proxy) }

        func signedIn() {
            DispatchQueue.main.async { [weak self] in
                guard let self, let p = self.plugin, p.isLive(self) else { return }
                p.signedIn(self)
            }
        }
    }

    /// by id; `order` — the ids in the order they were shown (the last shown last)
    private var live: [String: Live] = [:]
    private var order: [String] = []
    private var shown: Live?

    fileprivate func isLive(_ e: Live) -> Bool { live[e.id] === e }

    /// A window's refusal to the shell, once per window. On the main thread.
    fileprivate func tell(_ e: Live, _ event: String, _ reason: String? = nil) {
        guard !e.told else { return }
        e.told = true
        var data: [String: Any] = ["id": e.id]
        if let reason { data["reason"] = reason }
        notifyListeners(event, data: data)
    }

    /// Windows alive at once (the one shown and two hidden): each hub's page has a web content process of its own,
    /// some 80–150 MB with a long feed; three keep the app well inside an iPhone's limit while switching between the two
    /// or three hubs a person works with is instant.
    static let liveMost = 3
    /// The time the hub's hello may take: a hub that takes the connection and stays silent ends in "Try again".
    static let helloFor: TimeInterval = 30
    /// between the hellos asked again after an early failure beside a kept page
    static let againAfter: TimeInterval = 2

    override public func load() {
        PageHush.prepare()
        let c = NotificationCenter.default
        c.addObserver(forName: UIApplication.didEnterBackgroundNotification, object: nil, queue: .main) { [weak self] _ in
            guard let self else { return }
            self.away = true
            #if DEBUG
            if ProcessInfo.processInfo.environment["HUB_E2E_TAKE_LISTENERS"] == "1" {
                self.shown?.proxy?.takeListenersForTest()
                return
            }
            // e2e: the page reloads itself just as the person leaves (another version of the hub), its files on their way
            if let how = ProcessInfo.processInfo.environment["HUB_E2E_RELOAD_LEAVING"] { self.reloadForTest(kept: how == "1") }
            #endif
            for e in self.live.values { self.background(e) }
            #if DEBUG
            if let dir = ProcessInfo.processInfo.environment["HUB_E2E_KILL_PAGE"] { self.endPageForTest(dir) }
            #endif
        }
        c.addObserver(forName: UIApplication.willEnterForegroundNotification, object: nil, queue: .main) { [weak self] _ in
            guard let self else { return }
            self.foregrounds += 1   // a background's late close of the listeners is not done now (background())
            self.away = false
            if self.live.isEmpty { NSLog("HubProxy foreground: no window open") }
            for e in Array(self.live.values) { self.back(e) }
        }
        // iOS is short of memory: the hidden windows go (each has a web content process of its own), the shown one stays
        c.addObserver(forName: UIApplication.didReceiveMemoryWarningNotification, object: nil, queue: .main) { [weak self] _ in
            self?.trim(keep: 1)
        }
        // the phone's network (hub spec d3212826 §5.5): Wi-Fi or cable there or not, another one — the ways start over
        net.pathUpdateHandler = { [weak self] path in
            let on = path.status == .satisfied && (path.usesInterfaceType(.wifi) || path.usesInterfaceType(.wiredEthernet))
            let sig = "\(on) " + path.availableInterfaces.map(\.name).joined(separator: ",")
            DispatchQueue.main.async {
                guard let self, sig != self.netSig else { return }
                let first = self.netSig.isEmpty
                self.netSig = sig
                self.localLock.lock(); self.local = on; self.localLock.unlock()
                if !first {
                    for e in self.live.values {
                        e.client?.reset()
                        self.reroute(e)
                    }
                }
            }
        }
        net.start(queue: DispatchQueue(label: "hub-net"))
        DispatchQueue.main.async { [weak self] in self?.wipeLeft() }   // a store an earlier forgetting could not delete
    }

    #if DEBUG
    /// e2e (HUB_E2E_RELOAD_LEAVING): past the cache, its files are asked of the hub. "1" — a file that did not come is still
    /// found among the kept ones; "bare" — none is kept, as with the files of another version
    private func reloadForTest(kept: Bool) {
        guard let web = shown?.window.web else { return }
        if kept { _ = web.reloadFromOrigin(); return }
        web.configuration.websiteDataStore.removeData(
            ofTypes: [WKWebsiteDataTypeMemoryCache, WKWebsiteDataTypeDiskCache], modifiedSince: .distantPast) { _ = web.reloadFromOrigin() }
    }

    /// e2e (HUB_E2E_KILL_PAGE = the stand's folder): iOS takes the page's process from an app it keeps in the background;
    /// here the app ends it itself two seconds after it left the front (the proxy's listeners are closed by then), with
    /// WebKit's own test door, and leaves the mark `web-killed` in the folder when it is done
    private func endPageForTest(_ dir: String) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
            guard let w = self?.shown?.window.web else { return }
            for name in ["_killWebContentProcess", "_killWebContentProcessAndResetState"] {
                let sel = NSSelectorFromString(name)
                if w.responds(to: sel) {
                    _ = w.perform(sel)
                    FileManager.default.createFile(atPath: dir + "/web-killed", contents: Data())
                    return NSLog("HubE2E page process ended by the test (%@)", name)
                }
            }
            NSLog("HubE2E no way to end the page's process")
        }
    }
    #endif

    // ---- the direct way at home (hub spec d3212826 §5): the network, the label, the stream moved

    private let net = NWPathMonitor()
    private var netSig = ""
    private var local = false
    private let localLock = NSLock()

    private var onLocalNetwork: Bool { localLock.lock(); defer { localLock.unlock() }; return local }

    /// the page's stream to the way the proxy takes now, with no break: the keeper's connection (spec d3626933 §2.2) and
    /// the page's own (window.__hubReroute; a page following the keeper leaves it to the keeper)
    private func reroute(_ e: Live) {
        e.proxy?.reroute()
        DispatchQueue.main.async { [weak self] in
            guard let self, self.isLive(e) else { return }
            e.window.web?.evaluateJavaScript("window.__hubReroute && window.__hubReroute()", completionHandler: nil)
        }
    }

    /// a destination's way changed: the shell's list says how the hub is reached; the page direct now — the stream moves
    private func pathChanged(_ route: String, _ c: HubClient, files: Bool) {
        notifyListeners("path", data: ["id": route, "web": c.web.way.rawValue, "files": c.filesWay.way.rawValue,
                                       "allowed": !c.localNetworkDenied])
        if !files && c.web.way == .direct { DispatchQueue.main.async { [weak self] in self?.live[route].map { self?.reroute($0) } } }
    }

    static var debug: Bool {
        #if DEBUG
        return true
        #else
        return false
        #endif
    }

    @objc func open(_ call: CAPPluginCall) {
        DispatchQueue.main.async { [weak self] in self?.openNow(call) }
    }

    private func openNow(_ call: CAPPluginCall) {
        guard let id = call.getString("id"), !id.isEmpty else { return call.reject("bad hub", "bad_hub") }
        let name = call.getString("name") ?? ""
        let ch = call.getObject("channel")
        let address = call.getString("address")
        let sig = ch.map { "c \($0["s"] as? String ?? "") \($0["k"] as? String ?? "") \($0["dial"] as? String ?? "")" }
            ?? address.map { "a \($0)" } ?? "l \(call.getString("web") ?? "") \(call.getString("files") ?? "")"
        // its window alive (hidden, or this one): shown as it was, at the place asked
        if again(call, id: id, sig: sig) { return }
        if let ch { return openChannel(call, route: id, name: name, ch: ch, sig: sig) }
        // a hub by its own address: its page in the window as a browser would load it, no hello, no key, no proxy
        if let address { return openAddress(call, id: id, name: name, address: address, sig: sig) }
        // without a channel: only a debug build, only this phone's loopback
        let web = call.getString("web")
        let files = call.getString("files")
        guard Self.debug, LinkPolicy.origin(web)?.hasPrefix("http://127.0.0.1:") == true,
              files == nil || LinkPolicy.origin(files)?.hasPrefix("http://127.0.0.1:") == true else {
            return call.reject("bad hub", "bad_hub")
        }
        show(call, HubWindow.Hub(id: id, name: name, web: web!, files: files, launchSecret: nil, to: call.getString("to")),
             proxy: nil, client: nil, sig: sig)
    }

    /// A live window of this hub opened the same way: on the screen at once. -> false when there is none. One whose page is
    /// on its way (OpenAgain) is that window too: iOS takes the shell's web process together with the page's, the page is
    /// being brought back when the shell, started anew, opens its last hub — a second window over it loaded all of it twice.
    private func again(_ call: CAPPluginCall, id: String, sig: String) -> Bool {
        guard let e = live[id], e.sig == sig, let host = bridge?.viewController,
              OpenAgain.same(ready: e.ready, coming: e.coming,
                             asked: e.pending != nil, refused: e.told) else { return false }
        bringUp(e, in: host, hubs: hubsOf(call))
        if let to = call.getString("to") { e.window.go(to) }
        Pushes.clearHub(id)
        call.resolve(answer(e, updateApp: false))
        return true
    }

    private func answer(_ e: Live, updateApp: Bool) -> [String: Any] {
        var a: [String: Any] = ["id": e.id, "web": e.window.hub.web, "updateApp": updateApp]
        if let p = e.proxy { a["ports"] = ["web": p.webPort, "files": p.filesPort] }
        return a
    }

    /// http(s) and a host, nothing else of a link's (no user, no path): the origin the window loads.
    private func openAddress(_ call: CAPPluginCall, id: String, name: String, address: String, sig: String) {
        guard let c = URLComponents(string: address), let scheme = c.scheme?.lowercased(), scheme == "http" || scheme == "https",
              let host = c.host, !host.isEmpty, c.user == nil, c.password == nil, c.path.isEmpty || c.path == "/",
              c.query == nil, c.fragment == nil else { return call.reject("bad hub", "bad_hub") }
        let web = "\(scheme)://\(host.contains(":") ? "[\(host)]" : host)\(c.port.map { ":\($0)" } ?? "")"
        show(call, HubWindow.Hub(id: id, name: name, web: web, files: nil, launchSecret: nil, to: nil, direct: true),
             proxy: nil, client: nil, sig: sig)
    }

    static func dialPort(_ v: String?) -> Int?? {
        guard let v else { return .some(nil) }
        guard debug else { return .some(nil) }   // a release build never dials anything but the service
        guard v.hasPrefix("127.0.0.1:"), let p = Int(v.dropFirst(10)), (1...65535).contains(p) else { return nil }
        return .some(p)
    }

    private func openChannel(_ call: CAPPluginCall, route: String, name: String, ch: JSObject, sig: String) {
        guard let dial = Self.dialPort(ch["dial"] as? String) else { return call.reject("bad dial", "bad_hub") }
        guard let channel = try? Channel(route: route, s: ch["s"] as? String ?? "", pin: ch["k"] as? String ?? "",
                                         dialPort: dial) else {
            return call.reject("bad channel", "bad_hub")
        }
        let ports = call.getObject("ports")
        if let old = live[route] { end(old, "replaced") }   // its own ports again: the old proxy lets them go first
        let client = Self.client(channel)
        // the hub's two ways: the direct port at home its last hello named, until hello says again
        client.learned(Direct.read(Vault.get(route, "direct")))
        client.localNetwork = { [weak self] in self?.onLocalNetwork ?? false }
        client.changed = { [weak self, weak client] files in
            guard let self, let client else { return }
            self.pathChanged(route, client, files: files)
        }
        // the proxy and the window at once — the person sees the hub's name and "Connecting…" — then the hub's hello:
        // a hub too old, a phone unpaired, a changed key go back to the list; no network or no hub — the window says
        // so with "Try again"; an app below mobile_min opens the hub and is told to update. A hub whose page the phone
        // keeps (PageStore) starts its page at once, its hello beside: its refusals close the window all the same
        let store = HubWindow.keeps ? PageStore.of(route: route) : nil
        let data = HubWindow.keeps ? DataStore.of(route: route) : nil
        let p: LoopbackProxy
        do {
            // its events go to its window's Live, set right below (the proxy does not call before its first request)
            p = try LoopbackProxy(client: client, events: Self.placeholder, wantWeb: ports?["web"] as? Int ?? 0,
                                  wantFiles: ports?["files"] as? Int ?? 0, store: store, data: data)
        } catch {
            return call.reject("proxy: \(error)", "channel")
        }
        var hub = HubWindow.Hub(id: route, name: name, web: p.rules.localWeb, files: p.rules.localFiles,
                                launchSecret: p.secret, to: call.getString("to"))
        hub.data = data != nil
        let beside = store.map { $0.has("doc") && $0.has("i18n") } ?? false
        show(call, hub, proxy: p, client: client, sig: sig) { [weak self] e in
            p.events = e
            p.start()
            self?.hello(call, e, beside: beside)
        }
    }

    /// Back in front. Ports that were closed listen again only after the page's cookie has a new launch secret. Not there
    /// in time — the window goes anew, as when its ports are taken; the app left again before it — the next return does it all.
    private func back(_ e: Live) {
        guard let p = e.proxy else { return }
        guard e.shut else { return listen(e, p) }
        guard let s = p.renew() else { return lost(p) }
        let epoch = foregrounds
        var waits = true
        let once = { [weak self] (ok: Bool) in
            guard waits else { return }
            waits = false
            guard let self, self.foregrounds == epoch, !self.away, self.isLive(e) else { return }
            if ok { self.listen(e, p) } else { self.lost(p) }
        }
        e.window.admit(s) { once(true) }
        DispatchQueue.main.asyncAfter(deadline: .now() + PageHush.answerIn) { once(false) }
    }

    private func listen(_ e: Live, _ p: LoopbackProxy) {
        if !p.resume() { return lost(p) }   // its ports taken meanwhile: the window's origin is someone else's now
        e.shut = false
        e.window.revive()   // its pages may ask again; one whose process iOS took meanwhile comes back now
        // back from the background: the phone may have left home or come back — both ways start over
        e.client?.reset()
        reroute(e)
    }

    /// On the way to the background, in the time iOS gives: the page's last writes (its way out, spec d3626933 §2.3) still
    /// reach its own proxy, at least `lastWrites`, and the outbox's waiting words go (§2.4; what does not get there goes
    /// when the app is back) — then its pages go quiet (PageHush), the proxy's listeners close (suspend) and the app may be
    /// frozen: in this order, by what the pages answer and not by the clock. Back in front before that: nothing closes
    /// (resume() makes them anew).
    private func background(_ e: Live) {
        guard let p = e.proxy else { return }
        let epoch = foregrounds
        var task = UIBackgroundTaskIdentifier.invalid
        var done = false
        let finish = { [weak self] in
            guard !done else { return }
            done = true
            if let self, self.foregrounds == epoch, e.proxy === p {
                e.shut = true
                p.suspend()
                e.window.unreachable()   // a page that dies now waits for the listeners (HubWindow.revive)
                #if DEBUG
                if ProcessInfo.processInfo.environment["HUB_E2E_STEAL_PORTS"] == "1", self.shown === e { p.stealWebPortForTest() }
                if let dir = ProcessInfo.processInfo.environment["HUB_E2E_PORTS_CLOSED"] {   // the test waits for this, not for a time
                    FileManager.default.createFile(atPath: dir + "/ports-closed", contents: Data())
                }
                #endif
            }
            if task != .invalid {
                UIApplication.shared.endBackgroundTask(task)
                task = .invalid
            }
        }
        task = UIApplication.shared.beginBackgroundTask(withName: "hub-background") { [weak self] in   // its time is up: closed now
            if self?.foregrounds == epoch { e.window.quietNow() }
            finish()
        }
        let group = DispatchGroup()
        group.enter()
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.lastWrites) { group.leave() }
        if let r = p.resend {
            group.enter()
            r.kick { group.leave() }
        }
        group.notify(queue: .main) { [weak self] in
            guard let self, self.foregrounds == epoch, self.isLive(e) else { return finish() }
            e.window.quiet(then: finish)
        }
    }

    /// How long the page has for its writes on the way out before the listeners close.
    static let lastWrites: TimeInterval = 1.5
    /// The app's returns to the front: a background's close of the listeners set before the last one is not done.
    private var foregrounds = 0
    private var away = false

    /// The events of a proxy before its window's Live holds them: none come (the proxy is not started yet).
    private static let placeholder = Placeholder()
    private final class Placeholder: LoopbackProxy.Events {
        func failed(_ reason: String) {}
        func revoked() {}
        func answered() {}
        func lost(_ proxy: LoopbackProxy) {}
        func signedIn() {}
    }

    /// The hello failed or never came: the window says why, with "Try again" (the hello anew).
    private func helloFailed(_ call: CAPPluginCall, _ e: Live, _ reason: String) {
        e.window.loading.failed(reason)
        e.retry = { [weak self] in
            e.window.loading.connecting()
            self?.hello(call, e, beside: false)
        }
    }

    /// The hello beside a kept page failed early (a blip of the network): asked again until its limit. One answered — any
    /// answer: the hub is there — and the limit says nothing; a big hub's state has its own longer one (stateFor), and a
    /// refusal is said by the page's own requests, as after signedIn. On the main thread.
    private func askAgain(_ e: Live, _ ask: UUID, until: Date) {
        guard let client = e.client, e.asking == ask, Date().addingTimeInterval(Self.againAfter) < until else { return }
        // the window held weakly, here and below: one that ended goes at once (its halted page with it — lost())
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.againAfter) { [weak self, weak e] in
            guard let e, e.asking == ask else { return }
            DispatchQueue.global(qos: .utility).async { [weak e] in
                // an answer of the hub itself (not a status of something in front of a hub that is out: a 502)
                let heard = (try? client.request("GET", "/api/app/hello")).flatMap {
                    try? Hello.read(status: $0.0, body: $0.1, appVersion: HubWindow.appVersion)
                } != nil
                DispatchQueue.main.async {
                    guard let self, let e, e.asking == ask else { return }
                    if heard { e.limit.heard() } else { self.askAgain(e, ask, until: until) }
                }
            }
        }
    }

    /// Asks the hub's hello (again after "Try again"), then loads its page — or says why not. On the main thread.
    /// `beside`: the page is started at once (the phone keeps its document) and the hello only says no, or that the app
    /// is old.
    private func hello(_ call: CAPPluginCall, _ e: Live, beside: Bool) {
        guard let client = e.client else { return }
        e.retry = nil
        e.limit = HelloLimit()
        if beside {   // the page from the phone at once; the open call is answered when the hello is in
            client.warm(files: false, count: 3)   // its first requests to the hub find connections ready, as after a hello
            startPage(e)
            // the page's own failure before the hello is in: "Try again" loads it anew, a wait the limit does not judge
            e.retry = { [weak self] in e.limit.retried(); self?.startPage(e) }
        }
        // a hub that takes the connection and never answers: the hello has helloFor, then the window says the hub is out
        // of reach, with "Try again" (a late answer is let go). Beside a page from the phone only while the window's screen
        // still covers it: a page shown says the hub's state itself, one held by a hub that takes its requests and never
        // answers would keep the skeleton for the state's whole stateFor (the owner, 16.12)
        let ask = UUID()
        e.asking = ask
        let until = Date().addingTimeInterval(Self.helloFor)
        // the window held weakly: an ended one is not kept for the limit's 30 s — a page lost() halted would run on that
        // long, and its requests go to whoever holds the port it lost (test4e)
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.helloFor) { [weak self, weak e] in
            guard let self, let e, self.isLive(e), e.asking == ask else { return }
            // (a failure the screen says already, a page that was on the screen, a hub that answered a hello asked again:
            // nothing — HelloLimit)
            let l: LoadingView = e.window.loading
            guard let why = beside ? e.limit.due(covering: l.covering, failed: l.stage == .failed, seen: l.seen)
                    : "unreachable" else {
                // after an early failure the open was answered already: the hello is over (its asking again too)
                if e.limit.why != nil { e.asking = nil }
                return
            }
            e.asking = nil
            self.helloFailed(call, e, why)
        }
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let answer: Hello.Answer
            do {
                let t0 = Date()
                let (status, body) = try client.request("GET", "/api/app/hello")
                answer = try Hello.read(status: status, body: body, appVersion: HubWindow.appVersion)
                if case .ok = answer {   // where the hub listens at home now — kept for a start without the internet
                    let d = Direct.of(hello: body)
                    client.learned(d)
                    _ = Vault.put(e.id, "direct", d?.json ?? Data())
                }
                #if DEBUG
                NSLog("HubTiming hello %d ms", Int(Date().timeIntervalSince(t0) * 1000))
                #endif
            } catch {
                let reason = (error as? ChannelFailure)?.reason ?? "channel"
                return DispatchQueue.main.async {
                    guard let self, e.asking == ask else { return }   // too late: the window said the hub is out of reach
                    if reason == "key_changed" {   // the list says it (the call answered first: its closing says "closed")
                        e.asking = nil
                        self.answer(call, e) { $0.reject(reason, reason) }
                        return self.tell(e, "failed", reason)
                    }
                    guard self.isLive(e) else { return }
                    // the page on its way from the phone shows the channel's state itself; the call is answered as opened.
                    // The hello's limit stays: a page the screen still covers by then is said out of reach (the hello's
                    // own request gives up before it, and the state's limit is longer — the owner, 16.12)
                    if beside {
                        e.limit.failedEarly(reason)
                        self.askAgain(e, ask, until: until)
                        return self.begin(call, e, updateApp: false, started: true)
                    }
                    e.asking = nil
                    self.helloFailed(call, e, reason)
                }
            }
            if case .ok = answer, !beside { client.warm(files: false, count: 3) }   // the page's first requests find them ready
            DispatchQueue.main.async {
                guard let self, e.asking == ask else { return }   // too late: the window said the hub is out of reach
                e.asking = nil
                switch answer {
                case .hubTooOld:
                    self.answer(call, e) { $0.reject("hub_old", "hub_old") }   // the list says it
                    guard self.isLive(e) else { return }
                    self.end(e, "hub_old", notify: self.shown === e)
                case .revoked:
                    self.answer(call, e) { $0.reject("revoked", "revoked") }
                    self.tell(e, "revoked")
                case .signIn:
                    // the hub's page has a password: its own form is its page "/" (wrong tries and the lock as in a
                    // browser), shown in the window; once passed, the proxy says so (signedIn) and hello is asked again.
                    // A page started from the phone's copy goes: it would show the hub as last seen until its stream
                    // failed — and the start below is not answered from the phone either (its first ask may be that
                    // start's own, when hello came before the kept page asked)
                    guard self.isLive(e) else { return }
                    e.proxy?.answerFromHub()
                    self.begin(call, e, updateApp: false, started: false)
                case .ok(_, _, let updateApp):
                    guard self.isLive(e) else { return }
                    self.begin(call, e, updateApp: updateApp, started: beside)
                    if updateApp { Toast.show(NSLocalizedString("update_app", tableName: "HubStrings", comment: ""), in: e.window.view) }
                }
            }
        }
    }

    /// The hub's sign-in form let this phone in (the jar has the cookie): hello again for what the first one could not
    /// say — the direct way at home, an app below the hub's floor — and the push token to this hub, which refused it
    /// (401) until now. A refusal of this hello is said by the page's own requests, as for any page.
    func signedIn(_ e: Live) {
        e.window.signedIn()   // back from the hub's page: the list, not the form
        guard let client = e.client else { return }
        DispatchQueue.global(qos: .userInitiated).async {
            if let got = try? client.request("GET", "/api/app/hello"),
               case .ok(_, _, let updateApp)? = try? Hello.read(status: got.0, body: got.1, appVersion: HubWindow.appVersion) {
                let d = Direct.of(hello: got.1)
                client.learned(d)
                _ = Vault.put(e.id, "direct", d?.json ?? Data())
                if updateApp {
                    DispatchQueue.main.async {
                        Toast.show(NSLocalizedString("update_app", tableName: "HubStrings", comment: ""), in: e.window.view)
                    }
                }
            }
            Pushes.again(e.id)
        }
    }

    /// The page starts (`started`: it did already, from the phone) and the open call is answered — its ports: the same
    /// origins next time, the WebView's cache stays.
    private func begin(_ call: CAPPluginCall, _ e: Live, updateApp: Bool, started: Bool = false) {
        if !started { startPage(e) }
        // "Try again" on the page's own failure: a new wait, the earlier hello's limit (kept armed after its early
        // failure) does not judge it
        e.retry = { [weak self] in e.asking = nil; self?.startPage(e) }
        answer(call, e) { $0.resolve(self.answer(e, updateApp: updateApp)) }
    }

    private func startPage(_ e: Live) {
        e.window.start()
    }

    // ---- the open call: answered once — when the page starts, or with why not (the window closed first: "closed").
    // All on the main thread.

    private var quiet = false

    private func answer(_ call: CAPPluginCall, _ e: Live, _ how: (CAPPluginCall) -> Void) {
        guard e.pending === call else { return }
        e.pending = nil
        how(call)
    }

    private func quietly(_ close: () -> Void) {
        quiet = true
        close()
        quiet = false
    }

    /// One hub's client: its pinned channel, its device identity from the Keychain, its cookie jar there too.
    static func client(_ channel: Channel) -> HubClient {
        let route = channel.route
        return HubClient(channel: channel, identity: { Vault.identity(route) },
                         cookies: CookieJar(saved: Vault.get(route, "cookies")),
                         saveCookies: { Vault.put(route, "cookies", $0) })
    }

    private func hubsOf(_ call: CAPPluginCall) -> [HubWindow.Hub.Entry] {
        (call.getArray("hubs", JSObject.self) ?? []).prefix(50).compactMap { o in
            guard let id = o["id"] as? String, !id.isEmpty else { return nil }
            return HubWindow.Hub.Entry(id: id, name: String((o["name"] as? String ?? "").prefix(80)), color: HubColor(o["color"] as? String))
        }
    }

    /// The window on the screen with its loading screen; then — a channel's hub: its hello (`then`), the call answered
    /// when the page starts; a plain loopback hub (a debug build) and a hub by address: its page at once.
    private func show(_ call: CAPPluginCall, _ hub: HubWindow.Hub, proxy p: LoopbackProxy?, client: HubClient?, sig: String,
                      then: ((Live) -> Void)? = nil) {
        guard let host = bridge?.viewController else {
            p?.stop()
            return call.reject("no window", "no_window")
        }
        if let old = live[hub.id] { end(old, "replaced") }
        Pushes.clearHub(hub.id)   // its banners are no news once it is open
        var made = hub
        made.hubs = hubsOf(call)
        let w = HubWindow(hub: made)
        let e = Live(window: w, proxy: p, client: client, sig: sig, plugin: self)
        w.onClosed = { [weak self] id, why in self?.closed(id, why) }
        w.onRetry = { [weak self] id in self?.live[id]?.retry?() }
        w.onGone = { [weak self] id in self?.gone(id) }
        w.onMute = { [weak self] id in self?.live[id]?.proxy.map { self?.lost($0) } }
        w.onBringBack = { [weak self] id in self?.live[id]?.proxy?.answerFromPhone() }
        live[hub.id] = e
        bringUp(e, in: host, hubs: nil)
        guard let then else {
            startPage(e)
            e.retry = { [weak self] in self?.startPage(e) }
            return call.resolve(["id": hub.id, "web": hub.web, "updateApp": false])
        }
        e.pending = call
        then(e)
    }

    /// `e` on the screen, the last one shown: the window that was there leaves for good or hidden (its page there).
    private func bringUp(_ e: Live, in host: UIViewController, hubs: [HubWindow.Hub.Entry]?) {
        if let was = shown, was !== e { quietly { was.window.close("replaced") } }
        if let hubs { e.window.hubs = hubs }
        order.removeAll { $0 == e.id }
        order.append(e.id)
        shown = e
        let w = e.window
        if w.parent == nil {
            host.addChild(w)
            w.view.frame = host.view.bounds
            w.view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
            host.view.addSubview(w.view)
            w.didMove(toParent: host)
        }
        (host as? HubBridgeController)?.uncover(fade: false)   // the window's own skeleton is over it now: the same plates
        w.shownAgain()
        trim(keep: Self.liveMost)
    }

    /// At most `keep` windows: the ones shown longest ago end first (never the one on the screen).
    private func trim(keep: Int) {
        for id in order where live.count > keep {
            guard let e = live[id], e !== shown else { continue }
            end(e, "memory")
        }
    }

    /// The shell leaves the window on the screen (no id), or ends one hub's window for good ({id, drop: true}: its
    /// channel failed, the hub no longer knows this phone).
    @objc func close(_ call: CAPPluginCall) {
        DispatchQueue.main.async { [weak self] in
            guard let self else { return }
            let id = call.getString("id")
            let e = id.flatMap { self.live[$0] } ?? (id == nil ? self.shown : nil)
            if let e {
                if call.getBool("drop") == true { self.end(e, "shell", notify: self.shown === e) }
                else if self.shown === e { e.window.close("shell") }
            }
            call.resolve()
        }
    }

    /// The hub is forgotten on this phone (unpaired here, or by the hub): its window ends and its store goes — cookies,
    /// storage (the page's kept first screen, appcache.js), cache — with the page's kept document and strings.
    @objc func drop(_ call: CAPPluginCall) {
        guard let id = call.getString("id"), !id.isEmpty else { return call.reject("bad hub", "bad_hub") }
        DispatchQueue.main.async { [weak self] in
            guard let self else { return }
            if let e = self.live[id] { self.end(e, "forgotten", notify: self.shown === e) }
            PageStore.forget(route: id)
            DataStore.forget(route: id)   // what its page kept: the key, then the folder
            self.wipe(id) { call.resolve() }
        }
    }

    private static let wipeKey = "hub.wipe"

    /// The hub's WebView store deleted; one still held (its web view not gone yet) is tried again at the next start.
    private func wipe(_ id: String, done: @escaping () -> Void = {}) {
        var left = Set(UserDefaults.standard.stringArray(forKey: Self.wipeKey) ?? [])
        left.insert(id)
        UserDefaults.standard.set(Array(left), forKey: Self.wipeKey)
        WKWebsiteDataStore.remove(forIdentifier: HubWindow.storeId(id)) { error in
            DispatchQueue.main.async {
                if error == nil {
                    var now = Set(UserDefaults.standard.stringArray(forKey: Self.wipeKey) ?? [])
                    now.remove(id)
                    UserDefaults.standard.set(Array(now), forKey: Self.wipeKey)
                } else {
                    NSLog("HubWindow store not deleted yet: %@", String(describing: error))
                }
                done()
            }
        }
    }

    private func wipeLeft() {
        // what the page of a hub no longer here kept (its key first) — only on a whole list of the hubs here: before the
        // first unlock, or on any failed read of the Keychain, it would find no hub, and every hub's store would go
        if UIApplication.shared.isProtectedDataAvailable {
            DispatchQueue.global(qos: .utility).async {
                guard let paired = Vault.pairedRoutes() else { return }
                DataStore.wipeLeft { paired.contains($0) }
            }
        }
        for id in UserDefaults.standard.stringArray(forKey: Self.wipeKey) ?? [] where live[id] == nil { wipe(id) }
    }

    /// The window left the screen (HubWindow.close): it lives on hidden when its page is there, else it ends.
    private func closed(_ id: String, _ why: String) {
        if let e = live[id] {
            if shown === e { shown = nil }
            // (a page that was there and is being loaded anew: the window lives on, the page comes under its screen)
            if !(e.ready || e.coming && e.window.loading.seen) || !HubWindow.keeps || !(Self.keep.contains(why) || why.hasPrefix("switch:")) { end(e, why) }
        }
        if !quiet { notifyListeners("closed", data: ["id": id, "why": why]) }
    }

    /// Why a window left that keeps it alive hidden: the edge swipe, the strip, "Add a hub", another hub over it.
    private static let keep: Set<String> = ["back", "switch", "add", "shell", "replaced"]

    /// A hidden window's page process is gone: it ends (the next open loads it anew).
    private func gone(_ id: String) {
        guard let e = live[id] else { return }
        end(e, "gone")
    }

    /// A window ends for good: off the screen, its page stopped, its proxy gone, its open call answered "closed".
    private func end(_ e: Live, _ why: String, notify: Bool = false) {
        if live[e.id] === e {
            live[e.id] = nil
            order.removeAll { $0 == e.id }
        }
        if shown === e { shown = nil }
        e.retry = nil
        e.window.destroy()
        e.proxy?.stop()   // a new launch secret on the next open
        e.proxy = nil
        if let c = e.pending { answer(c, e) { $0.reject("closed", "closed") } }   // ended before its page came
        if notify && !quiet { notifyListeners("closed", data: ["id": e.id, "why": why]) }
    }

    /// A listener lost and its port not had again (iOS took it in the background, another app holds it now): the
    /// window's origin and its cookie are no longer this proxy's. The page and Files stop at once (no request of theirs
    /// goes to whoever listens there), the proxy closes; the window on the screen is opened anew by the shell — a new
    /// proxy listening on both its ports first, then a window with a new launch secret (the audit, 08.12); a hidden one
    /// simply ends.
    func lost(_ p: LoopbackProxy) {
        DispatchQueue.main.async { [weak self] in
            // once, and only for a live window's own proxy: both listeners may be lost at once, and a proxy closed for
            // a window that ended may still report from its thread
            guard let self, let e = self.live.values.first(where: { $0.proxy === p }) else { return }
            NSLog("HubProxy lost: the window stops, the hub opens anew")
            let wasShown = self.shown === e
            e.window.halt()
            self.end(e, "lost")
            if wasShown { self.failed("lost", route: e.id) }
        }
    }

    func failed(_ reason: String, route: String) { notifyListeners("failed", data: ["id": route, "reason": reason]) }
    func revoked(route: String) { notifyListeners("revoked", data: ["id": route]) }
}

/// A short line at the bottom of the window ("update the app"), gone by itself.
enum Toast {
    static func show(_ text: String, in view: UIView) {
        let l = UILabel()
        l.text = text
        l.numberOfLines = 0
        l.textAlignment = .center
        l.textColor = .white
        l.backgroundColor = UIColor.black.withAlphaComponent(0.8)
        l.layer.cornerRadius = 10
        l.clipsToBounds = true
        l.font = .preferredFont(forTextStyle: .footnote)
        l.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(l)
        NSLayoutConstraint.activate([
            l.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            l.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -24),
            l.widthAnchor.constraint(lessThanOrEqualTo: view.widthAnchor, constant: -48),
        ])
        DispatchQueue.main.asyncAfter(deadline: .now() + 4) {
            UIView.animate(withDuration: 0.3, animations: { l.alpha = 0 }, completion: { _ in l.removeFromSuperview() })
        }
    }
}
