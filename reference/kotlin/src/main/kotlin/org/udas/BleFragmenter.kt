package org.udas

import java.nio.ByteBuffer
import java.nio.ByteOrder

/** Splits one logical UDAS message into ATT-value-sized UDAS BLE fragments. */
class BleFragmenter(
    private val attMtu: Int,
    private val maxLogicalMessage: Int = 4096
) {
    private var nextTransferId = 1

    init {
        require(attMtu > 10) { "ATT MTU must leave at least one data octet after ATT and UDAS fragment headers" }
        require(maxLogicalMessage in 1..0xFFFF) { "maxLogicalMessage must fit U16" }
    }

    @Synchronized
    fun fragment(logicalMessage: ByteArray): List<ByteArray> {
        if (logicalMessage.isEmpty()) throw ProtocolException("logical message must not be empty")
        if (logicalMessage.size > maxLogicalMessage || logicalMessage.size > 0xFFFF) {
            throw ProtocolException("logical message exceeds the negotiated maximum")
        }
        if (nextTransferId !in 1..0xFFFF) throw ProtocolException("Transfer ID space exhausted; wrap is forbidden until connection reset")
        val transferId = nextTransferId
        nextTransferId = if (transferId == 0xFFFF) 0 else transferId + 1

        val attValueLimit = attMtu - 3
        val fragmentDataLimit = attValueLimit - 7
        val result = mutableListOf<ByteArray>()
        var offset = 0
        while (offset < logicalMessage.size) {
            val count = minOf(fragmentDataLimit, logicalMessage.size - offset)
            val endOffset = offset + count
            var flags = 0
            if (offset == 0) flags = flags or 0x01
            if (endOffset == logicalMessage.size) flags = flags or 0x02
            val fragment = ByteBuffer.allocate(7 + count).order(ByteOrder.LITTLE_ENDIAN)
            fragment.put(flags.toByte())
            fragment.putShort(transferId.toShort())
            fragment.putShort(logicalMessage.size.toShort())
            fragment.putShort(offset.toShort())
            fragment.put(logicalMessage, offset, count)
            result += fragment.array()
            offset = endOffset
        }
        return result
    }

    @Synchronized
    fun resetForNewConnection() {
        nextTransferId = 1
    }
}
