# UDAS Platform Security Adapter Contract

**Document:** UDAS-PSAC  
**Version:** 0.1.0-draft.1  
**Status:** Platform integration contract — Public Review  
**Audience:** Android/iOS Controller SDK authors, device firmware vendors, BLE stack integrators and security reviewers

## 1. Purpose and boundary

This contract defines the platform-neutral boundary between a UDAS implementation and the local platform security facilities that establish BLE link state and application identity.

It does not define pairing, SMP procedures, cryptographic algorithms, credential formats or platform APIs. It does not add fields to UDAS wire messages.

The implementation is split into three responsibilities:

1. **Platform Security Adapter (PSA):** obtains trustworthy, current connection and security facts from the local BLE stack and trusted application identity/session subsystem.
2. **UDAS security runtime:** converts those facts into a connection-scoped `SecurityContext`, stores/invalidate it, and evaluates the Resource's four security declarations through `ResourceSecurityPolicy`.
3. **Generic Resource Dispatcher:** invokes a Property/Operation handler or delivers an Event only after the policy permits the action.

A device or Controller MUST NOT trust security claims carried in UDAS request fields, Device Model data, application UI state, or arbitrary caller-supplied metadata.

## 2. Trust model and normalized context

The adapter MUST provide the following normalized facts, or an explicit unavailable/unknown result:

| Normalized fact | Meaning | Trusted source |
|---|---|---|
| `link_encrypted` | Current connection has link encryption | Local BLE stack / platform connection state |
| `link_authenticated` | Current link satisfies the Profile's authenticated-peer requirement | Local BLE stack security result; do not infer from encryption |
| `bonded` | Current peer has a valid bond according to the local stack | Local bond store / BLE stack |
| `principal_id` | Authenticated application principal, if any | Trusted application identity/session subsystem |
| `roles` | Current application roles/claims | Trusted authorization subsystem |
| `credential_state` | Valid, expired, revoked, unavailable or not authenticated | Trusted credential/session subsystem |
| `connection_generation` | Monotonic generation for this connection lifecycle | Local adapter/runtime; never remote supplied |

Unknown is not equivalent to true. If a Resource requires a fact that the adapter cannot establish, the corresponding check MUST fail closed.

The normalized context is an internal SDK/runtime object. It is not a UDAS wire structure and MUST NOT be serialized as proof of security to a peer.

## 3. Platform-neutral adapter contract

An implementation MAY use callbacks, futures, actors, delegates or polling internally. Its externally observable behavior MUST provide equivalents of these operations:

| Operation | Required behavior |
|---|---|
| `on_connection_established(connection_id)` | Create a fresh connection generation and an initially unauthorised context; do not copy a previous connection's context |
| `on_link_security_changed(connection_id)` | Invalidate the old context first; obtain a fresh snapshot from the local stack; bind only after validation |
| `on_principal_authenticated(connection_id, principal)` | Resolve principal and roles from the trusted identity subsystem; bind a context only for the current connection generation |
| `on_credential_revoked(principal_id)` | Invalidate every active connection context associated with that principal |
| `on_disconnected(connection_id)` | Invalidate context and pending authorization state before connection resources are released |
| `on_owner_changed(device_id)` | Invalidate contexts and authorization state affected by the ownership change |
| `on_factory_reset(device_id)` | Invalidate all transient and persistent identity bindings required by the product's reset policy |
| `snapshot_for_request(connection_id)` | Return a current immutable context snapshot, or unavailable; never fabricate missing facts |

These are semantic operations, not mandated programming-language method names.

### 3.1 Bind and invalidation ordering

For every security-relevant transition, the adapter/runtime MUST:

1. Invalidate the previous context and advance the connection generation.
2. Prevent new protected requests from observing the previous context.
3. Read current link state from the local stack and current principal/credential state from the trusted identity subsystem.
4. Validate that the snapshot belongs to the current connection generation.
5. Bind the new context only if all required source data is valid.
6. Otherwise leave the connection without an authorised context.

