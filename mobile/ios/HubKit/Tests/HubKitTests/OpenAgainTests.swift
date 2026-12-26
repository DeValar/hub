import XCTest
@testable import HubKit

final class OpenAgainTests: XCTestCase {
    func testAWindowWithItsPageIsShown() {
        XCTAssertTrue(OpenAgain.same(ready: true, coming: false, asked: false, refused: false))
    }

    /// iOS took the page's process and the shell's: the page is being brought back as the shell opens its last hub.
    func testAPageOnItsWayIsNotLoadedTwice() {
        XCTAssertTrue(OpenAgain.same(ready: false, coming: true, asked: false, refused: false))
    }

    func testAWindowThatFailedOrIsStillAskedForOpensAnew() {
        XCTAssertFalse(OpenAgain.same(ready: false, coming: false, asked: false, refused: false))
        XCTAssertFalse(OpenAgain.same(ready: false, coming: true, asked: true, refused: false))
        XCTAssertFalse(OpenAgain.same(ready: true, coming: false, asked: false, refused: true))
        XCTAssertFalse(OpenAgain.same(ready: false, coming: true, asked: false, refused: true))
    }
}
