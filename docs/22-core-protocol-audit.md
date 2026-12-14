# UDAS Core Protocol Audit

> Version: 0.4.0-draft.12  
> Status: Active engineering audit — not a protocol freeze  
> Last reviewed: 2026-12-14

## 1. Purpose and scope

This audit checks whether the UDAS core specification, BLE transport definition, registries, Device Model/VES schemas, reference implementations and tests describe one minimal, implementable device communication standard.

The governing rule is: **UDAS standardizes transport, framing, generic resource interaction and data semantics. Device business capabilities remain in the Device Model and Vendor Extension Schema (VES), not in a growing catalogue of business CONTROL opcodes.**

A finding is P0 only when its absence prevents two independent implementations from completing the Base Profile resource path. Optional reliability, pagination, operation lifecycle and session mechanisms must not be promoted into the Base Profile without a demonstrated cross-device requirement.

## 2. Executive assessment

The minimum architecture is represented in documentation and executable reference code:

1. Read Protocol Info and verify Base Profile compatibility.
2. Read the reserved `org.udas.core.device_model` Property through ordinary REQUEST/RESPONSE.
3. Parse and validate the returned Device Model.
4. Use one generic Property / Operation / Event resource client.
5. On the device, dispatch the same generic resource requests to application-supplied handlers.
6. Use VES to describe manufacturer-specific capabilities and resource schemas without changing the protocol parser.

The C reference layer provides structural message decoding, Protocol Info parsing and bounded BLE fragment reassembly. The Python reference SDK provides Device Model bootstrap parsing, schema-driven value encoding/decoding, a generic Resource Client and a generic device-side Resource Server.

**The Base Profile reference path is implemented and CI-tested, but UDAS is not ready to freeze.** Independent language implementations, Android/iOS BLE adapters, UUID ownership/allocation, real-device interoperability, measured MCU/mobile resource limits and final security review remain open.

## 3. Current audit findings

### CPA-001 — CONTROL opcode lifecycle and correlation

- **Severity:** P2 — optional Profile work.
- **Current decision:** Base Profile resource discovery and resource interaction do not require business CONTROL opcodes. Capability discovery uses the bootstrap Property. Operation status is represented by the Operation resource and/or its declared Events.
- `SESSION_HELLO`, `SESSION_ACCEPT` and `SESSION_REJECT` remain optional and are used only when a Profile cannot establish compatibility from Protocol Info. These base handshake opcodes use Transaction ID zero.
- No business or advanced CONTROL opcodes are currently allocated. The former candidates `CAPABILITY_READ/DATA`, `OPERATION_STATUS`, `EVENT_ACK/REPLAY`, `FLOW_CONTROL` and `SESSION_CLOSE` have been withdrawn; values 0x0004–0x000A are unassigned.
- Any future CONTROL extension must define its complete wire schema and opcode-specific correlation before allocation; generic decoders must not invent a blanket Transaction ID rule.
- **Status:** Deferred from Base Profile. Any future Profile that uses a CONTROL opcode must define its complete request/response schema, correlation, errors, duplicate behavior and timeout before implementation.

### CPA-002 — Message framing and structural validation

- **Severity:** P1 — baseline implementation coverage.
- The C decoder validates Protocol Major 1, the 12-octet base header, reserved/flag bits, exact payload length, Message Type, Transaction ID rules for REQUEST/RESPONSE/EVENT, TLV boundaries, standard-field placement, standard-field uniqueness, unknown Critical fields and the single U16 CONTROL_OPCODE requirement. Known Session handshake opcodes require Transaction ID zero; other CONTROL correlation remains opcode-specific.
- The C decoder intentionally remains a structural framing layer; it does not parse a loaded Device Model or validate every resource-specific required field.
- The Python SDK validates message-specific required fields, response status/error envelopes, resource schemas, nested TLV values and request/response correlation.
- **Status:** Structural C path and schema-aware Python path implemented and CI-tested. A second independent schema-aware implementation must still pass the same value vectors.

### CPA-003 — Event identity, ordering and acknowledgement

- **Severity:** P2 — optional reliable-Event Profile.
- Baseline Event identity is its Event Resource ID. An Event that declares `SEQUENCED` or `REPLAYABLE` reliability must declare its sequence scope and carry the required sequence metadata. BEST_EFFORT Events MUST NOT carry EVENT_SEQUENCE or EVENT_EPOCH.
- A separate global EVENT_STREAM_ID is not required for the Base Profile. If a future device needs multiple independently acknowledged streams under one Event Resource, that Profile must define the additional identity and replay contract.
- No EVENT_ACK or EVENT_REPLAY opcode is currently allocated. Any future reliable-Event extension must define its complete sequence, acknowledgement, replay and recovery contract before allocating fields or opcodes.
- **Status:** Baseline Event behavior implemented in the Python SDK; reliable delivery/replay deferred without a current CONTROL allocation.

### CPA-004 — Device Model discovery and pagination

- **Severity:** P2 — optional large-model extension.
- Every Base Profile device must expose the read-only bootstrap Property `org.udas.core.device_model`.
- The Property is read through the generic Property Read path. Its value is a UTF8_JSON root value; the current proposal bounds the JSON document to 4000 octets and the logical message to 4096 octets.
- The returned model explicitly associates resources with capabilities through `capability_refs`. The bootstrap Property is not repeated inside the returned model.
- Baseline discovery returns one complete model document. Pagination, cursor, snapshot and digest fields are not required unless measured model size proves the single-document limit insufficient.
- **Status:** Bootstrap wire path, Python parser and device-side server implemented and CI-tested; real GATT/hardware size validation remains.

