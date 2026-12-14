# UDAS Python Reference SDK

This is a platform-independent reference implementation of the generic UDAS data path.

## Scope

- UDAS v1 message header and top-level TLV codec
- Protocol Info v1 parser and baseline compatibility check
- Device Model bootstrap RESPONSE decoding (UTF8_JSON, transaction correlation and size bounds), JSON Schema validation and explicit Capability/Resource indexing
- Schema-driven scalar, object, array and nested TLV value encoding/decoding
- Generic Property Read/Write, Operation Invoke, Response correlation and Event decoding
- Device-side Resource Server dispatch using application-supplied Property/Operation handlers
- Fail-closed resource security policy for trusted BLE link state and application principal/role checks
- Platform-neutral connection security manager with generation-guarded trusted snapshot refresh, disconnect/reconnect isolation, principal revocation and owner-transfer/factory-reset invalidation

It deliberately contains no device-category branches. A new device is integrated by supplying its Device Model and vendor resource Schemas; the same parser, Resource Client and Resource Server are reused. State-versioned Property handlers return an atomic value/version snapshot and perform expected-version comparison atomically in the write handler.

## Install and test

From the repository root:

```bash
python -m pip install -r reference/python/requirements.txt
PYTHONPATH=reference/python python -m unittest discover -s reference/python/tests -v
```

## Minimal usage

Load the same Device Model on either side; application code supplies only resource handlers:

```python
from udas_sdk import DeviceModel, PropertyBinding, ResourceClient, ResourceServer

model = DeviceModel.from_file(
    "device-model.json",
    "schemas/device-model.schema.json",
)

controller = ResourceClient(model)

# Replace these stubs with application behavior. The IDs below must exist in model.
def apply_level(value, expected_version):
    raise NotImplementedError

def run_cycle(arguments, request_token):
    raise NotImplementedError

def trusted_security_context():
    # Supply real BLE-stack and application-session state here.
    raise NotImplementedError

def authorize_bootstrap(context):
    # Apply the selected Base Profile bootstrap access policy.
    raise NotImplementedError

device = ResourceServer(
    model,
    security_context_provider=trusted_security_context,
    bootstrap_authorizer=authorize_bootstrap,
    properties={
        "com.vendor.device.level": PropertyBinding(
            read=lambda: 3,
            write=lambda value, expected_version: apply_level(value, expected_version),
        )
    },
    operations={
        "com.vendor.device.start_cycle": lambda arguments, request_token: run_cycle(arguments, request_token)
    },
)
```

For a state-versioned Property, the read handler returns `PropertyReadResult(value, state_version)`; the write handler returns `PropertyWriteResult(value, state_version)` and must atomically compare the expected version before applying the write. The Resource Server is a generic dispatcher/frame builder: application handlers own side effects, Request Token deduplication, asynchronous Operation lifecycle and any REPLAYABLE Event retention/replay store.

## Deliberate boundaries

The SDK does not implement Android/iOS BLE APIs, security pairing, UI behavior or a product-specific application. The C reference layer provides bounded fragment reassembly. A platform TransportAdapter supplies complete logical messages to DeviceRuntime. Advanced ACK/replay, Event subscription control, operation-status polling and mandatory session handshake are not part of the baseline path.

### DeviceRuntime and TransportAdapter

DeviceRuntime owns one connection lifecycle, bootstraps the Device Model, correlates Transaction IDs, and exposes generic Property Read/Write and Operation Invoke methods. TransportAdapter is a platform-neutral interface; BLE GATT fragmentation/reassembly and MTU negotiation remain the adapter's responsibility.

```python
from udas_sdk import DeviceRuntime, TransportAdapter

# Implement TransportAdapter using the platform's BLE APIs.
transport = MyBleTransportAdapter()
runtime = DeviceRuntime(
    transport,
    model_schema="schemas/device-model.schema.json",
)
model = runtime.connect("peripheral-id")
try:
    temperature = runtime.property_read("org.udas.property.temperature")
finally:
    runtime.disconnect()
```

The transport must deliver complete UDAS logical messages. A successful GATT Write is not a completed UDAS operation. Runtime timeouts do not trigger automatic retries; a timed-out non-idempotent Operation may have an unknown outcome. Event listener registration is local delivery only and does not issue a device-side subscription request. See `docs/32-udas-device-runtime-and-transport-adapter.md` for the full contract.

## Resource security enforcement boundary

The Python Resource Server now includes a fail-closed policy interface:

- `security_context_provider` supplies a `SecurityContext` created by the local BLE adapter and trusted application-session layer. It must never be populated from UDAS request fields, UI claims or remote metadata.
- `ResourceSecurityPolicy` checks link encryption, link authentication, bonding and application authorization independently before invoking Property/Operation handlers.
- `vendor_defined` authorization is denied unless a host-supplied `vendor_authorizer` explicitly allows the resource/action.
- `bootstrap_authorizer` is required for the reserved Device Model bootstrap Property; no bootstrap access is granted when its Profile policy or trusted context is absent.
- Event emission checks the current connection's authorization before producing a protected Event frame. A server instance used for Event delivery should be scoped to the corresponding connection/subscriber.

Example host integration:

```python
from udas_sdk import ResourceSecurityPolicy, SecurityContext

def trusted_context_for_current_connection():
    # Read only from the local Bluetooth stack and trusted app session.
    return SecurityContext(
        link_encrypted=ble_link.is_encrypted(),
        link_authenticated=ble_link.is_authenticated(),
        bonded=ble_link.is_bonded(),
        principal_id=app_session.principal_id,
        roles=frozenset(app_session.roles),
    )

device = ResourceServer(
    model,
    properties=property_handlers,
    operations=operation_handlers,
    security_context_provider=trusted_context_for_current_connection,
    security_policy=ResourceSecurityPolicy(vendor_authorizer=vendor_policy),
    bootstrap_authorizer=lambda context: context.link_encrypted,
)
```

The host must replace the illustrative `ble_link`, `app_session` and `vendor_policy` values with trusted platform integrations. The SDK does not implement SMP pairing, key management, principal authentication or a platform BLE stack. If required context is missing, access is denied.

### Connection-scoped context lifecycle

For long-lived or reconnecting devices, use one `SecurityContextStore` per BLE connection and pass `store.as_provider()` as the `security_context_provider`. The store's direct callable form returns `None` when empty; `as_provider()` instead returns an all-false `SecurityContext`, matching the Kotlin `asProvider()` behavior. It is thread-safe and supports:

- `invalidate()` on disconnect or transport ownership change;
- `bind(context, expected_generation=...)` when a newly authenticated connection is ready;
- generation checks that reject late callbacks from an older connection;
- `revoke_principal(principal_id)` when an application identity is revoked;
- `invalidate_for_ownership_change()` after device ownership transfer.

Do not share one store across unrelated BLE connections. The host must invalidate the store before exposing a replacement connection/session, and must still obtain the underlying link and principal state from trusted platform/application sources.


### Platform security lifecycle manager

Use `PlatformSecurityAdapterManager` when the host manages multiple simultaneous BLE connections. Its source is a callable that receives a connection identifier and returns a trusted `SecurityContext`, or `None` when unavailable:

```python
from udas_sdk import PlatformSecurityAdapterManager, ResourceServer

manager = PlatformSecurityAdapterManager(trusted_context_for_connection)
store = manager.on_connection_established(connection_id)

device = ResourceServer(
    model,
    security_context_provider=manager.provider_for(connection_id),
    properties=property_handlers,
    operations=operation_handlers,
)

# After the local BLE stack or trusted app session reports a security transition:
manager.on_link_security_changed(connection_id)
# On disconnect, revoke, ownership transfer or factory reset:
manager.on_disconnected(connection_id)
manager.on_credential_revoked(principal_id)
manager.on_ownership_changed()
manager.on_factory_reset()
```

The manager invalidates before reading a new snapshot and generation-guards the bind. Credential revocation advances a manager-wide epoch so a snapshot already being read cannot bind the revoked identity afterward. Update the trusted source's underlying identity/credential state before issuing a later refresh. A missing or throwing source fails closed. Each connection must have its own store/provider; do not share one across peers.

## UDAS Integration Package loader (MVP)

The Python SDK can load a .uip archive and expose its validated Device Model. The first implementation includes ZIP path/size checks, manifest Schema validation, artifact size/SHA-256 verification, entrypoint checks, Device Model loading and basic Vendor Extension cross-reference checks.

```python
from udas_sdk import IntegrationPackage, PackageRegistry

# Development only: unsigned packages are rejected unless explicitly enabled.
package = IntegrationPackage.from_file(
    "environment-sensor.uip",
    allow_unsigned=True,
)

# The in-memory registry also requires an explicit unsigned development policy.
registry = PackageRegistry(allow_unsigned=True)
registry.install(package)

model = registry.get(
    "com.example.env-sensor-01",
    "1.0.0",
).device_model

temperature = model.get_resource("org.udas.property.temperature", expected_kind="property")
```

