# UDAS iOS CoreBluetooth Security Adapter

This Swift package provides an iOS-facing trusted security snapshot source. It is deliberately separate from the platform-neutral Kotlin/Python runtime.

## Integration

1. Generate an opaque connection ID in the application when a CoreBluetooth connection is established.
2. Register a CoreBluetoothPeripheralHandle(peripheral) in IOSGattConnectionRegistry from the app's CoreBluetooth delegate lifecycle.
3. Supply IOSTrustedPrincipalProviding from the authenticated application session and credential subsystem.
4. Supply IOSTrustedLinkSecurityProviding only when the integration has trustworthy per-connection link evidence. Do not infer encryption/authentication from a connected peripheral or pairing UI.
5. Create one IOSPlatformSecurityAdapterManager for the source and call onConnectionEstablished for each live connection. Use onLinkSecurityChanged/onPrincipalAuthenticated to invalidate then refresh; call onCredentialRevoked, onOwnershipChanged and onFactoryReset for their respective lifecycle events. Call onDisconnected and unregister the connection on disconnect.

## iOS security visibility limits

CoreBluetooth does not provide a supported public API that exposes all per-peripheral SMP facts as independent values. In particular, this adapter does not infer:

- link encryption from CBPeripheral.state == .connected;
- authenticated pairing from encryption or UI state;
- Bonding from a successful connection.

Accordingly, the normalized bonded value is always false in this adapter. Link encryption/authentication default to false unless a separate trusted provider supplies evidence. Resources requiring unavailable facts remain inaccessible (fail closed). This may mean that a product cannot satisfy a UDAS Resource's Bonding requirement using CoreBluetooth-only evidence; do not weaken the Resource policy to hide that limitation.

## Build and tests

Requirements: macOS with Swift 5.9 or later and Xcode command-line tools.

```bash
swift test --package-path reference/ios
```

GitHub Actions runs this Swift package test on macOS. Tests cover connection registry isolation, unknown connection handling, fail-closed link facts, explicit trusted facts, non-inference of Bonding, injected GATT UUID profiles, error descriptions, BLE fragmentation/reassembly, out-of-order and duplicate fragments, conflicting overlaps, timeout and Transfer ID exhaustion.

## Scope and limitations

This package provides the iOS-side fact collection boundary, normalized snapshot, per-connection generation-guarded store and lifecycle manager. The manager mirrors the Kotlin/Python invalidation, stale-bind rejection and pre-bind credential-revocation epoch behavior. It does not implement a Kotlin/Swift language bridge, application authentication, SMP or the UDAS Resource dispatcher. The host application must bridge the normalized snapshot into its UDAS runtime and preserve generation validation through the protected dispatch/commit boundary.

CI tests validate Swift source behavior on macOS; they do not establish real iOS device pairing state, controller-level SMP evidence, or physical-device interoperability.

## Native CoreBluetooth GATT transport

`IOSUdasGattTransport` is the native iOS GATT transport boundary. Supply a selected `CBPeripheral` and an `IOSUdasGattProfile` with the approved UUIDs. It serializes CoreBluetooth procedures on a private queue, validates the required characteristic properties, waits for notification-state confirmation, and bounds connection/GATT callback waits.

CoreBluetooth does not expose negotiated ATT MTU. Use `maximumWriteValueLengthWithResponse` as the write payload limit; do not treat it as an ATT MTU. The package includes connection-scoped `IOSUdasBleFragmenter` and `IOSUdasBleFragmentReassembler` primitives. They use the maximum write payload, enforce non-wrapping Transfer IDs, and validate/reassemble bounded notifications. Protocol Info validation and logical message codec remain the responsibility of the Swift protocol/session layer.

The transport exposes callback and Swift Concurrency (`async throws`) APIs over one serialized implementation. Task cancellation does not yet cancel an in-flight CoreBluetooth procedure; explicitly disconnect to terminate it. The transport does not scan, request permissions, reconnect automatically, infer security facts or establish Bonding. See [UDAS Native iOS CoreBluetooth GATT Adapter](../../docs/38-udas-native-ios-corebluetooth-gatt-adapter.md). Real-device interoperability is not yet verified.
