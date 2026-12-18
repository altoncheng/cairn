import XCTest
@testable import App

final class HelloTests: XCTestCase {
    func testHello() {
        XCTAssertEqual(hello("tides"), "hello, tides")
    }
}
