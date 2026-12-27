import Foundation
import HubKit
import Network
import Security

/// Why the channel could not bring an answer, in the shell's words (the same codes as the Android side): the hub's key
/// changed, no network, the service or hub out of reach, TLS, or something else of the channel.
struct ChannelFailure: Error, CustomStringConvertible {
    let reason: String
    let detail: String
    var description: String { "\(reason): \(detail)" }
}

/// One TLS connection to one of the hub's two names, read and written as a blocking stream on the caller's thread
/// (the proxy gives each WebView connection its own thread). TLS 1.3 only, HTTP/1.1 by ALPN, the hub's key pinned
/// (no CA: only the SPKI of its certificate decides, §3.2), the device's identity offered when there is one (§3.4).
final class Upstream: ByteSource {
    let conn: NWConnection
    let queue = DispatchQueue(label: "hub-upstream")
    private var pinMismatch = false
    private let lock = NSLock()

    /// The direct way at home (hub spec d3212826 §5.3): the hub's private address and its direct port, no name
    /// (an address: no SNI leaves the phone), only Wi-Fi or cable — never a VPN's routes, never cellular.
    let isDirect: Bool
    /// the direct way ended on the local network refused by the person (Settings → Privacy → Local Network)
    private(set) var localNetworkDenied = false
    /// The client's epoch when it was made (HubClient.drain starts a new one: the background, a new network): one of an
    /// earlier epoch is never used again — its way may be gone without a word, and a request on it would wait for good.
    var epoch = 0
    /// When its last answer was read to the end (the proxy keeps it for the WebView connection's next request): idle
    /// longer than HubClient.idleFor — not used again, as in the client's pool.
    var idleSince: Date?

