# UDAS Core Protocol Audit

**Document:** UDAS-CPA  
**Version:** 0.1.0-draft.4  
**Status:** Engineering Audit — Open Findings  
**Baseline:** main @ 11517a8fd14087de266e6ddea0c20ebc8db7ec38 (2026-12-14 consistency and SDK review)  
**Audit date:** 2026-12-14

## 1. Purpose and scope

This audit evaluates whether the current UDAS core documents, machine-readable registries, schemas, C reference codec, test vectors and CI define one implementable and interoperable protocol. A passing CI run is evidence only for the assertions actually exercised by that run; it is not evidence that the protocol is semantically complete or frozen.

The audit is based on the repository baseline identified above. Findings are classified as:

- **P0 — Release blocker:** permits unsafe interpretation, memory/resource compromise, or incompatible wire behavior in a purportedly conforming implementation.
- **P1 — Interoperability blocker:** independent implementations can reasonably make different decisions or cannot complete a required protocol flow.
- **P2 — Quality/clarity issue:** does not by itself block a minimal implementation, but should be resolved before final publication.

No finding in this document should be interpreted as a claim that cross-vendor hardware interoperability has been demonstrated.

## 2. Executive assessment

The architecture has a sound separation between transport, generic resource interaction and manufacturer-defined business capabilities. The distinction between Message Type, Field ID, CONTROL_OPCODE, Resource ID, Transaction ID, Request Token and Operation Instance ID is also directionally correct.

The protocol is **not ready for freeze**. Its largest gap is that several documents define identifier registries and high-level lifecycle intent without defining complete, machine-checkable message schemas and correlation rules for every protocol control exchange. The C codec currently validates only a subset of the framing contract. The current CI therefore gives a useful smoke-test signal, but not end-to-end protocol conformance.

## 3. Findings

### CPA-001 — CONTROL message correlation and response model is incomplete

- **Severity:** P1
- **Evidence:** `docs/12-message-framing.md` §12.5; `docs/15-session-lifecycle.md` §15.3–15.5; `docs/17-field-and-control-registry.md` §17.6.1–17.6.2.
- **Finding:** SESSION_HELLO/ACCEPT/REJECT use Transaction ID zero, while the registry leaves correlation for post-session controls unresolved. CAPABILITY_READ/CAPABILITY_DATA is described as a request/response-like exchange but CAPABILITY_DATA is a CONTROL message and no normative correlation, multi-block identity, terminal marker or failure response is specified. OPERATION_STATUS has no defined result message mapping.
- **Risk:** Independent clients may correlate control responses differently, accept stale capability blocks, or be unable to distinguish a final response from an intermediate block.
- **Required resolution:** Define per-opcode request/response direction, Transaction ID rule, required/optional fields, response opcode, error behavior, block/page identity, completion marker, duplicate handling and timeout. Use one uniform transaction model for all post-handshake control requests, or explicitly justify and test an exception.
- **Status:** Open; must be resolved before protocol freeze.

### CPA-002 — Reference C decoder does not enforce the complete framing contract

- **Severity:** P1
- **Evidence:** `reference/c/src/udas_codec.c`; `reference/c/tests/test_codec.c`; `docs/12-message-framing.md` §§12.2–12.5; `docs/17-field-and-control-registry.md` §§17.3–17.6.
- **Finding:** The decoder currently checks basic lengths, message type, Transaction ID rules for REQUEST/RESPONSE/EVENT, reserved base-header octets and TLV boundaries. It does not reject duplicate fields, unknown critical fields, fields used with disallowed message types, or malformed CONTROL messages that omit or repeat CONTROL_OPCODE or encode it with a length other than two octets. It also accepts header extensions although the base profile says senders use a 12-octet header and no extension-field semantics are defined.
- **Risk:** The reference implementation accepts frames that a stricter implementation may reject; malformed control traffic can reach higher layers with ambiguous meaning.
- **Required resolution:** Make the base decoder enforce the currently defined structural invariants; reject undefined header extensions until a versioned extension format exists; add negative tests and shared vectors. Keep message-specific required-field validation in a schema-aware layer.
- **Status:** Open; implementation work required.

### CPA-003 — Event stream identity and acknowledgement fields are insufficiently specified

