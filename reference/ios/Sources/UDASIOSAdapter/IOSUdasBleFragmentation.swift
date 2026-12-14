import Foundation

public enum IOSUdasFragmentError: Error, LocalizedError, Equatable {
    case invalidConfiguration
    case emptyMessage
    case messageTooLarge
    case transferIDExhausted
    case malformedFragment
    case staleTransferID
    case interleavedTransfer
    case inconsistentLength
    case conflictingOverlap

    public var errorDescription: String? {
        switch self {
        case .invalidConfiguration: return "Invalid UDAS BLE fragmentation configuration"
        case .emptyMessage: return "Logical message must not be empty"
        case .messageTooLarge: return "Logical message exceeds the negotiated maximum"
        case .transferIDExhausted: return "Transfer ID space exhausted; reconnect before sending more messages"
        case .malformedFragment: return "Malformed UDAS BLE fragment header or byte range"
        case .staleTransferID: return "Stale or wrapped UDAS BLE Transfer ID"
        case .interleavedTransfer: return "Interleaved UDAS BLE transfers are not permitted"
        case .inconsistentLength: return "Total Length changed within one Transfer ID"
        case .conflictingOverlap: return "Conflicting overlapping UDAS BLE fragment bytes"
        }
    }
}

/// Connection-scoped fragment sender. writeValueLimit is the maximum characteristic
/// payload accepted by the platform for Write With Response (ATT MTU - 3).
public final class IOSUdasBleFragmenter {
    private let maxLogicalMessage: Int
    private var nextTransferID: Int = 1

    public init(maxLogicalMessage: Int) throws {
        guard (1...0xFFFF).contains(maxLogicalMessage) else {
            throw IOSUdasFragmentError.invalidConfiguration
        }
        self.maxLogicalMessage = maxLogicalMessage
    }

    public func fragment(_ message: Data, writeValueLimit: Int) throws -> [Data] {
        guard !message.isEmpty else { throw IOSUdasFragmentError.emptyMessage }
        guard message.count <= maxLogicalMessage, message.count <= 0xFFFF else {
            throw IOSUdasFragmentError.messageTooLarge
        }
        guard writeValueLimit > 7 else { throw IOSUdasFragmentError.invalidConfiguration }
        guard (1...0xFFFF).contains(nextTransferID) else {
            throw IOSUdasFragmentError.transferIDExhausted
        }

        let transferID = nextTransferID
        nextTransferID = transferID == 0xFFFF ? 0 : transferID + 1
        let fragmentDataLimit = writeValueLimit - 7
        let bytes = [UInt8](message)
        var fragments: [Data] = []
        var offset = 0

        while offset < bytes.count {
            let count = min(fragmentDataLimit, bytes.count - offset)
            let endOffset = offset + count
            var flags: UInt8 = 0
            if offset == 0 { flags |= 0x01 }
            if endOffset == bytes.count { flags |= 0x02 }

            var fragment = Data()
            fragment.append(flags)
            appendU16(transferID, to: &fragment)
            appendU16(bytes.count, to: &fragment)
            appendU16(offset, to: &fragment)
            fragment.append(contentsOf: bytes[offset..<endOffset])
            fragments.append(fragment)
            offset = endOffset
        }
        return fragments
    }

    /// Transfer IDs never wrap or repeat within a connection. Call only for a new connection.
    public func resetForNewConnection() {
        nextTransferID = 1
    }
}

public final class IOSUdasBleFragmentReassembler {
    private struct ActiveTransfer {
        let transferID: Int
        let totalLength: Int
        var bytes: [UInt8]
        var covered: [Bool]
        var receivedCount: Int = 0
        var sawStart = false
        var sawEnd = false
        var lastActivity: TimeInterval
    }

    private let capacity: Int
    private let timeout: TimeInterval
    private var active: ActiveTransfer?
    private var sequenceInitialized = false
    private var expectedTransferID: Int?

