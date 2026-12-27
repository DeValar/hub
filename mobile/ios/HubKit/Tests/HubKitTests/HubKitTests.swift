import CryptoKit
import Foundation
import XCTest
@testable import HubKit

/// mobile/test — the tables the Android side checks too.
let shared = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
    .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("test")

func json(_ name: String) throws -> [String: Any] {
    try JSONSerialization.jsonObject(with: Data(contentsOf: shared.appendingPathComponent(name))) as! [String: Any]
}

final class LinkPolicyTests: XCTestCase {
    func testTheSharedTable() throws {
        let t = try json("links.json")
        let h = t["hub"] as! [String: String]
        let hub = HubOrigins(web: h["web"]!, files: h["files"]!)
        for u in t["external_ok"] as! [String] { XCTAssertTrue(LinkPolicy.externalOk(u), u) }
        for u in t["external_bad"] as! [String] { XCTAssertFalse(LinkPolicy.externalOk(u), u) }
        XCTAssertFalse(LinkPolicy.externalOk("https://" + String(repeating: "a", count: t["external_max"] as! Int)))
        XCTAssertFalse(LinkPolicy.externalOk(nil))
        for c in t["navigation"] as! [[Any]] {
            XCTAssertEqual(LinkPolicy.navigation(c[0] as? String, hub, mainFrame: c[1] as! Bool), c[2] as! String, "\(c)")
        }
        for c in t["window_open"] as! [[Any]] {
            XCTAssertEqual(LinkPolicy.windowOpen(c[0] as? String, hub), c[1] as! String, "\(c)")
        }
        for c in t["page"] as! [[Any]] { XCTAssertEqual(LinkPolicy.isPage(c[0] as? String), c[1] as! Bool, "\(c)") }
        XCTAssertFalse(LinkPolicy.isPage(nil))
        // the page's "Hubs": its own address only, and an app without it refuses the same address like any other scheme
        for c in t["hubs_link"] as! [[Any]] {
            XCTAssertEqual(LinkPolicy.isHubsLink(c[0] as? String), c[1] as! Bool, "\(c)")
        }
        XCTAssertFalse(LinkPolicy.isHubsLink(nil))
        XCTAssertEqual(LinkPolicy.navigation(LinkPolicy.hubsLink, hub, mainFrame: true), "deny")
    }
}

final class ProxyRulesTests: XCTestCase {
    let secret = String(repeating: "a", count: 64)
    lazy var r = ProxyRules(webPort: 40001, filesPort: 40002, hubWeb: "https://abcdefghijklmnopqrstuvwxyz.s1.example.test",
                            hubFiles: "https://abcdefghijklmnopqrstuvwxyz-f.s1.example.test", secret: secret)

    func pairs(_ h: [Header]) -> [String] { h.map { "\($0.name)=\($0.value)" } }

    // the audit (08.12): the system log got 300 bytes of the page's CSP report — its document's address, samples
    func testTheLogGetsTheBrokenDirectiveOfACspReportAndNothingElse() throws {
        let t = try json("csp-reports.json")
        for c in t["cases"] as! [[String: String]] {
            XCTAssertEqual(ProxyRules.cspCategory(Data(c["body"]!.utf8)), c["want"], c["body"]!)
        }
    }

    func testOnlyTheWindowWithTheLaunchSecretAndItsOwnHostGetsIn() {
        XCTAssertTrue(r.admitted(port: 40001, host: "127.0.0.1:40001", cookie: "x=1; hub_launch=\(secret)"))
        XCTAssertTrue(r.admitted(port: 40002, host: "127.0.0.1:40002", cookie: "hub_launch=\(secret)"))
        XCTAssertFalse(r.admitted(port: 40001, host: "127.0.0.1:40001", cookie: nil))
        let now = String(repeating: "c", count: 64)   // a secret made since: the one of before opens nothing
        XCTAssertTrue(r.admitted(port: 40001, host: "127.0.0.1:40001", cookie: "hub_launch=\(now)", secret: now))
        XCTAssertFalse(r.admitted(port: 40001, host: "127.0.0.1:40001", cookie: "hub_launch=\(secret)", secret: now))
        XCTAssertFalse(r.admitted(port: 40001, host: "127.0.0.1:40001", cookie: "hub_launch=" + String(repeating: "b", count: 64)))
        XCTAssertFalse(r.admitted(port: 40001, host: "127.0.0.1:40001", cookie: "hub_launch="))
        XCTAssertFalse(r.admitted(port: 40001, host: "example.test", cookie: "hub_launch=\(secret)"))
        XCTAssertFalse(r.admitted(port: 40001, host: "127.0.0.1:40002", cookie: "hub_launch=\(secret)"))
        XCTAssertFalse(r.admitted(port: 40001, host: "localhost:40001", cookie: "hub_launch=\(secret)"))
    }

