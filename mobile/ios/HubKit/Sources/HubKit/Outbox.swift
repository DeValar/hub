import Foundation

/// The owner's words on their way to the hub, kept on the phone until the hub answers (spec d3626933 §2.4): a message
/// (POST /api/send) or a card's answer (POST /api/answer) whose X-Hub-Client-Id is the client_id of its body — the core
/// takes a repeat of the same client_id as the same one, so sending it again is safe. Written before it goes; what the
/// hub answers decides its state by the status alone (the body is the page's to read):
///
///     waiting   no answer, 5xx, 408, 429 — sent again by the proxy when the hub is back, for retryFor from its first try
///     answered  any 2xx — the hub has it (accepted or queued: the page reads which from the answer and drops the entry)
///     refused   4xx but 401, 408, 429 — the page shows why with the words
///     paused    401 — the page's sign-in is gone: nothing goes until the page asks again (again())
///     stale     waiting past retryFor — not sent again by itself: the hub may have handed the words on by now (a
///               session gone), or forgotten the client_id; the person decides
///
/// Kept sealed in the hub's DataStore (its own folder), one value an entry, in the order they were written. The same as
/// Android's Outbox; the cases both check are mobile/test/outbox.json.
public final class Outbox {
    public struct Entry: Equatable {
        public let id: String
        public let at: Int64
        public let target: String
        public let type: String
        public let body: Data
        public let state: String
        public let status: Int
        public let answer: Data
    }

    public static let header = "X-Hub-Client-Id"
    /// The answer the page gets for an entry kept with no answer from the hub: "on the phone, it goes when it can".
    public static let keptHeader = "X-Hub-Outbox"
    public static let targets: Set<String> = ["/api/send", "/api/answer"]
    public static let retryFor: Int64 = 10 * 60_000
    static let day: Int64 = 86_400_000
    public static let waiting = "waiting", answered = "answered", refused = "refused", paused = "paused", stale = "stale"
    static let prefix = "outbox"

    public static func validId(_ id: String) -> Bool { id.range(of: #"^outbox\.[a-z0-9_-]{8,64}$"#, options: .regularExpression) != nil }
    static func validClientId(_ c: String) -> Bool { c.range(of: #"^[a-z0-9_-]{8,64}$"#, options: .regularExpression) != nil }

    private let store: DataStore
    private let now: () -> Int64
    private let lock = NSRecursiveLock()

    public init(store: DataStore, now: @escaping () -> Int64 = { Int64(Date().timeIntervalSince1970 * 1000) }) {
        self.store = store
        self.now = now
    }

    /// A request the outbox takes: written now (waiting), or nil when it is not one (it goes as any request).
    public func admit(method: String, target: String, headers: [(String, String)], body: Data?) -> Entry? {
        let path = target.split(separator: "?", maxSplits: 1, omittingEmptySubsequences: false).first.map(String.init) ?? target
        guard method == "POST", Self.targets.contains(path), let body,
              let cid = headers.first(where: { $0.0.lowercased() == Self.header.lowercased() })?.1, Self.validClientId(cid),
              body.range(of: Data("\"client_id\":\"\(cid)\"".utf8)) != nil else { return nil }
        let type = headers.first { $0.0.lowercased() == "content-type" }?.1 ?? "application/json"
        lock.lock()
        defer { lock.unlock() }
        let id = "\(Self.prefix).\(cid)"
        if let kept = get(id) { return kept }   // the same send again
        let e = Entry(id: id, at: now(), target: target, type: type, body: body, state: Self.waiting, status: 0, answer: Data())
        return write(e) ? e : nil
    }

    /// What the hub said to an entry's try (status 0: no answer); -> the entry as it is now, nil when it is gone OR its
    /// new state did not reach the disk — then it stays as it was there (waiting: due() gives it again, and the core takes
    /// the repeat as the same send). A caller does not forget an entry on nil: get() says which.
    @discardableResult
    public func settle(_ id: String, status: Int, answer: Data) -> Entry? {
        lock.lock()
        defer { lock.unlock() }
        guard let e = get(id) else { return nil }
        let state: String
        switch status {
        case 200...299: state = Self.answered
        case 401: state = Self.paused
        case 400...499 where status != 408 && status != 429: state = Self.refused
        default: state = Self.waiting
        }
        let next = Entry(id: e.id, at: e.at, target: e.target, type: e.type, body: e.body, state: state, status: status,
                         answer: state == Self.waiting ? e.answer : answer)
        return write(next) ? next : nil   // not on the disk: it stays there as it was
    }

    /// The entries to send again now, oldest first; a waiting one past retryFor turns stale here.
    public func due() -> [Entry] {
        lock.lock()
        defer { lock.unlock() }
        return list().filter { $0.state == Self.waiting }.compactMap { e in
            if now() - e.at < Self.retryFor { return e }
            write(Entry(id: e.id, at: e.at, target: e.target, type: e.type, body: e.body, state: Self.stale, status: e.status, answer: e.answer))
            return nil
        }
    }

    /// Every entry, oldest first (an answered one older than a day goes: the core keeps a client_id for a day).
    public func list() -> [Entry] {
        lock.lock()
        defer { lock.unlock() }
        return store.get(["\(Self.prefix).*"]).compactMap { read($0.0, $0.1) }.filter { e in
            let old = e.state == Self.answered && now() - e.at > Self.day
            if old { try? store.delete(e.id) }
            return !old
        }.sorted { ($0.at, $0.id) < ($1.at, $1.id) }
    }

    public func get(_ id: String) -> Entry? {
        guard Self.validId(id), let v = store.get([id]).first?.1 else { return nil }
        return read(id, v)
    }

    /// The person's "send again" (a refused, stale or paused one): waiting anew, its time from now.
    @discardableResult
    public func again(_ id: String) -> Entry? {
        lock.lock()
        defer { lock.unlock() }
        guard let e = get(id) else { return nil }
        if e.state == Self.waiting || e.state == Self.answered { return e }
        let next = Entry(id: e.id, at: now(), target: e.target, type: e.type, body: e.body, state: Self.waiting, status: 0, answer: Data())
        return write(next) ? next : nil
    }

    /// -> false when the entry is still on the disk (the page is told, 507, and asks again).
    @discardableResult
    public func drop(_ id: String) -> Bool {
        guard Self.validId(id) else { return true }
        return (try? store.delete(id)) != nil
    }

    @discardableResult
    private func write(_ e: Entry) -> Bool {
        let o: [String: Any] = ["at": e.at, "target": e.target, "type": e.type, "body": e.body.base64EncodedString(),
                                "state": e.state, "status": e.status, "answer": e.answer.base64EncodedString()]
        guard let d = try? JSONSerialization.data(withJSONObject: o) else { return false }
        return (try? store.put(e.id, d)) != nil
    }

    private func read(_ id: String, _ v: Data) -> Entry? {
        guard let o = try? JSONSerialization.jsonObject(with: v) as? [String: Any],
              let at = (o["at"] as? NSNumber)?.int64Value, let target = o["target"] as? String, let type = o["type"] as? String,
              let body = (o["body"] as? String).flatMap({ Data(base64Encoded: $0) }), let state = o["state"] as? String,
              let status = (o["status"] as? NSNumber)?.intValue,
              let answer = (o["answer"] as? String).flatMap({ Data(base64Encoded: $0) }) else { return nil }
        return Entry(id: id, at: at, target: target, type: type, body: body, state: state, status: status, answer: answer)
    }
}
