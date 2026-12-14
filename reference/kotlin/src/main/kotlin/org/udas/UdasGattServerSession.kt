package org.udas

import java.util.concurrent.CompletableFuture

/** Platform adapter boundary for the UDAS GATT Server role. */
interface UdasGattServerIo {
    fun negotiatedMtu(connectionId: String): Int
    fun notifyData(connectionId: String, value: ByteArray): CompletableFuture<Void>
}

/**
 * One connection-scoped UDAS Device/GATT Server session.
 * The platform adapter calls onControlPointWrite for each ATT Write Request value and exposes
 * protocolInfoValue as the read-only Protocol Info characteristic.
 */
class UdasGattServerSession(
    private val connectionId: String,
    private val transport: UdasGattServerIo,
    private val resourceServer: ResourceServer,
    protocolInfoValue: ByteArray,
    private val maxLogicalMessage: Int,
    private val reassemblyTimeoutMs: Long = 5000,
    private val clockMs: () -> Long = { System.nanoTime() / 1_000_000L }
) {
    private val protocolInfo = protocolInfoValue.copyOf()
    private val fragmenter: BleFragmenter
    private val reassembler: BleFragmentReassembler
    @Volatile private var closed = false

    init {
        val info = ProtocolCodec.parseProtocolInfo(protocolInfo)
        if (!info.baseCompatible) throw ProtocolException("Device Protocol Info is not compatible with this UDAS Base Profile")
        if (info.maxLogicalMessage != maxLogicalMessage) throw ProtocolException("configured maxLogicalMessage does not match Protocol Info")
        if (resourceServer.maxLogicalMessage != maxLogicalMessage) throw ProtocolException("ResourceServer maxLogicalMessage does not match Protocol Info")
        val mtu = transport.negotiatedMtu(connectionId)
        fragmenter = BleFragmenter(mtu, maxLogicalMessage)
        reassembler = BleFragmentReassembler(maxLogicalMessage, reassemblyTimeoutMs)
    }

    fun readProtocolInfoValue(): ByteArray = protocolInfo.copyOf()

    /**
     * Completion means this ATT fragment was accepted by the UDAS reassembly path and, if it
     * completed a request, the response fragments were handed to the GATT notification adapter.
     * It does not mean the Controller application processed the response.
     */
    fun onControlPointWrite(fragment: ByteArray): CompletableFuture<Void> {
        if (closed) return failed(ProtocolException("GATT Server session is closed"))
        return try {
            val logicalMessage = reassembler.feed(fragment, clockMs()) ?: return CompletableFuture.completedFuture(null)
            val request = ProtocolCodec.decodeMessage(logicalMessage)
            if (request.messageType != MessageType.REQUEST) throw ProtocolException("Control Point accepts REQUEST messages only")
            val response = resourceServer.handleRequest(logicalMessage)
            sendLogicalMessage(response)
        } catch (error: Throwable) {
            failed(error)
        }
    }

    fun emitEvent(
        resourceId: String,
        payload: com.fasterxml.jackson.databind.JsonNode,
        eventId: String? = null,
        epoch: Long? = null,
        sequence: Long? = null,
        timestampUtcMs: Long? = null,
        stateVersion: Long? = null,
        operationInstanceId: ByteArray? = null
    ): CompletableFuture<Void> {
        if (closed) return failed(ProtocolException("GATT Server session is closed"))
        return try {
            val frame = resourceServer.emitEvent(resourceId, payload, eventId, epoch, sequence, timestampUtcMs, stateVersion, operationInstanceId)
            sendLogicalMessage(frame)
        } catch (error: Throwable) {
            failed(error)
        }
    }

    fun tick() {
        if (!closed) reassembler.expire(clockMs())
    }

    @Synchronized
    fun close() {
        if (closed) return
        closed = true
        reassembler.reset()
    }

    private fun sendLogicalMessage(frame: ByteArray): CompletableFuture<Void> {
        ProtocolCodec.decodeMessage(frame)
        if (frame.size > maxLogicalMessage) throw ProtocolException("logical message exceeds negotiated maximum")
        var chain = CompletableFuture.completedFuture<Void>(null)
        for (fragment in fragmenter.fragment(frame)) {
            chain = chain.thenCompose { transport.notifyData(connectionId, fragment) }
        }
        return chain
    }

    private fun <T> failed(error: Throwable): CompletableFuture<T> {
        val future = CompletableFuture<T>()
        future.completeExceptionally(error)
        return future
    }
}
