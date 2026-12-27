import Darwin
import Foundation
import HubKit

/// A client socket of the WebView, read and written blocking on its own thread.
final class SocketStream: ByteSource {
    let fd: Int32
    init(_ fd: Int32) { self.fd = fd }

    func read(into buffer: UnsafeMutableRawBufferPointer) throws -> Int {
        while true {
            let n = Darwin.read(fd, buffer.baseAddress, buffer.count)
            if n >= 0 { return n }
            if errno == EINTR { continue }
            throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO)
        }
    }

    func write(_ d: Data) throws {
        try d.withUnsafeBytes { (p: UnsafeRawBufferPointer) in
            var at = 0
            while at < p.count {
                let n = Darwin.write(fd, p.baseAddress! + at, p.count - at)
                if n < 0 {
                    if errno == EINTR { continue }
                    throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO)
                }
                at += n
            }
        }
    }

    func close() { Darwin.close(fd) }
}

/// The hub's two origins on this phone's loopback (§5.1): the window loads http://127.0.0.1:<web> and :<files>, the
/// proxy carries each request to the hub over its pinned TLS channel. Only this window's WebView gets in: a request
/// without the launch secret's cookie, or with another Host, is refused with 403 and never reaches the hub.
final class LoopbackProxy {
    protocol Events: AnyObject {
        func failed(_ reason: String)
        func revoked()
        /// One answer of the hub carried to the WebView whole (the window's loading bar counts them).
        func answered()
        /// A listener of `proxy` gone and its port not had again: the window's origin is no longer this proxy's.
        func lost(_ proxy: LoopbackProxy)
        /// The hub's own sign-in form (its page's password, core/pagepass.py) let this phone in: the jar has its cookie.
        func signedIn()
    }

    let client: HubClient
    weak var events: Events?
    private var launch: String   // the launch secret now (renew)
    var secret: String { lock.lock(); defer { lock.unlock() }; return launch }
    private var listeners: [Int32] = []
    private(set) var webPort = 0
    private(set) var filesPort = 0
    private(set) var rules: ProxyRules!
    private let lock = NSLock()
    private var open = true
    /// The WebView's connections to the proxy, each served by its own thread.
    private var clients = Set<Int32>()
    /// The requests on their way to the hub (the page's stream among them): the WebView's socket → the channel
    /// connection carrying it.
    private var flying: [Int32: Upstream] = [:]
    /// The hub's stream says something every 15 s (modules/web/server.py STREAM_WAIT): three times that with no byte
    /// is a dead connection. A debug build takes HUB_E2E_STREAM_SILENCE (seconds) for its e2e.
    static var streamSilence: TimeInterval {
        #if DEBUG
        if let v = ProcessInfo.processInfo.environment["HUB_E2E_STREAM_SILENCE"].flatMap(TimeInterval.init) { return v }
        #endif
        return 45
    }
    /// The listeners' generation: suspend(), resume() and stop() start a new one. An accept thread of an older one only
    /// ends — the number of the descriptor it held may be a new listener's by now
    private var gen = 0
    /// The backgrounds passed (suspend()): a request that began before one has nothing to answer after it.
    private var suspends = 0

    /// The page's document and strings kept on the phone (PageStore); nil — none kept.
    let store: PageStore?
    /// What the page asks the phone to keep for it, /__app/kv (DataStore, spec d3626933 §2.3); nil — nothing.
    let data: DataStore?
    /// The owner's words kept until the hub answers them (spec d3626933 §2.4), in the same store; and their way again.
    let outbox: Outbox?
    private(set) var resend: OutboxSend?
    /// The kept files this window has asked for already: only the first ask is answered from the phone.
    private var firstAsk = Set<String>()
    /// The hub wants the sign-in (answerFromHub): this window's pages are the hub's own from then on.
    private var hubOnly = false
    /// The hub's stream kept on the phone for the page (spec d3626933 §2.2), and its connection to the hub — made anew
    /// after a background (suspend ends it, resume makes the next).
    let keptStream: KeptStream?
    private var keeper: StreamKeeper?
    /// The headers of the page's last stream request (its language): the keeper's own asks them of the hub.
    private var streamHeaders: [Header] = []

    init(client: HubClient, events: Events, wantWeb: Int = 0, wantFiles: Int = 0, store: PageStore? = nil,
         data: DataStore? = nil) throws {
        self.client = client
        self.events = events
        self.store = store
        self.data = data
        outbox = data.map { Outbox(store: $0) }
        keptStream = data.map { KeptStream(store: $0.frames()) }
        resend = outbox.map { o in
            OutboxSend(outbox: o, execute: { [client] target, headers, body in
                let h: [Header] = headers.map { (name: $0.0, value: $0.1) } + [(name: "User-Agent", value: HubWindow.userAgentMark)]
                let (head, answer) = try client.call("POST", target, headers: h, body: body, limit: OutboxSend.answerMax)
                return (head.status, answer)
            }, run: { work in DispatchQueue.global(qos: .utility).async(execute: work) })
        }
        launch = try Self.newSecret()
        let (w, wp) = try Self.bind(wantWeb)
        let (f, fp) = try Self.bind(wantFiles)
        listeners = [w, f]
        webPort = wp
        filesPort = fp
        rules = ProxyRules(webPort: wp, filesPort: fp, hubWeb: client.channel.webBase, hubFiles: client.channel.filesBase,
                           secret: launch)
        keeper = makeKeeper()
    }