- **Severity:** P1
- **Evidence:** `docs/15-session-lifecycle.md` §15.7; `docs/17-field-and-control-registry.md` §§17.3 and 17.6.2; `schemas/field-registry.json`.
- **Finding:** EVENT currently carries EVENT_EPOCH and EVENT_SEQUENCE but no explicit EVENT_STREAM_ID. EVENT_ACK_SEQUENCE is only a sequence field and does not identify the stream or epoch being acknowledged. EVENT_REPLAY has no registered start/end cursor fields. The lifecycle text refers to event_stream_id or event_epoch without a consistent wire-level definition.
- **Risk:** A controller cannot unambiguously acknowledge or replay multiple concurrent streams, distinguish a stream reset from sequence wrap, or safely resume after reconnect.
- **Required resolution:** Define stream identity and epoch semantics, sequence width/wrap policy, contiguous ACK semantics, replay range/cursor, retention expiry response, and persistence boundaries. Register the exact wire fields and test vectors.
- **Status:** Open; schema and registry change required.

### CPA-004 — Capability discovery lacks a normative snapshot and paging contract

- **Severity:** P1
- **Evidence:** `docs/17-field-and-control-registry.md` §§17.6.2 and 17.7; `docs/00-udas-core-protocol-specification.md` §§5 and 7; `schemas/field-registry.json`.
- **Finding:** CAPABILITY_READ and CAPABILITY_DATA are allocated, and a capability revision field exists, but page cursor, page index, snapshot identifier, page count/end marker, model digest and behavior when the model changes during pagination are not defined.
- **Risk:** A client can combine pages from different model revisions or silently miss resources.
- **Required resolution:** Define snapshot-consistent pagination with an immutable snapshot/revision token, opaque cursor, bounded page size, explicit end-of-list, restart behavior and optional digest. Test empty, single-page, multi-page, stale-cursor and model-changed cases.
- **Status:** Open; schema and registry change required.

### CPA-005 — Fragmentation limits and receiver state machine are not fully normative

- **Severity:** P1
- **Evidence:** `docs/19-ble-fragmentation.md`; `tests/test_vectors.py`; `tests/vectors/fragmentation.json`.
- **Finding:** The current tests validate a simplified in-memory reassembly path, but the protocol does not yet fully specify transfer-ID allocation scope/reuse, concurrent transfer limits, timeout behavior, exact duplicate-fragment handling, out-of-order policy, resource reservation, abort semantics or recovery after a conflicting overlap. The documented 7-octet header and ATT payload assumptions also need a single unambiguous rule for the minimum legal fragment data length and negotiated MTU.
- **Risk:** Implementations can disagree on whether out-of-order or duplicate fragments are valid and can allocate unbounded state or retain poisoned transfers.
- **Required resolution:** Specify a bounded receiver state machine, transfer-ID scope, exact duplicate rules, overlap/conflict behavior, maximum message size, maximum concurrent transfers, aggregate buffer budget, timeout, abort/cleanup and MTU-derived fragment payload. Exercise adversarial vectors.
- **Status:** Open; protocol and test expansion required.

### CPA-006 — Error model is not fully mapped to message and lifecycle behavior

- **Severity:** P1
- **Evidence:** `docs/14-error-registry.md`; `docs/12-message-framing.md` §12.5; `docs/17-field-and-control-registry.md` §17.5.
- **Finding:** The error registry defines domains, codes and a retryable default, but no complete normative mapping says which errors are returned as RESPONSE, which failures terminate a session, how error payload fields are required, whether retryability is an immutable property of a code or contextual metadata, or how errors apply to CONTROL exchanges and asynchronous operations.
- **Risk:** Clients may retry unsafe operations, fail to distinguish local transport errors from remote protocol errors, or parse error responses inconsistently.
- **Required resolution:** Define a canonical Error object and per-message error envelope; distinguish code-level retry guidance from per-occurrence retry_after/context; specify operation terminal errors and control rejection behavior. Add vectors for each error class.
- **Status:** Open; schema and reference validation required.

### CPA-007 — Vendor resource-to-capability association is inferred from identifiers

- **Severity:** P2
- **Evidence:** `schemas/device-model.schema.json`; `docs/21-vendor-extension-specification.md`; `tests/validate_vendor_extension.py`.
- **Finding:** The semantic validator currently infers resource ownership through identifier-prefix matching rather than an explicit relationship. This couples identity naming to model graph semantics and makes shared resources or multiple-capability references difficult to express.
- **Risk:** Vendors may create ambiguous or brittle models; validators can reject legitimate reuse or accept unintended prefix matches.
- **Required resolution:** Introduce an explicit capability reference/association model, define whether a resource may belong to multiple capabilities, and validate referential integrity independently of identifier spelling.
- **Status:** Open; VES/schema migration required.

### CPA-008 — Protocol version and header-extension acceptance need a single rule