    /// host — the name the service routes by (SNI); dialPort — a debug build's local stand instead of DNS; direct —
    /// the hub's address and direct port at home instead of the service.
    init(host: String, port: Int, dialPort: Int?, pin: String, identity: SecIdentity?, direct: (String, Int)? = nil) {
        isDirect = direct != nil
        let tls = NWProtocolTLS.Options()
        let o = tls.securityProtocolOptions
        sec_protocol_options_set_min_tls_protocol_version(o, .TLSv13)
        if direct == nil { sec_protocol_options_set_tls_server_name(o, host) }
        sec_protocol_options_add_tls_application_protocol(o, "http/1.1")
        if let identity, let id = sec_identity_create(identity) {
            sec_protocol_options_set_local_identity(o, id)
        }
        let check = Upstream.Pin(pin: pin)
        sec_protocol_options_set_verify_block(o, { _, trust, complete in
            complete(check.ok(sec_trust_copy_ref(trust).takeRetainedValue()))
        }, DispatchQueue(label: "hub-verify"))
        let tcp = NWProtocolTCP.Options()
        tcp.noDelay = true
        tcp.connectionTimeout = 15
        if direct != nil { tcp.connectionTimeout = 2 }
        let params = NWParameters(tls: tls, tcp: tcp)
        if direct != nil { params.prohibitedInterfaceTypes = [.cellular, .other, .loopback] }   // VPN interfaces are .other
        let endpoint: NWEndpoint = direct.map { .hostPort(host: NWEndpoint.Host($0.0), port: NWEndpoint.Port(rawValue: UInt16($0.1))!) }
            ?? dialPort.map { .hostPort(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: UInt16($0))!) }
            ?? .hostPort(host: NWEndpoint.Host(host), port: NWEndpoint.Port(rawValue: UInt16(port))!)
        conn = NWConnection(to: endpoint, using: params)
        pinCheck = check
    }

    private let pinCheck: Pin

    /// The pin as the TLS handshake sees it: the leaf's SPKI must equal the QR's `k`, byte for byte.
    final class Pin {
        let pin: String
        var mismatch = false
        init(pin: String) { self.pin = pin }
        func ok(_ trust: SecTrust) -> Bool {
            guard let chain = SecTrustCopyCertificateChain(trust) as? [SecCertificate], let leaf = chain.first,
                  let spki = Der.spki(ofCertificate: Array(SecCertificateCopyData(leaf) as Data)) else {
                mismatch = true
                return false
            }
            let good = Der.same(Der.pin(spki: spki), pin)
            if !good { mismatch = true }
            return good
        }
    }

    /// Connects or throws the reason; at most `timeout` seconds.
    func open(timeout: TimeInterval = 20) throws {
        let ready = DispatchSemaphore(value: 0)
        var failure: ChannelFailure?
        var done = false
        conn.stateUpdateHandler = { [weak self] state in
            guard let self else { return }
            self.lock.lock()
            defer { self.lock.unlock() }
            if done { return }
            switch state {
            case .ready:
                done = true
                ready.signal()
            case .waiting(let e) where self.isDirect:
                // the direct way: the system's local network question may be on the screen — wait for the person (the
                // caller's timeout bounds it); a no (or a no given earlier) ends it at once, with no 1.5 s spent
                if case .localNetworkDenied? = self.conn.currentPath?.unsatisfiedReason {
                    self.localNetworkDenied = true
                    failure = self.failure(e)
                    done = true
                    ready.signal()
                }
            case .waiting(let e), .failed(let e):
                failure = self.failure(e)
                done = true
                ready.signal()
            case .cancelled:
                failure = failure ?? ChannelFailure(reason: "channel", detail: "cancelled")
                done = true
                ready.signal()
            default:
                break
            }
        }
        conn.start(queue: queue)
        if ready.wait(timeout: .now() + timeout) == .timedOut {
            conn.cancel()
            throw ChannelFailure(reason: "unreachable", detail: "timeout")
        }
        if let failure {
            conn.cancel()
            throw failure
        }
    }

    func failure(_ e: NWError) -> ChannelFailure {
        if pinCheck.mismatch { return ChannelFailure(reason: "key_changed", detail: "\(e)") }
        switch e {
        case .dns: return ChannelFailure(reason: "offline", detail: "\(e)")
        case .tls: return ChannelFailure(reason: "tls", detail: "\(e)")
        case .posix(let c):
            switch c {
            case .ENETDOWN, .ENETUNREACH, .ENOTCONN: return ChannelFailure(reason: "offline", detail: "\(e)")
            case .ECONNREFUSED, .ETIMEDOUT, .EHOSTUNREACH, .EHOSTDOWN, .ECONNRESET:
                return ChannelFailure(reason: "unreachable", detail: "\(e)")
            default: return ChannelFailure(reason: "channel", detail: "\(e)")
            }
        default: return ChannelFailure(reason: "channel", detail: "\(e)")
        }
    }

    func write(_ data: Data) throws {
        let sent = DispatchSemaphore(value: 0)
        var err: NWError?
        conn.send(content: data, completion: .contentProcessed { e in
            err = e
            sent.signal()
        })
        sent.wait()
        if let err { throw failure(err) }
    }

    /// Set while it carries the hub's page stream: no byte this long and the connection is dead (the stream says
    /// something every 15 s; a connection the network dropped without a word — after the background, a NAT gone —
    /// would block a read for hours, and the page would show an old state as the live one).
    var readFor: TimeInterval?

    /// ByteSource: blocks until bytes come (at most `readFor`); 0 at the end of the stream.
    func read(into buffer: UnsafeMutableRawBufferPointer) throws -> Int {
        let got = DispatchSemaphore(value: 0)
        var data: Data?
        var end = false
        var err: NWError?
        conn.receive(minimumIncompleteLength: 1, maximumLength: buffer.count) { d, _, complete, e in
            data = d
            end = complete
            err = e
            got.signal()
        }
        waiting.lock()
        let cut = closed
        reading = got
        waiting.unlock()
        defer {
            waiting.lock()
            reading = nil
            waiting.unlock()
        }
        if cut { throw ChannelFailure(reason: "channel", detail: "closed") }
        if let t = readFor {
            if got.wait(timeout: .now() + t) == .timedOut {
                close()
                throw ChannelFailure(reason: "channel", detail: "no byte in \(Int(t)) s")
            }
        } else {
            got.wait()
        }
        waiting.lock()
        let wasCut = closed
        waiting.unlock()
        if wasCut { throw ChannelFailure(reason: "channel", detail: "closed") }
        if let d = data, !d.isEmpty {
            d.copyBytes(to: buffer.bindMemory(to: UInt8.self), count: d.count)
            return d.count
        }
        if let err { throw failure(err) }
        return end ? 0 : 0
    }

    private let waiting = NSLock()
    private var reading: DispatchSemaphore?
    private var closed = false

    /// The connection ends; a read waiting on it ends now too (a cancel does not always answer a pending receive).
    func close() {
        waiting.lock()
        closed = true
        let r = reading
        waiting.unlock()
        conn.cancel()
        r?.signal()
    }
}

