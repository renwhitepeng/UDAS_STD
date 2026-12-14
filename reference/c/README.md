# UDAS C Reference Codec (Proposal)

This directory contains a deliberately small, allocation-free C reference implementation for the 12-octet message header/TLV envelope, Protocol Info v1 and bounded BLE fragment reassembly.

## Build

From this directory:

```sh
cc -std=c99 -Wall -Wextra -Werror -pedantic -Isrc src/udas_codec.c tests/test_codec.c -o test_codec
./test_codec
```

The message decoder validates the fixed header, exact payload length, message type, transaction ID constraints, top-level field placement and CONTROL_OPCODE structure. Protocol Info decoding validates its v1 record and exposes a baseline compatibility check. The reassembler uses caller-provided message and coverage buffers, one active transfer per direction, out-of-order fragment coverage, duplicate/overlap checks, transfer-ID progression and timeout cleanup. It does not implement resource Schema validation, session orchestration, cryptography or BLE platform I/O.

All wire constants remain proposal status until cross-platform and device interoperability tests pass.


## Firmware platform security adapter

The portable C security adapter is provided in:

- `src/udas_platform_security.h`
- `src/udas_platform_security.c`
- `tests/test_platform_security.c`

It is a firmware integration boundary, not a BLE stack implementation. The firmware vendor supplies callbacks that read the exact live connection's encryption, authenticated-link, bonding and generation facts from its local BLE host/controller/SMP stack, plus principal and credential facts from its trusted device identity subsystem. No UDAS frame, peer metadata or mobile UI value may feed these callbacks.

Build and run the deterministic adapter tests:

```sh
cc -std=c99 -Wall -Wextra -Werror -pedantic -Isrc src/udas_platform_security.c tests/test_platform_security.c -o test_platform_security
./test_platform_security
```

The snapshot collector reads the connection generation before and after collecting the security facts and rejects a torn snapshot if the generation changed during collection. The snapshot is request-scoped. The integration MUST ensure that its connection generation remains current through authorization and dispatch; the application authorizer receives the captured generation so it can reject stale snapshots at its commit/dispatch boundary. The principal ID pointer returned by the source MUST remain valid and immutable for the lifetime of that request decision. Serialize disconnect, security changes and protected dispatch, or revalidate generation at the handler's commit point. Snapshot invalidation alone does not cancel in-flight operations.

The adapter checks link encryption, link authentication, Bonding and application authorization independently and maps failures to the UDAS security result codes. It does not implement pairing/SMP, credentials, cryptography, resource dispatch or hardware-specific BLE integration. These C tests validate the portable boundary only; they do not constitute firmware-on-target or physical BLE interoperability testing.
