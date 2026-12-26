import XCTest
import zlib
@testable import HubKit

/// The keeper's packed stream: every frame at once, whatever the pieces it comes in; a hub that does not pack it; a
/// stream cut in the middle; what is no gzip.
final class GzipBodyTests: XCTestCase {
    /// The hub's packer (modules/web/server.py: one gzip stream, flushed after every frame).
    final class Packer {
        private let z = UnsafeMutablePointer<z_stream>.allocate(capacity: 1)
        init() {
            z.initialize(to: z_stream())
            deflateInit2_(z, 6, Z_DEFLATED, 31, 8, Z_DEFAULT_STRATEGY, ZLIB_VERSION, Int32(MemoryLayout<z_stream>.size))
        }
        deinit { deflateEnd(z); z.deallocate() }
        func frame(_ text: String, end: Bool = false) -> Data {
            var from = [UInt8](text.utf8), to = [UInt8](repeating: 0, count: from.count * 2 + 1024)
            let room = to.count
            let n = from.withUnsafeMutableBufferPointer { f in
                to.withUnsafeMutableBufferPointer { t -> Int in
                    z.pointee.next_in = f.baseAddress
                    z.pointee.avail_in = UInt32(f.count)
                    z.pointee.next_out = t.baseAddress
                    z.pointee.avail_out = UInt32(t.count)
                    deflate(z, end ? Z_FINISH : Z_SYNC_FLUSH)
                    return room - Int(z.pointee.avail_out)
                }
            }
            return Data(to[0..<n])
        }
    }

    func text(_ d: Data) -> String { String(decoding: d, as: UTF8.self) }

    func testEveryFrameIsReadTheMomentItCame() throws {
        let hub = Packer(), body = try GzipBody()
        let snapshot = "event: snapshot\ndata: " + (0..<40000).map { "row \($0 &* 7919)" }.joined(separator: ",") + "\n\n"
        for f in [snapshot, "event: patch\ndata: {\"seq\": 2}\n\n", ": ping\n\n", "event: patch\ndata: {\"seq\": 3}\n\n"] {
            XCTAssertEqual(text(try body.feed(hub.frame(f))), f)
        }
    }

    func testAFrameInSmallPiecesComesWholeWithItsLastOne() throws {
        let hub = Packer(), body = try GzipBody()
        let f = "event: snapshot\ndata: " + (0..<900).map { "\($0 &* 31)" }.joined(separator: " ") + "\n\n"
        var got = Data()
        for b in hub.frame(f) { got += try body.feed(Data([b])) }
        XCTAssertEqual(text(got), f)
        XCTAssertEqual(text(try body.feed(hub.frame(": ping\n\n"))), ": ping\n\n")
    }

    func testAPieceOfALargerBufferIsReadFromItsOwnStart() throws {   // a slice of Data keeps the indices of what it is cut from
        let hub = Packer(), body = try GzipBody(), f = "data: one\n\n"
        let whole = Data([1, 2, 3]) + hub.frame(f)
        XCTAssertEqual(text(try body.feed(whole.dropFirst(3))), f)
    }

    func testTheEndAndNothingAfterIt() throws {
        let hub = Packer(), body = try GzipBody()
        XCTAssertEqual(text(try body.feed(hub.frame("data: last\n\n", end: true))), "data: last\n\n")
        XCTAssertEqual(try body.feed(Data([1, 2, 3])), Data())
    }

    func testAStreamCutInTheMiddleGivesWhatCameThenItsError() throws {
        let hub = Packer(), a = hub.frame("data: one\n\n"), b = hub.frame("data: two\n\n")
        var left: [Data] = [a, b.prefix(3)]
        let next = try GzipBody.reader(encoding: "gzip") {
            if left.isEmpty { throw POSIXError(.ECONNRESET) }
            return left.removeFirst()
        }
        XCTAssertEqual(try next().map(text), "data: one\n\n")
        XCTAssertNotNil(try next())
        XCTAssertThrowsError(try next())
    }

    func testAHubThatDoesNotPackIsReadAsItIs() throws {
        for encoding in [nil, "identity", ""] {
            var left: [Data] = [Data("data: one\n\n".utf8)]
            let next = try GzipBody.reader(encoding: encoding) { left.isEmpty ? nil : left.removeFirst() }
            XCTAssertEqual(try next().map(text), "data: one\n\n")
            XCTAssertNil(try next())
        }
    }

    func testWhatIsNoGzipIsAnError() throws {
        let next = try GzipBody.reader(encoding: "GZIP") { Data("data: one\n\n".utf8) }
        XCTAssertThrowsError(try next())
    }

    /// Through the keeper's frames: a kept snapshot and its patches, packed, are what the page gets.
    func testTheKeepersFramesOfAPackedStream() throws {
        let hub = Packer(), frames = SseFrames()
        var left: [Data?] = [hub.frame("event: snapshot\ndata: {\"seq\": 1}\n\n"), hub.frame("event: patch\ndata: {\"seq\": 2}\n\n"), nil]
        let next = try GzipBody.reader(encoding: "gzip") { left.removeFirst() }
        var got: [String] = []
        while let d = try next() { got += try frames.feed(d).map(\.event) }
        XCTAssertEqual(got, ["snapshot", "patch"])
    }
}
