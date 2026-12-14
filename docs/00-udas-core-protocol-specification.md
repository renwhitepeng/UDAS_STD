# UDAS Core Protocol Specification

**Document:** UDAS-CPS  
**Title:** UDAS Core Protocol Specification  
**中文名称：** UDAS 核心协议规范  
**Version:** 1.0.0-draft.1  
**Status:** Public Review Draft — Not Frozen  
**Repository:** UDAS_STD  
**Normative language:** MUST, MUST NOT, REQUIRED, SHOULD, SHOULD NOT, MAY and OPTIONAL are to be interpreted as requirement levels. In this draft they define the intended conformance contract; any section explicitly marked Proposal remains subject to change before release.

---

## Abstract

This specification defines the technical interoperability contract for UDAS (Universal Device Access Standard). It specifies the protocol architecture, Bluetooth Low Energy GATT transport profile, logical message framing, transaction correlation, resource model, data representation, capability discovery, error handling, security, version compatibility, fragmentation, and conformance requirements.

UDAS is a device communication and data interoperability standard. It is **not** a cross-industry business-function catalogue. UDAS does not standardize or enumerate product functions such as temperature setting, brightness adjustment, operating modes, self-cleaning, or sleep curves. A manufacturer defines the business meaning, parameters, enumerations, and behavior of its product capabilities using the manufacturer extension mechanism. UDAS standardizes how those definitions are described, transported, validated, secured, and interacted with.

This document is the protocol-level counterpart to the separate **UDAS Vendor Extension Specification (UDAS-VES)**.

## 1. Scope and conformance

### 1.1 In scope

A conforming implementation follows the applicable requirements for:

1. protocol layering and roles;
2. device discovery and session establishment;
3. BLE GATT transport mapping;
4. logical message framing and TLV encoding;
5. request/response transaction correlation;
6. Property, Operation, Event and Protocol Control resource interaction;
7. data types, wire encodings, units, bounds and value semantics;
8. capability and device-model discovery;
9. errors, timeouts, retries and idempotency;
10. security and authorization;
11. fragmentation, reassembly and bounded resource use;
12. protocol/Profile compatibility validation, optional handshake where required, and conformance testing.

### 1.2 Out of scope

UDAS does not define radio PHY behavior, GAP advertising policy, Bluetooth pairing algorithms, ATT/GATT/SMP/L2CAP replacements, cloud APIs, user-interface design, or product-specific business semantics. Implementations MUST use the applicable Bluetooth specifications for Bluetooth behavior.

### 1.3 Conformance roles

- **UDAS Device:** endpoint exposing a UDAS service and device model.
- **UDAS Controller:** endpoint discovering and controlling a UDAS Device.
- **Manufacturer:** party defining and implementing product-specific capabilities and resources.
- **SDK:** software abstraction that MUST preserve UDAS protocol semantics.

A product may implement one or more roles where the transport and product architecture permit it.

## 2. Normative references and companion specifications

The following repository documents form the detailed protocol specification. This document establishes their common scope and precedence; it does not silently override a more detailed field-level definition.

| Document | Subject |
|---|---|
| [03 Communication Protocol](03-communication-protocol.md) | Layering and BLE transport mapping |
| [05 Data Types](05-data-types.md) | Data types and wire encoding |
| [07 Device Discovery](07-device-discovery.md) | Discovery and identity |
| [08 Error Handling](08-error-handling.md) | Error behavior |
| [09 Version Compatibility](09-version-compatibility.md) | Versioning rules |
| [10 Security](10-security.md) | Security requirements |
| [11 BLE Profile](11-ble-profile.md) | GATT profile |
| [12 Message Framing](12-message-framing.md) | Logical frame and TLV |
| [13 Device Resource Model](13-device-resource-model.md) | Property, Operation, Event |
| [14 Error Registry](14-error-registry.md) | Error domains and codes |
| [15 Session Lifecycle](15-session-lifecycle.md) | Session state and recovery |
| [16 Conformance Testing](16-conformance-testing.md) | Test strategy |
| [17 Field and Control Registry](17-field-and-control-registry.md) | Protocol field/control identifiers |
| [18 SDK Interface Contract](18-sdk-interface-contract.md) | Cross-platform SDK semantics |
| [19 BLE Fragmentation](19-ble-fragmentation.md) | Fragmentation and reassembly |
| [20 Value Semantics](20-value-semantics.md) | Bounds, precision, units and nullability |
| [21 Vendor Extension Specification](21-vendor-extension-specification.md) | Manufacturer-defined business extensions |