Security and maturity boundaries:

- IntegrationPackage.from_file() defaults to rejecting unsigned packages.
- PackageRegistry() defaults to rejecting unsigned packages, even if a caller loaded one under a development policy.
- Signature files are not cryptographically verified. Packages containing a signature or declaring signature_required are rejected by this MVP.
- PackageRegistry is process-memory only. PersistentPackageRegistry provides SQLite-backed local persistence, side-by-side package versions and explicit activation/rollback. Registry revocation and runtime transport binding remain outside the current implementation.
- A package loading successfully is not evidence of hardware interoperability or certification.

### Persistent package registry and compatibility evaluation

Use the SQLite-backed PersistentPackageRegistry for durable local storage. Package versions coexist; installing a new version does not switch the active version.

    from udas_sdk import IntegrationPackage, PersistentPackageRegistry, evaluate_package_compatibility
    package = IntegrationPackage.from_file("environment-sensor.uip", allow_unsigned=True)
    registry = PersistentPackageRegistry("./udas-package-store", allow_unsigned=True)
    registry.install(package)
    runtime = {
        "sdk_version": "0.1.0", "profile_id": "org.udas.ble",
        "profile_version": "1.0", "protocol_version": "1.0",
        "platform": "windows", "transport": "ble", "firmware_version": "1.2.0",
    }
    result = evaluate_package_compatibility(package, runtime)
    if result["status"] == "COMPATIBLE":
        registry.activate(package.package_id, package.package_version)
    registry.rollback(package.package_id, "1.0.0")

Compatibility outcomes are COMPATIBLE, INCOMPATIBLE, or INDETERMINATE. Missing runtime facts are not treated as a pass. The MVP checks SDK SemVer bounds, exact UDAS profile/protocol versions, declared platform/transport support, required capabilities, and constrained firmware SemVer ranges.

The registry verifies stored archive hashes and revalidates packages on startup. Uninstalling the active version is blocked; activate another installed version first. Orphan archive cleanup and advanced multi-process coordination are not yet provided.

Unsigned package support remains a development-only opt-in. This does not add cryptographic signatures, publisher trust roots, revocation, runtime BLE binding, or hardware interoperability claims.

The Python Runtime/TransportAdapter MVP is documented in `docs/32-udas-device-runtime-and-transport-adapter.md`. It is validated with a Loopback Transport, not with Android/iOS BLE hardware.


### Bind an installed UIP package to a device connection

After installing and selecting a package version, connect through the registry-aware runtime entry point:

```python
from udas_sdk import DeviceRuntime, PersistentPackageRegistry

registry = PersistentPackageRegistry("./udas-package-store", allow_unsigned=True)  # development only
runtime = DeviceRuntime(my_transport, model_schema="schemas/device-model.schema.json")
model = runtime.connect_registered_package(
    "peripheral-id",
    registry,
    "com.example.env-sensor-01",
    "1.0.0",
)
try:
    value = runtime.property_read("org.udas.property.temperature")
finally:
    runtime.disconnect()
```

The selected package must already be installed under the registry's trust policy. The example enables unsigned packages for development only; the current SDK MVP does not yet implement production signature verification. Runtime bootstraps the Device Model from the connected device and requires an exact document match with the selected UIP package before entering READY. A mismatch fails closed and disconnects. Compatibility evaluation is a separate pre-connection responsibility; this binding does not claim real BLE interoperability.


### Device discovery, package resolution and multi-device management

The Python SDK normalizes platform discovery results and resolves them to an explicitly activated compatible UIP version. It does not implement OS BLE scanning itself.

```python
from udas_sdk import DeviceDiscovery, RuntimeManager, PersistentPackageRegistry, DiagnosticTrace

devices = DeviceDiscovery(platform_scanner.scan).scan(timeout=8.0)
registry = PersistentPackageRegistry("./udas-package-store", allow_unsigned=True)  # development only
trace = DiagnosticTrace(capacity=4000, capture_raw=False)
manager = RuntimeManager(
    registry,
    transport_factory=lambda descriptor: platform_transport_factory(descriptor),
    model_schema="schemas/device-model.schema.json",
    sdk_version="0.1.0",
    trace=trace,
)
runtime = manager.connect(devices[0])
value = runtime.property_read("org.udas.property.temperature")
manager.disconnect(devices[0].device_id)
```