A late asynchronous callback from an older generation MUST NOT restore a context invalidated by disconnect, reconnect, credential revocation, ownership change or factory reset. Global lifecycle transitions MUST advance a manager/session epoch (or provide equivalent serialization) before invalidating active stores, including when a trusted source read is still in flight. Implementations SHOULD use generation-guarded binding equivalent to Python `SecurityContextStore.bind(..., expected_generation=...)`.

A reconnect is a new security lifecycle even if the peer address, device identity or application principal appears unchanged.

## 4. Request-time enforcement sequence

For each protected Property Read/Write, Operation Invoke and Event subscription/delivery, the runtime MUST follow this order:

1. Identify the active connection and Resource/action.
2. Obtain a current connection-scoped trusted context.
3. Check `link_encryption`, `link_authentication` and `bonding` independently against the Resource declaration.
4. Check `application_authorization` against the current principal, roles, credential state, Resource and action.
5. Dispatch to the handler or deliver the Event only if every required check passes.
6. Otherwise return the applicable registered error when a UDAS response is safe, and perform no protected handler side effect or data disclosure.

A context snapshot MUST be immutable for the duration of one authorization decision. Implementations MUST define how security changes are serialized against request dispatch; a stale snapshot MUST NOT authorize a request that begins after invalidation has taken effect.

### 4.1 In-flight operations

Invalidating a context prevents subsequent authorization checks; it does not automatically stop a handler that is already running.

For Operations with safety-relevant or irreversible side effects, the device implementation MUST provide an explicit policy for revocation racing with an in-flight Operation. Depending on the operation, this MAY require:
- serialized authorization and dispatch under a connection/operation lock;
- cancellation propagated to the application handler;
- an authorization lease checked at defined commit points; or
- a documented rule that already-committed effects cannot be rolled back.

The implementation MUST NOT claim that context invalidation cancels an already-dispatched operation. A Controller timeout or disconnect is not proof of device-side cancellation.

## 5. Platform integration guidance

### 5.1 Android

An Android adapter SHOULD combine:
- connection lifecycle and GATT callbacks from the Android BLE API;
- bond information and security outcomes exposed by the OS/device stack;
- application authentication and credential state from the app's trusted identity/session layer.

The adapter MUST NOT assume that every Android release, chipset or vendor stack exposes every low-level SMP property in the same way. If authenticated-link status cannot be reliably established, report it as unavailable rather than deriving it from an encrypted connection. UI state and remote peer claims are not trusted inputs.

### 5.2 iOS

An iOS adapter SHOULD combine:
- CoreBluetooth connection and peripheral lifecycle callbacks;
- pairing/trust evidence actually exposed by the supported OS/API contract;
- application identity, principal and credential state from the app's trusted session layer.

The adapter MUST NOT claim that CoreBluetooth exposes every underlying SMP flag. Where the OS does not expose a distinct authenticated-link or bonding fact, the adapter MUST represent that limitation explicitly. It MUST NOT synthesize a positive value from encryption or from a successful GATT connection.

### 5.3 Embedded firmware

A firmware adapter MUST obtain encryption, authentication and bonding state from the local BLE host/controller/SMP stack's connection object or an equivalently trusted stack API. It MUST bind the result to the exact live connection handle and generation.

Firmware MUST NOT accept these facts from a mobile UI, a UDAS packet, a vendor extension package or an application command. Application principal and role decisions MUST come from the device's trusted identity/authorization subsystem, not from BLE bonding alone.

## 6. Error mapping and privacy

Use the Core Security Error Registry mappings:
- `0x0401 ENCRYPTION_REQUIRED`
- `0x0402 AUTHENTICATION_REQUIRED`
- `0x0403 AUTHORIZATION_DENIED`
- `0x0404 CREDENTIAL_EXPIRED`
- `0x0406 BONDING_REQUIRED`

A local platform failure before a valid UDAS session exists MUST remain a local transport/platform error, not a fabricated peer response.

