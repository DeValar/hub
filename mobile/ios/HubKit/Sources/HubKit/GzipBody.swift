import Foundation
import zlib

/// The keeper's stream as the hub packs it: megabytes of JSON come some five times smaller. The hub flushes its packer
/// after every frame, so each piece gives all it holds at once — a frame never waits for the next one. A hub that does
/// not pack its stream (an earlier one, a proxy that unpacked it) is read as it is.
public final class GzipBody {
    /// Asked of the hub on the keeper's stream (the page's own Accept-Encoding speaks for the WebView).
    public static let ask: Header = ("Accept-Encoding", "gzip")

    public struct Broken: Error {}

    // zlib remembers where its state stands: a place of its own, not a property that may move
    private let z = UnsafeMutablePointer<z_stream>.allocate(capacity: 1)
    private var ended = false

    public init() throws {
        z.initialize(to: z_stream())
        // 15 bits of window, +16: a gzip head and tail, nothing else
        guard inflateInit2_(z, 15 + 16, ZLIB_VERSION, Int32(MemoryLayout<z_stream>.size)) == Z_OK else { throw Broken() }
    }

    deinit {
        inflateEnd(z)
        z.deinitialize(count: 1)
        z.deallocate()
    }

    /// What can be read once `piece` came (nothing: the piece ends inside a block); throws when it is no gzip.
    public func feed(_ piece: Data) throws -> Data {
        var out = Data()
        if ended || piece.isEmpty { return out }
        var room = [UInt8](repeating: 0, count: 64 * 1024)
        var input = [UInt8](piece)
        try input.withUnsafeMutableBufferPointer { from in
            z.pointee.next_in = from.baseAddress
            z.pointee.avail_in = UInt32(from.count)
            defer { z.pointee.next_in = nil }
            var full = true
            while !ended, full || z.pointee.avail_in > 0 {
                let (code, left) = room.withUnsafeMutableBufferPointer { to -> (Int32, Int) in
                    z.pointee.next_out = to.baseAddress
                    z.pointee.avail_out = UInt32(to.count)
                    return (inflate(z, Z_SYNC_FLUSH), Int(z.pointee.avail_out))
                }
                out.append(contentsOf: room[0..<(room.count - left)])
                full = left == 0
                switch code {
                case Z_OK: break
                case Z_STREAM_END: ended = true
                case Z_BUF_ERROR: return   // nothing more can be read of what came
                default: throw Broken()
                }
            }
        }
        return out
    }

    /// The body of an answer with this Content-Encoding, piece by piece (`next`: nil at its end): unpacked, or as it is.
    public static func reader(encoding: String?, next: @escaping () throws -> Data?) throws -> () throws -> Data? {
        guard encoding?.trimmingCharacters(in: .whitespaces).lowercased() == "gzip" else { return next }
        let body = try GzipBody()
        return { try next().map { try body.feed($0) } }
    }
}
