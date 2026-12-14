# 48 — Device Model Resource Workbench and Response Lifecycle

**Status:** Studio implementation note. Device Model parsing and request encoding are implemented as an initial structural/wire prevalidator; this is not a claim of complete JSON Schema Draft 2020-12 or VES validation.

## 1. Resource Workbench

The Resources page imports a Device Model JSON document (maximum 2 MB) or accepts pasted JSON. It displays the model identity, capabilities and resources. The parser checks:
- model and capability identifiers and versions;
- duplicate Capability and Resource IDs;
- Resource Kind and Capability references;
- orthogonal security policy values;
- Property access declarations;
- Operation input/result Schema presence, idempotency, execution mode and timeout;
- Event reliability and sequence-scope consistency;
- Schema type to UDAS wire-type mapping, nested member IDs, duplicate IDs, and bounded nesting.

The current parser deliberately reports that full Draft 2020-12 validation has not run. It must not be described as a complete Device Model or VES package validator.

## 2. Request encoding

resourceCodec.ts builds a complete logical REQUEST using the shared 12-byte header and the standard top-level fields RESOURCE_KIND, RESOURCE_ID, ARGUMENTS, REQUEST_TOKEN and STATE_VERSION. It uses the Device Model Schema to encode nested TLV values and does not create vendor-specific command IDs.

Supported initial wire encodings include U8/U16/U32/U64, I8/I16/I32/I64, F32/F64, UTF8, UTF8_JSON, BYTES, NESTED_TLV and ARRAY. UTF8_JSON object roots use the standard Schema-local Field ID=1 root wrapper, as required by the model-bootstrap mapping. Fixed-point values use the declared x-udas-scale. The encoder rejects type, range, step, precision, length, access and required-member violations rather than silently coercing values.

The Workbench generates an offline HEX preview and can now submit that exact byte sequence to the connected device after a guarded preflight. The send path requires SESSION_READY, Control Point mapping, negotiated ATT MTU, device logical-message limit, a unique session-scoped Transaction ID, and no other pending/unknown live REQUEST. It fragments and writes sequentially without automatic retry. Resources requiring link encryption, link authentication, mandatory Bonding or non-public application authorization are blocked because the current Windows BLE host cannot yet prove those security properties; this is intentionally fail-closed. Raw HEX expert mode remains separate. A raw REQUEST must still resolve to a loaded Device Model resource, pass the declared security/access checks, and include any mandatory Request Token; otherwise it is blocked. This prevents expert HEX entry from bypassing resource-level security policy.

Request Token is generated only when the resource explicitly declares request_token_required. The token is a deduplication key, not an authentication credential.

## 3. Response status decoding

resourceResponse.ts interprets RESULT_STATUS as:
- RECEIVED: basic frame and TLV structure validated; does not mean the business operation completed. Studio keeps the transaction open and restarts its response timeout, allowing a later terminal RESPONSE to correlate.
- ACCEPTED: asynchronous Operation accepted; the Request transaction is terminal and subsequent outcome is expressed through the declared Operation Instance / Event / Property resource.
- COMPLETED: operation reported successful completion.
- FAILED: requires ERROR_DOMAIN and ERROR_CODE.
- UNKNOWN: final outcome cannot currently be determined; never use it as permission to blindly retry a non-idempotent operation.

The parser also exposes RESOURCE_ID, DETAIL, STATE_VERSION, RESULT bytes and the 16-byte OPERATION_INSTANCE_ID when present. RESULT is decoded with the matching Property value_schema or Operation result_schema when the corresponding Device Model is loaded. It does not invent meanings for error-domain numbers.

Studio attaches the response status, resource identifier and Operation Instance ID to the correlated Interaction Timeline record and emits a diagnostic entry. Structural frame validity and semantic RESPONSE validity remain separate observations. Live raw REQUEST observations enter a 10-second provisional response timeout; expiry changes the request to RESULT_UNKNOWN and emits a warning rather than retrying. An interim RECEIVED response keeps the request open and restarts its timeout; ACCEPTED / COMPLETED / FAILED / UNKNOWN are treated as terminal for the initial request transaction. A subsequent matching RESPONSE is correlated as late, preserving the distinction between timeout and confirmed failure. Correlation is scoped to a BLE session generation, so a Transaction ID reused after reconnect cannot complete a stale request from the previous session. The typed send path applies each Operation's declared timeout_ms (or a 10-second default for resources without one). Raw HEX sends retain the 10-second default.

## 4. Operation lifecycle boundary

The current registry defines ACCEPTED as the terminal response to the initial asynchronous Invoke transaction. The optional operation-instance lifecycle after ACCEPTED must be represented by resources/events declared in the Device Model. Studio must not introduce withdrawn OPERATION_STATUS CONTROL opcodes or assume that every device exposes a universal operation-polling resource.

Incoming Event decoding is now implemented against the manually loaded Device Model. Both Nested TLV payloads and UTF8_JSON object roots are supported by the value decoder, with required-member and logical range/type checks. Events carrying an OPERATION_INSTANCE_ID are correlated to the accepted Invoke request in the same BLE session generation; no universal operation polling opcode or guessed lifecycle is introduced. The decoder resolves RESOURCE_ID, then applies the Event payload_schema to EVENT_PAYLOAD using Schema-local Nested TLV IDs; it validates required members, unknown Critical/non-critical members, sequence metadata for BEST_EFFORT versus SEQUENCED/REPLAYABLE resources, and optional Operation Instance ID. Decoded payloads and sequence metadata appear in the Interaction Timeline and diagnostic log. This is currently a receive-side semantic decoder only; it does not yet subscribe to resources at the UDAS level or correlate a complete asynchronous operation lifecycle.

The next stage is to complete security-state verification for encrypted/authenticated resources, add reconnect coordination, apply the full JSON Schema Draft 2020-12 validator, and expand live resource interoperability tests. No such full lifecycle or live resource request transmission is claimed by this document.

## 5. Validation boundary

Automated tests cover request bytes, scalar encodings, validation failures, response status mapping and malformed response fields. CI results must be checked against the exact branch HEAD. No physical BLE interoperability is implied by unit tests or CI.