    private static func newSecret() throws -> String {
        var b = [UInt8](repeating: 0, count: 32)
        guard SecRandomCopyBytes(kSecRandomDefault, 32, &b) == errSecSuccess else { throw POSIXError(.EIO) }
        return b.map { String(format: "%02x", $0) }.joined()
    }

    /// The ports were closed for a while: a new launch secret before they listen again (the window's cookie takes it
    /// first), the one of before opens nothing. nil — none could be made.
    func renew() -> String? {
        guard let s = try? Self.newSecret() else { return nil }
        lock.lock()
        launch = s
        lock.unlock()
        return s
    }

    /// The keeper's connection to the hub, over this window's channel.
    private func makeKeeper() -> StreamKeeper? {
        keptStream.map { k in
            StreamKeeper(kept: k, open: { [weak self] in
                guard let self else { throw POSIXError(.ECANCELED) }
                lock.lock()
                let h = streamHeaders
                lock.unlock()
                return try client.stream(Self.keeperTarget, headers: h, silence: Self.streamSilence)
            }, run: { work in Thread { work() }.start() },
               onSnapshot: { [weak self] in self?.resend?.kick() },
               onRevoked: { [weak self] in self?.events?.revoked() })
        }
    }

    /// The keeper's own ask of the hub's stream (the page's kept=1 is the phone's, never the hub's).
    static let keeperTarget = "/api/stream?delta=2"
    /// A page following the keeper hears something this often: a page gone shows as a failed write.
    static let pingEvery: TimeInterval = 15

    /// The way to the hub changed: the keeper's connection moves to it with no break of the page's stream.
    func reroute() {
        lock.lock()
        let k = keeper
        lock.unlock()
        k?.reroute()
    }

