import Foundation
import XCTest
@testable import UDASIOSAdapter

final class IOSUdasBleFragmentationTests: XCTestCase {
    func testFragmenterUsesWriteValueLimitAndLittleEndianHeader() throws {
        let sender = try IOSUdasBleFragmenter(maxLogicalMessage: 1024)
        let message = Data((0..<40).map { UInt8($0) })
        let fragments = try sender.fragment(message, writeValueLimit: 20)

        XCTAssertEqual(fragments.count, 4)
        XCTAssertTrue(fragments.allSatisfy { $0.count <= 20 })
        XCTAssertEqual(fragments[0][0], 0x01)
        XCTAssertEqual(fragments[0][1], 0x01)
        XCTAssertEqual(fragments[0][2], 0x00)
        XCTAssertEqual(fragments.last?.first, 0x02)
    }

    func testReassemblerAcceptsOutOfOrderFragmentsAndExactDuplicates() throws {
        let sender = try IOSUdasBleFragmenter(maxLogicalMessage: 1024)
        let message = Data((0..<40).map { UInt8($0) })
        let fragments = try sender.fragment(message, writeValueLimit: 20)
        let receiver = try IOSUdasBleFragmentReassembler(capacity: 1024)

        XCTAssertNil(try receiver.feed(fragments[0], now: 1))
        XCTAssertNil(try receiver.feed(fragments[0], now: 1.1))
        XCTAssertNil(try receiver.feed(fragments[2], now: 1.2))
        XCTAssertNil(try receiver.feed(fragments[1], now: 1.3))
        XCTAssertEqual(try receiver.feed(fragments[3], now: 1.4), message)
    }

    func testReassemblerRejectsConflictingOverlap() throws {
        let sender = try IOSUdasBleFragmenter(maxLogicalMessage: 1024)
        let message = Data((0..<40).map { UInt8($0) })
        let fragments = try sender.fragment(message, writeValueLimit: 20)
        let receiver = try IOSUdasBleFragmentReassembler(capacity: 1024)
        XCTAssertNil(try receiver.feed(fragments[0], now: 1))

        var conflicting = fragments[0]
        conflicting[7] ^= 0xFF
        XCTAssertThrowsError(try receiver.feed(conflicting, now: 1.1)) { error in
            XCTAssertEqual(error as? IOSUdasFragmentError, .conflictingOverlap)
        }
    }

    func testTransferIDsDoNotWrapAndResetIsConnectionScoped() throws {
        let sender = try IOSUdasBleFragmenter(maxLogicalMessage: 16)
        let message = Data([0xAA])
        var last = Data()
        for _ in 0..<0xFFFF {
            last = try sender.fragment(message, writeValueLimit: 20)[0]
        }
        XCTAssertEqual(last[1], 0xFF)
        XCTAssertEqual(last[2], 0xFF)
        XCTAssertThrowsError(try sender.fragment(message, writeValueLimit: 20))
        sender.resetForNewConnection()
        let first = try sender.fragment(message, writeValueLimit: 20)[0]
        XCTAssertEqual(first[1], 0x01)
        XCTAssertEqual(first[2], 0x00)
    }

    func testReassemblerExpiresAndResetsTransferSequence() throws {
        let sender = try IOSUdasBleFragmenter(maxLogicalMessage: 1024)
        let fragments = try sender.fragment(Data((0..<40).map { UInt8($0) }), writeValueLimit: 20)
        let receiver = try IOSUdasBleFragmentReassembler(capacity: 1024, timeout: 2)
        XCTAssertNil(try receiver.feed(fragments[0], now: 1))
        XCTAssertTrue(receiver.expire(now: 3.1))
        XCTAssertThrowsError(try receiver.feed(fragments[0], now: 4)) { error in
            XCTAssertEqual(error as? IOSUdasFragmentError, .staleTransferID)
        }
        let nextTransfer = try sender.fragment(Data((0..<40).map { UInt8($0 + 1) }), writeValueLimit: 20)
        XCTAssertNil(try receiver.feed(nextTransfer[0], now: 4.1))
        receiver.reset()
        XCTAssertNil(try receiver.feed(fragments[0], now: 5))
    }
}