### CPA-005 — BLE fragmentation and bounded reassembly

- **Severity:** P1 — hardware parameter validation.
- The 7-octet fragment header and START/END, Transfer ID, Total Length and Offset semantics are defined in `docs/19-ble-fragmentation.md`.
- The Base Profile receiver supports out-of-order fragments and exact duplicate/identical overlap, rejects conflicting overlap and out-of-bounds fragments, uses one active reassembly per direction, and lets a newer Transfer ID supersede an incomplete transfer. Transfer IDs do not wrap within a connection.
- The C reference reassembler uses caller-owned message and coverage buffers, has timeout cleanup, and is covered by adversarial tests. No dynamic allocation or mandatory fragment ACK/replay was introduced.
- **Status:** Reference implementation and CI vectors complete. The initial timeout, buffer budget, ATT_MTU behavior and aggregate RAM limits still require MCU/Android/iOS measurement.

### CPA-006 — Error envelope and error registry

- **Severity:** P1 — baseline consistency.
- Every RESPONSE has exactly one RESULT_STATUS. FAILED and UNKNOWN responses require ERROR_DOMAIN and ERROR_CODE. Successful responses must not carry error fields. DETAIL is optional.
- Property Read/Write and synchronous Operation success use COMPLETED; Property Read and synchronous Operation require RESULT according to their Schema, while Property Write RESULT is optional. Property does not use ACCEPTED.
- RECEIVED is an optional non-terminal acknowledgement. Asynchronous Operation ACCEPTED terminates the initial Request transaction; subsequent lifecycle is expressed through an instance-correlated Event/Property, not a second RESPONSE on the same Transaction ID.
- The Python Resource Client parses the standard error envelope; the Python Resource Server emits registered resource/frame/device errors for its reference dispatch paths.
- **Status:** Baseline envelope implemented and tested. Contextual retry guidance for optional CONTROL exchanges and advanced asynchronous lifecycles remains deferred.

### CPA-007 — Resource and Capability association

- **Severity:** Closed for current schema/validator contract.
- Resources use explicit `capability_refs`; association is not inferred from identifier prefixes. A resource may be shared by multiple capabilities when its Schema, security and behavior semantics are identical.
- VES validation checks referential integrity and permits only registered core capability references.
- **Status:** Implemented and CI-tested.

### CPA-008 — Protocol version and base header

- **Severity:** Closed for Base Profile.
- Base messages use Protocol Major 1 and Header Length 12. Undefined header extensions are rejected.
- Protocol Info v1 is an 8-octet minimum record with explicit protocol/profile major/minor and maximum logical message size. C and Python reference parsers reject unsupported Protocol Info formats and evaluate Base Profile compatibility.
- **Status:** C and Python reference behavior implemented and CI-tested. Final version/profile policy remains subject to public review.

### CPA-009 — Machine-readable CONTROL opcode schemas

- **Severity:** P2 — optional Profile work.
- The registry retains only three optional Session Handshake candidates. The Base Profile requires no CONTROL opcode. Advanced proposals for capability discovery, Event ACK/replay, Operation status, flow control and session close were withdrawn and their former values remain unassigned.
- **Status:** Advanced CONTROL catalogue withdrawn. Optional handshake wire schemas remain deferred; do not expand the core schema merely to complete speculative controls.

## 4. Base Profile and optional mechanisms

| Area | Base Profile | Optional / deferred |
|---|---|---|
| BLE | GATT service/characteristic roles, Protocol Info, Control Point and Data characteristics | EATT optimization and platform-specific enhancements |
| Message | 12-octet header, REQUEST/RESPONSE/EVENT/CONTROL, TLV | Versioned header extensions |
| Transaction | Non-zero REQUEST ID, RESPONSE echoes ID; EVENT uses zero | Opcode-specific CONTROL correlation |
| Discovery | One complete `org.udas.core.device_model` bootstrap Property | Pagination, snapshot cursors and model digests |
| Resources | Generic Property / Operation / Event | Advanced operation progress, cancellation and status polling |
| Events | BEST_EFFORT supported | SEQUENCED/REPLAYABLE only under a separately specified extension; no current ACK/replay opcode allocation |
| Idempotency | No universal deduplication token required | REQUEST_TOKEN where cross-retry deduplication is required |
| Operation tracking | Synchronous Operation | OPERATION_INSTANCE_ID for declared asynchronous tracking |
| State concurrency | Ordinary Property semantics | STATE_VERSION for declared versioned Properties |
| Control | No business CONTROL opcode required | Session handshake and other Profile-defined controls |
| Vendor functions | Device Model + VES schemas | Vendor-specific application behavior |

## 5. Implemented reference assets

### C reference layer

- 12-octet message header and TLV structural decoder.
- Protocol Info v1 parser and Base Profile compatibility check.
- Bounded BLE fragment reassembler with caller-owned buffers, timeout cleanup and Transfer ID progression.
- Negative tests for malformed headers, TLVs, control opcode layout and fragment errors.

### Python reference SDK

