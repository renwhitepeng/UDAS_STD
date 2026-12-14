# 46 UDAS Studio BLE Session Bootstrap

## Purpose

This increment defines the baseline UDAS BLE session bootstrap that follows native GATT connection. It is intentionally aligned with the existing BLE Profile and Session Lifecycle proposals rather than introducing a new mandatory handshake.

Relevant normative proposals:
- `docs/11-ble-profile.md`: GATT service roles, Protocol Info, Data subscription, transport boundaries.
- `docs/15-session-lifecycle.md`: baseline session state and optional explicit handshake.
- `docs/19-ble-fragmentation.md`: logical-message fragmentation and bounded reassembly.

These source documents are proposals and are not frozen standards. The Studio implementation must display that status and must not present the current profile as formally certified.

## Baseline bootstrap sequence

1. Establish a native GATT connection.
2. Discover the UDAS service and required characteristics: Control Point (Write), Data (Notify), Protocol Info (Read).
3. Validate required characteristic properties.
4. Read Protocol Info and parse the format-v1 fixed prefix:
   - format_version: U8, must be 1
   - record_length: U8, must equal the exact read length and be at least 8
   - protocol_major / protocol_minor: U8
   - profile_major / profile_minor: U8
   - max_logical_message: U16 LE, includes the 12-byte UDAS header and must be nonzero; baseline BLE compatibility additionally requires at least 4096 bytes
   - optional trailing bytes are preserved but not interpreted by the baseline implementation
5. Require protocol_major=1 and profile_major=1 for this baseline implementation. Minor versions are additive and do not independently cause rejection.
6. Subscribe to Data Notify and wait for the platform's successful subscription result.
7. Only then enter SESSION_READY and enable UDAS message exchange.

The baseline does not require SESSION_HELLO, a capability bitmap exchange, or a mandatory SESSION_CLOSE. An explicit CONTROL handshake is only used when a future selected profile explicitly requires it and its wire schema is frozen.

## Implementation in this increment

`studio/src/domain/udasSession.ts` provides:
- Protocol Info v1 parser and field validation.
- Optional-tail preservation.
- Protocol/Profile major-version compatibility check.
- A pure state transition model: GATT_CONNECTED → PROFILE_READY → SESSION_READY.
- Explicit INCOMPATIBLE, ERROR and DISCONNECTED outcomes.

`studio/src/domain/udasSession.test.ts` covers baseline and optional-tail vectors, malformed lengths, unsupported format, zero major versions, invalid message limit, minor-version compatibility, major-version incompatibility and lifecycle ordering.

The parser and state model are wired into the Devices page. Because the official 128-bit service/characteristic UUIDs have not been allocated, the operator manually maps three discovered GATT characteristics to Control Point, Data and Protocol Info. Studio validates their GATT properties, reads Protocol Info, validates baseline compatibility, subscribes Data, and only then marks SESSION_READY. The Control Point mapping is validated. After SESSION_READY, Studio uses the negotiated ATT MTU to send validated logical HEX messages as sequential Write Request fragments, and reassembles Data notifications before frame/TLV decoding. See `docs/47-udas-studio-live-fragmented-data-path.md`.

## Important current boundaries

- Official UDAS BLE 128-bit UUIDs are not yet allocated/frozen. Do not hardcode guessed UUIDs.
- Until UUID registration is complete, Studio will need a transparent manual characteristic-role mapping or a configurable profile definition to identify Control Point, Data and Protocol Info.
- Protocol Info compatibility is not full Device Model validation.
- SESSION_READY does not imply the Device Model has been loaded or every resource is authorized.
- Successful ATT writes confirm only attribute writes, not UDAS message acceptance or business-operation completion.
- The current role mapping is operator-selected and is not proof that the selected characteristics actually implement the UDAS UUID registry semantics.
- The logical-message parser must run only after a complete UDAS message has been reassembled. This is now enforced by the Studio receive path.
- GATT notification boundaries are not UDAS message boundaries.
- ATT Write Response is not a UDAS Response.
- A GATT disconnect invalidates the session and all partial reassembly state. Unresolved non-idempotent operations remain outcome-unknown.

## Test status

The domain tests are authored and included in the Studio frontend Vitest suite. Their CI result must be checked against the commit that contains this document and the new parser/tests. No physical-device interoperability claim is made by these unit tests.
