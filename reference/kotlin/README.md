# UDAS Kotlin Reference Core

This is an independent Kotlin/JVM implementation of the UDAS wire and schema-value core. It is deliberately platform-neutral so the same protocol code can be reused by an Android BLE adapter without coupling protocol semantics to Android GATT APIs.

## Current scope

- UDAS 1.x 12-octet message header and TLV codec.
- REQUEST / RESPONSE / EVENT / CONTROL structural and message-specific validation.
- Protocol Info v1 parsing.
- Schema-driven Boolean, integer, fixed-point, floating-point, UTF-8, BYTES, nested-object, ARRAY and reserved bootstrap UTF8_JSON value encoding.
- Device Model JSON Schema validation, capability/resource reference validation and bootstrap RESPONSE parsing.
- Generic Property Read/Write, Operation Invoke and Event decoding through a model-driven Kotlin Resource Client.
- Generic Resource Server for Property/Operation dispatch, bootstrap model response and Event emission.
- Fail-closed resource security policy for link encryption, link authentication, Bonding and application authorization, driven by host-supplied trusted context.
- Thread-safe, connection-scoped `SecurityContextStore` with generation-guarded bind, invalidation, principal revocation, owner-transfer invalidation and a fail-closed `ResourceServer` provider.
- Platform-neutral `PlatformSecuritySource` and `PlatformSecurityAdapterManager`: one store per active connection, invalidate-before-refresh, generation-guarded trusted snapshot binding, disconnect/reconnect isolation, principal revocation and global owner-transfer/factory-reset invalidation.
- Bounded BLE fragmenter/reassembler with monotonic Transfer IDs, overlap/range checks, timeout and shared fragmentation-vector tests.
- Platform-neutral Controller/GATT Client Session for connect/discovery, Protocol Info compatibility, MTU-aware fragment writes, notification reassembly and disconnect cleanup.
- Connection-scoped Device/GATT Server Session for Control Point reassembly, generic Resource Server dispatch, Protocol Info reads, Data notifications and Event emission.
- Shared message, Protocol Info, value-encoding and fragmentation golden vectors plus client/server/session round-trip tests.

The implementation includes generic Kotlin Resource Client/Server interfaces and platform-neutral security lifecycle coordination. It does not include concrete Android BluetoothGatt or iOS CoreBluetooth Client/Server adapters, firmware SMP integration, or production application identity/credential providers. Those remain platform integration tasks.

## Run tests

From the repository root:

```bash
mvn -f reference/kotlin/pom.xml test
```

The parity suite reads the repository's shared files under `tests/vectors/`, `schemas/` and `examples/`. It does not maintain a second copy of the protocol vectors.

## Design boundary

The Kotlin implementation must remain device-category agnostic. New device categories are described by Device Model / VES schemas and must not add product-specific parsing branches to this module.

## Handler obligations

- For a `state_versioned` Property, `read` must return `PropertyReadResult(value, stateVersion)` from one atomic snapshot. `write` receives the optional expected version and must atomically compare-and-apply; return `PropertyWriteResult(value, newStateVersion)` from that same commit.
- If an Operation declares `request_token_required`, the handler receives the 128-bit token. Deduplication and parameter-consistency behavior are implemented by the Operation handler according to its declared idempotency contract; the generic dispatcher does not invent global deduplication semantics.
- Async Operation handlers return `OperationAccepted(instanceId)`; later progress/completion is emitted as Event/Property data associated with that instance. Property handlers remain synchronous at the protocol resource layer.
- Security context must come from the platform adapter/trusted application session. Create a `PlatformSecurityAdapterManager` with a trusted `PlatformSecuritySource`; call `onConnectionEstablished(connectionId)` for each new transport connection and pass `manager.providerFor(connectionId)` (or the connection store's `asProvider()`) to `ResourceServer`. Call `onLinkSecurityChanged` / `onPrincipalAuthenticated` after updating the trusted source; call `onDisconnected`, `onCredentialRevoked`, `onOwnershipChanged` and `onFactoryReset` for their corresponding lifecycle transitions. A missing/throwing source fails closed. The manager does not discover BLE state or cancel in-flight handlers.
- A `PlatformSecuritySource` must only read local trusted BLE-stack and application identity state. It must not accept UDAS wire claims or UI-provided security flags. Update the underlying trusted identity state before invoking ownership/revocation lifecycle callbacks. Credential revocation advances a manager-wide revocation epoch so a source read already in flight cannot bind the revoked identity afterward.

The GATT host must call `UdasGattSession.tick()` or `UdasGattServerSession.tick()` periodically so idle partial transfers are expired even when no later fragment arrives, and must close the corresponding session on disconnect.
