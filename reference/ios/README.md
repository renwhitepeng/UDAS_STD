# UDAS iOS CoreBluetooth Security Adapter

This Swift package provides an iOS-facing trusted security snapshot source. It is deliberately separate from the platform-neutral Kotlin/Python runtime.

## Integration

1. Generate an opaque connection ID in the application when a CoreBluetooth connection is established.
2. Register a CoreBluetoothPeripheralHandle(peripheral) in IOSGattConnectionRegistry from the app's CoreBluetooth delegate lifecycle.
3. Supply IOSTrustedPrincipalProviding from the authenticated application session and credential subsystem.
4. Supply IOSTrustedLinkSecurityProviding only when the integration has trustworthy per-connection link evidence. Do not infer encryption/authentication from a connected peripheral or pairing UI.
5. Obtain a fresh snapshot after relevant security or identity transitions. Unregister the connection before treating it as disconnected, and ensure the host runtime invalidates its prior generation before refresh.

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

GitHub Actions runs this Swift package test on macOS. Tests cover connection registry isolation, unknown connection handling, fail-closed link facts, explicit trusted facts and the non-inference of Bonding.

## Scope and limitations

This package provides the iOS-side fact collection boundary and normalized snapshot only. It does not implement a Kotlin/Swift language bridge, application authentication, SMP, or the platform-neutral security manager itself. The host application must connect snapshots to its UDAS runtime with the same generation-guarded invalidation and revocation semantics defined in the Platform Security Adapter Contract.

CI tests validate Swift source behavior on macOS; they do not establish real iOS device pairing state, controller-level SMP evidence, or physical-device interoperability.
