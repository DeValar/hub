import Foundation
import XCTest
@testable import HubKit

/// What the proxy answers (ProxyAnswer), without sockets: every way a request goes and every reading of the hub's reply.
final class ProxyAnswerTests: XCTestCase {
    /// Kept files as a test sets them; every ask is written down, in order.
    final class Files {
        var asked: [String] = []
        let isFirst: Bool
        let copies: [String: String]
        let any: Bool
        init(first: Bool = true, copies: [String: String] = [:], any: Bool = false) {
            isFirst = first
            self.copies = copies
            self.any = any
        }
        var kept: ProxyAnswer.Kept {
            ProxyAnswer.Kept(
                first: { self.asked.append("first \($0)"); return self.isFirst },
                copy: { name, lang in
                    self.asked.append("copy \(name) \(lang)")
                    return self.copies[name] == lang ? PageStore.Entry(headers: [], body: Data([1]), lang: lang, etag: "W/\"1\"") : nil
                },
                has: { self.asked.append("has \($0)"); return self.any })
        }
    }

    func route(_ web: Bool, _ method: String, _ target: String, lang: String = "", files f: Files?) -> ProxyAnswer.Route {
        ProxyAnswer.route(web: web, method: method, target: target, lang: lang, kept: f?.kept)
    }

    let toHub = ProxyAnswer.Route.hub(kept: nil, whole: false, stream: false)

    func testTheWindowsCspReportStaysHereOnlyOnThePagesPort() {
        let f = Files()
        XCTAssertEqual(route(true, "POST", "/api/app/csp", files: f), .report)
        XCTAssertEqual(route(true, "POST", "/api/app/csp?x=1", files: nil), .report)
        XCTAssertEqual(route(false, "POST", "/api/app/csp", files: f), toHub)
        XCTAssertEqual(f.asked, [])
    }

    func testTheFirstAskOfAKeptFileWithACopyInItsLanguageIsAnsweredFromThePhone() {
        let f = Files(copies: ["doc": "el"], any: true)
        guard case .copy(let name, _) = route(true, "GET", "/", lang: "el", files: f) else { return XCTFail("not from the phone") }
        XCTAssertEqual(name, "doc")
        XCTAssertEqual(f.asked, ["first doc", "copy doc el"])
        guard case .copy = route(true, "GET", "/i18n.json", lang: "el", files: Files(copies: ["i18n": "el"])) else {
            return XCTFail("i18n")
        }
    }

    func testAFirstAskWithACopyOfAnotherLanguageGoesToTheHubWithItsConditions() {
        let f = Files(copies: ["doc": "en"], any: true)
        XCTAssertEqual(route(true, "GET", "/", lang: "el", files: f), .hub(kept: "doc", whole: false, stream: false))
        XCTAssertEqual(f.asked, ["first doc", "copy doc el", "has doc"])
    }

    func testNothingKeptYetAsksTheHubForTheWholeAnswer() {
        let f = Files()
        XCTAssertEqual(route(true, "GET", "/i18n.json", lang: "el", files: f), .hub(kept: "i18n", whole: true, stream: false))
        XCTAssertEqual(f.asked, ["first i18n", "copy i18n el", "has i18n"])
    }

    func testALaterAskGoesToTheHubAndNoCopyIsRead() {
        let f = Files(first: false, copies: ["doc": "el"], any: true)
        XCTAssertEqual(route(true, "GET", "/", lang: "el", files: f), .hub(kept: "doc", whole: false, stream: false))
        XCTAssertEqual(f.asked, ["first doc", "has doc"])
        XCTAssertEqual(route(true, "GET", "/", lang: "el", files: Files(first: false)), .hub(kept: "doc", whole: true, stream: false))
    }

    func testOnlyAGetOfThePagesOwnTwoFilesOnItsPortIsKept() {
        for (web, method, target) in [(false, "GET", "/"), (true, "POST", "/"), (true, "HEAD", "/"), (true, "GET", "/?x=1"),
                                      (true, "GET", "/app.js")] {
            let f = Files(copies: ["doc": ""], any: true)
            XCTAssertEqual(route(web, method, target, files: f), toHub, "\(web) \(method) \(target)")
            XCTAssertEqual(f.asked, [])
        }
        XCTAssertEqual(route(true, "GET", "/", files: nil), toHub)   // the phone keeps nothing
    }

