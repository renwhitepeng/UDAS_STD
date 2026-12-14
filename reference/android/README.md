# UDAS Android BLE Security Adapter

This source set bridges a live Android GATT connection and the trusted application session into the platform-neutral UDAS security manager.

## Integration

- Register each active connection in InMemoryAndroidGattConnectionRegistry (or an application-owned AndroidGattConnectionRegistry implementation). Use an app-generated opaque connection ID. Register the BluetoothDevice when the GATT connection is established and unregister it before calling onDisconnected.
- Supply AndroidTrustedPrincipalProvider from the authenticated application session and credential subsystem.
- Supply AndroidTrustedLinkSecurityProvider only when the Android/firmware integration has trustworthy per-connection SMP encryption and authentication evidence.
- Instantiate AndroidPlatformSecuritySource and pass it to PlatformSecurityAdapterManager from the Kotlin reference core.
- Route GATT connect/disconnect and trusted identity/link-security transitions through AndroidUdasSecurityLifecycle.

## Security limitations

Android public Bluetooth APIs expose BluetoothDevice.bondState, which can report local bonding. They do not provide a uniform public API for live LE SMP encryption and authenticated-pairing flags across Android versions, controllers and vendor stacks. This adapter therefore does not infer encryption or authentication from BOND_BONDED, a successful GATT connection, pairing UI, or a UDAS message. Missing or unknown evidence maps to false, so protected resources fail closed.

The principal provider must be backed by the trusted application login/session/credential system, never a screen field or peer-supplied claim. Update provider state before invoking lifecycle methods. On disconnect, remove the connection from the registry before invoking onDisconnected.

## Build

This is a standalone Android library module. It compiles the Android adapter together with the shared platform-neutral Kotlin core sources; Android framework dependencies remain outside `reference/kotlin`.

Requirements: JDK 17, Android SDK platform 36, Gradle 8.13. From the repository root:

```bash
sdkmanager "platforms;android-36" "build-tools;36.0.0"
gradle -p reference/android testDebugUnitTest assembleDebug
```

The GitHub Actions workflow runs Android local unit tests and assembles the library independently from the Maven JVM parity suite.

## Build status

The module, local unit tests and CI test/build gate are configured. Passing local tests validates adapter mapping and lifecycle behavior against mocked Android framework objects; it does not validate real Bluetooth controller state, SMP evidence quality, OEM-specific behavior, or physical-device interoperability. Those remain required before production use.

## Native BLE GATT transport

`AndroidUdasGattIo` implements the shared Kotlin `UdasGattIo` contract using Android `BluetoothGatt`. Supply an application-selected `BluetoothDevice` and an `AndroidUdasGattProfile` containing the approved UUIDs, then compose it with `UdasGattSession`.

The adapter serializes GATT procedures on the main looper, validates required characteristic properties, negotiates MTU with a safe MTU-23 fallback, and waits for CCCD write acknowledgement before the session becomes READY. It does not scan, request permissions, reconnect automatically, or assign official UDAS UUIDs. GATT Write Response still confirms only a fragment write, not UDAS Operation completion.

See [UDAS Native Android BLE GATT Adapter](../../docs/37-udas-native-android-ble-gatt-adapter.md). Hardware and OEM interoperability testing remains outstanding.