- Protocol Info parser and strict Protocol Major 1 message codec.
- Device Model JSON/Schema loader, duplicate-key rejection, explicit Capability/Resource indexing and resource Schema validation.
- Bootstrap Property Read request and bootstrap RESPONSE parser with transaction correlation and 4000/4096-octet bounds.
- Schema-driven Boolean, integer, fixed-point, floating, UTF-8, BYTES, nested object, array and UTF8_JSON value encoding/decoding.
- Generic Property Read/Write, Operation Invoke, Response correlation, error parsing and Event decoding.
- Generic device-side Resource Server with application-supplied Property/Operation handlers and Event publication.
- Atomic value/version snapshots and expected-version preconditions for state-versioned Properties.
- No device-category-specific parsing branches.

### VES and automated validation

- VES package Schema and semantic validator.
- Explicit `capability_refs`, core capability reference validation and optional lifecycle metadata rules.
- Golden protocol vectors, schema value-encoding vectors, identifier registry checks and JSON artifact validation.

## 6. Remaining implementation work

1. **Platform adapters:** generic Kotlin Resource Client/Server now pass shared vectors and round-trip tests. Implement Android/iOS GATT adapters and integrate the Python/Kotlin reference security policy with trusted platform connection state.
2. **BLE platform adapters:** implement Android and iOS GATT adapters; verify Control Point writes, Data notifications/indications, Protocol Info reads, ATT_MTU handling and reconnect cleanup.
3. **Real-device interoperability:** test at least two independent controller implementations and two independent device implementations across different vendors/device models.
4. **Measured resource limits:** measure MCU RAM, message size, fragment timeout, MTU and notification behavior on representative hardware and mobile stacks.
5. **UUID allocation:** assign the UDAS 128-bit Service/Characteristic UUIDs through the project/organization's authorized registry process. This requires an explicit project-owner decision; the audit must not invent ownership.
6. **Security review:** finalize threat model, pairing/bonding expectations, application authorization and sensitive-resource policy without replacing BLE SMP with a custom pairing protocol.

Optional ACK/replay, pagination, flow control and expanded CONTROL schemas should be implemented only when a concrete cross-device requirement justifies them.

## 7. Freeze gate

UDAS Core must not be declared frozen until all of the following are true:

- No unresolved P0 normative ambiguity remains in the Base Profile.
- The C framing codec and independent Python/Kotlin schema-aware implementations pass shared message/value vectors. Kotlin currently covers codec, value mapping and Device Model validation; its generic resource APIs and Android GATT adapter are not yet complete.
- At least two independent controller implementations and two independent device implementations pass the same conformance suite.
- Real BLE hardware interoperability is demonstrated across at least three device categories or equivalent independently implemented device models.
- Service/Characteristic UUID ownership and allocation are formally approved.
- BLE resource limits and reconnect behavior are measured.
- Security review is complete and all normative MUST/SHOULD language is internally consistent.

A passing CI run is evidence only for the checks executed by that run. It is not hardware interoperability evidence.

## 8. CI evidence

GitHub Actions **Run #617** completed successfully for code checkpoint `db52c0677d127f2fefb1c1cf76c615e187eccd74`: [UDAS Reference Checks](https://github.com/renwhitepeng/UDAS_STD/actions/runs/49279440944). It passed 18 C smoke tests, 18 protocol golden-vector tests, 25 message vectors, 9 Protocol Info vectors, 5 BLE fragmentation vectors, 74 Python SDK tests and 21 Kotlin tests. Device Model Schema validation covers sensor and lighting models; Python and Kotlin generic Client/Server tests exercise lighting Property, Operation and Event semantics without device-category parsing branches. Kotlin coverage includes fail-closed security, atomic state-versioned Property snapshot/compare-write, BLE fragment sender/reassembler, Controller/GATT Client Session, Device/GATT Server Session, Protocol Info reads, Control Point request reassembly and Data Notification response/Event delivery. The standalone Device Model CLI, VES, registry and JSON checks passed. CI does not prove real Android/iOS BLE hardware interoperability.

## 9. Change history

- **2026-12-14:** Reclassified business CONTROL operations, reliable Event delivery and pagination as optional; made the bootstrap Device Model Property the Base Profile discovery path; implemented C bounded reassembly and the Python generic client/server SDK; added schema value golden vectors; aligned Protocol Major and handshake correlation behavior; refreshed CI evidence.

A TLV boundary review found that the registry reserved top-level Field ID 0x7FFF while the nested Schema-local member range still allowed 0x7FFF. To remove this context-dependent exception, the valid range is now 1..0x7FFE at every TLV nesting level. C TLV parsing, Python SDK encode/decode, value Schema validation, golden-vector parsing and registry checks reject 0x7FFF; nested member IDs remain local to their parent Schema but share the same numeric range.


## 10. TLV reserved range and CONTROL correlation parity — 2026-12-14

Two cross-implementation boundary rules are now explicit and tested:

- Field ID 0x7FFF is reserved at every TLV nesting level. All global and Schema-local member IDs use 1..0x7FFE. C TLV parsing, Python SDK encode/decode, value Schema validation, host golden-vector parsing, the machine-readable registry and negative tests use the same rule.
- CONTROL Transaction ID is opcode/Profile-specific, not globally zero or globally nonzero. The base SESSION_HELLO / SESSION_ACCEPT / SESSION_REJECT handshake opcodes require Transaction ID=0; other CONTROL operations follow their own Profile definition. C, Python SDK and host golden-vector validation enforce this distinction, with tests proving both handshake rejection for nonzero IDs and optional CONTROL parsing without an invented blanket restriction.