    func testTheHubSeesItsOwnAddressesAndNoCookieOfTheWebView() {
        let up = r.upstreamHeaders([("Host", "127.0.0.1:40001"), ("Cookie", "hub_launch=\(secret)"),
                                    ("Origin", "http://127.0.0.1:40001"), ("Referer", "http://127.0.0.1:40002/home/x?y=1"),
                                    ("Accept-Encoding", "gzip, br"), ("Connection", "keep-alive"),
                                    ("Content-Length", "3"), ("X-Hub", "1")])
        XCTAssertEqual(pairs(up), ["Origin=https://abcdefghijklmnopqrstuvwxyz.s1.example.test",
                                   "Referer=https://abcdefghijklmnopqrstuvwxyz-f.s1.example.test/home/x?y=1", "X-Hub=1",
                                   "Accept-Encoding=gzip"])
        // a WebView that takes no gzip is asked for nothing compressed
        XCTAssertEqual(pairs(r.upstreamHeaders([("Accept-Encoding", "br"), ("X-Hub", "1")])), ["X-Hub=1"])
    }

    func testACompressedAnswerReachesTheWebViewCompressed() {
        let down = r.downstreamHeaders([("Content-Type", "text/event-stream"), ("Content-Encoding", "gzip"),
                                        ("Content-Length", "10")])
        XCTAssertEqual(pairs(down), ["Content-Type=text/event-stream", "Content-Encoding=gzip"])
    }

    func testTheWebViewSeesTheProxysAddressesAndNoCookieOfTheHub() {
        let down = r.downstreamHeaders([("Set-Cookie", "hub_pass=1; HttpOnly"), ("Content-Length", "10"),
                                        ("Location", "https://abcdefghijklmnopqrstuvwxyz-f.s1.example.test/home/x/a.png"),
                                        ("Content-Type", "text/html"), ("Transfer-Encoding", "chunked")])
        XCTAssertEqual(pairs(down), ["Location=http://127.0.0.1:40002/home/x/a.png", "Content-Type=text/html"])
        XCTAssertEqual(r.toLocal("https://abcdefghijklmnopqrstuvwxyz.s1.example.test.evil.example/"),
                       "https://abcdefghijklmnopqrstuvwxyz.s1.example.test.evil.example/")
        XCTAssertEqual(r.toLocal("https://abcdefghijklmnopqrstuvwxyz.s1.example.test#/s/maps"), "http://127.0.0.1:40001#/s/maps")
    }

    func testThePagesPolicyOnItsTopDocumentEnforcedOnlyWithTheHubsHashes() {
        let html: [Header] = [("Content-Type", "text/html; charset=utf-8")]
        let only = r.withPolicy(html, port: 40001, dest: "document")
        XCTAssertEqual(only.last!.name, "Content-Security-Policy-Report-Only")
        XCTAssertTrue(only.last!.value.contains("connect-src 'self' http://127.0.0.1:40002"))
        let hash = "'sha256-" + String(repeating: "A", count: 43) + "='"
        let enforced = r.withPolicy(html + [("X-Hub-Script-Hashes", "\(hash) 'unsafe-inline' bogus")], port: 40001,
                                    dest: "document")
        XCTAssertEqual(enforced.last!.name, "Content-Security-Policy")
        XCTAssertTrue(enforced.last!.value.contains("script-src 'self' \(hash);"))
        XCTAssertFalse(enforced.last!.value.contains("bogus"))
        XCTAssertEqual(pairs(r.withPolicy(html, port: 40002, dest: "document")), pairs(html))
        XCTAssertEqual(pairs(r.withPolicy(html, port: 40001, dest: "iframe")), pairs(html))
        XCTAssertEqual(pairs(r.withPolicy([("Content-Type", "application/json")], port: 40001, dest: "document")),
                       ["Content-Type=application/json"])
    }