    public init(capacity: Int, timeout: TimeInterval = 5.0) throws {
        guard (1...0xFFFF).contains(capacity), timeout > 0 else {
            throw IOSUdasFragmentError.invalidConfiguration
        }
        self.capacity = capacity
        self.timeout = timeout
    }

    /// Feed one notification fragment. A complete logical message is returned only after
    /// every byte has been received and both START and END boundaries have been observed.
    public func feed(_ data: Data, now: TimeInterval) throws -> Data? {
        if let current = active, now - current.lastActivity >= timeout {
            active = nil
        }
        let fragment = [UInt8](data)
        guard fragment.count >= 8 else { throw IOSUdasFragmentError.malformedFragment }
        let flags = Int(fragment[0])
        let transferID = readU16(fragment, 1)
        let totalLength = readU16(fragment, 3)
        let offset = readU16(fragment, 5)
        let dataLength = fragment.count - 7
        let endOffset = offset + dataLength
        let isStart = (flags & 0x01) != 0
        let isEnd = (flags & 0x02) != 0

        guard (flags & 0xFC) == 0,
              transferID != 0,
              totalLength > 0,
              totalLength <= capacity,
              dataLength > 0,
              endOffset <= totalLength,
              isStart == (offset == 0),
              isEnd == (endOffset == totalLength) else {
            if active?.transferID == transferID { active = nil }
            throw IOSUdasFragmentError.malformedFragment
        }

        if active == nil {
            if sequenceInitialized && (expectedTransferID == nil || transferID < (expectedTransferID ?? 0)) {
                throw IOSUdasFragmentError.staleTransferID
            }
            startTransfer(transferID: transferID, totalLength: totalLength, now: now)
        } else if active?.transferID != transferID {
            guard sequenceInitialized, let expectedTransferID, transferID >= expectedTransferID else {
                throw IOSUdasFragmentError.interleavedTransfer
            }
            active = nil
            startTransfer(transferID: transferID, totalLength: totalLength, now: now)
        } else if active?.totalLength != totalLength {
            active = nil
            throw IOSUdasFragmentError.inconsistentLength
        }

        guard var current = active else { throw IOSUdasFragmentError.malformedFragment }
        for index in 0..<dataLength {
            let position = offset + index
            let value = fragment[7 + index]
            if current.covered[position] {
                if current.bytes[position] != value {
                    active = nil
                    throw IOSUdasFragmentError.conflictingOverlap
                }
            } else {
                current.bytes[position] = value
                current.covered[position] = true
                current.receivedCount += 1
            }
        }
        if isStart { current.sawStart = true }
        if isEnd { current.sawEnd = true }
        current.lastActivity = now
        active = current

        if current.receivedCount == current.totalLength && current.sawStart && current.sawEnd {
            let complete = Data(current.bytes)
            active = nil
            return complete
        }
        return nil
    }

    @discardableResult
    public func expire(now: TimeInterval) -> Bool {
        guard let current = active, now - current.lastActivity >= timeout else { return false }
        active = nil
        return true
    }

    /// Reset all receive sequence state on disconnect/reconnect.
    public func reset() {
        active = nil
        sequenceInitialized = false
        expectedTransferID = nil
    }

    private func startTransfer(transferID: Int, totalLength: Int, now: TimeInterval) {
        active = ActiveTransfer(
            transferID: transferID,
            totalLength: totalLength,
            bytes: [UInt8](repeating: 0, count: totalLength),
            covered: [Bool](repeating: false, count: totalLength),
            lastActivity: now
        )
        sequenceInitialized = true
        expectedTransferID = transferID == 0xFFFF ? nil : transferID + 1
    }
}

private func appendU16(_ value: Int, to data: inout Data) {
    data.append(UInt8(value & 0xFF))
    data.append(UInt8((value >> 8) & 0xFF))
}

private func readU16(_ bytes: [UInt8], _ offset: Int) -> Int {
    Int(bytes[offset]) | (Int(bytes[offset + 1]) << 8)
}
