# 38 UDAS Native iOS CoreBluetooth GATT Adapter

**Status: first native CoreBluetooth transport implementation; macOS CI compilation and tests are required. Physical-device interoperability is not yet established.**

## 1. Scope

`reference/ios/Sources/UDASIOSAdapter/IOSUdasGattTransport.swift` adds a native iOS CoreBluetooth transport boundary. It is intentionally separate from the existing iOS platform-security source.

The host application supplies:
- A selected `CBPeripheral` (scanning and selection remain host responsibilities).
- `IOSUdasGattProfile` containing the approved Service, Control Point, Data and Protocol Info UUIDs.
- Bluetooth permission usage descriptions and application permission UX.

The adapter does not allocate official UDAS UUIDs. It exposes both callback-based APIs and a Swift Concurrency facade (`async throws`) over the same serialized CoreBluetooth implementation.

## 2. Connection and readiness

`connectAndDiscover` waits for CoreBluetooth powered-on state, connects the selected peripheral, discovers the configured service and characteristics, and verifies:
- Control Point supports Write Request.
- Data supports Notify.
- Protocol Info supports Read.

Connection/discovery has a bounded timeout. A connected peripheral is not yet a ready UDAS session: the caller must read and validate Protocol Info, then call `enableDataNotifications`. That method completes only after CoreBluetooth's notification-state callback reports `isNotifying == true`; CoreBluetooth manages the underlying CCCD operation.

## 3. Serialized operations

- A private serial DispatchQueue owns all CoreBluetooth state and delegate processing.
- Read Protocol Info, Control Point Write Request and notification enablement are queued and executed one at a time.
- Every active GATT operation has a callback timeout.
- A timed-out operation fails queued work and closes the connection rather than starting another procedure against uncertain controller state.
- Notifications are delivered from the CoreBluetooth delegate queue; listeners must be lightweight and must not block.\n- The `async throws` facade resumes Swift continuations from callback results; it does not create a second GATT execution path. Task cancellation does not currently cancel an in-flight CoreBluetooth procedure; explicitly disconnect to terminate the connection.

A Control Point write completion means only that the GATT Write Request completed. It does not mean the remote UDAS request or Operation completed.

## 4. MTU and fragmentation boundary

CoreBluetooth does not expose the negotiated ATT MTU through a supported public API. The adapter therefore exposes `maximumWriteValueLength(for: .withResponse)`, which is the actual write-value payload limit available to the application. It does not mislabel this value as ATT MTU.

The Swift package now provides `IOSUdasBleFragmenter` and `IOSUdasBleFragmentReassembler`. The sender uses this write-value limit directly (rather than inventing an ATT MTU), reserves the 7-octet UDAS fragment header, and enforces connection-scoped non-wrapping Transfer IDs. The receiver bounds allocation, accepts out-of-order fragments and byte-identical duplicates, rejects conflicting overlaps/stale IDs/malformed ranges, and supports timeout/reset. The host still owns logical UDAS frame encoding/decoding and must feed only fully reassembled messages to the protocol decoder.

## 5. Lifecycle and security

Disconnect clears characteristic references, callbacks and queued operations. Reconnect requires a new connection lifecycle and fresh Protocol Info/notification setup.

This GATT adapter does not establish application identity, authorization, link encryption, authenticated pairing or Bonding. Keep `IOSPlatformSecuritySource` separate. CoreBluetooth-only code must not infer Bonding from connection or notification state.

## 6. Automated and physical validation

The iOS CI job compiles and tests the Swift package on macOS. That is source/build evidence only. It does not exercise a real iOS radio or prove compatibility with MCU firmware.

Still required:
- Add a CoreBluetooth transport test seam and deterministic delegate-state tests.\n- Add an end-to-end Swift UDAS session that composes Protocol Info validation, message codec, fragmentation/reassembly, Transaction ID correlation and operation completion semantics.
- Run instrumented tests on supported iOS versions and representative iPhone/iPad hardware.
- Verify permission denial, Bluetooth powered-off transitions, connection/discovery timeout, notification enablement failure, disconnect during an active procedure, background/foreground behavior and reconnect.
- Test sustained notifications and Control Point writes against at least one firmware implementation.
- Integrate the transport with a Swift UDAS protocol/session layer that performs Protocol Info validation and fragmentation/reassembly.

The package provides the transport and BLE fragmentation primitives, but not yet an end-to-end Swift UDAS session, scanning UI, background connection service, automatic reconnect, a Swift application-authentication layer or UDAS Studio.