Bluetooth implementations MUST follow the applicable Bluetooth Core Specification and adopted GATT/ATT/SMP requirements. The UDAS BLE profile does not supersede Bluetooth requirements.

## 3. Architecture and layering

UDAS separates transport, protocol, model and business definition:

1. **Bluetooth transport:** Bluetooth LE link, GAP, ATT, GATT, SMP and optional L2CAP facilities.
2. **UDAS transport profile:** maps UDAS messages onto GATT characteristics and defines transport-specific delivery constraints.
3. **UDAS protocol/session:** framing, message types, transaction IDs, control exchange, errors, fragmentation and session lifecycle.
4. **UDAS generic resource model:** common structures for Property, Operation, Event and capability descriptions.
5. **Manufacturer business extension:** manufacturer-defined capabilities, resource identifiers, parameters, enumerations and business behavior.
6. **Integration SDK/application:** discovers the model and interacts with resources without changing protocol semantics.

A lower layer MUST NOT redefine semantics owned by a higher layer. A manufacturer extension MUST NOT redefine any UDAS core field, message type, error code, security rule, or transport behavior.

## 4. Bluetooth LE GATT profile

### 4.1 Roles

The UDAS Device acts as a GATT Server. The UDAS Controller acts as a GATT Client. GAP Central/Peripheral roles are independent and MUST NOT be conflated with GATT Client/Server roles.

### 4.2 Required characteristics

A UDAS BLE Device exposes one UDAS Primary Service with the following baseline characteristics:

| Characteristic | Required GATT property | Direction | Purpose |
|---|---|---|---|
| UDAS Control Point | Write | Controller → Device | UDAS requests and control messages |
| UDAS Data | Notify | Device → Controller | UDAS responses, events and control messages |
| UDAS Protocol Info | Read | Device → Controller | Protocol and profile bootstrap information |

Write Without Response and Indicate MAY be supported as optional transport features under the rules in the BLE Profile. Service and characteristic UUIDs MUST be allocated by the UDAS UUID registry before a production release; implementations MUST NOT invent conflicting UUID assignments.

### 4.3 Transport delivery semantics

An ATT Write Response confirms the ATT write operation only. It does not mean that a UDAS request passed validation, was authorized, or completed.

A GATT Notification has no ATT-level confirmation. A GATT Indication confirmation confirms ATT delivery only and MUST NOT be interpreted as application processing or durable event acknowledgement.

Application-level event reliability, acknowledgement, replay, deduplication and recovery are optional protocol extensions. The baseline Event delivery mode is BEST_EFFORT and does not require sequence numbers, acknowledgements, replay or retained history.

### 4.4 MTU and transport sizing

Implementations MUST use the actual negotiated transport limits. They MUST NOT assume ATT_MTU is always 23 or that application payload capacity is always 20 octets. Logical message length MUST be independent of a single GATT attribute-value transfer length.

## 5. Session establishment and lifecycle

A Controller MUST discover the UDAS Primary Service and required characteristics, read Protocol Info, verify protocol/Profile compatibility, and enable the UDAS Data notification channel before using UDAS resources. An explicit SESSION_HELLO / SESSION_ACCEPT exchange is used only when Protocol Info cannot establish compatibility and the selected profile requires that exchange. A device and Controller MUST NOT perform a redundant negotiation merely to exchange optional feature flags.

A BLE connection alone MUST NOT be reported as a ready UDAS session; readiness follows successful Profile discovery and compatibility validation. A session context MAY be maintained for transaction correlation and cleanup without requiring a separate handshake for every connection.

A session has a bounded lifecycle. Session establishment, active operation, termination, disconnect handling and recovery MUST follow the state transitions in [15 Session Lifecycle](15-session-lifecycle.md).

After reconnect, the Controller MUST revalidate the transport channel and notification subscription. It MUST NOT assume that CCCD state, transaction state, fragment state or platform GATT cache state is preserved.

## 6. Logical message framing

### 6.1 Message types