    func testABigBodyIsNotHeldButPassedOnAndAHugeOrEndlessOneIsRefused() throws {
        // 6 MB with a length: the head only is read, the body stays on the connection as a stream
        let big = 6 * 1024 * 1024
        var raw = Data("POST /api/upload/raw HTTP/1.1\r\nContent-Length: \(big)\r\n\r\n".utf8)
        let body = Data((0..<big).map { UInt8($0 % 251) })
        raw.append(body)
        raw.append(Data("GET /next HTTP/1.1\r\n\r\n".utf8))
        let input = Reader(DataSource(raw))
        let a = try XCTUnwrap(Http.read(input))
        XCTAssertNil(a.body)
        let stream = try XCTUnwrap(a.stream)
        XCTAssertEqual(stream.length, big)
        var got = Data()
        while let block = try stream.next() { got.append(block) }
        XCTAssertEqual(got, body)
        XCTAssertEqual(stream.remaining, 0)
        XCTAssertEqual(try XCTUnwrap(Http.read(input)).target, "/next")   // the next request follows right after it
        // over what the app passes on: refused before a byte of the body is read
        let huge = "POST /x HTTP/1.1\r\nContent-Length: \(Http.maxBody + 1)\r\n\r\n"
        XCTAssertThrowsError(try Http.read(Reader(DataSource(Data(huge.utf8))))) { XCTAssertTrue($0 is TooLarge) }
        // a chunked body has no length: held only up to maxBuffered, then refused
        var many = Data("PUT /x HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n".utf8)
        for _ in 0..<9 {
            many.append(Data("400000\r\n".utf8))
            many.append(Data(count: 0x400000))
            many.append(Data("\r\n".utf8))
        }
        XCTAssertThrowsError(try Http.read(Reader(DataSource(many)))) { XCTAssertTrue($0 is TooLarge) }
    }

    func testRequestsAreReadAsTheyComeChunkedOrNotAndNothingElse() throws {
        let raw = "POST /api/x?a=1 HTTP/1.1\r\nHost: 127.0.0.1:40001\r\nContent-Length: 3\r\n\r\nabc" +
            "PUT /b HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n2\r\nhi\r\n1;x=y\r\n!\r\n0\r\n\r\n"
        let input = Reader(DataSource(Data(raw.utf8)))
        let a = try XCTUnwrap(Http.read(input))
        XCTAssertEqual(a.method, "POST")
        XCTAssertEqual(a.target, "/api/x?a=1")
        XCTAssertEqual(a.body, Data("abc".utf8))
        XCTAssertEqual(a.header("host"), "127.0.0.1:40001")
        let b = try XCTUnwrap(Http.read(input))
        XCTAssertEqual(b.body, Data("hi!".utf8))
        XCTAssertNil(try Http.read(input))
        for bad in ["GET http://example.test/ HTTP/1.1\r\n\r\n", "CONNECT example.test:443 HTTP/1.1\r\n\r\n",
                    "GET / HTTP/1.1\r\nBad Header\r\n\r\n", "GET / HTTP/1.1\r\nContent-Length: -1\r\n\r\n", "GET /\r\n\r\n"] {
            XCTAssertThrowsError(try Http.read(Reader(DataSource(Data(bad.utf8)))), bad)
        }
        XCTAssertEqual(Http.chunk(Data("hello".utf8)), Data("5\r\nhello\r\n".utf8))
        XCTAssertFalse(String(decoding: Http.head(200, "OK", [("X", "a\r\nInjected: 1")]), as: UTF8.self).contains("Injected"))
    }
}

final class DerTests: XCTestCase {
    func openssl(_ args: [String], input: Data? = nil) throws -> (Int32, Data) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/openssl")
        p.arguments = args
        let out = Pipe()
        let inp = Pipe()
        p.standardOutput = out
        p.standardError = out
        p.standardInput = inp
        try p.run()
        if let input { inp.fileHandleForWriting.write(input) }
        inp.fileHandleForWriting.closeFile()
        let data = out.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        return (p.terminationStatus, data)
    }

    /// The request a key signs for itself verifies, with its name and its key, by openssl.
    func testTheDevicesRequestIsAValidPkcs10OfItsOwnKey() throws {
        let key = P256.Signing.PrivateKey()
        let point = Array(key.publicKey.x963Representation)
        let der = try Der.csr(spki: Der.p256Spki(point: point), name: "Ελένη's phone") { info in
            Array(try key.signature(for: Data(info)).derRepresentation)
        }
        XCTAssertEqual(Der.p256Spki(point: point), Array(key.publicKey.derRepresentation))
        let pem = Der.pem(der)
        let (rc, out) = try openssl(["req", "-verify", "-noout"], input: Data(pem.utf8))
        let text = String(decoding: out, as: UTF8.self)
        XCTAssertEqual(rc, 0, text)
        XCTAssertTrue(text.contains("verify OK"), text)
        XCTAssertNotNil(Data(der).range(of: Data(Der.subject("Ελένη's phone"))))
        let broken = String(decoding: try openssl(["req", "-verify", "-noout"],
                                                  input: Data(Der.pem(Array(der.dropLast(2)) + [0, 0]).utf8)).1, as: UTF8.self)
        XCTAssertFalse(broken.contains("verify OK"), broken)
    }

    /// The pin of a certificate is SHA-256 over its SubjectPublicKeyInfo, as openssl computes it.
    func testThePinOfAHubsCertificate() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("hubkit-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        let k = dir.appendingPathComponent("k.pem").path
        let c = dir.appendingPathComponent("c.der").path
        XCTAssertEqual(try openssl(["ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", k]).0, 0)
        XCTAssertEqual(try openssl(["req", "-new", "-x509", "-key", k, "-subj", "/CN=hub", "-days", "1", "-outform", "DER",
                                    "-out", c]).0, 0)
        let cert = Array(try Data(contentsOf: URL(fileURLWithPath: c)))
        let spki = try XCTUnwrap(Der.spki(ofCertificate: cert))
        let (_, pub) = try openssl(["x509", "-inform", "DER", "-in", c, "-pubkey", "-noout"])
        let (_, pubDer) = try openssl(["pkey", "-pubin", "-outform", "DER"], input: pub)
        XCTAssertEqual(spki, Array(pubDer))
        XCTAssertEqual(Der.pin(spki: spki).count, 43)
        XCTAssertNil(Der.spki(ofCertificate: [0x30, 0x03, 0x02, 0x01, 0x00]))
        XCTAssertNil(Der.spki(ofCertificate: []))
    }
}

