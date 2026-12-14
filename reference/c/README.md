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