The latest C/Python/golden-vector checks cover these changes. Hardware interoperability remains a separate release gate.


## 11. Final documentation-to-schema alignment — 2026-12-14

The final cross-reference pass aligned the integrated core overview, architecture, Capability discovery, Device Resource Model, VES, SDK contract, conformance plan and generic integration principles with the executable Device Model Schema and current minimum profile. In particular:

- The Base Profile requires the read-only model bootstrap Property; the returned model remains one complete bounded document, with provisional 4000/4096-octet limits.
- Resource and Capability prose now requires only fields present in the current machine-readable schema. Capability.required defaults to false when omitted; descriptive labels and trigger semantics remain manufacturer documentation rather than invented wire fields.
- BEST_EFFORT Event delivery, optional pagination, optional session handshake, optional Request Token deduplication and optional operation recovery are consistently distinguished from Base Profile requirements.
- VES no longer describes prefix-based resource ownership or arbitrary free-form metadata; explicit capability_refs and strict schema validation govern model associations.
- The data-type chapter's literal newline escapes were corrected, and the conformance plan scopes optional token/replay tests to resources that declare those features.

Earlier GitHub Actions Run #406 is historical evidence and is superseded by the newer code checkpoint recorded in §8. The audit remains open for real BLE hardware validation, independent Android/iOS implementations, official UUID allocation and measured size/timeout limits.


## 12. CONTROL opcode scope reduction — 2026-12-14

A further cross-document review found that the machine-readable registry still listed seven advanced CONTROL operations that the minimum architecture had already made unnecessary or optional. Their presence as numbered proposals could be mistaken for an implementation roadmap and encourage product-specific control paths.

Disposition:

- Retain only SESSION_HELLO / SESSION_ACCEPT / SESSION_REJECT as optional handshake candidates. The Base Profile still requires no CONTROL opcode.
- Withdraw CAPABILITY_READ / CAPABILITY_DATA; model discovery is the generic read of `org.udas.core.device_model`.
- Withdraw EVENT_ACK / EVENT_REPLAY; BEST_EFFORT is the baseline, and reliability extensions must be separately specified before allocating control messages.
- Withdraw OPERATION_STATUS; operation recovery, if needed, is expressed by a declared resource or a separately specified extension.
- Withdraw FLOW_CONTROL; no independent control-plane flow-control mechanism is required by the Base Profile.
- Withdraw SESSION_CLOSE; disconnect or bounded inactivity timeout terminates the baseline session.
- The former candidate values 0x0004–0x000A are unassigned, not reserved for those former meanings. Future allocation requires a demonstrated cross-vendor use case and a complete wire definition.
- Scope CONTROL fields 0x0010–0x0016 to a future explicit-handshake Profile and 0x0017 to a future Event ACK extension. They are not Base Profile fields.

The JSON registry, human-readable registry, registry validator and CHANGELOG now reflect this reduced allocation. This closes the unnecessary CONTROL-catalogue finding for the minimum Profile; it does not freeze the optional handshake format.


## 13. Property versus Operation response lifecycle — 2026-12-14

A cross-check between the Python Resource Client/Server and the normative prose found that the generic Property Write description could be read as permitting asynchronous ACCEPTED, while the reference SDK correctly treats Property Read/Write as synchronous and only allows ACCEPTED for asynchronous Operation.

The rule is now explicit across the core overview, message framing, transport lifecycle, Device Resource Model, session lifecycle and registry:

- Property Read/Write complete synchronously; successful response status is COMPLETED. A physical process triggered by a setpoint may continue, but the long-running action itself belongs to an Operation.
- RECEIVED is optional and non-terminal.
- Synchronous Operation ends with COMPLETED/FAILED/UNKNOWN.
- Asynchronous Operation ACCEPTED ends the initial Request transaction. Later progress/completion uses an Operation Instance ID in Event/Property semantics; no second terminal RESPONSE is sent on the original Transaction ID.

This matches the existing Python Resource Client/Server behavior. The existing CI suite verifies the executable path; documentation is now consistent with that behavior.


## 14. P0 Base Profile convergence checkpoint — 2026-12-14

| P0 work item | Repository result | Remaining external gate |
|---|---|---|
| Cross-document conflict audit | Core overview, framing, BLE Profile, Device Model, session, SDK contract, VES, registry and generic architecture aligned on the same minimum semantics | Continue review as new implementations expose ambiguities |
| Message structure and lifecycle | Header/TLV/Message Type, Transaction ID, required fields, response/error envelope, Event baseline, CONTROL scope and Property/Operation status transitions documented and covered by vectors/reference behavior | Freeze after independent implementation parity |
| Device Model discovery | Required read-only bootstrap Property, UTF8_JSON root encoding, strict model Schema, complete bounded response and no mandatory pagination implemented in Python Client/Server | MCU/mobile size and actual GATT validation; 4000/4096 limits remain provisional |
| Minimal generic interaction | Python and Kotlin Resource Client/Server implementations handle Property, synchronous/asynchronous Operation, Event, error envelope and model-driven schemas without device-category branches; reference models cover sensor, climate-control and lighting categories | Android/iOS GATT adapters and real vendor device adapters |
| Automated regression | C structural decoder, Python and Kotlin schema/resource SDKs, shared vectors, registry checks, VES validation and CI are passing | Full independent platform BLE and device/controller pair still required |