/// The hub as the channel reaches it: one hub's names, pin and identity, its idle connections kept for the next request, the hub's
/// cookie jar on every request (the WebView never sees it), and a plain request for the app's own calls.
final class HubClient {
    let channel: Channel
    let identity: () -> SecIdentity?
    let cookies: CookieJar
    let saveCookies: (Data) -> Void

    init(channel: Channel, identity: @escaping () -> SecIdentity?, cookies: CookieJar, saveCookies: @escaping (Data) -> Void) {
        self.channel = channel
        self.identity = identity
        self.cookies = cookies
        self.saveCookies = saveCookies
    }

    // ---- the two ways (hub spec d3212826 §5): through the service, as always, and at home straight to the hub's direct
    // port. Each destination (the page, Files) keeps its own PathState; the TLS, the Host and the cookies are the same
    // on both, so the page never tells them apart. A direct connection that answers with another key is someone
    // else's address — that way is not taken, nothing is said (never "the hub's key changed", never a re-pairing).

    private(set) var direct: Direct?
    let web = PathState()
    let filesWay = PathState()
    private var addr: String?                 // the address a probe reached
    private let addrLock = NSLock()
    /// a Wi-Fi or cable network is there now (the window's path monitor); false — nothing direct is tried
    var localNetwork: () -> Bool = { false }
    /// a destination's way changed: the window tells the list and moves the page's stream
    var changed: (_ files: Bool) -> Void = { _ in }
    /// the person refused the local network: the list says where to allow it
    private(set) var localNetworkDenied = false

    private func state(_ files: Bool) -> PathState { files ? filesWay : web }

    /// hello named the direct port (or none): a different one — both destinations start over
    func learned(_ d: Direct?) {
        guard d != direct else { return }
        direct = d
        reset()
    }

    /// a new network, back from the background, a new address: both destinations start over, the idle ones close
    func reset() {
        addrLock.lock(); addr = nil; addrLock.unlock()
        web.reset()
        filesWay.reset()
        drain(forever: false)
        changed(false)
        changed(true)
    }

    private func relayConnect(files: Bool) throws -> Upstream {
        let u = Upstream(host: files ? channel.filesHost : channel.webHost, port: 443, dialPort: channel.dialPort,
                         pin: channel.pin, identity: identity())
        try u.open()
        return u
    }

    private func directConnect(files: Bool, at a: String, port: Int, wait: TimeInterval) throws -> Upstream {
        let u = Upstream(host: files ? channel.filesHost : channel.webHost, port: port, dialPort: nil,
                         pin: channel.pin, identity: identity(), direct: (a, port))
        do {
            try u.open(timeout: wait)
        } catch {
            if u.localNetworkDenied { localNetworkDenied = true }
            throw error
        }
        localNetworkDenied = false
        return u
    }