final class PushTests: XCTestCase {
    func testTheHubsPushesOpenToTheirExactText() throws {
        let v = try json("push-vectors.json")
        let key = try XCTUnwrap(Der.fromBase64url(v["private"] as! String))
        let route = v["route"] as! String, device = v["device"] as! String
        for vec in v["vectors"] as! [[String: Any]] {
            let got = try XCTUnwrap(PushOpen.open(vec["h"] as! String, privateKey: key, route: route, device: device))
            let want = try JSONSerialization.jsonObject(with: Data((vec["plain"] as! String).utf8)) as! [String: Any]
            XCTAssertEqual(NSDictionary(dictionary: got), NSDictionary(dictionary: want))
        }
        let h = (v["vectors"] as! [[String: Any]])[0]["h"] as! String
        XCTAssertNil(PushOpen.open(h, privateKey: key, route: String(repeating: "a", count: 26), device: device))
        XCTAssertNil(PushOpen.open(h, privateKey: key, route: route, device: String(repeating: "b", count: 26)))
        XCTAssertNil(PushOpen.open(h, privateKey: Data(repeating: 7, count: 32), route: route, device: device))
        XCTAssertNil(PushOpen.open(String(h.dropLast(4)) + "AAAA", privateKey: key, route: route, device: device))
        XCTAssertNil(PushOpen.open("not base64 !", privateKey: key, route: route, device: device))
    }

    func testABannerByTheHubsKeyClosedAndOldAndSeenOnesDropped() throws {
        let v = try json("push-vectors.json")
        func plain(_ i: Int) -> [String: Any] {
            try! JSONSerialization.jsonObject(with: Data(((v["vectors"] as! [[String: Any]])[i]["plain"] as! String).utf8))
                as! [String: Any]
        }
        let now: Int64 = 1796000100
        let r = PushRules(seen: []) { now }
        guard case let .show(_, _, key, _, _, url, _, clear) = r.judge(plain(0), kind: "alert") else {
            return XCTFail("not shown")
        }
        XCTAssertEqual(key, "k12")
        XCTAssertEqual(url, "#/s/maps/q12")
        XCTAssertEqual(clear.open, ["k12"])
        XCTAssertEqual(r.judge(plain(0), kind: "alert"), .drop)
        XCTAssertEqual(r.judge(plain(1), kind: "clear"), .clear(PushRules.Clear(keys: ["k12"], open: [], before: 1796000060)))
        guard case let .show(_, _, _, _, _, _, _, third) = r.judge(plain(2), kind: "alert") else { return XCTFail("third") }
        XCTAssertEqual(third.keys, ["k12"])
        func with(_ i: Int, _ id: String, _ k: String, _ val: Any?) -> [String: Any] {
            var p = plain(i)
            p["id"] = id
            p[k] = val
            return p
        }
        XCTAssertEqual(r.judge(with(0, String(repeating: "1", count: 32), "ts", now - 25 * 3600), kind: "alert"), .drop)
        XCTAssertEqual(r.judge(with(0, String(repeating: "2", count: 32), "ts", now + 3600), kind: "alert"), .drop)
        guard case let .show(_, _, _, _, _, badUrl, _, _) = r.judge(with(0, String(repeating: "3", count: 32), "url",
                                                                         "javascript:alert(1)"), kind: "alert") else {
            return XCTFail("bad url")
        }
        XCTAssertEqual(badUrl, "")
        XCTAssertEqual(r.judge(with(0, "short", "x", nil), kind: "alert"), .drop)
        XCTAssertEqual(r.judge(with(0, "x/y+z" + String(repeating: "a", count: 12), "x", nil), kind: "alert"), .drop)
        // the hub's connect module writes the id as base64url of 12 random bytes: a banner all the same
        if case .show = r.judge(with(0, "Ab3_x-9QzK1mPw2L", "x", nil), kind: "alert") {} else { XCTFail("base64url id") }
        XCTAssertEqual(r.judge(with(0, String(repeating: "4", count: 32), "hub", nil), kind: "alert"), .drop)
        if case .clear = r.judge(with(2, String(repeating: "5", count: 32), "x", nil), kind: "clear") {} else {
            XCTFail("a banner push the envelope calls clear is only a clearing")
        }
    }

