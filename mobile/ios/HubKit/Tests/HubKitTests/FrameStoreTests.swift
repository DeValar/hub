import CryptoKit
import Foundation
import XCTest
@testable import HubKit

/// The hub's stream as the phone last had it (spec d3626933 §2.2): generations that never mix, frames that stop at the
/// first broken one, nothing readable on the disk; and the stream's frames read and written back, by the cases Android
/// checks too (mobile/test/sse-frames.json).
final class FrameStoreTests: XCTestCase {
    var dir: URL!
    let key = SymmetricKey(size: .bits256)

    override func setUp() { dir = FileManager.default.temporaryDirectory.appendingPathComponent("hub-frames-\(UUID().uuidString)") }
    override func tearDown() { try? FileManager.default.removeItem(at: dir) }

    func f(_ e: String, _ d: String) -> FrameStore.Frame { FrameStore.Frame(event: e, data: Data(d.utf8)) }
    func said(_ k: FrameStore.Kept?) -> [String]? { k?.frames.map { "\($0.event) \(String(decoding: $0.data, as: UTF8.self))" } }
    func file(_ p: String) -> URL { dir.appendingPathComponent(p) }

    func testAConnectionKeptWholeAndReadByAnotherStore() throws {
        let s = FrameStore(dir: dir, key: key)
        try s.begin(f("snapshot", #"{"a":1}"#))
        XCTAssertTrue(s.append(f("patch", #"{"_n":1}"#)))
        XCTAssertTrue(s.append(f("patch", #"{"_n":2}"#)))
        s.close()
        let k = try XCTUnwrap(FrameStore(dir: dir, key: key).read())
        XCTAssertEqual(said(k), [#"snapshot {"a":1}"#, #"patch {"_n":1}"#, #"patch {"_n":2}"#])
        XCTAssertTrue(k.snapshotBytes > 0 && k.patchBytes > 0)
    }

    func testNothingToAddToBeforeABegin() {
        XCTAssertFalse(FrameStore(dir: dir, key: key).append(f("patch", "{}")))
        XCTAssertNil(FrameStore(dir: dir, key: key).read())
    }

    func testANewConnectionIsANewGenerationAndTheOldOneGoes() throws {
        let s = FrameStore(dir: dir, key: key)
        try s.begin(f("snapshot", "one"))
        s.append(f("patch", "1"))
        let g1 = try XCTUnwrap(s.read()).gen
        try s.begin(f("snapshot", "two"))
        let k = try XCTUnwrap(s.read())
        XCTAssertGreaterThan(k.gen, g1)
        XCTAssertEqual(said(k), ["snapshot two"])
        XCTAssertEqual(try FileManager.default.contentsOfDirectory(atPath: dir.path).sorted(), ["current", "gen-\(k.gen)", "last"])
        s.close()
        let again = FrameStore(dir: dir, key: key)   // counted on after a restart
        try again.begin(f("snapshot", "three"))
        XCTAssertGreaterThan(try XCTUnwrap(again.read()).gen, k.gen)
        again.close()
    }

    func testASnapshotCutBeforeThePointerTurnedKeepsTheOldGeneration() throws {
        let s = FrameStore(dir: dir, key: key)
        try s.begin(f("snapshot", "one"))
        s.append(f("patch", "1"))
        s.close()
        let g = try XCTUnwrap(s.read()).gen
        try FileManager.default.createDirectory(at: file("gen-\(g + 1)"), withIntermediateDirectories: true)
        try Data(count: 40).write(to: file("gen-\(g + 1)/snapshot"))
        XCTAssertEqual(said(FrameStore(dir: dir, key: key).read()), ["snapshot one", "patch 1"])
    }

    func testAnEarlierGenerationsPatchesDoNotOpenUnderALaterSnapshot() throws {
        let s = FrameStore(dir: dir, key: key)
        try s.begin(f("snapshot", "one"))
        s.append(f("patch", "old-1"))
        s.close()
        let old = try Data(contentsOf: file("gen-\(try XCTUnwrap(s.read()).gen)/patches"))
        try s.begin(f("snapshot", "two"))
        s.close()
        try old.write(to: file("gen-\(try XCTUnwrap(s.read()).gen)/patches"))
        XCTAssertEqual(said(FrameStore(dir: dir, key: key).read()), ["snapshot two"])
    }

    func testReadingStopsAtTheFirstBrokenFrame() throws {
        let s = FrameStore(dir: dir, key: key)
        try s.begin(f("snapshot", "s"))
        for i in 1...3 { s.append(f("patch", "\(i)")) }
        s.close()
        let p = file("gen-\(try XCTUnwrap(s.read()).gen)/patches")
        let b = try Data(contentsOf: p)
        try b.prefix(b.count - 3).write(to: p)
        XCTAssertEqual(said(FrameStore(dir: dir, key: key).read()), ["snapshot s", "patch 1", "patch 2"])
        var c = b
        c[10] ^= 1
        try c.write(to: p)
        XCTAssertEqual(said(FrameStore(dir: dir, key: key).read()), ["snapshot s"])
    }

    func testNothingReadableOnTheDiskAndAnotherKeyOpensNothing() throws {
        let s = FrameStore(dir: dir, key: key)
        try s.begin(f("snapshot", #"{"secret words":1}"#))
        s.append(f("patch", #"{"more secret words":1}"#))
        s.close()
        let all = FileManager.default.enumerator(at: dir, includingPropertiesForKeys: nil)!.compactMap { $0 as? URL }
        for u in all where !u.hasDirectoryPath {
            XCTAssertNil(try Data(contentsOf: u).range(of: Data("secret".utf8)), u.path)
        }
        XCTAssertNil(FrameStore(dir: dir, key: SymmetricKey(size: .bits256)).read())
        XCTAssertEqual(try dir.resourceValues(forKeys: [.isExcludedFromBackupKey]).isExcludedFromBackup, true)
    }

    func testDropTakesWhatIsKept() throws {
        let s = FrameStore(dir: dir, key: key)
        try s.begin(f("snapshot", "one"))
        let g = try XCTUnwrap(s.read()).gen
        s.drop()
        XCTAssertNil(s.read())
        XCTAssertFalse(s.append(f("patch", "1")))
        try s.begin(f("snapshot", "two"))
        XCTAssertGreaterThan(try XCTUnwrap(s.read()).gen, g)
        s.close()
    }

    func testAGenerationNumberIsNeverUsedAgainAfterADropAndARestart() throws {
        let s = FrameStore(dir: dir, key: key)
        try s.begin(f("snapshot", "one"))
        s.append(f("patch", "old"))
        s.close()
        let g = try XCTUnwrap(s.read()).gen
        let old = try Data(contentsOf: file("gen-\(g)/patches"))
        s.drop()
        let again = FrameStore(dir: dir, key: key)   // the app restarted: nothing of before in memory
        try again.begin(f("snapshot", "two"))
        again.close()
        let k = try XCTUnwrap(again.read())
        XCTAssertGreaterThan(k.gen, g)
        try old.write(to: file("gen-\(k.gen)/patches"))   // a patches file of before put back under the new snapshot
        XCTAssertEqual(said(FrameStore(dir: dir, key: key).read()), ["snapshot two"])
    }

    func testAFrameTooBigForTheReaderIsNotKept() throws {
        let s = FrameStore(dir: dir, key: key)
        try s.begin(f("snapshot", "s"))
        XCTAssertTrue(s.append(f("patch", "before")))
        XCTAssertFalse(s.append(FrameStore.Frame(event: "patch", data: Data(count: FrameStore.most))))
        XCTAssertFalse(s.append(f("patch", "after")))   // nothing more after it: no hole in the replay (a new begin() next)
        s.close()
        XCTAssertEqual(said(FrameStore(dir: dir, key: key).read()), ["snapshot s", "patch before"])
        let r = SseFrames()
        let line = Data(("data: " + String(repeating: "x", count: 1024 * 1024) + "\n").utf8)
        var refused = false
        for _ in 0..<70 where !refused {
            do { _ = try r.feed(line) } catch { refused = true }
        }
        XCTAssertTrue(refused, "a frame past the keeper's most was read")
    }

    func testTooBigOnceThePatchesOutgrowTheSnapshot() throws {
        let s = FrameStore(dir: dir, key: key)
        try s.begin(f("snapshot", String(repeating: "x", count: 1000)))
        XCTAssertFalse(s.tooBig)
        for _ in 0..<25 { s.append(f("patch", String(repeating: "y", count: 100))) }
        XCTAssertTrue(s.tooBig)
        s.close()
    }

    func testFramesBySharedCases() throws {
        let t = try json("sse-frames.json")
        for c in t["read"] as! [[String: Any]] {
            let r = SseFrames()
            var got: [String] = []
            for chunk in c["chunks"] as! [String] {
                got += try r.feed(Data(chunk.utf8)).map { "\($0.event)|\(String(decoding: $0.data, as: UTF8.self))" }
            }
            let want = (c["frames"] as! [[String: String]]).map { "\($0["event"]!)|\($0["data"]!)" }
            XCTAssertEqual(got, want, c["why"] as! String)
        }
        for c in t["write"] as! [[String: String]] {
            XCTAssertEqual(String(decoding: SseFrames.write(c["name"]!, Data(c["data"]!.utf8)), as: UTF8.self), c["out"])
        }
    }
}
