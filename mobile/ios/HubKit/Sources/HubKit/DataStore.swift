import CryptoKit
import Foundation

/// What a hub's page asks the phone to keep for it (spec d3626933 §2.3): its drafts, the chat it had open, where it was
/// reading, its last feeds — by name, as bytes the page alone understands. One folder per hub, out of the backup; each
/// value a file of its own, sealed with the hub's key (AES-256-GCM, the value's name bound into the seal: a file put
/// under another name does not open), protected by iOS until the first unlock, and on the disk before put() returns (a
/// temporary file, fsync, a rename, fsync of the folder). Forgetting the hub drops the key first — what is left on the
/// disk opens no more — then the folder. The same as Android's DataStore.
public final class DataStore {
    public enum Failure: Error, Equatable { case badName, tooBig, full, disk }

    /// A value's name: what the page may name, nothing that walks out of the folder.
    public static func valid(_ name: String) -> Bool {
        name.range(of: #"^[a-z0-9][a-z0-9._-]{0,79}$"#, options: .regularExpression) != nil
    }
    public static let valueMax = 4 * 1024 * 1024
    public static let totalMax = 32 * 1024 * 1024
    static let ext = ".v"
    static let version: UInt8 = 1
    /// A kept file is its value and this: the version byte, the nonce, the seal's tag.
    public static let overhead = 1 + 12 + 16

    let dir: URL
    private let key: SymmetricKey
    private let lock = NSLock()

    public init(dir: URL, key: SymmetricKey) {
        self.dir = dir
        self.key = key
    }

    /// The values of these names that are kept; a pattern "<prefix>.*" names every kept value under that prefix.
    public func get(_ names: [String]) -> [(String, Data)] {
        lock.lock()
        defer { lock.unlock() }
        let kept = self.kept()
        var out: [(String, Data)] = []
        var seen = Set<String>()
        for n in names {
            let all = n.hasSuffix(".*") ? kept.filter { $0.hasPrefix(String(n.dropLast())) } : kept.filter { $0 == n }
            for k in all where !seen.contains(k) {
                if let v = open(k) { out.append((k, v)); seen.insert(k) }
            }
        }
        return out
    }

    /// Kept, on the disk, before it returns; the earlier value of the name goes.
    public func put(_ name: String, _ value: Data) throws {
        lock.lock()
        defer { lock.unlock() }
        guard Self.valid(name) else { throw Failure.badName }
        guard value.count <= Self.valueMax else { throw Failure.tooBig }
        let others = kept().filter { $0 != name }.reduce(0) { $0 + max(0, size(file($1)) - Self.overhead) }
        guard others + value.count <= Self.totalMax else { throw Failure.full }
        do {
            try prepare()
            try write(file(name), seal(name, value))
        } catch let f as Failure {
            throw f
        } catch {
            throw Failure.disk
        }
    }

    public func delete(_ name: String) throws {
        lock.lock()
        defer { lock.unlock() }
        guard Self.valid(name) else { throw Failure.badName }
        do {
            try FileManager.default.removeItem(at: file(name))
            syncDir()
        } catch {
            if FileManager.default.fileExists(atPath: file(name).path) { throw Failure.disk }   // still there: say so
        }
    }

    /// Every value of the hub (its key is the caller's to drop first).
    public func wipe() {
        lock.lock()
        defer { lock.unlock() }
        try? FileManager.default.removeItem(at: dir)
    }

    private func kept() -> [String] {
        let names = (try? FileManager.default.contentsOfDirectory(atPath: dir.path)) ?? []
        return names.filter { $0.hasSuffix(Self.ext) }.map { String($0.dropLast(Self.ext.count)) }.filter(Self.valid).sorted()
    }

    private func file(_ name: String) -> URL { dir.appendingPathComponent(name + Self.ext) }

    private func size(_ u: URL) -> Int {
        ((try? FileManager.default.attributesOfItem(atPath: u.path))?[.size] as? NSNumber)?.intValue ?? 0
    }

    /// The value, or nil for one that does not open (another key, another name, a broken file).
    private func open(_ name: String) -> Data? {
        guard let b = try? Data(contentsOf: file(name)), b.count >= Self.overhead, b.first == Self.version,
              let box = try? AES.GCM.SealedBox(combined: b.dropFirst()) else { return nil }
        return try? AES.GCM.open(box, using: key, authenticating: Data(name.utf8))
    }

    private func seal(_ name: String, _ value: Data) throws -> Data {
        guard let combined = try AES.GCM.seal(value, using: key, authenticating: Data(name.utf8)).combined else {
            throw Failure.disk
        }
        return Data([Self.version]) + combined
    }

    /// The folder, out of the backup (the values are this device's, sealed with a key that stays on it).
    private func prepare() throws {
        guard !FileManager.default.fileExists(atPath: dir.path) else { return }
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        var d = dir
        var v = URLResourceValues()
        v.isExcludedFromBackup = true
        try? d.setResourceValues(v)
    }

    private func write(_ to: URL, _ data: Data) throws {
        let tmp = dir.appendingPathComponent(".\(to.lastPathComponent).\(UUID().uuidString).tmp")
        defer { try? FileManager.default.removeItem(at: tmp) }
        #if os(iOS)
        let attributes: [FileAttributeKey: Any] = [.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication]
        #else
        let attributes: [FileAttributeKey: Any] = [:]
        #endif
        guard FileManager.default.createFile(atPath: tmp.path, contents: nil, attributes: attributes) else { throw Failure.disk }
        let h = try FileHandle(forWritingTo: tmp)
        do {
            try h.write(contentsOf: data)
            try h.synchronize()
            try h.close()
        } catch {
            try? h.close()
            throw error
        }
        guard rename(tmp.path, to.path) == 0 else { throw Failure.disk }
        syncDir()
    }

    private func syncDir() {
        let fd = Darwin.open(dir.path, O_RDONLY)
        guard fd >= 0 else { return }
        fsync(fd)
        Darwin.close(fd)
    }
}