- **Severity:** P1
- **Evidence:** `docs/12-message-framing.md` §12.2; `reference/c/src/udas_codec.c`; `docs/15-session-lifecycle.md` §15.3–15.4.
- **Finding:** The base header contains Protocol Major but no explicit minor version in the header; minor version is negotiated in CONTROL fields. The C decoder accepts any nonzero major and header lengths greater than 12, without a defined interpretation of extension bytes or compatibility behavior for an unknown major.
- **Risk:** A parser may accept a message whose version semantics it does not understand, or disagree on how extension bytes are handled.
- **Required resolution:** Define Protocol Info bootstrap version, accepted major/minor compatibility rules, exact base header length, extension mechanism and unknown-version rejection. Until extension semantics are defined, base-profile decoders should require Header Length=12.
- **Status:** Open; framing and session rules must be aligned.

### CPA-009 — CONTROL opcode schemas are not machine-readable

- **Severity:** P1
- **Evidence:** `schemas/field-registry.json`; `docs/17-field-and-control-registry.md`; `tests/test_field_registry.py`.
- **Finding:** The JSON registry stores opcode value, name, direction, encoding and proposal status, but not each opcode's allowed session states, Transaction ID rule, required/optional field set, response mapping, idempotency, timeout or cardinality. The test verifies uniqueness and textual presence, not message validity.
- **Risk:** Documentation and implementations can drift while registry CI remains green.
- **Required resolution:** Add machine-readable control-message definitions and tests that validate each opcode against its schema and the field registry.
- **Status:** Open; registry model expansion required.

## 4. Priority implementation sequence

1. Close CPA-002 and CPA-008 first: align the base C decoder and framing rules, then add negative vectors.
2. Define a uniform post-handshake CONTROL transaction contract and machine-readable opcode schemas (CPA-001, CPA-009).
3. Define event stream identity/ACK/replay and capability snapshot pagination (CPA-003, CPA-004).
4. Specify bounded fragmentation state and adversarial tests (CPA-005).
5. Normalize error envelopes and retry semantics (CPA-006).
6. Migrate VES to explicit capability/resource associations (CPA-007).

## 5. Freeze gate

UDAS Core MUST NOT be declared frozen until all P1 findings are closed, the C reference implementation and at least two independent client implementations pass the same golden vectors, and at least two independent device/controller implementations complete interoperability testing. Hardware interoperability, BLE platform behavior, reconnect recovery and security behavior require real-device evidence; schema validation and CI alone are insufficient.

## 6. Audit maintenance

Each finding must be closed by a concrete specification change and corresponding machine-checkable test. A finding is not closed merely because explanatory prose has been added. If a design decision remains provisional, the affected item must remain explicitly marked Proposal and must not be represented as a frozen compatibility commitment.

## 7. Remediation checkpoint — 2026-12-14

The following baseline findings have received implementation changes after the audit baseline. These are partial closures, not a declaration that the whole protocol is complete:

- **CPA-002 / CPA-008 — Partially remediated:** the C reference decoder now rejects non-12-octet base headers, non-zero reserved flags, duplicate registered fields, registered fields used with disallowed message types, unknown critical fields, and CONTROL messages without exactly one two-octet CONTROL_OPCODE. C negative tests cover these cases. Message-specific required-field schemas and negotiated version behavior remain open.
- **CPA-007 — Remediated at schema/validator level:** UDAS-VES 0.3.0-draft.1 and Vendor Extension Package 1.1 require explicit capability_refs; the semantic validator checks referential integrity and permits deliberate multi-capability sharing. Legacy packages without the field require migration.
- **CI evidence:** GitHub Actions run #49 for commit 3e5affa9a529134c986735abafb453ff84a10c56 completed successfully, including C build/smoke tests, device-model schema, vendor package tests, semantic validation, golden vectors, identifier registry and JSON validation. Subsequent VES schema/documentation commits are queued or must be verified separately before being considered covered by CI.

The remaining P1 findings (CPA-001, CPA-003, CPA-004, CPA-005, CPA-006 and CPA-009) remain open.

### Verified CI closure update

- GitHub Actions **Run #65** completed successfully for commit `24f15e88acf453808b36da127fb5e04b4ed888c0`: [UDAS Reference Checks](https://github.com/renwhitepeng/UDAS_STD/actions/runs/49248773950).
- The successful run includes the updated C reference decoder and negative tests, Device Model Schema tests, Vendor Extension Package 1.1 tests, semantic validator, golden vectors, identifier registry and JSON artifact validation.
- **CPA-007 is closed for the current schema/validator contract.** Explicit `capability_refs` is required and validated; the sample sensor model and vendor package have been migrated. This does not prove that every future vendor model is semantically correct; it establishes a machine-checkable association rule.
- **CPA-002 remains partially open:** the reference decoder now enforces the registered-field and CONTROL_OPCODE structural rules listed above, but full per-message required-field schemas, unknown extension registry loading, and message-level semantic validation remain unimplemented.
- **CPA-008 remains partially open:** the base header behavior is now strict, but protocol major/minor negotiation and forward-compatibility policy still require a normative contract.