Logs SHOULD record the connection generation, decision category and policy result, but MUST NOT record bearer tokens, secrets, raw credentials or sensitive resource values. Principal identifiers SHOULD be pseudonymized or access-controlled in production logs.

## 7. Conformance vectors

Every adapter implementation MUST exercise at least these cases against the same shared test harness or equivalent deterministic tests:

| ID | Transition / condition | Expected result |
|---|---|---|
| PSA-001 | New connection, no security facts yet | No protected context is available |
| PSA-002 | Encrypted link, authentication unknown | Encryption may pass; authentication requirement fails closed |
| PSA-003 | Authenticated link, no bond where bond is required | Reject with 0x0406 |
| PSA-004 | Link security upgraded during an active connection | Old context invalidated before new context is bound |
| PSA-005 | Disconnect followed by reconnect | New generation; old context cannot authorize |
| PSA-006 | Delayed callback from previous generation | Stale bind rejected |
| PSA-007 | Active principal credential revoked | All matching contexts invalidated; subsequent access denied |
| PSA-008 | Ownership transfer | Affected contexts invalidated; old owner cannot rebind |
| PSA-009 | Platform cannot expose a required security fact | Unknown treated as unsatisfied |
| PSA-010 | UDAS request claims encryption/bonding | Claim ignored; local adapter state is authoritative |
| PSA-011 | Event authorization revoked | Protected Event delivery stops |
| PSA-012 | Revocation races with in-flight dangerous Operation | Documented serialization/cancellation/commit policy is enforced |
| PSA-013 | Credential revoked while principal snapshot is still being read | Late snapshot bind is rejected; connection remains unauthorised |

A conformance report MUST identify OS/firmware version, BLE stack/chipset, adapter version, identity subsystem version, tested security transitions and observed results.

## 8. Shared machine-readable vectors

The shared platform-neutral cases are published in [`tests/vectors/platform-security-adapter.json`](../tests/vectors/platform-security-adapter.json). The evidence index in [`tests/vectors/platform-security-adapter-coverage.json`](../tests/vectors/platform-security-adapter-coverage.json) maps every vector to Python, Kotlin, Android, iOS and C-firmware evidence. `tools/validate_platform_security_coverage.py` checks that all 13 vector IDs are represented for all five targets and that each evidence file/marker exists; CI runs this check. This validator is an evidence-index integrity check, not a test runner and not proof that every target implements the full adapter lifecycle. The matrix distinguishes automated behavior tests, source-mapping tests, shared-core tests, host-contract-only requirements, platform limitations and adapter-scope exclusions. In particular, the portable C reference does not implement a connection lifecycle manager, and CoreBluetooth cannot establish Bonding through a supported public API.

## 9. Implementation checklist

- [ ] One security context store per live connection; never shared across unrelated peers.
- [ ] Connection generation advances on disconnect/reconnect and security-relevant invalidation.
- [ ] Link encryption, authentication and bonding are separate facts.
- [ ] Principal and roles come from a trusted identity subsystem.
- [ ] Unknown or unavailable required facts fail closed.
- [ ] Every protected resource action is checked before handler dispatch/data delivery.
- [ ] Revocation, logout, owner transfer and factory reset invalidate affected contexts.
- [ ] Stale asynchronous callbacks cannot rebind an old generation.
- [ ] In-flight Operation race behavior is explicitly defined.
- [ ] Shared conformance vectors pass on the actual platform/firmware.
- [ ] Hardware and independent security review evidence is attached.

## 10. Relationship to existing UDAS contracts

This document complements [UDAS Security Requirements](10-security.md) and the [Security Implementation Contract](26-security-implementation-contract.md). It defines the platform-to-runtime trust boundary; it does not replace the Core Protocol, BLE Profile, Resource Model or VES.

