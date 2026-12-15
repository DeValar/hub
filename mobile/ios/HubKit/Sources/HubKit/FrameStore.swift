import CryptoKit
import Foundation

/// The hub's stream as the phone last had it (spec d3626933 §2.2): the frames of one connection from its start — its
/// snapshot, then every patch after it — as the hub sent them, never read as the hub's events (the page alone does that,
/// with its own code). One connection is one generation: a folder of its own with the snapshot and the patches; the
/// pointer `current` turns to a new generation only once its snapshot is whole on the disk, then the older folders go —
/// a patch of an earlier connection never meets a later snapshot. Each frame is sealed apart with the hub's key, its
/// generation and place bound into the seal: a frame cut short, swapped or moved opens no more, and reading stops there.
/// The snapshot and the pointer are fsynced; a patch is not (one per event): a crash loses the last patches, and the page
/// shows an earlier state until the live one. The same as Android's FrameStore.
public final class FrameStore {
    public struct Frame: Equatable {
        public let event: String
        public let data: Data
        public init(event: String, data: Data) {
            self.event = event
            self.data = data
        }
    }

    public struct Kept {
        public let gen: Int64
        public let frames: [Frame]
        public let snapshotBytes: Int
        public let patchBytes: Int
    }

    /// One frame at most (a big hub's snapshot is megabytes).
    public static let most = 64 * 1024 * 1024
    public static let grow = 2
    public static let mostPatches = 8 * 1024 * 1024

    let dir: URL
    private let key: SymmetricKey
    private let lock = NSLock()
    private var gen: Int64 = -1
    private var count = 0
    private var patchBytes = 0
    private var snapshotBytes = 0
    private var out: FileHandle?

    public init(dir: URL, key: SymmetricKey) {
        self.dir = dir
        self.key = key
    }

    /// A new connection's first frame: a generation of its own, the one kept from now on (throws when its snapshot could
    /// not reach the disk: nothing is kept then, the earlier generation stays). Its number is never used again, a drop()
    /// and a restart between: the highest one used stays in `last` — a frame of before never opens under a later snapshot.
    public func begin(_ snapshot: Frame) throws {
        lock.lock()
        defer { lock.unlock() }
        closeLocked()
        let next = max(gen, pointer() ?? 0, number("last") ?? 0) + 1
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        var d = dir
        var v = URLResourceValues()
        v.isExcludedFromBackup = true
        try? d.setResourceValues(v)
        try write(dir.appendingPathComponent("last"), Data(String(next).utf8))
        let g = dir.appendingPathComponent("gen-\(next)")
        try? FileManager.default.removeItem(at: g)
        try FileManager.default.createDirectory(at: g, withIntermediateDirectories: true)
        let sealed = try seal(next, 0, snapshot)
        try write(g.appendingPathComponent("snapshot"), sealed)
        try write(dir.appendingPathComponent("current"), Data(String(next).utf8))
        gen = next
        count = 1
        snapshotBytes = sealed.count
        patchBytes = 0
        let p = g.appendingPathComponent("patches")
        FileManager.default.createFile(atPath: p.path, contents: nil, attributes: Self.protection)
        out = try FileHandle(forWritingTo: p)
        for n in (try? FileManager.default.contentsOfDirectory(atPath: dir.path)) ?? [] where n.hasPrefix("gen-") && n != "gen-\(next)" {
            try? FileManager.default.removeItem(at: dir.appendingPathComponent(n))
        }
    }

