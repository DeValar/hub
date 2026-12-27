import Foundation

public typealias Header = (name: String, value: String)

/// What the proxy decides about a request and a response, as pure functions (tests check them without sockets): who
/// may come in, which headers pass each way, how the hub's addresses turn into the proxy's, and the page's content
/// policy — the Android proxy adds the same.
public struct ProxyRules {
    public static let cookie = "hub_launch"
    public static let report = "/api/app/csp"
    public static let hashesHeader = "X-Hub-Script-Hashes"
    static let hop: Set<String> = ["connection", "keep-alive", "proxy-connection", "proxy-authorization",
                                   "proxy-authenticate", "te", "trailer", "transfer-encoding", "upgrade"]
    static let dropUp = hop.union(["host", "cookie", "accept-encoding", "content-length"])
    // the body passes as the hub sent it, compressed or not: the WebView decodes it (Content-Encoding stays)
    static let dropDown = hop.union(["set-cookie", "set-cookie2", "content-length"])

    public let webPort: Int
    public let filesPort: Int
    public let hubWeb: String     // "https://<route>.<s>[:port]"
    public let hubFiles: String   // "https://<route>-f.<s>[:port]"
    let secret: String

    public var localWeb: String { "http://127.0.0.1:\(webPort)" }
    public var localFiles: String { "http://127.0.0.1:\(filesPort)" }

    public init(webPort: Int, filesPort: Int, hubWeb: String, hubFiles: String, secret: String) {
        self.webPort = webPort
        self.filesPort = filesPort
        self.hubWeb = hubWeb
        self.hubFiles = hubFiles
        self.secret = secret
    }

    /// The launch secret's cookie must be there and the Host must be this very port: else 403, the hub never asked.
    /// `now`: the secret of the moment, when the proxy made a new one since (LoopbackProxy.renew).
    public func admitted(port: Int, host: String?, cookie: String?, secret now: String? = nil) -> Bool {
        guard host == "127.0.0.1:\(port)", let cookie else { return false }
        let prefix = "\(Self.cookie)="
        guard let got = cookie.split(separator: ";").map({ $0.trimmingCharacters(in: .whitespaces) })
            .first(where: { $0.hasPrefix(prefix) })?.dropFirst(prefix.count) else { return false }
        return Self.equal(Array(got.utf8), Array((now ?? secret).utf8))
    }

    static func equal(_ a: [UInt8], _ b: [UInt8]) -> Bool {
        guard a.count == b.count else { return false }
        var d: UInt8 = 0
        for i in 0..<a.count { d |= a[i] ^ b[i] }
        return d == 0
    }

    /// The request's headers as they go to the hub: no hop-by-hop, no cookie of the WebView, Origin/Referer the hub's;
    /// gzip asked of the hub when the WebView takes it (and only gzip — what the hub's server sends): the hub's first
    /// state is megabytes of JSON, a fifth of it compressed, on the whole way through the service to this phone.
    public func upstreamHeaders(_ headers: [Header]) -> [Header] {
        let gzip = headers.contains { $0.name.lowercased() == "accept-encoding" && $0.value.lowercased().contains("gzip") }
        return headers.filter { !Self.dropUp.contains($0.name.lowercased()) }.map { h in
            switch h.name.lowercased() {
            case "origin", "referer": return (h.name, toHub(h.value))
            default: return h
            }
        } + (gzip ? [("Accept-Encoding", "gzip")] : [])
    }

    /// The response's headers as they go to the WebView: no Set-Cookie (the jar has it), no length, Location local.
    public func downstreamHeaders(_ headers: [Header]) -> [Header] {
        headers.filter { !Self.dropDown.contains($0.name.lowercased()) }.map { h in
            let n = h.name.lowercased()
            return (n == "location" || n == "content-location") ? (h.name, toLocal(h.value)) : h
        }
    }

    /// What the system log gets of the page's CSP report: the directive it broke, never its addresses or samples (a
    /// document's URL may carry a session, a sample — the page's text; the audit, 08.12).
    public static func cspCategory(_ body: Data) -> String {
        let j = try? JSONSerialization.jsonObject(with: body, options: [.fragmentsAllowed])
        let r = (j as? [String: Any])?["csp-report"] as? [String: Any]
            ?? ((j as? [Any])?.first as? [String: Any])?["body"] as? [String: Any]
        let d = [r?["effective-directive"], r?["effectiveDirective"], r?["violated-directive"]]
            .compactMap { ($0 as? String)?.split(separator: " ").first.map(String.init) }.first { !$0.isEmpty }
        guard let d, LinkPolicy.matches(d, "^[a-z][a-z-]{0,39}$") else { return "unknown" }
        return d
    }

    public func toHub(_ v: String) -> String { Self.swap(Self.swap(v, localWeb, hubWeb), localFiles, hubFiles) }
    public func toLocal(_ v: String) -> String { Self.swap(Self.swap(v, hubWeb, localWeb), hubFiles, localFiles) }

    // an origin at the start of a URL, only as a whole origin (not "…:8787.evil.example")
    static func swap(_ v: String, _ from: String, _ to: String) -> String {
        if v == from || v.hasPrefix(from + "/") || v.hasPrefix(from + "?") || v.hasPrefix(from + "#") {
            return to + v.dropFirst(from.count)
        }
        return v
    }

    /// The page's policy on its top document (Sec-Fetch-Dest: document, text/html, from the page's port): enforced
    /// when the hub names the hashes of its inline scripts, report-only otherwise — as the Mac does.
    public func withPolicy(_ headers: [Header], port: Int, dest: String?) -> [Header] {
        let type = headers.first { $0.name.lowercased() == "content-type" }?.value ?? ""
        guard port == webPort, dest == "document", type.hasPrefix("text/html") else { return headers }
        let named = headers.filter { $0.name.lowercased() == Self.hashesHeader.lowercased() }.map(\.value)
            .joined(separator: " ")
        var inline: [String] = []
        for w in named.split(whereSeparator: { $0 == " " || $0 == "\t" }).map(String.init)
        where LinkPolicy.matches(w, #"^'sha256-[A-Za-z0-9+/]{43}='$"#) && !inline.contains(w) && inline.count < 64 {
            inline.append(w)
        }
        let name = named.isEmpty ? "Content-Security-Policy-Report-Only" : "Content-Security-Policy"
        return headers + [(name, policy(inline))]
    }

    public func policy(_ inline: [String]) -> String {
        [
            "default-src 'self'",
            (["script-src 'self'"] + inline).joined(separator: " "),
            "style-src 'self' 'unsafe-inline'",
            "img-src 'self' data: blob: https: \(localFiles)",
            "media-src 'self' blob: data: \(localFiles)",
            "connect-src 'self' \(localFiles)",
            "font-src 'self' data:",
            "frame-src 'self' \(localFiles)",
            "worker-src 'self'",
            "object-src 'none'",
            "base-uri 'self'",
            "form-action 'self'",
            "frame-ancestors 'self'",
            "report-uri \(Self.report)",
        ].joined(separator: "; ")
    }
}
