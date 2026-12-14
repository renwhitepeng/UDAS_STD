package org.udas

import java.util.concurrent.CompletableFuture
import java.util.concurrent.CompletionException

/**
 * Platform adapter boundary. Implementations perform BLE connection, service/characteristic
 * discovery, CCCD subscription and actual GATT reads/writes. The UDAS core never sees Android
 * BluetoothGatt or CoreBluetooth objects.
 */
interface UdasGattIo {
    fun connectAndDiscover(): CompletableFuture<Void>
    fun negotiatedMtu(): Int
    fun readProtocolInfo(): CompletableFuture<ByteArray>
    fun writeControlPoint(value: ByteArray, withResponse: Boolean): CompletableFuture<Void>
    fun setDataNotificationListener(listener: ((ByteArray) -> Unit)?)
    /** Completes only after the platform CCCD subscription write is acknowledged. */
    fun enableDataNotifications(): CompletableFuture<Void> = CompletableFuture.completedFuture(null)
    fun disconnect(): CompletableFuture<Void>
}

enum class UdasSessionState { DISCONNECTED, INITIALIZING, READY, CLOSING, FAILED }

/**
 * Connection-scoped UDAS GATT session. Completion of send() means GATT fragment writes finished;
 * it does not mean the remote UDAS request has completed. Match RESPONSE by Transaction ID.
 */
class UdasGattSession(
    private val transport: UdasGattIo,
    private val reassemblyTimeoutMs: Long = 5000,
    private val clockMs: () -> Long = { System.nanoTime() / 1_000_000L }
) {
    @Volatile
    var state: UdasSessionState = UdasSessionState.DISCONNECTED
        private set

    @Volatile
    var protocolInfo: ProtocolInfo? = null
        private set

    private var fragmenter: BleFragmenter? = null
    private var reassembler: BleFragmentReassembler? = null
    private var messageListener: ((UdasMessage, ByteArray) -> Unit)? = null
    private var errorListener: ((Throwable) -> Unit)? = null

    @Synchronized
    fun setMessageListener(listener: ((UdasMessage, ByteArray) -> Unit)?) {
        messageListener = listener
    }

    @Synchronized
    fun setErrorListener(listener: ((Throwable) -> Unit)?) {
        errorListener = listener
    }

    @Synchronized
    fun initialize(): CompletableFuture<ProtocolInfo> {
        if (state != UdasSessionState.DISCONNECTED && state != UdasSessionState.FAILED) {
            return failed(ProtocolException("session is not disconnected"))
        }
        state = UdasSessionState.INITIALIZING
        return transport.connectAndDiscover()
            .thenCompose { transport.readProtocolInfo() }
            .thenCompose { raw ->
                try {
                    val info = ProtocolCodec.parseProtocolInfo(raw)
                    if (!info.baseCompatible) throw ProtocolException("Protocol Info is not compatible with the current UDAS BLE Base Profile proposal")
                    val mtu = transport.negotiatedMtu()
                    if (mtu <= 10) throw ProtocolException("negotiated ATT MTU cannot carry a UDAS fragment")
                    synchronized(this) {
                        if (state != UdasSessionState.INITIALIZING) {
                            throw ProtocolException("session initialization was cancelled by connection shutdown")
                        }
                        protocolInfo = info
                        fragmenter = BleFragmenter(mtu, info.maxLogicalMessage)
                        reassembler = BleFragmentReassembler(info.maxLogicalMessage, reassemblyTimeoutMs)
                        transport.setDataNotificationListener { notification -> onDataNotification(notification) }
                    }
                    transport.enableDataNotifications().thenApply {
                        synchronized(this) {
                            if (state != UdasSessionState.INITIALIZING) {
                                throw CompletionException(ProtocolException("session initialization was cancelled during notification subscription"))
                            }
                            state = UdasSessionState.READY
                        }
                        info
                    }
                } catch (error: Throwable) {
                    failed<ProtocolInfo>(error)
                }
            }.whenComplete { _, error ->
                if (error != null) {
                    synchronized(this) {
                        if (state == UdasSessionState.INITIALIZING) state = UdasSessionState.FAILED
                    }
                    transport.setDataNotificationListener(null)
                    runCatching { transport.disconnect() }
                }
            }
    }

    fun send(logicalMessage: ByteArray, withResponse: Boolean = true): CompletableFuture<Void> {
        val sender: BleFragmenter
        val maximum: Int
        synchronized(this) {
            if (state != UdasSessionState.READY) return failed(ProtocolException("UDAS GATT session is not ready"))
            sender = fragmenter ?: return failed(ProtocolException("fragmenter is not initialized"))
            maximum = protocolInfo?.maxLogicalMessage ?: return failed(ProtocolException("Protocol Info is unavailable"))
        }
        try {
            ProtocolCodec.decodeMessage(logicalMessage)
            if (logicalMessage.size > maximum) throw ProtocolException("logical message exceeds negotiated max_logical_message")
            val fragments = sender.fragment(logicalMessage)
            var chain = CompletableFuture.completedFuture<Void>(null)
            for (fragment in fragments) {
                chain = chain.thenCompose { transport.writeControlPoint(fragment, withResponse) }
            }
            return chain
        } catch (error: Throwable) {
            return failed(error)
        }
    }

    @Synchronized
    fun tick() {
        reassembler?.expire(clockMs())
    }

    @Synchronized
    fun close(): CompletableFuture<Void> {
        if (state == UdasSessionState.DISCONNECTED) return CompletableFuture.completedFuture(null)
        state = UdasSessionState.CLOSING
        transport.setDataNotificationListener(null)
        reassembler?.reset()
        fragmenter = null
        protocolInfo = null
        return transport.disconnect().whenComplete { _, _ ->
            synchronized(this) { state = UdasSessionState.DISCONNECTED }
        }
    }

    private fun onDataNotification(notification: ByteArray) {
        try {
            val completed = synchronized(this) {
                if (state != UdasSessionState.READY) return
                reassembler?.feed(notification, clockMs())
            } ?: return
            val decoded = ProtocolCodec.decodeMessage(completed)
            val listener = synchronized(this) { messageListener }
            listener?.invoke(decoded, completed)
        } catch (error: Throwable) {
            val listener = synchronized(this) { errorListener }
            listener?.invoke(error)
        }
    }

    private fun <T> failed(error: Throwable): CompletableFuture<T> {
        val future = CompletableFuture<T>()
        future.completeExceptionally(error)
        return future
    }
}