The Python `SecurityContextStore` and Python/Kotlin `ResourceSecurityPolicy` implementations provide reference lifecycle and enforcement primitives. They do not implement Android BluetoothGatt, iOS CoreBluetooth, a firmware SMP stack, application login, or production credential management.

A passing SDK unit test or CI workflow is evidence of reference behavior only. Platform certification and UDAS release readiness still require representative hardware, independent Controller/device implementations and security review.


## 11. Kotlin platform-neutral lifecycle coordinator

The Kotlin reference core provides `PlatformSecuritySource` and `PlatformSecurityAdapterManager` as a reusable implementation of the lifecycle boundary in Section 3.

- `PlatformSecuritySource.snapshot(connectionId)` is the only platform-specific input. It returns a normalized trusted `SecurityContext`, or null when the facts are unavailable. Exceptions are treated as unavailable.
- `onConnectionEstablished` creates a fresh, initially unauthorised `SecurityContextStore` for that connection. A repeated connection identifier replaces and invalidates the prior store.
- `onLinkSecurityChanged` and `onPrincipalAuthenticated` invalidate first, then obtain a fresh source snapshot and bind it only with the generation observed after invalidation.
- A delayed source callback cannot rebind after disconnect, replacement connection, or another invalidation; generation mismatch is rejected. Credential revocation also advances a manager-wide revocation epoch, including when the matching principal has not yet been bound because a trusted source read is still in flight.
- `onDisconnected` invalidates before removing the store. Providers retained by old session objects therefore remain fail-closed.
- `onCredentialRevoked` advances the manager epoch and invalidates all stores whose current principal matches. Ownership change and factory reset also advance that epoch before invalidating all active stores, so a trusted source read already in flight cannot bind a pre-transition principal after either event.
- The manager does not own BLE APIs, discover pairing state, authenticate users, or cancel in-flight Resource handlers. The host MUST update its trusted identity/credential source before requesting a refresh after ownership or credential changes.

This Kotlin coordinator is platform-neutral reference code, not a concrete Android/iOS/firmware adapter. Platform-specific source implementations and representative hardware tests remain required.


## 12. Python platform-neutral lifecycle coordinator

The Python reference SDK provides `PlatformSecurityAdapterManager` with the same lifecycle semantics as the Kotlin implementation:

- The source is a callable receiving a connection identifier and returning a trusted `SecurityContext` or `None`.
- Each active connection receives a distinct `SecurityContextStore`; repeated connection establishment replaces and invalidates the previous store.
- Link-security and principal-authentication refreshes invalidate first, obtain a new trusted snapshot and generation-guard the bind.
- Disconnect invalidates the store before removing it. Previously retained providers remain fail-closed.
- Credential revocation advances a manager-wide epoch, preventing any source read already in flight from binding after the revocation event; currently bound matching principals are invalidated.
- Ownership change and factory reset also advance the same manager-wide epoch before invalidating every active connection store. This prevents a source snapshot captured under the previous owner/reset state from binding after the transition.
- Source exceptions and unavailable snapshots remain fail-closed.

The Python and Kotlin managers are platform-neutral reference implementations. A production platform adapter still must supply facts from its local BLE stack and trusted application identity subsystem, and must update that source before requesting a refresh after a credential or ownership change.


### PSA-013 — Revocation before a principal snapshot is bound

When a trusted source read is already in progress but no principal context has been bound, a credential-revocation event MUST prevent that pending snapshot from binding if it returns the revoked principal afterward. The adapter/runtime MUST invalidate the pending bind using a manager/session epoch or equivalent synchronization. The connection remains without an authorised context until a fresh post-revocation snapshot is obtained.


## 13. Android BLE source adapter reference

The repository now includes an Android-facing source set at `reference/android/`:

- `AndroidGattConnectionRegistry` resolves a live connection identifier to the locally registered `BluetoothDevice`; the mapping must not be populated from UDAS peer claims.
- `AndroidPlatformSecuritySource` reads Bonding from `BluetoothDevice.bondState == BOND_BONDED`.
- `AndroidTrustedPrincipalProvider` supplies the authenticated application principal and roles from the app's trusted session/credential subsystem.
- `AndroidTrustedLinkSecurityProvider` supplies per-connection encryption/authentication facts only where the Android/firmware integration has trustworthy evidence. Missing facts map to false; the adapter does not infer encryption/authentication from Bonding, GATT connection success, or pairing UI.
- `AndroidUdasSecurityLifecycle` bridges Android connection and identity callbacks into the platform-neutral manager.

Android's public Bluetooth APIs do not expose a uniform per-connection SMP encryption/authentication API across OS versions and vendor stacks. Therefore this source set is an integration adapter with explicit trusted evidence providers, not a claim that all Android devices expose those flags. It is not yet Android-SDK compiled or hardware-conformance tested. iOS and firmware source adapters remain future work.


## 14. iOS CoreBluetooth source adapter reference

The repository includes a Swift package at `reference/ios/` that provides an iOS-facing trusted snapshot source:

- `IOSGattConnectionRegistry` maps app-generated opaque connection identifiers to locally registered CoreBluetooth peripheral handles. Registry entries must be created and removed by the app's CoreBluetooth connection lifecycle, never from UDAS peer data.
- `IOSTrustedPrincipalProviding` supplies the application principal and roles from the trusted login/session/credential subsystem.
- `IOSTrustedLinkSecurityProviding` is an optional integration hook. It may return encryption/authentication facts only when the host has trustworthy evidence bound to the exact live connection.
- `IOSPlatformSecuritySource` normalizes the facts into the UDAS security dimensions. Missing link facts and principal data remain false/empty; no security fact is inferred from a successful CoreBluetooth connection.

CoreBluetooth does not expose a supported public API for independently reading all per-peripheral SMP security facts. This adapter therefore always reports `bonded=false`; it does not infer encryption or authenticated pairing from `CBPeripheral.state`, a connection callback or UI state. A Resource requiring Bonding cannot be treated as satisfied by this CoreBluetooth-only source. Products must supply trustworthy evidence through an explicitly supported integration or leave that requirement unsatisfied.

The Swift package is tested on macOS with Swift Package Manager so the CoreBluetooth source can be compiled and unit-tested in CI. This validates source-level mapping and fail-closed behavior, not iOS device runtime, real SMP evidence or physical-device interoperability. The package returns a normalized Swift snapshot; a host application must bridge it to its UDAS runtime and preserve the generation/revocation semantics in Sections 3 and 11. No Kotlin/Swift bridge is claimed by this package.


## 15. Portable C firmware adapter reference

The repository includes a portable C99 reference boundary in `reference/c/src/udas_platform_security.h` and `udas_platform_security.c`.

The firmware integration supplies callbacks for:

- encryption, authenticated-link and Bonding facts from the local BLE host/controller/SMP connection object;
- principal authentication and credential validity from the device's trusted identity subsystem;
- the current connection generation.

The adapter reads the connection generation both before and after collecting security facts and rejects a snapshot if the generation changed during collection. It then evaluates the four Resource security dimensions independently. It maps missing source data to a local source-unavailable result and maps policy failures to the registered UDAS security results, including the distinct Bonding-required result.

Every authorization decision requires a generation-current callback, even when the Resource does not require application authorization; stale snapshots are denied before policy evaluation. The application authorizer also receives the connection handle and captured generation. Firmware MUST ensure the generation remains current through the dispatch/commit boundary, either by serializing security transitions against protected dispatch or by revalidating generation in the handler. The principal ID returned by the source MUST remain valid and immutable for the request decision. Snapshot collection alone does not provide locking, cancellation or lifetime management.

The C implementation is a portable reference adapter, not a BLE stack driver, SMP implementation, cryptographic module, credential store or complete Resource dispatcher. Its deterministic host tests validate the boundary and failure mapping only. They do not claim MCU-target compilation, RTOS integration, hardware security validation or physical BLE interoperability.