## 8. Minimal interoperability and implementation-cost reassessment — 2026-12-14

This reassessment applies the UDAS Generic Integration Principles in `docs/23-generic-integration-principles.md`. It does not silently freeze wire behavior or close the findings above. It changes the remediation approach: first establish the smallest interoperable baseline, then retain advanced mechanisms only where a demonstrated cross-device requirement justifies their cost.

### 8.1 Baseline versus optional mechanisms

| Existing proposal / finding | Minimality assessment | Recommended disposition |
|---|---|---|
| SESSION_HELLO / SESSION_ACCEPT | A common version/profile bootstrap may be required if Protocol Info alone cannot establish compatibility. | Keep only the smallest necessary handshake contract; avoid a general negotiation framework unless needed. |
| SESSION_REJECT | A failed handshake needs an unambiguous failure outcome. | Keep only if the handshake cannot use an existing defined response/error form. |
| CAPABILITY_READ / CAPABILITY_DATA | Device-model discovery is required, but a dedicated CONTROL exchange is not inherently required. | Prefer a normal REQUEST/RESPONSE access to a well-known model resource or an equally simple bootstrap mapping. Do not define a second transaction system for model transfer. |
| Capability pagination / snapshot | Small models can be returned as one bounded model document. | Optional only when real model-size limits require it. Do not require cursors, snapshots or digests for every device. |
| EVENT_ACK / EVENT_REPLAY | Basic event delivery does not imply durable delivery or history recovery. | Keep best-effort event delivery as the baseline. ACK/replay belongs in an optional reliability profile only where loss recovery is a product requirement. |
| OPERATION_STATUS | Synchronous operations need no separate status query. | Use the declared Operation result/event model. A status resource/query is needed only for asynchronous operations that expose retained status. |
| FLOW_CONTROL | A separate protocol control operation adds state and interoperability burden. | Do not require it in the baseline. First use negotiated message limits, bounded queues and transport behavior; add an optional mechanism only if actual backpressure requirements cannot be met. |
| SESSION_CLOSE | BLE disconnect and bounded session timeout already provide termination. | Do not require a dedicated close exchange in the baseline. Keep graceful close optional only if a concrete resource-cleanup requirement is demonstrated. |
| Request Token | Transaction ID already correlates one request and response within a session. | Optional; require only when a resource declares cross-retry deduplication necessary, especially for non-idempotent operations. |
| Operation Instance ID | Synchronous operations do not need a durable instance identity. | Required only for asynchronous operations whose lifecycle extends beyond the initial response. |
| Event sequence / epoch | Best-effort events do not need replay-grade ordering state. | Optional with sequenced/replayable event reliability; do not burden best-effort event implementations. |
| Fragmentation | A logical message may exceed one GATT attribute transfer. | Retain a simple bounded fragmentation rule only for messages that exceed the negotiated transfer size. Avoid requiring advanced concurrent-transfer and replay machinery without evidence. |
| Error envelope | Independent implementations need common failure interpretation. | Keep a small stable core error envelope and code set; defer vendor-specific detail and complex retry policy to extensions/context. |

### 8.2 Required simplification questions before implementation

For each remaining P1 finding, the owner must answer:

1. Does the missing behavior block the smallest device from completing connection, model discovery and a basic resource interaction?
2. Can the behavior be expressed using an existing REQUEST/RESPONSE/RESOURCE interaction?
3. Is it needed by all conforming devices, or only by devices declaring an optional capability?
4. What is the smallest bounded rule that prevents ambiguous interpretation?
5. What measurable interoperability failure justifies the additional field, opcode or state?

A P1 label in the original audit does not automatically mean every proposed advanced mechanism must become mandatory. The finding may be resolved by simplifying or removing an unnecessary mechanism, provided the resulting baseline is explicit and testable.

### 8.3 Revised implementation order

1. Define the minimal end-to-end path: connect, bootstrap/version check, obtain model, read/write a Property, invoke a synchronous Operation, receive a basic Event, and report a common error.
2. Reduce the CONTROL registry to protocol lifecycle actions that cannot be represented by the generic resource model. Do not implement all currently listed opcodes merely because values have been proposed.
3. Make advanced event reliability, asynchronous operation tracking, model pagination and flow control optional and capability-declared.
4. Keep message framing and fragmentation bounded and deterministic, but avoid mandatory complexity not used by the baseline.
5. Build a small generic SDK path that consumes a device model without product-specific protocol parsing.
6. Add optional-profile tests only for implementations that advertise those optional capabilities.

### 8.4 Non-decisions

