import CryptoKit
import Foundation
import XCTest
@testable import HubKit

/// What a hub's page asks the phone to keep (spec d3626933 §2.3): kept on the disk sealed with the hub's key, by names
/// the page gives, within the limits; and the /__app/kv answers of the window's proxy, by the cases Android checks too.
final class DataStoreTests: XCTestCase {
    var dir: URL!
    let key = SymmetricKey(size: .bits256)

    override func setUp() {
        dir = FileManager.default.temporaryDirectory.appendingPathComponent("hub-data-\(UUID().uuidString)")
    }

    override func tearDown() { try? FileManager.default.removeItem(at: dir) }

    func value(_ s: DataStore, _ name: String) -> Data? { s.get([name]).first { $0.0 == name }?.1 }

    func testKeptAcrossAnotherStoreOfTheSameFolderAndKey() throws {
        try DataStore(dir: dir, key: key).put("drafts", Data("half a phrase".utf8))
        XCTAssertEqual(value(DataStore(dir: dir, key: key), "drafts"), Data("half a phrase".utf8))
    }

    func testNothingOnTheDiskReadsAsWritten() throws {
        let words = "the words of the draft"
        try DataStore(dir: dir, key: key).put("drafts", Data(words.utf8))
        let files = try FileManager.default.contentsOfDirectory(atPath: dir.path)
        XCTAssertEqual(files, ["drafts.v"])
        let b = try Data(contentsOf: dir.appendingPathComponent("drafts.v"))
        XCTAssertNil(b.range(of: Data(words.utf8)))
        XCTAssertEqual(b.count, words.utf8.count + DataStore.overhead)
        XCTAssertEqual(try dir.resourceValues(forKeys: [.isExcludedFromBackupKey]).isExcludedFromBackup, true)
    }

    func testAnotherKeyOpensNothing() throws {
        try DataStore(dir: dir, key: key).put("drafts", Data("x".utf8))
        XCTAssertTrue(DataStore(dir: dir, key: SymmetricKey(size: .bits256)).get(["drafts"]).isEmpty)
    }

    func testAFileMovedUnderAnotherNameDoesNotOpen() throws {
        let s = DataStore(dir: dir, key: key)
        try s.put("route", Data("#/s/maps".utf8))
        try FileManager.default.moveItem(at: dir.appendingPathComponent("route.v"), to: dir.appendingPathComponent("drafts.v"))
        XCTAssertTrue(s.get(["drafts", "route"]).isEmpty)
    }

    func testABrokenFileIsNoValue() throws {
        let s = DataStore(dir: dir, key: key)
        try s.put("route", Data("#/s/maps".utf8))
        let f = dir.appendingPathComponent("route.v")
        var b = try Data(contentsOf: f)
        b[b.count - 1] ^= 1
        try b.write(to: f)
        XCTAssertNil(value(s, "route"))
        try b.prefix(5).write(to: f)
        XCTAssertNil(value(s, "route"))
    }

    func testLimits() throws {
        let s = DataStore(dir: dir, key: key)
        try s.put("big", Data(count: DataStore.valueMax))
        XCTAssertThrowsError(try s.put("bigger", Data(count: DataStore.valueMax + 1))) { XCTAssertEqual($0 as? DataStore.Failure, .tooBig) }
        for i in 1..<(DataStore.totalMax / DataStore.valueMax) { try s.put("big\(i)", Data(count: DataStore.valueMax)) }
        XCTAssertThrowsError(try s.put("one-more", Data(count: 1))) { XCTAssertEqual($0 as? DataStore.Failure, .full) }
        try s.put("big", Data(count: 10))   // its own earlier value does not count against it
        try s.put("one-more", Data(count: 1))
        XCTAssertEqual(value(s, "one-more")?.count, 1)
    }

    func testBadNames() throws {
        let s = DataStore(dir: dir, key: key)
        for n in ["", ".", "..", "../x", "a/b", "Upper", ".hidden", String(repeating: "x", count: 81), "a b"] {
            XCTAssertThrowsError(try s.put(n, Data(count: 1)), n) { XCTAssertEqual($0 as? DataStore.Failure, .badName) }
        }
        try s.put(String(repeating: "x", count: 80), Data(count: 1))
    }

    func testNoTemporaryFilesLeft() throws {
        let s = DataStore(dir: dir, key: key)
        for i in 0..<20 { try s.put("route", Data("#/s/\(i)".utf8)) }
        XCTAssertEqual(try FileManager.default.contentsOfDirectory(atPath: dir.path), ["route.v"])
    }

    func testConcurrentWritesLeaveOneWholeValue() throws {
        let s = DataStore(dir: dir, key: key)
        let values = (0..<64).map { i in Data(repeating: UInt8(i), count: 4096 + i) }
        DispatchQueue.concurrentPerform(iterations: values.count) { i in try? s.put("anchor", values[i]) }
        let got = try XCTUnwrap(value(DataStore(dir: dir, key: key), "anchor"))
        XCTAssertTrue(values.contains(got))
    }

    func testWipeTakesEverything() throws {
        let s = DataStore(dir: dir, key: key)
        try s.put("drafts", Data("x".utf8))
        s.wipe()
        XCTAssertFalse(FileManager.default.fileExists(atPath: dir.path))
        XCTAssertTrue(s.get(["drafts"]).isEmpty)
        try s.put("drafts", Data("y".utf8))   // a store used again after it: a folder anew
        XCTAssertEqual(value(s, "drafts"), Data("y".utf8))
    }

    // the cases Android checks too
    func testRoutesByTheSharedCases() throws {
        let steps = try json("app-routes.json")["steps"] as! [[String: Any]]
        let s = DataStore(dir: dir, key: key)
        for st in steps {
            let method = st["method"] as! String, target = st["target"] as! String
            let a = AppRoutes.answer(s, nil, method: method, target: target, body: (st["body"] as? String).map { Data($0.utf8) },
                                     marked: st["unmarked"] as? Bool != true)
            XCTAssertEqual(a.status, st["status"] as? Int, "\(method) \(target)")
            if let want = st["values"] as? [String: String] {
                let got = try JSONSerialization.jsonObject(with: a.body) as! [String: Any]
                XCTAssertEqual(got["values"] as? [String: String], want, "\(method) \(target)")
            }
        }
        XCTAssertEqual(AppRoutes.answer(nil, nil, method: "GET", target: "/__app/kv?keys=route", body: nil, marked: true).status, 404)
        XCTAssertEqual(AppRoutes.answer(s, nil, method: "GET", target: "/__app/outbox", body: nil, marked: true).status, 404)
        XCTAssertTrue(AppRoutes.mine("/__app/kv") && !AppRoutes.mine("/api/stream") && !AppRoutes.mine("/__appx"))
    }
}