The resolver matches the discovered vendor ID and model ID against UIP publisher/product identity, requires an explicitly active package version, and blocks INCOMPATIBLE or INDETERMINATE compatibility results. It never silently selects the newest package. If multiple package IDs match, the host must resolve that ambiguity explicitly.

`DiagnosticTrace` is bounded and does not capture raw payloads unless `capture_raw=True` is explicitly enabled. `TracingTransportAdapter` records complete logical transport frames and lifecycle outcomes. A transport write accepted event is not a UDAS operation completion.

The platform scanner and transport factory remain host responsibilities. Native Android/iOS/Windows BLE scanning, GATT Protocol Info probing, MTU/fragmentation and hardware interoperability are not implemented by this platform-neutral Python layer.


### Python BLE fragmentation primitives

The SDK exports `fragment_message` and `FragmentReassembler` for the 7-octet BLE fragment format. The sender derives the payload size from negotiated ATT MTU; the receiver is bounded, per-direction, timeout-aware and connection-scoped. Create one receiver per connection/direction and call `reset()` on disconnect. See `docs/33-udas-ble-fragmentation-python-reference.md`. This is not a native BLE GATT adapter and does not claim hardware interoperability.


### Asynchronous DeviceRuntime

The SDK exports `AsyncDeviceRuntime`, an asyncio runtime reusing the canonical ResourceClient, Device Model and codec. It supports bootstrap, Property Read/Write, Operation Invoke, Event delivery, transaction correlation, timeout/no-retry and disconnect/security invalidation. It is connection-scoped; create a new instance to reconnect. Async Operation instance tracking and Event subscription/replay control remain future work. See `docs/36-udas-async-device-runtime-reference.md`.

### Asynchronous native transport contract

The SDK also exports `AsyncTransportAdapter` and `AsyncTransportError` for event-driven native APIs. This interface does not make the synchronous `DeviceRuntime` asynchronous; native adapters must not block OS/UI callback threads. See `docs/35-udas-async-transport-contract.md`.

### Python BLE GATT Transport reference

The SDK exports `BleGattProfile` and `BleGattTransportAdapter`. The adapter composes a host-provided synchronous native GATT backend with Protocol Info validation, actual ATT MTU handling, Notify subscription, Control Point Write Request fragmentation and Data notification reassembly. It delivers only complete logical UDAS messages to `DeviceRuntime`.

Official UDAS GATT UUIDs are not yet frozen, so the host must inject approved UUIDs through `BleGattProfile`; the SDK deliberately does not invent them. The backend owns OS permissions, scanning, native callback threading and platform error mapping. Async-native APIs need a serialized worker bridge. See `docs/34-udas-ble-gatt-transport-python-reference.md`. The fake-backend tests do not prove native OS or hardware interoperability.

### Native asynchronous BLE transport (Windows/WinRT, macOS/CoreBluetooth)

\`BleakAsyncTransportAdapter\` implements the Python \`AsyncTransportAdapter\` contract using Bleak. On Windows, Bleak uses the native WinRT BLE backend; on macOS it uses CoreBluetooth. It performs service/characteristic validation, Protocol Info compatibility checks, Notify setup, fragment reassembly and serialized Write Request fragments before handing complete logical messages to \`AsyncDeviceRuntime\`.

\`\`\`python
from udas_sdk import AsyncDeviceRuntime, BleakAsyncTransportAdapter, BleGattProfile

profile = BleGattProfile(
    service_uuid="approved-service-uuid",
    control_point_uuid="approved-control-point-uuid",
    data_uuid="approved-data-uuid",
    protocol_info_uuid="approved-protocol-info-uuid",
)
transport = BleakAsyncTransportAdapter(profile)
runtime = AsyncDeviceRuntime(transport, model_schema="schemas/device-model.schema.json")
\`\`\`

The example UUID strings above are placeholders; inject the UUIDs from the approved UDAS BLE profile. The adapter does not scan or implement UI/permission prompts. Supply a Bleak device address or discovered \`BLEDevice\` as the runtime device ID. Each adapter instance is single-use; create a new instance for reconnect. A GATT Write Response confirms one fragment only, not the UDAS Operation.

Automated tests use a fake Bleak client and do not prove Windows driver, OEM, or physical-device interoperability. See \`docs/39-udas-bleak-async-gatt-transport.md\`.
