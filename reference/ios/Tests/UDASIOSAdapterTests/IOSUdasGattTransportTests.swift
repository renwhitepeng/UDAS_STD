import CoreBluetooth
import XCTest
@testable import UDASIOSAdapter

final class IOSUdasGattTransportTests: XCTestCase {
    func testProfileUsesInjectedUUIDsWithoutAllocatingDefaults() {
        let profile = IOSUdasGattProfile(
            service: CBUUID(string: "A000"),
            controlPoint: CBUUID(string: "A001"),
            data: CBUUID(string: "A002"),
            protocolInfo: CBUUID(string: "A003")
        )

        XCTAssertEqual(profile.service, CBUUID(string: "A000"))
        XCTAssertEqual(profile.controlPoint, CBUUID(string: "A001"))
        XCTAssertEqual(profile.data, CBUUID(string: "A002"))
        XCTAssertEqual(profile.protocolInfo, CBUUID(string: "A003"))
    }

    func testGattErrorsExposeActionableDescriptions() {
        XCTAssertTrue(IOSUdasGattError.operationInProgress.localizedDescription.contains("already in progress"))
        XCTAssertTrue(IOSUdasGattError.operationTimedOut("notification callback").localizedDescription.contains("notification callback"))
        XCTAssertTrue(IOSUdasGattError.disconnected.localizedDescription.contains("disconnected"))
    }
}
