package org.udas.android

import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothProfile
import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import org.udas.UdasGattIo
import java.util.ArrayDeque
import java.util.UUID
import java.util.concurrent.CompletableFuture
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/** Project-approved UUIDs are injected; this module deliberately assigns none. */
data class AndroidUdasGattProfile(
    val serviceUuid: UUID,
    val controlPointUuid: UUID,
    val dataUuid: UUID,
    val protocolInfoUuid: UUID,
    val cccdUuid: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
)

/**
 * Native Android BluetoothGatt implementation of the shared UdasGattIo contract.
 *
 * All GATT operations are serialized on the main looper because Android permits only one
 * outstanding GATT procedure per connection on many stacks. Bluetooth callbacks are marshalled
 * to that same queue. No callback thread is blocked waiting for another callback.
 */
class AndroidUdasGattIo(
    context: Context,
    private val device: BluetoothDevice,
    private val profile: AndroidUdasGattProfile,
    private val preferredMtu: Int = 247,
    private val operationTimeoutMs: Long = 10_000,
    private val notificationExecutor: ExecutorService = Executors.newSingleThreadExecutor { task ->
        Thread(task, "udas-android-notify").apply { isDaemon = true }
    }
) : UdasGattIo, AutoCloseable {
    private val appContext = context.applicationContext
    private val handler = Handler(Looper.getMainLooper())
    private val operations = ArrayDeque<PendingOperation>()

    @Volatile private var gatt: BluetoothGatt? = null
    @Volatile private var mtu: Int = 23
    @Volatile private var notificationListener: ((ByteArray) -> Unit)? = null

    private var controlPoint: BluetoothGattCharacteristic? = null
    private var dataCharacteristic: BluetoothGattCharacteristic? = null
    private var protocolInfo: BluetoothGattCharacteristic? = null
    private var activeOperation: PendingOperation? = null
    private var connectFuture: CompletableFuture<Void>? = null
    private var disconnectFuture: CompletableFuture<Void>? = null
    @Volatile private var closed = false

    private data class PendingOperation(
        val name: String,
        val start: (BluetoothGatt) -> Boolean,
        val future: CompletableFuture<Any?>,
        var timeout: Runnable? = null
    )

    init {
        require(preferredMtu in 23..517) { "preferredMtu must be in 23..517" }
        require(operationTimeoutMs > 0) { "operationTimeoutMs must be positive" }
    }

    override fun connectAndDiscover(): CompletableFuture<Void> {
        val result = CompletableFuture<Void>()
        handler.post {
            if (closed || gatt != null || connectFuture != null) {
                result.completeExceptionally(IllegalStateException("Android GATT adapter is already used or closed"))
                return@post
            }
            connectFuture = result
            try {
                @Suppress("MissingPermission")
                val opened = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                    device.connectGatt(appContext, false, callback, BluetoothDevice.TRANSPORT_LE)
                } else {
                    device.connectGatt(appContext, false, callback)
                }
                if (opened == null) {
                    connectFuture = null
                    result.completeExceptionally(IllegalStateException("BluetoothDevice.connectGatt returned null"))
                } else {
                    gatt = opened
                    handler.postDelayed({
                        if (connectFuture === result && !result.isDone) {
                            failConnect(java.util.concurrent.TimeoutException("Timed out waiting for Android GATT connection, discovery or MTU negotiation"))
                        }
                    }, operationTimeoutMs)
                }
            } catch (error: Throwable) {
                connectFuture = null
                result.completeExceptionally(error)
            }
        }
        return result
    }

    override fun negotiatedMtu(): Int = mtu

    override fun readProtocolInfo(): CompletableFuture<ByteArray> {
        val characteristic = protocolInfo
            ?: return failed(IllegalStateException("Protocol Info characteristic is unavailable"))
        return enqueue("read Protocol Info") { g ->
            @Suppress("MissingPermission")
            g.readCharacteristic(characteristic)
        }.thenApply { value ->
            value as? ByteArray ?: throw IllegalStateException("Protocol Info read returned no value")
        }
    }

    override fun writeControlPoint(value: ByteArray, withResponse: Boolean): CompletableFuture<Void> {
        if (!withResponse) {
            return failed(IllegalArgumentException("UDAS Control Point requires GATT Write Request with response"))
        }
        val characteristic = controlPoint
            ?: return failed(IllegalStateException("Control Point characteristic is unavailable"))
        val payload = value.clone()
        return enqueue("write Control Point") { g ->
            characteristic.writeType = BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT
            @Suppress("MissingPermission", "DEPRECATION")
            if (Build.VERSION.SDK_INT >= 33) {
                g.writeCharacteristic(characteristic, payload, BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT) == BluetoothGatt.GATT_SUCCESS
            } else {
                characteristic.value = payload
                g.writeCharacteristic(characteristic)
            }
        }.thenApply { null }
    }

    override fun setDataNotificationListener(listener: ((ByteArray) -> Unit)?) {
        notificationListener = listener
    }

    /** Completes only after the CCCD write is acknowledged by Android's GATT callback. */
    override fun enableDataNotifications(): CompletableFuture<Void> {
        val characteristic = dataCharacteristic
            ?: return failed(IllegalStateException("Data characteristic is unavailable"))
        val descriptor = characteristic.getDescriptor(profile.cccdUuid)
            ?: return failed(IllegalStateException("Data characteristic has no CCCD descriptor"))
        return enqueue("enable Data notifications") { g ->
            @Suppress("MissingPermission")
            if (!g.setCharacteristicNotification(characteristic, true)) {
                false
            } else {
                @Suppress("MissingPermission", "DEPRECATION")
                if (Build.VERSION.SDK_INT >= 33) {
                    g.writeDescriptor(descriptor, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE) == BluetoothGatt.GATT_SUCCESS
                } else {
                    descriptor.value = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                    g.writeDescriptor(descriptor)
                }
            }
        }.thenApply { null }
    }

    override fun disconnect(): CompletableFuture<Void> {
        val result = CompletableFuture<Void>()
        handler.post {
            disconnectFuture?.let {
                if (!it.isDone) { it.whenComplete { _, error -> if (error == null) result.complete(null) else result.completeExceptionally(error) }; return@post }
            }
            if (gatt == null) {
                result.complete(null)
                return@post
            }
            disconnectFuture = result
            notificationListener = null
            failAll(IllegalStateException("GATT connection is closing"))
            val current = gatt
            try {
                @Suppress("MissingPermission")
                current?.disconnect()
                handler.postDelayed({
                    if (!result.isDone) finishDisconnect(null)
                }, 2_000)
            } catch (error: Throwable) {
                finishDisconnect(error)
            }
        }
        return result
    }

    override fun close() {
        disconnect()
        notificationExecutor.shutdown()
        closed = true
    }

    private fun enqueue(name: String, start: (BluetoothGatt) -> Boolean): CompletableFuture<Any?> {
        val future = CompletableFuture<Any?>()
        handler.post {
            if (closed || gatt == null) {
                future.completeExceptionally(IllegalStateException("GATT is not connected"))
                return@post
            }
            operations.addLast(PendingOperation(name, start, future))
            startNext()
        }
        return future
    }

    private fun startNext() {
        if (activeOperation != null) return
        val next = operations.pollFirst() ?: return
        val currentGatt = gatt
        if (currentGatt == null) {
            next.future.completeExceptionally(IllegalStateException("GATT disconnected before ${next.name}"))
            startNext()
            return
        }
        activeOperation = next
        val accepted = try {
            next.start(currentGatt)
        } catch (error: Throwable) {
            abortConnection(error)
            return
        }
        if (!accepted) {
            abortConnection(IllegalStateException("Android rejected GATT operation: ${next.name}"))
            return
        }
        val timeout = Runnable {
            if (activeOperation === next) {
                abortConnection(java.util.concurrent.TimeoutException("Timed out waiting for ${next.name} callback"))
            }
        }
        next.timeout = timeout
        handler.postDelayed(timeout, operationTimeoutMs)
    }

    private fun finishActive(value: Any?, error: Throwable?) {
        if (error != null) {
            abortConnection(error)
            return
        }
        val completed = activeOperation ?: return
        completed.timeout?.let(handler::removeCallbacks)
        activeOperation = null
        completed.future.complete(value)
        startNext()
    }

    /** A timed-out/failed GATT procedure leaves controller state uncertain; never issue the next op. */
    private fun abortConnection(error: Throwable) {
        failAll(error)
        notificationListener = null
        val current = gatt
        if (current == null) {
            finishDisconnect(error)
            return
        }
        try {
            @Suppress("MissingPermission")
            current.disconnect()
            handler.postDelayed({
                if (gatt === current) finishDisconnect(error)
            }, 2_000)
        } catch (_: Throwable) {
            finishDisconnect(error)
        }
    }

    private fun failAll(error: Throwable) {
        activeOperation?.let {
            it.timeout?.let(handler::removeCallbacks)
            it.future.completeExceptionally(error)
        }
        activeOperation = null
        while (operations.isNotEmpty()) operations.removeFirst().future.completeExceptionally(error)
    }

    private fun finishDisconnect(error: Throwable?) {
        closed = true
        notificationExecutor.shutdown()
        failAll(error ?: IllegalStateException("GATT disconnected"))
        notificationListener = null
        val current = gatt
        gatt = null
        controlPoint = null
        dataCharacteristic = null
        protocolInfo = null
        mtu = 23
        try {
            @Suppress("MissingPermission")
            current?.close()
        } catch (_: Throwable) { }
        val pending = disconnectFuture
        disconnectFuture = null
        if (pending != null && !pending.isDone) {
            if (error == null) pending.complete(null) else pending.completeExceptionally(error)
        }
        connectFuture?.let {
            if (!it.isDone) it.completeExceptionally(error ?: IllegalStateException("GATT disconnected during connection"))
        }
        connectFuture = null
    }

    private val callback = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(source: BluetoothGatt, status: Int, newState: Int) {
            handler.post {
                if (source !== gatt) return@post
                if (status != BluetoothGatt.GATT_SUCCESS) {
                    val error = IllegalStateException("GATT connection state error: status=$status")
                    connectFuture?.let { if (!it.isDone) it.completeExceptionally(error) }
                    finishDisconnect(error)
                    return@post
                }
                when (newState) {
                    BluetoothProfile.STATE_CONNECTED -> {
                        try {
                            @Suppress("MissingPermission")
                            if (!source.discoverServices()) {
                                failConnect(IllegalStateException("Android rejected service discovery"))
                            }
                        } catch (error: Throwable) {
                            failConnect(error)
                        }
                    }
                    BluetoothProfile.STATE_DISCONNECTED -> finishDisconnect(null)
                }
            }
        }

        override fun onServicesDiscovered(source: BluetoothGatt, status: Int) {
            handler.post {
                if (source !== gatt || connectFuture == null) return@post
                if (status != BluetoothGatt.GATT_SUCCESS) {
                    failConnect(IllegalStateException("GATT service discovery failed: status=$status"))
                    return@post
                }
                val service: android.bluetooth.BluetoothGattService?
                val cp: BluetoothGattCharacteristic?
                val data: BluetoothGattCharacteristic?
                val info: BluetoothGattCharacteristic?
                try {
                    service = source.getService(profile.serviceUuid)
                    cp = service?.getCharacteristic(profile.controlPointUuid)
                    data = service?.getCharacteristic(profile.dataUuid)
                    info = service?.getCharacteristic(profile.protocolInfoUuid)
                } catch (error: Throwable) {
                    failConnect(error)
                    return@post
                }
                if (cp == null || data == null || info == null ||
                    cp.properties and BluetoothGattCharacteristic.PROPERTY_WRITE == 0 ||
                    data.properties and BluetoothGattCharacteristic.PROPERTY_NOTIFY == 0 ||
                    info.properties and BluetoothGattCharacteristic.PROPERTY_READ == 0) {
                    failConnect(IllegalStateException("UDAS GATT service is missing a required characteristic or property"))
                    return@post
                }
                if (data.getDescriptor(profile.cccdUuid) == null) {
                    failConnect(IllegalStateException("UDAS Data characteristic is missing its CCCD"))
                    return@post
                }
                controlPoint = cp
                dataCharacteristic = data
                protocolInfo = info
                try {
                    @Suppress("MissingPermission")
                    if (!source.requestMtu(preferredMtu)) {
                        mtu = 23
                        completeConnect()
                    } else {
                        handler.postDelayed({
                            if (connectFuture != null && !connectFuture!!.isDone) {
                                mtu = 23
                                completeConnect()
                            }
                        }, 3_000)
                    }
                } catch (_: SecurityException) {
                    mtu = 23
                    completeConnect()
                } catch (error: Throwable) {
                    failConnect(error)
                }
            }
        }

        override fun onMtuChanged(source: BluetoothGatt, value: Int, status: Int) {
            handler.post {
                if (source !== gatt || connectFuture == null) return@post
                mtu = if (status == BluetoothGatt.GATT_SUCCESS) value.coerceIn(23, 517) else 23
                completeConnect()
            }
        }

        @Deprecated("Deprecated by Android API 33")
        override fun onCharacteristicRead(
            source: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic,
            status: Int
        ) {
            @Suppress("DEPRECATION")
            val value = characteristic.value?.clone()
            handleCharacteristicRead(source, characteristic, value, status)
        }

        override fun onCharacteristicRead(
            source: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic,
            value: ByteArray,
            status: Int
        ) {
            handleCharacteristicRead(source, characteristic, value.clone(), status)
        }

        override fun onCharacteristicWrite(
            source: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic,
            status: Int
        ) {
            handler.post {
                if (source !== gatt) return@post
                if (status == BluetoothGatt.GATT_SUCCESS) finishActive(null, null)
                else finishActive(null, IllegalStateException("GATT characteristic write failed: status=$status"))
            }
        }

        override fun onDescriptorWrite(
            source: BluetoothGatt,
            descriptor: BluetoothGattDescriptor,
            status: Int
        ) {
            handler.post {
                if (source !== gatt) return@post
                if (status == BluetoothGatt.GATT_SUCCESS) finishActive(null, null)
                else finishActive(null, IllegalStateException("GATT CCCD write failed: status=$status"))
            }
        }

        @Deprecated("Deprecated by Android API 33")
        override fun onCharacteristicChanged(source: BluetoothGatt, characteristic: BluetoothGattCharacteristic) {
            @Suppress("DEPRECATION")
            val value = characteristic.value?.clone() ?: return
            handleNotification(source, characteristic, value)
        }

        override fun onCharacteristicChanged(
            source: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic,
            value: ByteArray
        ) {
            handleNotification(source, characteristic, value.clone())
        }
    }

    private fun handleCharacteristicRead(
        source: BluetoothGatt,
        characteristic: BluetoothGattCharacteristic,
        value: ByteArray?,
        status: Int
    ) {
        handler.post {
            if (source !== gatt) return@post
            if (status == BluetoothGatt.GATT_SUCCESS && value != null) finishActive(value, null)
            else finishActive(null, IllegalStateException("GATT characteristic read failed: status=$status"))
        }
    }

    private fun handleNotification(
        source: BluetoothGatt,
        characteristic: BluetoothGattCharacteristic,
        value: ByteArray
    ) {
        if (characteristic.uuid != profile.dataUuid) return
        val listener = notificationListener ?: return
        runCatching { notificationExecutor.execute { runCatching { listener(value.clone()) } } }
    }

    private fun completeConnect() {
        val pending = connectFuture ?: return
        if (!pending.isDone) pending.complete(null)
        connectFuture = null
    }

    private fun failConnect(error: Throwable) {
        connectFuture?.let { if (!it.isDone) it.completeExceptionally(error) }
        connectFuture = null
        abortConnection(error)
    }

    private fun <T> failed(error: Throwable): CompletableFuture<T> {
        val future = CompletableFuture<T>()
        future.completeExceptionally(error)
        return future
    }
}