    func testTheIconsNumberIsTheQuestionsWaitingNotTheBannersOpen() throws {
        let v = try json("push-vectors.json")
        func plain(_ i: Int, _ id: String, waits: Int?, open: [String]) -> [String: Any] {
            var p = try! JSONSerialization.jsonObject(
                with: Data(((v["vectors"] as! [[String: Any]])[i]["plain"] as! String).utf8)) as! [String: Any]
            var hub = p["hub"] as! [String: Any]
            hub["open"] = open
            if let waits { hub["waits"] = waits } else { hub.removeValue(forKey: "waits") }
            p["hub"] = hub
            p["id"] = id
            return p
        }
        let now: Int64 = 1796000100
        let r = PushRules(seen: []) { now }
        // the hub says 1 question waits while 5 banners stay open (4 notifications, a batch banner among them)
        let open = ["k12", "n1", "n2", "n3", "b1"]
        guard case let .show(_, _, key, _, _, _, _, shown) = r.judge(plain(0, String(repeating: "a", count: 32), waits: 1,
                                                                              open: open), kind: "alert") else {
            return XCTFail("not shown")
        }
        XCTAssertEqual(shown.waits, 1)
        XCTAssertEqual(shown.badge, 1)
        // the banner of the push is already in `open`: shown once, not twice (the app adds its key to the list to keep)
        let kept = PushRules.Clear(keys: shown.keys, open: shown.open.map { $0 + [key] }, before: shown.before, waits: nil)
        XCTAssertEqual(kept.badge, 5)
        XCTAssertEqual(PushRules.Clear(keys: [], open: shown.open.map { $0 + [key] }, before: 1, waits: 1).badge, 1)
        // everything answered, notifications still open: nothing waits
        guard case let .clear(zero) = r.judge(plain(1, String(repeating: "b", count: 32), waits: 0, open: ["n1", "n2"]),
                                               kind: "clear") else { return XCTFail("not a clearing") }
        XCTAssertEqual(zero.badge, 0)
        // an older hub says no number: the banners open, each key once; no list either: the number stays as it was
        guard case let .clear(old) = r.judge(plain(1, String(repeating: "c", count: 32), waits: nil, open: ["k1", "k1", "k2"]),
                                              kind: "clear") else { return XCTFail("not a clearing") }
        XCTAssertNil(old.waits)
        XCTAssertEqual(old.badge, 2)
        XCTAssertNil(PushRules.Clear(keys: [], open: nil, before: 1).badge)
        // a number that is not a count is not one
        var odd = plain(1, String(repeating: "e", count: 32), waits: nil, open: ["k1"])
        var hub = odd["hub"] as! [String: Any]
        hub["waits"] = "3"
        odd["hub"] = hub
        guard case let .clear(text) = r.judge(odd, kind: "clear") else { return XCTFail("not a clearing") }
        XCTAssertNil(text.waits)
    }