The logical protocol distinguishes:

- **REQUEST:** a Controller request to the Device;
- **RESPONSE:** a response correlated to a Request;
- **EVENT:** an unsolicited Device-originated event;
- **CONTROL:** protocol/session control exchange.

These message types MUST NOT be used as product business-function identifiers.

### 6.2 Base header proposal

The current repository framing proposal defines a 12-octet base header:

| Offset | Field | Length |
|---:|---|---:|
| 0 | Protocol Major | 1 octet |
| 1 | Message Type | 1 octet |
| 2 | Flags | 1 octet |
| 3 | Header Length | 1 octet |
| 4–5 | Payload Length | 2 octets, little-endian |
| 6–9 | Transaction ID | 4 octets, little-endian |
| 10–11 | Reserved | 2 octets |

The current proposal requires reserved bits/fields to be sent as zero. A receiver MUST validate header length, payload length, reserved fields and actual received length before parsing the payload.

**Status:** the base layout is a repository proposal and is not frozen for a 1.0 final release until the framing chapter, reference codec and interoperability vectors are approved together.

### 6.3 Transaction correlation

A Request uses a non-zero Transaction ID. Its Response MUST echo the same ID. An Event uses Transaction ID = 0. The baseline BEST_EFFORT Event does not require an event sequence; EVENT_EPOCH and EVENT_SEQUENCE are used only when an Event explicitly declares a SEQUENCED or REPLAYABLE reliability extension.

Transaction IDs are scoped to a session and MUST NOT be treated as globally unique operation identifiers or cross-session idempotency tokens. An implementation MUST NOT reuse an ID while the corresponding transaction remains active.

CONTROL correlation is opcode-specific: the defined Session handshake opcodes use Transaction ID zero; any other CONTROL opcode must define its own correlation rule before a Profile uses it. Concurrent transaction limits remain subject to the claimed Profile and implementation resource budget.

### 6.4 TLV payload

The current payload proposal uses Type-Length-Value entries:

| Element | Length | Encoding |
|---|---:|---|
| Type | 2 octets | little-endian |
| Length | 2 octets | little-endian |
| Value | Length octets | defined by field schema |

The receiver MUST validate every TLV boundary against the enclosing payload length. Unknown critical fields MUST cause the message to be rejected. Unknown non-critical fields MAY be skipped. Duplicate fields MUST be rejected unless the applicable schema explicitly permits repetition.

The Critical bit and Field ID allocation are governed by the protocol field registry. Field IDs are protocol encoding identifiers; they are not Capability IDs, Resource IDs or Operation IDs.

## 7. Generic resource interaction model

UDAS defines generic resource kinds, not product business functions:

- **Property:** a readable and/or writable value, optionally observable.
- **Operation:** an action invoked through a request with defined input, result and lifecycle.
- **Event:** an asynchronous notification with a defined payload and delivery/reliability policy.
- **Protocol Control:** an operation reserved for protocol/session management rather than product business behavior.

A resource definition MUST identify its resource kind and provide the applicable schema and interaction metadata. Property, Operation and Event schemas MUST use their distinct schema entry points.

The protocol MUST preserve the distinction between transport acceptance, request receipt, operation acceptance, completion, failure and unknown outcome. A transport-level success MUST NOT be reported as business-operation success.

UDAS does not prescribe names or semantics for manufacturer resources such as temperature setting, brightness, operating modes, filter cleaning or sleep curves. Those are defined by the manufacturer under UDAS-VES.

## 8. Data types and value semantics

Every transmitted value MUST have an unambiguous logical type and wire representation. The applicable schema MUST define requiredness, nullability, bounds, enumeration behavior, unit, precision/resolution, maximum encoded length and compatibility behavior where relevant.

Core encoding rules include:

- Boolean values use the defined canonical representation; invalid encodings MUST be rejected.
- Integer widths and signedness MUST be explicit.
- Signed integers use the specified two's-complement representation.
- Fixed-point values MUST define wire type and scale in the schema; senders MUST NOT silently truncate, wrap, saturate or round outside the declared policy.
- Floating-point values MUST use the specified IEEE 754 representation where selected; NaN and infinities are rejected unless explicitly permitted.
- Strings use UTF-8 and lengths are measured in encoded octets.
- Missing fields, empty values and null values are distinct; null is not implicitly supported unless the schema explicitly defines it.
- Physical quantities MUST define a quantity kind and unit. Unit codes follow the unit rules in the Value Semantics chapter.