    func testTheHubsPageStreamIsWatchedOnThePagesPortOnly() {
        XCTAssertEqual(route(true, "GET", "/api/stream?since=3", files: Files()), .hub(kept: nil, whole: false, stream: true))
        XCTAssertEqual(route(false, "GET", "/api/stream", files: Files()), toHub)
        XCTAssertEqual(route(true, "GET", "/api/state", files: Files()), toHub)
    }

    func testAFailedRequestIsToldOnlyForThePagesOwnDocument() {
        XCTAssertTrue(ProxyAnswer.failTells(web: true, dest: "document"))
        XCTAssertFalse(ProxyAnswer.failTells(web: false, dest: "document"))   // Files' document: their sheet's
        XCTAssertFalse(ProxyAnswer.failTells(web: true, dest: "script"))
        XCTAssertFalse(ProxyAnswer.failTells(web: true, dest: nil))
    }

    func reply(web: Bool = true, method: String = "GET", target: String = "/x", kept: String? = nil, status: Int,
               type: String? = nil) -> ProxyAnswer.Reply {
        ProxyAnswer.reply(web: web, method: method, target: target, kept: kept, status: status, contentType: type)
    }

    func testTheSignInPassesOnlyByTheFormsRedirectOnThePagesPort() {
        XCTAssertTrue(reply(method: "POST", target: "/signin", status: 303).signedIn)
        XCTAssertTrue(reply(method: "POST", target: "/signin?next=%2F", status: 303).signedIn)
        XCTAssertFalse(reply(method: "POST", target: "/signin", status: 401).signedIn)   // a wrong try: the form again
        XCTAssertFalse(reply(method: "POST", target: "/signin", status: 429).signedIn)
        XCTAssertFalse(reply(web: false, method: "POST", target: "/signin", status: 303).signedIn)
        XCTAssertFalse(reply(method: "GET", target: "/signin", status: 303).signedIn)
        XCTAssertFalse(reply(method: "POST", target: "/signin/x", status: 303).signedIn)
    }

    func testAJsonRefusalIsSaidWholeAndOnlyItsBodyMaySayThePhoneIsRevoked() {
        XCTAssertTrue(reply(web: false, status: 403, type: "application/json; charset=utf-8").refusal)
        XCTAssertFalse(reply(status: 403, type: "text/html").refusal)
        XCTAssertFalse(reply(status: 403).refusal)
        XCTAssertFalse(reply(status: 401, type: "application/json").refusal)
        XCTAssertTrue(ProxyAnswer.revoked(Data(#"{"error":"device_revoked"}"#.utf8)))
        XCTAssertFalse(ProxyAnswer.revoked(Data(#"{"error":"forbidden"}"#.utf8)))
    }

    func testAKeptFilesCopyIsKeptByA200LeftByA304OrARefusalAndDroppedByAnythingElse() {
        XCTAssertEqual(reply(kept: "doc", status: 200, type: "text/html").copy, .keep)
        XCTAssertEqual(reply(kept: "doc", status: 304).copy, .none)
        XCTAssertEqual(reply(kept: "doc", status: 401, type: "text/html").copy, .drop)   // the sign-in
        XCTAssertEqual(reply(kept: "doc", status: 403, type: "text/html").copy, .drop)
        XCTAssertEqual(reply(kept: "doc", status: 403, type: "application/json").copy, .none)   // a refusal: passed, the copy left
        XCTAssertEqual(reply(kept: "doc", status: 500).copy, .drop)
        XCTAssertEqual(reply(status: 200).copy, .none)
    }

    func testACopyAskedBesideIsKeptReplacedOrDroppedAndARevokedPhoneIsSaid() {
        let revoked = Data(#"{"error":"device_revoked"}"#.utf8)
        XCTAssertEqual(ProxyAnswer.recheck(status: 304, body: revoked), .init(copy: .none, revoked: false))
        XCTAssertEqual(ProxyAnswer.recheck(status: 200, body: Data()), .init(copy: .keep, revoked: false))
        XCTAssertEqual(ProxyAnswer.recheck(status: 403, body: revoked), .init(copy: .drop, revoked: true))
        XCTAssertEqual(ProxyAnswer.recheck(status: 403, body: Data("{}".utf8)), .init(copy: .drop, revoked: false))
        XCTAssertEqual(ProxyAnswer.recheck(status: 401, body: revoked), .init(copy: .drop, revoked: false))
        // only the start of the body is read
        XCTAssertEqual(ProxyAnswer.recheck(status: 403, body: Data(String(repeating: " ", count: 4096).utf8) + revoked),
                       .init(copy: .drop, revoked: false))
    }
}