    func testHubsHelloSaysHowManyQuestionsWait() {
        XCTAssertEqual(Hello.waits(Data(#"{"v":1,"name":"h","waits":3}"#.utf8)), 3)
        XCTAssertEqual(Hello.waits(Data(#"{"v":1,"name":"h","waits":0}"#.utf8)), 0)
        XCTAssertNil(Hello.waits(Data(#"{"v":1,"name":"h"}"#.utf8)))              // an older hub
        XCTAssertNil(Hello.waits(Data(#"{"v":1,"waits":-2}"#.utf8)))
        XCTAssertNil(Hello.waits(Data(#"{"v":1,"waits":"4"}"#.utf8)))
        XCTAssertNil(Hello.waits(Data(#"{"v":1,"waits":true}"#.utf8)))
        XCTAssertNil(Hello.waits(Data(#"{"v":2,"waits":4}"#.utf8)))
        XCTAssertNil(Hello.waits(Data("<html>".utf8)))
    }

    func testHelloAndVersions() throws {
        XCTAssertEqual(try Hello.read(status: 404, body: Data(), appVersion: "0.1.0"), .hubTooOld)
        XCTAssertEqual(try Hello.read(status: 403, body: Data(#"{"code":"device_revoked"}"#.utf8), appVersion: "0.1.0"), .revoked)
        XCTAssertEqual(try Hello.read(status: 200, body: Data(#"{"v":1,"name":"h","version":"1.9","mobile_min":"0.2"}"#.utf8),
                                      appVersion: "0.1.0"), .ok(name: "h", version: "1.9", updateApp: true))
        XCTAssertEqual(try Hello.read(status: 200, body: Data(#"{"v":1,"name":"h","version":"1.9","mobile_min":null}"#.utf8),
                                      appVersion: "0.1.0"), .ok(name: "h", version: "1.9", updateApp: false))
        XCTAssertEqual(try Hello.read(status: 200, body: Data("<html>".utf8), appVersion: "0.1.0"), .hubTooOld)
        XCTAssertThrowsError(try Hello.read(status: 502, body: Data(), appVersion: "0.1.0"))
        XCTAssertTrue(Hello.older("0.1.0", "0.2"))
        XCTAssertFalse(Hello.older("0.2", "0.2.0"))
        XCTAssertFalse(Hello.older("1.0", "0.9.9"))
    }

    /// A hub with a password (tests/test_connect_page.py holds the hub's side): its sign-in, not a break of the channel;
    /// any other refusal is still a break the window says with "Try again".
    func testAHubWithAPasswordAsksForItsSignIn() {
        XCTAssertEqual(try Hello.read(status: 401, body: Data(#"{"error":"Sign in to the hub","code":"signin"}"#.utf8),
                                      appVersion: "0.1.0"), .signIn)
        XCTAssertThrowsError(try Hello.read(status: 401, body: Data(#"{"error":"x"}"#.utf8), appVersion: "0.1.0"))
        XCTAssertThrowsError(try Hello.read(status: 401, body: Data("<html>".utf8), appVersion: "0.1.0"))
        XCTAssertThrowsError(try Hello.read(status: 403, body: Data(#"{"code":"signin"}"#.utf8), appVersion: "0.1.0"))
    }

    func testChannelFields() throws {
        let pin = String(repeating: "A", count: 43)
        let c = try Channel(route: "abcdefghijklmnopqrstuvwxyz", s: "s1.example.test", pin: pin, dialPort: 18453)
        XCTAssertEqual(c.webBase, "https://abcdefghijklmnopqrstuvwxyz.s1.example.test:18453")
        XCTAssertEqual(c.filesBase, "https://abcdefghijklmnopqrstuvwxyz-f.s1.example.test:18453")
        XCTAssertThrowsError(try Channel(route: "ABC", s: "s1.example.test", pin: pin))
        XCTAssertThrowsError(try Channel(route: "abcdefghijklmnopqrstuvwxyz", s: ".evil", pin: pin))
        XCTAssertThrowsError(try Channel(route: "abcdefghijklmnopqrstuvwxyz", s: "s1.example.test", pin: "x"))
    }
}

final class CookieAndResponseTests: XCTestCase {
    func testTheHubsCookiesStayWithTheHubAndPersistentOnesAreWrittenDown() {
        var t: Int64 = 1_800_000_000
        let jar = CookieJar { t }
        let web = "abcdefghijklmnopqrstuvwxyz.s1.example.test"
        let files = "abcdefghijklmnopqrstuvwxyz-f.s1.example.test"
        XCTAssertTrue(jar.take("hub_pass=σ1; Path=/; Max-Age=2592000; HttpOnly; Secure; SameSite=Strict", host: web, path: "/"))
        XCTAssertFalse(jar.take("tmp=1", host: web, path: "/api/x"))
        XCTAssertFalse(jar.take("x=1; Domain=evil.example", host: web, path: "/"))
        XCTAssertEqual(jar.header(host: web, path: "/api/x?y=1"), "tmp=1; hub_pass=σ1")
        XCTAssertEqual(jar.header(host: web, path: "/"), "hub_pass=σ1")
        XCTAssertNil(jar.header(host: files, path: "/"))
        let again = CookieJar(saved: jar.saved()) { t }
        XCTAssertEqual(again.header(host: web, path: "/"), "hub_pass=σ1")   // the session cookie is not written down
        XCTAssertEqual(again.header(host: web, path: "/api/x"), "hub_pass=σ1")         // no tmp: it lived in memory
        t += 2592001
        XCTAssertNil(again.header(host: web, path: "/"))
        XCTAssertTrue(jar.take("hub_pass=; Max-Age=0", host: web, path: "/"))
        XCTAssertNil(CookieJar(saved: jar.saved()) { t }.header(host: web, path: "/"))
    }

    func testAResponseIsReadInWhateverFramingTheHubSends() throws {
        let raw = "HTTP/1.1 200 OK\r\nContent-Length: 5\r\nSet-Cookie: a=1\r\nSet-Cookie: b=2\r\n\r\nhello" +
            "HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\ndat\r\n2;x\r\na!\r\n0\r\n\r\n" +
            "HTTP/1.1 304 Not Modified\r\nContent-Length: 10\r\n\r\n" +
            "HTTP/1.1 200 OK\r\nConnection: close\r\n\r\nrest of it"
        let r = Reader(DataSource(Data(raw.utf8)))
        let a = try Http.readResponse(r)
        XCTAssertEqual(a.all("set-cookie"), ["a=1", "b=2"])
        let ab = try BodyReader(r, head: a, method: "GET")
        XCTAssertEqual(try ab.all(), Data("hello".utf8))
        XCTAssertTrue(ab.reusable)
        let b = try Http.readResponse(r)
        XCTAssertEqual(try BodyReader(r, head: b, method: "GET").all(), Data("data!".utf8))
        let c = try Http.readResponse(r)
        XCTAssertEqual(c.status, 304)
        XCTAssertEqual(try BodyReader(r, head: c, method: "GET").all(), Data())
        let d = try Http.readResponse(r)
        let db = try BodyReader(r, head: d, method: "GET")
        XCTAssertEqual(try db.all(), Data("rest of it".utf8))
        XCTAssertFalse(db.reusable)
        XCTAssertThrowsError(try Http.readResponse(Reader(DataSource(Data("SSH-2.0\r\n\r\n".utf8)))))
    }
}

/// The same cases as the Android FoldTest, in the view's points (iOS gives the region in the view's own coordinates).
final class FoldTests: XCTestCase {
    func testBookAndTabletopFromTheDivisionRegion() {
        // the inner screen of a folded book: 951 x 669 points, a 24-point division down the middle
        XCTAssertEqual(Fold.state(regionX: 463.5, y: 0, width: 24, height: 669, viewWidth: 951, viewHeight: 669),
                       Fold.State(kind: "book", start: 463.5, size: 24))
        XCTAssertEqual(Fold.state(regionX: 0, y: 466, width: 669, height: 20, viewWidth: 669, viewHeight: 951),
                       Fold.State(kind: "tabletop", start: 466, size: 20))
    }

    func testAFoldCutByOrOutsideTheViewIsNotTold() {
        XCTAssertNil(Fold.state(regionX: -10, y: 0, width: 24, height: 669, viewWidth: 400, viewHeight: 669))
        XCTAssertNil(Fold.state(regionX: 390, y: 0, width: 24, height: 669, viewWidth: 400, viewHeight: 669))
        XCTAssertNil(Fold.state(vertical: true, halfOpened: false, from: 460, to: 500, extent: 960))
        XCTAssertEqual(Fold.state(vertical: true, halfOpened: true, from: 1150, to: 1250, extent: 2400, scale: 2.5),
                       Fold.State(kind: "book", start: 460, size: 40))
        XCTAssertNil(Fold.state(vertical: true, halfOpened: true, from: 0, to: 0, extent: 100))
        XCTAssertNil(Fold.state(vertical: true, halfOpened: true, from: 100, to: 100, extent: 100))
        XCTAssertNil(Fold.state(vertical: true, halfOpened: true, from: 10, to: 20, extent: 0))
    }

    func testTheScriptOnlyWritesAndNamesNothingGlobal() {
        let js = Fold.write(Fold.State(kind: "book", start: 456, size: 40), guardTop: true)
        XCTAssertTrue(js.hasPrefix("(function(){if(window.top!==window)return;"))
        XCTAssertTrue(js.contains("setAttribute('data-hub-fold','book')"))
        XCTAssertTrue(js.contains("'--hub-fold-start','456px'"))
        XCTAssertTrue(js.contains("'--hub-fold-size','40px'"))
        for bad in ["postMessage", "Capacitor", "messageHandlers", "webkit", "window.", "globalThis"] {
            XCTAssertFalse(js.replacingOccurrences(of: "window.top!==window", with: "").contains(bad), bad)
        }
        let off = Fold.write(nil, guardTop: false)
        XCTAssertFalse(off.contains("window.top"))
        XCTAssertTrue(off.contains("removeAttribute('data-hub-fold')"))
        XCTAssertEqual(Fold.css(463.5), "463.5")
        XCTAssertEqual(Fold.css(1038 / 2.4375), "425.85")
        XCTAssertEqual(Fold.css(0), "0")
    }
}

/// The edge swipe: left to the page when a page of this hub's version takes it, the page's own back where it has one but its
/// strip is not under the finger, the app's own back otherwise.
final class EdgeBackTests: XCTestCase {
    func testAPageThatTakesTheSwipeIsLeftToIt() {
        XCTAssertEqual(EdgeBack.act(page: .strip, ready: true, canGoBack: true), .nothing)
        XCTAssertEqual(EdgeBack.act(page: .strip, ready: true, canGoBack: false), .nothing)
    }

    func testAPageWithABackButNoStripUnderTheFingerGoesBackByItselfNeverByTheWindowOrTheHistory() {
        // a swipe from the first entry of the window must not close it while the page has a screen to go back to, and a
        // history step behind the page's back (the screen drawn from the address) must not be taken either
        XCTAssertEqual(EdgeBack.act(page: .back, ready: true, canGoBack: false), .pageBack)
        XCTAssertEqual(EdgeBack.act(page: .back, ready: true, canGoBack: true), .pageBack)
    }

    func testAPageThatDoesNotAnswerOrHasNoBackKeepsTheAppsOwnBack() {
        XCTAssertEqual(EdgeBack.act(page: .absent, ready: true, canGoBack: true), .goBack)
        XCTAssertEqual(EdgeBack.act(page: nil, ready: true, canGoBack: true), .goBack)
        XCTAssertEqual(EdgeBack.act(page: .absent, ready: true, canGoBack: false), .close)
    }

    func testTheWindowThatIsNotReadyClosesWhatThePageSays() {
        XCTAssertEqual(EdgeBack.act(page: nil, ready: false, canGoBack: true), .close)
        XCTAssertEqual(EdgeBack.act(page: .absent, ready: false, canGoBack: false), .close)
        XCTAssertEqual(EdgeBack.act(page: .back, ready: false, canGoBack: true), .close)
    }

    func testASwipeThePageLeadsIsNotClosedUnderItWhenTheWindowLeavesReadyBeforeTheFingerIsUp() {
        // a reload or a reconnect between the touch and its end: the page moved the screen itself, the window stays
        XCTAssertEqual(EdgeBack.act(page: .strip, ready: false, canGoBack: true), .nothing)
        XCTAssertEqual(EdgeBack.act(page: .strip, ready: false, canGoBack: false), .nothing)
    }

    func testAfterThePagesOwnBackTheAppDoesNothingIfThePageTookItAndGoesItsWayIfNot() {
        // the page answers false when a window of its own is open over it (or it has no back any more)
        XCTAssertEqual(EdgeBack.afterPageBack(NSNumber(value: true), canGoBack: true), .nothing)
        XCTAssertEqual(EdgeBack.afterPageBack(NSNumber(value: false), canGoBack: true), .goBack)
        XCTAssertEqual(EdgeBack.afterPageBack(NSNumber(value: false), canGoBack: false), .close)
        // no answer (the page was reloaded or gone between the finger and the answer, an error): not a "could not" — the window
        // is not closed and the history is not pulled
        XCTAssertEqual(EdgeBack.afterPageBack(nil, canGoBack: false), .nothing)
        XCTAssertEqual(EdgeBack.afterPageBack(nil, canGoBack: true), .nothing)
        XCTAssertEqual(EdgeBack.afterPageBack("yes", canGoBack: true), .nothing)
    }

    func testThePagesAnswerIsANumberAndAnythingElseIsNoBack() {
        XCTAssertEqual(EdgeBack.Page(NSNumber(value: 2)), .strip)
        XCTAssertEqual(EdgeBack.Page(NSNumber(value: 1)), .back)
        XCTAssertEqual(EdgeBack.Page(NSNumber(value: 0)), .absent)
        XCTAssertEqual(EdgeBack.Page(NSNumber(value: 7)), .absent)
        XCTAssertEqual(EdgeBack.Page(nil), .absent)
        XCTAssertEqual(EdgeBack.Page("yes"), .absent)
    }

    func testTheQuestionOnlyReadsTheAnswer() {
        XCTAssertTrue(EdgeBack.ask.contains("window.__hubBack.usable()"))
        for js in [EdgeBack.ask, EdgeBack.ask(x: 4, y: 300), EdgeBack.pageBack] {
            for bad in ["postMessage", "Capacitor", "messageHandlers", "webkit"] { XCTAssertFalse(js.contains(bad), bad) }
        }
    }

    func testTheQuestionAtAPointNamesWholePixelsAndAsksTheStripFirstThenTheBackAtLarge() {
        XCTAssertEqual(EdgeBack.ask(x: 4.4, y: 299.6),
                       "window.__hubBack ? (window.__hubBack.usable(4, 300) === true ? 2 : window.__hubBack.usable() === true ? 1 : 0) : 0")
        XCTAssertEqual(EdgeBack.ask(x: -2, y: 0),
                       "window.__hubBack ? (window.__hubBack.usable(-2, 0) === true ? 2 : window.__hubBack.usable() === true ? 1 : 0) : 0")
    }

    func testThePagesOwnBackIsTheHooksBack() {
        XCTAssertEqual(EdgeBack.pageBack, "window.__hubBack ? window.__hubBack.back() === true : false")
    }
}
