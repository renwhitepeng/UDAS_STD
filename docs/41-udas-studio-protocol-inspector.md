# UDAS Studio Protocol Inspector — Native Codec Integration

**Status:** Native C reference codec bridge implemented; CI validation pending.  
**Scope:** UDAS base message envelope v1; offline inspection only.

## Implemented

- Raw HEX input accepts spaces, commas, colons and hyphens.
- Byte view shows offset, HEX and printable ASCII.
- TypeScript decoder provides immediate Protocol Tree rendering.
- The Tauri Rust Host compiles the repository's `reference/c/src/udas_codec.c` directly using the `cc` build dependency.
- The Rust Host exposes `decode_message_native` through a Tauri command and returns the C decoder's status plus decoded header/TLV fields.
- Inspector can invoke the native C implementation and compare its result with the TypeScript view, including message type, Transaction ID, TLV identifiers, critical flags, lengths, values and byte offsets.
- Shared structural parity vectors live in tests/vectors/studio-structural-parity.json; both Vitest and Rust/C bridge tests consume the same fixture.
- Rust unit tests cover valid and invalid frame classes against the shared vectors.
- CI now has a dedicated `studio-native` job that builds the frontend, compiles the Tauri host and runs Rust/C bridge tests.

## Architecture

```
Raw HEX
  ├─ TypeScript decoder ──> immediate Protocol Tree
  └─ Tauri invoke
       └─ Rust Host
            └─ C ABI
                 └─ reference/c/src/udas_codec.c
                      ├─ udas_decode_message()
                      └─ udas_tlv_next()
```

The C reference implementation is authoritative for the native comparison path. The TypeScript implementation remains a presentation-side fast parser; the Inspector exposes comparison rather than silently assuming the two implementations are equivalent.

## Important boundaries

- This is offline logical-message decoding. BLE fragment frames must first be reassembled by the transport layer; they are not accepted as logical messages.
- C codec structural validation does not replace message-schema validation. For example, required RESOURCE_KIND/RESOURCE_ID, RESULT_STATUS, resource-specific payload schemas and cross-field semantic rules belong to the higher semantic validation layer.
- It does not validate Device Model/VES, session lifecycle, application authorization or cryptography.
- A successful native decode does not prove device interoperability or certification.
- The desktop native command is available in the Tauri application. Browser-only Vite preview cannot invoke the native command and reports the host as unavailable.
- No live device command is transmitted from the Inspector.

## Next gates

1. Run CI for the Tauri native host on Windows, macOS and Linux; resolve platform-specific compiler/linker differences.
2. Expand the shared structural parity vectors to cover every C decoder status and every TLV boundary.
3. Add a semantic decoder stage driven by the frozen field registry and message/resource schemas; preserve raw bytes for unknown non-critical extensions.
4. Add BLE fragment inspection as a separate transport view, with logical-message reconstruction and trace correlation.
5. Synchronized HEX / Protocol Tree / Semantic View field selection is implemented.\n6. Offline Interaction Timeline and structured in-memory diagnostics are implemented; live device/session correlation, persistence and redaction remain future gates.

## Evidence levels

- TypeScript unit tests: frontend parser behavior only.
- Rust unit tests: native Rust-to-C FFI behavior on the CI host.
- Fake transport tests: adapter orchestration only.
- Real-device interoperability and formal conformance: not yet completed.