    /// the first local network question waits for the person; after it, 1.5 s
    private var waitFor: TimeInterval { UserDefaults.standard.bool(forKey: Self.askedKey) ? 1.5 : 60 }
    static let askedKey = "hub.direct.asked"

    /// A new connection, of the epoch it was begun in (a drain meanwhile makes it one of before).
    func connect(files: Bool) throws -> Upstream {
        let e = epochNow
        let u = try connectNow(files: files)
        u.epoch = e
        return u
    }

    private func connectNow(files: Bool) throws -> Upstream {
        let st = state(files)
        let d = direct
        let port = d?.port(files: files)
        let can = d != nil && port != nil && localNetwork()
        let (plan, g) = st.plan(canDirect: can)
        if plan == .direct, let d, let port {
            addrLock.lock(); let a = addr; addrLock.unlock()
            if let a {
                do {
                    return try directConnect(files: files, at: a, port: port, wait: 1.5)
                } catch {
                    st.directFailed()      // the way is gone (left home, the hub moved): this one through the service
                    changed(files)
                }
            }
        }
        if plan == .relayAndProbe, let d, let port { probe(files: files, gen: g, direct: d, port: port) }
        do {
            return try relayConnect(files: files)
        } catch {
            // the service cannot be reached: at home without the internet the direct port may still be there
            guard can, let d, let port, st.relayFailed() else { throw error }
            let (again, g2) = st.plan(canDirect: true)
            guard again == .relayAndProbe, let got = reach(files: files, direct: d, port: port, wait: 1.5) else {
                st.probed(g2, ok: false)
                changed(files)
                throw error
            }
            st.probed(g2, ok: true)
            changed(files)
            return got
        }
    }