**P0 repository-level convergence is complete for the current proposal.** This is not a UDAS 1.0 freeze and does not close hardware, Android/iOS, independent implementation, UUID allocation or measured resource-limit gates. The next engineering phase is P1 independent SDK/platform implementation and multi-device interoperability, not more speculative protocol mechanisms.


## 15. Resource security enforcement audit — 2026-12-14

### CPA-010 — Device Model security declarations require trusted runtime enforcement

- **Severity:** P1 — production safety and reference implementation gap.
- The Device Model Schema requires four independent security dimensions on every ordinary Resource: `link_encryption`, `link_authentication`, `bonding` and `application_authorization`.
- The initial audit found that `ResourceServer.handle_request()` dispatched without consuming trusted link-security state or evaluating the Resource `security` object. That gap has since been closed in the Python reference by the policy hook described below; platform-provided trust and production lifecycle validation remain open.
- The Python reference now includes a fail-closed `ResourceSecurityPolicy` hook. It evaluates the four Resource security dimensions before Property/Operation dispatch and Event delivery; the host supplies a per-connection trusted context provider. Missing/failed providers and custom policy exceptions fail closed. The SDK does not itself establish BLE security or authenticate the principal, so a misconfigured/untrusted provider remains a production boundary risk.
- **Decision:** keep BLE link enforcement in the trusted platform/SMP adapter and application authorization in a separate device policy layer. The four dimensions are independent and must be checked for each applicable access. Never accept claimed security state from a remote request.
- **Implementation:** `reference/python/udas_sdk/security.py` provides independent encryption, link-authentication, bonding and application-authorization checks. Property Read/Write, Operation Invoke and Event delivery call the policy before data exposure/side effects. Vendor-defined policy exceptions deny access. Bonding uses dedicated SECURITY error 0x0406.
- **Tests:** negative tests assert distinct Bonding failure, vendor/custom policy exception handling, and no Property handler invocation on denial; additional tests cover missing/failed context providers, link authentication, owner authorization, protected Event delivery, bootstrap access, SecurityContextStore disconnect/reconnect, principal revocation, ownership transfer and stale-generation rebind rejection.
- **Status:** SDK policy and connection-scoped context lifecycle primitives are implemented and tested. CPA-010 remains open for trusted Android/iOS/firmware adapter integration, BLE Stack state acquisition, application identity lifecycle integration, independent security review and representative hardware validation.

The security review must not treat REQUEST_TOKEN, Event sequence numbers, encryption, authentication, Bonding and application authorization as interchangeable controls.


## 16. Independent Kotlin core and resource security interface — 2026-12-14

### Kotlin independent reference core

A platform-neutral Kotlin/JVM reference core has been added under `reference/kotlin`:

- 12-octet message/TLV codec and Protocol Info v1 parser;
- schema-driven scalar, nested-object, array, BYTES and bootstrap UTF8_JSON value encoding;
- JSON Schema 2020-12 Device Model validation and explicit Capability/Resource reference checks;
- bootstrap RESPONSE parsing;
- generic model-driven Property Read/Write, Operation Invoke and Event decoding in a Kotlin Resource Client;
- a generic Kotlin Resource Server for Property/Operation dispatch, bootstrap model responses and Event emission;
- a fail-closed Kotlin ResourceSecurityPolicy with trusted SecurityContext and bootstrap authorization;
- state-versioned Property handler contracts using one value/version snapshot and atomic expected-version compare-write;
- BLE Fragmenter/Reassembler with MTU-aware sending, monotonic Transfer IDs, bounded buffers, timeout, overlap and range checks;
- a platform-neutral Controller/GATT Client Session that orchestrates connect/discovery, Protocol Info, negotiated MTU, fragment writes, Data notifications and disconnect cleanup;
- a connection-scoped Device/GATT Server Session that exposes Protocol Info, reassembles Control Point requests, dispatches to ResourceServer and sends fragmented RESPONSE/Event Data Notifications;
- parity tests that consume the repository's shared message, Protocol Info, value and fragmentation vectors rather than maintaining duplicate copies;
- a third-category lighting model that exercises the same generic Client/Server paths as the sensor and climate examples.

The GitHub Actions workflow compiles and tests this implementation on JDK 17. Run #577 passes all 19 Kotlin tests, including message, Protocol Info, value and fragmentation vectors, generic Property/Operation/Event client/server behavior across the lighting model, fail-closed security, atomic state-versioned Property semantics, MTU-aware fragment writes, notification reassembly and session lifecycle. Both GATT Client and Server Sessions depend on platform adapter interfaces; concrete Android BluetoothGatt and iOS CoreBluetooth adapters remain open.

### Resource security interface

The Python Resource Server now accepts a trusted `security_context_provider`, a fail-closed `ResourceSecurityPolicy`, and an explicit `bootstrap_authorizer`. The default policy checks link encryption, link authentication, bonding and application authorization independently before Property/Operation handler dispatch. Missing required Bonding returns SECURITY 0x0406; `vendor_defined` authorization is denied unless the host callback explicitly allows it, and callback/provider failures fail closed. Protected Event emission performs the same per-connection check. A missing bootstrap policy denies bootstrap access.