This reassessment does not yet delete or reassign any registered proposal value, define the final model-bootstrap resource, freeze the Power resource identifier, or change the wire format. Those changes require coordinated updates to the core specification, registry, schemas, reference codec, examples and golden vectors. Until then, all affected entries remain proposals and must not be presented as frozen requirements.


## 9. Architecture decision checkpoint — 2026-12-14

The design decisions from the minimality reassessment have been consolidated in [UDAS Generic Access Architecture Decision](24-generic-access-architecture-decision.md).

This checkpoint changes the remediation criterion: an audit finding is not automatically resolved by implementing every previously proposed mechanism. The owner may close a finding by defining a smaller interoperable baseline and explicitly classifying advanced behavior as optional or deferred, provided the baseline has deterministic wire semantics and test coverage.

The next technical gate is to align Protocol Info/model bootstrap, message schemas and the generic SDK path. The Power convention is an optional standard Property, not a new command. The ten CONTROL opcode values remain proposals; only the minimal handshake candidates may be used by the baseline, while other operations are deferred or optional as described in the decision record.

The earlier finding list remains historically useful. Items concerning replay, pagination, flow control, asynchronous operation recovery and advanced fragmentation must be reassessed against the minimum-profile requirement before being treated as P1 implementation blockers. This checkpoint does not claim that all findings are closed or that device interoperability has been demonstrated.


## 10. Normative consistency audit checkpoint — 2026-12-14

This checkpoint records a repository-wide review of the current minimum-profile decisions against the detailed core chapters, device-model schema and field/control registry. It supersedes earlier implementation-order statements in Sections 3–4 where those statements treated optional mechanisms as mandatory baseline work.

### 10.1 Conflicts found and corrected

| Area | Conflict found | Current disposition |
|---|---|---|
| Operation metadata | The resource-model prose required token, cancellation, concurrency, rate-limit and retained-result metadata even though the schema and minimum-profile decision treated most as optional. | The minimum Operation contract is aligned to the schema-required input/result schemas, execution, idempotency and timeout. Advanced lifecycle metadata is optional and must be explicitly declared. |
| Event metadata | The resource-model prose required sequence scope, event retention and timestamp quality for every Event, conflicting with BEST_EFFORT schema behavior. | BEST_EFFORT is the baseline and requires no sequence, ACK, replay or retained history. Sequence/epoch/retention apply only to explicitly declared SEQUENCED/REPLAYABLE extensions. |
| Session lifecycle | Earlier sections required general negotiation parameters, cross-session token recovery, event replay and resource/cache declarations despite the minimum session profile. | Protocol Info compatibility validation is the baseline. Explicit handshake and advanced recovery are conditional/optional. Disconnect ends the session and unresolved outcomes remain unknown unless a declared recovery mechanism exists. |
| Message framing | EVENT prose previously required Event Sequence for every event; CONTROL examples implied capability discovery and advanced control as baseline. | Base Event does not require sequence. CONTROL is restricted to protocol/session functions; advanced control operations are optional and not a baseline dependency. |
| CONTROL registry | Opcode tables and operation-detail rows described pagination, event replay, operation status, flow control and close as if they were normal protocol operations. | Registry entries remain unfrozen proposals. CAPABILITY_READ/DATA are not used for baseline discovery; other advanced operations are optional and lack complete interoperable wire definitions. |

### 10.2 Current finding disposition

| Finding | Minimum-profile impact | Current status |
|---|---|---|
| CPA-001 — CONTROL correlation and handshake schemas | Does not block the baseline when Protocol Info is sufficient and no handshake is used. A Profile that requires SESSION_HELLO still needs a complete message schema and test vectors. | Conditional/open for explicit-handshake Profiles; not a baseline blocker. |
| CPA-002 — Message-specific required-field schemas | Generic REQUEST/RESPONSE/EVENT/CONTROL field requirements, EVENT_PAYLOAD and nested Schema-local member encoding are specified; the Python reference SDK now parses Device Models and encodes/decodes values generically. | Partially addressed; C codec remains structural; Python schema-driven parsing is implemented and tested against sensor and climate models. Cross-language golden vectors and independent implementation parity remain. |
| CPA-003 — Event stream/ACK/replay fields | Not required for BEST_EFFORT baseline events. | Reclassified as optional extension work; not a baseline blocker. |
| CPA-004 — Capability pagination/snapshot | Baseline discovery uses org.udas.core.device_model as a read-only Property with UTF8_JSON and a single bounded response; pagination/snapshot are not baseline requirements. | Defined as a proposal; 4000-octet document / 4096-octet message bounds still require hardware and cross-platform validation. |
| CPA-005 — Fragmentation limits and receiver behavior | Fragmentation is required only when a logical message exceeds one negotiated GATT transfer; the format and final resource limits remain provisional. | Open; baseline transport blocker for messages requiring fragmentation and mandatory before freezing the BLE Profile. |
| CPA-006 — Error response mapping | RESPONSE requires RESULT_STATUS; FAILED/UNKNOWN require ERROR_DOMAIN and ERROR_CODE; retryability is registry metadata, not an unregistered wire field. | Baseline error envelope specified, covered by golden vectors and decoded by the Python Resource Client; C structural decoder and cross-vendor error tests remain. |
| CPA-007 — Resource/capability association | Explicit capability_refs and referential validation are implemented. | Closed for the current schema/validator contract; CI evidence must be kept current. |
| CPA-008 — Protocol version/header compatibility | Protocol Info v1 is an 8-octet GATT record with format/version fields and max_logical_message; same-major compatibility rules are specified and a C parser plus golden vectors exist. | Wire proposal and C/Python reference parsers implemented; real GATT Read, Android/iOS parity and final profile freeze remain. |
| CPA-009 — Machine-readable schemas for all CONTROL opcodes | Advanced opcodes are not baseline requirements and should not be implemented merely because proposal numbers exist. | Reclassified: complete schemas are required only for any optional opcode/profile that is actually standardized; minimal explicit-handshake schema remains conditional/open. |