    /// One more frame of the connection begun last; false when there is none to add to (begin first), when it is bigger
    /// than read() takes, or when it did not reach the disk — then nothing more is added until the next begin() (a frame
    /// half written would stop the reading there anyway).
    @discardableResult
    public func append(_ f: Frame) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        guard let out, let sealed = try? seal(gen, count, f) else { return false }
        guard sealed.count <= Self.most else {   // read() would stop at it: the frames after it would make a hole there
            closeLocked()
            return false
        }
        var n = UInt32(sealed.count).bigEndian
        do {
            try out.seekToEnd()
            try out.write(contentsOf: Data(bytes: &n, count: 4) + sealed)
        } catch {
            closeLocked()
            return false
        }
        count += 1
        patchBytes += 4 + sealed.count
        return true
    }

    /// The kept generation's frames, the snapshot first, up to the first one that does not open; nil — nothing kept.
    public func read() -> Kept? {
        lock.lock()
        defer { lock.unlock() }
        guard let g = pointer() else { return nil }
        let folder = dir.appendingPathComponent("gen-\(g)")
        guard let snap = try? Data(contentsOf: folder.appendingPathComponent("snapshot")), let first = open(g, 0, snap) else { return nil }
        var frames = [first]
        var bytes = 0
        if let p = try? Data(contentsOf: folder.appendingPathComponent("patches")) {
            var at = p.startIndex
            while p.endIndex - at >= 4 {
                let n = p[at..<at + 4].reduce(0) { $0 << 8 | Int($1) }
                guard n > 0, n <= Self.most, p.endIndex - at - 4 >= n, let f = open(g, frames.count, p[(at + 4)..<(at + 4 + n)]) else { break }
                frames.append(f)
                at += 4 + n
                bytes += 4 + n
            }
        }
        return Kept(gen: g, frames: frames, snapshotBytes: snap.count, patchBytes: bytes)
    }

    /// The keeper starts a new connection (a new snapshot) once the patches outgrow `grow` times the snapshot or `mostPatches`.
    public var tooBig: Bool {
        lock.lock()
        defer { lock.unlock() }
        return out != nil && (patchBytes > Self.grow * snapshotBytes || patchBytes > Self.mostPatches)
    }

    /// What is kept goes (the page found it broken, or the hub is forgotten); the next begin() starts anew.
    public func drop() {
        lock.lock()
        defer { lock.unlock() }
        closeLocked()
        gen = max(gen, pointer() ?? 0)
        try? FileManager.default.removeItem(at: dir.appendingPathComponent("current"))
        for n in (try? FileManager.default.contentsOfDirectory(atPath: dir.path)) ?? [] where n.hasPrefix("gen-") {
            try? FileManager.default.removeItem(at: dir.appendingPathComponent(n))
        }
    }

    public func close() {
        lock.lock()
        defer { lock.unlock() }
        closeLocked()
    }

    private func closeLocked() {
        try? out?.close()
        out = nil
    }

    private func pointer() -> Int64? { number("current") }

    private func number(_ name: String) -> Int64? {
        (try? String(contentsOf: dir.appendingPathComponent(name), encoding: .utf8))
            .flatMap { Int64($0.trimmingCharacters(in: .whitespacesAndNewlines)) }
    }

    private func aad(_ g: Int64, _ i: Int) -> Data { Data("\(g):\(i)".utf8) }

    private func seal(_ g: Int64, _ i: Int, _ f: Frame) throws -> Data {
        guard let c = try AES.GCM.seal(Data(f.event.utf8) + Data([0x0A]) + f.data, using: key, authenticating: aad(g, i)).combined else {
            throw CocoaError(.fileWriteUnknown)
        }
        return c
    }

    private func open(_ g: Int64, _ i: Int, _ b: Data) -> Frame? {
        guard let box = try? AES.GCM.SealedBox(combined: Data(b)),
              let plain = try? AES.GCM.open(box, using: key, authenticating: aad(g, i)),
              let nl = plain.firstIndex(of: 0x0A) else { return nil }
        return Frame(event: String(decoding: plain[plain.startIndex..<nl], as: UTF8.self), data: Data(plain[(nl + 1)...]))
    }

    #if os(iOS)
    static let protection: [FileAttributeKey: Any] = [.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication]
    #else
    static let protection: [FileAttributeKey: Any] = [:]
    #endif

    private func write(_ to: URL, _ data: Data) throws {
        let tmp = to.deletingLastPathComponent().appendingPathComponent(".\(to.lastPathComponent).tmp")
        guard FileManager.default.createFile(atPath: tmp.path, contents: nil, attributes: Self.protection) else {
            throw CocoaError(.fileWriteUnknown)
        }
        let h = try FileHandle(forWritingTo: tmp)
        try h.write(contentsOf: data)
        try h.synchronize()
        try h.close()
        guard rename(tmp.path, to.path) == 0 else { throw CocoaError(.fileWriteUnknown) }
        let fd = Darwin.open(to.deletingLastPathComponent().path, O_RDONLY)
        if fd >= 0 {
            fsync(fd)
            Darwin.close(fd)
        }
    }
}

/// The frames of a server-sent event stream, and nothing of what they say (spec d3626933 §2.1: the page alone reads the
/// hub's events): an event's name and its data, as the bytes come in pieces from the network. A comment (": ping") and a
/// field the stream does not use (id, retry) are no frame. write() puts a frame back in the stream's own form, under the
/// name given. The same as Android's SseFrames; the cases both check are mobile/test/sse-frames.json.
public final class SseFrames {
    public enum Failure: Error { case lineTooLong }
    private var line = Data()
    private var event = ""
    private var data = Data()
    private var hasData = false
    private var lastCr = false
    private var tooLong = false

    public init() {}

    /// The frames these bytes complete (the rest waits for the next ones).
    public func feed(_ bytes: Data) throws -> [FrameStore.Frame] {
        var out: [FrameStore.Frame] = []
        for b in bytes {
            if b == 0x0A && lastCr { lastCr = false; continue }   // the LF of a CRLF: the line ended at its CR
            lastCr = b == 0x0D
            if b == 0x0A || b == 0x0D {
                if let f = end() { out.append(f) }
                if tooLong {   // the frame is dropped whole; the reader starts clean (as Android's, which keeps nothing)
                    tooLong = false
                    data = Data()
                    hasData = false
                    event = ""
                    throw Failure.lineTooLong
                }
            } else {
                line.append(b)
                if line.count > FrameStore.most { throw Failure.lineTooLong }
            }
        }
        return out
    }

    private func end() -> FrameStore.Frame? {
        let l = line
        line = Data()
        if l.isEmpty {   // a blank line: the frame is complete
            let f = hasData ? FrameStore.Frame(event: event.isEmpty ? "message" : event, data: data) : nil
            event = ""
            data = Data()
            hasData = false
            return f
        }
        if l.first == 0x3A { return nil }
        let colon = l.firstIndex(of: 0x3A)
        let name = String(decoding: l[l.startIndex..<(colon ?? l.endIndex)], as: UTF8.self)
        var start = colon.map { l.index(after: $0) } ?? l.endIndex
        if start < l.endIndex, l[start] == 0x20 { start = l.index(after: start) }
        let value = l[start...]
        switch name {
        case "event": event = String(decoding: value, as: UTF8.self)
        case "data":
            // a frame bigger than the keeper keeps is no frame of this stream (the line's own limit is the same)
            if data.count + value.count + 1 > FrameStore.most { tooLong = true }
            if hasData { data.append(0x0A) }
            data.append(contentsOf: value)
            hasData = true
        default: break
        }
        return nil
    }

    /// A frame in the stream's own form under `name`: each line of its data a data: line, then a blank line.
    public static func write(_ name: String, _ data: Data) -> Data {
        var o = Data("event: \(name)\n".utf8)
        for part in data.split(separator: 0x0A, omittingEmptySubsequences: false) {
            o.append(Data("data: ".utf8))
            o.append(contentsOf: part)
            o.append(0x0A)
        }
        o.append(0x0A)
        return o
    }
}