A receiver MUST reject malformed or out-of-range values according to the relevant schema and error rules.

## 9. Capability and device-model discovery

The device model describes the device identity, advertised capabilities and instantiated resources. A Capability represents a declared group or contract of functionality. A Resource represents a concrete Property, Operation or Event exposed by a device.

UDAS standardizes the structure and discovery mechanism for capability descriptions. It does not maintain a mandatory catalogue of product business capabilities.

Manufacturer-defined capability and resource identifiers MUST use a namespace controlled by that manufacturer and MUST follow UDAS-VES. A manufacturer MUST NOT claim another manufacturer's namespace or redefine a UDAS protocol identifier.

Every device conforming to the UDAS BLE Base Profile MUST expose the read-only well-known model Property `org.udas.core.device_model`. The baseline discovery path returns a complete bounded device model through this Property using ordinary REQUEST/RESPONSE interaction. Receivers MUST validate identifiers, schemas, references, versions and resource limits before exposing a model to applications. Pagination, snapshots and cursors are OPTIONAL and are introduced only when an actual model-size limit prevents a complete bounded response. Fragmentation is a transport accommodation for messages exceeding the negotiated transfer size; it does not create a separate capability-discovery transaction system.

## 10. Operation lifecycle, timeout and idempotency

An Operation definition MUST declare its execution model, input/result schema, idempotency and `timeout_ms`, plus applicable security requirements. Request-token deduplication, concurrency/rate limits, cancellation, progress and retained asynchronous status metadata are optional and are declared only when the Operation actually supports those behaviors.

The wire-level response lifecycle is resource-kind-specific:

- RECEIVED is an optional non-terminal acknowledgement that the request passed basic frame/TLV validation.
- A Property Read or Property Write completes synchronously. Its successful terminal response MUST be COMPLETED; Property does not use ACCEPTED.
- A synchronous Operation completes with one terminal COMPLETED, FAILED or UNKNOWN response.
- An asynchronous Operation uses ACCEPTED as the terminal response for the initial Request transaction. If the device declares an Operation Instance, later progress/completion is expressed through Events or readable Properties associated with that instance; the device MUST NOT send a second terminal RESPONSE on the original Transaction ID.
- FAILED and UNKNOWN responses carry the standard error envelope. UNKNOWN means the final outcome cannot currently be established, not that the operation was not executed.

These rules distinguish protocol receipt, acceptance of an asynchronous Operation and completion of a synchronous resource interaction.

A timeout does not prove that an operation did not execute. A Controller MUST NOT blindly retry a non-idempotent Operation. Request-token deduplication is optional; when an Operation requires it, the token MUST be distinct from the session Transaction ID and its scope, retention and duplicate-response behavior MUST be specified.

After disconnect, an unresolved operation MUST be represented as unknown unless a defined recovery/query procedure determines its outcome.

## 11. Event delivery and state consistency

Every Event MUST declare its payload schema in the Device Model. Its business trigger semantics MUST be documented by the applicable vendor/Profile contract; the current core Device Model Schema does not define a separate trigger field. BEST_EFFORT is the baseline delivery mode and MUST NOT carry EVENT_EPOCH/EVENT_SEQUENCE; it does not require acknowledgements, replay or retained event history. A device may expose a current-state Property for resynchronization.

Only an Event that explicitly declares an optional SEQUENCED or REPLAYABLE reliability profile MUST define its sequence scope and epoch/reset behavior. REPLAYABLE additionally MUST define retention and replay behavior; acknowledgement semantics are required only if that Profile explicitly uses ACK. GATT Notification/Indication delivery guarantees remain distinct from any such application-level reliability.

Stateful Properties SHOULD expose a state version or equivalent concurrency mechanism where stale writes or lost updates are possible. Conditional updates, cache freshness, resynchronization and conflict handling MUST follow the resource/session specifications.

## 12. Error handling

Errors MUST use the UDAS error model and registered error domains/codes. Implementations MUST distinguish protocol framing errors, session errors, resource/schema errors, authorization errors, transport errors and manufacturer-defined device/business errors.