### 10.3 Remaining cross-document and implementation decisions

1. Validate the Protocol Info v1 8-octet record on real GATT Read implementations and verify Android/iOS parsing parity.
2. Validate the 4000-octet model document and 4096-octet logical-message limits against representative MCU memory, ATT_MTU and mobile BLE stacks; revise only from measured evidence.
3. Schema-driven value encoding golden vectors now cover Boolean, integers, fixed-point, UTF-8, BYTES, nested objects, arrays, empty containers and UTF8_JSON bootstrap. Run the same vectors against an independent second-language value codec when it is implemented; the C reference codec intentionally remains a structural framing decoder.
4. Measure the BLE fragmentation receiver's provisional timeout and buffer budget on representative MCU/Android/iOS stacks, and validate low-MTU behavior. The bounded C receiver and vectors now exist; platform transport behavior remains unverified.
5. Add independent Controller/Device implementations and cross-vendor tests; no document-only or CI-only result substitutes for real hardware interoperability.

### 10.4 Verification boundary

The changes in this checkpoint define a much more complete minimum-profile contract, but they are not proof of cross-vendor hardware interoperability. Automated tests now cover BEST_EFFORT Event without sequence metadata, optional advanced Operation metadata, schema-local member IDs, bounded arrays, generic message layouts, the failed-response envelope, EVENT_PAYLOAD, Protocol Info v1 and 10 language-neutral value-encoding vectors. The C reference implementation covers structural messages, Protocol Info decoding and bounded BLE fragment reassembly. The Python reference SDK loads sensor and climate Device Models and exercises generic Property, Operation and Event paths; Android/iOS and independent third-party implementations remain unverified. Android/iOS and physical-device interoperability remain unverified until independently executed and recorded.

### 10.5 Minimum-profile implementation checkpoint

- The baseline no longer requires SESSION_HELLO, CAPABILITY_READ/CAPABILITY_DATA, EVENT_ACK/EVENT_REPLAY, OPERATION_STATUS, FLOW_CONTROL or SESSION_CLOSE.
- The baseline Event delivery class is BEST_EFFORT. Event sequence, epoch, retention and replay are optional declarations.
- The baseline Operation contract is synchronous/asynchronous execution, input/result Schema, idempotency and timeout. Cross-retry Token, instance tracking, cancellation and retained status are conditional.
- Device-model discovery is one generic Property Read of org.udas.core.device_model, with UTF8_JSON as the current wire proposal. The bootstrap Property is profile-reserved and is not repeated inside the model it returns.
- Schema-local member identifiers use x-udas-member-id and are scoped to the parent object Schema; they are not global Field IDs and do not require central allocation.
- Fragment reassembly uses caller-owned buffers, one active transfer per direction, a coverage bitmap, monotonic non-reused Transfer IDs and timeout cleanup; no dynamic allocation or mandatory ACK/replay was introduced.
- The Python reference SDK implements model-driven Property/Operation/Event handling. It contains no device-category-specific branches; sensor and climate models pass through the same Resource Client and Value Codec.



## 9. Consistency review checkpoint — 2026-12-14

This checkpoint re-reads the current core overview, message framing, resource model, session lifecycle, field/control registry, fragmentation proposal, VES, machine-readable registries and C reference tests. It supersedes earlier priority statements above where they imply that optional protocol mechanisms must be implemented for the minimum profile.