The host still owns BLE SMP state acquisition, application principal authentication, credential lifecycle/revocation and platform-specific security. The Python SDK does not manufacture trusted state. `SecurityContextStore` provides a thread-safe per-connection context holder with generation-guarded rebind, disconnect/owner-transfer invalidation and principal revocation. Tests verify that invalidated contexts cannot authorize later requests and that stale generations cannot rebind.

**Next P1 gate:** implement and validate Android/iOS GATT adapters against the platform-neutral session, bind trusted BLE/application state to per-connection SecurityContextStore instances, and run the same vectors through independent device/controller hardware. The SDK-level revocation and generation guards are tested; platform credential and ownership lifecycle verification remains open.


## 17. Platform Security Adapter contract — 2026-12-14

### Platform trust boundary and lifecycle

- Added `docs/27-platform-security-adapter-contract.md` as a platform-neutral contract between local BLE/platform security facilities, trusted application identity/session services and the UDAS security runtime.
- Normalized context facts are explicitly separated: link encryption, authenticated-link evidence, Bonding, application principal/roles, credential state and connection generation. Unknown/unavailable facts fail closed; none may be accepted from UDAS wire data or UI claims.
- Defined semantic adapter lifecycle operations for connection establishment, link-security change, principal authentication, credential revocation, disconnect, owner transfer, factory reset and request-time snapshot.
- Defined invalidation-before-refresh ordering and generation-guarded binding so delayed callbacks from old connection lifecycles cannot restore stale authority.
- Added Android, iOS and embedded firmware integration guidance without claiming that either mobile OS exposes every underlying SMP flag. Platforms must report unavailable facts honestly.
- Defined request-time policy ordering and clarified that context invalidation does not cancel an already-dispatched handler. Safety-relevant Operations require explicit serialization, cancellation propagation or commit-point authorization behavior.
- Added 13 deterministic adapter conformance cases and a vendor/platform implementation checklist.

### Validation and remaining gate

- GitHub Actions Run #49275703908 for commit `3640392a6f2cb03d4ff3e70c95f997bf3dc8950e` completed successfully: C reference build/smoke, Device Model Schema, VES package/semantic validation, protocol vectors, identifier registry, Python SDK tests, Kotlin parity tests and JSON artifact validation all passed.
- This CI result validates the repository reference implementations and automated tests only. It does not validate Android BluetoothGatt, iOS CoreBluetooth, embedded SMP integrations, representative hardware or independent security review.
- **Next P1 gate:** implement concrete platform/firmware adapters against this contract, add adapter-specific tests to the workflow, then execute the same security transition vectors on representative Controller/device hardware.


## 17. Protocol Info message-limit compatibility correction — 2026-12-14

A consistency review found the reference SDKs treated the provisional 4096-octet engineering target as a Base Profile compatibility minimum, while the Version Compatibility chapter defines compatibility by `protocol_major` and `profile_major`. This was an unintended freeze of a non-frozen transport target. Python, Kotlin and the host golden-vector validator now determine `base_compatible` from the supported major versions only. `max_logical_message` remains a nonzero per-device advertised transport limit; senders must obey the actual value. The shared Protocol Info vector with a 2048-octet limit is now valid and version-compatible. The 4096-octet target remains provisional and is not a universal minimum until public review and MCU/Android/iOS measurement establish one.


## 18. Platform adapter conformance vectors — 2026-12-14

- Added shared machine-readable vectors at `tests/vectors/platform-security-adapter.json` (PSA-001 through PSA-013) for connection establishment, unknown security facts, Bonding, security transitions, reconnect generations, stale callbacks, principal revocation, ownership transfer, remote claims, Event revocation and in-flight Operation races.
- Added Python reference tests for vector registry integrity, no-authority initial state, invalidate-before-rebind, reconnect generation rejection, principal revocation, owner-transfer invalidation, fail-closed unknown link facts and independent Bonding enforcement.
- These tests exercise platform-neutral lifecycle/policy primitives; they do not simulate or certify Android/iOS OS security APIs or a physical BLE stack.


## 19. Kotlin SecurityContextStore lifecycle parity — 2026-12-14

- Added `reference/kotlin/.../SecurityContextStore.kt`, a thread-safe per-connection context holder matching the Python lifecycle primitives: bind with optional expected generation, invalidate, principal revocation, ownership-change invalidation, generation inspection and nullable snapshot.
- Added `asProvider()` for direct use by Kotlin `ResourceServer`; an empty or invalidated store yields an all-false context, preserving fail-closed behavior for protected Resources.
- Added Kotlin tests for reconnect generation changes, stale callback rejection, principal-scoped revocation, ownership transfer, shared PSA vector registry loading and provider behavior before/after invalidation.
- The store defensively copies the roles set when binding. It does not inspect Android/iOS/firmware BLE state and does not cancel Operations already dispatched to handlers.
- CI is triggered by the implementation and test commits. Android/iOS and embedded adapters remain unimplemented; no hardware conformance is claimed.


## 20. Kotlin platform security adapter lifecycle coordinator — 2026-12-14

