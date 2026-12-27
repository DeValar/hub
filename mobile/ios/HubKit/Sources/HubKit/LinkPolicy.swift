import Foundation

/// A hub's two origins in the window: its page and its Files, each "http://127.0.0.1:<port>" of the app's proxy.
public struct HubOrigins: Equatable {
    public let web: String
    public let files: String?
    public let origins: [String]

    public init(web: String, files: String?) {
        self.web = web
        self.files = files
        self.origins = [LinkPolicy.origin(web), files.flatMap { LinkPolicy.origin($0) }].compactMap { $0 }
    }
}

/// What a window of a hub may load, and what it may hand to the system browser: pure functions over URL strings, the
/// same decisions as the Android LinkPolicy and the Mac's desktop/src/policy.mjs, checked against the shared table
/// mobile/test/links.json. Whatever URLComponents cannot read is refused.
public enum LinkPolicy {
    public static let externalMax = 2048
    static let externalSchemes: Set<String> = ["http", "https", "mailto"]
    static let loopbackNames: Set<String> = ["localhost", "127.0.0.1", "::1", "0.0.0.0", "::"]

    public static func parse(_ url: String?) -> URLComponents? {
        guard let url, !url.isEmpty, let c = URLComponents(string: url), let s = c.scheme, !s.isEmpty else { return nil }
        return c
    }

    public static func matches(_ s: String, _ pattern: String) -> Bool {
        s.range(of: pattern, options: .regularExpression) != nil
    }

    static func host(_ c: URLComponents) -> String? {
        guard var h = c.percentEncodedHost ?? c.host else { return nil }
        h = h.lowercased()
        if h.hasPrefix("[") && h.hasSuffix("]") { h = String(h.dropFirst().dropLast()) }
        if h.hasSuffix(".") { h = String(h.dropLast()) }
        return h
    }

    /// This phone by any spelling: localhost (and *.localhost), 127.x, ::1, 0.0.0.0, a v4 inside v6, and a host
    /// written as one number (2130706433, 0x7f.1 — a browser reads it as an address).
    public static func isLoopback(_ c: URLComponents) -> Bool {
        guard let h = host(c) else { return false }
        if loopbackNames.contains(h) || h.hasSuffix(".localhost") { return true }
        if matches(h, #"^127\.\d{1,3}\.\d{1,3}\.\d{1,3}$"#) { return true }
        if matches(h, #"^::(ffff:)?[0-9a-f.:]+$"#) { return true }
        if matches(h, #"^(0x[0-9a-f]+|\d+)(\.(0x[0-9a-f]+|\d+)){0,3}$"#) {
            return !matches(h, #"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$"#) || h.hasPrefix("0.")
        }
        return false
    }

    /// May the system browser open it: http, https, mailto, short, no user or password, never this phone.
    public static func externalOk(_ url: String?) -> Bool {
        guard let url, !url.isEmpty, url.count <= externalMax, let c = parse(url), let scheme = c.scheme?.lowercased()
        else { return false }
        guard externalSchemes.contains(scheme) else { return false }
        if scheme == "mailto" { return true }
        if c.user != nil || c.password != nil { return false }
        guard let h = host(c), !h.isEmpty else { return false }
        return !isLoopback(c)
    }

    public static func isHub(_ url: String?, _ hub: HubOrigins) -> Bool {
        guard let o = origin(url) else { return false }
        return hub.origins.contains(o)
    }

    /// A navigation of the window: "allow" (stays), "external" (the system browser), "deny".
    public static func navigation(_ url: String?, _ hub: HubOrigins, mainFrame: Bool = true) -> String {
        guard let c = parse(url) else { return (!mainFrame && url == "about:blank") ? "allow" : "deny" }
        if isHub(url, hub) { return "allow" }
        if !mainFrame {
            return (c.scheme?.lowercased() == "https" || url == "about:blank" || url == "about:srcdoc") ? "allow" : "deny"
        }
        return externalOk(url) ? "external" : "deny"
    }

    /// The page's own way to its list of hubs (the "Hubs" item of its ☰ menu, shown only to a window that says so in its
    /// User-Agent): a main-frame link to this address, nothing after it. It closes the window like the edge swipe does and
    /// carries no data. An earlier app refuses the address as any other scheme.
    public static let hubsLink = "hub-app:hubs"
    /// The hub's page or its sign-in form, not another document of its origin (a picture, a video, a file shown in the window).
    public static func isPage(_ url: String?) -> Bool {
        url.flatMap { URLComponents(string: $0) }.map { ["", "/", "/signin"].contains($0.path) } ?? false
    }

    public static func isHubsLink(_ url: String?) -> Bool { url == hubsLink }

    /// window.open from the page: "hub" (loads in this window), "trampoline", "external", "deny".
    public static func windowOpen(_ url: String?, _ hub: HubOrigins) -> String {
        guard let url, !url.isEmpty, url != "about:blank" else { return "trampoline" }
        if isHub(url, hub) { return "hub" }
        return externalOk(url) ? "external" : "deny"
    }

    /// "scheme://host:port" of an http(s) URL with its port spelled out, or nil.
    public static func origin(_ url: String?) -> String? {
        guard let c = parse(url), let scheme = c.scheme?.lowercased(), scheme == "http" || scheme == "https",
              let h = host(c), !h.isEmpty else { return nil }
        let port = c.port ?? (scheme == "https" ? 443 : 80)
        return "\(scheme)://\(h):\(port)"
    }
}