An error response SHOULD provide a stable machine-readable code and MAY provide bounded diagnostic details. Diagnostic data MUST NOT disclose secrets, credentials or sensitive implementation state.

A receiver MUST NOT reinterpret an unknown error code as success. Retryability MUST be defined by the registered error-code default and the resource idempotency contract. The baseline RESPONSE does not carry retryable or retry_after_ms fields; any future retry-delay field requires a separate registered extension.

## 13. Security

UDAS reuses Bluetooth security mechanisms and does not define a replacement pairing protocol.

Implementations MUST distinguish:
- link encryption;
- link authentication;
- bonding;
- UDAS application authorization.

These are independent security dimensions. Encryption does not automatically grant application authorization; bonding does not imply permanent business permission.

Each protected Property and Operation MUST declare its required security policy. The Device MUST enforce authorization at the resource/action boundary, even where GATT characteristic permissions provide an additional transport-level gate.

Secrets and security-sensitive values MUST NOT be exposed through Device Model fields, public descriptive documentation or diagnostic errors.

## 14. Fragmentation and resource limits

Fragmentation is a transport adaptation mechanism. Reassembly MUST reconstruct the exact logical message byte sequence and MUST NOT alter message semantics.

Implementations MUST enforce finite limits for:
- maximum logical message size;
- maximum fragment size and count;
- maximum concurrent reassemblies;
- reassembly timeout;
- maximum device-model and resource-definition size;
- maximum schema depth and collection length;
- maximum active transactions and operations;
- limits for optional event retention or model pagination, only when those features are declared.

Malformed, overlapping, conflicting, oversized or expired fragments MUST be rejected and MUST NOT cause unbounded allocation or memory exhaustion. Disconnect MUST clear connection-scoped reassembly state.

The detailed fragment header and parameters are specified in [19 BLE Fragmentation](19-ble-fragmentation.md). Parameters remain subject to platform and MCU interoperability validation.

## 15. Versioning and extensibility

Protocol major version changes indicate incompatible protocol behavior. Minor or other subordinate version changes MUST follow the compatibility policy in the Version Compatibility chapter.

Unknown optional extensions MAY be ignored only where the relevant criticality and compatibility rules permit. Unknown mandatory semantics MUST NOT be silently executed or treated as understood.

Manufacturer extensions MAY add business capabilities, resources, parameters and enumerations through the schema-defined extension points in UDAS-VES. Descriptive labels and help text belong in accompanying documentation or application resources; arbitrary free-form metadata fields are not part of the current Device Model Schema. They MUST NOT:
- redefine core message types or header fields;
- redefine registered protocol Field IDs or Control IDs;
- change byte order or primitive encoding rules;
- bypass security, authorization, transaction or error rules;
- use a namespace not controlled by the manufacturer.

## 16. Conformance and interoperability

A conforming implementation MUST pass all applicable normative tests for the claimed protocol/profile version.

The conformance suite MUST cover:
- valid and invalid frame headers;
- TLV boundaries, unknown critical/non-critical fields and duplicate fields;
- Transaction ID allocation and response correlation;
- Protocol Info compatibility and reconnect; optional session handshake only for Profiles that require it;
- capability/model parsing and schema validation;
- value type, range, unit, precision and encoding boundaries;
- baseline synchronous Operation behavior and declared asynchronous Operation behavior; REQUEST_TOKEN/idempotency tests only where required by the resource;
- baseline best-effort Event delivery, plus sequencing/replay tests only for implementations declaring those optional profiles;
- authorization failures;
- fragmentation, malformed fragments and resource exhaustion boundaries;
- version compatibility and unknown extensions.

The release process SHOULD include at least one embedded Device implementation and independent Controller implementations on Android and iOS, plus cross-vendor testing using at least two distinct BLE chipset/protocol-stack combinations.

## 17. Implementation requirements summary

A production implementation:

1. MUST implement the mandatory GATT characteristics and discovery procedure for the claimed BLE profile.
2. MUST parse and validate complete UDAS logical messages before acting on them.
3. MUST enforce transaction correlation and distinguish protocol receipt from operation completion.
4. MUST validate every schema, value and resource boundary.
5. MUST enforce authorization on protected resources.
6. MUST implement bounded fragmentation/reassembly and finite resource limits.
7. MUST safely handle unknown fields, unknown extensions and unsupported versions.
8. MUST implement the error and disconnect/recovery behavior applicable to its profile.
9. MUST expose manufacturer business semantics only through conforming extension definitions.
10. MUST expose the required machine-readable Device Model through the Base Profile bootstrap Property; SHOULD publish automated conformance evidence.

## 18. Open issues before final 1.0 publication

This document is an integrated public review draft, not a declaration that all repository proposals are frozen. The Base Profile architecture and reference path are now defined; the following items require final review, allocation or external evidence before a final 1.0 release:

1. Allocate and publish the official 128-bit Service and Characteristic UUIDs through an authorized project/organization process.
2. Complete public review and freeze the 12-octet header, Message Type values, TLV Field ID allocation, criticality rules and registry governance. The current wire proposal is defined in the framing and registry chapters.
3. Confirm the optional CONTROL opcode schemas and per-opcode correlation rules for any Profile that elects to use them. The Base Profile does not require a business CONTROL opcode or a session handshake.
4. Complete a final cross-document review of Operation result statuses and asynchronous lifecycle behavior. The Base Profile requires no universal progress, cancellation or status-polling state machine.
5. Validate optional SEQUENCED/REPLAYABLE Event behavior, including sequence scope, epoch/reset and retention, with independent implementations. BEST_EFFORT remains the baseline and does not require ACK/replay.
6. Freeze the proposed 4096-octet logical-message capability, 5000 ms initial reassembly timeout and related buffer limits only after MCU, Android and iOS measurements.
7. Validate the 8-octet Protocol Info v1 record on real GATT implementations and finalize future version/profile evolution policy.
8. Complete security-level mapping, application authorization policy and authorization test vectors.
9. Complete a cross-implementation interoperability report using independent Controller and Device implementations.
10. Publish and validate the complete machine-readable schemas and golden vectors for every wire structure included in the frozen Base Profile; run shared value vectors against a second independent schema-aware implementation.

Until these items are resolved, implementers MUST treat explicitly marked Proposal fields and parameters as provisional and MUST NOT claim final UDAS Core Protocol 1.0 certification.

## 19. Relationship to UDAS-VES

UDAS Core Protocol defines the common technical contract. UDAS-VES defines how manufacturers package and declare their business extensions.

The division is:

| Concern | UDAS Core | UDAS-VES / Manufacturer |
|---|---|---|
| BLE service transport and logical framing | Defines | Implements |
| Transaction, error and security mechanisms | Defines | Uses |
| Primitive types and encoding | Defines | Selects within allowed types |
| Property/Operation/Event structures | Defines | Instantiates |
| Capability and Resource business identifiers | Defines namespace rules | Defines identifiers |
| Temperature, brightness, modes and product actions | Does not define | Defines |
| Business parameter ranges and enumerations | Defines representation constraints | Defines actual values |
| Device-specific algorithms and effects | Does not define | Defines |

If a manufacturer extension conflicts with a core protocol requirement, the core protocol requirement takes precedence. A business extension MUST NOT require a Controller to violate the core protocol.

## 20. Architecture decision — generic access and minimum profile

The binding design direction for cross-category device integration is documented in [UDAS Generic Access Architecture Decision](24-generic-access-architecture-decision.md). UDAS Core standardizes reusable transport, framing, data types, model structures and generic resource interactions. Product-specific business semantics remain in UDAS-VES. A small number of optional cross-category conventions, currently including logical Power, may be defined without requiring every device to implement them.

The minimum integration path is connection/profile validation, model discovery, generic Property/Operation/Event interaction and common error handling. Advanced reliability, pagination, replay, flow control and asynchronous-operation recovery are optional and must not be silently treated as baseline requirements. Existing proposal sections must be interpreted consistently with this decision; where wording conflicts, the decision document governs the intended architecture pending coordinated normative revision and wire-level validation.

## 21. Change history

- **1.0.0-draft.1:** Initial consolidated public review draft. Establishes the UDAS technical protocol boundary and consolidates the existing architecture, BLE profile, framing, resource model, value semantics, security, fragmentation and conformance proposals. Does not freeze unresolved proposal parameters.
