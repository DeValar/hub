import Foundation

/// What the loopback proxy answers, apart from how the bytes move (LoopbackProxy carries them): where a request goes —
/// the CSP report kept here, the page's kept copy, or the hub — and what the hub's reply means — the sign-in passed, a
/// refusal said whole, this phone revoked, the copy kept or dropped. Pure functions of the request and the reply: the
/// page's kept files are asked through `Kept`, in the order and only as far as the decision needs them. The Android
/// proxy has its own (Answer.kt); `swift test` goes through every branch.
public enum ProxyAnswer {
    /// Where the hub's sign-in form posts (modules/web/signin.py).
    public static let signin = "/signin"

    /// The page's kept files (PageStore and the window's first asks), asked by `route` only as far as it needs.
    public struct Kept {
        /// The window's first ask of this file (true once per name: the ask is counted).
        public let first: (String) -> Bool
        /// The copy kept for this language, or nil.
        public let copy: (_ name: String, _ lang: String) -> PageStore.Entry?
        /// Any copy kept, whatever its language.
        public let has: (String) -> Bool

        public init(first: @escaping (String) -> Bool, copy: @escaping (String, String) -> PageStore.Entry?,
                    has: @escaping (String) -> Bool) {
            self.first = first
            self.copy = copy
            self.has = has
        }
    }

    public enum Route: Equatable {
        /// The window's CSP report: logged here, 204, never to the hub.
        case report
        /// The window's first ask of a kept file with a copy: the copy at once, the hub asked beside.
        case copy(name: String, entry: PageStore.Entry)
        /// To the hub. `kept` — a kept file (its answer decides the next start's copy); `whole` — nothing kept yet:
        /// without the WebView's conditional headers, so that the whole answer comes, not a 304; `stream` — the hub's
        /// page stream (ended when silent).
        case hub(kept: String?, whole: Bool, stream: Bool)
    }

    /// What happens to the kept copy of a file after the hub's answer.
    public enum CopyAct: Equatable {
        /// Left as it is (not a kept file, the hub's 304, or a refusal said whole).
        case none
        /// The answer is the new copy (PageStore keeps it when it fits).
        case keep
        /// The copy goes (a sign-in, any other answer).
        case drop
    }

    /// What the hub's reply means. `refusal` — a JSON 403: read whole (it may say device_revoked, see `revoked`) and
    /// passed as the hub said it, the copy left.
    public struct Reply: Equatable {
        public let signedIn: Bool
        public let refusal: Bool
        public let copy: CopyAct
    }

    /// What a revalidation of a kept copy decides: the copy's fate and whether this phone is revoked.
    public struct Recheck: Equatable {
        public let copy: CopyAct
        public let revoked: Bool
    }

    /// The target's path, as the proxy has always cut it (the part before its first "?").
    static func path(_ target: String) -> Substring? { target.split(separator: "?", maxSplits: 1).first }

    /// Where a request goes. `web` — it came to the page's port; `kept` — nil when the phone keeps no files.
    public static func route(web: Bool, method: String, target: String, lang: String, kept: Kept?) -> Route {
        if web, path(target) == Substring(ProxyRules.report) { return .report }
        let name = web && method == "GET" ? PageStore.name(target) : nil
        guard let name, let kept else { return .hub(kept: nil, whole: false, stream: web && target.hasPrefix("/api/stream")) }
        if kept.first(name), let e = kept.copy(name, lang) { return .copy(name: name, entry: e) }
        return .hub(kept: name, whole: !kept.has(name), stream: web && target.hasPrefix("/api/stream"))
    }

    /// The window shows a failed request's reason only for the page's own document (Files' is their sheet's).
    public static func failTells(web: Bool, dest: String?) -> Bool { dest == "document" && web }

    /// The hub's reply to a request that went to it (`kept` from its `Route.hub`).
    public static func reply(web: Bool, method: String, target: String, kept: String?, status: Int,
                             contentType: String?) -> Reply {
        // the form passed: 303 to the page, its cookie in the jar now; a wrong try is the form again (401, 429)
        let signedIn = web && method == "POST" && path(target) == signin[...] && status == 303
        let refusal = status == 403 && contentType?.hasPrefix("application/json") == true
        let copy: CopyAct = kept == nil || refusal || status == 304 ? .none : status == 200 ? .keep : .drop
        return Reply(signedIn: signedIn, refusal: refusal, copy: copy)
    }

    /// A refusal's body says the hub no longer knows this phone.
    public static func revoked(_ body: Data) -> Bool {
        String(decoding: body, as: UTF8.self).contains("\"device_revoked\"")
    }

    /// The hub's answer to a kept copy asked beside: unchanged (304) — kept; another (200) — the new copy; else dropped
    /// (a 403 whose start says device_revoked: this phone is revoked too).
    public static func recheck(status: Int, body: Data) -> Recheck {
        switch status {
        case 304: return Recheck(copy: .none, revoked: false)
        case 200: return Recheck(copy: .keep, revoked: false)
        default: return Recheck(copy: .drop, revoked: status == 403 && revoked(body.prefix(4096)))
        }
    }
}