    /// a probe beside the connection through the service: each address at once; the first that opens (TLS with the
    /// pin, the device's certificate) is the way — its connection waits in the pool for the next request
    private func probe(files: Bool, gen g: Int, direct d: Direct, port: Int) {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self else { return }
            let first = !UserDefaults.standard.bool(forKey: Self.askedKey)
            let e = self.epochNow
            let got = self.reach(files: files, direct: d, port: port, wait: self.waitFor)
            if first { UserDefaults.standard.set(true, forKey: Self.askedKey) }
            if let got {
                got.epoch = e
                self.give(got, files: files)
            }
            self.state(files).probed(g, ok: got != nil)
            self.changed(files)
        }
    }

    /// a direct connection to each address at once: the first that opened (the others closed), or nil
    private func reach(files: Bool, direct d: Direct, port: Int, wait: TimeInterval) -> Upstream? {
        let group = DispatchGroup()
        let lock = NSLock()
        var won: Upstream?
        for a in d.addrs {
            group.enter()
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                defer { group.leave() }
                guard let self, let u = try? self.directConnect(files: files, at: a, port: port, wait: wait) else { return }
                lock.lock()
                if won == nil {
                    won = u
                    lock.unlock()
                    self.addrLock.lock(); self.addr = a; self.addrLock.unlock()
                } else {
                    lock.unlock()
                    u.close()
                }
            }
        }
        group.wait()
        return won
    }

    // ---- the idle connections: each new one costs the way to the service and a whole handshake with the hub (and
    // the device key's signature), so one that carried an answer to its end waits here for the next WebView connection

    static let idleFor: TimeInterval = 20   // older than this — closed, not lent: the way in between may have dropped it
    static let idleMost = 6                 // per name: as many as the WebView opens to one origin

    private let poolLock = NSLock()
    private var idle: [Bool: [(u: Upstream, at: Date)]] = [:]
    private var drained = false
    /// drain() starts a new epoch: a connection made before it is never lent or used again
    private var epoch = 0

    var epochNow: Int {
        poolLock.lock()
        defer { poolLock.unlock() }
        return epoch
    }

    /// A connection the proxy kept for a WebView connection's next request may carry it: made in this epoch (not
    /// before the background or a new network) and idle no longer than the pool's own.
    func fits(_ u: Upstream) -> Bool {
        poolLock.lock()
        defer { poolLock.unlock() }
        return u.epoch == epoch && Date().timeIntervalSince(u.idleSince ?? Date()) < Self.idleFor
    }

    /// A ready connection: the freshest idle one (`reused` — a failure on it may only mean the hub closed it
    /// meanwhile), else a new one; `fresh` — a new one whatever is idle.
    func take(files: Bool, fresh: Bool = false) throws -> (upstream: Upstream, reused: Bool) {
        var got: Upstream?
        var stale: [Upstream] = []
        // only a connection of the destination's way now: the page's stream moved home must not ride an idle one of the
        // service (and one of a way that failed is no use)
        let way = state(files).way
        poolLock.lock()
        while !fresh, let last = idle[files]?.popLast() {
            let fits = way == .direct ? last.u.isDirect : way == .relay ? !last.u.isDirect : true
            if fits && Date().timeIntervalSince(last.at) < Self.idleFor {
                got = last.u
                break
            }
            stale.append(last.u)
        }
        poolLock.unlock()
        stale.forEach { $0.close() }
        if let got { return (got, true) }
        return (try connect(files: files), false)
    }

    /// A connection whose answer was read to its end, back for the next request (idle since its last answer, not since
    /// the WebView let it go); beyond the room, or made before the last drain, it closes.
    func give(_ u: Upstream, files: Bool) {
        poolLock.lock()
        let room = !drained && u.epoch == epoch && (idle[files]?.count ?? 0) < Self.idleMost
        if room { idle[files, default: []].append((u, u.idleSince ?? Date())) }
        poolLock.unlock()
        if !room { u.close() }
    }

    /// Opens `count` connections ahead, in parallel, while the window comes up: the page's first requests find them ready.
    func warm(files: Bool, count: Int) {
        for _ in 0..<count {
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                guard let self, let u = try? self.connect(files: files) else { return }
                self.give(u, files: files)
            }
        }
    }

    /// The window closed (`forever`): the idle ones close, and so does any given back later. The app went to the
    /// background or the network changed (not `forever`): the idle ones close and a new epoch starts — a connection
    /// of before (one a WebView connection keeps, one on its way back) is closed when it comes, never used again: after
    /// a while in the background its way may be gone without a word (a NAT forgot it), and a request written on it
    /// waited for good (a tester, 11.12: the page's files never came, the list stayed a skeleton).
    func drain(forever: Bool = true) {
        poolLock.lock()
        if forever { drained = true }
        epoch += 1
        let all = idle.values.flatMap { $0.map(\.u) }
        idle = [:]
        poolLock.unlock()
        all.forEach { $0.close() }
    }

    deinit { idle.values.forEach { $0.forEach { $0.u.close() } } }

    var hostHeader: (Bool) -> String {
        { files in (files ? self.channel.filesHost : self.channel.webHost) + (self.channel.dialPort.map { ":\($0)" } ?? "") }
    }

    /// The request's head to the hub, with the jar's cookies of that host.
    func head(method: String, target: String, files: Bool, headers: [Header], bodyLength: Int?) -> Data {
        var h: [Header] = [("Host", hostHeader(files))]
        h += headers
        if let c = cookies.header(host: files ? channel.filesHost : channel.webHost, path: target) { h.append(("Cookie", c)) }
        if let n = bodyLength { h.append(("Content-Length", String(n))) }
        var s = "\(method) \(target) HTTP/1.1\r\n"
        for x in h where Http.safe(x) {
            s += "\(x.name): \(x.value)\r\n"
        }
        s += "\r\n"
        return s.data(using: .isoLatin1) ?? Data(s.utf8)
    }

    /// Set-Cookie of an answer into the jar; the persistent ones written down.
    func keep(_ head: HttpResponseHead, files: Bool, target: String) {
        var changed = false
        for c in head.all("Set-Cookie") {
            if cookies.take(c, host: files ? channel.filesHost : channel.webHost, path: target) { changed = true }
        }
        if changed { saveCookies(cookies.saved()) }
    }

    /// A GET of the page's own beside its answer from the phone (the kept files asked again, LoopbackProxy): the
    /// answer's head and body (at most `limit` bytes), on a connection of the pool.
    func get(_ target: String, headers: [Header], limit: Int) throws -> (HttpResponseHead, Data) {
        try call("GET", target, headers: headers, body: nil, limit: limit)
    }

    /// A request of the page's own made again by the app (the outbox, OutboxSend): the same, with its body.
    func call(_ method: String, _ target: String, headers: [Header], body: Data?, limit: Int) throws -> (HttpResponseHead, Data) {
        let (u, _) = try take(files: false)
        var kept = false
        defer { if !kept { u.close() } }
        try u.write(head(method: method, target: target, files: false, headers: headers, bodyLength: body?.count) + (body ?? Data()))
        let r = Reader(u)
        do {
            let h = try Http.readResponse(r)
            keep(h, files: false, target: target)
            let b = try BodyReader(r, head: h, method: method)
            let data = try b.all(limit: limit)
            if b.reusable {
                kept = true
                give(u, files: false)
            }
            return (h, data)
        } catch let e as BadRequest {
            throw ChannelFailure(reason: "channel", detail: e.description)
        }
    }

    /// The keeper's own stream of the hub (spec d3626933 §2.2): a connection of its own (never back into the pool), no
    /// byte for `silence` — a dead one, ended; its body piece by piece. A JSON 403 is read whole: device_revoked says
    /// this phone is no longer known.
    func stream(_ target: String, headers: [Header], silence: TimeInterval) throws -> StreamKeeper.Hub {
        let u = try connect(files: false)
        do {
            try u.write(head(method: "GET", target: target, files: false, headers: headers + [GzipBody.ask], bodyLength: nil))
            u.readFor = silence
            let r = Reader(u)
            let h = try Http.readResponse(r)
            keep(h, files: false, target: target)
            let body = try BodyReader(r, head: h, method: "GET")
            let next = try GzipBody.reader(encoding: h.header("Content-Encoding")) { try body.next() }
            var revoked = false
            if h.status == 403, h.header("Content-Type")?.hasPrefix("application/json") == true {
                var said = Data()
                while said.count <= 4096, let d = try? next() { said += d }
                revoked = ProxyAnswer.revoked(said)
            }
            return StreamKeeper.Hub(status: h.status, next: next, revoked: revoked, close: { u.close() })
        } catch let e as BadRequest {
            u.close()
            throw ChannelFailure(reason: "channel", detail: e.description)
        } catch {
            u.close()
            throw error
        }
    }

    /// One whole request of the app itself (hello, pairing): its status and body.
    func request(_ method: String, _ target: String, json: Data? = nil) throws -> (Int, Data) {
        // a kept connection: the hello's one carries the window's first requests then
        let u = try connect(files: false)
        var kept = false
        defer { if !kept { u.close() } }
        var headers: [Header] = [("X-Hub", "1"), ("User-Agent", HubWindow.userAgentMark)]
        if json != nil { headers.append(("Content-Type", "application/json")) }
        try u.write(head(method: method, target: target, files: false, headers: headers, bodyLength: json?.count ?? (method == "POST" ? 0 : nil)) + (json ?? Data()))
        let r = Reader(u)
        do {
            let h = try Http.readResponse(r)
            keep(h, files: false, target: target)
            let b = try BodyReader(r, head: h, method: method)
            let data = try b.all()
            if b.reusable {
                kept = true
                give(u, files: false)
            }
            return (h.status, data)
        } catch let e as BadRequest {
            throw ChannelFailure(reason: "channel", detail: e.description)
        }
    }
}
