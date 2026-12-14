package org.udas

import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Bounded, single-active-transfer BLE fragment reassembler.
 * The caller owns connection lifecycle and calls reset() on disconnect.
 */
class BleFragmentReassembler(
    private val capacity: Int,
    private val timeoutMs: Long = 5000
) {
    private var active = false
    private var sequenceInitialized = false
    private var expectedTransferId: Int? = null
    private var activeTransferId = 0
    private var totalLength = 0
    private var buffer = ByteArray(0)
    private var coverage = BooleanArray(0)
    private var receivedCount = 0
    private var sawStart = false
    private var sawEnd = false
    private var lastActivityMs = 0L

    init {
        require(capacity in 1..0xFFFF) { "capacity must be in 1..65535" }
        require(timeoutMs > 0) { "timeoutMs must be positive" }
    }

    @Synchronized
    fun feed(fragment: ByteArray, nowMs: Long): ByteArray? {
        if (active) {
            val elapsed = (nowMs - lastActivityMs) and 0xFFFF_FFFFL
            if (elapsed >= timeoutMs) clearActive()
        }
        if (fragment.size < 8) throw ProtocolException("fragment must contain a 7-octet header and data")
        val flags = fragment[0].toInt() and 0xFF
        val transferId = u16(fragment, 1)
        val fragmentTotal = u16(fragment, 3)
        val offset = u16(fragment, 5)
        val dataLength = fragment.size - 7
        val endOffset = offset.toLong() + dataLength.toLong()
        val start = (flags and 0x01) != 0
        val end = (flags and 0x02) != 0

        val valid = (flags and 0xFC) == 0 &&
            transferId != 0 &&
            fragmentTotal != 0 &&
            fragmentTotal <= capacity &&
            dataLength > 0 &&
            endOffset <= fragmentTotal.toLong() &&
            start == (offset == 0) &&
            end == (endOffset == fragmentTotal.toLong())
        if (!valid) {
            if (active && transferId == activeTransferId) clearActive()
            throw ProtocolException("invalid BLE fragment header or range")
        }

        if (!active) {
            val expected = expectedTransferId
            if (sequenceInitialized && (expected == null || transferId < expected)) {
                throw ProtocolException("stale or wrapped Transfer ID")
            }
            startTransfer(transferId, fragmentTotal)
        } else if (transferId != activeTransferId) {
            val expected = expectedTransferId
            if (!sequenceInitialized || expected == null || transferId < expected) {
                throw ProtocolException("interleaved or stale Transfer ID")
            }
            clearActive()
            startTransfer(transferId, fragmentTotal)
        } else if (fragmentTotal != totalLength) {
            clearActive()
            throw ProtocolException("Total Length changed within one Transfer ID")
        }

        for (index in 0 until dataLength) {
            val position = offset + index
            val value = fragment[7 + index]
            if (coverage[position]) {
                if (buffer[position] != value) {
                    clearActive()
                    throw ProtocolException("conflicting overlapping BLE fragment")
                }
            } else {
                buffer[position] = value
                coverage[position] = true
                receivedCount++
            }
        }
        if (start) sawStart = true
        if (end) sawEnd = true
        lastActivityMs = nowMs

        if (receivedCount == totalLength && sawStart && sawEnd) {
            val complete = buffer.copyOf(totalLength)
            clearActive()
            return complete
        }
        return null
    }

    @Synchronized
    fun expire(nowMs: Long): Boolean {
        if (!active || timeoutMs == 0L) return false
        val elapsed = (nowMs - lastActivityMs) and 0xFFFF_FFFFL
        if (elapsed < timeoutMs) return false
        clearActive()
        return true
    }

    @Synchronized
    fun reset() {
        clearActive()
        sequenceInitialized = false
        expectedTransferId = null
    }

    @Synchronized
    fun hasActiveTransfer(): Boolean = active

    private fun startTransfer(transferId: Int, length: Int) {
        active = true
        activeTransferId = transferId
        totalLength = length
        buffer = ByteArray(length)
        coverage = BooleanArray(length)
        receivedCount = 0
        sawStart = false
        sawEnd = false
        sequenceInitialized = true
        expectedTransferId = if (transferId == 0xFFFF) null else transferId + 1
    }

    private fun clearActive() {
        active = false
        activeTransferId = 0
        totalLength = 0
        buffer = ByteArray(0)
        coverage = BooleanArray(0)
        receivedCount = 0
        sawStart = false
        sawEnd = false
        lastActivityMs = 0
    }

    private fun u16(raw: ByteArray, offset: Int): Int =
        ByteBuffer.wrap(raw, offset, 2).order(ByteOrder.LITTLE_ENDIAN).short.toInt() and 0xFFFF
}