### 9.1 Findings corrected in this review

- **Core Event correlation wording:** the integrated core overview previously said that an Event uses an Event sequence. This contradicted the framing chapter and minimum profile. It now states that every baseline Event uses Transaction ID = 0, BEST_EFFORT Events do not require a sequence, and EVENT_EPOCH/EVENT_SEQUENCE apply only to explicitly declared SEQUENCED/REPLAYABLE extensions.
- **Event reliability scope:** the core overview now explicitly classifies acknowledgement, replay, deduplication and recovery as optional extensions; BEST_EFFORT remains the baseline.
- **Model bootstrap registry wording:** the CONTROL registry previously said that the well-known model Property identifier and encoding were still pending definition. It now points to the current proposal, `org.udas.core.device_model` with `UTF8_JSON`, and to the resource convention registry. These values remain proposals pending interoperability validation; this wording change does not freeze them.
- **Compatibility terminology:** the integrated core overview now describes protocol/Profile compatibility validation and an optional handshake where required, rather than implying that all devices must run a general version-negotiation procedure.

### 9.2 Current minimum-profile disposition

| Finding | Current disposition | Minimum-profile impact |
|---|---|---|
| CPA-001 CONTROL correlation / handshake schema | Optional handshake schema remains conditional and open. Advanced CONTROL proposals are not baseline operations. | Does not block a profile whose Protocol Info is sufficient; blocks any Profile that mandates the handshake until its wire schema and vectors are complete. |
| CPA-002 message-specific validation | C decoder is structural; Python schema-aware reference path and generic resource interactions have additional coverage. Cross-language parity and independent implementations remain. | Partially open; generic controller/device implementations must validate message-specific fields before acting. |
| CPA-003 Event stream / ACK / replay | Optional reliability extension only. | Not a baseline blocker for BEST_EFFORT Events. |
| CPA-004 model pagination / snapshot | One bounded generic Property Read is the baseline; pagination is size-driven optional work. | Not a baseline blocker while the complete model fits the declared bound. |
| CPA-005 fragmentation | Bounded format and C reassembly implementation/tests exist, but platform behavior and final limits are not validated on MCU, Android and iOS. | Remains a BLE Profile release blocker for fragmented transfers and before Profile freeze. |
| CPA-006 error mapping | Baseline RESPONSE envelope and error registry mapping are specified; cross-implementation error behavior still needs parity tests. | Not a reason to add retryability fields or a new control exchange to the baseline. |
| CPA-007 capability/resource association | Explicit `capability_refs` and referential validation are implemented. | Closed for the current schema/validator contract. |
| CPA-008 version/header compatibility | Protocol Info v1 and strict 12-octet base-header behavior are implemented in reference code and vectors; real GATT and cross-platform validation remain. | Partially open; no undefined header extension is accepted by the base decoder. |
| CPA-009 CONTROL opcode schemas | Complete schemas are needed only for optional opcodes that are actually standardized; handshake schema is conditional. | Advanced opcode schemas are not a baseline blocker. |

### 9.3 Verification boundary and next work

The C test suite exercises structural message decoding, Protocol Info parsing and bounded fragment reassembly, including duplicate fragments, conflicting overlaps, out-of-order delivery, skipped Transfer IDs, timeout cleanup and Transfer ID exhaustion. This is useful reference evidence, not proof of mobile/MCU transport interoperability.

The next implementation work is therefore deliberately narrow:

1. Keep the baseline message and resource schemas authoritative, and add cross-language golden vectors for message-specific REQUEST/RESPONSE/EVENT semantics.
2. Verify fragmentation at ATT_MTU=23 and larger negotiated MTUs on representative MCU, Android and iOS implementations; only measured results may change the provisional limits.
3. Validate the 4000-octet model document and 4096-octet logical-message bounds against actual encoded response overhead and platform/device memory.
4. Add at least one independent implementation pair and a second device model family without changing the generic parser.

Do not implement EVENT_ACK, EVENT_REPLAY, OPERATION_STATUS, FLOW_CONTROL, SESSION_CLOSE, pagination, or cross-session operation recovery merely to close historical audit rows. They remain optional or deferred unless a concrete interoperability requirement justifies a separately specified extension.

This checkpoint does not declare UDAS 1.0 frozen. UUID allocation, final profile parameters, physical-device interoperability, Android/iOS behavior and independent implementation parity remain open.


### 9.4 Protocol-major decoder rule — 2026-12-14