    /// 127.0.0.1 only, the wanted port when free (the WebView's cache of the hub lives by origin), else a new one.
    static func bind(_ want: Int) throws -> (Int32, Int) {
        for port in want > 0 ? [want, 0] : [0] {
            let fd = socket(AF_INET, SOCK_STREAM, 0)
            if fd < 0 { throw POSIXError(.EIO) }
            var one: Int32 = 1
            setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, socklen_t(MemoryLayout<Int32>.size))
            // the last window's connections linger in TIME_WAIT on this port: without it the wanted port is refused
            // and the WebView's cache (kept by origin) is gone; another socket listening there still keeps it taken
            setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, socklen_t(MemoryLayout<Int32>.size))
            var a = sockaddr_in()
            a.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
            a.sin_family = sa_family_t(AF_INET)
            a.sin_port = in_port_t(UInt16(port).bigEndian)
            a.sin_addr.s_addr = inet_addr("127.0.0.1")
            let ok = withUnsafePointer(to: &a) {
                $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.bind(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) }
            }
            if ok != 0 || listen(fd, 64) != 0 {
                Darwin.close(fd)
                continue
            }
            var got = sockaddr_in()
            var len = socklen_t(MemoryLayout<sockaddr_in>.size)
            _ = withUnsafeMutablePointer(to: &got) {
                $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { getsockname(fd, $0, &len) }
            }
            return (fd, Int(UInt16(bigEndian: got.sin_port)))
        }
        throw POSIXError(.EADDRINUSE)
    }

    /// The app goes to the background: iOS may take a suspended app's listening sockets (Apple's TN2277), and a
    /// listener it took accepts nothing again — the window would stay on a dead proxy. They are closed here, with
    /// the hub's kept connections (dead too after a while in the background), and opened again by resume(). The page's
    /// stream ends too: a connection left over the background may be dead without a word (the network moved on, a
    /// NAT forgot it), and the page would keep the state of before as the live one — ended, the page sees its stream
    /// drop, says it is reconnecting, and on its way back to the front asks a new one, which starts with a whole snapshot.
    /// So does every request on its way, and no channel connection of before — kept in the pool or by a WebView
    /// connection between its requests — carries a request after it (a tester, 11.12: back after a long while, the page's
    /// process taken meanwhile, its reload rode the WebView's kept connections onto channel connections dead without a
    /// word — its files never came, the list stayed a skeleton for good).
    func suspend() {
        // the channel's new epoch first: a request that reads the count below as passed (forward's `began`) finds every
        // channel connection of before not fitting (HubClient.fits), the pool's ones closed
        client.drain(forever: false)
        lock.lock()
        let ls = listeners
        listeners = []
        gen += 1
        suspends += 1
        let ending = flying
        flying = [:]
        // the WebView's side of a request on its way at once (its thread still holds the socket: it leaves `flying` under
        // this lock before it closes it), whatever the channel's side does — a read there may not wake on its cancel.
        // An idle WebView connection stays (shut, the page in the background would dial the port anew, which may be
        // another app's by then — test4e): the channel connection its thread keeps is of before, and the next request
        // closes it (HubClient.fits)
        for fd in ending.keys { shutdown(fd, SHUT_RDWR) }
        // the keeper's connection goes with the background too (spec d3626933 §2.2: none held there); the pages
        // following it see their streams end, and resume() makes the next keeper
        let k = keeper
        keeper = nil
        lock.unlock()
        k?.stop()
        keptStream?.down()
        for l in ls {
            shutdown(l, SHUT_RDWR)
            Darwin.close(l)
        }
        for u in ending.values { u.close() }   // its read fails, its thread closes the WebView's socket on the way out
        NSLog("HubProxy suspended: %d listeners closed, %d requests ended", ls.count, ending.count)
    }

    /// Back in the foreground: the listeners again on the same two ports (the page's origins, its cookies and cache
    /// stay) — anew even when they were not closed on the way out (a background notice missed, a listener iOS took
    /// meanwhile would accept nothing). -> false when a port could not be had again (the window has to be opened anew).
    @discardableResult
    func resume() -> Bool {
        lock.lock()
        let isOpen = open
        let old = listeners
        listeners = []
        gen += 1
        lock.unlock()
        guard isOpen else { return true }
        for l in old {
            shutdown(l, SHUT_RDWR)
            Darwin.close(l)
        }
        guard let w = Self.rebind(webPort) else {
            NSLog("HubProxy resume: port %d not had again", webPort)
            return false
        }
        guard let f = Self.rebind(filesPort) else {
            Darwin.close(w)
            NSLog("HubProxy resume: port %d not had again", filesPort)
            return false
        }
        let k = makeKeeper()   // the page follows again (kept=1) and the keeper connects anew
        lock.lock()
        listeners = [w, f]
        if keeper == nil { keeper = k }
        let now = keeper
        lock.unlock()
        start()
        now?.poke()   // a page that followed while there was no keeper (in the background) gets its connection
        NSLog("HubProxy resumed on %d, %d (%d were open)", webPort, filesPort, old.count)
        return true
    }

    #if DEBUG
    /// e2e (HUB_E2E_STEAL_PORTS): another app listens on the window's page port while this one is in the background —
    /// the port is not had again on the way back. It counts what comes to it: nothing of the window may.
    static var stolen: Int32 = -1
    func stealWebPortForTest() {
        let fd = socket(AF_INET, SOCK_STREAM, 0)
        var one: Int32 = 1   // the window's connections linger in TIME_WAIT: another app would set it too
        setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, socklen_t(MemoryLayout<Int32>.size))
        var a = sockaddr_in()
        a.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        a.sin_family = sa_family_t(AF_INET)
        a.sin_port = in_port_t(UInt16(webPort).bigEndian)
        a.sin_addr.s_addr = inet_addr("127.0.0.1")
        let ok = withUnsafePointer(to: &a) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.bind(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) }
        }
        guard ok == 0, listen(fd, 16) == 0 else {
            NSLog("HubE2E steal: port %d not taken (errno %d)", webPort, errno)
            Darwin.close(fd)
            return
        }
        Self.stolen = fd
        NSLog("HubE2E steal: port %d taken by another listener", webPort)
        Thread.detachNewThread {
            while true {
                let c = accept(fd, nil, nil)
                if c < 0 { return }
                // what came, by its first line (which of the window's requests reached a port it lost)
                var tv = timeval(tv_sec: 1, tv_usec: 0)
                setsockopt(c, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
                var b = [UInt8](repeating: 0, count: 160)
                let n = recv(c, &b, b.count, 0)
                let first = n > 0 ? String(decoding: b[0..<n], as: UTF8.self).split(separator: "\r\n").first.map(String.init) ?? "" : ""
                NSLog("HubE2E stolen port got a connection: %@", first)
                Darwin.close(c)
            }
        }
    }
    #endif

    #if DEBUG
    /// e2e (HUB_E2E_TAKE_LISTENERS): what iOS does to a suspended app's listeners — each descriptor is left in place but
    /// no longer listens (a plain socket put over it), and no suspend() ran on the way out
    func takeListenersForTest() {
        lock.lock()
        let ls = listeners
        lock.unlock()
        for l in ls {
            let s = socket(AF_INET, SOCK_STREAM, 0)
            if s >= 0 {
                dup2(s, l)
                Darwin.close(s)
            }
        }
        NSLog("HubProxy e2e: %d listeners taken", ls.count)
    }
    #endif

    /// A listener on exactly this port, or nil (another port is no use: the page's origin is this one).
    static func rebind(_ port: Int) -> Int32? {
        guard let (fd, got) = try? bind(port) else { return nil }
        if got == port { return fd }
        Darwin.close(fd)
        return nil
    }

    /// The listener `fd` stopped accepting (iOS took it, say) while the window is open and it is still this port's:
    /// a new one on the same port in its place. -> the new descriptor, or nil (closed on purpose, or not had again).
    private func replace(_ fd: Int32, port: Int, errno err: Int32, gen g: Int) -> Int32? {
        lock.lock()
        let mine = open && gen == g && listeners.contains(fd)
        lock.unlock()
        guard mine else { return nil }   // suspend(), resume() or stop() closed it: their thread owns the port now
        NSLog("HubProxy listener on %d lost (errno %d): taken again", port, err)
        Darwin.close(fd)
        guard let n = Self.rebind(port) else {
            NSLog("HubProxy listener on %d: port not had again", port)
            lock.lock()
            listeners.removeAll { $0 == fd }
            lock.unlock()
            events?.lost(self)   // whoever holds the port now gets no page of this window (the plugin closes it)
            return nil
        }
        lock.lock()
        if let i = listeners.firstIndex(of: fd), open, gen == g { listeners[i] = n } else { Darwin.close(n); lock.unlock(); return nil }
        lock.unlock()
        return n
    }

    func start() {
        lock.lock()
        let ls = listeners
        let g = gen
        lock.unlock()
        guard ls.count == 2 else { return }
        for (first, port) in [(ls[0], webPort), (ls[1], filesPort)] {
            Thread.detachNewThread { [weak self] in
                var fd = first
                while true {
                    let c = accept(fd, nil, nil)
                    let err = errno
                    if c < 0 && (err == EINTR || err == ECONNABORTED) { continue }   // one connection's trouble
                    guard let self else { return }
                    if c < 0 {
                        // the listener itself is gone: closed on purpose — this thread ends; taken by iOS — again
                        guard let n = self.replace(fd, port: port, errno: err, gen: g) else { return }
                        fd = n
                        continue
                    }
                    var one: Int32 = 1
                    setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &one, socklen_t(MemoryLayout<Int32>.size))
                    setsockopt(c, IPPROTO_TCP, TCP_NODELAY, &one, socklen_t(MemoryLayout<Int32>.size))
                    self.lock.lock()
                    let open = self.open
                    if open { self.clients.insert(c) }
                    self.lock.unlock()
                    if !open {
                        Darwin.close(c)
                        return
                    }
                    Thread.detachNewThread { self.serve(SocketStream(c), port: port) }
                }
            }
        }
        resend?.kick()   // the window opens: what an earlier run left waiting goes (an untaken try sets its own next one)
    }

    func stop() {
        keptStream?.stop()   // no frame is written after this (a forgetting wipes the folder next)
        resend?.stop()   // the closed window sends nothing more: the next window's outbox pass does it
        lock.lock()
        open = false
        let all = clients
        clients.removeAll()
        let ls = listeners
        listeners = []
        gen += 1
        let k = keeper
        keeper = nil
        lock.unlock()
        k?.stop()
        for l in ls {
            shutdown(l, SHUT_RDWR)
            Darwin.close(l)
        }
        for c in all { shutdown(c, SHUT_RDWR) }   // the threads close them on their way out
        client.drain()
    }

    var isOpen: Bool {
        lock.lock()
        defer { lock.unlock() }
        return open
    }

    private func serve(_ s: SocketStream, port: Int) {
        let r = Reader(s)
        var up: Upstream?   // set only between requests, when its last answer was read to the end
        defer {
            if let u = up { client.give(u, files: port == filesPort) }   // the WebView left: the next one takes it
            lock.lock()
            clients.remove(s.fd)
            lock.unlock()
            s.close()
        }
        do {
            while isOpen {
                guard let req = try Http.read(r) else { return }
                guard rules.admitted(port: port, host: req.header("Host"), cookie: req.header("Cookie"), secret: secret) else {
                    try s.write(Http.simple(403, "Forbidden"))
                    return
                }
                guard try forward(req, port: port, to: s, up: &up) else { return }
                if (req.stream?.remaining ?? 0) > 0 { return }   // its body was not all read: the connection is not at a request
            }
        } catch let e as TooLarge {
            NSLog("HubProxy too large: \(e)")
            try? s.write(Http.simple(413, "Payload Too Large", body: Data(Self.tooLarge.utf8), type: "text/plain; charset=utf-8"))
        } catch let e as BadRequest {
            NSLog("HubProxy bad request: \(e)")
            try? s.write(Http.simple(400, "Bad Request"))
        } catch {
            // the WebView left (a stream gone, a page closed) or the window closed: nothing to answer
        }
    }

    /// What the page gets (as text) when a request is over what the app passes on.
    static let tooLarge = "This upload is too large to send from the app"

    /// The page's kept files as ProxyAnswer.route asks them: the window's first asks here, the copies in the store.
    private var kept: ProxyAnswer.Kept? {
        guard let store else { return nil }
        return ProxyAnswer.Kept(first: { self.firstAskOf($0) }, copy: { store.get($0, lang: $1) }, has: { store.has($0) })
    }

    /// Carries one request where ProxyAnswer.route sends it and its answer back. False when the WebView connection must
    /// close after it. The page's document and strings (PageStore): the window's first ask of each is answered from the
    /// phone at once and asked of the hub beside; a later one (the page reloading itself) goes to the hub as any request.
    private func forward(_ req: HttpRequest, port: Int, to s: SocketStream, up: inout Upstream?) throws -> Bool {
        let lang = req.header("Accept-Language") ?? ""
        switch ProxyAnswer.route(web: port != filesPort, method: req.method, target: req.target, lang: lang, kept: kept,
                                 keeping: keptStream != nil) {
        case let .keeper(fresh):
            return try follow(fresh: fresh, req, port: port, lang: lang, to: s, up: &up)
        case .report:
            NSLog("HubProxy csp report: %@", ProxyRules.cspCategory(req.body ?? Data()))
            try s.write(Http.simple(204, "No Content", keepAlive: req.keepAlive))
            return req.keepAlive
        case let .app(web):
            return try app(web: web, req, to: s)
        case let .copy(name, entry):
            return try fromPhone(name, entry, req, port: port, to: s)
        case let .hub(name, whole, stream):
            return try toHub(req, port: port, kept: name, whole: whole, stream: stream, lang: lang, to: s, up: &up)
        }
    }

    /// The page follows the hub's stream through the keeper: the kept generation, then the live frames, a ping every
    /// pingEvery (a closed page shows here); the stream ends when the keeper's connection does. The keeper off (a frame
    /// too big for it) — the stream goes to the hub as any.
    private func follow(fresh: Bool, _ req: HttpRequest, port: Int, lang: String, to s: SocketStream, up: inout Upstream?) throws -> Bool {
        let headers = upstream(req).filter { !["if-none-match", "if-modified-since", "accept-encoding"].contains($0.name.lowercased()) }
        lock.lock()
        streamHeaders = headers
        let k = keeper
        lock.unlock()
        guard let kept = keptStream, let p = kept.follow(fresh: fresh) else {
            return try toHub(req, port: port, kept: nil, whole: false, stream: true, lang: lang, to: s, up: &up)
        }
        k?.poke()
        defer {
            kept.leave(p)
            lock.lock()
            let k = keeper
            lock.unlock()
            k?.poke()
        }
        var h: [Header] = []
        h.append(("Content-Type", "text/event-stream; charset=utf-8"))
        h.append(("Cache-Control", "no-store"))
        h.append(("Transfer-Encoding", "chunked"))
        h.append(("Connection", "close"))
        try s.write(Http.head(200, "OK", h))
        loop: while true {
            switch p.next(wait: Self.pingEvery) {
            case .end: break loop
            case .quiet: try s.write(Http.chunk(Data(": ping\n\n".utf8)))
            case .bytes(let b): try s.write(Http.chunk(b))
            }
        }
        try s.write(Http.lastChunk)
        return false
    }

    /// The request's headers as they go to the hub, the app's mark in its User-Agent.
    private func upstream(_ req: HttpRequest) -> [Header] {
        var headers = rules.upstreamHeaders(req.headers)
        if !headers.contains(where: { $0.name.lowercased() == "user-agent" }) {
            headers.append(("User-Agent", HubWindow.userAgentMark))
        }
        return headers
    }

    /// The proxy's own answer under /__app/ (AppRoutes), from this phone's disk; never the hub. A body over what a value
    /// may hold is not read: 413, and the connection closes (serve: its body was not all read).
    private func app(web: Bool, _ req: HttpRequest, to s: SocketStream) throws -> Bool {
        let a: AppRoutes.Answer
        if !web {
            a = AppRoutes.Answer(status: 404, body: Data(#"{"error":"not_found"}"#.utf8))   // Files' origin keeps nothing
        } else if req.stream != nil {
            a = AppRoutes.Answer(status: 413, body: Data(#"{"error":"too_big"}"#.utf8))
        } else {
            a = AppRoutes.answer(data, outbox, method: req.method, target: req.target, body: req.body,
                                 marked: req.header("X-Hub") != nil, order: AppRoutes.order(req.header(AppRoutes.orderHeader)))
        }
        if a.status == 200, req.method == "POST" { resend?.again() }   // the person's "send again": it goes now
        return try writeApp(a, req, to: s)
    }

    /// One of the proxy's own answers to the WebView.
    private func writeApp(_ a: AppRoutes.Answer, _ req: HttpRequest, to s: SocketStream) throws -> Bool {
        var h: [Header] = [("Content-Length", String(a.body.count)), ("Cache-Control", "no-store")]
        if let t = a.type { h.append(("Content-Type", t)) }
        for (k, v) in a.headers { h.append((k, v)) }
        h.append(("Connection", req.keepAlive ? "keep-alive" : "close"))
        try s.write(Http.head(a.status, AppRoutes.reason(a.status), h) + a.body)
        return req.keepAlive
    }

    /// A kept copy to the WebView at once; the hub asked beside (revalidate).
    private func fromPhone(_ name: String, _ e: PageStore.Entry, _ req: HttpRequest, port: Int, to s: SocketStream) throws -> Bool {
        let headers = upstream(req)
        let target = req.target
        var h = rules.withPolicy(e.headers, port: port, dest: req.header("Sec-Fetch-Dest"))
        h.append(("Content-Length", String(e.body.count)))
        h.append(("Connection", req.keepAlive ? "keep-alive" : "close"))
        try s.write(Http.head(200, "OK", h) + e.body)
        if isOpen { events?.answered() }
        DispatchQueue.global(qos: .utility).async { [weak self] in self?.revalidate(name, target: target, headers: headers, entry: e) }
        return req.keepAlive
    }

    /// One request to the hub and its answer back, over the channel connection this WebView connection holds (taken
    /// from the client's idle ones or opened on its first request, again after the hub closed it). The connection is
    /// owned here: kept for the next request when its answer was read to the end, else closed.
    private func toHub(_ req: HttpRequest, port: Int, kept: String?, whole: Bool, stream: Bool, lang: String,
                       to s: SocketStream, up: inout Upstream?) throws -> Bool {
        let files = port == filesPort
        // the owner's words with their client_id in the header (spec d3626933 §2.4): on the disk before they go
        let entry = files ? nil : outbox?.admit(method: req.method, target: req.target,
                                               headers: req.headers.map { ($0.name, $0.value) }, body: req.body)
        var headers = upstream(req)
        // nothing kept yet: the whole answer, not the WebView's 304, so that there is something to keep
        if whole {
            headers.removeAll { ["if-none-match", "if-modified-since"].contains($0.name.lowercased()) }
        }
        let withBody = req.body != nil || ["POST", "PUT", "PATCH"].contains(req.method)
        let head = client.head(method: req.method, target: req.target, files: files, headers: headers,
                               bodyLength: withBody ? (req.stream?.length ?? req.body?.count ?? 0) : nil)
        // the channel connection is this request's until its answer is read to the end; any other way out closes it
        var cur = up
        up = nil
        // the backgrounds passed so far, read before the kept connection is judged: suspend() starts the channel's new
        // epoch before it counts, so a request that sees its count sees a connection of before as not fitting
        lock.lock()
        let began = suspends
        lock.unlock()
        // one kept from before the background or a new network, or idle past the pool's limit: its way may be gone
        // without a word — closed, the request goes on a connection of now
        if let held = cur, !client.fits(held) {
            held.close()
            cur = nil
        }
        var keep = false
        defer {
            if keep {
                cur?.idleSince = Date()
                up = cur
            } else {
                cur?.close()
            }
        }
        defer {
            if stream { cur?.readFor = nil }
            _ = track(nil, fd: s.fd, began: began)
        }
        switch exchange(req, head: head, files: files, stream: stream, began: began, fd: s.fd, cur: &cur) {
        case .gone:
            return false
        case let .failed(reason, error):
            NSLog("HubProxy hub: \(reason) (\(error))")
            // the page's own document only: Files' failing document is Files' (their sheet), not the window's
            if ProxyAnswer.failTells(web: !files, dest: req.header("Sec-Fetch-Dest")) && isOpen { events?.failed(reason) }
            if let entry {   // kept on the phone: "it goes when the hub answers", not "it may have arrived"
                resend?.waiting()
                return try writeApp(AppRoutes.kept(entry), req, to: s)
            }
            try s.write(Http.simple(502, "Bad Gateway", body: Data(reason.utf8), type: "text/plain; charset=utf-8",
                                    keepAlive: req.keepAlive))
            return req.keepAlive
        case let .answer(answer, hubReader):
            if let entry { return try answered(entry, answer, hubReader, req, to: s, keep: &keep) }
            return try respond(answer, hubReader, req, port: port, kept: kept, stream: stream, lang: lang, to: s, keep: &keep)
        }
    }

    /// How a request's way to the hub ended: its answer's head (the body still to read), the request ended by a
    /// suspend() (nothing to answer), or the channel failed with its reason.
    private enum Sent {
        case answer(HttpResponseHead, Reader)
        case gone
        case failed(String, Error)
    }

    /// The request written to the hub and its answer's head read, on `cur` (a new connection when it is nil or the kept
    /// one the hub closed meanwhile — once). `cur` is left to the caller to keep or close.
    private func exchange(_ req: HttpRequest, head: Data, files: Bool, stream: Bool, began: Int, fd: Int32,
                          cur: inout Upstream?) -> Sent {
        var tries = 0
        while true {
            tries += 1
            var reused = cur != nil
            do {
                if cur == nil {
                    let t = try client.take(files: files, fresh: tries > 1)
                    cur = t.upstream
                    reused = t.reused
                }
                // the hub's page stream: silent past Self.streamSilence — a dead connection, ended (the page reconnects
                // and gets a whole snapshot). Any request ends when the app goes to the background (suspend). From its
                // request on: a kept connection may be dead before the head as well
                if stream { cur!.readFor = Self.streamSilence }
                guard track(cur, fd: fd, began: began) else { return .gone }   // the caller's close takes `cur`
                if let big = req.stream {
                    try cur!.write(head)
                    while let block = try big.next() { try cur!.write(block) }   // a big body: as it is read, never held
                } else {
                    try cur!.write(head + (req.body ?? Data()))
                }
                let hubReader = Reader(cur!)
                return .answer(try Http.readResponse(hubReader), hubReader)
            } catch {
                cur?.close()
                cur = nil
                lock.lock()
                let ended = suspends != began   // suspend() took it: the WebView's socket is shut, nothing to answer
                flying[fd] = nil
                lock.unlock()
                if ended { return .gone }
                // a kept connection the hub closed meanwhile: once more on a new one
                // (a body already read from the WebView's connection cannot be sent again)
                if tries < 2, reused, req.stream.map({ $0.remaining == $0.length }) ?? true { continue }
                return .failed((error as? ChannelFailure)?.reason ?? "channel", error)
            }
        }
    }

    /// The WebView connection `fd`'s request is on its way on `u` (nil — no longer), for suspend() to end it. -> false:
    /// a suspend() passed since the request began — it could not end this one (not on its way yet), and the request has
    /// nothing to go on after it; the WebView sees its connection end, as for the ones suspend() ended
    private func track(_ u: Upstream?, fd: Int32, began: Int) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        guard u == nil || suspends == began else { return false }
        flying[fd] = u
        return true
    }

    /// The hub's answer back to the WebView, as ProxyAnswer.reply reads it; `keep` — the channel connection's answer was
    /// read to the end (it may carry the next request).
    private func respond(_ answer: HttpResponseHead, _ hubReader: Reader, _ req: HttpRequest, port: Int, kept: String?,
                         stream: Bool, lang: String, to s: SocketStream, keep: inout Bool) throws -> Bool {
        let files = port == filesPort
        client.keep(answer, files: files, target: req.target)
        let a = ProxyAnswer.reply(web: !files, method: req.method, target: req.target, kept: kept, status: answer.status,
                                  contentType: answer.header("Content-Type"))
        if a.signedIn { data?.reopen() }   // signed in again: the page's store takes values again (wiped at the sign-out)
        if a.signedIn, isOpen { events?.signedIn() }
        if ProxyAnswer.signedOut(web: !files, method: req.method, target: req.target, status: answer.status) {
            keptStream?.stop()   // first: a late frame of the keeper makes no folder again
            lock.lock()
            let k = keeper
            keeper = nil
            lock.unlock()
            k?.stop()
            data?.wipe()   // "Sign out": what the phone keeps of this hub's page — its data, stream and outbox — goes with it
        }
        // the hub answers: what waits in the outbox goes — and one it took says the way is there (the pause starts over)
        if answer.status < 500 && answer.status != 408 && answer.status != 429 { resend?.heard() } else { resend?.kick() }
        let body = try BodyReader(hubReader, head: answer, method: req.method)
        if a.refusal {
            let text = try body.all(limit: 64 * 1024)
            if ProxyAnswer.revoked(text), isOpen { events?.revoked() }
            var h = rules.downstreamHeaders(answer.headers)
            h.append(("Content-Length", String(text.count)))
            h.append(("Connection", req.keepAlive ? "keep-alive" : "close"))
            try s.write(Http.head(answer.status, answer.reason, h) + text)
            keep = body.reusable
            return req.keepAlive
        }
        var h = rules.withPolicy(rules.downstreamHeaders(answer.headers), port: port, dest: req.header("Sec-Fetch-Dest"))
        h.append(("Connection", req.keepAlive ? "keep-alive" : "close"))
        // the document or the strings: whole (a copy for the next start), left (304), or the copy goes (a sign-in, any other answer)
        if let kept, let store {
            switch a.copy {
            case .none: break
            case .drop: store.remove(kept)
            case .keep:
                let data = try body.all(limit: 8 << 20)
                store.put(kept, headers: rules.downstreamHeaders(answer.headers), body: data, lang: lang)
                h.append(("Content-Length", String(data.count)))
                try s.write(Http.head(answer.status, answer.reason, h) + data)
                keep = body.reusable
                if isOpen { events?.answered() }
                return req.keepAlive
            }
        }
        return try pass(answer, body, h, to: s, req: req, keep: &keep, stream: stream)
    }

    /// The window's first ask of a kept file (true once per name).
    private func firstAskOf(_ name: String) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        return firstAsk.insert(name).inserted
    }

    /// From now on every ask of the kept files is answered by the hub, none from the phone (it wants the sign-in: its form,
    /// not the hub as last seen); its 200s are still kept for the next start. Before the window's page starts again —
    /// else that start's first ask could still be answered from the phone.
    func answerFromHub() {
        lock.lock()
        defer { lock.unlock() }
        firstAsk.formUnion(PageStore.names)
        hubOnly = true
    }

    /// The page is brought back after iOS took its process: its document and strings come from the phone at once again, as
    /// at the open (the hub asked beside), so the chat as last seen is there before the hub answers, and without it.
    func answerFromPhone() {
        lock.lock()
        defer { lock.unlock() }
        if !hubOnly { firstAsk = [] }
    }

    /// A file answered from the phone asked of the hub beside: unchanged (304) — kept; another (200) — kept for the next
    /// start; any other answer — dropped. A phone the hub no longer knows, or a hub whose key changed, is said as for
    /// any request; no network — the copy stays.
    private func revalidate(_ name: String, target: String, headers: [Header], entry e: PageStore.Entry) {
        guard let store, isOpen else { return }
        var h = headers.filter { !["if-none-match", "if-modified-since"].contains($0.name.lowercased()) }
        h.append(("If-None-Match", e.etag))
        do {
            let (answer, data) = try client.get(target, headers: h, limit: 8 << 20)
            let a = ProxyAnswer.recheck(status: answer.status, body: data)
            if a.revoked, isOpen { events?.revoked() }
            switch a.copy {
            case .none: break
            case .keep: store.put(name, headers: rules.downstreamHeaders(answer.headers), body: data, lang: e.lang)
            case .drop: store.remove(name)
            }
        } catch {
            if (error as? ChannelFailure)?.reason == "key_changed", isOpen { events?.failed("key_changed") }
        }
    }

    /// The hub's answer to words the outbox keeps: their entry settled by its status, the answer passed whole (a refusal
    /// that says this phone is revoked is said as for any request).
    private func answered(_ entry: Outbox.Entry, _ answer: HttpResponseHead, _ hubReader: Reader, _ req: HttpRequest,
                          to s: SocketStream, keep: inout Bool) throws -> Bool {
        client.keep(answer, files: false, target: req.target)
        let body = try BodyReader(hubReader, head: answer, method: req.method)
        let text = try body.all(limit: OutboxSend.answerMax)
        if answer.status == 403, ProxyAnswer.revoked(text), isOpen { events?.revoked() }
        // the page reads its outcome from this answer right here, so the entry goes (one the hub did not take — 5xx,
        // 408, 429 — stays waiting for the outbox's next pass)
        if answer.status >= 500 || answer.status == 408 || answer.status == 429 {
            // the hub did not take it (a relay's 502 for a hub that is out): the phone sends it again — the page is told
            // "kept", as with no answer, not the hub's status (it would give the words back, and they would come twice)
            _ = outbox?.settle(entry.id, status: answer.status, answer: text)
            resend?.waiting()
            keep = body.reusable
            return try writeApp(AppRoutes.kept(entry), req, to: s)
        }
        _ = outbox?.drop(entry.id)
        resend?.heard()   // the hub took it: what else waits goes (after this entry's own outcome), the pause starts over
        var h = rules.downstreamHeaders(answer.headers)
        h.append(("Content-Length", String(text.count)))
        h.append(("Connection", req.keepAlive ? "keep-alive" : "close"))
        try s.write(Http.head(answer.status, answer.reason, h) + text)
        keep = body.reusable
        if isOpen { events?.answered() }
        return req.keepAlive
    }

    /// The hub's answer to the WebView as it comes: its head, then its body in chunks.
    private func pass(_ answer: HttpResponseHead, _ body: BodyReader, _ head: [Header], to s: SocketStream, req: HttpRequest,
                      keep: inout Bool, stream: Bool = false) throws -> Bool {
        var h = head
        if !Http.hasBody(answer, method: req.method) {
            h.append(("Content-Length", "0"))
            try s.write(Http.head(answer.status, answer.reason, h))
        } else {
            h.append(("Transfer-Encoding", "chunked"))
            try s.write(Http.head(answer.status, answer.reason, h))
            #if DEBUG
            // the hub's stream: how its first megabytes come (a big hub's first snapshot), in the debug build's log
            let t0 = Date()
            var sent = 0, told = 0
            if stream { NSLog("HubProxy stream %d head", answer.status) }
            #endif
            while let piece = try body.next() {
                try s.write(Http.chunk(piece))
                #if DEBUG
                sent += piece.count
                if stream, sent - told >= 256 * 1024, told < 4 * 1024 * 1024 {
                    told = sent
                    NSLog("HubProxy stream %d KB at %d ms", sent / 1024, Int(Date().timeIntervalSince(t0) * 1000))
                }
                #endif
            }
            try s.write(Http.lastChunk)
        }
        keep = body.reusable
        if isOpen { events?.answered() }
        return req.keepAlive
    }
}
