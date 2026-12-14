# UDAS Asynchronous Transport Contract

Status: reference contract proposal for native event-driven platform adapters.

## Why a separate async contract

The existing Python `TransportAdapter` and `DeviceRuntime` are synchronous.
Android BluetoothGatt and iOS CoreBluetooth deliver lifecycle, discovery,
write-completion and notification events asynchronously. Blocking those APIs
with latches/semaphores on a UI or OS callback thread risks deadlocks, ANRs and
missed callbacks. The synchronous adapter remains valid for synchronous
backends, loopback tests and command-line integrations; it must not be forced
onto native callback APIs.

## Boundary

Both sync and async adapters deliver **complete UDAS logical messages** to the
runtime. BLE implementations own scanning/connection handles, GATT discovery,
Protocol Info validation, negotiated ATT MTU, fragmentation/reassembly,
notification subscription, platform permissions and callback serialization.

A native GATT write acknowledgement is not a UDAS RESPONSE. A UDAS RESPONSE
with an interim receipt is not necessarily terminal Operation completion.
No adapter may automatically retry a logical message or fragment unless a
future profile explicitly defines a safe retry rule.

## Async lifecycle

The Python reference interface is `udas_sdk.async_transport.AsyncTransportAdapter`:

- `set_receiver(on_data, on_disconnect)`: register before connecting.
- `await connect(device_id)`: complete connection and transport bootstrap.
- `await write(logical_message)`: send one complete message.
- `await disconnect()`: idempotently stop callbacks and release resources.

The receiver receives only complete logical messages. Native callbacks must be
marshalled to the adapter's owning event loop/actor/serialized executor before
calling it. Callback exceptions must not escape into the OS callback stack.
A disconnect invalidates the connection scope; reconnect creates a fresh scope
and must not deliver late callbacks from the old generation.

## Platform mapping

| Platform | Native implementation shape | Required execution model |
|---|---|---|
| Android | Kotlin `UdasGattIo` adapter over BluetoothGatt callbacks | Current reference uses CompletableFuture plus main-looper GATT serialization; a coroutine facade may wrap it without changing callback/serialization guarantees |
| iOS | Swift callback-based adapter over CBCentralManager/CBPeripheral delegates | private serial DispatchQueue owns state; serialize per-peripheral operations; never block CoreBluetooth delegate queue |
| Windows | WinRT GATT async APIs or an asyncio BLE backend | await native operations; serialize per-device GATT transactions |

Each platform adapter must define cancellation behavior for connect, discovery,
write and notification setup. Cancellation or disconnect must cancel pending
continuations, detach delegates/callbacks and invalidate the connection
generation. Late callbacks are ignored.

## Runtime integration is a separate milestone

The current `DeviceRuntime` is synchronous and uses blocking request queues.
The new interface does **not** make it safe to call that runtime from native
callbacks. A future `AsyncDeviceRuntime` must provide async transaction
correlation, timeout/cancellation, disconnect fan-out, Event delivery and
security-generation checks. It should share codec, Device Model, resource
semantics and error definitions with the synchronous runtime rather than
forking protocol behavior.

Until that runtime exists, native adapters must not claim drop-in compatibility
with `DeviceRuntime`. A host may use a dedicated serialized worker bridge only
when its lifecycle, cancellation and shutdown behavior are explicitly tested;
never block Android main/Bluetooth callback threads or iOS CoreBluetooth
delegate queues.

## Error and retry semantics

- Connection/discovery/Protocol Info/MTU/Notify failures are transport failures
  and fail closed.
- A write failure is not proof that the remote side did not receive the message.
  Non-idempotent operations must not be blindly retried.
- Request timeout after successful local write means result may be unknown.
- Disconnect fails all in-flight requests and invalidates connection security
  context before a replacement connection becomes visible.
- Trace records distinguish transport write completion from UDAS response and
  terminal resource/operation result.

## Current implementation status

- Implemented: Python `AsyncTransportAdapter` and Python `AsyncDeviceRuntime` reference implementations with isolated async tests.
- Implemented: Kotlin `UdasGattSession` with explicit CCCD acknowledgement gating, plus native Android `BluetoothGatt` transport adapter `AndroidUdasGattIo` (Android CI passed).
- Implemented: native iOS `IOSUdasGattTransport` over CoreBluetooth with serial delegate queue, queued GATT procedures, callback timeouts and notification-state confirmation; iOS CI validation is pending.
- Implemented: Python `BleakAsyncTransportAdapter` for Windows WinRT/macOS CoreBluetooth backends, including Protocol Info bootstrap, fragment/reassembly and remote disconnect handling; fake-client tests are pending CI.
- The Android adapter serializes GATT procedures on the main looper, dispatches notifications on a dedicated executor, validates required characteristics, negotiates MTU with a fallback and fails pending operations on disconnect.
- Not implemented: a Windows-native SDK separate from Bleak, Android/iOS/Windows scanner and permission UX/automatic reconnect, iOS Swift UDAS protocol/session fragmentation layer, instrumented radio tests and hardware interoperability.
- The Python and Kotlin runtime/session implementations are separate language references; the Python async interface is not directly executable by Android Kotlin.
- Contract tests and Android compilation do not establish OS BLE or device interoperability.