The consistency review also found that the C base decoder rejected Protocol Major = 0 but accepted any other non-zero major, even though this decoder implements the UDAS 1.x base framing and Protocol Info compatibility requires major version 1. The base codec now defines `UDAS_PROTOCOL_MAJOR = 1` and returns `UDAS_ERR_VERSION` for any other message-header major. The Python golden-vector parser applies the same rule; a Protocol Major = 2 negative vector is shared by the host vector suite, and a corresponding negative C test was added. Chapter 12 states the matching normative rule. This is a strict base-decoder rule, not a general version-negotiation mechanism.

The first SDK test attempt failed because the new test fixtures contained escaped byte literals of the wrong length; the fixture was corrected in the next commit. GitHub Actions run [49264119895](https://github.com/renwhitepeng/UDAS_STD/actions/runs/49264119895) then completed successfully on commit `11517a8fd14087de266e6ddea0c20ebc8db7ec38`. All workflow steps passed: C build and smoke tests, Device Model Schema, VES package/schema/semantic checks, protocol golden vectors, C/registry parity validation, Python SDK tests, and JSON artifact validation. This is automated reference evidence only; it does not establish hardware interoperability.

A registry parity check was also added to `tests/test_field_registry.py`. It compares the C decoder's hand-written Field ID-to-Message Type masks against `schemas/field-registry.json`; a direct content comparison confirms the current 25 standard field entries match. This avoids code generation while making future drift fail the registry test.


## 10. Device Model / VES schema alignment review — 2026-12-14

A second documentation-to-schema pass found that the older prose required several runtime fields that the current device-model.schema.json does not define: resource display name/category/applicability/lifecycle fields, capability display metadata/dependency lists, and a machine-readable Event trigger. The schema intentionally keeps the generic runtime model smaller. Chapter 13 and VES now distinguish the required on-device fields from manufacturer documentation:

- A Resource's baseline model identity/association is resource_id, capability_refs, kind and security, plus the kind-specific Schema and fields required by the current JSON Schema.
- A Capability entry requires capability_id and version; optional required and constraints are available. Resource association is represented once through capability_refs, not a duplicated resource list.
- Human-readable labels, capability descriptions, business trigger conditions, migration notes and runtime availability explanations are manufacturer documentation unless a future schema explicitly standardizes fields for them. A generic parser must not depend on them.
- The baseline bootstrap response contains one complete bounded Device Model. Model pagination is optional and separately specified; BLE fragmentation only transports a logical message and does not define pagination.
- The baseline does not mandate a generic model-change notification mechanism. Runtime changes must follow a separately specified Profile/vendor contract.

These changes deliberately remove implied fields rather than expanding the Device Model schema. No new core fields, opcodes or lifecycle mechanisms were added.

The VES metadata section was also aligned with the strict schema: Device Model and Vendor Extension Package 1.1 currently expose no general free-form metadata field. Descriptive labels and help text belong in accompanying documentation/application resources; vendors must not insert arbitrary keys into a model that uses additionalProperties=false.

The Capability contract also now states that an omitted optional Device Model field `required` defaults to false. Only an explicitly required Capability can block operations that depend on an unknown Capability. This avoids treating an absent optional boolean as an implicit mandatory feature.

The Base Profile bootstrap requirement is now explicit across the core overview, Device Resource Model, VES, architecture decision and machine-readable convention registry: every UDAS BLE Base Profile device exposes read-only org.udas.core.device_model through generic Property Read. The 4000/4096-octet bounds remain provisional. This is a required protocol bootstrap resource, not a product Capability and not a second discovery transaction.

### 9.5 Generic Python SDK and device-side reference — 2026-12-14

The repository now includes a schema-driven Python reference SDK: Device Model bootstrap parsing, generic Property/Operation/Event Resource Client, generic device-side Resource Server, nested TLV/array value codec, state-versioned Property support and language-neutral value golden vectors. The same code path is exercised with sensor and climate Device Models.

GitHub Actions **Run #361** completed successfully for code commit `74c23497b56c2b2d5085558ac269d04ab11f5e4e`: [UDAS Reference Checks](https://github.com/renwhitepeng/UDAS_STD/actions/runs/49265848907). C build/smoke tests, Device Model Schema, VES validation, semantic validation, protocol golden vectors, identifier registry, Python SDK tests (**41 passed**) and JSON artifact validation all passed.

This closes a substantial reference-implementation gap, not the independent-implementation requirement. The Python SDK is a reference, not a second independent implementation; Android/iOS BLE adapters, third-party implementations and real hardware interoperability remain open.

The optional STATE_VERSION contract is now explicit end-to-end: a versioned Property Read must return value and version from one atomic snapshot; a versioned Write must atomically compare the expected version and commit, with the response value/new version tied to that same commit. The Python Resource Server reference API uses PropertyReadResult/PropertyWriteResult rather than a racy separate version getter, and the tests cover the atomic handler contract. Non-versioned Properties do not pay this cost.
