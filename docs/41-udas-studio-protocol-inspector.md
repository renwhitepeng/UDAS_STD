# UDAS Studio Protocol Inspector — Decoder Milestone

**Status:** Initial offline message/TLV inspection implementation  
**Scope:** UDAS base message envelope v1; no transport or device I/O.

## Implemented

- Raw HEX input accepts spaces, commas, colons and hyphens.
- Byte view shows offset, HEX and printable ASCII.
- Message decoder reads the fixed 12-octet header using little-endian integer fields.
- Validates protocol major, message type, flags, header length, reserved bytes, exact payload length and Transaction ID constraints.
- Iterates TLV fields and validates field identifier range, field framing, known-field uniqueness, message-type placement and unknown critical fields.
- Enforces CONTROL_OPCODE length and the required CONTROL message opcode count.
- Protocol Tree and Decode Summary are derived from the same decoded result.
- Decoder tests include valid EVENT/REQUEST samples and malformed-header, transaction, TLV, criticality, duplicate-field and field-placement cases.

## Relationship to the C reference

The C implementation in `reference/c/src/udas_codec.c` remains the portable reference decoder. The Studio TypeScript decoder in `studio/src/domain/protocol.ts` is a UI-side implementation of the same current base-envelope rules, with the field-message mask aligned to the C reference.

This milestone does **not** yet call the C implementation through Rust FFI or WASM. Therefore:
- Passing Studio tests demonstrates the TypeScript implementation's own behavior, not C binary equivalence.
- Cross-language parity still requires shared golden vectors or direct differential tests.
- The current decoder does not validate resource schemas, vendor extensions, application authorization, session lifecycle or semantic resource payloads.
- It does not parse BLE fragmentation frames; input is expected to be a complete reassembled logical UDAS message.

## Next engineering gates

1. Add shared C/TypeScript golden vectors for every message and TLV boundary rule.
2. Add a native Rust host bridge to the C reference codec, or a WASM build from the same C source, and compare the result with the UI parser.
3. Add semantic labels and typed value decoding only from the frozen field registry/schema; unknown extension values remain raw bytes.
4. Add Protocol Info and BLE fragment inspection as distinct layers. Do not confuse transport fragments with logical UDAS messages.
5. Keep offline decode separate from live device I/O and label evidence by test level.

## Safety and evidence

The Inspector is offline-only. A successful local decode is not evidence of device interoperability, security authorization, or conformance certification. No command is transmitted to a device from this screen.