- Added `PlatformSecuritySource`, a narrow trusted-source interface that returns a normalized per-connection `SecurityContext` or unavailable.
- Added `PlatformSecurityAdapterManager` to own one `SecurityContextStore` per live connection and coordinate connection establishment, link-security refresh, principal authentication, disconnect, credential revocation, ownership change and factory reset.
- Refresh invalidates before reading the source; a generation-guarded bind prevents a late asynchronous snapshot from restoring authority after disconnect or a newer transition.
- Missing or throwing sources remain fail-closed. Disconnect invalidates the old store before removal, so retained providers cannot continue authorizing requests; reconnect receives a new store.
- Added Kotlin tests for initial unauthorised state, trusted snapshot binding, unavailable/throwing source, disconnect/reconnect isolation, cross-session principal revocation, ownership/factory-reset invalidation, disconnect-vs-late-snapshot race and credential-revocation-vs-unbound-snapshot race.
- Added a manager-wide revocation epoch. The epoch is checked under the manager lock through binding, preventing an in-flight trusted-source read from restoring a principal revoked before its context was bound.
- CI validates the Kotlin/JVM coordinator and deterministic tests only. Android BluetoothGatt, iOS CoreBluetooth and embedded BLE/SMP source adapters, OS-specific security evidence and physical-device conformance remain external integration gates.


## 21. Python/Kotlin platform security manager parity — 2026-12-14

- Added Python `PlatformSecurityAdapterManager` and exported it from `udas_sdk`, matching the Kotlin manager's connection-scoped store ownership and lifecycle API.
- Both implementations invalidate before trusted-source refresh, generation-guard binding, keep old providers fail-closed after disconnect, and isolate reconnects with a new store.
- Both managers advance a manager-wide credential-revocation epoch, closing the race where a trusted source read began before revocation but returned after the principal had not yet been bound.
- Python tests cover new connection, trusted refresh, missing/throwing source, disconnect/reconnect isolation, cross-connection principal revocation, ownership/factory-reset invalidation, disconnect race and pre-bind revocation race.
- These are platform-neutral reference implementations. Concrete Android/iOS/firmware state collectors and representative hardware security conformance remain outstanding.


- Extended the shared PSA registry with PSA-013 for credential revocation arriving before the principal snapshot is bound; Python and Kotlin vector-registry tests now require all 13 identifiers.


## 22. Android security source adapter source set — 2026-12-14

- Added `reference/android/src/main/kotlin/org/udas/android/AndroidPlatformSecuritySource.kt` with a thread-safe in-memory live GATT connection registry and trusted principal provider, explicit trusted link-security evidence provider, local Android bond-state mapping and lifecycle bridge.
- The adapter intentionally does not infer SMP encryption/authentication from `BOND_BONDED`, a successful GATT connection or UI/pairing claims. Unknown link facts map to false (fail closed).
- Added Android integration notes under `reference/android/README.md`. This source set is outside the platform-neutral Maven build because it imports Android framework classes.
- Android SDK compilation and physical-device tests are not yet run. iOS CoreBluetooth and embedded BLE/SMP source adapters remain outstanding.


## 23. Android adapter standalone build integration — 2026-12-14

The Android security-source adapter now has an independent Android library Gradle build under `reference/android`. It compiles the Android framework adapter together with the shared platform-neutral Kotlin core sources, while leaving `reference/kotlin` free of Android framework imports.

- Android library build uses AGP 8.13.2, Kotlin Android plugin 2.2.20, JDK 17 and Android SDK API 36.
- CI has a separate `android-adapter` job that installs API 36 and runs `gradle -p reference/android compileDebugKotlin`.
- The Maven Kotlin/JVM parity job remains separate and continues to test the platform-neutral core.
- This compile gate proves source/build integration only. It does not prove Android Bluetooth runtime behavior, trustworthy SMP evidence on a specific OEM stack, or physical-device interoperability.
- Android unit/Robolectric tests and physical-device validation remain open.

