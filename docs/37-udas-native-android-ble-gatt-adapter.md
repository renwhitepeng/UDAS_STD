# 37 UDAS Native Android BLE GATT Adapter

**Status: first native Android GATT adapter implementation; CI compilation and mocked tests are required. Real-device interoperability is not yet established.**

## 1. Scope

`reference/android` now contains `AndroidUdasGattIo`, a native Android implementation of the shared Kotlin `UdasGattIo` boundary. It composes with `UdasGattSession` and reuses the shared Kotlin protocol codec, fragmenter and reassembler.

The application supplies:
- A connected target `BluetoothDevice` (device scanning and selection remain application responsibilities).
- An `AndroidUdasGattProfile` containing the project-approved service, Control Point, Data and Protocol Info UUIDs.
- Android runtime Bluetooth permissions and the application's permission UX.

No official UDAS UUID is assigned by this adapter. UUID values remain injected until the registry freezes them.

## 2. Connection and readiness sequence

1. Call `connectAndDiscover()`; the adapter opens a LE GATT connection and discovers services.
2. It validates the configured service and required characteristic properties:
   - Control Point: GATT Write Request (`PROPERTY_WRITE`).
   - Data: Notify (`PROPERTY_NOTIFY`) and CCCD.
   - Protocol Info: Read (`PROPERTY_READ`).
3. It requests the preferred ATT MTU (default 247). If Android rejects the request or does not report an MTU before the fallback timeout, the adapter uses the default ATT MTU 23.
4. `UdasGattSession` reads and validates Protocol Info.
5. The session installs its Data listener and calls `enableDataNotifications()`.
6. Android writes the CCCD and waits for `onDescriptorWrite` acknowledgement.
7. Only after the CCCD write succeeds does `UdasGattSession` enter READY.

A successful GATT connection alone is not a ready UDAS session.

## 3. Serialization and callback threading

- All GATT procedures are serialized on the Android main looper. This avoids issuing overlapping read/write/descriptor/MTU procedures against stacks that permit only one outstanding procedure.
- Android Bluetooth callbacks are marshalled to the same looper before operation state is advanced.
- No OS callback thread blocks waiting for a future callback.
- Data notifications are copied and dispatched through a dedicated single-thread executor; the caller must keep its listener lightweight.
- Every queued GATT procedure has a bounded callback timeout. A disconnect fails active and queued operations instead of leaving their futures unresolved.
- The adapter does not automatically retry a failed Control Point fragment write.

The main looper is used as a serialization mechanism, not as a place for application business logic. Do not perform blocking work in callbacks or listener handlers.

## 4. Delivery semantics

- `writeControlPoint(..., withResponse=true)` uses GATT Write Request and completes on the Android characteristic-write callback.
- Completion confirms only that the GATT fragment write was acknowledged. It does not mean the remote UDAS request or Operation completed.
- The shared `UdasGattSession` fragments outbound logical messages and reassembles inbound notifications.
- Reassembly errors are reported through the session error listener; partial messages are not delivered to the protocol decoder.
- Disconnect clears the Android GATT connection and pending native operations. The caller must create a new session for reconnect.

## 5. Android permissions and lifecycle

The adapter intentionally does not scan or request runtime permissions. The host application must implement Android-version-appropriate permission handling (including Bluetooth scan/connect permissions where applicable), explain permission denial, and provide a valid `BluetoothDevice`.

The host should call `UdasGattSession.close()` when the screen/application workflow ends or when it abandons the connection. Avoid retaining an Activity in the adapter; it stores the application context.

## 6. Security boundary

This transport adapter does not establish application identity, authorization, encryption or authenticated pairing. Keep `AndroidPlatformSecuritySource` and its trusted providers separate. A GATT connection, successful CCCD write, MTU negotiation or local bond state is not proof of live link encryption or application authorization.

## 7. Automated validation and remaining work

The Android Gradle CI job compiles the Android library and runs local unit tests. These checks can detect source/API integration errors but do not exercise a Bluetooth controller or radio.

Still required:
- Instrumented tests on supported Android API levels and OEM stacks.
- Real-device tests for scan/connect permissions, service cache changes, MTU fallback, CCCD failure, callback timeout, background/foreground transitions and reconnect.
- Interoperability tests against at least one MCU/firmware implementation.
- Measured memory, CPU, callback latency and connection stability under sustained notifications.

The current adapter is a connection-level GATT transport. It does not include a scanner UI, a background connection service, automatic reconnect, a device fleet manager or the UDAS Studio desktop application.