The selected AGP/Gradle/JDK combination follows the Android Gradle Plugin compatibility guidance; see the [official AGP compatibility documentation](https://developer.android.com/build/releases/about-agp).


## 24. Android BLE adapter unit-test gate — 2026-12-14

- Added Android local unit tests for app-generated connection registry isolation/unregister, blank connection ID rejection, missing connection handling, local Bonding mapping, unknown SMP facts, trusted principal/link fact propagation, defensive role snapshot behavior, provider exceptions and lifecycle bridge revocation/disconnect.
- Android bond-state permission/state exceptions are mapped to `bonded=false`; trusted link/principal provider exceptions map to unavailable facts and fail closed.
- CI now runs `testDebugUnitTest assembleDebug` in the independent Android SDK job.
- These tests validate adapter mapping and lifecycle behavior using mocked Android framework objects. They do not establish real controller/SMP encryption or authentication evidence and do not replace OEM/device interoperability testing.


## 25. iOS CoreBluetooth security source adapter reference — 2026-12-14

- Added a Swift Package Manager reference adapter under `reference/ios/`, with an app-generated opaque connection registry, CoreBluetooth peripheral wrapper, trusted principal provider, optional trusted link-security provider and normalized security snapshot.
- The adapter does not infer link encryption/authentication from a connected peripheral or pairing UI. Because CoreBluetooth does not expose a supported public per-peripheral Bonding fact, the normalized `bonded` field is always false; a Bonding-required Resource therefore remains unsatisfied unless another trustworthy supported integration supplies that fact.
- Added deterministic Swift unit tests for connection isolation/unregister, missing connections, unknown link facts, trusted fact propagation and non-inference of Bonding.
- Added a macOS GitHub Actions job to run `swift test --package-path reference/ios`; the Android and platform-neutral core jobs remain separate.
- The Swift adapter returns a normalized snapshot only. A production host still must bridge it to the UDAS runtime and preserve generation-guarded invalidation/revocation; no Kotlin/Swift bridge, iOS device runtime validation or physical BLE/SMP interoperability is claimed.


## 26. Portable C firmware security adapter reference — 2026-12-14

- Added a C99 platform security source contract and implementation under `reference/c/src/udas_platform_security.*`.
- The adapter reads independent encryption, authenticated-link, Bonding, principal, credential and connection-generation facts through vendor-supplied trusted callbacks; missing callback/evidence returns source-unavailable and cannot authorize a protected operation.
- Added independent Resource policy checks and an application authorizer callback that receives the connection handle and captured generation. Firmware must serialize security transitions against dispatch or revalidate generation at the handler commit boundary.
- Added deterministic host tests for success, independent link/Bonding denials, credential expiry, application authorization denial and source failure; CI now compiles and runs these tests with strict C99 warnings-as-errors.
- This is a portable C boundary reference only. MCU/RTOS target builds, vendor BLE stack bindings, hardware security behavior and physical BLE interoperability remain unverified.


## 16. iOS lifecycle parity hardening — 2026-12-14

The initial Swift/CoreBluetooth source adapter normalized trusted link and principal facts but left connection-generation and revocation lifecycle enforcement entirely to the host application. That was weaker than the executable Python/Kotlin lifecycle managers and made the adapter's own stale-callback behavior difficult to test.

The iOS reference now adds:

- `IOSSecurityContextStore`: a thread-safe per-connection store with monotonically advancing generation, invalidation, generation-guarded bind and principal revocation.
- `IOSPlatformSecurityAdapterManager`: connection establishment/replacement, refresh after link-security or principal changes, disconnect invalidation, credential revocation, ownership change and factory-reset invalidation.
- A manager-wide revocation epoch checked while holding the manager lock through bind, preventing a principal snapshot read already in flight from binding after a credential-revocation event.
- Swift tests for lifecycle refresh/revocation/disconnect, stale-generation bind rejection and revocation-before-bind races.

**Status:** the Swift source now mirrors the lifecycle semantics of the Python/Kotlin reference managers at the adapter boundary. The host still must bridge snapshots into the UDAS runtime and enforce generation validity through protected dispatch/commit. macOS Swift CI is not iOS-device BLE/SMP validation, and no Kotlin/Swift bridge or real-device interoperability is claimed.


## 17. Global lifecycle epoch race hardening — 2026-12-14

A cross-platform review found that credential revocation advanced the manager-wide epoch, but ownership change and factory reset only invalidated stores. A trusted source read already in flight could therefore pass its unchanged epoch check and rebind a pre-transition owner/session snapshot after those global transitions.

- Python, Kotlin and iOS managers now advance the manager-wide lifecycle/revocation epoch under the manager lock before collecting stores for ownership-change or factory-reset invalidation.
- A pending refresh captured before either transition fails the epoch check and cannot bind, even when its store had no principal bound at the time of the transition.
- Added deterministic blocking-source race tests for both ownership change and factory reset in all three reference implementations.
- Updated the Platform Security Adapter Contract to require a global lifecycle epoch or equivalent serialization for these transitions.

**Status:** implementation and CI unit-test evidence only. This does not prove cancellation of already-dispatched Operations, physical BLE/SMP behavior, or production hardware interoperability.


## 18. PSA cross-platform evidence coverage matrix — 2026-12-14

- Added `tests/vectors/platform-security-adapter-coverage.json`, an explicit 13-vector × 5-target evidence index for Python, Kotlin, Android, iOS and portable C firmware.
- Each vector/target entry links to a source marker and labels the evidence as automated behavior testing, source mapping, shared-core testing, host-contract-only, platform-limited or outside the adapter's implemented scope.
- Added `tools/validate_platform_security_coverage.py` and a CI step. The validator checks exact vector-set parity, complete target coverage and existence of all 65 evidence references.
- Independently checked the current matrix against the referenced repository files: all 65 evidence markers resolve.

**Important interpretation:** the coverage validator checks traceability, not runtime behavior. It does not execute the platform tests and does not upgrade host-contract-only or out-of-scope cases to passing conformance. The C adapter is a request-scoped firmware security boundary rather than a complete connection lifecycle manager; iOS CoreBluetooth reports Bonding unavailable/false. Real BLE/SMP hardware validation and in-flight Operation commit/cancellation integration remain separate release gates.


## 19. PSA-011 protected Event revocation regression — 2026-12-14

- Python `ResourceServer` now has an executable regression test proving that a protected Event can be encoded while the principal is authorized, and that subsequent Event delivery is denied after the connection-scoped principal is revoked.
- The PSA coverage manifest records Python PSA-011 as `automated`; Kotlin/Android/iOS/C remain at their explicitly documented host-contract or implementation-scope evidence levels until equivalent delivery-boundary tests exist.
- The test validates authorization before Event frame creation. It does not retract a frame already queued or handed to a BLE notification API. Hosts MUST serialize revocation against the transport send/commit boundary or revalidate the active connection generation immediately before delivery.

**Status:** Python regression evidence added; transport-queue cancellation/revalidation remains a host integration obligation. PSA-012 in-flight Operation cancellation/commit semantics remain an explicit release gate and are not claimed as implemented.
